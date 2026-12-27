# Chess Time Economy

Difficulty-adjusted time pressure, time allocation (**Allocation Skill**), and blunder analysis engine for **Lichess** and **Chess.com** games — powered by a **static HTML/CSS/JS frontend** (GitHub Pages) and a lightweight **FastAPI + Stockfish backend** (Docker), with full **EN / TR** support.

> **Live Frontend:** https://ahmetakif-dev.github.io/chess-time-economy/
> **API Health:** https://chess-time-economy-api.onrender.com/health
> **How It Works (v2):** Games are fetched directly in your browser (using your own IP to avoid shared-IP `429` rate limits). **Chess.com PGNs** are evaluated right inside the browser using parallel **Stockfish 19 Lite (`single`) WASM** Web Workers with **4-field FEN deduplication**, **IndexedDB caching**, and forced-move shortcuts — keeping Render Free Tier strictly for LightGBM difficulty scoring & stats (with automatic server Stockfish fallback). *(The legacy Streamlit app `app.py` is kept as backup.)*

<img width="512" height="253" alt="image" src="https://github.com/user-attachments/assets/adfcb794-3cda-4e9f-b496-98222a6b30a5" />
<img width="512" height="253" alt="image" src="https://github.com/user-attachments/assets/87c4d914-e2ba-4a8a-b597-fe03063169fd" />
<img width="512" height="253" alt="image" src="https://github.com/user-attachments/assets/86e15f2e-202c-4639-bc6e-189e45257aec" />
<img width="512" height="253" alt="image" src="https://github.com/user-attachments/assets/f9f841e7-cbdd-4f87-b6d7-9f46db00acd9" />



## Features & UX

- **In-Browser Stockfish 19 Lite WASM (v2):** Single-threaded `stockfish-19-lite-single` Web Workers run natively on GitHub Pages (no `COOP/COEP` headers required) with **IndexedDB FEN caching** and live `%` progress bar.
- **Bilingual UI (TR / EN):** Switch languages live from the header toggle (`localStorage` persisted) without re-fetching games or re-running Stockfish.
- **Browser-Side PGN Fetching:** Lichess (`40–150` games) and Chess.com (`20–100` games) games download directly in the visitor's browser with custom gradient range sliders and an animated platform toggle.
- **Figurine Algebraic Notation:** Critical move tables display language-neutral chess piece glyphs (`♔`, `♕`, `♖`, `♗`, `♘`, promotions `=♕`) with hover tooltips preserving the original SAN text.
- **Live Loading Feedback:** Animated spinner, shimmer/determinate progress bar, and rotating chess-themed waiting messages in both Turkish and English.
- **One-Click Summary Copy:** Shareable **Copy Summary / Özeti Kopyala** button inside the results bar copies KPIs and the live link to the clipboard.
- **3 Focused Tabs & 5 KPI Cards:**
  - **KPIs:** Games / Moves, Blunder Rate, Average Error Cost (`CPL`), Allocation Skill, and Riskiest Clock Range (matching the rounded chart peak consistently).
  - **Time Pressure:** Actual vs. expected blunder rate curve and excess blunder bar chart.
  - **Critical Moves:** Compact 4-column tables (*Move, Time Spent, Difficulty pill badge, Game link*) for rushed difficult positions and overthought easy positions.
  - **Error & Time Breakdown:** Error category doughnut chart and average error cost by game phase.
- **Hardened API (`api/main.py`):** Restricted CORS (`ALLOWED_ORIGINS`), 2 MB max PGN payload limit (`413`), thread-safe sliding-window per-IP rate limiting (`429`), and Stockfish concurrency control.

## Why This Exists

Standard chess site analyses tell you *that* you blundered, not *why*. This project separates **position difficulty** from **clock pressure** using a clock-blind **LightGBM** model trained on 8,000+ real Lichess games (`ROC-AUC: 0.812`, `PR-AUC: 0.248`, `Brier: 0.0664`):

- **Excess Error** = `actual blunder rate − expected error from position difficulty` (separates real time trouble from objectively hard positions).
- **Win-Probability Loss** instead of raw centipawn loss (losing 200 cp in a `+9` position is not equal to losing 200 cp in an equal game).
- **Allocation Skill** = partial rank correlation between thinking time and position difficulty while holding remaining clock constant.
- **Hybrid Lichess + Chess.com support** with automatic `[%eval]` annotation for Chess.com PGNs via parallel Stockfish, 4-field FEN cache, and forced-move / decided-position shortcuts.

## Key Findings (8,000+ Real Lichess Games)

