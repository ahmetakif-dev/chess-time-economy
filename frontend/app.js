const USERNAME_RE = /^[A-Za-z0-9_-]{2,32}$/;
const IS_LOCAL =
  window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
// Canlıya alırken Backend /analyze adresini PROD_API_URL içine yaz veya HTML'den window.CTE_API_URL olarak ver.
const PROD_API_URL = window.CTE_API_URL || "https://chess-time-economy-api.onrender.com/analyze";
const API_URL = IS_LOCAL
  ? `${window.location.protocol}//${window.location.hostname}:8001/analyze`
  : PROD_API_URL || `${window.location.origin}/analyze`;

const I18N = {
  tr: {
    pageTitle: "Satranç Zaman Ekonomisi",
    subtitle: "Kullanıcı adını girerek zaman baskısı altında nerede hata yaptığını ve hangi hamlelerde gereksiz süre harcadığını keşfet.",
    platform: "Platform",
    username: "Kullanıcı Adı",
    games: "Oyun Sayısı",
    submit: "Analiz Et",
    phLichess: "Örn: TheButcher001",
    phChesscom: "Örn: 1FischerwasRight",
    kpiGames: "Oyun / Hamle",
    kpiBlunder: "Blunder Oranı",
    kpiCpl: "Ortalama Hata Payı",
    kpiCplNote: "CPL · 100 ≈ 1 piyon kayıp; düşük olan daha iyidir.",
    kpiAlloc: "Allocation Skill",
    kpiAllocNote: (n) => `${n} uygun oyunda`,
    kpiRisk: "En Riskli Aralık",
    kpiRiskDefault: "Beklenenden en fazla hata yapılan süre aralığı.",
    kpiRiskNone: "Belirgin yok",
    kpiRiskNoneNote: "Hiçbir süre aralığında beklenenin üzerinde hata yok.",
    kpiNoTimeData: "Süre verisi bulunamadı.",
    kpiLowDataTag: " (düşük veri)",
    kpiRiskNote: (pp, mv, extra) => `+${pp} puan fazla hata · ${mv} hamle${extra}.`,
    tabPressure: "Zaman Baskısı",
    tabCritical: "Kritik Hamleler",
    tabBreakdown: "Hata & Süre Dağılımı",
    titlePressure: "Kalan Süreye Göre Gerçek ve Beklenen Blunder Oranı",
    titleExcess: "Fazla Blunder Oranı (Gerçek − Beklenen)",
    titleRushed: "Zor Konumda Acele Edilenler",
    descRushed: "Zamanı varken zor bir konumda hızlı oynanıp blunder yapılan en yüksek kayıplı hamleler.",
    titleOverthink: "Kolay Konumda Fazla Düşünülenler",
    descOverthink: "Zorluk modelinin kolay gördüğü konumlarda en çok süre harcanan hamleler.",
    thMove: "Hamle",
    thSpent: "Harcanan",
    thDiff: "Zorluk",
    thGame: "Oyun",
    emptyMoves: "Bu kategoride öne çıkan hamle bulunmadı.",
    openGame: "Oyunu aç",
    titleError: "Hata Kategorisi Dağılımı",
    titlePhase: "Oyun Aşamasına Göre Ortalama Hata Payı",
    descPhase: "Hamle başına ortalama kayıp (CPL); 100 ≈ 1 piyon kayıp, düşük değer daha iyidir.",
    pgnPreview: "Alınan PGN Önizlemesi",
    legendActual: "Gerçek Blunder (%)",
    legendExpected: "Beklenen (Zorluk Modeli %)",
    movesLabel: "Hamle sayısı",
    diffPoints: "puan",
    avgCplLabel: "Ortalama Hata Payı (CPL)",
    secUnit: "sn",
    cats: {
      "Best/Good": "İyi / Normal",
      Inaccuracy: "İsabetli Değil",
      Mistake: "Hata",
      Blunder: "Blunder",
    },
    phases: {
      opening: "Açılış",
      middlegame: "Oyun Ortası",
      endgame: "Oyun Sonu",
    },
    diffLabels: {
      very_easy: "Çok Kolay",
      easy: "Kolay",
      hard: "Zor",
      very_hard: "Çok Zor",
    },
    peakWarn: " Hamle sayısı az olduğu için bu oran dalgalanabilir.",
    peakNote: (label, exp, act, pp, mv, warn) =>
      `En belirgin hata artışı ${label} aralığında görülüyor: beklenen %${exp} iken gerçek %${act} (+${pp} puan, ${mv} hamle).${warn}`,
    peakNone: "Hiçbir süre aralığında beklenenin üzerinde belirgin blunder artışı görülmedi.",
    phaseTooltip: (blunder, spent, moves) => `Blunder: %${blunder} | Ort. süre: ${spent} sn (${moves} hamle)`,
    errUsername: "Kullanıcı adı 2–32 karakter olmalı (harf, rakam, '_' veya '-').",
    statusFetching: (p) => `${p === "lichess" ? "Lichess" : "Chess.com"} oyunları tarayıcından indiriliyor...`,
    statusMonth: (m) => `Chess.com arşivi okunuyor (${m}. ay)...`,
    errNoGames: "Uygun (süre bilgisi içeren) oyun bulunamadı.",
    errLichess404: (u) => `Lichess'te "${u}" kullanıcısı bulunamadı. Chess.com hesabı arıyorsan platform seçicisini kontrol et.`,
    errLichess429: "Lichess anlık hız sınırı döndü, birkaç saniye sonra tekrar dene.",
    errLichessHttp: (s) => `Lichess API hatası (HTTP ${s}).`,
    errChesscom404: (u) => `Chess.com'da "${u}" kullanıcısı bulunamadı. Lichess hesabı arıyorsan platform seçicisini kontrol et.`,
    errChesscomHttp: (s) => `Chess.com arşiv hatası (HTTP ${s}).`,
    errChesscomEmpty: (u) => `"${u}" için Chess.com'da tamamlanmış oyun arşivi yok.`,
    errNoValidMoves: (u, p) =>
      `"${u}" için ${p} üzerinde saat ve değerlendirme verisi içeren uygun oyun bulunamadı. Platform seçimini (Lichess / Chess.com) ve kullanıcı adını kontrol et.`,
    statusSf: (n, sec) => `${n} Chess.com oyunu ${sec} sn'de indirildi. Stockfish + önbellek ile değerlendiriliyor...`,
    statusAnalyzing: (n, sec) => `${n} oyun ${sec} sn'de indirildi. Analiz ediliyor...`,
    errApiDown: (n, url) => IS_LOCAL
      ? `Oyunlar indirildi (${n} oyun), ancak Python API (${url}) açık görünmüyor. PowerShell'de uvicorn komutunu başlatıp tekrar dene.`
      : `Oyunlar indirildi (${n} oyun), ancak analiz sunucusuna ulaşılamadı veya zaman aşımına uğradı. Daha az oyun seçip tekrar dene.`,
    errAnalyze: (d) => `Analiz hatası: ${d}`,
    statusWasm: (done, total, pct, w) => `Stockfish (tarayıcı · ${w} işçi): ${done}/${total} pozisyon (%${pct})`,
    doneWasm: (g, m, fs, sf, w, ch, ts) => {
      const workerPart = w > 0 ? ` · ${w} işçi` : "";
      const cachePart = ch > 0 ? ` · ${ch} önbellek` : "";
      return `Tamamlandı: ${g} oyun / ${m} hamle (${fs} sn indirme, ${Number(sf).toFixed(2)} sn tarayıcı Stockfish${workerPart}${cachePart}, ${ts} sn toplam).`;
    },
    copySummary: "Özeti Kopyala",
    copiedSummary: "Kopyalandı!",
    copyTemplate: (u, p, g, m, bl, cpl, al, risk) =>
      `${u} (${p}) — Satranç Zaman Ekonomisi\n` +
      `Oyun / Hamle: ${g} / ${m}\n` +
      `Blunder Oranı: %${bl} | Ort. CPL: ${cpl}\n` +
      `Allocation Skill: ${al}\n` +
      `En Riskli Aralık: ${risk}\n` +
      `${window.location.href}`,
    doneSf: (g, m, fs, sf, ch, fh, ts) =>
      Number(sf) > 0
        ? `Tamamlandı: ${g} oyun / ${m} hamle (${fs} sn indirme, ${Number(sf).toFixed(2)} sn Stockfish, ${ts} sn toplam).`
        : `Tamamlandı: ${g} oyun / ${m} hamle (${fs} sn indirme, ${ts} sn toplam).`,
    doneLichess: (g, m, fs, ts) =>
      `Tamamlandı: ${g} oyun / ${m} hamle (${fs} sn indirme, ${ts} sn toplam).`,
    unexpectedErr: "Beklenmeyen bir hata oluştu.",
    footerDisclaimer: "Bu araç resmi değildir; Lichess veya Chess.com ile bağlantılı değildir. Tüm oyunlar kendi tarayıcından indirilir.",
    loadingMessages: [
      "Düşünüp taşınıyor...",
      "Taşların gizli planlarını çözmeye çalışıyor...",
      "Zaman baskısı anlarında terleyen parmakları sayıyor...",
      "Stockfish kahvesini yudumlayıp hamleleri tartıyor...",
      "Gereksiz harcanan saniyeleri tek tek yakalıyor...",
      "Oyun sonundaki o meşhur paniği ölçüyor...",
      "Veziri boşta bırakmadığından emin oluyor..."
    ],
    formatClock: (s) => String(s),
    formatPct: (v) => `%${v}`,
    formatPp: (v) => `${v >= 0 ? "+" : ""}${v} puan`,
    formatAxisPp: (v) => `${v >= 0 ? "+" : ""}${v}`,
    moveCountText: (c) => `${c} hamle`,
  },
  en: {
    pageTitle: "Chess Time Economy",
    subtitle: "Enter your username to discover where time pressure hurts your accuracy and which moves cost you extra time.",
    platform: "Platform",
    username: "Username",
    games: "Games",
    submit: "Analyze",
    phLichess: "e.g. TheButcher001",
    phChesscom: "e.g. 1FischerwasRight",
    kpiGames: "Games / Moves",
    kpiBlunder: "Blunder Rate",
    kpiCpl: "Avg Error Cost",
    kpiCplNote: "CPL · 100 ≈ 1 pawn loss; lower is better.",
    kpiAlloc: "Allocation Skill",
    kpiAllocNote: (n) => `Across ${n} qualifying games`,
    kpiRisk: "Riskiest Clock Range",
    kpiRiskDefault: "Clock range with the highest excess blunder rate.",
    kpiRiskNone: "None notable",
    kpiRiskNoneNote: "No clock range exceeded expected blunder rates.",
    kpiNoTimeData: "No clock data available.",
    kpiLowDataTag: " (low sample)",
    kpiRiskNote: (pp, mv, extra) => `+${pp} pp excess blunders · ${mv} moves${extra}.`,
    tabPressure: "Time Pressure",
    tabCritical: "Critical Moves",
    tabBreakdown: "Error & Time Breakdown",
    titlePressure: "Actual vs. Expected Blunder Rate by Remaining Clock",
    titleExcess: "Excess Blunder Rate (Actual − Expected)",
    titleRushed: "Rushed Difficult Positions",
    descRushed: "Highest-loss blunders played quickly in difficult positions while time remained.",
    titleOverthink: "Overthinking Easy Positions",
    descOverthink: "Moves where the most time was spent in positions the model rated easy.",
    thMove: "Move",
    thSpent: "Time Spent",
    thDiff: "Difficulty",
    thGame: "Game",
    emptyMoves: "No flagged moves found in this category.",
    openGame: "Open game",
    titleError: "Error Category Breakdown",
    titlePhase: "Average Error Cost by Game Phase",
    descPhase: "Mean centipawn loss (CPL); 100 ≈ 1 pawn loss, lower is better.",
    pgnPreview: "Fetched PGN Preview",
    legendActual: "Actual Blunder (%)",
    legendExpected: "Expected (Difficulty Model %)",
    movesLabel: "Moves",
    diffPoints: "pp",
    avgCplLabel: "Avg Error Cost (CPL)",
    secUnit: "s",
    cats: {
      "Best/Good": "Best / Good",
      Inaccuracy: "Inaccuracy",
      Mistake: "Mistake",
      Blunder: "Blunder",
    },
    phases: {
      opening: "Opening",
      middlegame: "Middlegame",
      endgame: "Endgame",
    },
    diffLabels: {
      very_easy: "Very Easy",
      easy: "Easy",
      hard: "Hard",
      very_hard: "Very Hard",
    },
    peakWarn: " Small move count makes this rate volatile.",
    peakNote: (label, exp, act, pp, mv, warn) =>
      `Largest excess-blunder jump is in ${label}: expected ${exp}% vs actual ${act}% (+${pp} pp, ${mv} moves).${warn}`,
    peakNone: "No clock range showed a notable excess blunder spike above expectations.",
    phaseTooltip: (blunder, spent, moves) => `Blunder: ${blunder}% | Avg time: ${spent}s (${moves} moves)`,
    errUsername: "Username must be 2–32 characters (letters, digits, '_' or '-').",
    statusFetching: (p) => `Downloading ${p === "lichess" ? "Lichess" : "Chess.com"} games in your browser...`,
    statusMonth: (m) => `Reading Chess.com archive (month ${m})...`,
    errNoGames: "No valid games with clock tags found.",
    errLichess404: (u) => `Lichess user "${u}" not found. Check the platform toggle if this is a Chess.com handle.`,
    errLichess429: "Lichess rate limit hit briefly; please retry in a few seconds.",
    errLichessHttp: (s) => `Lichess API error (HTTP ${s}).`,
    errChesscom404: (u) => `Chess.com user "${u}" not found. Check the platform toggle if this is a Lichess handle.`,
    errChesscomHttp: (s) => `Chess.com archive error (HTTP ${s}).`,
    errChesscomEmpty: (u) => `No completed game archives found for "${u}" on Chess.com.`,
    errNoValidMoves: (u, p) =>
      `No valid games with both clock and evaluation data were found for "${u}" on ${p}. Double-check the selected platform (Lichess / Chess.com) and username.`,
    statusSf: (n, sec) => `Downloaded ${n} Chess.com games in ${sec}s. Evaluating with Stockfish + cache...`,
    statusAnalyzing: (n, sec) => `Downloaded ${n} games in ${sec}s. Running analysis...`,
    errApiDown: (n, url) => IS_LOCAL
      ? `Downloaded ${n} games, but the Python API (${url}) is not reachable. Start uvicorn and retry.`
      : `Downloaded ${n} games, but the analysis server did not respond or timed out. Try fewer games and retry.`,
    errAnalyze: (d) => `Analysis error: ${d}`,
    statusWasm: (done, total, pct, w) => `In-browser Stockfish (${w} workers): ${done}/${total} positions (${pct}%)`,
    doneWasm: (g, m, fs, sf, w, ch, ts) => {
      const workerPart = w > 0 ? ` · ${w} workers` : "";
      const cachePart = ch > 0 ? ` · ${ch} cached` : "";
      return `Done: ${g} games / ${m} moves (${fs}s fetch, ${Number(sf).toFixed(2)}s browser Stockfish${workerPart}${cachePart}, ${ts}s total).`;
    },
    copySummary: "Copy Summary",
    copiedSummary: "Copied!",
    copyTemplate: (u, p, g, m, bl, cpl, al, risk) =>
      `${u} (${p}) — Chess Time Economy\n` +
      `Games / Moves: ${g} / ${m}\n` +
      `Blunder Rate: ${bl}% | Avg CPL: ${cpl}\n` +
      `Allocation Skill: ${al}\n` +
      `Riskiest Clock Range: ${risk}\n` +
      `${window.location.href}`,
    doneSf: (g, m, fs, sf, ch, fh, ts) =>
      Number(sf) > 0
        ? `Done: ${g} games / ${m} moves (${fs}s fetch, ${Number(sf).toFixed(2)}s Stockfish, ${ts}s total).`
        : `Done: ${g} games / ${m} moves (${fs}s fetch, ${ts}s total).`,
    doneLichess: (g, m, fs, ts) =>
      `Done: ${g} games / ${m} moves (${fs}s fetch, ${ts}s total).`,
    unexpectedErr: "An unexpected error occurred.",
    footerDisclaimer: "This tool is unofficial and not affiliated with Lichess or Chess.com. All games are downloaded in your browser.",
    loadingMessages: [
      "Pondering the position...",
      "Decoding the secret plans of your pieces...",
      "Counting every sweaty clock-scramble second...",
      "Stockfish is sipping espresso and judging your moves...",
      "Catching those overthought easy positions red-handed...",
      "Measuring that classic endgame panic...",
      "Double-checking nobody hung a queen..."
    ],
    formatClock: (s) => String(s).replace(/\bsn\b/g, "s"),
    formatPct: (v) => `${v}%`,
    formatPp: (v) => `${v >= 0 ? "+" : ""}${v} pp`,
    formatAxisPp: (v) => `${v >= 0 ? "+" : ""}${v}`,
    moveCountText: (c) => `${c} moves`,
  },
};

