let isImporting = false;
let isLoadingClientes = false;
let buscaClientesTimer = null;
let importAnimTimer = null;
let importAnimProgress = 0;
let importAnimStartedAt = 0;

function aguardar(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

function atualizarBarraImportacao(progress) {
    const bar = document.getElementById("importProgressBar");
    const percentual = document.getElementById("importProgressPercent");
    if (bar) bar.style.width = `${Math.max(0, Math.min(100, progress))}%`;
    if (percentual) percentual.textContent = `${Math.round(Math.max(0, Math.min(100, progress)))}%`;
}

function esconderProgressoImportacao() {
    const card = document.getElementById("importProgressCard");
    const wrapperTabela = document.getElementById("clientesTabelaWrapper");
    if (card) {
        card.classList.remove("is-open", "is-success", "is-closing");
        card.setAttribute("hidden", "");
        card.setAttribute("aria-hidden", "true");
    }
    document.body.classList.remove("importing-locked");
    if (wrapperTabela) {
        wrapperTabela.classList.remove("is-hidden");
    }
}

function mostrarProgressoImportacao(totalEstimado = 0) {
    const card = document.getElementById("importProgressCard");
    const wrapperTabela = document.getElementById("clientesTabelaWrapper");
    const titulo = document.getElementById("importProgressTitulo");
    const subtitulo = document.getElementById("importProgressSubtitulo");
    if (card) {
        card.removeAttribute("hidden");
        card.setAttribute("aria-hidden", "false");
        card.classList.remove("is-success", "is-closing");
        card.classList.add("is-open");
    }
    document.body.classList.add("importing-locked");
    if (wrapperTabela) {
        wrapperTabela.classList.add("is-hidden");
    }
    if (titulo) titulo.textContent = "Importando clientes...";
    if (subtitulo) {
        subtitulo.textContent = totalEstimado > 0
            ? `Processando ${totalEstimado} registros`
            : "Processando registros";
    }
}

function resetarAnimacaoImportacao() {
    const titulo = document.getElementById("importProgressTitulo");
    const subtitulo = document.getElementById("importProgressSubtitulo");
    if (importAnimTimer) {
        clearInterval(importAnimTimer);
        importAnimTimer = null;
    }
    importAnimProgress = 0;
    importAnimStartedAt = 0;
    atualizarBarraImportacao(0);
    if (titulo) titulo.textContent = "Importando clientes...";
    if (subtitulo) subtitulo.textContent = "Processando registros";
    esconderProgressoImportacao();
}

function abrirAnimacaoImportacao(totalEstimado = 0) {
    mostrarProgressoImportacao(totalEstimado);
    importAnimProgress = 0;
    importAnimStartedAt = Date.now();
    atualizarBarraImportacao(0);
}

function iniciarProgressoImportacao(totalEstimado = 0) {
    if (importAnimTimer) clearInterval(importAnimTimer);
    const alvo = 90;
    const baseMs = 1800;
    const extraPorRegistro = 18;
    const duracao = Math.min(8500, baseMs + (Math.max(10, totalEstimado) * extraPorRegistro));
    const intervalo = 80;
    const incremento = alvo / Math.max(1, duracao / intervalo);

    importAnimTimer = setInterval(() => {
        importAnimProgress = Math.min(alvo, importAnimProgress + incremento);
        atualizarBarraImportacao(importAnimProgress);
        if (importAnimProgress >= alvo) {
            clearInterval(importAnimTimer);
            importAnimTimer = null;
        }
    }, intervalo);
}

async function finalizarAnimacaoImportacao(importados = 0) {
    if (importAnimTimer) {
        clearInterval(importAnimTimer);
        importAnimTimer = null;
    }
    const titulo = document.getElementById("importProgressTitulo");
    const subtitulo = document.getElementById("importProgressSubtitulo");
    const card = document.getElementById("importProgressCard");

    const minimoVisivel = 1100;
    const elapsed = Date.now() - importAnimStartedAt;
    if (elapsed < minimoVisivel) {
        await aguardar(minimoVisivel - elapsed);
    }

    while (importAnimProgress < 100) {
        importAnimProgress = Math.min(100, importAnimProgress + 2.5);
        atualizarBarraImportacao(importAnimProgress);
        await aguardar(35);
    }

    if (titulo) titulo.textContent = "Importacao concluida com sucesso";
    if (subtitulo) subtitulo.textContent = `${importados} cliente(s) adicionados`;
    card?.classList.add("is-success");
    await aguardar(800);
}

async function falharAnimacaoImportacao() {
    if (importAnimTimer) {
        clearInterval(importAnimTimer);
        importAnimTimer = null;
    }
    await aguardar(180);
    resetarAnimacaoImportacao();
}

function configurarLinksClientes() {
    return;
}

function escaparHtml(texto) {
    return String(texto || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

function criarSkeletonLinhas(qtd = 6) {
    const rows = [];
    for (let i = 0; i < qtd; i += 1) {
        rows.push(`
            <tr class="cliente-skeleton-row">
                <td><div class="skeleton skeleton-text skeleton-nome"></div></td>
                <td><div class="skeleton skeleton-text skeleton-telefone"></div></td>
                <td class="acoes">
                    <div class="skeleton skeleton-circle"></div>
                    <div class="skeleton skeleton-circle"></div>
                </td>
            </tr>
        `);
    }
    return rows.join("");
}

function setLoadingClientes(ativo, qtd = 6) {
    isLoadingClientes = !!ativo;
    const tabela = document.querySelector(".tabela-clientes");
    const tbody = document.querySelector(".tabela-clientes tbody");
    if (!tabela || !tbody) return;
    tabela.classList.toggle("is-loading-clientes", isLoadingClientes);
    if (isLoadingClientes) {
        if (!tbody.dataset.prevHtml) {
            tbody.dataset.prevHtml = tbody.innerHTML;
        }
        tbody.innerHTML = criarSkeletonLinhas(qtd);
    } else if (tbody.querySelector(".cliente-skeleton-row")) {
        tbody.innerHTML = tbody.dataset.prevHtml || "";
    }
    if (!isLoadingClientes) delete tbody.dataset.prevHtml;
}

function renderizarClientesTabela(clientes) {
    const tbody = document.querySelector(".tabela-clientes tbody");
    if (!tbody) return;
    tbody.innerHTML = "";

    clientes.forEach(cliente => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>
                <a class="cliente-link" href="/clientes/${cliente.id}">
                    ${escaparHtml(cliente.nome)}
                </a>
            </td>
            <td>${escaparHtml(cliente.telefone || '-')}</td>
            <td class="acoes">
                <a href="/editar_cliente/${cliente.id}" class="btn-icon" title="Editar">
                    <i class="fa-solid fa-pen"></i>
                </a>
                <form action="/excluir_cliente/${cliente.id}" method="POST" style="display:inline;">
                    <button type="submit" class="btn-icon excluir" title="Inativar" onclick="return confirmAction(event, 'Deseja inativar este cliente?')">
                        <i class="fa-solid fa-user-xmark"></i>
                    </button>
                </form>
            </td>
        `;
        tbody.appendChild(tr);
    });

    configurarLinksClientes();
}

function renderizarFeedbackImportacao(tipo, mensagem, detalhes = []) {
    const box = document.getElementById('importacaoFeedback');
    if (!box) return;

    const msgFinal = String(mensagem || '').trim() || 'Ocorreu um erro ao importar clientes.';
    const classe = tipo === 'sucesso' ? 'alerta-sucesso' : (tipo === 'aviso' ? 'alerta-aviso' : 'alerta-erro');
    let html = `<div class="${classe}"><p>${escaparHtml(msgFinal)}</p>`;
    if (detalhes.length) {
        html += '<ul class="alerta-importacao-lista">';
        detalhes.slice(0, 10).forEach(item => {
            html += `<li>${escaparHtml(item)}</li>`;
        });
        html += '</ul>';
    }
    html += '</div>';
    box.innerHTML = html;
}

async function atualizarTabelaClientes() {
    const main = document.querySelector('.conteudo-clientes');
    const status = main?.dataset?.status || 'ativos';
    if (status !== 'ativos') return;

    const busca = document.getElementById('buscaClientes');
    const termo = busca?.value?.trim() || '';
    setLoadingClientes(true, 7);
    try {
        const res = await fetch(`/api/clientes?q=${encodeURIComponent(termo)}&limit=5000`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.erro || 'Não foi possível atualizar a lista.');
        renderizarClientesTabela(data.clientes || []);
    } finally {
        setLoadingClientes(false);
    }
}

document.addEventListener('DOMContentLoaded', function () {
    resetarAnimacaoImportacao();
    const alerta = document.getElementById('alertaSucesso');

    if (alerta) {
        setTimeout(() => {
            alerta.classList.add('fade-out');
            setTimeout(() => {
                alerta.remove();
            }, 600);
        }, 3000);
    }

    const main = document.querySelector('.conteudo-clientes');
    const status = main?.dataset?.status || 'ativos';
    const btnAtivos = document.getElementById('btnAtivos');
    const btnInativos = document.getElementById('btnInativos');
    if (status === 'inativos') {
        btnInativos?.classList.add('ativo');
    } else {
        btnAtivos?.classList.add('ativo');
    }

    const busca = document.getElementById('buscaClientes');
    if (busca) {
        busca.addEventListener('input', () => {
            if (status === 'inativos') {
                const termo = busca.value.trim().toLowerCase();
                document.querySelectorAll('.tabela-clientes tbody tr').forEach(tr => {
                    const texto = tr.innerText.toLowerCase();
                    tr.style.display = texto.includes(termo) ? '' : 'none';
                });
                return;
            }
            if (buscaClientesTimer) clearTimeout(buscaClientesTimer);
            buscaClientesTimer = setTimeout(() => {
                atualizarTabelaClientes().catch(() => {
                    renderizarFeedbackImportacao('erro', 'Não foi possível carregar clientes.');
                });
            }, 260);
        });
    }

    const inputImportar = document.getElementById('inputImportarClientes');
    const formImportar = document.getElementById('formImportarClientes');

    inputImportar?.addEventListener('change', () => {
        if (isImporting) return;
        if (!inputImportar.files || !inputImportar.files.length) return;
        if (!formImportar) return;
        if (typeof formImportar.requestSubmit === 'function') {
            formImportar.requestSubmit();
        } else {
            formImportar.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
        }
    });

    formImportar?.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (isImporting) {
            return;
        }
        const arquivo = inputImportar?.files?.[0];
        if (!arquivo) {
            renderizarFeedbackImportacao('erro', 'Selecione um arquivo para importar.');
            return;
        }
        const nomeArquivo = (arquivo.name || '').toLowerCase();
        if (!(nomeArquivo.endsWith('.xlsx') || nomeArquivo.endsWith('.csv'))) {
            renderizarFeedbackImportacao('erro', 'Formato inválido. Envie arquivo .xlsx ou .csv.');
            inputImportar.value = '';
            return;
        }
        isImporting = true;
        const btnImportar = document.getElementById('btnImportarClientes');
        btnImportar?.classList.add('is-loading');
        btnImportar?.setAttribute('aria-disabled', 'true');
        renderizarFeedbackImportacao('aviso', 'Importando clientes, aguarde...');
        const estimativaRegistros = Math.max(10, Math.min(500, Math.round((arquivo.size || 0) / 120)));
        abrirAnimacaoImportacao(estimativaRegistros);
        iniciarProgressoImportacao(estimativaRegistros);

        const formData = new FormData();
        formData.append('arquivo_clientes', arquivo);

        try {
            const res = await fetch(formImportar.action || '/clientes/importar', {
                method: 'POST',
                headers: { Accept: 'application/json' },
                body: formData
            });
            const texto = await res.text();
            let data = {};
            try { data = JSON.parse(texto || '{}'); } catch (_) { data = {}; }

            // Fallback: se backend retornou HTML/redirect mas status OK, tratamos como sucesso.
            if (!res.ok || data.ok === false) {
                const erroApi = String(data.erro || '').trim();
                const statusHttp = `HTTP ${res.status}`;
                const msg = erroApi || `Não foi possível importar o arquivo (${statusHttp}).`;
                throw new Error(msg);
            }

            const importados = Number(data.importados || 0);
            const comErro = Number(data.com_erro || 0);
            const detalhes = (data.erros || []).map(e => `Linha ${e.linha}: ${e.erro}`);

            if (importados > 0 && comErro === 0) {
                renderizarFeedbackImportacao('sucesso', `${importados} cliente(s) importado(s) com sucesso.`);
            } else if (importados > 0 && comErro > 0) {
                renderizarFeedbackImportacao('aviso', `${importados} cliente(s) importado(s) e ${comErro} linha(s) com erro.`, detalhes);
            } else {
                renderizarFeedbackImportacao('aviso', 'Nenhum cliente foi importado.', detalhes);
            }
            await finalizarAnimacaoImportacao(importados);
            await atualizarTabelaClientes();
            esconderProgressoImportacao();
        } catch (err) {
            await falharAnimacaoImportacao();
            const msgErro = String(err?.message || '').trim() || 'Erro ao importar clientes.';
            renderizarFeedbackImportacao('erro', msgErro);
            console.error('Falha na importação de clientes:', err);
        } finally {
            const btnImportar = document.getElementById('btnImportarClientes');
            btnImportar?.classList.remove('is-loading');
            btnImportar?.removeAttribute('aria-disabled');
            inputImportar.value = '';
            isImporting = false;
        }
    });

    configurarLinksClientes();

    document.getElementById('fecharClienteModal')?.addEventListener('click', fecharClienteModal);
    document.getElementById('clienteModal')?.addEventListener('click', (e) => {
        if (e.target && e.target.id === 'clienteModal') fecharClienteModal();
    });

    document.getElementById('clienteModalToggle')?.addEventListener('click', () => {
        const lista = document.getElementById('clienteModalAgendamentos');
        const toggle = document.getElementById('clienteModalToggle');
        if (!lista || !toggle) return;
        const aberto = lista.classList.toggle('is-hidden');
        toggle.classList.toggle('is-open', !aberto);
    });
});
function limparTelefone(telefone) {
    return (telefone || "").replace(/\D/g, "");
}

function formatarData(data) {
    if (!data) return "-";
    const [y, m, d] = data.split("-");
    return `${d}/${m}/${y}`;
}

let clienteModalAtualId = null;
let fotoModalAberto = false;
let fotoModalLista = [];
let fotoModalIndex = 0;

async function abrirClienteModal(clienteId) {
    const modal = document.getElementById("clienteModal");
    const fotoImg = document.getElementById("clienteModalFoto");
    const fotoFallback = document.getElementById("clienteModalFotoFallback");
    const fotoForm = document.getElementById("clienteModalFotoForm");
    const fotosGrid = document.getElementById("clienteModalFotos");
    const fotosForm = document.getElementById("clienteModalFotosForm");
    const fotosContador = document.getElementById("clienteModalFotosContador");
    const nomeEl = document.getElementById("clienteModalNome");
    const telEl = document.getElementById("clienteModalTelefone");
    const nascEl = document.getElementById("clienteModalNascimento");
    const endEl = document.getElementById("clienteModalEndereco");
    const whatsEl = document.getElementById("clienteModalWhatsapp");
    const agEl = document.getElementById("clienteModalAgendamentos");

    if (!modal) return;
    clienteModalAtualId = clienteId;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");

    if (nomeEl) nomeEl.textContent = "Carregando...";
    if (telEl) telEl.textContent = "-";
    if (nascEl) nascEl.textContent = "-";
    if (endEl) endEl.textContent = "-";
    if (agEl) agEl.innerHTML = "<div class=\"cliente-modal__item\">Carregando...</div>";
    if (fotoImg) {
        fotoImg.style.display = "none";
        fotoImg.removeAttribute("src");
        fotoImg.removeAttribute("data-src");
    }
    fotoFallback?.classList.remove("is-hidden");
    if (fotoForm) fotoForm.action = `/clientes/${clienteId}/foto`;
    if (fotosForm) fotosForm.action = `/clientes/${clienteId}/fotos`;
    if (fotosGrid) fotosGrid.innerHTML = "";
    if (fotosContador) fotosContador.textContent = "0/5";
    if (whatsEl) {
        whatsEl.classList.add("is-disabled");
        whatsEl.href = "#";
    }

    try {
        const res = await fetch(`/api/clientes/${clienteId}/resumo`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.erro || "Erro ao carregar.");

        const nome = data.cliente?.nome || "-";
        const telefone = data.cliente?.telefone || "";
        const nascimento = data.cliente?.data_nascimento || "";
        const endereco = data.cliente?.endereco || "";
        const foto = data.cliente?.foto || "";
        if (nomeEl) nomeEl.textContent = nome;
        if (telEl) telEl.textContent = telefone || "-";
        if (nascEl) nascEl.textContent = nascimento ? formatarData(nascimento) : "-";
        if (endEl) endEl.textContent = endereco || "-";
        if (foto && fotoImg) {
            fotoImg.src = `/static/uploads/clientes/${foto}`;
            fotoImg.setAttribute("data-src", `/static/uploads/clientes/${foto}`);
            fotoImg.style.display = "block";
            fotoFallback?.classList.add("is-hidden");
        } else {
            fotoFallback?.classList.remove("is-hidden");
        }

        if (fotosGrid) {
            const fotos = data.fotos || [];
            fotosGrid.innerHTML = "";
            fotoModalLista = [];
            fotos.forEach(f => {
                const src = `/static/uploads/clientes/${f.arquivo}`;
                fotoModalLista.push(src);
                const item = document.createElement("div");
                item.className = "cliente-modal__galeria-item";
                item.innerHTML = `
                    <img src="${src}" alt="Foto do cliente" data-src="${src}">
                    <button type="button" class="cliente-modal__galeria-del" data-foto-id="${f.id}">
                        <i class="fa-solid fa-trash"></i>
                    </button>
                `;
                fotosGrid.appendChild(item);
            });
            if (fotosContador) fotosContador.textContent = `${fotos.length}/5`;
        }

        const telLimpo = limparTelefone(telefone);
        if (whatsEl) {
            if (telLimpo) {
                const telComDdi = telLimpo.length <= 11 ? `55${telLimpo}` : telLimpo;
                whatsEl.href = `https://api.whatsapp.com/send?phone=${telComDdi}`;
                whatsEl.classList.remove("is-disabled");
            } else {
                whatsEl.classList.add("is-disabled");
            }
        }

        if (agEl) {
            agEl.classList.add("is-hidden");
            document.getElementById("clienteModalToggle")?.classList.remove("is-open");
            if (!data.agendamentos?.length) {
                agEl.innerHTML = "<div class=\"cliente-modal__item\">Sem agendamentos.</div>";
            } else {
                agEl.innerHTML = "";
                data.agendamentos.forEach(a => {
                    const div = document.createElement("div");
                    div.className = "cliente-modal__item";
                    div.innerHTML = `
                        <strong>${formatarData(a.data)} às ${a.hora_inicio}</strong>
                        <small>${a.servicos || "-"}</small>
                        <small>${a.profissional || "-"} • ${a.status || "-"}</small>
                    `;
                    agEl.appendChild(div);
                });
            }
        }
    } catch (err) {
        if (nomeEl) nomeEl.textContent = "Erro ao carregar";
        if (agEl) agEl.innerHTML = `<div class="cliente-modal__item">${err.message || "Erro"}</div>`;
    }
}

function fecharClienteModal() {
    const modal = document.getElementById("clienteModal");
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
}

document.addEventListener("DOMContentLoaded", function () {
    const fotosForm = document.getElementById("clienteModalFotosForm");
    const fotosGrid = document.getElementById("clienteModalFotos");
    const fotoImg = document.getElementById("clienteModalFoto");
    const fotoModal = document.getElementById("fotoModal");
    const fotoModalImg = document.getElementById("fotoModalImg");
    const fotoModalDownload = document.getElementById("fotoModalDownload");
    const fotoModalPrev = document.getElementById("fotoModalPrev");
    const fotoModalNext = document.getElementById("fotoModalNext");

    function renderFotoModal() {
        if (!fotoModalImg || !fotoModalDownload) return;
        const src = fotoModalLista[fotoModalIndex];
        if (!src) return;
        fotoModalImg.src = src;
        fotoModalImg.classList.remove("is-zoomed");
        fotoModalDownload.href = src;
    }

    function abrirFotoModal(src) {
        if (!fotoModal || !fotoModalImg || !fotoModalDownload) return;
        const idx = fotoModalLista.indexOf(src);
        fotoModalIndex = idx >= 0 ? idx : 0;
        renderFotoModal();
        fotoModal.classList.add("is-open");
        fotoModal.setAttribute("aria-hidden", "false");
        fotoModalAberto = true;
    }

    function fecharFotoModal() {
        if (!fotoModal) return;
        fotoModal.classList.remove("is-open");
        fotoModal.setAttribute("aria-hidden", "true");
        if (fotoModalImg) fotoModalImg.removeAttribute("src");
        fotoModalImg?.classList.remove("is-zoomed");
        if (fotoModalDownload) fotoModalDownload.href = "#";
        fotoModalAberto = false;
    }

    fotosForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const action = fotosForm.getAttribute("action");
        if (!action) return;
        const formData = new FormData(fotosForm);
        try {
            const res = await fetch(action, {
                method: "POST",
                headers: { "Accept": "application/json" },
                body: formData
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.erro || "Erro ao salvar fotos.");
            if (clienteModalAtualId) await abrirClienteModal(clienteModalAtualId);
            fotosForm.reset();
        } catch (err) {
            alert(err.message || "Erro ao salvar fotos.");
        }
    });

    fotosGrid?.addEventListener("click", async (e) => {
        const btn = e.target.closest(".cliente-modal__galeria-del");
        if (!btn) return;
        const fotoId = btn.getAttribute("data-foto-id");
        if (!fotoId || !clienteModalAtualId) return;
        try {
            const res = await fetch(`/clientes/${clienteModalAtualId}/fotos/${fotoId}`, {
                method: "DELETE",
                headers: { "Accept": "application/json" }
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.erro || "Erro ao excluir foto.");
            await abrirClienteModal(clienteModalAtualId);
        } catch (err) {
            alert(err.message || "Erro ao excluir foto.");
        }
    });

    fotosGrid?.addEventListener("click", (e) => {
        const img = e.target.closest(".cliente-modal__galeria-item img");
        if (!img) return;
        const src = img.getAttribute("data-src") || img.getAttribute("src");
        if (src) abrirFotoModal(src);
    });

    fotoImg?.addEventListener("click", () => {
        const src = fotoImg.getAttribute("data-src") || fotoImg.getAttribute("src");
        if (src && !fotoModalLista.includes(src)) {
            fotoModalLista = [src, ...fotoModalLista];
        }
        if (src) abrirFotoModal(src);
    });

    fotoModalImg?.addEventListener("click", () => {
        fotoModalImg.classList.toggle("is-zoomed");
    });

    fotoModalPrev?.addEventListener("click", () => {
        if (!fotoModalLista.length) return;
        fotoModalIndex = (fotoModalIndex - 1 + fotoModalLista.length) % fotoModalLista.length;
        renderFotoModal();
    });

    fotoModalNext?.addEventListener("click", () => {
        if (!fotoModalLista.length) return;
        fotoModalIndex = (fotoModalIndex + 1) % fotoModalLista.length;
        renderFotoModal();
    });

    fotoModal?.addEventListener("click", (e) => {
        if (e.target && e.target.hasAttribute("data-foto-close")) {
            fecharFotoModal();
        }
    });

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && fotoModalAberto) {
            fecharFotoModal();
        }
        if (fotoModalAberto && e.key === "ArrowLeft") {
            fotoModalPrev?.click();
        }
        if (fotoModalAberto && e.key === "ArrowRight") {
            fotoModalNext?.click();
        }
    });
});
