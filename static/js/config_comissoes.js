const profissionalSelect = document.getElementById("profissionalSelect");
const servicoSelect = document.getElementById("servicoSelect");
const tipoComissao = document.getElementById("tipoComissao");
const valorComissao = document.getElementById("valorComissao");
const btnSalvarComissao = document.getElementById("btnSalvarComissao");
const comissoesLista = document.getElementById("comissoesLista");

async function carregarProfissionais() {
    const res = await fetch("/api/profissionais");
    const data = await res.json();
    profissionalSelect.innerHTML = "";

    data.profissionais.forEach(p => {
        const opt = document.createElement("option");
        opt.value = p.id;
        opt.textContent = p.nome;
        profissionalSelect.appendChild(opt);
    });
}

async function carregarServicos() {
    const res = await fetch("/api/servicos");
    const data = await res.json();
    servicoSelect.innerHTML = "";

    data.servicos.forEach(s => {
        const opt = document.createElement("option");
        opt.value = s.id;
        opt.textContent = `${s.nome} (R$ ${Number(s.valor).toFixed(2)})`;
        servicoSelect.appendChild(opt);
    });
}

function formatarComissao(tipo, valor) {
    if (tipo === "PERCENTUAL") {
        return `${valor}%`;
    }
    return `R$ ${Number(valor).toFixed(2)}`;
}

async function carregarComissoes() {
    const res = await fetch("/api/comissoes");
    const data = await res.json();
    comissoesLista.innerHTML = "";

    data.comissoes.forEach(c => {
        const card = document.createElement("div");
        card.className = "card-comissao";
        card.innerHTML = `
            <div class="info">
                <strong>${c.profissional}</strong>
                <span>${c.servico} • ${formatarComissao(c.tipo, c.valor)}</span>
            </div>
            <div class="acoes">
                <button class="editar" data-id="${c.id}">
                    <i class="fa-solid fa-pen"></i>
                </button>
                <button class="excluir" data-id="${c.id}">
                    <i class="fa-solid fa-trash"></i>
                </button>
            </div>
        `;

        card.querySelector(".editar").onclick = () => {
            profissionalSelect.value = c.profissional_id;
            servicoSelect.value = c.servico_id;
            tipoComissao.value = c.tipo;
            valorComissao.value = c.valor;
            valorComissao.focus();
        };

        card.querySelector(".excluir").onclick = async () => {
            if (window.showConfirm) {
                const ok = await window.showConfirm("Deseja excluir esta comissão?");
                if (!ok) return;
            } else {
                if (!confirm("Deseja excluir esta comissão?")) return;
            }

            await fetch(`/api/comissoes/${c.id}`, { method: "DELETE" });
            carregarComissoes();
        };

        comissoesLista.appendChild(card);
    });
}

async function salvarComissao() {
    const payload = {
        profissional_id: profissionalSelect.value,
        servico_id: servicoSelect.value,
        tipo: tipoComissao.value,
        valor: valorComissao.value
    };

    const res = await fetch("/api/comissoes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    });

    if (!res.ok) {
        const data = await res.json();
        alert(data.erro || "Erro ao salvar comissão");
        return;
    }

    valorComissao.value = "";
    carregarComissoes();
}

btnSalvarComissao.addEventListener("click", salvarComissao);

carregarProfissionais();
carregarServicos();
carregarComissoes();
