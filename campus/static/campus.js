import { pendingCisco } from "./provisioning.js";
import { ChassisView } from "./scene.js";
import { operations } from "./operations.js";
import { topology } from "./topology.js";
import { initInteractiveCLI } from "./interactive-cli.js";
import { inventoryEditor, siteCreator } from "./inventory-editor.js";

const visiting = document.documentElement.dataset.access === "visitante";
const byId = id => document.getElementById(id);
const token = document.querySelector('meta[name="noc-token"]').content;
const roleNames = {core: "Núcleo", access: "Acesso", router: "Roteador", switch: "Switch"};
const roleIcons = {core: "core", access: "switch", router: "router", switch: "switch"};
const viewNames = {bancada: "Bancada", mapa: "Topologia", configuracao: "Configuração", backups: "Backups"};
const maxReadingAge = 5 * 60 * 1000;
const compact = window.matchMedia("(max-width: 760px)");
const clock = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit",
  minute: "2-digit", second: "2-digit", timeZone: "UTC"
});
const state = {
  scenario: null, sites: [], site: null, siteEpoch: 0, nodes: [], links: [], loopback: null, selected: null, mode: null,
  snapshots: new Map(), errors: new Map(), catalog: [], catalogOpen: null, page: 1, port: null, request: 0,
  view: null, reading: false, drawerOpen: false, collapsed: false
};

export function el(tag, value, cls) {
  const element = document.createElement(tag);
  if (value != null) element.textContent = String(value);
  if (cls) element.className = cls;
  return element;
}
function icon(id) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#i-" + id);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}
function tell(id, message, error = false) {
  const item = byId(id);
  item.textContent = message || "";
  item.classList.toggle("error", error);
}
async function request(url, body) {
  if (visiting && (url !== "/api/scenario" || body !== undefined)) throw Error("Entre como operador para esta operação.");
  const options = {credentials: "same-origin", cache: "no-store", headers: {Accept: "application/json"}};
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.headers["X-NOC-Token"] = token;
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  let data;
  try { data = await response.json(); }
  catch { throw new Error("O servidor retornou uma resposta inesperada (HTTP " + response.status + ")."); }
  if (!response.ok) {
    const error = new Error(data.error || data.message || "Falha HTTP " + response.status);
    error.status = response.status;
    error.data = data;
    throw error;
  }
  return data;
}

const node = () => state.nodes.find(item => String(item.id) === state.selected);
const snapshot = () => state.snapshots.get(state.selected);
const base = () => "/api/nodes/" + encodeURIComponent(state.selected);
const fixture = () => state.mode === "fixture";
const unregistered = item => item?.enrollment === "unavailable";
const linux = item => item?.profile === "ml-linux-switch";
function stateOf(item) {
  if (visiting) return {text:"Declarado", css:"unknown"};
  const pending = pendingCisco(item, state.snapshots.get(String(item.id)));
  if (pending) return {text:pending.status, css:"unknown"};
  switch (String(item.status || "").toLowerCase()) {
    case "online": case "up": case "observed": {
      const at = item.observed_at || state.snapshots.get(String(item.id))?.observed_at;
      return at && Date.now() - Date.parse(at) >= maxReadingAge
        ? {text:"Leitura anterior", css:"stale"} : {text:"Online", css:"online"};
    }
    case "indisponivel": case "indisponível": case "unavailable": case "offline": return {text: "Indisponível", css: "offline"};
    default: return {text: "Desconhecido", css: "unknown"};
  }
}
function remember(item, response) {
  const id = String(item.id);
  if (response.node && String(response.node.id) !== id) throw Error("A identidade do retorno diverge da seleção.");
  if (response.node) Object.assign(item, response.node);
  if (response.snapshot && !unregistered(item)) {
    state.snapshots.set(id, response.snapshot);
    state.errors.delete(id);
  } else {
    state.snapshots.delete(id);
  }
  if (response.error) state.errors.set(id, response.error);
}
function info(container, rows) {
  container.replaceChildren(...rows.map(([label, value, className]) => {
    const field = el("div");
    field.append(el("dt", label), el("dd", value ?? "Desconhecido", className));
    return field;
  }));
}
const chassis = new ChassisView("", (name, id) => {
  if (String(id) !== state.selected) return;
  choosePort(name);
  const detail = byId("interface-title");
  const bounds = byId("interface-info").getBoundingClientRect();
  if (bounds.bottom > window.innerHeight || bounds.top < 0) {
    detail.focus({preventScroll:true});
    byId("interface-info").scrollIntoView({block:"nearest"});
  }
});
const work = operations({
  selected: node, snapshot, base, request, reread: readSelected, tell, fixture,
  setBusy: (busy, targetLocked) => {
    byId("read").disabled = busy || state.reading;
    byId("site-select").disabled = targetLocked || state.reading;
    byId("site-new").disabled = targetLocked || state.reading;
  }
});
const terminal = initInteractiveCLI({
  root: byId("interactive-cli-dialog"), selected: node, api: request,
  authorized: item => !visiting && item?.interactive_cli === true,
  tell: (message, isError) => tell("unit-note", message, isError)
});
const editor = inventoryEditor({
  get: byId, sites: () => state.sites, request,
  async changed(item, credentials = false) {
    const data = await request("/api/scenario");
    const catalog = (data.catalog || []).map(row => ({...row, scope:"catalog"}));
    state.scenario = {...data, catalog};
    const ids = new Set(state.sites.map(site => site.id));
    const atSite = row => (ids.has(row.site) ? row.site : "@unassigned") === state.site;
    state.nodes = data.nodes.filter(atSite);
    state.catalog = catalog.filter(atSite);
    if (credentials && item.id === state.selected) {
      state.snapshots.delete(item.id);
      state.errors.delete(item.id);
      work.changeTarget();
    }
    refresh();
  }
});
siteCreator({
  get: byId,
  allowed: () => !visiting && !state.reading && !work.targetLocked(),
  create: name => request("/api/sites", {name}),
  async selectCreated(id) {
    const data = await request("/api/scenario");
    if (!data.sites?.some(site => site.id === id)) throw Error("Atualize novamente a lista de sites.");
    loadScenario(data);
    await setSite(id);
  }
});
const map = topology({
  nodes: () => state.nodes, links: () => state.links, loopback: () => state.loopback,
  selected: node, snapshots: () => state.snapshots, select, fixture,
  openBench: async id => {
    if (await select(String(id))) navigate("bancada");
  }
});

