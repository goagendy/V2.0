document.addEventListener("DOMContentLoaded", () => {
  const fotosGrid = document.getElementById("fotosGrid");
  const fotoPerfilForm = document.getElementById("fotoPerfilForm");
  const fotosClienteForm = document.getElementById("fotosClienteForm");
  const observacoesForm = document.querySelector(".observacoes-form");
  const lightbox = document.getElementById("fotoLightbox");
  const lightboxImg = document.getElementById("fotoLightboxImg");

  if (fotoPerfilForm) {
    fotoPerfilForm.addEventListener("change", async (e) => {
      const input = e.target;
      if (!input || input.type !== "file" || !input.files || !input.files.length) return;
      const formData = new FormData(fotoPerfilForm);
      try {
        const res = await fetch(fotoPerfilForm.action, {
          method: "POST",
          body: formData
        });
        if (!res.ok) throw new Error("Nao foi possivel atualizar a foto.");
        window.location.reload();
      } catch (err) {
        if (window.showToast) window.showToast(err.message || "Erro ao atualizar foto.", "error");
        else alert(err.message || "Erro ao atualizar foto.");
      }
    });
  }

  if (fotosClienteForm) {
    fotosClienteForm.addEventListener("change", async (e) => {
      const input = e.target;
      if (!input || input.type !== "file" || !input.files || !input.files.length) return;
      const formData = new FormData(fotosClienteForm);
      try {
        const res = await fetch(fotosClienteForm.action, {
          method: "POST",
          headers: { "Accept": "application/json" },
          body: formData
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.erro || "Erro ao adicionar fotos.");
        window.location.reload();
      } catch (err) {
        if (window.showToast) window.showToast(err.message || "Erro ao adicionar fotos.", "error");
        else alert(err.message || "Erro ao adicionar fotos.");
      }
    });
  }

  if (observacoesForm) {
    observacoesForm.addEventListener("submit", () => {
      const btn = observacoesForm.querySelector("button[type='submit']");
      if (!btn) return;
      btn.disabled = true;
      btn.textContent = "Salvando...";
    });
  }

  fotosGrid?.addEventListener("click", async (e) => {
    const btn = e.target.closest(".foto-del");
    if (btn) {
      const fotoId = btn.getAttribute("data-foto-id");
      if (!fotoId) return;

      const msg = "Excluir esta foto do cliente?";
      const confirmar = window.showConfirm ? await window.showConfirm(msg) : window.confirm(msg);
      if (!confirmar) return;

      try {
        const res = await fetch(`${window.location.pathname}/fotos/${fotoId}`, {
          method: "DELETE",
          headers: { "Accept": "application/json" }
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.erro || "Erro ao excluir foto.");
        window.location.reload();
      } catch (err) {
        if (window.showToast) window.showToast(err.message || "Erro ao excluir foto.", "error");
        else alert(err.message || "Erro ao excluir foto.");
      }
      return;
    }

    const img = e.target.closest(".foto-card img");
    if (img && lightbox && lightboxImg) {
      lightboxImg.src = img.src;
      lightbox.classList.add("is-open");
      lightbox.setAttribute("aria-hidden", "false");
      document.body.classList.add("lightbox-open");
    }
  });

  if (lightbox) {
    lightbox.addEventListener("click", (e) => {
      const shouldClose = e.target.closest("[data-lightbox-close]");
      if (!shouldClose) return;
      lightbox.classList.remove("is-open");
      lightbox.setAttribute("aria-hidden", "true");
      if (lightboxImg) lightboxImg.src = "";
      document.body.classList.remove("lightbox-open");
    });
  }
});
