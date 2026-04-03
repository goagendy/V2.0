const crmState = {
  clientes: [],
  profissionais: [],
  alertaAtualId: null,
  clienteAtual: null,
  modoReagendar: false,
  alertasView: "ativos",
  alertasFiltroTipo: "todos"
};

function formatarData(data) {
  if (!data) return "-";
  const [y, m, d] = data.split("-");
  return `${d}/${m}/${y}`;
}

function limparTelefone(telefone) {
  return (telefone || "").replace(/\D/g, "");
}

function parseDataISO(isoDate) {
  if (!isoDate) return null;
  const [y, m, d] = String(isoDate).split("-").map(Number);
  if (!y || !m || !d) return null;
  return new Date(y, m - 1, d);
}

function diasAteData(dataISO) {
  const data = parseDataISO(dataISO);
  if (!data) return null;
  const hoje = new Date();
  hoje.setHours(0, 0, 0, 0);
  return Math.round((data - hoje) / 86400000);
}

function classificarTipoAlerta(alerta, view) {
  if (view === "excluidos") return "excluido";
  const dias = diasAteData(alerta.data_retorno);
  if (dias === null) return "futuro";
  if (dias < 0) return "atrasado";
  if (dias === 0) return "hoje";
  if (dias <= 3) return "proximo";
  return "futuro";
}

function prioridadeTipoAlerta(tipo) {
  if (tipo === "atrasado") return 0;
  if (tipo === "hoje") return 1;
  if (tipo === "proximo") return 2;
  if (tipo === "futuro") return 3;
  return 4;
}

function montarBadgeStatusCliente(status) {
  if (status === "INATIVO") return `<span class="crm-badge inativo">Inativo</span>`;
  if (status === "RETORNO PENDENTE") return `<span class="crm-badge pendente">Retorno pendente</span>`;
  if (status === "COM RETORNO AGENDADO") return `<span class="crm-badge agendado">Com retorno</span>`;
  return `<span class="crm-badge ativo">Ativo</span>`;
}

function montarBadgeAlerta(status, dataRetorno, ultimoStatus = "", colunaAtual = "") {
  const statusNorm = String(status || "").trim().toUpperCase();
  const ultimo = String(ultimoStatus || "").trim().toUpperCase();
  const col = String(colunaAtual || "").trim().toLowerCase();

  if (col === "atendidos") return '<span class="crm-badge atendido">Atendido</span>';
  if (col === "agendados") return '<span class="crm-badge agendado">Agendado</span>';
  if (col === "aguardando") return '<span class="crm-badge pendente">Aguardando resposta do cliente</span>';
  if (col === "contato") return '<span class="crm-badge concluido">Mensagem enviada</span>';
  if (col === "faltantes") return '<span class="crm-badge faltou">Faltou</span>';

  if (statusNorm === "CONCLUIDO" || statusNorm === "MENSAGEM_ENVIADA") return '<span class="crm-badge concluido">Mensagem enviada</span>';
  if (statusNorm === "AGENDADO") return '<span class="crm-badge agendado">Agendado</span>';
  if (statusNorm === "AGUARDANDO_RESPOSTA") return '<span class="crm-badge pendente">Aguardando resposta do cliente</span>';
  if (statusNorm === "NAO_RESPONDEU") return '<span class="crm-badge nao">Nao respondeu</span>';
  if (statusNorm === "REAGENDADO") return `<span class="crm-badge reagendado">Reagendado</span>`;

  if (ultimo.includes("FALTOU")) return '<span class="crm-badge faltou">Faltou</span>';
  if (!statusNorm) return '<span class="crm-badge">Sem alerta</span>';
  return `<span class="crm-badge pendente">${dataRetorno ? "Aguardando" : "Aguardando"}</span>`;
}

async function abrirModalCliente(clienteId) {
  const modal = document.getElementById("modalClienteDetalhe");
  const nomeEl = document.getElementById("detalheNome");
  const telEl = document.getElementById("detalheTelefone");
  const agEl = document.getElementById("detalheAgendamentos");
  const servEl = document.getElementById("detalheServicos");

  if (!modal || !clienteId) return;

  if (nomeEl) nomeEl.textContent = "Carregando...";
  if (telEl) telEl.textContent = "-";
  if (agEl) agEl.innerHTML = "<div class=\"crm-detalhe-item\">Carregando...</div>";
  if (servEl) servEl.innerHTML = "<div class=\"crm-detalhe-item\">Carregando...</div>";

  modal.classList.add("ativo");
  modal.setAttribute("aria-hidden", "false");

  try {
    const res = await fetch(`/api/clientes/${clienteId}/resumo`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.erro || "Erro ao carregar.");

    if (nomeEl) nomeEl.textContent = data.cliente?.nome || "-";
    if (telEl) telEl.textContent = data.cliente?.telefone || "-";

    if (agEl) {
      agEl.classList.add("is-hidden");
      document.getElementById("detalheAgendamentosToggle")?.classList.remove("is-open");
      if (!data.agendamentos?.length) {
        agEl.innerHTML = "<div class=\"crm-detalhe-item\">Sem agendamentos.</div>";
      } else {
        agEl.innerHTML = "";
        data.agendamentos.forEach(a => {
          const div = document.createElement("div");
          div.className = "crm-detalhe-item";
          div.innerHTML = `
            <strong>${formatarData(a.data)} \u00e0s ${a.hora_inicio}</strong>
            <small>${a.servicos || "-"}</small>
            <small>${a.profissional || "-"} • ${a.status || "-"}</small>
          `;
          agEl.appendChild(div);
        });
      }
    }

    if (servEl) {
      servEl.classList.add("is-hidden");
      document.getElementById("detalheServicosToggle")?.classList.remove("is-open");
      if (!data.servicos_top?.length) {
        servEl.innerHTML = "<div class=\"crm-detalhe-item\">Sem servi\u00e7os registrados.</div>";
      } else {
        servEl.innerHTML = "";
        data.servicos_top.forEach(s => {
          const div = document.createElement("div");
          div.className = "crm-detalhe-item";
          div.innerHTML = `<strong>${s.nome}</strong><small>${s.total}x</small>`;
          servEl.appendChild(div);
        });
      }
    }
  } catch (err) {
    if (nomeEl) nomeEl.textContent = "Erro ao carregar";
    if (agEl) agEl.innerHTML = `<div class="crm-detalhe-item">${err.message || "Erro"}</div>`;
    if (servEl) servEl.innerHTML = "<div class=\"crm-detalhe-item\">-</div>";
  }
}

