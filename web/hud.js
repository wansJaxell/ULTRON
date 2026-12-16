// ULTRON HUD: kenar panelleri. Her şekil gerçek veriden çizilir (sunucu telemetrisi, mikrofon, ULTRON sesi).
const RED = "#ff2a1a";
const HOT = "#ff6644";
const DIM = "rgba(255, 60, 30, 0.28)";
const GRID = "rgba(255, 60, 30, 0.10)";
const HIST = 90; // grafik geçmişi (saniye)

const $ = (id) => document.getElementById(id);

const STATE_TR = { sleep: "UYKUDA — \"ULTRON\" DE", listening: "DİNLİYOR", asking: "CEVAP BEKLİYOR — EVET / HAYIR", hearing: "DUYUYOR", thinking: "DÜŞÜNÜYOR", working: "ÇALIŞIYOR", speaking: "KONUŞUYOR", idle: "BEKLEMEDE" };
const ICON = { write: "✎", edit: "✎", read: "◉", exec: "▶", search: "⌕", fetch: "⇩", browser: "◎", research: "⌕", image: "▣", warn: "!", other: "•" };
const MAX_OPS = 9;

function fitCanvas(c) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = c.clientWidth;
  const h = c.clientHeight;
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
  }
  const ctx = c.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w, h };
}

function grid(ctx, w, h, cols = 8, rows = 4) {
  ctx.strokeStyle = GRID;
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let i = 1; i < cols; i++) {
    const x = Math.round((i / cols) * w) + 0.5;
    ctx.moveTo(x, 0);
    ctx.lineTo(x, h);
  }
  for (let i = 1; i < rows; i++) {
    const y = Math.round((i / rows) * h) + 0.5;
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
  }
  ctx.stroke();
}

function series(ctx, w, h, data, max, color, fill) {
  if (data.length < 2) return;
  ctx.beginPath();
  data.forEach((v, i) => {
    const x = (i / (HIST - 1)) * w;
    const y = h - (Math.min(v ?? 0, max) / max) * (h - 4) - 2;
    i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
  });
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.shadowColor = color;
  ctx.shadowBlur = 6;
  ctx.stroke();
  ctx.shadowBlur = 0;
  if (fill) {
    ctx.lineTo(((data.length - 1) / (HIST - 1)) * w, h);
    ctx.lineTo(0, h);
    ctx.fillStyle = fill;
    ctx.fill();
  }
}

function push(arr, v) {
  arr.push(v);
  if (arr.length > HIST) arr.shift();
}

const fmt = (v, d = 0, unit = "") => (v == null ? "--" : `${Number(v).toFixed(d)}${unit}`);
const pad = (n) => String(n).padStart(2, "0");

