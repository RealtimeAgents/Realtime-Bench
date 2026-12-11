import {
  $, CONTROL_TYPES, INSTANT, KINDS, MEDIA, TARGETS, applyColor, button, chosen, cueDepth,
  element, formatTime, icon, labelCue, shortcutKey, typeIcon,
} from "./model.js";
import {fillInspector, showPicker, showSettings} from "./panels.js";

const STALE_MESSAGE = "The workspace changed. Review the current state and try again.";
const TOOL_GROUPS = [
  [["Workspace bounds", "⛶"]], ["audio", ["Mic", "♩"]],
  ["video", ["Camera", "▱"], "text"], ["light"], ["fade"],
  ["group", ["MIDI", "◉"], ["Timecode", "♬"], "wait"],
];
const FULL_TRANSPORT = [
  "start", "stop", "pause", "load", "reset", "go_to", ["Target", "◎"],
  ["Arm", "⏻"], ["Device", "⏦"], ["Network", "⌛"], "memo", ["Other cue types", "◌"],
];
const VIEW_ITEMS = [
  ["select-picker", "Select Cue…", "⌘J"],
  ["playhead-picker", "Move Playhead to Cue…", "⇧⌘J"],
  ["previous-selection", "Select Previous Cue", "⌘↑"], ["next-selection", "Select Next Cue", "⌘↓"],
  ["previous-cue", "Move Playhead to Previous Cue", "⇧⌘↑"], ["next-cue", "Move Playhead to Next Cue", "⇧⌘↓"],
  ["previous-sequence", "Move Playhead to Previous Sequence", "−"], ["next-sequence", "Move Playhead to Next Sequence", "="],
  null, ["toolbox", "Toolbox", ""], ["masthead", "GO Button / Standby Display / Toolbar", ""],
  ["inspector", "Inspector", "⌘I"], ["sidebar", "Lists / Carts & Active Cues", "⌘L"],
];
const PHASE_LABELS = {"waiting": "Pre-Wait", "paused": "Paused", "fading": "Fading"};

const view = {
  inspector: true, inspectorTab: "basics", toolbox: false, masthead: true, sidebar: true, sidebarTab: "active",
  menu: null, modal: null, dismiss: null, focusReturn: null,
};
let world = null;
let over = false;
let generation = null;
let sheetKey = "";
let inspectorKey = "";
let listsKey = "";
let toolbarKey = "";
let rowNodes = new Map();
let activeNodes = new Map();
let cueNoteId = null;
let cueNoteOriginal = "";
let noteBusy = false;
let requestedScroll = false;
let freshList = null;
let serial = Promise.resolve();
let feedbackTimer = null;

function paint(state) {
  if (state.generation !== generation) {
    generation = state.generation;
    freshList = null;
    cueNoteId = null;
    closeDialog();
  }
  world = state.world;
  over = state.phase !== "active" || state.can_act === false;
  $("session-ended").hidden = !over;
  if (over) closeDialog();
  $("workspace").inert = over || Boolean(view.modal);
  draw();
}

const runtime = new RealtimeRuntime({
  scenario: window.__taskBootstrap.v0,
  episode: window.__taskBootstrap.v1,
  onState: paint,
}).start();
window.addEventListener("pagehide", () => runtime.stop(), {once: true});

function send(command, options = {}) {
  if (!world || over) return Promise.resolve(null);
  const operation = async () => {
    if (options.scroll) requestedScroll = command.operation === "select_cue" ? command.cue : true;
    const id = runtime.newCommandId();
    let answer = await runtime.command(command, id);
    for (let attempts = 0; attempts < 2 && answer?.ok === false && answer.error === STALE_MESSAGE; attempts++) {
      document.querySelector("#rt-toasts .rt-toast:last-child")?.remove();
      try { await runtime.poll(); } catch { break; }
      answer = await runtime.command(command, id);
    }
    if (options.scroll) requestedScroll = false;
    if (answer?.ok === false && command.operation === "go") showGoRefusal(answer.error);
    if (answer?.ok === false && command.operation === "edit_cue" && $("inspector-message")) {
      $("inspector-message").textContent = answer.error;
    }
    return answer;
  };
  const result = serial.then(operation);
  serial = result.catch(() => {});
  return result;
}

function edit(cue, field, value) {
  return send({operation: "edit_cue", cue, field, value});
}

