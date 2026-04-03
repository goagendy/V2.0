const supportCenterSearchEl = document.getElementById("supportCenterSearch");
const supportCenterStatusFilterEl = document.getElementById("supportCenterStatusFilter");
const supportCenterPriorityFilterEl = document.getElementById("supportCenterPriorityFilter");
const supportCenterChannelFilterEl = document.getElementById("supportCenterChannelFilter");
const supportCenterSortFilterEl = document.getElementById("supportCenterSortFilter");
const btnSupportCenterRefresh = document.getElementById("btnSupportCenterRefresh");
const btnSupportNewTicket = document.getElementById("btnSupportNewTicket");
const supportQueueStateEl = document.getElementById("supportQueueState");
const supportQueuePanelCountEl = document.getElementById("supportQueuePanelCount");
const supportConversationListEl = document.getElementById("supportConversationList");
const supportMessagesEl = document.getElementById("supportMessages");
const supportThreadHeadEl = document.getElementById("supportThreadHead");
const supportClientInfoEl = document.getElementById("supportClientInfo");
const supportQuickRepliesEl = document.getElementById("supportQuickReplies");
const supportReplyFormEl = document.getElementById("supportReplyForm");
const supportReplyInputEl = document.getElementById("supportReplyInput");
const supportReplyAttachmentEl = document.getElementById("supportReplyAttachment");
const supportReplyAttachmentLabelEl = document.getElementById("supportReplyAttachmentLabel");
const supportReplyStatusEl = document.getElementById("supportReplyStatus");
const supportReplyPriorityEl = document.getElementById("supportReplyPriority");
const supportReplyTakeOverEl = document.getElementById("supportReplyTakeOver");
const supportReplyTemplateEl = document.getElementById("supportReplyTemplate");
const supportDraftStateEl = document.getElementById("supportDraftState");
const btnSupportReplySend = document.getElementById("btnSupportReplySend");
const btnSupportSendResolve = document.getElementById("btnSupportSendResolve");
const supportTypingStateEl = document.getElementById("supportTypingState");
const supportAccountPlanEl = document.getElementById("supportAccountPlan");
const supportOperatorModalEl = document.getElementById("supportOperatorModal");
const supportPasswordResetModalEl = document.getElementById("supportPasswordResetModal");
const supportPasswordResetTargetNameEl = document.getElementById("supportPasswordResetTargetName");
const supportPasswordResetTargetEmailEl = document.getElementById("supportPasswordResetTargetEmail");
const supportPasswordResetAutoSendEl = document.getElementById("supportPasswordResetAutoSend");
const btnSupportPasswordResetSubmit = document.getElementById("btnSupportPasswordResetSubmit");
const btnSupportPasswordResetCopy = document.getElementById("btnSupportPasswordResetCopy");
const btnSupportPasswordResetSecondary = document.getElementById("btnSupportPasswordResetSecondary");
const btnSupportPasswordResetDone = document.getElementById("btnSupportPasswordResetDone");
const supportPasswordResetValueEl = document.getElementById("supportPasswordResetValue");
const supportPasswordResetStatusEl = document.getElementById("supportPasswordResetStatus");
const supportWorkspaceEl = document.querySelector(".support-workspace");
const supportMobileStageButtons = Array.from(document.querySelectorAll("[data-support-mobile-stage]"));
const supportActionButtons = () => Array.from(document.querySelectorAll("[data-support-action]"));
const supportQuickFilterButtons = () => Array.from(document.querySelectorAll("[data-support-queue-mode]"));
const supportRequiresTicketEls = () => Array.from(document.querySelectorAll("[data-support-requires-ticket]"));

const kpiSupportOpenEl = document.getElementById("kpiSupportOpen");
const kpiSupportPendingEl = document.getElementById("kpiSupportPending");
const kpiSupportWaitingEl = document.getElementById("kpiSupportWaiting");
const kpiSupportResolvedEl = document.getElementById("kpiSupportResolved");
const kpiSupportResponseEl = document.getElementById("kpiSupportResponse");
const kpiSupportSlaEl = document.getElementById("kpiSupportSla");
const supportMyQueueCountEl = document.getElementById("supportMyQueueCount");
const supportMyQueueMetaEl = document.getElementById("supportMyQueueMeta");
const supportRiskCountEl = document.getElementById("supportRiskCount");
const supportRiskMetaEl = document.getElementById("supportRiskMeta");

const supportCurrentOperator = {
    name: document.body?.dataset?.supportOperatorName || "Operador",
    email: document.body?.dataset?.supportOperatorEmail || "",
    role: document.body?.dataset?.supportOperatorRole || "Operador",
};

function loadDraftCache() {
    try {
        const raw = window.localStorage?.getItem("goagendy-support-drafts");
        const parsed = raw ? JSON.parse(raw) : {};
        return parsed && typeof parsed === "object" ? parsed : {};
    } catch (_error) {
        return {};
    }
}

const supportState = {
    rawConversations: [],
    conversations: [],
    detail: null,
    selectedId: null,
    plans: ["basico", "medio", "premium"],
    refreshTimer: null,
    searchTimer: null,
    pendingReplyMode: "send",
    mobileStage: "queue",
    queueMode: "pending",
    drafts: loadDraftCache(),
    messageBatchSize: 18,
    renderedMessageCount: 0,
    selectedSignatureName: "",
};

const supportPasswordResetState = {
    temporaryPassword: "",
    chatMessage: "",
    sentToChat: false,
    targetName: "",
    targetEmail: "",
};

function buildQuickReplies() {
    return [
        { label: "Assumi o caso", text: `Olá! ${activeSignatureName(true)} assumiu seu atendimento agora e vai seguir com você por aqui.` },
        { label: "Validando", text: "Estou validando os dados da sua conta e já volto com a próxima atualização." },
        { label: "Solicitar contexto", text: "Pode me enviar mais detalhes do que aconteceu para eu fechar o diagnóstico com segurança?" },
        { label: "Resolvido", text: "Concluí o ajuste por aqui. Pode validar novamente no sistema, por favor?" },
    ];
}

const replyTemplates = {
    primeiro_contato: () => `Olá! Aqui é ${activeSignatureName(true)}, do suporte da Goagendy. Assumi o atendimento da conta ${currentCompany() || "informada"} e vou seguir com você por aqui.`,
    em_analise: () => `Estou analisando o chamado da conta ${currentCompany() || "informada"} neste momento. Já avancei com a validação inicial e volto em seguida com a próxima atualização.`,
    solicitar_evidencia: () => "Para eu fechar o diagnóstico com segurança, preciso que você me confirme os passos executados e, se possível, envie print ou vídeo curto do comportamento encontrado.",
    follow_up: () => `Passando para atualizar você: o atendimento da conta ${currentCompany() || "informada"} segue em acompanhamento interno. Assim que eu concluir esta etapa, trago a orientação final aqui no ticket.`,
    ajuste_aplicado: () => `Ajuste aplicado por aqui na conta ${currentCompany() || "informada"}. Pode validar novamente no sistema e me confirmar se o fluxo ficou normalizado?`,
    encerramento: () => `Estou encerrando este chamado porque o fluxo da conta ${currentCompany() || "informada"} foi estabilizado. Se precisar de algo a mais, me responda aqui que reabro o atendimento.`,
};

const supportSlashMessageTemplate = `Oi! \u{1F60A} Tudo bem?

Vou dar continuidade no seu atendimento.

Me conta como posso te ajudar? \u{1F91D}`;

const supportSlashCommands = {
    "/igor": { name: "IGOR", text: supportSlashMessageTemplate },
    "/thayllon": { name: "THAYLLON", text: supportSlashMessageTemplate },
    "/michael": { name: "MICHAEL", text: supportSlashMessageTemplate },
};

const supportHumanOperators = ["IGOR", "THAYLLON", "MICHAEL"];

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function notify(message, type = "info") {
    if (typeof window.showToast === "function") {
        window.showToast(message, type, 3500);
        return;
    }
    alert(message);
}

function formatDateTime(value) {
    if (!value) return "Agora";
    const raw = String(value).includes("T") ? String(value) : String(value).replace(" ", "T");
    const date = new Date(raw);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString("pt-BR");
}

function formatMessageStamp(value) {
    if (!value) return "Agora";
    const raw = String(value).includes("T") ? String(value) : String(value).replace(" ", "T");
    const date = new Date(raw);
    if (Number.isNaN(date.getTime())) return String(value);
    const now = new Date();
    const sameDay = date.toDateString() === now.toDateString();
    const time = date.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    if (sameDay) return time;
    return `${date.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} ${time}`;
}

function formatRelative(value) {
    if (!value) return "Sem interação";
    const raw = String(value).includes("T") ? String(value) : String(value).replace(" ", "T");
    const date = new Date(raw);
    if (Number.isNaN(date.getTime())) return String(value);
    const diff = Math.max(0, Date.now() - date.getTime());
    const minutes = Math.round(diff / 60000);
    if (minutes < 1) return "Agora";
    if (minutes < 60) return `${minutes} min`;
    const hours = Math.round(minutes / 60);
    if (hours < 24) return `${hours}h`;
    const days = Math.round(hours / 24);
    if (days < 7) return `${days}d`;
    return date.toLocaleDateString("pt-BR");
}