let currentLang = localStorage.getItem("cte_lang") === "en" ? "en" : "tr";
let lastPayload = null;
let lastMeta = null;

const form = document.getElementById("analyze-form");
const platformEl = document.getElementById("platform");
const usernameEl = document.getElementById("username");
const maxGamesEl = document.getElementById("max-games");
const maxGamesValueEl = document.getElementById("max-games-value");
const submitBtn = document.getElementById("submit-btn");
const loadingBarEl = document.getElementById("loading-bar");
const loadingShimmerEl = document.getElementById("loading-shimmer");
const loadingProgressEl = document.getElementById("loading-progress");
const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");
const chartCardEl = document.getElementById("chart-card");
const excessCardEl = document.getElementById("excess-card");
const peakNoteEl = document.getElementById("peak-note");

let pressureChart = null;
let excessChart = null;
let errorChart = null;
let phaseChart = null;

function T() {
  return I18N[currentLang];
}

function applyStaticTranslations() {
  const t = T();
  document.documentElement.lang = currentLang;
  document.title = t.pageTitle;
  document.getElementById("page-title").textContent = t.pageTitle;
  document.getElementById("page-subtitle").textContent = t.subtitle;
  document.getElementById("lbl-platform").textContent = t.platform;
  document.getElementById("lbl-username").textContent = t.username;
  document.getElementById("lbl-games").textContent = t.games;
  submitBtn.textContent = t.submit;
  usernameEl.placeholder = platformEl.value === "lichess" ? t.phLichess : t.phChesscom;

  document.getElementById("kpi-lbl-games").textContent = t.kpiGames;
  document.getElementById("kpi-lbl-blunder").textContent = t.kpiBlunder;
  document.getElementById("kpi-lbl-cpl").textContent = t.kpiCpl;
  document.getElementById("kpi-cpl-note").textContent = t.kpiCplNote;
  document.getElementById("kpi-lbl-alloc").textContent = t.kpiAlloc;
  document.getElementById("kpi-lbl-risk").textContent = t.kpiRisk;

  document.getElementById("tab-btn-pressure").textContent = t.tabPressure;
  document.getElementById("tab-btn-critical").textContent = t.tabCritical;
  document.getElementById("tab-btn-breakdown").textContent = t.tabBreakdown;
  const copySummaryLabelEl = document.getElementById("copy-summary-label");
  if (copySummaryLabelEl) copySummaryLabelEl.textContent = t.copySummary;

  document.getElementById("title-pressure-chart").textContent = t.titlePressure;
  document.getElementById("title-excess-chart").textContent = t.titleExcess;
  document.getElementById("title-rushed").textContent = t.titleRushed;
  document.getElementById("desc-rushed").textContent = t.descRushed;
  document.getElementById("title-overthink").textContent = t.titleOverthink;
  document.getElementById("desc-overthink").textContent = t.descOverthink;
  document.getElementById("rushed-empty").textContent = t.emptyMoves;
  document.getElementById("overthink-empty").textContent = t.emptyMoves;

  document.querySelectorAll(".th-move").forEach((el) => (el.textContent = t.thMove));
  document.querySelectorAll(".th-spent").forEach((el) => (el.textContent = t.thSpent));
  document.querySelectorAll(".th-diff").forEach((el) => (el.textContent = t.thDiff));
  document.querySelectorAll(".th-game").forEach((el) => (el.textContent = t.thGame));

  document.getElementById("title-error-chart").textContent = t.titleError;
  document.getElementById("title-phase-chart").textContent = t.titlePhase;
  document.getElementById("desc-phase-chart").textContent = t.descPhase;
  document.getElementById("lbl-pgn-preview").textContent = t.pgnPreview;
  const footerDisclaimerEl = document.getElementById("footer-disclaimer");
  if (footerDisclaimerEl) footerDisclaimerEl.textContent = t.footerDisclaimer;

  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.lang === currentLang);
  });

  if (lastPayload) {
    renderAllFromPayload(lastPayload, lastMeta);
  }
}

