"""Chess Time Economy (Optimized Hybrid Edition)
Optimizations:
  1. Model persistence (--model-path): The trained LightGBM difficulty model is saved to disk
     and loaded in <1s for single-player analyses without retraining on 8,000 reference games.
  2. Parallel Stockfish (--workers): Multi-core Stockfish evaluation.
  3. SQLite game_id cache (--cache): Already-evaluated games are not analyzed again.
  4. Timing profile: Execution time for each stage is saved to timing_report.json.
"""
import argparse
import gzip
import json
import math
import os
import time

import chess
import chess.pgn
import lightgbm as lgb
import matplotlib

matplotlib.use("Agg")
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from fetch_data import build_user_agent, fetch_from_archive_stream, fetch_from_chesscom_api, fetch_from_user_api, resolve_github_user

BLUNDER_WIN_LOSS = 15.0  # percentage-point loss in winning probability
MIN_EFFECT = 0.01  # minimum 1 percentage point excess blunder (95% CI lower bound > MIN_EFFECT)
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}

FEATURES = [
    "legal",
    "captures",
    "checks",
    "in_check",
    "hanging",
    "material",
    "ply",
    "win_before",
    "recapture",
    "elo",
]
CLOCK_BINS = [0, 5, 10, 20, 30, 60, 120, np.inf]
BIN_LABELS = [f"{int(x)}+" for x in CLOCK_BINS[:-1]]


def win_pct(score) -> float:
    cp = max(-1500, min(1500, score.white().score(mate_score=10000)))
    return 100.0 / (1.0 + math.exp(-0.00368208 * cp))


def eval_cp(score, color: bool) -> float:
    pov = score.white() if color else score.black()
    return float(max(-1500, min(1500, pov.score(mate_score=10000))))


def error_category_from_cpl(cpl: float) -> str:
    if cpl >= 200:
        return "Blunder"
    if cpl >= 100:
        return "Mistake"
    if cpl >= 50:
        return "Inaccuracy"
    return "Best/Good"


def game_phase(fullmove: int, non_king_material: int) -> str:
    if non_king_material <= 13:
        return "endgame"
    if fullmove <= 10:
        return "opening"
    return "middlegame"


def position_features(b: chess.Board, prev_capture_sq):
    legal = list(b.legal_moves)
    hanging = sum(
        VAL[p.piece_type]
        for sq, p in b.piece_map().items()
        if p.color == b.turn
        and p.piece_type != chess.KING
        and b.is_attacked_by(not b.turn, sq)
        and not b.is_attacked_by(b.turn, sq)
    )
    material = sum(VAL[p.piece_type] for p in b.piece_map().values())
    return dict(
        legal=len(legal),
        captures=sum(b.is_capture(m) for m in legal),
        checks=sum(b.gives_check(m) for m in legal),
        in_check=int(b.is_check()),
        hanging=hanging,
        material=material,
        ply=b.ply(),
        recapture=int(any(m.to_square == prev_capture_sq for m in legal)),
    )


