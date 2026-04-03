(function () {
    const page = document.body;
    if (!page || !page.classList.contains("sales-hub-page")) {
        return;
    }

    const refs = {
        board: document.getElementById("salesBoard"),
        tableBody: document.getElementById("salesTableBody"),
        leaderboard: document.getElementById("salesLeaderboard"),
        btnNovaVenda: document.getElementById("btnNovaVenda"),
        btnRefresh: document.getElementById("salesRefreshBtn"),
        filterSeller: document.getElementById("salesFilterSeller"),
        filterStatus: document.getElementById("salesFilterStatus"),
        filterPeriod: document.getElementById("salesFilterPeriod"),
        summaryOpen: document.getElementById("salesSummaryOpen"),
        summaryValue: document.getElementById("salesSummaryValue"),
        summaryClosed: document.getElementById("salesSummaryClosed"),
        summaryTicket: document.getElementById("salesSummaryTicket"),
        modal: document.getElementById("salesModal"),
        modalTitle: document.getElementById("salesModalTitle"),
        form: document.getElementById("salesForm"),
        inputId: document.getElementById("salesId"),
        inputCliente: document.getElementById("salesClienteNome"),
        inputServico: document.getElementById("salesServicoNome"),
        inputValor: document.getElementById("salesValor"),
        inputVendedor: document.getElementById("salesVendedorId"),
        inputEtapa: document.getElementById("salesEtapa"),
        inputStatus: document.getElementById("salesStatus"),
        inputOrigem: document.getElementById("salesOrigem"),
        inputDataVenda: document.getElementById("salesDataVenda"),
        inputObservacoes: document.getElementById("salesObservacoes"),
        submitBtn: document.getElementById("salesSubmitBtn"),
    };

    if (!refs.board || !refs.tableBody || !refs.form || !refs.modal) {
        return;
    }

    const stageOptions = Array.from(refs.inputEtapa.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const stageLabels = Object.fromEntries(stageOptions.map((item) => [item.key, item.label]));

    const statusOptions = Array.from(refs.inputStatus.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const statusLabels = Object.fromEntries(statusOptions.map((item) => [item.key, item.label]));

    const originOptions = Array.from(refs.inputOrigem.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const originLabels = Object.fromEntries(originOptions.map((item) => [item.key, item.label]));

    const stageByStatus = {
        lead: "entrada_leads",
        em_contato: "qualificacao",
        proposta_enviada: "proposta",
        fechado: "fechamento",
        perdido: "fechamento",
    };

    const defaultSellerId = String(page.dataset.salesDefaultSeller || "").trim();
    const salesToday = (page.dataset.salesToday || "").trim() || new Date().toISOString().slice(0, 10);
    const moneyFormatter = new Intl.NumberFormat("pt-BR", {
        style: "currency",
        currency: "BRL",
    });
    let planPriceMap = new Map();
    try {
        const planPricesRaw = page.dataset.salesPlanPrices || "[]";
        const planPrices = JSON.parse(planPricesRaw);
        planPriceMap = new Map(
            (Array.isArray(planPrices) ? planPrices : []).map((item) => [
                normalizarTexto(item?.nome),
                Number(item?.preco || 0),
            ]),
        );
    } catch (error) {
        planPriceMap = new Map();
    }

    const state = {
        sales: [],
        summary: {},
        leaderboard: [],
        salesMap: new Map(),
        draggingSaleId: 0,
        suppressBoardClickUntil: 0,
        isLoading: false,
        isSaving: false,
    };

    function showMessage(message, type = "info", duration = 3400) {
        if (typeof window.showToast === "function") {
            window.showToast(message, type, duration);
            return;
        }
        window.alert(message);
    }

    function escapeHtml(value) {
        return String(value || "").replace(/[&<>"']/g, (char) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            "\"": "&quot;",
            "'": "&#39;",
        })[char] || char);
    }

    function normalizarTexto(value) {
        return String(value || "")
            .trim()
            .toLowerCase()
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .replace(/\s+/g, " ");
    }

    function formatMoney(value) {
        return moneyFormatter.format(Number(value || 0));
    }

    function normalizarVenda(venda) {
        const valor = Number(venda?.valor || 0);
        return {
            id: Number(venda?.id || 0),
            cliente_nome: String(venda?.cliente_nome || "Cliente não informado"),
            servico_nome: String(venda?.servico_nome || "Serviço não informado"),
            valor,
            valor_fmt: venda?.valor_fmt || formatMoney(valor),
            vendedor_id: Number(venda?.vendedor_id || 0),
            vendedor_nome: String(venda?.vendedor_nome || "Sem responsável"),
            etapa: String(venda?.etapa || "entrada_leads"),
            etapa_label: venda?.etapa_label || stageLabels[venda?.etapa] || "Entrada de leads",
            status: String(venda?.status || "lead"),
            status_label: venda?.status_label || statusLabels[venda?.status] || "Lead",
            origem: String(venda?.origem || "outro"),
            origem_label: venda?.origem_label || originLabels[venda?.origem] || "Outro",
            observacoes: String(venda?.observacoes || ""),
            data_venda: String(venda?.data_venda || ""),
            data_venda_fmt: String(venda?.data_venda_fmt || "-"),
        };
    }

    function requestJson(url, options = {}) {
        return fetch(url, {
            headers: {
                Accept: "application/json",
                ...(options.headers || {}),
            },
            ...options,
        }).then(async (response) => {
            const json = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(json?.erro || "Não foi possível concluir a operação.");
            }
            return json;
        });
    }

    function getFilters() {
        return {
            vendedor_id: (refs.filterSeller?.value || "").trim(),
            status: (refs.filterStatus?.value || "todos").trim() || "todos",
            periodo: (refs.filterPeriod?.value || "30d").trim() || "30d",
        };
    }

    function setSummaryLoading() {
        if (refs.summaryOpen) refs.summaryOpen.textContent = "--";
        if (refs.summaryValue) refs.summaryValue.textContent = "--";
        if (refs.summaryClosed) refs.summaryClosed.textContent = "--";
        if (refs.summaryTicket) refs.summaryTicket.textContent = "--";
    }

    function setBoardLoading() {
        refs.board.innerHTML = stageOptions.map((stage) => `
            <article class="sales-column" data-stage="${escapeHtml(stage.key)}">
                <header class="sales-column__head">
                    <strong>${escapeHtml(stage.label)}</strong>
                    <div class="sales-column__meta">
                        <span>Carregando</span>
                        <span>...</span>
                    </div>
                </header>
                <div class="sales-column__body">
                    <div class="sales-column__empty">
                        <strong>Atualizando pipeline</strong>
                        <p>Aguarde enquanto as vendas são carregadas.</p>
                    </div>
                </div>
            </article>
        `).join("");
    }

    function setTableLoading() {
        refs.tableBody.innerHTML = `
            <tr>
                <td colspan="8" class="sales-table__empty">Carregando vendas...</td>
            </tr>
        `;
    }

    function setLeaderboardLoading() {
        refs.leaderboard.innerHTML = `
            <div class="sales-empty-card">
                <strong>Atualizando equipe</strong>
                <p>Os dados comerciais estao sendo carregados.</p>
            </div>
        `;
    }

    function renderLoadingState() {
        setSummaryLoading();
        setBoardLoading();
        setTableLoading();
        setLeaderboardLoading();
    }

    function renderSummary() {
        const summary = state.summary || {};
        if (refs.summaryOpen) refs.summaryOpen.textContent = String(summary.total_pipeline ?? 0);
        if (refs.summaryValue) refs.summaryValue.textContent = summary.valor_pipeline_fmt || formatMoney(0);
        if (refs.summaryClosed) refs.summaryClosed.textContent = String(summary.fechadas_mes ?? 0);
        if (refs.summaryTicket) refs.summaryTicket.textContent = summary.ticket_medio_fmt || formatMoney(0);
    }

    function buildPipeline() {
        return stageOptions.map((stage) => {
            const sales = state.sales.filter((sale) => sale.etapa === stage.key);
            const totalValue = sales.reduce((acc, sale) => acc + Number(sale.valor || 0), 0);
            return {
                ...stage,
                count: sales.length,
                totalValue,
                totalValueFmt: formatMoney(totalValue),
                sales,
            };
        });
    }

    function renderBoard() {
        const pipeline = buildPipeline();
        refs.board.innerHTML = pipeline.map((column) => `
            <article class="sales-column" data-stage="${escapeHtml(column.key)}">
                <header class="sales-column__head">
                    <strong>${escapeHtml(column.label)}</strong>
                    <div class="sales-column__meta">
                        <span>${column.count} ${column.count === 1 ? "venda" : "vendas"}</span>
                        <span>${escapeHtml(column.totalValueFmt)}</span>
                    </div>
                </header>
                <div class="sales-column__body" data-stage-drop="${escapeHtml(column.key)}">
                    ${column.sales.length ? column.sales.map((sale) => renderDealCard(sale)).join("") : `
                        <div class="sales-column__empty">
                            <strong>Nada nesta etapa</strong>
                            <p>Use Nova Venda ou arraste uma negociação para cá.</p>
                        </div>
                    `}
                </div>
            </article>
        `).join("");
    }

    function renderDealCard(sale) {
        const observacoes = sale.observacoes
            ? `<p class="sales-deal-card__obs">${escapeHtml(truncarTexto(sale.observacoes, 120))}</p>`
            : "";

        return `
            <article class="sales-deal-card" draggable="true" data-sale-id="${sale.id}">
                <div class="sales-deal-card__top">
                    <div class="sales-deal-card__top-copy">
                        <strong>${escapeHtml(sale.cliente_nome)}</strong>
                        <span class="sales-deal-card__service">${escapeHtml(sale.servico_nome)}</span>
                    </div>
                    <button type="button" class="sales-card-icon-btn" data-sales-edit-id="${sale.id}" aria-label="Editar venda">
                        <i class="fa-solid fa-pen"></i>
                    </button>
                </div>
                <div class="sales-deal-card__meta">
                    <span class="sales-deal-card__seller">
                        <i class="fa-solid fa-user-tie"></i>
                        ${escapeHtml(sale.vendedor_nome)}
                    </span>
                    <span class="sales-deal-card__origin">${escapeHtml(sale.origem_label)}</span>
                </div>
                ${observacoes}
                <div class="sales-deal-card__footer">
                    <span class="sales-status-badge status-${escapeHtml(sale.status)}">${escapeHtml(sale.status_label)}</span>
                    <span class="sales-deal-card__value">${escapeHtml(sale.valor_fmt)}</span>
                </div>
                <div class="sales-deal-card__meta sales-deal-card__meta--bottom">
                    <span class="sales-deal-card__date">${escapeHtml(sale.data_venda_fmt)}</span>
                    <span class="sales-deal-card__stage">${escapeHtml(sale.etapa_label)}</span>
                </div>
            </article>
        `;
    }

    function renderTable() {
        if (!state.sales.length) {
            refs.tableBody.innerHTML = `
                <tr>
                    <td colspan="8" class="sales-table__empty">Nenhuma venda encontrada para os filtros selecionados.</td>
                </tr>
            `;
            return;
        }

        refs.tableBody.innerHTML = state.sales.map((sale) => `
            <tr>
                <td>
                    <div class="sales-table__main">
                        <strong>${escapeHtml(sale.cliente_nome)}</strong>
                        <span class="sales-table__sub">Origem: ${escapeHtml(sale.origem_label)}</span>
                    </div>
                </td>
                <td>${escapeHtml(sale.vendedor_nome)}</td>
                <td>
                    <div class="sales-table__main">
                        <strong>${escapeHtml(sale.servico_nome)}</strong>
                        <span class="sales-table__sub">${escapeHtml(sale.etapa_label)}</span>
                    </div>
                </td>
                <td>${escapeHtml(sale.valor_fmt)}</td>
                <td><span class="sales-status-badge status-${escapeHtml(sale.status)}">${escapeHtml(sale.status_label)}</span></td>
                <td>${escapeHtml(sale.data_venda_fmt)}</td>
                <td>${escapeHtml(sale.etapa_label)}</td>
                <td>
                    <button type="button" class="sales-table__action" data-sales-edit-id="${sale.id}">
                        <i class="fa-solid fa-pen"></i>
                        Editar
                    </button>
                </td>
            </tr>
        `).join("");
    }

    function renderLeaderboard() {
        if (!state.leaderboard.length) {
            refs.leaderboard.innerHTML = `
                <div class="sales-empty-card">
                    <strong>Sem performance ainda</strong>
                    <p>O ranking aparece assim que as vendas forem registradas.</p>
                </div>
            `;
            return;
        }

        refs.leaderboard.innerHTML = state.leaderboard.map((item, index) => `
            <article class="sales-leaderboard-card">
                <div class="sales-leaderboard-card__top">
                    <div>
                        <strong>${escapeHtml(item.vendedor_nome || "Sem responsável")}</strong>
                        <small>${Number(item.total || 0)} oportunidades - ${Number(item.fechadas || 0)} fechadas</small>
                    </div>
                    <span class="sales-leaderboard-card__badge">#${index + 1}</span>
                </div>
                <div class="sales-leaderboard-card__bottom">
                    <span>${escapeHtml(item.valor_total_fmt || formatMoney(item.valor_total || 0))}</span>
                    <span>${Number(item.conversao_pct || 0).toFixed(1)}% conversão</span>
                </div>
            </article>
        `).join("");
    }

    function renderAll() {
        renderSummary();
        renderBoard();
        renderTable();
        renderLeaderboard();
    }

    function truncarTexto(texto, limite) {
        const txt = String(texto || "").trim();
        if (txt.length <= limite) {
            return txt;
        }
        return `${txt.slice(0, Math.max(0, limite - 1)).trimEnd()}...`;
    }

    function abrirModal(vendaId) {
        const venda = vendaId ? state.salesMap.get(Number(vendaId)) : null;
        refs.form.reset();
        refs.inputId.value = venda ? String(venda.id) : "";
        refs.inputCliente.value = venda ? venda.cliente_nome : "";
        refs.inputServico.value = venda ? venda.servico_nome : "";
        refs.inputValor.value = venda ? String(Number(venda.valor || 0).toFixed(2)) : "";
        refs.inputVendedor.value = venda ? String(venda.vendedor_id || "") : "";
        refs.inputEtapa.value = venda ? venda.etapa : "entrada_leads";
        refs.inputStatus.value = venda ? venda.status : "lead";
        refs.inputOrigem.value = venda ? venda.origem : "outro";
        refs.inputDataVenda.value = venda ? venda.data_venda : salesToday;
        refs.inputObservacoes.value = venda ? venda.observacoes : "";

        if (!venda && defaultSellerId && Array.from(refs.inputVendedor.options).some((option) => option.value === defaultSellerId)) {
            refs.inputVendedor.value = defaultSellerId;
        }

        refs.modalTitle.textContent = venda ? "Editar Venda" : "Nova Venda";
        refs.submitBtn.innerHTML = venda
            ? '<i class="fa-solid fa-floppy-disk"></i> Salvar alterações'
            : '<i class="fa-solid fa-floppy-disk"></i> Salvar venda';

        refs.modal.classList.add("is-open");
        refs.modal.setAttribute("aria-hidden", "false");

        window.requestAnimationFrame(() => {
            refs.inputCliente.focus();
            refs.inputCliente.select();
        });
    }

    function aplicarValorPlanoSeExistir() {
        if (!refs.inputServico || !refs.inputValor || !planPriceMap.size) {
            return;
        }
        const chave = normalizarTexto(refs.inputServico.value);
        if (!chave) {
            return;
        }
        if (planPriceMap.has(chave)) {
            const preco = Number(planPriceMap.get(chave) || 0);
            if (preco > 0) {
                refs.inputValor.value = preco.toFixed(2);
            }
        }
    }

    function fecharModal() {
        refs.modal.classList.remove("is-open");
        refs.modal.setAttribute("aria-hidden", "true");
        refs.form.reset();
        refs.inputId.value = "";
        refs.submitBtn.disabled = false;
    }

    function montarPayloadFormulario() {
        return {
            cliente_nome: refs.inputCliente.value.trim(),
            servico_nome: refs.inputServico.value.trim(),
            valor: refs.inputValor.value,
            vendedor_id: refs.inputVendedor.value,
            etapa: refs.inputEtapa.value,
            status: refs.inputStatus.value,
            origem: refs.inputOrigem.value,
            data_venda: refs.inputDataVenda.value,
            observacoes: refs.inputObservacoes.value.trim(),
        };
    }

    async function carregarVendas(options = {}) {
        const silent = options.silent === true;
        if (!silent) {
            renderLoadingState();
        }
        state.isLoading = true;

        const filters = getFilters();
        const params = new URLSearchParams();
        if (filters.vendedor_id) params.set("vendedor_id", filters.vendedor_id);
        params.set("status", filters.status || "todos");
        params.set("periodo", filters.periodo || "30d");

        try {
            const data = await requestJson(`/api/admin/vendas?${params.toString()}`);
            state.sales = Array.isArray(data.sales) ? data.sales.map(normalizarVenda) : [];
            state.summary = data.summary || {};
            state.leaderboard = Array.isArray(data.leaderboard) ? data.leaderboard : [];
            state.salesMap = new Map(state.sales.map((sale) => [sale.id, sale]));
            renderAll();
        } catch (error) {
            if (!silent) {
                refs.board.innerHTML = `
                    <div class="sales-empty-card">
                        <strong>Erro ao carregar vendas</strong>
                        <p>${escapeHtml(error.message || "Tente novamente em instantes.")}</p>
                    </div>
                `;
                refs.tableBody.innerHTML = `
                    <tr>
                        <td colspan="8" class="sales-table__empty">Não foi possível carregar as vendas.</td>
                    </tr>
                `;
                refs.leaderboard.innerHTML = `
                    <div class="sales-empty-card">
                        <strong>Equipe indisponível</strong>
                        <p>Tente atualizar novamente.</p>
                    </div>
                `;
            }
            showMessage(error.message || "Não foi possível carregar as vendas.", "error");
        } finally {
            state.isLoading = false;
        }
    }

    async function salvarFormulario(event) {
        event.preventDefault();
        if (state.isSaving) {
            return;
        }
        if (typeof refs.form.reportValidity === "function" && !refs.form.reportValidity()) {
            return;
        }

        const payload = montarPayloadFormulario();
        const vendaId = Number(refs.inputId.value || 0);
        const isEdicao = vendaId > 0;

        refs.submitBtn.disabled = true;
        state.isSaving = true;

        try {
            await requestJson(isEdicao ? `/api/admin/vendas/${vendaId}` : "/api/admin/vendas", {
                method: isEdicao ? "PUT" : "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(payload),
            });

            fecharModal();
            await carregarVendas({ silent: true });
            showMessage(isEdicao ? "Venda atualizada com sucesso." : "Venda registrada com sucesso.", "success");
        } catch (error) {
            showMessage(error.message || "Não foi possível salvar a venda.", "error");
        } finally {
            refs.submitBtn.disabled = false;
            state.isSaving = false;
        }
    }

    async function moverVendaDeEtapa(vendaId, novaEtapa) {
        const sale = state.salesMap.get(Number(vendaId));
        if (!sale || !novaEtapa || sale.etapa === novaEtapa) {
            return;
        }

        const etapaAnterior = sale.etapa;
        const labelAnterior = sale.etapa_label;
        sale.etapa = novaEtapa;
        sale.etapa_label = stageLabels[novaEtapa] || novaEtapa;
        renderBoard();
        renderTable();

        try {
            await requestJson(`/api/admin/vendas/${sale.id}/etapa`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({ etapa: novaEtapa }),
            });
            showMessage("Etapa atualizada.", "success", 1800);
        } catch (error) {
            sale.etapa = etapaAnterior;
            sale.etapa_label = labelAnterior;
            renderBoard();
            renderTable();
            showMessage(error.message || "Não foi possível mover a venda.", "error");
        }
    }

    function limparDropTargets() {
        refs.board.querySelectorAll(".sales-column.is-drop-target").forEach((column) => {
            column.classList.remove("is-drop-target");
        });
    }

    function handleBoardClick(event) {
        const editTrigger = event.target.closest("[data-sales-edit-id]");
        if (editTrigger) {
            const saleId = Number(editTrigger.getAttribute("data-sales-edit-id") || 0);
            if (saleId) {
                abrirModal(saleId);
            }
            return;
        }

        if (Date.now() < state.suppressBoardClickUntil) {
            return;
        }
    }

    function handleDragStart(event) {
        const card = event.target.closest(".sales-deal-card");
        if (!card) {
            return;
        }

        const saleId = Number(card.getAttribute("data-sale-id") || 0);
        if (!saleId) {
            return;
        }

        state.draggingSaleId = saleId;
        card.classList.add("is-dragging");
        if (event.dataTransfer) {
            event.dataTransfer.effectAllowed = "move";
            event.dataTransfer.setData("text/plain", String(saleId));
        }
    }

    function handleDragEnd() {
        state.draggingSaleId = 0;
        state.suppressBoardClickUntil = Date.now() + 120;
        refs.board.querySelectorAll(".sales-deal-card.is-dragging").forEach((card) => {
            card.classList.remove("is-dragging");
        });
        limparDropTargets();
    }

    function handleDragEnter(event) {
        const body = event.target.closest(".sales-column__body");
        if (!body) {
            return;
        }
        event.preventDefault();
        limparDropTargets();
        body.closest(".sales-column")?.classList.add("is-drop-target");
    }

    function handleDragOver(event) {
        const body = event.target.closest(".sales-column__body");
        if (!body) {
            return;
        }
        event.preventDefault();
        if (event.dataTransfer) {
            event.dataTransfer.dropEffect = "move";
        }
    }

    async function handleDrop(event) {
        const body = event.target.closest(".sales-column__body");
        if (!body) {
            return;
        }

        event.preventDefault();
        const saleId = state.draggingSaleId || Number(event.dataTransfer?.getData("text/plain") || 0);
        const novaEtapa = body.getAttribute("data-stage-drop") || "";
        limparDropTargets();
        if (!saleId || !novaEtapa) {
            return;
        }
        await moverVendaDeEtapa(saleId, novaEtapa);
    }

    function handleGlobalClicks(event) {
        const closeTrigger = event.target.closest("[data-sales-modal-close='1']");
        if (closeTrigger) {
            fecharModal();
        }
    }

    function handleGlobalKeydown(event) {
        if (event.key === "Escape" && refs.modal.classList.contains("is-open")) {
            fecharModal();
        }
    }

    function syncStageByStatus() {
        const nextStage = stageByStatus[refs.inputStatus.value];
        if (nextStage) {
            refs.inputEtapa.value = nextStage;
        }
    }

    function bindEvents() {
        refs.btnNovaVenda?.addEventListener("click", () => abrirModal());
        refs.btnRefresh?.addEventListener("click", () => carregarVendas());
        refs.filterSeller?.addEventListener("change", () => carregarVendas({ silent: true }));
        refs.filterStatus?.addEventListener("change", () => carregarVendas({ silent: true }));
        refs.filterPeriod?.addEventListener("change", () => carregarVendas({ silent: true }));
        refs.form.addEventListener("submit", salvarFormulario);
        refs.inputStatus.addEventListener("change", syncStageByStatus);
        refs.inputServico.addEventListener("change", aplicarValorPlanoSeExistir);
        refs.inputServico.addEventListener("blur", aplicarValorPlanoSeExistir);

        refs.board.addEventListener("click", handleBoardClick);
        refs.board.addEventListener("dragstart", handleDragStart);
        refs.board.addEventListener("dragend", handleDragEnd);
        refs.board.addEventListener("dragenter", handleDragEnter);
        refs.board.addEventListener("dragover", handleDragOver);
        refs.board.addEventListener("drop", handleDrop);

        refs.tableBody.addEventListener("click", (event) => {
            const editTrigger = event.target.closest("[data-sales-edit-id]");
            if (!editTrigger) {
                return;
            }
            const saleId = Number(editTrigger.getAttribute("data-sales-edit-id") || 0);
            if (saleId) {
                abrirModal(saleId);
            }
        });

        document.addEventListener("click", handleGlobalClicks);
        document.addEventListener("keydown", handleGlobalKeydown);
    }

    bindEvents();
    carregarVendas();
})();