function showGoRefusal(error) {
  const go = $("go");
  go.classList.remove("flash");
  void go.offsetWidth;
  go.classList.add("flash");
  const feedback = $("go-feedback");
  feedback.textContent = error;
  feedback.hidden = false;
  clearTimeout(feedbackTimer);
  feedbackTimer = setTimeout(() => {
    feedback.hidden = true;
    go.classList.remove("flash");
  }, 2600);
}

function draw() {
  const list = world.lists[world.active_list];
  const editMode = world.mode === "edit";
  $("workspace-title").textContent = world.workspace.name + " — " + list.name;
  document.title = world.workspace.name + " — Cuewright";
  $("masthead").hidden = !view.masthead;
  $("masthead-divider").hidden = !view.masthead;
  $("toolbar").classList.toggle("show-mode-toolbar", !editMode);
  $("toolbox").hidden = !view.toolbox || !editMode;
  $("inspector").hidden = !view.inspector || !editMode;
  $("sidebar").hidden = !view.sidebar;
  $("main-area").classList.toggle("narrow", view.sidebar && view.toolbox && editMode);
  chosen($("edit-mode"), editMode);
  chosen($("show-mode"), !editMode);
  chosen($("toggle-toolbox"), view.toolbox && editMode);
  chosen($("toggle-masthead"), view.masthead);
  chosen($("toggle-inspector"), view.inspector && editMode);
  chosen($("toggle-sidebar"), view.sidebar);
  $("toggle-toolbox").hidden = !editMode;
  $("toggle-inspector").hidden = !editMode;
  $("toolbox-unavailable").hidden = editMode;
  $("inspector-unavailable").hidden = editMode;
  $("cue-count").textContent = world.counts.cues + " " + (world.counts.cues === 1 ? "cue" : "cues") +
    " in " + world.counts.lists + " " + (world.counts.lists === 1 ? "list" : "lists");
  $("warnings").hidden = !Object.values(world.cues).some(cue => cue.issue || cue.warning);

  drawMasthead(list);
  drawToolbar(editMode);
  drawCueRows(list);
  drawSidebar();
  drawInspector();
  drawRelay();
  if (freshList !== list.id || requestedScroll) {
    const target = typeof requestedScroll === "string" ? requestedScroll : list.playhead;
    if (freshList !== list.id) $("cue-scroll").scrollTop = 0;
    freshList = list.id;
    scrollToCue(target);
    requestedScroll = false;
  }
}

function drawMasthead(list) {
  const cue = world.cues[list.playhead];
  const notes = $("standby-notes");
  const state = $("go");
  $("standby").textContent = cue ? labelCue(cue) : "No cue standing by";
  state.dataset.ready = String(Boolean(cue) && !world.go_protected);
  state.dataset.protected = String(world.go_protected);
  state.title = world.go_protected ? "Double-GO protection" : "GO";
  const editable = world.mode === "edit" && Boolean(cue) && !over;
  notes.hidden = !editable;
  $("standby-notes-readonly").hidden = editable;
  $("standby-notes-readonly").textContent = cue?.notes || "Notes";
  if (cueNoteId !== list.playhead || document.activeElement !== notes || notes.value === cueNoteOriginal) {
    cueNoteId = list.playhead;
    cueNoteOriginal = cue?.notes ?? "";
    notes.value = cueNoteOriginal;
  }
}

async function commitStandbyNotes() {
  const node = $("standby-notes");
  if (noteBusy || !cueNoteId || node.value === cueNoteOriginal || node.hidden) return;
  noteBusy = true;
  const cid = cueNoteId;
  const value = node.value;
  const result = await edit(cid, "notes", value);
  if (result?.ok && cid === cueNoteId && value === node.value) cueNoteOriginal = value;
  noteBusy = false;
}

function tool(kind, allow, isToolbox = false) {
  if (Array.isArray(kind)) {
    const node = element("span", "unavailable-tool");
    node.title = kind[0];
    node.append(typeIcon(kind));
    return node;
  }
  const [label] = KINDS[kind];
  const node = allow ? button(isToolbox ? "toolbox-" + kind : "add-" + kind, null, "icon-button", "Add " + label + " cue") : element("span", "unavailable-tool");
  node.title = label;
  node.append(typeIcon(kind));
  if (isToolbox) node.append(element("span", "", label));
  if (allow) node.addEventListener("click", () => send({operation: "add_cue", kind}, {scroll: true}));
  return node;
}

