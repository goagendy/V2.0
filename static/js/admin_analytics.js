const periodoSelect = document.getElementById("filtroPeriodo");
const btnAtualizar = document.getElementById("btnAtualizar");
const btnRealtime = document.getElementById("btnRealtime");
const btnExportTrialAtivo = document.getElementById("btnExportTrialAtivo");
const btnExportTrialEncerrado = document.getElementById("btnExportTrialEncerrado");
const btnFiltrar = document.getElementById("btnFiltrar");
const filtroDataInicio = document.getElementById("filtroDataInicio");
const filtroDataFim = document.getElementById("filtroDataFim");

const cardTotalViews = document.getElementById("cardTotalViews");
const cardTempoMedio = document.getElementById("cardTempoMedio");
const cardSessoesAtivas = document.getElementById("cardSessoesAtivas");
const cardDauMau = document.getElementById("cardDauMau");
const cardRetencao = document.getElementById("cardRetencao");
const cardRetencao7d = document.getElementById("cardRetencao7d");
const cardRetencao30d = document.getElementById("cardRetencao30d");
const cardPaginasSessao = document.getElementById("cardPaginasSessao");
const cardUsuariosTrialGratis = document.getElementById("cardUsuariosTrialGratis");
const cardUsuariosAssinaturaAtiva = document.getElementById("cardUsuariosAssinaturaAtiva");

const listaPaginas = document.getElementById("listaPaginas");
const listaUsuarios = document.getElementById("listaUsuarios");
const listaSerie = document.getElementById("listaSerie");
const graficoSerie = document.getElementById("graficoSerie");
const listaUsuariosAtivos = document.getElementById("listaUsuariosAtivos");
const listaErros = document.getElementById("listaErros");
const supportAccountsEl = document.getElementById("supportAccounts");
const supportConsoleStateEl = document.getElementById("supportConsoleState");
const supportSearchEl = document.getElementById("supportSearch");
const supportStatusFilterEl = document.getElementById("supportStatusFilter");
const btnSupportRefresh = document.getElementById("btnSupportRefresh");

let realtimeOn = false;
let realtimeTimer = null;
let ultimoAnalytics = null;
let supportPlans = ["basico", "medio", "premium"];
let supportSearchTimer = null;

marcarExecCardAtivo();

