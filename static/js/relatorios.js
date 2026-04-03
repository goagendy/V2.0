/* =========================
   INIT (DOM READY)
========================= */
document.addEventListener("DOMContentLoaded", () => {

  // Remove qualquer ativo inicial da sidebar
  document.querySelectorAll('.sidebar-relatorios button')
    .forEach(b => b.classList.remove('ativo'));

  // Eventos da sidebar
  document.querySelectorAll(".sidebar-relatorios button").forEach(btn => {
    btn.addEventListener("click", () => {
      btn.classList.toggle("ativo");
      aplicarFiltros();
    });
  });

  // Botão filtrar por data
  document.getElementById("filtrar")?.addEventListener("click", aplicarFiltros);
  document.getElementById("baixarRelatorio")?.addEventListener("click", baixarRelatorio);

  // Carrega profissionais na sidebar
  carregarProfissionaisSidebar();

  // Primeira carga
  aplicarFiltros();
});


/* =========================
   UTIL - COLETA FILTROS ATIVOS
========================= */
function getFiltrosAtivos() {
  const statusSelecionados = [];
  const pagamentosSelecionados = [];

  document.querySelectorAll("[data-status].ativo").forEach(btn => {
    statusSelecionados.push(btn.dataset.status);
  });

  document.querySelectorAll("[data-pagamento].ativo").forEach(btn => {
    pagamentosSelecionados.push(btn.dataset.pagamento);
  });

  const profissionalBtn = document.querySelector("[data-profissional].ativo");
  const profissionalId = profissionalBtn ? profissionalBtn.dataset.profissional : null;

  const inicio = normalizarDataInput(document.getElementById("inicio")?.value);
  const fim = normalizarDataInput(document.getElementById("fim")?.value);

  return {
    statusSelecionados,
    pagamentosSelecionados,
    profissionalId,
    inicio,
    fim
  };
}

function normalizarDataInput(valor) {
  const raw = (valor || "").trim();
  if (!raw) return "";
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;
  const m = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
  if (m) return `${m[3]}-${m[2]}-${m[1]}`;
  return raw;
}

function formatarDataBR(valor) {
  const raw = (valor || "").trim();
  if (!raw) return "-";
  const mIso = raw.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (mIso) {
    const dia = String(mIso[3]).padStart(2, "0");
    const mes = String(mIso[2]).padStart(2, "0");
    return `${dia}/${mes}/${mIso[1]}`;
  }
  const mBarra = raw.match(/^(\d{4})\/(\d{1,2})\/(\d{1,2})/);
  if (mBarra) {
    const dia = String(mBarra[3]).padStart(2, "0");
    const mes = String(mBarra[2]).padStart(2, "0");
    return `${dia}/${mes}/${mBarra[1]}`;
  }
  const mBr = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
  if (mBr) return `${mBr[1]}/${mBr[2]}/${mBr[3]}`;
  return raw;
}


/* =========================
   PROFISSIONAIS (SIDEBAR)
========================= */
async function carregarProfissionaisSidebar() {
  const container = document.getElementById("profissionaisLista");
  if (!container) return;

  try {
    const res = await fetch("/api/profissionais");
    const data = await res.json();
    container.innerHTML = "";

    if (!data.profissionais || !data.profissionais.length) {
      container.innerHTML = "<p>Nenhum profissional cadastrado</p>";
      return;
    }

    data.profissionais.forEach(p => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = p.nome;
      btn.dataset.profissional = p.id;

      btn.addEventListener("click", () => {
        const ativo = btn.classList.contains("ativo");
        document.querySelectorAll("[data-profissional].ativo")
          .forEach(b => b.classList.remove("ativo"));
        if (!ativo) btn.classList.add("ativo");
        aplicarFiltros();
      });

      container.appendChild(btn);
    });
  } catch (err) {
    console.error("Erro ao carregar profissionais:", err);
  }
}