function fecharModalCliente() {
  const modal = document.getElementById("modalClienteDetalhe");
  if (!modal) return;
  modal.classList.remove("ativo");
  modal.setAttribute("aria-hidden", "true");
}

function abrirModalAlerta(cliente) {
  const modal = document.getElementById("modalAlerta");
  const modalCliente = document.getElementById("modalCliente");
  const modalData = document.getElementById("modalData");
  const modalServico = document.getElementById("modalServico");
  const modalProfissional = document.getElementById("modalProfissional");
  const modalObs = document.getElementById("modalObs");
  const modalTitulo = document.getElementById("modalTitulo");

  crmState.clienteAtual = cliente;
  crmState.alertaAtualId = cliente.alerta_id || null;
  crmState.modoReagendar = false;
  if (modalTitulo) modalTitulo.textContent = "Alerta de Retorno";

  modalCliente.value = cliente.cliente || "";
  modalData.value = cliente.alerta_data || "";
  modalServico.value = cliente.alerta_servico || cliente.ultimo_servico || "";
  modalObs.value = cliente.alerta_observacao || "";

  modalProfissional.innerHTML = "";
  const optDefault = document.createElement("option");
  optDefault.value = "";
  optDefault.textContent = "Selecione";
  modalProfissional.appendChild(optDefault);
  crmState.profissionais.forEach(p => {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.nome;
    if (String(p.id) === String(cliente.alerta_profissional_id || "")) opt.selected = true;
    modalProfissional.appendChild(opt);
  });

  modal.classList.add("ativo");
}

function fecharModalAlerta() {
  const modal = document.getElementById("modalAlerta");
  modal.classList.remove("ativo");
  crmState.alertaAtualId = null;
  crmState.clienteAtual = null;
  crmState.modoReagendar = false;
}

