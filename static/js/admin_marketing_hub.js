(() => {
  const page = document.body;
  if (!page || !page.classList.contains("marketing-command-page")) return;

  const modal = document.getElementById("marketingModal");
  const form = document.getElementById("marketingModalForm");
  const typeInput = document.getElementById("marketingModalType");
  const modalTitle = document.getElementById("marketingModalTitle");
  const modalEyebrow = document.getElementById("marketingModalEyebrow");
  const modalHint = document.getElementById("marketingModalHint");

  const campaignForm = modal?.querySelector('[data-mkt-form="campanha"]');
  const leadForm = modal?.querySelector('[data-mkt-form="lead"]');
  const strategyForm = modal?.querySelector('[data-mkt-form="estrategia"]');

  const campaignTable = document.getElementById("marketingCampaignTable");
  const strategyList = document.getElementById("marketingStrategyList");
  const kanban = document.getElementById("marketingLeadKanban");

  const campaignSelect = document.getElementById("mktLeadCampaign");

  const statusOrder = ["Novo", "Em contato", "Agendado", "Convertido", "Perdido"];

  function requestJson(url, options = {}) {
    return fetch(url, {
      headers: {
        Accept: "application/json",
        ...(options.headers || {}),
      },
      ...options,
    }).then(async (response) => {
      const json = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(json?.erro || "Não foi possível concluir a operação.");
      }
      return json;
    });
  }

  function showMessage(message) {
    if (typeof window.showToast === "function") {
      window.showToast(message, "info", 3200);
      return;
    }
    window.alert(message);
  }

  function showModal(type) {
    if (!modal) return;
    typeInput.value = type;
    const config = {
      campanha: {
        eyebrow: "Campanhas",
        title: "Nova Campanha",
        hint: "Registre uma nova campanha para acompanhar resultados.",
        form: campaignForm,
      },
      lead: {
        eyebrow: "Leads",
        title: "Novo Lead",
        hint: "Cadastre rapidamente um lead com origem e status.",
        form: leadForm,
      },
      estrategia: {
        eyebrow: "Estratégias",
        title: "Nova Estratégia",
        hint: "Defina uma estratégia ativa para acompanhar o plano.",
        form: strategyForm,
      },
    }[type];

    [campaignForm, leadForm, strategyForm].forEach((el) => {
      if (!el) return;
      el.hidden = el !== config.form;
    });

    if (modalTitle) modalTitle.textContent = config.title;
    if (modalEyebrow) modalEyebrow.textContent = config.eyebrow;
    if (modalHint) modalHint.textContent = config.hint;

    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    const firstInput = config.form?.querySelector("input, select");
    if (firstInput) firstInput.focus();
  }

  function closeModal() {
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    form?.reset();
  }

  function formatMoney(value) {
    const number = Number(value || 0);
    return number.toLocaleString("pt-BR", {
      style: "currency",
      currency: "BRL",
      minimumFractionDigits: 2,
    });
  }

  function updateKpis(kpis) {
    document.querySelectorAll("[data-kpi]").forEach((card) => {
      const key = card.dataset.kpi;
      const valueEl = card.querySelector("[data-kpi-value]");
      if (!valueEl) return;
      if (key === "leads") valueEl.textContent = String(kpis.leads || 0);
      if (key === "conversao") valueEl.textContent = `${kpis.conversao || 0}%`;
      if (key === "campanhas_ativas") valueEl.textContent = String(kpis.campanhas_ativas || 0);
      if (key === "melhor_canal") valueEl.textContent = kpis.melhor_canal || "--";
    });
  }

  function renderCampaigns(campanhas, leads) {
    if (!campaignTable) return;
    campaignTable.innerHTML = "";
    if (!campanhas.length) {
      campaignTable.innerHTML = '<div class="command-table__row command-table__row--empty">Nenhuma campanha cadastrada ainda.</div>';
      return;
    }
    const leadCount = {};
    leads.forEach((lead) => {
      const id = String(lead.campanha_id || "");
      if (!id) return;
      leadCount[id] = (leadCount[id] || 0) + 1;
    });
    campanhas.forEach((camp) => {
      const row = document.createElement("div");
      row.className = "command-table__row";
      row.innerHTML = `
        <span>${camp.nome}</span>
        <span>${camp.canal}</span>
        <span>${formatMoney(camp.investimento)}</span>
        <span>${leadCount[String(camp.id)] || 0}</span>
        <span>${camp.status}</span>
        <span><button class="command-action-btn command-action-btn--ghost" type="button">Ver leads</button></span>
      `;
      campaignTable.appendChild(row);
    });
  }

  function clearKanban() {
    if (!kanban) return;
    kanban.querySelectorAll(".command-kanban__list").forEach((list) => {
      list.innerHTML = "";
    });
  }

  function renderLeads(leads) {
    if (!kanban) return;
    clearKanban();
    const byStatus = {};
    statusOrder.forEach((s) => (byStatus[s] = []));
    leads.forEach((lead) => {
      const status = statusOrder.includes(lead.status) ? lead.status : "Novo";
      byStatus[status].push(lead);
    });

    statusOrder.forEach((status) => {
      const column = kanban.querySelector(`[data-kanban="${status}"] .command-kanban__list`);
      if (!column) return;
      const items = byStatus[status];
      if (!items.length) {
        const empty = document.createElement("div");
        empty.className = "command-kanban__empty";
        empty.textContent = "Sem leads";
        column.appendChild(empty);
        return;
      }
      items.forEach((lead) => {
        const card = document.createElement("div");
        card.className = "command-lead-card";
        card.innerHTML = `
          <strong>${lead.nome}</strong>
          <div class="command-lead-card__meta">
            <span>${lead.campanha_nome || "-"}</span>
            <span>${lead.telefone || "-"}</span>
            <span>${lead.responsavel || "-"}</span>
          </div>
          <label>
            <select data-lead-id="${lead.id}">
              ${statusOrder.map((s) => `<option value="${s}" ${s === status ? "selected" : ""}>${s}</option>`).join("")}
            </select>
          </label>
        `;
        column.appendChild(card);
      });
    });
  }

  function renderStrategies(estrategias) {
    if (!strategyList) return;
    strategyList.innerHTML = "";
    if (!estrategias.length) {
      strategyList.innerHTML = '<div class="command-list__row command-list__row--empty">Nenhuma estratégia ativa.</div>';
      return;
    }
    estrategias.forEach((item) => {
      const row = document.createElement("div");
      row.className = "command-list__row";
      row.innerHTML = `
        <span>${item.nome}</span>
        <span>${item.canal}</span>
        <span>${item.status}</span>
        <span>${item.responsavel || "-"}</span>
      `;
      strategyList.appendChild(row);
    });
  }

  function populateCampaignSelect(campanhas) {
    if (!campaignSelect) return;
    const current = campaignSelect.value;
    campaignSelect.innerHTML = '<option value="">Selecione</option>';
    campanhas.forEach((camp) => {
      const opt = document.createElement("option");
      opt.value = String(camp.id);
      opt.textContent = camp.nome;
      campaignSelect.appendChild(opt);
    });
    if (current) {
      campaignSelect.value = current;
    }
  }

  async function loadOverview() {
    const data = await requestJson("/api/admin/marketing/overview");
    const campanhas = Array.isArray(data.campanhas) ? data.campanhas : [];
    const leads = Array.isArray(data.leads) ? data.leads : [];
    const estrategias = Array.isArray(data.estrategias) ? data.estrategias : [];
    updateKpis(data.kpis || {});
    renderCampaigns(campanhas, leads);
    renderLeads(leads);
    renderStrategies(estrategias);
    populateCampaignSelect(campanhas);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const type = typeInput.value;
    try {
      if (type === "campanha") {
        const payload = {
          nome: document.getElementById("mktCampaignName")?.value.trim(),
          canal: document.getElementById("mktCampaignChannel")?.value.trim(),
          investimento: document.getElementById("mktCampaignBudget")?.value,
          status: document.getElementById("mktCampaignStatus")?.value.trim(),
        };
        await requestJson("/api/admin/marketing/campanhas", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      }
      if (type === "lead") {
        const payload = {
          nome: document.getElementById("mktLeadName")?.value.trim(),
          telefone: document.getElementById("mktLeadPhone")?.value.trim(),
          campanha_id: document.getElementById("mktLeadCampaign")?.value,
          status: document.getElementById("mktLeadStatus")?.value.trim(),
          responsavel: document.getElementById("mktLeadOwner")?.value.trim(),
        };
        await requestJson("/api/admin/marketing/leads", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      }
      if (type === "estrategia") {
        const payload = {
          nome: document.getElementById("mktStrategyName")?.value.trim(),
          canal: document.getElementById("mktStrategyChannel")?.value.trim(),
          objetivo: document.getElementById("mktStrategyGoal")?.value.trim(),
          status: document.getElementById("mktStrategyStatus")?.value.trim(),
          responsavel: document.getElementById("mktStrategyOwner")?.value.trim(),
        };
        await requestJson("/api/admin/marketing/estrategias", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      }
      closeModal();
      await loadOverview();
      showMessage("Registro salvo.");
    } catch (err) {
      showMessage(err?.message || "Nao foi possivel salvar.");
    }
  }

  document.querySelectorAll("[data-mkt-action]").forEach((btn) => {
    btn.addEventListener("click", () => showModal(btn.dataset.mktAction));
  });

  document.querySelectorAll("[data-mkt-close]").forEach((btn) => {
    btn.addEventListener("click", closeModal);
  });

  modal?.addEventListener("click", (event) => {
    if (event.target && event.target.hasAttribute("data-mkt-close")) {
      closeModal();
    }
  });

  document.addEventListener("change", async (event) => {
    const select = event.target.closest("select[data-lead-id]");
    if (!select) return;
    const leadId = select.getAttribute("data-lead-id");
    try {
      await requestJson(`/api/admin/marketing/leads/${leadId}/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: select.value }),
      });
      await loadOverview();
      showMessage("Status atualizado.");
    } catch (err) {
      showMessage(err?.message || "Nao foi possivel atualizar.");
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && modal?.classList.contains("is-open")) {
      closeModal();
    }
  });

  form?.addEventListener("submit", handleSubmit);

  loadOverview().catch((err) => console.error(err));
})();
