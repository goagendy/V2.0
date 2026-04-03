function formatarTelefoneBrasil(valor) {
    const digitos = String(valor || "").replace(/\D/g, "").slice(0, 11);

    if (!digitos) return "";
    if (digitos.length <= 2) return `(${digitos}`;
    if (digitos.length <= 6) return `(${digitos.slice(0, 2)}) ${digitos.slice(2)}`;
    if (digitos.length <= 10) {
        return `(${digitos.slice(0, 2)}) ${digitos.slice(2, 6)}-${digitos.slice(6)}`;
    }
    return `(${digitos.slice(0, 2)}) ${digitos.slice(2, 7)}-${digitos.slice(7)}`;
}

function aplicarMascaraTelefone(inputEl) {
    if (!inputEl || inputEl.dataset.telefoneMask === "1") return;

    const atualizarValor = () => {
        inputEl.value = formatarTelefoneBrasil(inputEl.value);
    };

    inputEl.addEventListener("input", atualizarValor);
    inputEl.addEventListener("blur", atualizarValor);
    inputEl.dataset.telefoneMask = "1";
    atualizarValor();
}

document.addEventListener("DOMContentLoaded", () => {
    const campos = document.querySelectorAll(
        '#telefoneCliente, input[name="telefone"], input[data-telefone-mask]'
    );

    campos.forEach(aplicarMascaraTelefone);
});

window.formatarTelefoneBrasil = formatarTelefoneBrasil;
window.aplicarMascaraTelefone = aplicarMascaraTelefone;
