import {
  $, COLORS, INSTANT, MEDIA, MODES, RETRIGGERS, SCOPES, TARGETS,
  button, chosen, element, formatTime, icon, labelCue, parseTime, shortcutKey, targetLabel,
} from "./model.js";

const GENERAL_LIMITS = {"minimum_go": [0, 60], "panic_seconds": [0, 60], "number_increment": [0.001, 1000]};
const CUE_LIMITS = {"duration": 3600, "pre_wait": 3600, "post_wait": 3600, "fade_seconds": 60};
const TEXT_LIMITS = {"name": 92, "number": 16, "notes": 320};

function checkbox(id, label, state, callback = null) {
  const node = callback ? button(id, null, "check-control", label) : element("span", "check-control readonly");
  if (callback) {
    node.setAttribute("role", "checkbox");
    node.setAttribute("aria-checked", String(Boolean(state)));
    node.addEventListener("click", () => callback(!state));
  }
  node.append(icon("check-mark"), element("span", "", label));
  return node;
}

function fieldRow(label, control, className = "") {
  const row = element("div", "field-row " + className);
  if (control instanceof HTMLInputElement || control instanceof HTMLTextAreaElement) {
    const name = element("label", "", label);
    name.htmlFor = control.id;
    row.append(name);
  } else {
    row.append(element("span", "field-label", label));
  }
  row.append(control);
  return row;
}

function cueText(cue, field, change, multiline = false) {
  const numeric = Object.hasOwn(CUE_LIMITS, field);
  const control = element(multiline ? "textarea" : "input");
  control.id = "cue-" + field.replaceAll("_", "-");
  if (!multiline) control.type = "text";
  control.autocomplete = "off";
  control.spellcheck = false;
  control.maxLength = numeric ? 15 : TEXT_LIMITS[field];
  if (numeric) control.inputMode = "decimal";
  control.value = numeric ? formatTime(cue[field], 3) : cue[field];
  control.dataset.original = control.value;
  let rejectedValue;

  function validate() {
    const value = numeric ? parseTime(control.value) : control.value;
    const valid = !numeric || Number.isFinite(value) && value >= 0 && value <= CUE_LIMITS[field];
    control.dataset.error = String(!valid);
    control.setAttribute("aria-invalid", String(!valid));
    const message = $("inspector-message");
    if (message && !valid) message.textContent = "Enter a duration between 0 and " + CUE_LIMITS[field] + " seconds.";
    else if (message?.textContent.startsWith("Enter a duration")) message.textContent = "";
    return valid ? value : undefined;
  }

  async function commit() {
    const submitted = control.value;
    if (submitted === control.dataset.original || submitted === rejectedValue || control.dataset.sending === "true") return;
    const value = validate();
    if (value === undefined) return;
    control.dataset.sending = "true";
    const result = await change(cue.id, field, value);
    control.dataset.sending = "false";
    if (result?.ok) control.dataset.original = submitted;
    else if (result?.ok === false) rejectedValue = submitted;
  }

  control.addEventListener("input", () => {
    rejectedValue = undefined;
    validate();
  });
  control.addEventListener("blur", commit);
  if (!multiline) {
    control.addEventListener("keydown", event => {
      if (event.key === "Enter") {
        event.preventDefault();
        commit();
      }
    });
  }
  return control;
}

function dropdown(cue, field, labels, openPicker) {
  const label = labels[cue[field]];
  const control = button("choose-" + field.replaceAll("_", "-"), label, "field-trigger", label);
  control.setAttribute("aria-haspopup", "dialog");
  control.addEventListener("click", () => openPicker("choices", cue.id, field, labels));
  control.append(icon("chevron"));
  return control;
}

function colorButton(cue, field, openPicker) {
  const control = button("choose-" + field, null, "color-dot", field === "color" ? "Color" : "Second color");
  const color = cue[field];
  if (color) control.style.setProperty("--cue-color", "var(--" + color + ")");
  control.title = (field === "color" ? "Color" : "Second color") + " · " + COLORS[color];
  control.addEventListener("click", () => openPicker("choices", cue.id, field, COLORS));
  return control;
}

