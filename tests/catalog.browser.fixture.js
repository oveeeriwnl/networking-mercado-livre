// Cenário exclusivo da regressão de navegador: quatro alvos e 56 fichas sintéticas.
const byId = id => document.getElementById(id);
const ids = () => [...byId("inventory-rows").querySelectorAll(".asset-row")].map(row => row.dataset.key);
function expect(ok, message) { if (!ok) throw Error(message); }
function set(id, value, event = "change") {
  const field = byId(id); field.value = value; field.dispatchEvent(new Event(event, {bubbles:true}));
}
const nodes = ["CORE-01","ACCESS-01","ACCESS-02","R1"].map((name,i) => ({
  id:name.toLowerCase(), name, ip:"198.51.100."+(i+1), role:["core","access","access","router"][i],
  platform:"Ensaio", status:i ? "declarado" : "online", serial_declared:"ALVO-"+(i+1)
}));
const records = Array.from({length:56}, (_,index) => {
  const i = index + 1, suffix = String(i).padStart(2, "0");
  return {id:"catalog:qa-"+suffix, name:"Pavilhão "+(i % 2 ? "Norte " : "Sul ")+suffix,
    ip:"192.0.2."+i, role:i % 2 ? "core" : "access", platform:i % 4 ? "Família B" : "Família A",
    serial_declared:"SN-QA-"+suffix};
});
const sites = [{id:"origem", name:"Origem"}];
for (const row of [...nodes, ...records]) row.site = "origem";
const calls = [];
let failNextScenario = false;
const until = async (condition, message) => {
  for (let i = 0; i < 100; i++) {
    if (condition()) return;
    await new Promise(resolve => setTimeout(resolve, 10));
  }
  throw Error(message);
};
window.fetch = async (url, options = {}) => {
  calls.push([options.method || "GET", url]);
  if (url === "/api/scenario") {
    if (failNextScenario) {
      failNextScenario = false;
      return Response.json({error:"Leitura indisponível"}, {status:503});
    }
    return Response.json({mode:"fixture", sites, nodes, links:[], catalog:records});
  }
  if (url === "/api/sites") {
    const {name} = JSON.parse(options.body);
    if (sites.some(site => site.name === name)) return Response.json({error:"Nome de site em uso"}, {status:409});
    const site = {id:"novo-id-persistido", name};
    sites.push(site); failNextScenario = true;
    return Response.json({site}, {status:201});
  }
  if (url.startsWith("/api/inventory/")) {
    const key = decodeURIComponent(url.slice("/api/inventory/".length));
    const row = [...nodes, ...records].find(r => r.id === key);
    expect(row && options.method === "POST", "Editor salvou em uma ficha inexistente");
    Object.assign(row, JSON.parse(options.body));
    return Response.json({node:row});
  }
  const found = nodes.find(n => url === "/api/nodes/"+n.id);
  if (found) return Response.json({node:found, snapshot:null});
  throw Error("Requisição fora do cenário de teste");
};
const report = document.createElement("output");
report.id = "qa-result"; document.body.append(report);
try {
  await import("./campus.js");
  for (let n = 0; !byId("inv-total").textContent && n < 150; n++) await new Promise(done => setTimeout(done,10));
  expect(byId("inv-total").textContent === "60 equipamentos" && ids().length === 10, "Carregamento de 60 registros");
  byId("filters-toggle").click();
  set("page-size","5"); set("inventory-scope","catalog"); set("role","Acesso");
  set("platform","Família A"); set("status","Desconhecido");
  expect(byId("inv-total").textContent === "14 de 60 equipamentos", "Interseção dos filtros");
  const allPages = [...ids()];
  byId("next").click(); allPages.push(...ids()); byId("next").click(); allPages.push(...ids());
  expect(allPages.length === 14 && new Set(allPages).size === 14 && byId("next").disabled, "Paginação duplicada ou incompleta");
  expect(byId("page").getAttribute("aria-label") === "Registros 11 a 14 de 14", "Faixa da última página");
  const lastPageId = ids()[1], lastRecord = records.find(row => row.id === lastPageId);
  const editCard = id => byId("inventory-rows").querySelector('[data-edit-id="' + id + '"]');
  expect(!editCard(lastPageId).closest("button button"), "Botão de edição ficou aninhado");
  editCard(lastPageId).click();
  const form = byId("inventory-form"), currentName = () => form.elements.namedItem("name").value;
  expect(byId("inventory-editor").open && currentName() === lastRecord.name, "Ficha de outra página no editor");
  form.requestSubmit();
  await until(() => !byId("inventory-editor").open, "Ficha do catálogo não salvou");
  expect(calls.some(([method,url]) => method === "POST" && url === "/api/inventory/" + encodeURIComponent(lastPageId)), "Outro ID recebeu o cadastro");
  set("search","PAVILHAO SUL sn-qa-56","input");
  expect(ids().join() === "catalog:qa-56" && byId("page").textContent === "1 / 1", "Pesquisa de nome e série");
  set("search","192.0.2.56","input");
  expect(ids().join() === "catalog:qa-56","Busca por IP");
  const callCount = calls.length;
  byId("inventory-rows").querySelector("button").click();
  expect(byId("inventory-rows").textContent.includes("SN-QA-56") && byId("unit-name").textContent === "CORE-01",
    "Ficha consultiva deve abrir mostrando o serial e manter a seleção da bancada");
  expect(calls.length === callCount, "Abrir ficha consultiva fez uma requisição");
  set("status","Online");
  expect(!ids().length && byId("prev").disabled && byId("next").disabled, "Filtro sem resultados");
  set("search","","input"); set("status",""); set("platform",""); set("role",""); set("inventory-scope","target");
  expect(ids().join(",") === nodes.map(n => n.id).join(","), "O conjunto de alvos mudou");
  editCard("access-02").click();
  await until(() => byId("inventory-editor").open,"Editor do alvo operacional não abriu");
  expect(currentName() === "ACCESS-02" && byId("unit-name").textContent === "ACCESS-02", "Editar usou a seleção anterior");
  byId("inventory-cancel").click();

  byId("site-new").click();
  byId("site-name").value = "Origem"; byId("site-create-form").requestSubmit();
  await until(() => byId("site-create-message").textContent.includes("em uso"), "Conflito de site silencioso");
  byId("site-name").value = "Campus Sul"; byId("site-create-form").requestSubmit();
  await until(() => byId("site-submit").textContent === "Abrir site criado", "Falha ao recarregar gerou outro cadastro");
  byId("site-submit").click();
  await until(() => !byId("site-creator").open, "Site criado não foi selecionado");
  expect(sites.length === 2 && calls.filter(([,url]) => url === "/api/sites").length === 2, "Site duplicado após tentar abrir novamente");
  expect(byId("site-select").value === sites[1].id && !ids().length && !byId("site-empty").hidden, "Site novo trouxe registros de outra localidade");
  byId("inventory-new").click();
  expect(form.elements.namedItem("site").value === sites[1].id, "Cadastro não herdou o site novo");
  byId("inventory-cancel").click();
  document.querySelector('.mainnav a[href="#mapa"]').click();
  expect(byId("topo-edges").textContent.includes("Nenhum enlace") && !byId("topo-inspect").textContent, "Mapa trouxe enlaces do site anterior");
  report.textContent = "ok";
} catch (error) { report.textContent = error.message; }
