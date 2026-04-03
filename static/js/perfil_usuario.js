(() => {
  const forms = document.querySelectorAll(".perfil-form, .perfil-foto-form");
  if (!forms.length) return;

  function setButtonLoading(btn, loadingText) {
    if (!btn || btn.dataset.submitting === "1") return;
    btn.dataset.submitting = "1";
    btn.dataset.originalText = (btn.textContent || "").trim();
    btn.classList.add("is-loading");
    btn.disabled = true;
    if (loadingText) btn.textContent = loadingText;
  }

  forms.forEach((form) => {
    form.addEventListener("submit", (event) => {
      const submitter = event.submitter || form.querySelector("button[type='submit']");
      if (!submitter) return;

      if (submitter.dataset.submitting === "1") {
        event.preventDefault();
        return;
      }

      const loadingText =
        submitter.dataset.loadingText ||
        (submitter.textContent && submitter.textContent.trim() ? submitter.textContent.trim() : "Salvando...");

      // Permite pintar o estado visual antes do POST/redirecionamento.
      event.preventDefault();
      setButtonLoading(submitter, loadingText);
      window.setTimeout(() => form.submit(), 120);
    });
  });
})();