function escapeHtml(valor) {
    return String(valor ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function normalizarPath(path) {
    const bruto = String(path || "").trim();
    if (!bruto) return "/";
    const semQuery = bruto.split("?")[0];
    const semHash = semQuery.split("#")[0];
    const limpo = semHash.replace(/\/+$/, "");
    return limpo || "/";
}

function tituloPagina(path) {
    const p = normalizarPath(path).toLowerCase();
    const exatos = {
        "/": "Página Inicial",
        "/init": "Início",
        "/agenda": "Agenda",
        "/crm": "CRM",
        "/clientes": "Clientes",
        "/checkout": "Checkout",
        "/relatorios": "Relatórios",
        "/dashboard": "Dashboard",
        "/despesas": "Despesas",
        "/configuracao": "Configurações",
        "/configuracao/usuarios": "Configuração de Usuários",
        "/configuracao/profissionais": "Configuração de Profissionais",
        "/configuracao/horarios": "Configuração de Horários",
        "/configuracao/status": "Configuração de Status",
        "/configuracao/notificacoes": "Configuração de Notificações",
        "/admin/controle": "Controle Admin",
        "/notificacoes": "Central de Notificações",
    };
    if (exatos[p]) return exatos[p];
    if (p.startsWith("/api/")) return "API Interna";
    if (p.startsWith("/configuracao/")) return "Configurações";

    const primeira = p.split("/").filter(Boolean)[0] || "pagina";
    return primeira.charAt(0).toUpperCase() + primeira.slice(1);
}

function iconePagina(path) {
    const p = normalizarPath(path).toLowerCase();
    if (p.startsWith("/crm")) return "fa-address-book";
    if (p.startsWith("/agenda")) return "fa-calendar-days";
    if (p.startsWith("/clientes")) return "fa-users";
    if (p.startsWith("/checkout")) return "fa-cash-register";
    if (p.startsWith("/relatorios")) return "fa-chart-column";
    if (p.startsWith("/dashboard")) return "fa-gauge";
    if (p.startsWith("/configuracao")) return "fa-gear";
    if (p.startsWith("/admin")) return "fa-shield-halved";
    if (p.startsWith("/api/")) return "fa-code";
    return "fa-globe";
}

function formatarTempo(segundos) {
    if (!segundos || segundos <= 0) return "0m";
    const min = Math.floor(segundos / 60);
    const h = Math.floor(min / 60);
    const m = min % 60;
    return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

function formatarTs(ts) {
    const n = Number(ts || 0);
    if (!n) return "";
    const d = new Date(n * 1000);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleString("pt-BR");
}

function setSupportState(texto = "", tipo = "info") {
    if (!supportConsoleStateEl) return;
    supportConsoleStateEl.textContent = texto;
    supportConsoleStateEl.dataset.state = tipo;
}

function formatarPlanoLabel(plano) {
    const normalizado = String(plano || "").trim().toLowerCase();
    const labels = {
        basico: "Básico",
        medio: "Padrão",
        premium: "Premium",
        trial: "Trial",
    };
    return labels[normalizado] || (normalizado ? normalizado.charAt(0).toUpperCase() + normalizado.slice(1) : "Sem plano");
}

function formatarDataSuporte(valor) {
    if (!valor) return "Não informado";
    const data = new Date(String(valor).replace(" ", "T"));
    if (Number.isNaN(data.getTime())) return String(valor);
    return data.toLocaleString("pt-BR");
}

function notificarSuporte(mensagem, tipo = "info") {
    if (typeof window.showToast === "function") {
        window.showToast(mensagem, tipo, 3500);
        return;
    }
    alert(mensagem);
}

function marcarExecCardAtivo() {
    const cards = document.querySelectorAll(".exec-card[data-module]");
    if (!cards.length) return;
    const saved = localStorage.getItem("exec_active_module");
    if (saved) {
        cards.forEach((card) => {
            card.classList.toggle("is-active", card.dataset.module === saved);
        });
    }
    cards.forEach((card) => {
        card.addEventListener("click", () => {
            localStorage.setItem("exec_active_module", card.dataset.module || "");
        });
    });
}

function ensureSupportConfirmModal() {
    const modal = document.getElementById("supportConfirmModal");
    if (!modal) return null;
    if (modal.dataset.ready === "1") return modal;

    const finalizar = (confirmado) => {
        modal.classList.remove("is-open");
        modal.setAttribute("aria-hidden", "true");
        document.body.classList.remove("support-confirm-open");

        if (modal._onKey) {
            window.removeEventListener("keydown", modal._onKey);
            modal._onKey = null;
        }

        const focusTarget = modal._returnFocus;
        modal._returnFocus = null;

        const resolver = modal._resolver;
        modal._resolver = null;

        if (focusTarget && typeof focusTarget.focus === "function") {
            window.setTimeout(() => focusTarget.focus(), 0);
        }

        if (typeof resolver === "function") {
            resolver(Boolean(confirmado));
        }
    };

    modal._closeSupportConfirm = finalizar;

    modal.addEventListener("click", (event) => {
        const target = event.target;
        const closeTrigger = target && target.closest ? target.closest("[data-support-confirm-close='1']") : null;
        if (closeTrigger) {
            finalizar(false);
        }
    });

    document.getElementById("supportConfirmOk")?.addEventListener("click", () => {
        finalizar(true);
    });

    modal.dataset.ready = "1";
    return modal;
}

function showSupportConfirm(options = {}) {
    const modal = ensureSupportConfirmModal();
    const fallbackMessage = options.message || "Tem certeza que deseja continuar?";

    if (!modal) {
        if (typeof window.showConfirm === "function") {
            return window.showConfirm(fallbackMessage);
        }
        return Promise.resolve(window.confirm(fallbackMessage));
    }

    if (modal.classList.contains("is-open") && typeof modal._closeSupportConfirm === "function") {
        modal._closeSupportConfirm(false);
    }

    const eyebrowEl = document.getElementById("supportConfirmEyebrow");
    const titleEl = document.getElementById("supportConfirmTitle");
    const messageEl = document.getElementById("supportConfirmMessage");
    const companyEl = document.getElementById("supportConfirmCompany");
    const detailChipEl = document.getElementById("supportConfirmDetailChip");
    const detailLabelEl = document.getElementById("supportConfirmDetailLabel");
    const detailValueEl = document.getElementById("supportConfirmDetailValue");
    const okBtn = document.getElementById("supportConfirmOk");
    const iconEl = document.getElementById("supportConfirmIcon");

    if (eyebrowEl) eyebrowEl.textContent = options.eyebrow || "Suporte operacional";
    if (titleEl) titleEl.textContent = options.title || "Confirmar ação";
    if (messageEl) messageEl.textContent = fallbackMessage;
    if (companyEl) companyEl.textContent = options.company || "-";
    if (detailLabelEl) detailLabelEl.textContent = options.detailLabel || "Plano manual";
    if (detailValueEl) detailValueEl.textContent = options.detailValue || "";
    if (detailChipEl) detailChipEl.hidden = !options.detailValue;
    if (okBtn) okBtn.textContent = options.confirmLabel || "Confirmar";

    if (iconEl) {
        iconEl.className = `fa-solid ${options.icon || "fa-bolt"}`;
    }

    modal.dataset.variant = options.variant || "activate";
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("support-confirm-open");
    modal._returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;

    return new Promise((resolve) => {
        modal._resolver = resolve;
        modal._onKey = (event) => {
            if (event.key === "Escape" && typeof modal._closeSupportConfirm === "function") {
                modal._closeSupportConfirm(false);
            }
        };
        window.addEventListener("keydown", modal._onKey);
        window.requestAnimationFrame(() => okBtn?.focus());
    });
}

function renderSupportAccounts(accounts) {
    if (!supportAccountsEl) return;

    if (!Array.isArray(accounts) || !accounts.length) {
        supportAccountsEl.innerHTML = `
            <article class="support-card support-card--empty">
                <strong>Nenhuma conta encontrada</strong>
                <p>Ajuste o filtro ou pesquise por empresa, nome ou e-mail.</p>
            </article>
        `;
        return;
    }

    supportAccountsEl.innerHTML = accounts.map((account) => {
        const planoAtual = String(account.plano || "").trim().toLowerCase();
        const statusClass = account.bloqueado ? "is-danger" : (account.status_assinatura === "active" ? "is-ok" : "is-warn");
        const planosOptions = supportPlans.map((plano) => `
            <option value="${escapeHtml(plano)}" ${plano === planoAtual ? "selected" : ""}>${escapeHtml(formatarPlanoLabel(plano))}</option>
        `).join("");

        return `
            <article class="support-card ${account.bloqueado ? "support-card--blocked" : ""}" data-support-company="${escapeHtml(account.empresa)}">
                <div class="support-card__top">
                    <div>
                        <h4>${escapeHtml(account.empresa || "Empresa sem nome")}</h4>
                        <p>${escapeHtml(account.nome || "Responsável não informado")}</p>
                    </div>
                    <span class="support-card__badge ${statusClass}">${escapeHtml(account.status_assinatura_label || "Pendente")}</span>
                </div>
                <div class="support-card__meta">
                    <span><strong>E-mail:</strong> ${escapeHtml(account.email || "-")}</span>
                    <span><strong>Telefone:</strong> ${escapeHtml(account.numero || "-")}</span>
                    <span><strong>Plano:</strong> ${escapeHtml(formatarPlanoLabel(account.plano))}</span>
                    <span><strong>Usuários:</strong> ${Number(account.total_usuarios || 0)}</span>
                    <span><strong>Bloqueios de login:</strong> ${Number(account.bloqueios_auth || 0)}</span>
                    <span><strong>Último pagamento:</strong> ${escapeHtml(formatarDataSuporte(account.pago_em))}</span>
                </div>
                <div class="support-card__actions">
                    <label class="support-card__plan">
                        <span>Plano manual</span>
                        <select data-support-plan>
                            ${planosOptions}
                        </select>
                    </label>
                    <button type="button" class="btn-primario" data-support-action="activate_plan">Ativar plano</button>
                    <button type="button" class="btn-secundario" data-support-action="unlock_login">Desbloquear login</button>
                </div>
            </article>
        `;
    }).join("");
}

async function carregarSupportAccounts() {
    if (!supportAccountsEl) return;
    setSupportState("Carregando contas para suporte...", "loading");

    const params = new URLSearchParams({
        q: (supportSearchEl?.value || "").trim(),
        status: supportStatusFilterEl?.value || "todos",
        limit: "30",
    });

    try {
        const res = await fetch(`/api/admin/support/accounts?${params.toString()}`);
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.erro || "Erro ao carregar contas.");
        }
        supportPlans = Array.isArray(data.plans) && data.plans.length ? data.plans : supportPlans;
        renderSupportAccounts(data.accounts || []);
        if (Array.isArray(data.accounts) && data.accounts.length) {
            setSupportState(`${data.accounts.length} conta(s) pronta(s) para suporte.`, "info");
        } else {
            setSupportState("Nenhuma conta correspondente aos filtros.", "empty");
        }
    } catch (error) {
        renderSupportAccounts([]);
        setSupportState(error.message || "Não foi possível carregar as contas de suporte.", "error");
    }
}

async function executarAcaoSuporte(botao) {
    const card = botao?.closest?.("[data-support-company]");
    if (!card) return;

    const empresa = card.getAttribute("data-support-company") || "";
    const action = botao.getAttribute("data-support-action") || "";
    const planSelect = card.querySelector("[data-support-plan]");
    const plano = planSelect?.value || "premium";

    const confirmConfig = action === "activate_plan"
        ? {
            variant: "activate",
            eyebrow: "Intervenção manual",
            title: "Ativar plano manualmente",
            message: `Você está prestes a liberar o plano ${formatarPlanoLabel(plano)} para esta conta.`,
            company: empresa,
            detailLabel: "Plano manual",
            detailValue: formatarPlanoLabel(plano),
            confirmLabel: "Confirmar ativação",
            icon: "fa-bolt",
        }
        : {
            variant: "unlock",
            eyebrow: "Suporte de acesso",
            title: "Desbloquear logins da conta",
            message: "Essa ação remove os bloqueios de acesso aplicados por tentativas inválidas.",
            company: empresa,
            detailLabel: "Operação",
            detailValue: "Desbloqueio de login",
            confirmLabel: "Desbloquear agora",
            icon: "fa-unlock-keyhole",
        };

    const confirmado = await showSupportConfirm(confirmConfig);
    if (!confirmado) return;

    botao.disabled = true;
    const textoOriginal = botao.textContent;
    botao.textContent = action === "activate_plan" ? "Ativando..." : "Desbloqueando...";

    try {
        const res = await fetch("/api/admin/support/actions", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ empresa, action, plano }),
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.erro || "Não foi possível concluir a ação de suporte.");
        }
        notificarSuporte(data.message || "Ação concluída com sucesso.", "success");
        await carregarSupportAccounts();
    } catch (error) {
        notificarSuporte(error.message || "Falha ao executar a ação de suporte.", "error");
    } finally {
        botao.disabled = false;
        botao.textContent = textoOriginal;
    }
}