export function createHud() {
  const hist = { cpu: [], ram: [], gpu: [], vram: [] };
  const lat = []; // son turların ilk-ses gecikmesi (ms)
  let state = "idle";
  let mic = null;
  let out = null;
  const t0 = Date.now();
  let lastFrame = 0;
  const ops = []; // etkinlik satırları (en yeni sonda)
  let work = { active: false, who: "", since: 0 };
  let turns = 0;

  // Sinir ağı: katmanlar, ateşlenen bağlar
  const layers = [4, 7, 7, 5, 3];
  const edges = [];
  for (let l = 0; l < layers.length - 1; l++)
    for (let a = 0; a < layers[l]; a++) for (let b = 0; b < layers[l + 1]; b++) edges.push({ l, a, b, heat: 0 });
  const nodeHeat = layers.map((n) => new Array(n).fill(0));

  const micBytes = new Uint8Array(1024);
  const micFloat = new Float32Array(1024);
  const outFreq = new Uint8Array(512);

  function level(an) {
    if (!an) return 0;
    an.getFloatTimeDomainData(micFloat);
    let s = 0;
    for (let i = 0; i < micFloat.length; i += 4) s += micFloat[i] * micFloat[i];
    return Math.sqrt(s / (micFloat.length / 4));
  }

  // --- veri girişleri ---
  function onTelemetry(m) {
    push(hist.cpu, m.cpu);
    push(hist.ram, m.ram_total_gb ? (m.ram_used_gb / m.ram_total_gb) * 100 : null);
    push(hist.gpu, m.gpu);
    push(hist.vram, m.vram_total_gb ? (m.vram_used_gb / m.vram_total_gb) * 100 : null);
    $("v-cpu").textContent = fmt(m.cpu, 0, "%");
    $("v-ram").textContent = `${fmt(m.ram_used_gb, 1)} / ${fmt(m.ram_total_gb, 1)} GB`;
    $("v-gpu").textContent = fmt(m.gpu, 0, "%");
    $("v-vram").textContent = `${fmt(m.vram_used_gb, 1)} / ${fmt(m.vram_total_gb, 1)} GB`;
  }
  function onInfo(m) {
    $("k-model").textContent = (m.model || "--").toUpperCase();
  }
  function onMetrics(m) {
    turns++;
    lat.push(m.first_audio_ms);
    if (lat.length > 12) lat.shift();
    $("k-stt").textContent = `${m.stt_ms} ms`;
    $("k-first").textContent = `${(m.first_audio_ms / 1000).toFixed(2)} s`;
    $("k-turns").textContent = String(turns);
  }
  function onStatus(s, linkDown) {
    const core = !linkDown && s.core;
    $("k-core").textContent = core ? "ONLINE" : "OFFLINE";
    $("k-core").dataset.bad = core ? "" : "1";
    $("k-voice").textContent = s.tts ? "ONLINE" : "OFFLINE";
    $("k-voice").dataset.bad = s.tts ? "" : "1";
    $("k-gpu").textContent = s.gpu_busy ? "MEŞGUL" : "HAZIR";
    $("k-gpu").dataset.bad = s.gpu_busy ? "1" : "";
  }
  function setState(s) {
    state = s;
    $("bar-state").textContent = STATE_TR[s] || s;
    document.body.dataset.state = s;
  }

  // --- çizim ---
  function drawGraph(id, a, b, colA, colB) {
    const { ctx, w, h } = fitCanvas($(id));
    ctx.clearRect(0, 0, w, h);
    grid(ctx, w, h, 9, 4);
    series(ctx, w, h, b, 100, colB, null);
    series(ctx, w, h, a, 100, colA, "rgba(255, 42, 26, 0.10)");
  }

  function drawScope() {
    const { ctx, w, h } = fitCanvas($("c-mic"));
    ctx.clearRect(0, 0, w, h);
    grid(ctx, w, h, 12, 2);
    if (!mic) return;
    mic.getByteTimeDomainData(micBytes);
    ctx.beginPath();
    for (let i = 0; i < micBytes.length; i += 4) {
      const x = (i / micBytes.length) * w;
      const y = h / 2 + ((micBytes[i] - 128) / 128) * (h / 2) * 2.5;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }
    ctx.strokeStyle = state === "hearing" ? HOT : RED;
    ctx.lineWidth = 1.4;
    ctx.shadowColor = RED;
    ctx.shadowBlur = 8;
    ctx.stroke();
    ctx.shadowBlur = 0;
  }

  function drawSpectrum() {
    const { ctx, w, h } = fitCanvas($("c-out"));
    ctx.clearRect(0, 0, w, h);
    grid(ctx, w, h, 12, 3);
    if (!out) return;
    out.getByteFrequencyData(outFreq);
    const bars = 48;
    const bw = w / bars;
    for (let i = 0; i < bars; i++) {
      const v = outFreq[Math.floor((i / bars) * 160)] / 255;
      const bh = Math.max(1, v * h);
      ctx.fillStyle = v > 0.6 ? HOT : RED;
      ctx.globalAlpha = 0.35 + v * 0.65;
      ctx.fillRect(i * bw + 1, h - bh, bw - 2, bh);
    }
    ctx.globalAlpha = 1;
  }

  // --- etkinlik penceresi: ULTRON'un gerçekten yaptığı işler ---
  function renderOps() {
    const list = $("ops-list");
    list.replaceChildren(
      ...ops.map((o) => {
        const li = document.createElement("li");
        li.className = !o.ok ? "err" : o.phase === "start" ? "run" : "ok";
        if (o.who === "YARDIMCI") li.classList.add("helper");
        const cell = (tag, text, cls) => {
          const el = document.createElement(tag);
          el.textContent = text;
          if (cls) el.className = cls;
          return el;
        };
        li.append(cell("time", o.time), cell("i", ICON[o.kind] || ICON.other), cell("b", o.label), cell("span", o.target, "target"));
        if (o.who === "YARDIMCI") li.append(cell("em", "YRD"));
        return li;
      }),
    );
  }
  function onActivity(m) {
    const i = ops.findIndex((o) => o.id === m.id);
    if (i >= 0) ops[i] = m;
    else ops.push(m);
    while (ops.length > MAX_OPS) ops.shift();
    renderOps();
  }
  function onJobs(items) {
    const el = $("ops-jobs");
    el.textContent = items && items.length ? `${items.length} · ${items.map((j) => j.name).join(", ")}` : "—";
    el.dataset.bad = "";
  }
  function onWork(m) {
    if (m.folder) $("ops-folder").textContent = m.folder;
    if (m.active === undefined) return;
    work = { active: m.active, who: m.who || "", since: m.active ? Date.now() : 0 };
    if (!m.active) $("ops-state").textContent = "BEKLEMEDE";
  }
  function drawWork() {
    if (!work.active) return;
    const s = Math.floor((Date.now() - work.since) / 1000);
    const who = work.who === "YARDIMCI" ? "YARDIMCI " : "";
    $("ops-state").textContent = `${who}ÇALIŞIYOR ${pad(Math.floor(s / 60))}:${pad(s % 60)}`;
  }

  function drawNet(dt) {
    const { ctx, w, h } = fitCanvas($("c-net"));
    ctx.clearRect(0, 0, w, h);
    const lv = state === "speaking" ? level(out) * 6 : state === "hearing" ? level(mic) * 10 : 0;
    const rate = ({ sleep: 0.002, listening: 0.01, asking: 0.03, hearing: 0.05, thinking: 0.22, working: 0.3, speaking: 0.06 }[state] ?? 0.005) + lv * 0.2;
    const pos = (l, i) => [((l + 0.5) / layers.length) * w, ((i + 1) / (layers[l] + 1)) * h];
    const decay = Math.pow(0.04, dt);
    for (const e of edges) {
      if (Math.random() < rate * 0.15) {
        e.heat = 1;
        nodeHeat[e.l + 1][e.b] = 1;
        nodeHeat[e.l][e.a] = Math.max(nodeHeat[e.l][e.a], 0.6);
      }
      e.heat *= decay;
      const [x1, y1] = pos(e.l, e.a);
      const [x2, y2] = pos(e.l + 1, e.b);
      ctx.strokeStyle = e.heat > 0.05 ? `rgba(255, 90, 50, ${0.15 + e.heat * 0.8})` : "rgba(255, 60, 30, 0.08)";
      ctx.lineWidth = e.heat > 0.05 ? 1.2 : 1;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    }
    layers.forEach((n, l) => {
      for (let i = 0; i < n; i++) {
        const [x, y] = pos(l, i);
        const heat = (nodeHeat[l][i] *= decay);
        ctx.beginPath();
        ctx.arc(x, y, 3 + heat * 3, 0, Math.PI * 2);
        ctx.fillStyle = heat > 0.1 ? HOT : "rgba(255, 60, 30, 0.45)";
        ctx.shadowColor = RED;
        ctx.shadowBlur = heat * 14;
        ctx.fill();
        ctx.shadowBlur = 0;
      }
    });
  }

  function drawLatency() {
    const { ctx, w, h } = fitCanvas($("c-lat"));
    ctx.clearRect(0, 0, w, h);
    grid(ctx, w, h, 12, 4);
    const max = Math.max(10000, ...lat);
    const bw = w / 12;
    lat.forEach((v, i) => {
      const bh = (v / max) * (h - 14);
      const x = i * bw + 3;
      ctx.fillStyle = v > 8000 ? HOT : RED;
      ctx.globalAlpha = i === lat.length - 1 ? 1 : 0.55;
      ctx.fillRect(x, h - bh, bw - 6, bh);
    });
    ctx.globalAlpha = 1;
    ctx.fillStyle = DIM;
    ctx.font = "10px Consolas, monospace";
    ctx.fillText(`${(max / 1000).toFixed(0)} s`, 4, 10);
  }

  function clock() {
    const d = new Date();
    $("k-time").textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
    const s = Math.floor((Date.now() - t0) / 1000);
    $("k-up").textContent = `${pad(Math.floor(s / 3600))}:${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}`;
  }

  function frame(now) {
    requestAnimationFrame(frame);
    if (now - lastFrame < 33) return; // ~30 fps yeter, GPU küreye kalsın
    const dt = Math.min((now - lastFrame) / 1000, 0.1);
    lastFrame = now;
    drawGraph("c-sys", hist.cpu, hist.ram, RED, "rgba(255, 140, 90, 0.7)");
    drawGraph("c-gpu", hist.gpu, hist.vram, RED, "rgba(255, 140, 90, 0.7)");
    drawScope();
    drawSpectrum();
    drawNet(dt);
    drawLatency();
    drawWork();
    clock();
  }
  requestAnimationFrame(frame);

  return {
    onTelemetry,
    onInfo,
    onMetrics,
    onStatus,
    onActivity,
    onJobs,
    onWork,
    setState,
    setAnalysers(m, o) {
      mic = m;
      out = o;
    },
  };
}
