// Tema global: menu do perfil (engrenagem) e modo escuro
(() => {
  const body = document.body;
  function shouldHideUniversalBack() {
    if (body?.dataset?.noBack === "1") return true;
    if (document.querySelector("header .internal-header-right, header .init-header__right")) {
      return true;
    }
    const path = (window.location.pathname || "").toLowerCase();
    const excluded = ["/vendas"];
    return excluded.some((base) => path === base || path.startsWith(`${base}/`));
  }

  function pickFallbackRoute() {
    const candidates = ["/agenda", "/dashboard", "/init"];
    const atual = (window.location.pathname || "").toLowerCase();
    const match = candidates.find((rota) => rota !== atual);
    return match || "/agenda";
  }

  function computeBackTop() {
    const header = document.querySelector("header");
    let top = 12;
    if (header) {
      const style = window.getComputedStyle(header);
      const isFixed = style.position === "fixed" || style.position === "sticky";
      if (isFixed) {
        const rect = header.getBoundingClientRect();
        top = Math.max(12, Math.round(rect.height + 10));
      }
    }
    document.documentElement.style.setProperty("--universal-back-top", `${top}px`);
  }

  function ensureUniversalBackButton() {
    if (shouldHideUniversalBack()) {
      document.querySelectorAll(".back-button, .universal-back-btn").forEach((btn) => btn.remove());
      return;
    }
    if (body) body.classList.add("universal-back-ready");
    document.querySelectorAll(".back-button").forEach((btn) => btn.remove());
    if (document.querySelector(".universal-back-btn")) return;

    const button = document.createElement("button");
    button.type = "button";
    button.className = "universal-back-btn";
    button.setAttribute("aria-label", "Voltar");
    button.setAttribute("title", "Voltar");
    button.innerHTML = `
      <span class="universal-back-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
          <path d="M15.5 5.5 9 12l6.5 6.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </span>
      <span class="universal-back-label">Voltar</span>
    `;

    button.addEventListener("click", () => {
      if (window.history.length > 1) {
        window.history.back();
        return;
      }
      window.location.href = pickFallbackRoute();
    });

    const header = document.querySelector("header");
    const menuBtn = header?.querySelector(".botao-menu");
    if (header && menuBtn) {
      let leftActions = header.querySelector(".header-left-actions");
      if (!leftActions) {
        leftActions = document.createElement("div");
        leftActions.className = "header-left-actions";
        header.appendChild(leftActions);
      }
      if (menuBtn.parentElement !== leftActions) {
        leftActions.appendChild(menuBtn);
      }
      button.classList.add("in-header");
      leftActions.appendChild(button);
    } else {
      // Inline fallback to avoid unstyled artifacts if CSS fails to load.
      button.style.position = "fixed";
      button.style.top =
        "calc(env(safe-area-inset-top, 0px) + var(--universal-back-top, 12px))";
      button.style.left = "calc(env(safe-area-inset-left, 0px) + 16px)";
      button.style.zIndex = "1400";
      document.body.appendChild(button);
      computeBackTop();
    }
  }

  // ====== Menu do perfil (engrenagem) ======
  const gearWrapper = document.querySelector("[data-gear]");
  const gearBtn = document.querySelector("[data-gear-btn]");
  const gearMenu = document.querySelector("[data-gear-menu]");

  function firstGearFocusable() {
    return gearMenu?.querySelector(
      'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'
    );
  }

  function fecharGearMenu({ restoreFocus = false } = {}) {
    if (!gearMenu) return;
    gearMenu.classList.remove("ativo");
    gearMenu.setAttribute("aria-hidden", "true");
    gearMenu.hidden = true;
    if (gearBtn) gearBtn.setAttribute("aria-expanded", "false");
    if (restoreFocus && gearBtn) gearBtn.focus();
  }

  function abrirGearMenu() {
    if (!gearMenu) return;
    gearMenu.hidden = false;
    gearMenu.classList.add("ativo");
    gearMenu.setAttribute("aria-hidden", "false");
    if (gearBtn) gearBtn.setAttribute("aria-expanded", "true");
    requestAnimationFrame(() => {
      const foco = firstGearFocusable();
      if (foco && foco !== gearBtn) foco.focus();
    });
  }

  if (gearWrapper && gearBtn && gearMenu) {
    gearMenu.hidden = true;
    gearBtn.setAttribute("aria-expanded", "false");
    gearBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const abrir = !gearMenu.classList.contains("ativo");
      if (abrir) {
        abrirGearMenu();
      } else {
        fecharGearMenu({ restoreFocus: true });
      }
    });

    document.addEventListener("click", (e) => {
      if (!gearMenu.classList.contains("ativo")) return;
      if (gearWrapper.contains(e.target)) return;
      fecharGearMenu();
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        fecharGearMenu({ restoreFocus: true });
      }
    });

    gearMenu.querySelectorAll("a[href], button, input").forEach((el) => {
      el.addEventListener("click", () => {
        if (el.classList.contains("dark-mode-toggle") || el.classList.contains("pink-mode-toggle")) return;
        fecharGearMenu();
      });
    });
  }

  // ====== Tema global (claro | escuro | rosa) ======
  const darkToggle = document.querySelector(".dark-mode-toggle");
  const pinkToggle = document.querySelector(".pink-mode-toggle");
  const noTheme = body?.dataset?.noTheme === "1";
  const themeMeta = document.querySelector('meta[name="user-theme-key"]');
  const metaUserKey = (themeMeta?.getAttribute("content") || "").trim();
  const dataUserKey = (body?.dataset?.userThemeKey || "").trim();
  const userKey = metaUserKey || dataUserKey;
  const THEME_KEY = userKey ? `theme_mode:${userKey}` : "theme_mode";
  const LEGACY_DARK_KEY = userKey ? `dark_mode:${userKey}` : "dark_mode";
  const THEME_RESET_KEY = userKey
    ? `theme_reset:${userKey}`
    : "theme_reset_20260319_dark_standard_1";

  function aplicarTema(tema) {
    const modo = tema === "dark" || tema === "pink" ? tema : "light";
    body.classList.remove("dark", "pink");
    if (modo === "dark") body.classList.add("dark");
    if (modo === "pink") body.classList.add("pink");
    return modo;
  }

  function carregarTema() {
    const salvo = localStorage.getItem(THEME_KEY);
    if (salvo === "dark" || salvo === "pink" || salvo === "light") return salvo;

    if (userKey) {
      // Usuario novo: sempre iniciar no claro.
      return "light";
    }

    const legado = localStorage.getItem(LEGACY_DARK_KEY);
    if (legado === "1") return "dark";
    if (legado === "0") return "light";

    // Padrão sempre no modo claro (nativo). Modo escuro/rosa só com escolha explícita.
    return "light";
  }

  function sincronizarToggles(tema) {
    if (darkToggle) darkToggle.checked = tema === "dark";
    if (pinkToggle) pinkToggle.checked = tema === "pink";
  }

  if (!noTheme) {
    if (!localStorage.getItem(THEME_RESET_KEY)) {
      localStorage.removeItem(THEME_KEY);
      localStorage.removeItem(LEGACY_DARK_KEY);
      localStorage.setItem(THEME_RESET_KEY, "1");
    }

    let temaAtual = aplicarTema(carregarTema());
    sincronizarToggles(temaAtual);
    localStorage.setItem(THEME_KEY, temaAtual);
    localStorage.setItem(LEGACY_DARK_KEY, temaAtual === "dark" ? "1" : "0");

    if (darkToggle) {
      darkToggle.addEventListener("change", () => {
        temaAtual = darkToggle.checked ? "dark" : "light";
        temaAtual = aplicarTema(temaAtual);
        sincronizarToggles(temaAtual);
        localStorage.setItem(THEME_KEY, temaAtual);
        localStorage.setItem(LEGACY_DARK_KEY, temaAtual === "dark" ? "1" : "0");
      });
    }

    if (pinkToggle) {
      pinkToggle.addEventListener("change", () => {
        temaAtual = pinkToggle.checked ? "pink" : "light";
        temaAtual = aplicarTema(temaAtual);
        sincronizarToggles(temaAtual);
        localStorage.setItem(THEME_KEY, temaAtual);
        localStorage.setItem(LEGACY_DARK_KEY, temaAtual === "dark" ? "1" : "0");
      });
    }
  } else {
    body.classList.remove("dark", "pink");
    if (darkToggle) darkToggle.checked = false;
    if (pinkToggle) pinkToggle.checked = false;
  }

  function marcarMenuAtivo() {
    const links = document.querySelectorAll(".menu-lateral a[href]");
    if (!links.length) return;

    const atual = window.location.pathname.replace(/\/+$/, "") || "/";
    let melhorLink = null;
    let melhorScore = -1;

    links.forEach((link) => {
      const href = (link.getAttribute("href") || "").trim();
      if (!href || href.startsWith("#")) return;
      const normalizado = href.replace(/\/+$/, "") || "/";

      const isExato = normalizado === atual;
      const isSecao = normalizado !== "/" && (atual === normalizado || atual.startsWith(`${normalizado}/`));
      if (!isExato && !isSecao) return;

      const score = normalizado.length;
      if (score > melhorScore) {
        melhorScore = score;
        melhorLink = link;
      }
    });

    if (melhorLink) {
      melhorLink.classList.add("is-active");
    }
  }

  function padronizarMenuLateral() {
    const ul = document.querySelector(".menu-lateral ul");
    if (!ul || ul.dataset.padronizado === "1") return;

    const links = Array.from(ul.querySelectorAll("a"));
    if (!links.length) return;

    const jaTemSecao = ul.querySelector("li.menu-secao");

    // Remove icones para alinhar ao visual do menu da tela init.
    links.forEach((link) => {
      link.querySelectorAll("i").forEach((icon) => icon.remove());
      link.textContent = (link.textContent || "").replace(/\s+/g, " ").trim();
    });

    if (!jaTemSecao) {
      const criarSecao = (titulo) => {
        const li = document.createElement("li");
        li.className = "menu-secao";
        li.textContent = titulo;
        return li;
      };

      const lisComLink = Array.from(ul.children).filter((li) => li.querySelector("a"));
      if (lisComLink.length) {
        ul.insertBefore(criarSecao("Sistema"), lisComLink[0]);
      }

      const labelNormalizado = (li) =>
        (li.querySelector("a")?.textContent || "")
          .normalize("NFD")
          .replace(/[\u0300-\u036f]/g, "")
          .toLowerCase()
          .trim();

      const inicioGestao = lisComLink.find((li) => {
        const txt = labelNormalizado(li);
        return ["clientes", "crm", "check-out", "checkout", "servicos", "relatorios", "dashboard", "despesas"].includes(txt);
      });
      if (inicioGestao) {
        ul.insertBefore(criarSecao("Gestão"), inicioGestao);
      }

      const inicioConfig = lisComLink.find((li) => labelNormalizado(li).startsWith("configurac"));
      if (inicioConfig) {
        ul.insertBefore(criarSecao("Configuração"), inicioConfig);
      }
    }

    ul.dataset.padronizado = "1";
  }

  padronizarMenuLateral();
  marcarMenuAtivo();
  ensureUniversalBackButton();
  window.addEventListener("load", ensureUniversalBackButton);
  window.addEventListener("resize", computeBackTop);

  let trialModalOpen = false;

  function ensureTrialExpiredModal() {
    let modal = document.getElementById("trialExpiredModal");
    if (modal) return modal;

    modal = document.createElement("div");
    modal.id = "trialExpiredModal";
    modal.className = "trial-expired-modal";
    modal.innerHTML = `
      <div class="trial-expired-modal__backdrop" data-trial-close="1"></div>
      <div class="trial-expired-modal__content" role="dialog" aria-modal="true" aria-labelledby="trialExpiredTitle">
        <h3 id="trialExpiredTitle">Seu período gratuito expirou.</h3>
        <p>Assine um plano para continuar utilizando a Goagendy sem interrupções.</p>
        <div class="trial-expired-modal__actions">
          <a class="trial-expired-modal__cta" id="trialExpiredCheckoutBtn" href="/checkout-plano">ASSINAR AGORA</a>
          <button type="button" class="trial-expired-modal__close" data-trial-close="1">Fechar</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);

    modal.addEventListener("click", (e) => {
      const target = e.target;
      if (!(target instanceof HTMLElement)) return;
      if (target.dataset.trialClose === "1") {
        trialModalOpen = false;
        modal.classList.remove("is-open");
      }
    });
    return modal;
  }

  function showTrialExpiredModal(checkoutUrl) {
    const modal = ensureTrialExpiredModal();
    const cta = document.getElementById("trialExpiredCheckoutBtn");
    if (cta && checkoutUrl) cta.setAttribute("href", checkoutUrl);
    trialModalOpen = true;
    modal.classList.add("is-open");
  }

  async function carregarBannerTrial() {
    try {
      const res = await fetch("/api/trial/status", { credentials: "same-origin" });
      if (!res.ok) return;
      const data = await res.json();
      if (!data || !data.trial) return;

      let banner = document.getElementById("trialStatusBanner");
      if (!banner) {
        banner = document.createElement("div");
        banner.id = "trialStatusBanner";
        banner.className = "trial-status-banner";
        const header = document.querySelector("header");
        if (header && header.parentNode) {
          header.insertAdjacentElement("afterend", banner);
        } else {
          document.body.prepend(banner);
        }
      }
      const dias = Number.isFinite(data.dias_restantes) ? data.dias_restantes : null;
      const sufixoDias = dias === null ? "" : ` (${dias} dia${dias === 1 ? "" : "s"} restante${dias === 1 ? "" : "s"})`;
      banner.innerHTML = `
        <span>${data.mensagem || "Você está no período grátis"}${sufixoDias}</span>
        <a href="${data.checkout_url || "/checkout-plano"}">ASSINAR AGORA</a>
      `;
      if (data.bloqueado) {
        banner.classList.add("is-expired");
      } else {
        banner.classList.remove("is-expired");
      }
    } catch (_) {
      return;
    }
  }

  const fetchOriginal = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const res = await fetchOriginal(...args);
    if (res.status === 402) {
      try {
        const payload = await res.clone().json();
        if (payload && payload.trial_blocked && !trialModalOpen) {
          showTrialExpiredModal(payload.checkout_url || "/checkout-plano");
        }
      } catch (_) {
        // sem payload JSON
      }
    }
    return res;
  };

  carregarBannerTrial();
})();