document.querySelectorAll(".lang-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const lang = btn.dataset.lang === "en" ? "en" : "tr";
    if (lang === currentLang) return;
    currentLang = lang;
    localStorage.setItem("cte_lang", lang);
    applyStaticTranslations();
  });
});

function updateSliderVisual() {
  if (!maxGamesEl || !maxGamesValueEl) return;
  const min = Number(maxGamesEl.min) || 40;
  const max = Number(maxGamesEl.max) || 150;
  const val = Number(maxGamesEl.value) || min;
  const pct = ((val - min) / (max - min)) * 100;
  maxGamesEl.style.setProperty("--slider-pct", `${pct}%`);
  maxGamesValueEl.textContent = val;
}

if (maxGamesEl && maxGamesValueEl) {
  updateSliderVisual();
  maxGamesEl.addEventListener("input", updateSliderVisual);
}

function applySliderBounds(platform) {
  if (!maxGamesEl) return;
  if (platform === "chesscom") {
    maxGamesEl.min = "20";
    maxGamesEl.max = "100";
    maxGamesEl.step = "5";
    maxGamesEl.value = "40";
  } else {
    maxGamesEl.min = "40";
    maxGamesEl.max = "150";
    maxGamesEl.step = "5";
    maxGamesEl.value = "40";
  }
  updateSliderVisual();
}