function formatDuration(seconds) {
    const total = Number(seconds || 0);
    if (!total) return "0m";
    const minutes = Math.round(total / 60);
    if (minutes < 60) return `${minutes}m`;
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    return `${hours}h ${rest}m`;
}

function formatOpenTime(ts) {
    const createdTs = Number(ts || 0);
    if (!createdTs) return "Agora";
    return formatDuration(Math.max(0, Math.floor(Date.now() / 1000) - createdTs));
}

function formatDayDivider(value) {
    if (!value) return "Hoje";
    const raw = String(value).includes("T") ? String(value) : String(value).replace(" ", "T");
    const date = new Date(raw);
    if (Number.isNaN(date.getTime())) return "Histórico";
    const today = new Date();
    const yesterday = new Date();
    yesterday.setDate(today.getDate() - 1);
    if (date.toDateString() === today.toDateString()) return "Hoje";
    if (date.toDateString() === yesterday.toDateString()) return "Ontem";
    return date.toLocaleDateString("pt-BR", {
        day: "2-digit",
        month: "long",
        year: today.getFullYear() === date.getFullYear() ? undefined : "numeric",
    });
}

function updateQueueState(message, state = "info") {
    if (!supportQueueStateEl) return;
    supportQueueStateEl.textContent = message;
    supportQueueStateEl.dataset.state = state;
}

function persistDraftCache() {
    try {
        window.localStorage?.setItem("goagendy-support-drafts", JSON.stringify(supportState.drafts || {}));
    } catch (_error) {
        // Ignora falhas de storage local.
    }
}

function currentConversation() {
    return supportState.detail?.conversation
        || supportState.conversations.find((item) => item.id === supportState.selectedId)
        || null;
}

function currentCompany() {
    return supportState.detail?.client?.empresa || currentConversation()?.empresa || "";
}

function resetSupportPasswordResetState() {
    supportPasswordResetState.temporaryPassword = "";
    supportPasswordResetState.chatMessage = "";
    supportPasswordResetState.sentToChat = false;
    supportPasswordResetState.targetName = "";
    supportPasswordResetState.targetEmail = "";
}

function setSupportPasswordResetStep(step = "confirm") {
    if (!supportPasswordResetModalEl) return;
    supportPasswordResetModalEl.querySelectorAll("[data-support-password-step]").forEach((section) => {
        const visible = section.getAttribute("data-support-password-step") === step;
        section.hidden = !visible;
    });
}

function syncSupportPasswordResetResult() {
    if (supportPasswordResetValueEl) {
        supportPasswordResetValueEl.textContent = supportPasswordResetState.temporaryPassword || "••••••••";
    }
    if (supportPasswordResetStatusEl) {
        if (supportPasswordResetState.sentToChat) {
            supportPasswordResetStatusEl.textContent = "Senha enviada automaticamente no chat atual com a instrução pronta para o cliente.";
            supportPasswordResetStatusEl.classList.add("is-success");
        } else {
            supportPasswordResetStatusEl.textContent = "Senha gerada. Você pode copiar a senha ou colocar a instrução pronta no chat antes de enviar.";
            supportPasswordResetStatusEl.classList.remove("is-success");
        }
    }
    if (btnSupportPasswordResetSecondary) {
        btnSupportPasswordResetSecondary.textContent = supportPasswordResetState.sentToChat ? "Copiar mensagem" : "Colocar no chat";
        btnSupportPasswordResetSecondary.dataset.mode = supportPasswordResetState.sentToChat ? "copy-message" : "fill-chat";
    }
}

function openSupportPasswordResetModal() {
    const conversation = currentConversation();
    const client = supportState.detail?.client || {};
    if (!conversation) return;

    resetSupportPasswordResetState();
    if (supportPasswordResetTargetNameEl) {
        supportPasswordResetTargetNameEl.textContent = conversation.cliente_nome || client.nome || client.empresa || conversation.empresa || "Conta";
    }
    if (supportPasswordResetTargetEmailEl) {
        supportPasswordResetTargetEmailEl.textContent = conversation.cliente_email || client.email || "Email nao informado";
    }
    if (supportPasswordResetAutoSendEl) {
        supportPasswordResetAutoSendEl.checked = true;
    }
    setSupportPasswordResetStep("confirm");
    supportPasswordResetModalEl?.classList.add("is-open");
    supportPasswordResetModalEl?.setAttribute("aria-hidden", "false");
    btnSupportPasswordResetSubmit?.focus();
}

function closeSupportPasswordResetModal() {
    supportPasswordResetModalEl?.classList.remove("is-open");
    supportPasswordResetModalEl?.setAttribute("aria-hidden", "true");
    setSupportPasswordResetStep("confirm");
    resetSupportPasswordResetState();
    if (supportPasswordResetAutoSendEl) {
        supportPasswordResetAutoSendEl.checked = true;
    }
}

async function copySupportPasswordResetValue(value, successMessage) {
    const normalized = String(value || "").trim();
    if (!normalized) {
        notify("Nada para copiar no momento.", "warning");
        return;
    }
    try {
        await navigator.clipboard.writeText(normalized);
        notify(successMessage, "success");
    } catch (_error) {
        notify("Nao foi possivel copiar automaticamente.", "warning");
    }
}

async function submitSupportPasswordReset() {
    const conversation = currentConversation();
    const empresa = currentCompany();
    if (!conversation || !empresa) return;

    let operatorAlias = "";
    if (supportPasswordResetAutoSendEl?.checked) {
        operatorAlias = await ensureReplySignatureSelected();
        if (!operatorAlias) return;
    }

    if (btnSupportPasswordResetSubmit) btnSupportPasswordResetSubmit.disabled = true;
    try {
        const response = await fetch("/api/admin/support/actions", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                empresa,
                action: "reset_password",
                conversation_id: conversation.id,
                send_in_chat: supportPasswordResetAutoSendEl?.checked ? 1 : 0,
                operator_alias: operatorAlias,
            }),
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.erro || "Nao foi possivel redefinir a senha.");
        }

        supportPasswordResetState.temporaryPassword = String(data.temporary_password || "");
        supportPasswordResetState.chatMessage = String(data.chat_message || "");
        supportPasswordResetState.sentToChat = Boolean(data.sent_to_chat);
        supportPasswordResetState.targetName = String(data.target_name || "");
        supportPasswordResetState.targetEmail = String(data.target_email || "");
        syncSupportPasswordResetResult();
        setSupportPasswordResetStep("result");
        notify(data.message || "Senha temporaria gerada.", "success");
        await loadConversationDetail(conversation.id, true);
        await loadConversations(true);
    } catch (error) {
        notify(error.message || "Falha ao redefinir a senha.", "error");
    } finally {
        if (btnSupportPasswordResetSubmit) btnSupportPasswordResetSubmit.disabled = false;
    }
}

function currentOperatorToken() {
    return String(supportCurrentOperator.email || supportCurrentOperator.name || "")
        .trim()
        .toLowerCase();
}

function getConversationRequestTitle(conversation) {
    const raw = String(conversation?.assunto || "").trim();
    const normalized = raw.toLowerCase();
    const fallback = "Solicitação de suporte";
    if (!raw) return fallback;
    if (raw.length <= 4) return fallback;
    if (["oi", "ola", "olá", "hello", "suporte", "ajuda"].includes(normalized)) return fallback;
    return raw;
}

function getConversationRequesterName(conversation, client = null) {
    const candidates = [
        conversation?.cliente_nome,
        client?.nome,
        client?.empresa,
        conversation?.empresa,
    ];
    return candidates
        .map((value) => String(value || "").trim())
        .find(Boolean) || "Cliente";
}

function getConversationCompanyName(conversation, client = null) {
    const candidates = [
        conversation?.empresa,
        client?.empresa,
        client?.nome_fantasia,
        client?.razao_social,
        conversation?.cliente_nome,
        client?.nome,
    ];
    return candidates
        .map((value) => String(value || "").trim())
        .find(Boolean) || "Conta";
}

function applyReplyText(text, mode = "append") {
    if (!supportReplyInputEl || supportReplyInputEl.disabled) return;
    const normalized = String(text || "").trim();
    if (!normalized) return;
    const currentText = String(supportReplyInputEl.value || "").trim();
    const nextText = mode === "replace" || !currentText
        ? normalized
        : `${currentText}\n\n${normalized}`;
    supportReplyInputEl.value = nextText;
    saveDraftForConversation(currentConversation()?.id, nextText);
    supportReplyInputEl.focus();
    supportReplyInputEl.setSelectionRange(nextText.length, nextText.length);
    syncTypingIndicator();
    if (supportReplyTemplateEl) supportReplyTemplateEl.value = "";
}

