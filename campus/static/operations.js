import { pendingCisco } from "./provisioning.js";
import { inspection, downloadBackup } from "./inspection.js";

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
  const consoleView = inspection(api);
  let active = "", busy = false, previewToken = null, previewTimer = 0, ageTimer = 0;
  let loaded = false, edited = false, listSeq = 0, listing = null;
  let rawEpoch = 0, unlockedUntil = 0, authAction = "", authNode = "", authView = "";
  const review = byId("configuracao").querySelector(".op-review");
  const tell = (id, message = "", error = false) => api.tell(id, message, error);
  const nodeId = () => String(api.selected()?.id ?? "");

  let targetVersion = 0, switchable = false;
  function selectedContext() {
    const id = nodeId(), version = targetVersion;
    return () => id === nodeId() && version === targetVersion;
  }
  const targetLocked = () => busy && !switchable;
  const receipts = new Map();
  function showSteps() {
    const receipt = receipts.get(nodeId());
    for (const id of ["step-log", "backup-step-log"]) {
      const item = byId(id);
      item.hidden = !receipt;
      item.textContent = receipt ? "Últimas operações nesta aba · " +
        Object.entries(receipt).map(([step, result]) => step + ": " + result).join(" · ") : "";
    }
  }
  function recordSteps(changes, fresh = false) {
    const receipt = fresh ? {} : (receipts.get(nodeId()) || {});
    receipts.set(nodeId(), Object.assign(receipt, changes));
    showSteps();
  }
  const isLinux = () => api.selected()?.profile === "ml-linux-switch";
  function sourceLabel(source) {
    return isLinux() ? "NETCONF get-config · " + source : source + "-config";
  }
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
    consoleView.close();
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
    byId("nvram-open").disabled = busy || !api.snapshot()?.revision;
    byId("nvram-confirm").disabled = busy;
    for (const button of byId("history").querySelectorAll("button")) button.disabled = busy;
  }
  function lock(value, allowSwitch = false) {
    busy = value;
    switchable = value && allowSwitch;
    api.setBusy?.(busy, targetLocked());
    for (const id of ["reread", "preview", "validate", "make-backup", "backup-refresh", "open-raw", "add-vlan", "host", "save", "confirm", "source"])
      byId(id).disabled = value;
    for (const control of byId("vlan-draft").querySelectorAll("button,input")) control.disabled = value;
    updateButtons();
  }
  function rpcEvidence(events, sessionId) {
    const visible = isLinux() && Array.isArray(events) && events.length > 0;
    byId("rpc-proof").hidden = !visible;
    const lines = visible && Number.isInteger(sessionId) ? ["Sessão NETCONF " + sessionId, ...events] : events;
    byId("rpc-events").textContent = visible ? lines.join("\n") : "";
    if (!visible) byId("rpc-proof").open = false;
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
    rpcEvidence(null);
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
    if (!edited && s?.hostname) byId("host").value = s.hostname;
    byId("backup-target").textContent = "Cópias privadas vinculadas a " + node.name + " · " + node.ip;
    const linux = isLinux();
    byId("save-label").textContent = linux ? "Salvar no datastore startup após validar" : "Salvar em NVRAM após validar";
    const origin = linux ? "NETCONF · get-config (running) e get" : api.fixture() ? "Leitura da CLI simulada" : "Leitura da CLI por SSH";
    const pending = pendingCisco(node, s);
    byId("nvram-area").hidden = linux;
    byId("draft-enroll").hidden = node.enrollment !== "unavailable";
    updateButtons();
    byId("reading-origin").textContent = pending ? pending.status + " · " + pending.image : s ? origin : "Leitura pendente";
    byId("vlan-label").textContent = linux ? "VLANs configuradas" : "VLANs ativas";
    byId("vlan-origin").textContent = linux ? "get-config · running" : "show vlan brief";
    byId("raw-label").textContent = linux ? "Configuração NETCONF integral" : "show running-config completo";
    byId("private-download-tip").hidden = false;
    byId("open-raw").textContent = linux ? "Abrir get-config" : "Abrir running-config";
    for (const option of byId("source").options) option.text = sourceLabel(option.value);
    byId("observed-values").hidden = !s;
    byId("read-warning").hidden = true;
    byId("read-label").textContent = s ? (s.hostname || node.name) + " · " + timeLabel(s.observed_at) : pending?.detail || "Releia a caixa para ver os valores atuais.";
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
    targetVersion++;
    byId("nvram-confirmation").hidden = true;
    tell("nvram-result");
    showSteps();
    if (switchable) lock(false);
    listSeq++; listing = null; loaded = edited = false;
    resetComparison(); hidePrivate(); byId("history").replaceChildren();
    byId("backup-latest").replaceChildren();
    byId("backup-diff").hidden = true; byId("history").setAttribute("aria-busy", "false");
    for (const id of ["edit-msg", "backup-msg", "download-msg"]) tell(id);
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
  function localDraft(desired) {
    const lines = [];
    if (desired.hostname) lines.push("Hostname proposto  " + desired.hostname);
    for (const vlan of desired.vlans || []) lines.push("VLAN " + vlan.id + "  " + vlan.name);
    byId("draft-status").textContent = "Rascunho sem leitura da caixa";
    byId("patch-title").textContent = "Valores no rascunho";
    byId("patch-count").textContent = lines.length + (lines.length === 1 ? " item" : " itens");
    byId("patch").textContent = lines.join("\n");
    byId("patch-box").hidden = false;
    tell("edit-msg", "Leia o equipamento para calcular os comandos e as diferenças.");
  }
  byId("draft-enroll").onclick = () => document.dispatchEvent(new Event("atlas:edit-selected"));
  async function compareDraft(kind) {
    if (busy || !api.selected()) return;
    let desired;
    try { desired = proposal(); } catch (e) { tell("edit-msg", e.message, true); return; }
    const current = selectedContext(), endpoint = api.base();
    resetComparison(); hidePrivate();
    if (!api.snapshot()) {
      localDraft(desired);
      return;
    }
    lock(true, true); tell("edit-msg", "Consultando a configuração atual da caixa…");
    try {
      if (!current()) return;
      const r = await api.request(endpoint + "/" + kind, desired);
      if (!current()) return;
      rpcEvidence(r.rpc, r.netconf_session_id);
      const rows = r.rows || [], cached = api.snapshot();
      showComparison(rows);
      // A assinatura da prévia inclui prazo e proposta; ela não é o hash do snapshot.
      const stale = cached && (Boolean(r.observed_revision && r.observed_revision !== cached.revision) || rows.some(row => {
        if (row.item === "Hostname") return row.observed !== cached.hostname;
        const match = /^VLAN ([0-9]+)$/.exec(row.item);
        return match && (row.observed ?? null) !== (cached.vlans?.[match[1]] ?? null);
      }));
      if (stale) {
        byId("read-warning").hidden = false;
        byId("read-warning").textContent = "A caixa mudou desde a leitura à esquerda. A tabela de diferenças mostra a consulta mais recente.";
      } else checkAge();
      if (r.observed_revision) {
        const reading = byId("revision");
        reading.textContent = timeLabel(r.observed_at || Date.now()) + " · " + r.observed_revision.slice(0, 12);
        reading.title = r.observed_revision;
      }
      if (kind === "preview") {
        byId("patch-title").textContent = "Comandos da prévia";
        const patch = r.patch || [];
        byId("patch").textContent = patch.length ? patch.join("\n") : "Nenhuma mudança necessária.";
        byId("patch-count").textContent = patch.length + (patch.length === 1 ? " linha" : " linhas");
        byId("patch-box").hidden = false;
        if (r.token && !stale) {
          previewToken = r.token; byId("apply-box").hidden = false;
          previewTimer = setTimeout(() => expire("A prévia expirou. Gere outra antes de aplicar."), Math.max(1, r.expires_in || 300) * 1000);
        }
        byId("draft-status").textContent = "Prévia calculada";
        tell("edit-msg", stale ? "Releia a caixa antes de gerar uma prévia que possa ser aplicada."
          : "Prévia pronta. Confira os comandos e as diferenças antes de confirmar.");
      } else {
        byId("draft-status").textContent = "Validação por leitura";
        const diverged = rows.some(row => ["divergente","faltando","alterado","nao_suportado"].includes(row.status));
        recordSteps({"Somente validar":diverged ? "divergência observada, sem escrita" : "itens conferidos, sem escrita"});
        tell("edit-msg", "Validação concluída. Os resultados mostram o estado observado em cada item.");
      }
    } catch (e) { if (current()) tell("edit-msg", e.message, true); }
    finally { if (current()) lock(false); }
  }
  let authSequence = 0, authTimer = 0, checkingSession = false;
  const authControls = {
    raw: ["leitura integral", "raw-msg", "open-raw"],
    nvram: ["salvamento em NVRAM", "nvram-result", "nvram-open"],
    apply: ["aplicação da prévia", "edit-msg", "apply"],
    backup: ["criação de backup", "backup-msg", "make-backup"]
  };
  function rememberGrant(result) {
    unlockedUntil = Date.now() + Math.max(0, result.expires_in || 0) * 1000;
  }
  function currentAuth(sequence) {
    return sequence === authSequence && byId("unlock-box").open && authNode === nodeId() && authView === active;
  }
  function finishAuth(result, sequence) {
    if (!currentAuth(sequence)) return;
    rememberGrant(result);
    const [,where,button] = authControls[authAction];
    byId("unlock-box").close();
    tell(where, "Sessão autorizada. Confirme a ação no botão escolhido.");
    byId(button).focus();
  }
  function codeForm() {
    clearTimeout(authTimer);
    authSequence++;
    byId("local-pair").hidden = true;
    byId("code-fields").hidden = false;
    byId("operator-code").required = true;
    byId("operator-code").focus();
    tell("unlock-msg");
  }
  async function askAuth(action, mode = "code") {
    if (byId("unlock-box").open) return;
    unlockedUntil = 0; authAction = action; authNode = nodeId(); authView = active;
    byId("unlock-context").textContent = "Autorize a " + authControls[action][0] + " em " + api.selected().name + ".";
    byId("operator-code").value = "";
    byId("operator-code").required = mode === "code";
    byId("code-fields").hidden = mode !== "code";
    byId("local-pair").hidden = mode !== "local";
    byId("pair-reference").textContent = "";
    tell("unlock-msg");
    byId("unlock-box").showModal();
    if (mode !== "local") { codeForm(); return; }
    const sequence = ++authSequence;
    try {
      const pair = await api.request("/api/session/pair", {});
      if (!currentAuth(sequence)) return;
      byId("pair-reference").textContent = pair.reference;
      const expires = Date.now() + pair.expires_in * 1000;
      const check = async () => {
        if (!currentAuth(sequence)) return;
        try {
          const result = await api.request("/api/session");
          if (!currentAuth(sequence)) return;
          if (result.authorized) { finishAuth(result, sequence); return; }
          if (Date.now() >= expires) { tell("unlock-msg", "Solicitação expirada. Feche e solicite a ação novamente."); return; }
          authTimer = setTimeout(check, 1500);
        } catch (error) { if (currentAuth(sequence)) tell("unlock-msg", error.message, true); }
      };
      authTimer = setTimeout(check, 1000);
    } catch (error) {
      if (currentAuth(sequence)) { codeForm(); tell("unlock-msg", error.message, true); }
    }
  }
  async function sessionReady(action) {
    if (Date.now() < unlockedUntil) return true;
    if (checkingSession || byId("unlock-box").open) return false;
    const current = selectedContext(), view = active;
    checkingSession = true;
    try {
      const result = await api.request("/api/session");
      if (!current() || view !== active) return false;
      if (result.authorized) { rememberGrant(result); return true; }
      if (result.mode === "banca") {
        const field = authControls[action][1];
        tell(field, "Abra o atalho Abrir Atlas Banca do laboratório ou use o login da aplicação. ");
        const link = el("a", "Entrar no Atlas"); link.href = "/entrar";
        byId(field).append(link);
        return false;
      }
      await askAuth(action, result.mode);
    } catch (error) { if (current() && view === active) tell(authControls[action][1], error.message, true); }
    finally { checkingSession = false; }
    return false;
  }
  byId("use-code").onclick = codeForm;
  byId("cancel-unlock").onclick = () => byId("unlock-box").close();
  byId("unlock-box").addEventListener("close", () => {
    authSequence++; clearTimeout(authTimer);
    byId("operator-code").value = ""; byId("pair-reference").textContent = "";
  });
  byId("unlock-form").onsubmit = async (e) => {
    e.preventDefault(); if (busy || byId("code-fields").hidden) return;
    const field = byId("operator-code"), sequence = authSequence;
    lock(true);
    try { finishAuth(await api.request("/api/unlock", {code:field.value}), sequence); }
    catch (error) { if (currentAuth(sequence)) tell("unlock-msg", error.message, true); }
    finally { field.value = ""; lock(false); }
  };
  async function raw() {
    if (busy || !api.selected()) return;
    const target = nodeId();
    if (!await sessionReady("raw") || busy || target !== nodeId() || active !== "configuracao"
        || !byId("private-reading").open) return;
    const epoch = ++rawEpoch, id = nodeId();
    lock(true);
    try {
      const r = await api.request(api.base() + "/running", {});
      if (epoch !== rawEpoch || document.hidden || byId("configuracao").hidden || !byId("private-reading").open || id !== nodeId()) return;
      if (typeof r.content !== "string") throw Error("O equipamento não retornou a configuração integral.");
      byId("raw-text").textContent = r.content;
      byId("raw-text").hidden = false; byId("close-raw").hidden = false;
      tell("raw-msg", [r.simulated ? "CLI sintética" : "", r.hostname, r.source || "show running-config", timeLabel(r.observed_at || Date.now())].filter(Boolean).join(" · "));
    } catch (e) {
      if (epoch === rawEpoch) {
        if (e.status === 403 && /autoriz|sessão/i.test(e.message)) { unlockedUntil = 0; sessionReady("raw"); } else tell("raw-msg", e.message, true);
      }
    } finally { lock(false); }
  }
  let saveRevision = null;
  byId("nvram-open").onclick = () => {
    const node = api.selected(), snapshot = api.snapshot();
    if (busy || !node || !snapshot?.revision || isLinux()) return;
    saveRevision = snapshot.revision;
    byId("nvram-target").textContent = "Salvar toda a running atual de " + (snapshot.hostname || node.name) +
      " em startup-config. O rascunho não será enviado.";
    byId("nvram-confirmation").hidden = false;
    byId("nvram-confirm").focus();
    tell("nvram-result");
  };
  byId("nvram-cancel").onclick = () => {
    saveRevision = null;
    byId("nvram-confirmation").hidden = true;
    byId("nvram-open").focus();
  };
  byId("nvram-confirm").onclick = async () => {
    const current = selectedContext(), revision = saveRevision;
    if (busy || byId("nvram-confirmation").hidden || !revision || revision !== api.snapshot()?.revision) return;
    if (!await sessionReady("nvram") || busy || !current() || byId("nvram-confirmation").hidden ||
        revision !== saveRevision || revision !== api.snapshot()?.revision) return;
    byId("nvram-confirmation").hidden = true;
    saveRevision = null;
    lock(true);
    try {
      const result = await api.request(api.base() + "/save", {revision});
      if (!current()) return;
      const ack = result.acknowledged ? "write memory confirmado." : "Gravação sem confirmação.";
      const startup = result.verification?.startup_hostname ? "Startup relida: " + result.verification.startup_hostname + ". " : "";
      const limit = result.persistence === "parcial" ? "Conferência parcial: a base VLAN exige leitura própria." : result.message || "";
      tell("nvram-result", [ack, startup, limit].filter(Boolean).join(" "));
    } catch (error) {
      if (current()) tell("nvram-result", error.message, true);
    } finally { if (current()) lock(false); }
  };
  byId("open-raw").onclick = raw;
  byId("close-raw").onclick = () => { hidePrivate(); byId("private-reading").querySelector("summary").focus(); };

  async function apply() {
    if (busy || !previewToken || !byId("confirm").checked) return;
    const reviewedToken = previewToken, current = selectedContext(), endpoint = api.base(), save = byId("save").checked;
    if (!await sessionReady("apply") || busy || active !== "configuracao" || !current()
        || previewToken !== reviewedToken || !byId("confirm").checked || save !== byId("save").checked) return;
    lock(true); tell("edit-msg", "Aplicando a prévia e conferindo a releitura…");
    let result;
    try {
      result = await api.request(endpoint + "/apply", {token:reviewedToken, save});
      if (!current()) return;
      expire(); showComparison(result.rows || []); rpcEvidence(result.rpc, result.netconf_session_id);
      byId("draft-status").textContent = "Aplicação verificada";
      recordSteps({"Aplicação":result.patch?.length ? "delta enviado" : "sem delta",
        "Validação":"releitura concluída", "Persistência":result.saved ? "confirmada" :
          save ? "verificação parcial" : "dispensada", "Backup":"aguardando captura separada"}, true);
      const saves = { startup_conferido:"Startup conferida.", parcial:"Persistência confirmada parcialmente.", nao_solicitada:"Salvamento dispensado pelo operador." };
      tell("edit-msg", [result.message, saves[result.persistence], ...(result.details || [])].filter(Boolean).join(" "));
    } catch (e) {
      if (!current()) return;
      if (e.status === 403 && /autoriz|sessão/i.test(e.message)) { unlockedUntil = 0; sessionReady("apply"); }
      else {
        expire();
        if (e.data?.category === "save") {
          recordSteps({"Aplicação":"concluída", "Validação":"releitura concluída",
            "Persistência":"falha ao salvar ou conferir", "Backup":"aguardando captura separada"}, true);
        } else {
          recordSteps({"Aplicação":"verifique o resultado e releia a caixa", "Persistência":"sem comprovação"}, true);
        }
        rpcEvidence(e.data?.rpc);
        if (Array.isArray(e.data?.rows)) showComparison(e.data.rows);
        tell("edit-msg", e.message, true);
      }
    } finally { if (current()) lock(false); }
    if (result && current()) {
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

  function downloadButton(item) {
    const button = el("button", "Baixar backup");
    button.type = "button";
    button.dataset.backupId = item.id;
    button.title = item.hostname + " · " + timeLabel(item.created_at) + " · " + sourceLabel(item.source);
    const current = selectedContext(), endpoint = api.base();
    button.onclick = async () => {
      if (busy || !current() || active !== "backups") return;
      lock(true);
      try {
        if (await downloadBackup(endpoint, item, () => current() && active === "backups")) {
          tell("download-msg", "Arquivo enviado ao navegador · " + item.hostname + " · SHA-256 " + item.sha256);
        }
      } catch (error) {
        if (current()) tell("download-msg", error.message, true);
      } finally { if (current()) lock(false); }
    };
    return button;
  }
  function drawHistory(records) {
    const container = byId("history"); container.replaceChildren();
    if (!records.length) { container.append(el("p", "Nenhum backup registrado para esta caixa.", "op-empty")); return; }
    const list = el("ol", null, "op-history");
    for (const item of records) {
      const li = el("li"), main = el("div"), title = el("div", null, "op-record-title");
      const source = sourceLabel(item.source);
      title.append(el("h3", item.hostname), el("code", source));
      main.append(title, el("p", timeLabel(item.created_at) + " · " + item.bytes + " bytes"));
      const compare = el("button", "Comparar com a caixa"); compare.type = "button";
      compare.onclick = () => backupCompare(item);
      const meta = el("details", null, "op-hashes"); meta.append(el("summary", "Integridade verificada · SHA-256"));
      const fields = el("dl");
      const values = [["Configuração", item.sha256], ["ID da cópia", item.id], ["Serial observado", item.serial || "Não observado"]];
      if (isLinux()) {
        values.push(["Fonte", sourceLabel(item.source)], ["Modelo YANG", item.profile]);
      } else {
        values.push(["Tabela VLAN", item.vlan_sha256], ["Fonte da tabela", item.vlan_source || "Sem leitura"]);
      }
      for (const [key,value] of values) fields.append(el("dt", key), el("dd", value));
      if (!isLinux() && item.source === "running") {
        fields.append(el("dt", "Releitura independente"), el("dd",
          item.independently_verified ? "Confirmada na captura" : "Sem atestação neste recibo"));
      }
      const actions = el("div", null, "op-actions");
      actions.append(downloadButton(item), compare);
      li.append(main, actions, meta);
      meta.append(fields); list.append(li);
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
    const current = selectedContext(), endpoint = api.base();
    lock(true, true); byId("backup-diff").hidden = true; tell("backup-msg", "Relendo a mesma fonte para comparar com a cópia…");
    try {
      const r = await api.request(endpoint + "/compare", {backup_id:item.id});
      if (!current()) return;
      matrix("backup-rows", "backup-counts", r.rows || []);
      byId("baseline-label").textContent = item.source + " · " + timeLabel(item.created_at);
      byId("backup-coverage").textContent = r.coverage?.scope || "";
      byId("backup-diff").hidden = false;
      const hash = typeof r.full_text_sha256_matches === "boolean"
        ? " O SHA-256 do texto integral " + (r.full_text_sha256_matches ? "coincide com o backup." : "diverge do backup.") : "";
      tell("backup-msg", "Comparação concluída por leitura." + hash);
    } catch (e) { if (current()) tell("backup-msg", e.message, true); }
    finally { if (current()) lock(false); }
  }
  byId("backup-refresh").onclick = () => { tell("backup-msg"); history(); };
  byId("make-backup").onclick = async () => {
    if (busy || !api.selected()) return;
    const current = selectedContext(), endpoint = api.base(), source = byId("source").value;
    if (!await sessionReady("backup") || busy || !current() || active !== "backups"
        || source !== byId("source").value) return;
    byId("backup-latest").replaceChildren();
    tell("download-msg");
    lock(true); tell("backup-msg", "Lendo e verificando a cópia privada…");
    try {
      const r = await api.request(endpoint + "/backups", {source});
      if (!current()) return;
      if (!r.backup?.id) throw Error("A captura não retornou um identificador.");
      recordSteps({"Backup":"arquivo privado conferido em " + timeLabel(r.backup.created_at)});
      const sid = r.backup.netconf_session_id;
      const detail = Number.isInteger(sid) ? " · sessão NETCONF " + sid : "";
      tell("backup-msg", "Backup privado criado e verificado · " + r.backup.id + detail);
      byId("backup-latest").replaceChildren(downloadButton(r.backup));
      listSeq++; listing = null;
      void history();
    } catch (e) {
      if (!current()) return;
      if (e.status === 403 && /autoriz|sessão/i.test(e.message)) { unlockedUntil = 0; sessionReady("backup"); }
      else {
        recordSteps({"Backup":"falha na captura; consulte o histórico"});
        tell("backup-msg", e.message, true);
      }
    } finally { if (current()) lock(false); }
  };

  function open(view) {
    const changed = active !== view; active = view;
    if (changed) hidePrivate();
    if (view === "backups") history();
    if (view === "configuracao") loadSnapshot();
  }
  return { changeTarget, loadSnapshot, expire, open, openConsole:consoleView.open, hidePrivate, targetLocked, locked: () => busy };
}
