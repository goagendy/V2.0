(function initConfiguracaoPage() {
    // Fallback do menu lateral caso init.js nao esteja disponivel.
    if (typeof window.initMenuNavegacao !== "function") {
        const botao = document.querySelector(".botao-menu");
        const menuLateral = document.querySelector(".menu-lateral");
        const background = document.querySelector(".background");
        const root = document.documentElement;
        if (botao && menuLateral && background) {
            const travarScrollPagina = () => {
                if (document.body.dataset.menuScrollLocked === "1") return;
                const scrollTop = window.scrollY || window.pageYOffset || 0;
                document.body.dataset.menuScrollLocked = "1";
                document.body.dataset.menuScrollTop = String(scrollTop);
                document.body.style.top = `-${scrollTop}px`;
            };

            const liberarScrollPagina = () => {
                if (document.body.dataset.menuScrollLocked !== "1") return;
                const scrollTop = Number(document.body.dataset.menuScrollTop || "0");
                document.body.removeAttribute("data-menu-scroll-locked");
                document.body.removeAttribute("data-menu-scroll-top");
                document.body.style.top = "";
                window.scrollTo(0, scrollTop);
            };

            const sync = () => {
                const aberto = menuLateral.classList.contains("ativo");
                botao.classList.toggle("ativo", aberto);
                background.classList.toggle("ativo", aberto);
                document.body.classList.toggle("menu-open", aberto);
                root.classList.toggle("menu-open", aberto);
                if (aberto) {
                    travarScrollPagina();
                } else {
                    liberarScrollPagina();
                }
            };
            botao.addEventListener("click", () => {
                menuLateral.classList.toggle("ativo");
                sync();
            });
            background.addEventListener("click", () => {
                menuLateral.classList.remove("ativo");
                sync();
            });
            sync();
        }
    }

    const raiz = document.querySelector(".config-glass");
    if (!raiz) return;

    const inputId = document.getElementById("empresaIdInput");
    const btnCopiar = document.getElementById("btnCopiarEmpresaId");

    if (btnCopiar && inputId) {
        btnCopiar.addEventListener("click", async () => {
            const valor = (inputId.value || "").trim();
            if (!valor) return;
            try {
                await navigator.clipboard.writeText(valor);
                btnCopiar.textContent = "Copiado";
            } catch (_) {
                inputId.select();
                document.execCommand("copy");
                btnCopiar.textContent = "Copiado";
            }
            setTimeout(() => {
                btnCopiar.textContent = "Copiar";
            }, 1400);
        });
    }

    const quickLinks = Array.from(document.querySelectorAll(".config-sidebar [data-quick]"));
    const sections = Array.from(document.querySelectorAll(".config-section[data-nav-group]"));
    const scopedItems = Array.from(document.querySelectorAll("[data-nav-item]"));

    function containsGroup(rawGroups, selected) {
        const tags = String(rawGroups || "")
            .split(",")
            .map((x) => x.trim().toLowerCase())
            .filter(Boolean);
        return tags.includes(selected);
    }

    function applyQuickFilter(group) {
        const selected = String(group || "geral").toLowerCase();

        quickLinks.forEach((lnk) => {
            const isActive = String(lnk.getAttribute("data-quick") || "").toLowerCase() === selected;
            lnk.classList.toggle("active", isActive);
        });

        sections.forEach((sec) => {
            const show = containsGroup(sec.getAttribute("data-nav-group"), selected);
            sec.classList.toggle("is-hidden", !show);
        });

        scopedItems.forEach((item) => {
            const show = containsGroup(item.getAttribute("data-nav-item"), selected);
            item.classList.toggle("is-hidden", !show);
        });
    }

    quickLinks.forEach((lnk) => {
        lnk.addEventListener("click", (ev) => {
            ev.preventDefault();
            const target = lnk.getAttribute("data-quick") || "geral";
            applyQuickFilter(target);
        });
    });

    applyQuickFilter("geral");

    function bindAuthModal(options) {
        const {
            modalId,
            triggerSelector,
            openOnLoadAttr,
            modalQueryValue,
            senhaInputId,
        } = options;
        const modal = document.getElementById(modalId);
        if (!modal) return;

        const openTriggers = Array.from(document.querySelectorAll(triggerSelector));
        const closeTriggers = Array.from(modal.querySelectorAll("[data-cfg-modal-close='1']"));
        const shouldOpenOnLoad = (document.body.getAttribute(openOnLoadAttr) || "") === "1";

        function openModal() {
            modal.classList.add("open");
            modal.setAttribute("aria-hidden", "false");
            const senha = document.getElementById(senhaInputId);
            if (senha) senha.focus();
        }

        function closeModal() {
            modal.classList.remove("open");
            modal.setAttribute("aria-hidden", "true");
            const url = new URL(window.location.href);
            if (url.searchParams.get("modal") === modalQueryValue) {
                url.searchParams.delete("modal");
                window.history.replaceState({}, "", url.toString());
            }
        }

        openTriggers.forEach((el) => {
            el.addEventListener("click", (ev) => {
                ev.preventDefault();
                openModal();
                const url = new URL(window.location.href);
                url.searchParams.set("modal", modalQueryValue);
                window.history.replaceState({}, "", url.toString());
            });
        });

        closeTriggers.forEach((el) => el.addEventListener("click", closeModal));
        document.addEventListener("keydown", (ev) => {
            if (ev.key === "Escape") closeModal();
        });

        if (shouldOpenOnLoad) openModal();
    }

    bindAuthModal({
        modalId: "cfgModalComissoes",
        triggerSelector: "[data-open-comissoes-auth='1']",
        openOnLoadAttr: "data-open-comissoes-modal",
        modalQueryValue: "comissoes",
        senhaInputId: "cfgComSenha",
    });

    bindAuthModal({
        modalId: "cfgModalEmpresa",
        triggerSelector: "[data-open-empresa-auth='1']",
        openOnLoadAttr: "data-open-empresa-modal",
        modalQueryValue: "empresa",
        senhaInputId: "cfgEmpSenha",
    });
})();
