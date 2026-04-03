document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".form-editar-categoria").forEach((form) => {
        form.addEventListener("submit", (e) => {
            const input = form.querySelector("input[name='nome']");
            if (!input) return;
            const nome = (input.value || "").trim();
            if (!nome) {
                e.preventDefault();
                alert("Informe o nome da categoria.");
                return;
            }
            input.value = nome;
        });
    });

    document.querySelectorAll(".form-excluir-categoria").forEach((form) => {
        form.addEventListener("submit", async (e) => {
            const btn = form.querySelector(".btn-excluir-categoria");
            if (!btn || btn.disabled) return;
            e.preventDefault();

            const mensagem = "Excluir esta categoria? Os serviços vinculados ficarão sem categoria.";
            const confirmar = window.showConfirm
                ? await window.showConfirm(mensagem)
                : window.confirm(mensagem);

            if (confirmar) form.submit();
        });
    });

    const modal = document.getElementById("categoriaModal");
    const modalForm = document.getElementById("categoriaModalForm");
    const modalSelect = document.getElementById("categoriaModalSelect");
    const modalServico = document.getElementById("categoriaModalServico");
    const closeModal = () => {
        if (!modal) return;
        modal.classList.remove("is-open");
        modal.setAttribute("aria-hidden", "true");
    };

    document.querySelectorAll("[data-categoria-modal-close='1']").forEach((el) => {
        el.addEventListener("click", closeModal);
    });

    document.querySelectorAll(".categoria-servico-chip").forEach((chip) => {
        chip.addEventListener("click", () => {
            if (!modal || !modalForm || !modalSelect) return;
            const servicoId = chip.getAttribute("data-servico-id");
            const servicoNome = chip.getAttribute("data-servico-nome") || "Serviço";
            const categoriaId = chip.getAttribute("data-categoria-id") || "";
            modalForm.setAttribute("action", `/servicos/categorias/servico/${servicoId}`);
            modalSelect.value = categoriaId;
            if (modalServico) {
                modalServico.textContent = servicoNome;
            }
            modal.classList.add("is-open");
            modal.setAttribute("aria-hidden", "false");
        });
    });

    let dragServicoId = null;
    let dragServicoNome = null;
    let dragCategoriaId = null;

    document.querySelectorAll(".categoria-servico-chip").forEach((chip) => {
        chip.addEventListener("dragstart", (e) => {
            dragServicoId = chip.getAttribute("data-servico-id");
            dragServicoNome = chip.getAttribute("data-servico-nome") || "Serviço";
            dragCategoriaId = chip.getAttribute("data-categoria-id") || "";
            chip.classList.add("is-dragging");
            if (e.dataTransfer) {
                e.dataTransfer.effectAllowed = "move";
                e.dataTransfer.setData("text/plain", dragServicoId || "");
            }
        });
        chip.addEventListener("dragend", () => {
            chip.classList.remove("is-dragging");
            dragServicoId = null;
            dragServicoNome = null;
            dragCategoriaId = null;
        });
    });

    document.querySelectorAll("[data-categoria-drop]").forEach((card) => {
        card.addEventListener("dragover", (e) => {
            if (!dragServicoId) return;
            e.preventDefault();
            card.classList.add("is-drop-target");
        });
        card.addEventListener("dragleave", () => {
            card.classList.remove("is-drop-target");
        });
        card.addEventListener("drop", async (e) => {
            e.preventDefault();
            card.classList.remove("is-drop-target");
            const destinoId = card.getAttribute("data-categoria-drop") || "";
            if (!dragServicoId) return;
            if (String(destinoId) === String(dragCategoriaId)) return;

            const body = new URLSearchParams();
            body.set("categoria_id", destinoId);
            const res = await fetch(`/servicos/categorias/servico/${dragServicoId}`, {
                method: "POST",
                headers: { "Content-Type": "application/x-www-form-urlencoded" },
                body: body.toString()
            });
            if (res.ok) {
                window.location.reload();
                return;
            }
            alert("Não foi possível mover o serviço.");
        });
    });
});
