const INTERVALOS_PERMITIDOS = [5, 10, 15, 20, 30];
const INTERVALO_PADRAO = 15;
let salvandoHorarios = false;
let loadingHorariosInicioMs = 0;
const LOADING_HORARIOS_MIN_MS = 1400;
const LOADING_HORARIOS_DONE_MS = 900;

function atualizarEstadoLoadingHorarios(estado) {
    const modal = document.getElementById("modalLoadingHorarios");
    const titulo = document.getElementById("loadingHorariosTitle");
    const subtitulo = document.getElementById("loadingHorariosSubtitle");
    if (!modal) return;

    if (estado === "done") {
        modal.classList.add("is-done");
        if (titulo) titulo.textContent = "Concluído";
        if (subtitulo) subtitulo.textContent = "Horários salvos com sucesso.";
        return;
    }

    modal.classList.remove("is-done");
    if (titulo) titulo.textContent = "Salvando horários";
    if (subtitulo) subtitulo.textContent = "Aguarde alguns segundos...";
}

function obterBotaoSalvarHorarios() {
    return document.querySelector(".btn-salvar[onclick='salvarHorarios()']");
}

function abrirLoadingHorarios() {
    const modal = document.getElementById("modalLoadingHorarios");
    const btnSalvar = obterBotaoSalvarHorarios();
    if (modal?.classList.contains("is-open")) return;
    loadingHorariosInicioMs = Date.now();
    atualizarEstadoLoadingHorarios("loading");
    if (modal) {
        modal.classList.add("is-open");
        modal.setAttribute("aria-hidden", "false");
    }
    if (btnSalvar) btnSalvar.classList.add("is-loading");
}

async function fecharLoadingHorarios(concluido) {
    const decorrido = Date.now() - loadingHorariosInicioMs;
    const restante = LOADING_HORARIOS_MIN_MS - decorrido;
    if (restante > 0) {
        await new Promise((resolve) => setTimeout(resolve, restante));
    }
    if (concluido) {
        atualizarEstadoLoadingHorarios("done");
        await new Promise((resolve) => setTimeout(resolve, LOADING_HORARIOS_DONE_MS));
    }
    const modal = document.getElementById("modalLoadingHorarios");
    const btnSalvar = obterBotaoSalvarHorarios();
    if (modal) {
        modal.classList.remove("is-open");
        modal.setAttribute("aria-hidden", "true");
    }
    if (btnSalvar) btnSalvar.classList.remove("is-loading");
}

function normalizarIntervaloAgenda(valor) {
    const n = Number.parseInt(valor, 10);
    return INTERVALOS_PERMITIDOS.includes(n) ? n : INTERVALO_PADRAO;
}

function obterBotaoAdicionarIntervalo(container) {
    return container.querySelector(".btn-intervalo");
}

// ADICIONAR INTERVALO
function addIntervalo(dia, inicio = "12:00", fim = "13:00") {
    const diaDiv = document.querySelector(`.dia[data-dia="${dia}"]`);
    if (!diaDiv) return;

    const intervalosDiv = diaDiv.querySelector(".intervalos");
    if (!intervalosDiv) return;

    const intervalo = document.createElement("div");
    intervalo.classList.add("intervalo");

    intervalo.innerHTML = `
        <input type="time" class="int-inicio" value="${inicio}">
        <span>ate</span>
        <input type="time" class="int-fim" value="${fim}">
        <button type="button" class="btn-remover" title="Remover intervalo">X</button>
    `;

    intervalo.querySelector(".btn-remover")?.addEventListener("click", () => {
        intervalo.remove();
    });

    const botaoAdd = obterBotaoAdicionarIntervalo(intervalosDiv);
    if (botaoAdd) {
        intervalosDiv.insertBefore(intervalo, botaoAdd);
    } else {
        intervalosDiv.appendChild(intervalo);
    }
}

function aplicarEstadoFechado(diaDiv) {
    const chk = diaDiv.querySelector(".fechado");
    const inicio = diaDiv.querySelector(".inicio");
    const fim = diaDiv.querySelector(".fim");
    if (!chk || !inicio || !fim) return;

    const fechado = chk.checked;
    inicio.disabled = fechado;
    fim.disabled = fechado;
    diaDiv.classList.toggle("fechado-ativo", fechado);
    diaDiv.querySelectorAll(".intervalos input, .intervalos button").forEach((el) => {
        el.disabled = fechado;
    });
}

function configurarFechadoPorDia() {
    document.querySelectorAll(".dia").forEach((diaDiv) => {
        const chk = diaDiv.querySelector(".fechado");
        if (!chk || chk.dataset.bound === "1") return;

        chk.addEventListener("change", () => aplicarEstadoFechado(diaDiv));
        chk.dataset.bound = "1";
        aplicarEstadoFechado(diaDiv);
    });
}

function limparIntervalosDia(diaDiv) {
    diaDiv.querySelectorAll(".intervalo").forEach((el) => el.remove());
}

