function initMenuNavegacao() {
    const botao = document.querySelector('.botao-menu');
    const menuLateral = document.querySelector('.menu-lateral');
    const background = document.querySelector('.background');
    const conteudo = document.querySelector('.conteudo');
    const header = document.querySelector('header');
    const root = document.documentElement;
    let ultimoTouchY = 0;
    if (!botao || !menuLateral) return;
    if (!menuLateral.id) {
        menuLateral.id = 'menuLateral';
    }
    botao.setAttribute('aria-controls', menuLateral.id);
    botao.setAttribute('aria-expanded', 'false');
    menuLateral.setAttribute('aria-hidden', 'true');
    if (background) background.setAttribute('aria-hidden', 'true');

    const travarScrollPagina = () => {
        if (document.body.dataset.menuScrollLocked === '1') return;
        const scrollTop = window.scrollY || window.pageYOffset || 0;
        document.body.dataset.menuScrollLocked = '1';
        document.body.dataset.menuScrollTop = String(scrollTop);
        document.body.style.top = `-${scrollTop}px`;
    };

    const liberarScrollPagina = () => {
        if (document.body.dataset.menuScrollLocked !== '1') return;
        const scrollTop = Number(document.body.dataset.menuScrollTop || '0');
        document.body.removeAttribute('data-menu-scroll-locked');
        document.body.removeAttribute('data-menu-scroll-top');
        document.body.style.top = '';
        window.scrollTo(0, scrollTop);
    };

    const syncEstadoMenu = () => {
        const aberto = menuLateral.classList.contains('ativo');
        botao.classList.toggle('ativo', aberto);
        document.body.classList.toggle('menu-open', aberto);
        root.classList.toggle('menu-open', aberto);
        if (aberto) {
            travarScrollPagina();
        } else {
            liberarScrollPagina();
        }
        if (conteudo) conteudo.classList.toggle('ativo', aberto);
        if (header) header.classList.toggle('menu-open', aberto);
        if (background) background.classList.toggle('ativo', aberto);
        botao.setAttribute('aria-expanded', aberto ? 'true' : 'false');
        menuLateral.setAttribute('aria-hidden', aberto ? 'false' : 'true');
        if (background) background.setAttribute('aria-hidden', aberto ? 'false' : 'true');
    };

    const abrirMenu = () => {
        if (menuLateral.classList.contains('ativo')) {
            fecharMenu();
            return;
        }
        menuLateral.classList.add('ativo');
        syncEstadoMenu();
        const primeiroLink = menuLateral.querySelector('a[href]');
        if (primeiroLink) {
            requestAnimationFrame(() => primeiroLink.focus());
        }
    };

    const fecharMenu = () => {
        menuLateral.classList.remove('ativo');
        syncEstadoMenu();
    };

    botao.addEventListener('click', abrirMenu);
    if (background) background.addEventListener('click', fecharMenu);

    document.addEventListener('click', (e) => {
        if (!menuLateral.classList.contains('ativo')) return;
        const alvo = e.target;
        if (menuLateral.contains(alvo)) return;
        if (botao.contains(alvo)) return;
        fecharMenu();
    });

    document.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        if (!menuLateral.classList.contains("ativo")) return;
        fecharMenu();
        botao.focus();
    });

    menuLateral.addEventListener('touchstart', (event) => {
        if (!event.touches || !event.touches.length) return;
        ultimoTouchY = event.touches[0].clientY;
    }, { passive: true });

    menuLateral.addEventListener('touchmove', (event) => {
        if (!menuLateral.classList.contains('ativo') || !event.touches || event.touches.length !== 1) return;
        const atualTouchY = event.touches[0].clientY;
        const deltaY = atualTouchY - ultimoTouchY;
        ultimoTouchY = atualTouchY;

        const noTopo = menuLateral.scrollTop <= 0;
        const naBase = Math.ceil(menuLateral.scrollTop + menuLateral.clientHeight) >= menuLateral.scrollHeight;

        if ((noTopo && deltaY > 0) || (naBase && deltaY < 0)) {
            event.preventDefault();
        }
    }, { passive: false });

    document.addEventListener('touchmove', (event) => {
        if (!menuLateral.classList.contains('ativo')) return;
        if (menuLateral.contains(event.target)) return;
        event.preventDefault();
    }, { passive: false });

    syncEstadoMenu();
}

window.initMenuNavegacao = initMenuNavegacao;
initMenuNavegacao();

