function formatarMoeda(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function hojeISO() {
    const hoje = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${hoje.getFullYear()}-${pad(hoje.getMonth() + 1)}-${pad(hoje.getDate())}`;
}

let despesaEditandoId = null;

function abrirModalEditarDespesa(d) {
    despesaEditandoId = d.id;
    document.getElementById("editDescricao").value = d.descricao || "";
    document.getElementById("editCategoria").value = d.categoria || "";
    document.getElementById("editValor").value = d.valor || "";
    document.getElementById("editFormaPagamento").value = d.forma_pagamento || "";
    document.getElementById("editData").value = d.data || hojeISO();
    const modal = document.getElementById("modalEditarDespesa");
    if (modal) {
        modal.style.display = "flex";
        modal.classList.add("is-open");
        modal.setAttribute("aria-hidden", "false");
    }
}

function fecharModalEditarDespesa() {
    despesaEditandoId = null;
    const modal = document.getElementById("modalEditarDespesa");
    if (modal) {
        modal.style.display = "none";
        modal.classList.remove("is-open");
        modal.setAttribute("aria-hidden", "true");
    }
}

let savingShownAt = 0;

function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

function mostrarSalvando() {
    const el = document.getElementById("savingOverlay");
    const card = document.getElementById("savingCard");
    const text = document.getElementById("savingText");
    if (el) {
        savingShownAt = Date.now();
        el.style.display = "flex";
        el.classList.add("is-open");
        el.setAttribute("aria-hidden", "false");
    }
    if (card) card.classList.remove("is-success");
    if (text) text.textContent = "Salvando...";
}

function ocultarSalvando() {
    const el = document.getElementById("savingOverlay");
    if (el) {
        el.classList.remove("is-open");
        el.setAttribute("aria-hidden", "true");
        el.style.display = "none";
    }
}

async function finalizarSalvandoSucesso() {
    const card = document.getElementById("savingCard");
    const text = document.getElementById("savingText");
    const minSaving = 900;
    const successTime = 700;
    const elapsed = Date.now() - savingShownAt;
    const wait = Math.max(0, minSaving - elapsed);
    if (wait) await sleep(wait);
    if (card) card.classList.add("is-success");
    if (text) text.textContent = "Concluido";
    await sleep(successTime);
    ocultarSalvando();
}

async function carregarDespesas() {
    const inicio = document.getElementById("filtroInicio").value;
    const fim = document.getElementById("filtroFim").value;
    const params = inicio && fim ? `?inicio=${inicio}&fim=${fim}` : "";

    const res = await fetch(`/api/despesas${params}`);
    const data = await res.json();
    const lista = document.getElementById("listaDespesas");
    const resumo = document.getElementById("resumoDespesas");
    lista.innerHTML = "";

    if (!data.despesas || data.despesas.length === 0) {
        lista.innerHTML = `<div class="vazio">Nenhuma despesa registrada.</div>`;
        resumo.textContent = "Total: R$ 0,00";
        return;
    }

    let total = 0;
    data.despesas.forEach(d => {
        total += Number(d.valor || 0);
        const item = document.createElement("div");
        item.className = "item-despesa";
        const descricao = (d.descricao || "").trim() || "Sem descricao";
        const categoria = (d.categoria || "").trim() || "Sem categoria";
        const forma = (d.forma_pagamento || "").trim() || "Sem forma";
        const titulo = categoria;
        const detalhe = descricao;
        item.innerHTML = `
            <div>
                <strong>${titulo}</strong><br>
                <small>${detalhe} - ${forma} - ${d.data}</small>
            </div>
            <div>
                <strong>${formatarMoeda(d.valor)}</strong><br>
                <div class="acoes">
                    <button class="btn-editar" data-id="${d.id}">Editar</button>
                    <button class="btn-excluir" data-id="${d.id}">Excluir</button>
                </div>
            </div>
        `;
        item.querySelector(".btn-editar").addEventListener("click", () => {
            abrirModalEditarDespesa(d);
        });
        item.querySelector(".btn-excluir").addEventListener("click", async () => {
            const ok = window.showConfirm
                ? await window.showConfirm("Deseja excluir esta despesa?")
                : window.confirm("Deseja excluir esta despesa?");
            if (!ok) return;
            await fetch(`/api/despesas/${d.id}`, { method: "DELETE" });
            carregarDespesas();
        });
        lista.appendChild(item);
    });

    resumo.textContent = `Total: ${formatarMoeda(total)}`;
}

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("data").value = hojeISO();

    document.getElementById("formDespesa").addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
            descricao: document.getElementById("descricao").value,
            categoria: document.getElementById("categoria").value,
            valor: document.getElementById("valor").value,
            forma_pagamento: document.getElementById("formaPagamento").value,
            data: document.getElementById("data").value
        };

        mostrarSalvando();
        await fetch("/api/despesas", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        await finalizarSalvandoSucesso();

        e.target.reset();
        document.getElementById("data").value = hojeISO();
        carregarDespesas();
    });

    document.getElementById("btnFiltrar").addEventListener("click", () => {
        carregarDespesas();
    });

    document.querySelectorAll("[data-despesa-edit-close=\"true\"]").forEach((el) => {
        el.addEventListener("click", fecharModalEditarDespesa);
    });

    document.getElementById("btnSalvarEdicaoDespesa").addEventListener("click", async () => {
        if (!despesaEditandoId) return;
        const payload = {
            descricao: document.getElementById("editDescricao").value,
            categoria: document.getElementById("editCategoria").value,
            valor: document.getElementById("editValor").value,
            forma_pagamento: document.getElementById("editFormaPagamento").value,
            data: document.getElementById("editData").value
        };
        mostrarSalvando();
        await fetch(`/api/despesas/${despesaEditandoId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        await finalizarSalvandoSucesso();
        fecharModalEditarDespesa();
        carregarDespesas();
    });

    carregarDespesas();
});