const platformToggleEl = document.querySelector(".platform-toggle");
const platformOpts = document.querySelectorAll(".platform-opt");
if (platformToggleEl && platformOpts.length) {
  platformOpts.forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = btn.dataset.value;
      if (!val) return;
      platformEl.value = val;
      platformToggleEl.dataset.active = val;
      platformOpts.forEach((b) => b.classList.toggle("active", b === btn));
      usernameEl.placeholder = val === "lichess" ? T().phLichess : T().phChesscom;
      applySliderBounds(val);
    });
  });
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    const target = document.getElementById(btn.dataset.tab);
    if (target) target.classList.add("active");
  });
});

let loadingTicker = null;
let loadingMsgIdx = 0;
let loadingPrefix = "";

function setStatus(msg, isError = false) {
  statusEl.textContent = msg;
  statusEl.className = isError ? "status error" : "status";
}

function startLoadingTicker(prefix = "") {
  stopLoadingTicker();
  loadingPrefix = prefix;
  loadingMsgIdx = 0;
  if (loadingBarEl) loadingBarEl.classList.remove("hidden");
  const renderTick = () => {
    const msgs = T().loadingMessages;
    const witty = msgs[loadingMsgIdx % msgs.length];
    setStatus(loadingPrefix ? `${loadingPrefix} · ${witty}` : witty, false);
    loadingMsgIdx += 1;
  };
  renderTick();
  loadingTicker = setInterval(renderTick, 2600);
}

