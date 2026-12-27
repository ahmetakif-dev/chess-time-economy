/* Browser-side Stockfish WASM evaluator for Chess.com PGNs.
 * Uses single-threaded stockfish-19-lite-single (no COOP/COEP headers needed, works natively on GitHub Pages)
 * with a parallel Web Worker pool (1 worker per core, up to 4 workers), 4-field FEN deduplication,
 * IndexedDB eval caching, and forced-move shortcuts. Gracefully returns null if vendor files are missing.
 */
(function () {
  const WASM_JS_PATH = "vendor/stockfish-19-lite-single.js";
  const WASM_BIN_PATH = "vendor/stockfish-19-lite-single.wasm";
  const CHESS_JS_ESM = "https://cdn.jsdelivr.net/npm/chess.js@1.0.0-beta.8/+esm";
  const CACHE_DB_NAME = "cte_wasm_cache";
  const CACHE_DB_VERSION = 1;
  const CACHE_STORE_NAME = "evals";

  let _assetsAvailable = null;
  let _chessMod = null;
  let _cacheDbPromise = null;

  function openEvalCacheDb() {
    if (typeof indexedDB === "undefined") return Promise.resolve(null);
    if (_cacheDbPromise) return _cacheDbPromise;
    _cacheDbPromise = new Promise((resolve) => {
      try {
        const req = indexedDB.open(CACHE_DB_NAME, CACHE_DB_VERSION);
        req.onupgradeneeded = () => {
          const db = req.result;
          if (!db.objectStoreNames.contains(CACHE_STORE_NAME)) {
            db.createObjectStore(CACHE_STORE_NAME);
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
    return _cacheDbPromise;
  }

  function readCachedEvals(db, keys) {
    if (!db || !keys.length) return Promise.resolve(new Map());
    return new Promise((resolve) => {
      const hits = new Map();
      try {
        const tx = db.transaction(CACHE_STORE_NAME, "readonly");
        const store = tx.objectStore(CACHE_STORE_NAME);
        for (const k of keys) {
          const req = store.get(k);
          req.onsuccess = () => {
            if (req.result && typeof req.result === "object") {
              hits.set(k, req.result);
            }
          };
        }
        tx.oncomplete = () => resolve(hits);
        tx.onerror = () => resolve(hits);
      } catch {
        resolve(hits);
      }
    });
  }

  function writeCachedEvals(db, entries) {
    if (!db || !entries.length) return Promise.resolve();
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(CACHE_STORE_NAME, "readwrite");
        const store = tx.objectStore(CACHE_STORE_NAME);
        for (const [k, score] of entries) {
          store.put(score, k);
        }
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
      } catch {
        resolve();
      }
    });
  }

  function fen4(fen) {
    return fen.split(" ").slice(0, 4).join(" ");
  }

  function sideToMove(fen) {
    return fen.split(" ")[1] === "b" ? "b" : "w";
  }

  function splitGames(pgnText) {
    const chunks = pgnText.split(/(?=\[Event\s)/g);
    return chunks.map((c) => c.trim()).filter((c) => c.startsWith("[Event "));
  }

  function extractHeaders(gamePgn) {
    const lines = gamePgn.split(/\r?\n/);
    const headerLines = [];
    let bodyStart = 0;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trim();
      if (line.startsWith("[") && line.endsWith("]")) {
        headerLines.push(line);
        bodyStart = i + 1;
      } else if (line === "" && headerLines.length > 0) {
        bodyStart = i + 1;
        break;
      } else if (line !== "") {
        break;
      }
    }
    return {
      headers: headerLines.join("\n"),
      body: lines.slice(bodyStart).join(" "),
    };
  }

  function extractClockTags(body) {
    const clocks = [];
    const re = /\{[^}]*\[%clk\s+([^\]]+)\][^}]*\}/g;
    let m;
    while ((m = re.exec(body)) !== null) {
      clocks.push(m[1].trim());
    }
    return clocks;
  }

  function formatEvalTag(ev) {
    if (!ev) return "";
    if (ev.mate !== null && ev.mate !== undefined) {
      return `[%eval #${ev.mate}]`;
    }
    if (ev.cp !== null && ev.cp !== undefined) {
      return `[%eval ${(ev.cp / 100).toFixed(2)}]`;
    }
    return "";
  }

  async function checkAssets() {
    if (_assetsAvailable !== null) return _assetsAvailable;
    try {
      const [jsResp, wasmResp] = await Promise.all([
        fetch(WASM_JS_PATH, { method: "HEAD" }),
        fetch(WASM_BIN_PATH, { method: "HEAD" }),
      ]);
      _assetsAvailable = jsResp.ok && wasmResp.ok;
    } catch {
      _assetsAvailable = false;
    }
    return _assetsAvailable;
  }

  async function loadChessModule() {
    if (!_chessMod) {
      _chessMod = await import(CHESS_JS_ESM);
    }
    return _chessMod.Chess;
  }

  function createEngineWorker(depth, moveTimeMs) {
    return new Promise((resolve, reject) => {
      const worker = new Worker(WASM_JS_PATH);
      let ready = false;
      let currentResolve = null;
      let lastScore = { cp: 0, mate: null };
      let currentTurn = "w";

      const timer = setTimeout(() => {
        if (!ready) {
          worker.terminate();
          reject(new Error("Stockfish WASM init timeout"));
        }
      }, 15000);

      worker.onmessage = (e) => {
        const line = typeof e.data === "string" ? e.data : "";
        if (!ready) {
          if (line.includes("uciok")) {
            worker.postMessage("setoption name Hash value 16");
            worker.postMessage("isready");
          } else if (line.includes("readyok")) {
            ready = true;
            clearTimeout(timer);
            resolve({
              evalFen(fen) {
                return new Promise((res) => {
                  lastScore = { cp: 0, mate: null };
                  currentTurn = sideToMove(fen);
                  currentResolve = res;
                  worker.postMessage(`position fen ${fen}`);
                  worker.postMessage(`go depth ${depth} movetime ${moveTimeMs}`);
                });
              },
              terminate() {
                try {
                  worker.postMessage("quit");
                } catch {}
                worker.terminate();
              },
            });
          }
          return;
        }

        if (line.startsWith("info ") && line.includes(" score ")) {
          const mateM = line.match(/score mate (-?\d+)/);
          const cpM = line.match(/score cp (-?\d+)/);
          const sign = currentTurn === "b" ? -1 : 1;
          if (mateM) {
            lastScore = { cp: null, mate: Number(mateM[1]) * sign };
          } else if (cpM) {
            lastScore = { cp: Number(cpM[1]) * sign, mate: null };
          }
        } else if (line.startsWith("bestmove") && currentResolve) {
          const fn = currentResolve;
          currentResolve = null;
          fn(lastScore);
        }
      };

      worker.onerror = (err) => {
        clearTimeout(timer);
        worker.terminate();
        reject(err);
      };

      worker.postMessage("uci");
    });
  }

  /**
   * Evaluates raw Chess.com PGN games in the browser with parallel Stockfish WASM workers.
   * Returns { pgn, stockfishSec, totalFens, uniqueFens, forcedSkips, workers } or null on fallback.
   */
  window.evaluateChessComWithWasm = async function evaluateChessComWithWasm(rawPgn, opts = {}) {
    const ok = await checkAssets();
    if (!ok) return null;

    const depth = opts.depth || 9;
    const moveTimeMs = opts.moveTimeMs || 60;
    const onProgress = typeof opts.onProgress === "function" ? opts.onProgress : () => {};

    const t0 = performance.now();
    let Chess;
    try {
      Chess = await loadChessModule();
    } catch {
      return null;
    }

    const rawGames = splitGames(rawPgn);
    if (!rawGames.length) return null;

    // 1. Parse all games into SAN + clock + 4-field FEN sequences
    const parsedGames = [];
    const uniqueFenMap = new Map(); // fen4 -> fullFen
    let forcedSkips = 0;

    for (const raw of rawGames) {
      const { headers, body } = extractHeaders(raw);
      const clocks = extractClockTags(body);
      const chess = new Chess();
      try {
        chess.loadPgn(raw);
      } catch {
        continue;
      }

      const history = chess.history({ verbose: true });
      const resultMatch = raw.match(/\[Result\s+"([^"]+)"\]/);
      const result = resultMatch ? resultMatch[1] : "*";

      const replay = new Chess();
      const plies = [];
      for (let i = 0; i < history.length; i++) {
        const mv = history[i];
        const isForced = replay.moves().length === 1;
        replay.move(mv);
        const fullFen = replay.fen();
        const key = fen4(fullFen);
        const clk = clocks[i] || null;
        if (isForced && i > 0) {
          forcedSkips += 1;
        } else if (!uniqueFenMap.has(key)) {
          uniqueFenMap.set(key, fullFen);
        }
        plies.push({
          san: mv.san,
          clk,
          fenKey: key,
          isForced: isForced && i > 0,
        });
      }

      if (plies.length > 0) {
        parsedGames.push({ headers, result, plies });
      }
    }

    const tasks = Array.from(uniqueFenMap.entries()); // [fenKey, fullFen]
    const totalTasks = tasks.length;
    if (totalTasks === 0) return null;

    // 2. Check IndexedDB cache keyed by depth + 4-field FEN
    const evalCache = new Map();
    const cachePrefix = `d${depth}:`;
    const db = await openEvalCacheDb();
    const dbKeys = tasks.map(([key]) => `${cachePrefix}${key}`);
    const dbHits = await readCachedEvals(db, dbKeys);
    const missingTasks = [];
    let cacheHits = 0;

    for (const [key, fullFen] of tasks) {
      const hit = dbHits.get(`${cachePrefix}${key}`);
      if (hit) {
        evalCache.set(key, hit);
        cacheHits += 1;
      } else {
        missingTasks.push([key, fullFen]);
      }
    }

    // 3. Spin up parallel single-threaded WASM workers only for uncached FENs
    const missingCount = missingTasks.length;
    const maxWorkers = Math.min(4, Math.max(1, (navigator.hardwareConcurrency || 2) - 1));
    const workerCount = missingCount > 0 ? Math.min(maxWorkers, missingCount) : 0;
    const newCacheEntries = [];

    if (workerCount > 0) {
      let workers = [];
      try {
        workers = await Promise.all(
          Array.from({ length: workerCount }, () => createEngineWorker(depth, moveTimeMs))
        );
      } catch {
        workers.forEach((w) => w.terminate());
        return null;
      }

      let nextIdx = 0;
      let doneCount = 0;
      onProgress(0, missingCount, 0, workerCount);

      try {
        await Promise.all(
          workers.map(async (w) => {
            while (true) {
              const idx = nextIdx++;
              if (idx >= missingCount) break;
              const [key, fullFen] = missingTasks[idx];
              const score = await w.evalFen(fullFen);
              evalCache.set(key, score);
              newCacheEntries.push([`${cachePrefix}${key}`, score]);
              doneCount += 1;
              if (doneCount % 5 === 0 || doneCount === missingCount) {
                const pct = Math.round((doneCount / missingCount) * 100);
                onProgress(doneCount, missingCount, pct, workerCount);
              }
            }
          })
        );
      } finally {
        workers.forEach((w) => w.terminate());
      }

      if (newCacheEntries.length > 0) {
        writeCachedEvals(db, newCacheEntries);
      }
    }

    // 4. Reconstruct annotated PGN with {[%eval ...] [%clk ...]}
    const annotatedGames = [];
    for (const g of parsedGames) {
      const tokens = [];
      let prevEval = null;
      for (let i = 0; i < g.plies.length; i++) {
        const p = g.plies[i];
        const moveNum = Math.floor(i / 2) + 1;
        const isWhite = i % 2 === 0;
        const ev = p.isForced && prevEval ? prevEval : evalCache.get(p.fenKey) || prevEval;
        prevEval = ev;

        const tags = [];
        const evTag = formatEvalTag(ev);
        if (evTag) tags.push(evTag);
        if (p.clk) tags.push(`[%clk ${p.clk}]`);

        const prefix = isWhite ? `${moveNum}. ` : "";
        const comment = tags.length ? ` { ${tags.join(" ")} }` : "";
        tokens.push(`${prefix}${p.san}${comment}`);
      }
      annotatedGames.push(`${g.headers}\n\n${tokens.join(" ")} ${g.result}`);
    }

    const stockfishSec = Number(((performance.now() - t0) / 1000).toFixed(2));
    return {
      pgn: annotatedGames.join("\n\n"),
      stockfishSec,
      uniqueFens: totalTasks,
      cacheHits,
      forcedSkips,
      workers: workerCount,
    };
  };
})();