function activeSignatureName(fallbackToCurrent = false) {
    const selected = String(supportState.selectedSignatureName || "").trim();
    if (selected) return selected;
    if (fallbackToCurrent) {
        return String(supportCurrentOperator.name || "Suporte").trim();
    }
    return "";
}

function setSelectedReplySignature(name = "") {
    supportState.selectedSignatureName = String(name || "").trim();
}

function openSupportOperatorPicker() {
    if (!supportOperatorModalEl) {
        const fallback = window.prompt(
            "Quem está assumindo o atendimento?\n\nDigite exatamente um destes nomes:\nIGOR\nTHAYLLON\nMICHAEL"
        );
        return Promise.resolve(String(fallback || "").trim().toUpperCase());
    }

    supportOperatorModalEl.classList.add("is-open");
    supportOperatorModalEl.setAttribute("aria-hidden", "false");
    document.body.classList.add("support-operator-modal-open");

    return new Promise((resolve) => {
        const optionButtons = Array.from(supportOperatorModalEl.querySelectorAll("[data-support-operator-option]"));

        function cleanup(result = "") {
            supportOperatorModalEl.classList.remove("is-open");
            supportOperatorModalEl.setAttribute("aria-hidden", "true");
            document.body.classList.remove("support-operator-modal-open");
            supportOperatorModalEl.removeEventListener("click", onClick);
            window.removeEventListener("keydown", onKeyDown);
            resolve(result);
        }

        function onClick(event) {
            const option = event.target.closest("[data-support-operator-option]");
            if (option) {
                cleanup(String(option.getAttribute("data-support-operator-option") || "").trim().toUpperCase());
                return;
            }
            if (event.target.closest("[data-support-operator-close='true']")) {
                cleanup("");
            }
        }

        function onKeyDown(event) {
            if (event.key === "Escape") cleanup("");
        }

        supportOperatorModalEl.addEventListener("click", onClick);
        window.addEventListener("keydown", onKeyDown);
        optionButtons[0]?.focus();
    });
}

async function ensureReplySignatureSelected() {
    const conversation = currentConversation();
    const existingHandler = String(conversation?.handler_name || "").trim().toUpperCase();
    if (supportHumanOperators.includes(existingHandler)) {
        setSelectedReplySignature(existingHandler);
        return existingHandler;
    }

    const existing = activeSignatureName(false).toUpperCase();
    if (supportHumanOperators.includes(existing)) return existing;

    const chosen = await openSupportOperatorPicker();
    if (!chosen) {
        notify("Selecione quem está assumindo o atendimento para liberar o envio.", "warning");
        return "";
    }

    if (!supportHumanOperators.includes(chosen)) {
        notify("Responsável inválido. Escolha entre IGOR, THAYLLON ou MICHAEL.", "warning");
        return "";
    }
    const finalName = chosen;
    setSelectedReplySignature(finalName);
    if (supportReplyTakeOverEl) supportReplyTakeOverEl.checked = true;
    return finalName;
}

function applySlashCommandIfNeeded() {
    if (!supportReplyInputEl || supportReplyInputEl.disabled) return false;
    const command = String(supportReplyInputEl.value || "").trim().toLowerCase();
    const shortcut = supportSlashCommands[command];
    if (!shortcut) return false;
    setSelectedReplySignature(shortcut.name);
    if (supportReplyTakeOverEl) supportReplyTakeOverEl.checked = true;
    applyReplyText(shortcut.text, "replace");
    return true;
}

function getOwnerIdentity(conversation) {
    const name = conversation?.owner_name || conversation?.atendimento_assumido_por || conversation?.admin_responsavel || "Fila geral";
    const email = conversation?.owner_email || conversation?.admin_responsavel || "";
    const role = conversation?.owner_role_label || (name === "Fila geral" ? "Fila geral" : "Operador");
    const roleKey = conversation?.owner_role_key || (name === "Fila geral" ? "queue" : "operator");
    const meta = [role !== "Fila geral" ? role : "", email].filter(Boolean).join(" - ");
    return { name, email, role, roleKey, meta };
}

function getMessageIdentity(message) {
    const name = message?.sender_display_name || message?.sender_name || "Sistema";
    const email = message?.sender_email || "";
    const role = message?.sender_role_label || {
        admin: "Operador",
        client: "Cliente",
        bot: "Automação",
        system: "Sistema",
    }[message?.sender_type || "system"] || "Sistema";
    const roleKey = message?.sender_role_key || message?.sender_type || "system";
    return { name, email, role, roleKey };
}

function isConversationMine(conversation) {
    const owner = getOwnerIdentity(conversation);
    const operatorToken = currentOperatorToken();
    if (!operatorToken) return false;
    const ownerEmail = String(owner.email || "").trim().toLowerCase();
    if (ownerEmail) return ownerEmail === operatorToken;
    return String(owner.name || "").trim().toLowerCase() === operatorToken;
}

function isConversationUnassigned(conversation) {
    const owner = getOwnerIdentity(conversation);
    return owner.roleKey === "queue" || (!owner.email && String(owner.name || "").trim().toLowerCase() === "fila geral");
}

function getPriorityRank(conversation) {
    return {
        critica: 4,
        alta: 3,
        normal: 2,
        baixa: 1,
    }[conversation?.prioridade || "normal"] || 0;
}

function getStatusRank(conversation) {
    return {
        aberto: 4,
        pendente: 3,
        aguardando_cliente: 2,
        resolvido: 1,
    }[conversation?.status || "aberto"] || 0;
}

function compareConversations(left, right, sortMode = "smart") {
    const leftName = String(left?.empresa || left?.cliente_nome || "").toLowerCase();
    const rightName = String(right?.empresa || right?.cliente_nome || "").toLowerCase();
    const leftTs = Number(left?.last_message_ts || left?.created_ts || 0);
    const rightTs = Number(right?.last_message_ts || right?.created_ts || 0);

    if (sortMode === "company") return leftName.localeCompare(rightName, "pt-BR");
    if (sortMode === "oldest") return leftTs - rightTs;
    if (sortMode === "recent") return rightTs - leftTs;

    const unreadDiff = Number(right?.unread_admin_count || 0) - Number(left?.unread_admin_count || 0);
    if (unreadDiff !== 0) return unreadDiff;

    const leftRisk = getSlaMeta(left).state === "risk" ? 1 : 0;
    const rightRisk = getSlaMeta(right).state === "risk" ? 1 : 0;
    if (rightRisk !== leftRisk) return rightRisk - leftRisk;

    const priorityDiff = getPriorityRank(right) - getPriorityRank(left);
    if (priorityDiff !== 0) return priorityDiff;

    const statusDiff = getStatusRank(right) - getStatusRank(left);
    if (statusDiff !== 0) return statusDiff;

    return rightTs - leftTs;
}

function applyCurrentOperator(operator) {
    if (!operator || typeof operator !== "object") return;
    supportCurrentOperator.name = operator.display_name || operator.name || supportCurrentOperator.name;
    supportCurrentOperator.email = operator.email || supportCurrentOperator.email;
    supportCurrentOperator.role = operator.role_label || operator.role || supportCurrentOperator.role;

    const operatorNameEl = document.getElementById("supportOperatorName");
    const operatorMetaEl = document.getElementById("supportOperatorMeta");
    if (operatorNameEl) operatorNameEl.textContent = supportCurrentOperator.name || "Operador";
    if (operatorMetaEl) {
        operatorMetaEl.textContent = [supportCurrentOperator.role, supportCurrentOperator.email].filter(Boolean).join(" - ") || "Operador";
    }
    renderQuickReplies();
}

function setQueueMode(mode = "all") {
    supportState.queueMode = mode;
    supportQuickFilterButtons().forEach((button) => {
        button.classList.toggle("is-active", button.dataset.supportQueueMode === mode);
    });
}

function syncStatusFilterWithQueueMode(mode = supportState.queueMode) {
    if (!supportCenterStatusFilterEl) return;
    if (mode === "pending") {
        supportCenterStatusFilterEl.value = "pendente";
        return;
    }
    if (mode === "resolved") {
        supportCenterStatusFilterEl.value = "resolvido";
        return;
    }
    if (mode === "all") {
        supportCenterStatusFilterEl.value = "todos";
    }
}

function updateQueuePanelCount() {
    if (!supportQueuePanelCountEl) return;
    const suffix = {
        all: "tickets",
        pending: "pendentes",
        mine: "meus",
        unassigned: "sem dono",
        resolved: "finalizados",
        risk: "em risco",
    }[supportState.queueMode || "all"] || "tickets";
    supportQueuePanelCountEl.textContent = `${supportState.conversations.length} ${suffix}`;
}