async function salvarAlerta() {
  const modalData = document.getElementById("modalData");
  const modalServico = document.getElementById("modalServico");
  const modalProfissional = document.getElementById("modalProfissional");
  const modalObs = document.getElementById("modalObs");

  const payload = {
    cliente_id: crmState.clienteAtual?.cliente_id,
    data_retorno: modalData.value,
    servico_texto: modalServico.value,
    profissional_id: modalProfissional.value || null,
    observacao: modalObs.value
  };

  if (!payload.data_retorno) {
    alert("Selecione a data de retorno.");
    return;
  }

  if (crmState.alertaAtualId) {
    await fetch(`/api/crm/alertas/${crmState.alertaAtualId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
  } else {
    await fetch("/api/crm/alertas", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
  }

  if (crmState.modoReagendar && crmState.alertaAtualId) {
    await atualizarStatusAlerta(crmState.alertaAtualId, "REAGENDADO", payload.data_retorno);
  }

  fecharModalAlerta();
  aplicarFiltros();
}

async function atualizarStatusAlerta(alertaId, status, dataRetorno) {
  await fetch(`/api/crm/alertas/${alertaId}/status`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: status, data_retorno: dataRetorno })
  });
  aplicarFiltros();
}

async function enviarRetorno(cliente) {
  if (!cliente.telefone) {
    alert("Cliente sem telefone cadastrado.");
    return;
  }

  const coluna = obterColunaCliente(cliente);
  const tipoNotificacao = coluna === "faltantes" ? "FALTANTES" : "RETORNO";

  const res = await fetch(`/api/notificacoes/${tipoNotificacao}`);
  if (!res.ok) {
    if (tipoNotificacao === "FALTANTES") {
      alert("Configure a mensagem de Faltantes nas notificacoes.");
    } else {
      alert("Configure a mensagem de retorno nas notificacoes.");
    }
    return;
  }

  const config = await res.json();
  let msg = config.mensagem || "";

  msg = msg
    .replaceAll("{cliente}", cliente.cliente || "")
    .replaceAll("{servico}", cliente.alerta_servico || cliente.ultimo_servico || "")
    .replaceAll("{profissional}", cliente.ultimo_profissional || "")
    .replaceAll("{data}", formatarData(cliente.alerta_data || ""))
    .replaceAll("{hora}", "");

  let telefone = limparTelefone(cliente.telefone);
  if (telefone.length <= 11) telefone = "55" + telefone;
  const url = `https://api.whatsapp.com/send?phone=${telefone}&text=${encodeURIComponent(msg)}`;
  window.open(url, "_blank");

  if (cliente.alerta_id) {
    await fetch(`/api/crm/alertas/${cliente.alerta_id}/status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: "AGUARDANDO", data_retorno: cliente.alerta_data || null })
    });
    await fetch(`/api/crm/alertas/${cliente.alerta_id}/disparar`, { method: "POST" });
    await aplicarFiltros();
  }
}

function renderTabela() {
  const tbody = document.getElementById("crmTabelaBody");
  if (!tbody) return;
  tbody.innerHTML = "";

  if (!crmState.clientes.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="8" style="text-align:center; padding:16px;">Nenhum cliente encontrado</td>
      </tr>
    `;
    return;
  }

  crmState.clientes.forEach(cliente => {
    const tr = document.createElement("tr");
    if (cliente.is_hoje) tr.classList.add("is-today");
    if (cliente.is_atrasado) tr.classList.add("is-late");

    const colunaAtual = obterColunaCliente(cliente);
    const ocultarAcoesAgendados = colunaAtual === "agendados";

    const alertaTexto = cliente.alerta_data
      ? `${formatarData(cliente.alerta_data)}`
      : "-";

    tr.innerHTML = `
      <td><button type="button" class="crm-cliente-link" data-cliente-id="${cliente.cliente_id}">${cliente.cliente}</button></td>
      <td>${cliente.telefone || "-"}</td>
      <td>${cliente.ultimo_atendimento ? formatarData(cliente.ultimo_atendimento) : "-"}</td>
      <td>${cliente.ultimo_servico || "-"}</td>
      <td>${cliente.ultimo_profissional || "-"}</td>
      <td>${montarBadgeStatusCliente(cliente.cliente_status)}</td>
      <td>
        ${montarBadgeAlerta(cliente.alerta_status, cliente.alerta_data, cliente.ultimo_status, colunaAtual)}
        <div class="crm-retorno-data">${alertaTexto}</div>
      </td>
      <td>
        <div class="crm-acoes">
          ${ocultarAcoesAgendados ? "" : `<button type="button" class="acao-alerta">${cliente.alerta_id ? "Editar alerta" : "Criar alerta"}</button>`}
          ${ocultarAcoesAgendados ? "" : `<button type="button" class="acao-enviar">Enviar</button>`}
          ${cliente.alerta_id ? `<button type="button" class="acao-reagendar">Reagendar</button>` : ""}
          ${(!ocultarAcoesAgendados && cliente.alerta_id) ? `<button type="button" class="success acao-concluir">Concluir</button>` : ""}
          ${(!ocultarAcoesAgendados && cliente.alerta_id) ? `<button type="button" class="danger acao-nao">Nao respondeu</button>` : ""}
        </div>
      </td>
    `;

    const btnAlerta = tr.querySelector(".acao-alerta");
    if (btnAlerta) btnAlerta.addEventListener("click", () => abrirModalAlerta(cliente));

    const btnCliente = tr.querySelector(".crm-cliente-link");
    if (btnCliente) {
      btnCliente.addEventListener("click", () => abrirModalCliente(cliente.cliente_id));
    }

    const btnEnviar = tr.querySelector(".acao-enviar");
    if (btnEnviar) btnEnviar.addEventListener("click", () => enviarRetorno(cliente));

    const btnReagendar = tr.querySelector(".acao-reagendar");
    if (btnReagendar) {
      btnReagendar.addEventListener("click", () => {
        abrirModalAlerta(cliente);
        crmState.modoReagendar = true;
        const modalTitulo = document.getElementById("modalTitulo");
        if (modalTitulo) modalTitulo.textContent = "Reagendar retorno";
      });
    }

    const btnConcluir = tr.querySelector(".acao-concluir");
    if (btnConcluir) {
      btnConcluir.addEventListener("click", () => atualizarStatusAlerta(cliente.alerta_id, "MENSAGEM_ENVIADA"));
    }

    const btnNao = tr.querySelector(".acao-nao");
    if (btnNao) {
      btnNao.addEventListener("click", () => atualizarStatusAlerta(cliente.alerta_id, "NAO_RESPONDEU"));
    }

    tbody.appendChild(tr);
  });
}

function montarCardCliente(cliente) {
  const card = document.createElement("div");
  card.className = "crm-card";
  card.draggable = true;
  card.dataset.clienteId = String(cliente.cliente_id || "");
  card.dataset.alertaId = String(cliente.alerta_id || "");
  card.dataset.coluna = obterColunaCliente(cliente);
  if (cliente.is_hoje) card.classList.add("is-today");
  if (cliente.is_atrasado) card.classList.add("is-late");

  const colunaAtual = obterColunaCliente(cliente);
  const ocultarAcoesAgendados = colunaAtual === "agendados";
  const alertaTexto = cliente.alerta_data
    ? `${formatarData(cliente.alerta_data)}`
    : "-";

  const alertaAtraso = cliente.is_atrasado
    ? `<div class="crm-card-alert">Retorno vencido. Cliente com alerta atrasado.</div>`
    : "";

  card.innerHTML = `
    <div class="crm-card-top">
      <button type="button" class="crm-card-name crm-cliente-link" data-cliente-id="${cliente.cliente_id}">${cliente.cliente}</button>
      ${montarBadgeAlerta(cliente.alerta_status, cliente.alerta_data, cliente.ultimo_status, colunaAtual)}
    </div>
    ${alertaAtraso}
    <div class="crm-card-meta">
      <div class="crm-card-meta-line">
        <div class="crm-card-meta-item is-main"><strong>Servico:</strong> ${cliente.ultimo_servico || "-"}</div>
      </div>
      <div class="crm-card-meta-line">
        <div class="crm-card-meta-item is-grow"><strong>Ultimo:</strong> ${cliente.ultimo_atendimento ? formatarData(cliente.ultimo_atendimento) : "-"}</div>
        <div class="crm-card-meta-item is-grow"><strong>Retorno:</strong> ${alertaTexto}</div>
      </div>
      <div class="crm-card-meta-line">
        <div class="crm-card-meta-item is-main"><strong>Prof.:</strong> ${cliente.ultimo_profissional || "-"}</div>
      </div>
    </div>
    <div class="crm-card-actions crm-card-actions--primary">
      ${ocultarAcoesAgendados ? "" : `<button type="button" class="acao-enviar">Enviar</button>`}
      <button type="button" class="acao-agendar">Agendar</button>
      ${(!ocultarAcoesAgendados && cliente.alerta_id) ? `<button type="button" class="success acao-concluir">Concluir</button>` : ""}
    </div>
    <div class="crm-card-actions crm-card-actions--secondary">
      ${ocultarAcoesAgendados ? "" : `<button type="button" class="acao-alerta">${cliente.alerta_id ? "Editar alerta" : "Criar alerta"}</button>`}
      <button type="button" class="danger acao-excluir-alerta">Excluir</button>
    </div>
  `;

  const btnAlerta = card.querySelector(".acao-alerta");
  if (btnAlerta) btnAlerta.addEventListener("click", () => abrirModalAlerta(cliente));

  const btnCliente = card.querySelector(".crm-cliente-link");
  if (btnCliente) {
    btnCliente.addEventListener("click", () => abrirModalCliente(cliente.cliente_id));
  }

  const btnEnviar = card.querySelector(".acao-enviar");
  if (btnEnviar) btnEnviar.addEventListener("click", () => enviarRetorno(cliente));

  const btnAgendar = card.querySelector(".acao-agendar");
  if (btnAgendar) {
    btnAgendar.addEventListener("click", async () => {
      try {
        if (window.showConfirm) {
          const ok = await window.showConfirm("Deseja agendar esse cliente agora?");
          if (!ok) return;
        } else {
          const ok = confirm("Deseja agendar esse cliente agora?");
          if (!ok) return;
        }
        const alertaId = await garantirAlertaParaCliente(cliente);
        await atualizarStatusAlerta(alertaId, "AGENDADO", cliente.alerta_data || new Date().toISOString().slice(0, 10));
        const profParam = cliente.ultimo_profissional_id ? `&profissional_id=${cliente.ultimo_profissional_id}` : "";
        window.location.href = `/agenda?cliente_id=${cliente.cliente_id}${profParam}`;
      } catch (err) {
        alert(err.message || "Erro ao preparar agendamento.");
      }
    });
  }

  const btnConcluir = card.querySelector(".acao-concluir");
  if (btnConcluir) {
    btnConcluir.addEventListener("click", () => atualizarStatusAlerta(cliente.alerta_id, "MENSAGEM_ENVIADA"));
  }

  const btnExcluir = card.querySelector(".acao-excluir-alerta");
  if (btnExcluir) {
    btnExcluir.addEventListener("click", async () => {
      const coluna = obterColunaCliente(cliente);
      if (coluna === "atendidos" || coluna === "faltantes") {
        if (window.showConfirm) {
          const ok = await window.showConfirm("Deseja excluir este cliente do CRM?");
          if (!ok) return;
        } else {
          if (!confirm("Deseja excluir este cliente do CRM?")) return;
        }
        const motivo = await showMotivoModal();
        if (motivo === null) return;
        await excluirClienteDoCRM(cliente.cliente_id, motivo);
        if (cliente.alerta_id) await excluirAlerta(cliente.alerta_id);
        await aplicarFiltros();
        carregarAlertasPainel();
        return;
      }

      if (window.showConfirm) {
        const ok = await window.showConfirm("Deseja remover este alerta?");
        if (!ok) return;
      } else {
        if (!confirm("Deseja remover este alerta?")) return;
      }
      if (cliente.alerta_id) {
        await excluirAlerta(cliente.alerta_id);
      }
      await aplicarFiltros();
      carregarAlertasPainel();
    });
  }

  card.addEventListener("dragstart", (e) => {
    card.classList.add("is-dragging");
    e.dataTransfer.setData("text/plain", JSON.stringify({
      cliente_id: cliente.cliente_id,
      alerta_id: cliente.alerta_id || null
    }));
  });

  card.addEventListener("dragend", () => {
    card.classList.remove("is-dragging");
  });

  return card;
}

function obterColunaCliente(cliente) {
  const ultimoStatus = String(cliente.ultimo_status || "").trim().toUpperCase();
  const foiAtendido = ultimoStatus.includes("ATEND");
  const faltou = ultimoStatus.includes("FALTOU");

  // Mostra no board apenas clientes com atendimento ou falta.
  if (!foiAtendido && !faltou) return null;
  // Cliente faltante vai para a coluna Faltantes apenas quando ainda nao possui
  // um status de alerta no fluxo do CRM.
  if (faltou && !cliente.alerta_status) return "faltantes";

  if (cliente.alerta_status === "ARQUIVADO") return null;
  if (cliente.alerta_status === "CONCLUIDO" || cliente.alerta_status === "MENSAGEM_ENVIADA") return "contato";
  if (cliente.alerta_status === "AGUARDANDO_RESPOSTA") return "aguardando";
  if (cliente.alerta_status === "REAGENDADO") return "aguardando";
  if (cliente.alerta_status === "NAO_RESPONDEU") return "aguardando";
  if (cliente.alerta_status === "AGENDADO") return "agendados";
  if (cliente.alerta_status === "FALTOU") return "faltantes";
  return "atendidos";
}

function renderBoard() {
  const colAtendidos = document.getElementById("col-atendidos");
  const colContato = document.getElementById("col-contato");
  const colAguardando = document.getElementById("col-aguardando");
  const colAgendados = document.getElementById("col-agendados");
  const colFaltantes = document.getElementById("col-faltantes");

  if (!colAtendidos || !colContato || !colAguardando || !colAgendados || !colFaltantes) return;

  colAtendidos.innerHTML = "";
  colContato.innerHTML = "";
  colAguardando.innerHTML = "";
  colAgendados.innerHTML = "";
  colFaltantes.innerHTML = "";

  const counters = { atendidos: 0, contato: 0, aguardando: 0, agendados: 0, faltantes: 0 };
  const totals = { atendidos: 0, contato: 0, aguardando: 0, agendados: 0, faltantes: 0 };

  crmState.clientes.forEach(cliente => {
    const col = obterColunaCliente(cliente);
    if (!col) return;
    const card = montarCardCliente(cliente);

    if (col === "contato") colContato.appendChild(card);
    else if (col === "aguardando") colAguardando.appendChild(card);
    else if (col === "agendados") colAgendados.appendChild(card);
    else if (col === "faltantes") colFaltantes.appendChild(card);
    else colAtendidos.appendChild(card);

    counters[col] += 1;
    totals[col] += Number(cliente.ultimo_valor || 0);
  });

  const setCount = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(val);
  };
  const setMoney = (id, val) => {
    const el = document.getElementById(id);
    if (!el) return;
    const formatted = Number(val || 0).toLocaleString("pt-BR", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    });
    el.textContent = `R$ ${formatted}`;
  };

  setCount("col-atendidos-count", counters.atendidos);
  setCount("col-contato-count", counters.contato);
  setCount("col-aguardando-count", counters.aguardando);
  setCount("col-agendados-count", counters.agendados);
  setCount("col-faltantes-count", counters.faltantes);

  setMoney("col-atendidos-total", totals.atendidos);
  setMoney("col-contato-total", totals.contato);
  setMoney("col-aguardando-total", totals.aguardando);
  setMoney("col-agendados-total", totals.agendados);
  setMoney("col-faltantes-total", totals.faltantes);
}

function montarParamsFiltros() {
  const params = new URLSearchParams();
  const q = document.getElementById("crmBusca")?.value || "";
  const status = document.getElementById("crmStatus")?.value || "";
  const profissional = document.getElementById("crmProfissional")?.value || "";
  const inicio = document.getElementById("crmInicio")?.value || "";
  const fim = document.getElementById("crmFim")?.value || "";

  if (q.trim()) params.append("q", q.trim());
  if (status) params.append("status", status);
  if (profissional) params.append("profissional_id", profissional);
  if (inicio) params.append("inicio", inicio);
  if (fim) params.append("fim", fim);
  return params;
}

async function aplicarFiltros() {
  const params = montarParamsFiltros();
  const res = await fetch(`/api/crm/clientes?${params.toString()}`);
  const data = await res.json();
  crmState.clientes = data.clientes || [];
  renderTabela();
  renderBoard();
  carregarAlertasPainel();
}

async function excluirAlerta(alertaId) {
  if (!alertaId) return;
  await fetch(`/api/crm/alertas/${alertaId}`, { method: "DELETE" });
}

async function excluirClienteDoCRM(clienteId, motivo = "") {
  if (!clienteId) return;
  await fetch("/api/crm/excluidos", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cliente_id: clienteId, motivo })
  });
}

