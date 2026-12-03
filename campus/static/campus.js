import { ChassisView } from "./scene.js";
import { operations } from "./operations.js";
import { topology } from "./topology.js";

const byId = id => document.getElementById(id);
const token = document.querySelector('meta[name="noc-token"]').content;
const roleNames = {core: "Núcleo", access: "Acesso", router: "Roteador"};
const roleIcons = {core: "core", access: "switch", router: "router"};
const viewNames = {bancada: "Bancada", mapa: "Topologia", configuracao: "Configuração", backups: "Backups"};
const compact = window.matchMedia("(max-width: 760px)");
const clock = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit",
  minute: "2-digit", second: "2-digit", timeZone: "UTC"
});
const state = {
  nodes: [], links: [], loopback: null, selected: null, mode: null,
  snapshots: new Map(), errors: new Map(), page: 1, port: null, request: 0,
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
function stateOf(item) {
  switch (String(item.status || "").toLowerCase()) {
    case "online": case "up": case "observed": return {text: "Online", css: "online"};
    case "indisponivel": case "indisponível": case "unavailable": case "offline": return {text: "Indisponível", css: "offline"};
    default: return {text: "Desconhecido", css: "unknown"};
  }
}
function remember(item, response) {
  const id = String(item.id);
  if (response.node) Object.assign(item, response.node);
  if (response.snapshot) {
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
const chassis = new ChassisView("", name => {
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
  setBusy: busy => { byId("read").disabled = busy || state.reading; }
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
  const all = state.nodes;
  enumerateFilter("role", all.map(n => roleNames[n.role] || n.role));
  enumerateFilter("status", all.map(n => stateOf(n).text));
  enumerateFilter("platform", all.map(n => n.platform));
  const query = byId("search").value.trim().toLocaleLowerCase("pt-BR");
  const role = byId("role").value, status = byId("status").value, platform = byId("platform").value;
  const hits = all.filter(n => {
    const values = [n.name, n.ip, n.serial, n.serial_declared, n.observed_hostname];
    return (!role || role === (roleNames[n.role] || n.role)) && (!status || status === stateOf(n).text)
      && (!platform || platform === n.platform)
      && (!query || values.filter(Boolean).some(value => String(value).toLocaleLowerCase("pt-BR").includes(query)));
  });
  const size = Number(byId("page-size").value) || 10;
  const pages = Math.max(1, Math.ceil(hits.length / size));
  state.page = Math.min(pages, Math.max(1, state.page));
  const restore = document.activeElement?.closest("#inventory-rows button")?.dataset.node;
  const list = byId("inventory-rows");
  list.replaceChildren();
  for (const item of hits.slice((state.page - 1) * size, state.page * size)) {
    const li = el("li"), button = el("button", null, "asset-row");
    const glyph = el("span", null, "asset-icon"), copy = el("span", null, "asset-row-copy");
    const status = stateOf(item), id = String(item.id);
    button.type = "button";
    button.dataset.node = id;
    button.dataset.role = item.role;
    button.setAttribute("aria-pressed", String(id === state.selected));
    button.setAttribute("aria-label", ["Abrir " + item.name, item.ip, roleNames[item.role] || item.role, status.text].join(", "));
    glyph.append(icon(roleIcons[item.role] || "switch"));
    const line = el("span", null, "row-meta");
    line.append(el("span", roleNames[item.role] || item.role || "Função desconhecida", "row-role"), el("code", item.ip));
    copy.append(el("strong", item.name), line);
    const dot = el("span", null, "state-dot " + status.css);
    dot.title = status.text;
    dot.setAttribute("aria-hidden", "true");
    button.append(glyph, copy, dot);
    button.addEventListener("click", async () => {
      if (!(await select(id))) return;
      if (compact.matches) closeDrawer(true);
    });
    li.append(button); list.append(li);
  }
  if (restore) Array.from(list.querySelectorAll("button")).find(button => button.dataset.node === restore)?.focus({preventScroll:true});
  if (!hits.length) list.append(el("li", "Nenhum equipamento atende à busca e aos filtros.", "empty"));
  byId("inv-total").textContent = hits.length === all.length
    ? all.length + (all.length === 1 ? " equipamento" : " equipamentos")
    : hits.length + " de " + all.length + " equipamentos";
  byId("page").textContent = state.page + " / " + pages;
  byId("prev").disabled = state.page <= 1;
  byId("next").disabled = state.page >= pages;
}

function choosePort(name) {
  if (!Object.hasOwn(snapshot()?.interfaces || {}, name)) return;
  state.port = name;
  byId("interface-pick").value = name;
  renderPort();
  if (state.view === "bancada") chassis.set(node(), snapshot(), name);
}
function renderPort() {
  const data = snapshot()?.interfaces?.[state.port];
  const fields = byId("interface-info");
  if (!data) {
    fields.replaceChildren();
    return;
  }
  const mode = {access: "Access", trunk: "Trunk", routed: "Roteada"}[data.mode];
  const rows = [["Admin", data.admin?.toUpperCase()], ["Operacional", data.oper?.toUpperCase()], ["Modo", mode]];
  if (data.mode === "access") rows.push(["VLAN de acesso", data.access_vlan]);
  if (data.mode === "trunk") rows.push(["VLANs permitidas", data.allowed_vlans], ["VLAN nativa", data.native_vlan]);
  if (data.description) rows.push(["Descrição", data.description]);
  info(fields, rows);
}
function drawBench(n, s) {
  const ports = Object.keys(s?.interfaces || {}).sort((a,b) => a.localeCompare(b, "pt-BR", {numeric:true}));
  if (!ports.includes(state.port)) state.port = ports[0] || null;
  const menu = byId("interface-pick");
  menu.replaceChildren(...(ports.length ? ports.map(name => new Option(name, name)) : [new Option("Sem interfaces lidas", "")]));
  menu.value = state.port || "";
  menu.disabled = !ports.length;
  byId("port-count").textContent = ports.length + (ports.length === 1 ? " interface lida" : " interfaces lidas");
  renderPort();
  byId("profile-note").textContent = n.role === "router" ? "Roteador modular · frente ilustrativa" : "Switch virtual · frente ilustrativa";
  chassis.set(n, s, state.port);
  const serialMatch = s?.serial_match;
  const rows = [["Hostname lido", s?.hostname || "Sem leitura"], ["Plataforma declarada", n.platform],
    ["Serial cadastrado", s?.serial_declared || n.serial_declared || "Sem cadastro", "mono"],
    ["Serial lido", s?.serial || "Sem leitura", "mono"]];
  if (serialMatch != null) rows.push(["Conferência do serial", serialMatch ? "Coincidente" : "Divergente"]);
  if (String(state.loopback?.node) === String(n.id)) rows.push(["Loopback declarada", state.loopback.prefix, "mono"]);
  info(byId("specs"), rows);
  byId("specs").classList.toggle("identity-bad", serialMatch === false);
}

function refresh() {
  const item = node();
  if (!item) return;
  const s = snapshot();
  const status = stateOf(item);
  byId("unit-name").textContent = item.name;
  byId("unit-status").textContent = status.text;
  byId("unit-status").className = "status " + status.css;
  const role = el("span", null, "asset-role");
  role.dataset.role = item.role;
  role.append(icon(roleIcons[item.role] || "switch"), el("span", roleNames[item.role] || item.role || "Função desconhecida"));
  byId("asset-meta").replaceChildren(role, el("code", item.ip), el("span", item.platform));
  const source = fixture() ? (s ? "Leitura da demonstração" : "Cadastro da demonstração")
    : s ? "Leitura via " + (item.transport || "SSH / Netmiko") : "Cadastro · " + (item.transport || "SSH / Netmiko") + " sem leitura";
  byId("source-name").textContent = source;
  const timestamp = s?.observed_at, date = timestamp ? new Date(timestamp) : null;
  const time = byId("read-time");
  time.textContent = date && Number.isFinite(date.getTime()) ? clock.format(date) + " UTC" : "";
  if (time.textContent) time.dateTime = timestamp;
  else time.removeAttribute("datetime");
  byId("fixture").hidden = !fixture();
  byId("read").disabled = state.reading || work.locked();
  const problem = state.errors.get(state.selected);
  tell("unit-note", state.reading ? "Lendo a identidade e a configuração…" : problem, Boolean(problem));
  if (state.view === "bancada") drawBench(item, s);
  if (state.view === "mapa") map.render();
  drawInventory();
}
async function select(id) {
  id = String(id);
  if (state.reading || work.locked()) { tell("unit-note", "Aguarde a operação em andamento antes de trocar de equipamento."); return false; }
  const item = state.nodes.find(n => String(n.id) === id);
  if (!item) return false;
  const changed = state.selected !== id;
  if (changed) {
    state.selected = id; state.port = null;
    work.changeTarget();
  }
  refresh();
  const generation = ++state.request;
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
  state.reading = true; work.hidePrivate(); work.expire("Uma nova leitura exige uma nova prévia.");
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
  const view = Object.hasOwn(viewNames, hash) ? hash : hash === "operacoes" ? "configuracao" : "bancada";
  const switched = view !== state.view;
  if (switched) work.hidePrivate();
  state.view = view;
  for (const key of Object.keys(viewNames)) byId(key).hidden = key !== view;
  for (const link of document.querySelectorAll(".mainnav a")) {
    if (link.hash === "#" + view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  byId("view-label").textContent = viewNames[view];
  byId("configure-link").hidden = view === "configuracao";
  document.title = "Atlas Campus · " + viewNames[view];
  if (hash === "inventario") openInventory();
  refresh();
  if (node() && (view === "configuracao" || view === "backups") && switched) work.open(view);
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
for (const id of ["role", "status", "platform", "page-size"]) {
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
  link.addEventListener("click", event => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(link.hash.slice(1));
  });
}
window.addEventListener("hashchange", route);

async function start() {
  updateDrawer(); route();
  const data = await request("/api/scenario");
  state.nodes = data.nodes || []; state.links = data.links || []; state.loopback = data.loopback;
  state.mode = data.mode;
  document.body.classList.toggle("fixture-mode", fixture());
  byId("env-name").replaceChildren(el("i"), document.createTextNode(fixture() ? "Demonstração local" : "Laboratório local"));
  if (!state.nodes.length) throw new Error("O cenário não possui equipamentos cadastrados.");
  const first = state.nodes.find(n => n.role === "core") || state.nodes[0];
  await select(String(first.id));
  if (state.view === "configuracao") work.open(state.view);
  // Apenas o cache HTTP, sem abrir conexões com equipamentos ao navegar.
  const others = state.nodes.filter(item => item !== first && stateOf(item).css === "online");
  const loadCache = async () => {
    while (others.length) {
      const item = others.shift(), id = String(item.id);
      try {
        const response = await request("/api/nodes/" + encodeURIComponent(id));
        if (id !== state.selected && !state.snapshots.has(id)) remember(item, response);
      } catch { /* A seleção individual apresenta a falha e permite reler. */ }
    }
  };
  await Promise.all(Array.from({length: Math.min(4, others.length)}, loadCache));
  refresh();
}
start().catch(error => {
  byId("fatal").hidden = false;
  tell("fatal", error.message, true);
});
