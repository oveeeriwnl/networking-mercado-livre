// Cenário exclusivo da regressão de navegador: quatro alvos e 56 fichas sintéticas.
const byId = id => document.getElementById(id);
const ids = () => [...byId("inventory-rows").querySelectorAll("button")].map(row => row.dataset.key);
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
const calls = [];
window.fetch = async (url, options = {}) => {
  calls.push([options.method || "GET", url]);
  if (url === "/api/scenario") return Response.json({mode:"fixture", nodes, links:[], catalog:records});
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
  report.textContent = "ok";
} catch (error) { report.textContent = error.message; }
