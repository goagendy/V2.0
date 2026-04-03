const btnAdicionar = document.getElementById("btnAdicionarUsuario");
const modal = document.getElementById("modalUsuario");
const fecharModal = document.getElementById("fecharModal");
const formUsuario = document.getElementById("formUsuario");
const usuariosCards = document.getElementById("usuariosCards");
const adminLogsEl = document.getElementById("adminLogs");
const buscaUsuariosEl = document.getElementById("buscaUsuarios");
const usuariosTotalEl = document.getElementById("usuariosTotal");
const usuariosEstadoEl = document.getElementById("usuariosEstado");

const usuarioIdEl = document.getElementById("usuarioId");
const nomeEl = document.getElementById("nomeUsuario");
const emailEl = document.getElementById("emailUsuario");
const numeroEl = document.getElementById("numeroUsuario");
const senhaEl = document.getElementById("senhaUsuario");
const perfilAcessoEl = document.getElementById("perfilAcessoUsuario");
const perfilResumoTituloEl = document.getElementById("perfilAcessoResumoTitulo");
const perfilResumoDescricaoEl = document.getElementById("perfilAcessoResumoDescricao");
const perfilCardsEl = () => Array.from(document.querySelectorAll("[data-perfil-card]"));

const trialUserLimitAtivo = document.body?.dataset?.trialUserLimit === "1";
const ownerManagementMode = document.body?.dataset?.ownerManagementMode === "1";
const permissoesTodasEl = document.getElementById("permissoesTodas");

const permissaoMap = {
    agenda: "Agenda",
    clientes: "Clientes",
    servicos: "Serviços",
    checkout: "Check-out",
    crm: "CRM",
    relatorios: "Relatórios",
    despesas: "Despesas",
    dashboard: "Dashboard",
    tutorial: "Tutorial",
    central_notificacoes: "Central de notificações",
    configuracoes: "Configurações",
    config_profissionais: "Profissionais",
    config_horarios: "Horários",
    config_status: "Status",
    config_notificacoes: "Notificações",
    config_comissoes: "Comissões",
    config_empresa: "Empresa",
    admin: "Admin",
    controle: "Controle",
    modulo_vendas: "Vendas",
    modulo_marketing: "Marketing",
    modulo_suporte: "Suporte Operacional",
    modulo_dashboard_executivo: "Dashboard Executivo",
    modulo_desenvolvedor: "Desenvolvedor",
    profissionais: "Profissionais",
    faturamento: "Financeiro",
    comissoes: "Comissoes",
};

const permissaoOrder = [
    "agenda",
    "clientes",
    "servicos",
    "checkout",
    "crm",
    "relatorios",
    "despesas",
    "dashboard",
    "tutorial",
    "central_notificacoes",
    "configuracoes",
    "config_profissionais",
    "config_horarios",
    "config_status",
    "config_notificacoes",
    "config_comissoes",
    "config_empresa",
    "admin",
    "controle",
    "modulo_vendas",
    "modulo_marketing",
    "modulo_suporte",
    "modulo_dashboard_executivo",
    "modulo_desenvolvedor",
];

const profileDefs = {
    vendedor: {
        label: "Vendedor",
        summary: "Sistema e Vendas",
        description: "Acesso ao sistema operacional e ao módulo de vendas.",
        accesses: ["Sistema", "Vendas"],
    },
    suporte: {
        label: "Suporte",
        summary: "Sistema e Suporte Operacional",
        description: "Acesso ao sistema operacional e à central de suporte operacional.",
        accesses: ["Sistema", "Suporte Operacional"],
    },
    marketing: {
        label: "Marketing",
        summary: "Sistema e Marketing",
        description: "Acesso ao sistema operacional e ao módulo de marketing.",
        accesses: ["Sistema", "Marketing"],
    },
    desenvolvedor: {
        label: "Desenvolvedor",
        summary: "Sistema e Desenvolvedor",
        description: "Acesso ao sistema operacional e à página técnica do desenvolvedor.",
        accesses: ["Sistema", "Desenvolvedor"],
    },
    gestor: {
        label: "Gestor",
        summary: "Tudo liberado",
        description: "Acesso a sistema, vendas, marketing, suporte operacional, dashboard executivo e admin.",
        accesses: ["Sistema", "Vendas", "Marketing", "Suporte Operacional", "Dashboard Executivo", "Admin"],
    },
};

