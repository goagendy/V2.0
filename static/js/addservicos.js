document.addEventListener("DOMContentLoaded", () => {
    const inputValor = document.getElementById("valorServico");
    const inputDuracao = document.getElementById("duracaoServico");
    const resultadoDuracao = document.getElementById("resultadoTempo");

    if (inputValor) {
        inputValor.addEventListener("input", () => {
            let valor = (inputValor.value || "").replace(/\D/g, "");
            if (!valor) {
                inputValor.value = "";
                return;
            }

            valor = (Number(valor) / 100).toFixed(2);
            valor = valor.replace(".", ",");
            valor = valor.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
            inputValor.value = `R$ ${valor}`;
        });
    }

    if (inputDuracao && resultadoDuracao) {
        const atualizarDuracao = () => {
            const minutos = parseInt(inputDuracao.value || "0", 10) || 0;
            resultadoDuracao.textContent = minutos > 0 ? `Duração: ${minutos} minutos` : "";
        };
        inputDuracao.addEventListener("input", atualizarDuracao);
        atualizarDuracao();
    }
});
