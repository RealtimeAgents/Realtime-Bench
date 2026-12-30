(() => {
  const T = window.Tick;
  const {ctx, $, priceField, shares, cents, position, order,
    active, item, selectedCenter, newEntry, entryForOrder, readEntry, orderChanges,
    bracketValues, write, anchorHtml, footerHtml, viewHtml, menuHtml, modalHtml} = T;
  const v = ctx.v;
  let feedbackTimer = null;
  let inFlight = false;
  let ladderScrollNeeded = true;

  function render() {
    if (!ctx.w || !v.page) return;
    write("anchor",anchorHtml());
    write("window",viewHtml());
    write("footer",footerHtml());
    write("overlay",modalHtml());
    write("menus",v.modal ? "" : menuHtml());
    $("workspace").inert = v.ended || Boolean(v.modal);
    $("session-end").hidden = !v.ended;
    const notice = ctx.w.announcement;
    $("bulletin").hidden = v.ended || !notice;
    $("bulletin").textContent = notice;
    $("bulletin").dataset.state = ctx.w.account.notice === notice ? ctx.w.account.status.toLowerCase() : "market";
    alignMenu();
    if (ladderScrollNeeded && $("ladder-levels")) {
      const list = $("ladder-levels");
      const row = list.querySelector(`[data-ladder-price="${v.center}"]`);
      if (row) {
        const y = row.getBoundingClientRect().top - list.getBoundingClientRect().top + list.scrollTop;
        list.scrollTop = y - Math.floor((list.clientHeight - row.offsetHeight) / (2 * row.offsetHeight)) * row.offsetHeight;
      }
      ladderScrollNeeded = false;
    }
  }

  function onState(state) {
    ctx.w = state.world;
    v.ended = state.phase !== "active" || state.can_act === false;
    if (!v.page) {
      v.collapsed.add("balances");
      v.page = ctx.w.open_view;
      v.layout = v.page === "mosaic" ? "mosaic" : "classic";
      setSymbol(ctx.w.active_symbol);
    }
    if (v.ended) {
      v.menu = null;
      v.modal = null;
      $("session-end").textContent = state.phase === "resolved" ? "Session over · Completed" : "Session over · Trading closed";
    }
    render();
  }

  const runtime = new RealtimeRuntime({
    scenario: window.__taskBootstrap.v0, episode: window.__taskBootstrap.v1, onState, pollMs: 800,
  }).start();
  const STALE_MESSAGE = "The workstation state has changed. Refreshing order data.";
  window.addEventListener("pagehide", () => runtime.stop());

  function feedback(text) {
    clearTimeout(feedbackTimer);
    $("feedback").textContent = text;
    $("feedback").hidden = !text;
    if (text) feedbackTimer = setTimeout(() => {
      $("feedback").hidden = true;
    },6500);
  }

  async function send(command, onSuccess = null) {
    if (inFlight || v.ended) return;
    inFlight = true;
    const id = runtime.newCommandId();
    try {
      let answer = await runtime.command(command,id);
      for (let tries = 0; tries < 2 && answer?.ok === false && answer.error === STALE_MESSAGE; tries++) {
        document.querySelector("#rt-toasts .rt-toast:last-child")?.remove();
        await runtime.poll();
        answer = await runtime.command(command,id);
      }
      if (answer?.ok) {
        feedback("");
        onSuccess?.();
      } else if (answer?.error) {
        feedback(answer.error);
      }
    } catch {
      feedback("Unable to send the order request. Check the connection and try again.");
    } finally {
      inFlight = false;
      render();
    }
  }

  function setSymbol(symbol, source = "view") {
    if (!ctx.w.symbols[symbol]) return;
    const changed = v.symbol !== symbol;
    v.symbol = symbol;
    if (changed) {
      v.center = selectedCenter();
      ladderScrollNeeded = true;
      v.size = String(item().default_size);
      v.moveOrder = null;
      v.editor = null;
      v.selection.book = null;
      v.selection.depth = null;
    }
    if (!v.entry || changed) v.entry = newEntry(symbol);
    if (source === "entry" && v.modal?.type === "ticket" && !v.modal.entry.id) {
      v.modal.entry = newEntry(symbol,{side:v.modal.entry.side});
    }
  }

  function navigate(view) {
    v.menu = null;
    v.modal = null;
    if (v.page !== view) {
      $("window").scrollTop = 0;
      ladderScrollNeeded = true;
      v.editor = null;
      v.moveOrder = null;
    }
    v.page = view;
    if (view === "mosaic") v.layout = "mosaic";
    else if (["pending","watchlist","portfolio"].includes(view)) v.layout = "classic";
    render();
  }

  function alignMenu() {
    if (!v.menu) return;
    const menu = $("menu-pop");
    if (!menu) return;
    const rect = v.menu.rect;
    const sub = v.menu.sub ? 390 : 0;
    const width = menu.offsetWidth;
    const left = Math.min(Math.max(12,rect.left), Math.max(12,innerWidth-width-sub-20));
    const desired = v.menu.kind === "position" || v.menu.kind === "order" ? rect.top + 2 : rect.bottom + 3;
    const menuHeight = Math.max(menu.offsetHeight, menu.querySelector(".submenu")?.offsetHeight ?? 0);
    const top = Math.max(12,Math.min(desired,innerHeight-menuHeight-18));
    menu.style.left = left+"px";
    menu.style.top = top+"px";
  }

  function toggleMenu(anchor, menu, {right = false, x, y} = {}) {
    if (!right && v.menu?.anchor === anchor) {
      v.menu = null;
    } else {
      const box = anchor.getBoundingClientRect();
      v.menu = {...menu, anchor, rect: right ? {left:x,top:y,bottom:y} : {left:box.left,top:box.top,bottom:box.bottom}};
      if (menu.kind === "symbols") v.pages.symbols = 0;
    }
    render();
    if (v.menu?.kind === "symbols") $("symbol-search")?.focus({preventScroll:true});
  }

  function dialog(next) {
    v.menu = null;
    v.modal = next;
    render();
    if (next) $("dialog-close")?.focus({preventScroll:true});
  }

  function currentEntry() {
    return v.modal?.type === "ticket" ? v.modal.entry : v.entry;
  }

  function openTicket(values = {}, symbol = v.symbol) {
    dialog({type:"ticket",entry:newEntry(symbol,values)});
  }

  function entryCommand(entry, form, draft = false) {
    const row = entry.id && order(entry.id);
    if (!row) return {operation:draft?"stage_order":"place_order",...form};
    const changes = orderChanges(form,row);
    if (row.status === "Draft") return {operation:"transmit_order",order:row.id,...(Object.keys(changes).length ? {changes} : {})};
    return {operation:"modify_order",order:row.id,changes};
  }

  function entrySubmit(draft) {
    const entry = currentEntry(), {form,errors} = readEntry(entry);
    if (errors.length) return;
    const command = entryCommand(entry,form,draft);
    send(command,() => {
      if (v.modal) dialog(null);
      else v.entry = newEntry(v.symbol,{side:entry.side,type:entry.type});
    });
  }

  function openMargin(fromOrder = false) {
    const row = fromOrder && order(v.menu.order);
    const entry = row ? entryForOrder(row) : currentEntry();
    const {form,errors} = readEntry(entry);
    if (errors.length && !row) { feedback(errors[0]); return; }
    const returnTo = v.modal;
    dialog({type:"margin-preview",spec:form,returnTo,
      command: !row || row.status === "Draft" ? entryCommand(entry,form) : null});
  }

  function readEdits(row) {
    const fields = v.editor?.id === row.id ? v.editor.fields : {};
    const changes = {};
    let error = "";
    for (const [key,value] of Object.entries(fields)) {
      const number = key === "quantity" ? shares(value) : cents(value);
      if (!number || key === "quantity" && number <= row.filled || key !== "quantity" && number > 10000000) {
        error = key === "quantity" ? "Quantity must exceed the shares already filled." : "Enter a valid price.";
      } else if (number !== row[key]) {
        changes[key] = number;
      }
    }
    const mark = ctx.w.quotes[row.symbol].last;
    if (!error && changes.stop !== undefined && (row.side==="BUY" ? changes.stop<=mark : changes.stop>=mark)) {
      error = "The stop must remain on the correct side of Last.";
    }
    if (!error && row.type==="STP LMT") {
      const stop=changes.stop ?? row.stop, limit=changes.limit ?? row.limit;
      if (row.side==="BUY" ? limit<stop : limit>stop) error = "The limit must allow execution beyond the stop election price.";
    }
    return {changes,error};
  }
  T.readEdits = readEdits;

  function openCell(id, field) {
    const row = order(id);
    if (!row) return;
    if (v.editor?.id !== id) v.editor = {id,fields:{}};
    if (v.editor.fields[field] === undefined) v.editor.fields[field] = field === "quantity" ? String(row.quantity) : priceField(row[field]);
    render();
    const el = $(`edit-${id}-${field}`);
    el?.focus({preventScroll:true});
    el?.select();
  }

  function sendEdited(id, draft) {
    const row = order(id);
    if (!row) return;
    const {changes,error} = readEdits(row);
    if (error) {feedback(error);return;}
    if (!draft && !Object.keys(changes).length) {
      v.editor = null; render(); return;
    }
    send({operation:draft?"transmit_order":"modify_order",order:id,
      ...(Object.keys(changes).length ? {changes} : {})},() => {v.editor = null;});
  }

  function quickOrder(symbol, side, price, source) {
    if (source === "level2") {
      setSymbol(symbol);
      v.entry = newEntry(symbol,{side,limit:priceField(price)});
      navigate("mosaic");
      return;
    }
    const quantity = ctx.w.symbols[symbol].default_size;
    send({operation:"stage_order",symbol,side,quantity,type:"LMT",tif:"DAY",limit:price,source}, () => {
      setSymbol(symbol);
      v.selection[source] = null;
      if (source === "depth") v.depthTab = "orders";
    });
  }

  function ladderClick(side, price, {stop = false, move = null} = {}) {
    const q = active();
    if (q.state !== "Open") return;
    const atPrice = ctx.w.orders.find(r=>r.symbol===v.symbol && r.side===side && (r.active_stop ?? r.limit)===price && r.can_cancel);
    const sameSide = ctx.w.orders.find(r=>r.symbol===v.symbol && r.side===side && r.can_update && (r.stop || r.limit));
    if (!move && !v.moveOrder && v.orderControl === "Cancel order" && atPrice) {
      send({operation:"cancel_order",order:atPrice.id});
      return;
    }
    const record = order(move ?? v.moveOrder ?? (v.orderControl === "Move existing order" ? sameSide?.id : null));
    if (record && record.side !== side) {
      feedback("Select a price on the same side as the open order.");
      return;
    }
    if (record && !record.can_update) {
      v.moveOrder = null;
      feedback("The selected order is no longer available to move.");
      return;
    }
    if (record && (record.type === "TRAIL" || record.type === "TRAIL LIMIT")) {
      feedback("Use the order's Aux. Price field to change the trailing amount.");
      return;
    }
    const kind = record?.type ?? (v.bookType === "None" ? (stop ? "STP" : "LMT") : v.bookType === "T LMT" ? "LMT" : v.bookType);
    const quantity = record?.quantity ?? shares(v.size);
    if (!quantity) {
      feedback("Default Size must be a whole number from 1 to 100,000.");
      return;
    }
    const limit = kind === "STP LMT"
      ? price + (record?.limit && record?.stop ? record.limit-record.stop : side === "BUY" ? 2 : -2)
      : null;
    const model = {type:"ladder", side, price, kind, symbol:v.symbol, order:record?.id ?? null,
      quantity:String(quantity),limit:priceField(limit),skip:false};
    if ((v.armed || !v.confirm) && !record && kind!=="STP LMT") submitLadder(model);
    else dialog(model);
  }

  function submitLadder(modal) {
    const quantity = shares(modal.quantity);
    if (!quantity) return;
    let command;
    if (modal.order) {
      const row = order(modal.order);
      if (!row?.can_update || quantity<=row.filled) {feedback("The selected order has changed.");return;}
      const changes = {};
      const field = modal.kind === "LMT" ? "limit" : "stop";
      if (modal.price !== row[field]) changes[field] = modal.price;
      if (modal.kind === "STP LMT" && cents(modal.limit) !== row.limit) changes.limit = cents(modal.limit);
      if (quantity !== row.quantity) changes.quantity = quantity;
      if (!Object.keys(changes).length) {dialog(null);v.moveOrder=null;return;}
      command = {operation:"modify_order",order:row.id,changes,via:"ladder"};
    } else {
      command = {operation:"ladder_order",symbol:modal.symbol,side:modal.side,type:modal.kind,quantity,price:modal.price};
      if (modal.kind === "STP LMT") command.limit = cents(modal.limit);
    }
    send(command,() => {
      if (modal.skip) v.confirm = false;
      v.moveOrder = null;
      if (v.modal) dialog(null);
    });
  }

  function startBracket(symbol, id = null) {
    dialog({type:id?"attach":"exit",symbol,order:id,quantity:String(Math.abs(position(symbol)?.quantity ?? 0)),profit:"",stop:"",review:false});
  }

  function submitBracket() {
    const modal = v.modal;
    const {quantity,profit,stop,error} = bracketValues(modal);
    if (error) return;
    const instruction = modal.order
      ? {operation:"attach_bracket",order:modal.order,profit,stop}
      : {operation:"exit_bracket",symbol:modal.symbol,quantity,profit,stop};
    send(instruction,() => dialog(null));
  }

  function closePosition(reverse) {
    if (!position()?.quantity) return;
    if (v.buttonArmed) {
      send({operation:"close_position",symbol:v.symbol,...(reverse ? {reverse:true} : {})});
    } else {
      dialog({type:"close-position",symbol:v.symbol,reverse,percent:"100"});
    }
  }

  function closePercent(symbol, value) {
    v.menu = null;
    if (value === "custom") dialog({type:"custom-close",symbol,percent:""});
    else send({operation:"stage_close",symbol,percent:Number(value)},() => {v.selection.portfolio=null;});
    render();
  }

  function submitClose() {
    const modal = v.modal, percent = shares(modal.percent,100);
    if (!percent) return;
    if (modal.type === "close-position") {
      send({operation:"close_position",symbol:modal.symbol,...(modal.reverse ? {reverse:true} : {})},() => dialog(null));
    } else if (modal.type === "custom-close") {
      send({operation:"stage_close",symbol:modal.symbol,percent},() => {v.selection.portfolio=null;dialog(null);});
    } else {
      send({operation:"close_positions",percent,type:modal.kind},() => dialog(null));
    }
  }

  function focusOrSelectOrder(id) {
    const row = order(id);
    if (!row?.can_update) return;
    v.moveOrder = v.moveOrder === id ? null : id;
    if (v.moveOrder) {
      const price = row.active_stop ?? row.limit;
      if (price && Math.abs(v.center - price) > 68) {
        v.center = price;
        ladderScrollNeeded = true;
      }
    }
    render();
  }

  function chooseOption(group,value) {
    if (group === "type" || group === "tif") {
      const entry = currentEntry();
      if (group==="type" && !["LMT","MKT"].includes(value) && ["IOC","FOK"].includes(entry.tif)) entry.tif = "DAY";
      entry[group] = value;
    } else if (group === "closeType") v.modal.kind = value;
    else if (group === "center") {v.centerOn = value;v.center = selectedCenter();ladderScrollNeeded=true;}
    else if (group === "period") {v.tradePeriod = value;v.pages.history = v.pages["history-summary"] = 0;}
    else if (group === "activityStatus" || group === "activityTime") {v[group] = value;v.pages["activity-orders"]=0;}
    else v[group] = value;
    v.menu = null;
    render();
  }

  const click = {
    "navigate": d => navigate(d.view),
    "layout": d => {v.layout=d.layout;navigate(d.layout==="mosaic"?"mosaic":"portfolio");},
    "ticket": () => openTicket(),
    "menu": (d,el) => toggleMenu(el,{kind:d.kind}),
    "symbols": (d,el) => toggleMenu(el,{kind:"symbols",source:d.source,query:""}),
    "options": (d,el) => toggleMenu(el,{kind:"options",group:d.group}),
    "choose-option": d => chooseOption(d.group,d.value),
    "choose-symbol": d => {setSymbol(d.symbol,v.menu?.source);v.menu=null;render();},
    "menu-sub": d => {v.menu.sub = v.menu.sub===d.value ? null : d.value;render();},
    "position-menu": (d,el) => {setSymbol(d.symbol);toggleMenu(el,{kind:"position",symbol:d.symbol});},
    "order-menu": (d,el) => toggleMenu(el,{kind:"order",order:d.order}),
    "open-order-ticket": () => dialog({type:"ticket",entry:entryForOrder(order(v.menu.order))}),
    "order-margin": () => openMargin(true),
    "entry-margin": () => openMargin(),
    "preview-back": () => dialog(v.modal.returnTo),
    "send-preview": () => send(v.modal.command,() => dialog(null)),
    "position-ticket": d => openTicket({side:d.side},v.menu.symbol),
    "position-entry": () => {setSymbol(v.menu.symbol);navigate("mosaic");},
    "stage-percent": d => closePercent(v.menu.symbol,d.value),
    "close-all": d => dialog({type:"close-all",percent:d.value==="custom"?"":d.value,kind:"LMT"}),
    "send-close": () => submitClose(),
    "open-exit": () => startBracket(v.menu.symbol),
    "open-attach": () => {const row=order(v.menu.order);if (row) startBracket(row.symbol,row.id);},
    "preview-bracket": () => {v.modal.review=true;render();},
    "bracket-back": () => {v.modal.review=false;render();},
    "send-bracket": () => submitBracket(),
    "liquidate-last": () => {
      const symbol=v.menu.symbol;
      send({operation:"set_liquidate_last",symbol,enabled:!position(symbol)?.liquidate_last},() => {v.menu=null;});
    },
    "tab": d => {
      v[`${d.group}Tab`] = d.value;
      v.menu=null;
      v.editor=null;
      if (d.group === "book" || d.group === "depth") v.moveOrder=null;
      render();
    },
    "sort": d => {
      const old=v.sort[d.scope];v.sort[d.scope]={field:d.field,dir:old?.field===d.field?-old.dir:1,values:new Map()};v.pages[d.scope]=0;render();
    },
    "page": d => {v.pages[d.scope]=Number(d.index);render();},
    "venue": d => {v.filters.has(d.value)?v.filters.delete(d.value):v.filters.add(d.value);render();},
    "show-filter": () => {v.orderFilter=!v.orderFilter;if (!v.orderFilter) {v.searches.pending="";v.pages.pending=0;}render();},
    "account-section": d => {v.collapsed.has(d.value)?v.collapsed.delete(d.value):v.collapsed.add(d.value);render();},
    "book-type": d => {v.bookType=d.value;render();},
    "recenter": () => {v.center=selectedCenter();ladderScrollNeeded=true;render();},
    "clear-log": () => {v.clearLogAt=ctx.w.clock;v.bookTab="log";render();},
    "configure": () => dialog({type:"configure"}),
    "hotkeys": () => dialog({type:"hotkeys"}),
    "book-move": d => focusOrSelectOrder(d.order),
    "select-order": d => {v.selection[d.scope]=d.order;v.moveOrder=null;render();},
    "ladder": d => ladderClick(d.side,Number(d.price)),
    "depth-price": d => quickOrder(v.symbol,d.side,Number(d.price),v.page),
    "watch-price": d => quickOrder(d.symbol,d.side,Number(d.price),"watchlist"),
    "close-position": d => closePosition(d.reverse==="true"),
    "cancel-contract": () => send({operation:"cancel_contract",symbol:v.symbol}),
    "cancel-all": () => send({operation:"cancel_all"},() => {v.menu=null;}),
    "cancel-row": d => send({operation:"cancel_order",order:d.order},() => {v.editor=null;}),
    "cancel-menu-order": () => send({operation:"cancel_order",order:v.menu.order},() => {v.menu=null;v.editor=null;}),
    "discard-order": () => send({operation:"discard_order",order:v.menu.order},() => {v.menu=null;v.editor=null;}),
    "discard-edits": () => {v.editor=null;v.menu=null;render();},
    "edit-cell": d => openCell(d.order,d.field),
    "transmit-row": d => sendEdited(d.order,true),
    "update-row": d => sendEdited(d.order,false),
    "entry-side": d => {currentEntry().side=d.value;render();},
    "entry-position": () => {const q=position(v.symbol)?.quantity;if (q) {currentEntry().quantity=String(Math.abs(q));render();}},
    "entry-advanced": () => {currentEntry().advanced=!currentEntry().advanced;render();},
    "wand": d => {
      const q=active();
      currentEntry().limit=priceField(d.value==="Bid"?q.bid:d.value==="Ask"?q.ask:T.median(q));render();
    },
    "save-entry": () => entrySubmit(true),
    "send-entry": () => entrySubmit(false),
    "size-multiplier": d => {const q=shares(v.modal.quantity);if (q) v.modal.quantity=String(Math.min(100000,Math.max(1,Math.floor(q*Number(d.factor)))));render();},
    "confirm-ticket": () => {
      const m=v.modal;
      const row=m.order && order(m.order);
      const entry=row ? entryForOrder(row) : newEntry(m.symbol,{side:m.side});
      entry.type=m.kind;entry.quantity=m.quantity;
      if (m.kind==="LMT") entry.limit=priceField(m.price);
      else {entry.stop=priceField(m.price);if (m.kind==="STP LMT") entry.limit=m.limit;}
      dialog({type:"ticket",entry});
    },
    "send-ladder": () => submitLadder(v.modal),
    "close-modal": () => dialog(null),
  };

  document.addEventListener("click", event => {
    if (!ctx.w || v.ended) return;
    const target = event.target.closest("[data-act]");
    if (target?.dataset.act === "close-on-backdrop") {
      if (event.target === target) dialog(null);
      return;
    }
    if (v.menu && !target?.closest("#menu-pop") && target !== v.menu.anchor) {
      v.menu = null;
      render();
    }
    if (target && !target.disabled) click[target.dataset.act]?.(target.dataset,target);
  });
  document.addEventListener("contextmenu", event => {
    if (v.ended || !ctx.w) return;
    const target = event.target.closest("[data-act]");
    const orderRow = event.target.closest(".pending-pair, .activity-grid.data-row, .mini-row");
    const holdingRow = event.target.closest(".portfolio-grid.data-row[data-key], .watch-grid.data-row[data-key]");
    if (target?.dataset.act === "ladder") {
      event.preventDefault();
      ladderClick(target.dataset.side,Number(target.dataset.price),{stop:true});
      return;
    }
    const orderId = target?.dataset.order ?? orderRow?.dataset.key;
    const symbol = target?.dataset.symbol ?? holdingRow?.dataset.key;
    const menu = orderId ? {kind:"order",order:orderId} : symbol ? {kind:"position",symbol} : null;
    if (menu) {
      event.preventDefault();
      if (menu.kind === "position") setSymbol(symbol);
      toggleMenu(target ?? orderRow ?? holdingRow,menu,{right:true,x:event.clientX,y:event.clientY});
    }
  });

  document.addEventListener("input", event => {
    if (!ctx.w || v.ended) return;
    const {id,name,value,checked} = event.target;
    if (id === "book-size") v.size=value;
    else if (id === "book-armed") v.armed=checked;
    else if (id === "book-buttons-armed") v.buttonArmed=checked;
    else if (id === "symbol-search" && v.menu?.kind==="symbols") {v.menu.query=value;v.pages.symbols=0;}
    else if (id.endsWith("-query")) {
      const scope=id.slice(0,-6);
      v.searches[scope]=value;v.pages[scope]=0;
      if (scope==="trades") v.pages.history=v.pages["history-summary"]=0;
      if (scope==="activity") v.pages["activity-orders"]=0;
    }
    else if (id.startsWith("edit-") && v.editor) v.editor.fields[name]=value;
    else if (id.startsWith("entry-") || id.startsWith("mosaic-")) currentEntry()[name]=value;
    else if (id.startsWith("bracket-") || id.startsWith("close-") || id.startsWith("confirm-")) {
      if (v.modal) v.modal[name]=id==="confirm-skip" ? checked : value;
    }
    else if (id.startsWith("configure-")) v[name]=checked;
    render();
  });

  document.addEventListener("keydown", event => {
    if (!ctx.w || v.ended) return;
    if (event.key === "Escape") {
      if (v.menu) {v.menu=null;render();}
      else if (v.modal) dialog(null);
      else if (v.moveOrder || v.editor) {v.moveOrder=null;v.editor=null;render();}
      return;
    }
    if (event.key === "Enter" && event.target.id === "symbol-search") {
      const first = document.querySelector("[id^=symbol-item-]");
      first?.click();return;
    }
    if (v.page !== "book" || v.modal || v.menu || event.target.matches("input,textarea") || !event.shiftKey || event.ctrlKey || event.metaKey) return;
    const key = event.key.toLowerCase();
    if (!["b","s","c","r","x"].includes(key)) return;
    event.preventDefault();
    if (key === "b" || key === "s") ladderClick(key==="b"?"BUY":"SELL",key==="b"?active().ask:active().bid);
    if (key === "c") closePosition(false);
    if (key === "r") click.recenter();
    if (key === "x") click["cancel-contract"]();
  });
  document.addEventListener("dragstart", event => {
    const el=event.target.closest("[data-act=book-move]");
    if (!el) return;
    v.dragging=el.dataset.order;
    event.dataTransfer.setData("text/plain",v.dragging);
    event.dataTransfer.effectAllowed="move";
  });
  document.addEventListener("dragend",()=>{v.dragging=null;});
  document.addEventListener("dragover",event=>{
    if (v.dragging && event.target.closest("[data-act=ladder]")) event.preventDefault();
  });
  document.addEventListener("drop",event=>{
    const el=event.target.closest("[data-act=ladder]");
    if (!v.dragging || !el) return;
    event.preventDefault();
    ladderClick(el.dataset.side,Number(el.dataset.price),{move:v.dragging});
    v.dragging=null;
  });
})();
