const empresa = document.body.dataset.empresa || "";
const servicoSelect = document.getElementById("servicoSelect");
const profissionalSelect = document.getElementById("profissionalSelect");
const dataSelect = document.getElementById("dataSelect");
const horariosGrid = document.getElementById("horariosGrid");
const horariosStatus = document.getElementById("horariosStatus");
const horaSelecionadaInput = document.getElementById("horaSelecionada");
const mensagemEl = document.getElementById("mensagemAgendamento");
const form = document.getElementById("formAgendamento");
const clienteBuscaInput = document.getElementById("clienteNomeBusca");
const clienteResultados = document.getElementById("clienteResultados");
const clienteNaoEncontrado = document.getElementById("clienteNaoEncontrado");
const clienteIdSelecionado = document.getElementById("clienteIdSelecionado");
let clienteBuscaTimer = null;
const whatsappEmpresaRaw = document.body.dataset.whatsapp || "";
const clientePortalId = document.body.dataset.clienteId || "";
const clientePortalNome = document.body.dataset.clienteNome || "";
const clientePortalAtivo = document.body.dataset.clientePortal === "1";

function normalizarTelefoneWhatsapp(numero) {
    const digitos = String(numero || "").replace(/\D+/g, "");
    if (!digitos) return "5575999999999";
    if (digitos.startsWith("55")) return digitos;
    if (digitos.length >= 10) return `55${digitos}`;
    return "5575999999999";
}

function obterLinkEncaixeWhatsapp() {
    const telefone = normalizarTelefoneWhatsapp(whatsappEmpresaRaw);
    const mensagem = encodeURIComponent("Olá, não encontrei horário disponível no agendamento online. Podemos verificar um encaixe?");
    return `https://api.whatsapp.com/send?phone=${telefone}&text=${mensagem}`;
}

function setMensagem(texto, tipo) {
    if (!mensagemEl) return;
    mensagemEl.textContent = texto || "";
    mensagemEl.classList.remove("sucesso", "erro");
    if (tipo) mensagemEl.classList.add(tipo);
}

function limparHorarios() {
    if (horariosGrid) horariosGrid.innerHTML = "";
    if (horaSelecionadaInput) horaSelecionadaInput.value = "";
}

function renderHorarios(lista) {
    limparHorarios();
    if (!horariosGrid) return;
    if (!lista.length) {
        horariosStatus.textContent = "Nenhum horário disponível.";
        horariosGrid.innerHTML = `
            <div class="horarios-empty-inline">
                <p>Nenhum horário disponível. Selecione outra data ou outro profissional.</p>
                <a class="btn-whatsapp" href="${obterLinkEncaixeWhatsapp()}" target="_blank" rel="noopener">
                    Pedir encaixe no WhatsApp
                </a>
            </div>
        `;
        return;
    }
    horariosStatus.textContent = `${lista.length} horário(s) disponível(is).`;
    lista.forEach(h => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "horario-btn";
        btn.textContent = h;
        btn.addEventListener("click", () => {
            document.querySelectorAll(".horario-btn").forEach(b => b.classList.remove("ativo"));
            btn.classList.add("ativo");
            if (horaSelecionadaInput) horaSelecionadaInput.value = h;
        });
        horariosGrid.appendChild(btn);
    });
}

async function carregarDados() {
    if (!empresa) {
        setMensagem("Empresa não informada.", "erro");
        return;
    }
    const res = await fetch(`/api/public/agendamento/dados?empresa=${encodeURIComponent(empresa)}`);
    const data = await res.json();
    if (!res.ok) {
        setMensagem(data.erro || "Erro ao carregar dados.", "erro");
        return;
    }

    servicoSelect.innerHTML = `<option value="">Selecione</option>`;
    data.servicos.forEach(s => {
        const opt = document.createElement("option");
        opt.value = s.id;
        opt.textContent = `${s.nome} - R$ ${Number(s.valor || 0).toLocaleString("pt-BR", { minimumFractionDigits: 2 })}`;
        servicoSelect.appendChild(opt);
    });

    profissionalSelect.innerHTML = `<option value="">Selecione</option>`;
    data.profissionais.forEach(p => {
        const opt = document.createElement("option");
        opt.value = p.id;
        opt.textContent = p.nome;
        profissionalSelect.appendChild(opt);
    });
}

function limparSelecaoCliente() {
    if (clienteIdSelecionado) clienteIdSelecionado.value = "";
}

