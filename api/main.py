"""Minimal FastAPI bridge for the existing time_economy.py + fetch_data.py engine.
Frontend fetches raw PGNs directly from the user's browser/IP and POSTs them here.
Lichess PGNs (with [%eval]) are analyzed directly; Chess.com PGNs are evaluated via
annotate_pgn_with_stockfish (with SQLite game + FEN cache and parallel workers).
"""
import math
import os
import sys
import tempfile
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fetch_data import annotate_pgn_with_stockfish, find_stockfish, validate_username  # noqa: E402
from time_economy import (  # noqa: E402
    MIN_EFFECT,
    parse,
    player_allocation_score,
    player_clock_summary,
    player_report,
    predict_with_saved_model,
    pressure_table,
    thresholds,
)

MODEL_PATH = ROOT / "cache" / "difficulty_model.txt"
CACHE_DB_PATH = ROOT / "cache" / "cache.sqlite"
MAX_PGN_CHARS = 2_000_000  # ~2 MB (150 oyun için fazlasıyla yeterli)
RATE_LIMIT_MAX_REQ = int(os.getenv("RATE_LIMIT_MAX_REQ", "12"))
RATE_LIMIT_WINDOW_SEC = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))

_stockfish_lock = threading.Semaphore(1)
_rate_lock = threading.Lock()
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)

# CORS: Üretimde ALLOWED_ORIGINS env değişkeni (virgülle ayrılmış) kullanılır; yerelde localhost/127.0.0.1 açıktır.
_env_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]

app = FastAPI(title="Chess Time Economy API", version="0.4.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_env_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$" if not _env_origins else None,
    allow_credentials=False,
    allow_methods=["POST", "GET", "OPTIONS"],
    allow_headers=["Content-Type"],
)


def _check_rate_limit(client_ip: str) -> None:
    """Thread-safe sliding window rate limit per client IP."""
    now = time.monotonic()
    with _rate_lock:
        q = _rate_buckets[client_ip]
        while q and now - q[0] >= RATE_LIMIT_WINDOW_SEC:
            q.popleft()
        if len(q) >= RATE_LIMIT_MAX_REQ:
            raise HTTPException(
                status_code=429,
                detail="Çok fazla analiz isteği gönderildi. Lütfen kısa süre bekleyip tekrar deneyin.",
            )
        q.append(now)


class AnalyzeRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=32)
    pgn: str = Field(..., min_length=20)
    platform: str = Field(default="lichess")
    max_games: int = Field(default=40, ge=5, le=150)
    stockfish_depth: int = Field(default=10, ge=6, le=16)


def _clean_records(records: list[dict]) -> list[dict]:
    """Replace NaN/Inf floats with None so JSON serialization never fails."""
    cleaned = []
    for row in records:
        out = {}
        for k, v in row.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                out[k] = None
            else:
                out[k] = v
        cleaned.append(out)
    return cleaned


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_exists": MODEL_PATH.exists(),
        "stockfish_found": find_stockfish() is not None,
    }


