const listaEl = document.getElementById("listaAgendamentos");

function formatarDataBr(data) {
  if (!data) return "-";
  const [y, m, d] = data.split("-");
  if (!y || !m || !d) return data;
  return `${d}/${m}/${y}`;
}

function formatarStatus(status, statusLabel) {
  return statusLabel || status || "-";
}

function criarCard(ag) {
  const card = document.createElement("div");
  card.className = "agendamento-card";

  const title = document.createElement("div");
  title.className = "agendamento-title";
  title.textContent = `${ag.servicos || "-"}`;

  const status = document.createElement("span");
  status.className = "agendamento-status";
  status.textContent = formatarStatus(ag.status, ag.status_label);

  const meta = document.createElement("div");
  meta.className = "agendamento-meta";
  meta.innerHTML = `
    <span>${formatarDataBr(ag.data)} às ${ag.hora_inicio || "--:--"}</span>
    <span>Profissional: ${ag.profissional || "-"}</span>
  `;

  const info = document.createElement("div");
  info.className = "agendamento-info";
  info.appendChild(title);
  info.appendChild(meta);

  const main = document.createElement("div");
  main.className = "agendamento-main";
  main.appendChild(info);
  main.appendChild(status);

  card.appendChild(main);

  const dataAgenda = ag.data && ag.hora_inicio ? `${ag.data} ${ag.hora_inicio}` : "";

  if (ag.checkin_status) {
    const box = document.createElement("div");
    box.className = "checkin-box";
    if (String(ag.checkin_status).toUpperCase().includes("EXPIRADO")) {
      box.classList.add("checkin-expirado");
    }
    box.addEventListener("click", () => {
      if (!String(ag.checkin_status).toUpperCase().includes("EXPIRADO")) {
        abrirOverlayCheckin(ag);
      }
    });
    box.innerHTML = `
      <span>${ag.checkin_status}</span>
      <span class="checkin-countdown" data-agenda="${dataAgenda}"></span>
    `;
    card.appendChild(box);
  } else if (ag.pode_checkin) {
    const actions = document.createElement("div");
    actions.className = "agendamento-actions";

    const btn = document.createElement("button");
    btn.className = "checkin-btn";
    btn.innerHTML = '<i class="fa-solid fa-circle-check"></i> Fazer check-in';
    btn.addEventListener("click", () => fazerCheckin(ag, btn));

    const countdown = document.createElement("span");
    countdown.className = "checkin-countdown";
    countdown.dataset.agenda = dataAgenda;

    actions.appendChild(btn);
    actions.appendChild(countdown);
    card.appendChild(actions);
  }

  return card;
}
function renderAgendamentos(lista) {
  if (!listaEl) return;
  listaEl.innerHTML = "";
  if (!Array.isArray(lista) || !lista.length) {
    const vazio = document.createElement("div");
    vazio.className = "portal-login-card";
    vazio.innerHTML = "<p>Nenhum agendamento futuro encontrado.</p>";
    listaEl.appendChild(vazio);
    return;
  }
  let checkinAtivo = null;
  lista.forEach((ag) => {
    listaEl.appendChild(criarCard(ag));
    if (!checkinAtivo && ag.checkin_status && !String(ag.checkin_status).toUpperCase().includes("EXPIRADO")) {
      checkinAtivo = ag;
    }
  });
  if (checkinAtivo) {
    abrirOverlayCheckin(checkinAtivo);
  } else {
    fecharOverlayCheckin();
  }
}

async function carregarAgendamentos() {
  if (!listaEl) return;
  const res = await fetch("/api/cliente/agendamentos");
  const data = await res.json();
  if (!res.ok) {
    listaEl.innerHTML = `<div class="portal-login-card"><p>${data.erro || "Erro ao carregar agendamentos."}</p></div>`;
    return;
  }
  renderAgendamentos(data.agendamentos || []);
  atualizarCountdowns();
}

async function fazerCheckin(ag, btn) {
  if (!ag || !ag.id) return;
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Registrando...";
  }
  const res = await fetch("/api/cliente/checkin", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agendamento_id: ag.id })
  });
  const data = await res.json();
  if (!res.ok) {
    alert(data.erro || "Nao foi possivel registrar o check-in.");
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Fazer check-in";
    }
    return;
  }
  abrirOverlayCheckin(ag);
  await carregarAgendamentos();
}