function updateLoadingPrefix(prefix) {
  loadingPrefix = prefix;
  if (!loadingTicker) {
    setStatus(prefix, false);
    return;
  }
  const msgs = T().loadingMessages;
  const idx = loadingMsgIdx > 0 ? (loadingMsgIdx - 1) % msgs.length : 0;
  setStatus(prefix ? `${prefix} · ${msgs[idx]}` : msgs[idx], false);
}

function setLoadingProgress(pct) {
  if (loadingShimmerEl) loadingShimmerEl.classList.add("hidden");
  if (loadingProgressEl) {
    loadingProgressEl.classList.remove("hidden");
    loadingProgressEl.style.width = `${Math.max(0, Math.min(100, pct))}%`;
  }
}

function resetLoadingProgress() {
  if (loadingProgressEl) {
    loadingProgressEl.style.width = "0%";
    loadingProgressEl.classList.add("hidden");
  }
  if (loadingShimmerEl) loadingShimmerEl.classList.remove("hidden");
}

function stopLoadingTicker() {
  if (loadingTicker) {
    clearInterval(loadingTicker);
    loadingTicker = null;
  }
  loadingPrefix = "";
  resetLoadingProgress();
  if (loadingBarEl) loadingBarEl.classList.add("hidden");
}

async function fetchLichessPgn(username, maxGames) {
  const t = T();
  const url =
    `https://lichess.org/api/games/user/${encodeURIComponent(username)}` +
    `?max=${maxGames}&evals=true&clocks=true&opening=true&rated=true&analysed=true&perfType=bullet,blitz,rapid`;
  const resp = await fetch(url, { headers: { Accept: "application/x-chess-pgn" } });
  if (resp.status === 404) throw new Error(t.errLichess404(username));
  if (resp.status === 429) throw new Error(t.errLichess429);
  if (!resp.ok) throw new Error(t.errLichessHttp(resp.status));
  return await resp.text();
}

async function fetchChessComPgn(username, maxGames) {
  const t = T();
  const clean = username.toLowerCase();
  const archResp = await fetch(`https://api.chess.com/pub/player/${encodeURIComponent(clean)}/games/archives`);
  if (archResp.status === 404) throw new Error(t.errChesscom404(username));
  if (!archResp.ok) throw new Error(t.errChesscomHttp(archResp.status));

  const data = await archResp.json();
  const archives = data.archives || [];
  if (!archives.length) {
    throw new Error(t.errChesscomEmpty(username));
  }

  const pgns = [];
  for (let i = archives.length - 1; i >= 0 && pgns.length < maxGames; i--) {
    updateLoadingPrefix(t.statusMonth(archives.length - i));
    const monthResp = await fetch(archives[i]);
    if (!monthResp.ok) continue;
    const monthData = await monthResp.json();
    const games = (monthData.games || []).reverse();
    for (const g of games) {
      if (g.pgn && g.pgn.includes("[%clk ")) {
        pgns.push(g.pgn);
        if (pgns.length >= maxGames) break;
      }
    }
  }
  return pgns.join("\n\n");
}