def parse(path: str, max_games: int | None = None) -> pd.DataFrame:
    opener = gzip.open if path.endswith(".gz") else open
    rows, n = [], 0
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:
        while (max_games is None or n < max_games) and (game := chess.pgn.read_game(f)):
            n += 1
            h = game.headers
            tc = h.get("TimeControl", "")
            try:
                if tc in ("", "-") or "/" in tc:
                    continue
                if "+" in tc:
                    base, inc = map(int, tc.split("+"))
                else:
                    base, inc = int(tc), 0  # Chess.com writes no-increment controls as e.g. "300"
                elos = {True: int(h["WhiteElo"]), False: int(h["BlackElo"])}
            except (KeyError, ValueError):
                continue
            if base <= 0 or h.get("Variant", "Standard") != "Standard":
                continue

            eco = h.get("ECO", "")
            opening = h.get("Opening", "")
            site = h.get("Site", "")
            link = h.get("Link", "")
            source = "chess.com" if "chess.com" in site.lower() or "chess.com" in link.lower() else "lichess"
            game_id = link if link else (site if site and site not in ("?", "Chess.com") else str(n))

            board = game.board()
            clocks = {True: None, False: None}
            prev_eval = None
            cap_sq = None

            for node in game.mainline():
                color, ev, clk = board.turn, node.eval(), node.clock()
                before = clocks[color]
                if None not in (ev, prev_eval, clk, before):
                    wb, wa = win_pct(prev_eval), win_pct(ev)
                    if not color:
                        wb, wa = 100.0 - wb, 100.0 - wa
                    loss = max(0.0, wb - wa)
                    eb = eval_cp(prev_eval, color)
                    ea = eval_cp(ev, color)
                    cpl = max(0.0, eb - ea)
                    spent = before - clk + inc
                    if board.legal_moves.count() > 1 and spent >= 0 and before <= base + inc + 5:
                        pf = position_features(board, cap_sq)
                        elo_val = elos[color]
                        elo_band = "<1500" if elo_val < 1500 else "1500-1900" if elo_val <= 1900 else "1900+"
                        eff = base + 40 * inc
                        speed = "bullet" if eff < 180 else "blitz" if eff < 480 else "rapid+"
                        rows.append(
                            dict(
                                game_id=game_id,
                                source=source,
                                player=h.get("White" if color else "Black", "?"),
                                player_color="white" if color else "black",
                                elo=elo_val,
                                elo_band=elo_band,
                                time_control=tc,
                                base=base,
                                inc=inc,
                                speed=speed,
                                move_number=board.fullmove_number,
                                move_san=board.san(node.move),
                                game_phase=game_phase(board.fullmove_number, pf["material"]),
                                opening_eco=eco,
                                opening_name=opening,
                                clock=float(before),
                                spent=float(spent),
                                win_before=float(wb),
                                eval_before=eb,
                                eval_after=ea,
                                cpl=cpl,
                                error_category=error_category_from_cpl(cpl),
                                loss=float(loss),
                                blunder=int(loss >= BLUNDER_WIN_LOSS),
                                **pf,
                            )
                        )
                cap_sq = node.move.to_square if board.is_capture(node.move) else None
                board.push(node.move)
                clocks[color], prev_eval = clk, ev
    return pd.DataFrame(rows)


def _new_lgbm():
    return lgb.LGBMClassifier(
        n_estimators=200,
        learning_rate=0.03,
        num_leaves=31,
        min_child_samples=100,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        verbose=-1,
    )


def save_model_bundle(booster: lgb.Booster, meta: dict, model_path: str):
    os.makedirs(os.path.dirname(os.path.abspath(model_path)), exist_ok=True)
    booster.save_model(model_path)
    meta_path = model_path + ".meta.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)


def load_model_bundle(model_path: str) -> tuple[lgb.Booster, dict]:
    booster = lgb.Booster(model_file=model_path)
    meta_path = model_path + ".meta.json"
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
    return booster, meta


