import { createOrb } from "./orb.js";

const LABELS = {
  listening: "DİNLİYOR",
  hearing: "DUYUYOR",
  thinking: "DÜŞÜNÜYOR",
  speaking: "KONUŞUYOR",
};
const ALERT = {
  core: "ÇEKİRDEK ÇEVRİMDIŞI",
  tts: "SES MODÜLÜ ÇEVRİMDIŞI",
  gpu: "GPU MEŞGUL — YAVAŞ YANIT",
};

const $ = (id) => document.getElementById(id);
const orb = createOrb($("orb"));
window.__orb = orb;

let state = "idle";
let ws = null;
let ctx = null;
let micAnalyser = null;
let outAnalyser = null;
let wsDown = false;
const status = { core: true, tts: true, gpu_busy: false };

// --- HUD ---------------------------------------------------------------
function setState(s) {
  state = s;
  $("state").dataset.state = s;
  $("state-label").textContent = LABELS[s] || "BEKLEMEDE";
  orb.setState(s);
}

function renderAlerts() {
  const list = [];
  if (wsDown || !status.core) list.push(ALERT.core);
  if (!status.tts) list.push(ALERT.tts);
  if (status.gpu_busy) list.push(ALERT.gpu);
  $("alerts").innerHTML = list.map((t) => `<div>${t}</div>`).join("");
}

// --- Çalma kuyruğu ---------------------------------------------------------
let queue = []; // {id, text, bufferPromise}
let current = null; // {id, source}
let playing = false;

function b64ToArrayBuffer(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes.buffer;
}

function enqueue(id, text, b64) {
  const bufferPromise = ctx.decodeAudioData(b64ToArrayBuffer(b64));
  queue.push({ id, text, bufferPromise });
  if (!playing) playNext();
}

async function playNext() {
  const item = queue.shift();
  if (!item) {
    playing = false;
    return;
  }
  playing = true;
  let buffer;
  try {
    buffer = await item.bufferPromise;
  } catch (e) {
    console.warn("ses çözülemedi", e);
    sendJSON({ type: "playback", event: "ended", id: item.id });
    return playNext();
  }
  if (!playing) return; // bu arada "stop" geldi
  $("cap-ultron").textContent = item.text;
  const src = ctx.createBufferSource();
  src.buffer = buffer;
  src.connect(outAnalyser);
  const me = { id: item.id, source: src, stopped: false };
  current = me;
  src.onended = () => {
    if (me.stopped) return;
    current = null;
    sendJSON({ type: "playback", event: "ended", id: me.id });
    playNext();
  };
  src.start();
}

function stopAll() {
  queue = [];
  playing = false;
  if (current) {
    current.stopped = true;
    try {
      current.source.stop();
    } catch {}
    current = null;
  }
}

// --- WebSocket ---------------------------------------------------------------
function sendJSON(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

function onMessage(ev) {
  let m;
  try {
    m = JSON.parse(ev.data);
  } catch {
    return;
  }
  switch (m.type) {
    case "state":
      setState(m.state);
      break;
    case "transcript":
      $("cap-you").textContent = m.text;
      $("cap-ultron").textContent = "";
      break;
    case "audio":
      enqueue(m.id, m.text, m.wav_b64);
      break;
    case "caption":
      $("cap-ultron").textContent = m.text;
      break;
    case "stop":
      stopAll();
      break;
    case "status":
      Object.assign(status, { core: m.core, tts: m.tts, gpu_busy: m.gpu_busy });
      renderAlerts();
      break;
  }
}

function connect() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => {
    wsDown = false;
    renderAlerts();
    sendJSON({ type: "hello" });
    setState("listening");
  };
  ws.onmessage = onMessage;
  ws.onclose = () => {
    wsDown = true;
    renderAlerts();
    stopAll();
    setTimeout(connect, 2000);
  };
}

// --- Seviye ölçümü -> küre ------------------------------------------------------
const levelBuf = new Float32Array(1024);
function rms(analyser) {
  analyser.getFloatTimeDomainData(levelBuf);
  let s = 0;
  for (let i = 0; i < levelBuf.length; i++) s += levelBuf[i] * levelBuf[i];
  return Math.sqrt(s / levelBuf.length);
}
function levelLoop() {
  requestAnimationFrame(levelLoop);
  if (!ctx) return;
  if (state === "speaking") orb.setLevel(rms(outAnalyser) * 4);
  else if (state === "hearing") orb.setLevel(rms(micAnalyser) * 8);
  else orb.setLevel(0);
}

// --- Başlat -------------------------------------------------------------------
async function start() {
  $("start-msg").textContent = "";
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    ctx = new AudioContext();
    await ctx.audioWorklet.addModule("/static/mikrofon-worklet.js");
    const src = ctx.createMediaStreamSource(stream);
    micAnalyser = ctx.createAnalyser();
    micAnalyser.fftSize = 2048;
    src.connect(micAnalyser);
    const worklet = new AudioWorkletNode(ctx, "mikrofon");
    src.connect(worklet);
    worklet.port.onmessage = (e) => {
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(e.data);
    };
    outAnalyser = ctx.createAnalyser();
    outAnalyser.fftSize = 2048;
    outAnalyser.connect(ctx.destination);
  } catch (e) {
    console.error(e);
    $("start-msg").textContent = "MİKROFON İZNİ GEREKLİ";
    return;
  }
  $("start").classList.add("hidden");
  connect();
  levelLoop();
}

$("start-btn").addEventListener("click", start);

// Doğrulama yardımcıları
window.__test = {
  async playWav(b64) {
    if (!ctx) {
      ctx = new AudioContext();
      outAnalyser = ctx.createAnalyser();
      outAnalyser.connect(ctx.destination);
      micAnalyser = ctx.createAnalyser();
      levelLoop();
    }
    setState("speaking");
    enqueue(9999, "test", b64);
  },
  get fps() {
    return orb.fps;
  },
};
