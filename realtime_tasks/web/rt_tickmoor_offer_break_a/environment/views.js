(() => {
  const T = window.Tick;
  const {ctx, esc, btn, input, count, money, dollars, priceField, change, tone, time, date, day,
    active, item, position, order, usable, newestFirst, selectedCenter, tabs, dropdown, section,
    sortButton, sorted, paginate, renderOrderForm} = T;
  const v = ctx.v;

  const viewNames = {
    book:"BookTrader", depth:"Market Depth Trader", level2:"Level II Market Depth", pending:"Pending (All)",
    portfolio:"Portfolio", watchlist:"Watchlist", account:"Account", trades:"Trade History", mosaic:"Mosaic",
  };
  const primary = [
    ["order","Order","ticket"],["account","Account","navigate"],["trades","Trade History","navigate"],
    ["book","BookTrader","navigate"],["depth","Market Depth Trader","navigate"],
  ];
  const venueTitles = {"CSTR":"CSTR Depth","BAYX":"Bay Book","NOVA":"NOVA Depth",
    "RIFT":"RIFT","WEX":"WEX","VEX":"VEX","HBR":"HBR"};

  function anchorHtml() {
    return `<div class="app-menu">
      <span class="brand"><span class="brand-icon" aria-hidden="true"><i></i><i></i><i></i></span>Tickmoor</span>
      ${v.layout === "classic"
        ? btn("nav-trade","Trade  ▾","menu",{kind:"trade"},{expanded:v.menu?.kind==="trade"})
        : btn("nav-new","New Window  ▾","menu",{kind:"new"},{expanded:v.menu?.kind==="new"})}
      ${btn("nav-tools","Trading Tools  ▾","menu",{kind:"tools"},{expanded:v.menu?.kind==="tools"})}
      <span class="anchor-spacer"></span><span class="data-online"><i></i> DATA</span>
      <span class="market-time"><b id="product-clock">${time(ctx.w.clock)}</b><span> ET</span></span>
    </div>
    <div class="simulation">PAPER TRADING ACCOUNT FOR SIMULATED TRADING</div>
    <div class="anchor-tools">${primary.map(([key,label,act]) =>
      btn(`nav-${key}`,label,act,{view:key},{className:`anchor-button tool-${key}${v.page===key ? " current" : ""}`})).join("")}
      <span class="anchor-fill"></span><span class="toolbar-account">${esc(ctx.w.account.id)} · USD</span>
    </div>`;
  }

  function footerHtml() {
    return `<div class="layout-tabs">
     ${btn("layout-mosaic","Mosaic","layout",{layout:"mosaic"},{className:v.layout==="mosaic"?"selected":""})}
     ${btn("layout-classic","Classic","layout",{layout:"classic"},{className:v.layout==="classic"?"selected":""})}
     </div>${v.layout==="classic" && !["portfolio","watchlist","pending"].includes(v.page) ? classicTabs() : ""}<span class="footer-market">${ctx.w.session_open ? "US Equities · Regular Session" : "US Equities · Market Closed"}</span>`;
  }

  function classicTabs() {
    return `<div class="classic-tabs tabs">${["portfolio","watchlist","pending"].map(key =>
      btn(`nav-${key}`,viewNames[key],"navigate",{view:key},{className:key===v.page?"selected":""})).join("")}</div>`;
  }

  function header(title, extras = "") {
    return `<div class="window-title"><h1>${esc(title)}</h1>${extras}</div>`;
  }

  const stat = (label, value, extra = "") => `<div class="quote-stat ${extra}"><span>${esc(label)}</span><b>${value}</b></div>`;
  function quotePanel() {
    const q = active(), pos = position();
    return `<div class="quote-panel">
      ${section("Quote Panel")}
      <div class="quote-grid">
        <div class="instrument-title"><span>Financial Instrument</span>
          ${btn("symbol-trigger",v.symbol + "  ▾","symbols",{source:"view"},{className:"symbol-trigger",expanded:v.menu?.kind==="symbols"})}
          <span class="instrument-name">${esc(item().name)}</span>
        </div>
        ${stat("Bid",money(q.bid),"bid-stat")}${stat("Ask",money(q.ask),"ask-stat")}${stat("Last",money(q.last))}
        ${stat("Change",change(q.change),tone(q.change))}${stat("Position",count(pos?.quantity ?? 0))}
        ${stat("Low",money(q.low))}${stat("High",money(q.high))}
        <div class="quote-stat"><span>Status</span><b class="${q.state === "Halted" ? "down" : ""}">${esc(q.state)}</b>
          <small id="quote-age">${Math.floor(ctx.w.live.quote_age[v.symbol])}s since quote</small></div>
      </div>
    </div>`;
  }

  function bookToolbar() {
    return `<div class="book-toolbar">
      ${btn("book-cancel-all","Cancel All","cancel-contract",{},{className:"cancel-tool"})}
      ${btn("book-clear-log","Clear Log","clear-log")}
      ${btn("book-recenter","Re-center","recenter")}
      ${btn("book-configure","Configure","configure")}
      ${btn("book-hotkeys","Hotkey Details","hotkeys")}
      <span class="small-spacer"></span>
    </div>`;
  }

  function ladderSettings() {
    const types = ["LMT","STP","STP LMT","T LMT","None"];
    return `<div class="ladder-settings">
      <label class="checkbox-label">${input("book-armed","",{kind:"checkbox",checked:v.armed})} Armed</label>
      <label class="size-field"><span>Default Size</span>${input("book-size",v.size,{label:"Default Size",mode:"numeric",max:6})}</label>
      <div class="type-toolbar">${v.advancedBook ? types.map(type =>
        btn("book-type-"+T.slug(type),type,"book-type",{value:type},{pressed:v.bookType===type})).join("") : ""}
      </div></div>`;
  }

  function bookButtons() {
    const pos = position(), star = v.buttonArmed ? "*" : "";
    return `<div class="book-buttons">
      <span class="section-tag">Buttons</span>
      ${btn("book-close","Close Position"+star,"close-position",{reverse:false},{className:"red",disabled:!pos?.quantity})}
      ${btn("book-reverse","Reverse Position"+star,"close-position",{reverse:true},{disabled:!pos?.quantity})}
      ${btn("book-account","View Account","navigate",{view:"account"})}
      ${v.page === "book" ? `<span class="allocation-label">Allocation <b>${esc(ctx.w.account.id)}</b></span>` : ""}
      <label class="checkbox-label buttons-arm">${input("book-buttons-armed","",{kind:"checkbox",label:"Arm position buttons",checked:v.buttonArmed})} Armed</label>
    </div>`;
  }

  function venueButtons() {
    return `<div class="venues"><span class="section-tag">Deep Book Buttons</span>
      ${[...ctx.w.venues,"Others"].map(venue =>
        btn("venue-"+venue,venueTitles[venue] ?? venue,"venue",{value:venue},{pressed:v.filters.has(venue)})).join("")}</div>`;
  }

  const bookTabs = [["orders","Orders"],["log","Log"],["trades","Trades"],["portfolio","Portfolio"]];

  function ladder() {
    const q = active(), pos = position(), center = v.center ?? selectedCenter();
    const radius = 68;
    const upper = center + radius, lower = Math.max(1, center - radius);
    function aggregated(rows) {
      const atPrice = new Map();
      for (const level of rows) {
        if (venueIncluded(level)) atPrice.set(level.price,(atPrice.get(level.price) ?? 0) + level.size);
      }
      return atPrice;
    }
    const bid = aggregated(q.bids), ask = aggregated(q.asks);
    const levels = [];
    for (let price = upper; price >= lower; price--) levels.push(price);
    const orders = ctx.w.orders.filter(row => row.symbol === v.symbol &&
      (row.pending_visible || v.retainColumns && row.status === "Filled") && row.status !== "Cancelled");
    const total = rows => count(rows.filter(venueIncluded).reduce((sum,x) => sum + x.size,0));
    const maxVolume = Math.max(1,...levels.map(price => q.volume_at_price[price] ?? 0));
    const paused = q.state !== "Open";
    const body = levels.map(price => {
      const buy = bid.get(price), sell = ask.get(price), fill = price === q.last;
      const bbo = price === q.bid && q.bid_size ? "best-bid" : price === q.ask && q.ask_size ? "best-ask" : "";
      const displayed = orders.filter(row => (row.status === "Filled" ? row.average_fill : row.active_stop ?? row.limit) === price
        && row.status !== "Draft");
      const markers = v.advancedBook ? displayed.slice(0,2).map(row =>
        `<span class="level-order ${row.side.toLowerCase()}">${count(row.status === "Filled" ? row.filled : row.remaining)} ${row.type}</span>`).join("") : "";
      const label = size => size ? count(size) : "·";
      const rowClass = `${bbo}${fill?" last-trade":""}${pos?.quantity && price===pos.average?" average-price":""}`;
      return `<div class="ladder-row ${rowClass}" data-key="level-${price}" data-ladder-price="${price}">
        <div class="bid-cell ${price <= q.bid ? "book-side" : ""}">${btn(`ladder-buy-${price}`,label(buy),"ladder",
          {price,side:"BUY"},{className:"ladder-hit",label:`Buy at ${money(price)}`,disabled:paused})}</div>
        <div class="price-cell">${fill ? `${count(q.last_size)} @ ` : ""}${money(price)}${markers}</div>
        <div class="ask-cell ${price >= q.ask ? "book-side" : ""}">${btn(`ladder-sell-${price}`,label(sell),"ladder",
          {price,side:"SELL"},{className:"ladder-hit",label:`Sell at ${money(price)}`,disabled:paused})}</div>
        ${v.showProfit ? `<div class="ladder-pnl">${pos?.quantity ? money((price - pos.average) * pos.quantity) : "—"}</div>` : ""}
        ${v.showHistogram ? `<div class="ladder-hist"><span style="width:${100 * (q.volume_at_price[price] ?? 0) / maxVolume}%"></span></div>` : ""}
      </div>`;
    }).join("");
    return `<div class="ladder-shell ${v.showProfit ? "with-pnl" : ""} ${v.showHistogram ? "with-hist" : ""}" id="ladder-shell">
      <div class="ladder-columns"><span>Bid Size<b>${total(q.bids)}</b></span><span>Price</span><span>Ask Size<b>${total(q.asks)}</b></span>
      ${v.showProfit ? "<span>P&L</span>" : ""}${v.showHistogram ? "<span>Histogram</span>" : ""}</div>
      <div class="ladder-levels" id="ladder-levels" tabindex="-1">${body}</div></div>`;
  }

  function venueIncluded(level) {
    return !v.filters.size || v.filters.has(level.venue) || v.filters.has("Others");
  }

  function depthSide(side, detailed) {
    const q = active(), isBid = side === "Bid";
    const rows = (isBid ? q.bids : q.asks).filter(venueIncluded).slice(0,8);
    let total = 0, value = 0, previousPrice = null, band = -1;
    return `<div class="depth-side ${isBid ? "bids" : "asks"}">
      <h3>${side}</h3>
      <div class="depth-head"><span>MM Name</span><span>Price</span><span>Size</span>
        ${detailed ? "<span>Cum Size</span><span>Avg Price</span>" : ""}<span>Min Trade Size</span></div>
      <div class="depth-levels">${rows.length ? rows.map(level => {
        total += level.size; value += level.price * level.size;
        const repeat = level.price === previousPrice;
        if (!repeat) band++;
        previousPrice = level.price;
        const key = `${side}-${level.price}-${level.venue}`;
        return `<div class="depth-row band-${band%3}" data-key="${key}"><span>${esc(level.venue)}</span>
          <div>${btn(`depth-${side.toLowerCase()}-${level.price}${repeat ? "-" + level.venue : ""}`,money(level.price),"depth-price",
            {side:isBid?"SELL":"BUY",price:level.price},{className:"depth-price",label:`${side} ${money(level.price)}`,disabled:q.state!=="Open"})}</div>
          <span>${count(level.size)}</span>${detailed ? `<span>${count(total)}</span><span>${money(Math.round(value/total))}</span>` : ""}
          <span>${level.min_size ? count(level.min_size) : "—"}</span></div>`;
      }).join("") : '<div class="empty-line">No displayed liquidity</div>'}</div></div>`;
  }

  function depthGrid(detailed) {
    return `<div class="depth-grid ${detailed ? "detailed" : "level-two"}">${depthSide("Bid",detailed)}${depthSide("Ask",detailed)}</div>`;
  }

  function statusCell(row) {
    const display = row.status === "Held" ? ({halt:"Halted",parent:"Attached",stop:"PreSubmitted",time:"Held",
      session:"Held"})[row.held_reason] ?? "Held" : row.status;
    return `<span class="order-status status-${T.slug(row.status).toLowerCase()} reason-${esc(row.held_reason || "none")}"
      ${row.reason ? `title="${esc(row.reason)}"` : ""}
      ${row.status === "Held" ? `aria-label="Held · ${display}"` : ""}>${display}</span>`;
  }

  const pageOrder = (a,b) => a.created_at - b.created_at || a.id.localeCompare(b.id);
  const pending = () => ctx.w.orders.filter(row => row.pending_visible).sort(pageOrder);
  const boolFilter = (row, query) => query ? [row.id,row.symbol,ctx.w.symbols[row.symbol].name,row.side,row.type,row.tif,row.status,
    row.quantity,row.ref,row.origin].filter(Boolean).some(field=>String(field).toLowerCase().includes(query)) : true;

  function orderCell(row, field, value) {
    const edit = v.editor?.id === row.id ? v.editor : null;
    const label = {quantity:"Quantity",limit:"Lmt Price",stop:"Aux. Price",trail:"Trailing Amount"}[field];
    const number = field === "quantity";
    const shown = number ? count(value) : money(value);
    const id = `${row.id}-${field}`;
    if (edit?.fields[field] !== undefined) {
      return input(`edit-${id}`,edit.fields[field],{name:field,mode:number?"numeric":"decimal",label,max:number?6:10,className:"cell-input"});
    }
    if ((!row.can_update && row.status !== "Draft") || value === null && !number) return `<span class="cell-number">${shown}</span>`;
    return btn(`cell-${id}`,shown,"edit-cell",{order:row.id,field},{label:`${label} ${shown}`,className:"cell-button"});
  }

  function orderActions(row) {
    const edited = v.editor?.id === row.id;
    const controls = [];
    if (row.status==="Draft") controls.push(btn(`transmit-${row.id}`,"Transmit","transmit-row",{order:row.id},{className:"blue"}));
    else if (edited && row.can_update) controls.push(btn(`update-${row.id}`,"Update","update-row",{order:row.id},{className:"blue",disabled:!!T.readEdits?.(row).error}));
    else if (row.can_cancel) controls.push(btn(`cancel-${row.id}`,"Cancel","cancel-row",{order:row.id}));
    return controls.join("");
  }

  function editMessage(row) {
    const error = v.editor?.id === row.id ? T.readEdits?.(row).error : "";
    return error ? `<div class="row-validation" role="status">${esc(error)}</div>` : "";
  }

  function orderMenuButton(row, compact = false) {
    const title = compact ? "⋯" : row.id;
    return usable(row) ? btn(`order-menu-${row.id}`,title,"order-menu",{order:row.id},
      {className:`row-control${compact?" icon-button":""}`,label:`Order actions for ${row.id}`}) : `<span>${esc(row.id)}</span>`;
  }

  function miniOrderRow(row, scope) {
    const aux = row.type === "TRAIL" || row.type === "TRAIL LIMIT" ? "trail" : "stop";
    return `<div class="mini-row" data-key="${row.id}">
      <div>${scope === "book" && row.can_update && (row.limit || row.stop) ?
        btn(`book-move-${row.id}`,row.id,"book-move",{order:row.id},{className:v.moveOrder===row.id?"current":"",
          label:`Select ${row.id} to move`,draggable:true}) : esc(row.id)}</div>
      <div>${esc(ctx.w.account.id)}</div><div class="action-${row.side.toLowerCase()}">${row.side}</div>
      <div class="quantity-figure">${orderCell(row,"quantity",row.quantity)}${row.filled ? `<small>${count(row.filled)} filled</small>` : ""}</div>
      <div>${row.type}</div><div>${orderCell(row,"limit",row.limit)}</div><div>${orderCell(row,aux,row[aux])}</div>
      <div>${statusCell(row)}</div><div class="mini-actions">${orderActions(row)}${orderMenuButton(row,true)}</div></div>`;
  }

  const miniOrderHead = `<div class="mini-head"><span>Snapshot</span><span>Allocation</span><span>Action</span><span>Quantity</span>
       <span>Type</span><span>Lmt Price</span><span>Aux. Price</span><span>Status</span><span>Order</span></div>`;

  function miniOrders(scope, candidates = null) {
    const rows = candidates ?? pending().filter(row => row.symbol === v.symbol);
    const preferred = rows.find(row => row.id === v.selection[scope]);
    const row = preferred ?? rows.at(-1);
    const viewIndex = row ? rows.indexOf(row) : 0;
    return `<div class="mini-orders">
      ${miniOrderHead}
      ${row ? miniOrderRow(row,scope) + editMessage(row) : '<div class="mini-empty">No orders for this instrument</div>'}
      ${rows.length > 1 ? `<div class="mini-pager">${viewIndex > 0 ? btn(scope+"-order-prev","Previous order","select-order",{scope,order:rows[viewIndex-1].id}) : ""}
        <span>${viewIndex+1} of ${rows.length}</span>
        ${viewIndex+1<rows.length ? btn(scope+"-order-next","Next order","select-order",{scope,order:rows[viewIndex+1].id}) : ""}</div>` : ""}
    </div>`;
  }

  function bookContent(scope) {
    const tab = scope === "book" ? v.bookTab : v.depthTab;
    if (tab === "trades") {
      const rows = ctx.w.trades.filter(trade => trade.symbol === v.symbol && day(trade.at) === day(ctx.w.clock));
      return tradeTable(rows,scope+"-trades",3);
    }
    if (tab === "portfolio") {
      const row = position();
      return `<div class="mini-portfolio">${row?.quantity ? `<span>Position <b>${count(row.quantity)}</b></span>
        <span>Avg Price <b>${money(row.average)}</b></span><span>Market Value <b>${dollars(row.market_value)}</b></span>
        <span>Unrealized P&L <b>${dollars(row.unrealized)}</b></span>` : "No position"}</div>`;
    }
    if (tab === "log") {
      const rows = ctx.w.orders.filter(row => row.symbol === v.symbol && row.updated_at >= (v.clearLogAt ?? ctx.w.start-3600));
      return `<div class="book-log">${rows.slice(0,3).map(row => `<div>${time(row.updated_at)} &nbsp; ${esc(row.id)}
        &nbsp; ${row.side} ${count(row.quantity)} &nbsp; ${statusCell(row)}</div>`).join("") || "No order activity"}</div>`;
    }
    return miniOrders(scope);
  }

  function bookHtml(depth = false) {
    const scope = depth ? "depth" : "book";
    return `<div class="trading-window ${scope}-window">
      ${header(depth ? "Market Depth Trader" : "BookTrader · "+v.symbol+" Stock")}
      ${!depth ? bookToolbar() + ladderSettings() : ""}
      ${quotePanel()}${bookButtons()}${venueButtons()}
      ${tabs(scope,bookTabs,depth?v.depthTab:v.bookTab)}${bookContent(scope)}
      ${depth ? depthGrid(true) : ladder()}
    </div>`;
  }

  function levelTwoHtml() {
    const q = active();
    return `<div class="trading-window level2-window">${header("Level II Market Depth",
      btn("symbol-trigger",v.symbol+"  ▾","symbols",{source:"view"},{className:"symbol-trigger"}))}
      <div class="level2-quote"><span>Bid <b>${money(q.bid)}</b></span><span>Ask <b>${money(q.ask)}</b></span>
        <span>Last <b>${money(q.last)}</b></span><span>${esc(q.state)}</span></div>
      ${depthGrid(false)}
      <div class="depth-footer">Displayed sources: ${ctx.w.venues.map(esc).join(", ")}</div></div>`;
  }

  const columns = (titles, cls) => `<div class="${cls}">${titles.map(title=>`<span>${title}</span>`).join("")}</div>`;
  function accountPick(label, id) {
    return `<label class="toolbar-field"><span>${esc(label)}</span>
      ${dropdown(id,v.accountFilter,"accountFilter",label)}</label>`;
  }
  function pendingHtml() {
    const query = (v.searches.pending ?? "").toLowerCase();
    const rows = pending().filter(row=>boolFilter(row,query));
    const page = paginate("pending",rows,5);
    const rendered = page.rows.map(row=>{
      const q = ctx.w.quotes[row.symbol], pos = position(row.symbol);
      const stop = ["TRAIL","TRAIL LIMIT"].includes(row.type) ? "trail" : "stop";
      return `<div class="pending-pair" data-key=${esc(row.id)}>
        <div class="pending-top pending-grid">
          <div class="p-instrument"><strong>${esc(row.symbol)}</strong></div>
          <div>${count(q.bid_size)}</div><div>${money(q.bid)}</div><div>${money(q.ask)}</div><div>${count(q.ask_size)}</div>
          <div>${money(q.last)}</div><div class="${tone(q.change)}">${change(q.change)}</div>
          <div class="${tone(q.change)}">${q.change_pct.toFixed(2)}%</div><div class="p-pos">${count(pos?.quantity ?? 0)}</div><div></div>
        </div>
        <div class="pending-bottom pending-grid">
          <div class="p-instrument">${orderMenuButton(row)}</div>
          <div class="action-${row.side.toLowerCase()} order-action">${row.side}</div>
          <div class="qty-cell quantity-figure">${orderCell(row,"quantity",row.quantity)}
            ${row.filled ? `<small>${count(row.filled)} filled</small>` : ""}</div>
          <div>${esc(row.tif)}</div><div>${esc(row.type)}</div>
          <div>${orderCell(row,"limit",row.limit)}</div><div>${orderCell(row,stop,row[stop])}</div>
          <div class="pending-dest">${esc(row.routing)}</div><div>${statusCell(row)}
            ${row.average_fill !== null ? `<small class="fill-price">@ ${money(row.average_fill)}</small>` : ""}</div>
          <div class="pending-action">${orderActions(row)}</div>
        </div>${editMessage(row)}
      </div>`;
    }).join("");
    return `<div class="classic-window pending-window">${header("Pending (All)")}${classicTabs()}
      <div class="list-toolbar">${accountPick("Select Account","pending-account")}${page.html}
      ${btn("pending-filter","Filter","show-filter",{scope:"pending"},{pressed:v.orderFilter})}
      ${v.orderFilter ? input("pending-query",v.searches.pending ?? "",{label:"Filter orders",placeholder:"Filter orders"}) : ""}</div>
      <div class="pending-labels">
        ${columns(["Financial Instrument","Bid Size","Bid","Ask","Ask Size","Last","Change","Change %","Position","Trade Price"],"pending-grid quote-labels")}
        ${columns(["Order Key","Action","Quantity","Time in Force","Type","Lmt Price","Aux. Price","Destination","Status","Cancel"],"pending-grid order-labels")}
      </div>
      <div class="pending-list">${rendered || '<div class="empty-line">No pending orders match.</div>'}</div></div>`;
  }

  function holdingButton(row, prefix="position") {
    return btn(`${prefix}-${row.symbol}`,`${row.symbol} ▾`,"position-menu",{symbol:row.symbol},
      {className:"instrument-row",label:`Actions for ${row.symbol}`});
  }

  function watchlistHtml() {
    const query = (v.searches.watchlist ?? "").toLowerCase();
    const rows = ctx.w.watchlist.map(symbol=>({symbol,...ctx.w.symbols[symbol],...ctx.w.quotes[symbol]}))
      .filter(row => `${row.symbol} ${row.name} ${row.industry}`.toLowerCase().includes(query));
    const orderRows = sorted(rows,"watchlist",(a,b)=>ctx.w.watchlist.indexOf(a.symbol)-ctx.w.watchlist.indexOf(b.symbol));
    const page = paginate("watchlist",orderRows,9);
    const draftLines = pending().filter(row=>row.origin==="watchlist" && row.symbol===v.symbol);
    return `<div class="classic-window">${header("Watchlist")}${classicTabs()}
      <div class="list-toolbar">${input("watchlist-query",v.searches.watchlist ?? "",{placeholder:"Symbol or company",label:"Filter Watchlist"})}${page.html}</div>
      <div class="watch-grid data-head">
        ${sortButton("watchlist","symbol","Financial Instrument")}<span>Bid Size</span><span>Bid</span><span>Ask</span><span>Ask Size</span>
        ${sortButton("watchlist","last","Last")}${sortButton("watchlist","change","Change")}<span>Change %</span><span>Position</span>
      </div>
      <div class="watch-rows">${page.rows.map(row=>`<div class="watch-grid data-row" data-key="${row.symbol}">
        <div class="instrument-zone">${holdingButton(row,"watch")}<span>${esc(row.name)}</span></div>
        <div>${count(row.bid_size)}</div><div>${btn(`watch-bid-${row.symbol}`,money(row.bid),"watch-price",
          {symbol:row.symbol,side:"SELL",price:row.bid},{className:"price-action",label:`Sell at Bid ${money(row.bid)}`,disabled:row.state!=="Open"})}</div>
        <div>${btn(`watch-ask-${row.symbol}`,money(row.ask),"watch-price",
          {symbol:row.symbol,side:"BUY",price:row.ask},{className:"price-action",label:`Buy at Ask ${money(row.ask)}`,disabled:row.state!=="Open"})}</div>
        <div>${count(row.ask_size)}</div><div>${money(row.last)}</div><div class="${tone(row.change)}">${change(row.change)}</div>
        <div class="${tone(row.change)}">${row.change_pct.toFixed(2)}%</div><div>${count(position(row.symbol)?.quantity ?? 0)}</div>
      </div>${draftLines.length && v.symbol===row.symbol ? miniOrders("watchlist",draftLines) : ""}`).join("") ||
      '<div class="empty-line">No matching instruments.</div>'}</div></div>`;
  }

  function portfolioGrid(isAccount = false) {
    const scope = isAccount ? "account-portfolio" : "portfolio";
    const query = (v.searches[scope] ?? "").toLowerCase();
    const positions = sorted(Object.values(ctx.w.positions).filter(row =>
      (row.quantity || v.portfolioDisplay === "Show Zero Position Rows") &&
      `${row.symbol} ${ctx.w.symbols[row.symbol].name}`.toLowerCase().includes(query)),
      scope,(a,b)=>ctx.w.watchlist.indexOf(a.symbol)-ctx.w.watchlist.indexOf(b.symbol));
    const page = paginate(scope,positions,isAccount ? 8 : 9);
    const total = positions.reduce((a,row)=>({value:a.value+row.market_value, daily:a.daily+row.daily,
      unrealized:a.unrealized+row.unrealized}),{value:0,daily:0,unrealized:0});
    const controls = `<div class="list-toolbar">${isAccount ? "" : `<label class="toolbar-field"><span>Display Selector</span>
      ${dropdown("position-display",v.portfolioDisplay,"portfolioDisplay","Display Selector")}</label>`}
      ${input(`${scope}-query`,v.searches[scope] ?? "",{placeholder:"Filter symbol",label:"Filter Portfolio"})}
      ${page.html}</div>`;
    const headings = isAccount ? ["Contract Description","Position","Currency","Market Value","Market Price","Average Price",
      "Unrealized P&L","Realized P&L","Liquidate Last"] : ["Financial Instrument","Position","Avg Price","Mkt Val",
      "Daily P&L","Bid","Ask","Last","Unrlzd P&L"];
    const sorts = isAccount ? ["symbol","quantity","symbol","market_value","last","average","unrealized","realized","liquidate_last"] :
      ["symbol","quantity","average","market_value","daily","bid","ask","last","unrealized"];
    return `${controls}<div class="portfolio-grid data-head ${isAccount?"account-positions":""}">
      ${headings.map((name,index)=>index < 5 ? sortButton(scope,sorts[index],name) : "<span>"+name+"</span>").join("")}</div>
      ${!isAccount ? `<div class="portfolio-grid totals data-row"><div><strong>Total USD</strong></div><div></div><div></div>
      <div>${dollars(total.value)}</div><div>${dollars(total.daily)}</div><div></div><div></div><div></div><div>${dollars(total.unrealized)}</div></div>` : ""}
      <div class="portfolio-rows">${page.rows.map(row => {
        const q = ctx.w.quotes[row.symbol], stock = ctx.w.symbols[row.symbol];
        const values = isAccount ? ["USD",dollars(row.market_value),money(q.last),money(row.average),dollars(row.unrealized),
          dollars(row.realized),row.liquidate_last?"Yes":"No"] : [money(row.average),dollars(row.market_value),dollars(row.daily),
          money(q.bid),money(q.ask),money(q.last),dollars(row.unrealized)];
        const tones = isAccount ? ["","","","",tone(row.unrealized),tone(row.realized),""] : ["","",tone(row.daily),"","","",tone(row.unrealized)];
        return `<div class="portfolio-grid data-row ${isAccount?"account-positions":""}" data-key="${row.symbol}">
          <div class="instrument-zone">${holdingButton(row,isAccount?"account-position":"position")}${isAccount ? `<span>${esc(stock.name)}</span>` : ""}</div>
          <div class="${tone(row.quantity)}">${count(row.quantity)}</div>
          ${values.map((value,index)=>`<div class="${tones[index]}">${esc(value)}</div>`).join("")}</div>`;
      }).join("") || '<div class="empty-line">No matching positions.</div>'}</div>`;
  }

  function portfolioHtml() {
    const drafted = pending().filter(row => row.origin === "portfolio_close" && row.symbol === v.symbol);
    return `<div class="classic-window portfolio-window">${header("Portfolio")}${classicTabs()}
      ${portfolioGrid()}${drafted.length ? miniOrders("portfolio",drafted) : ""}</div>`;
  }

  function tradePeriod(row, period) {
    if (period === "Today") return day(row.at) === day(ctx.w.clock);
    if (period === "Yesterday") return day(row.at) === day(ctx.w.clock) - 1;
    return period === "ALL" || day(row.at) >= day(ctx.w.clock) - 6;
  }

  function tradeTable(rows, scope, size=9, worldTotal=null) {
    const rendered = sorted(rows,scope,(a,b)=>b.at-a.at || b.id.localeCompare(a.id));
    const page = paginate(scope,rendered,size);
    return `<div class="trade-table">
      <div class="trades-grid data-head">
        <span>Action</span>${sortButton(scope,"quantity","Quantity")}${sortButton(scope,"symbol","Fin Instrument")}
        ${sortButton(scope,"price","Price")}<span>Crrncy</span><span>Exch.</span>${sortButton(scope,"at","Time")}
        <span>Order Ref.</span><span>Commission</span>
      </div>
      ${page.rows.map(row=>`<div class="trades-grid data-row" data-key="${row.id}">
        <div class="action-${row.side.toLowerCase()}">${row.side==="BUY"?"BOT":"SLD"}</div>
        <div>${count(row.quantity)}</div><div>${esc(row.symbol)}</div><div>${money(row.price)}</div><div>USD</div>
        <div>${esc(row.venue)}</div><div>${day(row.at) === day(ctx.w.clock) ? "" : `<small>${date(row.at).slice(5)} </small>`}${time(row.at)}</div>
        <div>${esc(row.ref || "—")}</div><div>${money(row.commission)}</div></div>`).join("") || '<div class="empty-line">No executions match.</div>'}
      <div class="table-footer"><span>${v.sort[scope] ? `${{symbol:"Instrument", at:"Time", quantity:"Quantity",price:"Price"}[v.sort[scope].field]}
        ( ${v.sort[scope].dir>0?"Ascending":"Descending"})` : "Time (Descending)"}
        ${worldTotal && worldTotal > rows.length ? ` · ${count(rows.length)} recent executions shown of ${count(worldTotal)}` : ""}</span>${page.html}</div></div>`;
  }

  function tradeSummary(rows, scope) {
    const groups = new Map();
    for (const row of rows) {
      const group = groups.get(row.symbol) || {symbol:row.symbol, buy:0, sell:0, commissions:0, bought:0, sold:0};
      if (row.side === "BUY") { group.buy += row.quantity; group.bought += row.quantity * row.price; }
      else { group.sell += row.quantity; group.sold += row.quantity * row.price; }
      group.commissions += row.commission;
      groups.set(row.symbol,group);
    }
    const page = paginate(scope,sorted([...groups.values()],scope,(a,b)=>a.symbol.localeCompare(b.symbol)),8);
    return `<div class="summary-grid data-head">
      ${sortButton(scope,"symbol","Financial Instrument")}${sortButton(scope,"buy","Bought")}${sortButton(scope,"sell","Sold")}
      <span>Avg Buy Price</span><span>Avg Sell Price</span><span>Commissions</span></div>
      ${page.rows.map(row => `<div class="summary-grid data-row" data-key="${row.symbol}">
      <div>${esc(row.symbol)}</div><div>${count(row.buy)}</div><div>${count(row.sell)}</div>
      <div>${row.buy ? money(row.bought/row.buy) : "—"}</div><div>${row.sell ? money(row.sold/row.sell) : "—"}</div>
      <div>${money(row.commissions)}</div></div>`).join("") || '<div class="empty-line">No executions match.</div>'}
      <div class="table-footer">${page.html}</div>`;
  }

  function tradesHtml() {
    const query = (v.searches.trades ?? "").toLowerCase();
    const rows = ctx.w.trades.filter(row=>tradePeriod(row,v.tradePeriod) &&
      `${row.symbol} ${ctx.w.symbols[row.symbol].name}`.toLowerCase().includes(query));
    return `<div class="classic-window trades-window">${header("Trades")}
      <div class="list-toolbar trade-filters">${accountPick("Account Filter","trades-account")}
        <label class="toolbar-field"><span>Show trades for</span>${dropdown("trade-period",v.tradePeriod,"period","Show trades for")}</label></div>
      <div class="trade-tabs-line">${tabs("trade",[["trades","Trades"],["summary","Summary"]],v.tradeTab)}
        ${input("trades-query",v.searches.trades ?? "",{placeholder:"Enter symbol filter",label:"Enter symbol filter"})}</div>
      ${v.tradeTab === "summary" ? tradeSummary(rows,"history-summary") : tradeTable(rows,"history",10,!query && v.tradePeriod==="Last 7 Days" ? ctx.w.trade_count : null)}
    </div>`;
  }

  function activity() {
    const tab = v.activityTab;
    const query = (v.searches.activity ?? "").toLowerCase();
    const contents = tab === "orders" ? activityOrders(query) :
      (tab === "summary" ? tradeSummary(ctx.w.trades.filter(row=>tradePeriod(row,v.activityTime)),"activity-summary") :
        tradeTable(ctx.w.trades.filter(row=>tradePeriod(row,v.activityTime)),"activity-trades",5));
    return `<section class="activity tile">
      <div class="activity-bar"><h2>Activity</h2>${tabs("activity",[["orders","Orders"],["trades","Trades"],["summary","Summary"]],tab)}
      <div class="activity-filters">${tab==="orders"?dropdown("activity-status",v.activityStatus,"activityStatus","Order status"):""}
        ${dropdown("activity-account",v.accountFilter,"accountFilter","Account")}
        ${dropdown("activity-time",v.activityTime,"activityTime","Time filter")}</div></div>
      ${tab==="orders" ? `<div class="activity-query">${input("activity-query",v.searches.activity ?? "",
        {placeholder:"Filter orders",label:"Filter orders"})}</div>` : ""}${contents}</section>`;
  }

  function activityOrders(query) {
    const rows = sorted(ctx.w.orders.filter(row=>tradePeriod({at:row.updated_at},v.activityTime) &&
      (v.activityStatus==="All" || (v.activityStatus==="Live" ? row.pending_visible : !row.pending_visible)) &&
      boolFilter(row,query)),"activity-orders",newestFirst);
    const page = paginate("activity-orders",rows,5);
    return `<div class="activity-grid data-head">
        ${sortButton("activity-orders","symbol","Financial Instrument")}<span>Key</span><span>Allocation</span><span>Actn</span>
        <span>Type</span><span>Details</span>${sortButton("activity-orders","quantity","Quantity")}<span>Aux. Px</span><span>Fill Px</span></div>
      ${page.rows.map(row=>`<div class="activity-grid data-row" data-key="${row.id}">
        <div>${esc(row.symbol)}</div><div>${orderMenuButton(row)}</div><div>${esc(ctx.w.account.id)}</div>
        <div class="action-${row.side.toLowerCase()}">${row.side}</div><div>${row.type}</div>
        <div>${statusCell(row)}</div><div>${count(row.quantity)}${row.filled?`<small>${count(row.filled)} filled</small>`:""}</div>
        <div>${money(row.active_stop)}</div><div>${money(row.average_fill)}</div></div>`).join("") || '<div class="empty-line">No orders match.</div>'}
      <div class="table-footer">${v.activityStatus==="All" && !query && v.activityTime==="ALL" && ctx.w.order_count > rows.length
        ? `<span>${count(rows.length)} recent orders shown of ${count(ctx.w.order_count)}</span>` : ""}${page.html}</div>`;
  }

  function mosaicHtml() {
    return `<div class="mosaic-window"><section class="order-entry tile"><div class="tile-heading"><h1>Order Entry</h1></div>
      ${renderOrderForm(v.entry,"mosaic")}</section>${activity()}</div>`;
  }

  function accountSection(key, title, rows) {
    const collapsed = v.collapsed.has(key);
    return `<section class="account-section">
      <div class="account-section-title">${btn(`account-section-${key}`,`${collapsed ? "+" : "−"}  ${title}`,
        "account-section",{value:key},{expanded:!collapsed})}<i></i></div>
      ${collapsed ? "" : rows}</section>`;
  }

  function accountValues(entries) {
    return `<div class="account-grid data-head"><span>Parameter</span><span>Total</span><span>US Securities</span><span>US Commodities</span></div>
      ${entries.map(([title,value,color=""])=>`<div class="account-grid data-row ${color}"><div>${esc(title)}</div>
        <div>${dollars(value)} USD</div><div>${dollars(value)} USD</div><div>$0.00 USD</div></div>`).join("")}`;
  }

  function accountHtml() {
    const a = ctx.w.account;
    return `<div class="classic-window account-window">${header("Account",
      `<span class="account-caption">${esc(a.id)} · USD Margin</span><span class="margin-label state-${a.status.toLowerCase()}">${a.status}</span>`)}
      <div class="account-content" id="account-content">
      ${accountSection("balances","Balances",accountValues([["Net Liquidation Value",a.equity],["Equity with Loan Value",a.equity],
        ["Previous Day Equity with Loan Value",a.opening_equity],["Securities Gross Position Value",a.gross],["Cash",a.cash]]))}
      ${accountSection("margin","Margin Requirements",accountValues([
        ["Current Initial Margin",a.initial],["Predicted Post-Expiry Margin @ Open",0],["Current Maintenance Margin",a.maintenance],
        ["Projected Look Ahead Initial Margin",a.initial],["Projected Look Ahead Maintenance Margin",a.maintenance],
        ["Projected Overnight Initial Margin",a.initial],["Projected Overnight Maintenance Margin",a.maintenance]]))}
      ${accountSection("available","Available for Trading",accountValues([
        ["Current Available Funds",a.available],["Current Excess Liquidity",a.excess,"state-"+a.status.toLowerCase()],
        ["Buying Power",a.buying_power],["Look Ahead Available Funds",a.available],["Look Ahead Excess Liquidity",a.excess],
        ["Overnight Available Funds",a.available],["Overnight Excess Liquidity",a.excess]]))}
      ${accountSection("portfolio","Portfolio",portfolioGrid(true))}</div></div>`;
  }

  function viewHtml() {
    return ({
      book:() => bookHtml(), depth:() => bookHtml(true), level2:levelTwoHtml, pending:pendingHtml,
      portfolio:portfolioHtml, watchlist:watchlistHtml, trades:tradesHtml, account:accountHtml, mosaic:mosaicHtml,
    })[v.page]();
  }
  Object.assign(T,{anchorHtml,footerHtml,viewHtml});
})();
