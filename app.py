"""Chess Time Economy / Satranç Zaman Ekonomisi — Bilingual (TR/EN) Streamlit UI.

Users enter their Lichess or Chess.com username; fetching, optional parallel
Stockfish evaluation (Chess.com), LightGBM difficulty prediction, and visual
reporting run entirely in the browser with zero terminal output.
"""
from __future__ import annotations

import json
import math
import os
import pickle
import tempfile
import threading
import time
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import requests
import streamlit as st

from fetch_data import (
    fetch_from_chesscom_api,
    fetch_from_user_api,
    find_stockfish,
)
from time_economy import (
    MIN_EFFECT,
    allocation_skill,
    parse,
    player_allocation_score,
    player_clock_summary,
    player_report,
    predict_with_saved_model,
    pressure_table,
    thresholds,
    train_and_save_difficulty,
)

BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "cache"
MODEL_PATH = CACHE_DIR / "difficulty_model.txt"
CACHE_DB_PATH = CACHE_DIR / "cache.sqlite"
SAMPLE_DIR = BASE_DIR / "sample_outputs"

# ---------------------------------------------------------------------------
# Localization (TR / EN)
# ---------------------------------------------------------------------------
TEXT = {
    "tr": {
        "page_title": "Satranç Zaman Ekonomisi",
        "sidebar_title": "♟️ Zaman Ekonomisi",
        "sidebar_caption": "Kişisel zaman baskısı, karar zorluğu ve blunder analizi",
        "lang_label": "Dil / Language",
        "platform": "Platform",
        "username_label": "{platform} kullanıcı adı",
        "username_placeholder_lichess": "Örn: TheButcher001",
        "username_placeholder_chesscom": "Örn: Hikaru",
        "username_help": "Hesabınızın kullanıcı adını girin (büyük/küçük harf duyarsız).",
        "target_games": "Analiz edilecek oyun sayısı",
        "perf_types": "Oyun türleri",
        "analysed_only": "Sadece sunucu analizli oyunlar",
        "analysed_only_help": "Açık olduğunda Lichess'in halihazırda eval eklediği oyunlar indirilir; analiz çok hızlı biter.",
        "months": "Taranacak son ay sayısı",
        "sf_depth": "Stockfish derinliği",
        "workers": "Paralel çekirdek sayısı",
        "sf_ok": "Stockfish algılandı ve kullanıma hazır.",
        "sf_missing": (
            "Chess.com oyunlarında eval verisi olmadığı için yerel Stockfish gereklidir.\n\n"
            "- **Windows:** `winget install Stockfish.Stockfish`\n"
            "- **macOS:** `brew install stockfish`\n"
            "- **Ubuntu/Debian:** `sudo apt-get install stockfish`"
        ),
        "advanced": "Gelişmiş ayarlar",
        "github_label": "GitHub kullanıcı adı (isteğe bağlı)",
        "github_placeholder": "User-Agent başlığı için",
        "model_ready": "Hazır LightGBM zorluk modeli aktif (`cache/difficulty_model.txt`).",
        "model_missing": "Hazır model bulunamadı; ilk çalıştırmada model eğitilecektir.",
        "btn_analyze": "Analizi Başlat",
        "btn_sample": "Örnek Raporu İncele",
        "err_no_user": "Lütfen devam etmek için bir kullanıcı adı girin.",
        "status_start": "Analiz başlatılıyor...",
        "status_done": "Analiz tamamlandı: {games} oyun, {moves} hamle ({sec:.1f} sn).",
        "status_error": "Analiz tamamlanamadı.",
        "status_parse": "Oyunlar ve hamle süreleri ayrıştırılıyor...",
        "status_model": "Pozisyon zorluğu modeli çalıştırılıyor...",
        "status_stats": "İstatistikler ve görsel rapor hazırlanıyor...",
        "err_no_games_lichess": "'{user}' için analiz edilebilir oyun bulunamadı. Farklı oyun türleri seçin veya 'Sadece sunucu analizli oyunlar' seçeneğini kapatın.",
        "err_no_games_chesscom": "'{user}' için analiz edilebilir oyun bulunamadı. Arşiv ay sayısını artırın.",
        "err_no_clk_eval": "Oyunlarda yeterli süre ([%clk]) ve değerlendirme ([%eval]) verisi bulunamadı.",
        "err_404": "'{user}' kullanıcı adı {platform} üzerinde bulunamadı. Yazımı kontrol edip tekrar deneyin.",
        "err_429": "{platform} API istek sınırına ulaşıldı. Birkaç saniye bekleyip tekrar deneyin.",
        "err_http": "{platform} sunucusundan beklenmeyen yanıt alındı (HTTP {code}).",
        "err_net": "{platform} bağlantısı kurulamadı. İnternet bağlantınızı kontrol edin.",
        "hero_title": "♟️ Satranç Zaman Ekonomisi",
        "hero_desc": (
            "Sol menüden Lichess veya Chess.com kullanıcı adınızı girerek oyunlarınızı analiz edin. "
            "Süre baskısı altında yaptığınız hataları, kolay pozisyonlarda boşa harcadığınız zamanı "
            "ve zor pozisyonlarda acele ettiğiniz kritik hamleleri tek ekranda görün."
        ),
        "card1_title": "⏱️ Zaman Baskısı Analizi",
        "card1_desc": "Kalan süreye göre gerçek blunder oranınızı, pozisyonun beklenen zorluğuyla karşılaştırarak baskının etkisini ölçer.",
        "card2_title": "🧠 Zaman Tahsis Becerisi",
        "card2_desc": "Kalan süreden bağımsız olarak zor pozisyonlara gerçekten daha fazla zaman ayırıp ayırmadığınızı hesaplar (Allocation Skill).",
        "card3_title": "🎯 Kritik Hamle Raporu",
        "card3_desc": "Fazla düşündüğünüz kolay hamleleri ve acele ettiğiniz zor hamleleri doğrudan oyun bağlantılarıyla listeler.",
        "sample_player": "Örnek Rapor (Karma)",
        "sample_badge": "Örnek Çıktı Önizlemesi",
        "avg_elo_badge": "Ortalama ELO: {elo}",
        "time_badge": "Süre: {sec:.1f} sn",
        "sec_unit": "sn",
        "kpi_games_moves": "Oyun / Hamle",
        "kpi_blunder": "Blunder Oranı",
        "kpi_cpl": "Ortalama CPL",
        "kpi_alloc": "Allocation Skill",
        "kpi_alloc_help": "{n} uygun oyunda pozitif skor, zor konumlara daha çok süre ayırdığınızı gösterir.",
        "kpi_threshold": "Baskı Eşiği",
        "kpi_threshold_help": "Düşük süreden başlayarak istatistiksel olarak anlamlı (+1 puan üzeri, %95 güven aralığı) fazla hata artışı görülen kesintisiz süre sınırıdır. Tek bir aralıktaki ani sıçrama veya az hamleli veri tek başına eşik sayılmaz.",
        "no_threshold": "Anlamlı eşik yok",
        "threshold_low_data": "Yetersiz veri",
        "threshold_low_data_help": "Güvenilir bir baskı eşiği hesaplamak için her süre aralığında en az 25 oyun ve 150 hamle gerekir. Grafikteki sıçramalar az hamleli aralıklardan kaynaklanabilir.",
        "t1_peak_note": "En yüksek fazla hata artışı **{label}** aralığında: gerçek **%{actual:.1f}** vs beklenen **%{expected:.1f}** ({excess:+.1f} puan, **{moves}** hamle).{warn}",
        "t1_low_moves_warn": " Az hamle olduğu için oran dalgalanmaya açıktır.",
        "kpi_total_games": "Toplam Oyun",
        "kpi_total_moves": "Toplam Hamle",
        "kpi_flagged": "Öne Çıkan Hamle",
        "kpi_avg_alloc": "Ort. Allocation Skill",
        "kpi_roc": "Model ROC-AUC",
        "tabs": [
            "📊 Zaman Baskısı",
            "🎯 Kritik Hamleler",
            "⏱️ Hata & Süre Dağılımı",
            "⬇️ İndir & Teknik Detay",
        ],
        "t1_curve_title": "Kalan Süreye Göre Gerçek ve Beklenen Blunder Oranı",
        "t1_actual": "Gerçek Blunder",
        "t1_expected": "Beklenen (Zorluk Modeli)",
        "t1_axis_clock": "Kalan Süre Aralığı",
        "t1_axis_rate": "Blunder Oranı (%)",
        "t1_legend_series": "Gösterge",
        "t1_tooltip_moves": "Hamle Sayısı",
        "t1_excess_title": "Beklenenin Üzerindeki Hata Farkı (Excess Blunder)",
        "t1_excess_pos": "Beklenenden Fazla Hata",
        "t1_excess_neg": "Beklenenden Az Hata",
        "t1_axis_diff": "Fark (Yüzde Puan)",
        "t1_sample_title": "Referans Zaman Baskısı Eğrisi (Örnek Veri)",
        "t1_speed_label": "Oyun Hızı",
        "t1_axis_lower": "Kalan Süre Alt Sınırı (sn)",
        "t1_axis_excess": "Fazla Blunder (Yüzde Puan)",
        "t1_band": "ELO Bandı",
        "t1_insufficient": "Bu analizde zaman baskısı eğrisi çizmek için yeterli hamle bulunamadı.",
        "t1_group_expander": "İstatistiksel Grup Tablosu (Güven Aralıklı)",
        "t2_scatter_title": "Harcanan Süre vs. Pozisyon Zorluğu",
        "t2_axis_diff": "Tahmini Pozisyon Zorluğu (%)",
        "t2_axis_spent": "Harcanan Süre (sn)",
        "t2_moves_title": "Öne Çıkan Kritik Hamleler",
        "t2_no_moves": "Bu oyunlarda belirgin bir 'fazla düşünme' veya 'acele etme' hamlesi tespit edilmedi.",
        "t2_no_filtered": "Bu filtre için öne çıkan bir hamle bulunamadı.",
        "t2_filter_label": "Gösterilecek hamle türü",
        "t2_filter_all": "Tümü",
        "t2_filter_rushed": "Zor Pozisyonda Acele Etme",
        "t2_filter_over": "Kolay Pozisyonda Fazla Düşünme",
        "col_type": "Tür",
        "col_platform": "Platform",
        "col_tc": "Zaman Kontrolü",
        "col_move_no": "Hamle No",
        "col_move": "Hamle",
        "col_clock": "Kalan Süre",
        "col_spent": "Harcanan",
        "col_diff": "Zorluk (%)",
        "col_loss": "Kazanma Kaybı",
        "col_cpl": "CPL",
        "col_link": "Oyun",
        "col_open_game": "Oyunu Aç ↗",
        "t3_err_title": "Hata Kategorisi Dağılımı",
        "t3_share": "Pay (%)",
        "t3_phase_title": "Oyun Aşamasına Göre Süre ve Blunder",
        "t3_phase_axis": "Ort. Harcanan Süre (sn)",
        "t3_phase_col": "Aşama",
        "t3_tc_title": "Zaman Kontrolüne Göre Özet",
        "t3_tc_speed": "Oyun Hızı",
        "t3_tc_games": "Oyun",
        "t3_tc_moves": "Hamle",
        "t3_tc_spent": "Ort. Süre (sn)",
        "t3_tc_blunder": "Blunder (%)",
        "t3_tc_cpl": "Ort. CPL",
        "t3_sample_al_title": "ELO Bandına Göre Zaman Tahsis Becerisi (Örnek Veri)",
        "t3_sample_al_y": "Allocation Skill (Kısmi Korelasyon)",
        "t3_sample_al_score": "Skor",
        "t3_no_data": "Bu sekme için yeterli dağılım verisi yok.",
        "t4_dl_title": "Raporları İndir",
        "t4_dl_rep": "Kritik Hamleler (CSV)",
        "t4_dl_moves": "Tüm Hamleler (CSV)",
        "t4_dl_pt": "Zaman Baskısı (CSV)",
        "t4_dl_al": "Allocation Skill (CSV)",
        "t4_perf_title": "İşlem Süreleri & Model Özeti",
        "t4_stage": "Aşama",
        "t4_duration": "Süre",
        "t4_metric": "Metrik",
        "t4_value": "Değer",
        "t4_fetch": "Veri Çekme / Stockfish",
        "t4_parse": "PGN Ayrıştırma",
        "t4_model": "Zorluk Modeli",
        "t4_stats": "İstatistik Hesaplama",
        "t4_total": "Toplam Süre",
        "t4_mode": "Model Modu",
        "t4_mode_disk": "Diskten Yüklendi",
        "t4_mode_train": "5-Fold CV Eğitildi",
        "t4_cache": "Önbellek İsabeti",
        "types": {
            "overthinking easy position": "Kolay Pozisyonda Fazla Düşünme",
            "rushing difficult position": "Zor Pozisyonda Acele Etme",
        },
        "phases": {
            "opening": "Açılış",
            "middlegame": "Oyun Ortası",
            "endgame": "Oyun Sonu",
        },
        "errors": {
            "Best/Good": "En İyi / İyi",
            "Inaccuracy": "Belirsizlik",
            "Mistake": "Hata",
            "Blunder": "Büyük Hata (Blunder)",
        },
        "speeds": {"bullet": "Bullet", "blitz": "Blitz", "rapid+": "Rapid+"},
        "clock_labels": {
            "0–5 sn": "0–5 sn",
            "5–10 sn": "5–10 sn",
            "10–20 sn": "10–20 sn",
            "20–30 sn": "20–30 sn",
            "30–60 sn": "30–60 sn",
            "60–120 sn": "60–120 sn",
            "120+ sn": "120+ sn",
        },
    },
    "en": {
        "page_title": "Chess Time Economy",
        "sidebar_title": "♟️ Time Economy",
        "sidebar_caption": "Personal time pressure, decision difficulty, and blunder analysis",
        "lang_label": "Language / Dil",
        "platform": "Platform",
        "username_label": "{platform} username",
        "username_placeholder_lichess": "e.g., TheButcher001",
        "username_placeholder_chesscom": "e.g., Hikaru",
        "username_help": "Enter your account username (case-insensitive).",
        "target_games": "Number of games to analyze",
        "perf_types": "Time controls",
        "analysed_only": "Server-analyzed games only",
        "analysed_only_help": "When enabled, only Lichess games with existing evaluations are downloaded for much faster analysis.",
        "months": "Recent archive months to scan",
        "sf_depth": "Stockfish depth",
        "workers": "Parallel worker processes",
        "sf_ok": "Stockfish detected and ready.",
        "sf_missing": (
            "Local Stockfish is required for Chess.com games because their PGNs do not include eval tags.\n\n"
            "- **Windows:** `winget install Stockfish.Stockfish`\n"
            "- **macOS:** `brew install stockfish`\n"
            "- **Ubuntu/Debian:** `sudo apt-get install stockfish`"
        ),
        "advanced": "Advanced settings",
        "github_label": "GitHub username (optional)",
        "github_placeholder": "For HTTP User-Agent header",
        "model_ready": "Pre-trained LightGBM difficulty model active (`cache/difficulty_model.txt`).",
        "model_missing": "No saved model found; a model will be trained on the first run.",
        "btn_analyze": "Run Analysis",
        "btn_sample": "Preview Sample Report",
        "err_no_user": "Please enter a username to continue.",
        "status_start": "Starting analysis...",
        "status_done": "Analysis complete: {games} games, {moves} moves ({sec:.1f} s).",
        "status_error": "Analysis failed.",
        "status_parse": "Parsing games and move clock data...",
        "status_model": "Running position difficulty model...",
        "status_stats": "Computing statistics and building report...",
        "err_no_games_lichess": "No analyzable games found for '{user}'. Try selecting more time controls or disabling 'Server-analyzed games only'.",
        "err_no_games_chesscom": "No analyzable games found for '{user}'. Try increasing the archive months setting.",
        "err_no_clk_eval": "Not enough clock ([%clk]) and evaluation ([%eval]) data found in these games.",
        "err_404": "User '{user}' was not found on {platform}. Please check the spelling and try again.",
        "err_429": "{platform} API rate limit reached. Wait a few seconds and try again.",
        "err_http": "Unexpected response from {platform} (HTTP {code}).",
        "err_net": "Could not connect to {platform}. Please check your internet connection.",
        "hero_title": "♟️ Chess Time Economy",
        "hero_desc": (
            "Enter your Lichess or Chess.com username in the sidebar to analyze your games. "
            "See how time pressure affects your blunder rate, where you spend too long on easy moves, "
            "and where you rush through critical positions."
        ),
        "card1_title": "⏱️ Time Pressure Analysis",
        "card1_desc": "Compares your actual blunder rate against model-expected difficulty across remaining clock buckets.",
        "card2_title": "🧠 Allocation Skill",
        "card2_desc": "Measures whether you genuinely invest more thinking time in harder positions, controlling for clock left.",
        "card3_title": "🎯 Critical Move Report",
        "card3_desc": "Lists your biggest overthinking and rushing mistakes with direct links to open each game.",
        "sample_player": "Sample Report (Combined)",
        "sample_badge": "Sample Output Preview",
        "avg_elo_badge": "Avg ELO: {elo}",
        "time_badge": "Runtime: {sec:.1f} s",
        "sec_unit": "s",
        "kpi_games_moves": "Games / Moves",
        "kpi_blunder": "Blunder Rate",
        "kpi_cpl": "Average CPL",
        "kpi_alloc": "Allocation Skill",
        "kpi_alloc_help": "Across {n} qualifying games, a positive score means you spend more time on harder positions.",
        "kpi_threshold": "Pressure Threshold",
        "kpi_threshold_help": "Contiguous clock boundary starting from low time where excess blunders stay statistically significant (> +1 pp, 95% CI). A single spiky bucket or small sample alone does not set a threshold.",
        "no_threshold": "No sig. threshold",
        "threshold_low_data": "Low data",
        "threshold_low_data_help": "A reliable statistical threshold requires at least 25 games and 150 moves per clock bucket. Spikes on the chart may reflect small move counts.",
        "t1_peak_note": "Largest excess-blunder jump is in **{label}**: actual **{actual:.1f}%** vs expected **{expected:.1f}%** ({excess:+.1f} pp, **{moves}** moves).{warn}",
        "t1_low_moves_warn": " Small sample size makes this rate volatile.",
        "kpi_total_games": "Total Games",
        "kpi_total_moves": "Total Moves",
        "kpi_flagged": "Flagged Moves",
        "kpi_avg_alloc": "Avg Allocation Skill",
        "kpi_roc": "Model ROC-AUC",
        "tabs": [
            "📊 Time Pressure",
            "🎯 Critical Moves",
            "⏱️ Error & Time Breakdown",
            "⬇️ Downloads & Details",
        ],
        "t1_curve_title": "Actual vs. Expected Blunder Rate by Remaining Clock",
        "t1_actual": "Actual Blunder Rate",
        "t1_expected": "Expected (Difficulty Model)",
        "t1_axis_clock": "Remaining Clock Bucket",
        "t1_axis_rate": "Blunder Rate (%)",
        "t1_legend_series": "Series",
        "t1_tooltip_moves": "Moves",
        "t1_excess_title": "Excess Blunder Rate vs. Expected",
        "t1_excess_pos": "More Errors Than Expected",
        "t1_excess_neg": "Fewer Errors Than Expected",
        "t1_axis_diff": "Difference (Percentage Points)",
        "t1_sample_title": "Reference Time Pressure Curve (Sample Data)",
        "t1_speed_label": "Game Speed",
        "t1_axis_lower": "Remaining Clock Lower Bound (s)",
        "t1_axis_excess": "Excess Blunder (pp)",
        "t1_band": "ELO Band",
        "t1_insufficient": "Not enough moves to render a time pressure curve for this analysis.",
        "t1_group_expander": "Statistical Group Table (with Confidence Intervals)",
        "t2_scatter_title": "Time Spent vs. Position Difficulty",
        "t2_axis_diff": "Estimated Position Difficulty (%)",
        "t2_axis_spent": "Time Spent (s)",
        "t2_moves_title": "Flagged Critical Moves",
        "t2_no_moves": "No notable overthinking or rushing moves were detected in these games.",
        "t2_no_filtered": "No moves match the selected filter.",
        "t2_filter_label": "Move type filter",
        "t2_filter_all": "All",
        "t2_filter_rushed": "Rushing Difficult Position",
        "t2_filter_over": "Overthinking Easy Position",
        "col_type": "Type",
        "col_platform": "Platform",
        "col_tc": "Time Control",
        "col_move_no": "Move #",
        "col_move": "Move",
        "col_clock": "Clock Left",
        "col_spent": "Spent",
        "col_diff": "Difficulty (%)",
        "col_loss": "Win% Loss",
        "col_cpl": "CPL",
        "col_link": "Game",
        "col_open_game": "Open Game ↗",
        "t3_err_title": "Error Category Breakdown",
        "t3_share": "Share (%)",
        "t3_phase_title": "Time Spent & Blunders by Game Phase",
        "t3_phase_axis": "Avg Time Spent (s)",
        "t3_phase_col": "Phase",
        "t3_tc_title": "Summary by Game Speed",
        "t3_tc_speed": "Speed",
        "t3_tc_games": "Games",
        "t3_tc_moves": "Moves",
        "t3_tc_spent": "Avg Time (s)",
        "t3_tc_blunder": "Blunder (%)",
        "t3_tc_cpl": "Avg CPL",
        "t3_sample_al_title": "Allocation Skill by ELO Band (Sample Data)",
        "t3_sample_al_y": "Allocation Skill (Partial Correlation)",
        "t3_sample_al_score": "Score",
        "t3_no_data": "Not enough data available for this breakdown.",
        "t4_dl_title": "Download Reports",
        "t4_dl_rep": "Critical Moves (CSV)",
        "t4_dl_moves": "All Moves (CSV)",
        "t4_dl_pt": "Pressure Table (CSV)",
        "t4_dl_al": "Allocation Skill (CSV)",
        "t4_perf_title": "Execution Timings & Model Summary",
        "t4_stage": "Stage",
        "t4_duration": "Duration",
        "t4_metric": "Metric",
        "t4_value": "Value",
        "t4_fetch": "Data Fetch / Stockfish",
        "t4_parse": "PGN Parsing",
        "t4_model": "Difficulty Model",
        "t4_stats": "Statistics Calculation",
        "t4_total": "Total Runtime",
        "t4_mode": "Model Mode",
        "t4_mode_disk": "Loaded from Disk",
        "t4_mode_train": "Trained (5-Fold CV)",
        "t4_cache": "Cache Hits",
        "types": {
            "overthinking easy position": "Overthinking Easy Position",
            "rushing difficult position": "Rushing Difficult Position",
        },
        "phases": {
            "opening": "Opening",
            "middlegame": "Middlegame",
            "endgame": "Endgame",
        },
        "errors": {
            "Best/Good": "Best / Good",
            "Inaccuracy": "Inaccuracy",
            "Mistake": "Mistake",
            "Blunder": "Blunder",
        },
        "speeds": {"bullet": "Bullet", "blitz": "Blitz", "rapid+": "Rapid+"},
        "clock_labels": {
            "0–5 sn": "0–5 s",
            "5–10 sn": "5–10 s",
            "10–20 sn": "10–20 s",
            "20–30 sn": "20–30 s",
            "30–60 sn": "30–60 s",
            "60–120 sn": "60–120 s",
            "120+ sn": "120+ s",
        },
    },
}