function drawToolbar(editMode) {
  const key = JSON.stringify([editMode, view.sidebar, view.toolbox]);
  if (key === toolbarKey) return;
  toolbarKey = key;
  const toolbar = $("toolbar");
  const groups = view.sidebar ? TOOL_GROUPS : [...TOOL_GROUPS, FULL_TRANSPORT];
  const nodes = groups.map(items => {
    const area = element("div", "tool-group");
    area.append(...items.map(kind => tool(kind, editMode)));
    return area;
  });
  if (view.sidebar) {
    const slot = element("div", "toolbar-menu-slot");
    const trigger = editMode ? button("add-control-cue", "Add control cue…", "toolbar-menu-button") :
      element("span", "toolbar-menu-button unavailable-tool", "Add control cue…");
    trigger.append(icon("chevron"));
    if (editMode) {
      trigger.setAttribute("aria-controls", "control-menu");
      trigger.setAttribute("aria-expanded", "false");
      trigger.addEventListener("click", () => toggleMenu("control"));
    }
    const menu = element("div", "menu control-menu");
    menu.id = "control-menu";
    menu.hidden = true;
    menu.setAttribute("role", "menu");
    for (const kind of CONTROL_TYPES) {
      const node = button("add-" + kind, KINDS[kind][0], "menu-item");
      node.setAttribute("role", "menuitem");
      node.addEventListener("click", () => {
        closeMenus();
        send({operation: "add_cue", kind}, {scroll: true});
      });
      menu.append(node);
    }
    slot.append(trigger, menu);
    nodes.push(slot);
  }
  toolbar.replaceChildren(...nodes);
  if (view.toolbox) $("toolbox-types").replaceChildren(...Object.keys(KINDS).map(kind => tool(kind, editMode, true)));
  if (view.menu === "control") toggleMenu("control", true);
}

function cueRow(cue) {
  const row = element("div", "cue-row cue-grid");
  row.dataset.cue = cue.id;
  row.dataset.kind = cue.kind;
  row.dataset.number = cue.number;
  const status = button("", null, "status-cell", "Move playhead to " + labelCue(cue));
  status.dataset.move = cue.id;
  const playhead = icon("playhead-mark");
  const state = icon("row-icon");
  status.append(playhead, state);
  status.addEventListener("click", () => send({operation: "move_playhead", cue: cue.id}));
  const type = element("span", "type-cell");
  type.append(typeIcon(cue.kind));
  const number = element("span", "number-cell", cue.number);
  const name = button("", null, "cue-name", "Select " + labelCue(cue));
  name.dataset.select = cue.id;
  const depth = cueDepth(world, cue);
  name.dataset.depth = String(depth);
  name.style.setProperty("--depth", String(Math.min(depth, 5)));
  if (cue.kind === "group") name.append(icon("group-caret"));
  name.append(element("span", "name-label", cue.name || "Untitled cue"));
  name.addEventListener("click", () => send({operation: "select_cue", cue: cue.id}));
  const target = element("span", "target-cell");
  if (MEDIA.includes(cue.kind)) {
    const targetIcon = icon("media-target");
    targetIcon.title = world.assets[cue.target]?.name || "No target assigned";
    target.append(targetIcon);
  } else if (TARGETS.includes(cue.kind)) {
    const destination = world.cues[cue.target];
    target.textContent = destination ? destination.number || destination.name : "?";
  }
  const cells = ["pre_wait", "duration", "post_wait"].map(() => {
    const cell = element("span", "time-cell");
    cell.append(element("span", "time-label"));
    return cell;
  });
  const arrows = {"none": "", "auto_continue": "↓", "auto_follow": "↳"};
  const continuation = element("span", "continue-cell", arrows[cue.continue_mode]);
  continuation.title = {"none": "Do not continue", "auto_continue": "Auto-continue", "auto_follow": "Auto-follow"}[cue.continue_mode];
  const selectRow = event => {
    if (!event.target.closest("button") && world.lists[world.active_list].selected !== cue.id) {
      send({operation: "select_cue", cue: cue.id});
    }
  };
  row.addEventListener("click", selectRow);
  const editDouble = field => async () => {
    if (world.mode !== "edit") return;
    if (world.lists[world.active_list].selected !== cue.id) await send({operation: "select_cue", cue: cue.id});
    focusInspector(field);
  };
  number.addEventListener("dblclick", editDouble("number"));
  name.addEventListener("dblclick", editDouble("name"));
  row.append(status, type, number, name, target, ...cells, continuation);
  applyColor(row, cue);
  rowNodes.set(cue.id, {row, status, state, cells});
  return row;
}

