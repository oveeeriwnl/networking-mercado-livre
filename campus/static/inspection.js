// O diálogo só retém a resposta privada enquanto está visível e no mesmo alvo.
import { pendingCisco } from "./provisioning.js";
export function inspection(api) {
  const get = id => document.getElementById(id);
  const box = get("device-console"), field = get("console-command");
  const output = get("console-output"), status = get("console-status");
  const run = get("console-run");
  let epoch = 0;

  function clear() {
    epoch++;
    output.textContent = "";
    status.textContent = "";
    run.disabled = field.disabled = false;
  }
  function close() {
    clear();
    if (box.open) box.close();
  }
  async function send() {
    const node = api.selected();
    if (!node || !box.open || run.disabled || node.enrollment === "unavailable") return;
    const turn = ++epoch, command = field.value, endpoint = api.base();
    output.textContent = "";
    run.disabled = field.disabled = true;
    status.textContent = "Consultando a caixa selecionada…";
    const current = () => turn === epoch && box.open && !document.hidden && api.base() === endpoint;
    try {
      const result = await api.request(endpoint + "/console", {command});
      if (!current()) return;
      if (result.device_id !== String(node.id) || typeof result.content !== "string") {
        throw Error("Resposta incompatível com a caixa selecionada.");
      }
      const source = result.simulated ? "CLI sintética" : "CLI por SSH";
      get("console-origin").textContent = result.simulated ? "Demonstração com CLI sintética" : "Consulta atendida por SSH / Netmiko";
      status.textContent = [source, result.hostname, result.observed_at].filter(Boolean).join(" · ");
      output.textContent = result.prompt + " " + result.command + "\n" + result.content;
    } catch (error) {
      if (current()) status.textContent = error.message;
    } finally {
      if (current()) run.disabled = field.disabled = false;
    }
  }
  function open() {
    const node = api.selected();
    if (!node || node.profile === "ml-linux-switch") return;
    clear();
    get("console-title").textContent = "CLI de consulta · " + node.name;
    const pending = pendingCisco(node, api.snapshot());
    get("console-origin").textContent = pending ? pending.status + " · " + pending.image
      : api.fixture() ? "Demonstração com CLI sintética" : "Transporte de consulta · SSH / Netmiko";
    const vlan = field.querySelector('[value="vlans"]');
    vlan.hidden = vlan.disabled = node.role === "router";
    field.value = "version";
    box.showModal();
    if (node.enrollment === "unavailable") {
      status.textContent = "Perfil previsto · " + node.platform + ". CLI indisponível até a matrícula SSH de uma caixa do laboratório.";
      run.disabled = field.disabled = true;
    } else {
      send();
    }
  }
  get("console-close").addEventListener("click", close);
  box.addEventListener("close", clear);
  field.addEventListener("change", () => {
    if (!run.disabled) { status.textContent = ""; output.textContent = ""; }
  });
  run.addEventListener("click", send);
  document.addEventListener("visibilitychange", () => { if (document.hidden) close(); });
  window.addEventListener("pagehide", close);
  return {open, close};
}

export async function downloadBackup(endpoint, item, current) {
  const token = document.querySelector('meta[name="noc-token"]').content;
  const response = await fetch(endpoint + "/backups/" + encodeURIComponent(item.id) + "/download", {
    method:"POST", credentials:"same-origin", cache:"no-store",
    headers:{"Content-Type":"application/json", "X-NOC-Token":token}, body:"{}"
  });
  if (!response.ok) {
    const error = await response.json();
    throw Error(error.error || "Falha ao baixar a cópia privada.");
  }
  const blob = await response.blob();
  if (!current() || document.hidden) return false;
  if (response.headers.get("X-Backup-SHA256") !== item.sha256 || blob.size !== item.bytes) {
    throw Error("O tamanho ou a identificação da cópia diverge do recibo.");
  }
  const hash = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  const actual = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,"0")).join("");
  if (!current() || document.hidden) return false;
  if (actual !== item.sha256) throw Error("O conteúdo recebido diverge do SHA-256 do recibo.");
  const filename = /(?:^|;\s*)filename="?([A-Za-z0-9_.-]+\.(?:cfg|xml))"?(?:;|$)/i.exec(response.headers.get("Content-Disposition") || "");
  if (!filename) throw Error("O servidor não confirmou o nome do arquivo desta cópia.");
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename[1];
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return true;
}