function inspectorBasics(world, cue, actions) {
  const body = element("div", "basics-grid");
  const timing = element("div", "timing-fields");
  const content = element("div", "cue-content");
  const flags = element("div", "cue-flags");
  const text = (label, field, opts = {}) => fieldRow(label, cueText(cue, field, actions.edit, opts.multi), opts.className);
  const readonly = (label, value) => fieldRow(label, element("span", "field-readout", value));

  timing.append(
    text("Number", "number"),
    INSTANT.includes(cue.kind) ? readonly("Duration", "—") : text("Duration", "duration"),
    text("Pre-Wait", "pre_wait"),
    cue.continue_mode === "auto_follow" ? readonly("Post-Wait", formatTime(cue.duration, 3)) : text("Post-Wait", "post_wait"),
    fieldRow("Continue", dropdown(cue, "continue_mode", MODES, actions.openPicker)),
  );
  content.append(text("Name", "name"));
  if (MEDIA.includes(cue.kind) || TARGETS.includes(cue.kind)) {
    const target = button("choose-target", targetLabel(world, cue), "field-trigger target-picker-trigger", "Choose target");
    target.setAttribute("aria-haspopup", "dialog");
    target.addEventListener("click", () => actions.openPicker("target", cue.id, "target"));
    const row = fieldRow("Target", target, "target-row");
    if (cue.target) {
      const clear = button("clear-target", null, "small-icon-button", "Clear target");
      clear.append(icon("active-glyph cross-icon"));
      clear.addEventListener("click", () => actions.edit(cue.id, "target", null));
      row.append(clear);
    }
    content.append(row);
  } else {
    content.append(readonly("Target", "—"));
  }
  content.append(text("Notes", "notes", {multi: true, className: "notes-row"}));
  const colors = element("div", "color-control");
  colors.append(element("span", "", "Color"), colorButton(cue, "color", actions.openPicker), colorButton(cue, "color2", actions.openPicker));
  const flag = (label, field) => checkbox("cue-" + field.replaceAll("_", "-"), label, cue[field],
    next => actions.edit(cue.id, field, next));
  const message = element("div", "field-alert");
  message.id = "inspector-message";
  message.setAttribute("role", "status");
  const tail = element("div", "flag-tail");
  tail.append(flag("Auto-load", "auto_load"), flag("Armed", "armed"));
  if (!cue.armed) tail.append(flag("Skip if disarmed", "skip_disarmed"));
  flags.append(colors, flag("Flagged", "flagged"), message, tail);
  body.append(timing, content, flags);
  return body;
}

function inspectorTriggers(cue, actions) {
  const body = element("div", "inspector-triggers");
  const check = (label, field) => checkbox("cue-" + field.replaceAll("_", "-"), label, cue[field],
    next => actions.edit(cue.id, field, next));
  body.append(fieldRow("On second trigger", dropdown(cue, "retrigger", RETRIGGERS, actions.openPicker)));
  body.append(check("Fade & Stop Others Over Time", "fade_others"));
  if (cue.kind === "fade") body.append(check("Stop Target When Done", "stop_target"));
  if (cue.fade_others) {
    body.append(
      fieldRow("Affect", dropdown(cue, "fade_scope", SCOPES, actions.openPicker)),
      fieldRow("Over time", cueText(cue, "fade_seconds", actions.edit)),
    );
  }
  const alert = element("div", "field-alert");
  alert.id = "inspector-message";
  alert.setAttribute("role", "status");
  body.append(alert);
  return body;
}

export function fillInspector(world, activeTab, actions) {
  const tabs = $("inspector-tabs");
  const body = $("inspector-body");
  const cid = world.lists[world.active_list].selected;
  const cue = world.cues[cid];
  const groups = [["basics", "Basics"], ["triggers", "Triggers"]];
  const tabButtons = groups.map(([id, name]) => {
    const node = button("inspector-" + id, name);
    chosen(node, activeTab === id);
    node.addEventListener("click", () => actions.selectInspectorTab(id));
    return node;
  });
  if (cue?.kind === "video") {
    for (const label of ["I/O", "Geometry", "Time & Loops", "Video FX"]) tabButtons.push(element("span", "inactive-tab", label));
  } else if (cue?.kind === "audio") {
    tabButtons.push(element("span", "inactive-tab", "Time & Loops"));
  }
  const pop = element("span", "inspector-pop inactive-tab");
  pop.title = "Separate Inspector window";
  pop.append(icon("panel-icon inspector-icon"));
  tabs.replaceChildren(...tabButtons, pop);
  if (!cue) {
    body.replaceChildren(element("p", "inspector-empty", "Select a cue to inspect."));
    return;
  }
  body.replaceChildren(activeTab === "triggers" ? inspectorTriggers(cue, actions) : inspectorBasics(world, cue, actions));
}