- **Allocation Skill scales cleanly with rating:** In Blitz, partial correlation climbs steadily from **0.206** (800 Elo) to **0.313** (2200+ Elo); in Rapid+ from **0.165** (800) to **0.295** (2000).
- **Equal positions hurt Black harder under time trouble (`< 20s`):** When `win_before` is in `35%–65%` (identical expected difficulty of **11.8%**), Black blunders **19.1%** (`+7.4` pp excess) vs White **15.7%** (`+3.9` pp excess).
- **Long thinks in 3+0 Blitz don't protect against blunders:** Moving from `1–3s` (`5.1%` blunder, avg. CPL `61.8`) to `25s+` (`18.7%` blunder, avg. CPL `167.7`), excess error jumps to **`+8.5` pp** even though modeled difficulty plateaus near `10%–11%`.
- **Opening breakout depth shifts with Elo:** First `≥ 8s` think moves from median move **7** (`<1500`) to move **9** (`1500–1900`) to move **11** (`1900+`).
- **8,000 training games hit saturation:** On a fixed 2,800-game hold-out test set (`172,324` moves), `8k` (`ROC-AUC 0.8137`), `12k` (`0.8145`), and `16k` (`0.8145`) plateau within `0.0008` AUC (`Spearman r = 0.9960` between `8k` and `16k`).


## Engineering & Performance

Single-player analysis was optimized with **three lossless changes** (`0.0000%` prediction drift, `max_abs_diff = 0.0` across all 486,086 moves and cold/warm caches):

| Stage (40 Chess.com Games) | Baseline | Cold Cache (2-Worker SF + Saved Model) | Warm Cache (40/40 Hit) |
|---|---:|---:|---:|
| **API Fetch** | ~2–3 s | 0.94 s | 0.47 s |
| **Stockfish (`depth=10`)** | 42.60 s (serial) | 22.52 s (parallel) | 0.00 s |
| **PGN → DataFrame Parse** | ~125 s *(8k ref.)* | 0.71 s | 0.70 s |
| **LightGBM Model** | ~19.65 s *(5-fold CV)* | 0.08 s *(loaded)* | 0.05 s *(loaded)* |
| **Stats & IO** | ~9.06 s | 0.09 s | 0.11 s |
| **Total** | **~208.6 s** | **24.49 s (~8.5× faster)** | **1.46 s (~143× faster)** |

Total cache footprint is under **1 MB** (`cache/difficulty_model.txt`: `695 KB`, SQLite cache for 40 games: `208 KB`).

### Live Chess.com Benchmark (`v1` Render Free vs. `v2` Browser WASM)

| Engine Mode | Sample | Games | Total Time | Server Stockfish Load |
|---|---|---:|---:|---|
| **v1 · Render Free (`0.1 vCPU`, `depth=7`)** | `Konavets` *(cold)* | 30 | `94.94 s` | `78.29 s` CPU on server |
| **v2 · Browser WASM (`stockfish-19-lite-single`)** | **Daniil Dubov** *(parallel workers)* | **40** | **`~12 s`** | **`0 s`** *(runs on client)* |

*(Repeat analyses and expanding game ranges get even faster via client-side **IndexedDB** caching keyed by `depth + 4-field FEN`.)*


## Project Structure

```text
chess-time-economy/
├── .github/workflows/
│   ├── ci.yml                # Syntax checks (incl. api/main.py) + pytest smoke tests
│   └── pages.yml             # Auto-deploys frontend/ to GitHub Pages
├── api/
│   ├── main.py               # FastAPI bridge (CORS, payload cap, rate limit, Stockfish lock)
│   └── requirements.txt      # Lightweight backend dependencies
├── frontend/
│   ├── index.html            # Bilingual SPA layout, loading bar, copy button, footer
│   ├── style.css             # Dark indigo glass UI, custom sliders, badges, animations
│   ├── app.js                # Browser PGN fetcher, Chart.js views, TR/EN, figurines, summary copy
│   ├── wasm_eval.js          # Parallel Stockfish 19 Lite WASM worker pool + IndexedDB FEN cache
│   └── vendor/               # stockfish-19-lite-single.js + .wasm (~1.85 MB, no COOP/COEP)
├── cache/
│   ├── difficulty_model.txt           # Pre-trained LightGBM model (695 KB)
│   └── difficulty_model.txt.meta.json # Model metrics and difficulty quantile thresholds
├── tests/
│   └── test_smoke.py         # Core engine + FastAPI /health & validation smoke tests
├── sample_outputs/           # Pre-computed sample reports and README visuals
├── fetch_data.py             # Lichess & Chess.com fetcher, SQLite game + FEN cache, Stockfish
├── time_economy.py           # Core analysis engine, model save/load, CLI profiler
├── Dockerfile                # Slim Python 3.11 + Stockfish + libgomp1 container for the API
├── .dockerignore
├── app.py                    # Legacy Streamlit UI (kept as backup)
├── requirements.txt          # Full environment dependencies (incl. Streamlit)
└── baslat.bat                # Legacy Windows launcher for Streamlit
```