function renderLista(container, items, render) {
    if (!container) return;
    if (!items || !items.length) {
        container.innerHTML = "<div class='lista-item'><small>Sem dados.</small></div>";
        return;
    }
    container.innerHTML = "";
    items.forEach((item) => {
        const div = document.createElement("div");
        div.className = "lista-item";
        div.innerHTML = render(item);
        container.appendChild(div);
    });
}

function renderGraficoSerie(container, items) {
    if (!container) return;
    container.innerHTML = "";
    if (!items || !items.length) {
        container.innerHTML = "<div class='lista-item'><small>Sem dados.</small></div>";
        return;
    }
    const max = Math.max(...items.map((i) => i.total || 0), 1);
    items.forEach((i) => {
        const barra = document.createElement("div");
        barra.className = "grafico-barra";
        const altura = Math.round(((i.total || 0) / max) * 100);
        barra.style.height = `${altura}%`;
        barra.title = `${i.dia}: ${i.total}`;
        barra.textContent = i.total;
        container.appendChild(barra);
    });
}

function ensureKpiDetailsModal() {
    let modal = document.getElementById("kpiDetailsModal");
    if (modal) return modal;

    modal = document.createElement("div");
    modal.id = "kpiDetailsModal";
    modal.className = "kpi-details-modal";
    modal.innerHTML = `
      <div class="kpi-details-modal__backdrop" data-kpi-close="1"></div>
      <div class="kpi-details-modal__panel" role="dialog" aria-modal="true" aria-labelledby="kpiDetailsTitle">
        <div class="kpi-details-modal__head">
          <h3 id="kpiDetailsTitle">Detalhes</h3>
          <button type="button" class="kpi-details-modal__close" data-kpi-close="1" aria-label="Fechar">
            <i class="fa-solid fa-xmark"></i>
          </button>
        </div>
        <div id="kpiDetailsBody" class="kpi-details-modal__body"></div>
      </div>
    `;
    document.body.appendChild(modal);

    modal.addEventListener("click", (e) => {
        const target = e.target;
        const closeTrigger = target && target.closest ? target.closest("[data-kpi-close='1']") : null;
        if (closeTrigger) {
            modal.classList.remove("is-open");
        }
    });
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") modal.classList.remove("is-open");
    });
    return modal;
}