st.set_page_config(
    page_title="Chess Time Economy",
    page_icon="♟️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Language selector first so all labels reflect the chosen language immediately
with st.sidebar:
    lang_choice = st.radio(
        "Dil / Language",
        options=["Türkçe", "English"],
        horizontal=True,
        label_visibility="collapsed",
    )
    lang = "tr" if lang_choice == "Türkçe" else "en"

T = TEXT[lang]

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1220px;
    }
    [data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 14px 16px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.84rem;
        color: #475569;
        font-weight: 600;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.55rem;
        color: #0F172A;
        font-weight: 700;
    }
    .hero-card {
        background: linear-gradient(135deg, #0F172A 0%, #1B5E20 100%);
        color: #F8FAFC;
        border-radius: 16px;
        padding: 28px 32px;
        margin-bottom: 1.25rem;
    }
    .hero-card h1 {
        color: #FFFFFF;
        margin: 0 0 8px 0;
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: -0.02em;
    }
    .hero-card p {
        color: #E2E8F0;
        margin: 0;
        font-size: 1rem;
        line-height: 1.55;
        max-width: 72ch;
    }
    .info-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 18px 20px;
        height: 100%;
    }
    .info-card h4 {
        margin: 0 0 6px 0;
        color: #1B5E20;
        font-size: 1rem;
    }
    .info-card p {
        margin: 0;
        color: #475569;
        font-size: 0.9rem;
        line-height: 1.5;
    }
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 6px;
        margin-bottom: 14px;
    }
    .badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 600;
        background: #ECFDF5;
        color: #166534;
        border: 1px solid #BBF7D0;
    }
    .badge-neutral {
        background: #F1F5F9;
        color: #334155;
        border: 1px solid #CBD5E1;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _format_report_for_display(rep: pd.DataFrame) -> pd.DataFrame:
    if rep is None or rep.empty:
        return pd.DataFrame()
    out = rep.copy()
    out[T["col_type"]] = out["type"].map(T["types"]).fillna(out["type"])
    out[T["col_platform"]] = out["source"].replace({"chess.com": "Chess.com", "lichess": "Lichess"})
    out[T["col_tc"]] = out["time_control"] if "time_control" in out.columns else "-"
    out[T["col_link"]] = out["game_id"].where(out["game_id"].astype(str).str.startswith("http"), "")
    out[T["col_diff"]] = (out["difficulty"] * 100).round(1)
    out[T["col_loss"]] = out["loss"].round(1)
    out[T["col_clock"]] = out["clock"].round(1)
    out[T["col_spent"]] = out["spent"].round(1)
    out[T["col_cpl"]] = out["cpl"].round(0).astype(int)
    out[T["col_move_no"]] = out["move_number"].astype(int)
    out[T["col_move"]] = out["move_san"]
    cols = [
        T["col_type"],
        T["col_platform"],
        T["col_tc"],
        T["col_move_no"],
        T["col_move"],
        T["col_clock"],
        T["col_spent"],
        T["col_diff"],
        T["col_loss"],
        T["col_cpl"],
        T["col_link"],
    ]
    return out[cols]


def _render_report_table(rep: pd.DataFrame):
    disp = _format_report_for_display(rep)
    if disp.empty:
        st.info(T["t2_no_filtered"])
        return
    sec = T["sec_unit"]
    st.dataframe(
        disp,
        use_container_width=True,
        hide_index=True,
        column_config={
            T["col_link"]: st.column_config.LinkColumn(T["col_link"], display_text=T["col_open_game"]),
            T["col_diff"]: st.column_config.ProgressColumn(
                T["col_diff"], min_value=0, max_value=100, format="%.1f%%"
            ),
            T["col_loss"]: st.column_config.NumberColumn(T["col_loss"], format="%.1f%%"),
            T["col_clock"]: st.column_config.NumberColumn(T["col_clock"], format=f"%.1f {sec}"),
            T["col_spent"]: st.column_config.NumberColumn(T["col_spent"], format=f"%.1f {sec}"),
        },
    )


def _friendly_error_message(exc: Exception, platform: str, username: str) -> str:
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        if code == 404:
            return T["err_404"].format(user=username, platform=platform)
        if code == 429:
            return T["err_429"].format(platform=platform)
        return T["err_http"].format(platform=platform, code=code)
    if isinstance(exc, requests.RequestException):
        return T["err_net"].format(platform=platform)
    return str(exc)


def _load_sample_bundle() -> dict | None:
    rep_path = SAMPLE_DIR / "player_report.csv"
    if not rep_path.exists():
        return None
    rep = pd.read_csv(rep_path)
    pt = pd.read_csv(SAMPLE_DIR / "pressure_table.csv") if (SAMPLE_DIR / "pressure_table.csv").exists() else pd.DataFrame()
    th = pd.read_csv(SAMPLE_DIR / "thresholds.csv") if (SAMPLE_DIR / "thresholds.csv").exists() else pd.DataFrame()
    al = pd.read_csv(SAMPLE_DIR / "allocation_skill.csv") if (SAMPLE_DIR / "allocation_skill.csv").exists() else pd.DataFrame()
    timing = {}
    timing_path = SAMPLE_DIR / "timing_report_warm.json"
    if timing_path.exists():
        with open(timing_path, "r", encoding="utf-8") as f:
            timing = json.load(f)
    return {
        "mode": "sample",
        "player": T["sample_player"],
        "platform": "Lichess & Chess.com",
        "df_all": pd.DataFrame(),
        "df_player": pd.DataFrame(),
        "report": rep,
        "pressure_table": pt,
        "thresholds": th,
        "allocation_table": al,
        "clock_summary": pd.DataFrame(),
        "alloc_score": float(al["mean"].mean()) if not al.empty else None,
        "alloc_games": int(al["count"].sum()) if not al.empty else 0,
        "timings": timing,
        "metrics": timing.get("metrics", {}),
        "fetch_stats": timing.get("fetch", {}),
        "model_mode": timing.get("model_mode", "loaded_from_disk"),
    }


CACHE_TTL_SEC = 3600
CACHE_MAX_ENTRIES = 10  # ücretsiz sunucuda belleği sınırlar


@st.cache_resource
def _chesscom_semaphore() -> threading.Semaphore:
    """Tüm oturumlar için ortak: aynı anda en fazla 1 Chess.com analizi."""
    return threading.Semaphore(1)


@st.cache_resource
def _lichess_semaphore() -> threading.Semaphore:
    """Tüm oturumlar için ortak: yük testinde 429 vermeyen güvenli sınır (en fazla 2)."""
    return threading.Semaphore(2)


@st.cache_resource
def _result_store() -> tuple[dict, threading.Lock]:
    return {}, threading.Lock()


def _cache_get(key: tuple) -> dict | None:
    store, lock = _result_store()
    with lock:
        for k in [k for k, (ts, _) in store.items() if time.time() - ts >= CACHE_TTL_SEC]:
            del store[k]
        item = store.get(key)
    # Her oturum kendi kopyasını alır
    return pickle.loads(item[1]) if item else None


def _cache_put(key: tuple, bundle: dict) -> None:
    store, lock = _result_store()
    blob = pickle.dumps(bundle)
    with lock:
        store.pop(key, None)
        store[key] = (time.time(), blob)
        while len(store) > CACHE_MAX_ENTRIES:
            del store[next(iter(store))]


def _run_analysis_cached(status_box, progress_bar, **params) -> dict:
    """Aynı sorguyu 1 saat boyunca API ve Stockfish'e gitmeden döndürür. Hatalar önbelleğe alınmaz."""
    key = (lang,) + tuple(
        (name, tuple(sorted(value)) if isinstance(value, list) else
         value.lower() if name == "username" else value)
        for name, value in sorted(params.items())
    )
    bundle = _cache_get(key)
    if bundle is None:
        bundle = _run_analysis(status_box=status_box, progress_bar=progress_bar, **params)
        _cache_put(key, bundle)
    else:
        progress_bar.progress(1.0)
    return bundle


def _run_analysis(
    platform: str,
    username: str,
    target_games: int,
    perf_types: list[str],
    analysed_only: bool,
    sf_depth: int,
    months: int,
    workers: int,
    github_user: str,
    status_box,
    progress_bar,
) -> dict:
    def progress_cb(msg: str, pct: float | None = None):
        status_box.update(label=msg, state="running")
        if pct is not None:
            progress_bar.progress(min(1.0, max(0.0, float(pct))))

    import re

    username = (username or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,32}", username):
        raise RuntimeError(
            "Geçersiz kullanıcı adı. Yalnızca harf, rakam, '_' veya '-' içeren 2–32 karakter girin."
            if lang == "tr"
            else "Invalid username. Use 2–32 characters containing only letters, digits, '_' or '-'."
        )

    t_total = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="cte_streamlit_") as tmpdir:
        pgn_path = os.path.join(tmpdir, "games.pgn")

        t_fetch = time.perf_counter()
        if platform == "Lichess":
            perf_str = ",".join(perf_types) if perf_types else "bullet,blitz,rapid"
            sem = _lichess_semaphore()
            if not sem.acquire(blocking=False):
                queue_msg = (
                    "Önceki Lichess analizleri tamamlanıyor, sıraya alındınız..."
                    if lang == "tr"
                    else "Previous Lichess analyses are finishing, waiting in queue..."
                )
                progress_cb(queue_msg)
                while not sem.acquire(timeout=2):
                    progress_cb(queue_msg)
                t_fetch = time.perf_counter()
            try:
                fetch_stats = fetch_from_user_api(
                    username=username,
                    max_games=target_games,
                    output_path=pgn_path,
                    perf_types=perf_str,
                    analysed_only=analysed_only,
                    github_user=github_user or None,
                    verbose=False,
                    progress_cb=progress_cb,
                    lang=lang,
                )
            finally:
                sem.release()
        else:
            sem = _chesscom_semaphore()
            # Kısa aralıklarla beklenir ki kullanıcı ayrılırsa Streamlit oturumu durdurabilsin
            if not sem.acquire(blocking=False):
                queue_msg = (
                    "Önceki Chess.com analizi tamamlanıyor, sıraya alındınız..."
                    if lang == "tr"
                    else "Previous Chess.com analysis is finishing, waiting in queue..."
                )
                progress_cb(queue_msg)
                while not sem.acquire(timeout=2):
                    progress_cb(queue_msg)
                t_fetch = time.perf_counter()  # sırada bekleme indirme süresine sayılmaz
            try:
                fetch_stats = fetch_from_chesscom_api(
                    username=username,
                    max_games=target_games,
                    output_path=pgn_path,
                    months=months,
                    stockfish_depth=sf_depth,
                    workers=workers,
                    cache_path=str(CACHE_DB_PATH),
                    github_user=github_user or None,
                    verbose=False,
                    progress_cb=progress_cb,
                    lang=lang,
                )
            finally:
                sem.release()
        fetch_total_sec = round(time.perf_counter() - t_fetch, 3)

        if fetch_stats.get("saved_games", 0) == 0:
            err_key = "err_no_games_lichess" if platform == "Lichess" else "err_no_games_chesscom"
            raise RuntimeError(T[err_key].format(user=username))

        progress_cb(T["status_parse"], 0.78)
        t_parse = time.perf_counter()
        df = parse(pgn_path)
        parse_sec = round(time.perf_counter() - t_parse, 3)

        if df.empty:
            raise RuntimeError(T["err_no_clk_eval"])

        progress_cb(T["status_model"], 0.88)
        t_model = time.perf_counter()
        if MODEL_PATH.exists():
            df, metrics, model_meta = predict_with_saved_model(df, str(MODEL_PATH))
            model_mode = "loaded_from_disk"
        else:
            df, _, metrics = train_and_save_difficulty(df, model_path=str(MODEL_PATH))
            model_meta = {}
            model_mode = "trained_5fold_cv"
        model_sec = round(time.perf_counter() - t_model, 3)

        progress_cb(T["status_stats"], 0.95)
        t_stats = time.perf_counter()
        df_player = df[df["player"].str.lower() == username.lower()].copy()
        if df_player.empty:
            df_player = df.copy()

        pt = pressure_table(df)
        th = thresholds(pt, min_effect=MIN_EFFECT) if not pt.empty else pd.DataFrame()
        al = allocation_skill(df)
        rep = player_report(df, username, metrics["easy_q"], metrics["hard_q"])
        if rep is None:
            rep = pd.DataFrame()

        clock_sum = player_clock_summary(df_player)
        alloc_score, alloc_games = player_allocation_score(df_player)
        stats_sec = round(time.perf_counter() - t_stats, 3)
        total_sec = round(time.perf_counter() - t_total, 3)

        timings = {
            "total_sec": total_sec,
            "fetch_total_sec": fetch_total_sec,
            "pgn_parse_sec": parse_sec,
            "model_sec": model_sec,
            "stats_io_sec": stats_sec,
            "moves": int(len(df_player)),
            "games": int(df_player["game_id"].nunique()),
            "all_moves": int(len(df)),
            "all_games": int(df["game_id"].nunique()),
            "model_mode": model_mode,
            "model_meta": model_meta,
            "fetch": fetch_stats,
        }

        progress_bar.progress(1.0)
        return {
            "mode": "live",
            "player": username,
            "platform": platform,
            "df_all": df.drop(columns=["clock_bin"], errors="ignore"),
            "df_player": df_player.drop(columns=["clock_bin"], errors="ignore"),
            "report": rep,
            "pressure_table": pt,
            "thresholds": th,
            "allocation_table": al,
            "clock_summary": clock_sum,
            "alloc_score": alloc_score,
            "alloc_games": alloc_games,
            "timings": timings,
            "metrics": metrics,
            "fetch_stats": fetch_stats,
            "model_mode": model_mode,
        }


# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(f"## {T['sidebar_title']}")
    st.caption(T["sidebar_caption"])

    platform = st.radio(
        T["platform"],
        options=["Lichess", "Chess.com"],
        horizontal=True,
    )

    placeholder_name = (
        T["username_placeholder_lichess"] if platform == "Lichess" else T["username_placeholder_chesscom"]
    )
    username = st.text_input(
        T["username_label"].format(platform=platform),
        placeholder=placeholder_name,
        help=T["username_help"],
    ).strip()

    if platform == "Lichess":
        target_games = st.slider(T["target_games"], 10, 150, 50, step=10)
        perf_types = st.multiselect(
            T["perf_types"],
            options=["bullet", "blitz", "rapid"],
            default=["bullet", "blitz", "rapid"],
            format_func=lambda x: {"bullet": "Bullet", "blitz": "Blitz", "rapid": "Rapid"}[x],
        )
        analysed_only = st.checkbox(
            T["analysed_only"],
            value=True,
            help=T["analysed_only_help"],
        )
        sf_depth = 10
        months = 2
        workers = 1
        sf_available = True
    else:
        target_games = st.slider(T["target_games"], 5, 20, 10, step=5)
        months = st.slider(T["months"], 1, 2, 1)
        sf_depth = st.select_slider(T["sf_depth"], options=[8, 9, 10], value=8)
        max_cpu = max(1, os.cpu_count() or 1)
        is_cloud = os.path.exists("/mount/src") or os.getenv("STREAMLIT_SHARING_MODE") == "true"
        if is_cloud or max_cpu == 1:
            workers = 1  # bellek tasarrufu; tek değerli slider Streamlit'te hata verir
        else:
            workers = st.slider(T["workers"], 1, max_cpu, min(4, max_cpu))
        perf_types = []
        analysed_only = False

        sf_path = find_stockfish()
        sf_available = sf_path is not None
        if sf_available:
            st.success(T["sf_ok"])
        else:
            st.warning(T["sf_missing"])

    with st.expander(T["advanced"]):
        github_user = st.text_input(
            T["github_label"],
            placeholder=T["github_placeholder"],
        ).strip()
        if MODEL_PATH.exists():
            st.caption(T["model_ready"])
        else:
            st.caption(T["model_missing"])

    analyze_clicked = st.button(
        T["btn_analyze"],
        type="primary",
        use_container_width=True,
        disabled=(platform == "Chess.com" and not sf_available),
    )

    sample_clicked = False
    if (SAMPLE_DIR / "player_report.csv").exists():
        sample_clicked = st.button(T["btn_sample"], use_container_width=True)


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
if sample_clicked:
    bundle = _load_sample_bundle()
    if bundle is not None:
        st.session_state["analysis"] = bundle

