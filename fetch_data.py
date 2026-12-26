"""Lichess (Archive + Public API) and Chess.com (Public API PGN + Parallel Stockfish) hybrid data module.
Optimizations:
  1. SQLite game_id cache (cache.sqlite) — already-evaluated games are not analyzed again.
  2. SQLite FEN cache (fen_cache table, 4-field FEN) — shared openings & transpositions are evaluated once.
  3. Forced-move (1 legal move) & decided-position (|cp| >= 900 or mate) shortcuts + per-move time cap.
  4. Dynamic Stockfish Hash size (16 MB on cloud, 32-64 MB locally) & parallel ProcessPoolExecutor workers.
  5. Detailed timing profile (api_fetch_sec, cache_lookup_sec, stockfish_sec, cache_hits, fen_cache_hits).
  6. Optional quiet mode (verbose=False) and localized progress callback for GUI frontends (e.g. Streamlit).
"""
import argparse
import io
import os
import re
import shutil
import sqlite3
import sys
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool

import chess.engine
import chess.pgn
import requests
import zstandard as zstd
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DEFAULT_USER_AGENT = "ChessTimeEconomy/1.0 (+https://github.com/ahmetakif-dev/chess-time-economy)"
USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{2,32}$")
ProgressCallback = Callable[[str, float | None], None]


def validate_username(username: str) -> str:
    """Validate Lichess/Chess.com usernames to prevent path traversal or malformed API URLs."""
    cleaned = (username or "").strip()
    if not USERNAME_RE.fullmatch(cleaned):
        raise ValueError(
            "Invalid username format. Use 2-32 characters containing only letters, digits, '_' or '-'."
        )
    return cleaned


def _emit(msg: str, verbose: bool = True, progress_cb: ProgressCallback | None = None, pct: float | None = None):
    if progress_cb is not None:
        progress_cb(msg, pct)
    if verbose:
        print(msg)


def _msg(lang: str, tr: str, en: str) -> str:
    return tr if lang == "tr" else en


def build_user_agent(github_user: str | None = None) -> str:
    """Build a User-Agent string personalized with the caller's GitHub username."""
    username = (github_user or os.getenv("GITHUB_USERNAME", "")).strip().lstrip("@")
    if username:
        return f"ChessTimeEconomy/1.0 (+https://github.com/{username}/chess-time-economy)"
    return DEFAULT_USER_AGENT


def create_http_session(extra_headers: dict[str, str] | None = None) -> requests.Session:
    """Create a requests.Session with automatic retries and Connection: close for transient resets."""
    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=1.0,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"Connection": "close"})
    if extra_headers:
        session.headers.update(extra_headers)
    return session


def _get_with_retry(url: str, headers: dict[str, str], timeout: int = 25, attempts: int = 4) -> requests.Response:
    """Perform a GET with a fresh session per retry so Errno 104 resets recover cleanly."""
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        session = create_http_session(headers)
        try:
            resp = session.get(url, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < attempts:
                time.sleep(min(8.0, 1.0 * (2 ** (attempt - 1))))
                continue
            resp.raise_for_status()
            return resp
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, requests.exceptions.ChunkedEncodingError) as exc:
            last_exc = exc
            if attempt < attempts:
                time.sleep(min(8.0, 1.0 * (2 ** (attempt - 1))))
                continue
            raise
        finally:
            session.close()
    if last_exc:
        raise last_exc
    raise RuntimeError(f"Request failed: {url}")


def resolve_github_user(github_user: str | None = None, allow_prompt: bool = True) -> str | None:
    """Resolve GitHub username from argument, env var, or optional interactive prompt."""
    username = (github_user or os.getenv("GITHUB_USERNAME", "")).strip().lstrip("@")
    if username:
        return username
    if allow_prompt and sys.stdin.isatty():
        entered = input("Enter your GitHub username (press Enter to skip): ").strip().lstrip("@")
        return entered or None
    return None


LICHESS_LIST_URL = "https://database.lichess.org/standard/list.txt"
LICHESS_USER_API = "https://lichess.org/api/games/user/{username}"
CHESSCOM_ARCHIVES_API = "https://api.chess.com/pub/player/{username}/games/archives"


