// Navegação, comparação somente leitura e metadados de backups privados.
const byId = id => document.getElementById(id);
const text = (tag, value, className) => {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
};
const STATUS = {
  conforme: "Conforme", faltando: "Faltando", divergente: "Divergente",
  extra: "Extra", nao_suportado: "Não suportado",
};
const plurals = {conforme:"conformes", faltando:"faltando", divergente:"divergentes",
  extra:"extras", nao_suportado:"não suportados"};
const priority = {faltando: 0, divergente: 0, extra: 1, nao_suportado: 1, conforme: 2};
const statusKey = value => String(value || "desconhecido").normalize("NFD")
  .replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\s+/g, "_");
const valueText = value => value === null || value === undefined ? "—"
  : typeof value === "object" ? JSON.stringify(value) : String(value);
const formatTime = iso => {
  const date = new Date(iso);
  return Number.isNaN(date.valueOf()) ? valueText(iso) : date.toLocaleString("pt-BR", {timeZone:"UTC"}) + " UTC";
};

export function mountPortal(services) {
  const tabs = [...document.querySelectorAll('.views [role="tab"]')];
  const form = byId("operation");
  const baseline = byId("baseline");
  const backupChoice = byId("backup-choice");
  let view = "interfaces";
  let backups = [];
  let listVersion = 0;
  let targetVersion = 0;
  let busy = false;

  function message(id, content, error = false) {
    const item = byId(id);
    item.textContent = content;
    item.classList.toggle("error", error);
  }

  function clearReport() {
    byId("compare-results").hidden = true;
    message("compare-notice", "");
  }

  function validationControls() {
    const proposal = view === "validate" && baseline.value === "proposal";
    const mount = byId(proposal ? "proposal-fields" : "config-form-mount");
    if (form.parentNode !== mount) mount.append(form);
    byId("proposal-fields").hidden = !proposal;
    byId("preview").hidden = proposal;
    byId("backup-choice-label").hidden = baseline.value !== "backup";
    byId("compare-button").disabled = busy || !services.available() ||
      (baseline.value === "backup" && !backupChoice.value) ||
      (proposal && !byId("kind").value);
    byId("create-backup").disabled = busy || !services.available();
    byId("list-backups").disabled = busy || !services.available();
    baseline.disabled = busy;
    backupChoice.disabled = busy;
    byId("backup-source").disabled = busy;
    for (const tab of tabs) tab.disabled = busy || services.locked();
  }

  function selectView(next, focus = false) {
    if (busy || !tabs.some(tab => tab.id === "tab-" + next)) return;
    view = next;
    for (const tab of tabs) {
      const selected = tab.id === "tab-" + view;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
      byId(tab.getAttribute("aria-controls")).hidden = !selected;
      if (selected && focus) tab.focus();
    }
    validationControls();
    if (services.available() && (view === "backups" || (view === "validate" && baseline.value === "backup"))) refreshBackups();
  }
  tabs.forEach((tab, index) => {
    tab.onclick = () => selectView(tab.id.slice(4));
    tab.onkeydown = event => {
      const next = {ArrowRight:(index+1)%tabs.length, ArrowLeft:(index+tabs.length-1)%tabs.length,
        Home:0, End:tabs.length-1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      selectView(tabs[next].id.slice(4), true);
    };
  });

  function drawBackups() {
    const selected = backupChoice.value;
    backupChoice.replaceChildren(...backups.map(item =>
      new Option(formatTime(item.created_at) + " · " + item.source + " · " + item.hostname, item.id)
    ));
    if (backups.some(item => String(item.id) === selected)) backupChoice.value = selected;
    const list = byId("backups-list");
    list.replaceChildren();
    if (!backups.length) {
      list.append(text("p", "Nenhum backup privado registrado para este equipamento.", "empty"));
    }
    for (const item of backups) {
      const card = document.createElement("article");
      card.className = "backup-entry";
      card.append(text("h3", String(item.source) + " · " + valueText(item.hostname)),
        text("p", formatTime(item.created_at) + " · " + valueText(item.bytes) + " bytes · SN observado " +
          valueText(item.observed_serial ?? item.serial)),
        text("code", "SHA-256 " + valueText(item.sha256)),
        text("small", "Identificador " + valueText(item.id)));
      list.append(card);
    }
    validationControls();
  }

  async function refreshBackups() {
    if (!services.available()) return;
    const version = ++listVersion, target = targetVersion;
    const destination = services.url();
    message("backups-notice", "Consultando metadados…");
    try {
      const result = await services.request(destination + "/backups");
      if (version !== listVersion || target !== targetVersion) return;
      backups = result.backups || [];
      drawBackups();
      message("backups-notice", backups.length + (backups.length === 1 ? " registro" : " registros") + " neste equipamento.");
      if (view === "validate" && baseline.value === "backup" && !backups.length)
        message("compare-notice", "Crie um backup deste equipamento na aba Backups.");
    } catch (error) {
      if (version !== listVersion || target !== targetVersion) return;
      backups = [];
      drawBackups();
      message("backups-notice", error.message, true);
      if (view === "validate" && baseline.value === "backup") message("compare-notice", error.message, true);
    }
  }

  function lock(value) {
    busy = value;
    services.lock(value);
    validationControls();
  }
  async function createBackup() {
    if (busy || !services.available()) return;
    ++listVersion;
    const version = targetVersion, url = services.url();
    const source = byId("backup-source").value;
    lock(true);
    message("backups-notice", "Capturando " + source + " e verificando o arquivo privado…");
    try {
      const result = await services.request(url + "/backups", {source});
      if (version !== targetVersion) return;
      const item = result.backup;
      if (!item?.id || !item.sha256) throw new Error("A resposta não confirmou o identificador e o hash do backup.");
      backups = [item, ...backups.filter(entry => String(entry.id) !== String(item.id))];
      drawBackups();
      message("backups-notice", "Backup criado. Confira a origem e a soma SHA-256 abaixo.");
    } catch (error) {
      if (version === targetVersion) message("backups-notice", error.message, true);
    } finally { lock(false); }
  }

  function report(result) {
    if (!Array.isArray(result.rows)) throw new Error("Resposta de comparação sem matriz de itens.");
    const rows = byId("compare-rows");
    rows.replaceChildren();
    const counts = new Map();
    const ordered = [...result.rows].sort((left, right) =>
      (priority[statusKey(left.status)] ?? 1) - (priority[statusKey(right.status)] ?? 1));
    for (const record of ordered) {
      const raw = String(record.status || "desconhecido");
      const status = statusKey(raw);
      counts.set(status, (counts.get(status) || 0) + 1);
      const row = document.createElement("tr");
      const statusCell = document.createElement("td");
      statusCell.append(text("span", STATUS[status] || raw, "out-code " + (Object.hasOwn(STATUS,status) ? status : "")));
      row.append(text("td",valueText(record.item)),text("td",valueText(record.expected)),text("td",valueText(record.observed)),statusCell);
      rows.append(row);
    }
    const title = result.baseline?.label || baseline.selectedOptions[0]?.text;
    const coverage = result.coverage || {};
    const source = result.baseline?.source || coverage.source;
    byId("compare-scope").textContent = [title, source && "Datastore " + source, coverage.scope].filter(Boolean).join(" · ");
    byId("compare-counts").replaceChildren(...[...counts].map(([status,count]) =>
      text("span", count + " " + (count === 1 ? (STATUS[status] || status).toLowerCase() : (plurals[status] || status)), status)));
    const meta = [coverage.profile && "Perfil " + coverage.profile,...(Array.isArray(coverage.notes)?coverage.notes:[]),
      ...(Array.isArray(result.rpc)?result.rpc:[])].filter(Boolean);
    byId("compare-meta").replaceChildren(...meta.map(v => text("li",valueText(v))));
    byId("compare-results").hidden = false;
    message("compare-notice", "Leitura concluída · " + result.rows.length + (result.rows.length === 1 ? " item comparado." : " itens comparados."));
  }

  async function compare() {
    if (busy || !services.available()) return;
    const payload = {baseline:baseline.value};
    if (baseline.value === "backup") {
      if (!backupChoice.value) return;
      payload.backup_id = backupChoice.value;
    }
    if (baseline.value === "proposal") {
      if (!form.reportValidity()) return;
      try { payload.operation = services.operation(); }
      catch (error) { message("compare-notice",error.message,true); return; }
    }
    const version = targetVersion, url = services.url();
    clearReport();
    lock(true);
    message("compare-notice","Comparando com a leitura atual…");
    try {
      const result = await services.request(url + "/compare", payload);
      if (version === targetVersion) report(result);
    } catch (error) {
      if (version === targetVersion) message("compare-notice",error.message,true);
    } finally { lock(false); }
  }
  byId("list-backups").onclick = refreshBackups;
  byId("create-backup").onclick = createBackup;
  byId("compare-button").onclick = compare;
  baseline.onchange = () => { clearReport(); services.invalidate(); selectView(view); };
  backupChoice.onchange = () => { clearReport(); validationControls(); };
  form.addEventListener("input", clearReport);
  form.addEventListener("change", clearReport);

  function reset() {
    targetVersion++;
    listVersion++;
    backups = [];
    backupChoice.replaceChildren();
    byId("backups-list").replaceChildren();
    message("backups-notice", "");
    clearReport();
  }
  function update(snapshot) {
    clearReport();
    const caps = snapshot.capabilities || [];
    const startup = caps.some(value => String(value).includes(":startup"));
    const source = byId("backup-source");
    source.querySelector('[value="startup"]').disabled = !startup;
    if (!startup && source.value === "startup") source.value = "running";
    selectView(view);
  }
  return {reset, update, validationControls, comparing:() => view === "validate", compare};
}
