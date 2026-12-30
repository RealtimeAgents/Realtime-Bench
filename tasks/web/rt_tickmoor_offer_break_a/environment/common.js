(() => {
  const $ = id => document.getElementById(id);
  const $all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => (
    {"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[ch]
  ));
  const slug = value => String(value).replace(/[^\w-]+/g, "-");
  const data = values => Object.entries(values ?? {}).map(([key, value]) => ` data-${key}="${esc(value)}"`).join("");
  const btn = (id, title, action, values, options = {}) => {
    const {className = "", label, pressed, disabled = false, expanded, draggable} = options;
    return `<button type="button"${id ? ` id="${esc(id)}"` : ""}${className ? ` class="${esc(className)}"` : ""}
      data-act="${esc(action)}"${data(values)}${label ? ` aria-label="${esc(label)}"` : ""}
      ${pressed !== undefined ? `aria-pressed="${Boolean(pressed)}"` : ""}
      ${draggable ? 'draggable="true"' : ""} ${expanded !== undefined ? `aria-expanded="${Boolean(expanded)}"` : ""}${disabled ? " disabled" : ""}>${esc(title)}</button>`;
  };
  const input = (id, value, options = {}) => {
    const {label, name, mode, kind, className = "", max, placeholder, required, checked} = options;
    return `<input type="${kind ?? "text"}" id="${esc(id)}"${name ? ` name="${esc(name)}"` : ""}
      ${label ? `aria-label="${esc(label)}"` : ""} ${mode ? `inputmode="${esc(mode)}"` : ""}
      ${kind === "checkbox" ? (checked ? "checked" : "") : `value="${esc(value)}"`}
      ${className ? `class="${esc(className)}"` : ""} ${max ? `maxlength="${max}"` : ""}
      ${placeholder ? `placeholder="${esc(placeholder)}"` : ""} ${required ? "required" : ""}
      autocomplete="off" spellcheck="false">`;
  };

  const int = new Intl.NumberFormat("en-US", {maximumFractionDigits: 0});
  const usd = new Intl.NumberFormat("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const count = value => value === null || value === undefined ? "—" : int.format(value);
  const money = value => value === null || value === undefined ? "—" : usd.format(value / 100);
  const dollars = value => value === null || value === undefined ? "—" : `${value < 0 ? "−" : ""}$${money(Math.abs(value))}`;
  const priceField = value => Number.isInteger(value) ? (value / 100).toFixed(2) : "";
  const change = value => `${value > 0 ? "+" : ""}${money(value)}`;
  const tone = value => value > 0 ? "up" : value < 0 ? "down" : "";
  const day = seconds => Math.floor(seconds / 86400);
  const time = seconds => {
    if (!Number.isFinite(seconds)) return "—";
    const whole = (Math.floor(seconds) % 86400 + 86400) % 86400;
    return [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60]
      .map(n => String(n).padStart(2, "0")).join(":");
  };
  const date = seconds => new Date(Date.UTC(2026, 4, 18) + day(seconds) * 86400000).toISOString().slice(0, 10);
  function parseTime(raw) {
    const match = /^\s*(?:(\d{4})[-/](\d{2})[-/](\d{2})[ T])?(\d{2}):(\d{2})(?::(\d{2}))?\s*$/.exec(raw);
    if (!match) return null;
    const [,year,month,dayOfMonth,h,m,s = "0"] = match;
    if (+h > 23 || +m > 59 || +s > 59) return null;
    let base = 0;
    if (year) {
      const iso = `${year}-${month}-${dayOfMonth}`;
      const parsed = Date.parse(`${iso}T00:00:00Z`);
      if (!Number.isFinite(parsed) || new Date(parsed).toISOString().slice(0, 10) !== iso) return null;
      base = (parsed - Date.UTC(2026, 4, 18)) / 1000;
    }
    return base + +h * 3600 + +m * 60 + +s;
  }
  function cents(raw) {
    const value = String(raw ?? "").trim();
    if (!/^\d+(?:\.\d{1,2})?$/.test(value)) return null;
    return Math.round(Number(value) * 100);
  }
  function shares(raw, maximum = 100000, minimum = 1) {
    const value = String(raw ?? "").trim();
    return /^\d+$/.test(value) && Number(value) >= minimum && Number(value) <= maximum ? Number(value) : null;
  }

  const view = {
    page: null, layout: "classic", symbol: null, menu: null, modal: null,
    bookTab: "orders", depthTab: "orders", tradeTab: "trades", activityTab: "orders",
    center: null, size: null, bookType: "None", armed: false, buttonArmed: false, confirm: true,
    advancedBook: true, centerOn: "Midpoint", showProfit: true, showHistogram: true,
    orderControl: "Create new order", retainColumns: false,
    filters: new Set(), clearLogAt: null, moveOrder: null, dragging: null,
    pages: {}, sort: {}, searches: {}, selection: {}, editor: null, entry: null,
    tradePeriod: "Last 7 Days", activityTime: "ALL", activityStatus: "All", orderFilter: false,
    accountFilter: "All", portfolioDisplay: "All Positions",
    collapsed: new Set(), currentMessage: "", ended: false,
  };
  const ctx = {w: null, v: view};
  const active = () => ctx.w.quotes[view.symbol];
  const item = () => ctx.w.symbols[view.symbol];
  const position = symbol => ctx.w.positions[symbol ?? view.symbol];
  const order = id => ctx.w.orders.find(row => row.id === id);
  const usable = row => row && (row.can_cancel || row.can_update || row.status === "Draft");
  const newestFirst = (a,b) => b.created_at - a.created_at || a.id.localeCompare(b.id);
  const median = quote => Math.round((quote.bid + quote.ask) / 2);
  const selectedCenter = () => view.centerOn === "Last" ? active().last : median(active());
  const opts = {
    type: ["LMT", "MKT", "STP", "STP LMT", "TRAIL", "TRAIL LIMIT"],
    side: ["BUY", "SELL"],
    tif: ["DAY", "GTC", "GTD", "GAT", "IOC", "FOK"],
    period: ["Today", "Yesterday", "Last 7 Days"],
    activityTime: ["ALL", "Today", "Yesterday", "Last 7 Days"],
    activityStatus: ["All", "Live", "Completed"],
    portfolioDisplay: ["All Positions", "Show Zero Position Rows"],
    center: ["Last", "Midpoint"],
    orderControl: ["Create new order", "Move existing order", "Cancel order"],
    closeType: ["LMT", "MKT"],
  };
  const tabs = (name, values, current) => `<div class="tabs ${name}-tabs" aria-label="${esc(name)}">${values.map(([key, label]) => (
    btn(`${name}-${key}`, label, "tab", {group: name, value: key}, {className: key === current ? "selected" : "", pressed: key === current})
  )).join("")}</div>`;
  const dropdown = (id, value, group, label, options = {}) => btn(id, `${value}  ▾`, "options", {group},
    {className: `dropdown ${options.className ?? ""}`, label, expanded: view.menu?.group === group});
  const section = title => `<div class="section-title"><span>${esc(title)}</span><i></i></div>`;
  const sortButton = (scope, field, title) => btn(null,
    `${title}${view.sort[scope]?.field === field ? (view.sort[scope].dir > 0 ? " ↑" : " ↓") : ""}`,
    "sort", {scope, field}, {className: "sort-button", label: `Sort by ${title}`});
  function sorted(rows, scope, defaultSort, value = (row, key) => row[key]) {
    const state = view.sort[scope];
    if (!state) return rows.slice().sort(defaultSort);
    for (const row of rows) {
      const key = row.id ?? row.symbol;
      if (!state.values.has(key)) state.values.set(key,value(row,state.field) ?? "");
    }
    return rows.slice().sort((a,b) => {
      const first = state.values.get(a.id ?? a.symbol), second = state.values.get(b.id ?? b.symbol);
      const comparison = typeof first === "number" && typeof second === "number" ? first - second : String(first).localeCompare(String(second));
      return comparison * state.dir || defaultSort(a,b);
    });
  }
  function paginate(scope, rows, size, total = rows.length) {
    const pages = Math.max(1, Math.ceil(rows.length / size));
    const at = Math.max(0, Math.min(view.pages[scope] ?? 0, pages - 1));
    const first = at * size, last = Math.min(rows.length, first + size);
    return {
      rows: rows.slice(first,last),
      html: `<div class="pager">${at > 0 ? btn(null,"Previous","page",{scope, index:at - 1}) : ""}
        <span class="page-count">${rows.length ? `${first + 1}–${last} of ${count(total)}` : "0 results"}</span>
        ${at + 1 < pages ? btn(null,"Next","page",{scope, index:at + 1}) : ""}</div>`,
    };
  }

  function nodeKey(node) {
    if (node.nodeType !== 1) return null;
    return node.id || node.dataset.key || null;
  }
  function matchType(a,b) {
    return a.nodeType === b.nodeType && (a.nodeType !== 1 || a.tagName === b.tagName);
  }
  function reconcile(target, source) {
    if (target.nodeType === Node.TEXT_NODE || target.nodeType === Node.COMMENT_NODE) {
      if (target.nodeValue !== source.nodeValue) target.nodeValue = source.nodeValue;
      return;
    }
    const focused = target === document.activeElement;
    for (const attr of [...target.attributes]) {
      if (!source.hasAttribute(attr.name)) target.removeAttribute(attr.name);
    }
    for (const attr of source.attributes) {
      if (target.getAttribute(attr.name) !== attr.value) target.setAttribute(attr.name, attr.value);
    }
    if (target instanceof HTMLInputElement && !focused) {
      if (target.value !== source.value && target.type !== "checkbox") target.value = source.value;
      if (target.checked !== source.checked && target.type === "checkbox") target.checked = source.checked;
    }
    reconcileChildren(target, source);
  }
  function reconcileChildren(target, source) {
    const byKey = new Map([...target.childNodes].map(node => [nodeKey(node), node]).filter(([key]) => key));
    let next = target.firstChild;
    for (const template of source.childNodes) {
      const key = nodeKey(template);
      let node = key ? byKey.get(key) : next && !nodeKey(next) && matchType(next, template) ? next : null;
      if (!node || !matchType(node, template)) node = template.cloneNode(true);
      if (node !== next) target.insertBefore(node, next);
      reconcile(node, template);
      next = node.nextSibling;
    }
    while (next) {
      const following = next.nextSibling;
      next.remove();
      next = following;
    }
  }
  function write(id, html) {
    const target = $(id);
    if (target._html === html) return;
    target._html = html;
    const content = document.createElement("template");
    content.innerHTML = html.trim();
    reconcileChildren(target, content.content);
  }
  window.Tick = {
    ctx, $, $all, esc, slug, btn, input, count, money, dollars, priceField, change, tone, time, date, day, parseTime, cents,
    shares, active, item, position, order, usable, newestFirst, median, selectedCenter, opts, tabs, dropdown, section,
    sortButton, sorted, paginate, write,
  };
})();
