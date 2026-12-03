import { pendingCisco } from "./provisioning.js";
const ns = "http://www.w3.org/2000/svg";
const roleNames = {core:"Núcleo", access:"Acesso", router:"Roteador", switch:"Switch"};
const knownTypes = {
  ethernet:"Et", eth:"Et", et:"Et", fastethernet:"Fa", fa:"Fa",
  gigabitethernet:"Gi", gi:"Gi", tengigabitethernet:"Te", te:"Te",
  twogigabitethernet:"Tw", tw:"Tw", fortygigabitethernet:"Fo", fo:"Fo",
  hundredgige:"Hu", hu:"Hu", "port-channel":"Po", po:"Po",
  vlan:"Vl", vl:"Vl", loopback:"Lo", lo:"Lo"
};
const byId = id => document.getElementById(id);
function tag(name, text, cls) {
  const el = document.createElement(name);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function svg(name, attrs, text) {
  const el = document.createElementNS(ns, name);
  for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,String(value));
  if (text != null) el.textContent = text;
  return el;
}
function clean(value) {return String(value ?? "").trim().toLowerCase();}
function shortPort(value) {
  const match = /^([a-z-]+)([\d][\d/.:-]*)$/i.exec(String(value || ""));
  return match && knownTypes[clean(match[1])] ? knownTypes[clean(match[1])] + match[2] : value || "?";
}
function identity(link) {
  const ends = [[link.a,shortPort(link.a_port)], [link.b,shortPort(link.b_port)]];
  return JSON.stringify(ends.map(end => end.map(clean)).sort(([a,p],[b,q]) => a.localeCompare(b) || p.localeCompare(q)));
}
function localDevice(value, devices, reads) {
  const matches = devices.filter(n => [n.id,n.name,reads.get(String(n.id))?.hostname].some(name => name && clean(name) === clean(value)));
  return matches.length === 1 ? matches[0] : null;
}
function collectLinks(devices, declarations, reads) {
  const links = new Map();
  function merge(raw, source) {
    const a = localDevice(raw.a, devices, reads), b = localDevice(raw.b, devices, reads);
    if (!a || !b) return;
    const link = {...raw, a:String(a.id), b:String(b.id)};
    const key = identity(link);
    if (!links.has(key)) links.set(key, {...link, key, sources:new Set()});
    links.get(key).sources.add(source);
  }
  for (const link of declarations) merge(link, "declarado");
  for (const [id,snapshot] of reads) {
    for (const item of snapshot.neighbors || []) {
      const protocol = clean(item.source);
      if (["cdp","lldp"].includes(protocol)) {
        merge({a:id,a_port:item.local_port,b:item.remote_name,b_port:item.remote_port},protocol);
      }
    }
  }
  return [...links.values()];
}
function sources(link, fixture) {
  const origins = [];
  if (link.sources.has("declarado")) origins.push("Declarado");
  const protocols = [...link.sources].filter(s => s !== "declarado").sort().map(s => s.toUpperCase());
  if (protocols.length) origins.push(protocols.join("/") + (fixture ? " simulado" : " observado"));
  return origins.join(" · ");
}
function portAt(reads, id, port) {
  const table = reads.get(String(id))?.interfaces || {};
  if (Object.hasOwn(table,port)) return table[port];
  const matches = Object.entries(table).filter(([name]) => clean(shortPort(name)) === clean(shortPort(port)));
  return matches.length === 1 ? matches[0][1] : null;
}
function portState(port) {
  if (port?.admin === "down") return "Admin down";
  if (port?.oper === "down") return "Down";
  if (port?.oper === "up") return "Up";
  return "Desconhecido";
}
function endpointStates(link,reads) {
  return [portState(portAt(reads,link.a,link.a_port)),portState(portAt(reads,link.b,link.b_port))];
}
function linkState(ends) {
  if (ends.includes("Admin down")) return "Admin down em uma ou mais pontas";
  if (ends.includes("Down")) return "Down em uma ou mais pontas";
  if (ends.every(x => x === "Up")) return "Up nas duas pontas";
  return "Estado do enlace desconhecido";
}
function reading(node, reads, fixture) {
  const pending = pendingCisco(node, reads.get(String(node.id)));
  if (pending) return pending.status + " · " + pending.image;
  if (reads.has(String(node.id))) return fixture ? "Leitura simulada" : "Leitura disponível";
  if (["offline","unavailable","indisponível","indisponivel"].includes(clean(node.status))) return "Leitura indisponível";
  return "Estado desconhecido";
}
function setButton(el, key, active, label, activate) {
  el.setAttribute("role","button");
  el.setAttribute("tabindex","0");
  el.setAttribute("aria-pressed",String(active));
  el.setAttribute("aria-label",label);
  el.dataset.focusKey = key;
  el.addEventListener("click",activate);
  el.addEventListener("keydown",event => {
    if (event.key === "Enter" || event.key === " ") {event.preventDefault(); activate();}
  });
}
function details(pairs) {
  const list = tag("dl");
  for (const [label,value,isCode] of pairs) {
    const group = tag("div");
    group.append(tag("dt",label),tag("dd",value ?? "Desconhecido",isCode ? "code" : ""));
    list.append(group);
  }
  return list;
}
function symbol(role) {
  const group = svg("g",{class:"topo-glyph","aria-hidden":"true"});
  if (role === "router") {
    group.append(svg("circle",{cx:11,cy:9,r:9}),
      svg("path",{d:"M5 6h10l-2-2m4 8H7l2 2"}));
  } else if (role === "core") {
    group.append(svg("rect",{x:1,y:1,width:20,height:6,rx:1.4}),
      svg("rect",{x:1,y:11,width:20,height:6,rx:1.4}),
      svg("path",{d:"M4 4h3m6 0h5M4 14h3m6 0h5"}));
  } else {
    group.append(svg("rect",{x:0,y:3,width:22,height:12,rx:1.6}),
      svg("path",{d:"M4 7h3v3H4zm6 0h3v3h-3zm6 0h3v3h-3z"}));
  }
  return group;
}
function layout(devices, available) {
  let levels = [
    devices.filter(n => n.role === "router"), devices.filter(n => n.role === "core"),
    devices.filter(n => !["router","core"].includes(n.role))
  ];
  levels = levels.filter(row => row.length);
  if (levels.length === 1 && devices.length === 2) levels = devices.map(n => [n]);
  const compact = available < 570;
  const box = compact ? 118 : 158, h = 52, height = 368;
  const width = Math.max(available, Math.max(0, ...levels.map(row => row.length)) * (box + 20) + 24);
  const mid = width / 2, spread = Math.min(width - box - 24, compact ? width * .58 : width * .61, 720);
  const pos = new Map();
  levels.forEach((row,i) => row.forEach((n,j) => {
    const x = row.length === 1 ? mid : mid - spread / 2 + j * spread / (row.length - 1);
    const y = levels.length === 3 ? [45,176,309][i] : levels.length === 2 ? [98,258][i] : 176;
    pos.set(String(n.id),{x,y});
  }));
  return {width, height, box, h, pos, compact};
}
function deviceShape(n, p, dims, selected, label, subtitle, activate) {
  const group = svg("g",{class:"topo-graph-node","data-role":n.role,transform:"translate("+(p.x-dims.box/2)+" "+(p.y-dims.h/2)+")"});
  setButton(group,"node/"+n.id,selected,label,activate);
  const icon = symbol(n.role);
  icon.setAttribute("transform",dims.compact ? "translate(8 17) scale(.87)" : "translate(14 17)");
  const left = dims.compact ? 34 : 49;
  group.append(svg("title",{},label),
    svg("rect",{class:"topo-selection",x:-3,y:-3,width:dims.box+6,height:dims.h+6,rx:7}),
    svg("rect",{class:"topo-node-box",width:dims.box,height:dims.h,rx:4}),icon,
    svg("text",{x:left,y:22,class:"topo-device-name"},n.name),
    svg("text",{x:left,y:40,class:"topo-function"},subtitle));
  return group;
}
const stateDrawing = {
  Up:{key:"up", path:"M-3.4 0a3.4 3.4 0 1 0 6.8 0a3.4 3.4 0 1 0-6.8 0"},
  Down:{key:"down", path:"M-3 -3l6 6m0-6l-6 6"},
  "Admin down":{key:"admin", path:"M-3 -3h6v6h-6z"},
  Desconhecido:{key:"unknown", path:"M0 -4l4 4-4 4-4-4z"}
};
function stateMarker(x,y,state) {
  const {key,path} = stateDrawing[state];
  return svg("path",{d:path,transform:"translate("+x+" "+y+")",class:"topo-state-mark","data-state":key});
}
function wireShape(link, p, q, dims, active, fixture, states, activate) {
  const ascending = p.y < q.y;
  const [top,bottom] = ascending ? [p,q] : [q,p];
  const [topState,bottomState] = ascending ? states : [states[1],states[0]];
  const [topPort,bottomPort] = ascending ? [link.a_port,link.b_port] : [link.b_port,link.a_port];
  const direct = Math.abs(top.x-bottom.x) < 2;
  const direction = Math.sign(bottom.x-top.x);
  const tx = top.x + direction * 17, bx = bottom.x;
  const ty = top.y+dims.h/2, by = bottom.y-dims.h/2, mid = (ty+by)/2;
  const d = "M"+tx+" "+ty+"V"+mid+"H"+bx+"V"+by;
  const observed = [...link.sources].some(s => s !== "declarado");
  const g = svg("g",{class:"topo-wire","data-source":observed ? "seen" : "declared"});
  const label = [link.a,link.a_port,states[0],"para",link.b,link.b_port,states[1],"·",sources(link,fixture)].join(" ");
  setButton(g,"wire/"+link.key,active,label,activate);
  const anchor = direct || direction > 0 ? "start" : "end", dx = direct || direction > 0 ? 7 : -7;
  g.append(svg("title",{},label),svg("path",{d,class:"topo-wire-visible"}),svg("path",{d,class:"topo-wire-hit"}),
    stateMarker(tx,ty+11,topState),stateMarker(bx,by-13,bottomState),
    svg("text",{x:tx+dx,y:ty+17,"text-anchor":anchor,class:"topo-pin-label"},shortPort(topPort)),
    svg("text",{x:bx+7,y:by-9,"text-anchor":"start",class:"topo-pin-label"},shortPort(bottomPort)));
  return g;
}