function countGames(pgnText) {
  return (pgnText.match(/^\[Event /gm) || []).length;
}

function destroyChart(ref) {
  if (ref) ref.destroy();
  return null;
}

function renderPressureCharts(clockSummary) {
  const t = T();
  if (!clockSummary || !clockSummary.length || typeof Chart === "undefined") {
    chartCardEl.classList.add("hidden");
    excessCardEl.classList.add("hidden");
    return;
  }

  const labels = clockSummary.map((r) => t.formatClock(r.clock_label));
  const actualPct = clockSummary.map((r) => Number((r.raw_blunder * 100).toFixed(2)));
  const expectedPct = clockSummary.map((r) => Number((r.expected * 100).toFixed(2)));
  const excessPct = clockSummary.map((r) => Number((r.excess * 100).toFixed(2)));
  const movesArr = clockSummary.map((r) => Number(r.moves || 0));

  const ctx = document.getElementById("pressure-chart").getContext("2d");
  pressureChart = destroyChart(pressureChart);
  pressureChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: t.legendActual,
          data: actualPct,
          borderColor: "#6ee7b7",
          backgroundColor: "rgba(110, 231, 183, 0.14)",
          borderWidth: 2.5,
          pointRadius: 4,
          pointHoverRadius: 6,
          tension: 0.22,
        },
        {
          label: t.legendExpected,
          data: expectedPct,
          borderColor: "#ff7b8b",
          backgroundColor: "rgba(255, 123, 139, 0.10)",
          borderWidth: 2.5,
          pointRadius: 4,
          pointHoverRadius: 6,
          tension: 0.22,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          position: "top",
          labels: { color: "#d8e0ff", boxWidth: 12, usePointStyle: true },
        },
        tooltip: {
          backgroundColor: "rgba(12, 16, 34, 0.94)",
          titleColor: "#f6f8ff",
          bodyColor: "#d8e0ff",
          borderColor: "rgba(138, 152, 255, 0.28)",
          borderWidth: 1,
          callbacks: {
            afterBody(items) {
              const idx = items[0]?.dataIndex ?? 0;
              return `${t.movesLabel}: ${movesArr[idx]}`;
            },
          },
        },
      },
      scales: {
        x: { ticks: { color: "#a6b2d9" }, grid: { color: "rgba(138, 152, 255, 0.08)" } },
        y: {
          beginAtZero: true,
          ticks: { color: "#a6b2d9", callback: (v) => t.formatPct(v) },
          grid: { color: "rgba(138, 152, 255, 0.10)" },
        },
      },
    },
  });

  const exCtx = document.getElementById("excess-chart").getContext("2d");
  excessChart = destroyChart(excessChart);
  excessChart = new Chart(exCtx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: t.diffPoints,
          data: excessPct,
          backgroundColor: excessPct.map((v) => (v > 0 ? "rgba(255, 123, 139, 0.72)" : "rgba(110, 231, 183, 0.68)")),
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "rgba(12, 16, 34, 0.94)",
          callbacks: {
            label: (item) => t.formatPp(item.raw),
            afterLabel: (item) => `${t.movesLabel}: ${movesArr[item.dataIndex]}`,
          },
        },
      },
      scales: {
        x: { ticks: { color: "#a6b2d9" }, grid: { display: false } },
        y: {
          ticks: { color: "#a6b2d9", callback: (v) => t.formatAxisPp(v) },
          grid: { color: "rgba(138, 152, 255, 0.10)" },
        },
      },
    },
  });

  let peak = clockSummary[0];
  for (const row of clockSummary) {
    if (Number(row.excess) > Number(peak.excess)) peak = row;
  }
  const peakExpPct = Number((Number(peak.expected) * 100).toFixed(1));
  const peakActPct = Number((Number(peak.raw_blunder) * 100).toFixed(1));
  const peakDiffPp = Number((peakActPct - peakExpPct).toFixed(1));
  if (peakDiffPp > 0) {
    const warn = Number(peak.moves) < 25 ? t.peakWarn : "";
    peakNoteEl.textContent = t.peakNote(
      t.formatClock(peak.clock_label),
      peakExpPct.toFixed(1),
      peakActPct.toFixed(1),
      peakDiffPp.toFixed(1),
      peak.moves,
      warn
    );
  } else {
    peakNoteEl.textContent = t.peakNone;
  }

  chartCardEl.classList.remove("hidden");
  excessCardEl.classList.remove("hidden");
}

const DIFF_CLASSES = {
  very_easy: "diff-very-easy",
  easy: "diff-easy",
  hard: "diff-hard",
  very_hard: "diff-very-hard",
};

const PIECE_FIGURINES = {
  K: "♔",
  Q: "♕",
  R: "♖",
  B: "♗",
  N: "♘",
};

function formatSanWithFigurines(san) {
  const s = String(san || "");
  if (!s) return "";
  return s
    .replace(/^([KQRBN])/, (_, p) => PIECE_FIGURINES[p] || p)
    .replace(/=([QRBN])/, (_, p) => `=${PIECE_FIGURINES[p] || p}`);
}

function renderMoveTable(tableId, emptyId, rows) {
  const t = T();
  const tbody = document.querySelector(`#${tableId} tbody`);
  const emptyEl = document.getElementById(emptyId);
  tbody.innerHTML = "";

  if (!rows || !rows.length) {
    emptyEl.classList.remove("hidden");
    return;
  }
  emptyEl.classList.add("hidden");

  for (const r of rows) {
    const tr = document.createElement("tr");

    const moveTd = document.createElement("td");
    moveTd.className = "move-cell";
    moveTd.textContent = `${r.move_number}. ${formatSanWithFigurines(r.move_san)}`;
    moveTd.title = `${r.move_number}. ${r.move_san}`;
    tr.appendChild(moveTd);

    const spentTd = document.createElement("td");
    spentTd.textContent = `${Number(r.spent || 0).toFixed(1)} ${t.secUnit}`;
    tr.appendChild(spentTd);

    const diffTd = document.createElement("td");
    const fallback = r.type === "overthinking easy position" ? "easy" : "hard";
    const key = DIFF_CLASSES[r.difficulty_level] ? r.difficulty_level : fallback;
    const badge = document.createElement("span");
    badge.className = `diff-badge ${DIFF_CLASSES[key]}`;
    badge.textContent = t.diffLabels[key];
    diffTd.appendChild(badge);
    tr.appendChild(diffTd);

    const gameTd = document.createElement("td");
    const gid = String(r.game_id || "");
    if (gid.startsWith("https://")) {
      const a = document.createElement("a");
      a.href = gid;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = t.openGame;
      gameTd.appendChild(a);
    } else {
      gameTd.textContent = gid || "—";
    }
    tr.appendChild(gameTd);

    tbody.appendChild(tr);
  }
}