async function restaurarClienteDoCRM(clienteId) {
  if (!clienteId) return;
  await fetch(`/api/crm/excluidos/${clienteId}`, { method: "DELETE" });
}

async function excluirPermanenteCRM(clienteId) {
  if (!clienteId) return;
  await fetch(`/api/crm/excluidos/${clienteId}/permanente`, { method: "DELETE" });
}

async function garantirAlertaParaCliente(cliente) {
  if (cliente.alerta_id) return cliente.alerta_id;

  const payload = {
    cliente_id: cliente.cliente_id,
    data_retorno: new Date().toISOString().slice(0, 10),
    servico_texto: cliente.ultimo_servico || "",
    profissional_id: cliente.ultimo_profissional_id || null,
    observacao: ""
  };

  const res = await fetch("/api/crm/alertas", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (res.ok && data.alerta_id) return data.alerta_id;
  throw new Error(data.erro || "Erro ao criar alerta");
}

function setupBoardDnD() {
  document.querySelectorAll(".crm-column").forEach(col => {
    col.addEventListener("dragover", (e) => {
      e.preventDefault();
      col.classList.add("is-drag-over");
    });

    col.addEventListener("dragleave", () => {
      col.classList.remove("is-drag-over");
    });

    col.addEventListener("drop", async (e) => {
      e.preventDefault();
      col.classList.remove("is-drag-over");

      let payload;
      try {
        payload = JSON.parse(e.dataTransfer.getData("text/plain"));
      } catch {
        return;
      }

      const cliente = crmState.clientes.find(c => String(c.cliente_id) === String(payload.cliente_id));
      if (!cliente) return;

      const status = col.dataset.status || "AGUARDANDO";

      try {
        const alertaId = await garantirAlertaParaCliente(cliente);
        await atualizarStatusAlerta(alertaId, status, cliente.alerta_data || new Date().toISOString().slice(0, 10));
        await aplicarFiltros();

        if (status === "AGENDADO") {
          let deveAbrirAgenda = false;
          if (window.showConfirm) {
            deveAbrirAgenda = await window.showConfirm("Cliente movido para Agendados. Deseja agendar agora?");
          } else {
            deveAbrirAgenda = confirm("Cliente movido para Agendados. Deseja agendar agora?");
          }
          if (!deveAbrirAgenda) return;

          const profParam = cliente.ultimo_profissional_id ? `&profissional_id=${cliente.ultimo_profissional_id}` : "";
          window.location.href = `/agenda?cliente_id=${cliente.cliente_id}${profParam}`;
        }
      } catch (err) {
        alert(err.message || "Erro ao mover o cliente.");
      }
    });
  });
}

async function carregarAlertasPainel() {
  const lista = document.getElementById("crmAlertasLista");
  if (!lista) return;
  const btnRestaurarTodos = document.getElementById("crmRestaurarTodos");
  const btnExcluirTodos = document.getElementById("crmExcluirTodos");
  const filtroTipoEl = document.getElementById("crmAlertaFiltroTipo");
  const menuBadge = document.getElementById("crmMenuAlertasBadge");
  const mobileBadge = document.getElementById("crmAlertasBadgeMobile");

  const params = montarParamsFiltros();
  const view = crmState.alertasView || "ativos";
  const url = view === "excluidos"
    ? `/api/crm/excluidos?${params.toString()}`
    : `/api/crm/alertas/lista?${params.toString()}`;
  const res = await fetch(url);
  const data = await res.json();
  const origem = view === "excluidos" ? (data.excluidos || []) : (data.alertas || []);

  const alertasDecorados = origem.map((a) => {
    const tipo = classificarTipoAlerta(a, view);
    return {
      ...a,
      _tipo: tipo,
      _prioridade: prioridadeTipoAlerta(tipo),
      _dias: diasAteData(a.data_retorno)
    };
  });

  const filtroTipo = (filtroTipoEl?.value || crmState.alertasFiltroTipo || "todos");
  crmState.alertasFiltroTipo = filtroTipo;
  const alertas = alertasDecorados
    .filter((a) => filtroTipo === "todos" || a._tipo === filtroTipo)
    .sort((a, b) => {
      if (a._prioridade !== b._prioridade) return a._prioridade - b._prioridade;
      const da = parseDataISO(a.data_retorno);
      const db = parseDataISO(b.data_retorno);
      if (da && db) return da - db;
      return 0;
    });

  if (btnRestaurarTodos) {
    btnRestaurarTodos.style.display = view === "excluidos" ? "inline-flex" : "none";
  }
  if (btnExcluirTodos) {
    btnExcluirTodos.style.display = view === "excluidos" ? "inline-flex" : "none";
  }
  if (filtroTipoEl) {
    filtroTipoEl.style.display = view === "excluidos" ? "none" : "inline-flex";
  }

  lista.innerHTML = "";
  alertas.forEach(a => {
    const item = document.createElement("div");
    item.className = "crm-alerta-item";
    item.classList.add(`tipo-${a._tipo}`);
    if (a.is_hoje) item.classList.add("today");

    const tipoIcone = a._tipo === "atrasado"
      ? "fa-triangle-exclamation"
      : a._tipo === "hoje"
      ? "fa-clock"
      : a._tipo === "proximo"
      ? "fa-hourglass-half"
      : "fa-bell";

    const tipoTexto = a._tipo === "atrasado"
      ? "Atrasado"
      : a._tipo === "hoje"
      ? "Hoje"
      : a._tipo === "proximo"
      ? "Pr\u00f3ximo"
      : view === "excluidos"
      ? "Exclu\u00eddo"
      : "Novo";

    item.innerHTML = `
      <div class="crm-alerta-info">
        <strong>${a.cliente}</strong>
        <span>${a.ultimo_servico || a.servico || "-"}</span>
        <span class="crm-alerta-tipo"><i class="fa-solid ${tipoIcone}"></i>${tipoTexto}</span>
        ${view === "excluidos" ? `<small>Exclu\u00eddo em ${formatarData((a.criado_em || "").split("T")[0] || a.criado_em || "")}</small>` : ""}
        ${view === "excluidos" && a.motivo ? `<small>Motivo: ${a.motivo}</small>` : ""}
      </div>
      <div class="crm-alerta-badge">${view === "excluidos" ? formatarData((a.ultimo_atendimento || "").split("T")[0] || a.ultimo_atendimento || "") : formatarData(a.data_retorno)}</div>
      <div class="crm-alerta-actions">
        ${view === "excluidos"
          ? `<button type="button" class="alerta-restaurar">Restaurar</button>
             <button type="button" class="alerta-excluir"><i class="fa-solid fa-trash"></i> Excluir</button>`
          : `<button type="button" class="alerta-remover">Remover</button>`}
      </div>
    `;
    const btn = item.querySelector(".alerta-remover");
    if (btn) {
      btn.addEventListener("click", async () => {
        if (window.showConfirm) {
          const ok = await window.showConfirm("Deseja remover este alerta?");
          if (!ok) return;
        } else {
          if (!confirm("Deseja remover este alerta?")) return;
        }
        await excluirClienteDoCRM(a.cliente_id, "Removido pela Central de Alertas");
        await aplicarFiltros();
      });
    }
    const btnRestaurar = item.querySelector(".alerta-restaurar");
    if (btnRestaurar) {
      btnRestaurar.addEventListener("click", async () => {
        if (window.showConfirm) {
          const ok = await window.showConfirm("Deseja restaurar este cliente no CRM?");
          if (!ok) return;
        } else {
          if (!confirm("Deseja restaurar este cliente no CRM?")) return;
        }
        await restaurarClienteDoCRM(a.cliente_id);
        await aplicarFiltros();
      });
    }
    const btnExcluir = item.querySelector(".alerta-excluir");
    if (btnExcluir) {
      btnExcluir.addEventListener("click", async () => {
        if (window.showConfirm) {
          const ok = await window.showConfirm("Deseja excluir este cliente definitivamente do CRM?");
          if (!ok) return;
        } else {
          if (!confirm("Deseja excluir este cliente definitivamente do CRM?")) return;
        }
        await excluirPermanenteCRM(a.cliente_id);
        await aplicarFiltros();
      });
    }
    lista.appendChild(item);
  });

  const totalEl = document.getElementById("crmAlertasTotal");
  if (totalEl) totalEl.textContent = `${alertas.length} alerta(s)`;

  const badgeValor = String(alertas.length);
  if (menuBadge) menuBadge.textContent = badgeValor;
  if (mobileBadge) mobileBadge.textContent = badgeValor;
}

async function carregarProfissionais() {
  const res = await fetch("/api/profissionais");
  const data = await res.json();
  crmState.profissionais = data.profissionais || [];

  const filtro = document.getElementById("crmProfissional");
  const modalProf = document.getElementById("modalProfissional");

  if (filtro) {
    filtro.innerHTML = `<option value="">Profissional (todos)</option>`;
    crmState.profissionais.forEach(p => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.nome;
      filtro.appendChild(opt);
    });
  }

  if (modalProf) {
    modalProf.innerHTML = `<option value="">Selecione</option>`;
    crmState.profissionais.forEach(p => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.nome;
      modalProf.appendChild(opt);
    });
  }
}

