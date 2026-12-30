export const $ = id => document.getElementById(id);
export const KINDS = {
  audio: ["Audio", "♫"], video: ["Video", "▤"], text: ["Text", "𝑇"],
  light: ["Light", "♧"], group: ["Group", "▣"], wait: ["Wait", "◷"],
  fade: ["Fade", "◩"], start: ["Start", "▷"], stop: ["Stop", "◼"],
  pause: ["Pause", "Ⅱ"], load: ["Load", "↧"], reset: ["Reset", "↶"],
  go_to: ["Go To", "→"], memo: ["Memo", "▱"],
};
export const MEDIA = ["audio", "video"];
export const TARGETS = ["fade", "start", "stop", "pause", "load", "reset", "go_to"];
export const INSTANT = ["start", "stop", "pause", "load", "reset", "go_to", "memo"];
export const CONTROL_TYPES = ["start", "stop", "pause", "load", "reset", "go_to", "memo"];
export const MODES = {"none": "Do not continue", "auto_continue": "Auto-continue", "auto_follow": "Auto-follow"};
export const COLORS = {"": "None", rose: "Rose", amber: "Amber", gold: "Gold", leaf: "Leaf", teal: "Teal", sky: "Sky", iris: "Iris"};
export const RETRIGGERS = {"ignore": "Do nothing", "panic": "Second trigger panics"};
export const SCOPES = {"peers": "Peers", "list": "Cue list", "workspace": "Workspace"};

export function element(tag, className = "", value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value != null) node.textContent = value;
  return node;
}

export function button(id, value, className, label = value) {
  const node = element("button", className, value);
  if (id) node.id = id;
  node.type = "button";
  if (label) node.setAttribute("aria-label", label);
  return node;
}

export function icon(className) {
  const glyph = element("i", className);
  glyph.setAttribute("aria-hidden", "true");
  return glyph;
}

export function typeIcon(kind) {
  const [label, symbol] = KINDS[kind] ?? kind;
  const node = icon("type-icon");
  node.textContent = symbol;
  node.title = label;
  return node;
}

export function labelCue(cue) {
  return [cue.number, cue.name].filter(Boolean).join(" · ") || "Untitled cue";
}

export function formatTime(value, digits = 2) {
  const sign = value < 0 ? "−" : "";
  const ratio = 10 ** digits;
  const total = Math.round(Math.abs(value) * ratio);
  const minutes = String(Math.floor(total / (60 * ratio))).padStart(2, "0");
  const seconds = String(Math.floor(total / ratio) % 60).padStart(2, "0");
  const fraction = String(total % ratio).padStart(digits, "0");
  return sign + minutes + ":" + seconds + (digits ? "." + fraction : "");
}

export function parseTime(text) {
  const compact = text.trim();
  if (/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(compact)) return Number(compact);
  const time = /^(\d+):([0-5]?\d)(?:\.(\d+))?$/.exec(compact);
  if (time) return Number(time[1]) * 60 + Number(time[2] + (time[3] ? "." + time[3] : ""));
  return NaN;
}

export function applyColor(node, cue) {
  if (cue.color || cue.color2) {
    node.dataset.color = cue.color || cue.color2;
    const primary = "var(--" + (cue.color || cue.color2) + ")";
    const secondary = cue.color && cue.color2 ? "var(--" + cue.color2 + ")" : primary;
    node.style.setProperty("--cue-color", "linear-gradient(" + primary + " 50%, " + secondary + " 50%)");
  } else {
    delete node.dataset.color;
    node.style.removeProperty("--cue-color");
  }
}

export function chosen(node, value) {
  node.setAttribute("aria-pressed", String(Boolean(value)));
}

export function cueDepth(world, cue) {
  let depth = 0;
  for (let here = cue; here?.parent_id; here = world.cues[here.parent_id]) depth += 1;
  return depth;
}

export function targetLabel(world, cue) {
  if (MEDIA.includes(cue.kind)) return world.assets[cue.target]?.name ?? "Choose file…";
  if (TARGETS.includes(cue.kind)) return world.cues[cue.target] ? labelCue(world.cues[cue.target]) : "Choose cue…";
  return "";
}

export function shortcutKey(event) {
  if (event.key === " " || event.key === "Spacebar") return "Space";
  return event.key.length === 1 ? event.key.toUpperCase() : event.key;
}