function renderOperationalSignals() {
    const mine = supportState.rawConversations.filter((conversation) => isConversationMine(conversation));
    const mineUnread = mine.filter((conversation) => Number(conversation.unread_admin_count || 0) > 0);
    const risk = supportState.rawConversations.filter((conversation) => getSlaMeta(conversation).state === "risk");
    const riskUnassigned = risk.filter((conversation) => isConversationUnassigned(conversation));

    if (supportMyQueueCountEl) supportMyQueueCountEl.textContent = String(mine.length);
    if (supportMyQueueMetaEl) {
        supportMyQueueMetaEl.textContent = mineUnread.length
            ? `${mineUnread.length} com novas mensagens`
            : "Tickets sob minha responsabilidade";
    }
    if (supportRiskCountEl) supportRiskCountEl.textContent = String(risk.length);
    if (supportRiskMetaEl) {
        supportRiskMetaEl.textContent = riskUnassigned.length
            ? `${riskUnassigned.length} ainda sem responsável`
            : "Tickets exigindo resposta imediata";
    }
}

function updateAttachmentLabel() {
    if (!supportReplyAttachmentLabelEl) return;
    const file = supportReplyAttachmentEl?.files?.[0];
    supportReplyAttachmentLabelEl.textContent = file ? `Arquivo: ${file.name}` : "Anexar arquivo";
}

function updateDraftState() {
    if (!supportDraftStateEl) return;
    const conversationId = currentConversation()?.id;
    if (!conversationId) {
        supportDraftStateEl.textContent = "Selecione um ticket para responder";
        supportDraftStateEl.dataset.state = "idle";
        return;
    }
    const draft = supportState.drafts?.[conversationId];
    if (!draft?.text?.trim()) {
        supportDraftStateEl.textContent = "Sem rascunho salvo";
        supportDraftStateEl.dataset.state = "idle";
        return;
    }
    supportDraftStateEl.textContent = `Rascunho salvo ${formatRelative(new Date(draft.savedAt || Date.now()).toISOString())}`;
    supportDraftStateEl.dataset.state = "saved";
}

function saveDraftForConversation(conversationId, text = "") {
    if (!conversationId) return;
    const normalized = String(text || "");
    if (normalized.trim()) {
        supportState.drafts[conversationId] = {
            text: normalized,
            savedAt: Date.now(),
        };
    } else {
        delete supportState.drafts[conversationId];
    }
    persistDraftCache();
    updateDraftState();
}

function restoreDraftForConversation(conversationId) {
    if (!supportReplyInputEl) return;
    const draft = conversationId ? supportState.drafts?.[conversationId] : null;
    supportReplyInputEl.value = draft?.text || "";
    syncTypingIndicator();
    updateDraftState();
}

function clearDraftForConversation(conversationId) {
    if (!conversationId) return;
    delete supportState.drafts[conversationId];
    persistDraftCache();
    updateDraftState();
}

function getVisibleMessages() {
    const messages = supportState.detail?.messages || [];
    const total = messages.length;
    const count = Math.max(0, Math.min(total, supportState.renderedMessageCount || total));
    return messages.slice(Math.max(0, total - count));
}

function canLoadOlderMessages() {
    const total = supportState.detail?.messages?.length || 0;
    return supportState.renderedMessageCount < total;
}

function revealOlderMessages(step = supportState.messageBatchSize) {
    const total = supportState.detail?.messages?.length || 0;
    if (!total || supportState.renderedMessageCount >= total || !supportMessagesEl) return;
    const previousHeight = supportMessagesEl.scrollHeight;
    const previousTop = supportMessagesEl.scrollTop;
    supportState.renderedMessageCount = Math.min(total, supportState.renderedMessageCount + step);
    renderMessages(getVisibleMessages(), {
        preserveFromTop: {
            previousHeight,
            previousTop,
        },
    });
}

function buildConversationSummary(conversation, client, messages = []) {
    if (!conversation) return "";
    const owner = getOwnerIdentity(conversation);
    const channel = deriveChannel(conversation);
    const lastMessage = messages[messages.length - 1];
    return [
        `Ticket: ${conversation.assunto || "Atendimento de suporte"}`,
        `Conta: ${conversation.empresa || conversation.cliente_nome || "Não informada"}`,
        `Status: ${conversation.status_label || conversation.status || "Aberto"}`,
        `Prioridade: ${conversation.prioridade_label || conversation.prioridade || "Normal"}`,
        `Canal: ${channel.label}`,
        `Responsável: ${owner.name}${owner.email ? ` <${owner.email}>` : ""}`,
        `Tempo aberto: ${formatOpenTime(conversation.created_ts)}`,
        `Plano: ${client?.plano_label || client?.plano || "Não informado"}`,
        `Cliente: ${client?.email || conversation.cliente_email || "Sem email"}${client?.numero ? ` | ${client.numero}` : ""}`,
        `Última mensagem: ${lastMessage?.body || lastMessage?.attachment_name || conversation.last_message_preview || "Sem histórico recente"}`,
    ].join("\n");
}

function isCompactViewport() {
    return window.matchMedia("(max-width: 1180px)").matches;
}

function deriveChannel(conversation) {
    const origem = String(conversation?.origem || "").toLowerCase();
    if (origem.includes("admin") || origem.includes("interno")) return { key: "interno", label: "Interno" };
    return { key: "chat", label: "Chat" };
}

function getSlaMeta(conversation) {
    if (!conversation) return { state: "ok", label: "Dentro do SLA" };
    if (conversation.status === "resolvido") return { state: "ok", label: "Resolvido" };
    const minutesOpen = Math.max(0, Math.round((Date.now() / 1000 - Number(conversation.created_ts || 0)) / 60));
    if (minutesOpen >= 15) return { state: "risk", label: "SLA em risco" };
    if (minutesOpen >= 8) return { state: "attention", label: "Atenção" };
    return { state: "ok", label: "Dentro do SLA" };
}

function setMobileStage(stage) {
    supportState.mobileStage = stage;
    if (supportWorkspaceEl) {
        supportWorkspaceEl.dataset.mobileStage = stage;
    }
    supportMobileStageButtons.forEach((button) => {
        button.classList.toggle("is-active", button.dataset.supportMobileStage === stage);
    });
}

function setReplyEnabled(enabled) {
    if (supportReplyInputEl) supportReplyInputEl.disabled = !enabled;
    if (supportReplyAttachmentEl) supportReplyAttachmentEl.disabled = !enabled;
    supportRequiresTicketEls().forEach((element) => {
        element.disabled = !enabled;
    });
    if (!enabled) {
        if (supportReplyInputEl) supportReplyInputEl.value = "";
        if (supportReplyAttachmentEl) supportReplyAttachmentEl.value = "";
        if (supportReplyTakeOverEl) supportReplyTakeOverEl.checked = false;
        setSelectedReplySignature("");
        if (supportTypingStateEl) supportTypingStateEl.hidden = true;
    }
}

function syncTypingIndicator() {
    if (!supportTypingStateEl || !supportReplyInputEl) return;
    supportTypingStateEl.hidden = !supportReplyInputEl.value.trim();
}

function renderQuickReplies() {
    if (!supportQuickRepliesEl) return;
    supportQuickRepliesEl.innerHTML = buildQuickReplies().map((reply) => `
        <button type="button" data-quick-reply="${escapeHtml(reply.text)}">${escapeHtml(reply.label)}</button>
    `).join("");
}

function alignThreadToBottom() {
    if (!supportMessagesEl) return;
    const endSpacer = supportMessagesEl.querySelector(".support-thread__end-spacer");
    if (endSpacer && typeof endSpacer.scrollIntoView === "function") {
        endSpacer.scrollIntoView({ block: "end", inline: "nearest" });
    }
    const lastMessage = supportMessagesEl.querySelector(".support-message:last-of-type");
    if (!lastMessage) {
        supportMessagesEl.scrollTop = supportMessagesEl.scrollHeight;
        return;
    }
    const containerRect = supportMessagesEl.getBoundingClientRect();
    const messageRect = lastMessage.getBoundingClientRect();
    const delta = messageRect.bottom - containerRect.bottom;
    if (delta > -84) {
        supportMessagesEl.scrollTop += delta + 84;
    }
    supportMessagesEl.scrollTop = Math.max(supportMessagesEl.scrollTop, supportMessagesEl.scrollHeight - supportMessagesEl.clientHeight);
}

function scheduleThreadBottomAlignment() {
    window.requestAnimationFrame(() => {
        alignThreadToBottom();
        window.requestAnimationFrame(() => {
            alignThreadToBottom();
        });
    });
    window.setTimeout(alignThreadToBottom, 80);
    window.setTimeout(alignThreadToBottom, 220);
}

function renderQueueSkeleton() {
    if (!supportConversationListEl) return;
    supportConversationListEl.innerHTML = Array.from({ length: 5 }).map(() => `
        <article class="support-queue-item">
            <div class="support-skeleton support-skeleton--line lg"></div>
            <div class="support-skeleton support-skeleton--line"></div>
            <div class="support-skeleton support-skeleton--line"></div>
            <div class="support-skeleton support-skeleton--line"></div>
        </article>
    `).join("");
}