function enumerateFilter(id, values) {
  const control = byId(id);
  const options = [...new Set(values.filter(Boolean))].sort((a,b) => a.localeCompare(b, "pt-BR"));
  const existing = Array.from(control.options).slice(1).map(option => option.value);
  if (existing.length === options.length && existing.every((value,i) => value === options[i])) return;
  const previous = control.value;
  control.replaceChildren(new Option(id === "status" ? "Todos" : "Todas", ""),
    ...options.map(value => new Option(value, value)));
  if (options.includes(previous)) control.value = previous;
}
function drawInventory() {
  const all = [...state.nodes, ...state.catalog];
  byId("inventory-new").hidden = visiting;
  byId("inventory-new").disabled = !state.sites.some(site => !site.id.startsWith("@"));
  const roleOf = item => Object.hasOwn(roleNames, item.role) ? roleNames[item.role] : item.role;
  enumerateFilter("role", all.map(roleOf));
  enumerateFilter("status", all.map(n => stateOf(n).text));
  enumerateFilter("platform", all.map(n => n.platform));
  const normalize = value => String(value || "").normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("pt-BR");
  const terms = normalize(byId("search").value).trim().split(/\s+/).filter(Boolean);
  const scope = byId("inventory-scope").value;
  const role = byId("role").value, status = byId("status").value, platform = byId("platform").value;
  const hits = all.filter(n => {
    const values = [n.name, n.ip, n.serial, n.serial_declared, n.observed_hostname].map(normalize);
    return (!role || role === roleOf(n)) && (!status || status === stateOf(n).text)
      && (!platform || platform === n.platform) && (!scope || (n.scope === "catalog") === (scope === "catalog"))
      && terms.every(term => values.some(value => value.includes(term)));
  });
  const size = Number(byId("page-size").value) || 10;
  const pages = Math.max(1, Math.ceil(hits.length / size));
  state.page = Math.min(pages, Math.max(1, state.page));
  const focused = document.activeElement?.closest("#inventory-rows button");
  const restore = focused?.dataset.key, editFocus = focused?.dataset.editId;
  const list = byId("inventory-rows");
  list.replaceChildren();
  for (const item of hits.slice((state.page - 1) * size, state.page * size)) {
    const li = el("li"), button = el("button", null, "asset-row");
    const glyph = el("span", null, "asset-icon"), copy = el("span", null, "asset-row-copy");
    const status = stateOf(item), id = String(item.id);
    button.type = "button";
    button.dataset.key = id;
    button.dataset.role = item.role;
    glyph.append(icon(Object.hasOwn(roleIcons, item.role) ? roleIcons[item.role] : "list"));
    const line = el("span", null, "row-meta");
    line.append(el("span", roleOf(item) || "Função desconhecida", "row-role"), el("code", item.ip));
    copy.append(el("strong", item.name), line);
    const pending = pendingCisco(item, state.snapshots.get(id));
    if (pending) {
      const note = el("span", pending.status + " · " + pending.image, "provisioning-note");
      note.title = "Perfil previsto · " + item.platform;
      copy.append(note);
    }
    const dot = el("span", null, "state-dot " + status.css);
    dot.title = status.text;
    dot.setAttribute("aria-hidden", "true");
    button.append(glyph, copy, dot);
    const card = el("div", null, "asset-line");
    card.dataset.role = item.role;
    card.append(button);
    li.append(card); list.append(li);
    if (!visiting) {
      const edit = el("button", "Editar", "asset-edit");
      edit.type = "button"; edit.dataset.editId = id;
      edit.setAttribute("aria-label", "Editar " + item.name);
      edit.setAttribute("aria-haspopup", "dialog");
      edit.disabled = byId("inventory-new").disabled || state.reading || work.targetLocked();
      edit.addEventListener("click", () => editRecord(id));
      card.append(edit);
    }
    if (item.scope === "catalog") {
      copy.append(el("span", "Somente catálogo", "catalog-scope"));
      const expanded = state.catalogOpen === id;
      button.setAttribute("aria-label", "Ficha de " + item.name + ", somente catálogo");
      button.setAttribute("aria-expanded", String(expanded));
      button.setAttribute("aria-controls", "inventory-" + id);
      const fields = el("dl", null, "catalog-record");
      fields.id = "inventory-" + id;
      fields.hidden = !expanded;
      if (expanded) info(fields, [["Plataforma declarada", item.platform], ["Serial declarado", item.serial_declared || "Sem cadastro", "mono"],
        ["Estado operacional", "Desconhecido · sem coleta"]]);
      li.append(fields);
      button.addEventListener("click", () => {
        state.catalogOpen = expanded ? null : id;
        drawInventory();
      });
    } else {
      button.dataset.node = id;
      button.setAttribute("aria-pressed", String(id === state.selected));
      button.setAttribute("aria-label", ["Abrir " + item.name, item.ip, roleOf(item), status.text, pending?.image, pending && ("Perfil previsto " + item.platform)].filter(Boolean).join(", "));
      button.addEventListener("click", async () => {
        if (!(await select(id))) return;
        if (compact.matches) closeDrawer(true);
      });
    }
  }
  if (editFocus) editButton(editFocus)?.focus({preventScroll:true});
  else if (restore) Array.from(list.querySelectorAll("button")).find(button => button.dataset.key === restore)?.focus({preventScroll:true});
  if (!hits.length) list.append(el("li", "Nenhum equipamento atende à busca e aos filtros.", "empty"));
  byId("inv-total").textContent = hits.length === all.length
    ? all.length + (all.length === 1 ? " equipamento" : " equipamentos")
    : hits.length + " de " + all.length + " equipamentos";
  byId("page").textContent = state.page + " / " + pages;
  byId("page").setAttribute("aria-label", hits.length ? "Registros " + ((state.page - 1) * size + 1) + " a "
    + Math.min(state.page * size, hits.length) + " de " + hits.length : "Nenhum registro");
  byId("prev").disabled = state.page <= 1;
  byId("next").disabled = state.page >= pages;
}

