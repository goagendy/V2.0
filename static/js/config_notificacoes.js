document.addEventListener("DOMContentLoaded", () => {
    const MENSAGEM_CONFIRMACAO_ONLINE_PADRAO = `Olá, {cliente}! Tudo bem? 😊✨

Recebemos sua solicitação de agendamento online e já confirmamos para você. ✅

📌 Serviço: {servico}
👤 Profissional: {profissional}
📅 Data: {data}
⏰ Horário: {hora}

Seu horário está garantido! 🗓️

Um dia antes do atendimento, enviaremos uma mensagem para confirmar sua presença. 💬

Se precisar ajustar qualquer informação, é só nos avisar. Estamos à disposição! 🤍`;

    const exemplo = {
        cliente: "Maria Silva",
        data: "15/02/2026",
        hora: "14:30",
        servico: "Corte de Cabelo",
        profissional: "João Santos"
    };

    const confConfirmacao = document.getElementById("confConfirmacao");
    const confLembrete = document.getElementById("confLembrete");
    const confRetorno = document.getElementById("confRetorno");
    const confAniversario = document.getElementById("confAniversario");
    const confFaltantes = document.getElementById("confFaltantes");
    const confConfirmacaoOnline = document.getElementById("confConfirmacaoOnline");

    const msgConfirmacao = document.getElementById("msgConfirmacao");
    const msgLembrete = document.getElementById("msgLembrete");
    const msgRetorno = document.getElementById("msgRetorno");
    const msgAniversario = document.getElementById("msgAniversario");
    const msgFaltantes = document.getElementById("msgFaltantes");
    const msgConfirmacaoOnline = document.getElementById("msgConfirmacaoOnline");

    const previewConfirmacao = document.getElementById("previewConfirmacao");
    const previewLembrete = document.getElementById("previewLembrete");
    const previewRetorno = document.getElementById("previewRetorno");
    const previewAniversario = document.getElementById("previewAniversario");
    const previewFaltantes = document.getElementById("previewFaltantes");
    const previewConfirmacaoOnline = document.getElementById("previewConfirmacaoOnline");

    function renderPreview(texto, elemento) {
        if (!elemento) return;
        let msg = texto || "";
        for (const key in exemplo) {
            msg = msg.replaceAll(`{${key}}`, exemplo[key]);
        }
        elemento.innerText = msg;
    }

    msgConfirmacao?.addEventListener("input", () => renderPreview(msgConfirmacao.value, previewConfirmacao));
    msgLembrete?.addEventListener("input", () => renderPreview(msgLembrete.value, previewLembrete));
    msgRetorno?.addEventListener("input", () => renderPreview(msgRetorno.value, previewRetorno));
    msgAniversario?.addEventListener("input", () => renderPreview(msgAniversario.value, previewAniversario));
    msgFaltantes?.addEventListener("input", () => renderPreview(msgFaltantes.value, previewFaltantes));
    msgConfirmacaoOnline?.addEventListener("input", () => renderPreview(msgConfirmacaoOnline.value, previewConfirmacaoOnline));

    // Garante pré-visualização imediata com o valor vindo do template.
    renderPreview(msgConfirmacao?.value, previewConfirmacao);
    renderPreview(msgLembrete?.value, previewLembrete);
    renderPreview(msgRetorno?.value, previewRetorno);
    renderPreview(msgAniversario?.value, previewAniversario);
    renderPreview(msgFaltantes?.value, previewFaltantes);
    renderPreview(msgConfirmacaoOnline?.value, previewConfirmacaoOnline);

    fetch("/api/notificacoes")
        .then((res) => res.json())
        .then((data) => {
            if (!data.notificacoes) return;

            data.notificacoes.forEach((n) => {
                if (n.tipo === "CONFIRMACAO") {
                    if (confConfirmacao) confConfirmacao.checked = n.ativa === 1;
                    if (msgConfirmacao) msgConfirmacao.value = n.mensagem || "";
                    renderPreview(n.mensagem, previewConfirmacao);
                }

                if (n.tipo === "LEMBRETE") {
                    if (confLembrete) confLembrete.checked = n.ativa === 1;
                    if (msgLembrete) msgLembrete.value = n.mensagem || "";
                    renderPreview(n.mensagem, previewLembrete);
                }

                if (n.tipo === "RETORNO") {
                    if (confRetorno) confRetorno.checked = n.ativa === 1;
                    if (msgRetorno) msgRetorno.value = n.mensagem || "";
                    renderPreview(n.mensagem, previewRetorno);
                }

                if (n.tipo === "ANIVERSARIO") {
                    if (confAniversario) confAniversario.checked = n.ativa === 1;
                    if (msgAniversario) msgAniversario.value = n.mensagem || "";
                    renderPreview(n.mensagem, previewAniversario);
                }

                if (n.tipo === "FALTANTES") {
                    if (confFaltantes) confFaltantes.checked = n.ativa === 1;
                    if (msgFaltantes) msgFaltantes.value = n.mensagem || "";
                    renderPreview(n.mensagem, previewFaltantes);
                }

                if (n.tipo === "CONFIRMACAO_ONLINE") {
                    if (confConfirmacaoOnline) confConfirmacaoOnline.checked = n.ativa === 1;
                    if (msgConfirmacaoOnline) msgConfirmacaoOnline.value = (n.mensagem || "").trim() || MENSAGEM_CONFIRMACAO_ONLINE_PADRAO;
                    renderPreview(msgConfirmacaoOnline?.value, previewConfirmacaoOnline);
                }
            });
        });

    window.salvarConfirmacao = function () {
        salvarDados("CONFIRMACAO", confConfirmacao?.checked, msgConfirmacao?.value, null);
    };

    window.salvarLembrete = function () {
        salvarDados("LEMBRETE", confLembrete?.checked, msgLembrete?.value, 24);
    };

    window.salvarRetorno = function () {
        salvarDados("RETORNO", confRetorno?.checked, msgRetorno?.value, null);
    };

    window.salvarAniversario = function () {
        salvarDados("ANIVERSARIO", confAniversario?.checked, msgAniversario?.value, null);
    };

    window.salvarFaltantes = function () {
        salvarDados("FALTANTES", confFaltantes?.checked, msgFaltantes?.value, null);
    };

    window.salvarConfirmacaoOnline = function () {
        salvarDados("CONFIRMACAO_ONLINE", confConfirmacaoOnline?.checked, msgConfirmacaoOnline?.value, null);
    };
});

function salvarDados(tipo, ativa, mensagem, horas) {
    fetch("/api/notificacoes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            tipo: tipo,
            ativa: ativa ? 1 : 0,
            mensagem: mensagem || "",
            horas_antes: horas
        })
    })
        .then(async (res) => {
            const data = await res.json();

            if (res.ok && data.ok) {
                alert(
                    tipo === "CONFIRMACAO"
                        ? "Confirmação salva com sucesso!"
                        : tipo === "LEMBRETE"
                            ? "Lembrete salvo com sucesso!"
                            : tipo === "RETORNO"
                                ? "Retorno salvo com sucesso!"
                                : tipo === "ANIVERSARIO"
                                    ? "Aniversário salvo com sucesso!"
                                    : tipo === "CONFIRMACAO_ONLINE"
                                        ? "Confirmação online salva com sucesso!"
                                        : "Faltantes salvo com sucesso!"
                );
            } else {
                alert("Erro no servidor: " + (data.error || "Erro desconhecido"));
            }
        })
        .catch((err) => {
            console.error("Erro na requisição:", err);
            alert("Erro de conexão com o servidor.");
        });
}