function initAppHeaderBackButtons() {
    document.querySelectorAll('[data-app-back]').forEach((botao) => {
        if (botao.dataset.backReady === '1') return;
        botao.dataset.backReady = '1';
        botao.addEventListener('click', (event) => {
            const fallback = botao.getAttribute('data-fallback-url') || botao.getAttribute('href') || '/init';
            const forceFallback = botao.getAttribute('data-back-force-fallback') === '1';
            if (!forceFallback && window.history.length > 1) {
                event.preventDefault();
                window.history.back();
                return;
            }
            event.preventDefault();
            window.location.href = fallback;
        });
    });
}

initAppHeaderBackButtons();

function initSystemOfflineSupport() {
    if (window.__goagendyOfflineSupportReady) return;
    window.__goagendyOfflineSupportReady = true;

    const ensureOfflineNotice = () => {
        let styleEl = document.getElementById("systemOfflineNoticeStyle");
        if (!styleEl) {
            styleEl = document.createElement("style");
            styleEl.id = "systemOfflineNoticeStyle";
            styleEl.textContent = `
                .system-offline-notice {
                    position: fixed;
                    inset: 0;
                    display: none;
                    align-items: center;
                    justify-content: center;
                    padding: 18px;
                    background: rgba(6, 12, 34, 0.48);
                    backdrop-filter: blur(8px);
                    z-index: 4200;
                }
                .system-offline-notice.is-open {
                    display: flex;
                }
                .system-offline-notice__card {
                    width: min(520px, 100%);
                    border-radius: 22px;
                    border: 1px solid rgba(15, 30, 90, 0.12);
                    background: rgba(255, 255, 255, 0.96);
                    box-shadow: 0 24px 54px rgba(10, 18, 50, 0.22);
                    padding: 22px 20px;
                    display: grid;
                    gap: 12px;
                }
                .system-offline-notice__badge {
                    display: inline-flex;
                    align-items: center;
                    justify-content: center;
                    width: fit-content;
                    border-radius: 999px;
                    padding: 7px 12px;
                    background: rgba(24, 35, 102, 0.1);
                    color: #1d2f86;
                    font-size: 11px;
                    font-weight: 800;
                    letter-spacing: 0.08em;
                    text-transform: uppercase;
                }
                .system-offline-notice__title {
                    margin: 0;
                    color: #101d4a;
                    font-size: clamp(24px, 4.4vw, 31px);
                    line-height: 1.08;
                }
                .system-offline-notice__text {
                    margin: 0;
                    color: #5b688c;
                    font-size: 14px;
                    line-height: 1.55;
                }
                .system-offline-notice__actions {
                    display: flex;
                    flex-wrap: wrap;
                    gap: 10px;
                    margin-top: 4px;
                }
                .system-offline-notice__actions button {
                    min-height: 44px;
                    border-radius: 12px;
                    padding: 0 16px;
                    border: none;
                    cursor: pointer;
                    font-size: 14px;
                    font-weight: 700;
                    transition: transform 0.18s ease, filter 0.18s ease, box-shadow 0.18s ease;
                }
                .system-offline-notice__actions button:hover {
                    transform: translateY(-1px);
                    filter: brightness(1.02);
                    box-shadow: 0 10px 22px rgba(17, 35, 111, 0.16);
                }
                .system-offline-notice__retry {
                    background: linear-gradient(135deg, #11236f 0%, #1f348c 100%);
                    color: #fff;
                }
                .system-offline-notice__close {
                    background: #eff3ff;
                    color: #162053;
                }
            `;
            document.head.appendChild(styleEl);
        }

        let root = document.getElementById("systemOfflineNotice");
        if (!root) {
            root = document.createElement("div");
            root.id = "systemOfflineNotice";
            root.className = "system-offline-notice";
            root.setAttribute("aria-live", "assertive");
            root.innerHTML = `
                <div class="system-offline-notice__card" role="dialog" aria-modal="true" aria-labelledby="systemOfflineTitle">
                    <span class="system-offline-notice__badge">Sem conexao</span>
                    <h3 class="system-offline-notice__title" id="systemOfflineTitle">A internet caiu e o sistema entrou em modo de contingencia.</h3>
                    <p class="system-offline-notice__text">Voce ainda pode continuar na tela atual, mas novas paginas e sincronizacoes vao depender da conexao voltar.</p>
                    <div class="system-offline-notice__actions">
                        <button type="button" class="system-offline-notice__retry">Tentar novamente</button>
                        <button type="button" class="system-offline-notice__close">Fechar aviso</button>
                    </div>
                </div>
            `;
            document.body.appendChild(root);

            root.querySelector(".system-offline-notice__retry")?.addEventListener("click", () => {
                window.location.reload();
            });
            root.querySelector(".system-offline-notice__close")?.addEventListener("click", () => {
                root.classList.remove("is-open");
            });
            root.addEventListener("click", (event) => {
                if (event.target === root) {
                    root.classList.remove("is-open");
                }
            });
        }
        return root;
    };

    const toggleOfflineNotice = (open) => {
        const root = ensureOfflineNotice();
        if (!root) return;
        root.classList.toggle("is-open", Boolean(open));
    };

    window.showSystemOfflineNotice = () => toggleOfflineNotice(true);

    window.addEventListener("offline", () => toggleOfflineNotice(true));
    window.addEventListener("online", () => toggleOfflineNotice(false));

    if (navigator.onLine === false) {
        toggleOfflineNotice(true);
    }

    if ("serviceWorker" in navigator) {
        window.addEventListener("load", () => {
            navigator.serviceWorker.register("/service-worker.js").catch(() => {});
        }, { once: true });
    }
}