function renderDetailSkeleton() {
    if (supportMessagesEl) {
        supportMessagesEl.innerHTML = `
            <div class="support-skeleton-empty">
                <div class="support-skeleton support-skeleton--card"></div>
            </div>
        `;
    }
    if (supportClientInfoEl) {
        supportClientInfoEl.innerHTML = `
            <div class="support-skeleton support-skeleton--card"></div>
            <div class="support-skeleton support-skeleton--card"></div>
        `;
    }
}

function renderKpis(kpis = {}) {
    if (kpiSupportOpenEl) kpiSupportOpenEl.textContent = Number(kpis.abertas || 0);
    if (kpiSupportPendingEl) kpiSupportPendingEl.textContent = Number(kpis.pendentes || 0);
    if (kpiSupportWaitingEl) kpiSupportWaitingEl.textContent = Number(kpis.aguardando_cliente || 0);
    if (kpiSupportResolvedEl) kpiSupportResolvedEl.textContent = Number(kpis.resolvidas_hoje || 0);
    if (kpiSupportResponseEl) kpiSupportResponseEl.textContent = formatDuration(kpis.tempo_medio_resposta_seg || 0);
    if (kpiSupportSlaEl) kpiSupportSlaEl.textContent = `${Number(kpis.sla_percentual || 0).toFixed(1)}%`;
}

function syncActionLabels(conversation) {
    const automationLabel = conversation?.automacao_ativa ? "Pausar automação" : "Retomar automação";
    supportActionButtons().forEach((button) => {
        const action = button.dataset.supportAction;
        if (action === "toggle-automation") {
            const iconClass = conversation?.automacao_ativa ? "fa-pause" : "fa-robot";
            if (button.classList.contains("admin-support-btn")) {
                button.innerHTML = `<i class="fa-solid ${iconClass}"></i> ${automationLabel}`;
            } else {
                button.textContent = conversation?.automacao_ativa ? "Pausar" : "Retomar";
            }
        }
    });
}

function applyLocalFilters() {
    const channel = supportCenterChannelFilterEl?.value || "todos";
    const sortMode = supportCenterSortFilterEl?.value || "smart";
    supportState.conversations = supportState.rawConversations.filter((conversation) => {
        if (channel !== "todos" && deriveChannel(conversation).key !== channel) {
            return false;
        }
        if (supportState.queueMode === "pending" && conversation.status !== "pendente") {
            return false;
        }
        if (supportState.queueMode === "mine" && !isConversationMine(conversation)) {
            return false;
        }
        if (supportState.queueMode === "unassigned" && !isConversationUnassigned(conversation)) {
            return false;
        }
        if (supportState.queueMode === "resolved" && conversation.status !== "resolvido") {
            return false;
        }
        if (supportState.queueMode === "risk" && getSlaMeta(conversation).state !== "risk") {
            return false;
        }
        return true;
    }).sort((left, right) => compareConversations(left, right, sortMode));
    if (!supportState.conversations.some((item) => item.id === supportState.selectedId)) {
        supportState.selectedId = supportState.conversations[0]?.id || null;
    }
}

function renderConversationList() {
    if (!supportConversationListEl) return;

    if (!supportState.conversations.length) {
        supportConversationListEl.innerHTML = `
            <div class="support-thread__empty">
                <i class="fa-solid fa-inbox"></i>
                <strong>Nenhum ticket encontrado</strong>
                <p>Ajuste os filtros ou aguarde novas mensagens dos clientes.</p>
            </div>
        `;
        return;
    }

    supportConversationListEl.innerHTML = supportState.conversations.map((conversation) => {
        const channel = deriveChannel(conversation);
        const sla = getSlaMeta(conversation);
        const unread = Number(conversation.unread_admin_count || 0) > 0;
        const owner = getOwnerIdentity(conversation);
        const requestTitle = getConversationRequestTitle(conversation);
        const companyName = getConversationCompanyName(conversation);
        return `
            <article
                class="support-queue-item ${conversation.id === supportState.selectedId ? "is-active" : ""}"
                data-conversation-id="${conversation.id}"
                data-sla="${sla.state}"
                data-unread="${unread ? "true" : "false"}">
                <div class="support-queue-item__top">
                    <div class="support-queue-item__identity">
                        <div class="support-queue-item__company-row">
                            <div class="support-queue-item__company">${escapeHtml(companyName)}</div>
                            <div class="support-queue-item__statusline">
                                ${unread ? `<span class="support-unread">${Number(conversation.unread_admin_count || 0)}</span>` : ""}
                                <span class="support-queue-item__time">${escapeHtml(formatRelative(conversation.last_message_at))}</span>
                            </div>
                        </div>
                        <div class="support-queue-item__subject">${escapeHtml(requestTitle)}</div>
                    </div>
                </div>
                <div class="support-queue-item__meta">
                    <div class="support-queue-item__badges">
                        <span class="support-badge" data-status="${escapeHtml(conversation.status)}">${escapeHtml(conversation.status_label)}</span>
                        <span class="support-priority" data-priority="${escapeHtml(conversation.prioridade)}">${escapeHtml(conversation.prioridade_label)}</span>
                        ${sla.state === "risk" ? `<span class="support-sla-pill" data-sla="${sla.state}">${escapeHtml(sla.label)}</span>` : ""}
                        <span class="support-channel">${escapeHtml(channel.label)}</span>
                    </div>
                    <span class="support-queue-item__owner-line">${escapeHtml(owner.name === "Fila geral" ? "Sem responsável" : owner.name)}</span>
                </div>
            </article>
        `;
    }).join("");
}

function renderThreadHead(conversation) {
    if (!supportThreadHeadEl) return;
    if (!conversation) {
        supportThreadHeadEl.innerHTML = `
            <div>
                <span class="support-panel__eyebrow">Conversa Ativa</span>
                <h3>Selecione um ticket</h3>
                <p>A fila será carregada ao lado para você abrir o histórico completo.</p>
            </div>
        `;
        return;
    }

    const requestTitle = getConversationRequestTitle(conversation);
    const companyName = getConversationCompanyName(conversation, supportState.detail?.client);

    supportThreadHeadEl.innerHTML = `
        <div class="support-thread__compact">
            <div class="support-thread__title-block">
                <h3>${escapeHtml(companyName)}</h3>
                <p>${escapeHtml(requestTitle)}</p>
            </div>
            <div class="support-thread__meta support-thread__meta--compact">
                <span class="support-badge" data-status="${escapeHtml(conversation.status)}">${escapeHtml(conversation.status_label)}</span>
                <span class="support-priority" data-priority="${escapeHtml(conversation.prioridade)}">${escapeHtml(conversation.prioridade_label)}</span>
                <span class="support-sla-pill" data-sla="${getSlaMeta(conversation).state}">${escapeHtml(getSlaMeta(conversation).label)}</span>
                <span class="support-thread__inline-meta">aberta há ${escapeHtml(formatOpenTime(conversation.created_ts))}</span>
            </div>
        </div>
    `;
}

function renderMessages(messages = [], options = {}) {
    if (!supportMessagesEl) return;
    if (!messages.length) {
        supportMessagesEl.innerHTML = `
            <div class="support-thread__empty">
                <i class="fa-solid fa-comment-dots"></i>
                <strong>A conversa ainda não tem histórico</strong>
                <p>Assim que o cliente ou o suporte enviar mensagens, o histórico aparecerá aqui.</p>
            </div>
        `;
        return;
    }

    const hiddenCount = Math.max(0, (supportState.detail?.messages?.length || 0) - messages.length);
    let previousDivider = "";
    const bodyHtml = messages.map((message) => {
        const identity = getMessageIdentity(message);
        const divider = formatDayDivider(message.created_at);
        const showDivider = divider !== previousDivider;
        previousDivider = divider;
        return `
            ${showDivider ? `<div class="support-message-divider"><span>${escapeHtml(divider)}</span></div>` : ""}
            <article class="support-message is-${escapeHtml(message.sender_type)}" data-role="${escapeHtml(identity.roleKey)}">
                <div class="support-message__avatar">
                    <i class="fa-solid ${message.sender_type === "client" ? "fa-building" : message.sender_type === "admin" ? "fa-headset" : message.sender_type === "bot" ? "fa-robot" : "fa-gear"}"></i>
                </div>
                <div class="support-message__content">
                    <div class="support-message__bubble">
                        <div class="support-message__label-row">
                            <strong class="support-message__label">${escapeHtml(identity.name)}</strong>
                            <span class="support-message__role" data-role="${escapeHtml(identity.roleKey)}">${escapeHtml(identity.role)}</span>
                        </div>
                        ${message.body ? `<div class="support-message__body">${escapeHtml(message.body).replace(/\n/g, "<br>")}</div>` : ""}
                        ${message.attachment_url ? `
                            <a class="support-message__attachment" href="${escapeHtml(message.attachment_url)}" target="_blank" rel="noopener">
                                <i class="fa-solid fa-paperclip"></i> ${escapeHtml(message.attachment_name || "Abrir anexo")}
                            </a>
                        ` : ""}
                        <div class="support-message__stamp">
                            ${identity.email ? `<span class="support-message__email">${escapeHtml(identity.email)}</span>` : ""}
                            <span class="support-message__time">${escapeHtml(formatMessageStamp(message.created_at))}</span>
                        </div>
                    </div>
                </div>
            </article>
        `;
    }).join("");

    supportMessagesEl.innerHTML = `
        ${hiddenCount > 0 ? `<button type="button" class="support-history-loader" data-support-load-older="1">Ver ${hiddenCount} mensagem(ns) anterior(es)</button>` : ""}
        ${bodyHtml}
        <div class="support-thread__end-spacer" aria-hidden="true"></div>
    `;

    if (options.preserveFromTop) {
        const delta = supportMessagesEl.scrollHeight - options.preserveFromTop.previousHeight;
        supportMessagesEl.scrollTop = delta + options.preserveFromTop.previousTop;
        return;
    }

    if (typeof options.preserveScrollTop === "number") {
        supportMessagesEl.scrollTop = options.preserveScrollTop;
        return;
    }

    if (options.scrollToBottom !== false) {
        scheduleThreadBottomAlignment();
    }
}

