document.addEventListener("DOMContentLoaded", function () {
    const alerta = document.getElementById("alertaErro");
    const nomeCliente = document.getElementById("nomeCliente");

    const removerAcentos = (texto) =>
        (texto || "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "");

    if (nomeCliente) {
        nomeCliente.addEventListener("input", () => {
            const semAcento = removerAcentos(nomeCliente.value);
            if (semAcento !== nomeCliente.value) {
                nomeCliente.value = semAcento;
            }
        });
    }

    if (alerta) {
        setTimeout(() => {
            alerta.classList.add("fade-out");

            setTimeout(() => {
                alerta.remove();
            }, 600);
        }, 3000); // 4 segundos
    }
});

document.addEventListener("DOMContentLoaded", function () {
    const inputFoto = document.getElementById("fotoClienteInput");
    const previewBox = document.getElementById("fotoPerfilPreviewBox");
    const previewImg = document.getElementById("fotoPerfilPreview");
    const previewIcone = document.getElementById("fotoPerfilIcone");
    let objectUrlAtual = null;

    if (!inputFoto || !previewBox || !previewImg || !previewIcone) return;

    const mostrarFallback = () => {
        previewBox.classList.add("is-visible");
        previewImg.classList.remove("is-visible");
        previewImg.removeAttribute("src");
        previewIcone.classList.add("is-visible");
    };

    inputFoto.addEventListener("change", () => {
        if (objectUrlAtual) {
            URL.revokeObjectURL(objectUrlAtual);
            objectUrlAtual = null;
        }

        const arquivo = inputFoto.files && inputFoto.files[0];
        if (!arquivo) {
            mostrarFallback();
            return;
        }

        objectUrlAtual = URL.createObjectURL(arquivo);
        previewBox.classList.add("is-visible");
        previewImg.src = objectUrlAtual;
        previewImg.classList.add("is-visible");
        previewIcone.classList.remove("is-visible");
    });
});
