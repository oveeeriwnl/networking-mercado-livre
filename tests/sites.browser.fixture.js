// Respostas sintéticas para testar o frontend. Não representam um equipamento em execução.
const get = id => document.getElementById(id);
const check = (ok, text) => { if (!ok) throw Error(text); };
const report = document.createElement("output"); report.id = "qa-result"; document.body.append(report);
const sites = ["norte", "sul", "vazio"].map(id => ({id, name:"Galpão " + id}));
const nodes = ["n1", "n2", "s1"].map((id, i) => ({
  id, name:id.toUpperCase(), ip:"192.0.2." + (i+1), role:"switch", platform:"Linux bridge",
  profile:"ml-linux-switch", transport:"NETCONF / SSH", site:i === 2 ? "sul" : "norte"
}));
const links = [
  {a:"n1", a_port:"swp1", b:"n2", b_port:"swp1"}, {a:"n1", a_port:"swp2", b:"s1", b_port:"swp2"}
];
const catalog = [{id:"catalog:x", name:"Arquivo sul", ip:"192.0.2.20", site:"sul", platform:"Consultivo"}];
const calls = [], history = [];
let delay = null, release = null, granted = false;
const late = new Promise(done => { release = done; });
const suffix = window.sessionStorage.getItem("sites.qa.reload");
const record = {id:"linux-teste", hostname:"s1", profile:"ml-linux-switch", sha256:"1".repeat(64),
  source:"running", bytes:32, created_at:"2026-01-01T00:00:00Z", serial:"QA"};
window.fetch = async (url, options = {}) => {
  const method = options.method || "GET";
  calls.push([method,url]);
  if (url === "/api/scenario") return Response.json({name:"sites.qa",mode:"linux",sites,default_site:"norte",nodes,links,catalog});
  if (url === "/api/session") return Response.json({mode:"banca",authorized:granted,expires_in:granted?600:0});
  const match = /^\/api\/nodes\/([ns][12])(?:\/(backups|read))?$/.exec(url);
  check(match, "Requisição inesperada: " + url);
  const node = nodes.find(n => n.id === match[1]);
  if (match[2] === "backups") {
    if (method === "POST") { check(granted,"Backup sem sessão"); history.push(record); return Response.json({backup:record}); }
    return Response.json({backups:history});
  }
  if (node.id === delay) await late;
  const hostname = match[2] === "read" ? node.name + "-lido" : node.name;
  return Response.json({node,snapshot:{hostname,observed_at:"2026-01-01T00:00:00Z",neighbors:node.id === "n1"
    ? [{source:"lldp",local_port:"swp2",remote_name:"S1",remote_port:"swp2"}] : [],
    interfaces:{swp1:{admin:"up",oper:"up",mode:"access",access_vlan:20}},
    capabilities:["urn:ietf:params:netconf:capability:candidate:1.0"],vlans:{20:"Voz"}}});
};
const wait = async (predicate, message) => {
  for (let i=0; i<100; i++) {
    if (predicate()) return;
    await new Promise(resolve => setTimeout(resolve,10));
  }
  throw Error(message);
};
function setSite(value) { get("site-select").value = value; get("site-select").dispatchEvent(new Event("change")); }
function find(term) { get("search").value = term; get("search").dispatchEvent(new Event("input")); }
function show(name) { document.querySelector('.mainnav a[href="#' + name + '"]').click(); }
try {
  await import("./campus.js");
  if (suffix) {
    await wait(() => get("unit-name").textContent === "S1","Preferência do galpão perdida ao recarregar");
    check(get("site-select").value === "sul" && !get("inventory-rows").textContent.includes("N1"),"Restaurou dados de outro galpão");
    report.textContent = "ok";
  } else {
    await wait(() => get("source-name").textContent.includes("get-config"),"Faltou leitura inicial");
    check(get("studio").hidden && !get("bridge-ports").hidden && get("bridge-ports").textContent.includes("swp1"),"Perfil de chassi incorreto");
    check(get("inv-total").textContent === "2 equipamentos","Inventário incluiu outro galpão");
    show("mapa");
    check(get("topo-summary").textContent.includes("2 equipamentos · 1 enlace") && !get("topo-edges").textContent.includes("S1"),"Mapa incluiu nó/enlace externo");
    // Uma resposta de consulta pode chegar depois da troca para a localidade vazia.
    delay = "n2";
    document.querySelector('[data-node="n2"]').click();
    setSite("vazio"); release(); await new Promise(resolve => setTimeout(resolve,30));
    check(!get("site-empty").hidden && get("asset-head").hidden && get("topo-edges").textContent.includes("Nenhum enlace"),"Seleção antiga reapareceu no vazio");
    check(!get("inventory-rows").querySelector("button") && !get("topo-inspect").textContent, "Inventário ou detalhe antigos no galpão vazio");
    setSite("sul"); show("bancada");
    await wait(() => get("unit-name").textContent === "S1" && !get("bridge-ports").hidden,"Troca para o sul");
    find("n1"); check(!get("inventory-rows").querySelector("button"),"Busca vazou equipamentos");
    find("arquivo"); check(get("inventory-rows").textContent.includes("Arquivo sul"),"Catálogo local ausente");
    find("");
    show("configuracao");
    get("reread").click();
    await wait(() => get("host").value === "S1-lido" && !get("reread").disabled,"Hostname observado não chegou ao rascunho virgem");
    get("host").value = "Nome-proposto"; get("host").dispatchEvent(new Event("input", {bubbles:true}));
    get("reread").click();
    await wait(() => !get("reread").disabled,"Releitura após editar");
    check(get("host").value === "Nome-proposto","Releitura apagou o rascunho do operador");
    show("backups");
    await wait(() => get("history").textContent.includes("Nenhum backup"),"Histórico vazio");
    get("make-backup").click();
    await wait(() => get("backup-msg").textContent.includes("Abrir Atlas Banca"),"Faltou acesso ao login no perfil banca");
    check(!get("unlock-box").open && !history.length,"O perfil banca pediu código ou criou backup sem sessão");
    granted = true; get("make-backup").click();
    await wait(() => get("history").textContent.includes(record.sha256),"O recibo de backup autenticado não apareceu");
    check(!get("unlock-box").open && history.length === 1 && get("history").textContent.includes("NETCONF get-config"),"Backup pediu código ou rotulou como IOS");
    check(!calls.some(([,url]) => ["/api/unlock","/api/session/pair"].includes(url)),"Acionou autorização antiga");
    window.sessionStorage.setItem("sites.qa.reload", "1");
    location.reload();
  }
} catch (error) { report.textContent = error.message; }