function drawCueRows(list) {
  const key = JSON.stringify([list.id, world.workspace.revision]);
  if (key !== sheetKey) {
    sheetKey = key;
    rowNodes = new Map();
    $("cue-rows").replaceChildren(...list.cue_ids.map(cid => cueRow(world.cues[cid])));
  }
  const active = new Map(world.active.map(item => [item.cue, item]));
  for (const cid of list.cue_ids) {
    const cue = world.cues[cid];
    const {row, status, state, cells} = rowNodes.get(cid);
    const run = active.get(cid);
    const live = world.live.cues[cid];
    const standby = list.playhead === cid;
    const chosenRow = list.selected === cid;
    const mark = run?.status || (cue.issue ? "broken" : Object.hasOwn(world.loaded, cid) ? "loaded" : cue.warning ? "warning" : cue.flagged ? "flagged" : "");
    row.classList.toggle("selected", chosenRow);
    row.classList.toggle("standby-row", standby);
    row.classList.toggle("broken", Boolean(cue.issue));
    row.classList.toggle("disarmed", !cue.armed && !cue.skip_disarmed);
    row.classList.toggle("skip", !cue.armed && cue.skip_disarmed);
    state.dataset.state = mark;
    status.title = [standby ? "Standby" : "", cue.issue || cue.warning || PHASE_LABELS[mark] || (mark ? mark[0].toUpperCase() + mark.slice(1) : "Move playhead"), labelCue(cue)].filter(Boolean).join(" · ");
    const waiting = run?.status === "waiting" || run?.paused_from === "waiting";
    const values = [waiting ? -live.position : cue.pre_wait,
      live && !waiting ? live.position : cue.duration,
      cue.continue_mode === "auto_follow" ? cue.duration : cue.post_wait];
    const timing = [waiting, Boolean(live && !waiting), false];
    for (const [i, cell] of cells.entries()) {
      cell.firstChild.textContent = i === 1 && INSTANT.includes(cue.kind) ? "" : formatTime(values[i]);
      cell.classList.toggle("subdued", i !== 1 && values[i] === 0 && !chosenRow);
      cell.classList.toggle("timing", timing[i]);
      cell.dataset.paused = String(run?.status === "paused");
    }
  }
}

function scrollToCue(id) {
  const row = rowNodes.get(id)?.row;
  if (!row) return;
  const scroller = $("cue-scroll");
  const rect = row.getBoundingClientRect();
  const visible = scroller.getBoundingClientRect();
  if (rect.bottom > visible.bottom || rect.top < visible.top) {
    row.scrollIntoView({block: "nearest", inline: "nearest"});
  }
}

function activeRow(entry) {
  const row = element("div", "active-row");
  const fill = element("div", "active-fill");
  const toggle = button("", null, "active-icon-button left", "Pause cue");
  toggle.dataset.pause = entry.cue;
  toggle.addEventListener("click", () => send({operation: "pause_cue", cue: entry.cue}));
  const toggleGlyph = icon("active-glyph");
  const phaseGlyph = icon("transport-icon pause-icon");
  toggleGlyph.append(phaseGlyph);
  toggle.append(toggleGlyph);
  const disabledToggle = element("span", "active-icon-button left fading-control");
  const disabledGlyph = icon("active-glyph");
  disabledGlyph.append(icon("transport-icon pause-icon"));
  disabledToggle.append(disabledGlyph);
  const content = element("div", "active-text");
  const name = element("div", "active-name");
  const times = element("div", "active-times");
  const elapsed = element("time");
  const remaining = element("time");
  elapsed.setAttribute("aria-label", "Elapsed time");
  remaining.setAttribute("aria-label", "Remaining time");
  const phase = element("span", "active-specifier");
  times.append(elapsed, phase, remaining);
  content.append(name, times);
  const panic = button("", null, "active-icon-button right", "Panic cue");
  panic.dataset.panic = entry.cue;
  panic.append(icon("active-glyph cross-icon"));
  panic.addEventListener("click", () => send({operation: "panic_cue", cue: entry.cue}));
  row.append(fill, toggle, disabledToggle, content, panic);
  return {row, fill, elapsed, remaining, phase, phaseGlyph, name, toggle, disabledToggle, panic};
}

