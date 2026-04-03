// VARIÁVEIS GLOBAIS
let statusDisponiveis = [];
let coresPorStatus = {};
let diaSelecionado = null;
let horaSelecionada = null;
let agendamentoId = null;
let agendamentoAtual = null;
let calendar;
let miniCalendar;
let profissionalSelecionado = null;
let possuiProfissionais = false;
let checkoutPromptId = null;
let horariosCache = [];
let intervalosCache = [];
let clienteSelecionadoId = null;
let clienteBuscaTimer = null;
let servicosSelecionados = [];
let clienteSelecionadoDetalheId = null;
let clienteBuscaDetalheTimer = null;
let servicosSelecionadosDetalhe = [];
let servicosDisponiveisDetalhe = [];
let profissionaisDisponiveisDetalhe = [];
let detalheValidacaoTimer = null;
const agendaSearchParams = new URLSearchParams(window.location.search);
const profissionalInicialId = agendaSearchParams.get("profissional_id");
const agendaQuickAction = agendaSearchParams.get("quick");
const agendaOpenAgendamentoId = Number(agendaSearchParams.get("agendamento") || 0);
let clienteHoverTimer = null;
let clientePopoverPinned = false;
let agendaTouchStartX = 0;
let agendaTouchStartY = 0;
let agendaResponsiveResizeTimer = null;
let modalSucessoTimer = null;
let agendaEventosCache = [];
let agendaLinhaAgoraTimer = null;
let intervaloAgendaMinutos = 15;
let profMiniModalTipoAtual = "agendamentos";
let agendaEventoTooltipEl = null;
let agendaTooltipEventId = null;
let agendaTooltipLastPos = null;
let agendaUltimoCliqueCelula = { key: null, ts: 0 };
let solicitacaoOnlineAtual = null;
let solicitacaoOnlineTimer = null;
let solicitacaoOnlineWhatsappAtual = null;
const solicitacoesOnlineDispensadas = new Set();
const AGENDA_DUPLO_CLIQUE_MS = 420;

function limparParametroAgenda(nome) {
    const url = new URL(window.location.href);
    url.searchParams.delete(nome);
    const proximaUrl = `${url.pathname}${url.search ? url.search : ""}${url.hash || ""}`;
    window.history.replaceState({}, "", proximaUrl);
}

async function aplicarAberturaInicialAgenda() {
    if (agendaQuickAction === "new") {
        setTimeout(() => {
            prepararNovoAgendamentoRapido();
            limparParametroAgenda("quick");
        }, 90);
        return;
    }

    if (!agendaOpenAgendamentoId || Number.isNaN(agendaOpenAgendamentoId)) return;
    setTimeout(async () => {
        try {
            agendamentoId = agendaOpenAgendamentoId;
            await abrirModalDetalhes();
        } catch (err) {
            console.error("Falha ao abrir agendamento inicial:", err);
        } finally {
            limparParametroAgenda("agendamento");
        }
    }, 140);
}

function exibirErroAgenda(mensagem, detalhe) {
    const calendarEl = document.getElementById("calendar");
    if (!calendarEl) return;
    const texto = detalhe ? `${mensagem}\n${detalhe}` : mensagem;
    calendarEl.innerHTML = `
        <div style="padding:16px;border:1px solid #c62828;border-radius:10px;background:#fff3f3;color:#8b0000;font-weight:600;white-space:pre-wrap;">
            ${texto}
        </div>
    `;
}

function garantirTooltipEventoAgenda() {
    if (agendaEventoTooltipEl) return agendaEventoTooltipEl;
    const el = document.createElement("div");
    el.className = "agenda-event-tooltip";
    document.body.appendChild(el);
    agendaEventoTooltipEl = el;
    return el;
}

function abrirTooltipEventoAgenda(texto, x, y) {
    const el = garantirTooltipEventoAgenda();
    el.textContent = texto || "";
    el.classList.add("is-visible");
    posicionarTooltipEventoAgenda(x, y);
}

function posicionarTooltipEventoAgenda(x, y) {
    const el = garantirTooltipEventoAgenda();
    const margem = 14;
    const offset = 16;
    let left = x + offset;
    let top = y + offset;
    const w = el.offsetWidth || 260;
    const h = el.offsetHeight || 120;
    if (left + w + margem > window.innerWidth) {
        left = Math.max(margem, x - w - offset);
    }
    if (top + h + margem > window.innerHeight) {
        top = Math.max(margem, y - h - offset);
    }
    el.style.left = `${left}px`;
    el.style.top = `${top}px`;
    agendaTooltipLastPos = { x, y };
}

function fecharTooltipEventoAgenda() {
    if (!agendaEventoTooltipEl) return;
    agendaEventoTooltipEl.classList.remove("is-visible");
    agendaTooltipEventId = null;
}

function atualizarTooltipEventoAgenda(evento) {
    if (!agendaEventoTooltipEl) return;
    if (!agendaEventoTooltipEl.classList.contains("is-visible")) return;
    if (!evento || !agendaTooltipEventId) return;
    if (String(agendaTooltipEventId) !== String(evento.id)) return;
    agendaEventoTooltipEl.textContent = montarTooltipEventoAgenda(evento);
    if (agendaTooltipLastPos) {
        posicionarTooltipEventoAgenda(agendaTooltipLastPos.x, agendaTooltipLastPos.y);
    }
}

function obterTokenCsrf() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? (meta.getAttribute("content") || "").trim() : "";
}

function cabecalhosComCsrf(headersBase) {
    const headers = new Headers(headersBase || {});
    const token = obterTokenCsrf();
    if (token) {
        headers.set("X-CSRF-Token", token);
        headers.set("X-CSRFToken", token);
    }
    return headers;
}

async function garantirFullCalendar() {
    if (window.FullCalendar && typeof FullCalendar.Calendar === "function") {
        return true;
    }

    const src = "/static/vendor/fullcalendar/index.global.min.js";
    const jaExiste = Array.from(document.scripts || []).some((s) => {
        const atual = s.getAttribute("src") || "";
        return atual.includes("/static/vendor/fullcalendar/index.global.min.js");
    });

    if (jaExiste) {
        // Script ja foi injetado na pagina; aguarda um tick para execucao.
        await new Promise((resolve) => setTimeout(resolve, 50));
        return !!(window.FullCalendar && typeof FullCalendar.Calendar === "function");
    }

    await new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = src;
        script.async = false;
        const metaNonce = document.querySelector('meta[name="csp-nonce"]');
        if (metaNonce && metaNonce.content) {
            script.setAttribute("nonce", metaNonce.content);
        }
        script.onload = resolve;
        script.onerror = () => reject(new Error("Falha ao baixar FullCalendar."));
        document.head.appendChild(script);
    });

    return !!(window.FullCalendar && typeof FullCalendar.Calendar === "function");
}

window.addEventListener("error", (ev) => {
    const msg = ev?.message || "Erro inesperado de JavaScript.";
    exibirErroAgenda("Erro ao carregar Agenda.", msg);
});

window.addEventListener("unhandledrejection", (ev) => {
    const motivo = ev?.reason;
    const msg = (motivo && (motivo.message || String(motivo))) || "Promise rejeitada sem tratamento.";
    exibirErroAgenda("Erro ao carregar Agenda.", msg);
});

function obterServicosSelecionados() {
    return servicosSelecionados.slice();
}

function calcularTotaisServicos() {
    const selecionados = obterServicosSelecionados();
    let totalValor = 0;
    let totalDuracao = 0;
    selecionados.forEach(s => {
        totalValor += Number(s.valor || 0);
        totalDuracao += parseInt(s.duracao || "0", 10) || 0;
    });
    return { totalValor, totalDuracao, selecionados };
}

function renderServicosSelecionados() {
    const container = document.getElementById("listaServicosSelecionados");
    if (!container) return;
    container.innerHTML = "";
    if (servicosSelecionados.length === 0) {
        const vazio = document.createElement("div");
        vazio.className = "servicos-vazio";
        vazio.textContent = "Nenhum servi\u00e7o adicionado ainda.";
        container.appendChild(vazio);
        return;
    }
    servicosSelecionados.forEach(s => {
        const chip = document.createElement("div");
        chip.className = "servico-chip";
        chip.innerHTML = `
            <span>${s.nome}</span>
            <button type="button" data-id="${s.id}" aria-label="Remover servi\u00e7o" title="Remover">
                <i class="fa-solid fa-xmark"></i>
            </button>
        `;
        chip.querySelector("button").addEventListener("click", () => {
            servicosSelecionados = servicosSelecionados.filter(x => String(x.id) !== String(s.id));
            renderServicosSelecionados();
            atualizarResumoServicos();
        });
        container.appendChild(chip);
    });
}

function obterServicosSelecionadosDetalhe() {
    return servicosSelecionadosDetalhe.slice();
}

function calcularTotaisServicosDetalhe() {
    const selecionados = obterServicosSelecionadosDetalhe();
    let totalValor = 0;
    let totalDuracao = 0;
    selecionados.forEach(s => {
        totalValor += Number(s.valor || 0);
        totalDuracao += parseInt(s.duracao || "0", 10) || 0;
    });
    return { totalValor, totalDuracao, selecionados };
}

function renderServicosSelecionadosDetalhe() {
    const container = document.getElementById("detalheServicosSelecionados");
    if (!container) return;
    container.innerHTML = "";
    if (servicosSelecionadosDetalhe.length === 0) {
        const vazio = document.createElement("div");
        vazio.className = "servicos-vazio";
        vazio.textContent = "Nenhum serviço adicionado ainda.";
        container.appendChild(vazio);
        return;
    }
    servicosSelecionadosDetalhe.forEach(s => {
        const chip = document.createElement("div");
        chip.className = "servico-chip";
        chip.innerHTML = `
            <span>${s.nome}</span>
            <button type="button" data-id="${s.id}" aria-label="Remover serviço" title="Remover">
                <i class="fa-solid fa-xmark"></i>
            </button>
        `;
        chip.querySelector("button").addEventListener("click", () => {
            servicosSelecionadosDetalhe = servicosSelecionadosDetalhe.filter(x => String(x.id) !== String(s.id));
            renderServicosSelecionadosDetalhe();
            atualizarResumoServicosDetalhe();
            validarDisponibilidadeDetalhe();
        });
        container.appendChild(chip);
    });
}

function atualizarBotaoAddServicoDetalhe() {
    const select = document.getElementById("detalheServicoSelect");
    const btn = document.getElementById("detalheBtnAddServico");
    if (!select || !btn) return;
    btn.disabled = !select.value;
}

function atualizarResumoServicosDetalhe() {
    const valorEl = document.getElementById("detalheValorTotal");
    const duracaoEl = document.getElementById("detalheDuracaoTotal");
    const horaFimPreview = document.getElementById("detalheHoraFimPreview");
    const horaInput = document.getElementById("detalheHora");
    const { totalValor, totalDuracao } = calcularTotaisServicosDetalhe();

    if (valorEl) {
        valorEl.textContent = Number(totalValor).toFixed(2).replace(".", ",");
    }
    if (duracaoEl) {
        duracaoEl.textContent = totalDuracao ? String(totalDuracao) : "0";
    }
    if (horaFimPreview) {
        if (horaInput?.value && totalDuracao) {
            const horaFim = calcularHoraFim(horaInput.value, totalDuracao);
            horaFimPreview.textContent = `Término previsto: ${horaFim}`;
        } else {
            horaFimPreview.textContent = "";
        }
    }
}

function atualizarBotaoAddServico() {
    const select = document.getElementById("servicoSelect");
    const btn = document.getElementById("btnAddServico");
    if (!select || !btn) return;
    btn.disabled = !select.value;
}

function atualizarResumoServicos() {
    const valorServico = document.getElementById("valorServico");
    const duracaoServico = document.getElementById("duracaoServico");
    const horaFimPreview = document.getElementById("horaFimPreview");
    const { totalValor, totalDuracao } = calcularTotaisServicos();

    if (valorServico) {
        valorServico.textContent = Number(totalValor).toFixed(2).replace(".", ",");
    }
    if (duracaoServico) {
        duracaoServico.textContent = totalDuracao ? String(totalDuracao) : "0";
    }

    if (horaFimPreview) {
        if (horaSelecionada && totalDuracao) {
            const horaFim = calcularHoraFim(horaSelecionada, totalDuracao);
            horaFimPreview.innerText = `T\u00e9rmino previsto: ${horaFim}`;
        } else {
            horaFimPreview.textContent = "";
        }
    }
}

function aplicarMascaraTelefone(inputEl) {
    if (!inputEl || inputEl.dataset.telefoneMask) return;
    inputEl.addEventListener("input", () => {
        let v = inputEl.value.replace(/\D/g, "");
        if (v.length > 11) v = v.slice(0, 11);
        if (v.length > 10) {
            inputEl.value = v.replace(/(\d{2})(\d{5})(\d{4})/, "($1) $2-$3");
        } else if (v.length > 6) {
            inputEl.value = v.replace(/(\d{2})(\d{4})(\d{0,4})/, "($1) $2-$3");
        } else if (v.length > 2) {
            inputEl.value = v.replace(/(\d{2})(\d{0,5})/, "($1) $2");
        } else {
            inputEl.value = v;
        }
    });
    inputEl.dataset.telefoneMask = "1";
}

