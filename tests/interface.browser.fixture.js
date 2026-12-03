// Respostas sintéticas para o Chrome. A fixture não abre conexão com equipamentos.
const byId = id => document.getElementById(id);
const result = document.createElement("output");
result.id = "qa-result";
document.body.append(result);
const assert = (condition, text) => { if (!condition) throw Error(text); };
const sleep = (ms = 10) => new Promise(done => setTimeout(done, ms));
async function until(predicate, reason) {
  for (let i = 0; i < 120; i++) { if (predicate()) return; await sleep(); }
  throw Error(reason);
}
const nodes = [
  {id:"a", name:"ACCESS-01", site:"site-demo", role:"core", profile:"cisco-ios", platform:"Cisco IOL L2"},
  {id:"b", name:"ACCESS-01", site:"site-demo", role:"access", profile:"cisco-ios", platform:"Cisco IOL L2"},
  {id:"c", name:"R1", site:"site-demo", role:"router", profile:"cisco-ios", platform:"Cisco IOL", enrollment:"unavailable"},
  {id:"e", name:"CORE-02", site:"site-demo",role:"core",profile:"cisco-ios",platform:"Cisco IOL L2",enrollment:"enrolled"},
  {id:"v", name:"IOSvL2", site:"site-demo", role:"access", profile:"cisco-ios", platform:"Cisco IOSvL2"},
  {id:"s", name:"S1", site:"galpao", role:"switch", profile:"ml-linux-switch", platform:"Linux bridge"}
];
const ports = {
  "Ethernet0/2":{admin:"down",oper:"down",mode:"access",access_vlan:20,description:"bancada 2"},
  "Ethernet0/3":{admin:"up",oper:"down",mode:"trunk",native_vlan:1,allowed_vlans:"10,20,50"},
  "Loopback0":{admin:"up",oper:"up",mode:"routed",ipv4:"192.0.2.9/32"}
};
const reads = [], urls = [];
let release, pause = false, wrongTarget = false;
window.fetch = async (url, options = {}) => {
  urls.push(url);
  if (url === "/api/scenario") return Response.json({name:"ensaio-portas",mode:"integrado",
    sites:[{id:"site-demo",name:"Site Demo"},{id:"galpao",name:"Galpão"}], default_site:"site-demo", nodes, links:[]});
  if (url === "/api/session") return Response.json({mode:"banca",authorized:true});
  const route = /^\/api\/nodes\/([abcsev])(?:\/(interface-detail|read))?$/.exec(url);
  assert(route, "Requisição inesperada");
  const [,id,action] = route;
  const node = nodes.find(n => n.id === id);
  if (id === "e") return Response.json({node,snapshot:null});
  if (action === "interface-detail") {
    const args = JSON.parse(options.body);
    assert(options.method === "POST" && options.headers["X-NOC-Token"] === "local" &&
      options.credentials === "same-origin" && Object.keys(args).join() === "interface", "Consulta sem vínculo com a sessão e a interface");
    const name = args.interface;
    reads.push({id,name});
    if (pause) await new Promise(done => { release = done; });
    return Response.json({...ports[name], device_id:wrongTarget ? "x" : id, interface:name, hostname:node.name,
      stanza:"interface " + name + "\n description TESTE-" + id, observed_at:"2026-01-01T00:00:30Z",
      config_source:"show running-config", operational_source:["show interfaces"], evidence_type:"fixture"});
  }
  const state = {hostname:node.name,serial:"QA-" + id, observed_at:new Date(Date.now()-360000).toISOString(),
    evidence_type:"fixture", version:"Cisco IOS bancada sintética",
    interfaces:node.id === "s" ? {swp1:{admin:"up",oper:"up",mode:"access",access_vlan:1}} : node.id === "v" ? {
      "GigabitEthernet0/3":ports["Ethernet0/3"], "Gi1/7":{oper:"up"}, "Loopback0":ports.Loopback0
    } : ports};
  // Resposta de cache antiga em nó que perdeu matrícula: nada dela pode ser selecionável.
  return Response.json({node, snapshot:state});
};
const change = (id,value) => { const e=byId(id); e.value=value; e.dispatchEvent(new Event("change")); };
const select = id => document.querySelector('[data-node="' + id + '"]').click();
const clickSection = () => byId("port-cli").querySelector("summary").click();
try {
  await import("./campus.js");
  await until(() => !byId("interface-pick").disabled && byId("interface-pick").value === "Ethernet0/2", "Sem leitura da caixa A");
  assert(!byId("open-cli-shortcut").hidden && !byId("fixture").hidden, "Fonte simulada ou atalho ausente na caixa Cisco");
  assert(byId("scene-port-state").textContent.includes("Leitura anterior") && byId("port-reading").textContent.includes("CLI simulada"),"Leitura antiga sem data/fonte");
  assert(byId("interface-info").textContent.includes("Administrativamente desligada"), "Admin down não foi distinguido");
  assert(reads.length === 0, "O Atlas abriu uma seção privada automaticamente");
  byId("view-mode").click();
  await until(() => document.querySelectorAll("#flat-chassis .flat-port-hit").length === 2, "A face deve criar somente dois botões de portas Ethernet observadas");
  assert(!document.querySelector('[data-port-name="Loopback0"]'),"Loopback virou baia física");
  document.querySelector('button.flat-port-hit[data-port-name="Ethernet0/3"]').click();
  assert(byId("interface-pick").value === "Ethernet0/3" && byId("interface-info").textContent.includes("Habilitada, sem link") &&
    byId("interface-info").textContent.includes("10,20,50"), "Porta vizinha ou VLANs divergentes");
  wrongTarget = true; clickSection();
  await until(() => byId("port-cli-source").textContent.includes("não corresponde"), "Aceitou uma resposta de outra caixa");
  assert(!byId("port-cli-stanza").textContent, "Vazou trecho da caixa incorreta");
  clickSection(); await sleep();
  wrongTarget = false; pause = true; clickSection();
  await until(() => release, "Não enviou consulta à porta");
  select("b");
  await until(() => byId("specs").textContent.includes("QA-b"), "Troca de homônimos não mudou o serial");
  pause = false; release(); await sleep();
  assert(!byId("port-cli").open && !byId("port-cli-stanza").textContent, "Um retorno tardio da caixa A apareceu na caixa B");
  change("interface-pick","Loopback0");
  assert(byId("interface-info").textContent.includes("192.0.2.9/32"), "Endereço da interface roteada ausente");
  clickSection();
  await until(() => byId("port-cli-stanza").textContent.includes("TESTE-b"), "Faltou a seção exata da caixa B");
  assert(byId("port-cli-source").textContent.includes("show running-config / show interfaces"),"Proveniência da configuração/telemetria ausente");
  assert(reads.at(-1).id === "b" && reads.at(-1).name === "Loopback0", "Requisição usou nome de exibição como identidade");
  select("v");
  await until(() => document.querySelector('button.flat-port-hit[data-port-name="GigabitEthernet0/3"]'), "IOSvL2 não vinculou a baia ao adaptador observado");
  assert(document.querySelectorAll(".flat-port-hit").length === 1 && Array.from(byId("interface-pick").options).some(o=>o.value === "Gi1/7"),
    "Adaptador fora do perfil deve permanecer consultável apenas na lista lógica");
  select("c");
  await until(() => byId("unit-status").textContent === "Não provisionado" && byId("interface-pick").disabled &&
    !document.querySelector("#flat-chassis .flat-port-hit"), "Matrícula ausente deixou telemetria acionável");
  assert(!byId("open-cli-shortcut").hidden && byId("port-cli").hidden && !byId("port-cli-stanza").textContent, "Nó offline herdou uma seção privada");
  const labels = [byId("source-name").textContent, byId("profile-note").textContent, byId("specs").textContent,
    document.querySelector('[data-node="c"]').textContent];
  assert(labels.every(t=>t.includes("Imagem não verificada")) &&
    byId("asset-meta").textContent.includes("Perfil previsto · Cisco IOL"),"O perfil previsto parece uma imagem observada");
  assert(["modelo previsto","Imagem não verificada"].every(s => byId("flat-chassis").querySelector(".flat-label").textContent.includes(s)),
    "Plaqueta da imagem não verificada");
  byId("open-cli-shortcut").click();
  await until(() => byId("device-console").open,"CLI indisponível deve abrir diagnóstico");
  assert(byId("console-origin").textContent.includes("Não provisionado · Imagem não verificada") && byId("console-run").disabled &&
    !byId("console-output").textContent && !urls.includes("/api/nodes/c/console"),"Diagnóstico de CLI tentou conectar ou simulou sessão");
  byId("console-close").click();
  document.querySelector('.mainnav a[href="#mapa"]').click();
  await until(() => byId("topo-inspect").textContent.includes("Imagem não verificada"), "Rótulo da imagem faltando no mapa");
  assert(byId("topo-inspect").textContent.includes("Plataforma prevista") &&
    document.querySelector('[data-focus-key="node/c"] .topo-function').textContent === "Não provisionado", "O nó declarou imagem ativa no mapa");
  document.querySelector('.mainnav a[href="#configuracao"]').click();
  assert(byId("reading-origin").textContent.includes("Não provisionado · Imagem não verificada"), "Origem incorreta na configuração");
  document.querySelector('.mainnav a[href="#bancada"]').click();
  select("e");
  await until(() => byId("unit-status").textContent === "Matriculado · sem leitura" &&
    byId("source-name").textContent.includes("Imagem não verificada"), "Matrícula SSH confundida com boot");
  assert(byId("site-select").getAttribute("aria-label") === "Selecionar site" &&
    byId("site-select").parentElement.firstChild.textContent.trim() === "Site", "Rótulo do seletor de sites");
  change("site-select","galpao");
  await until(() => byId("bridge-ports").textContent.includes("swp1"), "Faltou a visão do bridge");
  assert(byId("studio").hidden && byId("port-cli").hidden && byId("open-cli-shortcut").hidden &&
    !byId("source-name").textContent.includes("Imagem não verificada") && byId("site-select").selectedOptions[0].text === "Galpão",
    "Linux herdou o estado do Cisco ou perdeu seu nome cadastrado");
  result.textContent = "ok";
} catch(error) {
  result.textContent = [error.message, byId("view-mode").textContent, byId("studio").clientWidth + "x" + byId("studio").clientHeight,
    byId("flat-chassis").childElementCount, getComputedStyle(byId("chassis")).display, document.visibilityState].join(" | ");
} finally { navigator.sendBeacon("/frames-done"); }