function dialogFrame(dialog, title, className) {
  dialog.className = "dialog " + className;
  const top = element("header", "dialog-titlebar");
  const name = element("h2", "", title);
  name.id = "dialog-title";
  const traffic = element("span", "dialog-traffic");
  traffic.setAttribute("aria-hidden", "true");
  traffic.append(icon(""), icon(""), icon(""));
  top.append(traffic, name);
  const main = element("div", "dialog-main");
  const bottom = element("footer", "dialog-footer");
  dialog.replaceChildren(top, main, bottom);
  return {main, bottom};
}

function actionButton(id, text, action, primary = false) {
  const control = button(id, text, "dialog-button" + (primary ? " primary" : ""));
  control.addEventListener("click", action);
  return control;
}

const KEY_LEFT = [
  ["go", "Space", "GO*"], ["preview", "V", "Preview Selected*"],
  ["audition_go", "⌥Space", "Audition GO"], ["audition_preview", "⌥V", "Audition Preview Selected"],
  ["load_selected", "L", "Load Last Selected"], ["panic_selected", "S", "Panic Selected"],
  ["pause_selected", "P", "Pause/Resume Selected"], ["pause_all", "[", "Pause All"], ["resume_all", "]", "Resume All"],
];
const KEY_RIGHT = [
  ["edit_number", "N", "Edit cue number"], ["edit_name", "Q", "Edit cue name"], ["edit_notes", "O", "Edit cue notes"],
  ["edit_target", "T", "Edit cue target"], ["cycle_target", "⌥T", "Cycle cue target type"], ["edit_pre_wait", "E", "Edit cue pre-wait duration"],
  ["edit_duration", "D", "Edit cue action duration"], ["edit_post_wait", "W", "Edit cue post-wait duration"],
  ["edit_continue", "C", "Cycle cue continue mode"], ["flag_cue", "F", "Flag/unflag"],
];
const SETTINGS_NAV = ["General", "Controls", "Audition", "Collaboration", "Templates", "Audio", "Video", "Light", "Network", "MIDI"];

function settingBlock(host, controls, lines) {
  const block = element("div", "setting-block");
  const lead = element("div", "setting-controls");
  const help = element("div", "setting-help");
  lead.append(...controls);
  for (const line of lines) help.append(element("p", "", line));
  block.append(lead, help);
  host.append(block);
}

