(function () {
    const page = document.body;
    if (!page || !page.classList.contains("dev-hub-page")) {
        return;
    }

    const refs = {
        board: document.getElementById("devBoard"),
        tableBody: document.getElementById("devTableBody"),
        logList: document.getElementById("devLogList"),
        btnRefresh: document.getElementById("devRefreshBtn"),
        btnNewType: Array.from(document.querySelectorAll("[data-dev-new-type]")),
        filterSearch: document.getElementById("devFilterSearch"),
        filterResponsible: document.getElementById("devFilterResponsible"),
        filterPriority: document.getElementById("devFilterPriority"),
        filterType: document.getElementById("devFilterType"),
        filterStatus: document.getElementById("devFilterStatus"),
        summaryBacklog: document.getElementById("devSummaryBacklog"),
        summaryCritical: document.getElementById("devSummaryCritical"),
        summaryInProgress: document.getElementById("devSummaryInProgress"),
        summaryDone: document.getElementById("devSummaryDone"),
        modal: document.getElementById("devModal"),
        modalTitle: document.getElementById("devModalTitle"),
        form: document.getElementById("devForm"),
        inputId: document.getElementById("devItemId"),
        inputTitulo: document.getElementById("devTitulo"),
        inputDescricao: document.getElementById("devDescricao"),
        inputTipo: document.getElementById("devTipo"),
        inputPrioridade: document.getElementById("devPrioridade"),
        inputResponsavel: document.getElementById("devResponsavel"),
        inputStatus: document.getElementById("devStatus"),
        inputOrigem: document.getElementById("devOrigem"),
        inputPagina: document.getElementById("devPaginaAfetada"),
        inputPrazo: document.getElementById("devPrazo"),
        inputTags: document.getElementById("devTags"),
        submitBtn: document.getElementById("devSubmitBtn"),
    };

    if (!refs.board || !refs.tableBody || !refs.form || !refs.modal) {
        return;
    }

    const typeOptions = Array.from(refs.inputTipo.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const typeLabels = Object.fromEntries(typeOptions.map((item) => [item.key, item.label]));

    const statusOptions = Array.from(refs.inputStatus.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const statusLabels = Object.fromEntries(statusOptions.map((item) => [item.key, item.label]));

    const priorityOptions = Array.from(refs.inputPrioridade.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const priorityLabels = Object.fromEntries(priorityOptions.map((item) => [item.key, item.label]));

    const originOptions = Array.from(refs.inputOrigem.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const originLabels = Object.fromEntries(originOptions.map((item) => [item.key, item.label]));

    const pageOptions = Array.from(refs.inputPagina.options || []).map((option) => ({
        key: option.value,
        label: (option.textContent || option.value || "").trim(),
    }));
    const pageLabels = Object.fromEntries(pageOptions.map((item) => [item.key, item.label]));

    const defaultResponsibleId = String(page.dataset.devDefaultResponsavel || "").trim();
    const typeActionLabels = {
        bug: "Novo Bug",
        tarefa: "Nova Tarefa",
        melhoria: "Nova Melhoria",
        integracao: "Nova Integracao",
        deploy: "Novo Deploy",
    };
    const statusHelpers = {
        backlog: "Entrada do fluxo",
        em_analise: "Triagem tecnica",
        em_desenvolvimento: "Execucao ativa",
        em_validacao: "Teste e revisao",
        concluido: "Entrega validada",
    };

    const state = {
        items: [],
        logs: [],
        itemMap: new Map(),
        summary: {},
        draggingItemId: 0,
        suppressBoardClickUntil: 0,
        searchTimer: 0,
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

    function truncateText(text, limit) {
        const value = String(text || "").trim();
        if (value.length <= limit) {
            return value;
        }
        return `${value.slice(0, Math.max(0, limit - 1)).trimEnd()}...`;
    }

    function parseTags(value) {
        if (Array.isArray(value)) {
            return value.filter(Boolean).map((item) => String(item).trim()).filter(Boolean);
        }
        return String(value || "")
            .split(/[,;\n]+/)
            .map((item) => item.trim())
            .filter(Boolean);
    }

    function normalizeItem(item) {
        return {
            id: Number(item?.id || 0),
            titulo: String(item?.titulo || "Item tecnico sem titulo"),
            descricao: String(item?.descricao || ""),
            tipo: String(item?.tipo || "tarefa"),
            tipo_label: item?.tipo_label || typeLabels[item?.tipo] || "Tarefa",
            status: String(item?.status || "backlog"),
            status_label: item?.status_label || statusLabels[item?.status] || "Backlog",
            prioridade: String(item?.prioridade || "media"),
            prioridade_label: item?.prioridade_label || priorityLabels[item?.prioridade] || "Media",
            responsavel_id: Number(item?.responsavel_id || 0),
            responsavel_nome: String(item?.responsavel_nome || "Sem responsavel"),
            pagina_afetada: String(item?.pagina_afetada || ""),
            pagina_afetada_label: String(item?.pagina_afetada_label || pageLabels[item?.pagina_afetada] || "Nao definida"),
            origem: String(item?.origem || "interno"),
            origem_label: String(item?.origem_label || originLabels[item?.origem] || "Interno"),
            tags: parseTags(item?.tags || item?.tags_texto),
            prazo: String(item?.prazo || ""),
            prazo_fmt: String(item?.prazo_fmt || "-"),
            atualizado_em: String(item?.atualizado_em || ""),
            atualizado_em_fmt: String(item?.atualizado_em_fmt || "-"),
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
                throw new Error(json?.erro || "Nao foi possivel concluir a operacao.");
            }
            return json;
        });
    }

    function getFilters() {
        return {
            busca: (refs.filterSearch?.value || "").trim(),
            responsavel_id: (refs.filterResponsible?.value || "").trim(),
            prioridade: (refs.filterPriority?.value || "todos").trim() || "todos",
            tipo: (refs.filterType?.value || "todos").trim() || "todos",
            status: (refs.filterStatus?.value || "todos").trim() || "todos",
        };
    }

    function renderLoadingState() {
        if (refs.summaryBacklog) refs.summaryBacklog.textContent = "--";
        if (refs.summaryCritical) refs.summaryCritical.textContent = "--";
        if (refs.summaryInProgress) refs.summaryInProgress.textContent = "--";
        if (refs.summaryDone) refs.summaryDone.textContent = "--";

        refs.board.innerHTML = statusOptions.map((status) => `
            <article class="dev-column">
                <header class="dev-column__head">
                    <div class="dev-column__title-block">
                        <strong>${escapeHtml(status.label)}</strong>
                        <small class="dev-column__subtitle">${escapeHtml(statusHelpers[status.key] || "Quadro tecnico")}</small>
                    </div>
                    <span class="dev-column__count">...</span>
                </header>
                <div class="dev-column__body">
                    <div class="dev-column__empty">
                        <strong>Atualizando quadro</strong>
                        <p>Aguarde enquanto os itens tecnicos sao carregados.</p>
                    </div>
                </div>
            </article>
        `).join("");

        refs.tableBody.innerHTML = `
            <tr>
                <td colspan="8" class="dev-table__empty">Carregando itens tecnicos...</td>
            </tr>
        `;

        refs.logList.innerHTML = `
            <div class="dev-empty-card">
                <strong>Atualizando historico</strong>
                <p>Os registros tecnicos estao sendo carregados.</p>
            </div>
        `;
    }

    function renderSummary() {
        const summary = state.summary || {};
        if (refs.summaryBacklog) refs.summaryBacklog.textContent = String(summary.backlog ?? 0);
        if (refs.summaryCritical) refs.summaryCritical.textContent = String(summary.criticos ?? 0);
        if (refs.summaryInProgress) refs.summaryInProgress.textContent = String(summary.em_desenvolvimento ?? 0);
        if (refs.summaryDone) refs.summaryDone.textContent = String(summary.concluidos ?? 0);
    }

    function renderBoard() {
        refs.board.innerHTML = statusOptions.map((column) => {
            const items = state.items.filter((item) => item.status === column.key);
            return `
                <article class="dev-column" data-status="${escapeHtml(column.key)}">
                    <header class="dev-column__head">
                        <div class="dev-column__title-block">
                            <strong>${escapeHtml(column.label)}</strong>
                            <small class="dev-column__subtitle">${escapeHtml(statusHelpers[column.key] || "Quadro tecnico")}</small>
                        </div>
                        <span class="dev-column__count">${items.length} ${items.length === 1 ? "item" : "itens"}</span>
                    </header>
                    <div class="dev-column__body" data-status-drop="${escapeHtml(column.key)}">
                        ${items.length ? items.map((item) => renderCard(item)).join("") : `
                            <div class="dev-column__empty">
                                <strong>Nada aqui</strong>
                                <p>Crie um item ou mova um card para esta coluna.</p>
                            </div>
                        `}
                    </div>
                </article>
            `;
        }).join("");
    }

    function renderCard(item) {
        const tags = item.tags.length
            ? `<div class="dev-item-card__tags">${item.tags.slice(0, 4).map((tag) => `<span class="dev-tag">${escapeHtml(tag)}</span>`).join("")}</div>`
            : "";

        return `
            <article class="dev-item-card" draggable="true" data-dev-item-id="${item.id}">
                <div class="dev-item-card__top">
                    <div class="dev-item-card__top-copy">
                        <strong>${escapeHtml(item.titulo)}</strong>
                        <div class="dev-item-card__chips">
                            <span class="dev-chip dev-chip--type">${escapeHtml(item.tipo_label)}</span>
                            <span class="dev-chip dev-chip--priority priority-${escapeHtml(item.prioridade)}">${escapeHtml(item.prioridade_label)}</span>
                        </div>
                    </div>
                    <button type="button" class="dev-card-icon-btn" data-dev-edit-id="${item.id}" aria-label="Editar item">
                        <i class="fa-solid fa-pen"></i>
                    </button>
                </div>
                <p class="dev-item-card__description">${escapeHtml(truncateText(item.descricao, 160))}</p>
                <div class="dev-item-card__meta">
                    <span><i class="fa-solid fa-user-tie"></i> ${escapeHtml(item.responsavel_nome)}</span>
                    <span><i class="fa-solid fa-window-restore"></i> ${escapeHtml(item.pagina_afetada_label)}</span>
                    <span><i class="fa-solid fa-bullseye"></i> ${escapeHtml(item.origem_label)}</span>
                </div>
                ${tags}
                <div class="dev-item-card__footer">
                    <span class="dev-status-badge status-${escapeHtml(item.status)}">${escapeHtml(item.status_label)}</span>
                    <span class="dev-item-card__meta">Atualizado em ${escapeHtml(item.atualizado_em_fmt)}</span>
                </div>
            </article>
        `;
    }

    function renderTable() {
        if (!state.items.length) {
            refs.tableBody.innerHTML = `
                <tr>
                    <td colspan="8" class="dev-table__empty">Nenhum item tecnico encontrado para os filtros selecionados.</td>
                </tr>
            `;
            return;
        }

        refs.tableBody.innerHTML = state.items.map((item) => `
            <tr>
                <td>
                    <div class="dev-table__main">
                        <strong>${escapeHtml(item.titulo)}</strong>
                        <span class="dev-table__sub">${escapeHtml(truncateText(item.descricao, 96))}</span>
                    </div>
                </td>
                <td><span class="dev-table-badge dev-table-badge--type">${escapeHtml(item.tipo_label)}</span></td>
                <td><span class="dev-table-badge dev-table-badge--priority priority-${escapeHtml(item.prioridade)}">${escapeHtml(item.prioridade_label)}</span></td>
                <td>${escapeHtml(item.responsavel_nome)}</td>
                <td><span class="dev-status-badge status-${escapeHtml(item.status)}">${escapeHtml(item.status_label)}</span></td>
                <td>${escapeHtml(item.pagina_afetada_label)}</td>
                <td>
                    <div class="dev-table__main">
                        <strong>${escapeHtml(item.atualizado_em_fmt)}</strong>
                        <span class="dev-table__sub">Prazo: ${escapeHtml(item.prazo_fmt)}</span>
                    </div>
                </td>
                <td>
                    <button type="button" class="dev-table__action" data-dev-edit-id="${item.id}">
                        <i class="fa-solid fa-pen"></i>
                        Editar
                    </button>
                </td>
            </tr>
        `).join("");
    }

    function renderLogs() {
        if (!state.logs.length) {
            refs.logList.innerHTML = `
                <div class="dev-empty-card">
                    <strong>Sem atividade ainda</strong>
                    <p>O historico aparece assim que o time operar o modulo.</p>
                </div>
            `;
            return;
        }

        refs.logList.innerHTML = state.logs.map((log) => `
            <article class="dev-log-card">
                <div class="dev-log-card__top">
                    <strong>${escapeHtml(log.item_titulo || "Item tecnico")}</strong>
                    <span class="dev-log-badge">${escapeHtml(log.acao || "ATUALIZAR")}</span>
                </div>
                <p>${escapeHtml(log.descricao || "")}</p>
                <small>${escapeHtml(log.autor_nome || "Sistema")} - ${escapeHtml(log.criado_em_fmt || "-")}</small>
            </article>
        `).join("");
    }

    function renderAll() {
        renderSummary();
        renderBoard();
        renderTable();
        renderLogs();
    }

    function openModal(itemId = 0, presetType = "") {
        const item = itemId ? state.itemMap.get(Number(itemId)) : null;
        refs.form.reset();
        refs.inputId.value = item ? String(item.id) : "";
        refs.inputTitulo.value = item ? item.titulo : "";
        refs.inputDescricao.value = item ? item.descricao : "";
        refs.inputTipo.value = item ? item.tipo : (presetType || "tarefa");
        refs.inputPrioridade.value = item ? item.prioridade : "media";
        refs.inputResponsavel.value = item ? String(item.responsavel_id || "") : "";
        refs.inputStatus.value = item ? item.status : "backlog";
        refs.inputOrigem.value = item ? item.origem : "interno";
        refs.inputPagina.value = item ? item.pagina_afetada : "";
        refs.inputPrazo.value = item ? item.prazo : "";
        refs.inputTags.value = item ? item.tags.join(", ") : "";

        if (!item && defaultResponsibleId && Array.from(refs.inputResponsavel.options).some((option) => option.value === defaultResponsibleId)) {
            refs.inputResponsavel.value = defaultResponsibleId;
        }

        const title = item
            ? "Editar Item Tecnico"
            : (typeActionLabels[presetType || refs.inputTipo.value] || "Novo Item");
        refs.modalTitle.textContent = title;
        refs.submitBtn.innerHTML = item
            ? '<i class="fa-solid fa-floppy-disk"></i> Salvar alteracoes'
            : '<i class="fa-solid fa-floppy-disk"></i> Salvar item';

        refs.modal.classList.add("is-open");
        refs.modal.setAttribute("aria-hidden", "false");

        window.requestAnimationFrame(() => {
            refs.inputTitulo.focus();
            refs.inputTitulo.select();
        });
    }

    function closeModal() {
        refs.modal.classList.remove("is-open");
        refs.modal.setAttribute("aria-hidden", "true");
        refs.form.reset();
        refs.inputId.value = "";
        refs.submitBtn.disabled = false;
    }

    function buildPayload() {
        return {
            titulo: refs.inputTitulo.value.trim(),
            descricao: refs.inputDescricao.value.trim(),
            tipo: refs.inputTipo.value,
            prioridade: refs.inputPrioridade.value,
            responsavel_id: refs.inputResponsavel.value,
            status: refs.inputStatus.value,
            origem: refs.inputOrigem.value,
            pagina_afetada: refs.inputPagina.value,
            prazo: refs.inputPrazo.value,
            tags: refs.inputTags.value.trim(),
        };
    }

    async function loadItems(options = {}) {
        const silent = options.silent === true;
        if (!silent) {
            renderLoadingState();
        }
        state.isLoading = true;

        const filters = getFilters();
        const params = new URLSearchParams();
        if (filters.busca) params.set("busca", filters.busca);
        if (filters.responsavel_id) params.set("responsavel_id", filters.responsavel_id);
        params.set("prioridade", filters.prioridade || "todos");
        params.set("tipo", filters.tipo || "todos");
        params.set("status", filters.status || "todos");

        try {
            const data = await requestJson(`/api/admin/desenvolvimento?${params.toString()}`);
            state.items = Array.isArray(data.items) ? data.items.map(normalizeItem) : [];
            state.logs = Array.isArray(data.logs) ? data.logs : [];
            state.summary = data.summary || {};
            state.itemMap = new Map(state.items.map((item) => [item.id, item]));
            renderAll();
        } catch (error) {
            if (!silent) {
                refs.board.innerHTML = `
                    <div class="dev-empty-card">
                        <strong>Erro ao carregar o quadro</strong>
                        <p>${escapeHtml(error.message || "Tente novamente em instantes.")}</p>
                    </div>
                `;
                refs.tableBody.innerHTML = `
                    <tr>
                        <td colspan="8" class="dev-table__empty">Nao foi possivel carregar os itens tecnicos.</td>
                    </tr>
                `;
                refs.logList.innerHTML = `
                    <div class="dev-empty-card">
                        <strong>Historico indisponivel</strong>
                        <p>Tente atualizar novamente.</p>
                    </div>
                `;
            }
            showMessage(error.message || "Nao foi possivel carregar os itens tecnicos.", "error");
        } finally {
            state.isLoading = false;
        }
    }

    async function saveForm(event) {
        event.preventDefault();
        if (state.isSaving) {
            return;
        }
        if (typeof refs.form.reportValidity === "function" && !refs.form.reportValidity()) {
            return;
        }

        const payload = buildPayload();
        const itemId = Number(refs.inputId.value || 0);
        const isEdit = itemId > 0;

        refs.submitBtn.disabled = true;
        state.isSaving = true;

        try {
            await requestJson(isEdit ? `/api/admin/desenvolvimento/${itemId}` : "/api/admin/desenvolvimento", {
                method: isEdit ? "PUT" : "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(payload),
            });

            closeModal();
            await loadItems({ silent: true });
            showMessage(isEdit ? "Item tecnico atualizado com sucesso." : "Item tecnico criado com sucesso.", "success");
        } catch (error) {
            showMessage(error.message || "Nao foi possivel salvar o item tecnico.", "error");
        } finally {
            refs.submitBtn.disabled = false;
            state.isSaving = false;
        }
    }

    async function moveItemStatus(itemId, newStatus) {
        const item = state.itemMap.get(Number(itemId));
        if (!item || !newStatus || item.status === newStatus) {
            return;
        }

        try {
            await requestJson(`/api/admin/desenvolvimento/${item.id}/status`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({ status: newStatus }),
            });
            await loadItems({ silent: true });
            showMessage("Status atualizado.", "success", 1800);
        } catch (error) {
            showMessage(error.message || "Nao foi possivel mover o item.", "error");
        }
    }

    function clearDropTargets() {
        refs.board.querySelectorAll(".dev-column.is-drop-target").forEach((column) => {
            column.classList.remove("is-drop-target");
        });
    }

    function handleBoardClick(event) {
        const editTrigger = event.target.closest("[data-dev-edit-id]");
        if (editTrigger) {
            const itemId = Number(editTrigger.getAttribute("data-dev-edit-id") || 0);
            if (itemId) {
                openModal(itemId);
            }
            return;
        }

        const card = event.target.closest(".dev-item-card");
        if (!card || Date.now() < state.suppressBoardClickUntil) {
            return;
        }
        const itemId = Number(card.getAttribute("data-dev-item-id") || 0);
        if (itemId) {
            openModal(itemId);
        }
    }

    function handleDragStart(event) {
        const card = event.target.closest(".dev-item-card");
        if (!card) {
            return;
        }

        const itemId = Number(card.getAttribute("data-dev-item-id") || 0);
        if (!itemId) {
            return;
        }

        state.draggingItemId = itemId;
        card.classList.add("is-dragging");
        if (event.dataTransfer) {
            event.dataTransfer.effectAllowed = "move";
            event.dataTransfer.setData("text/plain", String(itemId));
        }
    }

    function handleDragEnd() {
        state.draggingItemId = 0;
        state.suppressBoardClickUntil = Date.now() + 120;
        refs.board.querySelectorAll(".dev-item-card.is-dragging").forEach((card) => {
            card.classList.remove("is-dragging");
        });
        clearDropTargets();
    }

    function handleDragEnter(event) {
        const body = event.target.closest(".dev-column__body");
        if (!body) {
            return;
        }
        event.preventDefault();
        clearDropTargets();
        body.closest(".dev-column")?.classList.add("is-drop-target");
    }

    function handleDragOver(event) {
        const body = event.target.closest(".dev-column__body");
        if (!body) {
            return;
        }
        event.preventDefault();
        if (event.dataTransfer) {
            event.dataTransfer.dropEffect = "move";
        }
    }

    async function handleDrop(event) {
        const body = event.target.closest(".dev-column__body");
        if (!body) {
            return;
        }

        event.preventDefault();
        const itemId = state.draggingItemId || Number(event.dataTransfer?.getData("text/plain") || 0);
        const newStatus = body.getAttribute("data-status-drop") || "";
        clearDropTargets();
        if (!itemId || !newStatus) {
            return;
        }
        await moveItemStatus(itemId, newStatus);
    }

    function handleGlobalClicks(event) {
        const closeTrigger = event.target.closest("[data-dev-modal-close='1']");
        if (closeTrigger) {
            closeModal();
        }
    }

    function handleGlobalKeydown(event) {
        if (event.key === "Escape" && refs.modal.classList.contains("is-open")) {
            closeModal();
        }
    }

    function bindEvents() {
        refs.btnNewType.forEach((button) => {
            button.addEventListener("click", () => {
                openModal(0, button.getAttribute("data-dev-new-type") || "tarefa");
            });
        });

        refs.btnRefresh?.addEventListener("click", () => loadItems());
        refs.filterResponsible?.addEventListener("change", () => loadItems({ silent: true }));
        refs.filterPriority?.addEventListener("change", () => loadItems({ silent: true }));
        refs.filterType?.addEventListener("change", () => loadItems({ silent: true }));
        refs.filterStatus?.addEventListener("change", () => loadItems({ silent: true }));
        refs.filterSearch?.addEventListener("input", () => {
            window.clearTimeout(state.searchTimer);
            state.searchTimer = window.setTimeout(() => {
                loadItems({ silent: true });
            }, 260);
        });

        refs.form.addEventListener("submit", saveForm);
        refs.board.addEventListener("click", handleBoardClick);
        refs.board.addEventListener("dragstart", handleDragStart);
        refs.board.addEventListener("dragend", handleDragEnd);
        refs.board.addEventListener("dragenter", handleDragEnter);
        refs.board.addEventListener("dragover", handleDragOver);
        refs.board.addEventListener("drop", handleDrop);

        refs.tableBody.addEventListener("click", (event) => {
            const editTrigger = event.target.closest("[data-dev-edit-id]");
            if (!editTrigger) {
                return;
            }
            const itemId = Number(editTrigger.getAttribute("data-dev-edit-id") || 0);
            if (itemId) {
                openModal(itemId);
            }
        });

        document.addEventListener("click", handleGlobalClicks);
        document.addEventListener("keydown", handleGlobalKeydown);
    }

    bindEvents();
    loadItems();
})();
