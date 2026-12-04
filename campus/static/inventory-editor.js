export function inventoryEditor({get, sites, request, changed}) {
  const dialog = get("inventory-editor");
  const form = get("inventory-form");
  let current = null, saving = false;

  const field = name => form.elements.namedItem(name);
  const message = value => { get("inventory-message").textContent = value || ""; };
  function clearCredentials() {
    get("inventory-ssh-user").value = "";
    get("inventory-ssh-password").value = "";
  }
  function close() {
    clearCredentials();
    if (dialog.open) dialog.close();
  }
  function open(item, site) {
    if (saving) return;
    current = item || null;
    form.reset();
    clearCredentials();
    message("");
    const catalogOnly = !item || item.scope === "catalog";
    const selectedSite = item?.site || site;
    const options = sites().filter(entry => !entry.id.startsWith("@"));
    if (!options.length) return;
    field("site").replaceChildren(...options.map(entry => new Option(entry.name, entry.id)));
    if (!options.some(entry => entry.id === selectedSite)) {
      field("site").add(new Option("Selecione um Site", "", true, true), 0);
    } else field("site").value = selectedSite;
    for (const [name, initial] of Object.entries({
      name: "", ip: "", port: 22, platform: "", role: "access"
    })) field(name).value = item?.[name] ?? initial;
    for (const name of ["ip", "port", "role", "site"]) field(name).disabled = !catalogOnly;
    get("inventory-editor-title").textContent = item ? "Editar equipamento" : "Cadastrar equipamento";
    get("inventory-editor-help").textContent = catalogOnly
      ? "Ficha de catálogo. O acesso SSH exige matrícula de um endpoint aprovado."
      : "Nome e modelo são declarados. A identidade observada aparece na leitura da caixa.";
    get("inventory-observed-serial").textContent = item?.serial
      ? "Série observada · " + item.serial : "Série observada · sem leitura";
    get("inventory-credentials").hidden = item?.profile !== "cisco-ios" || catalogOnly;
    dialog.showModal();
  }
  function busy(value) {
    saving = value;
    get("inventory-submit").disabled = get("inventory-ssh-save").disabled = value;
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (saving || !form.reportValidity()) return;
    const node = current;
    const endpoint = node ? "/api/inventory/" + encodeURIComponent(node.id) : "/api/inventory";
    const values = Object.fromEntries(["name", "ip", "platform", "role", "site"].map(name => [name, field(name).value]));
    values.port = Number(field("port").value);
    busy(true);
    try {
      const response = await request(endpoint, values);
      await changed(response.node);
      close();
    } catch (error) { message(error.message); }
    finally { busy(false); }
  });
  get("inventory-ssh-save").addEventListener("click", async () => {
    if (saving || !current || current.profile !== "cisco-ios" || current.scope === "catalog") return;
    const node = current;
    const username = get("inventory-ssh-user").value.trim();
    const password = get("inventory-ssh-password").value;
    clearCredentials();
    if (!username && !password) { message("Informe o usuário SSH ou uma nova senha."); return; }
    busy(true);
    try {
      await request("/api/inventory/" + encodeURIComponent(node.id) + "/ssh", {username, password});
      await changed({id: node.id}, true);
      message("Acesso SSH atualizado. Faça uma nova leitura da caixa.");
    } catch (error) { message(error.message); }
    finally { busy(false); }
  });
  get("inventory-cancel").addEventListener("click", () => { if (!saving) close(); });
  dialog.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
  dialog.addEventListener("close", clearCredentials);
  return {open, close};
}

export function siteCreator({get, create, selectCreated, allowed}) {
  const dialog = get("site-creator"), form = get("site-create-form");
  const name = get("site-name"), submit = get("site-submit"), cancel = get("site-cancel");
  const message = get("site-create-message");
  let saving = false, created = null;

  get("site-new").addEventListener("click", () => {
    if (!allowed() || saving) return;
    created = null;
    form.reset();
    name.readOnly = false;
    message.textContent = "";
    submit.textContent = "Criar site";
    dialog.showModal();
    name.focus();
  });
  cancel.addEventListener("click", () => { if (!saving) dialog.close(); });
  dialog.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (saving || !allowed()) return;
    const title = name.value.trim();
    if (!title || !form.reportValidity()) {
      message.textContent = "Informe o nome do site.";
      name.focus();
      return;
    }
    saving = true;
    submit.disabled = cancel.disabled = true;
    name.readOnly = true;
    message.textContent = "";
    try {
      // Se a releitura do cenário falhar, repetir o envio apenas recarrega o site já criado.
      if (!created) created = (await create(title)).site;
      await selectCreated(created.id);
      dialog.close();
      get("site-select").focus();
    } catch (error) {
      message.textContent = created ? "Site criado. Não foi possível abrir o inventário. " + error.message : error.message;
      if (created) submit.textContent = "Abrir site criado";
    } finally {
      name.readOnly = Boolean(created);
      saving = false;
      submit.disabled = cancel.disabled = false;
    }
  });
}