export function showSettings(dialog, world, actions) {
  const {main, bottom} = dialogFrame(dialog, world.workspace.name + " — Settings", "settings-dialog");
  const nav = element("nav", "settings-nav");
  nav.setAttribute("aria-label", "Settings categories");
  const page = element("div", "settings-page");
  const tabs = element("div", "settings-tabs");
  const content = element("div", "settings-content");
  page.append(tabs, content);
  main.append(nav, page);
  const message = element("span", "settings-message");
  message.setAttribute("role", "status");
  const drafts = {...world.settings};
  const keys = {...world.shortcuts};
  let section = "General", subtab = "General", committing = false;
  const done = actionButton("settings-done", "Done", save, true);
  const fileFooter = ["Import…", "Export…"].map(label => element("span", "dialog-button", label));
  for (const node of fileFooter) node.setAttribute("aria-disabled", "true");
  bottom.append(...fileFooter, message, element("span", "spacer"), done);

  function validate() {
    let error = "";
    for (const [field, [min, max]] of Object.entries(GENERAL_LIMITS)) {
      const value = parseTime(String(drafts[field]));
      const valid = Number.isFinite(value) && value >= min && value <= max;
      const control = $("setting-" + field.replaceAll("_", "-"));
      if (control) {
        control.dataset.error = String(!valid);
        control.setAttribute("aria-invalid", String(!valid));
      }
      if (!valid && !error) error = "Enter a value from " + min + " to " + max + ".";
    }
    const used = Object.values(keys).filter(value => value !== null);
    if (used.length !== new Set(used).size) error = "This key is already assigned.";
    done.disabled = Boolean(error) || committing;
    message.textContent = error;
    return !error;
  }

  async function save() {
    if (!validate()) return;
    committing = true;
    done.disabled = true;
    const changes = {};
    for (const [field, value] of Object.entries(drafts)) {
      const parsed = Object.hasOwn(GENERAL_LIMITS, field) ? parseTime(String(value)) : value;
      if (parsed !== world.settings[field]) changes[field] = parsed;
    }
    const commands = Object.keys(changes).length ? [{operation: "set_general", changes}] : [];
    const modifiedKeys = Object.entries(keys).filter(([action, key]) => world.shortcuts[action] !== key);
    for (const [action, key] of modifiedKeys) if (key === null) commands.push({operation: "set_shortcut", action, key});
    const original = {...world.shortcuts};
    for (const [action, key] of modifiedKeys) {
      if (key !== null && Object.entries(original).some(([other, prior]) => other !== action && prior === key && keys[other] !== key && keys[other] !== null)) {
        if (!commands.some(command => command.operation === "set_shortcut" && command.action === action && command.key === null)) {
          commands.push({operation: "set_shortcut", action, key: null});
        }
      }
    }
    for (const [action, key] of modifiedKeys) if (key !== null) commands.push({operation: "set_shortcut", action, key});
    for (const command of commands) {
      const result = await actions.send(command);
      if (!result?.ok) {
        committing = false;
        validate();
        message.textContent = result?.error || "Settings could not be saved.";
        return;
      }
    }
    actions.close();
  }

  function settingNumber(field, label, unit, toggle = null) {
    const control = element("input", "setting-number");
    control.type = "text";
    control.id = "setting-" + field.replaceAll("_", "-");
    control.inputMode = "decimal";
    control.autocomplete = "off";
    control.value = String(drafts[field]);
    control.maxLength = 13;
    control.setAttribute("aria-label", label);
    control.readOnly = toggle !== null && !drafts[toggle];
    control.addEventListener("input", () => {
      drafts[field] = control.value;
      validate();
    });
    control.addEventListener("keydown", event => {
      if (event.key === "Enter") {
        event.preventDefault();
        save();
      }
    });
    const row = element("div", "setting-control");
    const lead = toggle ? settingCheck(toggle, label) : element("label", "", label);
    if (!toggle) lead.htmlFor = control.id;
    row.append(lead, control, element("span", "setting-unit", unit));
    return row;
  }

  function settingCheck(field, label) {
    return checkbox("setting-" + field.replaceAll("_", "-"), label, drafts[field], next => {
      drafts[field] = next;
      if (field === "auto_number" && !next) drafts.number_increment = world.settings.number_increment;
      drawContent();
      $("setting-" + field.replaceAll("_", "-"))?.focus();
    });
  }

  function unavailable(label) {
    const row = element("div", "unavailable-setting");
    row.append(icon("check-control check-mark"), element("span", "", label), element("span", "blank-slot"));
    return row;
  }

  function drawGeneral() {
    settingBlock(content, [
      settingNumber("minimum_go", "Minimum time required between each GO:", "seconds"),
      settingCheck("require_key_up", "Require a “key up” before re-arming GO"),
    ], [
      "This “double go protection” temporarily disables GO on the workspace.",
      "While disabled, the GO button is displayed with a red border. If the workspace receives a GO during this time, the GO button will flash red.",
    ]);
    settingBlock(content, [settingNumber("panic_seconds", "Panic duration:", "seconds")], [
      "Pressing the escape key will cause all running cues to fade out and stop over this duration. Also used when reverting dashboard edits.",
    ]);
    settingBlock(content, [
      unavailable("When workspace opens, start cue number:"),
      unavailable("Before workspace closes, start cue number:"),
    ], ["To temporarily prevent the start cue from running, hold down the control and option keys while opening the workspace."]);
    settingBlock(content, [
      settingNumber("number_increment", "Auto-number new cues with increment:", "", "auto_number"),
      settingCheck("auto_load_new", "Enable auto-load for new cues"),
    ], []);
    settingBlock(content, [settingCheck("lock_playhead", "Lock playhead to selection")], [
      "When enabled, the playhead and the selection move together.",
      "When disabled, the playhead and the selection move independently. This allows you to view and edit cues without moving the playhead.",
    ]);
  }

  function keyRow([name, example, label]) {
    const node = element("div", "shortcut-row");
    if (!Object.hasOwn(keys, name)) {
      const absent = icon("active-glyph cross-icon");
      absent.style.opacity = ".45";
      node.append(element("span", "shortcut-readonly", example), absent);
    } else {
      const field = button("key-" + name.replaceAll("_", "-"), keys[name] ?? "Unassigned", "shortcut-key", "Change " + label);
      const clear = button("clear-key-" + name.replaceAll("_", "-"), null, "shortcut-clear", "Clear " + label);
      clear.append(icon("active-glyph cross-icon"));
      field.addEventListener("click", () => {
        field.classList.add("recording");
        field.textContent = "Press key";
      });
      field.addEventListener("blur", () => {
        field.classList.remove("recording");
        field.textContent = keys[name] ?? "Unassigned";
      });
      field.addEventListener("keydown", event => {
        if (!field.classList.contains("recording")) return;
        event.preventDefault();
        event.stopPropagation();
        const key = shortcutKey(event);
        if (event.metaKey || event.ctrlKey || event.altKey || !(key === "Space" || /^[!-~]$/.test(key))) {
          if (key === "Escape") {
            field.classList.remove("recording");
            field.textContent = keys[name] ?? "Unassigned";
          }
          return;
        }
        keys[name] = key;
        field.classList.remove("recording");
        field.textContent = key;
        validate();
      });
      clear.addEventListener("click", () => {
        keys[name] = null;
        field.textContent = "Unassigned";
        validate();
      });
      node.append(field, clear);
    }
    node.append(element("span", "shortcut-label", label));
    return node;
  }

  function drawKeyboard() {
    const columns = element("div", "keyboard-columns");
    const left = element("div", "keyboard-list");
    const right = element("div", "keyboard-list");
    for (const [i, row] of KEY_LEFT.entries()) {
      left.append(keyRow(row));
      if (i === 1) left.append(element("p", "key-note", "* When the workspace is set to always audition, these shortcuts behave the same way as the Audition shortcuts below."));
    }
    const escape = element("div", "escape-actions");
    for (const [label, name] of [["Single Escape", "Panic All"], ["Double Escape", "Hard Stop All"]]) {
      const row = element("div");
      row.append(element("span", "", label), element("span", "", "—"), element("span", "", name));
      escape.append(row);
    }
    left.append(escape);
    right.append(...KEY_RIGHT.map(keyRow));
    columns.append(left, right);
    content.append(columns);
  }

  function drawContent() {
    content.replaceChildren();
    if (section === "Controls") drawKeyboard();
    else if (subtab === "General") drawGeneral();
    else settingBlock(content, [settingCheck("reverse_active", "Show newest active cues first")], [
      "Reverse the start order in the Active Cues tab.",
    ]);
    validate();
  }

  function draw() {
    nav.replaceChildren();
    for (const label of SETTINGS_NAV) {
      if (label !== "General" && label !== "Controls") {
        nav.append(element("span", "muted-entry", label));
        continue;
      }
      const node = button("settings-nav-" + label.toLowerCase(), label);
      chosen(node, section === label);
      node.addEventListener("click", () => {
        section = label;
        subtab = label === "General" ? "General" : "Keyboard";
        draw();
        $("settings-nav-" + label.toLowerCase())?.focus();
      });
      nav.append(node);
    }
    const tabsFor = section === "General" ? ["General", "File Management", "Display"] : ["Keyboard", "Workspace MIDI", "OSC"];
    tabs.replaceChildren(...tabsFor.map(label => {
      if (!["General", "Keyboard", "Display"].includes(label)) return element("span", "muted-entry", label);
      const node = button("settings-tab-" + label.toLowerCase(), label);
      chosen(node, subtab === label);
      node.addEventListener("click", () => {
        subtab = label;
        draw();
        $("settings-tab-" + label.toLowerCase())?.focus();
      });
      return node;
    }));
    drawContent();
  }
  draw();
  return {dismiss: save};
}