def find_stockfish() -> str | None:
    """Locate a Stockfish binary across PATH, env var, Linux system paths, and common Windows locations."""
    env_path = os.getenv("STOCKFISH_PATH", "").strip().strip('"')
    if env_path and os.path.isfile(env_path):
        return env_path

    for name in ("stockfish", "stockfish.exe"):
        found = shutil.which(name)
        if found:
            return found

    for candidate in ("/usr/games/stockfish", "/usr/local/bin/stockfish", "/usr/bin/stockfish"):
        if os.path.exists(candidate):
            return candidate

    # Common Windows install/extract locations (handles versioned names like stockfish-windows-x86-64-avx2.exe)
    if os.name == "nt":
        import glob

        base_dir = os.path.dirname(os.path.abspath(__file__))
        local_app = os.getenv("LOCALAPPDATA", "")
        search_roots = [
            base_dir,
            os.path.dirname(base_dir),
            r"C:\stockfish",
            r"C:\Program Files\Stockfish",
            os.path.join(local_app, "Microsoft", "WinGet", "Packages") if local_app else "",
            os.path.join(os.path.expanduser("~"), "Downloads"),
            os.path.join(os.path.expanduser("~"), "Desktop"),
        ]
        for root in search_roots:
            if not root or not os.path.isdir(root):
                continue
            direct = glob.glob(os.path.join(root, "stockfish*.exe"))
            if direct:
                return sorted(direct)[0]
            nested = glob.glob(os.path.join(root, "*stockfish*", "**", "stockfish*.exe"), recursive=True)
            if nested:
                return sorted(nested)[0]

    return None


def extract_game_id(headers: chess.pgn.Headers, fallback_idx: int) -> tuple[str, str]:
    site = headers.get("Site", "")
    link = headers.get("Link", "")
    source = "chess.com" if "chess.com" in site.lower() or "chess.com" in link.lower() else "lichess"
    gid = link if link else (site if site and site not in ("?", "Chess.com") else f"{source}:{fallback_idx}")
    return gid, source


def _fen4(board: chess.Board) -> str:
    """Return the first 4 FEN fields (pieces, turn, castling, en passant) as a transposition key."""
    return " ".join(board.fen().split(" ")[:4])


def _score_to_cp_mate(score: chess.engine.PovScore) -> tuple[int | None, int | None]:
    white_score = score.white()
    if white_score.is_mate():
        return None, white_score.mate()
    return white_score.score(), None


def _cp_mate_to_score(cp: int | None, mate: int | None) -> chess.engine.PovScore:
    if mate is not None:
        return chess.engine.PovScore(chess.engine.Mate(int(mate)), chess.WHITE)
    return chess.engine.PovScore(chess.engine.Cp(int(cp or 0)), chess.WHITE)


def _is_decided_score(score: chess.engine.PovScore | None, cp_threshold: int = 900) -> bool:
    if score is None:
        return False
    white_score = score.white()
    if white_score.is_mate():
        return True
    cp = white_score.score()
    return cp is not None and abs(cp) >= cp_threshold