function renderBreakdownCharts(errorCounts, phaseSummary) {
  const t = T();
  if (typeof Chart === "undefined") return;

  if (errorCounts && errorCounts.length) {
    const eCtx = document.getElementById("error-chart").getContext("2d");
    errorChart = destroyChart(errorChart);
    errorChart = new Chart(eCtx, {
      type: "doughnut",
      data: {
        labels: errorCounts.map((e) => t.cats[e.category] || e.category),
        datasets: [
          {
            data: errorCounts.map((e) => e.count),
            backgroundColor: ["#6ee7b7", "#7c87ff", "#f6c177", "#ff7b8b"],
            borderColor: "rgba(16, 20, 40, 0.9)",
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom", labels: { color: "#d8e0ff", boxWidth: 12 } },
          tooltip: {
            callbacks: {
              label: (item) => {
                const row = errorCounts[item.dataIndex];
                return `${t.moveCountText(row.count)} (${t.formatPct(row.pct)})`;
              },
            },
          },
        },
      },
    });
  }

  if (phaseSummary && phaseSummary.length) {
    const pCtx = document.getElementById("phase-chart").getContext("2d");
    phaseChart = destroyChart(phaseChart);
    phaseChart = new Chart(pCtx, {
      type: "bar",
      data: {
        labels: phaseSummary.map((p) => t.phases[p.phase] || p.phase),
        datasets: [
          {
            label: t.avgCplLabel,
            data: phaseSummary.map((p) => p.avg_cpl),
            backgroundColor: ["#7c87ff", "#9b7dff", "#6ee7b7"],
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              afterLabel: (item) => {
                const row = phaseSummary[item.dataIndex];
                return t.phaseTooltip(row.blunder_rate_pct, row.avg_spent, row.moves);
              },
            },
          },
        },
        scales: {
          x: { ticks: { color: "#a6b2d9" }, grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: { color: "#a6b2d9" },
            grid: { color: "rgba(138, 152, 255, 0.10)" },
          },
        },
      },
    });
  }
}

function renderAllFromPayload(payload, meta) {
  const t = T();
  document.getElementById("kpi-games-moves").textContent = `${payload.games} / ${payload.moves}`;
  document.getElementById("kpi-blunder").textContent = t.formatPct(payload.blunder_rate_pct.toFixed(1));
  document.getElementById("kpi-cpl").textContent = `${Math.round(payload.avg_cpl)}`;
  document.getElementById("kpi-alloc").textContent =
    payload.allocation_skill !== null
      ? `${payload.allocation_skill >= 0 ? "+" : ""}${payload.allocation_skill.toFixed(3)}`
      : "—";
  document.getElementById("kpi-alloc-note").textContent =
    payload.allocation_games ? t.kpiAllocNote(payload.allocation_games) : "";

  const thEl = document.getElementById("kpi-threshold");
  const thNoteEl = document.getElementById("kpi-threshold-note");
  const cs = payload.clock_summary || [];
  let worst = null;
  for (const row of cs) {
    if (worst === null || Number(row.excess) > Number(worst.excess)) worst = row;
  }

  if (worst) {
    const worstExpPct = Number((Number(worst.expected) * 100).toFixed(1));
    const worstActPct = Number((Number(worst.raw_blunder) * 100).toFixed(1));
    const worstDiffPp = Number((worstActPct - worstExpPct).toFixed(1));
    if (worstDiffPp > 0) {
      const pp = worstDiffPp.toFixed(1);
      const mv = Number(worst.moves || 0);
      thEl.textContent = t.formatClock(worst.clock_label);
      const extraNote = mv < 25 ? t.kpiLowDataTag : "";
      thNoteEl.textContent = t.kpiRiskNote(pp, mv, extraNote);
    } else {
      thEl.textContent = t.kpiRiskNone;
      thNoteEl.textContent = t.kpiRiskNoneNote;
    }
  } else if (cs.length > 0) {
    thEl.textContent = t.kpiRiskNone;
    thNoteEl.textContent = t.kpiRiskNoneNote;
  } else {
    thEl.textContent = "—";
    thNoteEl.textContent = t.kpiNoTimeData;
  }

  renderPressureCharts(payload.clock_summary);

  const report = payload.report || [];
  renderMoveTable(
    "rushed-table",
    "rushed-empty",
    report.filter((r) => r.type === "rushing difficult position")
  );
  renderMoveTable(
    "overthink-table",
    "overthink-empty",
    report.filter((r) => r.type === "overthinking easy position")
  );

  renderBreakdownCharts(payload.error_counts, payload.phase_summary);

  if (meta) {
    const sf = payload.stockfish_stats;
    if (meta.wasm) {
      setStatus(
        t.doneWasm(
          payload.games,
          payload.moves,
          meta.fetchSec,
          meta.wasm.stockfishSec,
          meta.wasm.workers,
          meta.wasm.cacheHits || 0,
          meta.totalSec
        )
      );
    } else if (sf) {
      setStatus(t.doneSf(payload.games, payload.moves, meta.fetchSec, sf.stockfish_sec, sf.cache_hits, sf.fen_cache_hits, meta.totalSec));
    } else {
      setStatus(t.doneLichess(payload.games, payload.moves, meta.fetchSec, meta.totalSec));
    }
  }
}