function renderItemDetalhe(item) {
    const titulo = item.nome || item.path || item.email || `Item #${item.id || "-"}`;
    const subtituloParts = [];
    if (item.email) subtituloParts.push(item.email);
    if (item.empresa) subtituloParts.push(item.empresa);
    const subtitulo = subtituloParts.join(" • ");

    const camposIgnorados = new Set(["nome", "email", "empresa", "id"]);
    const extras = Object.entries(item || {}).filter(([k, v]) => !camposIgnorados.has(k) && v !== null && v !== "");

    const extrasHtml = extras.slice(0, 5).map(([k, v]) => {
        const label = String(k).replace(/_/g, " ");
        const valor = /_ts$/.test(k) ? formatarTs(v) || v : v;
        return `<span><strong>${escapeHtml(label)}:</strong> ${escapeHtml(String(valor))}</span>`;
    }).join("");

    return `
      <article class="kpi-details-item">
        <h4>${escapeHtml(String(titulo || "-"))}</h4>
        ${subtitulo ? `<p>${escapeHtml(subtitulo)}</p>` : ""}
        ${extrasHtml ? `<div class="kpi-details-item__meta">${extrasHtml}</div>` : ""}
      </article>
    `;
}

function abrirDetalhesCard(chave, titulo) {
    const modal = ensureKpiDetailsModal();
    const body = document.getElementById("kpiDetailsBody");
    const titleEl = document.getElementById("kpiDetailsTitle");
    if (!body || !titleEl) return;

    let itens = ultimoAnalytics?.detalhes_cards?.[chave] || [];
    if (chave === "dau_mau") {
        const dau = ultimoAnalytics?.detalhes_cards?.dau || [];
        const mau = ultimoAnalytics?.detalhes_cards?.mau || [];
        const dauFmt = dau.map((x) => ({ ...x, origem: "DAU (24h)" }));
        const mauFmt = mau.map((x) => ({ ...x, origem: "MAU (30d)" }));
        itens = [...dauFmt, ...mauFmt];
    }
    titleEl.textContent = `${titulo} - detalhes`;

    if (!Array.isArray(itens) || !itens.length) {
        body.innerHTML = "<p class='kpi-details-empty'>Sem detalhes para este indicador no período selecionado.</p>";
    } else {
        body.innerHTML = itens.map(renderItemDetalhe).join("");
    }

    modal.classList.add("is-open");
}

