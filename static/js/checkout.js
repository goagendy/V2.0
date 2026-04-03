let agendamentoSelecionado = null;
const itensCheckout = new Map();

const lista = document.getElementById("listaCheckout");
const btnFinalizar = document.getElementById("btnFinalizarCheckout");

const overlay = document.getElementById("checkoutOverlay");
const spinner = document.getElementById("spinner");
const checkmark = document.getElementById("checkmark");
const title = document.getElementById("loaderTitle");
const text = document.getElementById("loaderText");

const campoCliente = document.getElementById("cliente");
const campoServico = document.getElementById("servico");
const campoValor = document.getElementById("valor");
const campoForma = document.getElementById("formaPagamento");
const campoParcelasWrap = document.getElementById("parcelasContainer");
const campoParcelas = document.getElementById("parcelasPagamento");
const campoObs = document.getElementById("observacao");
const checkoutTargetId = Number(new URLSearchParams(window.location.search).get("agendamento_id")) || null;

function atualizarCampoParcelas() {
  const ehCartao = campoForma && campoForma.value === "CARTAO";
  if (campoParcelasWrap) {
    campoParcelasWrap.style.display = ehCartao ? "block" : "none";
  }
  if (campoParcelas && !ehCartao) {
    campoParcelas.value = "1";
  }
}

function limparDetalhe() {
  campoCliente.value = "";
  campoServico.value = "";
  campoValor.value = "";
  campoObs.value = "";
  if (campoParcelas) campoParcelas.value = "1";
  agendamentoSelecionado = null;
}

function renderVazio() {
  if (!lista) return;
  if (lista.children.length === 0) {
    const li = document.createElement("li");
    li.className = "checkout-vazio";
    li.textContent = "Nenhum atendimento pendente para checkout.";
    lista.appendChild(li);
  }
}

function carregarLista() {
  fetch("/api/checkout/agendamentos")
    .then(r => r.json())
    .then(data => {
      lista.innerHTML = "";
      itensCheckout.clear();

      data.agendamentos.forEach(a => {
        const li = document.createElement("li");
        li.dataset.id = a.id;
        li.innerHTML = `
          <div class="checkout-item-top">
            <strong>${a.cliente}</strong>
            <span class="checkout-badge">Pendente</span>
          </div>
          <div class="checkout-item-meta">
            <span>${a.servico}</span>
            <span class="checkout-price">R$ ${Number(a.valor).toFixed(2).replace(".", ",")}</span>
          </div>
        `;
        li.onclick = () => carregarDetalhe(a, li);
        lista.appendChild(li);
        itensCheckout.set(a.id, li);

        if (checkoutTargetId && a.id === checkoutTargetId) {
          carregarDetalhe(a, li);
        }
      });

      renderVazio();
    });
}

function carregarDetalhe(a, li) {
  agendamentoSelecionado = a.id;

  lista.querySelectorAll("li").forEach(item => item.classList.remove("ativo"));
  if (li) li.classList.add("ativo");

  campoCliente.value = a.cliente;
  campoServico.value = a.servico;
  campoValor.value = a.valor;
}

async function finalizarCheckout() {
  if (!agendamentoSelecionado) return;

  if (!campoValor.value || Number(campoValor.value) <= 0) {
    alert("Informe um valor valido.");
    return;
  }

  btnFinalizar.disabled = true;

  spinner.style.display = "block";
  checkmark.style.display = "none";
  overlay.classList.remove("fade-out");
  overlay.classList.add("ativo");
  title.innerText = "Processando pagamento";
  text.innerText = "Validando informacoes...";

  await delay(1000);
  text.innerText = "Confirmando pagamento...";

  try {
    const res = await fetch("/api/checkout/finalizar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        agendamento_id: agendamentoSelecionado,
        valor: campoValor.value,
        forma_pagamento: campoForma.value,
        parcelas: campoForma.value === "CARTAO" ? Number((campoParcelas && campoParcelas.value) || 1) : 1,
        observacao: campoObs.value
      })
    });

    if (!res.ok) {
      throw new Error("Erro ao finalizar checkout");
    }

    spinner.style.display = "none";
    checkmark.style.display = "block";
    title.innerText = "Pagamento aprovado";
    text.innerText = "Checkout salvo com sucesso";

    const li = itensCheckout.get(agendamentoSelecionado);
    if (li) li.remove();

    limparDetalhe();
    renderVazio();

    await delay(1200);
    overlay.classList.add("fade-out");
    setTimeout(() => overlay.classList.remove("ativo"), 600);
  } catch (err) {
    alert("Erro ao finalizar pagamento. Tente novamente.");
    overlay.classList.remove("ativo");
  } finally {
    btnFinalizar.disabled = false;
  }
}

function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

if (btnFinalizar) {
  btnFinalizar.addEventListener("click", finalizarCheckout);
}

if (campoForma) {
  campoForma.addEventListener("change", atualizarCampoParcelas);
  atualizarCampoParcelas();
}

carregarLista();
