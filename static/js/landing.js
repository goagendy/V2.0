document.addEventListener("DOMContentLoaded", () => {
  const animateTargets = Array.from(document.querySelectorAll("[data-aos]"));

  if (window.AOS) {
    window.AOS.init({
      duration: 900,
      easing: "ease-out-cubic",
      once: false,
      mirror: true,
      offset: 100,
    });
  }

  // Garante entrada/saida no scroll (inclusive quando volta para cima).
  if (animateTargets.length && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("aos-animate");
          } else {
            entry.target.classList.remove("aos-animate");
          }
        });
      },
      {
        threshold: 0.18,
        rootMargin: "0px 0px -8% 0px",
      }
    );

    animateTargets.forEach((el) => observer.observe(el));
  }

  const planButtons = document.querySelectorAll("[data-plan-target]");

  planButtons.forEach((btn) => {
    btn.addEventListener("click", (event) => {
      const planId = btn.getAttribute("data-plan-target");
      if (planId) {
        event.preventDefault();
        const destino = `/checkout-plano?plan=${encodeURIComponent(planId)}`;
        window.location.href = destino;
      }
    });
  });

  const lightbox = document.getElementById("landingLightbox");
  const lightboxImg = document.getElementById("landingLightboxImg");
  const previewLinks = document.querySelectorAll(".teaser-shot[data-preview-src]");

  const abrirPreview = (src) => {
    if (!lightbox || !lightboxImg || !src) return;
    lightbox.removeAttribute("hidden");
    lightboxImg.src = src;
    lightbox.classList.add("is-open");
    lightbox.setAttribute("aria-hidden", "false");
  };

  const fecharPreview = () => {
    if (!lightbox || !lightboxImg) return;
    lightbox.classList.remove("is-open");
    lightbox.setAttribute("aria-hidden", "true");
    lightboxImg.src = "";
    setTimeout(() => {
      lightbox.setAttribute("hidden", "");
    }, 160);
  };

  previewLinks.forEach((link) => {
    link.addEventListener("click", (event) => {
      const src = link.getAttribute("data-preview-src") || link.getAttribute("href");
      if (!src) return;
      event.preventDefault();
      abrirPreview(src);
    });
  });

  if (lightbox) {
    lightbox.addEventListener("click", (event) => {
      if (event.target.closest("[data-lightbox-close]")) {
        fecharPreview();
      }
    });
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && lightbox?.classList.contains("is-open")) {
      fecharPreview();
    }
  });
});
