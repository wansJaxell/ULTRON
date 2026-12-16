// ULTRON sesli onay kuralları: hangi tarayıcı/masaüstü eylemi serbest, hangisi Patron'a sorulur, hangisi engellenir.
// decide(toolName, params) -> { action: "allow" } | { action: "ask", title, description } | { action: "block", reason }

const PROTECTED = /ultron|openclaw/i; // ULTRON kendi penceresine ve OpenClaw arayüzüne dokunamaz

const COMPUTER_FREE = new Set(["screenshot", "list_apps", "list_windows", "get_window_state", "wait", "mouse_move", "get_browser_state"]);
const BROWSER_FREE = new Set(["status", "start", "stop", "tabs", "open", "focus", "close", "snapshot", "screenshot", "navigate",
  "text", "requests", "errors", "profiles", "doctor", "emulate"]);
const BROWSER_ACT_FREE = new Set(["click", "hover", "scroll", "wait", "press", "focus", "dblclick"]);

const clip = (s, n) => {
  const t = String(s ?? "").replace(/\s+/g, " ").trim();
  return t.length <= n ? t : t.slice(0, n - 1) + "…";
};

function mentionsProtected(value, depth = 0) {
  if (depth > 3 || value == null) return false;
  if (typeof value === "string") return PROTECTED.test(value);
  if (Array.isArray(value)) return value.some((v) => mentionsProtected(v, depth + 1));
  if (typeof value === "object") return Object.entries(value).some(([k, v]) => k !== "text" && mentionsProtected(v, depth + 1));
  return false;
}

function computerSentence(p) {
  const at = Array.isArray(p.coordinate) ? ` (${p.coordinate.join(", ")})` : "";
  switch (p.action) {
    case "left_click": return `Ekranda tıkla${at}`;
    case "right_click": return `Ekranda sağ tıkla${at}`;
    case "double_click": return `Ekranda çift tıkla${at}`;
    case "triple_click": return `Ekranda üç kez tıkla${at}`;
    case "left_click_drag": return `Sürükle${at}`;
    case "type": return `Klavyeyle yaz: "${clip(p.text, 90)}"`;
    case "key": return `Tuşa bas: ${clip(p.text ?? p.key, 40)}`;
    case "scroll": return `Kaydır: ${p.scrollDirection ?? ""} ${p.scrollAmount ?? ""}`.trim();
    case "launch_app": return `Uygulama aç: ${clip(p.app ?? p.name, 60)}`;
    case "kill_app": return `Uygulama kapat: ${clip(p.app ?? p.name, 60)}`;
    case "bring_to_front": return `Pencereyi öne getir: ${clip(p.window ?? p.app, 60)}`;
    case "set_value": return `Alana değer yaz: "${clip(p.text ?? p.value, 80)}"`;
    default: return `Masaüstü eylemi: ${clip(p.action, 40)}`;
  }
}

function browserSentence(p) {
  if (p.action === "download") return `Tarayıcıdan dosya indir: ${clip(p.url, 80)}`;
  switch (p.kind) {
    case "type": return `Tarayıcıda yaz: "${clip(p.text, 90)}"`;
    case "fill": return `Tarayıcıda formu doldur (${Array.isArray(p.fields) ? p.fields.length : "?"} alan)`;
    case "select": return `Tarayıcıda seçim yap: ${clip(JSON.stringify(p.values ?? p.value ?? ""), 60)}`;
    case "evaluate": return "Tarayıcıda betik çalıştır";
    case "upload": return "Tarayıcıya dosya yükle";
    default: return `Tarayıcı eylemi: ${clip(p.kind ?? p.action, 40)}`;
  }
}

export function decide(toolName, params = {}) {
  const p = params && typeof params === "object" ? params : {};
  if (toolName === "computer") {
    if (mentionsProtected(p)) return { action: "block", reason: "ULTRON kendi penceresine ve OpenClaw arayüzüne dokunamaz." };
    if (COMPUTER_FREE.has(p.action)) return { action: "allow" };
    return { action: "ask", title: "Masaüstü eylemi", description: clip(computerSentence(p), 160) };
  }
  if (toolName === "browser") {
    if (p.action === "act") {
      if (BROWSER_ACT_FREE.has(p.kind)) return { action: "allow" };
      return { action: "ask", title: "Tarayıcı eylemi", description: clip(browserSentence(p), 160) };
    }
    if (BROWSER_FREE.has(p.action)) return { action: "allow" };
    return { action: "ask", title: "Tarayıcı eylemi", description: clip(browserSentence(p), 160) };
  }
  return { action: "allow" };
}