async function carregarAlertasPendentes() {
  const res = await fetch("/api/crm/alertas/pendentes");
  const data = await res.json();
  const container = document.getElementById("alertaRetornosHoje");
  if (!container) return;

  if (!data.alertas || data.alertas.length === 0) {
    container.classList.remove("ativo");
    container.innerHTML = "";
    return;
  }

  container.classList.add("ativo");
  container.innerHTML = `
    <span>Voc\u00ea tem ${data.alertas.length} retorno(s) pendente(s) para hoje ou atrasados.</span>
    <button type="button" id="dispararPendentes">Disparar agora</button>
  `;

  container.querySelector("#dispararPendentes").addEventListener("click", () => {
    data.alertas.forEach(a => {
      const cliente = crmState.clientes.find(c => c.cliente_id === a.cliente_id) || {
        cliente: a.cliente,
        telefone: a.telefone,
        alerta_id: a.id,
        alerta_data: a.data_retorno
      };
      enviarRetorno(cliente);
    });
  });
}

function setAlertasDrawerOpen(open) {
  document.body.classList.toggle("alertas-open", Boolean(open));
}

function setupCrmSwipeHint() {
  const hint = document.getElementById("crmSwipeHint");
  const arrow = document.getElementById("crmSwipeArrow");
  const board = document.getElementById("crmBoard");
  if (!board) return;

  const elementosDica = [hint, arrow].filter(Boolean);
  if (!elementosDica.length) return;

  const syncHintVisibility = () => {
    const mostrarDica = board.scrollWidth > board.clientWidth + 12;
    elementosDica.forEach((el) => {
      el.classList.toggle("is-hidden", !mostrarDica);
      el.setAttribute("aria-hidden", mostrarDica ? "false" : "true");
    });
  };

  syncHintVisibility();
  window.addEventListener("resize", syncHintVisibility);
}