const PICKER_TITLES = {
  move_playhead: "Move Playhead to Cue…", select_cue: "Select Cue…", target: "Choose Target",
  warnings: "Warnings", continue_mode: "Continue", color: "Color", color2: "Second Color",
  retrigger: "On second trigger", fade_scope: "Affect",
};

export function showPicker(dialog, world, mode, cid, field, labels, actions) {
  const cue = world.cues[cid];
  const {main, bottom} = dialogFrame(dialog, PICKER_TITLES[field ?? mode], "picker-dialog");
  const body = element("div", "picker-body");
  main.append(body);
  const amount = element("span", "setting-help");
  const resultList = element("div", "picker-results");
  const search = element("input", "picker-search");
  search.id = "picker-search";
  search.type = "text";
  search.autocomplete = "off";
  search.placeholder = mode === "target" && MEDIA.includes(cue.kind) ? "Find a file" : "Find a cue by number or name";
  search.setAttribute("aria-label", search.placeholder);
  const close = actionButton("picker-cancel", mode === "warnings" ? "Done" : "Cancel", actions.close);

  if (mode === "choices") {
    resultList.classList.toggle("palette-results", field === "color" || field === "color2");
    body.append(resultList);
  } else {
    body.append(search, resultList);
  }
  bottom.append(amount, element("span", "spacer"), close);

  let rows;
  if (mode === "target" && MEDIA.includes(cue.kind)) {
    rows = Object.values(world.assets).filter(item => item.kind === cue.kind)
      .sort((a, b) => a.name.localeCompare(b.name)).map(item => [item.id, item.name, item.name]);
  } else if (mode === "choices") {
    rows = Object.entries(labels).map(([value, name]) => [value, name, name]);
  } else {
    const ids = mode === "target" || mode === "warnings" ? world.list_order.flatMap(id => world.lists[id].cue_ids) :
      world.lists[world.active_list].cue_ids;
    rows = ids.filter(id => mode !== "target" || id !== cid)
      .filter(id => mode !== "warnings" || world.cues[id].issue || world.cues[id].warning)
      .map(id => {
        const item = world.cues[id];
        return [id, labelCue(item), [item.number, item.name].join(" "), mode === "warnings" ? item.issue || item.warning : ""];
      });
  }

  async function choose(value) {
    if (mode === "choices" || mode === "target") {
      const result = await actions.edit(cid, field, value);
      if (result?.ok) actions.close();
    } else if (mode !== "warnings") {
      const result = await actions.send({operation: mode, cue: value}, {scroll: true});
      if (result?.ok) actions.close();
    }
  }

  function draw() {
    const query = search.value.trim().toLowerCase();
    const shown = rows.filter(([, label, searchKey]) => !query || label.toLowerCase().includes(query) || searchKey.toLowerCase().includes(query));
    if (!shown.length) {
      resultList.replaceChildren(element("p", "picker-empty", "No matching " + (mode === "target" && MEDIA.includes(cue.kind) ? "files." : "cues.")));
    } else {
      resultList.replaceChildren(...shown.map(([value, label, , issue]) => {
        if (mode === "warnings") return element("div", "warning-description", label + " · " + issue);
        const control = button("", null, "picker-result", label);
        control.dataset.pick = value;
        if (resultList.classList.contains("palette-results")) {
          const dot = icon("color-dot");
          if (value) dot.style.setProperty("--cue-color", "var(--" + value + ")");
          control.append(dot);
        }
        control.append(element("span", "result-name", label));
        control.addEventListener("click", () => choose(value));
        return control;
      }));
    }
    amount.textContent = mode === "choices" ? "" : shown.length + (shown.length === 1 ? " match" : " matches");
  }
  draw();
  search.addEventListener("input", draw);
  search.addEventListener("keydown", event => {
    if (mode === "select_cue" && (event.metaKey || event.ctrlKey) && shortcutKey(event) === "P") {
      event.preventDefault();
      const standby = world.lists[world.active_list].playhead;
      if (standby) choose(standby);
    } else if (event.key === "Enter" && resultList.querySelectorAll("button").length === 1) {
      event.preventDefault();
      resultList.querySelector("button").click();
    }
  });
  if (mode !== "choices") search.focus();
  else resultList.querySelector("button")?.focus();
  return {dismiss: actions.close};
}
