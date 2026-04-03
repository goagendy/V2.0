function formatarMoeda(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function formatarMoedaInteira(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL",
        minimumFractionDigits: 0,
        maximumFractionDigits: 0
    });
}

function formatarData(data) {
    if (!data) return "";
    const [y, m, d] = data.split("-");
    return `${d}/${m}/${y}`;
}

function obterPeriodoMesAtual() {
    const hoje = new Date();
    const inicio = new Date(hoje.getFullYear(), hoje.getMonth(), 1);
    const fim = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0);
    const pad = (n) => String(n).padStart(2, "0");
    return {
        inicio: `${inicio.getFullYear()}-${pad(inicio.getMonth() + 1)}-${pad(inicio.getDate())}`,
        fim: `${fim.getFullYear()}-${pad(fim.getMonth() + 1)}-${pad(fim.getDate())}`,
        mesLabel: hoje.toLocaleDateString("pt-BR", { month: "long", year: "numeric" })
    };
}

function obterPeriodoUltimosDias(dias) {
    const hoje = new Date();
    const inicio = new Date();
    inicio.setDate(hoje.getDate() - (dias - 1));
    const pad = (n) => String(n).padStart(2, "0");
    return {
        inicio: `${inicio.getFullYear()}-${pad(inicio.getMonth() + 1)}-${pad(inicio.getDate())}`,
        fim: `${hoje.getFullYear()}-${pad(hoje.getMonth() + 1)}-${pad(hoje.getDate())}`,
        mesLabel: `Últimos ${dias} dias`
    };
}

function preencherDatasPadrao() {
    const inicioEl = document.getElementById("dataInicioSelect");
    const fimEl = document.getElementById("dataFimSelect");
    if (!inicioEl || !fimEl) return;

    const padrao = obterPeriodoMesAtual();
    if (!inicioEl.value) inicioEl.value = padrao.inicio;
    if (!fimEl.value) fimEl.value = padrao.fim;
}

function atualizarBarrasPagamentos(valores) {
    const total = (valores.pix || 0) + (valores.dinheiro || 0) + (valores.cartao || 0);
    const pct = (v) => total > 0 ? (v / total) * 100 : 0;
    document.getElementById("barPix").style.width = `${pct(valores.pix)}%`;
    document.getElementById("barDinheiro").style.width = `${pct(valores.dinheiro)}%`;
    document.getElementById("barCartao").style.width = `${pct(valores.cartao)}%`;
}

function obterProfissionalSelecionado() {
    const select = document.getElementById("profissionalSelect");
    return select ? select.value : "";
}

function exibirLoaderSistema() {
    const loader = document.getElementById("page-loader");
    if (loader) loader.classList.add("ativo");
    document.body?.classList.add("page-transitioning");
    document.body?.classList.add("dashboard-loading");
}

function ocultarLoaderSistema() {
    const loader = document.getElementById("page-loader");
    if (loader) loader.classList.remove("ativo");
    document.body?.classList.remove("page-transitioning");
    document.body?.classList.remove("dashboard-loading");
}

async function carregarResumo(periodo, profissionalId) {
    const profParam = profissionalId ? `&profissional_id=${profissionalId}` : "";
    const res = await fetch(`/api/relatorios/resumo?inicio=${periodo.inicio}&fim=${periodo.fim}${profParam}`);
    const data = await res.json();

    document.getElementById("kpiLucro").textContent = formatarMoeda(data.lucro);
    document.getElementById("kpiMes").textContent = periodo.mesLabel;
    document.getElementById("kpiAgendamentos").textContent = data.agendamentos || 0;
    document.getElementById("kpiAtendidos").textContent = data.atendidos || 0;
    document.getElementById("kpiClientes").textContent = data.clientes || 0;
    document.getElementById("kpiDespesas").textContent = formatarMoeda(data.despesas);
    document.getElementById("kpiComissoes").textContent = formatarMoeda(data.comissoes);

    const taxa = data.agendamentos > 0
        ? Math.round((data.atendidos / data.agendamentos) * 100)
        : 0;
    document.getElementById("kpiTaxa").textContent = `${taxa}%`;

    document.getElementById("pagPix").textContent = formatarMoeda(data.pix);
    document.getElementById("pagDinheiro").textContent = formatarMoeda(data.dinheiro);
    document.getElementById("pagCartao").textContent = formatarMoeda(data.cartao);
    const cardCartaoAvista = document.getElementById("pagCartaoAvista");
    const cardCartaoParcelado = document.getElementById("pagCartaoParcelado");
    if (cardCartaoAvista) cardCartaoAvista.textContent = formatarMoeda(data.cartao_avista);
    if (cardCartaoParcelado) cardCartaoParcelado.textContent = formatarMoeda(data.cartao_parcelado);
    atualizarBarrasPagamentos(data);
}