initSystemOfflineSupport();

function marcarMenuAtivo() {
    const links = document.querySelectorAll('.menu-lateral a[href]');
    if (!links.length) return;

    const atual = window.location.pathname.replace(/\/+$/, '') || '/';
    let melhorLink = null;
    let melhorScore = -1;

    links.forEach((link) => {
        const href = (link.getAttribute('href') || '').trim();
        if (!href || href.startsWith('#')) return;
        const normalizado = href.replace(/\/+$/, '') || '/';

        const isExato = normalizado === atual;
        const isSecao = normalizado !== '/' && (atual === normalizado || atual.startsWith(`${normalizado}/`));
        if (!isExato && !isSecao) return;

        const score = normalizado.length;
        if (score > melhorScore) {
            melhorScore = score;
            melhorLink = link;
        }
    });

    if (melhorLink) {
        melhorLink.classList.add('is-active');
    }
}

marcarMenuAtivo();
const bodyEl = document.body;
const isInitPage = bodyEl?.dataset?.noBack === "1";
const disablePageTransitionLoader = bodyEl?.dataset?.noTransitionLoader === "1";
const shouldShowInitLoader = bodyEl?.dataset?.initLoader === "1" && !isInitPage;

if (isInitPage || disablePageTransitionLoader) {
    const existingLoader = document.getElementById("page-loader");
    if (existingLoader) {
        existingLoader.remove();
    }
    bodyEl.classList.remove("page-transitioning", "init-loading");
}

function ensurePageLoader() {
    let loaderEl = document.getElementById("page-loader");
    if (loaderEl) return loaderEl;

    loaderEl = document.createElement("div");
    loaderEl.id = "page-loader";
    loaderEl.setAttribute("aria-hidden", "true");
    // Fallback para paginas sem init.css: evita mostrar logo solto no rodape.
    loaderEl.style.display = "none";
    loaderEl.innerHTML = `
        <div class="logo-loader-wrap">
            <img class="logo-loader" src="/static/icon/icone.png" alt="Carregando">
        </div>
    `;
    document.body.appendChild(loaderEl);
    return loaderEl;
}

function isTransitionableLink(link, event) {
    if (!link || !link.href) return false;
    if (link.target && link.target.toLowerCase() === "_blank") return false;
    if (link.hasAttribute("download")) return false;
    if (link.dataset && link.dataset.noTransition === "1") return false;
    if (event && (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)) return false;

    const href = link.getAttribute("href") || "";
    if (href.startsWith("#")) return false;
    if (href.startsWith("mailto:") || href.startsWith("tel:") || href.startsWith("javascript:")) return false;

    let url;
    try {
        url = new URL(link.href, window.location.href);
    } catch {
        return false;
    }
    if (url.origin !== window.location.origin) return false;

    return true;
}

function iniciarTransicao(destino) {
    if (disablePageTransitionLoader) {
        window.location.href = destino;
        return;
    }
    const loader = ensurePageLoader();
    if (!loader) return;
    loader.style.display = "flex";
    bodyEl.classList.add("page-transitioning");
    loader.classList.add("ativo");
    setTimeout(() => {
        window.location.href = destino;
    }, 1200);
}

document.querySelectorAll("a[href]").forEach((link) => {
    link.addEventListener("click", (e) => {
        if (navigator.onLine === false) {
            e.preventDefault();
            if (typeof window.showSystemOfflineNotice === "function") {
                window.showSystemOfflineNotice();
            }
            return;
        }
        if (disablePageTransitionLoader) return;
        if (!isTransitionableLink(link, e)) return;
        e.preventDefault();
        iniciarTransicao(link.href);
    });
});

