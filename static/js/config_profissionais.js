document.getElementById("modalProfissional").addEventListener("click", function(e) {
    if (e.target.id === "modalProfissional") {
        fecharModalProfissional();
    }
});


function abrirModalProfissional() {
    document.getElementById("modalProfissional").style.display = "flex";
}

function fecharModalProfissional() {
    document.getElementById("modalProfissional").style.display = "none";
}

document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".input-foto").forEach(input => {
        input.addEventListener("change", () => {
            if (input.files && input.files.length > 0) {
                const form = input.closest("form");
                if (form) form.submit();
            }
        });
    });
});

