# Chess Time Economy

Difficulty-adjusted time pressure, time allocation (**Allocation Skill**), and blunder analysis engine for **Lichess** and **Chess.com** games — available as a bilingual (**EN / TR**) **Streamlit** web app and CLI.

> **Live Demo:** _Add your Streamlit Community Cloud URL here after deploying._  
> **Quick Preview:** Works directly with any **Lichess** username; **Chess.com** games are evaluated on the fly using **Stockfish** via `packages.txt`.

![Pipeline Input and Output Overview](sample_outputs/input_output_example.png)

## Why This Exists

Standard chess site analyses tell you *that* you blundered, not *why*. This project separates **position difficulty** from **clock pressure** using a clock-blind **LightGBM** model trained on 8,000+ real Lichess games (`ROC-AUC: 0.812`, `PR-AUC: 0.248`, `Brier: 0.0664`):

- **Excess Error** = `actual blunder rate − expected error from position difficulty` (separates real time trouble from objectively hard positions).
- **Win-Probability Loss** instead of raw centipawn loss (losing 200 cp in a `+9` position is not equal to losing 200 cp in an equal game).
- **Allocation Skill** = partial rank correlation between thinking time and position difficulty while holding remaining clock constant.
- **Hybrid Lichess + Chess.com support** with automatic `[%eval]` annotation for Chess.com PGNs via parallel Stockfish.

## Key Findings (8,000+ Real Lichess Games)

- **Allocation Skill scales cleanly with rating:** In Blitz, partial correlation climbs steadily from **0.206** (800 Elo) to **0.313** (2200+ Elo); in Rapid+ from **0.165** (800) to **0.295** (2000).
- **Equal positions hurt Black harder under time trouble (`< 20s`):** When `win_before` is in `35%–65%` (identical expected difficulty of **11.8%**), Black blunders **19.1%** (`+7.4` pp excess) vs White **15.7%** (`+3.9` pp excess).
- **Long thinks in 3+0 Blitz don't protect against blunders:** Moving from `1–3s` (`5.1%` blunder, avg. CPL `61.8`) to `25s+` (`18.7%` blunder, avg. CPL `167.7`), excess error jumps to **`+8.5` pp** even though modeled difficulty plateaus near `10%–11%`.
- **Opening breakout depth shifts with Elo:** First `≥ 8s` think moves from median move **7** (`<1500`) to move **9** (`1500–1900`) to move **11** (`1900+`).
- **8,000 training games hit saturation:** On a fixed 2,800-game hold-out test set (`172,324` moves), `8k` (`ROC-AUC 0.8137`), `12k` (`0.8145`), and `16k` (`0.8145`) plateau within `0.0008` AUC (`Spearman r = 0.9960` between `8k` and `16k`).

![Difficulty-Adjusted Time Pressure Curve](sample_outputs/pressure_curve.png)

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

![Runtime Breakdown](sample_outputs/runtime_breakdown.png)

## Project Structure

```text
chess-time-economy/
├── .streamlit/
│   └── config.toml           # Clean light theme & quiet logging
├── app.py                    # Bilingual (EN/TR) Streamlit web UI
├── fetch_data.py             # Lichess & Chess.com fetcher, SQLite cache, parallel Stockfish
├── time_economy.py           # Core analysis engine, model save/load, CLI profiler
├── packages.txt              # Installs Stockfish automatically on Streamlit Cloud
├── requirements.txt
├── baslat.bat                # One-click Windows launcher (.venv setup + run)
├── cache/
│   ├── difficulty_model.txt           # Pre-trained LightGBM model (695 KB)
│   └── difficulty_model.txt.meta.json # Model metrics and difficulty quantile thresholds
└── sample_outputs/           # Pre-computed sample reports and README visuals
```

## Quick Start

### Streamlit Web App (Recommended)

```bash
pip install -r requirements.txt
streamlit run app.py
```

- **Windows one-click:** Double-click `baslat.bat` (creates `.venv` once, installs dependencies, opens the app in your browser).
- **Chess.com note:** Requires a local **Stockfish** binary (`winget install Stockfish.Stockfish`, `brew install stockfish`, or `sudo apt-get install stockfish`). Lichess works out of the box.

### CLI Usage

```bash
# Single Lichess player
python time_economy.py --source user --player TheButcher001 --target-games 100 \
  --model-path cache/difficulty_model.txt --output results_lichess

# Single Chess.com player (requires Stockfish)
python time_economy.py --source chesscom --player Hikaru --target-games 40 \
  --workers 4 --cache cache/cache.sqlite --model-path cache/difficulty_model.txt \
  --output results_hikaru
```

## Türkçe Özet

Bu proje, Lichess ve Chess.com oyunlarındaki zaman baskısını pozisyon zorluğundan arındırarak ölçer. Standart motorlardan farklı olarak hatanın *zor pozisyondan* mı yoksa *saat baskısından* mı kaynaklandığını **fazla hata** metriğiyle ayırır, sürenin doğru yerlere harcanıp harcanmadığını **Zaman İsabeti** ile puanlar ve **TR/EN** Streamlit arayüzü üzerinden kişisel gelişim raporu sunar.

- **Kurulum / Çalıştırma:** Windows'ta `baslat.bat` dosyasına çift tıklamak yeterlidir; diğer sistemlerde `pip install -r requirements.txt && streamlit run app.py`.
- **Bulut notu:** Streamlit Community Cloud üzerinde `packages.txt` sayesinde Stockfish otomatik kurulur. Ücretsiz sunucu limitleri nedeniyle Chess.com analizlerinde maç sayısını **10–20** aralığında tutmak önerilir.

## Limitations

- Findings are observational correlations rather than strict causal proofs.
- Difficulty features are intentionally lightweight (no `multipv` gap or tactical motif detectors yet).
- Chess.com free-tier cloud runs are CPU/RAM-constrained compared to Lichess API games.

## License

MIT License — see [LICENSE](LICENSE).