function renderClientInfo(client, conversation) {
    if (!supportClientInfoEl) return;
    if (!client || !conversation) {
        closeSupportPasswordResetModal();
        supportClientInfoEl.innerHTML = `
            <div class="support-client__empty">
                <i class="fa-solid fa-building"></i>
                <p>Selecione uma conversa para carregar dados da conta.</p>
            </div>
        `;
        return;
    }

    const owner = getOwnerIdentity(conversation);
    const automationStatus = conversation.automacao_ativa ? "Automação ativa" : "Automação pausada";
    const channel = deriveChannel(conversation);
    const requesterName = getConversationRequesterName(conversation, client);
    const companyName = client.empresa || conversation.empresa || requesterName;
    const contactEmail = client.email || "Sem email cadastrado";
    const contactPhone = client.numero || "Sem telefone cadastrado";
    const handlerName = conversation.handler_name || owner.name || "Fila geral";
    const finalizerName = conversation.finalizer_name || "Não finalizado";
    const ticketsHandled = Number(conversation.tickets_attended_count || 0);
    const finalizedAt = conversation.resolved_at ? formatDateTime(conversation.resolved_at) : "Em andamento";
    const passwordResetActive = Boolean(client.senha_temporaria_ativa);
    const passwordResetStatus = passwordResetActive ? "Temporária ativa" : "Regular";
    const passwordResetRequired = passwordResetActive ? "Pendente no próximo login" : "Sem pendência";
    const passwordResetGeneratedAt = client.senha_temporaria_gerada_em
        ? formatDateTime(client.senha_temporaria_gerada_em)
        : "Nenhuma ativa";
    const passwordResetTarget = conversation.cliente_email || client.email || "Usuário principal da conta";

    supportClientInfoEl.innerHTML = `
        <section class="support-context-hero">
            <span class="support-context-kicker">Solicitante</span>
            <h4>${escapeHtml(requesterName)}</h4>
            <p>${escapeHtml(companyName)}</p>
            <div class="support-context-hero__meta">
                <div class="support-context-hero__meta-item">
                    <strong>Canal</strong>
                    <span>${escapeHtml(channel.label)}</span>
                </div>
                <div class="support-context-hero__meta-item">
                    <strong>Email</strong>
                    <span>${escapeHtml(contactEmail)}</span>
                </div>
                <div class="support-context-hero__meta-item">
                    <strong>Telefone</strong>
                    <span>${escapeHtml(contactPhone)}</span>
                </div>
                <div class="support-context-hero__meta-item">
                    <strong>Responsável</strong>
                    <span>${escapeHtml(handlerName)}</span>
                </div>
            </div>
        </section>

        <section class="support-context-section support-context-section--static">
            <div class="support-context-section__heading">
                <strong>Conta</strong>
                <span>Cadastro e assinatura</span>
            </div>
            <div class="support-context-section__body">
                <div class="support-context-grid">
                    <div class="support-context-stat"><strong>Email</strong>${escapeHtml(client.email || "Não informado")}</div>
                    <div class="support-context-stat"><strong>Telefone</strong>${escapeHtml(client.numero || "Não informado")}</div>
                    <div class="support-context-stat"><strong>Plano</strong>${escapeHtml(client.plano_label || client.plano || "Sem plano")}</div>
                    <div class="support-context-stat"><strong>Status</strong>${escapeHtml(client.status_assinatura_label || "Pendente")}</div>
                    <div class="support-context-stat"><strong>Último login</strong>${escapeHtml(formatDateTime(client.ultimo_login))}</div>
                    <div class="support-context-stat"><strong>Usuários</strong>${Number(client.total_usuarios || 0)}</div>
                </div>
            </div>
        </section>

        <section class="support-context-section support-context-section--static">
            <div class="support-context-section__heading">
                <strong>Acesso</strong>
                <span>Senha temporária com troca obrigatória</span>
            </div>
            <div class="support-context-section__body">
                <div class="support-context-action">
                    <strong>Redefinição assistida</strong>
                    <p>A senha atual é invalidada imediatamente. O cliente recebe uma senha temporária e precisa criar uma nova antes de voltar ao sistema.</p>
                    <button
                        type="button"
                        class="admin-support-btn admin-support-btn--ghost"
                        data-support-action="reset-password"
                        data-support-requires-ticket="1"
                    >
                        Redefinir senha
                    </button>
                </div>
                <div class="support-context-grid">
                    <div class="support-context-stat"><strong>Troca obrigatória</strong>${escapeHtml(passwordResetRequired)}</div>
                    <div class="support-context-stat"><strong>Senha temporária</strong>${escapeHtml(passwordResetStatus)}</div>
                    <div class="support-context-stat"><strong>Gerada em</strong>${escapeHtml(passwordResetGeneratedAt)}</div>
                    <div class="support-context-stat"><strong>Usuário alvo</strong>${escapeHtml(passwordResetTarget)}</div>
                </div>
            </div>
        </section>

        <section class="support-context-section support-context-section--static">
            <div class="support-context-section__heading">
                <strong>Histórico</strong>
                <span>Tickets e sinais recentes</span>
            </div>
            <div class="support-context-section__body">
                <div class="support-context-grid">
                    <div class="support-context-stat"><strong>Tickets totais</strong>${Number(client.historico_total || 0)}</div>
                    <div class="support-context-stat"><strong>Resolvidos</strong>${Number(client.historico_resolvidos || 0)}</div>
                    <div class="support-context-stat"><strong>Ativos</strong>${Number(client.historico_ativos || 0)}</div>
                    <div class="support-context-stat"><strong>Problemas 7d</strong>${Number(client.problemas_7d || 0)} evento(s)</div>
                    <div class="support-context-stat"><strong>Bloqueios de login</strong>${Number(client.bloqueios_auth || 0)}</div>
                    <div class="support-context-stat"><strong>Pagamento</strong>${escapeHtml(client.pago_em ? formatDateTime(client.pago_em) : "Não informado")}</div>
                </div>
            </div>
        </section>

        <section class="support-context-section support-context-section--static">
            <div class="support-context-section__heading">
                <strong>Atendimento</strong>
                <span>Ownership e finalização do ticket</span>
            </div>
            <div class="support-context-section__body">
                <div class="support-context-grid">
                    <div class="support-context-stat"><strong>Responsável do atendimento</strong>${escapeHtml(handlerName)}</div>
                    <div class="support-context-stat"><strong>Responsável da finalização</strong>${escapeHtml(finalizerName)}</div>
                    <div class="support-context-stat"><strong>Finalizado em</strong>${escapeHtml(finalizedAt)}</div>
                    <div class="support-context-stat"><strong>Tickets atendidos</strong>${ticketsHandled}</div>
                </div>
            </div>
        </section>

        <section class="support-context-section support-context-section--static">
            <div class="support-context-section__heading">
                <strong>Automação</strong>
                <span>Fluxo e ownership</span>
            </div>
            <div class="support-context-section__body">
                <div class="support-context-grid">
                    <div class="support-context-stat"><strong>Automação</strong>${escapeHtml(automationStatus)}</div>
                    <div class="support-context-stat"><strong>Entrada</strong>${conversation.iniciado_por_automacao ? "Automação" : "Manual"}</div>
                    <div class="support-context-stat"><strong>Dono atual</strong>${escapeHtml(owner.name)}</div>
                    <div class="support-context-stat"><strong>Tempo aberto</strong>${escapeHtml(formatOpenTime(conversation.created_ts))}</div>
                </div>
            </div>
        </section>
    `;

    if (supportAccountPlanEl) {
        const desiredValue = client.plano || supportState.plans[0] || "premium";
        supportAccountPlanEl.value = supportState.plans.includes(desiredValue) ? desiredValue : supportState.plans[0] || "premium";
    }
    if (supportReplyStatusEl) supportReplyStatusEl.value = conversation.status || "aguardando_cliente";
    if (supportReplyPriorityEl) supportReplyPriorityEl.value = conversation.prioridade || "normal";
    if (supportReplyTakeOverEl) supportReplyTakeOverEl.checked = false;
}

