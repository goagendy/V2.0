(function () {
  const state = {
    box: "inbox",
    priority: "",
    category: "",
    q: "",
    page: 1,
    pageSize: 30,
    pages: 1,
    items: [],
    selectedId: 0,
  };

  const el = {};

  function fmtDate(value) {
    if (!value) return "";
    const d = new Date(String(value).replace(" ", "T"));
    if (Number.isNaN(d.getTime())) return String(value);
    return d.toLocaleString("pt-BR");
  }

  function esc(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function bind() {
    el.list = document.getElementById("notiList");
    el.detail = document.getElementById("notiDetail");
    el.pageInfo = document.getElementById("notiPageInfo");
    el.prev = document.getElementById("notiPrev");
    el.next = document.getElementById("notiNext");
    el.priority = document.getElementById("notiPriority");
    el.category = document.getElementById("notiCategory");
    el.search = document.getElementById("notiBusca");
    el.refresh = document.getElementById("notiRefresh");
    el.readAll = document.getElementById("notiReadAll");

    document.querySelectorAll(".noti-filtros button[data-box]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".noti-filtros button[data-box]").forEach((b) => b.classList.remove("ativo"));
        btn.classList.add("ativo");
        state.box = btn.getAttribute("data-box") || "inbox";
        state.page = 1;
        loadList();
      });
    });

    el.priority?.addEventListener("change", () => {
      state.priority = el.priority.value || "";
      state.page = 1;
      loadList();
    });

    el.category?.addEventListener("change", () => {
      state.category = el.category.value || "";
      state.page = 1;
      loadList();
    });

    el.search?.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter") return;
      state.q = (el.search.value || "").trim();
      state.page = 1;
      loadList();
    });

    el.refresh?.addEventListener("click", () => loadList());
    el.readAll?.addEventListener("click", markAllRead);

    el.prev?.addEventListener("click", () => {
      if (state.page <= 1) return;
      state.page -= 1;
      loadList();
    });
    el.next?.addEventListener("click", () => {
      if (state.page >= state.pages) return;
      state.page += 1;
      loadList();
    });
  }

  async function loadList() {
    const qs = new URLSearchParams({
      box: state.box,
      page: String(state.page),
      page_size: String(state.pageSize),
    });
    if (state.priority) qs.set("priority", state.priority);
    if (state.category) qs.set("category", state.category);
    if (state.q) qs.set("q", state.q);

    const res = await fetch(`/api/notificacoes_centro/list?${qs.toString()}`);
    if (!res.ok) return;
    const data = await res.json();
    state.items = Array.isArray(data.items) ? data.items : [];
    state.pages = Math.max(1, Number(data.pages || 1));
    state.page = Math.min(Math.max(1, Number(data.page || 1)), state.pages);
    renderList();

    const openId = Number(new URLSearchParams(window.location.search).get("open") || 0);
    if (openId > 0 && !state.selectedId) {
      openDetail(openId, false);
      return;
    }
    if (state.selectedId && state.items.some((i) => Number(i.id) === Number(state.selectedId))) {
      openDetail(state.selectedId, false);
    } else if (state.items.length > 0) {
      openDetail(state.items[0].id, false);
    } else {
      renderDetailEmpty();
    }
  }

  function renderList() {
    if (!el.list) return;
    el.pageInfo.textContent = `${state.page}/${state.pages}`;
    if (!state.items.length) {
      el.list.innerHTML = '<div class="noti-detail-empty">Sem notificacoes para este filtro.</div>';
      return;
    }

    const grouped = {};
    state.items.forEach((item) => {
      const key = item.grupo_tempo || "Hoje";
      if (!grouped[key]) grouped[key] = [];
      grouped[key].push(item);
    });

    const order = ["Hoje", "Ontem", "Esta semana", "Mais antigas"];
    let html = "";
    order.forEach((grp) => {
      const arr = grouped[grp] || [];
      if (!arr.length) return;
      html += `<div class="noti-group">${esc(grp)}</div>`;
      arr.forEach((n) => {
        html += `
          <button type="button" class="noti-item ${n.lida ? "" : "nao-lida"} ${Number(n.id) === Number(state.selectedId) ? "ativa" : ""}" data-id="${n.id}">
            <div class="noti-item-topo">
              <span class="noti-item-titulo">${esc(n.title || "Notificacao")}</span>
              <span class="noti-chip ${esc(n.priority || "low")}">${esc((n.priority || "low").toUpperCase())}</span>
            </div>
            <div class="noti-item-msg">${esc(n.message || "")}</div>
            <div class="noti-item-meta">
              <span>${esc(n.category || "geral")}</span>
              <span>${esc(fmtDate(n.created_at))}</span>
            </div>
          </button>
        `;
      });
    });

    el.list.innerHTML = html;
    el.list.querySelectorAll(".noti-item[data-id]").forEach((btn) => {
      btn.addEventListener("click", () => openDetail(Number(btn.getAttribute("data-id") || 0), true));
    });
  }

  function renderDetailEmpty() {
    if (!el.detail) return;
    el.detail.innerHTML = '<div class="noti-detail-empty">Selecione uma notificacao para visualizar.</div>';
  }

  async function openDetail(id, markRead) {
    if (!id) return;
    const res = await fetch(`/api/notificacoes_centro/${id}`);
    if (!res.ok) {
      renderDetailEmpty();
      return;
    }
    const n = await res.json();
    state.selectedId = Number(n.id || 0);
    renderList();
    renderDetail(n);
    if (markRead && !n.is_read) {
      await fetch(`/api/notificacoes_centro/${id}/read`, { method: "POST" });
      loadList();
    }
  }

  function renderDetail(n) {
    if (!el.detail) return;
    const actionLink = n.action_url
      ? `<a class="primario" href="${esc(n.action_url)}">Abrir acao</a>`
      : "";

    el.detail.innerHTML = `
      <div class="noti-detail-head">
        <h2>${esc(n.title || "Notificacao")}</h2>
        <div class="noti-detail-meta">
          <span>${esc(fmtDate(n.created_at))}</span>
          <span>${esc(n.category || "geral")}</span>
          <span class="noti-chip ${esc(n.priority || "low")}">${esc((n.priority || "low").toUpperCase())}</span>
        </div>
      </div>
      <div class="noti-detail-content">${esc(n.content || n.message || "")}</div>
      <div class="noti-detail-actions">
        ${actionLink}
        <button type="button" id="notiMarkRead">Marcar como lida</button>
        <button type="button" id="notiArchive">Arquivar</button>
        <button type="button" id="notiDelete" class="perigo">Excluir</button>
      </div>
    `;

    document.getElementById("notiMarkRead")?.addEventListener("click", async () => {
      await fetch(`/api/notificacoes_centro/${n.id}/read`, { method: "POST" });
      loadList();
    });
    document.getElementById("notiArchive")?.addEventListener("click", async () => {
      await fetch(`/api/notificacoes_centro/${n.id}/archive`, { method: "POST" });
      state.selectedId = 0;
      loadList();
    });
    document.getElementById("notiDelete")?.addEventListener("click", async () => {
      await fetch(`/api/notificacoes_centro/${n.id}`, { method: "DELETE" });
      state.selectedId = 0;
      loadList();
    });
  }

  async function markAllRead() {
    await fetch("/api/notificacoes_centro/lidas", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ todas: true }),
    });
    loadList();
  }

  function init() {
    bind();
    loadList();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