function atualizarCountdowns() {
  const itens = document.querySelectorAll(".checkin-countdown");
  if (!itens.length) return;
  const agora = new Date();
  itens.forEach((el) => {
    const agenda = el.dataset.agenda;
    if (!agenda) {
      el.textContent = "";
      return;
    }
    const dt = new Date(agenda.replace(" ", "T"));
    if (Number.isNaN(dt.getTime())) {
      el.textContent = "";
      return;
    }
    const diff = dt.getTime() - agora.getTime();
    if (diff <= 0) {
      el.textContent = "Horário iniciado";
      return;
    }
    const totalSegundos = Math.floor(diff / 1000);
    const horas = Math.floor(totalSegundos / 3600);
    const mins = Math.floor((totalSegundos % 3600) / 60);
    const sec = totalSegundos % 60;
    if (horas > 0) {
      el.textContent = `Faltam ${horas}h ${String(mins).padStart(2, "0")}m`;
    } else {
      el.textContent = `Faltam ${String(mins).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
    }
  });
}
carregarAgendamentos();
setInterval(atualizarCountdowns, 1000);
setInterval(carregarAgendamentos, 60000);

const overlayEl = document.getElementById("checkinOverlay");
const overlayTimeEl = document.getElementById("checkinOverlayTime");
const overlayBarEl = document.getElementById("checkinOverlayBar");
const overlayNoteEl = document.getElementById("checkinOverlayNote");
const overlayCloseBtn = document.getElementById("checkinOverlayClose");

let overlayAgendamento = null;
let overlayTotalMs = null;
let overlayTimer = null;

if (overlayCloseBtn) {
  overlayCloseBtn.addEventListener("click", () => {
    fecharOverlayCheckin();
  });
}

function obterDataAgenda(ag) {
  if (!ag || !ag.data || !ag.hora_inicio) return null;
  const dt = new Date(`${ag.data}T${ag.hora_inicio}`);
  if (Number.isNaN(dt.getTime())) return null;
  return dt;
}

function formatarTempo(ms) {
  if (ms <= 0) return "00:00";
  const totalSegundos = Math.ceil(ms / 1000);
  const mins = Math.floor(totalSegundos / 60);
  const sec = totalSegundos % 60;
  return `${String(mins).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
}

function atualizarOverlay() {
  if (!overlayAgendamento || !overlayTimeEl || !overlayBarEl) return;
  const agora = new Date();
  const dtAgenda = obterDataAgenda(overlayAgendamento);
  if (!dtAgenda) {
    overlayTimeEl.textContent = "--:--";
    overlayBarEl.style.width = "100%";
    return;
  }
  const diff = dtAgenda.getTime() - agora.getTime();
  if (overlayTotalMs === null) {
    overlayTotalMs = Math.max(diff, 1000);
  }
  if (diff <= 0) {
    overlayTimeEl.textContent = "00:00";
    overlayBarEl.style.width = "0%";
    if (overlayNoteEl) {
      overlayNoteEl.textContent = "E sua vez! Dirija-se ao atendimento.";
    }
    return;
  }
  overlayTimeEl.textContent = formatarTempo(diff);
  const pct = Math.max(0, Math.min(100, (diff / overlayTotalMs) * 100));
  overlayBarEl.style.width = `${pct}%`;
  if (overlayNoteEl) {
    overlayNoteEl.textContent = "Voce sera chamado em breve pelo profissional.";
  }
}

function abrirOverlayCheckin(ag) {
  if (!overlayEl || !ag) return;
  overlayAgendamento = ag;
  overlayTotalMs = null;
  overlayEl.classList.add("is-open");
  overlayEl.setAttribute("aria-hidden", "false");
  document.body.classList.add("overlay-open");
  atualizarOverlay();
  if (overlayTimer) clearInterval(overlayTimer);
  overlayTimer = setInterval(atualizarOverlay, 1000);
}

function fecharOverlayCheckin() {
  if (!overlayEl) return;
  overlayEl.classList.remove("is-open");
  overlayEl.setAttribute("aria-hidden", "true");
  document.body.classList.remove("overlay-open");
  if (overlayTimer) {
    clearInterval(overlayTimer);
    overlayTimer = null;
  }
  overlayAgendamento = null;
  overlayTotalMs = null;
}




