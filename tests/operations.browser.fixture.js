// O servidor HTTP do ensaio só entrega arquivos. Os dois equipamentos e a sessão são fictícios.
const byId = id => document.getElementById(id);
const dev = {id:"qa", name:"ACCESS-QA", ip:"192.0.2.20", role:"access", platform:"Fixture"};
const other = {...dev, id:"qa2", name:"ACCESS-QA2", ip:"192.0.2.21"};
const snap = {hostname:dev.name, observed_at:new Date().toISOString(), vlans:{}, interfaces:{}};
const calls = [];
const count = (method, url) => calls.filter(([m, p]) => m === method && p === url).length;
const denied = message => Response.json({error:message}, {status:403});
let authorized = false, finishRaw, onRaw;
const startedRaw = new Promise(resolve => { onRaw = resolve; });
function assert(ok, reason) { if (!ok) throw Error(reason); }

window.fetch = async (url, options = {}) => {
  const method = options.method || "GET";
  calls.push([method, url]);
  if (method === "POST" && new Headers(options.headers).get("X-NOC-Token") !== document.querySelector("meta[name=noc-token]").content)
    return denied("CSRF ausente ou incorreto");
  if (method === "GET" && url === "/api/session")
    return Response.json({mode:"code", authorized, expires_in:authorized ? 900 : 0});
  if (method === "POST" && url === "/api/unlock") {
    if (JSON.parse(options.body).code !== "codigo-ficticio") return denied("Código inválido");
    authorized = true;
    return Response.json({ok:true, expires_in:900});
  }
  if (method === "POST" && url === "/api/nodes/qa/running") {
    if (!authorized) return denied("Sessão sem autorização");
    await new Promise(resolve => { finishRaw = resolve; onRaw(); });
    return Response.json({hostname:dev.name, source:"show running-config", content:"CONTEUDO-FICTICIO"});
  }
  const replies = {
    "GET /api/scenario":{mode:"fixture",nodes:[dev,other],links:[]},
    "GET /api/nodes/qa":{node:dev,snapshot:null},
    "GET /api/nodes/qa2":{node:other,snapshot:null},
    "POST /api/nodes/qa/read":{node:dev,snapshot:snap}
  };
  const key = method + " " + url;
  assert(Object.hasOwn(replies, key), "Requisição inesperada no teste: " + key);
  return Response.json(replies[key]);
};

const out = document.createElement("output");
out.id = "qa-result";
document.body.append(out);
function until(predicate, stage) {
  out.textContent = "Aguardando " + stage;
  if (predicate()) return Promise.resolve();
  return new Promise(resolve => {
    const observer = new MutationObserver(() => {
      if (predicate()) { observer.disconnect(); resolve(); }
    });
    observer.observe(document.body, {subtree:true, attributes:true, childList:true, characterData:true});
  });
}
try {
  await import("./campus.js");
  await until(() => byId("host").value === dev.name, "seleção do primeiro equipamento");
  byId("reread").click();
  await until(() => byId("edit-msg").textContent.includes("Leitura atualizada") && !byId("reread").disabled, "releitura pelo editor");
  assert(!byId("read").disabled, "Ler equipamento ficou desativado após Reler equipamento");
  byId("read").click();
  await until(() => count("POST", "/api/nodes/qa/read") === 2 && !byId("read").disabled, "segunda leitura pelo cabeçalho");

  byId("private-reading").open = true;
  byId("open-raw").click();
  await until(() => byId("unlock-box").open && !byId("code-fields").hidden, "solicitação do código no perfil sem pareamento");
  const privateRequests = () => calls.filter(([, path]) => path.endsWith("/running")).length;
  assert(count("GET", "/api/session") === 1 && byId("local-pair").hidden, "Perfil sem pareamento não solicitou código");
  assert(privateRequests() === 0, "Running requisitado antes da autorização");
  byId("operator-code").value = "incorreto";
  byId("unlock-form").requestSubmit();
  await until(() => byId("unlock-msg").textContent.includes("Código inválido") && !byId("open-raw").disabled, "recusa do código incorreto");
  assert(!authorized && byId("unlock-box").open && privateRequests() === 0, "Código incorreto permitiu a leitura");
  byId("operator-code").value = "codigo-ficticio";
  byId("unlock-form").requestSubmit();
  await until(() => !byId("unlock-box").open && !byId("open-raw").disabled, "autorização pelo código correto");
  assert(authorized && count("POST", "/api/unlock") === 2 && privateRequests() === 0, "Autorização iniciou uma leitura sem confirmação");
  assert(!calls.some(([, path]) => path === "/api/session/pair"), "Pareamento solicitado no modo de código");

  byId("open-raw").click();
  out.textContent = "Aguardando requisição privada autorizada";
  await startedRaw;
  document.querySelector('[data-node="qa2"]').click();
  assert(byId("host").value === dev.name && byId("unit-note").textContent.includes("Aguarde"), "Troca de alvo durante operação bloqueada falhou");
  location.hash = "bancada";
  await until(() => byId("configuracao").hidden, "saída da configuração com leitura pendente");
  location.hash = "configuracao";
  await until(() => !byId("configuracao").hidden, "retorno à configuração");
  byId("private-reading").open = true;
  finishRaw();
  await until(() => !byId("open-raw").disabled, "fim da leitura privada");
  assert(privateRequests() === 1 && byId("raw-text").hidden && byId("raw-text").textContent === "", "Resposta antiga reapareceu na nova vista");

  document.querySelector('[data-node="qa2"]').click();
  await until(() => byId("host").value === other.name, "seleção da segunda caixa após a leitura");
  assert(byId("raw-text").hidden && byId("raw-text").textContent === "", "Conteúdo privado da primeira caixa visível na segunda");
  out.textContent = "ok";
} catch (error) {
  out.textContent = error.message;
}