let portEpoch = 0, freshnessTimer = 0, inspectedPort = null;
function clearPortDetail() {
  portEpoch++;
  inspectedPort = null;
  byId("port-cli").open = false;
  byId("port-cli-stanza").textContent = "";
  byId("port-cli-source").textContent = "";
}
async function loadPortDetail() {
  const box = byId("port-cli"), version = ++portEpoch;
  const id = state.selected, name = state.port;
  inspectedPort = null;
  if (state.view === "bancada" && node()) drawBench(node(), snapshot());
  byId("port-cli-stanza").textContent = "";
  const current = () => version === portEpoch && id === state.selected && name === state.port &&
    state.view === "bancada" && box.open && !box.hidden && !document.hidden;
  if (!current() || !Object.hasOwn(snapshot()?.interfaces || {}, name)) {
    byId("port-cli-source").textContent = "";
    return;
  }
  byId("port-cli-source").textContent = "Lendo a seção da interface por CLI…";
  try {
    const data = await request(base() + "/interface-detail", {interface:name});
    if (!current()) return;
    if (String(data.device_id) !== id || data.interface !== name)
      throw Error("A resposta não corresponde ao equipamento e à interface selecionados.");
    const dt = new Date(data.observed_at), timing = Number.isFinite(dt.getTime()) ? clock.format(dt) + " UTC" : "Horário desconhecido";
    const source = data.simulated || data.evidence_type === "fixture" || fixture() ? "CLI simulada" : "CLI por SSH";
    const commands = [data.config_source, ...(data.operational_source || [])].filter(Boolean).join(" / ");
    byId("port-cli-source").textContent = [source, data.hostname, data.interface, commands, timing].filter(Boolean).join(" · ");
    const {stanza, ...observed} = data;
    inspectedPort = observed;
    drawBench(node(), snapshot());
    byId("port-cli-stanza").textContent = stanza || "Nenhuma seção desta interface foi encontrada no running-config lido.";
  } catch (error) {
    if (current()) byId("port-cli-source").textContent = error.status === 403
      ? "Entre na bancada com o atalho ou login para consultar esta seção privada." : error.message;
  }
}
byId("port-cli").addEventListener("toggle", loadPortDetail);
window.addEventListener("pagehide", clearPortDetail);
document.addEventListener("visibilitychange", () => { if (document.hidden) clearPortDetail(); });
function choosePort(name) {
  if (!Object.hasOwn(snapshot()?.interfaces || {}, name)) return;
  if (name !== state.port) clearPortDetail();
  state.port = name;
  byId("interface-pick").value = name;
  renderPort();
  if (state.view === "bancada") {
    if (linux(node())) drawBridge(snapshot());
    else chassis.set(node(), snapshot(), name);
  }
}
function renderPort() {
  const fresh = inspectedPort?.device_id === state.selected && inspectedPort.interface === state.port && byId("port-cli").open;
  const data = fresh ? inspectedPort : snapshot()?.interfaces?.[state.port];
  const fields = byId("interface-info");
  byId("port-cli").hidden = !data || linux(node()) || unregistered(node());
  if (!data) {
    fields.replaceChildren();
    return;
  }
  const mode = {access: "Access", trunk: "Trunk", routed: "Roteada"}[data.mode];
  const adminDown = data.admin === "down" || data.admin === "admin-down";
  const link = adminDown ? "Administrativamente desligada" : data.admin === "up" && data.oper === "down"
    ? "Habilitada, sem link operacional" : {up:"Link ativo", down:"Link inativo"}[data.oper];
  const rows = [["Estado", link], ["Admin", data.admin?.toUpperCase()], ["Operacional", data.oper?.toUpperCase()], ["Modo", mode]];
  if (data.mode === "access") rows.push(["VLAN de acesso", data.access_vlan]);
  if (data.mode === "trunk") rows.push(["VLANs permitidas", data.allowed_vlans], ["VLAN nativa", data.native_vlan]);
  if (data.mode === "routed") rows.push(["Endereço IPv4", data.ipv4_addresses?.join(", ") || data.ipv4 || "Não informado"]);
  if (data.rx_packets != null) rows.push(["Pacotes RX", data.rx_packets]);
  if (data.tx_packets != null) rows.push(["Pacotes TX", data.tx_packets]);
  rows.push(["Descrição", data.description || "Não informada"]);
  info(fields, rows);
}
function drawBridge(s) {
  const container = byId("bridge-ports");
  const id = state.selected;
  const restore = container.contains(document.activeElement) ? document.activeElement.dataset.port : null;
  const entries = Object.entries(s?.interfaces || {});
  container.replaceChildren();
  if (!entries.length) {
    container.append(el("p", s ? "A leitura não trouxe interfaces." : "Leia o equipamento para consultar as interfaces do bridge."));
    return;
  }
  for (const [name, values] of entries) {
    const button = el("button");
    const status = values.admin === "down" ? "Admin down" : {up:"UP", down:"DOWN"}[values.oper] || "Desconhecido";
    button.type = "button"; button.dataset.port = name;
    button.setAttribute("aria-pressed", String(name === state.port));
    button.append(el("code", name), el("span", status));
    button.onclick = () => { if (id === state.selected) choosePort(name); };
    container.append(button);
    if (restore === name) button.focus({preventScroll:true});
  }
}
function drawBench(n, s) {
  const ports = Object.keys(s?.interfaces || {}).sort((a,b) => a.localeCompare(b, "pt-BR", {numeric:true}));
  if (!ports.includes(state.port)) { clearPortDetail(); state.port = ports[0] || null; }
  const menu = byId("interface-pick");
  menu.replaceChildren(...(ports.length ? ports.map(name => new Option(name, name)) : [new Option("Sem interfaces lidas", "")]));
  menu.value = state.port || "";
  menu.disabled = !ports.length;
  byId("port-count").textContent = ports.length + (ports.length === 1 ? " interface lida" : " interfaces lidas");
  renderPort();
  const isLinux = linux(n), pending = pendingCisco(n, s);
  const reading = byId("port-reading"), faceStatus = byId("scene-port-state");
  clearTimeout(freshnessTimer);
  if (s && ports.length) {
    const at = new Date(s.observed_at);
    const left = at.getTime() + maxReadingAge - Date.now();
    const source = isLinux ? "NETCONF get" : (fixture() || s.evidence_type === "fixture" ? "CLI simulada" : "show interfaces");
    const when = Number.isFinite(at.getTime()) ? clock.format(at) + " UTC" : "horário desconhecido";
    const older = !Number.isFinite(left) || left <= 0;
    faceStatus.textContent = older ? "Leitura anterior · releia o equipamento" : "Interfaces lidas por nome";
    reading.textContent = (older ? "Leitura anterior · " : "") + source + " · " + when;
    if (inspectedPort && byId("port-cli").open) {
      const read = new Date(inspectedPort.observed_at);
      reading.textContent = Number.isFinite(read.getTime()) ? "Leitura da interface · " + clock.format(read) + " UTC" : "Horário da leitura privada desconhecido";
    }
    if (left > 0) freshnessTimer = setTimeout(() => { if (state.view === "bancada") refresh(); }, Math.min(left + 20, maxReadingAge + 20));
  } else {
    faceStatus.textContent = "Baias ilustrativas · sem leitura de portas";
    reading.textContent = visiting ? "O desenho público mostra as baias previstas. A coleta das portas exige sessão de operador." : pending ? pending.detail
      : "Sem leitura de interfaces. Consulte o equipamento para selecionar uma porta.";
  }
  byId("scene-title").textContent = isLinux ? "Interfaces do bridge" : "Chassi";
  byId("studio").hidden = isLinux;
  byId("scene-foot").hidden = isLinux;
  byId("bridge-ports").hidden = !isLinux;
  if (isLinux) {
    chassis.set(null, null, null);
    byId("profile-note").textContent = "Linux · estado operacional via get";
    drawBridge(s);
  } else {
    const shape = {router:"Roteador modular", core:"Switch de núcleo", access:"Switch de acesso"}[n.role] || "Switch virtual";
    byId("profile-note").textContent = [shape, "frente ilustrativa", pending?.image].filter(Boolean).join(" · ");
    chassis.set(n, s, state.port);
  }
  if (visiting) {
    info(byId("specs"), [["ID no desenho", n.id, "mono"], ["Plataforma prevista", n.platform],
      ["Gerência prevista", n.ip, "mono"], ["Fonte", "Cenário público do Site Demo"]]);
    return;
  }
  const serialMatch = s?.serial_match;
  const rows = [["ID do cadastro", n.id, "mono"], ["Hostname lido", s?.hostname || "Sem leitura"], [pending ? "Plataforma prevista" : "Plataforma declarada", n.platform],
    ["Serial cadastrado", s?.serial_declared || n.serial_declared || "Sem cadastro", "mono"],
    ["Serial lido", s?.serial || "Sem leitura", "mono"]];
  if (!isLinux) {
    const vendor = s?.evidence_type === "cisco_ios" && s?.version ? "Cisco" : (s && fixture() ? "Cisco (simulado)" : "Sem leitura");
    rows.push(["Fabricante observado", vendor], ["Modelo observado", s?.model_observed || "Sem leitura"],
      ["Identidade de software", s?.version || "Sem leitura"]);
    if (pending) rows.push(["Imagem", pending.image], ["Provisionamento", pending.status]);
    if (n.enrollment) rows.push(["Matrícula SSH", unregistered(n) ? "Pendente" : "Configurada"]);
  }
  if (isLinux) {
    rows.push(["Identificador do nó", "Virtual"], ["Modelo YANG", "ml-linux-switch"]);
    if (s?.capabilities) rows.push(["Capacidades anunciadas", s.capabilities.map(uri => {
      const short = /:capability:([^:?]+)/.exec(uri);
      return short ? short[1] : uri;
    }).join(", ") || "Nenhuma"]);
  }
  if (serialMatch != null) rows.push(["Conferência do serial", serialMatch ? "Coincidente" : "Divergente"]);
  if (String(state.loopback?.node) === String(n.id)) rows.push(["Loopback declarada", state.loopback.prefix, "mono"]);
  info(byId("specs"), rows);
  byId("specs").classList.toggle("identity-bad", serialMatch === false);
}