function drawActive(active) {
  const host = $("active-rows");
  const ids = new Set(active.map(entry => entry.cue));
  for (const [cid, data] of activeNodes) {
    if (!ids.has(cid)) {
      data.row.remove();
      activeNodes.delete(cid);
    }
  }
  if (!active.length) {
    if (!host.firstChild?.classList.contains("sidebar-empty")) {
      host.replaceChildren(element("div", "sidebar-empty", "No active cues"));
    }
    return;
  }
  if (host.firstChild?.classList.contains("sidebar-empty")) host.firstChild.remove();
  active.forEach((entry, index) => {
    const cue = world.cues[entry.cue];
    const live = world.live.cues[entry.cue];
    const label = labelCue(cue);
    let nodes = activeNodes.get(entry.cue);
    if (!nodes) {
      nodes = activeRow(entry);
      activeNodes.set(entry.cue, nodes);
    }
    if (host.children[index] !== nodes.row) host.insertBefore(nodes.row, host.children[index] ?? null);
    const pauseLabel = (entry.status === "paused" ? "Resume " : "Pause ") + label;
    nodes.toggle.title = pauseLabel;
    nodes.toggle.setAttribute("aria-label", pauseLabel);
    nodes.toggle.hidden = entry.status === "fading";
    nodes.disabledToggle.hidden = !nodes.toggle.hidden;
    nodes.phaseGlyph.classList.toggle("play-icon", entry.status === "paused");
    nodes.phaseGlyph.classList.toggle("pause-icon", entry.status !== "paused");
    nodes.panic.title = "Panic " + label;
    nodes.panic.setAttribute("aria-label", nodes.panic.title);
    nodes.row.dataset.phase = entry.status;
    if (nodes.name.textContent !== label) nodes.name.textContent = label;
    const phase = PHASE_LABELS[entry.status] || "";
    if (nodes.phase.textContent !== phase) nodes.phase.textContent = phase;
    applyColor(nodes.row, cue);
    nodes.fill.style.width = (100 * live.progress).toFixed(2) + "%";
    nodes.elapsed.textContent = formatTime(live.position);
    nodes.remaining.textContent = formatTime(-live.remaining);
  });
}

function drawSidebar() {
  const tab = view.sidebarTab;
  const active = world.settings.reverse_active ? [...world.active].reverse() : world.active;
  $("active-scroll").hidden = tab !== "active";
  $("lists-scroll").hidden = tab !== "lists";
  chosen($("lists-tab"), tab === "lists");
  chosen($("active-tab"), tab === "active");
  $("lists-tab").textContent = world.counts.lists + (world.counts.lists === 1 ? " List" : " Lists");
  $("active-tab").textContent = active.length + (active.length === 1 ? " Active Cue" : " Active Cues");
  $("pause-all").dataset.ready = String(active.some(run => run.status === "playing" || run.status === "waiting"));
  $("resume-all").dataset.ready = String(active.some(run => run.status === "paused"));
  drawActive(active);
  const newListsKey = JSON.stringify([world.active_list, world.workspace.revision]);
  if (newListsKey !== listsKey) {
    listsKey = newListsKey;
    const rows = world.list_order.map(listId => {
      const list = world.lists[listId];
      const row = element("div", "list-row" + (world.active_list === list.id ? " current" : ""));
      const open = button("", null, "", list.name);
      open.dataset.list = list.id;
      open.append(element("span", "", list.name));
      open.addEventListener("click", async () => {
        const answer = await send({operation: "activate_list", list: list.id}, {scroll: true});
        if (answer?.ok) setSidebarTab("active");
      });
      row.append(open, element("span", "list-total", list.cue_ids.length + (list.cue_ids.length === 1 ? " cue" : " cues")));
      return row;
    });
    $("list-rows").replaceChildren(...rows);
  }
}

function selectInspectorTab(tab) {
  view.inspectorTab = tab;
  drawInspector();
}

function drawInspector() {
  const selected = world.lists[world.active_list].selected;
  const key = JSON.stringify([selected, world.workspace.revision, view.inspectorTab, world.mode, view.inspector]);
  if (key === inspectorKey) return;
  inspectorKey = key;
  if (!$("inspector").hidden) fillInspector(world, view.inspectorTab, {edit, openPicker, selectInspectorTab});
}