function bindCardsDetalhes() {
    const defs = [
        { el: cardTotalViews, key: "total_acessos", title: "Total de acessos" },
        { el: cardTempoMedio, key: "tempo_medio_navegacao", title: "Tempo médio de navegação" },
        { el: cardSessoesAtivas, key: "sessoes_ativas", title: "Sessões ativas (5 min)" },
        { el: cardDauMau, key: "dau_mau", title: "DAU / MAU" },
        { el: cardRetencao, key: "retencao", title: "Retenção (usuários recorrentes)" },
        { el: cardRetencao7d, key: "retencao_7d", title: "Retenção 7 dias" },
        { el: cardRetencao30d, key: "retencao_30d", title: "Retenção 30 dias" },
        { el: cardPaginasSessao, key: "paginas_por_sessao", title: "Páginas por sessão" },
        { el: cardUsuariosTrialGratis, key: "usuarios_trial_gratis", title: "Usuários em teste grátis" },
        { el: cardUsuariosAssinaturaAtiva, key: "usuarios_assinatura_ativa", title: "Usuários com assinatura ativa" },
    ];

    const registrados = new Set();
    defs.forEach((d) => {
        if (!d.el) return;
        const card = d.el.closest(".card-kpi");
        if (!card) return;
        if (!registrados.has(card)) {
            card.classList.add("card-kpi--clickable");
            registrados.add(card);
        }
    });

    defs.forEach((d) => {
        if (!d.el) return;
        const card = d.el.closest(".card-kpi");
        if (!card) return;
        card.addEventListener("click", (e) => {
            const target = e.target;
            if (target && target.closest && target.closest(".metric-help")) return;
            abrirDetalhesCard(d.key, d.title);
        });
    });
}

