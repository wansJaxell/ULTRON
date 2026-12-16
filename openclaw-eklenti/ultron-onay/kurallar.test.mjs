// node --test openclaw-eklenti
import test from "node:test";
import assert from "node:assert/strict";
import { decide } from "./kurallar.js";

const ask = (r) => assert.equal(r.action, "ask", JSON.stringify(r));
const allow = (r) => assert.equal(r.action, "allow", JSON.stringify(r));
const block = (r) => assert.equal(r.action, "block", JSON.stringify(r));

test("başka araçlara karışmaz", () => {
  allow(decide("write", { path: "a.txt" }));
  allow(decide("exec", { command: "dir" })); // komut onayı OpenClaw'ın kendi akışında
});

test("masaüstü: bakmak serbest, dokunmak onaylı", () => {
  for (const action of ["screenshot", "list_apps", "list_windows", "get_window_state", "wait", "mouse_move"]) allow(decide("computer", { action }));
  const click = decide("computer", { action: "left_click", coordinate: [512, 300] });
  ask(click);
  assert.match(click.description, /tıkla/i);
  assert.match(click.description, /512/);
  const typing = decide("computer", { action: "type", text: "merhaba dünya" });
  ask(typing);
  assert.match(typing.description, /merhaba dünya/);
  ask(decide("computer", { action: "key", text: "ctrl+s" }));
  ask(decide("computer", { action: "launch_app", app: "notepad" }));
  ask(decide("computer", { action: "scroll", scrollDirection: "down", scrollAmount: 3 }));
  ask(decide("computer", { action: "bilinmeyen_yeni_eylem" })); // bilinmeyen: güvenli taraf
});

test("masaüstü: ULTRON ve OpenClaw pencerelerine dokunulamaz", () => {
  block(decide("computer", { action: "bring_to_front", window: "ULTRON" }));
  block(decide("computer", { action: "kill_app", app: "OpenClaw Control" }));
  block(decide("computer", { action: "left_click", window: "ultron — Google Chrome", coordinate: [1, 1] }));
  block(decide("computer", { action: "set_value", target: { title: "OpenClaw" }, text: "x" }));
});

test("tarayıcı: gezinme ve okuma serbest", () => {
  for (const action of ["status", "start", "tabs", "open", "focus", "snapshot", "screenshot", "navigate", "text", "requests", "errors", "profiles", "doctor"])
    allow(decide("browser", { action, url: "https://youtube.com" }));
  allow(decide("browser", { action: "act", kind: "click", ref: "e12" }));
  allow(decide("browser", { action: "act", kind: "press", key: "Enter" }));
  allow(decide("browser", { action: "act", kind: "wait" }));
});

test("tarayıcı: veri girmek, betik ve dosya onaylı", () => {
  const t = decide("browser", { action: "act", kind: "type", ref: "e3", text: "lofi müzik" });
  ask(t);
  assert.match(t.description, /lofi müzik/);
  ask(decide("browser", { action: "act", kind: "fill", fields: [{ ref: "e1", value: "a" }] }));
  ask(decide("browser", { action: "act", kind: "select", ref: "e2", values: ["TR"] }));
  ask(decide("browser", { action: "act", kind: "evaluate", fn: "1+1" }));
  ask(decide("browser", { action: "act", kind: "upload", paths: ["C:/x"] }));
  ask(decide("browser", { action: "download", url: "https://x.example/a.exe" }));
  ask(decide("browser", { action: "act", kind: "yepyeni" }));
});

test("açıklama kısa ve seslendirilebilir", () => {
  const r = decide("computer", { action: "type", text: "x".repeat(500) });
  assert.ok(r.description.length <= 160 && r.title.length <= 80);
});