function renderDetail(detail) {
    const previousConversationId = supportState.detail?.conversation?.id || null;
    const previousMessageCount = supportState.detail?.messages?.length || 0;
    const previousScrollTop = supportMessagesEl?.scrollTop || 0;
    const stickToBottom = supportMessagesEl
        ? Math.abs((supportMessagesEl.scrollHeight - supportMessagesEl.clientHeight) - supportMessagesEl.scrollTop) <= 40
        : true;

    supportState.detail = detail;
    if (Array.isArray(detail?.plans) && detail.plans.length) {
        supportState.plans = detail.plans;
    }
    if (detail?.current_operator) {
        applyCurrentOperator(detail.current_operator);
    }

    const conversation = detail?.conversation || null;
    const client = detail?.client || null;
    const nextConversationId = conversation?.id || null;
    const nextMessageCount = detail?.messages?.length || 0;
    const inheritedSignature = String(conversation?.handler_name || "").trim();

    if (!conversation || nextConversationId !== previousConversationId) {
        closeSupportPasswordResetModal();
    }

    if (inheritedSignature && inheritedSignature.toLowerCase() !== "fila geral") {
        setSelectedReplySignature(inheritedSignature);
    } else if (nextConversationId !== previousConversationId) {
        setSelectedReplySignature("");
    }

    if (nextConversationId !== previousConversationId) {
        supportState.renderedMessageCount = Math.min(nextMessageCount, supportState.messageBatchSize);
    } else if (nextMessageCount) {
        const currentRendered = supportState.renderedMessageCount || supportState.messageBatchSize;
        supportState.renderedMessageCount = Math.min(nextMessageCount, Math.max(currentRendered, supportState.messageBatchSize));
    } else {
        supportState.renderedMessageCount = 0;
    }

    renderThreadHead(conversation);
    renderMessages(getVisibleMessages(), {
        scrollToBottom: nextConversationId !== previousConversationId || stickToBottom || nextMessageCount > previousMessageCount,
        preserveScrollTop: nextConversationId === previousConversationId && !stickToBottom ? previousScrollTop : undefined,
    });
    renderClientInfo(client, conversation);
    syncActionLabels(conversation);
    setReplyEnabled(Boolean(conversation));
    restoreDraftForConversation(conversation?.id || null);
    updateAttachmentLabel();
    if (nextConversationId && (nextConversationId !== previousConversationId || stickToBottom || nextMessageCount > previousMessageCount)) {
        scheduleThreadBottomAlignment();
    }
}

async function loadConversationDetail(id, silent = false) {
    if (!id) {
        renderDetail(null);
        return;
    }

    if (!silent) {
        renderDetailSkeleton();
    }

    try {
        const response = await fetch(`/api/admin/support/conversations/${id}`);
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.erro || "Não foi possível carregar o ticket.");
        }
        renderDetail(data);
    } catch (error) {
        if (!silent) {
            notify(error.message || "Falha ao carregar a conversa.", "error");
        }
    }
}

async function syncConversationViewport(preserveSelection = true, emptyMessage = "Nenhum ticket encontrado com os filtros atuais.") {
    applyLocalFilters();
    renderOperationalSignals();
    updateQueuePanelCount();
    renderConversationList();

    if (!supportState.conversations.length) {
        supportState.selectedId = null;
        renderDetail(null);
        updateQueueState(emptyMessage, "empty");
        setMobileStage("queue");
        return false;
    }

    if (!preserveSelection || !supportState.conversations.some((item) => item.id === supportState.selectedId)) {
        supportState.selectedId = supportState.conversations[0]?.id || null;
    }

    updateQueueState(`${supportState.conversations.length} ticket(s) exibido(s) na fila.`, "ready");
    await loadConversationDetail(supportState.selectedId, true);
    renderConversationList();
    updateQueuePanelCount();
    return true;
}

async function loadConversations(preserveSelection = true) {
    renderQueueSkeleton();
    updateQueueState("Atualizando fila...", "loading");

    const params = new URLSearchParams({
        q: (supportCenterSearchEl?.value || "").trim(),
        status: supportCenterStatusFilterEl?.value || "todos",
        priority: supportCenterPriorityFilterEl?.value || "todas",
        limit: "100",
    });

    try {
        const response = await fetch(`/api/admin/support/conversations?${params.toString()}`);
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.erro || "Não foi possível carregar a fila.");
        }

        supportState.rawConversations = Array.isArray(data.conversations) ? data.conversations : [];
        if (data.current_operator) {
            applyCurrentOperator(data.current_operator);
        }
        renderKpis(data.kpis || {});
        await syncConversationViewport(preserveSelection, "Nenhum ticket na fila com os filtros aplicados.");
    } catch (error) {
        updateQueueState(error.message || "Falha ao carregar a fila de suporte.", "error");
        notify(error.message || "Falha ao carregar a fila.", "error");
        renderDetail(null);
    }
}

async function updateConversationMeta(payload, successMessage = "") {
    const conversation = currentConversation();
    if (!conversation) return;

    const response = await fetch(`/api/admin/support/conversations/${conversation.id}/meta`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            ...payload,
            operator_alias: activeSignatureName(),
        }),
    });
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.erro || "Não foi possível atualizar o ticket.");
    }
    renderDetail(data);
    await loadConversations(true);
    if (successMessage) notify(successMessage, "success");
}

async function sendReply(event) {
    event.preventDefault();
    const conversation = currentConversation();
    if (!conversation) return;

    const replyMode = supportState.pendingReplyMode;
    supportState.pendingReplyMode = "send";
    const selectedSignature = await ensureReplySignatureSelected();
    if (!selectedSignature) return;

    const message = (supportReplyInputEl?.value || "").trim();
    const attachment = supportReplyAttachmentEl?.files?.[0];
    if (!message && !attachment) {
        notify("Digite uma resposta ou envie um arquivo.", "warning");
        return;
    }

    const statusValue = replyMode === "resolve" ? "resolvido" : (supportReplyStatusEl?.value || "aguardando_cliente");
    const formData = new FormData();
    formData.append("message", message);
    formData.append("status", statusValue);
    formData.append("priority", supportReplyPriorityEl?.value || "normal");
    formData.append("take_over", (supportReplyTakeOverEl?.checked || selectedSignature) ? "1" : "0");
    formData.append("automation_active", conversation.automacao_ativa ? "1" : "0");
    formData.append("operator_alias", selectedSignature);
    if (attachment) {
        formData.append("attachment", attachment);
    }

    if (btnSupportReplySend) btnSupportReplySend.disabled = true;
    if (btnSupportSendResolve) btnSupportSendResolve.disabled = true;

    try {
        const response = await fetch(`/api/admin/support/conversations/${conversation.id}/reply`, {
            method: "POST",
            body: formData,
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.erro || "Não foi possível enviar a resposta.");
        }
        clearDraftForConversation(conversation.id);
        if (supportReplyInputEl) supportReplyInputEl.value = "";
        if (supportReplyAttachmentEl) supportReplyAttachmentEl.value = "";
        if (supportReplyTakeOverEl) supportReplyTakeOverEl.checked = false;
        setSelectedReplySignature("");
        if (supportReplyTemplateEl) supportReplyTemplateEl.value = "";
        syncTypingIndicator();
        updateAttachmentLabel();
        renderDetail(data);
        await loadConversations(true);
    } catch (error) {
        notify(error.message || "Falha ao enviar a resposta.", "error");
    } finally {
        setReplyEnabled(Boolean(currentConversation()));
    }
}

async function executeAccountAction(action) {
    const conversation = currentConversation();
    const empresa = currentCompany();
    if (!conversation || !empresa) return;

    const plano = supportAccountPlanEl?.value || "premium";
    const message = action === "activate_plan"
        ? `Deseja ativar manualmente o plano ${plano} para ${empresa}?`
        : `Deseja desbloquear os logins da conta ${empresa}?`;

    const ok = typeof window.showConfirm === "function"
        ? await window.showConfirm(message)
        : window.confirm(message);
    if (!ok) return;

    const response = await fetch("/api/admin/support/actions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ empresa, action, plano }),
    });
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.erro || "Não foi possível executar a ação da conta.");
    }
    notify(data.message || "Ação executada.", "success");
    await loadConversationDetail(conversation.id, true);
    await loadConversations(true);
}