const acaoAdminMap = {
    ATUALIZAR_USUARIO: "Usuário atualizado",
    CRIAR_USUARIO: "Usuário cadastrado",
    EDITAR_USUARIO: "Usuário atualizado",
    EXCLUIR_USUARIO: "Usuário excluído",
};

let usuariosCache = [];

function notify(message, type = "info") {
    if (typeof window.showToast === "function") {
        window.showToast(message, type, 3600);
        return;
    }
    alert(message);
}

function obterPermissaoChecks() {
    return Array.from(document.querySelectorAll("input[name='permissoes']"));
}

function sincronizarCheckboxTodas() {
    if (ownerManagementMode || !permissoesTodasEl) return;
    const checks = obterPermissaoChecks();
    const ativos = checks.filter((cb) => cb.checked).length;
    permissoesTodasEl.checked = Boolean(checks.length) && ativos === checks.length;
}

function aplicarPermissoesTodas(marcarTudo) {
    if (ownerManagementMode) return;
    obterPermissaoChecks().forEach((cb) => {
        cb.checked = Boolean(marcarTudo);
    });
    sincronizarCheckboxTodas();
}

function normalizarTexto(valor) {
    return String(valor || "")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .trim();
}

function setEstadoUsuarios(texto = "", tipo = "info") {
    if (!usuariosEstadoEl) return;
    usuariosEstadoEl.textContent = texto;
    usuariosEstadoEl.dataset.state = tipo;
}

function atualizarContadorUsuarios(total) {
    if (!usuariosTotalEl) return;
    usuariosTotalEl.textContent = `(${Number(total || 0)})`;
}

