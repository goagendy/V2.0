function mostrarLoader() {
    const button = document.getElementById("login-submit");
    if (!button) {
        return true;
    }

    button.disabled = true;
    button.dataset.originalText = button.textContent;
    button.textContent = "Entrando...";

    return true;
}
