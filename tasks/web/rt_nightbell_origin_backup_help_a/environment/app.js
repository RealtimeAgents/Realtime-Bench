(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const allStatuses = ["Triggered", "Acknowledged", "Resolved"];
  const priorities = [null, 1, 2, 3, 4, 5];
  const severity = ["critical", "error", "warning", "info"];
  const timelineCategories = ["Assignments", "Custom Fields", "Incident Type Changes", "Integrations",
    "Notes & Communication", "Notifications", "Priority Changes", "Responders", "Status Changes"];
  const types = ["Base Incident", "Security Event"];
  const timers = [300, 600, 900, 1800, 3600, 7200];
  const timeZones = {"UTC":0, "UTC-08:00":-480, "UTC-05:00":-300, "UTC+01:00":60, "UTC+05:30":330, "UTC+09:00":540};
  const modes = {
    high: "High-urgency notifications, escalate as needed",
    low: "Low-urgency notifications, do not escalate",
    dynamic: "Dynamic notifications based on alert severity",
    support: "Based on support hours",
  };
  const alertColumns = {incident: "Incident Title", service: "Service", integration: "Integration",
    source: "Source", class: "Class", component: "Component", group: "Group"};
  const DAY = 86400;
  const EPOCH_PATTERN = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
  const dateFmt = new Intl.DateTimeFormat("en-US", {month:"short", day:"numeric", year:"numeric", timeZone:"UTC"});
  const dateTimeFmt = new Intl.DateTimeFormat("en-US", {month:"short", day:"numeric", year:"numeric", hour:"numeric", minute:"2-digit", timeZone:"UTC"});
  const timeFmt = new Intl.DateTimeFormat("en-US", {hour:"numeric", minute:"2-digit", timeZone:"UTC"});
  const clockFmt = new Intl.DateTimeFormat("en-GB", {hour:"2-digit", minute:"2-digit", second:"2-digit", timeZone:"UTC"});
  const rosterFmt = new Intl.DateTimeFormat("en-US", {weekday:"short", day:"numeric", timeZone:"UTC"});
  const shortDateFmt = new Intl.DateTimeFormat("en-US", {month:"short", day:"numeric", timeZone:"UTC"});

  const ui = {
    page: "incidents", id: "", tab: "incidents", detailTab: "alerts", serviceTab: "activity", teamTab: "users",
    menu: "", modal: null, scope: "all", days: 30, status: ["Triggered", "Acknowledged"], filters: {},
    selected: new Set(), selectedAlerts: new Set(), expanded: new Set(),
    sort: "urgency", direction: -1, validFocus: null,
    paging: {}, sizes: {}, input: {}, jumpError: "", timelineFilter: "", timelineAll: false,
    serviceTeam: "all", business: "all", last: "all", serviceSort: "az",
    alertSort: "status", alertDirection: 1, alertStatus: "all", alertSeverity: "all", alertDays: 30,
    alertColumns: ["incident", "service", "integration", "source"], alertOrder: -1,
    serviceEditing: null, listOrder: [],
  };
  let world, snapshot = "", active = true, submitting = false, feedbackTimer;
  let nextFocus = "";
  let noteToReveal = null;
  let feedback = "";
  const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" })[ch]);
  const cap = value => value ? value.charAt(0).toUpperCase() + value.slice(1) : "";
  const date = value => value == null ? "—" : dateFmt.format(value * 1000);
  const shortDate = value => value == null ? "—" : shortDateFmt.format(value * 1000);
  const datetime = value => value == null ? "—" : dateTimeFmt.format(value * 1000);
  const time = value => value == null ? "—" : timeFmt.format(value * 1000);
  const initials = name => (name || "").split(" ").map(part => part[0]).slice(0,2).join("");
  const person = id => world.users[id]?.name || "—";
  const people = ids => ids?.length ? ids.map(person).join(", ") : "No one on call";
  const serviceName = id => world.services[id]?.name || "Restricted service";
  const policyName = id => world.policies[id]?.name || "—";
  const teamName = id => world.teams[id]?.name || "No team";
  const labelPriority = value => value == null ? "—" : `SEV-${value}`;
  const durationLabel = value => value < 3600 ? `${value / 60} minutes` : `${value / 3600} ${value === 3600 ? "hour" : "hours"}`;
  const searchMatch = (text, query) => String(text ?? "").toLowerCase().includes(query.trim().toLowerCase());
  const ico = name => `<i class="icon i-${esc(name)}" aria-hidden="true"></i>`;
  const arrow = () => `<i class="chevron" aria-hidden="true"></i>`;
  const valueId = value => value == null ? "none" : String(value);
  const tag = (label, type) => `<span class="tag ${type}">${esc(label)}</span>`;
  const statusTag = row => tag(row.resolution === "merged" ? "Resolved (Merged)" : row.status, row.status.toLowerCase());
  const priorityTag = value => value == null ? "—" : tag(labelPriority(value), `p-${value}`);
  const urgencyTag = value => tag(cap(value), value);
  const btn = (label, id, action, options = {}) => {
    const {className = "", data = {}, disabled = false, html = false, aria = "", expanded} = options;
    const attrs = Object.entries(data).map(([key, value]) => ` data-${key}="${esc(value)}"`).join("");
    return `<button type="button"${id ? ` id="${esc(id)}"` : ""} class="${className || "btn"}"
      data-act="${esc(action)}"${attrs}${aria ? ` aria-label="${esc(aria)}"` : ""}
      ${expanded == null ? "" : ` aria-expanded="${expanded}"`}${disabled ? " disabled" : ""}>${html ? label : esc(label)}</button>`;
  };
  const nav = (label, view, id = "", entity = "", tab = "", cls = "text-link") =>
    btn(label, id, "navigate", {className:cls, data:{view, entity, tab}});
  const input = (id, value, options={}) => {
    const {placeholder="", aria="", field=id, max=240, extra="", bag="input"} = options;
    return `<input id="${esc(id)}" value="${esc(value)}" maxlength="${max}" data-bag="${bag}" data-field="${esc(field)}"
      placeholder="${esc(placeholder)}" aria-label="${esc(aria || placeholder || id)}" autocomplete="off" ${extra}>`;
  };
  const textarea = (id, value, field, rows=3, max=2400, bag="modal") =>
    `<textarea id="${esc(id)}" rows="${rows}" maxlength="${max}" data-bag="${bag}" data-field="${esc(field)}"
      aria-label="${esc(field.replaceAll("_"," "))}">${esc(value)}</textarea>`;
  const labeled = (text, id, control, required=false) => `<label class="field-label" for="${id}">${esc(text)}${required ? ' <span class="required">*</span>' : ""}</label>${control}`;
  const checkbox = (id, action, state, aria, data={}, partial=false) =>
    `<input type="checkbox" class="check" id="${esc(id)}" data-act="${action}" aria-label="${esc(aria)}"
      ${Object.entries(data).map(([k,v]) => `data-${k}="${esc(v)}"`).join(" ")}
      ${state ? "checked" : ""} ${partial ? 'data-partial="true"' : ""}>`;
  const tabs = (items, current, action, idPrefix="tab") => `<div class="tabs" aria-label="Sections">${items.map(([key,label,count]) =>
    btn(count==null?label:`${esc(label)} ${tag(count,"tab-count")}`, `${idPrefix}-${key}`, action,
      {className:`tab ${current === key ? "current" : ""}`,data:{value:key},html:count!=null})).join("")}</div>`;
  const menuBtn = (label, key, id=key, className="btn combo", arrowOn=true, aria="") =>
    btn(`${label}${arrowOn ? arrow() : ""}`, id, "menu", {className, html:true, data:{menu:key}, expanded:ui.menu === key, aria});
  const option = (label, action, value, id, extra={}, selected=false) => btn(
    `${selected ? '<span class="option-check" aria-hidden="true">✓</span>' : ""}${esc(label)}`,
    id, action, {className:"option", data:{value,...extra}, html:true});
  const menu = (key, trigger, options, className="") => `<div class="menu-anchor ${className}">
    ${trigger}${ui.menu === key ? `<div class="menu-panel" data-menu-panel="${key}">${options}</div>` : ""}</div>`;
  const dropdown = (key, label, choices, action="choose", options={}) => {
    const {id=key, selected, className="", triggerClass="btn combo", extra={}} = options;
    return menu(key, menuBtn(esc(label),key,id,triggerClass), choices.map(entry => {
      const [val,text] = Array.isArray(entry) ? entry : [entry, entry];
      return option(text, action, valueId(val), `${key}-option-${valueId(val)}`, {field:key,...extra}, val === selected);
    }).join(""), className);
  };

  function patch(parent, html) {
    const template = document.createElement("template");
    template.innerHTML = html;
    syncChildren(parent, template.content);
  }

  function nodeKey(node) {
    if (node.nodeType !== 1) return "";
    return node.id || node.dataset.key || "";
  }

  function syncChildren(host, fresh) {
    const old = [...host.childNodes];
    const index = new Map(old.filter(nodeKey).map(node => [nodeKey(node), node]));
    const used = new Set();
    let anchor = host.firstChild;
    for (const next of [...fresh.childNodes]) {
      const key = nodeKey(next);
      let current = key ? index.get(key) : (anchor && !nodeKey(anchor) ? anchor : null);
      if (current && (current.nodeType !== next.nodeType || current.nodeName !== next.nodeName || used.has(current))) current = null;
      if (!current) {
        current = next.cloneNode(true);
        host.insertBefore(current, anchor);
      } else {
        if (current !== anchor) host.insertBefore(current, anchor);
        syncNode(current, next);
      }
      used.add(current);
      anchor = current.nextSibling;
    }
    for (const node of old) if (!used.has(node)) node.remove();
  }

  function syncNode(current, next) {
    if (current.nodeType !== 1) {
      if (current.nodeValue !== next.nodeValue) current.nodeValue = next.nodeValue;
      return;
    }
    const focused = current === document.activeElement;
    for (const attr of [...current.attributes]) if (!next.hasAttribute(attr.name)) current.removeAttribute(attr.name);
    for (const attr of [...next.attributes]) if (current.getAttribute(attr.name) !== attr.value) current.setAttribute(attr.name, attr.value);
    if (current.matches("input,textarea")) {
      if (current.type === "checkbox" || current.type === "radio") {
        current.checked = next.checked;
        current.indeterminate = next.dataset.partial === "true";
      } else if (!focused && current.value !== next.value) {
        current.value = next.value;
      }
      return;
    }
    syncChildren(current, next);
  }

  function render() {
    if (!world) return;
    const notesAtTop = !$("notes-scroll")?.scrollTop;
    const view = {
      incidents: incidentList, incident: incidentDetail, alerts: globalAlerts,
      alert: alertDetail, directory: serviceDirectory, service: serviceProfile,
      policy: policyView, policies: policyList, schedules: scheduleList, schedule: scheduleDetail,
      teams: teamList, team: teamView, user: userView,
    }[ui.page];
    patch($("workspace"), view ? view() : incidentList());
    renderNav();
    patch($("overlay"), ui.modal && active ? modalView() : "");
    $("surface").inert = Boolean(ui.modal && active);
    $("session-ended").hidden = active;
    for (const id of ["incidents","services","schedules","people","account"]) {
      $(`nav-${id}`).setAttribute("aria-expanded", ui.menu === `nav-${id}`);
    }
    document.querySelectorAll('[data-partial="true"]').forEach(element => {element.indeterminate = true;});
    renderLive();
    if (noteToReveal) {
      const pane = $("notes-scroll");
      const note = pane?.querySelector(`[data-key="${CSS.escape(noteToReveal)}"]`);
      if (note) {
        const visible = pane.getBoundingClientRect();
        const row = note.getBoundingClientRect();
        if (row.top < visible.top || row.bottom > visible.bottom) pane.scrollTop += row.top - visible.top;
      }
      noteToReveal = null;
    } else if (notesAtTop && $("notes-scroll")) {
      $("notes-scroll").scrollTop = 0;
    }
    positionMenus();
    if (nextFocus) {
      $(nextFocus)?.focus({preventScroll:true});
      nextFocus = "";
    }
  }

  function renderNav() {
    const menus = {
      incidents: [["Incidents","incidents","go-incidents"],["Alerts","alerts","go-alerts"]],
      services: [["Service Directory","directory","go-directory"]],
      schedules: [["Schedules","schedules","go-schedules"],["Escalation Policies","policies","go-policies"]],
      people: [["Teams","teams","go-teams"]],
      account: [["My Profile","user","go-profile",world.me]],
    };
    for (const [name, items] of Object.entries(menus)) {
      const content = ui.menu === `nav-${name}` ?
        `<div class="menu-panel global-menu" data-menu-panel="nav-${name}">${items.map(([title,page,id,entity]) =>
          nav(title,page,id,entity,"","option")).join("")}</div>` : "";
      patch($(`nav-${name}-pop`),content);
    }
    $("me-name").textContent = person(world.me);
    $("me-initials").textContent = initials(person(world.me));
  }

  function navigate(page, entity="", tab="") {
    ui.page = page;
    ui.id = entity;
    ui.menu = "";
    ui.modal = null;
    ui.serviceEditing = null;
    ui.expanded.clear();
    ui.selectedAlerts.clear();
    ui.timelineAll = false;
    ui.timelineFilter = "";
    ui.jumpError = "";
    if (page === "incidents") ui.tab = tab || "incidents";
    if (page === "directory") ui.tab = tab || "services";
    if (page === "incident") ui.detailTab = tab || "alerts";
    if (page === "service") ui.serviceTab = tab || "activity";
    if (page === "team") ui.teamTab = tab || "users";
    window.scrollTo(0,0);
    render();
  }

  function tell(text, error=false) {
    feedback = text || "";
    const element = $("feedback");
    element.textContent = feedback;
    element.className = error ? "feedback error" : "feedback";
    element.hidden = !feedback;
    clearTimeout(feedbackTimer);
    if (feedback) feedbackTimer = setTimeout(() => { element.hidden = true; }, 3600);
  }

  function ageText(seconds) {
    if (seconds < 60) return "a few seconds ago";
    if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
    if (seconds < DAY) return `${Math.floor(seconds / 3600)} hr ago`;
    return `${Math.floor(seconds / DAY)} days ago`;
  }

  function remainingText(seconds) {
    if (seconds < 60) return `${Math.max(0, Math.ceil(seconds))} seconds`;
    if (seconds < 3600) return `${Math.ceil(seconds / 60)} minutes`;
    if (seconds < DAY) return `${Math.ceil(seconds / 3600)} hours`;
    return `${Math.ceil(seconds / DAY)} days`;
  }

  function formatDuration(seconds) {
    let minutes = Math.floor(Math.max(seconds,0) / 60);
    const days = Math.floor(minutes / 1440);
    minutes %= 1440;
    return `${days ? days + "d " : ""}${String(Math.floor(minutes/60)).padStart(2,"0")}h ${String(minutes%60).padStart(2,"0")}m`;
  }

  function renderLive() {
    const now = world.clock.now;
    $("local-clock").textContent = `${clockFmt.format(now * 1000)} UTC`;
    for (const node of document.querySelectorAll("[data-relative]")) {
      node.textContent = ageText(now - Number(node.dataset.relative));
    }
    for (const node of document.querySelectorAll("[data-countdown]")) {
      node.textContent = remainingText(Number(node.dataset.countdown) - now);
    }
    for (const node of document.querySelectorAll("[data-duration]")) {
      node.textContent = formatDuration((node.dataset.end ? Number(node.dataset.end) : now) - Number(node.dataset.duration));
    }
    for (const node of document.querySelectorAll("[data-roster-marker]")) {
      const ratio = (now-Number(node.dataset.start))/(Number(node.dataset.end)-Number(node.dataset.start));
      node.style.left = `${Math.min(100,Math.max(0,100*ratio))}%`;
    }
  }

  function positionMenus() {
    if (!ui.menu) return;
    const panel = document.querySelector(`[data-menu-panel="${CSS.escape(ui.menu)}"].menu-panel`);
    if (!panel) return;
    const floating = panel.closest(".notes-scroll,.responders-scroll");
    const anchor = panel.closest(".menu-anchor,.global-item")?.querySelector("button");
    if (!anchor) return;
    const box = anchor.getBoundingClientRect();
    if (floating) {
      const height = Math.min(376, panel.scrollHeight + 2);
      const top = box.bottom + height + 12 < innerHeight ? box.bottom + 5 : Math.max(8, box.top - height - 5);
      panel.style.top = `${top}px`;
      panel.style.left = `${Math.max(8,box.right-panel.offsetWidth)}px`;
    } else if (!panel.closest(".pop-up,.bulk-bar")) {
      const room = Math.floor(innerHeight - box.bottom - 17);
      panel.style.maxHeight = `${Math.min(376,Math.max(132,room))}px`;
    }
  }

  document.addEventListener("scroll",positionMenus,{capture:true,passive:true});

  function paint(state) {
    if (!state.world) return;
    const signature = `${state.generation}:${state.version}`;
    const freshActive = state.phase === "active" && state.can_act !== false;
    if (!freshActive && active) {
      ui.menu = "";
      ui.modal = null;
      ui.serviceEditing = null;
    }
    const changed = signature !== snapshot || active !== freshActive;
    world = state.world;
    active = freshActive;
    if (changed) {
      snapshot = signature;
      render();
    } else {
      renderLive();
    }
    if (["resolved","expired"].includes(state.phase) || state.terminal_reason) runtime.stop();
  }

  const runtime = new RealtimeRuntime({scenario:window.__taskBootstrap.v0, episode:window.__taskBootstrap.v1, onState:paint}).start();
  window.addEventListener("pagehide", () => runtime.stop());
  const STALE = "This view is out of date. Review the current state and try again.";

  async function send(operation, values, complete) {
    if (!active || submitting) return;
    const command = {operation,...values};
    const id = runtime.newCommandId();
    submitting = true;
    tell("");
    if (ui.modal) {
      ui.modal.error = "";
      render();
    }
    try {
      let reply = await runtime.command(command, id);
      for (let retry = 0; reply?.error === STALE && retry < 2; retry++) {
        for (const toast of document.querySelectorAll("#rt-toasts .rt-toast")) {
          if (toast.textContent.includes(STALE)) toast.remove();
        }
        await runtime.poll();
        reply = await runtime.command(command, id);
      }
      if (!reply?.ok) {
        const error = reply?.error || "The action could not be completed.";
        if (ui.modal) ui.modal.error = error;
        else tell(error,true);
        render();
        return;
      }
      ui.menu = "";
      ui.modal = null;
      complete?.();
      render();
    } catch {
      const error = "Could not connect. Try again.";
      if (ui.modal) {
        ui.modal.error = error;
        render();
      } else tell(error,true);
    } finally {
      submitting = false;
    }
  }

  function pageSlice(rows, key, fallback=25) {
    const per = ui.sizes[key] || fallback;
    const max = Math.max(0, Math.ceil(rows.length / per) - 1);
    const index = Math.min(ui.paging[key] || 0, max);
    const first = index * per;
    return {key, per, index, max, first, total:rows.length, items:rows.slice(first,first+per)};
  }

  function pager(page, choices=[10,25,50]) {
    const {key, per, index, max, first, total} = page;
    const id = `per-${key}`;
    return `<div class="pager" aria-label="Pagination">
      ${dropdown(id,`${per} per page`,choices.map(size => [size,`${size} per page`]),"page-size",{selected:per,extra:{key}})}
      <span class="range">${total ? `${first+1}–${Math.min(first+per,total)}` : "0"} of ${total}</span>
      ${btn(ico("prev"),`prev-${key}`,"page",{className:"btn icon-btn",html:true,aria:"Previous page",disabled:index===0,data:{key,index:index-1}})}
      ${btn(ico("next"),`next-${key}`,"page",{className:"btn icon-btn",html:true,aria:"Next page",disabled:index===max,data:{key,index:index+1}})}
    </div>`;
  }

  function empty(text) {
    return `<div class="empty">${esc(text)}</div>`;
  }

  function compareText(a,b) {
    return String(a).localeCompare(String(b), "en", {numeric:true});
  }

  function incidentHref(row, prefix="incident-title") {
    return nav(row.title,"incident",`${prefix}-${row.id}`,row.id,"","table-link");
  }

  function serviceHref(id, prefix="service-link", cls="text-link") {
    return world.services[id] ? nav(serviceName(id),"service",`${prefix}-${id}`,id,"",cls) : esc(serviceName(id));
  }

  function scopeBar() {
    return `<div class="segmented">${[["me","Assigned to me"],["teams","My teams"],["all","All"]].map(([key,label]) =>
      btn(label,`scope-${key}`,"scope",{className:`segment ${ui.scope===key?"selected":""}`,data:{value:key}})).join("")}</div>`;
  }

  function matchesScope(item) {
    return ui.scope === "all" || (ui.scope === "me" && item.assignees.includes(world.me)) ||
      (ui.scope === "teams" && item.team_history.some(team=>world.users[world.me].teams.includes(team)));
  }

  function assignmentFilter(row) {
    return Object.entries(ui.filters).every(([kind,value]) => kind === "user" ? row.assignees.includes(value) : row[kind] === value);
  }

  function getOpenInvites() {
    if (!world.requests.length) return "";
    return `<section class="invite-stack">${world.requests.map(request => {
      const item = world.incidents[request.incident];
      if (!item) return "";
      const data = {incident:item.id, request:request.id};
      return `<div class="invite-row" data-key="${request.id}"><div><strong>Responder request</strong>
        ${incidentHref(item,`invite-title-${request.id}`)}${request.message ? `<p>${esc(request.message)}</p>` : ""}</div>
        ${input(`answer-${request.id}`,ui.input[`answer-${request.id}`],{placeholder:"Message to requester (optional)", max:1200})}
        ${btn("Accept",`accept-${request.id}`,"answer",{className:"btn primary",data:{...data,response:"joined"}})}
        ${btn("Decline",`decline-${request.id}`,"answer",{data:{...data,response:"declined"}})}
      </div>`;
    }).join("")}</section>`;
  }

  function incidentList() {
    const recent = ui.tab === "recent";
    const dayKey = recent ? "days-recent" : "days";
    const ages = [[1,"Created in the last 24 hours"],[7,"Created in the last 7 days"],
      [30,recent?"Created in last 30 days":"Created in the last 30 days"],[90,"Created in the last 90 days"]];
    const visible = Object.values(world.incidents).filter(row => matchesScope(row) &&
      row.created >= world.clock.now - ui.days*DAY && assignmentFilter(row) && (
        !ui.status.length || ui.status.includes(row.status)));
    const keyFn = row => ui.sort === "priority" ? row.priority ?? 6 : ui.sort === "urgency" ? Number(row.urgency === "high") : row.created;
    visible.sort((a,b) => ui.direction*(keyFn(a)-keyFn(b)) || b.created-a.created || b.number-a.number);
    if ($("incidents-table")?.matches(":hover") && ui.listOrder.length) {
      const index = new Map(ui.listOrder.map((id,i)=>[id,i]));
      visible.sort((a,b)=>(index.get(a.id)??Infinity)-(index.get(b.id)??Infinity));
    }
    ui.listOrder = visible.map(row=>row.id);
    const page = pageSlice(visible,"incidents");
    const activity = pageSlice(world.activity.filter(log => {
      const item = world.incidents[log.incident];
      return item && matchesScope(item) && log.at >= world.clock.now - ui.days*DAY;
    }), "recent");
    return `<div class="page incidents-page" data-key="incidents">
      ${getOpenInvites()}
      <div class="page-head"><h1>Incidents</h1>${active && !recent ? btn(`${ico("plus")}New Incident`,"new-incident","new-incident",{className:"btn primary new-incident",html:true}) : ""}</div>
      ${tabs([["incidents","Incidents"],["recent","Recent Activity"]],ui.tab,"incidents-tab")}
      <div class="filters-row inc-filters">
        ${scopeBar()}
        ${dropdown(dayKey,ages.find(([val]) => val === ui.days)[1],ages,"days",{selected:ui.days,className:"date-filter"})}
        ${recent ? "" : renderIncidentFilters()}
      </div>
      <div class="list-tools">
        ${recent ? "<span></span>" : `<div class="jump-wrap">
          ${input("jump-incident",ui.input["jump-incident"],{placeholder:"Jump to incident number",extra:'inputmode="numeric"'})}
          ${ui.jumpError ? `<div class="inline-error" role="status">${esc(ui.jumpError)}</div>` : ""}</div>`}
        ${pager(recent?activity:page)}
      </div>
      ${recent ? recentActivity(activity) : incidentTable(page)}
      ${recent ? "" : incidentBulk()}
    </div>`;
  }

  function renderIncidentFilters() {
    const key = "statuses";
    const choices = allStatuses.map(value => option(value,"status",value,`status-option-${value}`,{},ui.status.includes(value))).join("");
    const statusControl = `<div class="status-control"><div class="status-chips">${ui.status.map(status =>
      `<span class="filter-chip">${esc(status)}${btn(ico("close"),`remove-status-${status}`,"status",{aria:`Remove ${status}`,html:true,className:"chip-close",data:{value:status}})}</span>`).join("")}</div>
      ${menu(key,menuBtn(ui.status.length ? "" : "Status",key,"status-filter","status-toggle",true,"Filter status"),choices,"status-menu")}</div>`;
    const chips = Object.entries(ui.filters).map(([field,value]) => `<span class="filter-chip">
      ${esc(filterLabel(field,value))}${btn(ico("close"),`remove-filter-${field}`,"remove-filter",{aria:`Remove ${field} filter`,html:true,className:"chip-close",data:{field}})}</span>`).join("");
    return `${statusControl}${chips}${btn(ico("edit"),"edit-filters","edit-filters",{className:"btn icon-btn quiet",aria:"Edit filters",html:true})}`;
  }

  function filterLabel(field,value) {
    if (field === "service") return serviceName(value);
    if (field === "user") return person(value);
    if (field === "team") return teamName(value);
    return cap(value);
  }

  function sortHead(label, key) {
    return btn(`${esc(label)}${ui.sort === key ? ico(ui.direction < 0?"down":"up") : ""}`,`sort-${key}`,"sort",{
      className:"head-sort", html:true, data:{value:key}, aria:`Sort by ${label}`,
    });
  }

  function incidentTable(page, compact=false) {
    const selectable = active && page.items.some(i => world.details[i.id]?.can_act);
    const ids = page.items.filter(i => world.details[i.id]?.can_act).map(i => i.id);
    const count = ids.filter(id => ui.selected.has(id)).length;
    const cols = compact ? ["pick","status","priority","urgency","alerts","title"] :
      ["pick","number","status","priority","urgency","type","title","created","alerts","service","assignee"];
    const head = {
      pick: selectable ? checkbox(compact?"service-check-all":"check-all","select-all",count>0 && count===ids.length,
        "Select all incidents",{ids:ids.join(",")},count>0&&count<ids.length) : "",
      number:"#",status:"Status",priority:sortHead("Priority","priority"),urgency:sortHead("Urgency","urgency"),
      type:"Type",title:"Title",created:sortHead("Created","created"),alerts:"Alerts",service:"Service",assignee:"Assigned to",
    };
    const rows = page.items.map(item => {
      const checked = ui.selected.has(item.id);
      const cells = {
        pick:active && world.details[item.id]?.can_act ? checkbox(`select-${item.id}`,"select-incident",checked,
          `Select incident ${item.number}`,{entity:item.id}) : "",
        number:item.number, status:statusTag(item), priority:priorityTag(item.priority), urgency:urgencyTag(item.urgency),
        type:esc(item.type),title:incidentHref(item), created:datetime(item.created),alerts:item.alert_count||"—",
        service:serviceHref(item.service,`row-${item.id}-service`,"table-link service-cell"),
        assignee:item.assignees.map(id=>`<span class="assignee-name" aria-label="Assigned to ${esc(person(id))}">${esc(person(id))}</span>`).join(""),
      };
      return `<tr data-key="${item.id}" class="${checked?"row-selected":""}">${cols.map(col=>`<td class="c-${col}">${cells[col]}</td>`).join("")}</tr>`;
    }).join("");
    return `<div class="table-section ${compact?"compact-list":""}" id="${compact?`${page.key}-table`:"incidents-table"}">
      <table class="data-table incident-table ${compact?"compact":""}">
        <colgroup>${cols.map(col=>`<col class="c-${col}">`).join("")}</colgroup>
        <thead><tr>${cols.map(col=>`<th scope="col" class="c-${col}">${head[col]}</th>`).join("")}</tr></thead>
        <tbody>${rows}</tbody>
      </table>
      ${page.total ? "" : empty(compact ? "There are currently no incidents in this list." : "No incidents match these filters.")}
      </div>`;
  }

  function activityText(log) {
    const words = [["Triggered","triggered"],["Acknowledged","acknowledged"],["Resolved","resolved"]];
    const match = words.find(([word]) => log.text.startsWith(word));
    if (!match) return esc(log.text);
    const [word,cls] = match;
    return `<span class="status-text ${cls}">${word}</span>${esc(log.text.slice(word.length))}`;
  }

  function recentActivity(page) {
    return `<div class="table-section activity-list" id="recent-table"><table class="data-table activity-table">
      <thead><tr><th>Service</th><th>Title</th><th>Time</th><th>Activity</th></tr></thead><tbody>
      ${page.items.map((row,i) => {
        const item = world.incidents[row.incident];
        return `<tr data-key="${item.id}-${row.at}-${i}"><td>${serviceHref(item.service,`activity-${i}`,"table-link")}</td>
          <td>${nav(`[#${item.number}] ${item.title}`,"incident",`activity-incident-${i}`,item.id,"","table-link")}</td>
          <td>at ${time(row.at)}</td><td>${activityText(row)}
          ${row.details && row.category === "Integrations" ? `<div><b>Description:</b> ${esc(row.details)}</div>` : ""}</td></tr>`;
      }).join("")}</tbody></table>${page.total?"":empty("No recent activity matches these filters.")}</div>`;
  }

  function bulkAction(label,id,action,ids,disabled=false,icon="") {
    return btn(`${icon?ico(icon):""}${esc(label)}`,id,action,{className:"bulk-btn",html:true,disabled,
      data:{ids:ids.join(",")}});
  }

  function incidentBulk(service=false) {
    const rows = [...ui.selected].map(id=>world.incidents[id]).filter(Boolean);
    const ids = rows.map(row=>row.id);
    if (!active || !ids.length) return "";
    const open = rows.every(row => row.status !== "Resolved");
    const triggered = rows.every(row => row.status === "Triggered" || row.snoozed && !row.assignees.includes(world.me));
    const ack = rows.every(row => row.status === "Acknowledged");
    return `<section class="bulk-bar" aria-label="Incident bulk actions" id="incident-bulk">
      <strong>${ids.length} selected</strong>
      ${bulkAction("Acknowledge","bulk-acknowledge","ack",ids,!triggered,"bang")}
      ${bulkAction("Resolve","bulk-resolve","resolve",ids,!open,"check")}
      ${service?"":bulkAction("Reassign","bulk-reassign","reassign",ids,!open,"reassign")}
      ${service?"":bulkAction("Responders","bulk-responders","add-responders",ids,!open)}
      ${bulkAction(service?"Merge Incidents":"Merge","bulk-merge","merge",ids,!open)}
      ${snoozeMenu(ids,"bulk-snooze",true,!ack)}
      ${service?"":priorityMenu(ids,"bulk-priority",true)}
      ${service?"":bulkAction("Note","bulk-note","bulk-note",ids)}
    </section>`;
  }


  function line(label, value, cls="") {
    return `<div class="data-line ${cls}"><dt>${esc(label)}</dt><dd>${value}</dd></div>`;
  }

  function breadcrumb(items) {
    return `<div class="breadcrumb" aria-label="Breadcrumb">${items.map((item,i) => {
      const [label,view,id,entity,tab] = item;
      return `${i ? ico("next") : ""}${view ? nav(label,view,id,entity,tab,"crumb-link") : `<span>${esc(label)}</span>`}`;
    }).join("")}</div>`;
  }

  function priorityMenu(ids, id="incident-priority", simple=false) {
    const current = ids.length===1 ? world.incidents[ids[0]]?.priority : undefined;
    const data = {ids:ids.join(",")};
    const label = simple ? "Priority" : "PRIORITY";
    return menu(id,menuBtn(label,id,id,simple?"bulk-btn combo":"btn combo meter-button"),
      priorities.map(p => option(p == null ? "None" : labelPriority(p),"priority",valueId(p),
        `${id}-option-${valueId(p)}`,data,p===current)).join(""),"priority-menu");
  }

  function snoozeMenu(ids, id="incident-snooze", simple=false, disabled=false) {
    const data = {ids:ids.join(",")};
    if (disabled) return btn(`${ico("clock")}Snooze`,id,"snooze",{className:"bulk-btn",html:true,disabled:true,data});
    return menu(id,menuBtn(`${ico("clock")}Snooze`,id,id,simple?"bulk-btn combo":"btn combo"),
      [[1,"1 hr"],[4,"4 hrs"],[8,"8 hrs"],[24,"24 hrs"]].map(([hours,label]) =>
        option(label,"snooze-preset",hours,`${id}-option-${hours}`,data)).join("")+
      option("Other…","snooze-dialog","other",`${id}-other`,data),"snooze-menu");
  }

  function incidentDetail() {
    const item = world.incidents[ui.id];
    if (!item) return `<div class="page">${breadcrumb([["Incidents","incidents","back-incidents"],["Incident"]])}${empty("This incident is no longer available.")}</div>`;
    const details = world.details[item.id];
    if (!details) return `<div class="page">${breadcrumb([["Incidents","incidents","back-incidents"],[`Incident #${item.number}`]])}<h1>${esc(item.title)}</h1>${empty("The incident history is outside the available activity window.")}</div>`;
    const open = item.status !== "Resolved";
    const allowed = details.can_act && active;
    const status = item.resolution === "merged" ? "Resolved (Merged)" : item.status;
    const tier = `<span class="incident-type">${esc(item.type)}</span>`;
    return `<div class="page detail-page" data-key="incident-${item.id}">
      ${breadcrumb([["Incidents","incidents","back-incidents"],[`Incident #${item.number}`]])}
      <div class="detail-header">
        <div class="detail-title">
          ${tier}
          ${item.reopened && open ? `<div class="reopened">${tag("Reopened","reopened-tag")} ${time(item.reopened)} (<span data-relative="${item.reopened}"></span>)</div>` : ""}
          <div class="detail-title-line"><h1>${esc(item.title)}</h1>${allowed ? btn(`${ico("edit")}Edit`,"edit-incident-title","edit-title",{className:"text-link edit-title",html:true,data:{entity:item.id}}) : ""}</div>
        </div>
        <div class="header-meter priority-meter">
          ${allowed ? priorityMenu([item.id]) : '<span class="overline">PRIORITY</span>'}
          <div class="meter-value">${item.priority==null?tag("--","p-none"):priorityTag(item.priority)}</div>
        </div>
        <div class="header-meter"><span class="overline">STATUS</span><strong class="meter-value status-text ${item.status.toLowerCase()}">${status}</strong></div>
        <div class="header-meter duration-meter"><span class="overline">DURATION</span>
          <strong class="meter-value" data-duration="${item.created}" data-end="${item.resolved??""}"></strong>
          ${!open && allowed ? btn(ico("edit"),"edit-effort","edit-effort",{className:"icon-btn quiet",html:true,aria:"Edit duration",data:{entity:item.id}}) : ""}
        </div>
      </div>
      ${allowed ? detailActions(item,details) : ""}
      <div class="detail-layout">
        <div class="detail-primary">
          ${incidentFields(item,details,allowed)}
          ${details.description ? `<div class="incident-description"><strong>Description</strong><p>${esc(details.description)}</p></div>` : ""}
          ${details.resolution_data ? `<aside class="incident-description"><strong>Root Cause</strong><p>${esc(details.resolution_data.root_cause)}</p>
            ${details.resolution_data.note ? `<strong>Resolution Notes</strong><p>${esc(details.resolution_data.note)}</p>` : ""}</aside>` : ""}
          <section class="card detail-tabs">
            ${tabs([["alerts","Alerts"],["status-updates","Status Updates"],["timeline","Timeline"],
              ["automation","Automation Actions Log"],["past","Past Incidents"],["related","Related Incidents",0]],
              ui.detailTab,"incident-tab","incident-tab")}
            ${incidentTab(item,details)}
          </section>
        </div>
        <aside class="detail-aside">
          ${responderCard(item,details,allowed)}
          ${noteCard(item,details,allowed)}
          ${incidentDependencies(item)}
        </aside>
      </div>
      ${ui.detailTab === "alerts" ? alertBulk(true) : ""}
    </div>`;
  }

  function detailActions(item, details) {
    const id = item.id;
    const data = {ids:id,entity:id};
    if (item.status === "Resolved") {
      return `<div class="actions-row">${btn("Reopen","reopen-incident","reopen",{className:"btn primary",data})}</div>`;
    }
    const escalation = details.levels.flatMap(entry=>entry.users.filter(user=>!item.assignees.includes(user)).map(user=>
      option(`${person(user)} · Level ${entry.level}`,"escalate-choice",user,
        `escalate-${entry.level}-${user}`,{level:entry.level,entity:id}))).join("");
    const more = (item.status === "Acknowledged" ? option("Unacknowledge Incident","unack","", "unacknowledge-incident",data) : "") +
      option("Merge with Another Incident","merge-detail","","merge-detail",data);
    return `<div class="actions-row">
      ${item.status === "Triggered" || item.snoozed && !item.assignees.includes(world.me) ? btn(`${ico("bang")}Acknowledge`,"incident-acknowledge","ack",{className:"btn primary wide-action",html:true,data})
        : snoozeMenu([id])}
      ${btn(`${ico("reassign")}Reassign`,"incident-reassign","reassign",{className:"btn wide-action",html:true,data})}
      ${btn(`${ico("check")}Resolve`,"incident-resolve","resolve",{className:"btn wide-action",html:true,data})}
      ${item.urgency === "high" && escalation ? menu("escalate",menuBtn("Escalate","escalate","incident-escalate"),
        escalation,"escalate-menu") : ""}
      ${menu("incident-more",menuBtn("More…","incident-more","incident-more"),
        more,"more-menu")}
    </div>`;
  }

  function pendingActions(item) {
    const entries = [["escalates_at","Escalates"],["ack_at",item.snoozed?"Snoozed until":"Re-triggers"],["auto_at","Resolves"]];
    const rows = entries.filter(([field]) => item[field] != null).sort((a,b)=>item[a[0]]-item[b[0]]);
    if (!rows.length) return "—";
    return rows.map(([field,label]) => `<span class="pending-line">${label}${field === "ack_at" && item.snoozed ? "" : " at"} 
      ${time(item[field])} (in <strong data-countdown="${item[field]}"></strong>)</span>`).join("");
  }

  function incidentFields(item, details, allowed) {
    const current = item.urgency;
    const urgency = allowed && item.status !== "Resolved" ?
      menu("urgency",menuBtn(cap(current),"urgency","incident-urgency","btn combo urgency-button"),
        ["high","low"].map(value=>option(cap(value),"urgency",value,`urgency-option-${value}`,{entity:item.id},value===current)).join("")) :
      urgencyTag(current);
    const main = `<span class="linked-value">${serviceHref(item.service,"main-service")}
      ${allowed && item.status !== "Resolved" ? btn(ico("edit"),"main-service-edit","change-service",{className:"icon-btn quiet",aria:"Change main service",html:true,data:{entity:item.id}}) : ""}</span>`;
    const linked = item.impacted.map(service=>serviceHref(service,"impacted-service")).join("");
    return `<dl class="card fields-panel">
      <div class="fields-col">
        ${line("Status",`<span class="field-status status-text ${item.status.toLowerCase()}">${esc(item.status)}</span>`)}
        ${line("Opened",`${datetime(item.created)} <span class="soft">(<span data-relative="${item.created}"></span>)</span>`)}
        ${line("Assigned to",item.assignees.map(id=>nav(person(id),"user",`assigned-${id}`,id,"","text-link person-link")).join("") || "—")}
        ${line("Escalation Policy",item.policy && world.policies[item.policy] ?
          nav(policyName(item.policy),"policy","incident-policy",item.policy) : "—")}
        ${line("Responders",`${new Set([...item.assignees,...details.responders.flatMap(request=>request.users)]).size}
          <span class="info-mark" title="Assigned and requested responders">?</span>`)}
        ${line("Pending Actions",pendingActions(item),"pending")}
      </div>
      <div class="fields-col service-col">
        ${line("Urgency",urgency)}
        ${line("Main Service",main)}
        ${line("Impacted Services",linked || "—")}
      </div>
    </dl>`;
  }

  function incidentTab(item, details) {
    if (ui.detailTab === "alerts") return detailAlertTable(item,details);
    if (ui.detailTab === "timeline") return timelinePanel(details.history,"timeline");
    if (ui.detailTab === "past") {
      const ids = Object.values(world.incidents).filter(row=>row.id!==item.id && row.service===item.service && row.status==="Resolved");
      return incidentTable(pageSlice(ids,"past",10),true);
    }
    if (ui.detailTab === "related") return empty("No related incidents.");
    if (ui.detailTab === "automation") return empty("No automation actions have run.");
    return empty("No status updates have been published.");
  }

  function timelinePanel(history,key) {
    const page = pageSlice(history.filter(log=>!ui.timelineFilter || log.category===ui.timelineFilter),key);
    return `<div class="timeline-panel">
      <div class="list-tools timeline-tools">
        <div class="inline">
          ${btn(ui.timelineAll ? "Hide All Details" : "Show All Details","timeline-toggle","timeline-all",{className:"btn wide-action"})}
          ${dropdown("timeline-filter",ui.timelineFilter||"Filter timeline",["",...timelineCategories].map(val=>[val,val||"All activity"]),
            "timeline-filter",{selected:ui.timelineFilter})}
        </div>${pager(page)}
      </div>
      <div class="table-section history-scroll"><table class="data-table history-table">
        <thead><tr><th>Time</th><th>Activity</th></tr></thead><tbody>${page.items.map((log,i)=>{
          const id = `timeline-row-${page.first+i}`;
          const opened = ui.timelineAll || ui.expanded.has(id);
          return `<tr data-key="${id}"><td>${datetime(log.at)}</td><td>${activityText(log)}
            ${log.details ? btn(opened?"Hide Details":"Show Details",id,"expand",{className:"text-link expand-detail",data:{entity:id}}) : ""}
            ${opened && log.details ? `<p class="timeline-details">${esc(log.details)}</p>` : ""}</td></tr>`;
        }).join("")}</tbody></table>${page.total?"":empty("No activity matches this filter.")}</div>
    </div>`;
  }

  function responderCard(item,details,allowed) {
    return `<section class="card aside-card responders-card"><div class="card-title"><h2>Responders</h2></div>
      <div class="responders-scroll">
        ${item.assignees.map(id=>`<div class="responder-row"><span class="avatar small">${initials(person(id))}</span>
          <span class="responder-name">${esc(person(id))}</span><span class="sub-label">Assigned</span></div>`).join("")}
        ${details.responders.map(request=>{
          const target = world.users[request.target]?.name || policyName(request.target);
          const actions = ["Pending","Cancelled"].includes(request.status) && allowed && item.status !== "Resolved";
          const key = `responder-menu-${request.id}`;
          const data = {entity:item.id,request:request.id};
          return `<div class="responder-row" data-key="${request.id}">
            <span class="avatar small">${initials(target)}</span><span class="responder-name">${esc(target)}
              ${request.level == null ? "" : `<span class="sub-label">Level ${request.level}</span>`}</span>
            ${tag(request.status,request.status.toLowerCase())}
            ${actions ? request.status==="Cancelled" ?
              btn("Renotify",`renotify-${request.id}`,"renotify",{className:"text-link",data}) :
              menu(key,menuBtn("•••",key,key,"icon-btn quiet",false,"Responder actions"),
                option("Renotify","renotify","",`renotify-${request.id}`,data)+
                option("Cancel Notification","cancel-request","",`cancel-${request.id}`,data),"right-menu") : ""}
          </div>`;
        }).join("")}
      </div>
      ${allowed && item.status!=="Resolved" ? btn("Add Responders","add-responders","add-responders",{data:{ids:item.id}}) : ""}
    </section>`;
  }

  function noteCard(item, details, allowed) {
    let lastDate = "";
    const notes = [...details.notes].reverse();
    return `<section class="card aside-card notes-card">
      <h2>Notes</h2>
      ${notes.length ? `<div class="notes-scroll" id="notes-scroll">${notes.map(note=>{
        const group = date(note.created);
        const heading = group !== lastDate ? `<h3 class="note-date">${group}</h3>` : "";
        lastDate = group;
        const key = `note-menu-${note.id}`;
        const data = {entity:item.id,note:note.id};
        return `${heading}<div class="note-row" data-key="${note.id}">
          <span class="avatar">${initials(person(note.author))}</span>
          <div class="note-content"><p>${esc(note.text)}</p><span class="link-color">${esc(person(note.author))}</span>
          <time>${time(note.created)}${note.updated>note.created ? " · Edited" : ""}</time></div>
          ${allowed && note.author === world.me ? menu(key,menuBtn("•••",key,key,"icon-btn quiet",false,"Note actions"),
            option("Edit","edit-note","",`edit-${note.id}`,data)+option("Delete","delete-note","",`delete-${note.id}`,data),"right-menu") : ""}
        </div>`;
      }).join("")}</div>` : '<p class="soft notes-empty">No notes yet.</p>'}
      ${allowed ? `<div class="note-form">
        ${textarea("note-text",ui.input[`note-${item.id}`],`note-${item.id}`,2,7000,"input")}
        ${btn(`${ico("plus")}Add Note`,"post-note","post-note",{html:true,data:{entity:item.id},disabled:!ui.input[`note-${item.id}`]?.trim()})}
      </div>` : ""}
    </section>`;
  }

  function incidentDependencies(item) {
    const service = world.services[item.service];
    if (!service) return "";
    const outbound = service.uses.map(id=>world.services[id]).filter(Boolean);
    const inbound = Object.values(world.services).filter(s=>s.uses.includes(service.id));
    const list = (entries,emptyText,side) => {
      const open = entries.filter(s=>s.triggered+s.acknowledged>0);
      return `<div class="dependency-group">
        <div class="dependency-state ${open.length?"warning":"operational"}">${ico(open.length?"warning":"check")}
          ${open.length ? `${open.length} ${open.length===1?"service has an":"services have"} <strong>open incident${open.length===1?"":"s"}</strong>` :
            entries.length ? "Operational" : esc(emptyText)}</div>
        ${entries.map(s=>dependencyLink(s,`dep-${side}`)).join("")}
      </div>`;
    };
    return `<section class="card aside-card incident-deps"><h2>Technical Service Dependencies</h2>
      <div class="overline">This service uses ${outbound.length} ${outbound.length===1?"service":"services"}</div>
      ${list(outbound,"No service dependencies","uses")}
      <div class="overline">This service is used by ${inbound.length} ${inbound.length===1?"service":"services"}</div>
      ${list(inbound,"No dependent services","used-by")}
    </section>`;
  }

  function dependencyLink(service,prefix) {
    const key = `${prefix}-${service.id}`;
    const open = Object.values(world.incidents).filter(row=>row.service===service.id && row.status!=="Resolved");
    const show = ui.menu===key;
    return `<div class="dependency-link">
      ${menuBtn(esc(service.name),key,key,"text-link dependency-button",false)}
      ${show ? `<div class="dependency-popover" data-menu-panel="${key}">
        <p class="overline">On Call Now</p><p>${esc(people(service.on_call))}</p>
        <p class="overline">Open Incidents</p>
        ${open.length ? open.slice(0,5).map(row=>incidentHref(row,"dependency-incident")).join("") : '<p>No open incidents</p>'}
        ${nav("Visit this service's page","service",`visit-${service.id}`,service.id,"","btn visit-service")}
      </div>` : ""}
    </div>`;
  }

  function detailAlertTable(item,details) {
    const rows = details.alerts.map(id=>world.alerts[id]).filter(Boolean).sort((a,b)=>ui.alertOrder*(a.created-b.created));
    const page = pageSlice(rows,"detail-alerts",10);
    return `<div class="alert-section">
      <div class="alert-summary">
        <div><strong>${item.alert_count} ${item.alert_count===1?"Alert":"Alerts"} (${rows.filter(a=>a.status==="Triggered").length} Triggered)</strong>
          ${tag("Grouping off","neutral")} <span class="info-mark" title="Alerts are not grouped automatically">i</span></div>
        ${alertColumnMenu("detail-alert-columns",true)}
      </div>
      ${rows.length > 1 ? `<div class="list-tools"><span></span>${pager(page,[10,25,50])}</div>` : ""}
      ${renderAlerts(page,true)}
    </div>`;
  }

  function alertColumnMenu(key,compact=false) {
    const valid = compact ? ["service"] : Object.keys(alertColumns);
    return menu(key,menuBtn(compact?ico("columns"):"Customize Columns",key,key,compact?"btn icon-btn":"btn combo",!compact,"Customize Columns"),
      valid.map(name=>option(alertColumns[name],"alert-column",name,`${key}-option-${name}`,{},ui.alertColumns.includes(name))).join(""),"right-menu");
  }

  function renderAlerts(page, compact) {
    const ids = page.items.filter(a=>a.status==="Triggered" && world.details[a.incident]?.can_act).map(a=>a.id);
    const selected = ids.filter(id=>ui.selectedAlerts.has(id)).length;
    const columns = compact ? ["pick","expand","status","severity","summary","created",...ui.alertColumns.filter(k=>k==="service")] :
      ["pick","status","severity","summary","created",...ui.alertColumns,"expand"];
    const keys = {status:"Status",severity:"Severity",summary:"Summary",created:"Created",...alertColumns};
    const header = col => {
      if (col === "pick") return ids.length && active ? checkbox("alert-check-all","select-all-alerts",selected>0&&selected===ids.length,
        "Select all alerts",{ids:ids.join(",")},selected>0&&selected<ids.length) : "";
      if (col === "expand") return "";
      const sorted = compact ? col==="created" : ui.alertSort===col;
      return [compact && col!=="created" ? esc(keys[col]) : btn(
        `${esc(keys[col])}${sorted?ico((compact?ui.alertOrder:ui.alertDirection)<0?"down":"up"):""}`,
        `alert-sort-${col}`,"alert-sort",{className:"head-sort",html:true,data:{value:col,compact:String(compact)}})];
    };
    return `<div class="table-section alerts-scroll" id="${compact?"detail-alerts-table":"global-alerts-table"}">
      <table class="data-table alerts-table ${compact?"compact-alerts":""}">
        <colgroup>${columns.map(col=>`<col class="a-${col}">`).join("")}</colgroup>
        <thead><tr>${columns.map(col=>`<th class="a-${col}">${header(col)}</th>`).join("")}</tr></thead>
        <tbody>${page.items.map(alert=>{
          const inCurrent = world.incidents[alert.incident];
          const expanded = ui.expanded.has(alert.id);
          const checked = ui.selectedAlerts.has(alert.id);
          const data = {
            pick:alert.status==="Triggered" && world.details[alert.incident]?.can_act && active ?
              checkbox(`select-${alert.id}`,"select-alert",checked,`Select alert ${alert.summary}`,{entity:alert.id}) : "",
            expand:btn(ico(expanded?"down":"next"),`expand-${alert.id}`,"expand",{className:"icon-btn small-icon",html:true,
              aria:expanded?"Hide alert details":"Show alert details",data:{entity:alert.id},expanded}),
            status:tag(alert.status,alert.status.toLowerCase()), severity:esc(cap(alert.severity)),
            summary:nav(alert.summary,"alert",`alert-title-${alert.id}`,alert.id,"","table-link"),
            created:datetime(alert.created), incident:inCurrent ? incidentHref(inCurrent,`alert-incident-${alert.id}`) : "—",
            service:serviceHref(alert.service,`alert-service-${alert.id}`,"table-link"),
            integration:esc(alert.integration), source:esc(alert.source||"—"), class:esc(alert.class||"—"),
            component:esc(alert.component||"—"), group:esc(alert.group||"—"),
          };
          return `<tr data-key="${alert.id}" class="${checked?"row-selected":""}">${columns.map(col=>`<td class="a-${col}">${data[col]}</td>`).join("")}</tr>
            ${expanded ? `<tr data-key="expanded-${alert.id}"><td colspan="${columns.length}"><div class="alert-expanded">
              <p>${esc(alert.description||"No additional description.")}</p>
              ${nav("View Message","alert",`message-${alert.id}`,alert.id,"","text-link")}
            </div></td></tr>` : ""}`;
        }).join("")}</tbody>
      </table>${page.total?"":empty("No alerts to display.")}</div>`;
  }

  function alertBulk(move) {
    const ids = [...ui.selectedAlerts].filter(id=>world.alerts[id]);
    if (!active || !ids.length) return "";
    const data = {ids:ids.join(",")};
    return `<section class="bulk-bar alert-bulk" id="alert-bulk"><strong>${ids.length} selected</strong>
      ${btn(`${ico("check")}Resolve`,"resolve-selected-alerts","resolve-alerts",{className:"bulk-btn",html:true,data})}
      ${move ? menu("alert-move",menuBtn(`${ico("reassign")}Move`,"alert-move","alert-move","bulk-btn combo"),
        option("Create new incident","move-new","","move-alert-new",data)+
        option("Move to existing incident","move-existing","","move-alert-existing",data),"pop-up") :
        btn("Trigger","trigger-selected-alerts","", {className:"bulk-btn",disabled:true})}
    </section>`;
  }

  function globalAlerts() {
    const query = ui.input["alerts-search"] || "";
    const matches = Object.values(world.alerts).filter(alert =>
      (ui.alertStatus==="all" || alert.status===ui.alertStatus) &&
      (ui.alertSeverity==="all" || alert.severity===ui.alertSeverity) &&
      alert.created>=world.clock.now-ui.alertDays*DAY &&
      [alert.summary,alert.integration,alert.source,alert.class,alert.component,alert.group,
        world.incidents[alert.incident]?.title].some(value=>searchMatch(value,query)));
    const value = row => ui.alertSort==="status"?Number(row.status==="Resolved"):
      ui.alertSort==="severity"?severity.indexOf(row.severity):
      ui.alertSort==="service"?serviceName(row.service):
      ui.alertSort==="incident"?world.incidents[row.incident]?.title:row[ui.alertSort];
    matches.sort((a,b)=>ui.alertDirection*compareText(value(a),value(b)) || b.created-a.created);
    const page = pageSlice(matches,"alerts");
    return `<div class="page global-alerts" data-key="alerts">
      <div class="page-head"><h1>Alerts</h1>${alertColumnMenu("global-alert-columns")}</div>
      <div class="filters-row">
        ${input("alerts-search",query,{placeholder:"Search alerts"})}
        ${dropdown("alert-status",ui.alertStatus==="all"?"All statuses":ui.alertStatus,[["all","All statuses"],"Triggered","Resolved"],"choose",{selected:ui.alertStatus})}
        ${dropdown("alert-severity",ui.alertSeverity==="all"?"All severities":cap(ui.alertSeverity),[["all","All severities"],...severity.map(s=>[s,cap(s)])],"choose",{selected:ui.alertSeverity})}
        ${dropdown("alerts-days",ui.alertDays===30?"Last 30 days":ui.alertDays===7?"Last 7 days":ui.alertDays===1?"Last 24 hours":"Last hour",
          [[1/24,"Last hour"],[1,"Last 24 hours"],[7,"Last 7 days"],[30,"Last 30 days"]],"days",{selected:ui.alertDays})}
      </div>
      <div class="list-tools"><span class="soft">${matches.length} alerts</span>${pager(page)}</div>
      ${renderAlerts(page,false)}
      ${alertBulk(false)}
    </div>`;
  }

  function alertDetail() {
    const alert = world.alerts[ui.id];
    const item = alert ? world.incidents[alert.incident] : null;
    if (!item) return `<div class="page">${empty("This alert is no longer available.")}</div>`;
    const enabled = active && world.details[item.id]?.can_act && item.status !== "Resolved";
    return `<div class="page alert-detail" data-key="alert-${alert.id}">
      ${breadcrumb([[`Incident #${item.number}: ${item.title}`,"incident","alert-back",item.id],["Alert Details"]])}
      <div class="alert-head">
        <div><h1>${esc(alert.summary)} ${tag("ALERT","outline")}</h1>
          <div class="alert-belongs">Belongs to Incident: ${nav(`[#${item.number}] ${item.title}`,"incident","alert-incident-link",item.id)}
            (<span class="status-text ${item.status.toLowerCase()}">${item.status}</span>)</div></div>
        ${enabled ? `<div class="alert-actions">
          ${alert.status==="Triggered" ? btn(`${ico("check")}Resolve`,"resolve-alert","resolve-alerts",{className:"btn primary",html:true,data:{ids:alert.id}}) : ""}
          ${btn(`${ico("reassign")}Move to Another Incident`,"move-alert","move-existing",{className:"btn primary",html:true,data:{ids:alert.id}})}
        </div>` : ""}
      </div>
      <section class="card alert-metadata">
        <dl class="three-col">${line("Status",tag(alert.status,alert.status.toLowerCase()))}${line("Severity",esc(cap(alert.severity)))}
          ${line("Service",serviceHref(alert.service,"alert-detail-service"))}
          ${line("Integration",esc(alert.integration))}${line("Source",esc(alert.source||"—"))}${line("Deduplication key",esc(alert.key))}</dl>
        <h2>View Message</h2><p>${esc(alert.description||"No additional message was sent.")}</p>
      </section>
      <section class="card alert-log"><h2>Alert Log</h2>
        <table class="data-table history-table"><thead><tr><th>Time</th><th>Activity</th></tr></thead>
          <tbody>${alert.log.map((row,i)=>`<tr data-key="${i}"><td>${datetime(row.at)}</td><td>${esc(row.text)}</td></tr>`).join("")}</tbody>
        </table>
      </section>
    </div>`;
  }


  function serviceState(service) {
    if (service.state==="disabled") return ["Disabled","disabled","minus"];
    if (service.state==="maintenance") return ["Maintenance","maintenance","clock"];
    if (service.triggered) return ["Awaiting response","warning","warning"];
    if (service.acknowledged) return ["Response in progress","responding","clock"];
    return ["No open incidents","operational","check"];
  }

  function statusIcon(service) {
    const [status,cls,icon] = serviceState(service);
    return `<span class="service-icon ${cls}" aria-label="${status}" title="${status}">${ico(icon)}</span>`;
  }

  function serviceMore(service, id) {
    const name = `service-more-${id}`;
    const actions = (active && service.state==="enabled" ? option("Create New Incident","new-incident","",`${name}-new`,{entity:service.id}) : "")+
      nav("View Incidents","service",`${name}-activity`,service.id,"activity","option")+
      nav("View Integrations","service",`${name}-integrations`,service.id,"integrations","option");
    return menu(name,menuBtn("More",name,name,"btn combo small-more"),actions,"right-menu");
  }

  function serviceDirectory() {
    const query = ui.input["service-search"] || "";
    const business = [...new Set(Object.values(world.services).map(s=>s.business))].sort();
    const range = {all:"Any time","1":"Within 24 hours","7":"Within 7 days"};
    const sorts = {az:"Service name (A – Z)",za:"Service name (Z – A)",old:"Oldest incident",new:"Most recent incident"};
    const rows = Object.values(world.services).filter(s=>{
      const teamMatch = ui.serviceTeam==="all" || (ui.serviceTeam==="mine" && world.users[world.me].teams.includes(s.team)) ||
        (ui.serviceTeam==="none" && s.team==null) || ui.serviceTeam===s.team;
      return teamMatch && (ui.business==="all" || s.business===ui.business) &&
        (ui.last==="all" || s.last!=null && s.last>=world.clock.now-Number(ui.last)*DAY) &&
        [s.name,s.description].some(value=>searchMatch(value,query));
    });
    rows.sort((a,b)=> {
      if (query.trim()) {
        const ranked = Number(searchMatch(b.name,query))-Number(searchMatch(a.name,query));
        if(ranked) return ranked;
      }
      if (["az","za"].includes(ui.serviceSort)) return (ui.serviceSort==="az"?1:-1)*compareText(a.name,b.name);
      if (a.last==null || b.last==null) return Number(a.last==null)-Number(b.last==null) || compareText(a.name,b.name);
      return (ui.serviceSort==="old"?1:-1)*(a.last-b.last) || compareText(a.name,b.name);
    });
    const page = pageSlice(rows,"directory",10);
    const maintained = Object.values(world.services).filter(s=>s.state==="maintenance");
    return `<div class="page directory-page" data-key="service-directory">
      <div class="page-head"><h1>Service Directory</h1></div>
      <p class="directory-intro">A service in Nightbell represents a component, microservice or piece of infrastructure a team operates, manages, and monitors. Usually it’s something you’d go on call for.</p>
      ${tabs([["services","Services"],["maintenance","Maintenance Windows"]],ui.tab==="maintenance"?"maintenance":"services","directory-tab","directory-tab")}
      ${ui.tab==="maintenance" ? `<p class="directory-intro maintenance-intro">Creating a maintenance window temporarily disables a service and its integrations. Existing incidents remain open and follow their escalation policy.</p>
        ${maintained.length ? maintained.map(s=>`<div class="card maintenance-row">${statusIcon(s)} ${serviceHref(s.id,"maintained")} <span>Maintenance in progress</span></div>`).join("") :
          empty("There are no active maintenance windows.")}` :
        `<div class="filters-row directory-filters">
          <div class="field directory-search">${input("service-search",query,{placeholder:"Search"})}</div>
          <div class="field"><span class="overline">Team</span>${dropdown("service-team",
            ({all:"All Teams",none:"No teams",mine:"My Teams"})[ui.serviceTeam]||teamName(ui.serviceTeam),
            [["all","All Teams"],["mine","My Teams"],["none","No teams"],...Object.values(world.teams).map(t=>[t.id,t.name])],
            "choose",{selected:ui.serviceTeam})}</div>
          <div class="field"><span class="overline">Business Service</span>${dropdown("business",ui.business==="all"?"Any business services":ui.business,
            [["all","Any business services"],...business],"choose",{selected:ui.business})}</div>
          <div class="field"><span class="overline">Last Incident</span>${dropdown("last",range[ui.last],Object.entries(range),"choose",{selected:ui.last})}</div>
          <div class="field"><span class="overline">Sort By</span>${dropdown("service-sort",sorts[ui.serviceSort],Object.entries(sorts),"choose",{selected:ui.serviceSort})}</div>
        </div>
        <div class="list-tools directory-tools"><span></span>${pager(page,[10,25])}</div>
        <div class="directory-rows" id="directory-rows">${page.items.map(directoryRow).join("")}
          ${page.total?"":empty("No services match. Try All Teams and Any time.")}</div>`}
    </div>`;
  }

  function directoryRow(s) {
    return `<article class="directory-row ${serviceState(s)[1]}" data-key="${s.id}">
      <div class="row-service-name">${statusIcon(s)}<div>${serviceHref(s.id,"directory-service","directory-service-name")}
        ${s.channel ? `<div class="channel-name">${ico("channel")}${esc(s.channel)}</div>` : ""}</div></div>
      <div>${line("Team",s.team?nav(teamName(s.team),"team",`directory-team-${s.id}`,s.team):"No team")}</div>
      <div>${line("On Call Now",s.on_call.length>=3?`${s.on_call.length} people on call`:esc(people(s.on_call)))}</div>
      <div>${line("Last Incident",s.latest?nav(datetime(s.last),"incident",`directory-last-${s.id}`,s.latest):datetime(s.last))}</div>
      <div>${line("Open Incidents",`<strong>${s.triggered}</strong> triggered<br><strong>${s.acknowledged}</strong> acknowledged`)}</div>
      ${serviceMore(s,s.id)}
    </article>`;
  }

  function serviceProfile() {
    const s = world.services[ui.id];
    if (!s) return `<div class="page">${breadcrumb([["Service Directory","directory","back-directory"]])}${empty("This service is unavailable.")}</div>`;
    const [status,cls] = serviceState(s);
    const titles = {activity:"Activity",integrations:"Integrations",settings:"Settings",dependencies:"Service Dependencies"};
    return `<div class="page service-page" data-key="service-${s.id}">
      ${breadcrumb([["Service Directory","directory","back-directory"],[s.name],[titles[ui.serviceTab]]])}
      <div class="service-summary ${cls}">
        <div class="page-head"><h1>${esc(s.name)}</h1><div class="inline">
          ${active && s.state==="enabled" ? btn(`${ico("plus")}New Incident`,"service-new-incident","new-incident",{className:"btn primary new-incident",html:true,data:{entity:s.id}}) : ""}
          ${serviceMore(s,"profile")}
        </div></div>
        <dl class="service-header-fields">
          ${line("Status",`${statusIcon(s)} <span>${status}</span>`)}
          ${line("On Call Now",s.on_call.length?s.on_call.map(id=>nav(person(id),"user",`service-oncall-${id}`,id)).join(""):"No one on call")}
          ${line("Escalation Policy",nav(policyName(s.policy),"policy","service-policy-link",s.policy))}
          ${line("Team",s.team?nav(teamName(s.team),"team","service-team-link",s.team):"No team")}
          ${line("Communication Channel",s.channel?`<span class="channel-name">${ico("channel")}${esc(s.channel)}</span>`:"No channel for this service.")}
        </dl>
        ${tabs(Object.entries(titles),ui.serviceTab,"service-tab","service-tab")}
      </div>
      ${ui.serviceTab==="activity"?serviceActivity(s):ui.serviceTab==="dependencies"?serviceDependencies(s):
        ui.serviceTab==="settings"?serviceSettings(s):serviceIntegrations(s)}
    </div>`;
  }

  function serviceActivity(s) {
    const query = ui.input["service-incident-search"] || "";
    const resolvedQuery = ui.input["service-resolved-search"] || "";
    const rows = Object.values(world.incidents).filter(item=>item.service===s.id);
    const open = rows.filter(item=>item.status!=="Resolved" && searchMatch(item.number,query));
    const closed = rows.filter(item=>item.status==="Resolved" && searchMatch(item.number,resolvedQuery));
    const openPage = pageSlice(open,"service-open",10);
    const closedPage = pageSlice(closed,"service-resolved",10);
    return `<div class="service-activity">
      <section class="card service-card">
        <div class="page-head compact-head"><h2>Open Incidents (${s.triggered+s.acknowledged})</h2>
          ${input("service-incident-search",query,{placeholder:"Search by incident ID"})}</div>
        ${open.length?incidentTable(openPage,true):empty("There are currently no open incidents on this service.")}
        ${open.length>10?pager(openPage,[10,25]):""}
        ${active&&s.state==="enabled"&&!open.length ? btn("+ Create an incident","create-service-incident","new-incident",{className:"text-link",data:{entity:s.id}}):""}
      </section>
      <section class="card service-card"><h2>Recent Changes</h2>
        <table class="data-table three-col-table"><thead><tr><th>Summary</th><th>Type</th><th>Created</th></tr></thead></table>
        ${empty("No change events are available.")}
      </section>
      <section class="card service-card">
        <div class="page-head compact-head"><h2>Resolved Incidents</h2>
          ${input("service-resolved-search",resolvedQuery,{placeholder:"Search by incident ID"})}</div>
        ${incidentTable(closedPage,true)}${closed.length>10?pager(closedPage,[10,25]):""}
      </section>
      ${incidentBulk(true)}
    </div>`;
  }

  function serviceIntegrations(s) {
    const expanded = ui.expanded.has("service-integration");
    return `<section class="card service-card integrations-card">
      <h2>Integrations</h2>
      ${btn(`${esc(s.integration)} ${arrow()}`,"service-integration","expand",{className:"btn integration-name",html:true,
        data:{entity:"service-integration"},expanded})}
      ${expanded ? `<dl>${line("Integration Name",esc(s.integration))}${line("Service",esc(s.name))}</dl>` : ""}
    </section>`;
  }

  function serviceSettings(s) {
    const editing = ui.serviceEditing;
    const target = editing || s;
    const timerLabel = value=> value == null ? "10 minutes" : durationLabel(value);
    const config = !editing ? `<dl>
      ${line("Assign to escalation policy",nav(policyName(s.policy),"policy","settings-policy-link",s.policy))}
      ${line("How should responders be notified?",esc(modes[s.mode]))}
      ${line("Re-trigger acknowledged incidents after",s.ack_timeout == null ? "Do not re-trigger acknowledged incidents or re-notify assigned responders" : timerLabel(s.ack_timeout))}
      ${line("Resolve open incidents after",s.auto_resolve == null ? "Do not automatically resolve open incidents" : timerLabel(s.auto_resolve))}
      </dl>` : `<div class="settings-form">
        <div class="field"><span class="field-label">Assign to escalation policy</span>
          ${dropdown("settings-policy",policyName(target.policy),policyChoices(),"settings-choice",{selected:target.policy})}</div>
        <div class="field"><span class="field-label">How should responders be notified?</span>
          ${dropdown("settings-mode",modes[target.mode],Object.entries(modes),"settings-choice",{selected:target.mode})}</div>
        ${target.mode==="dynamic"?dynamicMapping():""}
        ${target.mode==="support"?supportControls(target.support):""}
        <h3>When incidents are not actioned, automatically:</h3>
        <div class="setting-toggle">
          ${checkbox("toggle-ack-timeout","settings-toggle",target.ack_timeout!==null,"Re-trigger acknowledged incidents",{field:"ack_timeout"})}
          <label for="toggle-ack-timeout">Re-trigger acknowledged incidents after</label>
          ${target.ack_timeout==null?`<span class="btn inactive">${timerLabel(null)} ${arrow()}</span>`:
            dropdown("settings-ack-timeout",timerLabel(target.ack_timeout),timers.map(t=>[t,timerLabel(t)]),"settings-choice",{selected:target.ack_timeout})}
          <span>and re-notify assigned responders</span>
        </div>
        <div class="setting-toggle">
          ${checkbox("toggle-auto-resolve","settings-toggle",target.auto_resolve!==null,"Resolve open incidents",{field:"auto_resolve"})}
          <label for="toggle-auto-resolve">Resolve open incidents after</label>
          ${target.auto_resolve==null?`<span class="btn inactive">${timerLabel(null)} ${arrow()}</span>`:
            dropdown("settings-auto-resolve",timerLabel(target.auto_resolve),timers.map(t=>[t,timerLabel(t)]),"settings-choice",{selected:target.auto_resolve})}
        </div>
        ${target.mode==="support"&&!supportValid(target.support)?'<p class="validation">Select at least one day and enter two different times in HH:MM format.</p>':""}
        <div class="form-actions">${btn("Save Changes","save-settings","save-settings",{className:"btn primary",
          disabled:target.mode==="support"&&!supportValid(target.support)})}${btn("Discard Changes","discard-settings","discard-settings")}</div>
      </div>`;
    return `<div class="service-settings"><h2>Settings</h2><div class="settings-layout">
      <section class="card settings-card ${editing?"editing":""}"><header><h2>Assign and Notify</h2>
        ${active&&!editing ? btn(`${ico("edit")}Edit`,"edit-assign-notify","edit-settings",{className:"btn outline-on-color",html:true}):""}</header>
        ${config}</section>
      <aside><details class="card help-card"><summary>Who will get notified?</summary><p>Nightbell first notifies the on-call responders on the service’s escalation policy. Urgency determines how they are notified and whether the incident can escalate.</p></details></aside>
    </div></div>`;
  }

  function dynamicMapping() {
    return `<section class="mapping">
      <h3>Alert Severity to Notification Urgency Mapping</h3>
      <table class="data-table"><thead><tr><th>Alert Severity</th><th></th><th>Incident Notification Urgency</th></tr></thead>
      <tbody>${["Critical","Error","Warning","Info","Not Available"].map(val=>`<tr><td>${val}</td><td aria-hidden="true">→</td>
      <td>${["Warning","Info"].includes(val)?"Low":"High"}</td></tr>`).join("")}</tbody></table>
      <p>Incident urgency is upgraded as higher severity alerts are grouped or deduped.</p>
    </section>`;
  }

  function supportValid(support) {
    return support.days.length && EPOCH_PATTERN.test(support.start) && EPOCH_PATTERN.test(support.end) && support.start!==support.end;
  }

  function supportControls(support) {
    const modesShort = Object.entries(modes).slice(0,3);
    return `<section class="support-controls">
      <h3>Support Hours</h3>
      <div class="segmented">${[[6,"Sun"],[0,"Mon"],[1,"Tue"],[2,"Wed"],[3,"Thu"],[4,"Fri"],[5,"Sat"]].map(([day,name])=>
        btn(name,`settings-day-${day}`,"settings-day",{className:`segment ${support.days.includes(day)?"selected":""}`,data:{value:day}})).join("")}</div>
      <div class="inline time-settings">
        ${labeled("From","support-start",input("support-start",support.start,{bag:"support",field:"start",max:5,placeholder:"HH:MM"}))}
        ${labeled("to","support-end",input("support-end",support.end,{bag:"support",field:"end",max:5,placeholder:"HH:MM"}))}
        ${dropdown("settings-zone",support.zone,Object.keys(timeZones),"settings-choice",{selected:support.zone})}
      </div>
      <div class="field"><span class="field-label">During support hours, use</span>
        ${dropdown("settings-during",modes[support.during],modesShort,"settings-choice",{selected:support.during})}</div>
      <div class="field"><span class="field-label">Outside support hours, use</span>
        ${dropdown("settings-outside",modes[support.outside],modesShort,"settings-choice",{selected:support.outside})}</div>
      <h3>When support hours start</h3>
      <div class="setting-toggle">${checkbox("support-raise","settings-raise",support.raise,"Raise urgency of unacknowledged incidents to high")}
        <label for="support-raise">Raise urgency of unacknowledged incidents to high</label></div>
    </section>`;
  }

  function serviceDependencies(s) {
    const outbound = s.uses.map(id=>world.services[id]).filter(Boolean);
    const inbound = Object.values(world.services).filter(service=>service.uses.includes(s.id));
    const graph = ui.expanded.has("dependency-graph");
    const column = (rows,title,direction)=>`<div class="dependency-column">
      <div class="dependency-heading">${title}</div>
      <p class="overline">Technical Services (${rows.length})</p>
      ${rows.length ? rows.map(service=>{
        const key = `dep-${direction}-${service.id}`;
        const count = direction==="uses" ? service.uses.length :
          Object.values(world.services).filter(other=>other.uses.includes(service.id)).length;
        return `<article class="card service-dependency-card" data-key="${service.id}">
          ${statusIcon(service)}<div>
            ${serviceHref(service.id,`dependency-${direction}`)}
            <p>${direction==="uses"?"Uses":"Used by"} ${count} ${count===1?"service":"services"}</p>
            ${ui.expanded.has(key) ? `<dl>${line("On Call Now",esc(people(service.on_call)))}${line("Escalation Policy",
              nav(policyName(service.policy),"policy",`${key}-policy`,service.policy))}</dl>` : ""}</div>
          ${btn(ico(ui.expanded.has(key)?"up":"down"),`${key}-expand`,"expand",{className:"icon-btn quiet",html:true,aria:`Details for ${service.name}`,data:{entity:key}})}
        </article>`;
      }).join(""):empty(direction==="uses"?"No service dependencies":"No dependent services")}</div>`;
    return `<section class="service-dependencies">
      <div class="dependencies-intro"><div><h2>Service Dependencies</h2><p>Other technical and business services that this service uses, or that are used by this service, and are critical for successful operation.</p></div>
        <details class="help-card"><summary>How do service dependencies work?</summary><p>The status of a dependency helps explain an incident on a service that uses it.</p></details></div>
      <div class="dependency-diagram">
        ${column(outbound,`${esc(s.name)} <strong>uses</strong> ${outbound.length} services`,"uses")}
        <div class="dependency-center"><div class="card"><span class="overline">${esc(s.name)}</span>
          ${btn(graph?"Hide Graph":"View on Graph","view-dependency-graph","expand",{className:"text-link",data:{entity:"dependency-graph"}})}</div>
        ${graph ? `<div class="card graph-summary"><p>${esc(outbound.map(service=>service.name).join(", ")||"No upstream services")}</p>
          <p>↓</p><strong>${esc(s.name)}</strong><p>↓</p><p>${esc(inbound.map(service=>service.name).join(", ")||"No downstream services")}</p></div>` : ""}</div>
        ${column(inbound,`${esc(s.name)} is <strong>used by</strong> ${inbound.length} services`,"used-by")}
      </div>
    </section>`;
  }

  function policyChoices() {
    return Object.values(world.policies).sort((a,b)=>compareText(a.name,b.name)).map(p=>[p.id,p.name]);
  }

  function userChoices() {
    return Object.values(world.users).filter(u=>u.active).sort((a,b)=>compareText(a.name,b.name)).map(u=>[u.id,u.name]);
  }

  function listNavigation(title, key, rows, headers, cells) {
    const query = ui.input[`${key}-search`] || "";
    const matches = rows.filter(row=>searchMatch(row.name,query));
    return `<div class="page list-page" data-key="${key}">
      <div class="page-head"><h1>${title}</h1></div>
      ${input(`${key}-search`,query,{placeholder:`Search ${title.toLowerCase()}`})}
      <div class="card people-table"><table class="data-table">
        <thead><tr>${headers.map(label=>`<th>${label}</th>`).join("")}</tr></thead><tbody>
        ${matches.map(row=>`<tr data-key="${row.id}">${cells(row).map(value=>`<td>${value}</td>`).join("")}</tr>`).join("")}
        </tbody></table>${matches.length?"":empty("No results match your search.")}</div>
    </div>`;
  }

  function policyList() {
    const query = ui.input["policy-team"] || "";
    const rows = Object.values(world.policies).filter(p=>!query||p.team===query);
    return listNavigation("Escalation Policies","policies",rows,["Name","Team","Send On-Call Handoff Notifications"],p=>[
      nav(p.name,"policy",`policy-${p.id}`,p.id,"","table-link"),esc(teamName(p.team)),esc(p.handoff)]);
  }

  function policyView() {
    const policy = world.policies[ui.id];
    if (!policy) return `<div class="page">${empty("This escalation policy is unavailable.")}</div>`;
    return `<div class="page policy-page" data-key="${policy.id}">
      ${breadcrumb([["Escalation Policies","policies","back-policies"],[policy.name]])}
      <div class="page-head"><h1>${esc(policy.name)}</h1></div>
      <p class="handoff">Send On-Call Handoff Notifications: <strong>${esc(policy.handoff)}</strong> <span class="info-mark">i</span></p>
      <div class="policy-stack">${policy.levels.map((rule,index)=>`<section class="card policy-level">
        <h2>Level ${index+1}</h2><p>Notify the following ${rule.targets.length===1?"user":"users"} immediately and escalate after <strong>${rule.delay/60}</strong> ${rule.delay===60?"minute":"minutes"}.</p>
        <p class="round-robin"><span class="false-check"></span> Assign via Round Robin <span class="info-mark">i</span></p>
        <div class="rule-targets">${rule.targets.map((target,i)=>{
          const sched = world.schedules[target.id];
          const user = target.kind==="user"?target.id:sched?.on_call;
          return `<div class="card rule-target">
            <div>${ico("person")}${user?nav(person(user),"user",`level-${index}-user-${i}`,user):"No one on call"}</div>
            <div>${ico("calendar")}${sched?nav(sched.name,"schedule",`level-${index}-schedule-${i}`,sched.id):"Always on call"}</div>
          </div>`;
        }).join("")}</div>
      </section>`).join("")}<section class="card policy-level repeat-level">${ico("repeat")} If no one acknowledges, repeat this policy <strong>${policy.repeats}</strong> ${policy.repeats===1?"time":"times"}.</section></div>
    </div>`;
  }

  function roster(sched, periods, label="", dates=true) {
    const days = Array.from({length:14},(_,i)=>sched.start+i*DAY);
    const labelDate = world.clock.now >= sched.start && world.clock.now < sched.end;
    const names = periods.filter(p=>p.user);
    const colorIndex = id => Math.max(Object.keys(world.users).indexOf(id),0)%6;
    return `<div class="roster ${label?"with-roster-label":""}">
      ${label ? `<div class="roster-label">${esc(label)}</div>` : ""}
      <div class="roster-body">
        ${dates ? `<div class="roster-days">${days.map(day=>`<div class="${day+DAY<=world.clock.now?"past-day":""}">
          ${day<=world.clock.now && world.clock.now<day+DAY ? '<span>Today</span>' : ""}${rosterFmt.format(day*1000)}</div>`).join("")}</div>` : ""}
        <div class="roster-bars">${names.map(period=>{
          const start = Math.max(sched.start,period.start), end = Math.min(sched.end,period.end);
          const offset = 100*(start-sched.start)/(sched.end-sched.start);
          const width = 100*(end-start)/(sched.end-sched.start);
          if (width <= 0) return "";
          const name = esc(person(period.user));
          return `<div class="shift-bar shift-${colorIndex(period.user)}" style="left:${offset}%;width:${width}%"
            title="${name} · ${datetime(start)} to ${datetime(end)}"><span class="shift-name">${name}</span></div>`;
        }).join("")}</div>
        ${labelDate ? `<span data-roster-marker class="now-marker" data-start="${sched.start}" data-end="${sched.end}"></span>` : ""}
      </div>
    </div>`;
  }

  function scheduleList() {
    const query = ui.input["schedules-search"] || "";
    const schedules = Object.values(world.schedules).filter(s=>searchMatch(s.name,query));
    return `<div class="page schedule-page" data-key="schedules">
      <div class="page-head"><h1>Schedules</h1></div>
      ${input("schedules-search",query,{placeholder:"Search schedules"})}
      <div class="scheduled-list">${schedules.map(s=>`<section class="card schedule-row" data-key="${s.id}">
        <div class="schedule-row-head">
          ${nav(s.name,"schedule",`schedule-${s.id}`,s.id,"","schedule-title")}
          <div class="inline"><span class="avatar small">${initials(person(s.on_call))}</span>${esc(person(s.on_call))} ${tag("Now","outline")}</div>
          <div class="schedule-chips">${nav(policyName(s.policy),"policy",`schedule-policy-${s.id}`,s.policy,"","menu-chip")}
            ${nav(teamName(s.team),"team",`schedule-team-${s.id}`,s.team,"","menu-chip")}</div>
        </div>${roster(s,s.final)}
      </section>`).join("")}${schedules.length?"":empty("No schedules match your search.")}</div>
    </div>`;
  }

  function scheduleDetail() {
    const s = world.schedules[ui.id];
    if (!s) return `<div class="page">${empty("This schedule is unavailable.")}</div>`;
    return `<div class="page schedule-page" data-key="${s.id}">
      ${breadcrumb([["Schedules","schedules","back-schedules"],[s.name]])}
      <div class="page-head"><h1>${esc(s.name)}</h1></div>
      <dl class="schedule-details">${line("On Call Now",esc(person(s.on_call)))}
        ${line("Escalation Policy",nav(policyName(s.policy),"policy","schedule-policy",s.policy))}
        ${line("Team",nav(teamName(s.team),"team","schedule-team",s.team))}</dl>
      <section class="card roster-card"><h2>Configuration Layers</h2>
        ${s.layers.map((layer,i)=>roster(s,layer,`Layer ${i+1}`,i===0)).join("")}
        <h2>Final Schedule</h2>${roster(s,s.final,"Final Schedule")}
      </section>
    </div>`;
  }

  function teamList() {
    return listNavigation("Teams","teams",Object.values(world.teams),["Team","Tags","Visibility"],team=>[
      nav(team.name,"team",`team-${team.id}`,team.id,"","table-link"),esc(team.tags.join(", ")),team.private?"Private":"Public"]);
  }

  function teamView() {
    const team = world.teams[ui.id];
    if (!team) return `<div class="page">${empty("This team is unavailable.")}</div>`;
    const members = team.members.map(id=>world.users[id]);
    const entries = {
      users:members.map(u=>[u.name,"user",u.id,u.role]),
      schedules:Object.values(world.schedules).filter(s=>s.team===team.id).map(s=>[s.name,"schedule",s.id,person(s.on_call)]),
      policies:Object.values(world.policies).filter(p=>p.team===team.id).map(p=>[p.name,"policy",p.id,p.handoff]),
      services:Object.values(world.services).filter(s=>s.team===team.id).map(s=>[s.name,"service",s.id,serviceState(s)[0]]),
      subscriptions:[],
    }[ui.teamTab] || [];
    return `<div class="page team-page" data-key="${team.id}">
      ${breadcrumb([["Teams","teams","back-teams"],[team.name]])}
      <header class="team-head"><h1>${esc(team.name)}</h1>
        <div><p class="overline">Tags</p><div class="inline">${team.tags.map(value=>tag(value,"neutral")).join("") || "There are no tags on this team"}</div></div>
      </header>
      ${tabs([["users","Users"],["schedules","Schedules"],["policies","Escalation Policies"],["services","Services"],
        ["subscriptions","Subscriptions"]],ui.teamTab,"team-tab","team-tab")}
      ${ui.teamTab==="users" ? `<section class="team-visibility">
        <h2>External Visibility</h2><p class="soft">Who can see the team and its objects outside of team members</p>
        <p><span class="radio-visual ${team.private?"":"on"}"></span> Public: Visible to all users</p>
        <p><span class="radio-visual ${team.private?"on":""}"></span> Private: Visible to only team members, Account Owners, and Global Admins</p>
      </section>` : ""}
      <div class="card people-table"><table class="data-table">
        <thead><tr><th>Name</th><th>${ui.teamTab==="users"?"Role":"Details"}</th></tr></thead><tbody>
        ${entries.map(([name,page,id,info])=>`<tr data-key="${id}"><td>${nav(name,page,`team-member-${id}`,id,"","table-link")}</td>
          <td>${esc(info)}</td></tr>`).join("")}</tbody>
      </table>${entries.length?"":empty("No subscriptions for this team.")}</div>
    </div>`;
  }

  function userView() {
    const user = world.users[ui.id];
    if (!user) return `<div class="page">${empty("This user is unavailable.")}</div>`;
    return `<div class="page user-page" data-key="${user.id}">
      ${breadcrumb([["People","teams","back-people"],[user.name]])}
      <div class="page-head"><h1>${esc(user.name)}</h1></div>
      <section class="card profile-card">
        <dl>${line("Email",esc(user.email))}${line("Role",esc(user.role))}
          ${line("Teams",user.teams.map(id=>nav(teamName(id),"team",`user-team-${id}`,id)).join("")||"—")}</dl>
      </section>
      ${user.id===world.me ? `<section class="card profile-card">
        <h2>Notification Rules</h2>
        ${["high","low"].map(urgency=>`<h3>${cap(urgency)} urgency incident notifications</h3><dl>
          ${world.notification_rules[urgency].map(rule=>line(rule.channel,rule.delay?`After ${rule.delay/60} min`:"Immediately")).join("")}</dl>`).join("")}
      </section>` : ""}
    </div>`;
  }


  function openModal(name, data={}) {
    if (!active) return;
    ui.menu = "";
    ui.modal = {name,error:"",...data};
    const title = $("workspace").querySelector("h1");
    if (title) ui.validFocus = document.activeElement?.id || "";
    render();
    $(`modal-${name}`)?.focus({preventScroll:true});
  }

  function closeModal() {
    ui.modal = null;
    ui.menu = "";
    nextFocus = ui.validFocus;
    ui.validFocus = null;
    render();
  }

  function modalInput(id, field, placeholder="", max=240, extra="") {
    return input(id,ui.modal[field],{bag:"modal",field,placeholder,max,extra});
  }

  function modalFrame(title, body, label, submitId, valid=true) {
    const m = ui.modal;
    const action = m.name==="filter"?"apply-filters":"modal-submit";
    return `<div class="modal-layer" data-key="modal-layer">
      <section class="modal modal-${m.name}" role="dialog" aria-modal="true" aria-labelledby="modal-title" tabindex="-1" id="modal-${m.name}">
        <header class="modal-head"><h2 id="modal-title">${esc(title)}</h2>
          ${btn(ico("close"),"dialog-close","close-dialog",{className:"icon-btn quiet",aria:"Close dialog",html:true})}</header>
        <div class="modal-body" id="modal-body">${body}
          ${m.error?`<div class="inline-error" role="alert">${esc(m.error)}</div>`:""}
        </div>
        <footer class="modal-footer">
          ${btn(label,submitId,action,{className:"btn primary form-primary",disabled:!valid})}
          ${btn("Cancel","dialog-cancel","close-dialog",{className:"btn form-cancel"})}
        </footer>
      </section>
    </div>`;
  }

  function modalView() {
    const m = ui.modal;
    if (m.name==="reassign") return reassignModal();
    if (m.name==="reopen") return reopenModal();
    if (m.name==="create") return createModal();
    if (m.name==="filter") return filterModal();
    if (["merge","merge-detail","move-existing","move-new"].includes(m.name)) return mergeModal();
    if (m.name==="snooze") return snoozeModal();
    if (m.name==="responders") return respondersModal();
    if (m.name==="resolve") return modalFrame(m.ids.length===1?"Resolve Incident":"Resolve Incidents",`
      <div class="field">${labeled("Root Cause","resolution-root",textarea("resolution-root",m.root_cause,"root_cause",3,1200),true)}</div>
      <div class="field">${labeled("Resolution Notes","resolution-note",textarea("resolution-note",m.note,"note",3,2000))}</div>
    `,"Resolve","resolve-confirm",Boolean(m.root_cause?.trim()));
    if (m.name==="title") return modalFrame("Edit Incident Title",
      `<div class="field">${labeled("Title","incident-title-input",modalInput("incident-title-input","title"),true)}</div>`,
      "Save","title-save",Boolean(m.title?.trim()));
    if (m.name==="change-service") return modalFrame("Change Service",
      `<p>Choose the main technical service for this incident.</p>${servicePicker("change-service-choice",m.service,"service")}`,
      "Change Service","change-service-submit",Boolean(m.service && m.service!==world.incidents[m.entity]?.service));
    if (m.name==="edit-effort") {
      const item = world.incidents[m.entity];
      const valid = /^(?=.*\d)(?:\d{1,3}d\s*)?(?:\d{1,3}h\s*)?(?:\d{1,3}m)?$/.test(m.effort.trim());
      return modalFrame("Update Incident Times",`<p>As seen by Nightbell, the incident was open for
        <strong>${formatDuration(item.resolved-item.created)}</strong>.</p>
        <div class="field effort-field">${labeled("Actual effort","effort-input",modalInput("effort-input","effort","1d 4h 12m",32))}
          ${valid ? `<span class="effort-validated" aria-label="Valid effort">${ico("check")}</span>` : ""}</div>
        <p class="${valid?"valid-note":"soft"}">Values like 1d 4h 12m are supported</p>
        <p><strong>Why do incident times matter?</strong> Actual effort records time spent on the response.
          It can differ from the time the incident was open.</p>`,
        "Update Incident","effort-save",valid);
    }
    if (m.name==="edit-note" || m.name==="bulk-note") {
      const status = m.name==="bulk-note" ? `<div class="field"><span class="field-label">Status</span>
        ${dropdown("bulk-note-status",m.status?cap(m.status):"Leave status unchanged",
          [["none","Leave status unchanged"],["acknowledged","Acknowledged"],["resolved","Resolved"]],"modal-value",{selected:m.status,extra:{key:"status"}})}</div>` : "";
      return modalFrame(m.name==="edit-note"?"Edit Note":"Add Note",
        `<div class="field">${labeled("Note","modal-note-text",textarea("modal-note-text",m.text,"text",4,7000),true)}</div>${status}`,
        m.name==="edit-note"?"Save":"Add Note","note-modal-save",Boolean(m.text?.trim()));
    }
    if (m.name==="renotify") return modalFrame("Renotify Responder",
      `<div class="field">${labeled("Message","renotify-message",textarea("renotify-message",m.message,"message",4,1200))}</div>`,
      "Renotify","renotify-confirm");
    return "";
  }

  function routeTabs(m, includeLevel=false) {
    return tabs([["policy","Escalation Policy"],["user","User"],...(includeLevel?[["level","Escalation Level"]]:[])],
      m.kind,"route-kind","route-tab");
  }

  function routeOptions(m, key, includeLevel=false) {
    let options = m.kind==="user" ? userChoices() : policyChoices();
    if (m.kind==="level" && includeLevel) {
      const first = world.details[m.ids[0]];
      options = (first?.levels || []).filter(entry=>entry.users.length && m.ids.every(id=>
        world.details[id]?.levels.some(level=>level.level===entry.level && level.users.length))).map(entry=>
        [entry.level,`Level ${entry.level} · ${people(entry.users)}`]);
    }
    if (m.kind==="level" && m.ids.some(id=>world.incidents[id]?.urgency==="low")) {
      return '<div class="inline-error">Low-urgency incidents can be reassigned to a policy or user.</div>';
    }
    const query = m.search || "";
    const matching = options.filter(([,label])=>searchMatch(label,query));
    return `<div class="choice-search">
      ${modalInput(`${key}-search`,"search",m.kind==="user"?"Search users":m.kind==="level"?"Search escalation levels":"Search escalation policies")}
    </div><div class="choice-scroll" id="${key}-options">
      ${matching.map(([id,label])=>option(label,"route-target",id,`${key}-choice-${id}`,{},id===m.target)).join("")}
      ${matching.length?"":empty("No matching assignees.")}
    </div>`;
  }

  function reassignModal() {
    const m = ui.modal;
    const label = m.ids.length===1 ? "Reassign Incident" : "Reassign Incidents";
    return modalFrame(label,`<p>Select an escalation policy, user, or escalation level.</p>
      ${routeTabs(m,true)}${routeOptions(m,"reassign",true)}`,"Reassign","reassign-submit",m.target!=null);
  }

  function reopenModal() {
    const m = ui.modal;
    const selectionLabel = m.target ? (m.kind==="policy"?policyName(m.target):person(m.target)) : "Select an assignee";
    return modalFrame("Reopen Incident",`<p>Responders will be notified immediately. New incident workflow triggers will not re-trigger.</p>
      <div class="field"><label class="field-label" for="reopen-assignee">Assignee <span class="required">*</span></label>
        <p class="soft small-copy">Defaults to last active escalation policy.</p>
        ${menuBtn(esc(selectionLabel),"reopen-assignee","reopen-assignee","btn combo full-field")}
        ${ui.menu==="reopen-assignee" ? `<div class="route-combo">${routeTabs(m)}${routeOptions(m,"reopen")}</div>` : ""}</div>`,
      "Reopen","reopen-submit",Boolean(m.target));
  }

  function servicePicker(key, selected, field) {
    const services = Object.values(world.services).filter(s=>s.state==="enabled").sort((a,b)=>compareText(a.name,b.name));
    if (ui.menu!==key) return menuBtn(selected?esc(serviceName(selected)):"Select a service",key,key,"btn combo full-field");
    const choices = services.filter(s=>searchMatch(s.name,ui.modal.serviceSearch||""));
    return `<div class="service-picker">${menuBtn(selected?esc(serviceName(selected)):"Select a service",key,key,"btn combo full-field")}
      <div class="route-combo" data-menu-panel="${key}">
        ${modalInput(`${key}-search`,"serviceSearch","Search services")}
        <div class="choice-scroll">${choices.map(s=>option(s.name,"modal-value",s.id,`${key}-option-${s.id}`,{key:field},s.id===selected)).join("")}
          ${choices.length?"":empty("No services match.")}</div>
      </div></div>`;
  }

  function createModal() {
    const m = ui.modal;
    const selectionLabel = m.target ? (m.kind==="policy"?policyName(m.target):person(m.target)) : "Select an assignee";
    return modalFrame("Create New Incident",`<div class="form-grid">
      <div class="field">${labeled("Title","new-title",modalInput("new-title","title","Enter incident title"),true)}</div>
      <div class="field"><span class="field-label">Incident Type <span class="required">*</span></span>
        ${dropdown("new-type",m.type,types,"modal-value",{selected:m.type,extra:{key:"type"}})}</div>
      <div class="field"><span class="field-label">Impacted Service <span class="required">*</span></span>${servicePicker("new-service",m.service,"service")}</div>
      <div class="field">${labeled("Description","new-description",textarea("new-description",m.description,"description",2,2400))}</div>
      <div class="field"><span class="field-label">Urgency</span>
        ${dropdown("new-urgency",m.urgency?cap(m.urgency):"Use service default",[[null,"Use service default"],["high","High"],["low","Low"]],
          "modal-value",{selected:m.urgency,extra:{key:"urgency"}})}</div>
      <div class="field"><span class="field-label">Priority</span>
        ${dropdown("new-priority",m.priority==null?"None":labelPriority(m.priority),priorities.map(p=>[p,p==null?"None":labelPriority(p)]),
          "modal-value",{selected:m.priority,extra:{key:"priority"}})}</div>
      <div class="field wide-field"><span class="field-label">Assignee <span class="required">*</span></span>
        ${menuBtn(esc(selectionLabel),"new-assignee","new-assignee","btn combo full-field")}
        ${ui.menu==="new-assignee" ? `<div class="route-combo" data-menu-panel="new-assignee">${routeTabs(m)}${routeOptions(m,"new")}</div>` : ""}
      </div>
    </div>`,"Create Incident","create-submit",Boolean(m.title?.trim()&&m.service&&m.target));
  }

  function filterModal() {
    const m = ui.modal;
    const defs = {service:"Main Service",user:"User",team:"Team",urgency:"Urgency"};
    const options = {
      service:Object.values(world.services).map(s=>[s.id,s.name]),
      user:userChoices(),
      team:Object.values(world.teams).map(t=>[t.id,t.name]),
      urgency:[["high","High"],["low","Low"]],
    };
    return modalFrame("Edit filters",`
      ${Object.entries(m.filters).map(([kind,value])=>`<div class="filter-editor-row">
        <div class="field"><label class="field-label">${defs[kind]}</label>
          ${dropdown(`filter-${kind}`,value?filterLabel(kind,value):`Select ${defs[kind]}`,options[kind],"filter-value",
            {className:"filter-picker",selected:value,extra:{kind}})}</div>
        ${btn(ico("close"),`filter-remove-${kind}`,"filter-remove",{className:"icon-btn quiet",html:true,aria:`Remove ${defs[kind]} filter`,data:{kind}})}
      </div>`).join("")}
      ${menu("add-filter",menuBtn(`${ico("plus")}Add`,"add-filter","add-filter","btn combo"),
        Object.entries(defs).filter(([kind])=>!(kind in m.filters)).map(([kind,label])=>option(label,"filter-add",kind,`add-filter-${kind}`)).join(""))}
    `,"Apply Filters","apply-filters",Object.values(m.filters).every(Boolean));
  }

  function destinationPreview(item) {
    return `<div class="destination-preview"><dl>
      ${line("Name",esc(item.title),"preview-name")}${line("Status",statusTag(item))}
      ${line("Service",esc(serviceName(item.service)))}${line("Assigned To",esc(people(item.assignees)))}
      ${line("Created",time(item.created))}
    </dl></div>`;
  }

  function mergeModal() {
    const m = ui.modal;
    const item = world.incidents[m.target];
    if (m.name==="move-new") {
      const alert = world.alerts[m.ids[0]];
      return modalFrame("Create New Incident",`<p>${m.ids.length} selected ${m.ids.length===1?"alert will":"alerts will"} move to the new incident.</p>
        ${m.edit ? `<div class="field">${labeled("Title","move-new-title",modalInput("move-new-title","title"),true)}</div>` :
          `<div class="move-preview"><span class="overline">Incident Title</span><p>${esc(alert?.summary)}</p></div>
          ${btn("Edit Incident","move-new-edit","move-new-edit")}`}`,
        "Create Incident","merge-submit",!m.edit||Boolean(m.title?.trim()));
    }
    const fromNumber = m.name!=="merge" || m.method==="number";
    const isMove = m.name==="move-existing";
    const heading = isMove?"Move to Another Incident":m.name==="merge-detail"?"Merge Into Another Incident":"Merge incidents";
    const potential = Object.values(world.incidents).filter(row=>row.status!=="Resolved" &&
      (isMove ? !m.ids.some(a=>world.alerts[a]?.incident===row.id) : !m.ids.includes(row.id)));
    const list = potential.filter(row=>searchMatch(`#${row.number} ${row.title}`,m.search||""));
    const alerts = isMove ? m.ids.length : m.ids.filter(id=>id!==m.target).reduce((total,id)=>total+(world.incidents[id]?.alert_count||0),0);
    const confirm = isMove ? `Move Alert${m.ids.length>1?"s":""}` :
      `Merge ${m.name==="merge-detail"?"Incident":"incidents"}${alerts?` and ${alerts} Alert${alerts===1?"":"s"}`:""}`;
    return modalFrame(heading,`
      <p>${isMove?"The selected alerts will be moved to another incident.":m.name==="merge-detail"?
        "This incident's alerts will be merged with another incident.":"The alerts of the selected incidents will be merged into a single incident."}</p>
      ${m.name==="merge"?`<div class="radio-stack">
        ${radioControl("merge-method-open","Select an open incident","merge-method","open",!fromNumber)}
        ${radioControl("merge-method-number","Find by incident number","merge-method","number",fromNumber)}</div>`:""}
      ${fromNumber ? `<div class="field">
        <label class="field-label" for="destination-number">Enter the number or ID of the incident you want to ${isMove?"move into":"merge into"}:</label>
        <div class="inline">${modalInput("destination-number","number","Incident number")}
          ${btn("Find Incident","find-incident","find-incident",{disabled:!m.number?.trim()})}</div></div>` :
        `<div class="field"><span class="field-label">Select the incident to merge into:</span>
          ${menuBtn(item?esc(`[#${item.number}] ${item.title}`):"Select an open incident","merge-target","merge-target","btn combo full-field")}
          ${ui.menu==="merge-target"?`<div class="route-combo" data-menu-panel="merge-target">${modalInput("merge-search","search","Search open incidents")}
            <div class="choice-scroll">${list.map(row=>option(`[#${row.number}] ${row.title}`,"merge-target",row.id,`merge-choice-${row.id}`)).join("")}
            ${list.length?"":empty("No open incidents match.")}</div></div>`:""}
        </div><p class="soft">The remaining selected incidents will be resolved after the merge is complete.</p>
        ${item?`<div class="field">${labeled("Incident Title","merge-incident-title",modalInput("merge-incident-title","title"),true)}</div>`:""}`}
      ${item?destinationPreview(item):""}
    `,confirm,"merge-submit",Boolean(item && item.status!=="Resolved" && (fromNumber || m.title?.trim())));
  }

  function radioControl(id,label,action,value,current) {
    return btn(`<span class="radio-visual ${current?"on":""}"></span>${esc(label)}`,id,action,
      {className:"radio-choice",html:true,data:{value}});
  }

  function supportBoundary(support,end) {
    const at = world.clock.now;
    const offset = timeZones[support.zone]*60;
    const midnight = Math.floor((at+offset)/DAY)*DAY;
    const sec = hm => Number(hm.slice(0,2))*3600+Number(hm.slice(3))*60;
    for (let i=-1;i<=7;i++) {
      const day = midnight+i*DAY;
      if (!support.days.includes((new Date(day*1000).getUTCDay()+6)%7)) continue;
      const boundary = day-offset+(end?sec(support.end)+(sec(support.end)<=sec(support.start)?DAY:0):sec(support.start));
      if (boundary>at) return boundary;
    }
    return null;
  }

  function snoozeModal() {
    const m = ui.modal;
    const one = m.ids.length===1;
    const first = world.incidents[m.ids[0]];
    const title = one ? `Snooze Incident #${first.number}` : `Snooze ${m.ids.length} Incidents`;
    const supports = m.ids.map(id=>world.services[world.incidents[id]?.service]).filter(s=>s?.mode==="support");
    const hasSupport = supports.length===m.ids.length;
    const times = hasSupport&&one ? [supportBoundary(supports[0].support,false),supportBoundary(supports[0].support,true)] : [];
    const valid = m.mode==="hours" ? Number(m.hours)>=1&&Number(m.hours)<=168 :
      m.mode==="tomorrow" ? EPOCH_PATTERN.test(m.until) : hasSupport;
    const value = m.mode==="hours" ? `for ${m.hours} hours` : m.mode==="tomorrow" ? `until ${m.until} tomorrow` :
      m.mode==="support_start" ? "until start of support hours" : "until end of support hours";
    return modalFrame(title,`<div class="snooze-choices">
      <div>${radioControl("snooze-hours-choice","Snooze for","snooze-mode","hours",m.mode==="hours")}
        ${modalInput("snooze-hours","hours","12",5,'inputmode="numeric"')} <span>hours.</span></div>
      <div>${radioControl("snooze-tomorrow-choice","Snooze until","snooze-mode","tomorrow",m.mode==="tomorrow")}
        ${modalInput("snooze-tomorrow","until","09:00",5)} <span>tomorrow.</span></div>
      ${hasSupport ? radioControl("snooze-support-start",`Snooze until start of support hours${times[0]?` (${shortDate(times[0])} at ${time(times[0])})`:""}.`,
        "snooze-mode","support_start",m.mode==="support_start")+
        radioControl("snooze-support-end",`Snooze until end of support hours${times[1]?` (${shortDate(times[1])} at ${time(times[1])})`:""}.`,
          "snooze-mode","support_end",m.mode==="support_end") : ""}
    </div>${!valid?'<p class="validation">Enter 1–168 hours or a valid time in HH:MM format.</p>':""}`,
    `${title} ${valid?value:""}`,"snooze-submit",valid);
  }

  function respondersModal() {
    const m = ui.modal;
    const options = [...policyChoices(),...userChoices()].filter(([,name])=>searchMatch(name,m.search||""));
    return modalFrame("Add Responders",`<div class="field">
      ${labeled("Search for an Escalation Policy or User","responders-search",modalInput("responders-search","search","Search"),true)}
      <div class="choice-scroll" id="responders-choices">${options.map(([id,name])=>option(name,"responder-target",id,
        `responders-choice-${id}`,{},m.targets.includes(id))).join("")}
        ${options.length?"":empty("No matching responders.")}</div></div>
      <div class="field">${labeled("Message (optional)","responders-message",textarea("responders-message",m.message,"message",3,1200))}</div>
    `,"Save","responders-submit",m.targets.length>0);
  }


  const resetList = key => { ui.paging[key] = 0; };
  const closeMenu = () => { ui.menu = ""; };
  const idsFrom = data => (data.ids || "").split(",").filter(Boolean);
  const fromNumber = value => {
    const clean = value?.trim().replace(/^#/,"");
    if (!clean) return null;
    return world.incidents[clean] || Object.values(world.incidents).find(item=>String(item.number)===clean);
  };

  function processAction(action, el) {
    const d = el.dataset;
    const ids = idsFrom(d);
    if (action === "navigate") return navigate(d.view,d.entity,d.tab);
    if (action === "menu") {
      ui.menu = ui.menu===d.menu?"":d.menu;
      render();
      return;
    }
    if (action === "close-dialog") return closeModal();
    if (action === "expand") {
      ui.expanded.has(d.entity)?ui.expanded.delete(d.entity):ui.expanded.add(d.entity);
    } else if (action === "incidents-tab") {
      ui.tab = d.value;
      ui.days = 30;
      ui.selected.clear();
    } else if (action === "incident-tab") {
      ui.detailTab = d.value;
      ui.selectedAlerts.clear();
      ui.expanded.clear();
    } else if (action === "directory-tab") {
      ui.tab = d.value;
    } else if (action === "service-tab") {
      ui.serviceTab = d.value;
      ui.selected.clear();
      ui.serviceEditing = null;
    } else if (action === "team-tab") {
      ui.teamTab = d.value;
    } else if (action === "scope") {
      ui.scope = d.value;
      ui.selected.clear();
      resetList("incidents");
      resetList("recent");
    } else if (action === "days") {
      if (d.field==="alerts-days") ui.alertDays = Number(d.value);
      else ui.days = Number(d.value);
      ui.selected.clear();
      resetList("incidents");
      resetList("recent");
      resetList("alerts");
    } else if (action === "status") {
      ui.status = ui.status.includes(d.value)?ui.status.filter(status=>status!==d.value):[...ui.status,d.value];
      ui.selected.clear();
      resetList("incidents");
      if (ui.menu==="statuses") return render();
    } else if (action === "remove-filter") {
      delete ui.filters[d.field];
      ui.selected.clear();
      resetList("incidents");
    } else if (action === "sort") {
      ui.direction = ui.sort===d.value ? -ui.direction : (d.value==="priority"?1:-1);
      ui.sort = d.value;
      ui.listOrder = [];
      resetList("incidents");
    } else if (action === "page") {
      ui.paging[d.key] = Number(d.index);
      resetTableScroll(d.key);
    } else if (action === "page-size") {
      ui.sizes[d.key] = Number(d.value);
      resetList(d.key);
      resetTableScroll(d.key);
    } else if (action === "choose") {
      const settings = {"service-team":"serviceTeam",business:"business",last:"last","service-sort":"serviceSort",
        "alert-status":"alertStatus","alert-severity":"alertSeverity"};
      ui[settings[d.field]] = d.value;
      resetList(d.field.startsWith("alert")?"alerts":"directory");
    } else if (action === "timeline-filter") {
      ui.timelineFilter = d.value;
      resetList("timeline");
    } else if (action === "timeline-all") {
      ui.timelineAll = !ui.timelineAll;
    } else if (action === "alert-column") {
      ui.alertColumns = ui.alertColumns.includes(d.value) ? ui.alertColumns.filter(value=>value!==d.value) :
        Object.keys(alertColumns).filter(value=>value===d.value || ui.alertColumns.includes(value));
      return render();
    } else if (action === "alert-sort") {
      if (d.compact==="true") {
        ui.alertOrder *= -1;
      } else {
        ui.alertDirection = ui.alertSort===d.value ? -ui.alertDirection : d.value==="created"?-1:1;
        ui.alertSort = d.value;
      }
    } else {
      return processEditAction(action,d,ids);
    }
    closeMenu();
    render();
  }

  function processEditAction(action,d,ids) {
    const item = world.incidents[d.entity];
    if (action === "edit-filters") return openModal("filter",{filters:{...ui.filters}});
    if (action === "apply-filters") {
      ui.filters = {...ui.modal.filters};
      ui.selected.clear();
      resetList("incidents");
      return closeModal();
    }
    if (!active) return;
    switch (action) {
      case "ack": return send("acknowledge",{incidents:ids},()=>ui.selected.clear());
      case "unack": return send("unacknowledge",{incident:d.entity});
      case "escalate-choice": return send("escalate",{incident:d.entity,level:Number(d.level),user:d.value});
      case "reassign": return openModal("reassign",{ids,kind:"policy",target:null,search:""});
      case "resolve": {
        if (ids.some(id=>world.services[world.incidents[id]?.service]?.resolution_form)) {
          return openModal("resolve",{ids,root_cause:"",note:""});
        }
        return send("resolve",{incidents:ids},()=>ui.selected.clear());
      }
      case "priority": return send("priority",{incidents:ids,priority:d.value==="none"?null:Number(d.value)},()=>ui.selected.clear());
      case "urgency": return send("urgency",{incident:d.entity,urgency:d.value});
      case "snooze-preset": return send("snooze",{incidents:ids,mode:"hours",value:Number(d.value)},()=>ui.selected.clear());
      case "snooze-dialog": return openModal("snooze",{ids,mode:"hours",hours:"12",until:"09:00"});
      case "reopen": {
        const policy = world.details[d.entity]?.last_policy;
        const target = world.policies[policy] ? policy : null;
        return openModal("reopen",{entity:d.entity,kind:"policy",target,search:""});
      }
      case "edit-title": return openModal("title",{entity:d.entity,title:item.title});
      case "change-service": return openModal("change-service",{entity:d.entity,service:null});
      case "edit-effort": return openModal("edit-effort",{entity:d.entity,effort:world.details[d.entity]?.effort==null?
        "":formatDuration(world.details[d.entity].effort)});
      case "post-note": {
        const field = `note-${d.entity}`;
        return send("add_note",{incidents:[d.entity],text:ui.input[field].trim()},()=>{
          ui.input[field] = "";
          if (ui.page === "incident" && ui.id === d.entity && $("notes-scroll")) $("notes-scroll").scrollTop = 0;
        });
      }
      case "bulk-note": return openModal("bulk-note",{ids,text:"",status:null});
      case "edit-note": return openModal("edit-note",{entity:d.entity,note:d.note,text:world.details[d.entity].notes.find(n=>n.id===d.note).text});
      case "delete-note": return send("delete_note",{incident:d.entity,note:d.note});
      case "merge": return openModal("merge",{ids,method:"open",target:null,title:"",number:"",search:""});
      case "merge-detail": return openModal("merge-detail",{ids,method:"number",target:null,number:""});
      case "move-existing": return openModal("move-existing",{ids,method:"number",target:null,number:""});
      case "move-new": return openModal("move-new",{ids,edit:false,title:world.alerts[ids[0]]?.summary || ""});
      case "resolve-alerts": return send("resolve_alerts",{alerts:ids},()=>ui.selectedAlerts.clear());
      case "add-responders": return openModal("responders",{ids,targets:[],search:"",message:""});
      case "answer": {
        const message = ui.input[`answer-${d.request}`]?.trim();
        return send("answer_request",{incident:d.incident,request:d.request,response:d.response,...(message?{message}:{})});
      }
      case "renotify": return openModal("renotify",{entity:d.entity,request:d.request,message:""});
      case "cancel-request": return send("cancel_request",{incident:d.entity,request:d.request});
      case "new-incident": return openModal("create",{service:d.entity||null,type:types[0],title:"",description:"",
        urgency:null,priority:null,kind:"policy",target:null,search:""});
      case "edit-settings": {
        const service = world.services[ui.id];
        ui.serviceEditing = {policy:service.policy,mode:service.mode,ack_timeout:service.ack_timeout,
          auto_resolve:service.auto_resolve,support:structuredClone(service.support)};
        break;
      }
      case "discard-settings": ui.serviceEditing = null; break;
      case "save-settings": return send("settings",{service:ui.id,...ui.serviceEditing},()=>{ui.serviceEditing=null;});
      case "settings-choice": {
        const properties = {"settings-policy":"policy","settings-mode":"mode","settings-ack-timeout":"ack_timeout",
          "settings-auto-resolve":"auto_resolve"};
        if (properties[d.field]) {
          const value = d.field.endsWith("timeout")||d.field.endsWith("resolve")?Number(d.value):d.value;
          ui.serviceEditing[properties[d.field]] = value;
        } else {
          const supportFields = {"settings-during":"during","settings-outside":"outside","settings-zone":"zone"};
          ui.serviceEditing.support[supportFields[d.field]] = d.value;
        }
        break;
      }
      case "settings-day": {
        const num = Number(d.value);
        const days = ui.serviceEditing.support.days;
        ui.serviceEditing.support.days = days.includes(num) ? days.filter(day=>day!==num) : [...days,num].sort();
        break;
      }
      default: return processModalAction(action,d);
    }
    closeMenu();
    render();
  }

  function processModalAction(action,d) {
    const modal = ui.modal;
    if (!modal) return;
    const clearError = () => {modal.error="";};
    if (action === "route-kind") {
      modal.kind = d.value;
      modal.target = null;
      modal.search = "";
      clearError();
      return render();
    }
    if (action === "route-target") {
      modal.target = modal.kind==="level"?Number(d.value):d.value;
      if (modal.name!=="reassign") closeMenu();
    } else if (action === "modal-value") {
      modal[d.key] = d.value==="none"?null:d.key==="priority"?Number(d.value):d.value;
      closeMenu();
    } else if (action === "filter-add") {
      modal.filters[d.value] = null;
      closeMenu();
    } else if (action === "filter-value") {
      modal.filters[d.kind] = d.value;
      closeMenu();
    } else if (action === "filter-remove") {
      delete modal.filters[d.kind];
    } else if (action === "merge-method") {
      modal.method = d.value;
      modal.target = null;
      modal.title = "";
      closeMenu();
    } else if (action === "merge-target") {
      modal.target = d.value;
      modal.title = world.incidents[d.value].title;
      closeMenu();
    } else if (action === "find-incident") {
      const item = fromNumber(modal.number);
      const valid = item && item.status!=="Resolved" && (modal.name==="move-existing"?
        !modal.ids.some(id=>world.alerts[id]?.incident===item.id):!modal.ids.includes(item.id));
      modal.target = valid?item.id:null;
      modal.error = valid?"":"Find a different, open incident by number or ID.";
      return render();
    } else if (action === "move-new-edit") {
      modal.edit = true;
    } else if (action === "snooze-mode") {
      modal.mode = d.value;
    } else if (action === "responder-target") {
      modal.targets = modal.targets.includes(d.value)?modal.targets.filter(id=>id!==d.value):[...modal.targets,d.value];
    } else if (action === "modal-submit") {
      return submitModal(modal);
    } else {
      return;
    }
    clearError();
    render();
  }

  function submitModal(m) {
    const chosenIncidents = {incidents:m.ids};
    const clear = () => {ui.selected.clear(); ui.selectedAlerts.clear();};
    switch (m.name) {
      case "reassign": return send("reassign",{...chosenIncidents,kind:m.kind,target:m.target},clear);
      case "reopen": return send("reopen",{incident:m.entity,kind:m.kind,target:m.target});
      case "resolve": return send("resolve",{...chosenIncidents,root_cause:m.root_cause.trim(),...(m.note.trim()?{note:m.note.trim()}:{})},clear);
      case "title": return send("edit_title",{incident:m.entity,title:m.title.trim()});
      case "change-service": return send("change_service",{incident:m.entity,service:m.service});
      case "edit-effort": return send("edit_effort",{incident:m.entity,effort:m.effort.trim()});
      case "edit-note": return send("edit_note",{incident:m.entity,note:m.note,text:m.text.trim()},()=>{
        if (ui.page === "incident" && ui.id === m.entity) noteToReveal = m.note;
      });
      case "bulk-note": return send("add_note",{...chosenIncidents,text:m.text.trim(),...(m.status?{status:m.status}:{})},clear);
      case "merge":
      case "merge-detail": {
        const changed = m.name==="merge" && m.title?.trim() && m.title.trim()!==world.incidents[m.target]?.title;
        return send("merge",{...chosenIncidents,target:m.target,...(changed?{title:m.title.trim()}:{})},clear);
      }
      case "move-new":
      case "move-existing": return send("move_alerts",{alerts:m.ids,target:m.target||null,...(m.edit?{title:m.title.trim()}:{})},clear);
      case "snooze": return send("snooze",{...chosenIncidents,mode:m.mode,
        value:m.mode==="hours"?Number(m.hours):m.mode==="tomorrow"?m.until:null},clear);
      case "responders": return send("add_responders",{...chosenIncidents,targets:m.targets,...(m.message?.trim()?{message:m.message.trim()}:{})},clear);
      case "renotify": return send("renotify",{incident:m.entity,request:m.request,...(m.message?.trim()?{message:m.message.trim()}:{})});
      case "create": return send("create_incident",{title:m.title.trim(),type:m.type,service:m.service,kind:m.kind,target:m.target,
        ...(m.description.trim()?{description:m.description.trim()}:{}),...(m.urgency?{urgency:m.urgency}:{}),
        ...(m.priority==null?{}:{priority:m.priority})},()=> {
          const item = Object.values(world.incidents).find(i=>i.title===m.title.trim()&&i.service===m.service);
          if (item) navigate("incident",item.id);
        });
      default: return;
    }
  }

  function resetTableScroll(key) {
    const scopes = {incidents:"incidents-table",recent:"recent-table",directory:"directory-rows",
      alerts:"global-alerts-table","detail-alerts":"detail-alerts-table"};
    $(scopes[key])?.scrollTo(0,0);
  }

  document.addEventListener("click", event => {
    const control = event.target.closest("button[data-act]");
    if (control && !control.disabled) {
      processAction(control.dataset.act,control);
    } else if (ui.menu && !event.target.closest("[data-menu-panel],.menu-anchor,.status-control,.dependency-link,.global-item")) {
      closeMenu();
      render();
    }
  });

  document.addEventListener("change",event => {
    const element = event.target;
    if (!(element instanceof HTMLInputElement)) return;
    const {act,entity,field} = element.dataset;
    const values = act?.includes("alert") ? ui.selectedAlerts : ui.selected;
    if (act==="select-incident" || act==="select-alert") {
      element.checked ? values.add(entity) : values.delete(entity);
    } else if (act==="select-all" || act==="select-all-alerts") {
      const ids = idsFrom(element.dataset);
      const now = ids.every(id=>values.has(id));
      for (const id of ids) now?values.delete(id):values.add(id);
    } else if (act==="settings-toggle" && ui.serviceEditing) {
      ui.serviceEditing[field] = element.checked?600:null;
    } else if (act==="settings-raise" && ui.serviceEditing) {
      ui.serviceEditing.support.raise = element.checked;
    } else {
      return;
    }
    closeMenu();
    render();
  });

  document.addEventListener("input",event => {
    const element = event.target;
    const {bag,field} = element.dataset;
    if (!bag || element.type==="checkbox" || element.type==="radio") return;
    if (bag==="modal" && ui.modal) {
      ui.modal[field] = element.value;
      ui.modal.error = "";
      if (field==="number") ui.modal.target = null;
    } else if(bag==="support" && ui.serviceEditing) {
      ui.serviceEditing.support[field] = element.value;
    } else if(bag==="input") {
      ui.input[field] = element.value;
      if (field==="jump-incident") ui.jumpError = "";
      if (field==="service-search") resetList("directory");
      if (field==="alerts-search") resetList("alerts");
      if (field==="service-incident-search") resetList("service-open");
      if (field==="service-resolved-search") resetList("service-resolved");
    }
    render();
  });

  document.addEventListener("keydown",event => {
    if (event.key==="Escape") {
      if (ui.menu) {
        closeMenu();
        render();
      } else if (ui.modal) closeModal();
    }
    if (event.key==="Enter" && event.target.id==="jump-incident") {
      event.preventDefault();
      const item = fromNumber(ui.input["jump-incident"]);
      if (item) navigate("incident",item.id);
      else {
        ui.jumpError = "No incident matches that number.";
        render();
      }
    }
    if (event.key==="Enter" && event.target.id==="destination-number" && ui.modal) {
      event.preventDefault();
      processModalAction("find-incident",{});
    }
    if (event.key==="Tab" && ui.modal) {
      const controls = [...$("overlay").querySelectorAll("button,input,textarea")].filter(el=>!el.disabled && el.getClientRects().length);
      const first = controls[0], last = controls.at(-1);
      if ((!event.shiftKey && document.activeElement===last) || (event.shiftKey && document.activeElement===first)) {
        event.preventDefault();
        (event.shiftKey?last:first)?.focus();
      }
    }
  });
})();
