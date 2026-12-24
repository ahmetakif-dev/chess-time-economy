# Chess Time Economy (Streamlit & CLI Edition)

Difficulty-adjusted time pressure, time allocation (**Allocation Skill**), and blunder analysis engine for **Lichess** and **Chess.com** games.

## Project Structure

```text
chess-time-economy/
├── .streamlit/
│   └── config.toml           # Clean light theme & quiet logging (no terminal noise)
├── app.py                    # Turkish Streamlit web UI (zero terminal output)
├── fetch_data.py             # Lichess & Chess.com fetcher, SQLite cache, parallel Stockfish
├── time_economy.py           # Core analysis engine, model save/load, and CLI profiler
├── requirements.txt
├── cache/
│   ├── difficulty_model.txt           # Pre-trained LightGBM model (~695 KB)
│   └── difficulty_model.txt.meta.json # Model metrics and difficulty quantile thresholds
└── sample_outputs/           # Pre-computed sample reports for instant preview
```

## Installation

```bash
pip install -r requirements.txt
```

Because Chess.com PGNs do not include `[%eval]` tags, a local **Stockfish** binary is required when analyzing Chess.com games:
- **Windows:** `winget install Stockfish.Stockfish` (or download and add to `PATH`)
- **macOS:** `brew install stockfish`
- **Ubuntu/Debian:** `sudo apt-get install stockfish`

## Streamlit Arayüzünü Çalıştırma (Önerilen)

```bash
streamlit run app.py
```

Arayüz açıldığında sol menüden **Lichess** veya **Chess.com** seçip kullanıcı adınızı yazmanız ve **Analizi Başlat** düğmesine tıklamanız yeterlidir. Tüm veri çekme, Stockfish analizi, grafikler, tıklanabilir oyun bağlantıları ve CSV indirmeleri doğrudan tarayıcıda görüntülenir; terminal çıktısı üretilmez.

İsterseniz kullanıcı adı girmeden önce **Örnek Raporu İncele** düğmesiyle örnek çıktıları önizleyebilirsiniz.

## CLI Usage (Optional)

The original command-line interface remains available:

```bash
# Single Lichess player
python time_economy.py --source user --player TheButcher001 --target-games 100 \
  --model-path cache/difficulty_model.txt --output results_lichess

# Single Chess.com player (requires Stockfish)
python time_economy.py --source chesscom --player Hikaru --target-games 40 \
  --workers 4 --cache cache/cache.sqlite --model-path cache/difficulty_model.txt \
  --output results_hikaru
```

## License

MIT License — see [LICENSE](LICENSE).