if analyze_clicked:
    if not username:
        st.error(T["err_no_user"])
    else:
        progress_bar = st.progress(0.05)
        with st.status(T["status_start"], expanded=True) as status_box:
            try:
                bundle = _run_analysis_cached(
                    platform=platform,
                    username=username,
                    target_games=target_games,
                    perf_types=perf_types,
                    analysed_only=analysed_only,
                    sf_depth=sf_depth,
                    months=months,
                    workers=workers,
                    github_user=github_user,
                    status_box=status_box,
                    progress_bar=progress_bar,
                )
                st.session_state["analysis"] = bundle
                status_box.update(
                    label=T["status_done"].format(
                        games=bundle["timings"]["games"],
                        moves=bundle["timings"]["moves"],
                        sec=bundle["timings"]["total_sec"],
                    ),
                    state="complete",
                    expanded=False,
                )
            except Exception as exc:
                progress_bar.empty()
                status_box.update(label=T["status_error"], state="error", expanded=True)
                st.error(_friendly_error_message(exc, platform, username))


# ---------------------------------------------------------------------------
# Welcome View
# ---------------------------------------------------------------------------
if "analysis" not in st.session_state:
    st.markdown(
        f"""
        <div class="hero-card">
            <h1>{T['hero_title']}</h1>
            <p>{T['hero_desc']}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            f"<div class='info-card'><h4>{T['card1_title']}</h4><p>{T['card1_desc']}</p></div>",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"<div class='info-card'><h4>{T['card2_title']}</h4><p>{T['card2_desc']}</p></div>",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f"<div class='info-card'><h4>{T['card3_title']}</h4><p>{T['card3_desc']}</p></div>",
            unsafe_allow_html=True,
        )
    st.stop()


# ---------------------------------------------------------------------------
# Results View
# ---------------------------------------------------------------------------
data = st.session_state["analysis"]
df_player: pd.DataFrame = data["df_player"]
rep: pd.DataFrame = data["report"]
pt: pd.DataFrame = data["pressure_table"]
th: pd.DataFrame = data["thresholds"]
al: pd.DataFrame = data["allocation_table"]
clock_sum: pd.DataFrame = data["clock_summary"]
timings: dict = data["timings"]
metrics: dict = data["metrics"]
is_sample = data["mode"] == "sample"
display_player = T["sample_player"] if is_sample else data["player"]

st.markdown(f"## {display_player}")
badge_html = f"<div class='badge-row'><span class='badge'>{data['platform']}</span>"
if is_sample:
    badge_html += f"<span class='badge badge-neutral'>{T['sample_badge']}</span>"
else:
    avg_elo = int(round(df_player["elo"].mean())) if not df_player.empty else 0
    badge_html += f"<span class='badge badge-neutral'>{T['avg_elo_badge'].format(elo=avg_elo)}</span>"
    badge_html += f"<span class='badge badge-neutral'>{T['time_badge'].format(sec=timings.get('total_sec', 0))}</span>"
badge_html += "</div>"
st.markdown(badge_html, unsafe_allow_html=True)

# KPI Row
k1, k2, k3, k4, k5 = st.columns(5)
if not is_sample and not df_player.empty:
    blunder_rate = 100.0 * df_player["blunder"].mean()
    avg_cpl = df_player["cpl"].mean()
    alloc_val = f"{data['alloc_score']:+.3f}" if data["alloc_score"] is not None else "—"
    valid_th = th["threshold_sec"].dropna() if (not th.empty and "threshold_sec" in th.columns) else pd.Series(dtype=float)
    if not valid_th.empty:
        th_val = f"{int(valid_th.max())} {T['sec_unit']}"
        th_help = T["kpi_threshold_help"]
    elif pt.empty:
        th_val = T["threshold_low_data"]
        th_help = T["threshold_low_data_help"]
    else:
        th_val = T["no_threshold"]
        th_help = T["kpi_threshold_help"]

    k1.metric(T["kpi_games_moves"], f"{timings['games']} / {timings['moves']}")
    k2.metric(T["kpi_blunder"], f"{blunder_rate:.1f}%" if lang == "en" else f"%{blunder_rate:.1f}")
    k3.metric(T["kpi_cpl"], f"{avg_cpl:.0f}")
    k4.metric(T["kpi_alloc"], alloc_val, help=T["kpi_alloc_help"].format(n=data["alloc_games"]))
    k5.metric(T["kpi_threshold"], th_val, help=th_help)
else:
    k1.metric(T["kpi_total_games"], f"{timings.get('games', '-')}")
    k2.metric(T["kpi_total_moves"], f"{timings.get('moves', '-')}")
    k3.metric(T["kpi_flagged"], f"{len(rep)}")
    alloc_val = f"{data['alloc_score']:+.3f}" if data["alloc_score"] is not None else "—"
    k4.metric(T["kpi_avg_alloc"], alloc_val)
    roc = metrics.get("roc_auc")
    k5.metric(T["kpi_roc"], f"{roc:.3f}" if isinstance(roc, (int, float)) else "—")

tab1, tab2, tab3, tab4 = st.tabs(T["tabs"])

# ---------------------------------------------------------------------------
# TAB 1: Time Pressure
# ---------------------------------------------------------------------------
with tab1:
    if not clock_sum.empty:
        st.subheader(T["t1_curve_title"])
        cs_plot = clock_sum.copy()
        cs_plot["clock_label"] = cs_plot["clock_label"].astype(str).map(T["clock_labels"]).fillna(cs_plot["clock_label"].astype(str))
        chart_df = cs_plot.melt(
            id_vars=["clock_label", "moves"],
            value_vars=["raw_blunder", "expected"],
            var_name="series_key",
            value_name="rate",
        )
        chart_df["Series"] = chart_df["series_key"].map({"raw_blunder": T["t1_actual"], "expected": T["t1_expected"]})
        chart_df["Pct"] = chart_df["rate"] * 100.0
        order_labels = list(cs_plot["clock_label"].astype(str))

        c_line = (
            alt.Chart(chart_df)
            .mark_line(point=True, strokeWidth=2.5)
            .encode(
                x=alt.X("clock_label:N", sort=order_labels, title=T["t1_axis_clock"]),
                y=alt.Y("Pct:Q", title=T["t1_axis_rate"]),
                color=alt.Color(
                    "Series:N",
                    scale=alt.Scale(range=["#DC2626", "#1B5E20"]),
                    legend=alt.Legend(orient="top", title=None),
                ),
                tooltip=[
                    alt.Tooltip("clock_label:N", title=T["t1_axis_clock"]),
                    alt.Tooltip("Series:N", title=T["t1_legend_series"]),
                    alt.Tooltip("Pct:Q", title=T["t1_axis_rate"], format=".2f"),
                    alt.Tooltip("moves:Q", title=T["t1_tooltip_moves"]),
                ],
            )
            .properties(height=320)
        )
        st.altair_chart(c_line, use_container_width=True)

        if "excess" in cs_plot.columns and not cs_plot.empty:
            peak_row = cs_plot.loc[cs_plot["excess"].idxmax()]
            if float(peak_row["excess"]) > 0:
                peak_moves = int(peak_row["moves"])
                warn_text = T["t1_low_moves_warn"] if peak_moves < 25 else ""
                st.caption(
                    T["t1_peak_note"].format(
                        label=peak_row["clock_label"],
                        actual=float(peak_row["raw_blunder"]) * 100.0,
                        expected=float(peak_row["expected"]) * 100.0,
                        excess=float(peak_row["excess"]) * 100.0,
                        moves=peak_moves,
                        warn=warn_text,
                    )
                )

        st.subheader(T["t1_excess_title"])
        ex_df = cs_plot.copy()
        ex_df["Diff"] = ex_df["excess"] * 100.0
        ex_df["Status"] = np.where(ex_df["Diff"] >= 0, T["t1_excess_pos"], T["t1_excess_neg"])
        c_ex = (
            alt.Chart(ex_df)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("clock_label:N", sort=order_labels, title=T["t1_axis_clock"]),
                y=alt.Y("Diff:Q", title=T["t1_axis_diff"]),
                color=alt.Color(
                    "Status:N",
                    scale=alt.Scale(domain=[T["t1_excess_pos"], T["t1_excess_neg"]], range=["#DC2626", "#16A34A"]),
                    legend=alt.Legend(orient="top", title=None),
                ),
                tooltip=[
                    alt.Tooltip("clock_label:N", title=T["t1_axis_clock"]),
                    alt.Tooltip("Diff:Q", title=T["t1_axis_diff"], format="+.2f"),
                    alt.Tooltip("moves:Q", title=T["t1_tooltip_moves"]),
                    alt.Tooltip("avg_cpl:Q", title=T["t3_tc_cpl"], format=".1f"),
                ],
            )
            .properties(height=260)
        )
        zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#64748B", strokeDash=[4, 4]).encode(y="y:Q")
        st.altair_chart(c_ex + zero_rule, use_container_width=True)

    elif not pt.empty:
        st.subheader(T["t1_sample_title"])
        speeds = sorted(pt["speed"].unique())
        sel_speed = st.selectbox(
            T["t1_speed_label"],
            options=speeds,
            format_func=lambda s: T["speeds"].get(s, s),
        )
        sub = pt[pt["speed"] == sel_speed].copy()
        sub["Range"] = sub["clock_from"].astype(int).astype(str) + f"+ {T['sec_unit']}"
        sub["Excess"] = sub["excess"] * 100.0
        chart = (
            alt.Chart(sub)
            .mark_line(point=True)
            .encode(
                x=alt.X("clock_from:Q", title=T["t1_axis_lower"]),
                y=alt.Y("Excess:Q", title=T["t1_axis_excess"]),
                color=alt.Color("band:N", title=T["t1_band"]),
                tooltip=[
                    alt.Tooltip("band:N", title=T["t1_band"]),
                    alt.Tooltip("Range:N", title=T["t1_axis_clock"]),
                    alt.Tooltip("Excess:Q", title=T["t1_axis_excess"], format="+.2f"),
                    alt.Tooltip("moves:Q", title=T["t1_tooltip_moves"]),
                ],
            )
            .properties(height=360)
        )
        st.altair_chart(chart, use_container_width=True)
    else:
        st.info(T["t1_insufficient"])

    if not pt.empty and not is_sample:
        with st.expander(T["t1_group_expander"]):
            st.dataframe(pt.round(4), use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# TAB 2: Critical Moves
# ---------------------------------------------------------------------------
with tab2:
    if not df_player.empty:
        st.subheader(T["t2_scatter_title"])
        scatter_src = df_player.copy()
        if len(scatter_src) > 1500:
            scatter_src = scatter_src.sample(1500, random_state=42)
        scatter_src["Difficulty"] = scatter_src["difficulty"] * 100.0
        scatter_src["Category"] = scatter_src["error_category"].map(T["errors"]).fillna(scatter_src["error_category"])
        err_domain = [T["errors"]["Best/Good"], T["errors"]["Inaccuracy"], T["errors"]["Mistake"], T["errors"]["Blunder"]]

        c_scat = (
            alt.Chart(scatter_src)
            .mark_circle(size=55, opacity=0.68)
            .encode(
                x=alt.X("Difficulty:Q", title=T["t2_axis_diff"]),
                y=alt.Y("spent:Q", title=T["t2_axis_spent"]),
                color=alt.Color(
                    "Category:N",
                    scale=alt.Scale(domain=err_domain, range=["#16A34A", "#EAB308", "#F97316", "#DC2626"]),
                    legend=alt.Legend(orient="top", title=None),
                ),
                tooltip=[
                    alt.Tooltip("move_number:Q", title=T["col_move_no"]),
                    alt.Tooltip("move_san:N", title=T["col_move"]),
                    alt.Tooltip("spent:Q", title=T["col_spent"], format=".1f"),
                    alt.Tooltip("clock:Q", title=T["col_clock"], format=".1f"),
                    alt.Tooltip("Difficulty:Q", title=T["col_diff"], format=".1f"),
                    alt.Tooltip("cpl:Q", title=T["col_cpl"], format=".0f"),
                ],
            )
            .interactive()
            .properties(height=340)
        )
        st.altair_chart(c_scat, use_container_width=True)

    st.subheader(T["t2_moves_title"])
    if rep is None or rep.empty:
        st.info(T["t2_no_moves"])
    else:
        filter_choice = st.radio(
            T["t2_filter_label"],
            options=[T["t2_filter_all"], T["t2_filter_rushed"], T["t2_filter_over"]],
            horizontal=True,
        )
        if filter_choice == T["t2_filter_rushed"]:
            filtered_rep = rep[rep["type"] == "rushing difficult position"]
        elif filter_choice == T["t2_filter_over"]:
            filtered_rep = rep[rep["type"] == "overthinking easy position"]
        else:
            filtered_rep = rep
        _render_report_table(filtered_rep)

# ---------------------------------------------------------------------------
# TAB 3: Error & Time Distribution
# ---------------------------------------------------------------------------
with tab3:
    if not df_player.empty:
        col_left, col_right = st.columns(2)

        with col_left:
            st.subheader(T["t3_err_title"])
            err_df = (
                df_player["error_category"]
                .value_counts()
                .reindex(["Best/Good", "Inaccuracy", "Mistake", "Blunder"], fill_value=0)
                .reset_index()
            )
            err_df.columns = ["raw", "Moves"]
            err_df["Category"] = err_df["raw"].map(T["errors"])
            err_df["Pct"] = 100.0 * err_df["Moves"] / max(1, err_df["Moves"].sum())
            c_err = (
                alt.Chart(err_df)
                .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
                .encode(
                    x=alt.X("Category:N", sort=list(err_df["Category"]), title=None),
                    y=alt.Y("Pct:Q", title=T["t3_share"]),
                    color=alt.Color(
                        "Category:N",
                        scale=alt.Scale(domain=list(err_df["Category"]), range=["#16A34A", "#EAB308", "#F97316", "#DC2626"]),
                        legend=None,
                    ),
                    tooltip=[
                        alt.Tooltip("Category:N", title=T["col_type"]),
                        alt.Tooltip("Moves:Q", title=T["t1_tooltip_moves"]),
                        alt.Tooltip("Pct:Q", title=T["t3_share"], format=".1f"),
                    ],
                )
                .properties(height=280)
            )
            st.altair_chart(c_err, use_container_width=True)

        with col_right:
            st.subheader(T["t3_phase_title"])
            ph_df = (
                df_player.groupby("game_phase", observed=True)
                .agg(
                    moves=("blunder", "count"),
                    avg_spent=("spent", "mean"),
                    blunder_pct=("blunder", lambda s: 100.0 * s.mean()),
                    avg_cpl=("cpl", "mean"),
                )
                .reindex(["opening", "middlegame", "endgame"])
                .dropna(how="all")
                .reset_index()
            )
            ph_df["Phase"] = ph_df["game_phase"].map(T["phases"])
            phase_order = [T["phases"]["opening"], T["phases"]["middlegame"], T["phases"]["endgame"]]
            c_ph = (
                alt.Chart(ph_df)
                .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5, color="#1B5E20")
                .encode(
                    x=alt.X("Phase:N", sort=phase_order, title=None),
                    y=alt.Y("avg_spent:Q", title=T["t3_phase_axis"]),
                    tooltip=[
                        alt.Tooltip("Phase:N", title=T["t3_phase_col"]),
                        alt.Tooltip("moves:Q", title=T["t1_tooltip_moves"]),
                        alt.Tooltip("avg_spent:Q", title=T["t3_tc_spent"], format=".1f"),
                        alt.Tooltip("blunder_pct:Q", title=T["t3_tc_blunder"], format=".1f"),
                        alt.Tooltip("avg_cpl:Q", title=T["t3_tc_cpl"], format=".1f"),
                    ],
                )
                .properties(height=280)
            )
            st.altair_chart(c_ph, use_container_width=True)

        st.subheader(T["t3_tc_title"])
        sp_df = (
            df_player.groupby("speed", observed=True)
            .agg(
                Games=("game_id", "nunique"),
                Moves=("blunder", "count"),
                Avg_Spent=("spent", "mean"),
                Blunder_Pct=("blunder", lambda s: 100.0 * s.mean()),
                Avg_CPL=("cpl", "mean"),
            )
            .reset_index()
        )
        sp_df[T["t3_tc_speed"]] = sp_df["speed"].map(T["speeds"]).fillna(sp_df["speed"])
        sp_disp = sp_df[[T["t3_tc_speed"], "Games", "Moves", "Avg_Spent", "Blunder_Pct", "Avg_CPL"]].rename(
            columns={
                "Games": T["t3_tc_games"],
                "Moves": T["t3_tc_moves"],
                "Avg_Spent": T["t3_tc_spent"],
                "Blunder_Pct": T["t3_tc_blunder"],
                "Avg_CPL": T["t3_tc_cpl"],
            }
        )
        sec = T["sec_unit"]
        st.dataframe(
            sp_disp.round(2),
            use_container_width=True,
            hide_index=True,
            column_config={
                T["t3_tc_spent"]: st.column_config.NumberColumn(T["t3_tc_spent"], format=f"%.1f {sec}"),
                T["t3_tc_blunder"]: st.column_config.NumberColumn(T["t3_tc_blunder"], format="%.1f%%"),
                T["t3_tc_cpl"]: st.column_config.NumberColumn(T["t3_tc_cpl"], format="%.1f"),
            },
        )
    elif not al.empty:
        st.subheader(T["t3_sample_al_title"])
        al_plot = al.copy()
        al_plot["Speed"] = al_plot["speed"].map(T["speeds"]).fillna(al_plot["speed"])
        c_al = (
            alt.Chart(al_plot)
            .mark_line(point=True, strokeWidth=2.5)
            .encode(
                x=alt.X("band:Q", title=T["t1_band"]),
                y=alt.Y("mean:Q", title=T["t3_sample_al_y"]),
                color=alt.Color("Speed:N", legend=alt.Legend(orient="top", title=None)),
                tooltip=[
                    alt.Tooltip("Speed:N", title=T["t1_speed_label"]),
                    alt.Tooltip("band:Q", title=T["t1_band"]),
                    alt.Tooltip("mean:Q", title=T["t3_sample_al_score"], format="+.3f"),
                    alt.Tooltip("count:Q", title=T["t3_tc_games"]),
                ],
            )
            .properties(height=340)
        )
        st.altair_chart(c_al, use_container_width=True)
    else:
        st.info(T["t3_no_data"])

# ---------------------------------------------------------------------------
# TAB 4: Downloads & Technical Details
# ---------------------------------------------------------------------------
with tab4:
    st.subheader(T["t4_dl_title"])
    d1, d2, d3, d4 = st.columns(4)
    if rep is not None and not rep.empty:
        d1.download_button(
            T["t4_dl_rep"],
            data=rep.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"{data['player']}_critical_moves.csv",
            mime="text/csv",
            use_container_width=True,
        )
    if not df_player.empty:
        d2.download_button(
            T["t4_dl_moves"],
            data=df_player.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"{data['player']}_moves.csv",
            mime="text/csv",
            use_container_width=True,
        )
    if not pt.empty:
        d3.download_button(
            T["t4_dl_pt"],
            data=pt.to_csv(index=False).encode("utf-8-sig"),
            file_name="pressure_table.csv",
            mime="text/csv",
            use_container_width=True,
        )
    if not al.empty:
        d4.download_button(
            T["t4_dl_al"],
            data=al.to_csv(index=False).encode("utf-8-sig"),
            file_name="allocation_skill.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.subheader(T["t4_perf_title"])
    sec = T["sec_unit"]
    c_t1, c_t2 = st.columns(2)
    with c_t1:
        t_rows = [
            (T["t4_fetch"], f"{timings.get('fetch_total_sec', 0):.2f} {sec}"),
            (T["t4_parse"], f"{timings.get('pgn_parse_sec', 0):.2f} {sec}"),
            (T["t4_model"], f"{timings.get('model_sec', 0):.2f} {sec}"),
            (T["t4_stats"], f"{timings.get('stats_io_sec', 0):.2f} {sec}"),
            (T["t4_total"], f"{timings.get('total_sec', 0):.2f} {sec}"),
        ]
        st.dataframe(
            pd.DataFrame(t_rows, columns=[T["t4_stage"], T["t4_duration"]]),
            use_container_width=True,
            hide_index=True,
        )
    with c_t2:
        roc = metrics.get("roc_auc")
        pr = metrics.get("pr_auc")
        brier = metrics.get("brier")
        m_rows = [
            (T["t4_mode"], T["t4_mode_disk"] if data.get("model_mode") == "loaded_from_disk" else T["t4_mode_train"]),
            ("ROC-AUC", f"{roc:.3f}" if isinstance(roc, (int, float)) and not math.isnan(roc) else "—"),
            ("PR-AUC", f"{pr:.3f}" if isinstance(pr, (int, float)) and not math.isnan(pr) else "—"),
            ("Brier", f"{brier:.4f}" if isinstance(brier, (int, float)) and not math.isnan(brier) else "—"),
        ]
        fs = data.get("fetch_stats", {})
        if "cache_hits" in fs:
            m_rows.append((T["t4_cache"], f"{fs.get('cache_hits', 0)}/{fs.get('saved_games', 0)}"))
        st.dataframe(
            pd.DataFrame(m_rows, columns=[T["t4_metric"], T["t4_value"]]),
            use_container_width=True,
            hide_index=True,
        )
