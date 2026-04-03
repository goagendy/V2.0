(function () {
  function ensureContainer() {
    let container = document.getElementById('toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'toast-container';
      document.body.appendChild(container);
    }
    return container;
  }

  function iconFor(type) {
    if (type === 'success') return 'fa-check';
    if (type === 'error') return 'fa-xmark';
    if (type === 'warning') return 'fa-triangle-exclamation';
    return 'fa-circle-info';
  }

  function showToast(message, type = 'info', duration = 3800) {
    const container = ensureContainer();
    const toast = document.createElement('div');
    toast.className = `toast toast--${type}`;
    toast.innerHTML = `
      <div class="toast__icon"><i class="fa-solid ${iconFor(type)}"></i></div>
      <div class="toast__msg"></div>
      <button class="toast__close" aria-label="Fechar">
        <i class="fa-solid fa-xmark"></i>
      </button>
    `;
    toast.querySelector('.toast__msg').textContent = String(message || '');

    const close = () => {
      toast.classList.add('hide');
      setTimeout(() => toast.remove(), 200);
    };

    toast.querySelector('.toast__close').addEventListener('click', close);
    container.appendChild(toast);

    if (duration > 0) {
      setTimeout(close, duration);
    }
  }

  window.showToast = showToast;
  window.alert = (msg) => showToast(msg, 'warning');

  function readFlashMessages() {
    if (document.body && document.body.dataset && document.body.dataset.disableToasts === "1") {
      return;
    }
    const el = document.getElementById('flash-messages');
    if (!el) return;
    let data = [];
    try {
      data = JSON.parse(el.getAttribute('data-messages') || '[]');
    } catch (_) {}
    if (!Array.isArray(data)) return;

    const shown = new Set();
    data.forEach((item) => {
      const [category, message] = item;
      const key = `${String(category || '').trim().toLowerCase()}::${String(message || '').trim()}`;
      if (!String(message || '').trim() || shown.has(key)) return;
      shown.add(key);
      let type = 'info';
      const cat = (category || '').toLowerCase();
      if (cat.includes('sucesso') || cat.includes('success')) type = 'success';
      else if (cat.includes('erro') || cat.includes('error')) type = 'error';
      else if (cat.includes('aviso') || cat.includes('warning')) type = 'warning';
      showToast(message, type);
    });

    const legacyAlerts = document.querySelectorAll('.alerta-sucesso, .alerta-erro, .alerta-aviso, .alerta-info');
    legacyAlerts.forEach((a) => a.remove());
  }

  function setupConfirm() {
    const modal = document.getElementById('confirm-modal');
    if (!modal) return;
    const msgEl = modal.querySelector('#confirmMessage');
    const okBtn = modal.querySelector('[data-confirm-ok]');

    function open(message) {
      if (msgEl) msgEl.textContent = message || 'Tem certeza?';
      modal.classList.add('is-open');
      modal.setAttribute('aria-hidden', 'false');
    }

    function close() {
      modal.classList.remove('is-open');
      modal.setAttribute('aria-hidden', 'true');
    }

    window.showConfirm = function (message) {
      return new Promise((resolve) => {
        open(message);

        function cleanup(result) {
          close();
          modal.removeEventListener('click', onClick);
          window.removeEventListener('keydown', onKey);
          if (okBtn) okBtn.removeEventListener('click', onOk);
          resolve(result);
        }

        function onOk() { cleanup(true); }
        function onClick(e) {
          const target = e.target;
          if (!target) return;
          const closeTrigger = target.closest ? target.closest('[data-confirm-close=\"true\"]') : null;
          if (closeTrigger) cleanup(false);
        }
        function onKey(e) { if (e.key === 'Escape') cleanup(false); }

        if (okBtn) okBtn.addEventListener('click', onOk);
        modal.addEventListener('click', onClick);
        window.addEventListener('keydown', onKey);
      });
    };

    window.confirmAction = function (event, message) {
      if (event) event.preventDefault();
      const target = event ? event.currentTarget : null;
      const form = target && target.closest ? target.closest('form') : null;
      const link = target && target.closest ? target.closest('a') : null;
      window.showConfirm(message).then((ok) => {
        if (!ok) return;
        if (form) form.submit();
        else if (link) window.location.href = link.href;
      });
      return false;
    };
  }

  document.addEventListener('DOMContentLoaded', () => {
    readFlashMessages();
    setupConfirm();
  });
})();
