(() => {
  const allowed = new Set(['case_open','brief_open','checklist_save','partner_conditions','partner_contact']);
  document.addEventListener('click', event => {
    const link = event.target.closest?.('a[data-rd-action]');
    if (!link || !allowed.has(link.dataset.rdAction)) return;
    if (window.tlConsentAllowed?.() !== true || typeof window.ym !== 'function') return;
    window.ym(111725024, 'params', {studio_design: {action: link.dataset.rdAction, page: location.pathname}});
  });
})();