const byId = (id) => document.getElementById(id);
const labels = { faltando: "Faltando", alterado: "Alterado", existente: "Existente", extra: "Extra", conforme: "Conforme", divergente: "Divergente", nao_suportado: "Sem cobertura" };
const rank = { faltando: 0, divergente: 1, alterado: 1, nao_suportado: 2, conforme: 3, existente: 3, extra: 4 };
const defaults = [[10, "VLAN_DADOS"], [20, "VLAN_VOZ"], [50, "VLAN_SEGURANÇA"]];
const dateFormat = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "medium", timeZone: "UTC" });
function timeLabel(value) {
  const ms = value == null ? NaN : new Date(value).getTime();
  return Number.isFinite(ms) ? dateFormat.format(ms) + " UTC" : "Horário desconhecido";
}
function el(tag, text, css) {
  const elem = document.createElement(tag);
  if (text != null) elem.textContent = text;
  if (css) elem.className = css;
  return elem;
}
function printable(value) {
  if (value == null) return "—";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}
function matrix(target, summary, rows) {
  const body = byId(target), counts = new Map();
  body.replaceChildren();
  for (const row of [...rows].sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9))) {
    const item = el("tr"), state = el("td");
    state.append(el("span", labels[row.status] || "Indefinido", "op-status"));
    item.dataset.status = row.status;
    item.append(el("th", row.item || row.path), el("td", printable(row.observed)), el("td", printable(row.expected)), state);
    item.firstChild.scope = "row";
    body.append(item);
    counts.set(row.status, (counts.get(row.status) || 0) + 1);
  }
  byId(summary).textContent = [...counts].map(([k,v]) => (labels[k] || k) + " · " + v).join("    /    ");
}