async function carregarAnalytics(realtime = false) {
    const periodo = periodoSelect?.value || "dia";
    const params = new URLSearchParams({ periodo });
    const inicio = (filtroDataInicio?.value || "").trim();
    const fim = (filtroDataFim?.value || "").trim();
    if (inicio) params.set("inicio", inicio);
    if (fim) params.set("fim", fim);
    if (realtime) params.set("realtime", "1");
    const res = await fetch(`/api/admin/analytics?${params.toString()}`);
    const data = await res.json();
    if (!res.ok) {
        alert(data.erro || "Erro ao carregar métricas.");
        return;
    }

    ultimoAnalytics = data;

    cardTotalViews.textContent = data.total_views || 0;
    cardTempoMedio.textContent = formatarTempo(data.media_sessao || 0);
    cardSessoesAtivas.textContent = data.sessoes_ativas || 0;
    cardDauMau.textContent = `${data.dau || 0} / ${data.mau || 0}`;
    cardRetencao.textContent = `${data.retorno_usuarios || 0} • ${data.taxa_retorno || 0}%`;
    if (cardRetencao7d) {
        const r7 = data.retencao_7d || {};
        cardRetencao7d.textContent = `${r7.recorrentes || 0} • ${r7.taxa || 0}%`;
    }
    if (cardRetencao30d) {
        const r30 = data.retencao_30d || {};
        cardRetencao30d.textContent = `${r30.recorrentes || 0} • ${r30.taxa || 0}%`;
    }
    cardPaginasSessao.textContent = data.paginas_por_sessao ?? 0;
    if (cardUsuariosTrialGratis) {
        cardUsuariosTrialGratis.textContent = data.usuarios_trial_gratis ?? 0;
    }
    if (cardUsuariosAssinaturaAtiva) {
        cardUsuariosAssinaturaAtiva.textContent = data.usuarios_assinatura_ativa ?? 0;
    }

    renderLista(listaPaginas, data.paginas, (p) => {
        const pathRaw = p.path || "/";
        const path = normalizarPath(pathRaw);
        const titulo = tituloPagina(path);
        const icone = iconePagina(path);
        return `
            <div class="page-row">
                <div class="page-main">
                    <span class="page-icon"><i class="fa-solid ${icone}"></i></span>
                    <div class="page-meta">
                        <strong class="page-title">${escapeHtml(titulo)}</strong>
                        <small class="page-path">${escapeHtml(path)}</small>
                    </div>
                </div>
                <span class="page-total">${Number(p.total || 0)}</span>
            </div>
        `;
    });

    renderLista(listaUsuarios, data.usuarios_freq, (u) => `
        <span>${u.nome} <small>(${u.email})</small></span>
        <strong>${u.total} • ${formatarTempo(u.tempo_medio)}</strong>
    `);

    renderLista(listaSerie, data.serie, (s) => `
        <span>${s.dia}</span>
        <strong>${s.total}</strong>
    `);
    renderGraficoSerie(graficoSerie, data.serie || []);

    renderLista(listaUsuariosAtivos, data.usuarios_ativos, (u) => `
        <span>${u.nome} <small>(${u.email})</small></span>
        <strong>${u.status_assinatura || "-"}</strong>
    `);

    renderLista(listaErros, data.erros_paginas, (e) => `
        <span>${e.path}</span>
        <strong>${e.total}</strong>
    `);
}