async function handleSupportAction(action) {
    const conversation = currentConversation();
    if (!conversation) return;

    switch (action) {
        case "takeover":
            await updateConversationMeta({ take_over: true, automation_active: false }, "Ticket assumido manualmente.");
            break;
        case "toggle-automation":
            await updateConversationMeta(
                { automation_active: !conversation.automacao_ativa },
                conversation.automacao_ativa ? "Automação pausada para este ticket." : "Automação reativada para este ticket."
            );
            break;
        case "resolve":
            await updateConversationMeta({ status: "resolvido" }, "Ticket encerrado.");
            break;
        case "escalate":
            await updateConversationMeta(
                { priority: "critica", status: conversation.status === "resolvido" ? "pendente" : conversation.status },
                "Ticket escalado para prioridade crítica."
            );
            break;
        case "transfer":
            if (supportReplyStatusEl) supportReplyStatusEl.value = "pendente";
            if (supportReplyTakeOverEl) supportReplyTakeOverEl.checked = false;
            if (supportReplyInputEl) {
                supportReplyInputEl.value = "Estou transferindo este atendimento para a fila especializada. Já deixei o contexto consolidado e volto com a próxima atualização assim que o responsável assumir.";
                saveDraftForConversation(conversation.id, supportReplyInputEl.value);
                supportReplyInputEl.focus();
                supportReplyInputEl.setSelectionRange(supportReplyInputEl.value.length, supportReplyInputEl.value.length);
            }
            syncTypingIndicator();
            setMobileStage("thread");
            notify("Rascunho de transferência preparado. Revise a mensagem e envie para concluir o handoff.", "info");
            break;
        case "copy-summary": {
            const summary = buildConversationSummary(conversation, supportState.detail?.client, supportState.detail?.messages || []);
            try {
                await navigator.clipboard.writeText(summary);
                notify("Resumo do ticket copiado para a área de transferência.", "success");
            } catch (_error) {
                notify("Não foi possível copiar o resumo automaticamente.", "warning");
            }
            break;
        }
        case "activate-plan":
            await executeAccountAction("activate_plan");
            break;
        case "unlock-login":
            await executeAccountAction("unlock_login");
            break;
        case "reset-password":
            openSupportPasswordResetModal();
            break;
        default:
            break;
    }
}

function bindEvents() {
    btnSupportCenterRefresh?.addEventListener("click", () => loadConversations(true));

    btnSupportNewTicket?.addEventListener("click", () => {
        supportCenterSearchEl?.focus();
        notify("Os tickets entram automaticamente a partir das interações do cliente. Use a busca para localizar uma conta existente.", "info");
    });

    supportCenterStatusFilterEl?.addEventListener("change", () => loadConversations(false));
    supportCenterPriorityFilterEl?.addEventListener("change", () => loadConversations(false));
    supportCenterSortFilterEl?.addEventListener("change", () => {
        syncConversationViewport(true, "Nenhum ticket encontrado para esta ordenação.");
    });
    supportCenterChannelFilterEl?.addEventListener("change", async () => {
        await syncConversationViewport(true, "Nenhum ticket no canal selecionado.");
    });

    supportCenterSearchEl?.addEventListener("input", () => {
        if (supportState.searchTimer) clearTimeout(supportState.searchTimer);
        supportState.searchTimer = window.setTimeout(() => loadConversations(false), 260);
    });

    supportConversationListEl?.addEventListener("click", (event) => {
        const item = event.target.closest("[data-conversation-id]");
        if (!item) return;
        saveDraftForConversation(supportState.selectedId, supportReplyInputEl?.value || "");
        supportState.selectedId = Number(item.getAttribute("data-conversation-id"));
        renderConversationList();
        renderDetailSkeleton();
        if (isCompactViewport()) {
            setMobileStage("thread");
        }
        loadConversationDetail(supportState.selectedId);
    });

    supportMessagesEl?.addEventListener("click", (event) => {
        const olderButton = event.target.closest("[data-support-load-older]");
        if (!olderButton) return;
        revealOlderMessages();
    });

    supportMessagesEl?.addEventListener("scroll", () => {
        if (supportMessagesEl.scrollTop <= 48 && canLoadOlderMessages()) {
            revealOlderMessages();
        }
    });

    supportQuickRepliesEl?.addEventListener("click", (event) => {
        const button = event.target.closest("[data-quick-reply]");
        if (!button || !supportReplyInputEl || supportReplyInputEl.disabled) return;
        const text = button.getAttribute("data-quick-reply") || "";
        applyReplyText(text, "replace");
    });

    supportReplyTemplateEl?.addEventListener("change", () => {
        const key = supportReplyTemplateEl.value;
        const templateFactory = replyTemplates[key];
        if (!templateFactory || !supportReplyInputEl || supportReplyInputEl.disabled) return;
        applyReplyText(templateFactory(), "append");
    });

        supportReplyInputEl?.addEventListener("input", () => {
        if (applySlashCommandIfNeeded()) return;
        syncTypingIndicator();
        saveDraftForConversation(currentConversation()?.id, supportReplyInputEl.value || "");
    });

    supportReplyAttachmentEl?.addEventListener("change", updateAttachmentLabel);

    supportReplyFormEl?.addEventListener("submit", sendReply);

    supportPasswordResetModalEl?.querySelectorAll("[data-support-password-close='true']").forEach((element) => {
        element.addEventListener("click", closeSupportPasswordResetModal);
    });

    btnSupportPasswordResetSubmit?.addEventListener("click", submitSupportPasswordReset);
    btnSupportPasswordResetCopy?.addEventListener("click", () => {
        copySupportPasswordResetValue(supportPasswordResetState.temporaryPassword, "Senha copiada.");
    });
    btnSupportPasswordResetDone?.addEventListener("click", closeSupportPasswordResetModal);
    btnSupportPasswordResetSecondary?.addEventListener("click", async () => {
        const mode = btnSupportPasswordResetSecondary.dataset.mode || "fill-chat";
        if (mode === "copy-message") {
            await copySupportPasswordResetValue(supportPasswordResetState.chatMessage, "Mensagem copiada.");
            return;
        }
        if (!supportPasswordResetState.chatMessage) {
            notify("A mensagem pronta do chat não está disponível.", "warning");
            return;
        }
        applyReplyText(supportPasswordResetState.chatMessage, "replace");
        if (supportReplyStatusEl) supportReplyStatusEl.value = "aguardando_cliente";
        setMobileStage("thread");
        closeSupportPasswordResetModal();
        notify("Mensagem pronta colocada no chat. Revise e envie quando quiser.", "success");
    });

    btnSupportSendResolve?.addEventListener("click", () => {
        supportState.pendingReplyMode = "resolve";
        supportReplyFormEl?.requestSubmit();
    });

    document.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-support-action]");
        if (!button || button.disabled) return;
        try {
            await handleSupportAction(button.dataset.supportAction);
        } catch (error) {
            notify(error.message || "Falha ao executar a ação.", "error");
        }
    });

    document.querySelectorAll("[data-kpi-filter]").forEach((button) => {
        button.addEventListener("click", () => {
            const status = button.getAttribute("data-kpi-filter") || "todos";
            if (supportCenterStatusFilterEl) supportCenterStatusFilterEl.value = status;
            loadConversations(false);
        });
    });

    supportQuickFilterButtons().forEach((button) => {
        button.addEventListener("click", async () => {
            setQueueMode(button.dataset.supportQueueMode || "all");
            syncStatusFilterWithQueueMode(button.dataset.supportQueueMode || "all");
            await syncConversationViewport(true, "Nenhum ticket encontrado neste recorte operacional.");
        });
    });

    supportMobileStageButtons.forEach((button) => {
        button.addEventListener("click", () => {
            setMobileStage(button.dataset.supportMobileStage || "queue");
        });
    });

    document.addEventListener("keydown", (event) => {
        const target = event.target;
        const tagName = target?.tagName || "";
        const isTextField = target?.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(tagName);

        if (event.key === "Escape" && supportPasswordResetModalEl?.classList.contains("is-open")) {
            event.preventDefault();
            closeSupportPasswordResetModal();
            return;
        }

        if (event.key === "Enter" && supportReplyInputEl && document.activeElement === supportReplyInputEl && !supportReplyInputEl.disabled) {
            event.preventDefault();
            if (event.shiftKey || event.ctrlKey || event.metaKey) {
                supportState.pendingReplyMode = "resolve";
            }
            supportReplyFormEl?.requestSubmit();
            return;
        }

        if (!isTextField && event.key === "/") {
            event.preventDefault();
            supportCenterSearchEl?.focus();
            supportCenterSearchEl?.select();
        }
    });
}

function startAutoRefresh() {
    if (supportState.refreshTimer) clearInterval(supportState.refreshTimer);
    supportState.refreshTimer = window.setInterval(async () => {
        await loadConversations(true);
    }, 15000);
}

document.addEventListener("DOMContentLoaded", async () => {
    renderQuickReplies();
    bindEvents();
    setReplyEnabled(false);
    setQueueMode("pending");
    syncStatusFilterWithQueueMode("pending");
    setMobileStage("queue");
    updateAttachmentLabel();
    updateDraftState();
    await loadConversations(false);
    startAutoRefresh();
});