function formatarDataISO(data) {
    const y = data.getFullYear();
    const m = String(data.getMonth() + 1).padStart(2, "0");
    const d = String(data.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
}

function normalizarHoraAgenda(hora, fallback) {
    const txt = String(hora || "").trim();
    if (!txt) return fallback;
    const m = txt.match(/^(\d{1,2}):(\d{2})/);
    if (!m) return fallback;
    const h = Math.max(0, Math.min(23, parseInt(m[1], 10)));
    const min = Math.max(0, Math.min(59, parseInt(m[2], 10)));
    return `${String(h).padStart(2, "0")}:${String(min).padStart(2, "0")}:00`;
}

function normalizarIntervaloAgenda(valor) {
    const n = Number.parseInt(valor, 10);
    return [5, 10, 15, 20, 30].includes(n) ? n : 15;
}

function obterDuracaoIntervaloAgenda() {
    return `00:${String(intervaloAgendaMinutos).padStart(2, "0")}:00`;
}

function ajustarHoraAoIntervaloAgenda(hora) {
    const txt = String(hora || "").trim();
    const m = txt.match(/^(\d{1,2}):(\d{2})/);
    if (!m) return txt;
    const h = parseInt(m[1], 10);
    const min = parseInt(m[2], 10);
    const total = Math.max(0, (h * 60) + min);
    const ajustado = Math.floor(total / intervaloAgendaMinutos) * intervaloAgendaMinutos;
    return `${String(Math.floor(ajustado / 60)).padStart(2, "0")}:${String(ajustado % 60).padStart(2, "0")}`;
}

function calcularJanelaHorariosAgenda() {
    const ativos = (horariosCache || []).filter((h) => h && !h.fechado && h.hora_inicio && h.hora_fim);
    if (!ativos.length) {
        return { min: "07:00:00", max: "23:00:00" };
    }
    const paraMinutos = (hora) => {
        const m = String(hora || "").match(/^(\d{1,2}):(\d{2})/);
        if (!m) return null;
        return parseInt(m[1], 10) * 60 + parseInt(m[2], 10);
    };

    let minIni = null;
    let maxFim = null;
    ativos.forEach((h) => {
        const ini = paraMinutos(h.hora_inicio);
        const fim = paraMinutos(h.hora_fim);
        if (ini !== null) minIni = (minIni === null ? ini : Math.min(minIni, ini));
        if (fim !== null) maxFim = (maxFim === null ? fim : Math.max(maxFim, fim));
    });

    if (minIni === null || maxFim === null || maxFim <= minIni) {
        return { min: "07:00:00", max: "23:00:00" };
    }

    const paraHora = (total) => `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}:00`;
    return {
        min: paraHora(minIni),
        max: paraHora(maxFim)
    };
}

function aplicarJanelaHorariosAgenda() {
    if (!calendar) return;
    const janela = calcularJanelaHorariosAgenda();
    calendar.setOption("slotMinTime", janela.min);
    calendar.setOption("slotMaxTime", janela.max);
}

function isAgendaMobile() {
    return window.innerWidth <= 640;
}

function isAgendaTablet() {
    return window.innerWidth > 640 && window.innerWidth <= 1024;
}

function formatarTituloAgenda(data) {
    if (!data) return "";
    return data.toLocaleDateString("pt-BR", {
        weekday: "short",
        day: "2-digit",
        month: "short"
    });
}

function atualizarAgendaMobileLabel() {
    const label = document.getElementById("agendaCurrentLabel");
    if (!label || !calendar) return;
    if (calendar.view.type === "timeGridDay") {
        label.textContent = formatarTituloAgenda(calendar.getDate());
    } else {
        label.textContent = calendar.view.title || "Semana";
    }
}

function atualizarBotoesModoAgenda() {
    const btnDay = document.getElementById("agendaViewDay");
    const btnWeek = document.getElementById("agendaViewWeek");
    if (!btnDay || !btnWeek || !calendar) return;
    const isDay = calendar.view.type === "timeGridDay";
    btnDay.classList.toggle("is-active", isDay);
    btnWeek.classList.toggle("is-active", !isDay);
}

function aplicarLayoutResponsivoAgenda() {
    if (!calendar) return;
    const duracao = obterDuracaoIntervaloAgenda();

    if (isAgendaMobile()) {
        calendar.setOption("headerToolbar", { left: "", center: "title", right: "" });
        calendar.setOption("slotDuration", duracao);
        calendar.setOption("snapDuration", duracao);
        if (calendar.view.type !== "timeGridDay") {
            calendar.changeView("timeGridDay");
        }
        document.body.classList.add("agenda-is-mobile");
    } else if (isAgendaTablet()) {
        calendar.setOption("headerToolbar", { left: "prev,next today", center: "title", right: "timeGridWeek,timeGridDay" });
        calendar.setOption("slotDuration", duracao);
        calendar.setOption("snapDuration", duracao);
        if (calendar.view.type !== "timeGridWeek" && calendar.view.type !== "timeGridDay") {
            calendar.changeView("timeGridWeek");
        }
        document.body.classList.remove("agenda-is-mobile");
    } else {
        calendar.setOption("headerToolbar", { left: "prev,next today", center: "title", right: "timeGridWeek,timeGridDay" });
        calendar.setOption("slotDuration", duracao);
        calendar.setOption("snapDuration", duracao);
        if (calendar.view.type !== "timeGridWeek" && calendar.view.type !== "timeGridDay") {
            calendar.changeView("timeGridWeek");
        }
        document.body.classList.remove("agenda-is-mobile");
    }

    aplicarJanelaHorariosAgenda();
    atualizarAgendaMobileLabel();
    atualizarBotoesModoAgenda();
}

function removerLinhaAgoraGlobalAgenda() {
    document.querySelectorAll(".fc-now-line-clone").forEach((el) => el.remove());
}

function atualizarLinhaAgoraGlobalAgenda() {
    if (!calendar) return;
    const calendarEl = document.getElementById("calendar");
    if (!calendarEl) return;

    const linhaNativa = calendarEl.querySelector(".fc-timegrid-now-indicator-line, .fc-now-indicator-line");
    if (!linhaNativa) {
        removerLinhaAgoraGlobalAgenda();
        return;
    }

    const frameHoje = linhaNativa.closest(".fc-timegrid-col-frame");
    const frames = Array.from(calendarEl.querySelectorAll(".fc-timegrid-col-frame"));
    if (!frameHoje || !frames.length) {
        removerLinhaAgoraGlobalAgenda();
        return;
    }

    const topo = linhaNativa.getBoundingClientRect().top - frameHoje.getBoundingClientRect().top;

    if (!Number.isFinite(topo)) {
        removerLinhaAgoraGlobalAgenda();
        return;
    }

    removerLinhaAgoraGlobalAgenda();
    frames.forEach((frame) => {
        if (!frame || frame.contains(linhaNativa)) return;
        frame.style.position = "relative";
        const clone = document.createElement("div");
        clone.className = "fc-now-line-clone";
        clone.style.top = `${Math.max(0, Math.round(topo))}px`;
        frame.appendChild(clone);
    });
}

function iniciarLinhaAgoraGlobalAgenda() {
    if (agendaLinhaAgoraTimer) clearInterval(agendaLinhaAgoraTimer);
    atualizarLinhaAgoraGlobalAgenda();
    agendaLinhaAgoraTimer = setInterval(() => {
        atualizarLinhaAgoraGlobalAgenda();
    }, 15000);
}

window.addEventListener("beforeunload", () => {
    if (agendaLinhaAgoraTimer) {
        clearInterval(agendaLinhaAgoraTimer);
        agendaLinhaAgoraTimer = null;
    }
    if (solicitacaoOnlineTimer) {
        clearInterval(solicitacaoOnlineTimer);
        solicitacaoOnlineTimer = null;
    }
});

function controlarSidebarAgenda(abrir) {
    const sidebar = document.getElementById("agendaSidebar");
    const backdrop = document.getElementById("agendaSidebarBackdrop");
    if (!sidebar || !backdrop) return;
    sidebar.classList.toggle("is-open", abrir);
    backdrop.classList.toggle("is-open", abrir);
    backdrop.setAttribute("aria-hidden", abrir ? "false" : "true");
}

function arredondarMeiaHora(data) {
    const d = new Date(data);
    d.setSeconds(0, 0);
    const total = d.getHours() * 60 + d.getMinutes();
    const arredondado = Math.ceil(total / intervaloAgendaMinutos) * intervaloAgendaMinutos;
    d.setHours(Math.floor(arredondado / 60), arredondado % 60, 0, 0);
    return d;
}

function deveAbrirNovoAgendamentoPorDuploClique(data, hora, jsEvent) {
    const detalheClique = Number(jsEvent?.detail || 0);
    const chave = `${data}|${hora}|${calendar?.view?.type || ""}|${profissionalSelecionado || "todos"}`;
    const agora = Date.now();
    const repetiuMesmoQuadrado = agendaUltimoCliqueCelula.key === chave
        && (agora - agendaUltimoCliqueCelula.ts) <= AGENDA_DUPLO_CLIQUE_MS;

    agendaUltimoCliqueCelula = { key: chave, ts: agora };

    if (detalheClique >= 2 || repetiuMesmoQuadrado) {
        agendaUltimoCliqueCelula = { key: null, ts: 0 };
        return true;
    }
    return false;
}

function prepararNovoAgendamentoRapido() {
    if (!calendar) return;
    const base = arredondarMeiaHora(new Date());
    const dataAtual = calendar.getDate();
    base.setFullYear(dataAtual.getFullYear(), dataAtual.getMonth(), dataAtual.getDate());

    diaSelecionado = formatarDataISO(base);
    horaSelecionada = formatarHora(base);
    agendamentoId = null;
    const btnExcluir = document.getElementById("btnExcluir");
    if (btnExcluir) btnExcluir.style.display = "none";
    abrirModalAgendamento();
}

function setupSeletorProfissionalTopGlobal() {
    if (document.body?.dataset.agendaProfTopGlobalBound === "1") return;

    const abrirSeletor = (event) => {
        const botao = event.target?.closest?.("#agendaProfissionalTopBtn");
        if (!botao) return;
        event.preventDefault();
        event.stopPropagation();
        controlarSidebarAgenda(true);
    };

    document.addEventListener("click", abrirSeletor, true);
    document.addEventListener("touchend", abrirSeletor, { passive: false, capture: true });
    document.body.dataset.agendaProfTopGlobalBound = "1";
}

function setupControlesResponsivosAgenda() {
    const btnPrev = document.getElementById("agendaPrevDay");
    const btnNext = document.getElementById("agendaNextDay");
    const btnDay = document.getElementById("agendaViewDay");
    const btnWeek = document.getElementById("agendaViewWeek");
    const profBtnTop = document.getElementById("agendaProfissionalTopBtn");
    const backdrop = document.getElementById("agendaSidebarBackdrop");
    const fab = document.getElementById("agendaFabNovo");
    const calendarContainer = document.getElementById("calendar");

    backdrop?.addEventListener("click", () => controlarSidebarAgenda(false));

    btnPrev?.addEventListener("click", () => {
        if (!calendar) return;
        calendar.prev();
        atualizarAgendaMobileLabel();
    });

    btnNext?.addEventListener("click", () => {
        if (!calendar) return;
        calendar.next();
        atualizarAgendaMobileLabel();
    });

    btnDay?.addEventListener("click", () => {
        if (!calendar) return;
        calendar.changeView("timeGridDay");
        atualizarBotoesModoAgenda();
        atualizarAgendaMobileLabel();
    });

    btnWeek?.addEventListener("click", () => {
        if (!calendar) return;
        calendar.changeView("timeGridWeek");
        atualizarBotoesModoAgenda();
        atualizarAgendaMobileLabel();
    });

    if (profBtnTop && profBtnTop.dataset.boundClick !== "1") {
        profBtnTop.addEventListener("click", () => controlarSidebarAgenda(true));
        profBtnTop.dataset.boundClick = "1";
    }

    fab?.addEventListener("click", prepararNovoAgendamentoRapido);

    calendarContainer?.addEventListener("touchstart", (e) => {
        if (!isAgendaMobile()) return;
        const t = e.changedTouches?.[0];
        if (!t) return;
        agendaTouchStartX = t.clientX;
        agendaTouchStartY = t.clientY;
    }, { passive: true });

    calendarContainer?.addEventListener("touchend", (e) => {
        if (!isAgendaMobile() || !calendar) return;
        const t = e.changedTouches?.[0];
        if (!t) return;
        const dx = t.clientX - agendaTouchStartX;
        const dy = t.clientY - agendaTouchStartY;
        if (Math.abs(dx) < 50 || Math.abs(dx) < Math.abs(dy)) return;
        if (dx < 0) {
            calendar.next();
        } else {
            calendar.prev();
        }
        atualizarAgendaMobileLabel();
    }, { passive: true });

    window.addEventListener("resize", () => {
        if (agendaResponsiveResizeTimer) clearTimeout(agendaResponsiveResizeTimer);
        agendaResponsiveResizeTimer = setTimeout(() => {
            aplicarLayoutResponsivoAgenda();
            if (!isAgendaMobile()) controlarSidebarAgenda(false);
            atualizarLinhaAgoraGlobalAgenda();
        }, 160);
    });
}

async function carregarHorariosCache() {
    try {
        const res = await fetch("/api/horarios");
        const data = await res.json();
        horariosCache = data.horarios || [];
        intervalosCache = data.intervalos || [];
        intervaloAgendaMinutos = normalizarIntervaloAgenda(data.intervalo_agenda);
    } catch (err) {
        console.error("Erro ao carregar horários:", err);
    }
}

function obterHorarioCachePorDia(diaSemana) {
    return horariosCache.find(h => h.dia_semana === diaSemana);
}

function obterIntervalosCachePorDia(diaSemana) {
    return intervalosCache.filter(i => i.dia_semana === diaSemana);
}

function estaDentroIntervalo(horaInicio, horaFim, intervaloInicio, intervaloFim) {
    return intervaloInicio < horaFim && horaInicio < intervaloFim;
}

document.addEventListener("DOMContentLoaded", async function () {
    setupSeletorProfissionalTopGlobal();
    setupKpiPreviewDelegacaoGlobal();

    const modalSucesso = document.getElementById("modalAgendamentoSucesso");
    if (modalSucesso) {
        modalSucesso.addEventListener("click", () => fecharModalSucessoAgendamento());
    }

    // 1. Carrega Status e Profissionais
    await carregarStatusAgenda();
    await carregarHorariosCache();

    // 2. Configura o Preview de Hor?rio no Modal de Cadastro
    const servicoSelectEl = document.getElementById("servicoSelect");
    const btnAddServico = document.getElementById("btnAddServico");
    if (btnAddServico && servicoSelectEl) {
        btnAddServico.addEventListener("click", () => {
            const opt = servicoSelectEl.selectedOptions[0];
            if (!opt || !opt.value) return;
            if (servicosSelecionados.some(s => String(s.id) === String(opt.value))) return;
            servicosSelecionados.push({
                id: opt.value,
                nome: opt.textContent,
                valor: opt.dataset.valor,
                duracao: opt.dataset.duracao
            });
            renderServicosSelecionados();
            atualizarResumoServicos();
            atualizarBotaoAddServico();
        });
        servicoSelectEl.addEventListener("change", atualizarBotaoAddServico);
        atualizarBotaoAddServico();
    }

    const detalheServicoSelect = document.getElementById("detalheServicoSelect");
    const detalheBtnAddServico = document.getElementById("detalheBtnAddServico");
    if (detalheBtnAddServico && detalheServicoSelect) {
        detalheBtnAddServico.addEventListener("click", () => {
            const opt = detalheServicoSelect.selectedOptions[0];
            if (!opt || !opt.value) return;
            if (servicosSelecionadosDetalhe.some(s => String(s.id) === String(opt.value))) return;
            servicosSelecionadosDetalhe.push({
                id: opt.value,
                nome: opt.textContent,
                valor: opt.dataset.valor,
                duracao: opt.dataset.duracao
            });
            renderServicosSelecionadosDetalhe();
            atualizarResumoServicosDetalhe();
            atualizarBotaoAddServicoDetalhe();
            agendarValidacaoDetalhe();
        });
        detalheServicoSelect.addEventListener("change", atualizarBotaoAddServicoDetalhe);
        atualizarBotaoAddServicoDetalhe();
    }

    const detalheData = document.getElementById("detalheData");
    const detalheHora = document.getElementById("detalheHora");
    const detalheProfissional = document.getElementById("detalheProfissionalSelect");
    detalheData?.addEventListener("change", () => {
        atualizarResumoServicosDetalhe();
        agendarValidacaoDetalhe();
    });
    detalheHora?.addEventListener("change", () => {
        atualizarResumoServicosDetalhe();
        agendarValidacaoDetalhe();
    });
    detalheProfissional?.addEventListener("change", () => {
        agendarValidacaoDetalhe();
    });
    configurarBuscaClientesDetalhe();

// 3. Inicializa o FullCalendar
    const calendarEl = document.getElementById("calendar");
    if (!calendarEl) {
        return;
    }
    try {
        const ok = await garantirFullCalendar();
        if (!ok) {
            exibirErroAgenda("FullCalendar nao foi carregado.");
            return;
        }
    } catch (err) {
        exibirErroAgenda("FullCalendar nao foi carregado.", err?.message || String(err));
        return;
    }

    try {
        calendar = new FullCalendar.Calendar(calendarEl, {
        initialView: "timeGridWeek",
        locale: "pt-br",
        buttonText: { today: "Hoje", week: "Semana", day: "Dia", month: "Mês" },
        headerToolbar: { left: "prev,next today", center: "title", right: "timeGridWeek,timeGridDay" },
        height: "auto",
        contentHeight: "auto",
        expandRows: false,
        slotMinTime: "07:00:00",
        slotMaxTime: "23:00:00",
        slotDuration: obterDuracaoIntervaloAgenda(),
        snapDuration: obterDuracaoIntervaloAgenda(),
        slotLabelFormat: { hour: "2-digit", minute: "2-digit", hour12: false },
        allDaySlot: false,
        nowIndicator: true,
        eventMinHeight: 24,
        selectable: true,
        editable: true,
        eventDurationEditable: true,
        eventResizableFromStart: true,
        eventDragMinDistance: 10,
        dragScroll: true,
        dragRevertDuration: 150,
        eventLongPressDelay: 250,

        events: function (info, successCallback) {
            let url = "/eventos";
            if (profissionalSelecionado) url += `?profissional_id=${profissionalSelecionado}`;
            fetch(url)
                .then(res => {
                    if (!res.ok) throw new Error(`HTTP ${res.status}`);
                    return res.json();
                })
                .then(events => {
                    const lista = Array.isArray(events) ? events : [];
                    agendaEventosCache = lista;
                    atualizarMiniDashboardAgenda(lista, info.start, info.end);
                    successCallback(lista);
                    setTimeout(atualizarCountdownsCheckinAgenda, 0);
                })
                .catch(err => {
                    console.error("Erro ao carregar eventos da agenda:", err);
                    agendaEventosCache = [];
                    atualizarMiniDashboardAgenda([], info.start, info.end);
                    successCallback([]);
                });
        },

        eventDrop: async function (info) {
            const data = info.event.startStr.split("T")[0];
            const hora = ajustarHoraAoIntervaloAgenda(info.event.startStr.split("T")[1].substring(0, 5));
            const horario = await obterHorarioDia(data);
            if (horario.fechado || hora < horario.inicio || hora >= horario.fim) {
                alert("Horário inválido para este dia.");
                info.revert();
                return;
            }
            const fim = info.event.endStr ? info.event.endStr.split("T")[1].substring(0, 5) : "";
            if (fim && horario.intervalos) {
                for (const i of horario.intervalos) {
                    if (estaDentroIntervalo(hora, fim, i.inicio, i.fim)) {
                        alert("Hor\u00e1rio em intervalo.");
                        info.revert();
                        return;
                    }
                }
            }
            try {
                await atualizarAgendamento(info);
                const modalDetalhes = document.getElementById("modalDetalhes");
                if (modalDetalhes && modalDetalhes.style.display === "flex") {
                    agendamentoId = info.event.id;
                }
                sincronizarAgendamentoLocal(info.event);
            } catch (_) {
                info.revert();
                alert("Nao foi possivel atualizar o agendamento.");
            }
        },

        eventResize: async function (info) {
            const data = info.event.startStr.split("T")[0];
            const hora = ajustarHoraAoIntervaloAgenda(info.event.startStr.split("T")[1].substring(0, 5));
            const horario = await obterHorarioDia(data);
            if (horario.fechado || hora < horario.inicio || hora >= horario.fim) {
                alert("Horário inválido para este dia.");
                info.revert();
                return;
            }

            const fim = info.event.endStr ? info.event.endStr.split("T")[1].substring(0, 5) : "";
            if (!fim) {
                info.revert();
                return;
            }

            if (fim > horario.fim) {
                alert("Horário final fora do funcionamento.");
                info.revert();
                return;
            }

            if (horario.intervalos) {
                for (const i of horario.intervalos) {
                    if (estaDentroIntervalo(hora, fim, i.inicio, i.fim)) {
                        alert("Horário em intervalo.");
                        info.revert();
                        return;
                    }
                }
            }

            try {
                await atualizarAgendamento(info);
                const modalDetalhes = document.getElementById("modalDetalhes");
                if (modalDetalhes && modalDetalhes.style.display === "flex") {
                    agendamentoId = info.event.id;
                }
                sincronizarAgendamentoLocal(info.event);
            } catch (_) {
                info.revert();
                alert("Nao foi possivel atualizar o agendamento.");
            }
        },

        selectAllow: function (selectInfo) {
            const diaSemana = selectInfo.start.getDay();
            const horario = obterHorarioCachePorDia(diaSemana);
            if (!horario || horario.fechado) return false;

            const inicio = formatarHora(selectInfo.start);
            const fim = formatarHora(selectInfo.end);

            if (inicio < horario.hora_inicio || fim > horario.hora_fim) return false;

            const intervalos = obterIntervalosCachePorDia(diaSemana);
            for (const i of intervalos) {
                if (estaDentroIntervalo(inicio, fim, i.inicio, i.fim)) {
                    return false;
                }
            }
            return true;
        },

        dateClick: async function (info) {

            const data = info.dateStr.split("T")[0];
            const hora = ajustarHoraAoIntervaloAgenda(formatarHora(info.date));
            if (!deveAbrirNovoAgendamentoPorDuploClique(data, hora, info.jsEvent)) return;
            const horario = await obterHorarioDia(data);
            if (horario.fechado) { alert("Este dia está fechado"); return; }
            if (hora < horario.inicio || hora >= horario.fim) { alert("Horário indisponível"); return; }

            const fimClique = calcularHoraFim(hora, intervaloAgendaMinutos);
            if (horario.intervalos) {
                for (const i of horario.intervalos) {
                    if (estaDentroIntervalo(hora, fimClique, i.inicio, i.fim)) {
                        alert("Horário em intervalo");
                        return;
                    }
                }
            }

            agendamentoId = null;
            diaSelecionado = data;
            horaSelecionada = hora;
            document.getElementById("btnExcluir").style.display = "none";
            abrirModalAgendamento();
        },

        select: async function (info) {
            calendar.unselect();
            return;
            const data = info.startStr.split("T")[0];
            const hora = ajustarHoraAoIntervaloAgenda(info.startStr.split("T")[1].substring(0, 5));
            const horario = await obterHorarioDia(data);
            if (horario.fechado) { alert("Este dia está fechado"); calendar.unselect(); return; }
            if (hora < horario.inicio || hora >= horario.fim) { alert("Horário indisponível"); calendar.unselect(); return; }
            const fim = info.endStr ? info.endStr.split("T")[1].substring(0, 5) : "";
            if (fim && horario.intervalos) {
                for (const i of horario.intervalos) {
                    if (estaDentroIntervalo(hora, fim, i.inicio, i.fim)) {
                        alert("Horário em intervalo");
                        calendar.unselect();
                        return;
                    }
                }
            }

            agendamentoId = null;
            diaSelecionado = data;
            horaSelecionada = hora;
            document.getElementById("btnExcluir").style.display = "none";
            abrirModalAgendamento();
        },

        eventClick(info) {
            info.jsEvent.preventDefault();
            calendar.unselect();

            agendamentoId = info.event.id;
            abrirModalDetalhes();
        },


        eventContent(arg) {
            if (arg.event.display === "background") {
                return { html: "" };
            }
            const horario = obterHorarioTooltip(arg.event) || "--:--";
            const servico = arg.event.extendedProps.servico || "Serviço não informado";
            const statusRaw = arg.event.extendedProps.status || "";
            const status = mapearStatusVisualAgenda(statusRaw);
            const statusRotulo = obterRotuloStatusAgenda(statusRaw);
            const checkinStatusRaw = arg.event.extendedProps.checkin_status || "";
            const checkinExpiraEm = arg.event.extendedProps.checkin_expira_em || "";
            const checkinExpirado = normalizarStatusAgenda(checkinStatusRaw).includes("EXPIR");
            const mostrarCheckin = Boolean(checkinStatusRaw);
            let checkinHtml = "";
            const start = converterParaDataHora(arg.event.start);
            const end = converterParaDataHora(arg.event.end);
            const statusNorm = normalizarStatusAgenda(statusRaw);
            if (statusNorm.includes("ATEND") || statusNorm.includes("CONCL") || statusNorm.includes("FINALIZ")) {
                checkinHtml = "";
            } else if (mostrarCheckin) {
                const label = checkinExpirado ? "CHECK-IN EXPIRADO" : "CHECK-IN FEITO";
                const agendaRef = start ? `${formatarDataISO(start)} ${formatarHora(start)}:00` : "";
                const countdown = (!checkinExpirado && agendaRef)
                    ? `<span class="checkin-countdown" data-agenda="${agendaRef}"></span>`
                    : "";
                checkinHtml = `
                    <span class="evento-checkin-badge ${checkinExpirado ? "is-expired" : ""}">
                        ${label} ${countdown}
                    </span>
                `;
            }
            const duracaoMin = (start && end) ? Math.max(0, Math.round((end - start) / 60000)) : 0;
            const eventoMicro = duracaoMin > 0 && duracaoMin <= 20;
            const eventoUltraCompacto = !eventoMicro && duracaoMin > 0 && duracaoMin <= 30;
            const eventoCompacto = !eventoUltraCompacto && duracaoMin > 0 && duracaoMin <= 45;
            const cliente = escaparHtmlAgenda(arg.event.extendedProps.cliente || "Cliente");
            const classesEvento = [
                "evento-custom",
                `evento-status-${status.key}`,
                eventoMicro ? "evento-micro" : "",
                eventoUltraCompacto ? "evento-ultra" : "",
                eventoCompacto ? "evento-compacto" : ""
            ].filter(Boolean).join(" ");
            return {
                html: `<div class="${classesEvento}">
                    <div class="evento-hora">${horario}</div>
                    <div class="evento-main-content">
                        <span class="evento-cliente agenda-cliente-link" data-cliente-id="${arg.event.extendedProps.cliente_id || ""}">
                            ${cliente}
                        </span>
                        <div class="evento-servico">${escaparHtmlAgenda(servico)}</div>
                    </div>
                    ${checkinHtml}
                    <span class="evento-status-badge evento-status-${status.key}">${escaparHtmlAgenda(statusRotulo)}</span>
                </div>`
            };
        },

        eventDidMount: function (info) {
            info.el.classList.add("agenda-event-resizable");
            const clienteBtn = info.el.querySelector(".evento-cliente");
            if (clienteBtn) {
                info.el.__hoverCliente = false;
                clienteBtn.addEventListener("mouseenter", () => {
                    info.el.__hoverCliente = true;
                    fecharTooltipEventoAgenda();
                });
                clienteBtn.addEventListener("mouseleave", () => {
                    info.el.__hoverCliente = false;
                });
            }
            const status = info.event.extendedProps.status;
            const statusKey = mapearStatusVisualAgenda(status).key;
            info.el.classList.add(`evento-status-${statusKey}`);
            const corStatus = obterCorStatusAgenda(status);
            if (corStatus) {
                const fatorBranco = 0.62;
                const bgSuaveOpaco = suavizarCorHex(corStatus, fatorBranco);
                const bordaSuave = corHexParaRgba(corStatus, 0.45);
                if (bgSuaveOpaco) {
                    info.el.style.backgroundImage = "none";
                    info.el.style.backgroundColor = bgSuaveOpaco;
                    info.el.style.backgroundBlendMode = "normal";
                }
                if (bordaSuave) {
                    info.el.style.borderColor = bordaSuave;
                }
                info.el.style.borderLeftWidth = "4px";
                info.el.style.borderLeftStyle = "solid";
                info.el.style.borderLeftColor = corStatus;
                const badgeEl = info.el.querySelector(".evento-status-badge");
                if (badgeEl) {
                    badgeEl.style.background = corStatus;
                    badgeEl.style.borderColor = corStatus;
                    badgeEl.style.color = escolherCorTexto(corStatus);
                }
            }
            info.el.removeAttribute("title");
            const onEnter = (ev) => {
                if (info.el.__hoverCliente) return;
                const eventoAtual = calendar?.getEventById?.(info.event.id) || info.event;
                agendaTooltipEventId = eventoAtual?.id || info.event.id;
                const tooltipAtual = montarTooltipEventoAgenda(eventoAtual);
                abrirTooltipEventoAgenda(tooltipAtual, ev.clientX, ev.clientY);
            };
            const onMove = (ev) => {
                if (info.el.__hoverCliente) {
                    fecharTooltipEventoAgenda();
                    return;
                }
                posicionarTooltipEventoAgenda(ev.clientX, ev.clientY);
            };
            const onLeave = () => fecharTooltipEventoAgenda();
            info.el.addEventListener("mouseenter", onEnter);
            info.el.addEventListener("mousemove", onMove);
            info.el.addEventListener("mouseleave", onLeave);
            info.el.__agendaTooltipHandlers = { onEnter, onMove, onLeave };
        },

        eventWillUnmount: function (info) {
            const h = info.el.__agendaTooltipHandlers;
            if (!h) return;
            info.el.removeEventListener("mouseenter", h.onEnter);
            info.el.removeEventListener("mousemove", h.onMove);
            info.el.removeEventListener("mouseleave", h.onLeave);
            delete info.el.__agendaTooltipHandlers;
        }
    });


    // 3b. Mini calendario mensal
    const miniEl = document.getElementById("miniCalendar");
    if (miniEl) {
        miniCalendar = new FullCalendar.Calendar(miniEl, {
            initialView: "dayGridMonth",
            locale: "pt-br",
            headerToolbar: { left: "prev", center: "title", right: "next" },
            titleFormat: { month: "long" },
            dayHeaderFormat: { weekday: "narrow" },
            fixedWeekCount: false,
            height: "auto",
            selectable: true,
            dateClick: function (info) {
                if (calendar) {
                    calendar.gotoDate(info.dateStr);
                    calendar.changeView("timeGridWeek");
                    marcarMiniDataSelecionada(info.dateStr);
                }
            }
        });
        miniCalendar.render();
    }

    calendar.addEventSource({
        events: async function (info, successCallback, failureCallback) {
            try {
                const horariosPorDia = {};
                horariosCache.forEach(h => { horariosPorDia[h.dia_semana] = h; });

                const intervalosPorDia = {};
                intervalosCache.forEach(i => {
                    if (!intervalosPorDia[i.dia_semana]) intervalosPorDia[i.dia_semana] = [];
                    intervalosPorDia[i.dia_semana].push(i);
                });

                const eventos = [];
                const inicio = new Date(info.start);
                const fim = new Date(info.end);

                for (let d = new Date(inicio); d < fim; d.setDate(d.getDate() + 1)) {
                    const diaSemana = d.getDay();
                    const diaStr = formatarDataISO(d);
                    const horario = horariosPorDia[diaSemana];

                    if (!horario) continue;
                    if (horario.fechado) continue;

                    const intervalos = intervalosPorDia[diaSemana] || [];
                    intervalos.forEach(i => {
                        if (!i.inicio || !i.fim) return;
                        eventos.push({
                            start: `${diaStr}T${i.inicio}`,
                            end: `${diaStr}T${i.fim}`,
                            display: "background",
                            title: "",
                            className: "bloqueado"
                        });
                    });
                }

                successCallback(eventos);
            } catch (err) {
                console.error("Erro ao carregar bloqueios:", err);
                if (failureCallback) failureCallback(err);
            }
        }
    });

    calendar.on("datesSet", function (info) {
        if (miniCalendar) {
            miniCalendar.gotoDate(info.start);
            marcarMiniDataSelecionada(info.startStr);
        }
        atualizarAgendaMobileLabel();
        atualizarBotoesModoAgenda();
        atualizarMiniDashboardAgenda(agendaEventosCache, info.start, info.end);
        setTimeout(() => atualizarLinhaAgoraGlobalAgenda(), 0);
    });

        calendar.render();
        setupControlesResponsivosAgenda();
        configurarMiniStatsModal();
        configurarKpiPreviewModal();
        aplicarLayoutResponsivoAgenda();
        aplicarJanelaHorariosAgenda();
        iniciarLinhaAgoraGlobalAgenda();
        aplicarAberturaInicialAgenda();
        if (!window.__checkinAgendaTimer) {
            window.__checkinAgendaTimer = setInterval(atualizarCountdownsCheckinAgenda, 1000);
        }
        if (!window.__agendaRefetchTimer) {
            window.__agendaRefetchTimer = setInterval(() => {
                if (calendar) calendar.refetchEvents();
            }, 60000);
        }
    } catch (err) {
        console.error("Falha ao inicializar FullCalendar:", err);
        exibirErroAgenda("Falha ao inicializar calendario.", err?.message || String(err));
        return;
    }
    await carregarProfissionais();

    const telefoneNovoCliente = document.getElementById("clienteNovoTelefone");
    aplicarMascaraTelefone(telefoneNovoCliente);

    const detalheClienteBtn = document.getElementById("detalheClienteBtn");
    if (detalheClienteBtn) {
        const abrirPerfilCliente = () => {
            const id = detalheClienteBtn.dataset.clienteId;
            if (!id) return;
            window.location.href = `/clientes/${id}`;
        };
        detalheClienteBtn.setAttribute("role", "button");
        detalheClienteBtn.setAttribute("tabindex", "0");
        detalheClienteBtn.addEventListener("click", (ev) => {
            ev.preventDefault();
            abrirPerfilCliente();
        });
        detalheClienteBtn.addEventListener("keydown", (ev) => {
            if (ev.key !== "Enter" && ev.key !== " ") return;
            ev.preventDefault();
            abrirPerfilCliente();
        });
    }

    document.getElementById("fecharModalClienteAgenda")?.addEventListener("click", fecharModalClienteAgenda);
    document.getElementById("modalClienteAgenda")?.addEventListener("click", (e) => {
        if (e.target && e.target.id === "modalClienteAgenda") fecharModalClienteAgenda();
    });
    document.getElementById("modalSolicitacaoOnline")?.addEventListener("click", (e) => {
        if (e.target && e.target.id === "modalSolicitacaoOnline") fecharModalSolicitacaoOnline();
    });
    document.getElementById("modalSolicitacaoOnlineWhatsapp")?.addEventListener("click", (e) => {
        if (e.target && e.target.id === "modalSolicitacaoOnlineWhatsapp") fecharModalSolicitacaoOnlineWhatsapp();
    });

    document.getElementById("agendaAddProfissionalBtn")?.addEventListener("click", abrirModalAdicionarProfissional);
    document.getElementById("fecharModalProfissional")?.addEventListener("click", fecharModalAdicionarProfissional);
    document.getElementById("cancelarProfissionalAgenda")?.addEventListener("click", fecharModalAdicionarProfissional);
    document.getElementById("salvarProfissionalAgenda")?.addEventListener("click", salvarProfissionalAgenda);
    document.getElementById("novoProfissionalFoto")?.addEventListener("change", atualizarPreviewFotoProfissional);
    document.getElementById("modalAdicionarProfissional")?.addEventListener("click", (e) => {
        if (e.target && e.target.id === "modalAdicionarProfissional") fecharModalAdicionarProfissional();
    });

    const modalClienteAgenda = document.getElementById("modalClienteAgenda");
    const modalClienteContent = modalClienteAgenda?.querySelector(".agenda-modal__content");
    if (modalClienteContent) {
        modalClienteContent.addEventListener("mouseenter", () => {
            clientePopoverPinned = true;
            if (clienteHoverTimer) clearTimeout(clienteHoverTimer);
        });
        modalClienteContent.addEventListener("mouseleave", () => {
            clientePopoverPinned = false;
            agendarFechamentoPopover();
        });
    }

    await verificarSolicitacoesOnlinePendentes();
    if (solicitacaoOnlineTimer) clearInterval(solicitacaoOnlineTimer);
    solicitacaoOnlineTimer = setInterval(verificarSolicitacoesOnlinePendentes, 15000);
});

function agendarFechamentoPopover() {
    if (clienteHoverTimer) clearTimeout(clienteHoverTimer);
    clienteHoverTimer = setTimeout(() => {
        if (!clientePopoverPinned) fecharModalClienteAgenda();
    }, 80);
}

// ================= WHATSAPP (Abertura Direta) =================
window.enviarWhatsApp = async function (tipo) {
    if (!agendamentoId || !agendamentoAtual) {
        alert("Selecione um agendamento primeiro.");
        return;
    }

    try {
        const res = await fetch(`/api/notificacoes/${tipo}`);
        if (!res.ok) {
            alert("Configure a mensagem na página de Notificações primeiro.");
            return;
        }

        const config = await res.json();

        if (!config || config.ativa == 0) {
            alert("Este tipo de notificação está desativado.");
            return;
        }

        // 1. Pegamos a mensagem bruta
        let msg = config.mensagem;

        // 2. Substituímos as variáveis
        const servicoTexto = agendamentoAtual.servicos_nomes || agendamentoAtual.servico_nome || "";
        const profissionalTexto = agendamentoAtual.profissional_nome || "";
        msg = msg
            .replaceAll("{cliente}", agendamentoAtual.cliente_nome || "")
            .replaceAll("{servico}", servicoTexto)
            .replaceAll("{profissional}", profissionalTexto)
            .replaceAll("{data}", formatarData(agendamentoAtual.data))
            .replaceAll("{hora}", agendamentoAtual.hora_inicio || "");

        // 3. Limpeza de Telefone: Remove tudo que não é número
        let telefone = agendamentoAtual.telefone.replace(/\D/g, "");
        
        // Garante que tenha o DDI 55 (Brasil) se o usuário não digitou
        if (telefone.length <= 11) {
            telefone = "55" + telefone;
        }

        // 4. ðŸ”¥ AJUSTE DE ENCODING:
        // O uso do encodeURIComponent é essencial, mas garantimos que a string 
        // seja tratada como texto puro antes de codificar para a URL.
        const textoFinal = encodeURIComponent(msg);

        // 5. Monta a URL (usando api.whatsapp.com que é mais estável para desktop/mobile)
        const url = `https://api.whatsapp.com/send?phone=${telefone}&text=${textoFinal}`;
        
        window.open(url, "_blank");

    } catch (err) {
        console.error("Erro ao enviar WhatsApp:", err);
        alert("Erro ao processar envio do WhatsApp.");
    }
};

// ================= MODAL DETALHES =================
async function abrirModalDetalhes() {
    const res = await fetch(`/api/agendamento/${agendamentoId}`);
    const a = await res.json();
    agendamentoAtual = a;

    await Promise.all([
        carregarServicosDetalhe(),
        carregarProfissionaisDetalhe()
    ]);

    configurarBuscaClientesDetalhe();
    definirClienteSelecionadoDetalhe({
        id: a.cliente_id,
        nome: a.cliente_nome,
        telefone: a.telefone
    });

    const detalheClienteBtn = document.getElementById("detalheClienteBtn");
    if (detalheClienteBtn) {
        const nomeEl = document.getElementById("detalheClienteNome");
        if (nomeEl) {
            nomeEl.textContent = a.cliente_nome;
        } else {
            detalheClienteBtn.textContent = a.cliente_nome;
        }
        detalheClienteBtn.dataset.clienteId = a.cliente_id || "";
    }

    const telInput = document.getElementById("detalheTelefoneInput");
    if (telInput) telInput.value = a.telefone || "-";

    const profSelect = document.getElementById("detalheProfissionalSelect");
    if (profSelect) {
        profSelect.value = a.profissional_id || "";
    }

    servicosSelecionadosDetalhe = [];
    const ids = Array.isArray(a.servicos_ids) ? a.servicos_ids : [];
    ids.forEach((id) => {
        const item = servicosDisponiveisDetalhe.find(s => String(s.id) === String(id));
        servicosSelecionadosDetalhe.push({
            id,
            nome: item?.nome || `Serviço ${id}`,
            valor: item?.valor || 0,
            duracao: item?.duracao || 0
        });
    });
    renderServicosSelecionadosDetalhe();
    atualizarResumoServicosDetalhe();
    atualizarBotaoAddServicoDetalhe();

    const dataEl = document.getElementById("detalheData");
    if (dataEl) dataEl.value = a.data || "";
    const horaEl = document.getElementById("detalheHora");
    if (horaEl) horaEl.value = (a.hora_inicio || "").substring(0, 5);

    const selectStatus = document.getElementById("detalheStatus");
    if (selectStatus) {
        selectStatus.value = a.status;
        aplicarCorStatusSelect(selectStatus, a.status);
        atualizarCustomSelectVisual("detalheStatus", a.status);
    }
    atualizarBadgeStatus(a.status);
    atualizarMensagemDisponibilidade("", "");

    document.getElementById("modalDetalhes").style.display = "flex";
    validarDisponibilidadeDetalhe();
}

function limparTelefone(telefone) {
    return (telefone || "").replace(/\D/g, "");
}

async function carregarClienteAgenda(clienteId) {
    const modal = document.getElementById("modalClienteAgenda");
    const nomeEl = document.getElementById("agendaClienteNome");
    const telEl = document.getElementById("agendaClienteTelefone");
    const whatsEl = document.getElementById("agendaClienteWhatsapp");

    if (!modal) return;
    if (nomeEl) nomeEl.textContent = "Carregando...";
    if (telEl) telEl.textContent = "-";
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
        if (nomeEl) nomeEl.textContent = nome;
        if (telEl) telEl.textContent = telefone || "-";

        const telLimpo = limparTelefone(telefone);
        if (whatsEl) {
            if (telLimpo) {
                const telComDdi = telLimpo.length <= 11 ? `55${telLimpo}` : telLimpo;
                whatsEl.href = `https://api.whatsapp.com/send?phone=${telComDdi}`;
                whatsEl.classList.remove("is-disabled");
            } else {
                whatsEl.classList.add("is-disabled");
                whatsEl.href = "#";
            }
        }
    } catch (err) {
        if (nomeEl) nomeEl.textContent = "Erro ao carregar";
        if (telEl) telEl.textContent = "-";
    }
}

