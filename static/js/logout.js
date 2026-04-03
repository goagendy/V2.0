document.addEventListener("click", function(e) {
    const container = document.querySelector(".container");

    // se clicou fora do container...
    if (!container.contains(e.target)) {
        window.location.href = "/init"; 
        // Se quiser usar Flask certinho:
        // window.location.href = "{{ url_for('servicos') }}";
    }
});