def init_cache_db(cache_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
    conn = sqlite3.connect(cache_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS games_cache (
            game_id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            depth INTEGER NOT NULL,
            pgn_text TEXT NOT NULL,
            plies INTEGER NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS fen_cache (
            fen4 TEXT NOT NULL,
            depth INTEGER NOT NULL,
            cp INTEGER,
            mate INTEGER,
            PRIMARY KEY (fen4, depth)
        )
        """
    )
    conn.commit()
    return conn


def _collect_missing_fens(items: list[tuple[str, str, str]]) -> list[str]:
    """Collect unique 4-field FEN keys for plies that lack an [%eval] tag."""
    seen: set[str] = set()
    for _, _, raw_text in items:
        game = chess.pgn.read_game(io.StringIO(raw_text))
        if game is None:
            continue
        board = game.board()
        for node in game.mainline():
            board.push(node.move)
            if node.eval() is None:
                seen.add(_fen4(board))
    return list(seen)


def _lookup_fen_cache(conn: sqlite3.Connection, fen_keys: list[str], min_depth: int) -> dict[str, tuple[int | None, int | None]]:
    """Query fen_cache in SQLite parameter-safe chunks and keep the deepest matching entry per FEN."""
    hits: dict[str, tuple[int, int | None, int | None]] = {}
    if not fen_keys:
        return {}
    chunk_size = 500
    for i in range(0, len(fen_keys), chunk_size):
        chunk = fen_keys[i : i + chunk_size]
        q_marks = ",".join("?" for _ in chunk)
        rows = conn.execute(
            f"SELECT fen4, depth, cp, mate FROM fen_cache WHERE depth >= ? AND fen4 IN ({q_marks})",
            [min_depth, *chunk],
        ).fetchall()
        for fen4, d, cp, mate in rows:
            prev = hits.get(fen4)
            if prev is None or d > prev[0]:
                hits[fen4] = (d, cp, mate)
    return {fen4: (cp, mate) for fen4, (_, cp, mate) in hits.items()}


def _worker_eval_batch(
    args: tuple[
        list[tuple[str, str, str]],
        str,
        int,
        int | None,
        float | None,
        int,
        dict[str, tuple[int | None, int | None]],
    ]
):
    """Opens a single Stockfish instance in a separate process and evaluates a batch of games."""
    items, sf_path, depth, nodes, move_time_limit, hash_mb, preloaded_fens = args
    results = []
    new_fen_rows: list[tuple[str, int, int | None, int | None]] = []
    total_plies = 0
    fen_hits = 0
    forced_skips = 0
    decided_shallow = 0

    local_fens = dict(preloaded_fens)
    limit = (
        chess.engine.Limit(nodes=nodes)
        if nodes
        else chess.engine.Limit(depth=depth, time=move_time_limit)
    )
    decided_limit = (
        chess.engine.Limit(nodes=max(1000, nodes // 4))
        if nodes
        else chess.engine.Limit(depth=min(depth, 6), time=min(move_time_limit or 0.03, 0.03))
    )

    with chess.engine.SimpleEngine.popen_uci(sf_path) as engine:
        engine.configure({"Threads": 1, "Hash": hash_mb})
        for gid, source, raw_text in items:
            game = chess.pgn.read_game(io.StringIO(raw_text))
            if game is None:
                continue
            nodes_list = list(game.mainline())
            board = game.board()
            evaluated = 0
            prev_score: chess.engine.PovScore | None = None

            for node in nodes_list:
                is_forced = board.legal_moves.count() == 1
                board.push(node.move)
                existing_eval = node.eval()

                if existing_eval is not None:
                    prev_score = existing_eval
                    continue

                if is_forced and prev_score is not None:
                    node.set_eval(prev_score)
                    forced_skips += 1
                    continue

                f_key = _fen4(board)
                cached_fen = local_fens.get(f_key)
                if cached_fen is not None:
                    score = _cp_mate_to_score(*cached_fen)
                    node.set_eval(score)
                    prev_score = score
                    fen_hits += 1
                    continue

                if _is_decided_score(prev_score):
                    info = engine.analyse(board, decided_limit)
                    decided_shallow += 1
                else:
                    info = engine.analyse(board, limit)

                if "score" in info:
                    score = info["score"]
                    node.set_eval(score)
                    prev_score = score
                    evaluated += 1
                    cp, mate = _score_to_cp_mate(score)
                    if not _is_decided_score(prev_score):
                        local_fens[f_key] = (cp, mate)
                        new_fen_rows.append((f_key, depth, cp, mate))

            total_plies += evaluated
            out_buf = io.StringIO()
            print(game, file=out_buf, end="\n\n")
            results.append((gid, source, depth, out_buf.getvalue(), evaluated))
    return results, total_plies, new_fen_rows, fen_hits, forced_skips, decided_shallow


def annotate_pgn_with_stockfish(
    raw_pgn_text: str,
    output_path: str,
    max_games: int,
    stockfish_depth: int = 10,
    stockfish_nodes: int | None = None,
    stockfish_path: str | None = None,
    workers: int | None = None,
    cache_path: str | None = None,
    append: bool = False,
    verbose: bool = True,
    progress_cb: ProgressCallback | None = None,
    lang: str = "en",
    move_time_limit: float | None = 0.15,
) -> dict:
    """Evaluates PGN text using SQLite game + FEN caches and parallel Stockfish workers.
    Returns a dictionary containing detailed timing breakdown and cache statistics.
    """
    t_parse_start = time.perf_counter()
    pgn_io = io.StringIO(raw_pgn_text)
    candidates: list[tuple[str, str, str]] = []
    idx = 0

    while len(candidates) < max_games:
        game = chess.pgn.read_game(pgn_io)
        if game is None:
            break
        idx += 1
        h = game.headers
        if h.get("Variant", "Standard") != "Standard":
            continue
        tc = h.get("TimeControl", "")
        if tc in ("", "-") or "/" in tc:
            continue
        moves = list(game.mainline())
        if len(moves) < 12 or not any(nd.clock() is not None for nd in moves):
            continue
        gid, source = extract_game_id(h, idx)
        buf = io.StringIO()
        print(game, file=buf, end="\n\n")
        candidates.append((gid, source, buf.getvalue()))
    parse_sec = time.perf_counter() - t_parse_start

    t_cache_start = time.perf_counter()
    cached_outputs: dict[str, str] = {}
    to_evaluate: list[tuple[str, str, str]] = []
    preloaded_fens: dict[str, tuple[int | None, int | None]] = {}
    conn = init_cache_db(cache_path) if cache_path else None

    if conn is not None:
        gids = [c[0] for c in candidates]
        if gids:
            q_marks = ",".join("?" for _ in gids)
            rows = conn.execute(
                f"SELECT game_id, pgn_text, depth FROM games_cache WHERE game_id IN ({q_marks})",
                gids,
            ).fetchall()
            for gid, pgn_text, cached_depth in rows:
                if cached_depth >= stockfish_depth:
                    cached_outputs[gid] = pgn_text

        for gid, source, txt in candidates:
            if gid not in cached_outputs:
                to_evaluate.append((gid, source, txt))

        if to_evaluate:
            missing_fens = _collect_missing_fens(to_evaluate)
            preloaded_fens = _lookup_fen_cache(conn, missing_fens, stockfish_depth)
    else:
        to_evaluate = list(candidates)
    cache_lookup_sec = time.perf_counter() - t_cache_start

    t_sf_start = time.perf_counter()
    evaluated_outputs: dict[str, str] = {}
    evaluated_plies = 0
    fen_cache_hits = 0
    forced_skips = 0
    decided_shallow = 0
    used_workers = 0

    if to_evaluate:
        sf = stockfish_path or find_stockfish()
        if not sf:
            raise RuntimeError(
                _msg(
                    lang,
                    "Stockfish bulunamadı. Chess.com oyunlarını değerlendirmek için Stockfish kurulu olmalıdır.",
                    "Stockfish not found. Install Stockfish to evaluate Chess.com games or games missing [%eval] tags.",
                )
            )
        is_cloud = os.path.exists("/mount/src") or os.getenv("STREAMLIT_SHARING_MODE") == "true" or os.getenv("RENDER") == "true" or os.getenv("LOW_MEMORY_MODE") == "true"
        n_workers = 1 if is_cloud else (workers or max(1, os.cpu_count() or 1))
        n_workers = min(n_workers, len(to_evaluate))
        used_workers = n_workers
        hash_mb = 8 if is_cloud else (64 if stockfish_depth >= 12 else 32)
        eff_time_limit = None if stockfish_nodes else move_time_limit

        _emit(
            _msg(
                lang,
                f"Stockfish ile {len(to_evaluate)} oyun değerlendiriliyor ({n_workers} çekirdek, derinlik {stockfish_depth})...",
                f"Evaluating {len(to_evaluate)} games with Stockfish ({n_workers} workers, depth {stockfish_depth})...",
            ),
            verbose=False,
            progress_cb=progress_cb,
            pct=0.45,
        )

        # Distribute games evenly across workers
        batches: list[list[tuple[str, str, str]]] = [[] for _ in range(n_workers)]
        for i, item in enumerate(to_evaluate):
            batches[i % n_workers].append(item)

        new_cache_rows = []
        new_fen_rows: list[tuple[str, int, int | None, int | None]] = []
        done_batches = 0
        total_batches = sum(1 for b in batches if b)

        if n_workers == 1:
            res, pl, f_rows, f_hits, f_skips, d_sh = _worker_eval_batch(
                (batches[0], sf, stockfish_depth, stockfish_nodes, eff_time_limit, hash_mb, preloaded_fens)
            )
            evaluated_plies += pl
            fen_cache_hits += f_hits
            forced_skips += f_skips
            decided_shallow += d_sh
            new_fen_rows.extend(f_rows)
            for gid, source, depth, pgn_txt, plies in res:
                evaluated_outputs[gid] = pgn_txt
                new_cache_rows.append((gid, source, depth, pgn_txt, plies, time.time()))
            _emit(
                _msg(lang, "Stockfish analizi tamamlandı.", "Stockfish evaluation completed."),
                verbose=False,
                progress_cb=progress_cb,
                pct=0.75,
            )
        else:
            try:
                with ProcessPoolExecutor(max_workers=n_workers) as pool:
                    futs = [
                        pool.submit(
                            _worker_eval_batch,
                            (b, sf, stockfish_depth, stockfish_nodes, eff_time_limit, hash_mb, preloaded_fens),
                        )
                        for b in batches
                        if b
                    ]
                    for fut in as_completed(futs):
                        res, pl, f_rows, f_hits, f_skips, d_sh = fut.result()
                        done_batches += 1
                        evaluated_plies += pl
                        fen_cache_hits += f_hits
                        forced_skips += f_skips
                        decided_shallow += d_sh
                        new_fen_rows.extend(f_rows)
                        for gid, source, depth, pgn_txt, plies in res:
                            evaluated_outputs[gid] = pgn_txt
                            new_cache_rows.append((gid, source, depth, pgn_txt, plies, time.time()))
                        pct = 0.45 + 0.30 * (done_batches / max(1, total_batches))
                        _emit(
                            _msg(
                                lang,
                                f"Stockfish değerlendirmesi sürüyor ({done_batches}/{total_batches} grup tamamlandı)...",
                                f"Stockfish evaluation in progress ({done_batches}/{total_batches} batches done)...",
                            ),
                            verbose=False,
                            progress_cb=progress_cb,
                            pct=pct,
                        )
            except BrokenProcessPool:
                # Bir worker öldüyse (ör. bellek yetersizliği) kalan maçlar tek süreçte bitirilir.
                remaining = [item for item in to_evaluate if item[0] not in evaluated_outputs]
                if remaining:
                    used_workers = 1
                    res, pl, f_rows, f_hits, f_skips, d_sh = _worker_eval_batch(
                        (remaining, sf, stockfish_depth, stockfish_nodes, eff_time_limit, 16, preloaded_fens)
                    )
                    evaluated_plies += pl
                    fen_cache_hits += f_hits
                    forced_skips += f_skips
                    decided_shallow += d_sh
                    new_fen_rows.extend(f_rows)
                    for gid, source, depth, pgn_txt, plies in res:
                        evaluated_outputs[gid] = pgn_txt
                        new_cache_rows.append((gid, source, depth, pgn_txt, plies, time.time()))

        if conn is not None:
            if new_cache_rows:
                conn.executemany(
                    "INSERT OR REPLACE INTO games_cache (game_id, source, depth, pgn_text, plies, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    new_cache_rows,
                )
            if new_fen_rows:
                conn.executemany(
                    "INSERT OR REPLACE INTO fen_cache (fen4, depth, cp, mate) VALUES (?, ?, ?, ?)",
                    new_fen_rows,
                )
            if new_cache_rows or new_fen_rows:
                conn.commit()
    stockfish_sec = time.perf_counter() - t_sf_start

    if conn is not None:
        conn.close()

    # Write PGN file preserving original order
    mode = "a" if append else "w"
    saved_games = 0
    with open(output_path, mode, encoding="utf-8") as out:
        for gid, _, _ in candidates:
            txt = cached_outputs.get(gid) or evaluated_outputs.get(gid)
            if txt:
                out.write(txt)
                saved_games += 1

    cache_size_kb = os.path.getsize(cache_path) / 1024 if (cache_path and os.path.exists(cache_path)) else 0.0
    return {
        "saved_games": saved_games,
        "cache_hits": len(cached_outputs),
        "cache_misses": len(to_evaluate),
        "evaluated_plies": evaluated_plies,
        "fen_cache_hits": fen_cache_hits,
        "forced_skips": forced_skips,
        "decided_shallow": decided_shallow,
        "workers": used_workers,
        "parse_sec": round(parse_sec, 3),
        "cache_lookup_sec": round(cache_lookup_sec, 3),
        "stockfish_sec": round(stockfish_sec, 3),
        "cache_size_kb": round(cache_size_kb, 1),
    }


def get_latest_archive_url(session: requests.Session) -> str:
    resp = session.get(LICHESS_LIST_URL, timeout=20)
    resp.raise_for_status()
    for line in resp.text.splitlines():
        url = line.strip()
        if url.endswith(".pgn.zst"):
            return url
    raise RuntimeError("No .pgn.zst archive found in Lichess list.txt.")


def fetch_from_user_api(
    username: str,
    max_games: int,
    output_path: str,
    perf_types: str = "bullet,blitz,rapid",
    analysed_only: bool = True,
    github_user: str | None = None,
    verbose: bool = True,
    progress_cb: ProgressCallback | None = None,
    lang: str = "en",
) -> dict:
    t0 = time.perf_counter()
    user_agent = build_user_agent(github_user)
    session = create_http_session({"User-Agent": user_agent, "Accept": "application/x-chess-pgn"})
    url = LICHESS_USER_API.format(username=username)
    params = {
        "max": max_games,
        "evals": "true",
        "clocks": "true",
        "opening": "true",
        "rated": "true",
        "perfType": perf_types,
    }
    if analysed_only:
        params["analysed"] = "true"
    _emit(f"[LICHESS API] Fetching: {url} (max={max_games}, perfType={perf_types})", verbose=verbose)
    if progress_cb:
        progress_cb(
            _msg(lang, f"Lichess oyunları indiriliyor ({username})...", f"Downloading Lichess games ({username})..."),
            0.20,
        )
    for attempt in range(1, 3):
        session = create_http_session({"User-Agent": user_agent, "Accept": "application/x-chess-pgn"})
        try:
            with session.get(url, params=params, stream=True, timeout=60) as resp:
                if resp.status_code == 429 and attempt < 2:
                    retry_after_raw = resp.headers.get("Retry-After", "").strip()
                    wait_sec = 2.0
                    if retry_after_raw.isdigit():
                        wait_sec = min(10.0, max(1.0, float(retry_after_raw)))
                    if progress_cb:
                        progress_cb(
                            _msg(
                                lang,
                                f"Lichess yoğunluk sınırı (429), {int(wait_sec)} sn sonra tekrar deneniyor...",
                                f"Lichess rate limit (429), retrying in {int(wait_sec)}s...",
                            ),
                            0.25,
                        )
                    time.sleep(wait_sec)
                    continue
                resp.raise_for_status()
                with open(output_path, "wb") as out:
                    for chunk in resp.iter_content(chunk_size=65536):
                        if chunk:
                            out.write(chunk)
                break
        finally:
            session.close()
    elapsed = time.perf_counter() - t0
    with open(output_path, "r", encoding="utf-8", errors="replace") as f:
        count = sum(1 for line in f if line.startswith("[Event "))
    _emit(f"[LICHESS API] Done: {count} games ({elapsed:.2f}s) -> {output_path}", verbose=verbose)
    if progress_cb:
        progress_cb(
            _msg(lang, f"{count} Lichess oyunu alındı ({elapsed:.1f} sn).", f"Fetched {count} Lichess games ({elapsed:.1f} s)."),
            0.55,
        )
    return {"saved_games": count, "api_fetch_sec": round(elapsed, 3)}


def fetch_from_archive_stream(
    target_games: int,
    output_path: str,
    archive_url: str | None = None,
    only_speed: str | None = None,
    max_scanned: int = 200000,
    github_user: str | None = None,
    verbose: bool = True,
    progress_cb: ProgressCallback | None = None,
) -> dict:
    t0 = time.perf_counter()
    user_agent = build_user_agent(github_user)
    session = create_http_session({"User-Agent": user_agent})
    url = archive_url or get_latest_archive_url(session)
    _emit(f"[LICHESS ARCHIVE] Starting stream: {url}", verbose=verbose)

    saved = 0
    scanned = 0
    with session.get(url, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        dctx = zstd.ZstdDecompressor()
        with dctx.stream_reader(resp.raw) as reader:
            text_stream = io.TextIOWrapper(reader, encoding="utf-8", errors="replace")
            with open(output_path, "w", encoding="utf-8") as out:
                game_lines: list[str] = []
                in_moves = False
                tc_val = ""
                is_standard = True

                def flush_game():
                    nonlocal saved, scanned
                    if not game_lines:
                        return
                    scanned += 1
                    full = "".join(game_lines)
                    if is_standard and "[%clk " in full and "[%eval " in full:
                        if only_speed:
                            try:
                                if "+" in tc_val:
                                    base, inc = map(int, tc_val.split("+"))
                                else:
                                    base, inc = int(tc_val), 0
                                eff = base + 40 * inc
                                sp = "bullet" if eff < 180 else "blitz" if eff < 480 else "rapid+"
                                if sp != only_speed:
                                    return
                            except (ValueError, AttributeError):
                                return
                        out.write(full)
                        if not full.endswith("\n\n"):
                            out.write("\n")
                        saved += 1
                        if saved % 500 == 0:
                            _emit(
                                f"  -> {saved}/{target_games} games saved (scanned: {scanned}, {time.perf_counter()-t0:.1f}s)",
                                verbose=verbose,
                                progress_cb=progress_cb,
                                pct=min(0.9, saved / max(1, target_games)),
                            )

                for line in text_stream:
                    if line.startswith("[Event ") and in_moves:
                        flush_game()
                        game_lines = []
                        in_moves = False
                        tc_val = ""
                        is_standard = True
                        if saved >= target_games or scanned >= max_scanned:
                            break
                    if line.startswith("[TimeControl "):
                        tc_val = line.split('"')[1] if '"' in line else ""
                    elif line.startswith("[Variant "):
                        if '"Standard"' not in line:
                            is_standard = False
                    elif line.startswith("1. "):
                        in_moves = True
                    game_lines.append(line)
                else:
                    if saved < target_games and scanned < max_scanned:
                        flush_game()

    elapsed = time.perf_counter() - t0
    _emit(f"[LICHESS ARCHIVE] Done: {saved} games (scanned: {scanned}, {elapsed:.1f}s) -> {output_path}", verbose=verbose)
    return {"saved_games": saved, "scanned": scanned, "api_fetch_sec": round(elapsed, 3)}


def fetch_from_chesscom_api(
    username: str,
    max_games: int,
    output_path: str,
    months: int = 2,
    stockfish_depth: int = 10,
    stockfish_nodes: int | None = None,
    workers: int | None = None,
    cache_path: str | None = "cache/cache.sqlite",
    append: bool = False,
    github_user: str | None = None,
    verbose: bool = True,
    progress_cb: ProgressCallback | None = None,
    lang: str = "en",
    move_time_limit: float | None = 0.15,
) -> dict:
    t_api = time.perf_counter()
    user_agent = build_user_agent(github_user)
    req_headers = {"User-Agent": user_agent, "Accept": "application/json, text/plain, */*"}
    arch_url = CHESSCOM_ARCHIVES_API.format(username=username.lower())
    _emit(f"[CHESS.COM API] Fetching archive list: {arch_url}", verbose=verbose)
    if progress_cb:
        progress_cb(
            _msg(lang, f"Chess.com arşiv listesi alınıyor ({username})...", f"Fetching Chess.com archive list ({username})..."),
            0.15,
        )
    try:
        resp = _get_with_retry(arch_url, headers=req_headers, timeout=20, attempts=4)
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(
            _msg(
                lang,
                f"Chess.com sunucusu bağlantıyı kesti (Errno 104 / ağ hatası). Streamlit Cloud paylaşımlı IP'si Chess.com tarafından geçici olarak kısıtlanıyor olabilir. Biraz sonra tekrar deneyin veya Lichess kullanın. ({exc})",
                f"Chess.com closed the connection (Errno 104 / network error). Streamlit Cloud's shared IP may be throttled by Chess.com. Please retry later or use Lichess. ({exc})",
            )
        ) from exc
    archives = resp.json().get("archives", [])
    if not archives:
        raise RuntimeError(
            _msg(
                lang,
                f"Chess.com kullanıcısı '{username}' için oyun arşivi bulunamadı.",
                f"No archives found for Chess.com user '{username}'.",
            )
        )

    raw_chunks: list[str] = []
    selected = list(reversed(archives[-months:]))
    for idx, url in enumerate(selected, start=1):
        pgn_url = f"{url}/pgn"
        _emit(f"[CHESS.COM API] Downloading archive: {url}", verbose=verbose)
        if progress_cb:
            progress_cb(
                _msg(
                    lang,
                    f"Chess.com PGN indiriliyor ({idx}/{len(selected)} ay)...",
                    f"Downloading Chess.com PGN ({idx}/{len(selected)} months)...",
                ),
                0.15 + 0.20 * (idx / max(1, len(selected))),
            )
        try:
            # Birincil: JSON aylık arşiv (her oyunda gömülü PGN bulunur)
            rj = _get_with_retry(url, headers=req_headers, timeout=25, attempts=4)
            pgns = [g.get("pgn", "") for g in rj.json().get("games", []) if g.get("pgn")]
            if pgns:
                raw_chunks.append("\n\n".join(pgns))
        except (requests.exceptions.RequestException, ValueError):
            # Yedek: /pgn uç noktası
            r = _get_with_retry(pgn_url, headers=req_headers, timeout=25, attempts=3)
            if r.text.strip():
                raw_chunks.append(r.text)
    api_fetch_sec = time.perf_counter() - t_api

    combined = "\n\n".join(raw_chunks)
    if "[%clk " not in combined:
        raise RuntimeError(
            _msg(
                lang,
                "Chess.com PGN yanıtında süre ([%clk]) bilgisi bulunamadı.",
                "No [%clk] tags found in Chess.com PGN response.",
            )
        )

    stats = annotate_pgn_with_stockfish(
        raw_pgn_text=combined,
        output_path=output_path,
        max_games=max_games,
        stockfish_depth=stockfish_depth,
        stockfish_nodes=stockfish_nodes,
        workers=workers,
        cache_path=cache_path,
        append=append,
        verbose=verbose,
        progress_cb=progress_cb,
        lang=lang,
        move_time_limit=move_time_limit,
    )
    stats["api_fetch_sec"] = round(api_fetch_sec, 3)
    _emit(
        f"[CHESS.COM API] Done: {stats['saved_games']} games | "
        f"API {stats['api_fetch_sec']:.2f}s | Game hits {stats['cache_hits']}/{stats['saved_games']} | "
        f"FEN hits {stats['fen_cache_hits']} | Forced {stats['forced_skips']} | "
        f"Stockfish ({stats['workers']} workers) {stats['stockfish_sec']:.2f}s",
        verbose=verbose,
    )
    return stats


def main():
    ap = argparse.ArgumentParser(description="Optimized Lichess + Chess.com hybrid PGN fetcher")
    ap.add_argument("--source", choices=["archive", "user", "chesscom", "hybrid"], default="archive")
    ap.add_argument("--player", help="Username")
    ap.add_argument("--chesscom-player", default="hikaru")
    ap.add_argument("--chesscom-games", type=int, default=20)
    ap.add_argument("--sf-depth", type=int, default=10)
    ap.add_argument("--sf-nodes", type=int, default=None, help="Fixed node limit instead of depth (e.g., 25000)")
    ap.add_argument("--sf-time", type=float, default=0.15, help="Per-move time cap in seconds when using depth (default 0.15)")
    ap.add_argument("--workers", type=int, default=None, help="Number of parallel Stockfish worker processes")
    ap.add_argument("--cache", default="cache/cache.sqlite", help="SQLite game_id + FEN cache path")
    ap.add_argument("--months", type=int, default=2)
    ap.add_argument("--archive-url", default=None)
    ap.add_argument("--target-games", type=int, default=3000)
    ap.add_argument("--max-scan", type=int, default=200000)
    ap.add_argument("--speed", choices=["bullet", "blitz", "rapid+"], default=None)
    ap.add_argument("--github-user", default=None, help="Your GitHub username for the HTTP User-Agent header")
    ap.add_argument("--output", default="real_games.pgn")
    args = ap.parse_args()
    gh_user = resolve_github_user(args.github_user)
    print(f"[CONFIG] User-Agent: {build_user_agent(gh_user)}")

    if args.source == "user":
        if not args.player:
            sys.exit("Error: --player is required for --source user.")
        fetch_from_user_api(args.player, args.target_games, args.output, github_user=gh_user)
    elif args.source == "chesscom":
        if not args.player:
            sys.exit("Error: --player is required for --source chesscom.")
        fetch_from_chesscom_api(
            args.player,
            args.target_games,
            args.output,
            months=args.months,
            stockfish_depth=args.sf_depth,
            stockfish_nodes=args.sf_nodes,
            workers=args.workers,
            cache_path=args.cache,
            github_user=gh_user,
            move_time_limit=args.sf_time,
        )
    elif args.source == "hybrid":
        fetch_from_archive_stream(
            target_games=args.target_games,
            output_path=args.output,
            archive_url=args.archive_url,
            only_speed=args.speed,
            max_scanned=args.max_scan,
            github_user=gh_user,
        )
        fetch_from_chesscom_api(
            args.chesscom_player,
            args.chesscom_games,
            args.output,
            months=args.months,
            stockfish_depth=args.sf_depth,
            stockfish_nodes=args.sf_nodes,
            workers=args.workers,
            cache_path=args.cache,
            append=True,
            github_user=gh_user,
            move_time_limit=args.sf_time,
        )
    else:
        fetch_from_archive_stream(
            target_games=args.target_games,
            output_path=args.output,
            archive_url=args.archive_url,
            only_speed=args.speed,
            max_scanned=args.max_scan,
            github_user=gh_user,
        )


if __name__ == "__main__":
    main()