@app.post("/analyze")
def analyze(req: AnalyzeRequest, request: Request):
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    client_ip = forwarded or (request.client.host if request.client else "unknown")
    _check_rate_limit(client_ip)

    if len(req.pgn) > MAX_PGN_CHARS:
        raise HTTPException(status_code=413, detail="PGN verisi çok büyük (en fazla 2 MB kabul edilir).")

    try:
        username = validate_username(req.username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not MODEL_PATH.exists():
        raise HTTPException(status_code=500, detail="Pretrained model cache/difficulty_model.txt not found.")

    stockfish_stats = None
    with tempfile.TemporaryDirectory(prefix="cte_api_") as tmpdir:
        pgn_path = os.path.join(tmpdir, "games.pgn")

        needs_stockfish = "[%eval " not in req.pgn
        if needs_stockfish:
            if not _stockfish_lock.acquire(blocking=True):
                raise HTTPException(status_code=503, detail="Stockfish şu anda meşgul, lütfen birkaç saniye sonra tekrar deneyin.")
            try:
                is_render = os.getenv("RENDER") == "true" or os.getenv("LOW_MEMORY_MODE") == "true"
                sf_res = annotate_pgn_with_stockfish(
                    raw_pgn_text=req.pgn,
                    output_path=pgn_path,
                    max_games=req.max_games,
                    stockfish_depth=min(req.stockfish_depth, 7) if is_render else req.stockfish_depth,
                    workers=1 if is_render else None,
                    move_time_limit=0.04 if is_render else 0.15,
                    cache_path=str(CACHE_DB_PATH),
                    verbose=False,
                    lang="tr",
                )
                stockfish_stats = {
                    "stockfish_sec": sf_res.get("stockfish_sec", 0.0),
                    "cache_hits": sf_res.get("cache_hits", 0),
                    "fen_cache_hits": sf_res.get("fen_cache_hits", 0),
                    "forced_skips": sf_res.get("forced_skips", 0),
                    "workers": sf_res.get("workers", 0),
                }
            except RuntimeError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            finally:
                _stockfish_lock.release()
        else:
            with open(pgn_path, "w", encoding="utf-8") as f:
                f.write(req.pgn)

        df = parse(pgn_path)
        if df.empty:
            raise HTTPException(
                status_code=422,
                detail="No valid games with both clock and evaluation data found. Please verify the selected platform and username.",
            )

        df, metrics, _ = predict_with_saved_model(df, str(MODEL_PATH))
        df_player = df[df["player"].str.lower() == username.lower()].copy()
        if df_player.empty:
            df_player = df.copy()

        # Eşik hesabını rakip hamlelerini karıştırmadan doğrudan oyuncunun kendi verisiyle yap
        pt = pressure_table(df_player)
        pt_low = pt[pt["clock_from"] < 30] if (not pt.empty and "clock_from" in pt.columns) else pt
        th = thresholds(pt, min_effect=MIN_EFFECT) if not pt.empty else None
        valid_th = th["threshold_sec"].dropna().tolist() if (th is not None and not th.empty) else []

        clock_sum = player_clock_summary(df_player)
        alloc_score, alloc_games = player_allocation_score(df_player)

        # Düşük sürede (<30 sn) belirgin erken sinyal kontrolü
        low_labels = {"0–5 sn", "5–10 sn", "10–20 sn", "20–30 sn"}
        watch_info = None
        if not valid_th and not clock_sum.empty:
            low_rows = clock_sum[clock_sum["clock_label"].astype(str).isin(low_labels)].copy()
            low_rows = low_rows[low_rows["moves"] >= 15]
            if not low_rows.empty:
                peak_row = low_rows.loc[low_rows["excess"].idxmax()]
                if float(peak_row["excess"]) >= 0.05:
                    watch_info = {
                        "label": str(peak_row["clock_label"]),
                        "excess_pp": round(float(peak_row["excess"]) * 100.0, 1),
                        "moves": int(peak_row["moves"]),
                    }

        if valid_th:
            threshold_status = "found"
        elif watch_info is not None:
            threshold_status = "watch"
        elif pt_low.empty:
            threshold_status = "low_data"
        else:
            threshold_status = "none"

        rep_df = player_report(df, username, metrics["easy_q"], metrics["hard_q"])
        report_records = _clean_records(rep_df.to_dict(orient="records")) if rep_df is not None and not rep_df.empty else []

        # Zorluk etiketlerini modelin kendi easy_q / hard_q eşikleriyle birebir uyumlu ata
        easy_q = float(metrics.get("easy_q", 0.05))
        hard_q = float(metrics.get("hard_q", 0.12))
        for rec in report_records:
            d = float(rec.get("difficulty") or 0.0)
            if rec.get("type") == "overthinking easy position":
                rec["difficulty_level"] = "very_easy" if d <= easy_q * 0.5 else "easy"
            else:
                rec["difficulty_level"] = "very_hard" if d >= max(hard_q * 1.6, hard_q + 0.08) else "hard"

        # Hata kategorisi dağılımı
        cat_order = ["Best/Good", "Inaccuracy", "Mistake", "Blunder"]
        error_counts = []
        total_moves = max(1, len(df_player))
        if "error_category" in df_player.columns:
            vc = df_player["error_category"].value_counts()
            for cat in cat_order:
                cnt = int(vc.get(cat, 0))
                error_counts.append({
                    "category": cat,
                    "count": cnt,
                    "pct": round(100.0 * cnt / total_moves, 1),
                })

        # Oyun aşamasına göre özet (time_economy.py sütun adı: game_phase)
        phase_col = "game_phase" if "game_phase" in df_player.columns else "phase"
        phase_order = ["opening", "middlegame", "endgame"]
        phase_summary = []
        if phase_col in df_player.columns:
            for ph in phase_order:
                sub = df_player[df_player[phase_col] == ph]
                if sub.empty:
                    continue
                phase_summary.append({
                    "phase": ph,
                    "moves": int(len(sub)),
                    "avg_cpl": round(float(sub["cpl"].mean()), 1),
                    "avg_spent": round(float(sub["spent"].mean()), 1),
                    "blunder_rate_pct": round(100.0 * float(sub["blunder"].mean()), 1),
                })

        return {
            "username": username,
            "games": int(df_player["game_id"].nunique()),
            "moves": int(len(df_player)),
            "avg_elo": int(round(df_player["elo"].mean())) if not df_player.empty else 0,
            "blunder_rate_pct": round(100.0 * float(df_player["blunder"].mean()), 2),
            "avg_cpl": round(float(df_player["cpl"].mean()), 1),
            "allocation_skill": round(alloc_score, 3) if alloc_score is not None else None,
            "allocation_games": alloc_games,
            "threshold_sec": int(max(valid_th)) if valid_th else None,
            "threshold_status": threshold_status,
            "threshold_watch": watch_info,
            "clock_summary": _clean_records(clock_sum.to_dict(orient="records")),
            "report": report_records,
            "error_counts": error_counts,
            "phase_summary": phase_summary,
            "stockfish_stats": stockfish_stats,
            "metrics": {k: (float(v) if isinstance(v, (int, float)) else None) for k, v in metrics.items()},
        }