function renderClientes(lista) {
    if (!clienteResultados) return;
    if (clientePortalAtivo) return;
    clienteResultados.innerHTML = "";
    if (!lista.length) {
        clienteResultados.classList.remove("is-open");
        if (clienteNaoEncontrado) clienteNaoEncontrado.classList.add("is-open");
        limparSelecaoCliente();
        return;
    }
    if (clienteNaoEncontrado) clienteNaoEncontrado.classList.remove("is-open");
    clienteResultados.classList.add("is-open");

    const termo = (clienteBuscaInput?.value || "").trim().toLowerCase();
    lista.forEach(c => {
        const item = document.createElement("div");
        item.className = "cliente-item";
        item.innerHTML = `<strong>${c.nome}</strong><small>${c.telefone || ""}</small>`;
        item.addEventListener("click", () => {
            if (clienteBuscaInput) clienteBuscaInput.value = c.nome;
            if (clienteIdSelecionado) clienteIdSelecionado.value = c.id;
            clienteResultados.classList.remove("is-open");
            if (clienteNaoEncontrado) clienteNaoEncontrado.classList.remove("is-open");
        });
        clienteResultados.appendChild(item);

        if (termo && c.nome && c.nome.trim().toLowerCase() === termo) {
            if (clienteIdSelecionado) clienteIdSelecionado.value = c.id;
            clienteResultados.classList.remove("is-open");
            if (clienteNaoEncontrado) clienteNaoEncontrado.classList.remove("is-open");
        }
    });
}

async function buscarClientes() {
    if (clientePortalAtivo) return;
    const termo = (clienteBuscaInput?.value || "").trim();
    if (termo.length < 3) {
        clienteResultados?.classList.remove("is-open");
        if (clienteNaoEncontrado) clienteNaoEncontrado.classList.remove("is-open");
        limparSelecaoCliente();
        return;
    }
    const res = await fetch(`/api/public/agendamento/clientes?empresa=${encodeURIComponent(empresa)}&q=${encodeURIComponent(termo)}`);
    const data = await res.json();
    if (!res.ok) {
        renderClientes([]);
        return;
    }
    renderClientes(data.clientes || []);
}

async function carregarHorarios() {
    const servicoId = servicoSelect.value;
    const profissionalId = profissionalSelect.value;
    const data = dataSelect.value;

    if (!servicoId || !profissionalId || !data) {
        horariosStatus.textContent = "Selecione um serviço, profissional e data.";
        limparHorarios();
        return;
    }

    horariosStatus.textContent = "Buscando horários...";
    const params = new URLSearchParams({
        empresa,
        servico_id: servicoId,
        profissional_id: profissionalId,
        data: data
    });
    const res = await fetch(`/api/public/agendamento/horarios?${params.toString()}`);
    const json = await res.json();
    if (!res.ok) {
        setMensagem(json.erro || "Erro ao buscar horários.", "erro");
        limparHorarios();
        horariosStatus.textContent = "Não foi possível carregar os horários.";
        return;
    }

    renderHorarios(json.horarios || []);
}

if (servicoSelect) servicoSelect.addEventListener("change", carregarHorarios);
if (profissionalSelect) profissionalSelect.addEventListener("change", carregarHorarios);
if (dataSelect) dataSelect.addEventListener("change", carregarHorarios);
if (clienteBuscaInput) {
    if (!clientePortalAtivo) {
        clienteBuscaInput.addEventListener("input", () => {
            if (clienteBuscaTimer) clearTimeout(clienteBuscaTimer);
            clienteBuscaTimer = setTimeout(buscarClientes, 300);
        });
        clienteBuscaInput.addEventListener("focus", buscarClientes);
    } else {
        if (clienteIdSelecionado) clienteIdSelecionado.value = clientePortalId;
        if (clienteBuscaInput && clientePortalNome) clienteBuscaInput.value = clientePortalNome;
    }
}

if (form) {
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        setMensagem("");

        const clienteId = clienteIdSelecionado?.value || "";
        const servicoId = servicoSelect.value;
        const profissionalId = profissionalSelect.value;
        const data = dataSelect.value;
        const hora = horaSelecionadaInput.value;

        if (!clienteId || !servicoId || !profissionalId || !data || !hora) {
            if (clientePortalAtivo) {
                setMensagem("Escolha um horário disponível para continuar.", "erro");
            } else {
                setMensagem("Selecione seu nome na lista e escolha um horário.", "erro");
            }
            return;
        }

        const endpoint = clientePortalAtivo ? "/api/cliente/agendamento" : "/api/public/agendamento";
        const res = await fetch(endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                empresa,
                cliente_id: clientePortalAtivo ? undefined : clienteId,
                servico_id: servicoId,
                profissional_id: profissionalId,
                data,
                hora_inicio: hora
            })
        });
        const json = await res.json();
        if (!res.ok) {
            setMensagem(json.erro || "Erro ao criar agendamento.", "erro");
            return;
        }

        setMensagem("Pedido de agendamento efetuado! Aguarde a confirmacao da equipe.", "sucesso");
        form.reset();
        if (!clientePortalAtivo) limparSelecaoCliente();
        if (clientePortalAtivo && clienteIdSelecionado) clienteIdSelecionado.value = clientePortalId;
        limparHorarios();
        horariosStatus.textContent = "Selecione um serviço, profissional e data.";
    });
}

carregarDados();