export function topology({nodes,links,loopback,selected,snapshots,select,openBench,fixture}) {
  const graph = byId("topo-graph"), viewport = byId("topo-viewport");
  const inspect = byId("topo-inspect"), edges = byId("topo-edges"), search = byId("map-search");
  let activeEdge = null, lastNode = null, scale = 1, lastWidth = 0;
  function chooseNode(id) {
    activeEdge = null;
    byId("topo-feedback").textContent = "";
    select(String(id));
    render();
  }
  function chooseLink(key) {activeEdge = key; render();}
  function showInspection(link, target, reads, devices, isFixture) {
    const head = tag("div"), labels = tag("div",null,"topo-detail-head");
    const content = document.createDocumentFragment();
    head.append(labels);
    if (link) {
      const a = localDevice(link.a,devices,reads)?.name || link.a;
      const b = localDevice(link.b,devices,reads)?.name || link.b;
      const states = endpointStates(link,reads);
      labels.append(tag("h3","Enlace selecionado"));
      head.append(tag("p",sources(link,isFixture),"topo-source"));
      content.append(head,details([[a,link.a_port+" · "+states[0],true],[b,link.b_port+" · "+states[1],true]]),
        tag("p",linkState(states),"topo-edge-status"));
    } else if (target) {
      labels.append(tag("h3",target.name));
      head.append(tag("p",reading(target,reads,isFixture),"topo-source"));
      const data = [["Função",roleNames[target.role] || target.role],["Gerência declarada",target.ip,true]];
      const pending = pendingCisco(target, reads.get(String(target.id)));
      if (pending) data.push(["Plataforma prevista",target.platform],["Matrícula SSH",pending.unprovisioned ? "Pendente" : "Configurada"]);
      const lo = loopback();
      if (String(lo?.node) === String(target.id)) data.push([(lo.interface || "Loopback")+" declarada",lo.prefix || lo.address,true]);
      const open = tag("button","Abrir bancada");
      open.type = "button";
      open.dataset.focusKey = "bench";
      open.onclick = () => openBench(String(target.id));
      content.append(head,details(data),open);
    }
    inspect.replaceChildren(content);
  }
  function ledger(all, devices, reads, isFixture) {
    const result = document.createDocumentFragment();
    for (const link of all) {
      const li = tag("li"), btn = tag("button",null,"topo-link-row"), title = tag("span",null,"topo-link-title");
      btn.type = "button"; btn.dataset.focusKey = "row/"+link.key;
      btn.setAttribute("aria-pressed",String(activeEdge === link.key));
      for (const [id,port] of [[link.a,link.a_port],[link.b,link.b_port]]) {
        if (title.childNodes.length) title.append(tag("span","↔","topo-arrow"));
        const end = tag("span",null,"topo-end");
        end.append(tag("b",localDevice(id,devices,reads)?.name || id)," "+(port || "?"));
        title.append(end);
      }
      btn.append(title,tag("span",sources(link,isFixture),"topo-source"));
      btn.onclick = () => chooseLink(link.key); li.append(btn); result.append(li);
    }
    if (!all.length) result.append(tag("li","Nenhum enlace conhecido.","topo-empty"));
    edges.replaceChildren(result);
  }
  function render() {
    if (!viewport.clientWidth) return;
    const focusKey = document.activeElement?.dataset.focusKey;
    const devices = nodes(), reads = snapshots(), chosen = selected();
    const selectedId = String(chosen?.id ?? ""), isFixture = fixture(), dims = layout(devices,viewport.clientWidth);
    if (lastNode !== selectedId) activeEdge = null;
    lastNode = selectedId;
    const all = collectLinks(devices,links(),reads);
    if (!all.some(l => l.key === activeEdge)) activeEdge = null;
    const fragment = document.createDocumentFragment();
    const lookup = value => dims.pos.get(String(value));
    for (const link of all) {
      const p = lookup(link.a), q = lookup(link.b);
      if (p && q) {
        const states = endpointStates(link,reads);
        fragment.append(wireShape(link,p,q,dims,link.key === activeEdge,isFixture,states,() => chooseLink(link.key)));
      }
    }
    for (const n of devices) {
      const hasLoopback = String(loopback()?.node) === String(n.id);
      const role = roleNames[n.role] || n.role;
      const pending = pendingCisco(n, reads.get(String(n.id)));
      const subtitle = pending ? (pending.unprovisioned ? pending.status : reads.has(String(n.id)) ? "Sem identidade" : "Sem coleta")
        : hasLoopback ? role + " · " + shortPort(loopback().interface || "Loopback") : role;
      const label = [n.name,roleNames[n.role],reading(n,reads,isFixture)].filter(Boolean).join(", ");
      fragment.append(deviceShape(n,lookup(n.id),dims,!activeEdge && String(n.id) === selectedId,label,subtitle,() => chooseNode(n.id)));
    }
    graph.setAttribute("viewBox","0 0 "+dims.width+" "+dims.height);
    graph.style.width = Math.round(dims.width*scale)+"px"; graph.style.height = Math.round(dims.height*scale)+"px";
    graph.replaceChildren(fragment);
    byId("topo-summary").textContent = devices.length + (devices.length === 1 ? " equipamento" : " equipamentos")
      + " · " + all.length + (all.length === 1 ? " enlace" : " enlaces");
    byId("topo-observed-label").textContent = isFixture ? "CDP/LLDP simulado" : "CDP/LLDP observado";
    byId("topo-options").replaceChildren(...devices.map(n => new Option(n.name,n.name)));
    byId("scale").textContent = Math.round(scale*100)+"%";
    byId("map-plus").disabled = scale >= 2; byId("map-minus").disabled = scale <= 1;
    ledger(all, devices, reads, isFixture);
    showInspection(all.find(l => l.key === activeEdge), chosen, reads, devices, isFixture);
    if (focusKey) {
      const button = [...byId("mapa").querySelectorAll("[data-focus-key]")].find(el => el.dataset.focusKey === focusKey);
      button?.focus({preventScroll:true});
    }
  }
  function zoom(value) {
    scale = Math.max(1,Math.min(2,value));
    render();
    if (scale === 1) viewport.scrollLeft = 0;
  }
  byId("map-plus").onclick = () => zoom(scale+.25);
  byId("map-minus").onclick = () => zoom(scale-.25);
  byId("map-reset").onclick = () => zoom(1);
  byId("topo-search-form").onsubmit = e => {
    e.preventDefault();
    const query = clean(search.value);
    if (!query) return;
    const reads = snapshots(), devices = nodes();
    const hits = devices.filter(n => [n.name,n.ip,n.serial,n.serial_declared,reads.get(String(n.id))?.serial]
      .some(v => v && clean(v).includes(query)));
    const exact = hits.find(n => clean(n.name) === query || clean(n.ip) === query);
    const match = exact || (hits.length === 1 ? hits[0] : null);
    if (match) chooseNode(match.id);
    else byId("topo-feedback").textContent = hits.length ? hits.length+" equipamentos correspondem à busca. Refine o termo." : "Nenhum nó corresponde à busca.";
  };
  new ResizeObserver(() => {
    const width = viewport.clientWidth;
    if (width > 0 && lastWidth !== width) {lastWidth = width; render();}
  }).observe(viewport);
  return {render};
}