function drawRelay() {
  const relay = world.relay;
  $("relay").hidden = !world.relay_visible;
  $("relay-kind").textContent = relay ? (relay.event === "STAGE_ACTION" ? "Stage" : "Stage manager") : "";
  $("relay-text").textContent = relay?.text || "";
  $("relay-time").textContent = relay ? formatTime(relay.at, 0) : "";
}

function setSidebarTab(tab) {
  view.sidebarTab = tab;
  drawSidebar();
}

function togglePanel(panel) {
  if (world.mode === "show" && (panel === "toolbox" || panel === "inspector")) return;
  view[panel] = !view[panel];
  closeMenus();
  draw();
}

function adjacent(direction, operation, sequence = false) {
  const sheet = world.lists[world.active_list];
  const ids = sheet.cue_ids;
  const current = operation === "move_playhead" ? sheet.playhead : sheet.selected;
  const pivot = current === null ? (direction > 0 ? -1 : ids.length) : ids.indexOf(current);
  if (sequence) {
    const top = ids.filter(cid => !world.cues[cid].parent_id && (world.cues[cid].armed || !world.cues[cid].skip_disarmed));
    const heads = top.filter((cid, i) => i === 0 || world.cues[top[i - 1]].continue_mode === "none");
    const filtered = heads.filter(cid => direction > 0 ? ids.indexOf(cid) > pivot : ids.indexOf(cid) < pivot);
    const cid = direction > 0 ? filtered[0] : filtered.at(-1);
    if (cid) send({operation, cue: cid}, {scroll: true});
  } else {
    const cid = ids[pivot + direction];
    if (cid) send({operation, cue: cid}, {scroll: true});
  }
}

function toggleMenu(type, keep = false) {
  const prior = view.menu;
  closeMenus();
  if (prior === type && !keep) return;
  view.menu = type;
  const trigger = $(type === "control" ? "add-control-cue" : "view-menu-button");
  if (trigger) trigger.setAttribute("aria-expanded", "true");
  const menu = $(type + "-menu");
  if (menu) menu.hidden = false;
}

function closeMenus() {
  for (const id of ["view-menu", "control-menu"]) if ($(id)) $(id).hidden = true;
  for (const id of ["view-menu-button", "add-control-cue"]) if ($(id)) $(id).setAttribute("aria-expanded", "false");
  view.menu = null;
}

function buildViewMenu() {
  const menu = $("view-menu");
  for (const entry of VIEW_ITEMS) {
    if (!entry) {
      menu.append(element("div", "menu-rule"));
      continue;
    }
    const [id, text, key] = entry;
    const node = button("view-" + id, null, "menu-item", text);
    node.setAttribute("role", "menuitem");
    node.append(element("span", "", text));
    if (key) node.append(element("span", "shortkey", key));
    node.addEventListener("click", () => {
      closeMenus();
      switch (id) {
        case "select-picker": openPicker("select_cue"); break;
        case "playhead-picker": openPicker("move_playhead"); break;
        case "previous-selection": adjacent(-1, "select_cue"); break;
        case "next-selection": adjacent(1, "select_cue"); break;
        case "previous-cue": adjacent(-1, "move_playhead"); break;
        case "next-cue": adjacent(1, "move_playhead"); break;
        case "previous-sequence": adjacent(-1, "move_playhead", true); break;
        case "next-sequence": adjacent(1, "move_playhead", true); break;
        default: togglePanel(id);
      }
    });
    menu.append(node);
  }
}

function openDialog(mode, renderer) {
  if (!world || over) return;
  view.focusReturn = document.activeElement;
  view.modal = mode;
  closeMenus();
  $("workspace").inert = true;
  $("overlay").hidden = false;
  view.dismiss = renderer($("dialog")).dismiss;
}

function closeDialog() {
  const restore = view.focusReturn;
  view.modal = null;
  view.dismiss = null;
  view.focusReturn = null;
  $("overlay").hidden = true;
  $("workspace").inert = over;
  if (restore && !over && restore.isConnected && !restore.closest("[hidden]")) restore.focus({preventScroll: true});
}

function openPicker(mode, cid = null, field = null, labels = null) {
  openDialog(mode, node => showPicker(node, world, mode, cid, field, labels, {send, edit, close: closeDialog}));
}

