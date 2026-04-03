document.addEventListener("DOMContentLoaded", () => {
    const container = document.querySelector(".container");
    const modalExcluir = document.getElementById("modalExcluir");
    const btnCancelarExcluir = document.getElementById("cancelarExcluir");
    const btnConfirmarExcluir = document.getElementById("confirmarExcluir");
    const toastSucesso = document.getElementById("toastSucesso");
    const inputImportar = document.getElementById("inputImportarServicos");
    const formImportar = document.getElementById("formImportarServicos");
    const btnImportar = document.getElementById("btnImportarServicos");
    const feedbackImportacao = document.getElementById("importacaoFeedbackServicos");
    const modalProgresso = document.getElementById("importProgressCardServicos");
    const tituloProgresso = document.getElementById("importProgressTituloServicos");
    const subtituloProgresso = document.getElementById("importProgressSubtituloServicos");
    const barraProgresso = document.getElementById("importProgressBarServicos");
    const percentualProgresso = document.getElementById("importProgressPercentServicos");

    let formExcluir = null;
    let linhaExcluir = null;
    let importando = false;
    let timerAnimacao = null;
    let progressoAtual = 0;
    let inicioAnimacao = 0;

    function aguardar(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    function escaparHtml(texto) {
        return String(texto || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function renderizarFeedback(tipo, mensagem, detalhes = []) {
        if (!feedbackImportacao) return;
        const classe = tipo === "sucesso" ? "alerta-sucesso" : (tipo === "aviso" ? "alerta-aviso" : "alerta-erro");
        let html = `<div class="${classe}"><p>${escaparHtml(mensagem)}</p>`;
        if (detalhes.length) {
            html += "<ul class=\"alerta-importacao-lista\">";
            detalhes.slice(0, 10).forEach((item) => {
                html += `<li>${escaparHtml(item)}</li>`;
            });
            html += "</ul>";
        }
        html += "</div>";
        feedbackImportacao.innerHTML = html;
    }

    function atualizarProgresso(valor) {
        const pct = Math.max(0, Math.min(100, valor));
        if (barraProgresso) barraProgresso.style.width = `${pct}%`;
        if (percentualProgresso) percentualProgresso.textContent = `${Math.round(pct)}%`;
    }

    function resetarAnimacaoImportacaoServicos() {
        if (timerAnimacao) {
            clearInterval(timerAnimacao);
            timerAnimacao = null;
        }
        progressoAtual = 0;
        inicioAnimacao = 0;
        atualizarProgresso(0);
        if (tituloProgresso) tituloProgresso.textContent = "Importando serviços...";
        if (subtituloProgresso) subtituloProgresso.textContent = "Processando registros";
        fecharModalProgresso();
    }

    function abrirModalProgresso() {
        if (!modalProgresso) return;
        modalProgresso.removeAttribute("hidden");
        modalProgresso.setAttribute("aria-hidden", "false");
        modalProgresso.classList.remove("is-success");
        progressoAtual = 0;
        inicioAnimacao = Date.now();
        atualizarProgresso(0);
        if (tituloProgresso) tituloProgresso.textContent = "Importando serviços...";
        if (subtituloProgresso) subtituloProgresso.textContent = "Processando registros";
    }

    function fecharModalProgresso() {
        if (!modalProgresso) return;
        modalProgresso.classList.remove("is-success");
        modalProgresso.setAttribute("hidden", "");
        modalProgresso.setAttribute("aria-hidden", "true");
    }

    function iniciarAnimacaoProgresso(estimativa = 60) {
        if (timerAnimacao) clearInterval(timerAnimacao);
        const alvo = 90;
        const baseMs = 1800;
        const extraPorRegistro = 18;
        const duracao = Math.min(8500, baseMs + (Math.max(10, estimativa) * extraPorRegistro));
        const intervalo = 80;
        const inc = alvo / Math.max(1, duracao / intervalo);
        timerAnimacao = setInterval(() => {
            progressoAtual = Math.min(alvo, progressoAtual + inc);
            atualizarProgresso(progressoAtual);
            if (progressoAtual >= alvo) {
                clearInterval(timerAnimacao);
                timerAnimacao = null;
            }
        }, intervalo);
    }

    async function concluirAnimacao(importados = 0) {
        if (timerAnimacao) {
            clearInterval(timerAnimacao);
            timerAnimacao = null;
        }
        const minimoVisivel = 1100;
        const elapsed = Date.now() - inicioAnimacao;
        if (elapsed < minimoVisivel) {
            await aguardar(minimoVisivel - elapsed);
        }
        while (progressoAtual < 100) {
            progressoAtual = Math.min(100, progressoAtual + 2.5);
            atualizarProgresso(progressoAtual);
            await aguardar(35);
        }
        modalProgresso?.classList.add("is-success");
        if (tituloProgresso) tituloProgresso.textContent = "Importacao concluida com sucesso";
        if (subtituloProgresso) subtituloProgresso.textContent = `${importados} serviço(s) adicionados`;
        await aguardar(800);
    }

    async function falharAnimacao() {
        if (timerAnimacao) {
            clearInterval(timerAnimacao);
            timerAnimacao = null;
        }
        await aguardar(180);
        resetarAnimacaoImportacaoServicos();
    }

    function restaurarBotaoImportar() {
        btnImportar?.classList.remove("is-loading");
        btnImportar?.removeAttribute("aria-disabled");
        btnImportar?.removeAttribute("title");
    }

    resetarAnimacaoImportacaoServicos();

    if (container) {
        document.addEventListener("click", (e) => {
            if (modalExcluir?.classList.contains("ativo")) return;
            const alvo = e.target;
            if (!(alvo instanceof Element)) return;

            const clicouNoHeaderOuMenu = Boolean(
                alvo.closest("header") ||
                alvo.closest(".menu-lateral") ||
                alvo.closest(".botao-menu")
            );
            if (clicouNoHeaderOuMenu) return;

            if (!container.contains(alvo)) {
                window.location.href = "/servicos";
            }
        });
    }

    function mostrarToast() {
        if (!toastSucesso) return;
        toastSucesso.classList.add("ativo");
        setTimeout(() => {
            toastSucesso.classList.remove("ativo");
        }, 3000);
    }

    document.querySelectorAll(".form-excluir").forEach((form) => {
        form.addEventListener("submit", (e) => {
            e.preventDefault();
            formExcluir = form;
            linhaExcluir = form.closest("tr");
            modalExcluir?.classList.add("ativo");
        });
    });

    btnCancelarExcluir?.addEventListener("click", () => {
        modalExcluir?.classList.remove("ativo");
        formExcluir = null;
        linhaExcluir = null;
    });

    btnConfirmarExcluir?.addEventListener("click", async () => {
        if (!formExcluir || !linhaExcluir) return;

        modalExcluir?.classList.remove("ativo");
        linhaExcluir.classList.add("excluindo");

        try {
            const response = await fetch(formExcluir.action, { method: "POST" });
            if (!response.ok) throw new Error("Falha ao excluir");

            setTimeout(() => {
                linhaExcluir.remove();
                mostrarToast();
            }, 350);
        } catch {
            alert("Erro ao excluir serviço.");
            linhaExcluir.classList.remove("excluindo");
        } finally {
            formExcluir = null;
            linhaExcluir = null;
        }
    });

    inputImportar?.addEventListener("change", () => {
        if (importando) return;
        const arquivo = inputImportar?.files?.[0];
        if (!arquivo || !formImportar) return;
        const nome = String(arquivo.name || "").toLowerCase();
        if (!(nome.endsWith(".xlsx") || nome.endsWith(".csv"))) {
            renderizarFeedback("erro", "Formato inválido. Envie um arquivo .xlsx ou .csv.");
            inputImportar.value = "";
            return;
        }
        if (typeof formImportar.requestSubmit === "function") {
            formImportar.requestSubmit();
        } else {
            formImportar.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
        }
    });

    formImportar?.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (importando) return;

        const arquivo = inputImportar?.files?.[0];
        if (!arquivo) {
            renderizarFeedback("erro", "Selecione um arquivo para importar.");
            return;
        }

        importando = true;
        btnImportar?.classList.add("is-loading");
        btnImportar?.setAttribute("aria-disabled", "true");
        btnImportar?.setAttribute("title", "Importando...");

        renderizarFeedback("aviso", "Importando serviços, aguarde...");
        const estimativaRegistros = Math.max(10, Math.min(500, Math.round((arquivo.size || 0) / 120)));
        abrirModalProgresso();
        iniciarAnimacaoProgresso(estimativaRegistros);

        const formData = new FormData();
        formData.append("arquivo_servicos", arquivo);

        try {
            const res = await fetch(formImportar.action || "/servicos/importar", {
                method: "POST",
                headers: { Accept: "application/json" },
                body: formData
            });

            const texto = await res.text();
            let data = {};
            try {
                data = JSON.parse(texto || "{}");
            } catch (_) {
                data = {};
            }

            if (!res.ok || data.ok === false) {
                const msgErro = String(data.erro || "").trim() || `Não foi possível importar (${res.status}).`;
                throw new Error(msgErro);
            }

            const importados = Number(data.importados || 0);
            const comErro = Number(data.com_erro || 0);
            const detalhes = (data.erros || []).map((item) => `Linha ${item.linha}: ${item.erro}`);

            if (importados > 0 && comErro === 0) {
                renderizarFeedback("sucesso", `${importados} serviço(s) importado(s) com sucesso.`);
            } else if (importados > 0 && comErro > 0) {
                renderizarFeedback("aviso", `${importados} serviço(s) importado(s) e ${comErro} linha(s) com erro.`, detalhes);
            } else {
                renderizarFeedback("aviso", "Nenhum serviço foi importado.", detalhes);
            }

            await concluirAnimacao(importados);
            window.location.reload();
        } catch (err) {
            await falharAnimacao();
            renderizarFeedback("erro", String(err?.message || "Erro ao importar serviços."));
            console.error("Falha na importação de serviços:", err);
        } finally {
            restaurarBotaoImportar();
            inputImportar.value = "";
            importando = false;
        }
    });
});
