(function () {
  const path = (window.location.pathname || "").toLowerCase().replace(/\/+$/, "");
  const isInit = path === "" || path === "/init";
  const state = {
    items: [],
    unread: 0,
    open: false,
    loading: false,
    seenIds: new Set(),
    hasLoadedOnce: false,
    lastCardId: null,
    audioContext: null,
  };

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
      oscillator.frequency.setValueAtTime(932, ctx.currentTime);
      oscillator.frequency.exponentialRampToValueAtTime(698, ctx.currentTime + 0.16);
      gain.gain.setValueAtTime(0.0001, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.11, ctx.currentTime + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.2);
      oscillator.connect(gain);
      gain.connect(ctx.destination);
      oscillator.start(ctx.currentTime);
      oscillator.stop(ctx.currentTime + 0.22);
    } catch (_error) {
      // ignore audio playback failures
    }
  }

  function iconByCategory(cat) {
    if (cat === "clientes") return "fa-user-group";
    if (cat === "relatorio") return "fa-chart-line";
    if (cat === "financeiro") return "fa-wallet";
    if (cat === "sistema") return "fa-gear";
    return "fa-bell";
  }

  function groupBy(arr, keyFn) {
    const out = {};
    arr.forEach((x) => {
      const k = keyFn(x);
      if (!out[k]) out[k] = [];
      out[k].push(x);
    });
    return out;
  }

  function formatDateTime(isoDate) {
    if (!isoDate) return "";
    const txt = String(isoDate).replace(" ", "T");
    const d = new Date(txt);
    if (Number.isNaN(d.getTime())) return String(isoDate);
    return d.toLocaleString("pt-BR");
  }

  function ensureDailyCardShell() {
    let card = document.getElementById("dailyNotifyCard");
    if (!card) {
      card = document.createElement("div");
      card.id = "dailyNotifyCard";
      card.className = "daily-notify-card";
      card.setAttribute("role", "dialog");
      card.setAttribute("aria-live", "polite");
      document.body.appendChild(card);
    }
    return card;
  }

  function showDailyCard(notif) {
    if (!notif) return;
    const card = ensureDailyCardShell();
    const title = notif.title || "Notificacao";
    const message = notif.message || "";
    const timeLabel = formatDateTime(notif.created_at);
    const actionUrl = notif.action_url || `/notificacoes?open=${notif.id || ""}`;
    const actionText = notif.action_url ? "Abrir" : "Ver notificacoes";

    card.innerHTML = `
      <div class="daily-notify-card__top">
        <div class="daily-notify-card__title">
          <span class="daily-notify-card__icon"><i class="fa-solid ${iconByCategory(notif.category)}"></i></span>
          <span class="daily-notify-card__label">Ultima notificacao</span>
        </div>
        <button class="daily-notify-card__close" type="button" aria-label="Fechar">
          <i class="fa-solid fa-xmark"></i>
        </button>
      </div>
      <div class="daily-notify-card__body">
        <strong></strong>
        <p></p>
        <div class="daily-notify-card__meta">
          <span></span>
          <a class="daily-notify-card__action" href="${actionUrl}">${actionText}</a>
        </div>
      </div>
    `;

    const titleEl = card.querySelector(".daily-notify-card__body strong");
    const msgEl = card.querySelector(".daily-notify-card__body p");
    const timeEl = card.querySelector(".daily-notify-card__meta span");
    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;
    if (timeEl) timeEl.textContent = timeLabel;

    const close = () => {
      card.classList.remove("is-visible");
      setTimeout(() => card.remove(), 220);
    };
    card.querySelector(".daily-notify-card__close")?.addEventListener("click", close);
    requestAnimationFrame(() => {
      card.classList.add("is-visible");
    });

    const idNum = Number(notif.id || 0);
    if (idNum > 0) {
      state.lastCardId = idNum;
      state.seenIds.add(idNum);
    }
  }

  function ensureShell() {
    if (document.getElementById("globalNotifyPanel")) return;

    const panel = document.createElement("div");
    panel.id = "globalNotifyPanel";
    panel.className = "global-notify-panel";
    panel.setAttribute("aria-hidden", "true");
    panel.innerHTML = `
      <div class="global-notify-head">
        <strong>Notificacoes</strong>
        <div class="global-notify-head-actions">
          <button type="button" id="globalNotifyReadAll">Marcar todas como lidas</button>
          <a href="/notificacoes" id="globalNotifySeeAll">Ver todas</a>
        </div>
      </div>
      <div id="globalNotifyList" class="global-notify-list"></div>
    `;
    document.body.appendChild(panel);

    const backdrop = document.createElement("div");
    backdrop.id = "globalNotifyBackdrop";
    backdrop.className = "global-notify-backdrop";
    document.body.appendChild(backdrop);

    backdrop.addEventListener("click", closePanel);
    document.getElementById("globalNotifyReadAll")?.addEventListener("click", async () => {
      await fetch("/api/notificacoes_centro/lidas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ todas: true }),
      });
      await loadNotifications();
    });
  }

  function createTrigger() {
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "global-notify-trigger";
    trigger.setAttribute("data-global-notify-trigger", "1");
    trigger.setAttribute("aria-label", "Notificacoes");
    trigger.setAttribute("aria-controls", "globalNotifyPanel");
    trigger.setAttribute("aria-expanded", "false");
    trigger.innerHTML = `
      <span class="global-notify-icon"><i class="fa-solid fa-bell"></i></span>
      <span class="global-notify-badge" id="globalNotifyBadge" style="display:none">0</span>
    `;
    return trigger;
  }

  function onTriggerClick(event) {
    if (event) {
      event.preventDefault();
      event.stopPropagation();
    }
    unlockNotificationAudio();
    togglePanel();
  }

  function mountTrigger() {
    let trigger = document.querySelector(".global-notify-trigger");
    if (trigger) {
      if (trigger.dataset.notifyBound !== "1") {
        trigger.addEventListener("click", onTriggerClick);
        trigger.dataset.notifyBound = "1";
      }
      return trigger;
    }
    const gearWrap = document.querySelector(".logout-edit[data-gear], .logout-edit.init-gear, .gear-wrapper");
    trigger = createTrigger();
    trigger.addEventListener("click", onTriggerClick);
    trigger.dataset.notifyBound = "1";
    if (gearWrap) {
      gearWrap.classList.add("global-notify-attached");
      gearWrap.insertBefore(trigger, gearWrap.firstChild);
    } else {
      trigger.classList.add("global-notify-floating");
      document.body.appendChild(trigger);
    }
  }

  function updateBadge() {
    const badge = document.getElementById("globalNotifyBadge");
    const trigger = document.querySelector(".global-notify-trigger");
    if (!badge) return;
    const n = state.unread || 0;
    if (n <= 0) {
      badge.hidden = true;
      badge.style.display = "none";
      badge.textContent = "0";
      if (trigger) trigger.setAttribute("aria-label", "Abrir notificacoes");
      return;
    }
    badge.hidden = false;
    badge.style.display = "inline-flex";
    badge.textContent = n > 9 ? "9+" : String(n);
    if (trigger) {
      trigger.setAttribute("aria-label", `Abrir notificacoes (${n} nao lidas)`);
    }
  }

  function openPanel() {
    ensureShell();
    const panel = document.getElementById("globalNotifyPanel");
    const backdrop = document.getElementById("globalNotifyBackdrop");
    const trigger = document.querySelector(".global-notify-trigger");
    if (!panel || !backdrop) return;
    if (!state.hasLoadedOnce) loadNotifications();
    panel.classList.add("open");
    panel.setAttribute("aria-hidden", "false");
    backdrop.classList.add("open");
    if (trigger) trigger.setAttribute("aria-expanded", "true");
    state.open = true;
  }

  function closePanel() {
    const panel = document.getElementById("globalNotifyPanel");
    const backdrop = document.getElementById("globalNotifyBackdrop");
    const trigger = document.querySelector(".global-notify-trigger");
    if (!panel || !backdrop) return;
    panel.classList.remove("open");
    panel.setAttribute("aria-hidden", "true");
    backdrop.classList.remove("open");
    if (trigger) trigger.setAttribute("aria-expanded", "false");
    state.open = false;
  }

  function togglePanel() {
    if (state.open) closePanel();
    else openPanel();
  }

  function render() {
    const list = document.getElementById("globalNotifyList");
    if (!list) return;

    if (state.loading) {
      list.innerHTML = '<div class="global-notify-empty">Carregando notificacoes...</div>';
      return;
    }
    if (!state.items.length) {
      list.innerHTML = '<div class="global-notify-empty">Sem notificacoes no momento.</div>';
      return;
    }

    const prioridadeOrdem = ["high", "medium", "low"];
    const tempoOrdem = ["Hoje", "Ontem", "Esta semana", "Mais antigas"];
    const porPrioridade = groupBy(state.items, (n) => n.priority || "low");

    let html = "";
    prioridadeOrdem.forEach((p) => {
      const grupo = porPrioridade[p] || [];
      if (!grupo.length) return;

      const label = p === "high" ? "Alta prioridade" : p === "medium" ? "Media prioridade" : "Baixa prioridade";
      html += `<div class="global-notify-group"><h4>${label}</h4>`;
      const porTempo = groupBy(grupo, (n) => n.grupo_tempo || "Hoje");

      tempoOrdem.forEach((t) => {
        const itens = porTempo[t] || [];
        if (!itens.length) return;
        html += `<div class="global-notify-time"><h5>${t}</h5>`;
        itens.forEach((n) => {
          html += `
            <div class="global-notify-item ${n.lida ? "" : "unread"}">
              <div class="global-notify-item-icon"><i class="fa-solid ${iconByCategory(n.category)}"></i></div>
              <div class="global-notify-item-content">
                <strong>${n.title || "Notificacao"}</strong>
                <p>${n.message || ""}</p>
                <small>${formatDateTime(n.created_at)}</small>
              </div>
              <div class="global-notify-item-action">
                <button type="button" data-open-id="${n.id}">Abrir</button>
              </div>
            </div>
          `;
        });
        html += "</div>";
      });

      html += "</div>";
    });

    list.innerHTML = html;
    list.querySelectorAll("[data-open-id]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const id = Number(e.currentTarget.getAttribute("data-open-id") || 0);
        if (id > 0) {
          await fetch(`/api/notificacoes_centro/${id}/read`, { method: "POST" });
          window.location.href = `/notificacoes?open=${id}`;
          return;
        }
        window.location.href = "/notificacoes";
      });
    });
  }

  async function loadNotifications() {
    state.loading = true;
    render();
    try {
      const res = await fetch("/api/notificacoes_centro");
      if (!res.ok) throw new Error("erro");
      const data = await res.json();
      state.items = Array.isArray(data.notificacoes) ? data.notificacoes : [];
      state.unread = Number(data.nao_lidas || 0);
    } catch {
      state.items = [];
      state.unread = 0;
    } finally {
      state.loading = false;
      updateBadge();
      render();

      let newItem = null;
      if (state.hasLoadedOnce) {
        for (const item of state.items) {
          const idNum = Number(item && item.id ? item.id : 0);
          if (idNum > 0 && !state.seenIds.has(idNum)) {
            newItem = item;
            break;
          }
        }
      }

      if (newItem && isInit) {
        showDailyCard(newItem);
      }

      if (newItem && state.hasLoadedOnce && !state.open) {
        playNotificationSound();
      }

      const currentIds = [];
      state.items.forEach((item) => {
        const idNum = Number(item && item.id ? item.id : 0);
        if (idNum > 0) currentIds.push(idNum);
      });

      currentIds.forEach((idNum) => state.seenIds.add(idNum));
      if (state.seenIds.size > 300) {
        state.seenIds = new Set(currentIds.slice(0, 200));
      }

      state.hasLoadedOnce = true;
    }
  }

  async function maybeShowDailyLastNotification() {
    if (!isInit) return;
    try {
      const res = await fetch("/api/notificacoes_centro/ultima");
      if (!res.ok) return;
      const data = await res.json();
      if (data && data.show && data.notificacao) {
        showDailyCard(data.notificacao);
      }
    } catch {
      return;
    }
  }

  function bindGlobalClose() {
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closePanel();
    });
    document.addEventListener("click", (e) => {
      if (!state.open) return;
      const panel = document.getElementById("globalNotifyPanel");
      const target = e.target;
      const trigger = target instanceof Element ? target.closest(".global-notify-trigger") : null;
      if (panel && panel.contains(target)) return;
      if (trigger) return;
      closePanel();
    });
  }

  function init() {
    mountTrigger();
    ensureShell();
    bindGlobalClose();
    document.addEventListener("pointerdown", unlockNotificationAudio, { passive: true });
    document.addEventListener("keydown", unlockNotificationAudio);
    loadNotifications();
    if (isInit) maybeShowDailyLastNotification();
    setInterval(loadNotifications, 60000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