async function carregarComissoesProfissionais(periodo, profissionalId) {
    const profParam = profissionalId ? `&profissional_id=${profissionalId}` : "";
    const res = await fetch(`/api/relatorios/comissoes-profissionais?inicio=${periodo.inicio}&fim=${periodo.fim}${profParam}`);
    const data = await res.json();
    const container = document.getElementById("listaComissoesProfissionais");
    if (!container) return;
    container.innerHTML = "";

    if (!data.comissoes || data.comissoes.length === 0) {
        container.innerHTML = `<div class="vazio">Nenhuma comissão encontrada.</div>`;
        return;
    }

    data.comissoes.forEach(item => {
        const linha = document.createElement("div");
        linha.className = "lista-item";
        linha.innerHTML = `
            <div>
                <strong>${item.profissional}</strong><br>
                <small>${item.quantidade} atendimentos</small>
            </div>
            <strong>${formatarMoeda(item.total)}</strong>
        `;
        container.appendChild(linha);
    });
}

async function carregarServicos() {
    const res = await fetch("/api/servicos");
    const data = await res.json();
    const container = document.getElementById("listaServicos");
    container.innerHTML = "";

    if (!data.servicos || data.servicos.length === 0) {
        container.innerHTML = `<div class="vazio">Nenhum serviço cadastrado.</div>`;
        return;
    }

    data.servicos.forEach(s => {
        const item = document.createElement("div");
        item.className = "lista-item";
        item.innerHTML = `
            <div>
                <strong>${s.nome}</strong><br>
                <small>Duração: ${s.duracao} min</small>
            </div>
            <strong>${formatarMoeda(s.valor)}</strong>
        `;
        container.appendChild(item);
    });
}

async function carregarProfissionais() {
    const res = await fetch("/api/profissionais");
    const data = await res.json();
    const container = document.getElementById("listaProfissionais");
    container.innerHTML = "";

    if (!data.profissionais || data.profissionais.length === 0) {
        container.innerHTML = `<div class="vazio">Nenhum profissional cadastrado.</div>`;
        return;
    }

    data.profissionais.forEach(p => {
        const item = document.createElement("div");
        item.className = "lista-item";
        const fotoHtml = p.foto
            ? `<img src="/static/uploads/profissionais/${p.foto}" alt="${p.nome}">`
            : `<i class="fa-solid fa-user"></i>`;

        item.innerHTML = `
            <div class="prof-avatar">${fotoHtml}</div>
            <div style="flex:1;">
                <strong>${p.nome}</strong>
            </div>
        `;
        container.appendChild(item);
    });
}

async function carregarProfissionaisFiltro() {
    await carregarProfissionais();
    const res = await fetch("/api/profissionais");
    const data = await res.json();
    const select = document.getElementById("profissionalSelect");
    if (!select) return;

    select.innerHTML = `<option value="">Todos</option>`;
    data.profissionais.forEach(p => {
        const opt = document.createElement("option");
        opt.value = p.id;
        opt.textContent = p.nome;
        select.appendChild(opt);
    });
}

