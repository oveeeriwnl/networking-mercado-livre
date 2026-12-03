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

test("Atlas libera a leitura global e descarta running privado recebido tarde", async t => {
  const chrome = await findChrome();
  const template = await readFile(new URL("templates/index.html", campus), "utf8");
  // O corpo e os módulos são os de produção. As duas inclusões não usam variáveis Jinja.
  let body = template.slice(template.indexOf("<body>") + "<body>".length);
  for (const partial of ["topology", "operations"]) {
    const fragment = await readFile(new URL("templates/" + partial + ".html", campus), "utf8");
    body = body.replace("{% include '" + partial + ".html' %}", () => fragment);
  }
  assert.doesNotMatch(body, /{%\s*include/);
  const page = '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="noc-token" content="local">' +
    '<script type="module" src="/ensaio.js"></script><body>' + body;
  const files = new Map([["/ensaio.js", new URL("operations.browser.fixture.js", pathToFileURL(__filename))]]);
  for (const name of ["campus", "scene", "topology", "operations"]) {
    files.set("/" + name + ".js", new URL("static/" + name + ".js", campus));
  }
  const server = createServer(async (req, res) => {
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
  const url = "http://127.0.0.1:" + server.address().port + "/#configuracao";
  const {stdout} = await run(chrome, [
    "--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
    "--user-data-dir=" + profile, "--dump-dom", "--virtual-time-budget=10000", url
  ], {timeout:30000, windowsHide:true, maxBuffer:4*1024*1024});
  const report = stdout.match(/<output id="qa-result">([^<]*)<\/output>/);
  assert.equal(report?.[1], "ok", report?.[1] || "O navegador não concluiu as duas regressões.");
});