function focusInspector(field) {
  const cue = world.cues[world.lists[world.active_list].selected];
  if (!cue || world.mode !== "edit") return;
  if (field === "target") {
    if (MEDIA.includes(cue.kind) || TARGETS.includes(cue.kind)) openPicker("target", cue.id, "target");
    return;
  }
  view.inspector = true;
  view.inspectorTab = "basics";
  draw();
  const fieldEl = $("cue-" + field.replaceAll("_", "-"));
  if (fieldEl) {
    fieldEl.focus({preventScroll: true});
    fieldEl.select?.();
  }
}

function onKeyboard(event) {
  if (!world || over || event.defaultPrevented) return;
  if (event.key === "Escape") {
    event.preventDefault();
    if (view.modal) view.dismiss?.();
    else if (view.menu) closeMenus();
    else send({operation: "panic_all"});
    return;
  }
  if (view.modal || event.target.closest("input, textarea, [contenteditable]")) return;
  const command = event.metaKey || event.ctrlKey;
  const key = shortcutKey(event);
  if (command) {
    let handled = true;
    if (key === "J") openPicker(event.shiftKey ? "move_playhead" : "select_cue");
    else if (key === "ArrowUp" || key === "ArrowDown") adjacent(key === "ArrowUp" ? -1 : 1,
      event.shiftKey ? "move_playhead" : "select_cue");
    else if (key === "I") togglePanel("inspector");
    else if (key === "L") togglePanel("sidebar");
    else if (event.shiftKey && (key === "[" || key === "]" || key === "{" || key === "}")) {
      send({operation: "set_mode", mode: key === "[" || key === "{" ? "edit" : "show"});
    } else handled = false;
    if (handled) event.preventDefault();
    return;
  }
  if (event.altKey || view.menu) return;
  const action = Object.keys(world.shortcuts).find(name => world.shortcuts[name] === key);
  if (!action && (key === "=" || key === "-")) {
    event.preventDefault();
    adjacent(key === "=" ? 1 : -1, "move_playhead", true);
    return;
  }
  if (!action) return;
  event.preventDefault();
  if (action === "go") {
    if (!event.repeat || !world.settings.require_key_up) send({operation: "go"}, {scroll: true});
    return;
  }
  if (event.repeat) return;
  if (["pause_all", "resume_all", "load_selected"].includes(action)) {
    send({operation: action}, {scroll: action === "load_selected"});
    return;
  }
  const cue = world.cues[world.lists[world.active_list].selected];
  if (action === "panic_selected" || action === "pause_selected") {
    if (cue) send({operation: action === "panic_selected" ? "panic_cue" : "pause_cue", cue: cue.id});
    return;
  }
  if (!cue || world.mode !== "edit") return;
  if (action === "flag_cue") edit(cue.id, "flagged", !cue.flagged);
  else if (action === "edit_continue") {
    const choices = ["none", "auto_continue", "auto_follow"];
    edit(cue.id, "continue_mode", choices[(choices.indexOf(cue.continue_mode) + 1) % choices.length]);
  } else if (action.startsWith("edit_")) focusInspector(action.slice(5));
}

$("go").addEventListener("click", () => send({operation: "go"}, {scroll: true}));
for (const operation of ["reset", "pause_all", "resume_all", "panic_all"]) {
  $(operation.replaceAll("_", "-")).addEventListener("click", () => send({operation}, {scroll: operation === "reset"}));
}
$("active-tab").addEventListener("click", () => setSidebarTab("active"));
$("lists-tab").addEventListener("click", () => setSidebarTab("lists"));
for (const panel of ["toolbox", "masthead", "inspector", "sidebar"]) {
  $("toggle-" + panel).addEventListener("click", () => togglePanel(panel));
}
for (const mode of ["edit", "show"]) $(mode + "-mode").addEventListener("click", () => send({operation: "set_mode", mode}));
$("view-menu-button").addEventListener("click", () => toggleMenu("view"));
$("settings").addEventListener("click", () => openDialog("settings", node => showSettings(node, world, {send, close: closeDialog})));
$("warnings").addEventListener("click", () => openPicker("warnings"));
$("standby-notes").addEventListener("blur", commitStandbyNotes);
document.addEventListener("click", event => {
  if (view.menu && !event.target.closest(".menu, #view-menu-button, #add-control-cue")) closeMenus();
});
document.addEventListener("keydown", onKeyboard);
buildViewMenu();