async function carregarTopServicos(periodo, profissionalId) {
    const profParam = profissionalId ? `&profissional_id=${profissionalId}` : "";
    const res = await fetch(`/api/relatorios/servicos?inicio=${periodo.inicio}&fim=${periodo.fim}${profParam}`);
    const data = await res.json();
    const container = document.getElementById("listaTopServicos");
    const categoriaTopEl = document.getElementById("kpiCategoriaTop");
    const categoriaTopSubEl = document.getElementById("kpiCategoriaTopSub");
    container.innerHTML = "";

    if (!data.servicos || data.servicos.length === 0) {
        container.innerHTML = `<div class="vazio">Sem dados de atendimentos.</div>`;
        if (categoriaTopEl) categoriaTopEl.textContent = "-";
        if (categoriaTopSubEl) categoriaTopSubEl.textContent = "Sem vendas no período";
        return;
    }

    const mapaCategorias = {};
    data.servicos.forEach((s) => {
        const nomeCategoria = (s.categoria || "Sem categoria").trim() || "Sem categoria";
        const quantidade = Number(s.quantidade || 0);
        const total = Number(s.total || 0);
        if (!mapaCategorias[nomeCategoria]) {
            mapaCategorias[nomeCategoria] = { quantidade: 0, total: 0 };
        }
        mapaCategorias[nomeCategoria].quantidade += quantidade;
        mapaCategorias[nomeCategoria].total += total;
    });

    let categoriaLider = "-";
    let categoriaQtd = 0;
    let categoriaTotal = 0;
    Object.entries(mapaCategorias).forEach(([nome, dados]) => {
        if (dados.quantidade > categoriaQtd) {
            categoriaQtd = dados.quantidade;
            categoriaLider = nome;
            categoriaTotal = dados.total;
        }
    });
    if (categoriaTopEl) categoriaTopEl.textContent = categoriaLider;
    if (categoriaTopSubEl) categoriaTopSubEl.textContent = `${categoriaQtd} atendimentos • ${formatarMoeda(categoriaTotal)}`;

    data.servicos.slice(0, 6).forEach((s, index) => {
        const item = document.createElement("div");
        item.className = "lista-item";
        item.innerHTML = `
            <div>
                <strong>${index + 1}. ${s.nome}</strong><br>
                <small>${s.quantidade} atendimentos</small>
            </div>
            <strong>${formatarMoeda(s.total)}</strong>
        `;
        container.appendChild(item);
    });
}

async function carregarUltimosAgendamentos(periodo, profissionalId) {
    const profParam = profissionalId ? `&profissional_id=${profissionalId}` : "";
    const res = await fetch(`/api/relatorios/agendamentos?inicio=${periodo.inicio}&fim=${periodo.fim}${profParam}`);
    const data = await res.json();
    const container = document.getElementById("listaAgendamentos");
    container.innerHTML = "";

    if (!data.dados || data.dados.length === 0) {
        container.innerHTML = `<div class="vazio">Nenhum agendamento encontrado.</div>`;
        return;
    }

    const ordenado = data.dados.sort((a, b) => {
        const da = `${a.data} ${a.hora_inicio}`;
        const db = `${b.data} ${b.hora_inicio}`;
        return db.localeCompare(da);
    });

    ordenado.slice(0, 6).forEach(a => {
        const pagamentoTexto = a.pagamento_label || a.pagamento || "Sem pagamento";
        const item = document.createElement("div");
        item.className = "lista-item";
        item.innerHTML = `
            <div>
                <strong>${a.cliente}</strong><br>
                <small>${a.servico} - ${formatarData(a.data)} ${a.hora_inicio} - ${pagamentoTexto}</small>
            </div>
            <span class="badge-status">${a.status}</span>
        `;
        container.appendChild(item);
    });
}

