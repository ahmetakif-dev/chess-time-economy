"""Fast, offline smoke tests for the Chess Time Economy CI pipeline."""
import os
import tempfile

import chess.engine
import pandas as pd
import pytest

from fetch_data import validate_username
from time_economy import (
    FEATURES,
    error_category_from_cpl,
    eval_cp,
    game_phase,
    load_model_bundle,
    parse,
    win_pct,
)

SAMPLE_PGN = """[Event "Live Chess"]
[Site "Chess.com"]
[Date "2026.12.20"]
[White "PlayerOne"]
[Black "PlayerTwo"]
[Result "1-0"]
[WhiteElo "1800"]
[BlackElo "1820"]
[TimeControl "300"]
[ECO "B50"]
[Link "https://www.chess.com/game/live/12345"]

1. e4 {[%clk 0:04:58.0] [%eval 0.25]} 1... c5 {[%clk 0:04:59.0] [%eval 0.30]}
2. Nf3 {[%clk 0:04:55.0] [%eval 0.28]} 2... d6 {[%clk 0:04:56.0] [%eval 0.35]}
3. d4 {[%clk 0:04:50.0] [%eval 0.32]} 3... cxd4 {[%clk 0:04:52.0] [%eval 0.40]}
4. Nxd4 {[%clk 0:04:48.0] [%eval 0.35]} 4... Nf6 {[%clk 0:04:49.0] [%eval 0.30]}
5. Nc3 {[%clk 0:04:44.0] [%eval 0.32]} 5... a6 {[%clk 0:04:45.0] [%eval 0.40]} 1-0
"""


def test_win_pct_and_eval_cp():
    equal = chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE)
    assert abs(win_pct(equal) - 50.0) < 0.01
    assert eval_cp(equal, chess.WHITE) == 0.0

    plus_two = chess.engine.PovScore(chess.engine.Cp(200), chess.WHITE)
    assert win_pct(plus_two) > 65.0
    assert eval_cp(plus_two, chess.BLACK) == -200.0


def test_error_category_and_game_phase():
    assert error_category_from_cpl(10) == "Best/Good"
    assert error_category_from_cpl(60) == "Inaccuracy"
    assert error_category_from_cpl(150) == "Mistake"
    assert error_category_from_cpl(250) == "Blunder"
    assert game_phase(5, 60) == "opening"
    assert game_phase(20, 40) == "middlegame"
    assert game_phase(45, 10) == "endgame"


def test_validate_username():
    assert validate_username(" TheButcher001 ") == "TheButcher001"
    assert validate_username("1FischerwasRight") == "1FischerwasRight"
    for bad in ("a", "../../etc/passwd", "bad user", "name;rm -rf"):
        with pytest.raises(ValueError):
            validate_username(bad)


def test_parse_chesscom_timecontrol_and_source():
    with tempfile.NamedTemporaryFile("w", suffix=".pgn", delete=False, encoding="utf-8") as f:
        f.write(SAMPLE_PGN)
        path = f.name
    try:
        df = parse(path)
        assert not df.empty
        assert set(["game_id", "source", "clock", "spent", "cpl", "error_category", "opening_eco"]).issubset(df.columns)
        assert (df["source"] == "chess.com").all()
        assert (df["base"] == 300).all()
        assert (df["inc"] == 0).all()
    finally:
        os.remove(path)


def test_pretrained_model_loads_and_predicts():
    model_path = os.path.join("cache", "difficulty_model.txt")
    assert os.path.exists(model_path), "Pretrained model cache/difficulty_model.txt must be tracked in Git."
    booster, meta = load_model_bundle(model_path)
    sample = pd.DataFrame([{feat: 1.0 for feat in FEATURES}])
    pred = booster.predict(sample)
    assert len(pred) == 1
    assert 0.0 <= float(pred[0]) <= 1.0
    assert meta.get("features") == FEATURES


def test_api_health_and_validation():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    import api.main as api_main

    client = TestClient(api_main.app)
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body.get("status") == "ok"
    assert body.get("model_exists") is True

    # Invalid username should be rejected with 400
    bad_user = client.post("/analyze", json={"username": "../bad", "pgn": SAMPLE_PGN})
    assert bad_user.status_code == 400

    # Oversized PGN payload should be rejected with 413
    huge = client.post("/analyze", json={"username": "PlayerOne", "pgn": "x" * (api_main.MAX_PGN_CHARS + 10)})
    assert huge.status_code == 413