def train_and_save_difficulty(df: pd.DataFrame, model_path: str | None = None):
    """5-fold out-of-fold predictions + saves final model trained on full reference data."""
    df["difficulty"] = np.nan
    importances = np.zeros(len(FEATURES))
    gkf = GroupKFold(5)
    for tr, te in gkf.split(df, groups=df.game_id):
        m = _new_lgbm()
        train = df.iloc[tr]
        train = train[train.clock >= 0.4 * train.base]
        m.fit(train[FEATURES], train.blunder)
        importances += m.feature_importances_ / 5.0
        df.loc[df.index[te], "difficulty"] = m.predict_proba(df.iloc[te][FEATURES])[:, 1]

    df["excess"] = df.blunder - df.difficulty
    df["band"] = (df.elo // 200 * 200).clip(800, 2200)
    df["clock_bin"] = pd.cut(df.clock, CLOCK_BINS, right=False)
    feat_imp = pd.DataFrame({"feature": FEATURES, "importance": importances}).sort_values(
        "importance", ascending=False
    )

    auc = float(roc_auc_score(df.blunder, df.difficulty))
    prauc = float(average_precision_score(df.blunder, df.difficulty))
    brier = float(brier_score_loss(df.blunder, df.difficulty))
    easy_q, hard_q = [float(x) for x in df.difficulty.quantile([1 / 3, 2 / 3])]

    if model_path:
        full_train = df[df.clock >= 0.4 * df.base]
        final_model = _new_lgbm()
        final_model.fit(full_train[FEATURES], full_train.blunder)
        meta = {
            "features": FEATURES,
            "train_games": int(df.game_id.nunique()),
            "train_moves": int(len(df)),
            "easy_q": easy_q,
            "hard_q": hard_q,
            "cv_roc_auc": round(auc, 4),
            "cv_pr_auc": round(prauc, 4),
            "cv_brier": round(brier, 5),
        }
        save_model_bundle(final_model.booster_, meta, model_path)

    return df, feat_imp, {"roc_auc": auc, "pr_auc": prauc, "brier": brier, "easy_q": easy_q, "hard_q": hard_q}


def predict_with_saved_model(df: pd.DataFrame, model_path: str):
    """Loads the saved LightGBM model and predicts position difficulty in <1 second."""
    booster, meta = load_model_bundle(model_path)
    df["difficulty"] = booster.predict(df[FEATURES])
    df["excess"] = df.blunder - df.difficulty
    df["band"] = (df.elo // 200 * 200).clip(800, 2200)
    df["clock_bin"] = pd.cut(df.clock, CLOCK_BINS, right=False)
    easy_q = meta.get("easy_q", float(df.difficulty.quantile(1 / 3)))
    hard_q = meta.get("hard_q", float(df.difficulty.quantile(2 / 3)))
    metrics = {
        "roc_auc": float(roc_auc_score(df.blunder, df.difficulty)) if df.blunder.nunique() > 1 else np.nan,
        "pr_auc": float(average_precision_score(df.blunder, df.difficulty)) if df.blunder.nunique() > 1 else np.nan,
        "brier": float(brier_score_loss(df.blunder, df.difficulty)),
        "easy_q": easy_q,
        "hard_q": hard_q,
        "model_size_kb": round(os.path.getsize(model_path) / 1024, 1),
    }
    return df, metrics, meta


def cluster_ci(g: pd.DataFrame, rng, reps: int = 500):
    s = g.groupby("game_id").excess.agg(["sum", "count"]).to_numpy()
    pick = rng.integers(0, len(s), (reps, len(s)))
    return np.percentile(s[pick, 0].sum(1) / s[pick, 1].sum(1), [2.5, 97.5])


def pressure_table(df: pd.DataFrame, min_moves: int = 150, min_games: int = 25) -> pd.DataFrame:
    rng, out = np.random.default_rng(0), []
    for (speed, band, cb), g in df.groupby(["speed", "band", "clock_bin"], observed=True):
        if len(g) < min_moves or g.game_id.nunique() < min_games:
            continue
        lo, hi = cluster_ci(g, rng)
        out.append(
            dict(
                speed=speed,
                band=int(band),
                clock_from=float(cb.left),
                clock_to=float(cb.right),
                moves=len(g),
                games=int(g.game_id.nunique()),
                raw_blunder=float(g.blunder.mean()),
                expected=float(g.difficulty.mean()),
                excess=float(g.excess.mean()),
                ci_low=float(lo),
                ci_high=float(hi),
            )
        )
    if not out:
        return pd.DataFrame()
    return pd.DataFrame(out).sort_values(["speed", "band", "clock_from"]).reset_index(drop=True)


def thresholds(t: pd.DataFrame, min_effect: float = MIN_EFFECT) -> pd.DataFrame:
    if t.empty:
        return pd.DataFrame()
    out = []
    for (speed, band), g in t.groupby(["speed", "band"]):
        g = g.sort_values("clock_from")
        if g.empty or g.iloc[0].clock_from >= 30:
            out.append(dict(speed=speed, band=int(band), threshold_sec=np.nan, start_bin=np.nan))
            continue
        limit = np.nan
        expected_from = g.iloc[0].clock_from
        for r in g.itertuples():
            if r.clock_from != expected_from or r.ci_low <= min_effect:
                break
            limit = r.clock_to
            expected_from = r.clock_to
        out.append(
            dict(speed=speed, band=int(band), threshold_sec=limit, start_bin=float(g.iloc[0].clock_from))
        )
    return pd.DataFrame(out)


def allocation_skill(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, g in df.groupby(["game_id", "player"]):
        if len(g) < 15 or g.spent.nunique() < 2 or g.difficulty.nunique() < 2:
            continue
        r = g[["spent", "difficulty", "clock"]].rank().corr()
        s, d = r.loc["spent", "clock"], r.loc["difficulty", "clock"]
        den = math.sqrt(max((1 - s * s) * (1 - d * d), 0))
        if den > 1e-6:
            rows.append((g.band.iloc[0], g.speed.iloc[0], (r.loc["spent", "difficulty"] - s * d) / den))
    if not rows:
        return pd.DataFrame()
    a = pd.DataFrame(rows, columns=["band", "speed", "skill"])
    return a.groupby(["speed", "band"]).skill.agg(["mean", "count"]).reset_index()


def player_allocation_score(df_player: pd.DataFrame) -> tuple[float | None, int]:
    """Compute a single player's mean Allocation Skill across qualifying games."""
    scores = []
    for _, g in df_player.groupby("game_id"):
        if len(g) < 15 or g.spent.nunique() < 2 or g.difficulty.nunique() < 2:
            continue
        r = g[["spent", "difficulty", "clock"]].rank().corr()
        s, d = r.loc["spent", "clock"], r.loc["difficulty", "clock"]
        den = math.sqrt(max((1 - s * s) * (1 - d * d), 0))
        if den > 1e-6:
            scores.append((r.loc["spent", "difficulty"] - s * d) / den)
    if not scores:
        return None, 0
    return float(np.mean(scores)), len(scores)


def player_clock_summary(df_player: pd.DataFrame) -> pd.DataFrame:
    """Summarize raw vs expected blunder rate by clock bucket for a single player."""
    if df_player.empty:
        return pd.DataFrame()
    labels = ["0–5 sn", "5–10 sn", "10–20 sn", "20–30 sn", "30–60 sn", "60–120 sn", "120+ sn"]
    temp = df_player.copy()
    temp["clock_label"] = pd.cut(temp["clock"], CLOCK_BINS, right=False, labels=labels)
    grouped = (
        temp.groupby("clock_label", observed=True)
        .agg(
            moves=("blunder", "count"),
            games=("game_id", "nunique"),
            raw_blunder=("blunder", "mean"),
            expected=("difficulty", "mean"),
            excess=("excess", "mean"),
            avg_cpl=("cpl", "mean"),
            avg_spent=("spent", "mean"),
        )
        .reset_index()
    )
    return grouped


def player_report(df: pd.DataFrame, name: str, easy_q: float, hard_q: float):
    p = df[df.player.str.lower() == name.lower()].copy()
    if p.empty:
        return None
    share = p.spent / (p.clock + p.inc).clip(lower=1)
    long_, fast = share > share.quantile(0.8), share < share.quantile(0.4)
    cols = ["source", "game_id", "move_number", "move_san", "clock", "spent", "difficulty", "loss", "cpl", "time_control"]
    wasted = p[long_ & (p.difficulty <= easy_q)].nlargest(10, "spent")[cols].assign(
        type="overthinking easy position"
    )
    rushed = p[fast & (p.difficulty >= hard_q) & (p.blunder == 1) & (p.clock > 30)].nlargest(10, "loss")[cols].assign(
        type="rushing difficult position"
    )
    return pd.concat([wasted, rushed], ignore_index=True)


def main():
    t_total = time.perf_counter()
    ap = argparse.ArgumentParser(description="Optimized Chess Time Economy Analysis Engine")
    ap.add_argument("pgn", nargs="?", help="Local PGN(.gz) file path")
    ap.add_argument("--source", choices=["file", "archive", "user", "chesscom", "hybrid"], default="file")
    ap.add_argument("--player", help="Player username")
    ap.add_argument("--chesscom-player", default="hikaru")
    ap.add_argument("--chesscom-games", type=int, default=40)
    ap.add_argument("--sf-depth", type=int, default=10)
    ap.add_argument("--sf-nodes", type=int, default=None)
    ap.add_argument("--workers", type=int, default=None, help="Number of parallel Stockfish workers")
    ap.add_argument("--months", type=int, default=2)
    ap.add_argument("--target-games", type=int, default=3000)
    ap.add_argument("--max-games", type=int)
    ap.add_argument("--model-path", default=None, help="Saved LightGBM model file (.txt)")
    ap.add_argument("--train-model", action="store_true", help="Retrain the model and save it to --model-path")
    ap.add_argument("--cache", default="cache/cache.sqlite", help="SQLite game_id cache path")
    ap.add_argument("--github-user", default=None, help="Your GitHub username for the HTTP User-Agent header")
    ap.add_argument("--output", default="output")
    a = ap.parse_args()
    gh_user = resolve_github_user(a.github_user)
    if a.source in ("archive", "user", "chesscom", "hybrid"):
        print(f"[CONFIG] User-Agent: {build_user_agent(gh_user)}")

    os.makedirs(a.output, exist_ok=True)
    timings: dict = {"fetch": {}}
    pgn_path = a.pgn

    # 1. Data fetching / cache / parallel Stockfish
    t_fetch = time.perf_counter()
    if a.source == "archive":
        pgn_path = os.path.join(a.output, "lichess_archive.pgn")
        timings["fetch"] = fetch_from_archive_stream(target_games=a.target_games, output_path=pgn_path, github_user=gh_user)
    elif a.source == "user":
        if not a.player:
            raise SystemExit("Error: --player must be specified for --source user.")
        pgn_path = os.path.join(a.output, f"{a.player}.pgn")
        timings["fetch"] = fetch_from_user_api(a.player, a.target_games, pgn_path, github_user=gh_user)
    elif a.source == "chesscom":
        if not a.player:
            raise SystemExit("Error: --player must be specified for --source chesscom.")
        pgn_path = os.path.join(a.output, f"chesscom_{a.player}.pgn")
        timings["fetch"] = fetch_from_chesscom_api(
            a.player,
            a.target_games,
            pgn_path,
            months=a.months,
            stockfish_depth=a.sf_depth,
            stockfish_nodes=a.sf_nodes,
            workers=a.workers,
            cache_path=a.cache,
            github_user=gh_user,
        )
    elif a.source == "hybrid":
        pgn_path = os.path.join(a.output, "hybrid_games.pgn")
        f1 = fetch_from_archive_stream(target_games=a.target_games, output_path=pgn_path, github_user=gh_user)
        f2 = fetch_from_chesscom_api(
            a.chesscom_player,
            a.chesscom_games,
            pgn_path,
            months=a.months,
            stockfish_depth=a.sf_depth,
            stockfish_nodes=a.sf_nodes,
            workers=a.workers,
            cache_path=a.cache,
            append=True,
            github_user=gh_user,
        )
        timings["fetch"] = {"lichess": f1, "chesscom": f2}
    elif not pgn_path:
        raise SystemExit("Error: Specify a local PGN file path or --source.")
    timings["fetch_total_sec"] = round(time.perf_counter() - t_fetch, 3)

    # 2. PGN -> DataFrame parse
    t_parse = time.perf_counter()
    df = parse(pgn_path, a.max_games)
    timings["pgn_parse_sec"] = round(time.perf_counter() - t_parse, 3)
    if df.empty:
        raise SystemExit("Insufficient data: 0 moves.")

    # 3. Difficulty model (load from disk if available, otherwise train)
    t_model = time.perf_counter()
    use_saved = bool(a.model_path and os.path.exists(a.model_path) and not a.train_model)
    if use_saved:
        df, metrics, model_meta = predict_with_saved_model(df, a.model_path)
        timings["model_mode"] = "loaded_from_disk"
        timings["model_meta"] = model_meta
    else:
        df, feat_imp, metrics = train_and_save_difficulty(df, model_path=a.model_path)
        feat_imp.to_csv(f"{a.output}/feature_importances.csv", index=False)
        timings["model_mode"] = "trained_5fold_cv"
    timings["model_sec"] = round(time.perf_counter() - t_model, 3)

    # 4. Statistics & Outputs
    t_stats = time.perf_counter()
    df.drop(columns="clock_bin").to_parquet(f"{a.output}/moves.parquet", index=False)
    t = pressure_table(df)
    if not t.empty:
        t.to_csv(f"{a.output}/pressure_table.csv", index=False)
        thresholds(t, min_effect=MIN_EFFECT).to_csv(f"{a.output}/thresholds.csv", index=False)
    al = allocation_skill(df)
    if not al.empty:
        al.to_csv(f"{a.output}/allocation_skill.csv", index=False)

    if a.player:
        rep = player_report(df, a.player, metrics["easy_q"], metrics["hard_q"])
        if rep is not None:
            rep.to_csv(f"{a.output}/player_report.csv", index=False)
    timings["stats_io_sec"] = round(time.perf_counter() - t_stats, 3)
    timings["total_sec"] = round(time.perf_counter() - t_total, 3)
    timings["moves"] = int(len(df))
    timings["games"] = int(df.game_id.nunique())
    timings["metrics"] = {k: (round(v, 4) if isinstance(v, float) and not math.isnan(v) else v) for k, v in metrics.items()}

    with open(f"{a.output}/timing_report.json", "w", encoding="utf-8") as f:
        json.dump(timings, f, indent=2, ensure_ascii=False)

    print(f"Completed: {len(df)} moves, {df.game_id.nunique()} games | Model mode: {timings['model_mode']}")
    print(
        f"Timings -> Total: {timings['total_sec']:.2f}s | Fetch/SF: {timings['fetch_total_sec']:.2f}s | "
        f"Parse: {timings['pgn_parse_sec']:.2f}s | Model: {timings['model_sec']:.2f}s | "
        f"Stats/IO: {timings['stats_io_sec']:.2f}s"
    )
    print(f"Metrics -> ROC-AUC: {metrics['roc_auc']:.3f}, PR-AUC: {metrics['pr_auc']:.3f}, Brier: {metrics['brier']:.4f}")
    if not al.empty:
        print("\n--- ALLOCATION SKILL ---")
        print(al.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
