"use strict";
const form = document.querySelector("#banca-login");
async function enter(body) {
  const feedback = document.querySelector("#retorno");
  try {
    const response = await fetch("/api/banca/entrar", {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: {"Content-Type": "application/json", "X-NOC-Token": document.querySelector('meta[name="noc-token"]').content},
      body: JSON.stringify(body)
    });
    if (response.ok) {
      location.replace(document.body.dataset.startView === "bancada" ? "/#bancada" : "/#operacoes");
      return;
    }
    feedback.textContent = (await response.json()).error || "Entrada recusada.";
  } catch {
    feedback.textContent = "Não foi possível abrir a sessão. Verifique se a bancada está ativa.";
  }
}
if (form) {
  form.addEventListener("submit", event => {
    event.preventDefault();
    const field = document.querySelector("#senha");
    const request = enter({senha: field.value});
    field.value = "";
    return request;
  });
} else if (document.body.dataset.entry === "handoff") {
  enter({});
}
