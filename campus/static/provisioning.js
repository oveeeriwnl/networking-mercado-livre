// A matrícula descreve o acesso cadastrado. O software é identificado na coleta da caixa.
export function pendingCisco(node, snapshot) {
  if (node?.profile !== "cisco-ios") return null;
  if (node.enrollment === "unavailable") {
    return {status:"Não provisionado", image:"Imagem não verificada", unprovisioned:true,
      detail:"Cadastre a matrícula SSH do laboratório e faça a primeira leitura da caixa."};
  }
  if (node.enrollment === "enrolled" && snapshot && snapshot.evidence_type !== "fixture" &&
      !(snapshot.evidence_type === "cisco_ios" && snapshot.version)) {
    return {status:"Identidade não confirmada", image:"Imagem não verificada", unprovisioned:false,
      detail:"A coleta não identificou a versão do software. Releia a caixa para conferir a identidade."};
  }
  if (node.enrollment === "enrolled" && !snapshot) {
    const failed = ["indisponível", "indisponivel", "unavailable", "offline"].includes(String(node.status).toLowerCase());
    return {status:failed ? "Matriculado · leitura indisponível" : "Matriculado · sem leitura",
      image:"Imagem não verificada", unprovisioned:false,
      detail:failed ? "A última tentativa de leitura falhou. Confira o acesso SSH da caixa." : "Matrícula SSH configurada. Leia a caixa para identificar o software em execução."};
  }
  return null;
}