document.querySelectorAll(".cards-init .card").forEach((card) => {
    card.addEventListener("click", (e) => {
        if (navigator.onLine === false) {
            e.preventDefault();
            if (typeof window.showSystemOfflineNotice === "function") {
                window.showSystemOfflineNotice();
            }
            return;
        }
        if (disablePageTransitionLoader) return;
        if (e.target.closest("a[href], button, input, select, textarea")) return;
        const link = card.querySelector("a[href]");
        if (!isTransitionableLink(link, e)) return;
        e.preventDefault();
        iniciarTransicao(link.href);
    });
});

function normalizarTelefone(numero) {
    const digits = (numero || "").toString().replace(/\D/g, "");
    if (!digits) return "";
    if (digits.length <= 11 && !digits.startsWith("55")) {
        return `55${digits}`;
    }
    return digits;
}

async function montarMensagemAniversario(nome, data) {
    const fallback = `Ola, ${nome}!\n\nHoje e um dia especial e queremos desejar um feliz aniversario! Que seu dia seja incrivel.\n\nEstamos a disposicao para cuidar de voce quando quiser.\n\nParabens!`;
    try {
        const res = await fetch("/api/notificacoes/ANIVERSARIO");
        if (!res.ok) return fallback;
        const dataNotif = await res.json();
        const template = dataNotif?.mensagem || fallback;
        return template
            .replaceAll("{cliente}", nome || "")
            .replaceAll("{data}", data || "");
    } catch {
        return fallback;
    }
}

document.querySelectorAll(".btn-aniversario").forEach((btn) => {
    btn.addEventListener("click", async () => {
        const nome = btn.getAttribute("data-nome") || "";
        const telefone = normalizarTelefone(btn.getAttribute("data-telefone") || "");
        const data = btn.getAttribute("data-data") || "";
        if (!telefone) {
            alert("Telefone do cliente nao informado.");
            return;
        }
        const mensagem = await montarMensagemAniversario(nome, data);
        const url = `https://wa.me/${telefone}?text=${encodeURIComponent(mensagem)}`;
        window.open(url, "_blank", "noopener");
    });
});

window.addEventListener("pageshow", () => {
    const loader = document.getElementById("page-loader");
    if (!loader) return;
    if (shouldShowInitLoader) return;

    loader.classList.remove("ativo");
    loader.style.display = "none";
    bodyEl.classList.remove("page-transitioning");
});

const copiarLinkBtn = document.getElementById("copiarLinkAgendamento");
if (copiarLinkBtn) {
    copiarLinkBtn.addEventListener("click", async () => {
        const input = document.getElementById("linkAgendamento");
        if (!input) return;
        const texto = input.value || "";
        try {
            await navigator.clipboard.writeText(texto);
            copiarLinkBtn.textContent = "Copiado!";
            setTimeout(() => {
                copiarLinkBtn.textContent = "Copiar link";
            }, 1800);
        } catch {
            input.select();
            document.execCommand("copy");
            copiarLinkBtn.textContent = "Copiado!";
            setTimeout(() => {
                copiarLinkBtn.textContent = "Copiar link";
            }, 1800);
        }
    });
}

const copiarLinkPortalBtn = document.getElementById("copiarLinkPortalCliente");
if (copiarLinkPortalBtn) {
    copiarLinkPortalBtn.addEventListener("click", async () => {
        const input = document.getElementById("linkPortalCliente");
        if (!input) return;
        const texto = input.value || "";
        try {
            await navigator.clipboard.writeText(texto);
            copiarLinkPortalBtn.textContent = "Copiado!";
            setTimeout(() => {
                copiarLinkPortalBtn.textContent = "Copiar link";
            }, 1800);
        } catch {
            input.select();
            document.execCommand("copy");
            copiarLinkPortalBtn.textContent = "Copiado!";
            setTimeout(() => {
                copiarLinkPortalBtn.textContent = "Copiar link";
            }, 1800);
        }
    });
}

function atualizarQRCodesLinksClientes() {
    const linkAg = document.getElementById("linkAgendamento")?.value || "";
    const linkPortal = document.getElementById("linkPortalCliente")?.value || "";
    const imgAg = document.getElementById("qrAgendamento");
    const imgPortal = document.getElementById("qrPortalCliente");
    const dlAg = document.getElementById("qrAgendamentoDownload");
    const dlPortal = document.getElementById("qrPortalClienteDownload");
    if (imgAg && linkAg) {
        const qrUrl = `/api/qr?size=160&data=${encodeURIComponent(linkAg)}`;
        imgAg.src = qrUrl;
        if (dlAg) dlAg.href = `${qrUrl}&download=1&name=qr-agendamento-online`;
    }
    if (imgPortal && linkPortal) {
        const qrUrl = `/api/qr?size=160&data=${encodeURIComponent(linkPortal)}`;
        imgPortal.src = qrUrl;
        if (dlPortal) dlPortal.href = `${qrUrl}&download=1&name=qr-portal-cliente`;
    }
}