## Quick Start

### Hybrid Web App (Recommended — Local)

Start the FastAPI backend from the repo root:

```bash
pip install -r api/requirements.txt
python -m uvicorn api.main:app --port 8001
```

In a second terminal, serve `frontend/`:

```bash
cd frontend
python -m http.server 8000
```

Open localhost port `8000` in your browser. On `localhost` / `127.0.0.1`, the frontend automatically targets `:8001/analyze`. For production hosting, set `PROD_API_URL` in `frontend/app.js` (or `window.CTE_API_URL` in HTML) and configure `ALLOWED_ORIGINS` on the backend.

### Docker Backend (Production)

```bash
docker build -t chess-time-economy-api .
docker run -p 8001:8001 -e ALLOWED_ORIGINS="<your-frontend-origin>" chess-time-economy-api
```

### Legacy Streamlit App & CLI

```bash
# Legacy Streamlit UI
pip install -r requirements.txt
streamlit run app.py

# CLI — Single Lichess player
python time_economy.py --source user --player TheButcher001 --target-games 100 \
  --model-path cache/difficulty_model.txt --output results_lichess

# CLI — Single Chess.com player (requires Stockfish)
python time_economy.py --source chesscom --player Hikaru --target-games 40 \
  --workers 4 --cache cache/cache.sqlite --model-path cache/difficulty_model.txt \
  --output results_hikaru
```

- **Stockfish installation:** `winget install Stockfish.Stockfish` (Windows), `brew install stockfish` (macOS), or `sudo apt-get install stockfish` (Linux). Included automatically in the `Dockerfile`.

## Tests & CI

```bash
python -m py_compile app.py fetch_data.py time_economy.py api/main.py
python -m pytest -q
```

`tests/test_smoke.py` verifies `win_pct`/`eval_cp`, error categorization, `game_phase`, username validation, Chess.com PGN parsing, pre-trained LightGBM loading, and FastAPI `/health`, invalid username (`400`), and oversized PGN (`413`) checks (when `fastapi` and `httpx` are installed).

## Türkçe Özet

Bu proje, Lichess ve Chess.com oyunlarındaki zaman baskısını pozisyon zorluğundan arındırarak ölçer. **v2** mimarisinde oyunlar **doğrudan tarayıcıdan** indirilir; **Chess.com** pozisyonları ise sunucuyu yormadan doğrudan tarayıcıda çalışan paralel **Stockfish 19 Lite (`single`) WASM** işçileri ve **IndexedDB** önbelleği ile değerlendirilir. Sunucu tarafı (FastAPI + LightGBM) ağırlıklı olarak zorluk modeli ve istatistikleri hesaplar (gerekirse yedek Stockfish olarak da devreye girer).

- **Öne çıkanlar:** Tarayıcı içi Stockfish WASM + IndexedDB önbellek (40 oyun **~12 sn**), **TR/EN** canlı dil değişimi, taş sembollü notasyon (`♔`, `♕`, `♖`, `♗`, `♘`), tek tıkla özet kopyalama butonu, esprili canlı bekleme mesajları, 5 özet KPI kartı, 3 sekmeli Chart.js raporları ve API güvenlik sertleştirmesi (CORS, 2 MB sınır, IP hız sınırı).
- **Oyun sınırları:** Lichess `40–150` oyun, Chess.com `20–100` oyun (5'li aralıklarla).
- **Dağıtım:** Statik `frontend/` klasörü GitHub Pages (`pages.yml`) üzerinden otomatik yayınlanır; backend ise `Dockerfile` ile herhangi bir container sunucusunda çalışır. Eski Streamlit sürümü (`app.py`) yedek olarak korunmaktadır.

## Disclaimer & Limitations

- Unofficial tool — not affiliated with **Lichess** or **Chess.com**.
- Findings are observational correlations rather than strict causal proofs.
- Difficulty features are intentionally lightweight (no `multipv` gap or tactical motif detectors yet).

## License

MIT License — see [LICENSE](LICENSE).