function resetKpis(gameCount) {
  document.getElementById("kpi-games-moves").textContent = `${gameCount} / —`;
  document.getElementById("kpi-blunder").textContent = "—";
  document.getElementById("kpi-cpl").textContent = "—";
  document.getElementById("kpi-alloc").textContent = "—";
  document.getElementById("kpi-alloc-note").textContent = "";
  document.getElementById("kpi-threshold").textContent = "—";
  document.getElementById("kpi-threshold-note").textContent = T().kpiRiskDefault;
  chartCardEl.classList.add("hidden");
  excessCardEl.classList.add("hidden");
  renderMoveTable("rushed-table", "rushed-empty", []);
  renderMoveTable("overthink-table", "overthink-empty", []);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const t = T();
  const platform = platformEl.value;
  const username = usernameEl.value.trim();
  const minAllowed = platform === "chesscom" ? 20 : 40;
  const maxAllowed = platform === "chesscom" ? 100 : 150;
  const maxGames = Math.max(minAllowed, Math.min(maxAllowed, Number(maxGamesEl.value) || minAllowed));

  if (!USERNAME_RE.test(username)) {
    setStatus(t.errUsername, true);
    return;
  }

  submitBtn.disabled = true;
  resultsEl.classList.add("hidden");
  startLoadingTicker(t.statusFetching(platform));

  const t0 = performance.now();
  try {
    const pgn =
      platform === "lichess"
        ? await fetchLichessPgn(username, maxGames)
        : await fetchChessComPgn(username, maxGames);

    const gameCount = countGames(pgn);
    const fetchSec = ((performance.now() - t0) / 1000).toFixed(2);
    if (gameCount === 0) {
      throw new Error(t.errNoGames);
    }

    document.getElementById("pgn-preview").textContent =
      pgn.slice(0, 1400) + (pgn.length > 1400 ? "\n..." : "");
    resetKpis(gameCount);
    resultsEl.classList.remove("hidden");

    let pgnToSend = pgn;
    let wasmMeta = null;

    if (platform === "chesscom" && typeof window.evaluateChessComWithWasm === "function") {
      startLoadingTicker(t.statusSf(gameCount, fetchSec));
      const wasmRes = await window.evaluateChessComWithWasm(pgn, {
        depth: 9,
        moveTimeMs: 60,
        onProgress: (done, total, pct, workers) => {
          setLoadingProgress(pct);
          updateLoadingPrefix(t.statusWasm(done, total, pct, workers));
        },
      });
      if (wasmRes && wasmRes.pgn) {
        pgnToSend = wasmRes.pgn;
        wasmMeta = wasmRes;
      }
      resetLoadingProgress();
    }

    startLoadingTicker(
      platform === "chesscom" && !wasmMeta
        ? t.statusSf(gameCount, fetchSec)
        : t.statusAnalyzing(gameCount, fetchSec)
    );

    let apiResp;
    try {
      apiResp = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username,
          pgn: pgnToSend,
          platform,
          max_games: maxGames,
          stockfish_depth: 10,
        }),
      });
    } catch {
      throw new Error(t.errApiDown(gameCount, API_URL));
    }

    const payload = await apiResp.json();
    if (!apiResp.ok) {
      const detail = String(payload?.detail || "");
      if (apiResp.status === 422 || /No valid (moves|games)/i.test(detail)) {
        const pName = platform === "chesscom" ? "Chess.com" : "Lichess";
        throw new Error(t.errNoValidMoves(username, pName));
      }
      throw new Error(t.errAnalyze(detail || `HTTP ${apiResp.status}`));
    }

    const totalSec = ((performance.now() - t0) / 1000).toFixed(2);
    lastPayload = payload;
    lastMeta = { fetchSec, totalSec, wasm: wasmMeta, platform };
    stopLoadingTicker();
    renderAllFromPayload(payload, lastMeta);
  } catch (err) {
    stopLoadingTicker();
    setStatus(err.message || t.unexpectedErr, true);
  } finally {
    stopLoadingTicker();
    submitBtn.disabled = false;
  }
});

const copySummaryBtn = document.getElementById("copy-summary-btn");
if (copySummaryBtn) {
  let copyTimer = null;
  copySummaryBtn.addEventListener("click", async () => {
    if (!lastPayload) return;
    const t = T();
    const p = lastMeta?.platform === "chesscom" ? "Chess.com" : "Lichess";
    const al =
      lastPayload.allocation_skill !== null
        ? `${lastPayload.allocation_skill >= 0 ? "+" : ""}${lastPayload.allocation_skill.toFixed(3)}`
        : "—";
    const riskText = document.getElementById("kpi-threshold").textContent || "—";
    const text = t.copyTemplate(
      lastPayload.username,
      p,
      lastPayload.games,
      lastPayload.moves,
      lastPayload.blunder_rate_pct.toFixed(1),
      Math.round(lastPayload.avg_cpl),
      al,
      riskText
    );
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
      } catch {}
      document.body.removeChild(ta);
    }
    const labelEl = document.getElementById("copy-summary-label");
    if (labelEl) labelEl.textContent = t.copiedSummary;
    copySummaryBtn.classList.add("copied");
    if (copyTimer) clearTimeout(copyTimer);
    copyTimer = setTimeout(() => {
      if (labelEl) labelEl.textContent = T().copySummary;
      copySummaryBtn.classList.remove("copied");
    }, 2000);
  });
}

applyStaticTranslations();