function extrairPermissoesAtivas(textoDetalhes) {
    if (!textoDetalhes) return [];
    const bloco = String(textoDetalhes).match(/permissoes?\s*=\s*(\{.*\})/i);
    if (!bloco) return [];

    const pares = bloco[1].match(/['"]?([a-z_]+)['"]?\s*:\s*(true|false|True|False)/g) || [];
    const ativos = new Set();

    pares.forEach((par) => {
        const match = par.match(/['"]?([a-z_]+)['"]?\s*:\s*(true|True)/);
        if (!match) return;
        const chave = match[1];
        if (permissaoMap[chave]) {
            ativos.add(permissaoMap[chave]);
        }
    });

    return Array.from(ativos);
}

function extrairPerfilLog(textoDetalhes) {
    const match = String(textoDetalhes || "").match(/perfil\s*=\s*([^;]+)/i);
    const perfil = normalizarTexto(match ? match[1] : "");
    return profileDefs[perfil]?.label || (match ? match[1].trim() : "");
}

function resumirDetalhesLog(log) {
    const detalhes = String(log?.detalhes || "").trim();
    if (!detalhes) return "Registro de auditoria.";

    const emailMatch = detalhes.match(/email\s*=\s*([^;]+)/i);
    const email = emailMatch ? emailMatch[1].trim() : "";
    const perfil = extrairPerfilLog(detalhes);
    const permissoesAtivas = extrairPermissoesAtivas(detalhes);

    const partes = [];
    if (email) partes.push(`E-mail: ${email}.`);
    if (perfil) partes.push(`Perfil: ${perfil}.`);
    if (permissoesAtivas.length && !ownerManagementMode) {
        partes.push(`Permissões: ${permissoesAtivas.join(", ")}.`);
    }
    return partes.join(" ") || "Atualização administrativa realizada.";
}

function mostrarAvisoTrialUsuarios() {
    notify("Durante o teste grátis de 7 dias, a criação de novos usuários está bloqueada.", "warning");
}

function perfilDefinicao(perfil) {
    return profileDefs[String(perfil || "").trim().toLowerCase()] || null;
}

function atualizarResumoPerfil() {
    if (!ownerManagementMode || !perfilAcessoEl || !perfilResumoTituloEl || !perfilResumoDescricaoEl) {
        return;
    }

    const definicao = perfilDefinicao(perfilAcessoEl.value);
    if (!definicao) {
        perfilResumoTituloEl.textContent = "Selecione um perfil";
        perfilResumoDescricaoEl.textContent = "As permissões do usuário serão aplicadas automaticamente conforme o perfil escolhido.";
    } else {
        perfilResumoTituloEl.textContent = `${definicao.label} - ${definicao.summary}`;
        perfilResumoDescricaoEl.textContent = definicao.description;
    }

    perfilCardsEl().forEach((card) => {
        card.classList.toggle("is-active", card.dataset.perfilCard === perfilAcessoEl.value);
    });
}

function abrirModalNovo() {
    if (trialUserLimitAtivo) {
        mostrarAvisoTrialUsuarios();
        return;
    }

    usuarioIdEl.value = "";
    nomeEl.value = "";
    emailEl.value = "";
    numeroEl.value = "";
    senhaEl.value = "";
    senhaEl.required = true;
    senhaEl.placeholder = "Senha";

    if (ownerManagementMode) {
        if (perfilAcessoEl) perfilAcessoEl.value = "";
        atualizarResumoPerfil();
    } else {
        obterPermissaoChecks().forEach((cb) => {
            cb.checked = false;
        });
        sincronizarCheckboxTodas();
    }

    document.getElementById("tituloModal").textContent = "Adicionar Usuário";
    modal.style.display = "block";
}

function abrirModalEditar(usuario) {
    if (usuario.is_proprietario) {
        notify("O usuário proprietário é protegido e não pode ser editado por aqui.", "warning");
        return;
    }

    usuarioIdEl.value = usuario.id;
    nomeEl.value = usuario.nome;
    emailEl.value = usuario.email;
    numeroEl.value = usuario.numero;
    senhaEl.value = "";
    senhaEl.required = false;
    senhaEl.placeholder = "Deixe em branco para manter";

    if (ownerManagementMode) {
        if (perfilAcessoEl) {
            perfilAcessoEl.value = usuario.perfil_acesso || "";
        }
        atualizarResumoPerfil();
    } else {
        obterPermissaoChecks().forEach((cb) => {
            cb.checked = Boolean(usuario.permissoes[cb.value]);
        });
        sincronizarCheckboxTodas();
    }

    document.getElementById("tituloModal").textContent = "Editar Usuário";
    modal.style.display = "block";
}

function fecharModalHandler() {
    modal.style.display = "none";
}

function renderAcessosDoPerfil(user) {
    if (user.is_proprietario) {
        return ["Sistema", "Vendas", "Marketing", "Suporte Operacional", "Dashboard Executivo", "Admin"];
    }
    const definicao = perfilDefinicao(user.perfil_acesso);
    if (definicao) {
        return definicao.accesses;
    }
    return [];
}

function renderUsuarios(usuarios) {
    usuariosCards.innerHTML = "";

    if (!usuarios.length) {
        usuariosCards.innerHTML = `
            <article class="card-usuario">
                <div class="card-usuario__nome">Nenhum usuário encontrado</div>
                <div class="card-usuario__contato">Ajuste sua busca ou adicione um novo usuário.</div>
            </article>
        `;
        return;
    }

    usuarios.forEach((user) => {
        const permissoesAtivas = permissaoOrder.filter((chave) => user.permissoes[chave]);
        const acessos = ownerManagementMode
            ? renderAcessosDoPerfil(user)
            : (permissoesAtivas.length ? permissoesAtivas.map((chave) => permissaoMap[chave]) : ["Sem acessos extras"]);

        const perfilBadge = ownerManagementMode
            ? (user.is_proprietario ? "Proprietário" : (user.perfil_label || "Não definido"))
            : "Permissões";

        const card = document.createElement("div");
        card.classList.add("card-usuario");
        card.innerHTML = `
            <div class="card-usuario__topo">
                <div class="card-usuario__header-row">
                    <h4 class="card-usuario__nome">${user.nome}</h4>
                    <span class="card-usuario__badge${user.is_proprietario ? " is-owner" : ""}">${perfilBadge}</span>
                </div>
                <p class="card-usuario__contato">${user.email}</p>
                <p class="card-usuario__contato">${user.numero}</p>
            </div>
            <div class="card-usuario__centro">
                <p class="card-usuario__secao-titulo">${ownerManagementMode ? "Acessos" : "Permissões"}</p>
                <div class="permissoes">${acessos.map((item) => `<span>${item}</span>`).join("")}</div>
            </div>
            <div class="acoes">
                ${user.is_proprietario ? '<button class="editar" type="button" disabled>Protegido</button>' : '<button class="editar" type="button">Editar</button>'}
                ${user.is_proprietario ? "" : '<button class="excluir" type="button">Excluir</button>'}
            </div>
        `;

        if (!user.is_proprietario) {
            card.querySelector(".editar")?.addEventListener("click", () => abrirModalEditar(user));
            card.querySelector(".excluir")?.addEventListener("click", async () => {
                let confirmarExclusao = false;
                if (window.showConfirm) {
                    confirmarExclusao = await window.showConfirm("Deseja excluir este usuario?");
                } else {
                    confirmarExclusao = confirm("Deseja excluir este usuario?");
                }
                if (!confirmarExclusao) return;

                const res = await fetch(`/api/usuarios/${user.id}`, { method: "DELETE" });
                const json = await res.json().catch(() => ({}));
                if (!res.ok) {
                    notify(json.erro || "Erro ao excluir usuário.", "error");
                    return;
                }

                await carregarUsuarios();
                await carregarLogs();
            });
        }

        usuariosCards.appendChild(card);
    });
}

function aplicarFiltroUsuarios() {
    const termo = normalizarTexto(buscaUsuariosEl?.value || "");
    const filtrados = !termo
        ? usuariosCache
        : usuariosCache.filter((user) => {
            const nome = normalizarTexto(user.nome);
            const email = normalizarTexto(user.email);
            const perfil = normalizarTexto(user.perfil_label || "");
            return nome.includes(termo) || email.includes(termo) || perfil.includes(termo);
        });

    if (!usuariosCache.length) {
        setEstadoUsuarios("Sem usuários cadastrados.", "empty");
    } else if (!filtrados.length) {
        setEstadoUsuarios("Nenhum usuário corresponde à busca.", "empty");
    } else if (termo) {
        setEstadoUsuarios(`${filtrados.length} usuário(s) encontrado(s).`, "info");
    } else {
        setEstadoUsuarios("");
    }

    renderUsuarios(filtrados);
}

async function carregarUsuarios() {
    setEstadoUsuarios("Carregando usuários...", "loading");
    usuariosCards.innerHTML = "";

    try {
        const res = await fetch("/api/usuarios");
        const isJson = (res.headers.get("content-type") || "").includes("application/json");
        if (!isJson) {
            throw new Error("Resposta invalida.");
        }

        const json = await res.json();
        if (!res.ok) {
            notify(json.erro || "Erro ao carregar usuários.", "error");
            setEstadoUsuarios("Não foi possível carregar os usuários.", "error");
            return;
        }

        usuariosCache = Array.isArray(json.usuarios) ? json.usuarios : [];
        atualizarContadorUsuarios(usuariosCache.length);
        aplicarFiltroUsuarios();
    } catch (_err) {
        setEstadoUsuarios("");
        notify("Sessão de admin expirada. Faça login novamente.", "error");
    }
}

function formatarDataHora(valor) {
    if (!valor) return "";
    const data = new Date(String(valor).replace(" ", "T"));
    if (Number.isNaN(data.getTime())) return String(valor);

    const dia = String(data.getDate()).padStart(2, "0");
    const mes = String(data.getMonth() + 1).padStart(2, "0");
    const ano = data.getFullYear();
    const hora = String(data.getHours()).padStart(2, "0");
    const min = String(data.getMinutes()).padStart(2, "0");
    return `${dia}/${mes}/${ano} ${hora}:${min}`;
}

function formatarAlvoLog(log) {
    const tipo = String(log?.alvo_tipo || "").toLowerCase();
    const id = log?.alvo_id;
    if (tipo === "usuario" && id !== null && id !== undefined && String(id).trim() !== "") {
        return `Usuário #${id}`;
    }
    if (tipo === "usuario") return "Usuário";
    return "Sistema";
}

async function carregarLogs() {
    if (!adminLogsEl) return;

    try {
        const res = await fetch("/api/admin/auditoria");
        const isJson = (res.headers.get("content-type") || "").includes("application/json");
        if (!isJson) {
            throw new Error("Resposta invalida.");
        }

        const json = await res.json();
        if (!res.ok) {
            adminLogsEl.innerHTML = `<p>${json.erro || "Erro ao carregar logs."}</p>`;
            return;
        }

        const logs = json.logs || [];
        if (!logs.length) {
            adminLogsEl.innerHTML = "<p>Sem registros.</p>";
            return;
        }

        adminLogsEl.innerHTML = logs.map((log) => `
            <div class="log-item">
                <div>
                    <p class="log-item__acao">${acaoAdminMap[log.acao] || "Ação administrativa"}</p>
                    <p class="log-item__alvo">${formatarAlvoLog(log)}</p>
                    <p class="log-item__detalhes">${resumirDetalhesLog(log)}</p>
                </div>
                <div class="log-item__data">${formatarDataHora(log.criado_em)}</div>
            </div>
        `).join("");
    } catch (_err) {
        adminLogsEl.innerHTML = "<p>Faça login no admin para ver os logs.</p>";
    }
}

btnAdicionar?.addEventListener("click", abrirModalNovo);
fecharModal?.addEventListener("click", fecharModalHandler);

window.addEventListener("click", (event) => {
    if (event.target === modal) fecharModalHandler();
});

buscaUsuariosEl?.addEventListener("input", aplicarFiltroUsuarios);

formUsuario?.addEventListener("submit", async (event) => {
    event.preventDefault();

    const payload = {
        nome: nomeEl.value.trim(),
        email: emailEl.value.trim(),
        numero: numeroEl.value.trim(),
        senha: senhaEl.value.trim(),
    };

    if (ownerManagementMode) {
        const perfil = perfilAcessoEl?.value || "";
        if (!perfil) {
            notify("Selecione um perfil para o usuário.", "warning");
            return;
        }
        payload.perfil_acesso = perfil;
    } else {
        const permissoes = {};
        obterPermissaoChecks().forEach((checkbox) => {
            permissoes[checkbox.value] = checkbox.checked;
        });
        payload.permissoes = permissoes;
    }

    const id = usuarioIdEl.value;
    const url = id ? `/api/usuarios/${id}` : "/api/usuarios";
    const method = id ? "PUT" : "POST";

    try {
        const res = await fetch(url, {
            method,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const isJson = (res.headers.get("content-type") || "").includes("application/json");
        if (!isJson) {
            throw new Error("Resposta inválida.");
        }

        const json = await res.json();
        if (!res.ok) {
            notify(json.erro || "Erro ao salvar usuário.", "error");
            return;
        }
    } catch (_err) {
        notify("Sessão de admin expirada. Faça login novamente.", "error");
        return;
    }

    fecharModalHandler();
    await carregarUsuarios();
    await carregarLogs();
});

permissoesTodasEl?.addEventListener("change", () => {
    aplicarPermissoesTodas(permissoesTodasEl.checked);
});

obterPermissaoChecks().forEach((checkbox) => {
    checkbox.addEventListener("change", sincronizarCheckboxTodas);
});

perfilAcessoEl?.addEventListener("change", atualizarResumoPerfil);

carregarUsuarios();
carregarLogs();
sincronizarCheckboxTodas();
atualizarResumoPerfil();