async function carregarGrafico(periodo, profissionalId) {
    const profParam = profissionalId ? `&profissional_id=${profissionalId}` : "";
    const res = await fetch(`/api/relatorios/faturamento-dia?inicio=${periodo.inicio}&fim=${periodo.fim}${profParam}`);
    const data = await res.json();
    const container = document.getElementById("graficoAgendamentos");
    container.innerHTML = "";

    if (!data.dados || data.dados.length === 0) {
        container.innerHTML = `<div class="vazio">Sem dados no período.</div>`;
        return;
    }

    const mapa = {};
    data.dados.forEach(a => {
        mapa[a.data] = Number(a.total || 0);
    });

    const datas = Object.keys(mapa).sort();
    const valores = Object.values(mapa);
    const max = Math.max(...valores, 1);

    datas.forEach(d => {
        const valor = mapa[d];
        const linha = document.createElement("div");
        linha.className = "grafico-barra-horizontal";
        linha.innerHTML = `
            <span class="grafico-dia">${formatarData(d)}</span>
            <div class="grafico-trilho">
                <div class="grafico-preenchimento" style="width:${(valor / max) * 100}%"></div>
            </div>
            <span class="grafico-valor">${formatarMoedaInteira(valor)}</span>
        `;
        linha.title = `${formatarData(d)}: ${formatarMoeda(valor)}`;
        container.appendChild(linha);
    });
}

function obterPeriodoSelecionado() {
    const inicioEl = document.getElementById("dataInicioSelect");
    const fimEl = document.getElementById("dataFimSelect");

    let inicio = inicioEl ? inicioEl.value : "";
    let fim = fimEl ? fimEl.value : "";

    if (!inicio || !fim) {
        const padrao = obterPeriodoMesAtual();
        if (!inicio) inicio = padrao.inicio;
        if (!fim) fim = padrao.fim;
        if (inicioEl && !inicioEl.value) inicioEl.value = inicio;
        if (fimEl && !fimEl.value) fimEl.value = fim;
    }

    if (inicio > fim) {
        const troca = inicio;
        inicio = fim;
        fim = troca;
        if (inicioEl) inicioEl.value = inicio;
        if (fimEl) fimEl.value = fim;
    }

    return {
        inicio,
        fim,
        mesLabel: `${formatarData(inicio)} a ${formatarData(fim)}`
    };
}

async function carregarDashboard() {
    const btnAplicar = document.getElementById("btnAplicarPeriodo");
    if (btnAplicar?.dataset.loading === "1") return;
    const inicioCarregamento = Date.now();
    const tempoMinimoLoaderMs = 1200;

    if (btnAplicar) {
        btnAplicar.dataset.loading = "1";
        btnAplicar.disabled = true;
        btnAplicar.textContent = "Carregando...";
    }
    exibirLoaderSistema();

    try {
        const periodo = obterPeriodoSelecionado();
        const profissionalId = obterProfissionalSelecionado();
        document.getElementById("periodoAtivo").textContent = periodo.mesLabel;
        await carregarResumo(periodo, profissionalId);
        await carregarComissoesProfissionais(periodo, profissionalId);
        await carregarTopServicos(periodo, profissionalId);
        await carregarUltimosAgendamentos(periodo, profissionalId);
        await carregarGrafico(periodo, profissionalId);
    } finally {
        const decorrido = Date.now() - inicioCarregamento;
        if (decorrido < tempoMinimoLoaderMs) {
            await new Promise((resolve) => setTimeout(resolve, tempoMinimoLoaderMs - decorrido));
        }
        ocultarLoaderSistema();
        if (btnAplicar) {
            btnAplicar.disabled = false;
            btnAplicar.textContent = "Aplicar";
            btnAplicar.dataset.loading = "0";
        }
    }
}

document.addEventListener("DOMContentLoaded", () => {
    preencherDatasPadrao();
    carregarServicos();
    carregarProfissionaisFiltro();
    carregarDashboard();

    const btnAplicar = document.getElementById("btnAplicarPeriodo");
    btnAplicar?.addEventListener("click", () => carregarDashboard());
});