atualizarQRCodesLinksClientes();

const solicitacoesDispensadasInit = new Set();

function formatarDataInit(dataIso) {
    if (!dataIso) return "";
    try {
        const d = new Date(`${dataIso}T00:00:00`);
        return d.toLocaleDateString("pt-BR");
    } catch {
        return dataIso;
    }
}

function renderizarSolicitacoesInit(lista) {
    const container = document.getElementById("solicitacoesLista");
    const badge = document.getElementById("solicitacoesBadge");
    if (!container) return;
    const validas = (lista || []).filter(s => !solicitacoesDispensadasInit.has(Number(s.id)));
    if (badge) {
        if (validas.length) {
            badge.style.display = "inline-flex";
            badge.textContent = String(validas.length);
        } else {
            badge.style.display = "none";
        }
    }
    if (!validas.length) {
        container.innerHTML = '<div class="sem-compromissos"><p>Nenhum pedido pendente.</p></div>';
        return;
    }
    container.innerHTML = "";
    validas.forEach((s) => {
        const el = document.createElement("div");
        el.className = "item-solicitacao";
        const data = formatarDataInit(s.data);
        const hora = s.hora_inicio || "--:--";
        el.innerHTML = `
            <strong>${s.cliente_nome || "Cliente"}</strong>
            <span>${data} às ${hora} · ${s.profissional_nome || "Profissional"} · ${s.servico_nome || "Serviço"}</span>
            <div class="solicitacao-actions">
                <button class="btn-solicitacao btn-confirmar" data-id="${s.id}">Confirmar</button>
                <button class="btn-solicitacao btn-dispensar" data-id="${s.id}">Agora não</button>
            </div>
        `;
        container.appendChild(el);
    });
}

async function carregarSolicitacoesInit() {
    const container = document.getElementById("solicitacoesLista");
    if (!container) return;
    try {
        const res = await fetch("/api/agenda/solicitacoes/pendentes?limit=5");
        if (!res.ok) return;
        const data = await res.json();
        renderizarSolicitacoesInit(Array.isArray(data?.solicitacoes) ? data.solicitacoes : []);
    } catch {}
}

document.addEventListener("click", async (e) => {
    const btn = e.target.closest(".btn-solicitacao");
    if (!btn) return;
    const id = Number(btn.dataset.id);
    if (!id) return;
    if (btn.classList.contains("btn-dispensar")) {
        solicitacoesDispensadasInit.add(id);
        carregarSolicitacoesInit();
        return;
    }
    if (btn.classList.contains("btn-confirmar")) {
        btn.disabled = true;
        const res = await fetch(`/api/agenda/solicitacoes/${id}/confirmar`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({})
        });
        const json = await res.json().catch(() => ({}));
        if (!res.ok) {
            alert(json.erro || "Nao foi possivel confirmar.");
            btn.disabled = false;
            return;
        }
        solicitacoesDispensadasInit.add(id);
        carregarSolicitacoesInit();
    }
});

carregarSolicitacoesInit();
setInterval(carregarSolicitacoesInit, 30000);

const agendamentoBubble = document.getElementById("agendamentoBubble");
const agendamentoPopover = document.getElementById("agendamentoPopover");

function fecharPopoverAgendamento() {
    if (!agendamentoPopover) return;
    agendamentoPopover.classList.remove("is-open");
    agendamentoPopover.setAttribute("aria-hidden", "true");
}

if (agendamentoBubble && agendamentoPopover) {
    agendamentoBubble.addEventListener("click", () => {
        const aberto = agendamentoPopover.classList.toggle("is-open");
        agendamentoPopover.setAttribute("aria-hidden", aberto ? "false" : "true");
    });

    agendamentoPopover.addEventListener("click", (e) => {
        const alvo = e.target;
        if (alvo && alvo.getAttribute("data-agendamento-close") === "true") {
            fecharPopoverAgendamento();
        }
    });

    document.addEventListener("click", (e) => {
        if (!agendamentoPopover.classList.contains("is-open")) return;
        if (agendamentoPopover.contains(e.target) || agendamentoBubble.contains(e.target)) return;
        fecharPopoverAgendamento();
    });

    document.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        if (!agendamentoPopover.classList.contains("is-open")) return;
        fecharPopoverAgendamento();
    });
}

