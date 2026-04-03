function carregarStatus() {
    fetch("/api/status")
        .then(r => r.json())
        .then(data => {
            const lista = document.getElementById("listaStatus");
            lista.innerHTML = "";

            data.status.forEach(s => {
                const div = document.createElement("div");
                div.className = "status";
                div.style.borderColor = s.cor;

                div.innerHTML = `
                    <span>${s.nome}</span>
                    <div>
                        <button onclick="editarStatus(${s.id})">
                            <i class="fa-solid fa-pen"></i>
                        </button>
                        <button onclick="excluirStatus(${s.id})">
                            <i class="fa-solid fa-trash"></i>
                        </button>
                    </div>
                `;

                lista.appendChild(div);
            });
        });
}

function criarStatus() {
    const nome = document.getElementById("nomeStatus").value;
    const cor = document.getElementById("corStatus").value;

    if (!nome) return alert("Informe o nome");

    fetch("/api/status", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({nome, cor})
    }).then(() => {
        document.getElementById("nomeStatus").value = "";
        carregarStatus();
    });
}

function editarStatus(id) {
    const nome = prompt("Novo nome:");
    const cor = prompt("Nova cor (HEX):");

    if (!nome || !cor) return;

    fetch(`/api/status/${id}`, {
        method: "PUT",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({nome, cor, ativo: 1})
    }).then(() => carregarStatus());
}

async function excluirStatus(id) {
    if (!window.showConfirm) {
        if (!confirm("Deseja excluir este status?")) return;
    } else {
        const ok = await window.showConfirm("Deseja excluir este status?");
        if (!ok) return;
    }

    fetch(`/api/status/${id}`, {
        method: "DELETE"
    }).then(r => {
        if (!r.ok) alert("Status em uso!");
        carregarStatus();
    });
}

carregarStatus();
