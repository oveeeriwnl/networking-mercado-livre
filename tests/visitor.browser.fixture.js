// Apenas o desenho público é fornecido ao navegador, inclusive ao abrir uma âncora privada.
document.documentElement.dataset.access = "visitante";
const report = document.createElement("output");
report.id = "qa-result";
document.body.append(report);
const byId = id => document.getElementById(id);
const check = (ok, message) => { if (!ok) throw Error(message); };
const calls = [];
const nodes = ["core", "access"].map((role, index) => ({
  id:role, name:role.toUpperCase(), role, ip:"192.0.2." + (index + 1),
  platform:"Cisco IOL L2", site:"site-demo", profile:"cisco-ios"
}));
window.fetch = async (url, {method = "GET"} = {}) => {
  calls.push([method, url]);
  check(method === "GET" && url === "/api/scenario", "Consulta privada em visita");
  return Response.json({name:"Visita ao Site Demo", mode:"visita", default_site:"site-demo",
    sites:[{id:"site-demo", name:"Site Demo Cisco"}], nodes,
    links:[{a:"core", a_port:"Ethernet0/1", b:"access", b_port:"Ethernet0/1"}]});
};
try {
  await import("./campus.js");
  for (let n = 0; !byId("inventory-rows").querySelector("button") && n < 100; n++)
    await new Promise(resolve => setTimeout(resolve, 10));
  check(!byId("bancada").hidden && location.hash === "#bancada", "A âncora privada não voltou à bancada");
  check(!byId("visitor-entry").hidden && byId("visitor-entry").pathname === "/banca/operador", "Entrada privada ausente");
  for (const id of ["read", "open-cli-shortcut", "configure-link"])
    check(byId(id).hidden, "Ação privada no cabeçalho: " + id);
  document.querySelector('[data-node="access"]').click();
  check(byId("unit-name").textContent === "ACCESS", "Seleção de nó declarado falhou");
  document.querySelector('.mainnav a[href="#mapa"]').click();
  check(!byId("mapa").hidden && byId("topo-summary").textContent.includes("1 enlace"), "Mapa do projeto ausente");
  check(calls.length === 1, "Houve consulta extra ao navegar no mapa");
  report.textContent = "ok";
} catch (err) { report.textContent = err.message; }
