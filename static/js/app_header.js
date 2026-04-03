(() => {
  const header = document.querySelector(".app-header");
  if (!header) return;

  function forceHeaderNavClusterLayout() {
    const left = header.querySelector(".init-header__left");
    const back = header.querySelector(".app-header__back");
    const menu = header.querySelector(".botao-menu");
    if (!left || !menu) return;

    let cluster = left.querySelector(".app-header__nav-cluster");
    if (!cluster) {
      cluster = document.createElement("div");
      cluster.className = "app-header__nav-cluster";
      left.prepend(cluster);
      if (back) cluster.appendChild(back);
      cluster.appendChild(menu);
    } else {
      if (back && back.parentElement !== cluster) cluster.prepend(back);
      if (menu.parentElement !== cluster) cluster.appendChild(menu);
    }

    const setImportant = (element, property, value) => {
      if (!element) return;
      element.style.setProperty(property, value, "important");
    };

    [
      [left, "display", "flex"],
      [left, "align-items", "center"],
      [left, "justify-content", "flex-start"],
      [left, "gap", "10px"],
      [left, "min-width", "max-content"],
      [left, "width", "auto"],
      [left, "flex-wrap", "nowrap"],
      [left, "flex", "0 0 auto"],
      [cluster, "display", "inline-flex"],
      [cluster, "align-items", "center"],
      [cluster, "justify-content", "flex-start"],
      [cluster, "gap", "10px"],
      [cluster, "min-width", "max-content"],
      [cluster, "width", "auto"],
      [cluster, "flex-wrap", "nowrap"],
      [cluster, "position", "relative"],
      [cluster, "inset", "auto"],
      [back, "position", "static"],
      [back, "inset", "auto"],
      [back, "top", "auto"],
      [back, "right", "auto"],
      [back, "bottom", "auto"],
      [back, "left", "auto"],
      [back, "transform", "none"],
      [back, "margin", "0"],
      [back, "display", "inline-flex"],
      [back, "flex", "0 0 auto"],
      [menu, "position", "static"],
      [menu, "inset", "auto"],
      [menu, "top", "auto"],
      [menu, "right", "auto"],
      [menu, "bottom", "auto"],
      [menu, "left", "auto"],
      [menu, "transform", "none"],
      [menu, "margin", "0"],
      [menu, "display", "inline-flex"],
      [menu, "flex", "0 0 auto"],
    ].forEach(([element, property, value]) => setImportant(element, property, value));
  }

  forceHeaderNavClusterLayout();
  window.addEventListener("load", forceHeaderNavClusterLayout);

  const navObserver = new MutationObserver(() => {
    forceHeaderNavClusterLayout();
  });
  navObserver.observe(header, { childList: true, subtree: true });

  const searchModal = document.getElementById("appHeaderSearchModal");
  const searchInput = document.getElementById("appHeaderSearchInput");
  const searchResults = document.getElementById("appHeaderSearchResults");
  const searchState = document.getElementById("appHeaderSearchState");
  const searchOpenBtn = document.querySelector("[data-header-search-open]");
  const searchCloseBtns = Array.from(document.querySelectorAll("[data-header-search-close]"));
  const quickWrap = document.querySelector("[data-header-quick]");
  const quickBtn = document.querySelector("[data-header-quick-btn]");
  const quickMenu = document.querySelector("[data-header-quick-menu]");

  let searchTimer = null;
  let searchController = null;
  let activeSearchIndex = -1;

  function isTypingTarget(target) {
    if (!target) return false;
    const tag = (target.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable;
  }

  function escapeHtml(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getSearchItems() {
    return Array.from(searchResults?.querySelectorAll("[data-search-item]") || []);
  }

  function setSearchState(message) {
    if (searchState) searchState.textContent = message;
  }

  function setQuickOpen(open, { restoreFocus = false } = {}) {
    if (!quickBtn || !quickMenu) return;
    quickMenu.hidden = !open;
    quickMenu.setAttribute("aria-hidden", open ? "false" : "true");
    quickBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      const firstLink = quickMenu.querySelector('a[href], button:not([disabled])');
      if (firstLink) requestAnimationFrame(() => firstLink.focus());
    } else if (restoreFocus) {
      quickBtn.focus();
    }
  }

  function setSearchOpen(open, { restoreFocus = false } = {}) {
    if (!searchModal || !searchOpenBtn) return;
    searchModal.hidden = !open;
    searchModal.setAttribute("aria-hidden", open ? "false" : "true");
    searchOpenBtn.setAttribute("aria-expanded", open ? "true" : "false");
    document.body.classList.toggle("app-header-search-open", open);
    if (open) {
      setQuickOpen(false);
      requestAnimationFrame(() => {
        if (searchInput) {
          searchInput.focus();
          searchInput.select();
        }
      });
    } else if (restoreFocus) {
      searchOpenBtn.focus();
    }
  }

  function renderSections(sections) {
    if (!searchResults) return;
    if (!Array.isArray(sections) || !sections.length) {
      searchResults.innerHTML = "";
      activeSearchIndex = -1;
      setSearchState("Nenhum resultado encontrado.");
      return;
    }

    let html = "";
    sections.forEach((section) => {
      const items = Array.isArray(section.items) ? section.items : [];
      if (!items.length) return;
      html += `<section class="app-header__search-section">`;
      html += `<h4>${escapeHtml(section.title || "Resultados")}</h4>`;
      items.forEach((item) => {
        html += `
          <a href="${escapeHtml(item.url || "#")}" class="app-header__search-item" data-search-item>
            <span class="app-header__search-item-icon">
              <i class="fa-solid ${escapeHtml(item.icon || "fa-circle")}"></i>
            </span>
            <span class="app-header__search-item-copy">
              <strong>${escapeHtml(item.title || "Resultado")}</strong>
              <small>${escapeHtml(item.subtitle || "")}</small>
            </span>
            ${item.meta ? `<span class="app-header__search-item-meta">${escapeHtml(item.meta)}</span>` : ""}
          </a>
        `;
      });
      html += `</section>`;
    });

    searchResults.innerHTML = html;
    activeSearchIndex = -1;
    setSearchState("Use as setas para navegar e Enter para abrir.");
  }

  async function runSearch(query) {
    const q = String(query || "").trim();
    if (!q) {
      if (searchResults) searchResults.innerHTML = "";
      activeSearchIndex = -1;
      setSearchState("Comece digitando para pesquisar.");
      return;
    }

    setSearchState(`Buscando por "${q}"...`);
    if (searchController) searchController.abort();
    searchController = new AbortController();

    try {
      const res = await fetch(`/api/header/search?q=${encodeURIComponent(q)}`, {
        signal: searchController.signal,
      });
      if (!res.ok) throw new Error("search_error");
      const data = await res.json();
      renderSections(data.sections || []);
    } catch (error) {
      if (error && error.name === "AbortError") return;
      if (searchResults) searchResults.innerHTML = "";
      activeSearchIndex = -1;
      setSearchState("Nao foi possivel carregar a busca agora.");
    }
  }

  function updateActiveSearchItem(nextIndex) {
    const items = getSearchItems();
    if (!items.length) {
      activeSearchIndex = -1;
      return;
    }

    activeSearchIndex = nextIndex;
    if (activeSearchIndex < 0) activeSearchIndex = items.length - 1;
    if (activeSearchIndex >= items.length) activeSearchIndex = 0;

    items.forEach((item, index) => {
      item.classList.toggle("is-active", index === activeSearchIndex);
    });
    items[activeSearchIndex].focus();
    items[activeSearchIndex].scrollIntoView({ block: "nearest" });
  }

  if (searchInput) {
    searchInput.addEventListener("input", () => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => runSearch(searchInput.value), 180);
    });
  }

  if (searchOpenBtn) {
    searchOpenBtn.addEventListener("click", () => {
      setSearchOpen(true);
    });
  }

  searchCloseBtns.forEach((btn) => {
    btn.addEventListener("click", () => setSearchOpen(false, { restoreFocus: true }));
  });

  if (searchModal) {
    searchModal.addEventListener("click", (event) => {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (target.matches("[data-header-search-close]")) {
        setSearchOpen(false, { restoreFocus: true });
      }
    });

    searchModal.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setSearchOpen(false, { restoreFocus: true });
        return;
      }
      if (event.key === "ArrowDown") {
        event.preventDefault();
        updateActiveSearchItem(activeSearchIndex + 1);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        updateActiveSearchItem(activeSearchIndex - 1);
        return;
      }
      if (event.key === "Enter") {
        const items = getSearchItems();
        if (activeSearchIndex >= 0 && items[activeSearchIndex]) {
          event.preventDefault();
          items[activeSearchIndex].click();
        }
      }
    });

    searchModal.addEventListener("click", (event) => {
      const item = event.target instanceof HTMLElement ? event.target.closest("[data-search-item]") : null;
      if (!item) return;
      setSearchOpen(false);
    });
  }

  if (quickBtn && quickMenu && quickWrap) {
    quickBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      const open = quickMenu.hidden;
      if (open) setSearchOpen(false);
      setQuickOpen(open, { restoreFocus: !open });
    });

    quickMenu.querySelectorAll("a[href], button:not([disabled])").forEach((item) => {
      item.addEventListener("click", () => setQuickOpen(false));
    });

    document.addEventListener("click", (event) => {
      if (!quickMenu.hidden && !quickWrap.contains(event.target)) {
        setQuickOpen(false);
      }
    });
  }

  document.addEventListener("keydown", (event) => {
    const pressedShortcut = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k";
    if (pressedShortcut && !isTypingTarget(document.activeElement)) {
      event.preventDefault();
      setSearchOpen(true);
      return;
    }

    if (event.key === "Escape" && quickMenu && !quickMenu.hidden) {
      setQuickOpen(false, { restoreFocus: true });
    }
  });
})();
