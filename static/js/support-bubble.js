(function () {
  const SUPPORT_BUBBLE_ID = "support-bubble";
  const SUPPORT_MENU_ID = "support-menu";
  const SUPPORT_CHAT_WIDGET_ID = "support-chat-widget";
  const TUTORIAL_URL = "/tutorial";
  const FAQ_URL = "/faq";
  const STORAGE_KEY = "goagendy_support_chat_v2";
  const DEFAULT_SUPPORT_WHATSAPP_NUMBER = "";
  const DEFAULT_SUPPORT_EMAIL = "";
  const DEFAULT_SUPPORT_WHATSAPP_LINK = "";
  const HUMAN_SUPPORT_WAITING_MESSAGE = "Perfeito. Ja encaminhei seu atendimento para nossa equipe. Aguarde um instante que alguem vai responder por aqui.";
  const SUPPORT_WELCOME_MESSAGE = "Ola 👋 Sou o suporte da Goagendy. Como posso te ajudar hoje?";
  const SUPPORT_HUMAN_HINT_MESSAGE = 'NENHUMA DAS OPCOES? CONVERSE COM NOSSO SUPORTE\nBASTA DIGITAR "SUPORTE"';

  function getMetaContent(name) {
    const el = document.querySelector(`meta[name="${name}"]`);
    return String(el?.getAttribute("content") || "").trim();
  }

  function onlyDigits(text) {
    return String(text || "").replace(/\D+/g, "");
  }

  function normalizeWhatsappLink(number, link) {
    if (link) return link;
    let digits = onlyDigits(number);
    if (!digits) return "";
    if (!digits.startsWith("55")) digits = `55${digits}`;
    return `https://wa.me/${digits}`;
  }

  const SUPPORT_WHATSAPP_NUMBER = getMetaContent("support-whatsapp-number") || DEFAULT_SUPPORT_WHATSAPP_NUMBER;
  const SUPPORT_EMAIL = getMetaContent("support-email") || DEFAULT_SUPPORT_EMAIL;
  const SUPPORT_WHATSAPP_LINK = normalizeWhatsappLink(
    SUPPORT_WHATSAPP_NUMBER,
    getMetaContent("support-whatsapp-link")
  );

  const state = {
    isMenuOpen: false,
    isChatOpen: false,
    pollTimer: null,
    automationLocked: false,
    humanOperatorName: "",
    unreadCount: 0,
    hasHydratedOnce: false,
    audioContext: null,
    messages: [],
    lastIntent: "",
    lastQuestionType: "",
    activeFlow: "",
    flowStep: 0,
    diagnostics: {
      screen: "",
      action: "",
      errorMessage: ""
    }
  };

  function escapeHtml(text) {
    return String(text || "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatTime(ts) {
    const d = ts ? new Date(ts) : new Date();
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    return `${hh}:${mm}`;
  }

  function loadMessages() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(parsed)) return [];
      return parsed
        .filter((m) => m && (m.sender === "user" || m.sender === "bot") && typeof m.text === "string")
        .map((m, i) => ({
          id: Number.isFinite(Number(m.id)) ? Number(m.id) : i + 1,
          sender: m.sender,
          senderLabel: typeof m.senderLabel === "string" ? m.senderLabel : "",
          text: m.text,
          timestamp: m.timestamp || new Date().toISOString()
        }));
    } catch (_) {
      return [];
    }
  }

  function saveMessages() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state.messages));
    } catch (_) {
      // ignore
    }
  }

  function messageKey(message) {
    return `${Number(message?.id) || 0}::${String(message?.timestamp || "")}::${String(message?.text || "")}`;
  }

  function updateBubbleBadge() {
    const bubble = document.getElementById(SUPPORT_BUBBLE_ID);
    if (!bubble) return;
    let badge = bubble.querySelector(".support-bubble__badge");
    if (!badge) {
      badge = document.createElement("span");
      badge.className = "support-bubble__badge";
      bubble.appendChild(badge);
    }
    const count = Math.max(0, Number(state.unreadCount || 0));
    badge.textContent = count > 99 ? "99+" : String(count);
    badge.hidden = count <= 0;
  }

  function clearUnreadMessages() {
    state.unreadCount = 0;
    updateBubbleBadge();
  }

  function ensureAudioContext() {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return null;
    if (!state.audioContext) {
      state.audioContext = new AudioCtx();
    }
    return state.audioContext;
  }

  async function unlockNotificationAudio() {
    const ctx = ensureAudioContext();
    if (!ctx) return;
    if (ctx.state === "suspended") {
      try {
        await ctx.resume();
      } catch (_error) {
        // ignore audio resume failures
      }
    }
  }

  async function playNotificationSound() {
    const ctx = ensureAudioContext();
    if (!ctx) return;
    if (ctx.state === "suspended") {
      try {
        await ctx.resume();
      } catch (_error) {
        return;
      }
    }
    try {
      const oscillator = ctx.createOscillator();
      const gain = ctx.createGain();
      oscillator.type = "sine";
      oscillator.frequency.setValueAtTime(880, ctx.currentTime);
      oscillator.frequency.exponentialRampToValueAtTime(660, ctx.currentTime + 0.18);
      gain.gain.setValueAtTime(0.0001, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.12, ctx.currentTime + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.22);
      oscillator.connect(gain);
      gain.connect(ctx.destination);
      oscillator.start(ctx.currentTime);
      oscillator.stop(ctx.currentTime + 0.24);
    } catch (_error) {
      // ignore audio playback failures
    }
  }

  function syncConversationState(conversation) {
    const automationActive = conversation?.automacao_ativa !== false;
    const assumedBy = String(conversation?.atendimento_assumido_por || "").trim();
    state.automationLocked = !automationActive || Boolean(assumedBy);
    state.humanOperatorName = assumedBy;
  }

  function replaceMessages(messages) {
    const previousMessages = Array.isArray(state.messages) ? state.messages : [];
    state.messages = Array.isArray(messages) ? messages : [];
    const hasGreeting = state.messages.some((message) => String(message?.text || "").trim() === SUPPORT_WELCOME_MESSAGE);
    const hasHint = state.messages.some((message) => String(message?.text || "").trim() === SUPPORT_HUMAN_HINT_MESSAGE);
    if (hasGreeting && !hasHint) {
      state.messages.push({
        id: state.messages.reduce((acc, message) => Math.max(acc, Number(message?.id) || 0), 0) + 1,
        sender: "bot",
        senderLabel: "",
        text: SUPPORT_HUMAN_HINT_MESSAGE,
        timestamp: new Date().toISOString()
      });
    }
    if (state.hasHydratedOnce) {
      const knownKeys = new Set(previousMessages.map(messageKey));
      const incomingBotMessages = state.messages.filter((message) => {
        if (message.sender !== "bot") return false;
        return !knownKeys.has(messageKey(message));
      });
      if (incomingBotMessages.length && !state.isChatOpen) {
        state.unreadCount += incomingBotMessages.length;
        updateBubbleBadge();
        playNotificationSound();
      } else if (state.isChatOpen) {
        clearUnreadMessages();
      }
    } else {
      state.hasHydratedOnce = true;
    }
    saveMessages();
    renderMessages();
    scrollToBottom();
  }

  function buildInitialBotMessages() {
    return [
      {
        id: 1,
        sender: "bot",
        senderLabel: "",
        text: SUPPORT_WELCOME_MESSAGE,
        timestamp: new Date().toISOString()
      },
      {
        id: 2,
        sender: "bot",
        senderLabel: "",
        text: SUPPORT_HUMAN_HINT_MESSAGE,
        timestamp: new Date().toISOString()
      }
    ];
  }

  function clearChatStorageOnPageLoad() {
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch (_) {
      // ignore
    }
  }

  function nextId() {
    const max = state.messages.reduce((acc, m) => Math.max(acc, Number(m.id) || 0), 0);
    return max + 1;
  }

  function addMessage(sender, text, options = {}) {
    const clean = String(text || "").trim();
    if (!clean) return;
    state.messages.push({
      id: nextId(),
      sender,
      senderLabel: String(options.senderLabel || "").trim(),
      text: clean,
      timestamp: new Date().toISOString()
    });
    saveMessages();
    renderMessages();
    scrollToBottom();
  }

  function ensureTutorialInMenus() {
    document.querySelectorAll(".menu-lateral ul").forEach((ul) => {
      if (ul.querySelector(`a[href="${TUTORIAL_URL}"]`)) return;
      const li = document.createElement("li");
      li.innerHTML = `<a href="${TUTORIAL_URL}"><i class="fa-solid fa-circle-play"></i> Tutorial</a>`;
      const relatoriosLink = ul.querySelector('a[href="/relatorios"]');
      if (relatoriosLink?.parentElement) {
        relatoriosLink.parentElement.insertAdjacentElement("afterend", li);
      } else {
        ul.appendChild(li);
      }
    });
  }

  function removeLegacySupportModals() {
    document.querySelectorAll("#support-modal").forEach((el) => el.remove());
  }

  function ensureBubble() {
    let bubble = document.getElementById(SUPPORT_BUBBLE_ID);
    if (bubble) return bubble;

    bubble = document.createElement("button");
    bubble.type = "button";
    bubble.id = SUPPORT_BUBBLE_ID;
    bubble.className = "support-bubble";
    bubble.setAttribute("aria-label", "Suporte");
    bubble.innerHTML = '<i class="fa-solid fa-headset"></i><span class="support-tooltip">Suporte</span><span class="support-bubble__badge" hidden>0</span>';
    document.body.appendChild(bubble);
    return bubble;
  }

  function ensureSupportMenu() {
    let menu = document.getElementById(SUPPORT_MENU_ID);
    if (menu) return menu;

    menu = document.createElement("div");
    menu.id = SUPPORT_MENU_ID;
    menu.className = "support-menu";
    menu.setAttribute("aria-hidden", "true");
    const waHref = SUPPORT_WHATSAPP_LINK || "#";
    const mailHref = SUPPORT_EMAIL ? `mailto:${SUPPORT_EMAIL}` : "#";
    menu.innerHTML = `
      <a class="support-menu__item" href="${waHref}" ${SUPPORT_WHATSAPP_LINK ? 'target="_blank" rel="noopener"' : ""}>
        <i class="fa-brands fa-whatsapp"></i>
        WhatsApp
      </a>
      <button type="button" class="support-menu__item" data-open-chat="true">
        <i class="fa-solid fa-comments"></i>
        Chat
      </button>
      <a class="support-menu__item" href="${mailHref}">
        <i class="fa-solid fa-envelope"></i>
        E-mail
      </a>
      <a class="support-menu__item" href="${FAQ_URL}">
        <i class="fa-solid fa-circle-question"></i>
        FAQ
      </a>
    `;
    document.body.appendChild(menu);
    return menu;
  }

  function ensureChatWidget() {
    let widget = document.getElementById(SUPPORT_CHAT_WIDGET_ID);
    if (widget) return widget;

    widget = document.createElement("section");
    widget.id = SUPPORT_CHAT_WIDGET_ID;
    widget.className = "support-chat-widget";
    widget.setAttribute("aria-hidden", "true");
    widget.innerHTML = `
      <div class="support-chat-widget__header">
        <div class="support-chat-widget__title-wrap">
          <strong>Suporte Goagendy</strong>
          <span class="support-chat-widget__online"><i></i>Online agora</span>
        </div>
        <div class="support-chat-widget__controls">
          <button type="button" data-chat-minimize="true" aria-label="Minimizar">_</button>
          <button type="button" data-chat-close="true" aria-label="Fechar">
            <i class="fa-solid fa-xmark"></i>
          </button>
        </div>
      </div>
      <div class="support-chat-widget__messages" id="supportChatMessages"></div>
      <form class="support-chat-widget__footer" id="supportChatForm">
        <input id="supportChatInput" type="text" maxlength="300" placeholder="Sua resposta..." required />
        <button type="submit" aria-label="Enviar">
          <i class="fa-solid fa-paper-plane"></i>
        </button>
      </form>
    `;

    document.body.appendChild(widget);
    return widget;
  }

  function renderMessages() {
    const container = document.getElementById("supportChatMessages");
    if (!container) return;

    container.innerHTML = "";
    state.messages.forEach((msg) => {
      const row = document.createElement("div");
      row.className = `support-chat-msg ${msg.sender === "user" ? "is-user" : "is-bot"}`;
      if (msg.sender === "bot") {
        row.innerHTML = `
          <div class="support-chat-msg__avatar"><i class="fa-solid fa-headset"></i></div>
          <div class="support-chat-msg__content">
            ${msg.senderLabel ? `<div class="support-chat-msg__sender">${escapeHtml(msg.senderLabel)}</div>` : ""}
            <div class="support-chat-msg__bubble">${escapeHtml(msg.text)}</div>
            <span class="support-chat-msg__time">${formatTime(msg.timestamp)}</span>
          </div>
        `;
      } else {
        row.innerHTML = `
          <div class="support-chat-msg__content">
            <div class="support-chat-msg__bubble">${escapeHtml(msg.text)}</div>
            <span class="support-chat-msg__time">${formatTime(msg.timestamp)}</span>
          </div>
        `;
      }
      container.appendChild(row);
    });
  }

  function scrollToBottom() {
    const container = document.getElementById("supportChatMessages");
    if (!container) return;
    container.scrollTop = container.scrollHeight;
  }

  function openMenu() {
    const menu = document.getElementById(SUPPORT_MENU_ID);
    if (!menu) return;
    state.isMenuOpen = true;
    menu.classList.add("is-open");
    menu.setAttribute("aria-hidden", "false");
  }

  function closeMenu() {
    const menu = document.getElementById(SUPPORT_MENU_ID);
    if (!menu) return;
    state.isMenuOpen = false;
    menu.classList.remove("is-open");
    menu.setAttribute("aria-hidden", "true");
  }

  function openChat() {
    const widget = document.getElementById(SUPPORT_CHAT_WIDGET_ID);
    if (!widget) return;
    unlockNotificationAudio();
    state.isChatOpen = true;
    widget.classList.add("is-open");
    widget.setAttribute("aria-hidden", "false");
    clearUnreadMessages();
    scrollToBottom();
    document.getElementById("supportChatInput")?.focus();
    hydrateConversationFromServer();
    startChatPolling();
  }

  function closeChat() {
    const widget = document.getElementById(SUPPORT_CHAT_WIDGET_ID);
    if (!widget) return;
    state.isChatOpen = false;
    widget.classList.remove("is-open");
    widget.setAttribute("aria-hidden", "true");
    stopChatPolling();
  }

  function mergeServerContext(nextContext) {
    if (!nextContext || typeof nextContext !== "object") return;
    if (typeof nextContext.lastIntent === "string") state.lastIntent = nextContext.lastIntent;
    if (typeof nextContext.lastQuestionType === "string") state.lastQuestionType = nextContext.lastQuestionType;
    if (typeof nextContext.activeFlow === "string") state.activeFlow = nextContext.activeFlow;
    if (Number.isFinite(Number(nextContext.flowStep))) state.flowStep = Number(nextContext.flowStep);
    if (nextContext.diagnostics && typeof nextContext.diagnostics === "object") {
      state.diagnostics = {
        screen: String(nextContext.diagnostics.screen || ""),
        action: String(nextContext.diagnostics.action || ""),
        errorMessage: String(nextContext.diagnostics.errorMessage || "")
      };
    }
  }

  async function fetchServerReply(userText) {
    const payload = {
      message: userText,
      path: window.location.pathname || "",
      history: state.messages.slice(-8).map((m) => ({ sender: m.sender, text: m.text })),
      context: {
        lastIntent: state.lastIntent,
        lastQuestionType: state.lastQuestionType,
        activeFlow: state.activeFlow,
        flowStep: state.flowStep,
        diagnostics: state.diagnostics
      }
    };

    const response = await fetch("/api/support-chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (!response.ok) {
      throw new Error(`support-chat-http-${response.status}`);
    }
    const data = await response.json();
    if (data?.conversation && typeof data.conversation === "object") {
      syncConversationState(data.conversation);
    }
    const reply = String(data?.reply || "").trim();
    const silent = Boolean(data?.silent);
    if (!reply && !silent) {
      throw new Error("support-chat-empty-reply");
    }
    mergeServerContext(data?.context);
    return { reply, silent };
  }

  function normalizeServerMessages(messages) {
    return (Array.isArray(messages) ? messages : []).map((message, index) => ({
      id: Number.isFinite(Number(message?.id)) ? Number(message.id) : index + 1,
      sender: String(message?.sender_type || "").toLowerCase() === "client" ? "user" : "bot",
      senderLabel: String(message?.sender_type || "").toLowerCase() === "admin"
        ? `${String(message?.sender_display_name || message?.sender_name || state.humanOperatorName || "Suporte").trim()} | Suporte`
        : "",
      text: String(message?.body || message?.attachment_name || "").trim(),
      timestamp: message?.created_at || new Date().toISOString()
    })).filter((message) => message.text);
  }

  async function hydrateConversationFromServer() {
    try {
      const response = await fetch("/api/support-chat/conversation");
      if (!response.ok) return;
      const data = await response.json();
      syncConversationState(data?.conversation || null);
      const messages = normalizeServerMessages(data?.messages);
      if (messages.length) {
        replaceMessages(messages);
      } else {
        replaceMessages(buildInitialBotMessages());
      }
    } catch (_) {
      // fallback silencioso para o armazenamento local
    }
  }

  function startChatPolling() {
    stopChatPolling();
    state.pollTimer = window.setInterval(() => {
      if (!state.isChatOpen) return;
      hydrateConversationFromServer();
    }, 8000);
  }

  function stopChatPolling() {
    if (!state.pollTimer) return;
    window.clearInterval(state.pollTimer);
    state.pollTimer = null;
  }

  async function reportSupportEvent(eventType, details = {}) {
    try {
      await fetch("/api/support-chat/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_type: String(eventType || "").trim(),
          path: window.location.pathname || "",
          details
        })
      });
    } catch (_) {
      // ignore telemetry failures
    }
  }

  async function autoReply(userText) {
    const input = document.getElementById("supportChatInput");
    const lastUser = [...state.messages].reverse().find((m) => m.sender === "user");
    const text = String(userText || lastUser?.text || input?.value || "").trim();
    if (!text) return;

    try {
      const serverReply = await fetchServerReply(text);
      if (!serverReply.silent && serverReply.reply) {
        addMessage("bot", serverReply.reply);
        if (serverReply.reply.startsWith("Ola! Posso te ajudar com Agenda, Clientes, CRM, Checkout, Servicos, Relatorios, Dashboard, Despesas e Configuracoes.")) {
          addMessage("bot", SUPPORT_HUMAN_HINT_MESSAGE);
        }
      }
      window.setTimeout(() => hydrateConversationFromServer(), 500);
    } catch (err) {
      reportSupportEvent("client_fallback", {
        status: "ok",
        message_len: text.length,
        reply_source: "local",
        error_code: String(err?.message || "support_chat_request_failed").slice(0, 80)
      });
      addMessage("bot", getSmartReply(text));
    }
  }

  function normalizeText(text) {
    return String(text || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^\w\s]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  const INTENTS = [
    { id: "agenda", terms: ["agenda", "agendamento", "agendar", "horario", "horarios", "marcar", "reagendar"] },
    { id: "clientes", terms: ["cliente", "clientes", "cadastro cliente", "telefone cliente", "ficha", "aniversario"] },
    { id: "crm", terms: ["crm", "recorrencia", "reativacao", "relacionamento", "retencao", "retorno de cliente"] },
    { id: "checkout", terms: ["checkout", "check out", "pagamento", "finalizar atendimento", "forma de pagamento"] },
    { id: "servicos", terms: ["servico", "servicos", "duracao", "valor do servico", "preco", "categorias"] },
    { id: "relatorios", terms: ["relatorio", "relatorios", "resultado", "filtro", "analise"] },
    { id: "dashboard", terms: ["dashboard", "indicador", "grafico", "metricas", "painel"] },
    { id: "despesas", terms: ["despesa", "despesas", "gasto", "custos", "custo fixo", "receita", "entrada de caixa"] },
    { id: "configuracoes", terms: ["configuracao", "configuracoes", "permissao", "usuarios", "comissao", "horario de funcionamento", "empresa"] },
    { id: "perfil", terms: ["perfil", "foto", "usuario"] },
    { id: "tutorial", terms: ["tutorial", "como usar", "passo a passo"] },
    { id: "faq", terms: ["faq", "duvida frequente", "pergunta frequente"] },
    { id: "suporte_humano", terms: ["suporte humano", "atendente", "falar com alguem", "falar com suporte", "falar com o suporte", "quero falar com suporte", "whatsapp", "email"] },
    { id: "erro", terms: ["erro", "bug", "travou", "nao funciona", "nao abre"] },
    { id: "curiosidades", terms: ["curiosidade", "curiosidades", "o que o sistema faz", "funcionalidades"] }
  ];

  function hasAny(text, terms) {
    return terms.some((term) => text.includes(term));
  }

  function wantsHumanSupport(q) {
    if (!q) return false;
    if (hasAny(q, ["whatsapp", "zap", "wpp", "atendente", "suporte humano"])) return true;
    return q.includes("suporte") && hasAny(q, ["falar", "contato", "atendimento", "ajuda"]);
  }

  function resetFlow() {
    state.activeFlow = "";
    state.flowStep = 0;
    state.diagnostics = {
      screen: "",
      action: "",
      errorMessage: ""
    };
  }

  function startDiagnosticFlow() {
    state.activeFlow = "diagnostic";
    state.flowStep = 1;
    state.diagnostics = {
      screen: "",
      action: "",
      errorMessage: ""
    };
    return "Vamos resolver isso juntos. Primeiro: em qual tela aconteceu (Agenda, Clientes, Checkout etc)?";
  }

  function handleDiagnosticFlow(userText, q) {
    if (state.activeFlow !== "diagnostic") return "";

    if (hasAny(q, ["cancelar", "parar", "deixa", "esquecer"])) {
      resetFlow();
      return "Sem problemas. Se quiser, posso te orientar por modulo ou acionar suporte humano.";
    }

    if (state.flowStep === 1) {
      state.diagnostics.screen = userText;
      state.flowStep = 2;
      return "Perfeito. O que voce estava tentando fazer quando ocorreu o problema?";
    }

    if (state.flowStep === 2) {
      state.diagnostics.action = userText;
      state.flowStep = 3;
      return "Entendi. Qual foi a mensagem exibida? Se nao apareceu mensagem, responda: sem mensagem.";
    }

    if (state.flowStep === 3) {
      state.diagnostics.errorMessage = userText;
      const screen = state.diagnostics.screen;
      const action = state.diagnostics.action;
      const errorMessage = state.diagnostics.errorMessage;
      resetFlow();
      return `Resumo do diagnostico: tela "${screen}", acao "${action}", mensagem "${errorMessage}". Checklist rapido: 1) atualize a pagina (Ctrl+F5), 2) tente novamente em aba anonima, 3) valide campos obrigatorios e conexao. Se persistir, envie esse resumo no WhatsApp para priorizar o atendimento.`;
    }

    resetFlow();
    return "Vamos reiniciar o diagnostico. Me diga em qual tela aconteceu.";
  }

  function inferPageIntent() {
    const p = (window.location.pathname || "").toLowerCase();
    if (p.includes("/agenda")) return "agenda";
    if (p.includes("/clientes")) return "clientes";
    if (p.includes("/crm")) return "crm";
    if (p.includes("/checkout")) return "checkout";
    if (p.includes("/servicos")) return "servicos";
    if (p.includes("/relatorios")) return "relatorios";
    if (p.includes("/dashboard")) return "dashboard";
    if (p.includes("/despesas")) return "despesas";
    if (p.includes("/config")) return "configuracoes";
    if (p.includes("/perfil")) return "perfil";
    if (p.includes("/tutorial")) return "tutorial";
    if (p.includes("/faq")) return "faq";
    return "";
  }

  function detectIntent(q) {
    const tokens = q.split(" ").filter(Boolean);
    const ranked = INTENTS
      .map((intent) => {
        const score = intent.terms.reduce((acc, term) => {
          if (q.includes(term)) return acc + Math.max(2, term.split(" ").length);
          const termTokens = term.split(" ");
          const overlap = termTokens.filter((tt) => tokens.some((tk) => tk === tt || tk.startsWith(tt) || tt.startsWith(tk))).length;
          return acc + overlap * 0.6;
        }, 0);
        return { id: intent.id, score };
      })
      .sort((a, b) => b.score - a.score);

    const top = ranked[0];
    const second = ranked[1];
    if (!top || top.score < 1) {
      const pageIntent = inferPageIntent();
      return {
        id: pageIntent || "",
        confidence: pageIntent ? 0.4 : 0,
        ranked
      };
    }

    const secondScore = second?.score || 0;
    const confidence = Number((top.score / (top.score + secondScore + 0.01)).toFixed(2));
    return {
      id: top.id,
      confidence,
      ranked
    };
  }

  function getModuleGuide(intentId) {
    const guides = {
      agenda: {
        resumo: "Na Agenda voce cria, edita e organiza horarios.",
        passos: "Passo a passo: 1) Abra Agenda. 2) Selecione data e horario. 3) Escolha cliente e servico. 4) Salve."
      },
      clientes: {
        resumo: "Em Clientes voce cadastra e atualiza o historico completo.",
        passos: "Passo a passo: 1) Abra Clientes. 2) Clique em adicionar. 3) Preencha dados. 4) Salve e valide telefone."
      },
      crm: {
        resumo: "No CRM voce trabalha recorrencia e reativacao.",
        passos: "Passo a passo: 1) Abra CRM. 2) Filtre clientes sem retorno. 3) Acione contato e registre status."
      },
      checkout: {
        resumo: "No Checkout voce finaliza atendimento e registra pagamento.",
        passos: "Passo a passo: 1) Abra Checkout. 2) Selecione atendimento. 3) Informe pagamento. 4) Confirme."
      },
      servicos: {
        resumo: "Em Servicos voce define nome, valor e duracao.",
        passos: "Passo a passo: 1) Abra Servicos. 2) Clique em novo servico. 3) Configure valor e duracao. 4) Salve."
      },
      relatorios: {
        resumo: "Em Relatorios voce acompanha desempenho e resultados.",
        passos: "Passo a passo: 1) Abra Relatorios. 2) Defina periodo/filtros. 3) Analise os indicadores."
      },
      dashboard: {
        resumo: "No Dashboard voce ve uma visao geral do negocio.",
        passos: "Passo a passo: 1) Abra Dashboard. 2) Verifique indicadores principais. 3) Compare com Relatorios."
      },
      despesas: {
        resumo: "Na tela de Despesas voce registra gastos e custos.",
        passos: "Passo a passo: 1) Abra Despesas. 2) Adicione categoria e valor. 3) Salve para consolidar no financeiro."
      },
      configuracoes: {
        resumo: "Em Configuracoes voce ajusta horarios, notificacoes, comissoes e usuarios.",
        passos: "Passo a passo: 1) Abra Configuracoes. 2) Escolha o modulo (empresa, horarios, usuarios etc). 3) Salve."
      },
      perfil: {
        resumo: "No Perfil voce atualiza foto e dados do usuario.",
        passos: "Passo a passo: 1) Abra Perfil. 2) Edite os campos. 3) Salve alteracoes."
      },
      tutorial: {
        resumo: "O Tutorial mostra o passo a passo de uso do sistema.",
        passos: "Voce encontra o Tutorial no menu lateral e nas opcoes do perfil."
      },
      faq: {
        resumo: "O FAQ reune as duvidas mais comuns.",
        passos: "Abra FAQ pelo menu de suporte para respostas rapidas."
      },
      suporte_humano: {
        resumo: "Se voce quiser falar com nossa equipe, eu encaminho o caso e o atendimento continua por aqui.",
        passos: "Quando voce pedir suporte humano, eu pauso a automacao e aviso para aguardar o retorno do time no proprio chat."
      },
      erro: {
        resumo: "Consigo te ajudar a diagnosticar erros por tela.",
        passos: "Me diga: em qual tela ocorreu, qual acao voce fez, e qual mensagem apareceu."
      },
      curiosidades: {
        resumo: "Curiosidades: o Goagendy integra Agenda, Clientes, CRM, Checkout, Relatorios, Dashboard e financeiro no mesmo fluxo.",
        passos: "Dica: use CRM + Relatorios para aumentar retorno de clientes e medir resultado."
      }
    };
    return guides[intentId] || null;
  }

  function getSmartReply(userText) {
    const q = normalizeText(userText);
    if (!q) return "Pode me dizer o que voce precisa no Goagendy?";

    if (state.activeFlow === "diagnostic") {
      return handleDiagnosticFlow(userText, q);
    }

    if (hasAny(q, ["oi", "ola", "bom dia", "boa tarde", "boa noite", "e ai"])) {
      state.lastQuestionType = "";
      return "Ola! Posso te ajudar com Agenda, Clientes, CRM, Checkout, Servicos, Relatorios, Dashboard, Despesas e Configuracoes.";
    }

    if (hasAny(q, ["obrigado", "obrigada", "valeu"])) {
      state.lastQuestionType = "";
      return "Perfeito. Se quiser, te guio no proximo passo dentro do sistema.";
    }

    if (wantsHumanSupport(q) || hasAny(q, ["falar com alguem", "falar com suporte", "falar com o suporte", "quero falar com suporte"])) {
      state.lastIntent = "suporte_humano";
      state.lastQuestionType = "";
      state.activeFlow = "";
      state.flowStep = 0;
      state.automationLocked = true;
      return HUMAN_SUPPORT_WAITING_MESSAGE;
    }

    if (state.automationLocked) {
      return "";
    }

    if (hasAny(q, ["sim", "quero", "pode", "ok", "claro"]) && state.lastQuestionType === "offer_steps" && state.lastIntent) {
      const guide = getModuleGuide(state.lastIntent);
      state.lastQuestionType = "";
      return guide ? guide.passos : "Perfeito. Me diga o modulo que voce quer e eu te passo os passos.";
    }

    if (hasAny(q, ["erro", "bug", "travou", "nao funciona", "nao abre", "falhou"])) {
      return startDiagnosticFlow();
    }

    const detection = detectIntent(q);
    const intent = detection.id;
    const guide = getModuleGuide(intent);
    if (guide) {
      state.lastIntent = intent;
      if (hasAny(q, ["como", "passo", "configurar", "onde", "tutorial"])) {
        state.lastQuestionType = "";
        return `${guide.resumo} ${guide.passos}`;
      }

      if (detection.confidence > 0 && detection.confidence < 0.56) {
        const alternatives = detection.ranked
          .filter((item) => item.score > 0 && item.id !== intent)
          .slice(0, 2)
          .map((item) => item.id)
          .join(", ");
        state.lastQuestionType = "";
        if (alternatives) {
          return `Entendi algo relacionado a ${intent}, mas posso estar confundindo com ${alternatives}. Pode me dizer seu objetivo em 1 frase?`;
        }
      }

      state.lastQuestionType = "offer_steps";
      return `${guide.resumo} Quer que eu te passe o passo a passo rapido?`;
    }

    const inferred = inferPageIntent();
    if (inferred) {
      const localGuide = getModuleGuide(inferred);
      if (localGuide) {
        state.lastIntent = inferred;
        state.lastQuestionType = "offer_steps";
        return `Voce esta em um contexto relacionado a ${inferred}. ${localGuide.resumo} Quer o passo a passo?`;
      }
    }

    state.lastQuestionType = "";
    return "Posso te orientar em Agenda, Clientes, CRM, Checkout, Servicos, Relatorios, Dashboard, Despesas, Configuracoes, Tutorial e FAQ. Me diga o modulo ou objetivo.";
  }

  function bindEvents() {
    const bubble = document.getElementById(SUPPORT_BUBBLE_ID);
    const menu = document.getElementById(SUPPORT_MENU_ID);
    const widget = document.getElementById(SUPPORT_CHAT_WIDGET_ID);
    const form = document.getElementById("supportChatForm");
    const input = document.getElementById("supportChatInput");

    bubble?.addEventListener("click", () => {
      unlockNotificationAudio();
      if (state.isMenuOpen) {
        closeMenu();
      } else {
        closeChat();
        openMenu();
      }
    });

    menu?.addEventListener("click", (event) => {
      const chatBtn = event.target.closest("[data-open-chat='true']");
      if (chatBtn) {
        closeMenu();
        openChat();
      }
    });

    widget?.addEventListener("click", (event) => {
      if (event.target.closest("[data-chat-minimize='true']")) {
        closeChat();
        return;
      }
      if (event.target.closest("[data-chat-close='true']")) {
        closeChat();
      }
    });

    form?.addEventListener("submit", (event) => {
      event.preventDefault();
      unlockNotificationAudio();
      const text = (input?.value || "").trim();
      if (!text) return;
      addMessage("user", text);
      if (input) input.value = "";
      setTimeout(() => { autoReply(text); }, 700);
    });

    document.addEventListener("click", (event) => {
      const target = event.target;
      if (!target) return;
      const isInsideBubble = bubble?.contains(target);
      const isInsideMenu = menu?.contains(target);
      const isInsideWidget = widget?.contains(target);
      if (!isInsideBubble && !isInsideMenu) {
        closeMenu();
      }
      if (state.isChatOpen && !isInsideWidget && !isInsideBubble && !isInsideMenu) {
        // mantem aberto; sem fechamento forcado externo
      }
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        closeMenu();
        if (state.isChatOpen) closeChat();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    removeLegacySupportModals();
    ensureTutorialInMenus();
    ensureBubble();
    ensureSupportMenu();
    ensureChatWidget();

    state.messages = loadMessages();
    if (!state.messages.length) {
      state.messages = buildInitialBotMessages();
      saveMessages();
    }

    updateBubbleBadge();
    renderMessages();
    scrollToBottom();
    bindEvents();
    hydrateConversationFromServer();
  });
})();
