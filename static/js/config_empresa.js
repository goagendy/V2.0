const form = document.getElementById("formEmpresa");
const btnEditar = document.getElementById("btnEditar");

const campos = [
  "razao_social",
  "nome_fantasia",
  "cnpj_cpf",
  "telefone",
  "email",
  "endereco",
  "numero",
  "bairro",
  "cidade",
  "estado",
  "cep"
];

function atualizarPreview() {
  const getVal = (name) => (document.querySelector(`[name='${name}']`)?.value || "").trim();
  const endereco = `${getVal("endereco")} ${getVal("numero")}`.trim();
  const cidade = `${getVal("cidade")} - ${getVal("estado")}`.trim();

  const mapa = {
    pv_razao_social: getVal("razao_social"),
    pv_nome_fantasia: getVal("nome_fantasia"),
    pv_cnpj_cpf: getVal("cnpj_cpf"),
    pv_telefone: getVal("telefone"),
    pv_email: getVal("email"),
    pv_endereco: endereco,
    pv_bairro: getVal("bairro"),
    pv_cidade: cidade,
    pv_cep: getVal("cep")
  };

  Object.keys(mapa).forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = mapa[id];
  });
}

let autosaveTimer = null;
function agendarAutoSave() {
  if (!form) return;
  if (autosaveTimer) clearTimeout(autosaveTimer);
  autosaveTimer = setTimeout(async () => {
    const payload = {};
    campos.forEach(c => {
      payload[c] = (document.querySelector(`[name='${c}']`)?.value || "").trim();
    });

    if (!payload.razao_social || !payload.nome_fantasia) return;

    try {
      await fetch("/api/configuracao/empresa", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
    } catch (err) {
      console.error("Erro ao salvar automaticamente:", err);
    }
  }, 700);
}

if (form) {
  campos.forEach(c => {
    const input = form.querySelector(`[name='${c}']`);
    if (!input) return;
    input.addEventListener("input", () => {
      atualizarPreview();
      agendarAutoSave();
    });
  });

  atualizarPreview();
}

if (btnEditar) {
  btnEditar.addEventListener("click", () => {
    const primeiro = form?.querySelector("input[name='razao_social']");
    if (primeiro) primeiro.focus();
  });
}