export function operations(api) {
  let active = "", busy = false, previewToken = null, previewTimer = 0, ageTimer = 0;
  let loaded = false, edited = false, listSeq = 0, listing = null;
  let rawEpoch = 0, unlockedUntil = 0, authAction = "", authNode = "", authView = "";
  const review = byId("configuracao").querySelector(".op-review");
  const tell = (id, message = "", error = false) => api.tell(id, message, error);
  const nodeId = () => String(api.selected()?.id ?? "");

  function setColumn(key) {
    if (key === "proposal") hidePrivate();
    review.dataset.columnView = key;
    for (const btn of document.querySelectorAll("[data-column]"))
      btn.setAttribute("aria-pressed", String(btn.dataset.column === key));
  }
  for (const btn of document.querySelectorAll("[data-column]"))
    btn.addEventListener("click", () => setColumn(btn.dataset.column));

  function clearRaw() {
    rawEpoch++;
    byId("raw-text").textContent = "";
    byId("raw-text").hidden = true;
    byId("close-raw").hidden = true;
    tell("raw-msg");
  }
  function hidePrivate() {
    clearRaw();
    byId("operator-code").value = "";
    byId("private-reading").open = false;
    if (byId("unlock-box").open) byId("unlock-box").close();
    tell("unlock-msg");
  }
  byId("private-reading").addEventListener("toggle", () => {
    if (!byId("private-reading").open) clearRaw();
  });
  window.addEventListener("pagehide", hidePrivate);
  document.addEventListener("visibilitychange", () => { if (document.hidden) hidePrivate(); });

  function updateButtons() {
    byId("apply").disabled = busy || !previewToken || !byId("confirm").checked;
    for (const button of byId("history").querySelectorAll("button")) button.disabled = busy;
  }
  function lock(value) {
    busy = value;
    api.setBusy?.(value);
    for (const id of ["reread", "preview", "validate", "make-backup", "backup-refresh", "open-raw", "add-vlan", "host", "save", "confirm", "source"])
      byId(id).disabled = value;
    for (const control of byId("vlan-draft").querySelectorAll("button,input")) control.disabled = value;
    updateButtons();
  }
  function expire(reason) {
    const hadToken = Boolean(previewToken);
    previewToken = null;
    clearTimeout(previewTimer);
    byId("apply-box").hidden = true;
    byId("confirm").checked = byId("save").checked = false;
    updateButtons();
    if (hadToken && reason) {
      byId("draft-status").textContent = "Nova prévia necessária";
      tell("edit-msg", reason);
    }
  }
  function resetComparison() {
    expire();
    for (const id of ["patch-box", "diff-box"]) byId(id).hidden = true;
    byId("patch").textContent = "";
    byId("diff-rows").replaceChildren();
    for (const row of byId("vlan-draft").children) delete row.dataset.status;
    delete byId("host").dataset.status;
    byId("read-warning").hidden = true;
  }
  function markEdited() {
    const hadResult = !byId("diff-box").hidden;
    resetComparison(); hidePrivate(); edited = true;
    byId("draft-status").textContent = "Rascunho editado";
    tell("edit-msg", hadResult ? "O rascunho mudou. Gere uma prévia para os novos valores." : "");
  }
  function addVlan(id = "", name = "") {
    const row = el("div", null, "op-vlan-row"), key = el("input"), value = el("input"), remove = el("button", "×");
    key.type = "text"; key.inputMode = "numeric"; key.maxLength = 4; key.pattern = "[0-9]{1,4}"; key.required = true;
    key.value = id; key.dataset.field = "id"; key.setAttribute("aria-label", "ID da VLAN");
    value.value = name; value.required = true; value.maxLength = 32; value.dataset.field = "name";
    value.setAttribute("aria-label", "Nome da VLAN"); value.autocomplete = "off"; value.spellcheck = false;
    remove.type = "button"; remove.title = "Retirar linha da proposta";
    const nameButton = () => remove.setAttribute("aria-label", "Retirar VLAN " + (key.value || "sem ID") + " da proposta");
    nameButton(); key.addEventListener("input", nameButton);
    remove.onclick = () => {
      const next = row.nextElementSibling || row.previousElementSibling;
      row.remove(); markEdited(); (next?.querySelector("input") || byId("add-vlan")).focus();
    };
    row.append(key, value, remove); byId("vlan-draft").append(row);
  }
  function initDraft() {
    const node = api.selected(); if (!node) return;
    byId("host").value = api.snapshot()?.hostname || node.name || "";
    byId("vlan-draft").replaceChildren(); byId("vl-field").hidden = node.role === "router";
    if (node.role !== "router") for (const [id,name] of defaults) addVlan(id, name);
    byId("draft-status").textContent = "Rascunho editável";
    edited = false; loaded = true;
  }
  function checkAge() {
    clearTimeout(ageTimer);
    const stamp = api.snapshot()?.observed_at;
    if (!stamp || byId("configuracao").hidden) return;
    const remaining = new Date(stamp).getTime() + 300000 - Date.now();
    if (remaining > 0) ageTimer = setTimeout(checkAge, Math.min(remaining + 25, 300025));
    else if (!Number.isNaN(remaining)) {
      byId("read-warning").hidden = false;
      byId("read-warning").textContent = "A leitura tem mais de cinco minutos. Releia o equipamento para atualizá-la.";
    }
  }
  function loadSnapshot(first = false) {
    const node = api.selected();
    if (!node) return;
    if (!loaded || (first && !edited)) initDraft();
    const s = api.snapshot();
    byId("backup-target").textContent = "Cópias privadas vinculadas a " + node.name + " · " + node.ip;
    byId("reading-origin").textContent = s ? (api.fixture() ? "Leitura da CLI simulada" : "Leitura da CLI por SSH") : "Leitura pendente";
    byId("observed-values").hidden = !s;
    byId("read-warning").hidden = true;
    byId("read-label").textContent = s ? (s.hostname || node.name) + " · " + timeLabel(s.observed_at) : "Releia a caixa para ver os valores atuais.";
    if (s) {
      byId("observed-host").textContent = s.hostname || "Desconhecido";
      byId("vlan-observation").hidden = node.role === "router";
      const list = byId("observed-vlans"); list.replaceChildren();
      for (const [id, name] of Object.entries(s.vlans || {}).sort(([a],[b])=>Number(a)-Number(b))) {
        const tr = el("tr"); tr.append(el("td", id), el("td", printable(name))); list.append(tr);
      }
      if (!list.children.length) {
        const tr = el("tr"), td = el("td", s.vlans == null ? "Sem leitura da tabela VLAN." : "Nenhuma VLAN na leitura.");
        td.colSpan = 2; tr.append(td); list.append(tr);
      }
    }
    checkAge();
  }
  function changeTarget() {
    listSeq++; listing = null; loaded = edited = false;
    resetComparison(); hidePrivate(); byId("history").replaceChildren();
    byId("backup-diff").hidden = true; byId("history").setAttribute("aria-busy", "false");
    for (const id of ["edit-msg", "backup-msg"]) tell(id);
    loadSnapshot(true);
    if (!byId("backups").hidden && api.selected()) history();
  }
  function proposal() {
    if (!byId("draft").reportValidity()) throw Error("Confira os campos da proposta.");
    const desired = {}, host = byId("host").value.trim(); if (host) desired.hostname = host;
    if (api.selected()?.role !== "router") {
      const ids = new Set(), names = new Set(), vlans = [];
      for (const row of byId("vlan-draft").children) {
        const id = Number(row.querySelector('[data-field="id"]').value);
        const name = row.querySelector('[data-field="name"]').value;
        const folded = name.toLocaleLowerCase("pt-BR");
        if (ids.has(id) || names.has(folded)) throw Error("Corrija os IDs ou nomes repetidos na proposta.");
        ids.add(id); names.add(folded); vlans.push({id, name});
      }
      if (vlans.length) desired.vlans = vlans;
    }
    if (!Object.keys(desired).length) throw Error("Inclua um hostname ou uma VLAN.");
    return desired;
  }
  function showComparison(rows) {
    matrix("diff-rows","diff-counts",rows);
    const status = new Map(rows.map(r => [r.item, r.status]));
    for (const row of byId("vlan-draft").children) {
      const id = Number(row.querySelector('[data-field="id"]').value);
      row.dataset.status = status.get("VLAN " + id) || "";
    }
    byId("host").dataset.status = status.get("Hostname") || "";
    byId("diff-box").hidden = false;
    byId("revision").textContent = timeLabel(Date.now());
  }
  async function compareDraft(kind) {
    if (busy || !api.selected()) return;
    let desired;
    try { desired = proposal(); } catch (e) { tell("edit-msg", e.message, true); return; }
    resetComparison(); hidePrivate(); lock(true); tell("edit-msg", "Consultando a configuração atual da caixa…");
    try {
      if (!api.snapshot()) await api.reread();
      const r = await api.request(api.base() + "/" + kind, desired);
      const rows = r.rows || [], cached = api.snapshot();
      showComparison(rows);
      // A assinatura da prévia inclui prazo e proposta; ela não é o hash do snapshot.
      const stale = cached && rows.some(row => {
        if (row.item === "Hostname") return row.observed !== cached.hostname;
        const match = /^VLAN ([0-9]+)$/.exec(row.item);
        return match && (row.observed ?? null) !== (cached.vlans?.[match[1]] ?? null);
      });
      if (stale) {
        byId("read-warning").hidden = false;
        byId("read-warning").textContent = "A caixa mudou desde a leitura à esquerda. A tabela de diferenças mostra a consulta mais recente.";
      } else checkAge();
      if (kind === "preview") {
        const patch = r.patch || [];
        byId("patch").textContent = patch.length ? patch.join("\n") : "Nenhum comando necessário.";
        byId("patch-count").textContent = patch.length + (patch.length === 1 ? " comando" : " comandos");
        byId("patch-box").hidden = false;
        if (r.token) {
          previewToken = r.token; byId("apply-box").hidden = false;
          previewTimer = setTimeout(() => expire("A prévia expirou. Gere outra antes de aplicar."), Math.max(1, r.expires_in || 300) * 1000);
        }
        byId("draft-status").textContent = "Prévia calculada";
        tell("edit-msg", "Prévia pronta. Confira o patch e as diferenças antes de confirmar.");
      } else {
        byId("draft-status").textContent = "Validação por leitura";
        tell("edit-msg", "Validação concluída. Os resultados mostram o estado observado em cada item.");
      }
    } catch (e) { tell("edit-msg", e.message, true); } finally { lock(false); }
  }
  function askAuth(action) {
    unlockedUntil = 0; authAction = action; authNode = nodeId(); authView = active;
    byId("unlock-context").textContent = (action === "raw" ? "Autorize a leitura integral de " : "Autorize a aplicação em ") + api.selected().name + ".";
    tell("unlock-msg");
    byId("operator-code").value = ""; byId("unlock-box").showModal(); byId("operator-code").focus();
  }
  byId("cancel-unlock").onclick = () => byId("unlock-box").close();
  byId("unlock-box").addEventListener("close", () => { byId("operator-code").value = ""; });
  byId("unlock-form").onsubmit = async (e) => {
    e.preventDefault(); if (busy) return;
    const field = byId("operator-code"); lock(true);
    const target = authNode, view = authView, action = authAction;
    try {
      const r = await api.request("/api/unlock", {code:field.value});
      unlockedUntil = Date.now() + Math.max(0, r.expires_in || 0) * 1000;
      if (!byId("unlock-box").open || target !== nodeId() || view !== active) return;
      byId("unlock-box").close();
      tell(action === "raw" ? "raw-msg" : "edit-msg", "Sessão autorizada. Confirme a ação no botão escolhido.");
      byId(action === "raw" ? "open-raw" : "apply").focus();
    } catch (error) { tell("unlock-msg", error.message, true); }
    finally { field.value = ""; lock(false); }
  };
  async function raw() {
    if (busy || !api.selected()) return;
    if (Date.now() >= unlockedUntil) { askAuth("raw"); return; }
    const epoch = ++rawEpoch, id = nodeId();
    lock(true);
    try {
      const r = await api.request(api.base() + "/running", {});
      if (epoch !== rawEpoch || document.hidden || byId("configuracao").hidden || !byId("private-reading").open || id !== nodeId()) return;
      if (typeof r.content !== "string") throw Error("O equipamento não retornou a configuração integral.");
      byId("raw-text").textContent = r.content;
      byId("raw-text").hidden = false; byId("close-raw").hidden = false;
      tell("raw-msg", r.hostname + " · " + (r.source || "show running-config") + " · " + timeLabel(Date.now()));
    } catch (e) {
      if (epoch === rawEpoch) {
        if (e.status === 403 && /autoriz|sessão/i.test(e.message)) askAuth("raw"); else tell("raw-msg", e.message, true);
      }
    } finally { lock(false); }
  }
  byId("open-raw").onclick = raw;
  byId("close-raw").onclick = () => { hidePrivate(); byId("private-reading").querySelector("summary").focus(); };

  async function apply() {
    if (busy || !previewToken || !byId("confirm").checked) return;
    if (Date.now() >= unlockedUntil) { askAuth("apply"); return; }
    lock(true); tell("edit-msg", "Aplicando a prévia e conferindo a releitura…");
    let result;
    try {
      result = await api.request(api.base() + "/apply", {token:previewToken, save:byId("save").checked});
      expire(); showComparison(result.rows || []);
      byId("draft-status").textContent = "Aplicação verificada";
      const saves = { startup_conferido:"Startup conferida.", parcial:"Persistência confirmada parcialmente.", nao_solicitada:"Salvamento dispensado pelo operador." };
      tell("edit-msg", [result.message, saves[result.persistence], ...(result.details || [])].filter(Boolean).join(" "));
    } catch (e) {
      if (e.status === 403 && /autoriz|sessão/i.test(e.message)) askAuth("apply");
      else {
        expire();
        if (Array.isArray(e.data?.rows)) showComparison(e.data.rows);
        tell("edit-msg", e.message, true);
      }
    } finally { lock(false); }
    if (result) {
      try { await api.reread(); }
      catch (e) { tell("edit-msg", (result.message || "") + " Falha ao atualizar a leitura. " + e.message, true); }
    }
  }
  byId("draft").oninput = markEdited;
  byId("draft").onsubmit = (e) => { e.preventDefault(); compareDraft("preview"); };
  byId("add-vlan").onclick = () => { markEdited(); addVlan(); byId("vlan-draft").lastElementChild.querySelector("input").focus(); };
  byId("validate").onclick = () => compareDraft("validate");
  byId("confirm").onchange = updateButtons; byId("apply").onclick = apply;
  byId("reread").onclick = async () => {
    if (busy) return;
    resetComparison(); hidePrivate(); lock(true);
    try {
      await api.reread(); loadSnapshot(false);
      byId("draft-status").textContent = "Rascunho editável";
      tell("edit-msg", "Leitura atualizada. O rascunho foi preservado.");
    } catch (e) { tell("edit-msg", e.message, true); }
    finally { lock(false); }
  };

  function drawHistory(records) {
    const container = byId("history"); container.replaceChildren();
    if (!records.length) { container.append(el("p", "Nenhum backup registrado para esta caixa.", "op-empty")); return; }
    const list = el("ol", null, "op-history");
    for (const item of records) {
      const li = el("li"), main = el("div"), title = el("div", null, "op-record-title");
      const source = item.source === "running" ? "running-config" : "startup-config";
      title.append(el("h3", item.hostname), el("code", source));
      main.append(title, el("p", timeLabel(item.created_at) + " · " + item.bytes + " bytes"));
      const compare = el("button", "Comparar com a caixa"); compare.type = "button";
      compare.onclick = () => backupCompare(item);
      const meta = el("details", null, "op-hashes"); meta.append(el("summary", "Integridade verificada · SHA-256"));
      const fields = el("dl");
      const values = [["Configuração", item.sha256], ["Tabela VLAN", item.vlan_sha256], ["ID da cópia", item.id],
        ["Serial observado", item.serial || "Não observado"], ["Fonte da tabela", item.vlan_source || "Sem leitura"]];
      for (const [key,value] of values) fields.append(el("dt", key), el("dd", value));
      meta.append(fields); li.append(main, compare, meta); list.append(li);
    }
    container.append(list); updateButtons();
  }
  async function history() {
    if (!api.selected()) return;
    const endpoint = api.base();
    if (listing === endpoint) return;
    const sequence = ++listSeq; listing = endpoint;
    byId("history").setAttribute("aria-busy", "true");
    try {
      const r = await api.request(endpoint + "/backups");
      if (sequence !== listSeq || endpoint !== api.base()) return;
      drawHistory(r.backups || []);
    } catch (e) {
      if (sequence === listSeq) { byId("history").replaceChildren(); tell("backup-msg", e.message, true); }
    } finally {
      if (sequence === listSeq) { listing = null; byId("history").setAttribute("aria-busy", "false"); }
    }
  }
  async function backupCompare(item) {
    if (busy) return;
    lock(true); byId("backup-diff").hidden = true; tell("backup-msg", "Relendo a mesma fonte para comparar com a cópia…");
    try {
      const r = await api.request(api.base() + "/compare", {backup_id:item.id});
      matrix("backup-rows", "backup-counts", r.rows || []);
      byId("baseline-label").textContent = item.source + " · " + timeLabel(item.created_at);
      byId("backup-coverage").textContent = r.coverage?.scope || "";
      byId("backup-diff").hidden = false;
      const hash = typeof r.full_text_sha256_matches === "boolean"
        ? " O SHA-256 do texto integral " + (r.full_text_sha256_matches ? "coincide com o backup." : "diverge do backup.") : "";
      tell("backup-msg", "Comparação concluída por leitura." + hash);
    } catch (e) { tell("backup-msg", e.message, true); }
    finally { lock(false); }
  }
  byId("backup-refresh").onclick = () => { tell("backup-msg"); history(); };
  byId("make-backup").onclick = async () => {
    if (busy || !api.selected()) return;
    lock(true); tell("backup-msg", "Lendo e verificando a cópia privada…");
    try {
      const r = await api.request(api.base() + "/backups", {source:byId("source").value});
      if (!r.backup?.id) throw Error("A captura não retornou um identificador.");
      // Uma listagem anterior pode ter sido iniciada antes da criação da cópia.
      listSeq++; listing = null; await history();
      if (!byId("backup-msg").classList.contains("error"))
        tell("backup-msg", "Backup privado criado e verificado · " + r.backup.id);
    } catch (e) { tell("backup-msg", e.message, true); }
    finally { lock(false); }
  };

  function open(view) {
    const changed = active !== view; active = view;
    if (changed) hidePrivate();
    if (view === "backups") history();
    if (view === "configuracao") loadSnapshot();
  }
  return { changeTarget, loadSnapshot, expire, open, hidePrivate, locked: () => busy };
}
