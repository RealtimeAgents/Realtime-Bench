(() => {
  const T = window.Tick;
  const {ctx, $, esc, slug, btn, input, count, money, dollars, priceField, time, date, parseTime, cents, shares,
    position, order, item, active, opts, dropdown, section} = T;
  const v = ctx.v;

  function newEntry(symbol, values = {}) {
    const quote = ctx.w.quotes[symbol], stock = ctx.w.symbols[symbol];
    const side = values.side ?? "BUY";
    return {
      symbol, side, type: "LMT", quantity: String(stock.default_size), tif: "DAY",
      limit: priceField(side === "BUY" ? quote.bid : quote.ask), stop: "", trail: "", offset: "",
      good_after: "", good_till: "", ref: "", advanced: false, ...values,
    };
  }

  function entryForOrder(row) {
    const values = {id: row.id, status: row.status, side: row.side, type: row.type, quantity: String(row.quantity), tif: row.tif,
      ref: row.ref || "", advanced: Boolean(row.ref)};
    for (const key of ["limit","stop","trail","offset"]) values[key] = priceField(row[key]);
    for (const key of ["good_after","good_till"]) values[key] = row[key] === null ? "" : `${date(row[key])} ${time(row[key])}`;
    return newEntry(row.symbol, values);
  }

  function readEntry(entry) {
    const errors = [];
    const form = {
      symbol: entry.symbol, side: entry.side, type: entry.type, tif: entry.tif,
      quantity: shares(entry.quantity),
    };
    if (!form.quantity) errors.push("Enter a whole-share quantity from 1 to 100,000.");
    for (const [enabled,key,label] of [
      [["LMT","STP LMT"].includes(entry.type),"limit","limit price"],
      [["STP","STP LMT"].includes(entry.type),"stop","stop price"],
      [["TRAIL","TRAIL LIMIT"].includes(entry.type),"trail","trailing amount"],
      [entry.type === "TRAIL LIMIT","offset","limit offset"],
    ]) {
      if (!enabled) continue;
      const price = cents(entry[key]);
      form[key] = price;
      if (price === null || price < (key === "offset" ? 0 : 1) || price > 10000000) {
        errors.push(`Enter a valid ${label}.`);
      }
    }
    if (entry.type === "STP LMT" && form.limit && form.stop &&
        (entry.side === "BUY" ? form.limit < form.stop : form.limit > form.stop)) {
      errors.push("The limit must allow execution beyond the stop election price.");
    }
    for (const [tif,key] of [["GAT","good_after"],["GTD","good_till"]]) {
      if (tif !== entry.tif) continue;
      form[key] = parseTime(entry[key]);
      if (form[key] === null || form[key] <= ctx.w.clock || form[key] > 604800) errors.push("Enter a future date and time.");
    }
    if (entry.ref) form.ref = entry.ref;
    if (form.stop && form.stop !== order(entry.id)?.stop) {
      const mark = ctx.w.quotes[entry.symbol].last;
      if (entry.side==="BUY" ? form.stop<=mark : form.stop>=mark) {
        errors.push("A buy stop must be above Last and a sell stop below Last.");
      }
    }
    if (["IOC","FOK"].includes(entry.tif) && !["LMT","MKT"].includes(entry.type)) errors.push("IOC and FOK require Limit or Market.");
    return {form, errors};
  }

  function orderChanges(form, row) {
    const result = {};
    for (const [key,value] of Object.entries(form)) {
      if (key !== "symbol" && value !== row[key]) result[key] = value;
    }
    if (!form.ref && row.ref) result.ref = "";
    return result;
  }

  const box = (label, control, classes = "") => `<label class="field ${classes}"><span>${esc(label)}</span>${control}</label>`;
  const field = (prefix, key, label, value, options = {}) => box(label,
    input(`${prefix}-${key}`, value, {name: key, label, ...options}), options.classes);

  function renderOrderForm(entry, prefix) {
    const isMosaic = prefix === "mosaic", row = entry.id && order(entry.id);
    const quote = ctx.w.quotes[entry.symbol], pos = position(entry.symbol);
    const {errors} = readEntry(entry);
    let heading;
    if (isMosaic) {
      heading = `<div class="mosaic-instrument">
        <div>${btn("symbol-trigger",entry.symbol + "  ▾","symbols",{source:"entry"},{className:"symbol-trigger"})}
        <div class="stock-attributes">${ctx.w.symbols[entry.symbol].shortable ? "● Shortable" : "Short unavailable"}<br>◉ Consolidated</div></div>
        <div>${btn("mosaic-position", "Position", "entry-position", {}, {className:"position-copy",
                  label:`Use position size ${count(pos?.quantity ?? 0)}`, disabled: !pos?.quantity})}
        <div class="position-figure">${count(pos?.quantity ?? 0)}</div></div>
        <div class="wand"><div class="quote-pair"><b>${money(quote.bid)}</b><b>${money(quote.ask)}</b></div>
        <div class="wand-controls">${["Bid","Mid","Ask"].map(value =>
          btn(`mosaic-wand-${value.toLowerCase()}`,value.toUpperCase(),"wand",{value})).join("")}</div></div>
        <div class="entry-source">BookTrader</div>
      </div>`;
    } else {
      heading = `<div class="ticket-contract">
        ${row ? `<strong>${esc(entry.symbol)}</strong>` : btn("entry-symbol",entry.symbol + "  ▾","symbols",{source:"entry"},{className:"symbol-trigger"})}
        <span>${esc(ctx.w.symbols[entry.symbol].name)}</span>
        <span class="receipt-quote">Bid <b>${money(quote.bid)}</b> &nbsp; Ask <b>${money(quote.ask)}</b></span>
      </div>`;
    }
    const hasLimit = ["LMT","STP LMT"].includes(entry.type);
    const hasStop = ["STP","STP LMT"].includes(entry.type);
    const hasTrail = ["TRAIL","TRAIL LIMIT"].includes(entry.type);
    const more = `<div class="trade-advanced">${box("Destination", '<span class="field-value">SMART</span>')}
      ${field(prefix,"ref","Order Reference",entry.ref,{max:32})}
      ${btn(prefix + "-margin","Check Margin","entry-margin")}</div>`;
    const actions = isMosaic
      ? btn("mosaic-submit","SUBMIT","send-entry",{}, {className:"accent", disabled: errors.length > 0})
      : `${!row ? btn("entry-save","Save","save-entry",{}, {disabled:errors.length > 0}) : ""}
        ${btn("entry-preview","Preview","entry-margin",{}, {disabled:errors.length > 0})}
        ${btn("entry-submit",row?.status === "Draft" || !row ? "Transmit" : "Update","send-entry",{},
          {className:"accent",disabled:errors.length > 0 || Boolean(row && !(row.status === "Draft" || row.can_update))})}`;
    return `<div class="order-form ${isMosaic ? "mosaic-form" : "ticket-form"}" data-entry="${prefix}">
      ${heading}
      <div class="order-fields">
        ${box("Action", `<div class="side-toggle">${opts.side.map(side =>
          btn(`${prefix}-side-${side}`, side, "entry-side", {value:side}, {className:`side-${side.toLowerCase()}`,pressed:entry.side===side})).join("")}</div>`)}
        ${field(prefix,"quantity",isMosaic ? "QTY" : "Quantity",entry.quantity,{mode:"numeric",max:6})}
        ${box("Order Type",dropdown(`${prefix}-type`,entry.type,"type","Order Type"))}
        ${hasLimit ? field(prefix,"limit",isMosaic ? "LMT PRICE" : "Limit Price",entry.limit,{mode:"decimal",max:10}) : ""}
        ${hasStop ? field(prefix,"stop","Aux. Price",entry.stop,{mode:"decimal",max:10}) : ""}
        ${hasTrail ? field(prefix,"trail","Trailing Amount",entry.trail,{mode:"decimal",max:10}) : ""}
        ${entry.type === "TRAIL LIMIT" ? field(prefix,"offset","Limit Offset",entry.offset,{mode:"decimal",max:10}) : ""}
        ${box("Time in Force",dropdown(`${prefix}-tif`,entry.tif,"tif","Time in Force"))}
        ${entry.tif === "GAT" ? field(prefix,"good_after","Good After Time",entry.good_after,{placeholder:"HH:MM:SS",max:19}) : ""}
        ${entry.tif === "GTD" ? field(prefix,"good_till","Expiration",entry.good_till,{placeholder:"HH:MM:SS",max:19}) : ""}
      </div>
      ${entry.advanced || !isMosaic ? more : ""}
      <div class="form-actions">${isMosaic ? btn("mosaic-advanced","advanced  +","entry-advanced",{},{pressed:entry.advanced}) : ""}${actions}</div>
      <div class="validation" aria-live="polite">${errors[0] ? esc(errors[0]) : ""}</div></div>`;
  }

  function bracketValues(modal) {
    const item = modal.order ? order(modal.order) : null;
    const pos = position(modal.symbol);
    const quantity = modal.order ? item?.quantity ?? 0 : shares(modal.quantity, Math.min(100000, Math.abs(pos?.quantity ?? 0)));
    const profit = cents(modal.profit), stop = cents(modal.stop);
    const sell = item ? item.side === "BUY" : pos?.quantity > 0;
    const anchor = item?.limit ?? item?.stop ?? ctx.w.quotes[modal.symbol].last;
    let error = "";
    if (!quantity) error = "Enter a quantity no greater than the position.";
    else if (profit === null || stop === null || Math.min(profit,stop) <= 0 || Math.max(profit,stop) > 10000000) {
      error = "Enter the Profit Taker and Stop prices.";
    } else if (sell ? !(stop < anchor && anchor < profit) : !(profit < anchor && anchor < stop)) {
      error = "The target and stop must bracket the reference price.";
    }
    return {quantity, profit, stop, side:sell ? "SELL" : "BUY", error, anchor};
  }

  function dialog(title, content, actions = "", options = {}) {
    return `<div class="dialog-shade ${options.shade ?? ""}" data-act="close-on-backdrop">
      <section class="dialog ${options.className ?? ""}" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <div class="dialog-title"><h2 id="dialog-title">${esc(title)}</h2>${btn("dialog-close","×","close-modal",{},{label:"Close dialog",className:"icon-button"})}</div>
      <div class="dialog-content">${content}</div>${actions ? `<div class="dialog-footer">${actions}</div>` : ""}
      ${menuHtml()}</section></div>`;
  }

  const cancel = () => btn("dialog-cancel", "Cancel", "close-modal");
  function modalHtml() {
    const modal = v.modal;
    if (!modal) return "";
    if (modal.type === "ticket") return dialog("Order Ticket", renderOrderForm(modal.entry, "entry"), "", {className:"ticket-dialog"});
    if (modal.type === "ladder") {
      const number = shares(modal.quantity);
      const limit = cents(modal.limit);
      const valid = number && (modal.order ? number > (order(modal.order)?.filled ?? 0) : true) &&
        (modal.kind !== "STP LMT" || (limit && (modal.side === "BUY" ? limit >= modal.price : limit <= modal.price)));
      const lead = modal.order ? `Move Order(s) to ${money(modal.price)}` : `${modal.side} ${modal.symbol} ${modal.kind} at ${money(modal.price)}`;
      return dialog("Order Confirmation", `<div class="confirm-lead">${esc(lead)}</div>
        <div class="ladder-confirm-grid">
          ${btn("double-size","Size x 2","size-multiplier",{factor:2})}
          ${cancel()}
          ${btn("confirm-ticket","Open Order Ticket","confirm-ticket")}
          ${field("confirm","quantity","Quantity",modal.quantity,{mode:"numeric",max:6,classes:"confirm-quantity"})}
          ${btn("confirm-transmit","Transmit","send-ladder",{},{className:"accent",disabled:!valid})}
          ${btn("half-size","Size x 1/2","size-multiplier",{factor:.5})}
        </div>
        ${modal.kind === "STP LMT" ? field("confirm","limit","Lmt Price",modal.limit,{mode:"decimal",max:10}) : ""}
        <label class="checkbox-label">${input("confirm-skip","",{name:"skip",kind:"checkbox",checked:modal.skip})}
        Don't show this popup dialog again</label>`, "", {className:"ladder-confirm"});
    }
    if (modal.type === "exit" || modal.type === "attach") {
      const values = bracketValues(modal), quote = ctx.w.quotes[modal.symbol];
      const hasReview = modal.review && modal.type === "exit";
      const title = modal.type === "attach" ? "Attach Bracket" : hasReview ? "Preview Orders" : "Exit Strategy";
      const heading = `<div class="bracket-heading"><strong>${esc(modal.symbol)} &nbsp; ${values.side}</strong>
          <span>Last <b>${money(quote.last)}</b></span><span>${modal.order ? "Parent" : "Position"} <b>${modal.order ? esc(modal.order) : count(position(modal.symbol)?.quantity ?? 0)}</b></span></div>`;
      const edit = `<div class="bracket-fields">
        ${modal.order ? "" : field("bracket","quantity","Quantity",modal.quantity,{mode:"numeric",max:6})}
        ${field("bracket","profit","Profit Taker · LMT",modal.profit,{mode:"decimal",max:10})}
        ${field("bracket","stop","Stop · STP",modal.stop,{mode:"decimal",max:10})}</div>
        <div class="validation">${esc(values.error)}</div>`;
      const review = `<table class="dialog-table"><thead><tr><th>Order</th><th>Action</th><th>Quantity</th><th>Price</th></tr></thead>
        <tbody><tr><td>Profit Taker</td><td>${values.side}</td><td>${count(values.quantity)}</td><td>${money(values.profit)}</td></tr>
        <tr><td>Stop</td><td>${values.side}</td><td>${count(values.quantity)}</td><td>${money(values.stop)}</td></tr></tbody></table>`;
      const pending = modal.type === "attach" || hasReview;
      return dialog(title, heading + (hasReview ? review : edit),
        (hasReview ? btn("bracket-back","Back","bracket-back") : cancel()) +
        btn(pending ? "bracket-send" : "bracket-preview", pending ? "Transmit" : "Preview Orders",
          pending ? "send-bracket" : "preview-bracket", {}, {className:"accent",disabled:!!values.error}), {className:"bracket-dialog"});
    }
    if (modal.type === "close-position" || modal.type === "close-all" || modal.type === "custom-close") {
      const individual = !!modal.symbol;
      const pos = individual && position(modal.symbol);
      const percentage = shares(modal.percent,100);
      const qty = pos?.quantity && percentage ? Math.max(1, Math.floor(Math.abs(pos.quantity) * percentage / 100)) : 0;
      const quote = individual && ctx.w.quotes[modal.symbol], side = pos?.quantity > 0 ? "SELL" : "BUY";
      const description = individual ? `<div class="bracket-heading"><strong>${esc(modal.symbol)} · ${side}</strong>
          <span>Position <b>${count(pos?.quantity ?? 0)}</b></span><span>Lmt Price <b>${money(side === "SELL" ? quote.bid : quote.ask)}</b></span></div>` :
        `<p>Close ${esc(modal.percent)}% of ${Object.values(ctx.w.positions).filter(p=>p.quantity).length} open positions.</p>`;
      const controls = modal.type === "close-all" || modal.type === "custom-close"
        ? `<div class="close-fields">${field("close","percent","Percent",modal.percent,{mode:"numeric",max:3})}
          ${modal.type === "close-all" ? box("Order Type",dropdown("close-type",modal.kind,"closeType","Order Type")) : ""}</div>` :
        `<div class="field"><span>Quantity</span><strong class="field-value">${count(qty * (modal.reverse ? 2 : 1))}</strong></div>`;
      return dialog(modal.reverse ? "Reverse Position" : "Close Position", description + controls, cancel() +
        btn("confirm-close", modal.type === "close-position" ? "Transmit" : "OK", "send-close", {},
          {className:"accent",disabled: !percentage || individual && !pos?.quantity}));
    }
    if (modal.type === "margin-preview") {
      const spec = modal.spec, q = ctx.w.quotes[spec.symbol], account = ctx.w.account;
      const mark = spec.limit ?? spec.stop ?? (spec.side === "BUY" ? q.ask : q.bid);
      const instrument = ctx.w.symbols[spec.symbol];
      const now = position(spec.symbol)?.quantity ?? 0, after = now + spec.quantity * (spec.side === "BUY" ? 1 : -1);
      const fee = Math.max(100, Math.ceil(spec.quantity / 2));
      const impact = Math.round((Math.abs(after) * instrument.initial - Math.abs(now) * instrument.initial) * q.last / 10000);
      const maintenanceImpact = Math.round((Math.abs(after) * instrument.maintenance - Math.abs(now) * instrument.maintenance) * q.last / 10000);
      return dialog("Preview Order", `<div class="confirm-lead">${spec.side} ${count(spec.quantity)} ${esc(spec.symbol)} ${esc(spec.type)} ${money(mark)}</div>
        <table class="dialog-table"><thead><tr><th>Account</th><th>Current</th><th>Change</th><th>Post Trade</th></tr></thead><tbody>
        <tr><td>Initial Margin</td><td>${dollars(account.initial)}</td><td>${dollars(impact)}</td><td>${dollars(account.initial + impact)}</td></tr>
        <tr><td>Maintenance Margin</td><td>${dollars(account.maintenance)}</td><td>${dollars(maintenanceImpact)}</td><td>${dollars(account.maintenance + maintenanceImpact)}</td></tr>
        <tr><td>Commission</td><td>—</td><td>${dollars(fee)}</td><td>—</td></tr></tbody></table>`,
        btn("preview-close","Close","preview-back") + (modal.command
          ? btn("preview-transmit","Transmit","send-preview",{},{className:"accent"}) : ""), {className:"margin-dialog"});
    }
    if (modal.type === "configure") {
      const toggle = (key, label) => `<label class="checkbox-label">
        ${input(`configure-${key}`,"",{kind:"checkbox",name:key,checked:v[key]})}${esc(label)}</label>`;
      return dialog("Configure BookTrader", `${section("Settings")}
        <div class="configure-lines">
        ${box("Center On",dropdown("configure-center",v.centerOn,"center","Center On"))}
        ${toggle("advancedBook","Show separate status column for each order")}
        ${toggle("showProfit","Display P&L column")}${toggle("showHistogram","Show price histogram")}
        ${toggle("retainColumns","Retain filled order columns")}
        ${box("Order Control",dropdown("configure-order-control",v.orderControl,"orderControl","Order Control"))}</div>`,
        btn("configure-done","OK","close-modal",{},{className:"accent"}));
    }
    return dialog("Hotkey Details", `<table class="dialog-table"><thead><tr><th>Action</th><th>Shortcut</th></tr></thead>
      <tbody><tr><td>Buy Limit at Ask</td><td>Shift + B</td></tr><tr><td>Sell Limit at Bid</td><td>Shift + S</td></tr>
      <tr><td>Cancel Contract's Orders</td><td>Shift + X</td></tr><tr><td>Close Position</td><td>Shift + C</td></tr>
      <tr><td>Re-center</td><td>Shift + R</td></tr></tbody></table>`,btn("hotkeys-close","Close","close-modal"));
  }

  const paths = [
    ["book","BookTrader"],["level2","Market Depth"],["depth","Market Depth Trader"],["trades","Trade History"],["account","Account Window"],
  ];
  function menuButton(id, title, action, data, options) {
    return btn(id,title,action,data,{className:"menu-item",...options});
  }
  const menuHeader = title => `<div class="menu-heading">${esc(title)}</div>`;
  function menuHtml() {
    const m = v.menu;
    if (!m) return "";
    let contents = "", align = "";
    if (m.kind === "symbols") {
      const query = (m.query ?? "").toLowerCase();
      const rows = ctx.w.watchlist.map(symbol => [symbol,ctx.w.symbols[symbol]]).filter(([symbol, stock]) => `${symbol} ${stock.name}`.toLowerCase().includes(query));
      const page = T.paginate("symbols", rows, 6);
      contents = `<div class="symbol-search">${input("symbol-search",m.query ?? "",{label:"Search symbol or company",placeholder:"Symbol or company"})}</div>
        ${page.rows.map(([symbol,stock]) => menuButton(`symbol-item-${symbol}`,
          `${symbol}  ·  ${stock.name}`, "choose-symbol", {symbol})).join("")}${page.html}`;
      align = "symbol-menu";
    } else if (m.kind === "options") {
      const values = m.group === "accountFilter" ? ["All",ctx.w.account.id] :
        m.group === "tif" && !["MKT","LMT"].includes(v.modal?.entry?.type ?? v.entry?.type)
          ? opts.tif.filter(value => !["IOC","FOK"].includes(value)) : opts[m.group] ?? [];
      contents = values.map(value => menuButton(`option-${m.group}-${slug(value)}`,value,"choose-option",{group:m.group,value})).join("");
      align = m.group === "type" || m.group === "tif" ? "form-menu" : "";
    } else if (m.kind === "tools" || m.kind === "new") {
      contents = menuHeader(m.kind === "tools" ? "Stock Focus" : "New Window") + paths.map(([key,label]) =>
        menuButton(`tool-${key}`,label,"navigate",{view:key})).join("");
    } else if (m.kind === "trade") {
      contents = menuButton("trade-cancel","Cancel   ›","menu-sub",{value:"cancel"}) +
        menuButton("trade-close-all","Close All Positions   ›","menu-sub",{value:"close-all"});
      if (m.sub === "cancel") contents += `<div class="submenu">${menuHeader("Cancel")}${menuButton("cancel-all-orders","Cancel All Orders","cancel-all")}</div>`;
      if (m.sub === "close-all") contents += `<div class="submenu">${menuHeader("Close All Positions")}${percentMenu("close-all-percent","close-all")}</div>`;
    } else if (m.kind === "position") {
      const pos = position(m.symbol);
      const selected = pos?.quantity;
      contents = `<div class="position-quick">${btn("position-quick-buy","BUY","position-ticket",{side:"BUY"},{className:"blue"})}
        ${btn("position-quick-sell","SELL","position-ticket",{side:"SELL"},{className:"red"})}
        ${selected ? btn("position-quick-close","CLOSE","stage-percent",{value:100},{className:"red"}) : ""}</div>`
        + menuHeader(m.symbol)
        + menuButton("position-trade","Trade    ›","menu-sub",{value:"position-trade"})
        + (selected ? menuButton("liquidate-last",pos.liquidate_last ? "Unset Liquidate Last" : "Set Liquidate Last","liquidate-last") : "");
      if (m.sub === "position-trade") contents += `<div class="submenu">
        ${selected ? menuHeader("Close Selected Position") + percentMenu("position-percent","stage-percent") : ""}
        ${menuButton("position-buy-ticket","Create Buy Ticket","position-ticket",{side:"BUY"})}
        ${menuButton("position-sell-ticket","Create Sell Ticket","position-ticket",{side:"SELL"})}
        ${menuButton("position-ticket","Order Ticket","position-ticket",{side:"BUY"})}
        ${menuButton("position-entry","Order Entry","position-entry")}
        ${selected ? menuButton("position-exit","Create Target/Stop Exit Bracket","open-exit") : ""}
        </div>`;
      align = "position-menu";
    } else if (m.kind === "order") {
      const row = order(m.order);
      if (!row) return "";
      contents = menuHeader(`${row.symbol} · ${row.id}`) +
        menuButton("order-ticket-menu","Order Ticket","open-order-ticket") +
        menuButton("order-margin-menu","Check Margin Impact","order-margin") +
        (row.status === "Draft" ? menuButton("order-discard","Discard","discard-order") : "") +
        (row.can_cancel ? menuButton("order-cancel-menu","Cancel","cancel-menu-order") : "") +
        (row.can_update || row.status === "Draft" ? menuButton("order-attach","Attach    ›","menu-sub",{value:"attach"}) : "") +
        (v.editor?.id === row.id ? menuButton("discard-edits","Discard Modifications","discard-edits") : "");
      if (m.sub === "attach") contents += `<div class="submenu">${menuHeader("Attach")}
        ${menuButton("attach-bracket","Bracket","open-attach")}</div>`;
    }
    return `<div class="menu-pop ${align}" id="menu-pop" role="group">${contents}</div>`;
  }

  function percentMenu(id, action) {
    return [[100,"100 %"],[75,"75 %"],[50,"50 %"],[25,"25 %"],["custom","Custom %"]].map(([value,label]) =>
      menuButton(`${id}-${value}`,label,action,{value})).join("");
  }

  Object.assign(T, {newEntry, entryForOrder, readEntry, orderChanges, renderOrderForm, bracketValues, menuHtml, modalHtml});
})();
