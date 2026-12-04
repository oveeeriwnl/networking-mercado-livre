// Na raiz do clone: node --test tests/operations.browser.test.js
// Requer Chrome/Chromium local. CHROME_BIN pode apontar para o executável.
const assert = require("node:assert/strict");
const { execFile } = require("node:child_process");
const { access, mkdtemp, readFile, rm } = require("node:fs/promises");
const { createServer } = require("node:http");
const { tmpdir } = require("node:os");
const path = require("node:path");
const test = require("node:test");
const { promisify } = require("node:util");
const { pathToFileURL } = require("node:url");

const run = promisify(execFile);
const campus = new URL("../campus/", pathToFileURL(__filename));

async function findChrome() {
  const candidates = process.env.CHROME_BIN ? [process.env.CHROME_BIN] : [
    ...[process.env.ProgramFiles, process.env["ProgramFiles(x86)"], process.env.LOCALAPPDATA]
      .filter(Boolean).map(base => path.join(base, "Google/Chrome/Application/chrome.exe")),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"
  ];
  for (const exe of candidates) {
    try { await access(exe); return exe; } catch { /* tenta a próxima instalação */ }
  }
  throw Error("Chrome/Chromium ausente. Defina CHROME_BIN com o caminho do executável.");
}

const browserCases = [
  {name:"Visita local abre o mapa declarado e preserva a entrada privada", fixture:"visitor.browser.fixture.js", view:"backups"},
  {name:"Interfaces lidas mantêm identidade, estado e trecho privado no Chrome", fixture:"interface.browser.fixture.js", view:"bancada", realFrames:true},
  {name:"Galpões homônimos descartam prévia atrasada e restringem o backup ao alvo vigente", fixture:"sites.race.browser.fixture.js", view:"configuracao"},
  {name:"Atlas libera a leitura global e descarta running privado recebido tarde", fixture:"operations.browser.fixture.js", view:"configuracao"},
  {name:"Galpões isolam mapa e consultas tardias, restauram a seleção e respeitam a sessão da banca", fixture:"sites.browser.fixture.js", view:"bancada"},
  {name:"Catálogo filtra e pagina 60 registros preservando os quatro alvos de automação", fixture:"catalog.browser.fixture.js", view:"bancada"}
];
for (const scenario of browserCases) test(scenario.name, async t => {
  const chrome = await findChrome();
  const template = await readFile(new URL("templates/index.html", campus), "utf8");
  // O corpo e os módulos são os de produção. As duas inclusões não usam variáveis Jinja.
  let body = template.slice(template.indexOf("<body>") + "<body>".length);
  for (const partial of ["topology", "operations"]) {
    const fragment = await readFile(new URL("templates/" + partial + ".html", campus), "utf8");
    body = body.replace("{% include '" + partial + ".html' %}", () => fragment);
  }
  assert.doesNotMatch(body, /{%\s*include/);
  // O modo --dump-dom normalmente termina no evento load. Nesta prova aguardamos os
  // frames reais do Chrome e o resultado do inspetor antes de liberar esse evento.
  let finishFrames;
  const frames = new Promise(done => { finishFrames = done; });
  const guard = scenario.realFrames ? '<img hidden src="/frame-guard" alt="">' : "";
  const page = '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="noc-token" content="local">' +
    '<script type="module" src="/ensaio.js"></script><body>' + guard + body;
  const files = new Map([["/ensaio.js", new URL(scenario.fixture, pathToFileURL(__filename))]]);
  for (const name of ["campus", "scene", "topology", "operations", "inspection", "provisioning", "interactive-cli", "inventory-editor"]) {
    files.set("/" + name + ".js", new URL("static/" + name + ".js", campus));
  }
  const server = createServer(async (req, res) => {
    if (scenario.realFrames && req.url === "/frames-done" && req.method === "POST") {
      finishFrames(); res.writeHead(204).end(); return;
    }
    if (scenario.realFrames && req.url === "/frame-guard") {
      const timeout = setTimeout(finishFrames, 10000);
      await frames; clearTimeout(timeout);
      res.writeHead(204).end(); return;
    }
    if (req.url === "/") { res.setHeader("Content-Type", "text/html; charset=utf-8"); res.end(page); return; }
    const file = files.get(req.url);
    if (!file) { res.writeHead(404).end(); return; }
    try { res.setHeader("Content-Type","text/javascript"); res.end(await readFile(file)); }
    catch { res.writeHead(500).end(); }
  });
  await new Promise((resolve, reject) => server.once("error", reject).listen(0, "127.0.0.1", resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  const profile = await mkdtemp(path.join(tmpdir(), "atlas-ops-test-"));
  t.after(async () => {
    assert.equal(path.dirname(profile), path.resolve(tmpdir()));
    assert.ok(path.basename(profile).startsWith("atlas-ops-test-"));
    await rm(profile, { recursive:true, force:true, maxRetries:8, retryDelay:200 });
  });
  const url = "http://127.0.0.1:" + server.address().port + "/#" + scenario.view;
  const {stdout} = await run(chrome, [
    "--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
    "--user-data-dir=" + profile, "--dump-dom", ...(scenario.realFrames ? [] : ["--virtual-time-budget=10000"]), url
  ], {timeout:30000, windowsHide:true, maxBuffer:4*1024*1024});
  const report = stdout.match(/<output id="qa-result">([^<]*)<\/output>/);
  assert.equal(report?.[1], "ok", report?.[1] || "O navegador não concluiu: " + scenario.name);
  if (scenario.fixture === "sites.race.browser.fixture.js") {
    const match = stdout.match(/<output id="qa-race">([^<]+)<\/output>/);
    const evidence = JSON.parse(match[1]);
    assert.deepEqual(evidence.ids, ["sw-a", "sw-b"]);
    assert.deepEqual(evidence.backup, ["/api/nodes/sw-b/backups"]);
    assert.equal(evidence.apply_obsoleto, 0);
    t.diagnostic(JSON.stringify(evidence));
  }
});