async function abrirModalClienteAgenda(clienteId) {
    const modal = document.getElementById("modalClienteAgenda");
    if (!modal) return;
    modal.classList.add("is-open");
    modal.classList.remove("is-popover");
    modal.setAttribute("aria-hidden", "false");
    await carregarClienteAgenda(clienteId);
}

async function abrirPopoverClienteAgenda(clienteId, anchorRect) {
    const modal = document.getElementById("modalClienteAgenda");
    const content = modal?.querySelector(".agenda-modal__content");
    if (!modal || !content) return;
    if (!anchorRect) return abrirModalClienteAgenda(clienteId);

    clientePopoverPinned = false;
    modal.classList.add("is-open", "is-popover");
    modal.setAttribute("aria-hidden", "false");

    const top = Math.min(anchorRect.bottom + 8, window.innerHeight - 20);
    const left = Math.min(anchorRect.left, window.innerWidth - 360);
    content.style.top = `${top}px`;
    content.style.left = `${left}px`;

    await carregarClienteAgenda(clienteId);
}

function fecharModalClienteAgenda() {
    const modal = document.getElementById("modalClienteAgenda");
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.classList.remove("is-popover");
    modal.setAttribute("aria-hidden", "true");
}

// ================= AUXILIARES / API =================
function formatarData(data) {
    if (!data) return "";
    const [y, m, d] = data.split("-");
    return `${d}/${m}/${y}`;
}

