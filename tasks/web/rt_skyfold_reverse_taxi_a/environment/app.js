"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const field = $("command-bar");
  const view = {
    selected: null, stripOpen: false, layers: {fixes: false, star: false, sid: false},
    zoom: 1, panX: 0, panY: 0, dialog: null, tutorial: false, tutorialStep: 0, scopeMode: false,
  };
  const menus = {display: $("display-menu"), gear: $("gear-menu"), help: $("help-menu")};
  const dialogs = {airport: $("airport-dialog"), settings: $("settings-dialog"), guide: $("guide-dialog"), commands: $("command-reference")};
  const stage = $("workplace");
  const targetLayer = $("aircraft-targets");
  const stripLists = {arrival: $("arrival-strips"), departure: $("departure-strips")};
  const draw = SkyfoldRadar.create($("map"), $("tracks"), targetLayer);
  SkyfoldRadar.drawIcon($("display-button").querySelector("canvas"));

  let state = null;
  let aliases = {};
  let menu = null;
  let over = false;
  let waiting = false;
  let lastRadioKey = "";
  let lastEntry = "";
  let drag = null;
  let settingMenu = null;
  const pad = (value, places) => String(value).padStart(places, "0");

  function node(tag, text, name) {
    const result = document.createElement(tag);
    if (text !== undefined && text !== null) result.textContent = text;
    if (name) result.className = name;
    return result;
  }

  function button(label, className = "") {
    const result = node("button", null, className);
    result.type = "button";
    result.setAttribute("aria-label", label);
    return result;
  }

  function clockDisplay(s) {
    return `${pad(Math.floor(s / 3600), 2)}${pad(Math.floor(s / 60) % 60, 2)}/${pad(s % 60, 2)}`;
  }

  function focusedCommand() {
    if (!over && !view.dialog && !state?.paused) field.focus({preventScroll: true});
  }

  function updateInert() {
    const modal = !!view.dialog && !over;
    $("dialogs").hidden = !modal;
    $("paused-layer").hidden = !state?.paused || over;
    stage.inert = modal || !!state?.paused || over;
    $("paused-layer").inert = modal || over;
    $("dialogs").inert = over;
  }

  function setMenu(name) {
    menu = name;
    for (const [id, popup] of Object.entries(menus)) {
      popup.hidden = id !== menu;
      $(`${id}-button`).setAttribute("aria-expanded", String(id === menu));
    }
  }

  function setDialog(name) {
    view.dialog = name;
    setMenu(null);
    closeSearch(false);
    closeSettingMenu();
    for (const [id, dialog] of Object.entries(dialogs)) dialog.hidden = id !== name;
    if (name === "airport") {
      $("airport-search").value = "";
      renderAirportDirectory();
    } else if (name === "settings") {
      renderSettings();
    } else if (name === "guide") {
      renderGuide();
    } else if (name === "commands") {
      renderCommandReference();
    }
    updateInert();
    if (name === "airport") $("airport-search").focus({preventScroll: true});
    if (name === "guide" || name === "commands") dialogs[name].focus({preventScroll: true});
    if (!name) focusedCommand();
    if (state) draw(state, view);
    $("airport-button").classList.toggle("active", name === "airport");
  }

  function renderAirportDirectory() {
    const list = $("airport-list");
    const phrase = $("airport-search").value.trim().toLowerCase();
    const terms = phrase.split(/\s+/);
    const airports = state.airports.filter(item => terms.every(term => `${item.id} ${item.name}`.toLowerCase().includes(term)));
    if (phrase) {
      const rank = item => item.id.toLowerCase() === phrase ? 0 : item.name.toLowerCase().startsWith(phrase) ? 1 : 2;
      airports.sort((left, right) => rank(left) - rank(right) || left.id.localeCompare(right.id));
    }
    list.replaceChildren();
    list.scrollTop = 0;
    if (!airports.length) {
      list.append(node("p", "No matching airports", "directory-empty"));
      return;
    }
    const frag = document.createDocumentFragment();
    for (const airport of airports) {
      const row = node("div", null, "airport-row");
      row.dataset.airportRow = airport.id;
      const icon = node("span", null, "traffic-level");
      icon.setAttribute("role", "img");
      icon.setAttribute("aria-label", `Traffic level ${airport.level}`);
      for (let plane = 0; plane < airport.level; plane += 1) {
        icon.append(node("span", null, "traffic-plane"));
      }
      const choose = button(`Select ${airport.id} ${airport.name}`);
      choose.dataset.airport = airport.id;
      choose.textContent = "Select";
      row.append(icon, node("span", airport.id, "airport-code"), node("span", airport.name, "airport-name"), choose);
      frag.append(row);
    }
    list.append(frag);
  }

  function closeSettingMenu() {
    if (!settingMenu) return;
    const row = settingMenu.closest(".setting-row");
    row.querySelector(".setting-trigger").setAttribute("aria-expanded", "false");
    settingMenu.remove();
    settingMenu = null;
  }

  function renderSettings() {
    const list = $("settings-list");
    const frag = document.createDocumentFragment();
    for (const key of state.setting_order) {
      const setting = state.setting_options[key];
      const row = node("div", null, "setting-row");
      row.dataset.settingRow = key;
      const name = node("span", setting.label, "setting-label");
      const value = node("span", state.settings[key], "setting-value");
      const trigger = button(setting.label, "setting-trigger");
      trigger.dataset.settingKey = key;
      trigger.setAttribute("aria-expanded", "false");
      trigger.textContent = "▾";
      row.append(name, value, trigger);
      frag.append(row);
    }
    list.replaceChildren(frag);
  }

  function openSettingMenu(key) {
    const row = $("settings-list").querySelector(`[data-setting-row="${key}"]`);
    const reopened = settingMenu?.parentNode === row;
    closeSettingMenu();
    if (reopened) return;
    const options = node("div", null, "setting-options");
    options.setAttribute("role", "listbox");
    options.setAttribute("aria-label", state.setting_options[key].label);
    if (row.offsetTop > 270) options.classList.add("above");
    for (const value of state.setting_options[key].options) {
      const pick = button(value);
      pick.textContent = value;
      pick.dataset.option = value;
      pick.dataset.setting = key;
      pick.setAttribute("role", "option");
      pick.setAttribute("aria-selected", String(value === state.settings[key]));
      options.append(pick);
    }
    row.querySelector(".setting-trigger").setAttribute("aria-expanded", "true");
    row.append(options);
    settingMenu = options;
  }

  function guideTable(container, procedures, groups) {
    for (let first = 0; first < procedures.length; first += 6) {
      const table = node("table", null, "procedure-table");
      const series = procedures.slice(first, first + 6);
      const heading = table.createTHead().insertRow();
      heading.append(node("th", "PROCEDURES →"), ...series.map(proc => node("th", proc.id)));
      const body = table.createTBody();
      const names = body.insertRow();
      names.append(node("td", "RUNWAYS ↓"), ...series.map(proc => node("td", proc.name)));
      for (const group of groups) {
        const row = body.insertRow();
        row.append(node("td", `${group}'s`), ...series.map(proc => node("td", proc.groups.includes(group) ? "✔" : "")));
      }
      if (series[0].kind === "STAR") {
        const row = body.insertRow();
        row.append(node("td", "Final (ft)"), ...series.map(proc => node(
          "td",
          Math.min(...Object.values(proc.restrictions).map(limit => limit.altitude)).toLocaleString("en-US"),
          "guide-final-altitude",
        )));
      }
      container.append(table);
    }
  }

  function renderGuide() {
    const content = $("guide-content");
    const airport = state.airport;
    const procedures = Object.values(airport.procedures);
    const groups = [...new Set(Object.values(airport.runways).map(runway => runway.group))].sort((a, b) => Number(a) - Number(b));
    const sids = procedures.filter(item => item.kind === "SID");
    const stars = procedures.filter(item => item.kind === "STAR");
    const intro = node("p", null, "facility-intro");
    intro.append(document.createTextNode(`${airport.radio.replace("Approach", "TRACON")}, ${airport.region}`), node("br"),
      document.createTextNode(`${airport.operations.toLocaleString("en-US")} aircraft movements in 2025 (Regional Traffic Survey)`));
    content.replaceChildren(node("h2", "About this facility"), intro,
      node("p", `This is the TRACON position at ${airport.id.slice(1)}, serving ${airport.name}, one of the major commercial airports in the ${airport.region} terminal area.`, "facility-intro"),
      node("h2", "Airspace"),
      node("p", `Class B airspace extends to ${airport.ceiling.toLocaleString("en-US")} feet above sea level, encompassing the area around the airport.`, "airspace-summary"),
      node("h2", "Instrument Procedures", "procedure-heading"),
      node("p", `${airport.name} has ${stars.length} STAR procedures, and ${sids.length} SID procedures.`, "procedure-heading"),
      node("h3", "SIDs", "procedure-heading"));
    guideTable(content, sids, groups);
    content.append(node("h3", "STARs"));
    guideTable(content, stars, groups);
    content.append(node("h2", "Runways and preferred use", "later-guide"),
      node("p", `With prevailing winds, departures use ${airport.preferred_departures.join(", ")} and arrivals use ${airport.preferred_arrivals.join(", ")}. Established aircraft follow the localizer and glideslope. Runway ends on the same pavement share its use.`),
      node("h2", "Airports of interest"));
    for (const id of [airport.id, ...airport.neighbors]) {
      const entry = state.airports.find(item => item.id === id);
      if (!entry) continue;
      const row = node("p");
      row.append(`${entry.id}  ${entry.name}  ·  `,
        node("span", entry.operations.toLocaleString("en-US"), "guide-movement-count"), " annual operations");
      content.append(row);
    }
    dialogs.guide.scrollTop = 0;
  }

  function renderCommandReference() {
    const rows = Object.values(state.syntax).map(syntax => {
      const row = node("tr");
      row.append(node("th", syntax.label), node("td", syntax.aliases.join(", ")), node("td", syntax.arguments));
      row.firstChild.scope = "row";
      return row;
    });
    $("aircraft-syntax").replaceChildren(...rows);
    dialogs.commands.scrollTop = 0;
  }

  function scrollPanel(panel, key) {
    const page = panel.clientHeight - 35;
    const positions = new Map([
      ["PageUp", panel.scrollTop - page],
      ["PageDown", panel.scrollTop + page],
      ["Home", 0],
      ["End", panel.scrollHeight],
    ]);
    if (!positions.has(key)) return false;
    panel.scrollTop = positions.get(key);
    return true;
  }

  const tutorialCopy = [
    ["Welcome!", 'Welcome to the tutorial for the Skyfold Air Traffic Control Simulator. You can show/hide this tutorial at any time by expanding the "?" icon at the bottom right.'],
    ["The scope", "Aircraft are white targets with a callsign and an altitude and groundspeed block. The strip bay on the right separates arrivals and overflights from departures."],
    ["Giving instructions", "Enter the callsign and one or more instructions, then press Enter. Click a strip to enter its callsign. Tab after a callsign opens command search."],
    ["Departures", "Taxi to a runway and hold short, assign an altitude or clear a climb via SID, then use cto when the runway is clear."],
    ["Arrivals", "Assign headings, altitudes and speeds to build spacing. Clear an arrival for the ILS with i and the runway. It flies its heading until it intercepts the localizer."],
    ["Separation", "Use the scope and track history to maintain separation. The display menu shows fixes, runways and routes and the Airport Guide explains the local procedures."],
  ];

  function tutorial(open) {
    view.tutorial = open;
    $("tutorial").hidden = !open;
    if (open) {
      const [title, text] = tutorialCopy[view.tutorialStep];
      $("tutorial-title").textContent = title;
      $("tutorial-text").textContent = text;
    }
    if (state) draw(state, view);
  }

  function tutorialStep(direction) {
    view.tutorialStep = Math.min(tutorialCopy.length - 1, Math.max(0, view.tutorialStep + direction));
    tutorial(true);
  }

  const statusText = {
    taxiing: "Taxiing", hold_short: "Holding short", rolling: "Takeoff roll",
    approach_armed: "ILS cleared", established: "Established", holding: "Holding",
  };

  function createStrip(flight) {
    const row = node("article", null, "strip");
    row.dataset.flightStrip = flight.callsign;
    row.dataset.category = flight.category;
    const callsign = node("span", flight.callsign);
    const model = node("span", `${["H", "J"].includes(flight.wake) ? flight.wake + "/" : ""}${flight.model}/L`);
    const meta = node("span", null, "strip-meta");
    meta.append(node("span", flight.cid), node("span", flight.rules));
    const first = node("div", null, "strip-flight");
    first.append(callsign, model, meta);
    const codes = node("div", null, "strip-code");
    codes.append(node("span", null, "strip-squawk"), node("span", null, "strip-altitude"), node("span", flight.filed_altitude / 100));
    const airport = node("div", null, "strip-airport");
    airport.append(node("span", flight.airport));
    const route = node("div", null, "strip-route");
    const bottom = node("span", null, "strip-bottom");
    bottom.append(node("span", null, "strip-state"), node("span", null, "strip-runway"));
    route.append(node("span", null, "strip-path"), bottom);
    const hit = button(`Select flight strip ${flight.callsign}`, "strip-hit");
    hit.dataset.stripPick = flight.callsign;
    row.append(first, codes, airport, route, hit);
    return row;
  }

  function updateStrip(row, flight) {
    row.classList.toggle("chosen", view.selected === flight.callsign);
    row.querySelector(".strip-squawk").textContent = flight.squawk;
    row.querySelector(".strip-altitude").textContent = flight.target_altitude !== null ? flight.target_altitude / 100 : "-";
    const procedure = flight.procedure || flight.filed_procedure;
    const path = flight.route.length ? flight.route : flight.filed_route;
    const name = flight.category === "departure" ? `${procedure || ""} ${path.at(-1) || ""}` :
      `${flight.filed_route[0] || ""} ${procedure || ""}`;
    row.querySelector(".strip-path").textContent = flight.route_mode === "route" && !flight.procedure &&
      flight.route.length ? flight.route.join(" ") : name.trim();
    row.querySelector(".strip-state").textContent = flight.status === "holding" && flight.hold
      ? `Holding at ${flight.hold.fix}` : statusText[flight.status] || "";
    row.querySelector(".strip-runway").textContent = flight.runway;
  }

  function renderStrips() {
    for (const [category, list] of Object.entries(stripLists)) {
      const stack = list.firstElementChild;
      const entries = state.flights.filter(flight => flight.strip && (category === "departure") === (flight.category === "departure"));
      const existing = new Map([...stack.children].map(row => [row.dataset.flightStrip, row]));
      const stickToBottom = list.scrollHeight - list.clientHeight - list.scrollTop < 4;
      for (const flight of entries) {
        let row = existing.get(flight.callsign);
        if (!row) {
          row = createStrip(flight);
          stack.append(row);
        }
        existing.delete(flight.callsign);
        updateStrip(row, flight);
      }
      for (const row of existing.values()) row.remove();
      if (stickToBottom) list.scrollTop = list.scrollHeight;
    }
  }

  function showStrips(open) {
    view.stripOpen = open;
    $("strips").hidden = !open;
    const tab = $("strip-tab");
    tab.textContent = open ? ">|" : "|<";
    tab.setAttribute("aria-expanded", String(open));
    tab.setAttribute("aria-label", open ? "Close flight strip bay" : "Open flight strip bay");
    if (open) renderStrips();
    if (state) draw(state, view);
  }

  function renderRadio() {
    const messages = state.messages.filter(message => state.clock.sim - message.at <= 105).slice(-5);
    const key = messages.map(message => message.id).join("/");
    if (key !== lastRadioKey) {
      $("radio-log").replaceChildren(...messages.map(message =>
        node("div", message.text, `radio-line ${message.tone}`)));
      lastRadioKey = key;
    }
    for (let i = 0; i < messages.length; i += 1) {
      const age = state.clock.sim - messages[i].at;
      const fade = i < messages.length - 1 ? .94 ** ((messages.length - 1 - i) * 5) : .9;
      $("radio-log").children[i].style.opacity = Math.max(.13, fade * Math.min(1, (112 - age) / 58));
    }
  }

  function paint(packet) {
    const prior = state;
    state = packet.world;
    over = packet.phase !== "active" || packet.can_act === false;
    if (!prior) {
      for (const [operation, syntax] of Object.entries(state.syntax)) {
        for (const alias of syntax.aliases) aliases[alias] = operation;
      }
      focusedCommand();
    }
    if (prior && prior.airport.id !== state.airport.id) {
      view.selected = null;
      view.panX = view.panY = 0;
      view.zoom = 1;
      lastRadioKey = "";
    }
    if (view.selected && !state.radar[view.selected]) view.selected = null;
    $("clock-value").textContent = clockDisplay(state.clock.utc);
    const airport = state.airport.id;
    const wind = state.weather;
    $("wind-value").textContent = `${airport} ${pad(Math.round(wind.direction), 3)} ${pad(Math.round(wind.speed), 2)}`;
    $("altim-value").textContent = `${airport} ${wind.altimeter.toFixed(2)}`;
    $("elevation-value").textContent = `${airport} ${wind.elevation}`;
    $("score").textContent = state.score === null ? "–" : String(state.score).replace("-", "−");
    $("score").classList.toggle("negative", state.score < 0);
    $("score").classList.toggle("positive", state.score > 0);
    $("warp-button").classList.toggle("active", state.warp !== 1);
    $("warp-button").title = `Time warp · ${state.warp}×`;
    $("warp-rate").textContent = `${state.warp.toLocaleString("en-US", {maximumFractionDigits: 2, useGrouping: false})}×`;
    $("pause-button").classList.toggle("active", state.paused);
    if (view.stripOpen) renderStrips();
    if (view.dialog === "settings") {
      for (const row of $("settings-list").children) row.querySelector(".setting-value").textContent = state.settings[row.dataset.settingRow];
    }
    renderRadio();
    draw(state, view);
    $("session-ended").hidden = !over;
    $("end-detail").textContent = packet.phase === "resolved" ? "Session complete" : "Simulation time ended";
    updateInert();
  }

  const runtime = new RealtimeRuntime({
    scenario: window.__taskBootstrap.v0, episode: window.__taskBootstrap.v1, onState: paint,
  }).start();
  window.addEventListener("pagehide", () => runtime.stop(), {once: true});

  const STALE_MESSAGE = "The radar picture has changed. Try the transmission again.";

  function removeRuntimeToast() {
    document.querySelector("#rt-toasts .rt-toast:last-child")?.remove();
  }

  async function send(command) {
    const id = runtime.newCommandId();
    let result = await runtime.command(command, id);
    for (let tries = 0; tries < 2 && result?.ok === false && result.error === STALE_MESSAGE; tries += 1) {
      removeRuntimeToast();
      try {
        await runtime.poll();
      } catch {
        return result;
      }
      result = await runtime.command(command, id);
    }
    if (result?.ok === false) removeRuntimeToast();
    return result;
  }

  function feedback(text = "") {
    const el = $("command-feedback");
    el.textContent = text;
    el.hidden = !text;
    field.setAttribute("aria-invalid", String(!!text));
  }

  async function command(payload, input = false) {
    if (waiting || !state || over) return false;
    waiting = true;
    feedback();
    try {
      const result = await send(payload);
      if (result?.ok) {
        if (input) {
          lastEntry = field.value;
          field.value = view.selected && !view.scopeMode && payload.callsign ? `${view.selected} ` : "";
        }
        if (payload.operation === "airport") setDialog(null);
        if (payload.operation === "setting") {
          closeSettingMenu();
          setDialog(null);
        }
        if (payload.operation === "resume") focusedCommand();
        return true;
      }
      feedback(result?.error || "Transmission not received");
      return false;
    } finally {
      waiting = false;
    }
  }

  function scopeMode() {
    view.scopeMode = !view.scopeMode;
    $("command-mode").setAttribute("aria-pressed", String(view.scopeMode));
    closeSearch(false);
    field.value = "";
    field.placeholder = view.scopeMode ? "enter scope command" : "enter aircraft command";
    field.setAttribute("aria-label", view.scopeMode ? "Scope command" : "Aircraft command");
    field.classList.toggle("scope-input", view.scopeMode);
    feedback();
    focusedCommand();
  }

  function parseCommand(value) {
    const full = value.trim();
    if (!full) return null;
    if (view.scopeMode) {
      const match = full.match(/^(.*\S)\s+(\S+)$/);
      if (!match) return null;
      const text = match[1];
      const callsign = match[2].toUpperCase();
      const op = /^QP_J\b/i.test(text) ? "halo" : /^(?:[1-9](?:\/\d)?|\/\d)$/.test(text) ? "move_block" : "scratchpad";
      return {operation: op, callsign, text};
    }
    const [first, ...tail] = full.split(/\s+/);
    const kind = first.toLowerCase();
    if (kind === "airport") return {operation: "airport", airport: tail.join(" ").toUpperCase()};
    if (kind === "pause" && !tail.length) return {operation: "pause"};
    if (kind === "timewarp" || kind === "tw") {
      return {operation: "timewarp", rate: tail.length === 1 && Number.isFinite(Number(tail[0])) ? Number(tail[0]) : null};
    }
    const text = full.slice(first.length).trim();
    const operation = aliases[tail[0]?.toLowerCase()];
    return operation ? {operation, callsign: first.toUpperCase(), text} : null;
  }

  async function submit() {
    const typed = field.value.trim();
    if (!typed) return;
    if (!view.scopeMode && typed.toLowerCase() === "tutorial") {
      tutorial(!view.tutorial);
      field.value = "";
      return;
    }
    const payload = parseCommand(typed);
    if (!payload) {
      feedback(view.scopeMode ? "Enter a scope instruction and a callsign or squawk" :
        "Say again, enter a callsign followed by a command");
      return;
    }
    await command(payload, true);
  }

  function selectTrack(callsign, source) {
    feedback();
    const current = field.value.trim();
    view.selected = callsign;
    if (view.scopeMode && source === "scope" && current) {
      field.value = `${current} ${callsign}`;
      void submit();
    } else if (!view.scopeMode && source === "scope" && aliases[current.split(/\s+/)[0]?.toLowerCase()]) {
      field.value = `${callsign} ${current}`;
      void submit();
    } else if (!view.scopeMode) {
      field.value = `${callsign} `;
    }
    focusedCommand();
    if (view.stripOpen) renderStrips();
    draw(state, view);
  }

  function closeSearch(focus = true) {
    $("autocomplete").hidden = true;
    if (focus) focusedCommand();
  }

  function renderSearch() {
    const results = $("search-results");
    const query = $("command-search").value.toLowerCase().trim();
    if (!query) {
      results.replaceChildren(node("p", "No matching commands"));
      return;
    }
    const matches = Object.values(state.syntax).filter(syntax => syntax.label.toLowerCase().includes(query) ||
      syntax.aliases.some(alias => alias.includes(query)));
    if (!matches.length) {
      results.replaceChildren(node("p", "No matching commands"));
      return;
    }
    const frag = document.createDocumentFragment();
    for (const syntax of matches) {
      const alias = syntax.aliases.find(item => item.startsWith(query)) || syntax.aliases[0];
      const option = button(`${syntax.label}, ${alias}`);
      option.dataset.commandAlias = alias;
      option.append(document.createTextNode(`${syntax.label}  ${alias}`));
      if (syntax.arguments) option.append(node("span", `  ${syntax.arguments}`));
      frag.append(option);
    }
    results.replaceChildren(frag);
  }

  function openSearch() {
    const callsign = field.value.trim().split(/\s+/)[0]?.toUpperCase();
    if (!state.radar[callsign]) return false;
    const search = $("command-search");
    $("autocomplete").style.left = `${28 + callsign.length * 14.45 + 3}px`;
    field.value = callsign;
    $("autocomplete").hidden = false;
    search.value = "";
    renderSearch();
    search.focus();
    return true;
  }

  function useAlias(alias) {
    field.value = `${field.value.trim()} ${alias} `;
    closeSearch();
  }

  $("command-form").addEventListener("submit", event => {
    event.preventDefault();
    if (!$("autocomplete").hidden) {
      const match = $("search-results").querySelector("button");
      if (match) useAlias(match.dataset.commandAlias);
    } else {
      void submit();
    }
  });
  $("command-search").addEventListener("input", renderSearch);
  $("search-results").addEventListener("click", event => {
    const option = event.target.closest("[data-command-alias]");
    if (option) useAlias(option.dataset.commandAlias);
  });
  field.addEventListener("input", () => {
    feedback();
    if (field.value.includes("`")) scopeMode();
  });
  $("airport-search").addEventListener("input", renderAirportDirectory);
  $("airport-search").addEventListener("keydown", event => {
    if (event.key !== "Enter") return;
    const row = $("airport-list").querySelector("[data-airport]");
    if (row) void command({operation: "airport", airport: row.dataset.airport});
  });
  $("airport-list").addEventListener("click", event => {
    const row = event.target.closest("[data-airport-row]");
    if (row) void command({operation: "airport", airport: row.dataset.airportRow});
  });
  $("settings-list").addEventListener("click", event => {
    const option = event.target.closest("[data-option]");
    if (option) {
      void command({operation: "setting", key: option.dataset.setting, value: option.dataset.option});
    } else {
      const row = event.target.closest("[data-setting-row]");
      if (row) openSettingMenu(row.dataset.settingRow);
    }
  });
  $("dialog-backdrop").addEventListener("click", () => setDialog(null));
  $("strip-tab").addEventListener("click", () => showStrips(!view.stripOpen));
  $("strips").addEventListener("click", event => {
    const row = event.target.closest("[data-flight-strip]");
    if (row) selectTrack(row.dataset.flightStrip, "strip");
  });
  targetLayer.addEventListener("click", event => {
    const hit = event.target.closest("[data-aircraft-target]");
    if (hit) selectTrack(hit.dataset.aircraftTarget, "scope");
  });
  for (const name of Object.keys(menus)) {
    $(`${name}-button`).addEventListener("click", event => {
      event.stopPropagation();
      setMenu(menu === name ? null : name);
    });
  }
  $("display-menu").addEventListener("click", event => {
    const option = event.target.closest("[data-layer]");
    if (!option) return;
    const name = option.dataset.layer;
    view.layers[name] = !view.layers[name];
    option.setAttribute("aria-pressed", String(view.layers[name]));
    setMenu(null);
    draw(state, view);
  });
  $("open-settings").addEventListener("click", () => setDialog("settings"));
  $("airport-button").addEventListener("click", () => setDialog("airport"));
  $("open-guide").addEventListener("click", () => setDialog("guide"));
  $("open-command-reference").addEventListener("click", () => setDialog("commands"));
  $("close-command-reference").addEventListener("click", () => setDialog(null));
  $("command-mode").addEventListener("click", scopeMode);
  $("open-tutorial").addEventListener("click", () => {
    setMenu(null);
    tutorial(!view.tutorial);
  });
  $("previous-tutorial").addEventListener("click", () => tutorialStep(-1));
  $("next-tutorial").addEventListener("click", () => tutorialStep(1));
  $("warp-button").addEventListener("click", () => {
    const rate = state.warp === 1 ? 2 : state.warp === 2 ? 5 : 1;
    void command({operation: "timewarp", rate, source: "footer"});
  });
  $("pause-button").addEventListener("click", () => void command({operation: "pause", source: "footer"}));
  $("paused-layer").addEventListener("click", () => void command({operation: "resume"}));

  document.addEventListener("click", event => {
    if (!event.target.closest(".popup") && menu) setMenu(null);
    if (!event.target.closest("#autocomplete") && event.target !== field && !$("autocomplete").hidden) closeSearch(false);
    if (settingMenu && !event.target.closest(".setting-row")) closeSettingMenu();
  });

  document.addEventListener("keydown", event => {
    if (!state || over) return;
    if (event.key === "Escape") {
      if (settingMenu) closeSettingMenu();
      else if (view.dialog) setDialog(null);
      else if (!$("autocomplete").hidden) closeSearch();
      else if (menu) setMenu(null);
      else if (view.tutorial) tutorial(false);
      else {
        field.value = "";
        feedback();
        view.selected = null;
        showStrips(view.stripOpen);
        focusedCommand();
      }
      return;
    }
    if ((view.dialog === "guide" || view.dialog === "commands") && scrollPanel(dialogs[view.dialog], event.key)) {
      event.preventDefault();
      return;
    }
    if (view.dialog || state.paused || event.target === $("command-search")) return;
    if ((event.key === "`" || event.code === "Backquote") && !event.ctrlKey && !event.altKey) {
      event.preventDefault();
      scopeMode();
      return;
    }
    if (event.key === "Tab" && event.target === field && !view.scopeMode && !event.shiftKey && openSearch()) {
      event.preventDefault();
      return;
    }
    if (event.key === "F7" && view.scopeMode) {
      event.preventDefault();
      field.value = "QP_J ";
      focusedCommand();
      return;
    }
    if (event.target !== field) return;
    const callsign = field.value.trim().split(/\s+/)[0]?.toUpperCase() || view.selected;
    if (!state.radar[callsign]) {
      if (event.key === "ArrowUp" && field.value === "" && lastEntry) {
        event.preventDefault();
        field.value = lastEntry;
      }
      return;
    }
    const keypad = {NumpadDivide: "cto", NumpadMultiply: "i", NumpadAdd: "+", NumpadSubtract: "-"};
    const arrows = {ArrowUp: "c", ArrowDown: "d", ArrowLeft: "t l", ArrowRight: "t r"};
    const insertion = keypad[event.code] || (state.settings.control === "Arrow Keys" ? arrows[event.key] : null);
    if (insertion && !view.scopeMode) {
      event.preventDefault();
      field.value = `${callsign} ${insertion} `;
    }
  });

  const scope = $("scope");
  scope.addEventListener("wheel", event => {
    if (!state || over || event.target.closest("#strips")) return;
    event.preventDefault();
    const prior = view.zoom;
    const rect = scope.getBoundingClientRect();
    view.zoom = Math.max(.47, Math.min(4, view.zoom * Math.exp(-event.deltaY * .0018)));
    const ratio = view.zoom / prior;
    view.panX += (event.clientX - rect.width / 2 - view.panX) * (1 - ratio);
    view.panY += (event.clientY - rect.height / 2 - view.panY) * (1 - ratio);
    draw(state, view);
  }, {passive: false});
  scope.addEventListener("contextmenu", event => event.preventDefault());
  scope.addEventListener("pointerdown", event => {
    if (!state || over || event.target.closest("#strip-area, #tutorial")) return;
    if (event.button !== (state.settings.panning === "Right Click" ? 2 : 1)) return;
    drag = {id: event.pointerId, x: event.clientX, y: event.clientY};
    scope.setPointerCapture(event.pointerId);
  });
  scope.addEventListener("pointermove", event => {
    if (!drag || event.pointerId !== drag.id) return;
    view.panX += event.clientX - drag.x;
    view.panY += event.clientY - drag.y;
    drag.x = event.clientX;
    drag.y = event.clientY;
    draw(state, view);
  });
  scope.addEventListener("lostpointercapture", () => { drag = null; });
  window.addEventListener("resize", () => { if (state) draw(state, view); });
})();