document.addEventListener("DOMContentLoaded", () => {
  carregarProfissionais().then(async () => {
    await aplicarFiltros();
    carregarAlertasPendentes();
  });

  const busca = document.getElementById("crmBusca");
  let timer = null;
  busca?.addEventListener("input", () => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(aplicarFiltros, 300);
  });

  document.getElementById("crmFiltrar")?.addEventListener("click", aplicarFiltros);
  document.getElementById("crmStatus")?.addEventListener("change", aplicarFiltros);
  document.getElementById("crmProfissional")?.addEventListener("change", aplicarFiltros);

  document.getElementById("crmLimpar")?.addEventListener("click", () => {
    document.getElementById("crmBusca").value = "";
    document.getElementById("crmStatus").value = "";
    document.getElementById("crmProfissional").value = "";
    document.getElementById("crmInicio").value = "";
    document.getElementById("crmFim").value = "";
    aplicarFiltros();
  });

  document.getElementById("fecharModal")?.addEventListener("click", fecharModalAlerta);
  document.getElementById("cancelarModal")?.addEventListener("click", fecharModalAlerta);
  document.getElementById("salvarModal")?.addEventListener("click", salvarAlerta);
  document.getElementById("fecharModalClienteDetalhe")?.addEventListener("click", fecharModalCliente);
  document.getElementById("modalClienteDetalhe")?.addEventListener("click", (e) => {
    if (e.target && e.target.id === "modalClienteDetalhe") fecharModalCliente();
  });
  document.getElementById("detalheAgendamentosToggle")?.addEventListener("click", () => {
    const lista = document.getElementById("detalheAgendamentos");
    const toggle = document.getElementById("detalheAgendamentosToggle");
    if (!lista || !toggle) return;
    const fechado = lista.classList.toggle("is-hidden");
    toggle.classList.toggle("is-open", !fechado);
  });
  document.getElementById("detalheServicosToggle")?.addEventListener("click", () => {
    const lista = document.getElementById("detalheServicos");
    const toggle = document.getElementById("detalheServicosToggle");
    if (!lista || !toggle) return;
    const fechado = lista.classList.toggle("is-hidden");
    toggle.classList.toggle("is-open", !fechado);
  });

  document.querySelectorAll(".crm-alertas-tab").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".crm-alertas-tab").forEach(b => b.classList.remove("ativo"));
      btn.classList.add("ativo");
      crmState.alertasView = btn.dataset.alertaTab || "ativos";
      carregarAlertasPainel();
    });
  });

  document.getElementById("crmAlertaFiltroTipo")?.addEventListener("change", (e) => {
    crmState.alertasFiltroTipo = e.target.value || "todos";
    carregarAlertasPainel();
  });

  document.getElementById("crmAlertasToggle")?.addEventListener("click", () => {
    setAlertasDrawerOpen(true);
  });
  document.getElementById("crmAlertasClose")?.addEventListener("click", () => {
    setAlertasDrawerOpen(false);
  });
  document.getElementById("crmAlertasBackdrop")?.addEventListener("click", () => {
    setAlertasDrawerOpen(false);
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setAlertasDrawerOpen(false);
  });

  setupMotivoModal();

  document.getElementById("crmRestaurarTodos")?.addEventListener("click", async () => {
    if (window.showConfirm) {
      const ok = await window.showConfirm("Deseja restaurar todos os clientes excluidos?");
      if (!ok) return;
    } else {
      if (!confirm("Deseja restaurar todos os clientes excluidos?")) return;
    }
    await fetch("/api/crm/excluidos/restaurar-todos", { method: "POST" });
    await aplicarFiltros();
  });

  document.getElementById("crmExcluirTodos")?.addEventListener("click", async () => {
    if (window.showConfirm) {
      const ok = await window.showConfirm("Deseja excluir definitivamente todos os clientes excluidos?");
      if (!ok) return;
    } else {
      if (!confirm("Deseja excluir definitivamente todos os clientes excluidos?")) return;
    }
    await fetch("/api/crm/excluidos/excluir-todos", { method: "DELETE" });
    await aplicarFiltros();
  });

  setupBoardDnD();
  carregarAlertasPainel();
  setupCrmSwipeHint();
});


function setupMotivoModal() {
  const modal = document.getElementById("motivo-modal");
  if (!modal) return;
  const input = document.getElementById("motivoInput");
  const okBtn = modal.querySelector("[data-motivo-ok]");

  function open() {
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    if (input) {
      input.value = "";
      setTimeout(() => input.focus(), 0);
    }
  }

  function close() {
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
  }

  window.showMotivoModal = function () {
    return new Promise((resolve) => {
      open();

      function cleanup(result) {
        close();
        modal.removeEventListener("click", onClick);
        window.removeEventListener("keydown", onKey);
        okBtn.removeEventListener("click", onOk);
        resolve(result);
      }

      function onOk() {
        cleanup(input ? (input.value || "").trim() : "");
      }

      function onClick(e) {
        const target = e.target;
        if (target && target.getAttribute("data-motivo-close") === "true") cleanup(null);
      }

      function onKey(e) {
        if (e.key === "Escape") cleanup(null);
        if (e.key === "Enter") onOk();
      }

      okBtn.addEventListener("click", onOk);
      modal.addEventListener("click", onClick);
      window.addEventListener("keydown", onKey);
    });
  };
}

async function showMotivoModal() {
  if (window.showMotivoModal) return await window.showMotivoModal();
  return "";
}



