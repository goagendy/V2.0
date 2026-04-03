(function () {
  const searchInput = document.getElementById("faqSearch");
  const chips = Array.from(document.querySelectorAll(".faq-chip"));
  const cards = Array.from(document.querySelectorAll(".faq-card"));
  const emptyState = document.getElementById("faqSemResultado");

  if (!searchInput || !chips.length || !cards.length) return;

  let categoriaAtiva = "todas";

  function normalize(text) {
    return (text || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }

  function render() {
    const termo = normalize(searchInput.value.trim());
    let visiveis = 0;

    cards.forEach((card) => {
      const categoria = card.getAttribute("data-categoria") || "";
      const texto = normalize(card.textContent);
      const categoriaOk = categoriaAtiva === "todas" || categoria === categoriaAtiva;
      const termoOk = !termo || texto.includes(termo);
      const show = categoriaOk && termoOk;
      card.hidden = !show;
      if (show) visiveis += 1;
    });

    if (emptyState) emptyState.hidden = visiveis > 0;
  }

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      categoriaAtiva = chip.getAttribute("data-categoria") || "todas";
      chips.forEach((c) => c.classList.remove("ativo"));
      chip.classList.add("ativo");
      render();
    });
  });

  searchInput.addEventListener("input", render);
  render();
})();