/* =========================
   CARREGA RESUMO (CARDS)
========================= */
async function carregarResumoComFiltros() {
  const {
    statusSelecionados,
    pagamentosSelecionados,
    profissionalId,
    inicio,
    fim
  } = getFiltrosAtivos();

  const params = new URLSearchParams();

  if (statusSelecionados.length) {
    params.append("status", statusSelecionados.join(","));
  }

  if (pagamentosSelecionados.length) {
    params.append("pagamento", pagamentosSelecionados.join(","));
  }

  if (inicio) params.append("inicio", inicio);
  if (fim) params.append("fim", fim);
  if (profissionalId) params.append("profissional_id", profissionalId);

  try {
    const res = await fetch(`/api/relatorios/resumo?${params.toString()}`);
    const data = await res.json();

    document.getElementById("card-faturamento").innerText =
      `R$ ${Number(data.faturamento || 0).toFixed(2)}`;

    document.getElementById("card-pix").innerText =
      `R$ ${Number(data.pix || 0).toFixed(2)}`;

    document.getElementById("card-dinheiro").innerText =
      `R$ ${Number(data.dinheiro || 0).toFixed(2)}`;

    document.getElementById("card-cartao").innerText =
      `R$ ${Number(data.cartao || 0).toFixed(2)}`;

    document.getElementById("card-cartao-credito").innerText =
      `R$ ${Number(data.cartao_credito || 0).toFixed(2)}`;

    document.getElementById("card-cartao-debito").innerText =
      `R$ ${Number(data.cartao_debito || 0).toFixed(2)}`;

    document.getElementById("card-comissoes").innerText =
      `R$ ${Number(data.comissoes || 0).toFixed(2)}`;

    document.getElementById("card-atendidos").innerText =
      data.atendidos || 0;

  } catch (err) {
    console.error("Erro ao carregar cards:", err);
  }
}


/* =========================
   APLICA FILTROS (TABELA + CARDS)
========================= */
async function aplicarFiltros() {
  const {
    statusSelecionados,
    pagamentosSelecionados,
    profissionalId,
    inicio,
    fim
  } = getFiltrosAtivos();

  const params = new URLSearchParams();

  if (statusSelecionados.length) {
    params.append("status", statusSelecionados.join(","));
  }

  if (pagamentosSelecionados.length) {
    params.append("pagamento", pagamentosSelecionados.join(","));
  }

  if (inicio) params.append("inicio", inicio);
  if (fim) params.append("fim", fim);
  if (profissionalId) params.append("profissional_id", profissionalId);

  try {
    const res = await fetch(`/api/relatorios/agendamentos?${params.toString()}`);
    const data = await res.json();
    renderTabelaAgendamentos(data.dados);
  } catch (err) {
    console.error("Erro ao aplicar filtros:", err);
  }

  // 🔥 Cards sempre sincronizados
  carregarResumoComFiltros();
}


/* =========================
   RENDERIZA TABELA
========================= */
function renderTabelaAgendamentos(dados) {
  const tbody = document.querySelector("#tabela-relatorio tbody");
  tbody.innerHTML = "";

  if (!dados || !dados.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" style="text-align:center; padding:15px;">
          Nenhum registro encontrado
        </td>
      </tr>
    `;
    return;
  }

  dados.forEach(d => {
    const dataTexto = formatarDataBR(d.data_formatada || d.data || "-")
      .replace(/<br\s*\/?>/gi, "")
      .trim()
      .replace(/\s+/g, " ")
      .replace(/-/g, "&#8209;");
    const pagamentoTexto = String(d.pagamento_label || d.pagamento || "-")
      .replace(/<br\s*\/?>/gi, " ")
      .trim()
      .replace(/\s+/g, " ");
    const pagamentoTextoNoWrap = pagamentoTexto.replace(/ /g, "&nbsp;");
    const pagamentoClasse = d.pagamento || "";
    const pagamentoMarkup = pagamentoClasse
      ? `<span class="pagamento ${pagamentoClasse}">${pagamentoTextoNoWrap}</span>`
      : pagamentoTexto;
    tbody.innerHTML += `
      <tr>
        <td class="col-data">${dataTexto}</td>
        <td>${d.hora_inicio}</td>
        <td>${d.cliente}</td>
        <td>${d.servico}</td>
        <td>
          <span class="status ${d.status}">
            ${d.status}
          </span>
        </td>
        <td class="col-pagamento">
          ${pagamentoMarkup}
        </td>
      </tr>
    `;
  });
}

function montarParamsRelatorio() {
  const {
    statusSelecionados,
    pagamentosSelecionados,
    profissionalId,
    inicio,
    fim
  } = getFiltrosAtivos();

  const params = new URLSearchParams();

  if (statusSelecionados.length) {
    params.append("status", statusSelecionados.join(","));
  }

  if (pagamentosSelecionados.length) {
    params.append("pagamento", pagamentosSelecionados.join(","));
  }

  if (inicio) params.append("inicio", inicio);
  if (fim) params.append("fim", fim);
  if (profissionalId) params.append("profissional_id", profissionalId);

  return params;
}

function baixarRelatorio() {
  const params = montarParamsRelatorio();
  window.location.href = `/api/relatorios/baixar?${params.toString()}`;
}
