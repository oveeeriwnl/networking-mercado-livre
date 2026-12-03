// Servido exclusivamente pelo teste de navegador. A API em memória só reconhece uma caixa fictícia.
const byId = id => document.getElementById(id);
const next = () => new Promise(resolve => setTimeout(resolve, 10));
const dev = {id:"qa", name:"ACCESS-QA", ip:"192.0.2.20", role:"access", platform:"Fixture"};
const snap = {hostname:dev.name, observed_at:new Date().toISOString(), vlans:{}, interfaces:{}};
let finishRaw;
const calls = [];
function assert(ok, reason) { if (!ok) throw Error(reason); }
async function until(predicate, reason) {
  for (let n = 0; n < 150; n++) { if (predicate()) return; await next(); }
  throw Error(reason);
}
window.fetch = async (url, options = {}) => {
  calls.push([options.method || "GET", url]);
  const replies = {
    "/api/scenario":{mode:"fixture",nodes:[dev],links:[]},
    "/api/nodes/qa":{node:dev,snapshot:null},
    "/api/nodes/qa/read":{node:dev,snapshot:snap},
    "/api/unlock":{ok:true,expires_in:900}
  };
  if (url === "/api/nodes/qa/running") {
    await new Promise(resolve => { finishRaw = resolve; });
    return Response.json({hostname:dev.name,source:"show running-config",content:"CONTEUDO-FICTICIO"});
  }
  assert(Object.hasOwn(replies, url), "Requisição inesperada no teste");
  return Response.json(replies[url]);
};

const out = document.createElement("output");
out.id = "qa-result";
document.body.append(out);
try {
  await import("./campus.js");
  await until(() => byId("host").value === dev.name, "Seleção do alvo de teste falhou");
  await next();

  byId("reread").click();
  await until(() => byId("edit-msg").textContent.includes("Leitura atualizada"), "Releitura pelo editor falhou");
  assert(!byId("read").disabled, "Ler equipamento ficou desativado após Reler equipamento");
  byId("read").click();
  await until(() => calls.filter(([m,p]) => m === "POST" && p.endsWith("/read")).length === 2 && !byId("read").disabled,
    "Ler equipamento não iniciou uma segunda leitura");

  byId("private-reading").open = true;
  byId("open-raw").click();
  assert(byId("unlock-box").open && !finishRaw, "Running disponível sem autorização");
  byId("operator-code").value = "teste";
  byId("unlock-form").requestSubmit();
  await until(() => !byId("unlock-box").open && !byId("open-raw").disabled, "Autorização fictícia falhou");
  byId("open-raw").click();
  await until(() => typeof finishRaw === "function", "Solicitação do running não chegou à fixture");
  location.hash = "bancada";
  await until(() => byId("configuracao").hidden, "Saída da configuração falhou");
  location.hash = "configuracao";
  await until(() => !byId("configuracao").hidden, "Volta à configuração falhou");
  byId("private-reading").open = true;
  finishRaw();
  await until(() => !byId("open-raw").disabled, "Solicitação privada não terminou");
  assert(byId("raw-text").hidden && byId("raw-text").textContent === "", "Resposta antiga reapareceu na nova vista");
  out.textContent = "ok";
} catch (error) {
  out.textContent = error.message;
}