function refresh() {
  const item = node();
  const empty = Boolean(state.scenario && !item);
  byId("site-empty").hidden = !empty;
  byId("asset-head").hidden = empty;
  byId("source-line").hidden = empty;
  byId("unit-note").hidden = empty;
  for (const key of Object.keys(viewNames)) byId(key).hidden = key !== state.view || (empty && key !== "mapa");
  if (!item) {
    if (empty) {
      byId("site-empty").textContent = "Nenhum alvo de automação cadastrado neste site.";
      drawInventory();
      if (state.view === "mapa") map.render();
    }
    return;
  }
  const s = snapshot();
  const status = stateOf(item);
  byId("unit-name").textContent = item.name;
  byId("unit-status").textContent = status.text;
  byId("unit-status").className = "status " + status.css;
  const role = el("span", null, "asset-role");
  role.dataset.role = item.role;
  role.append(icon(roleIcons[item.role] || "switch"), el("span", roleNames[item.role] || item.role || "Função desconhecida"));
  const pending = pendingCisco(item, s);
  byId("asset-meta").replaceChildren(role, el("code", item.ip), el("span", item.profile === "cisco-ios" ? "Perfil previsto · " + item.platform : item.platform));
  const source = fixture() ? (s ? "Leitura da demonstração" : "Cadastro da demonstração")
    : s ? "Leitura via " + (item.transport || "SSH / Netmiko") : "Cadastro · " + (item.transport || "SSH / Netmiko") + " sem leitura";
  byId("source-name").textContent = pending ? pending.image + " · " + pending.detail
    : linux(item) && s ? "Linux · NETCONF / SSH · get-config e get" : source;
  byId("open-cli-shortcut").hidden = visiting || linux(item);
  byId("open-cli-shortcut").textContent = item.interactive_cli ? "Terminal IOS" : "Abrir CLI";
  byId("read").hidden = visiting;
  byId("visitor-entry").hidden = !visiting;
  if (visiting) byId("source-name").textContent = "Visita local · inventário e topologia declarados. Entre como operador para ler equipamentos, usar a CLI e acessar os backups.";
  const timestamp = s?.observed_at, date = timestamp ? new Date(timestamp) : null;
  const time = byId("read-time");
  time.textContent = date && Number.isFinite(date.getTime()) ? clock.format(date) + " UTC" : "";
  if (time.textContent) time.dateTime = timestamp;
  else time.removeAttribute("datetime");
  byId("fixture").hidden = !fixture() && s?.evidence_type !== "fixture";
  byId("read").disabled = state.reading || work.locked();
  byId("site-select").disabled = state.reading || work.targetLocked();
  byId("site-new").disabled = byId("site-select").disabled;
  const problem = state.errors.get(state.selected);
  tell("unit-note", state.reading ? "Lendo a identidade e a configuração…" : problem, Boolean(problem));
  if (state.view === "bancada") drawBench(item, s);
  if (state.view === "mapa") map.render();
  drawInventory();
}
function editButton(id) {
  return [...byId("inventory-rows").querySelectorAll("[data-edit-id]")].find(button => button.dataset.editId === id);
}
async function editRecord(id) {
  if (visiting || state.reading || work.targetLocked()) return;
  const catalog = state.catalog.find(item => String(item.id) === id);
  if (catalog) {
    state.catalogOpen = id;
    drawInventory();
  } else if (!await select(id, {metadataOnly:true}) || state.selected !== id) return;
  // O desenho da lista pode substituir o botão que iniciou a ação.
  const record = catalog || node();
  if (String(record?.id) !== id) return;
  const dialog = byId("inventory-editor");
  editButton(id)?.focus({preventScroll:true});
  editor.open(record, state.site);
  if (dialog.open) dialog.addEventListener("close", () => {
    if (document.activeElement === document.body) (editButton(id) || byId("inventory-new")).focus({preventScroll:true});
  }, {once:true});
}
async function select(id, {metadataOnly = false} = {}) {
  id = String(id);
  if (state.reading || work.targetLocked()) { tell("unit-note", "Aguarde a operação em andamento antes de trocar de equipamento."); return false; }
  const item = state.nodes.find(n => String(n.id) === id);
  if (!item) return false;
  const changed = state.selected !== id;
  if (changed) {
    clearPortDetail();
    state.selected = id; state.port = null;
    terminal.selectionChanged();
    if (!visiting) work.changeTarget();
  }
  refresh();
  const generation = ++state.request;
  if (visiting || metadataOnly) return true;
  try {
    const response = await request(base());
    if (generation !== state.request || id !== state.selected) return false;
    remember(item, response);
    refresh();
    work.loadSnapshot(changed);
    if (changed && state.view === "backups") work.open("backups");
    return true;
  } catch (error) {
    if (generation === state.request) {
      state.errors.set(id, error.message); refresh();
    }
    return false;
  }
}
async function readSelected() {
  const item = node(), id = state.selected;
  if (!item || state.reading) return null;
  const generation = ++state.request;
  state.reading = true; clearPortDetail(); work.hidePrivate(); work.expire("Uma nova leitura exige uma nova prévia.");
  refresh();
  try {
    const response = await request(base() + "/read", {});
    if (!response.snapshot) throw new Error("O equipamento não devolveu uma leitura sanitizada.");
    if (generation !== state.request || id !== state.selected) return null;
    remember(item, response); work.loadSnapshot();
    return response.snapshot;
  } catch (error) {
    state.errors.set(id, error.message); state.snapshots.delete(id);
    item.serial = null; item.observed_hostname = null;
    item.status = error.status === 503 ? "unknown" : "unavailable";
    work.loadSnapshot();
    throw error;
  } finally { state.reading = false; refresh(); }
}
function navigate(view) {
  if (location.hash !== "#" + view) history.pushState(null, "", "#" + view);
  route();
  window.scrollTo(0, 0);
}
function route() {
  const hash = location.hash.slice(1);
  const requested = Object.hasOwn(viewNames, hash) ? hash : hash === "operacoes" ? "configuracao" : "bancada";
  const view = visiting && !["bancada", "mapa"].includes(requested) ? "bancada" : requested;
  if (requested !== view) history.replaceState(null, "", "#bancada");
  const switched = view !== state.view;
  if (switched) { clearPortDetail(); work.hidePrivate(); }
  state.view = view;
  for (const key of Object.keys(viewNames)) byId(key).hidden = key !== view;
  for (const link of document.querySelectorAll(".mainnav a")) {
    if (link.hash === "#" + view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  byId("view-label").textContent = viewNames[view];
  byId("configure-link").hidden = visiting || view === "configuracao";
  document.title = "Atlas Campus · " + viewNames[view];
  if (hash === "inventario") openInventory();
  refresh();
  if (!visiting && node() && switched) work.open(view);
  if (switched && hash && hash !== "inventario") window.scrollTo(0, 0);
}

function updateDrawer() {
  const mobile = compact.matches, opened = mobile && state.drawerOpen;
  const layout = byId("layout"), aside = byId("inventario");
  layout.classList.toggle("collapsed", !mobile && state.collapsed);
  layout.classList.toggle("drawer-open", opened);
  byId("inventory-toggle").setAttribute("aria-expanded", String(mobile ? opened : !state.collapsed));
  byId("drawer-scrim").hidden = !opened;
  byId("main").inert = opened; byId("topbar").inert = opened;
  document.body.classList.toggle("inventory-open", opened);
  if (opened) {
    aside.setAttribute("role", "dialog"); aside.setAttribute("aria-modal", "true");
  } else {
    aside.removeAttribute("role"); aside.removeAttribute("aria-modal");
  }
}
function openInventory() {
  if (compact.matches) state.drawerOpen = true;
  else state.collapsed = false;
  updateDrawer(); byId("search").focus({preventScroll:true});
}
function closeDrawer(focus = true) {
  if (compact.matches) state.drawerOpen = false;
  else state.collapsed = true;
  updateDrawer();
  if (focus) byId("inventory-toggle").focus({preventScroll:true});
}

byId("inventory-new").addEventListener("click", () => { if (!visiting) editor.open(null, state.site); });
document.addEventListener("atlas:edit-selected", () => { if (!visiting && node()) editor.open(node(), state.site); });
byId("open-cli-shortcut").addEventListener("click", () => {
  const item = node();
  if (!item || visiting || linux(item)) return;
  if (item.interactive_cli) terminal.open();
  else work.openConsole();
});
byId("read").addEventListener("click", () => {
  if (!work.locked()) readSelected().catch(() => {});
});
byId("interface-pick").addEventListener("change", event => choosePort(event.target.value));
byId("inventory-toggle").addEventListener("click", openInventory);
byId("inventory-close").addEventListener("click", () => closeDrawer());
byId("drawer-scrim").addEventListener("click", () => closeDrawer());
byId("filters-toggle").addEventListener("click", () => {
  const panel = byId("inventory-filters");
  panel.hidden = !panel.hidden; byId("filters-toggle").setAttribute("aria-expanded", String(!panel.hidden));
});
byId("search").addEventListener("input", () => { state.page = 1; drawInventory(); });
for (const id of ["role", "status", "platform", "inventory-scope", "page-size"]) {
  byId(id).addEventListener("change", () => { state.page = 1; drawInventory(); });
}
byId("prev").addEventListener("click", () => { state.page--; drawInventory(); });
byId("next").addEventListener("click", () => { state.page++; drawInventory(); });
byId("inventario").addEventListener("keydown", event => {
  if (!compact.matches || !state.drawerOpen) return;
  if (event.key === "Escape") { event.preventDefault(); closeDrawer(); return; }
  if (event.key !== "Tab") return;
  const controls = [...byId("inventario").querySelectorAll("button:not(:disabled),input,select")]
    .filter(control => control.getClientRects().length);
  const first = controls[0], last = controls[controls.length - 1];
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
});
document.querySelector(".skip").addEventListener("click", event => {
  event.preventDefault(); byId("main").focus();
});
compact.addEventListener("change", () => { state.drawerOpen = false; updateDrawer(); });
// As rotas correspondem a painéis. A rolagem nativa para a âncora ocultaria
// a identificação da caixa e a navegação ao alternar de painel.
for (const link of document.querySelectorAll(".mainnav a, .brand, #configure-link")) {
  if (visiting && ["#configuracao", "#backups"].includes(link.hash)) {
    link.href = "/banca/operador";
    link.title = "Entre como operador para acessar " + link.textContent;
    continue;
  }
  link.addEventListener("click", event => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(link.hash.slice(1));
  });
}
window.addEventListener("hashchange", route);

const unassigned = "@unassigned";
function siteOptions(data) {
  const sites = [...(data.sites || [])];
  const ids = new Set(sites.map(site => site.id));
  const all = [...data.nodes, ...data.catalog];
  if (!sites.length || all.some(node => !ids.has(node.site))) {
    sites.push({id:unassigned, name:sites.length ? "Sem site atribuído" : "Sem site cadastrado"});
  }
  return sites;
}
async function setSite(id) {
  const control = byId("site-select");
  if (state.reading || work.targetLocked()) { control.value = state.site; return; }
  if (!state.sites.some(site => site.id === id)) return;
  const epoch = ++state.siteEpoch;
  const data = state.scenario;
  const valid = new Set(state.sites.map(site => site.id));
  const belongs = n => (valid.has(n.site) ? n.site : unassigned) === id;
  clearPortDetail();
  chassis.set(null, null, null);
  state.request++; state.site = id; state.selected = null; state.port = null;
  terminal.selectionChanged();
  state.nodes = data.nodes.filter(belongs); state.catalog = data.catalog.filter(belongs);
  const ids = new Set(state.nodes.map(n => String(n.id)));
  state.links = (data.links || []).filter(link => ids.has(String(link.a)) && ids.has(String(link.b)));
  state.loopback = ids.has(String(data.loopback?.node)) ? data.loopback : null;
  state.snapshots.clear(); state.errors.clear(); state.page = 1; state.catalogOpen = null;
  if (!visiting) work.changeTarget();
  byId("site-select").value = id;
  for (const key of ["search","role","status","platform","inventory-scope","map-search"]) byId(key).value = "";
  byId("topo-feedback").textContent = "";
  byId("inventory-scope-field").hidden = !state.catalog.length;
  try { localStorage.setItem("atlas.site:" + (data.name || data.mode), id); } catch { /* Fluxo sem armazenamento local. */ }
  refresh();
  const first = state.nodes.find(n => n.role === "core") || state.nodes[0];
  if (!first) return;
  await select(String(first.id));
  if (visiting || epoch !== state.siteEpoch) return;
  if (state.view === "configuracao") work.open(state.view);
  const others = state.nodes.filter(item => item !== first && !unregistered(item) && ["online", "up", "observed"].includes(String(item.status).toLowerCase()));
  const loadCache = async () => {
    while (epoch === state.siteEpoch && others.length) {
      const item = others.shift(), key = String(item.id);
      try {
        const response = await request("/api/nodes/" + encodeURIComponent(key));
        if (epoch === state.siteEpoch && key !== state.selected && !state.snapshots.has(key)) remember(item, response);
      } catch { /* A seleção individual permite reler o alvo. */ }
    }
  };
  await Promise.all(Array.from({length:Math.min(4, others.length)}, loadCache));
  if (epoch === state.siteEpoch) refresh();
}
byId("site-select").addEventListener("change", event => setSite(event.target.value));
function loadScenario(data) {
  data.nodes ||= [];
  data.catalog = (data.catalog || []).map(item => ({...item, scope:"catalog"}))
    .sort((a,b) => a.name.localeCompare(b.name, "pt-BR", {numeric:true}));
  state.scenario = data; state.mode = data.mode;
  state.sites = siteOptions(data);
  const control = byId("site-select");
  control.replaceChildren(...state.sites.map(site => new Option(site.name, site.id)));
  byId("catalog-notice").hidden = !data.catalog_error;
  byId("catalog-notice").textContent = data.catalog_error || "";
  byId("site-new").hidden = visiting;
}
async function start() {
  updateDrawer(); route();
  const data = await request("/api/scenario");
  if (visiting !== (data.mode === "visita")) { location.replace("/"); return; }
  loadScenario(data);
  document.body.classList.toggle("fixture-mode", fixture());
  byId("env-name").replaceChildren(el("i"), document.createTextNode("Ambiente local"));
  let saved;
  try { saved = localStorage.getItem("atlas.site:" + (data.name || data.mode)); } catch { /* Opcional. */ }
  const initial = [saved, data.default_site, state.sites[0].id].find(id => state.sites.some(site => site.id === id));
  await setSite(initial);
}
start().catch(error => {
  byId("fatal").hidden = false;
  tell("fatal", error.message, true);
});