btnAtualizar?.addEventListener("click", () => carregarAnalytics(false));
btnFiltrar?.addEventListener("click", () => {
    const inicio = (filtroDataInicio?.value || "").trim();
    const fim = (filtroDataFim?.value || "").trim();
    if (!inicio || !fim) {
        alert("Selecione data inicial e final para filtrar.");
        return;
    }
    if (realtimeOn) {
        realtimeOn = false;
        btnRealtime?.classList.remove("ativo");
        if (realtimeTimer) clearInterval(realtimeTimer);
        realtimeTimer = null;
    }
    carregarAnalytics(false);
});

btnRealtime?.addEventListener("click", () => {
    realtimeOn = !realtimeOn;
    btnRealtime.classList.toggle("ativo", realtimeOn);
    if (realtimeOn) {
        carregarAnalytics(true);
        realtimeTimer = setInterval(() => carregarAnalytics(true), 5000);
    } else {
        if (realtimeTimer) clearInterval(realtimeTimer);
        realtimeTimer = null;
    }
});

document.addEventListener("DOMContentLoaded", () => {
    bindCardsDetalhes();
    carregarAnalytics(false);
    carregarSupportAccounts();
});

btnExportTrialAtivo?.addEventListener("click", () => {
    window.location.href = "/api/admin/usuarios-trial/export?tipo=ativo";
});

btnExportTrialEncerrado?.addEventListener("click", () => {
    window.location.href = "/api/admin/usuarios-trial/export?tipo=encerrado";
});

btnSupportRefresh?.addEventListener("click", () => carregarSupportAccounts());

supportStatusFilterEl?.addEventListener("change", () => carregarSupportAccounts());

supportSearchEl?.addEventListener("input", () => {
    if (supportSearchTimer) clearTimeout(supportSearchTimer);
    supportSearchTimer = window.setTimeout(() => carregarSupportAccounts(), 260);
});

supportAccountsEl?.addEventListener("click", (event) => {
    const botao = event.target.closest("[data-support-action]");
    if (!botao) return;
    executarAcaoSuporte(botao);
});