const clienteModal = document.getElementById("cliente-modal");
if (clienteModal) {
    const nomeEl = document.getElementById("clienteModalNome");
    const numeroEl = document.getElementById("clienteModalNumero");
    const servicoEl = document.getElementById("clienteModalServico");
    const profissionalEl = document.getElementById("clienteModalProfissional");
    const statusEl = document.getElementById("clienteModalStatus");
    const horarioEl = document.getElementById("clienteModalHorario");
    const whatsappEl = document.getElementById("clienteModalWhatsapp");

    const normalizarNumero = (numero) => (numero || "").toString().trim();
    const apenasDigitos = (numero) => normalizarNumero(numero).replace(/\D/g, "");
    const formatarNumero = (numero) => {
        const digits = apenasDigitos(numero);
        if (digits.length === 11) {
            return `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7)}`;
        }
        if (digits.length === 10) {
            return `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
        }
        return normalizarNumero(numero);
    };

    const montarLinkWhats = (numero) => {
        const digits = apenasDigitos(numero);
        if (!digits) return "";
        let final = digits;
        if (final.length <= 11 && !final.startsWith("55")) {
            final = `55${final}`;
        }
        return `https://wa.me/${final}`;
    };

    const abrirClienteModal = (dados) => {
        if (!nomeEl || !numeroEl || !servicoEl || !profissionalEl || !statusEl || !horarioEl || !whatsappEl) return;
        nomeEl.textContent = dados.nome || "Nao informado";
        numeroEl.textContent = dados.numero ? formatarNumero(dados.numero) : "Nao informado";
        servicoEl.textContent = dados.servico || "Nao informado";
        profissionalEl.textContent = dados.profissional || "Nao informado";
        statusEl.textContent = dados.status || "Nao informado";
        horarioEl.textContent = dados.hora || "Nao informado";

        const link = montarLinkWhats(dados.numero || "");
        if (link) {
            whatsappEl.href = link;
            whatsappEl.classList.remove("is-disabled");
            whatsappEl.setAttribute("aria-disabled", "false");
        } else {
            whatsappEl.href = "#";
            whatsappEl.classList.add("is-disabled");
            whatsappEl.setAttribute("aria-disabled", "true");
        }

        clienteModal.classList.add("is-open");
        clienteModal.setAttribute("aria-hidden", "false");
    };

    const fecharClienteModal = () => {
        clienteModal.classList.remove("is-open");
        clienteModal.setAttribute("aria-hidden", "true");
    };

    document.querySelectorAll(".cliente-link").forEach((btn) => {
        btn.addEventListener("click", () => {
            const dados = {
                nome: btn.getAttribute("data-cliente-nome") || "",
                numero: btn.getAttribute("data-cliente-numero") || "",
                servico: btn.getAttribute("data-servico") || "",
                profissional: btn.getAttribute("data-profissional") || "",
                status: btn.getAttribute("data-status") || "",
                hora: btn.getAttribute("data-hora") || "",
            };
            abrirClienteModal(dados);
        });
    });

    clienteModal.addEventListener("click", (e) => {
        const alvo = e.target;
        const fechar = alvo && alvo.closest && alvo.closest("[data-cliente-close='true']");
        if (fechar) {
            fecharClienteModal();
        }
    });

    document.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        if (!clienteModal.classList.contains("is-open")) return;
        fecharClienteModal();
    });
}