function formatarHora(dataHora) {
    if (!dataHora) return "";
    const h = String(dataHora.getHours()).padStart(2, "0");
    const m = String(dataHora.getMinutes()).padStart(2, "0");
    return `${h}:${m}`;
}

function obterHorarioTooltip(evento) {
    const inicio = formatarHora(evento.start);
    const fim = formatarHora(evento.end);
    if (!inicio && !fim) return "";
    if (inicio && fim) return `${inicio} - ${fim}`;
    return inicio || fim;
}

function montarTooltipEventoAgenda(evento) {
    if (!evento) return "";
    const servico = evento.extendedProps?.servico || "";
    const horario = obterHorarioTooltip(evento);
    const cliente = evento.extendedProps?.cliente || "";
    const status = evento.extendedProps?.status;
    const statusVisual = obterRotuloStatusAgenda(status);
    return [
        `Cliente: ${cliente || "-"}`,
        `Serviço: ${servico || "-"}`,
        `Horário: ${horario || "-"}`,
        `Status: ${statusVisual || "-"}`
    ].join("\n");
}

function escaparHtmlAgenda(valor) {
    return String(valor ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function normalizarStatusAgenda(status) {
    return String(status || "").trim().toUpperCase();
}

function mapearStatusVisualAgenda(status) {
    const raw = String(status || "").trim();
    const s = normalizarStatusAgenda(raw);
    if (s.includes("CANCEL")) return { key: "cancelado", rotulo: raw || "Cancelado" };
    if (s.includes("FALT")) return { key: "faltou", rotulo: raw || "Faltou" };
    if (s.includes("ATEND") || s.includes("CONCL")) return { key: "concluido", rotulo: raw || "Atendido" };
    if (s.includes("CONFIRM")) return { key: "confirmado", rotulo: raw || "Confirmado" };
    if (s.includes("CHECKIN")) return { key: "checkin", rotulo: raw || "Check-in" };
    if (s.includes("PEND")) return { key: "pendente", rotulo: "Agendado" };
    if (s.includes("AGEND") || s.includes("ESPERA")) return { key: "pendente", rotulo: raw || "Agendado" };
    return { key: "pendente", rotulo: raw || "Sem status" };
}

function encontrarNomeStatusConfiguradoPorKey(key) {
    const mapa = {
        confirmado: ["CONFIRM"],
        pendente: ["AGEND", "ESPERA", "PEND"],
        checkin: ["CHECKIN"],
        concluido: ["ATEND", "CONCL"],
        faltou: ["FALT"],
        cancelado: ["CANCEL"]
    };
    const termos = mapa[key] || [];
    if (!termos.length || !Array.isArray(statusDisponiveis)) return "";
    const encontrado = statusDisponiveis.find((s) => {
        const nome = normalizarStatusAgenda(s?.nome);
        return termos.some((t) => nome.includes(t));
    });
    return encontrado?.nome || "";
}

function obterRotuloStatusAgenda(status) {
    const raw = String(status || "").trim();
    if (raw && coresPorStatus[raw]) return raw;
    const key = mapearStatusVisualAgenda(raw).key;
    const nomeConfigurado = encontrarNomeStatusConfiguradoPorKey(key);
    if (nomeConfigurado) return nomeConfigurado;
    return mapearStatusVisualAgenda(raw).rotulo;
}

function obterCorStatusAgenda(status) {
    const raw = String(status || "").trim();
    if (!raw) return "";
    if (coresPorStatus[raw]) return coresPorStatus[raw];
    const normalizado = normalizarStatusAgenda(raw);
    const encontrado = Object.entries(coresPorStatus).find(([nome]) => normalizarStatusAgenda(nome) === normalizado);
    if (encontrado) return encontrado[1];
    const key = mapearStatusVisualAgenda(raw).key;
    const nomeConfigurado = encontrarNomeStatusConfiguradoPorKey(key);
    if (nomeConfigurado && coresPorStatus[nomeConfigurado]) return coresPorStatus[nomeConfigurado];
    return "";
}

function converterParaDataHora(valor) {
    if (!valor) return null;
    if (valor instanceof Date) return valor;
    const d = new Date(valor);
    return Number.isNaN(d.getTime()) ? null : d;
}

function atualizarCountdownsCheckinAgenda() {
    const itens = document.querySelectorAll(".evento-checkin-badge .checkin-countdown");
    if (!itens.length) return;
    const agora = new Date();
    itens.forEach((el) => {
        const agenda = el.dataset.agenda;
        if (!agenda) {
            el.textContent = "";
            return;
        }
        const dt = new Date(agenda.replace(" ", "T"));
        if (Number.isNaN(dt.getTime())) {
            el.textContent = "";
            return;
        }
        const diff = dt.getTime() - agora.getTime();
        if (diff <= 0) {
            el.textContent = "Horário iniciado";
            return;
        }
        const totalSegundos = Math.floor(diff / 1000);
        const horas = Math.floor(totalSegundos / 3600);
        const mins = Math.floor((totalSegundos % 3600) / 60);
        if (horas > 0) {
            el.textContent = `Faltam ${horas}h ${String(mins).padStart(2, "0")}m`;
        } else {
            const sec = totalSegundos % 60;
            el.textContent = `Faltam ${String(mins).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
        }
    });
}

function valorPrevistoEvento(evento) {
    const p = evento?.extendedProps || {};
    const candidatos = [p.valor, p.valor_total, p.total, p.preco];
    for (const valor of candidatos) {
        if (valor === null || valor === undefined || valor === "") continue;
        const num = Number(String(valor).replace(",", "."));
        if (Number.isFinite(num)) return num;
    }
    return 0;
}

function inicioSemanaDomingo(data) {
    const d = new Date(data.getFullYear(), data.getMonth(), data.getDate());
    const dia = d.getDay();
    d.setDate(d.getDate() - dia);
    d.setHours(0, 0, 0, 0);
    return d;
}

function chaveSemana(data) {
    const inicio = inicioSemanaDomingo(data);
    return formatarDataISO(inicio);
}

function atualizarTendenciaReceitaMensal(listaEventos, inicioView, receitaSemanaAtual) {
    const trendEl = document.getElementById("agendaKpiReceitaTrend");
    const trendIconEl = document.getElementById("agendaKpiReceitaTrendIcon");
    if (!trendEl || !trendIconEl) return;

    const inicioRef = converterParaDataHora(inicioView) || new Date();
    const ano = inicioRef.getFullYear();
    const mes = inicioRef.getMonth();
    const inicioMes = new Date(ano, mes, 1, 0, 0, 0, 0);
    const inicioMesSeguinte = new Date(ano, mes + 1, 1, 0, 0, 0, 0);
    const semanaAtualKey = chaveSemana(inicioRef);

    const somaSemana = {};
    (listaEventos || []).forEach((e) => {
        if (!e || e.display === "background") return;
        const start = converterParaDataHora(e.start);
        if (!start) return;
        if (start < inicioMes || start >= inicioMesSeguinte) return;
        const key = chaveSemana(start);
        somaSemana[key] = (somaSemana[key] || 0) + valorPrevistoEvento(e);
    });

    if (somaSemana[semanaAtualKey] === undefined) {
        somaSemana[semanaAtualKey] = Number(receitaSemanaAtual || 0);
    }

    const totais = Object.values(somaSemana).map((v) => Number(v || 0));
    const receitaAtual = Number(somaSemana[semanaAtualKey] || 0);

    let estado = "neutral";
    let icon = "fa-arrow-right";
    let title = "Receita na média do mês";

    if (totais.length > 0) {
        const max = Math.max(...totais);
        const min = Math.min(...totais);
        const media = totais.reduce((acc, v) => acc + v, 0) / totais.length;
        const limiteSuperior = media * 1.05;
        const limiteInferior = media * 0.95;

        if (totais.length > 1 && receitaAtual >= max && max > min) {
            estado = "up";
            icon = "fa-arrow-trend-up";
            title = "Maior receita semanal do mês";
        } else if (totais.length > 1 && receitaAtual <= min && max > min) {
            estado = "down";
            icon = "fa-arrow-trend-down";
            title = "Menor receita semanal do mês";
        } else if (receitaAtual > limiteSuperior) {
            estado = "up";
            icon = "fa-arrow-trend-up";
            title = "Acima da média das semanas do mês";
        } else if (receitaAtual < limiteInferior) {
            estado = "down";
            icon = "fa-arrow-trend-down";
            title = "Abaixo da média das semanas do mês";
        }
    }

    trendEl.classList.remove("trend-up", "trend-down", "trend-neutral");
    trendEl.classList.add(`trend-${estado}`);
    trendEl.title = title;
    trendIconEl.className = `fa-solid ${icon}`;

    if (estado === "up") {
        trendEl.style.setProperty("color", "#1f8f41", "important");
        trendEl.style.setProperty("background", "transparent", "important");
        trendEl.style.setProperty("border", "none", "important");
        trendIconEl.style.setProperty("color", "#1f8f41", "important");
    } else if (estado === "down") {
        trendEl.style.setProperty("color", "#c23333", "important");
        trendEl.style.setProperty("background", "transparent", "important");
        trendEl.style.setProperty("border", "none", "important");
        trendIconEl.style.setProperty("color", "#c23333", "important");
    } else {
        trendEl.style.setProperty("color", "#a97800", "important");
        trendEl.style.setProperty("background", "transparent", "important");
        trendEl.style.setProperty("border", "none", "important");
        trendIconEl.style.setProperty("color", "#a97800", "important");
    }
}

function atualizarMiniDashboardAgenda(eventos, inicioView, fimView) {
    const totalSemanaEl = document.getElementById("agendaKpiSemana");
    const confirmadosEl = document.getElementById("agendaKpiConfirmados");
    const esperaEl = document.getElementById("agendaKpiEspera");
    const atendidosEl = document.getElementById("agendaKpiAtendidos");
    const faltasEl = document.getElementById("agendaKpiFaltas");
    const receitaEl = document.getElementById("agendaKpiReceita");
    if (!totalSemanaEl || !confirmadosEl || !esperaEl || !atendidosEl || !faltasEl || !receitaEl) return;

    const lista = Array.isArray(eventos) ? eventos.filter(e => e && e.display !== "background") : [];
    const inicio = converterParaDataHora(inicioView);
    const fim = converterParaDataHora(fimView);
    const daSemana = lista.filter((e) => {
        if (!inicio || !fim) return true;
        const start = converterParaDataHora(e.start);
        if (!start) return false;
        return start >= inicio && start < fim;
    });

    let confirmados = 0;
    let espera = 0;
    let atendidos = 0;
    let faltas = 0;
    let receitaPrevista = 0;

    daSemana.forEach((e) => {
        const status = normalizarStatusAgenda(e?.extendedProps?.status);
        if (status.includes("CONFIRM")) confirmados += 1;
        if (status.includes("ESPERA")) espera += 1;
        if (status.includes("ATEND") || status.includes("CONCL")) atendidos += 1;
        if (status.includes("FALT")) faltas += 1;
        receitaPrevista += valorPrevistoEvento(e);
    });

    totalSemanaEl.textContent = String(daSemana.length);
    confirmadosEl.textContent = String(confirmados);
    esperaEl.textContent = String(espera);
    atendidosEl.textContent = String(atendidos);
    faltasEl.textContent = String(faltas);
    receitaEl.textContent = `R$ ${receitaPrevista.toFixed(2).replace(".", ",")}`;
    atualizarTendenciaReceitaMensal(lista, inicioView, receitaPrevista);
}

async function carregarStatusAgenda() {
    try {
        const res = await fetch("/api/status");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        statusDisponiveis = Array.isArray(data.status) ? data.status : [];
        statusDisponiveis.forEach(s => { coresPorStatus[s.nome] = s.cor; });
        preencherSelectStatus();
    } catch (err) {
        console.error("Erro ao carregar status da agenda:", err);
        statusDisponiveis = [];
    }
}

function obterStatusPadraoAgenda() {
    if (!Array.isArray(statusDisponiveis) || !statusDisponiveis.length) return "";
    const padrao = statusDisponiveis.find((status) => String(status?.nome || "").trim().toUpperCase() === "AGENDADO");
    return padrao?.nome || statusDisponiveis[0]?.nome || "";
}

function definirValorStatusAgenda(selectEl, valor) {
    if (!selectEl) return;
    const valorFinal = Array.from(selectEl.options).some((opt) => opt.value === valor)
        ? valor
        : (selectEl.options[0]?.value || "");
    if (!valorFinal) return;
    selectEl.value = valorFinal;
    aplicarCorStatusSelect(selectEl, valorFinal);
    atualizarCustomSelectVisual(selectEl.id, valorFinal);
}

function preencherSelectStatus() {
    const selects = [document.getElementById("statusSelect"), document.getElementById("detalheStatus")];
    selects.forEach(sel => {
        if (!sel) return;
        sel.innerHTML = statusDisponiveis.map(s => `<option value="${s.nome}">${s.nome}</option>`).join("");
        montarCustomSelect(sel.id);
        const valorInicial = sel.id === "statusSelect" ? obterStatusPadraoAgenda() : (sel.value || obterStatusPadraoAgenda());
        definirValorStatusAgenda(sel, valorInicial);
        if (!sel.dataset.statusListener) {
            sel.addEventListener("change", () => {
                aplicarCorStatusSelect(sel, sel.value);
                atualizarCustomSelectVisual(sel.id, sel.value);
            });
            sel.addEventListener("focus", () => {
                sel.style.setProperty("background-color", "#ffffff");
                sel.style.setProperty("border-color", "rgba(2, 8, 63, 0.2)");
                sel.style.setProperty("color", "#111111");
            });
            sel.addEventListener("blur", () => aplicarCorStatusSelect(sel, sel.value));
            sel.dataset.statusListener = "1";
        }
    });
}

function aplicarCorStatusSelect(selectEl, status) {
    if (!selectEl) return;
    const cor = coresPorStatus[status];
    if (cor) {
        selectEl.style.setProperty("background-color", cor);
        selectEl.style.setProperty("border-color", cor);
        const forcarPreto = ["CONFIRMADO", "ATENDIDO", "FALTOU"].includes(status);
        selectEl.style.setProperty("color", forcarPreto ? "#111111" : escolherCorTexto(cor));
    } else {
        selectEl.style.setProperty("background-color", "");
        selectEl.style.setProperty("border-color", "");
        selectEl.style.setProperty("color", "");
    }
}

function montarCustomSelect(selectId) {
    const select = document.getElementById(selectId);
    const wrapper = document.querySelector(`.custom-select[data-select="${selectId}"]`);
    if (!select || !wrapper) return;

    const trigger = wrapper.querySelector(".custom-select-trigger");
    const menu = wrapper.querySelector(".custom-select-menu");
    if (!trigger || !menu) return;

    menu.innerHTML = "";
    Array.from(select.options).forEach(opt => {
        const item = document.createElement("div");
        item.className = "custom-select-option";
        item.dataset.value = opt.value;
        const cor = coresPorStatus[opt.value];
        item.innerHTML = `
            <span class="custom-select-color" style="background:${cor || "#cbd5f5"}"></span>
            <span>${opt.textContent}</span>
        `;
        item.addEventListener("click", () => {
            select.value = opt.value;
            select.dispatchEvent(new Event("change"));
            wrapper.classList.remove("open");
        });
        menu.appendChild(item);
    });

    trigger.onclick = (e) => {
        e.stopPropagation();
        wrapper.classList.toggle("open");
    };

    document.addEventListener("click", () => wrapper.classList.remove("open"));
    atualizarCustomSelectVisual(selectId, select.value);
}

function atualizarCustomSelectVisual(selectId, value) {
    const wrapper = document.querySelector(`.custom-select[data-select="${selectId}"]`);
    const select = document.getElementById(selectId);
    if (!wrapper || !select) return;
    const trigger = wrapper.querySelector(".custom-select-trigger");
    const valueEl = wrapper.querySelector(".custom-select-value");
    if (!trigger || !valueEl) return;

    const selected = Array.from(select.options).find(o => o.value === value);
    const cor = coresPorStatus[value];
    const texto = selected ? selected.textContent : "Selecione";

    valueEl.innerHTML = `
        <span class="custom-select-color" style="background:${cor || "#cbd5f5"}"></span>
        <span>${texto}</span>
    `;

    wrapper.querySelectorAll(".custom-select-option").forEach(opt => {
        opt.classList.toggle("active", opt.dataset.value === value);
    });
}

function escolherCorTexto(corHex) {
    if (!corHex || !corHex.startsWith("#")) return "#111111";
    const hex = corHex.replace("#", "");
    const r = parseInt(hex.substring(0, 2), 16);
    const g = parseInt(hex.substring(2, 4), 16);
    const b = parseInt(hex.substring(4, 6), 16);
    const luminancia = (0.2126 * r + 0.7152 * g + 0.0722 * b);
    return luminancia > 160 ? "#111111" : "#ffffff";
}

function corHexParaRgba(corHex, alpha) {
    if (!corHex || typeof corHex !== "string" || !corHex.startsWith("#")) return "";
    let hex = corHex.replace("#", "").trim();
    if (hex.length === 3) {
        hex = hex.split("").map((c) => c + c).join("");
    }
    if (hex.length !== 6) return "";
    const r = parseInt(hex.substring(0, 2), 16);
    const g = parseInt(hex.substring(2, 4), 16);
    const b = parseInt(hex.substring(4, 6), 16);
    if ([r, g, b].some((n) => Number.isNaN(n))) return "";
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function suavizarCorHex(corHex, fatorBranco) {
    if (!corHex || typeof corHex !== "string" || !corHex.startsWith("#")) return "";
    let hex = corHex.replace("#", "").trim();
    if (hex.length === 3) {
        hex = hex.split("").map((c) => c + c).join("");
    }
    if (hex.length !== 6) return "";
    const r = parseInt(hex.substring(0, 2), 16);
    const g = parseInt(hex.substring(2, 4), 16);
    const b = parseInt(hex.substring(4, 6), 16);
    if ([r, g, b].some((n) => Number.isNaN(n))) return "";
    const f = Math.max(0, Math.min(1, Number(fatorBranco)));
    const mix = (canal) => Math.round(canal + (255 - canal) * f);
    return `rgb(${mix(r)}, ${mix(g)}, ${mix(b)})`;
}

async function carregarProfissionais() {
    const res = await fetch("/api/profissionais");
    const data = await res.json();
    const listaOriginal = Array.isArray(data.profissionais) ? data.profissionais : [];
    const idsVistos = new Set();
    const profissionais = [];
    listaOriginal.forEach((p) => {
        const id = String(p?.id ?? "").trim();
        const nome = String(p?.nome ?? "").trim();
        if (!id || !nome) return;
        if (idsVistos.has(id)) return;
        idsVistos.add(id);
        profissionais.push(p);
    });
    possuiProfissionais = profissionais.length > 0;
    const ul = document.getElementById("listaProfissionais");
    ul.innerHTML = "";
    if (!possuiProfissionais) {
        profissionalSelecionado = null;
    }
    let selecionado = false;
    profissionais.forEach((p, index) => {
        const li = document.createElement("li");
        li.dataset.profissionalId = p.id;
        const fotoHtml = p.foto
            ? `<img src="/static/uploads/profissionais/${p.foto}" alt="${p.nome}">`
            : `<i class="fa-solid fa-user"></i>`;
        li.innerHTML = `<div class="prof-avatar">${fotoHtml}</div><span>${p.nome}</span>`;
        li.onclick = () => selecionarProfissionalAgenda(p.id, true);
        if (!selecionado && profissionalInicialId && String(p.id) === String(profissionalInicialId)) {
            li.classList.add("ativo");
            profissionalSelecionado = p.id;
            selecionado = true;
        } else if (!selecionado && index === 0) {
            li.classList.add("ativo");
            profissionalSelecionado = p.id;
        }
        ul.appendChild(li);
    });

    if (profissionais.length > 0) {
        const profId = profissionalSelecionado || profissionais[0].id;
        selecionarProfissionalAgenda(profId, false);
    } else {
        calendar.refetchEvents();
    }
    atualizarProfissionalAtualNoModal();
    return profissionais;
}

function selecionarProfissionalAgenda(profissionalId, fecharSidebarNoMobile) {
    if (!profissionalId) return;
    profissionalSelecionado = String(profissionalId);

    document.querySelectorAll(".agenda-profissionais li").forEach((el) => {
        const ativo = String(el.dataset.profissionalId || "") === String(profissionalSelecionado);
        el.classList.toggle("ativo", ativo);
    });

    calendar?.refetchEvents();
    carregarMiniPerfil(profissionalSelecionado);
    atualizarProfissionalAtualNoTopo();
    atualizarProfissionalAtualNoModal();
    if (fecharSidebarNoMobile && isAgendaMobile()) {
        controlarSidebarAgenda(false);
    }
}

async function garantirProfissionalSelecionado() {
    if (profissionalSelecionado) return profissionalSelecionado;

    const ativo = document.querySelector(".agenda-profissionais li.ativo");
    const ativoId = ativo?.dataset?.profissionalId || null;
    if (ativoId) {
        profissionalSelecionado = ativoId;
        atualizarProfissionalAtualNoModal();
        return profissionalSelecionado;
    }

    const listaAtual = Array.from(document.querySelectorAll("#listaProfissionais li"));
    if (listaAtual.length > 0) {
        const primeiroId = listaAtual[0]?.dataset?.profissionalId || null;
        if (primeiroId) {
            profissionalSelecionado = primeiroId;
            listaAtual.forEach((el, idx) => el.classList.toggle("ativo", idx === 0));
            atualizarProfissionalAtualNoModal();
            return profissionalSelecionado;
        }
    }

    const profissionais = await carregarProfissionais();
    if (Array.isArray(profissionais) && profissionais.length > 0) {
        profissionalSelecionado = profissionalSelecionado || profissionais[0].id;
    }
    atualizarProfissionalAtualNoModal();
    return profissionalSelecionado || null;
}

function atualizarProfissionalAtualNoModal() {
    const nomeEl = document.getElementById("agendamentoProfissionalNome");
    if (!nomeEl) return;
    const nomeSelecionado = document.querySelector(".agenda-profissionais li.ativo span")?.textContent?.trim();
    nomeEl.textContent = nomeSelecionado || "Selecione um profissional";
}

function atualizarProfissionalAtualNoTopo() {
    const nomeEl = document.getElementById("agendaProfissionalTopNome");
    if (!nomeEl) return;
    const nomeSelecionado = document.querySelector(".agenda-profissionais li.ativo span")?.textContent?.trim();
    nomeEl.textContent = nomeSelecionado || "Profissional";
}

async function carregarMiniPerfil(profissionalId) {
    const nomeEl = document.getElementById("profMiniNome");
    const funcaoEl = document.getElementById("profMiniFuncao");
    const avatarEl = document.getElementById("profMiniAvatar");
    const totalEl = document.getElementById("profMiniTotal");
    const confirmadosEl = document.getElementById("profMiniConfirmados");
    const emEsperaEl = document.getElementById("profMiniEmEspera");
    const atendidosEl = document.getElementById("profMiniAtendidos");
    const faltantesEl = document.getElementById("profMiniFaltantes");
    const periodoEl = document.getElementById("profMiniPeriodo");

    nomeEl.textContent = "Carregando...";
    funcaoEl.textContent = "";
    totalEl.textContent = "0";
    confirmadosEl.textContent = "0";
    if (emEsperaEl) emEsperaEl.textContent = "0";
    atendidosEl.textContent = "0";
    faltantesEl.textContent = "0";

    try {
        const res = await fetch(`/api/profissionais/${profissionalId}/resumo-semana`);
        const data = await res.json();
        if (!res.ok) {
            nomeEl.textContent = "Profissional não encontrado";
            return;
        }

        const prof = data.profissional || {};
        nomeEl.textContent = prof.nome || "Profissional";
        funcaoEl.textContent = prof.funcao || "Sem função";

        if (prof.foto) {
            avatarEl.innerHTML = `<img src="/static/uploads/profissionais/${prof.foto}" alt="${prof.nome}">`;
        } else {
            avatarEl.innerHTML = `<i class="fa-solid fa-user"></i>`;
        }

        totalEl.textContent = data.totais.agendamentos ?? 0;
        confirmadosEl.textContent = data.totais.confirmados ?? 0;
        if (emEsperaEl) emEsperaEl.textContent = data.totais.em_espera ?? 0;
        atendidosEl.textContent = data.totais.atendidos ?? 0;
        faltantesEl.textContent = data.totais.faltantes ?? 0;

        if (data.periodo) {
            const inicio = formatarData(data.periodo.inicio);
            const fim = formatarData(data.periodo.fim);
            periodoEl.textContent = `Semana: ${inicio} - ${fim}`;
        } else {
            periodoEl.textContent = "Semana atual";
        }
    } catch (err) {
        nomeEl.textContent = "Erro ao carregar";
    }
}

function tituloTipoMiniClientes(tipo) {
    const mapa = {
        agendamentos: "Agendamentos",
        confirmados: "Confirmados",
        em_espera: "Em espera",
        atendidos: "Atendidos",
        faltantes: "Faltantes"
    };
    return mapa[tipo] || "Agendamentos";
}

function formatarLinhaClienteSemana(item) {
    const data = formatarData(item?.data || "");
    const hora = item?.hora_inicio || "--:--";
    const status = item?.status || "Sem status";
    return `${data} às ${hora} · ${status}`;
}

function fecharModalMiniClientes() {
    const modal = document.getElementById("agendaMiniClientesModal");
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
}

async function abrirModalMiniClientes(tipo) {
    if (!profissionalSelecionado) return;
    profMiniModalTipoAtual = tipo || "agendamentos";

    const modal = document.getElementById("agendaMiniClientesModal");
    const tituloEl = document.getElementById("agendaMiniClientesTitulo");
    const periodoEl = document.getElementById("agendaMiniClientesPeriodo");
    const listaEl = document.getElementById("agendaMiniClientesLista");
    if (!modal || !tituloEl || !periodoEl || !listaEl) return;

    tituloEl.textContent = `Clientes · ${tituloTipoMiniClientes(profMiniModalTipoAtual)}`;
    periodoEl.textContent = "Carregando...";
    listaEl.innerHTML = '<div class="agenda-mini-clientes-empty">Carregando clientes...</div>';
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");

    try {
        const res = await fetch(`/api/profissionais/${profissionalSelecionado}/clientes-semana?tipo=${encodeURIComponent(profMiniModalTipoAtual)}`);
        const data = await res.json();
        if (!res.ok) {
            listaEl.innerHTML = `<div class="agenda-mini-clientes-empty">${data.erro || "Nao foi possivel carregar os clientes."}</div>`;
            periodoEl.textContent = "Semana atual";
            return;
        }

        const inicio = formatarData(data?.periodo?.inicio || "");
        const fim = formatarData(data?.periodo?.fim || "");
        periodoEl.textContent = `Semana: ${inicio} - ${fim}`;

        const clientes = Array.isArray(data.clientes) ? data.clientes : [];
        if (!clientes.length) {
            listaEl.innerHTML = '<div class="agenda-mini-clientes-empty">Nenhum cliente neste indicador na semana atual.</div>';
            return;
        }

        listaEl.innerHTML = clientes.map((item) => `
            <article class="agenda-mini-clientes-item">
                <strong>${escaparHtmlAgenda(item?.cliente || "Cliente")}</strong>
                <span>${escaparHtmlAgenda(formatarLinhaClienteSemana(item))}</span>
            </article>
        `).join("");
    } catch (err) {
        listaEl.innerHTML = '<div class="agenda-mini-clientes-empty">Erro ao carregar clientes.</div>';
        periodoEl.textContent = "Semana atual";
    }
}

function configurarMiniStatsModal() {
    const modal = document.getElementById("agendaMiniClientesModal");
    const fecharBtn = document.getElementById("agendaMiniClientesFechar");
    if (!modal) return;

    if (!modal.dataset.boundClose) {
        modal.addEventListener("click", (ev) => {
            const target = ev.target;
            if (target && target.dataset && target.dataset.miniClientesClose === "1") {
                fecharModalMiniClientes();
            }
        });
        fecharBtn?.addEventListener("click", fecharModalMiniClientes);
        modal.dataset.boundClose = "1";
    }

    document.querySelectorAll(".prof-mini-stats .stat-clickable").forEach((el) => {
        if (el.dataset.boundClick === "1") return;
        el.addEventListener("click", () => {
            const tipo = el.dataset.statTipo || "agendamentos";
            abrirModalMiniClientes(tipo);
        });
        el.dataset.boundClick = "1";
    });
}

function tituloKpiPreview(tipo) {
    const mapa = {
        agendamentos: "Agendamentos",
        confirmados: "Confirmados",
        em_espera: "Em espera",
        atendidos: "Atendidos",
        faltas: "Faltas",
        receita: "Receita prevista"
    };
    return mapa[tipo] || "Agendamentos";
}

function formatarDataDatePtBr(data) {
    if (!(data instanceof Date) || Number.isNaN(data.getTime())) return "";
    const d = String(data.getDate()).padStart(2, "0");
    const m = String(data.getMonth() + 1).padStart(2, "0");
    const y = data.getFullYear();
    return `${d}/${m}/${y}`;
}

function obterEventosVisiveisAgenda() {
    const lista = Array.isArray(agendaEventosCache) ? agendaEventosCache.filter((e) => e && e.display !== "background") : [];
    const inicio = converterParaDataHora(calendar?.view?.activeStart);
    const fim = converterParaDataHora(calendar?.view?.activeEnd);
    return lista.filter((e) => {
        const start = converterParaDataHora(e?.start);
        if (!start) return false;
        if (inicio && start < inicio) return false;
        if (fim && start >= fim) return false;
        return true;
    });
}

function filtrarEventosPorTipoKpi(lista, tipo) {
    const base = Array.isArray(lista) ? lista : [];
    return base.filter((e) => {
        const status = normalizarStatusAgenda(e?.extendedProps?.status);
        if (tipo === "confirmados") return status.includes("CONFIRM");
        if (tipo === "em_espera") return status.includes("ESPERA");
        if (tipo === "atendidos") return status.includes("ATEND") || status.includes("CONCL");
        if (tipo === "faltas") return status.includes("FALT");
        if (tipo === "receita") return valorPrevistoEvento(e) > 0;
        return true;
    });
}

function montarLinhaKpiPreview(evento, tipo) {
    const inicio = converterParaDataHora(evento?.start);
    const data = formatarDataDatePtBr(inicio);
    const hora = formatarHora(inicio);
    const cliente = escaparHtmlAgenda(evento?.extendedProps?.cliente || evento?.title || "Cliente");
    const servico = escaparHtmlAgenda(evento?.extendedProps?.servico || "Serviço não informado");
    const status = escaparHtmlAgenda(obterRotuloStatusAgenda(evento?.extendedProps?.status || ""));
    let linha = `${data}${hora ? ` às ${hora}` : ""} · ${servico} · ${status}`;
    if (tipo === "receita") {
        const valor = valorPrevistoEvento(evento);
        linha += ` · R$ ${Number(valor || 0).toFixed(2).replace(".", ",")}`;
    }
    return `
        <article class="agenda-mini-clientes-item">
            <strong>${cliente}</strong>
            <span>${escaparHtmlAgenda(linha)}</span>
        </article>
    `;
}

function fecharModalKpiPreview() {
    const modal = document.getElementById("agendaKpiPreviewModal");
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    modal.style.display = "";
}

function abrirModalKpiPreview(tipo) {
    const modal = document.getElementById("agendaKpiPreviewModal");
    const tituloEl = document.getElementById("agendaKpiPreviewTitulo");
    const periodoEl = document.getElementById("agendaKpiPreviewPeriodo");
    const listaEl = document.getElementById("agendaKpiPreviewLista");
    if (!modal || !tituloEl || !periodoEl || !listaEl) return;

    const inicio = converterParaDataHora(calendar?.view?.activeStart);
    const fim = converterParaDataHora(calendar?.view?.activeEnd);
    const titulo = tituloKpiPreview(tipo);
    tituloEl.textContent = `Pré-visualização · ${titulo}`;

    const inicioTxt = formatarDataDatePtBr(inicio);
    const fimRef = fim ? new Date(fim.getTime() - 86400000) : null;
    const fimTxt = formatarDataDatePtBr(fimRef);
    periodoEl.textContent = inicioTxt && fimTxt ? `Período: ${inicioTxt} - ${fimTxt}` : "Período atual";

    const eventosDaVisao = obterEventosVisiveisAgenda();
    const filtrados = filtrarEventosPorTipoKpi(eventosDaVisao, tipo);
    filtrados.sort((a, b) => {
        const da = converterParaDataHora(a?.start)?.getTime() || 0;
        const db = converterParaDataHora(b?.start)?.getTime() || 0;
        return da - db;
    });

    if (!filtrados.length) {
        listaEl.innerHTML = `<div class="agenda-mini-clientes-empty">Nenhum registro em ${titulo.toLowerCase()} no período atual.</div>`;
    } else {
        listaEl.innerHTML = filtrados.map((e) => montarLinhaKpiPreview(e, tipo)).join("");
    }

    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    modal.style.display = "block";
}

function configurarKpiPreviewModal() {
    const modal = document.getElementById("agendaKpiPreviewModal");
    const fecharBtn = document.getElementById("agendaKpiPreviewFechar");
    if (!modal) return;

    if (!modal.dataset.boundClose) {
        modal.addEventListener("click", (ev) => {
            const target = ev.target;
            if (target && target.dataset && target.dataset.kpiPreviewClose === "1") {
                fecharModalKpiPreview();
            }
        });
        fecharBtn?.addEventListener("click", fecharModalKpiPreview);
        modal.dataset.boundClose = "1";
    }

    document.querySelectorAll(".agenda-kpi-card-clickable[data-kpi]").forEach((el) => {
        if (el.dataset.boundClick === "1") return;
        const abrir = () => abrirModalKpiPreview(el.dataset.kpi || "agendamentos");
        el.addEventListener("click", abrir);
        el.addEventListener("keydown", (ev) => {
            if (ev.key !== "Enter" && ev.key !== " ") return;
            ev.preventDefault();
            abrir();
        });
        el.dataset.boundClick = "1";
    });
}

function setupKpiPreviewDelegacaoGlobal() {
    if (document.body?.dataset.kpiPreviewGlobalBound === "1") return;
    document.addEventListener("click", (ev) => {
        const card = ev.target?.closest?.(".agenda-kpi-card-clickable[data-kpi]");
        if (!card) return;
        const tipo = card.dataset.kpi || "agendamentos";
        abrirModalKpiPreview(tipo);
    }, true);
    document.body.dataset.kpiPreviewGlobalBound = "1";
}

// ================= ROTAS DE ATUALIZACAO (PUT/DELETE) =================
function atualizarAgendamento(info) {
    const evento = info.event;
    const payload = {
        data: evento.startStr.split("T")[0],
        hora_inicio: evento.startStr.split("T")[1].substring(0, 5),
        hora_fim: evento.endStr ? evento.endStr.split("T")[1].substring(0, 5) : ""
    };
    return fetch(`/agenda/mover/${evento.id}`, {
        method: "PUT",
        headers: cabecalhosComCsrf({ "Content-Type": "application/json" }),
        body: JSON.stringify(payload)
    }).then((res) => {
        if (!res.ok) throw new Error("Falha ao salvar");
    });
}

function sincronizarAgendamentoLocal(evento) {
    if (!evento) return;
    const data = evento.startStr?.split("T")[0] || "";
    const horaInicio = evento.startStr?.split("T")[1]?.substring(0, 5) || "";
    const horaFim = evento.endStr ? evento.endStr.split("T")[1].substring(0, 5) : "";

    if (agendamentoAtual && String(agendamentoAtual.id) === String(evento.id)) {
        agendamentoAtual = {
            ...agendamentoAtual,
            data: data || agendamentoAtual.data,
            hora_inicio: horaInicio || agendamentoAtual.hora_inicio,
            hora_fim: horaFim || agendamentoAtual.hora_fim
        };
    }

    if (Array.isArray(agendaEventosCache)) {
        const idx = agendaEventosCache.findIndex((e) => String(e?.id) === String(evento.id));
        if (idx >= 0) {
            agendaEventosCache[idx] = {
                ...agendaEventosCache[idx],
                data: data || agendaEventosCache[idx]?.data,
                hora_inicio: horaInicio || agendaEventosCache[idx]?.hora_inicio,
                hora_fim: horaFim || agendaEventosCache[idx]?.hora_fim,
                start: evento.startStr || agendaEventosCache[idx]?.start,
                end: evento.endStr || agendaEventosCache[idx]?.end
            };
        }
    }

    if (String(agendamentoId) === String(evento.id)) {
        const dataEl = document.getElementById("detalheData");
        const horaEl = document.getElementById("detalheHora");
        const horaFimEl = document.getElementById("detalheHoraFimPreview");
        if (dataEl && data) dataEl.value = data;
        if (horaEl && horaInicio) horaEl.value = horaInicio;
        if (horaFimEl && horaFim) {
            horaFimEl.textContent = `Término previsto: ${horaFim}`;
        } else if (horaFimEl) {
            atualizarResumoServicosDetalhe();
        }
        agendarValidacaoDetalhe();
    }

    atualizarTooltipEventoAgenda(evento);
}

function salvarStatus() {
    const novoStatus = document.getElementById("detalheStatus").value;
    const statusAnterior = agendamentoAtual ? agendamentoAtual.status : null;
    fetch(`/agenda/status/${agendamentoId}`, {
        method: "PUT",
        headers: cabecalhosComCsrf({ "Content-Type": "application/json" }),
        body: JSON.stringify({ status: novoStatus })
    }).then(() => {
        if (agendamentoAtual) agendamentoAtual.status = novoStatus;
        atualizarBadgeStatus(novoStatus);
        calendar.refetchEvents();
        fecharModalDetalhes();

        if (novoStatus === "ATENDIDO" && statusAnterior !== "ATENDIDO") {
            abrirModalCheckoutPrompt(agendamentoId);
        }
    });
}

function atualizarMensagemDisponibilidade(texto, tipo) {
    const el = document.getElementById("detalheDisponibilidade");
    if (!el) return;
    el.textContent = texto || "";
    el.classList.toggle("is-error", tipo === "erro");
    el.classList.toggle("is-ok", tipo === "ok");
}

async function validarDisponibilidadeDetalhe(exibirAlert = false) {
    const profissionalId = document.getElementById("detalheProfissionalSelect")?.value;
    const data = document.getElementById("detalheData")?.value;
    const hora = document.getElementById("detalheHora")?.value;
    const servicoIds = obterServicosSelecionadosDetalhe().map(s => s.id);

    if (!profissionalId || !data || !hora || servicoIds.length === 0) {
        atualizarMensagemDisponibilidade("", "");
        return false;
    }

    const payload = {
        agendamento_id: agendamentoId,
        profissional_id: profissionalId,
        data: data,
        hora_inicio: hora,
        servico_ids: servicoIds
    };

    try {
        const res = await fetch("/api/agenda/validar", {
            method: "POST",
            headers: cabecalhosComCsrf({ "Content-Type": "application/json" }),
            body: JSON.stringify(payload)
        });

        let json = {};
        try {
            json = await res.json();
        } catch (_) {
            json = {};
        }

        if (!res.ok) {
            const msg = json.erro || "Horário indisponível.";
            atualizarMensagemDisponibilidade(msg, "erro");
            if (exibirAlert) alert(msg);
            return false;
        }

        if (json.hora_inicio && document.getElementById("detalheHora")) {
            document.getElementById("detalheHora").value = json.hora_inicio;
        }
        if (json.hora_fim && document.getElementById("detalheHoraFimPreview")) {
            document.getElementById("detalheHoraFimPreview").textContent = `Término previsto: ${json.hora_fim}`;
        } else {
            atualizarResumoServicosDetalhe();
        }
        atualizarMensagemDisponibilidade("Horário disponível.", "ok");
        return true;
    } catch (err) {
        atualizarMensagemDisponibilidade("Não foi possível validar o horário.", "erro");
        if (exibirAlert) alert("Não foi possível validar o horário.");
        return false;
    }
}

function agendarValidacaoDetalhe() {
    if (detalheValidacaoTimer) clearTimeout(detalheValidacaoTimer);
    detalheValidacaoTimer = setTimeout(() => {
        validarDisponibilidadeDetalhe();
    }, 250);
}

async function salvarAgendamentoDetalhes() {
    if (!agendamentoId || !agendamentoAtual) {
        alert("Selecione um agendamento primeiro.");
        return;
    }

    if (!obterServicosSelecionadosDetalhe().length) {
        const servicoSelectEl = document.getElementById("detalheServicoSelect");
        const opt = servicoSelectEl?.selectedOptions?.[0];
        if (opt && opt.value) {
            servicosSelecionadosDetalhe.push({
                id: opt.value,
                nome: opt.textContent,
                valor: opt.dataset.valor,
                duracao: opt.dataset.duracao
            });
            renderServicosSelecionadosDetalhe();
            atualizarResumoServicosDetalhe();
            atualizarBotaoAddServicoDetalhe();
        }
    }

    const clienteId = clienteSelecionadoDetalheId || document.getElementById("detalheClienteSelect")?.value;
    const profissionalId = document.getElementById("detalheProfissionalSelect")?.value;
    const data = document.getElementById("detalheData")?.value;
    const hora = document.getElementById("detalheHora")?.value;
    const status = document.getElementById("detalheStatus")?.value;
    const servicosSelecionadosAtuais = obterServicosSelecionadosDetalhe();
    const servicoIds = servicosSelecionadosAtuais.map(s => s.id);

    if (!clienteId) {
        alert("Selecione o cliente para salvar o agendamento.");
        return;
    }
    if (!profissionalId) {
        alert("Selecione o profissional para salvar o agendamento.");
        return;
    }
    if (servicoIds.length === 0) {
        alert("Adicione pelo menos um serviço para salvar o agendamento.");
        return;
    }
    if (!data || !hora) {
        alert("Informe data e horário válidos.");
        return;
    }

    const { totalDuracao } = calcularTotaisServicosDetalhe();
    if (!totalDuracao) {
        alert("Selecione pelo menos um serviço com duração válida.");
        return;
    }

    const valido = await validarDisponibilidadeDetalhe(true);
    if (!valido) return;

    const horaAtual = document.getElementById("detalheHora")?.value || hora;
    const horaFim = calcularHoraFim(horaAtual, totalDuracao);
    const payload = {
        cliente_id: clienteId,
        profissional_id: profissionalId,
        servico_ids: servicoIds,
        data: data,
        hora_inicio: horaAtual,
        hora_fim: horaFim,
        status: status
    };

    const statusAnterior = agendamentoAtual?.status;

    const res = await fetch(`/agenda/editar/${agendamentoId}`, {
        method: "PUT",
        headers: cabecalhosComCsrf({ "Content-Type": "application/json" }),
        body: JSON.stringify(payload)
    });

    let json = {};
    try {
        json = await res.json();
    } catch (_) {
        json = {};
    }

    if (!res.ok) {
        const msg = json.erro || "Erro ao salvar agendamento.";
        atualizarMensagemDisponibilidade(msg, "erro");
        alert(msg);
        return;
    }

    if (json.hora_inicio && document.getElementById("detalheHora")) {
        document.getElementById("detalheHora").value = json.hora_inicio;
    }

    if (agendamentoAtual) {
        agendamentoAtual = {
            ...agendamentoAtual,
            cliente_id: clienteId,
            profissional_id: profissionalId,
            data: data,
            hora_inicio: json.hora_inicio || horaAtual,
            hora_fim: json.hora_fim || horaFim,
            status: status
        };
    }

    atualizarBadgeStatus(status);
    calendar.refetchEvents();
    fecharModalDetalhes();
    alert("Agendamento atualizado com sucesso.");

    if (status === "ATENDIDO" && statusAnterior !== "ATENDIDO") {
        abrirModalCheckoutPrompt(agendamentoId);
    }
}

function atualizarBadgeStatus(status) {
    const badge = document.getElementById("detalheStatusBadge");
    if (!badge) return;
    badge.textContent = status || "Status";
    const cor = coresPorStatus[status];
    if (cor) {
        badge.style.backgroundColor = cor;
        badge.style.borderColor = cor;
        badge.style.color = escolherCorTexto(cor);
    } else {
        badge.style.backgroundColor = "";
        badge.style.borderColor = "";
        badge.style.color = "";
    }
}

function marcarMiniDataSelecionada(dataStr) {
    if (!miniCalendar || !dataStr) return;
    const el = miniCalendar.el;
    if (!el) return;
    el.querySelectorAll(".fc-daygrid-day").forEach(day => {
        day.classList.toggle("is-selected", day.dataset.date === dataStr);
    });
}

function excluirAgendamento() {
    document.getElementById("modalDetalhes").style.display = "none";
    document.getElementById("modalConfirmar").classList.add("ativo");
}

function fecharConfirmacao() { document.getElementById("modalConfirmar").classList.remove("ativo"); }

function confirmarExclusao() {
    fetch(`/agenda/excluir/${agendamentoId}`, {
        method: "DELETE",
        headers: cabecalhosComCsrf(),
    })
        .then(() => { calendar.refetchEvents(); fecharConfirmacao(); });
}

// Fechar Modais
function fecharModalDetalhes() {
    const modal = document.getElementById("modalDetalhes");
    if (modal) modal.style.display = "none";
    clienteSelecionadoDetalheId = null;
    servicosSelecionadosDetalhe = [];
    atualizarMensagemDisponibilidade("", "");
}
function abrirModalCheckoutPrompt(id) {
    checkoutPromptId = id;
    const modal = document.getElementById("modalCheckoutPrompt");
    if (modal) modal.classList.add("ativo");
}

function fecharModalCheckoutPrompt() {
    checkoutPromptId = null;
    const modal = document.getElementById("modalCheckoutPrompt");
    if (modal) modal.classList.remove("ativo");
}

function confirmarCheckoutPrompt() {
    if (!checkoutPromptId) { fecharModalCheckoutPrompt(); return; }
    const id = checkoutPromptId;
    fecharModalCheckoutPrompt();
    window.location.href = `/checkout?agendamento_id=${id}`;
}

function resumoSolicitacaoOnline(s) {
    if (!s) return "Cliente solicitou agendamento.";
    return `Cliente ${s.cliente_nome || "-"} solicitou agendamento para ${formatarData(s.data)} às ${s.hora_inicio || "--:--"}, com ${s.profissional_nome || "-"}. Confirma este agendamento?`;
}

function abrirModalSolicitacaoOnline(s) {
    const modal = document.getElementById("modalSolicitacaoOnline");
    const resumo = document.getElementById("solicitacaoOnlineResumo");
    if (!modal || !resumo) return;
    solicitacaoOnlineAtual = s || null;
    resumo.textContent = resumoSolicitacaoOnline(s);
    modal.classList.add("ativo");
}

function fecharModalSolicitacaoOnline() {
    const modal = document.getElementById("modalSolicitacaoOnline");
    if (solicitacaoOnlineAtual?.id) {
        solicitacoesOnlineDispensadas.add(Number(solicitacaoOnlineAtual.id));
    }
    solicitacaoOnlineAtual = null;
    if (modal) modal.classList.remove("ativo");
}

function obterTemplateConfirmacaoOnline() {
    return fetch("/api/notificacoes/CONFIRMACAO_ONLINE")
        .then((res) => res.ok ? res.json() : null)
        .then((json) => (json && json.mensagem) ? String(json.mensagem) : "")
        .catch(() => "");
}

function montarMensagemWhatsappSolicitacao(template, dados) {
    const base = template || "Olá, {cliente}! Seu agendamento para {servico} com {profissional} em {data} às {hora} foi confirmado.";
    return base
        .replaceAll("{cliente}", dados?.cliente || "")
        .replaceAll("{servico}", dados?.servico || "")
        .replaceAll("{profissional}", dados?.profissional || "")
        .replaceAll("{data}", formatarData(dados?.data || ""))
        .replaceAll("{hora}", dados?.hora || "");
}

async function abrirModalSolicitacaoOnlineWhatsapp(dados) {
    const modal = document.getElementById("modalSolicitacaoOnlineWhatsapp");
    const resumo = document.getElementById("solicitacaoOnlineWhatsappResumo");
    const textoEl = document.getElementById("solicitacaoOnlineWhatsappTexto");
    if (!modal || !resumo || !textoEl) return;

    solicitacaoOnlineWhatsappAtual = dados || null;
    resumo.textContent = `Agendamento confirmado para ${dados?.cliente || "cliente"}. Deseja enviar a confirmação no WhatsApp agora?`;
    textoEl.value = "Carregando mensagem...";
    modal.classList.add("ativo");

    const template = await obterTemplateConfirmacaoOnline();
    textoEl.value = montarMensagemWhatsappSolicitacao(template, dados || {});
}

function fecharModalSolicitacaoOnlineWhatsapp() {
    solicitacaoOnlineWhatsappAtual = null;
    document.getElementById("modalSolicitacaoOnlineWhatsapp")?.classList.remove("ativo");
}

function limparTelefoneWhatsappAgenda(telefone) {
    let fone = String(telefone || "").replace(/\D/g, "");
    if (!fone) return "";
    if (fone.length <= 11) fone = `55${fone}`;
    return fone;
}

function enviarWhatsappSolicitacaoOnline() {
    const dados = solicitacaoOnlineWhatsappAtual || {};
    const textoEl = document.getElementById("solicitacaoOnlineWhatsappTexto");
    const fone = limparTelefoneWhatsappAgenda(dados.telefone);
    if (!fone) {
        alert("Cliente sem telefone valido para WhatsApp.");
        return;
    }
    const msg = encodeURIComponent((textoEl?.value || "").trim());
    const url = `https://api.whatsapp.com/send?phone=${fone}&text=${msg}`;
    window.open(url, "_blank");
    fecharModalSolicitacaoOnlineWhatsapp();
}

async function confirmarSolicitacaoOnline() {
    if (!solicitacaoOnlineAtual?.id) {
        fecharModalSolicitacaoOnline();
        return;
    }
    const id = Number(solicitacaoOnlineAtual.id);
    const res = await fetch(`/api/agenda/solicitacoes/${id}/confirmar`, {
        method: "POST",
        headers: cabecalhosComCsrf({ "Content-Type": "application/json" }),
        body: JSON.stringify({})
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok) {
        alert(json.erro || "Nao foi possivel confirmar a solicitacao.");
        return;
    }
    solicitacoesOnlineDispensadas.add(id);
    solicitacaoOnlineAtual = null;
    document.getElementById("modalSolicitacaoOnline")?.classList.remove("ativo");
    calendar?.refetchEvents();
    carregarProfissionais();
    await abrirModalSolicitacaoOnlineWhatsapp(json?.whatsapp || {});
}

async function verificarSolicitacoesOnlinePendentes() {
    try {
        const res = await fetch("/api/agenda/solicitacoes/pendentes?limit=5");
        if (!res.ok) return;
        const data = await res.json();
        const lista = Array.isArray(data?.solicitacoes) ? data.solicitacoes : [];
        const proxima = lista.find((s) => !solicitacoesOnlineDispensadas.has(Number(s.id)));
        if (!proxima) return;

        const modal = document.getElementById("modalSolicitacaoOnline");
        if (modal?.classList.contains("ativo") && Number(solicitacaoOnlineAtual?.id) === Number(proxima.id)) {
            return;
        }
        abrirModalSolicitacaoOnline(proxima);
    } catch (_) {
    }
}

window.fecharModalSolicitacaoOnline = fecharModalSolicitacaoOnline;
window.confirmarSolicitacaoOnline = confirmarSolicitacaoOnline;
window.fecharModalSolicitacaoOnlineWhatsapp = fecharModalSolicitacaoOnlineWhatsapp;
window.enviarWhatsappSolicitacaoOnline = enviarWhatsappSolicitacaoOnline;


// Outras funções necessárias para o Modal Novo
async function carregarServicos() {
    const res = await fetch("/api/servicos");
    const data = await res.json();
    const select = document.getElementById("servicoSelect");
    select.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Selecione";
    select.appendChild(placeholder);
    data.servicos.forEach(s => {
        const opt = document.createElement("option");
        opt.value = s.id; opt.textContent = s.nome;
        opt.dataset.valor = s.valor; opt.dataset.duracao = s.duracao;
        select.appendChild(opt);
    });
    atualizarResumoServicos();
    atualizarBotaoAddServico();
}

async function carregarServicosDetalhe() {
    const res = await fetch("/api/servicos");
    const data = await res.json();
    servicosDisponiveisDetalhe = Array.isArray(data.servicos) ? data.servicos : [];
    const select = document.getElementById("detalheServicoSelect");
    if (!select) return;
    select.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Selecione";
    select.appendChild(placeholder);
    servicosDisponiveisDetalhe.forEach(s => {
        const opt = document.createElement("option");
        opt.value = s.id;
        opt.textContent = s.nome;
        opt.dataset.valor = s.valor;
        opt.dataset.duracao = s.duracao;
        select.appendChild(opt);
    });
    atualizarBotaoAddServicoDetalhe();
}

async function carregarProfissionaisDetalhe() {
    const res = await fetch("/api/profissionais");
    const data = await res.json();
    profissionaisDisponiveisDetalhe = Array.isArray(data.profissionais) ? data.profissionais : [];
    const select = document.getElementById("detalheProfissionalSelect");
    if (!select) return;
    select.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Selecione";
    select.appendChild(placeholder);
    profissionaisDisponiveisDetalhe.forEach(p => {
        const opt = document.createElement("option");
        opt.value = p.id;
        opt.textContent = p.nome;
        select.appendChild(opt);
    });
}

function abrirModalAdicionarProfissional() {
    const modal = document.getElementById("modalAdicionarProfissional");
    if (!modal) return;
    modal.classList.add("ativo");
    modal.setAttribute("aria-hidden", "false");
    const nomeInput = document.getElementById("novoProfissionalNome");
    if (nomeInput) {
        nomeInput.value = "";
        nomeInput.focus();
    }
    const funcaoInput = document.getElementById("novoProfissionalFuncao");
    if (funcaoInput) funcaoInput.value = "";
    const fotoInput = document.getElementById("novoProfissionalFoto");
    if (fotoInput) fotoInput.value = "";
    limparPreviewFotoProfissional();
}

function fecharModalAdicionarProfissional() {
    const modal = document.getElementById("modalAdicionarProfissional");
    if (!modal) return;
    modal.classList.remove("ativo");
    modal.setAttribute("aria-hidden", "true");
}

function limparPreviewFotoProfissional() {
    const img = document.getElementById("novoProfissionalFotoPreviewImg");
    const placeholder = document.querySelector(".profissional-foto-placeholder");
    if (img) {
        if (img.dataset.url) {
            URL.revokeObjectURL(img.dataset.url);
            img.dataset.url = "";
        }
        img.src = "";
        img.style.display = "none";
    }
    if (placeholder) placeholder.style.display = "inline-flex";
}

function atualizarPreviewFotoProfissional() {
    const input = document.getElementById("novoProfissionalFoto");
    const img = document.getElementById("novoProfissionalFotoPreviewImg");
    const placeholder = document.querySelector(".profissional-foto-placeholder");
    const file = input?.files?.[0];
    if (!img) return;
    if (!file) {
        limparPreviewFotoProfissional();
        return;
    }
    if (img.dataset.url) {
        URL.revokeObjectURL(img.dataset.url);
    }
    const url = URL.createObjectURL(file);
    img.src = url;
    img.dataset.url = url;
    img.style.display = "inline-block";
    if (placeholder) placeholder.style.display = "none";
}

async function salvarProfissionalAgenda() {
    const nomeInput = document.getElementById("novoProfissionalNome");
    const funcaoInput = document.getElementById("novoProfissionalFuncao");
    const fotoInput = document.getElementById("novoProfissionalFoto");
    const btn = document.getElementById("salvarProfissionalAgenda");
    const nome = (nomeInput?.value || "").trim();
    const funcao = (funcaoInput?.value || "").trim();

    if (!nome) {
        alert("Informe o nome do profissional.");
        nomeInput?.focus();
        return;
    }

    if (btn) {
        btn.disabled = true;
        btn.textContent = "Salvando...";
    }

    try {
        const formData = new FormData();
        formData.append("nome", nome);
        formData.append("funcao", funcao);
        if (fotoInput?.files?.[0]) {
            formData.append("foto", fotoInput.files[0]);
        }
        const res = await fetch("/api/profissionais", {
            method: "POST",
            headers: cabecalhosComCsrf(),
            body: formData
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            alert(data.erro || "Erro ao cadastrar profissional.");
            return;
        }

        fecharModalAdicionarProfissional();
        await carregarProfissionais();
        await carregarProfissionaisDetalhe();
        if (data.profissional?.id) {
            selecionarProfissionalAgenda(data.profissional.id, false);
        }
    } catch (err) {
        console.error("Erro ao salvar profissional:", err);
        alert("Erro ao cadastrar profissional.");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Salvar";
        }
    }
}

// ================= MODAL NOVO AGENDAMENTO =================

async function abrirModalAgendamento() {
    const modal = document.getElementById("modalAgendamento");
    if (!modal) return;
    await garantirProfissionalSelecionado();

    // Garante data/hora base quando o modal for aberto sem seleção prévia no calendário.
    if (!diaSelecionado || !horaSelecionada) {
        const base = arredondarMeiaHora(new Date());
        if (calendar) {
            const dataAtual = calendar.getDate();
            base.setFullYear(dataAtual.getFullYear(), dataAtual.getMonth(), dataAtual.getDate());
        }
        diaSelecionado = formatarDataISO(base);
        horaSelecionada = formatarHora(base);
    }

    modal.style.display = "flex";

    configurarBuscaClientes();
    limparClienteSelecionado(false);
    const inputBusca = document.getElementById("clienteBusca");
    if (inputBusca) inputBusca.value = "";
    esconderResultadosClientes();
    servicosSelecionados = [];
    renderServicosSelecionados();
    await carregarServicos();
    const statusSelect = document.getElementById("statusSelect");
    if (statusSelect) definirValorStatusAgenda(statusSelect, obterStatusPadraoAgenda());

    // limpa previews
    const horaFimPreview = document.getElementById("horaFimPreview");
    const valorServico = document.getElementById("valorServico");
    const duracaoServico = document.getElementById("duracaoServico");
    if (horaFimPreview) horaFimPreview.textContent = "";
    if (valorServico) valorServico.textContent = "0";
    if (duracaoServico) duracaoServico.textContent = "0";
    atualizarProfissionalAtualNoModal();
}

function fecharModalAgendamento() {
    const modal = document.getElementById("modalAgendamento");
    if (modal) modal.style.display = "none";
}

function fecharModalSucessoAgendamento() {
    const modal = document.getElementById("modalAgendamentoSucesso");
    if (!modal) return;
    modal.classList.remove("ativo");
    modal.setAttribute("aria-hidden", "true");
}

function abrirModalSucessoAgendamento() {
    const modal = document.getElementById("modalAgendamentoSucesso");
    if (!modal) return;
    if (modalSucessoTimer) clearTimeout(modalSucessoTimer);
    modal.classList.add("ativo");
    modal.setAttribute("aria-hidden", "false");
    modalSucessoTimer = setTimeout(() => {
        fecharModalSucessoAgendamento();
    }, 2200);
}




function calcularHoraFim(inicio, duracao) {
    const [h, m] = inicio.split(":").map(Number);
    const total = h * 60 + m + duracao;
    return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

async function obterHorarioDia(data) {
    try {
        const res = await fetch(`/api/agenda/horario-dia?data=${data}`);
        const json = await res.json();
        intervaloAgendaMinutos = normalizarIntervaloAgenda(json?.intervalo_agenda || intervaloAgendaMinutos);
        return json;
    } catch {
        return { fechado: false, inicio: "08:00", fim: "18:00", intervalo_agenda: intervaloAgendaMinutos };
    }
}


async function salvarAgendamento() {
    if (!possuiProfissionais) {
        alert("Cadastre um profissional para efetuar agendamentos.");
        return;
    }

    // Se o usuario escolheu no select e clicou direto em salvar, adiciona automaticamente.
    if (!obterServicosSelecionados().length) {
        const servicoSelectEl = document.getElementById("servicoSelect");
        const opt = servicoSelectEl?.selectedOptions?.[0];
        if (opt && opt.value) {
            servicosSelecionados.push({
                id: opt.value,
                nome: opt.textContent,
                valor: opt.dataset.valor,
                duracao: opt.dataset.duracao
            });
            renderServicosSelecionados();
            atualizarResumoServicos();
            atualizarBotaoAddServico();
        }
    }

    const clienteId = clienteSelecionadoId || document.getElementById("clienteSelect").value;
    const servicosSelecionadosAtuais = obterServicosSelecionados();
    const servicoIds = servicosSelecionadosAtuais.map(s => s.id);
    const status = document.getElementById("statusSelect").value;
    const profissionalIdAtual = (await garantirProfissionalSelecionado())
        || profissionalSelecionado
        || document.querySelector(".agenda-profissionais li.ativo")?.dataset?.profissionalId
        || null;

    if (!clienteId) {
        alert("Selecione o nome do cliente para salvar o agendamento.");
        return;
    }

    if (servicoIds.length === 0) {
        alert("Adicione pelo menos um servico para salvar o agendamento.");
        return;
    }

    const faltantes = [];
    if (!profissionalIdAtual) faltantes.push("profissional");
    if (!diaSelecionado || !horaSelecionada) faltantes.push("horario");

    if (faltantes.length > 0) {
        alert(`Preencha os campos obrigatorios: ${faltantes.join(", ")}.`);
        return;
    }

    const { totalDuracao } = calcularTotaisServicos();
    if (!totalDuracao) {
        alert("Selecione pelo menos um servi\u00e7o com dura\u00e7\u00e3o v\u00e1lida");
        return;
    }

    const horaFim = calcularHoraFim(horaSelecionada, totalDuracao);

    const payload = {
        cliente_id: clienteId,
        servico_ids: servicoIds,
        profissional_id: profissionalIdAtual,
        data: diaSelecionado,
        hora_inicio: horaSelecionada,
        hora_fim: horaFim,
        status: status
    };

    const res = await fetch("/agenda/novo", {
        method: "POST",
        headers: cabecalhosComCsrf({ "Content-Type": "application/json" }),
        body: JSON.stringify(payload)
    });

    let json = {};
    try {
        json = await res.json();
    } catch (_) {
        json = {};
    }

    if (!res.ok) {
        alert(json.erro || "Erro ao salvar agendamento");
        return;
    }

    fecharModalAgendamento();
    calendar.refetchEvents();
    abrirModalSucessoAgendamento();
}

function configurarBuscaClientes() {
    const input = document.getElementById("clienteBusca");
    const criarBtn = document.getElementById("clienteCriarBtn");
    const criarNome = document.getElementById("clienteNovoNome");
    const criarTelefone = document.getElementById("clienteNovoTelefone");
    if (!input || input.dataset.listener) return;

    input.addEventListener("input", () => {
        const termo = input.value.trim();
        if (clienteSelecionadoId) limparClienteSelecionado(true);
        if (clienteBuscaTimer) clearTimeout(clienteBuscaTimer);
        clienteBuscaTimer = setTimeout(() => {
            if (!termo) {
                esconderResultadosClientes();
                return;
            }
            atualizarBuscaClientes(termo);
        }, 250);
    });

    input.addEventListener("focus", () => {
        if (!input.value.trim()) esconderResultadosClientes();
    });

    if (criarBtn && !criarBtn.dataset.listener) {
        criarBtn.addEventListener("click", async () => {
            const nome = (criarNome?.value || "").trim();
            const telefone = (criarTelefone?.value || "").trim();
            if (!nome || !telefone) {
                alert("Informe nome e telefone do cliente.");
                return;
            }

            const res = await fetch("/api/clientes/novo", {
                method: "POST",
                headers: cabecalhosComCsrf({ "Content-Type": "application/json" }),
                body: JSON.stringify({ nome, telefone })
            });

            let json = {};
            try {
                json = await res.json();
            } catch (_) {
                json = {};
            }
            if (!res.ok) {
                alert(json.erro || "Erro ao criar cliente.");
                return;
            }

            definirClienteSelecionado(json.cliente);
        });
        criarBtn.dataset.listener = "1";
    }

    input.dataset.listener = "1";
}

async function atualizarBuscaClientes(termo) {
    const clientes = await carregarClientes(termo);
    const termoNormalizado = (termo || "").trim().toLowerCase();
    const clientesOrdenados = [...clientes].sort((a, b) => {
        const nomeA = (a?.nome || "").toLowerCase();
        const nomeB = (b?.nome || "").toLowerCase();

        const iniciaA = termoNormalizado ? nomeA.startsWith(termoNormalizado) : false;
        const iniciaB = termoNormalizado ? nomeB.startsWith(termoNormalizado) : false;
        if (iniciaA !== iniciaB) return iniciaA ? -1 : 1;

        return (a?.nome || "").localeCompare((b?.nome || ""), "pt-BR", { sensitivity: "base" });
    });
    renderResultadosClientes(clientesOrdenados, termo);
}

async function carregarClientes(termo = "") {
    const res = await fetch(`/api/clientes?q=${encodeURIComponent(termo)}`);
    const data = await res.json();
    return data.clientes || [];
}

function renderResultadosClientes(clientes, termo) {
    const resultadosEl = document.getElementById("clienteResultados");
    const criarEl = document.getElementById("clienteCriar");
    const criarNome = document.getElementById("clienteNovoNome");
    const criarTelefone = document.getElementById("clienteNovoTelefone");

    if (!resultadosEl) return;

    resultadosEl.innerHTML = "";
    if (clientes.length > 0) {
        resultadosEl.classList.remove("is-hidden");
        clientes.forEach(c => {
            const item = document.createElement("div");
            item.className = "cliente-resultado-item";
            item.innerHTML = `
                <div>
                    <div class="cliente-resultado-nome">${c.nome}</div>
                    <div class="cliente-resultado-telefone">${c.telefone || ""}</div>
                </div>
                <i class="fa-solid fa-check"></i>
            `;
            item.addEventListener("click", () => definirClienteSelecionado(c));
            resultadosEl.appendChild(item);
        });
        if (criarEl) criarEl.classList.add("is-hidden");
    } else {
        resultadosEl.classList.add("is-hidden");
        if (termo && termo.length >= 3 && criarEl) {
            criarEl.classList.remove("is-hidden");
            if (criarNome) criarNome.value = termo;
            if (criarTelefone) criarTelefone.value = "";
        } else if (criarEl) {
            criarEl.classList.add("is-hidden");
        }
    }
}

function configurarBuscaClientesDetalhe() {
    const input = document.getElementById("detalheClienteBusca");
    if (!input || input.dataset.listener) return;

    input.addEventListener("input", () => {
        const termo = input.value.trim();
        if (clienteSelecionadoDetalheId) limparClienteSelecionadoDetalhe(true);
        if (clienteBuscaDetalheTimer) clearTimeout(clienteBuscaDetalheTimer);
        clienteBuscaDetalheTimer = setTimeout(() => {
            if (!termo) {
                esconderResultadosClientesDetalhe();
                return;
            }
            atualizarBuscaClientesDetalhe(termo);
        }, 250);
    });

    input.addEventListener("focus", () => {
        if (!input.value.trim()) esconderResultadosClientesDetalhe();
    });

    input.dataset.listener = "1";
}

async function atualizarBuscaClientesDetalhe(termo) {
    const clientes = await carregarClientes(termo);
    const termoNormalizado = (termo || "").trim().toLowerCase();
    const clientesOrdenados = [...clientes].sort((a, b) => {
        const nomeA = (a?.nome || "").toLowerCase();
        const nomeB = (b?.nome || "").toLowerCase();

        const iniciaA = termoNormalizado ? nomeA.startsWith(termoNormalizado) : false;
        const iniciaB = termoNormalizado ? nomeB.startsWith(termoNormalizado) : false;
        if (iniciaA !== iniciaB) return iniciaA ? -1 : 1;

        return (a?.nome || "").localeCompare((b?.nome || ""), "pt-BR", { sensitivity: "base" });
    });
    renderResultadosClientesDetalhe(clientesOrdenados);
}

function renderResultadosClientesDetalhe(clientes) {
    const resultadosEl = document.getElementById("detalheClienteResultados");
    if (!resultadosEl) return;

    resultadosEl.innerHTML = "";
    if (clientes.length > 0) {
        resultadosEl.classList.remove("is-hidden");
        clientes.forEach(c => {
            const item = document.createElement("div");
            item.className = "cliente-resultado-item";
            item.innerHTML = `
                <div>
                    <div class="cliente-resultado-nome">${c.nome}</div>
                    <div class="cliente-resultado-telefone">${c.telefone || ""}</div>
                </div>
                <i class="fa-solid fa-check"></i>
            `;
            item.addEventListener("click", () => definirClienteSelecionadoDetalhe(c));
            resultadosEl.appendChild(item);
        });
    } else {
        resultadosEl.classList.add("is-hidden");
    }
}

function definirClienteSelecionadoDetalhe(cliente) {
    const select = document.getElementById("detalheClienteSelect");
    const selecionadoEl = document.getElementById("detalheClienteSelecionado");
    const resultadosEl = document.getElementById("detalheClienteResultados");
    const input = document.getElementById("detalheClienteBusca");
    const telInput = document.getElementById("detalheTelefoneInput");

    if (!cliente) return;
    clienteSelecionadoDetalheId = cliente.id;
    if (select) {
        select.innerHTML = `<option value="${cliente.id}" selected>${cliente.nome}</option>`;
        select.value = cliente.id;
    }

    if (selecionadoEl) {
        selecionadoEl.innerHTML = `
            <div>
                <strong>${cliente.nome}</strong>
                <span>${cliente.telefone || ""}</span>
            </div>
            <button type="button" class="btn-trocar">Trocar</button>
        `;
        selecionadoEl.classList.remove("is-hidden");
        const btnTrocar = selecionadoEl.querySelector(".btn-trocar");
        if (btnTrocar) {
            btnTrocar.addEventListener("click", () => {
                limparClienteSelecionadoDetalhe(false);
                if (input) input.focus();
            });
        }
    }

    if (resultadosEl) {
        resultadosEl.innerHTML = "";
        resultadosEl.classList.add("is-hidden");
    }
    if (input) input.value = cliente.nome;
    if (telInput) telInput.value = cliente.telefone || "-";

    const detalheClienteBtn = document.getElementById("detalheClienteBtn");
    const detalheClienteNome = document.getElementById("detalheClienteNome");
    if (detalheClienteNome) detalheClienteNome.textContent = cliente.nome;
    if (detalheClienteBtn) detalheClienteBtn.dataset.clienteId = cliente.id;
}

function limparClienteSelecionadoDetalhe(preservarTexto = false) {
    const select = document.getElementById("detalheClienteSelect");
    const selecionadoEl = document.getElementById("detalheClienteSelecionado");
    const resultadosEl = document.getElementById("detalheClienteResultados");
    const input = document.getElementById("detalheClienteBusca");
    const telInput = document.getElementById("detalheTelefoneInput");
    clienteSelecionadoDetalheId = null;
    if (select) select.innerHTML = "";
    if (selecionadoEl) selecionadoEl.classList.add("is-hidden");
    if (resultadosEl) resultadosEl.classList.add("is-hidden");
    if (input && !preservarTexto) input.value = "";
    if (telInput) telInput.value = "";
}

function esconderResultadosClientesDetalhe() {
    const resultadosEl = document.getElementById("detalheClienteResultados");
    if (resultadosEl) resultadosEl.classList.add("is-hidden");
}

function definirClienteSelecionado(cliente) {
    const select = document.getElementById("clienteSelect");
    const selecionadoEl = document.getElementById("clienteSelecionado");
    const resultadosEl = document.getElementById("clienteResultados");
    const criarEl = document.getElementById("clienteCriar");
    const input = document.getElementById("clienteBusca");

    if (!cliente) return;
    clienteSelecionadoId = cliente.id;
    if (select) {
        select.innerHTML = `<option value="${cliente.id}" selected>${cliente.nome}</option>`;
        select.value = cliente.id;
    }

    if (selecionadoEl) {
        selecionadoEl.innerHTML = `
            <div>
                <strong>${cliente.nome}</strong>
                <span>${cliente.telefone || ""}</span>
            </div>
            <button type="button" class="btn-trocar">Trocar</button>
        `;
        selecionadoEl.classList.remove("is-hidden");
        const btnTrocar = selecionadoEl.querySelector(".btn-trocar");
        if (btnTrocar) {
            btnTrocar.addEventListener("click", () => {
                limparClienteSelecionado(false);
                if (input) input.focus();
            });
        }
    }

    if (resultadosEl) {
        resultadosEl.innerHTML = "";
        resultadosEl.classList.add("is-hidden");
    }
    if (criarEl) criarEl.classList.add("is-hidden");
    if (input) input.value = cliente.nome;
}

function limparClienteSelecionado(preservarTexto = false) {
    const select = document.getElementById("clienteSelect");
    const selecionadoEl = document.getElementById("clienteSelecionado");
    const input = document.getElementById("clienteBusca");
    clienteSelecionadoId = null;
    if (select) select.innerHTML = "";
    if (selecionadoEl) {
        selecionadoEl.innerHTML = "";
        selecionadoEl.classList.add("is-hidden");
    }
    if (input && !preservarTexto) input.value = "";
}

function esconderResultadosClientes() {
    const resultadosEl = document.getElementById("clienteResultados");
    const criarEl = document.getElementById("clienteCriar");
    if (resultadosEl) {
        resultadosEl.innerHTML = "";
        resultadosEl.classList.add("is-hidden");
    }
    if (criarEl) criarEl.classList.add("is-hidden");
}
   
