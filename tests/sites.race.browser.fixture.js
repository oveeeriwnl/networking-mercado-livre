// Fixture de navegador: nenhuma chamada chega a um switch, SSH ou NETCONF.
const get = id => document.getElementById(id);
const report = document.createElement("output");
report.id = "qa-result";
document.body.append(report);
const trace = document.createElement("output");
trace.id = "qa-race";
document.body.append(trace);
const assert = (value, message) => { if (!value) throw Error(message); };
const nodes = ["a", "b"].map((site, i) => ({
  id:"sw-" + site, name:"SW-01", site, ip:"192.0.2." + (10+i), role:"switch", platform:"Fixture"
}));
const calls = [], delayed = new Map(), snapshots = {a:[], b:[]};
let holdSession = false, finishSession = null, finishBackup = null;
const pause = () => new Promise(resolve => setTimeout(resolve, 10));
async function until(condition, message) {
  for (let i=0; i<100; i++) { if (condition()) return; await pause(); }
  throw Error(message);
}
window.fetch = async (url, options = {}) => {
  const method = options.method || "GET";
  calls.push({method, url});
  if (url === "/api/scenario")
    return Response.json({name:"galpoes-homonimos",mode:"fixture",sites:[{id:"a",name:"A"},{id:"b",name:"B"}],default_site:"a",nodes,links:[]});
  if (url === "/api/session") {
    if (holdSession) await new Promise(resolve => { finishSession = resolve; });
    return Response.json({mode:"banca",authorized:true,expires_in:900});
  }
  const match = /^\/api\/nodes\/sw-([ab])(?:\/(preview|apply|backups))?$/.exec(url);
  assert(match, "Rota inesperada: " + url);
  const [,site,op] = match, node = nodes.find(n => n.site === site);
  if (!op) return Response.json({node,snapshot:{hostname:node.name,serial:"SER-" + site,observed_at:"2026-01-01T00:00:00Z",interfaces:{},vlans:{1:"BASE-" + site}}});
  if (op === "preview") {
    return new Promise(resolve => delayed.set(site, resolve));
  }
  if (op === "backups" && method === "GET") return Response.json({backups:snapshots[site]});
  if (op === "backups" && method === "POST") {
    const backup = {id:"copia-" + site,hostname:node.name,serial:"SER-" + site,source:"running",created_at:"2026-01-01T00:00:00Z",bytes:8,sha256:"1".repeat(64)};
    await new Promise(resolve => { finishBackup = resolve; });
    snapshots[site].push(backup);
    return Response.json({backup});
  }
  throw Error("A ação não devia ter sido enviada: " + op + " " + site);
};
async function site(value) {
  const control = get("site-select");
  assert(!control.disabled, "Seletor bloqueado enquanto a prévia somente leitura aguarda");
  control.value = value;
  control.dispatchEvent(new Event("change", {bubbles:true}));
  await until(() => control.value === value && get("asset-meta").textContent.includes(nodes.find(n=>n.site===value).ip) && get("observed-vlans").textContent.includes("BASE-" + value),
    "O galpão selecionado não carregou sua própria caixa");
}
function complete(site, error=false) {
  const reply = error ? Response.json({error:"ERRO-ANTIGO-DE-A"},{status:409}) : Response.json({
    token:"SIMULADO-" + site,expires_in:300,rows:[{item:"VLAN 20",expected:"PATCH-" + site,observed:null,status:"faltando"}],patch:["PATCH-" + site]
  });
  const finish = delayed.get(site);
  assert(finish, "Sem consulta pendente de " + site);
  delayed.delete(site);
  finish(reply);
}
function noPatch() {
  assert(get("patch-box").hidden && get("diff-box").hidden && get("apply-box").hidden && get("apply").disabled,
    "Resultado ou aplicação indevidos no alvo selecionado");
  assert(!get("edit-msg").textContent.includes("ERRO-ANTIGO"),"Erro de outro contexto visível");
}
async function startPreview(site) {
  get("preview").click();
  await until(() => delayed.has(site),"Prévia não despachada para " + site);
}
try {
  await import("./campus.js");
  await until(() => get("host").value === "SW-01" && get("observed-host").textContent === "SW-01","Carregar caixa A");
  await startPreview("a");
  await site("b");
  await startPreview("b");
  complete("a");
  await pause();
  noPatch();
  assert(get("preview").disabled,"O finally de A desbloqueou a consulta ainda pendente de B");
  get("apply").click();
  complete("b");
  await until(() => get("patch").textContent === "PATCH-b" && !get("preview").disabled,"Mostrar apenas a prévia própria de B");
  // B tem uma prévia válida. Mudar de alvo entre a confirmação e a resposta
  // de sessão deve invalidar até essa aplicação já iniciada pelo operador.
  holdSession = true;
  get("confirm").click();
  assert(!get("apply").disabled,"A prévia de B não pôde ser confirmada");
  get("apply").click();
  await until(() => finishSession !== null,"Consulta de autorização antes do apply");
  await site("a");
  holdSession = false;
  finishSession();
  await pause();
  noPatch();
  await startPreview("a");
  await site("b");
  await site("a");
  complete("a",true);
  await pause();
  noPatch();
  await site("b");
  document.querySelector('.mainnav a[href="#backups"]').click();
  await until(() => get("history").textContent.includes("Nenhum backup"),"Histórico de B");
  get("make-backup").click();
  await until(() => finishBackup !== null,"Backup de B despachado");
  assert(get("site-select").disabled,"Seletor liberado durante a gravação de backup");
  finishBackup();
  await until(() => get("backup-msg").textContent.includes("copia-b"),"Recibo próprio de B");
  assert(snapshots.a.length===0 && snapshots.b.length===1,"Destino de backup incorreto");
  assert(!calls.some(x=>x.url.endsWith("/apply")),"Apply obsoleto foi despachado");
  trace.textContent = JSON.stringify({modo:"fixture",nome:"SW-01",ids:nodes.map(n=>n.id),previas:calls.filter(x=>x.url.endsWith("/preview")).map(x=>x.url),retorno_tardio_ignorado:true,erro_retorno_a_b_a_ignorado:true,apply_obsoleto:calls.filter(x=>x.url.endsWith("/apply")).length,apply_iniciado_antes_da_troca:true,backup:calls.filter(x=>x.method==="POST" && x.url.endsWith("/backups")).map(x=>x.url)});
  report.textContent = "ok";
} catch (error) { report.textContent = error.message; }