function aplicarDadosHorarios(payload) {
    const horarios = Array.isArray(payload?.horarios) ? payload.horarios : [];
    const intervalos = Array.isArray(payload?.intervalos) ? payload.intervalos : [];
    const intervaloAgenda = normalizarIntervaloAgenda(payload?.intervalo_agenda);

    const intervaloSelect = document.getElementById("intervaloAgenda");
    if (intervaloSelect) {
        intervaloSelect.value = String(intervaloAgenda);
    }

    const horarioPorDia = new Map();
    horarios.forEach((h) => horarioPorDia.set(Number(h.dia_semana), h));

    const intervalosPorDia = new Map();
    intervalos.forEach((i) => {
        const dia = Number(i.dia_semana);
        if (!intervalosPorDia.has(dia)) intervalosPorDia.set(dia, []);
        intervalosPorDia.get(dia).push(i);
    });

    document.querySelectorAll(".dia").forEach((diaDiv) => {
        const dia = Number(diaDiv.dataset.dia);
        const item = horarioPorDia.get(dia);
        if (item) {
            const inicio = diaDiv.querySelector(".inicio");
            const fim = diaDiv.querySelector(".fim");
            const fechado = diaDiv.querySelector(".fechado");
            if (inicio) inicio.value = item.hora_inicio || "08:00";
            if (fim) fim.value = item.hora_fim || "18:00";
            if (fechado) fechado.checked = Boolean(item.fechado);
        }

        limparIntervalosDia(diaDiv);
        const itensDia = intervalosPorDia.get(dia) || [];
        itensDia.forEach((intv) => {
            addIntervalo(dia, intv.inicio || "12:00", intv.fim || "13:00");
        });

        aplicarEstadoFechado(diaDiv);
    });
}

async function carregarHorariosConfigurados() {
    try {
        const res = await fetch("/api/horarios");
        const data = await res.json();
        if (!res.ok) {
            alert(data.erro || "Erro ao carregar horarios.");
            return;
        }
        aplicarDadosHorarios(data);
    } catch (err) {
        console.error("Erro ao carregar horarios:", err);
        alert("Erro ao carregar horarios.");
    }
}

// SALVAR HORARIOS
async function salvarHorarios() {
    if (salvandoHorarios) return;
    salvandoHorarios = true;
    abrirLoadingHorarios();

    const horarios = [];
    const intervalos = [];
    const intervaloAgenda = normalizarIntervaloAgenda(document.getElementById("intervaloAgenda")?.value);

    document.querySelectorAll(".dia").forEach((diaDiv) => {
        const dia = parseInt(diaDiv.dataset.dia, 10);
        const fechado = diaDiv.querySelector(".fechado")?.checked;

        horarios.push({
            dia,
            inicio: diaDiv.querySelector(".inicio")?.value || "08:00",
            fim: diaDiv.querySelector(".fim")?.value || "18:00",
            fechado: fechado ? 1 : 0
        });

        diaDiv.querySelectorAll(".intervalo").forEach((i) => {
            intervalos.push({
                dia,
                inicio: i.querySelector(".int-inicio")?.value || "12:00",
                fim: i.querySelector(".int-fim")?.value || "13:00"
            });
        });
    });

    let salvamentoOk = false;
    try {
        const res = await fetch("/api/horarios/salvar", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ horarios, intervalos, intervalo_agenda: intervaloAgenda })
        });

        let json = {};
        try {
            json = await res.json();
        } catch (_) {
            json = {};
        }

        if (!res.ok) {
            alert(json.erro || "Erro ao salvar horarios");
        } else {
            salvamentoOk = true;
        }
    } catch (err) {
        console.error("Erro ao salvar horarios:", err);
        alert("Erro ao salvar horarios");
    } finally {
        salvandoHorarios = false;
        await fecharLoadingHorarios(salvamentoOk);
    }
}

// BLOQUEIOS (mantido)
function abrirMes(ano, mes) {
  const diasMes = document.getElementById("diasMes");
  if (!diasMes) return;
  diasMes.innerHTML = "";

  const totalDias = new Date(ano, mes, 0).getDate();

  for (let d = 1; d <= totalDias; d++) {
    const data = `${ano}-${String(mes).padStart(2, "0")}-${String(d).padStart(2, "0")}`;

    const dia = document.createElement("div");
    dia.className = "dia-calendario";
    dia.innerText = d;
    dia.onclick = () => abrirPopupBloqueio(data);

    diasMes.appendChild(dia);
  }
}

let dataSelecionada = null;

function abrirPopupBloqueio(data) {
  dataSelecionada = data;
  document.getElementById("modalBloqueio")?.classList.add("ativo");
}

document.getElementById("diaInteiro")?.addEventListener("change", (e) => {
  const bloco = document.getElementById("horariosBloqueio");
  if (bloco) bloco.style.display = e.target.checked ? "none" : "block";
});

async function salvarBloqueio() {
  const diaInteiro = document.getElementById("diaInteiro")?.checked;

  const payload = {
    data: dataSelecionada,
    dia_inteiro: !!diaInteiro,
    inicio: diaInteiro ? null : document.getElementById("inicio")?.value,
    fim: diaInteiro ? null : document.getElementById("fim")?.value
  };

  await fetch("/api/bloqueios", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });

  alert("Bloqueio salvo!");
}

(async function initConfigHorarios() {
    configurarFechadoPorDia();
    await carregarHorariosConfigurados();
})();