function iniciarOnboardingInit() {
    const body = document.body;
    if (!body || body.dataset.showOnboarding !== "1") return;

    const steps = [
        {
            title: "Bem-vindo ao GoAgendy",
            text: "Este r\u00e1pido tutorial vai mostrar como utilizar o sistema para organizar seus agendamentos, clientes e servi\u00e7os.",
            target: null,
            nextLabel: "Come\u00e7ar",
        },
        {
            title: "Agenda",
            text: "Aqui \u00e9 onde voc\u00ea visualiza e gerencia todos os seus agendamentos. Nesta \u00e1rea voc\u00ea pode marcar hor\u00e1rios, editar atendimentos e acompanhar sua agenda do dia.",
            target: '[data-onboarding-target="agenda"]',
        },
        {
            title: "Clientes",
            text: "Nesta \u00e1rea voc\u00ea cadastra e consulta seus clientes. Cada cliente possui hist\u00f3rico completo de atendimentos.",
            target: '[data-onboarding-target="clientes"]',
        },
        {
            title: "Servi\u00e7os",
            text: "Aqui voc\u00ea cadastra todos os servi\u00e7os oferecidos no seu neg\u00f3cio. Tamb\u00e9m define valor e dura\u00e7\u00e3o de cada atendimento.",
            target: '[data-onboarding-target="servicos"]',
            missingHint: "Este m\u00f3dulo pode n\u00e3o estar habilitado no seu plano atual.",
        },
        {
            title: "Check-out",
            text: "O check-out serve para finalizar atendimentos e registrar pagamentos realizados pelos clientes.",
            target: '[data-onboarding-target="checkout"]',
        },
        {
            title: "CRM",
            text: "No CRM voce acompanha recorrencia, organiza retornos e melhora a reativacao de clientes.",
            target: '[data-onboarding-target="crm"]',
        },
        {
            title: "Relat\u00f3rios",
            text: "Aqui voc\u00ea acompanha relat\u00f3rios de atendimentos e desempenho do seu neg\u00f3cio.",
            target: '[data-onboarding-target="relatorios"]',
        },
        {
            title: "Despesas",
            text: "Aqui voc\u00ea registra e acompanha os gastos do seu neg\u00f3cio para manter o controle financeiro.",
            target: '[data-onboarding-target="despesas"]',
        },
        {
            title: "Dashboard",
            text: "O Dashboard mostra indicadores importantes do sistema, como movimenta\u00e7\u00e3o e resultados.",
            target: '[data-onboarding-target="dashboard"]',
        },
        {
            title: "Configura\u00e7\u00f5es",
            text: "Nesta \u00e1rea voc\u00ea configura seu sistema, perfil, hor\u00e1rios de atendimento e outras prefer\u00eancias.",
            target: '[data-onboarding-target="configuracoes"]',
            missingHint: "Este m\u00f3dulo pode n\u00e3o estar habilitado no seu plano atual.",
        },
        {
            title: "Pronto!",
            text: "Agora voc\u00ea j\u00e1 sabe como navegar no sistema. Comece criando seus servi\u00e7os, cadastrando clientes e realizando seus agendamentos.",
            target: null,
            nextLabel: "Iniciar",
        },
    ];

    const overlay = document.createElement("div");
    overlay.className = "onboarding-init-overlay is-open";
    overlay.innerHTML = `
        <div class="onboarding-init-panel is-centered" role="dialog" aria-modal="true" aria-live="polite">
            <div class="onboarding-init-step"></div>
            <h3 class="onboarding-init-title"></h3>
            <p class="onboarding-init-text"></p>
            <div class="onboarding-init-actions">
                <button type="button" class="onboarding-btn" data-onboarding-prev="1">Voltar</button>
                <button type="button" class="onboarding-btn primary" data-onboarding-next="1">Pr\u00f3ximo</button>
                <button type="button" class="onboarding-btn link" data-onboarding-skip="1">Pular tutorial</button>
            </div>
        </div>
    `;
    document.body.appendChild(overlay);
    document.body.classList.add("onboarding-open");

    const panel = overlay.querySelector(".onboarding-init-panel");
    const stepEl = overlay.querySelector(".onboarding-init-step");
    const titleEl = overlay.querySelector(".onboarding-init-title");
    const textEl = overlay.querySelector(".onboarding-init-text");
    const prevBtn = overlay.querySelector("[data-onboarding-prev='1']");
    const nextBtn = overlay.querySelector("[data-onboarding-next='1']");
    const skipBtn = overlay.querySelector("[data-onboarding-skip='1']");
    let currentIndex = 0;
    let highlightedEl = null;
    let finalizado = false;

    const persistirConclusao = async (acao) => {
        try {
            await fetch("/api/tutorial/init/concluir", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ acao }),
            });
        } catch (_) {
            // fallback local apenas para evitar repeticao em erro de rede
            localStorage.setItem("goagendy_tutorial_init_seen", "1");
        }
    };

    const limparHighlight = () => {
        if (highlightedEl) {
            highlightedEl.classList.remove("onboarding-highlight-target");
            highlightedEl = null;
        }
    };

    const encerrarTutorial = async (acao, destino) => {
        if (finalizado) return;
        finalizado = true;
        await persistirConclusao(acao);
        limparHighlight();
        overlay.remove();
        document.body.classList.remove("onboarding-open");
        document.body.dataset.showOnboarding = "0";
        if (destino) {
            if (typeof destino === "string" && destino.startsWith("#")) {
                const destinoEl = document.querySelector(destino);
                if (destinoEl) {
                    destinoEl.scrollIntoView({ behavior: "smooth", block: "start", inline: "nearest" });
                    return;
                }
                window.location.href = `/init${destino}`;
                return;
            }
            window.location.href = destino;
        }
    };

    const isTelaCompacta = () => window.matchMedia("(max-width: 768px)").matches;

    const posicionarPanel = (targetEl) => {
        if (isTelaCompacta()) {
            panel.classList.remove("is-centered");
            panel.classList.add("is-mobile");
            panel.style.top = "";
            panel.style.left = "";
            panel.style.transform = "";
            return;
        }

        panel.classList.remove("is-mobile");
        panel.classList.remove("is-centered");
        panel.style.transform = "none";
        if (!targetEl) {
            panel.classList.add("is-centered");
            panel.style.top = "";
            panel.style.left = "";
            panel.style.transform = "";
            return;
        }

        const rect = targetEl.getBoundingClientRect();
        const panelRect = panel.getBoundingClientRect();
        const margem = 12;
        let top = rect.bottom + 10;
        let left = rect.left;

        if (left + panelRect.width + margem > window.innerWidth) {
            left = window.innerWidth - panelRect.width - margem;
        }
        if (left < margem) left = margem;

        if (top + panelRect.height + margem > window.innerHeight) {
            top = rect.top - panelRect.height - 10;
        }
        if (top < margem) {
            top = margem;
        }

        panel.style.top = `${Math.round(top)}px`;
        panel.style.left = `${Math.round(left)}px`;
    };

    const garantirAlvoVisivel = (targetEl) => {
        if (!targetEl) return Promise.resolve();
        const rect = targetEl.getBoundingClientRect();
        const margem = 24;
        const alturaPainelMobile = Math.min(420, Math.round(window.innerHeight * 0.55));
        const limiteInferiorVisivel = isTelaCompacta()
            ? (window.innerHeight - alturaPainelMobile - margem)
            : (window.innerHeight - margem);
        const foraTopo = rect.top < margem;
        const foraBase = rect.bottom > limiteInferiorVisivel;
        if (!foraTopo && !foraBase) return Promise.resolve();

        const bloco = isTelaCompacta() ? "start" : "center";
        targetEl.scrollIntoView({ behavior: "smooth", block: bloco, inline: "nearest" });
        return new Promise((resolve) => setTimeout(resolve, 280));
    };

    const renderStep = async (index) => {
        const step = steps[index];
        if (!step) return;
        currentIndex = index;
        limparHighlight();

        stepEl.textContent = `Passo ${index + 1} de ${steps.length}`;
        titleEl.textContent = step.title;

        const alvo = step.target ? document.querySelector(step.target) : null;
        if (alvo) {
            highlightedEl = alvo;
            highlightedEl.classList.add("onboarding-highlight-target");
            textEl.textContent = step.text;
            await garantirAlvoVisivel(alvo);
            posicionarPanel(alvo);
        } else {
            textEl.textContent = step.missingHint ? `${step.text} ${step.missingHint}` : step.text;
            posicionarPanel(null);
        }

        prevBtn.style.display = index === 0 ? "none" : "inline-flex";
        if (index === steps.length - 1) {
            nextBtn.textContent = "Iniciar";
        } else {
            nextBtn.textContent = step.nextLabel || "Pr\u00f3ximo";
        }
        skipBtn.style.display = index === steps.length - 1 ? "none" : "inline-flex";
    };

    nextBtn.addEventListener("click", async () => {
        if (currentIndex >= steps.length - 1) {
            await encerrarTutorial("concluir", "#comecando-goagendy");
            return;
        }
        await renderStep(currentIndex + 1);
    });

    prevBtn.addEventListener("click", async () => {
        if (currentIndex <= 0) return;
        await renderStep(currentIndex - 1);
    });

    skipBtn.addEventListener("click", async () => {
        await encerrarTutorial("pular", false);
    });

    window.addEventListener("resize", () => {
        if (currentIndex < 0 || currentIndex >= steps.length) return;
        const step = steps[currentIndex];
        const alvo = step?.target ? document.querySelector(step.target) : null;
        posicionarPanel(alvo || null);
    });

    renderStep(0);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciarOnboardingInit);
} else {
    iniciarOnboardingInit();
}

function ajustarIndicadoresInit() {
    const indicadores = document.querySelectorAll(".indicador-card strong");
    indicadores.forEach((el) => {
        const txt = (el.textContent || "").trim();
        const num = parseFloat(txt.replace(/[^\d]/g, ""));
        if (!num) {
            el.classList.add("is-zero");
        } else {
            el.classList.remove("is-zero");
        }
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ajustarIndicadoresInit);
} else {
    ajustarIndicadoresInit();
}
