(() => {
  'use strict';
  const box = document.getElementById('tl-readers');
  const total = document.getElementById('tl-total');
  const online = document.getElementById('tl-online');
  const asof = document.getElementById('tl-asof');
  if (!box || !total || !online || !asof || location.origin !== 'https://timlabs.online' || window.__tlLiveStarted) return;
  window.__tlLiveStarted = true;
  const api = '/_tl/visitors', since = '2026-08-18';
  const visible = () => document.visibilityState === 'visible';
  const valid = n => Number.isSafeInteger(n) && n >= 0;
  const allowed = () => {
    try {
      return window.tlConsentAllowed?.() === true && !window.__tlMetrikaRevoked &&
        localStorage.getItem('tl-consent-v2') === 'accepted' && !sessionStorage.getItem('tl-consent-refused');
    } catch { return false; }
  };
  let active = false, running = false, queued = false, onlineTimer, snapshot;
  function showOnline(n) {
    clearTimeout(onlineTimer);
    online.textContent = valid(n) ? n.toLocaleString('ru-RU') : '—';
    online.toggleAttribute('data-live', valid(n) && n > 0);
    if (valid(n)) onlineTimer = setTimeout(() => showOnline(null), 45000);
  }
  const throughLabel = iso => new Date(iso + 'T00:00:00Z').toLocaleDateString('ru-RU', {timeZone:'UTC', dateStyle:'long'});
  function showTotal() {
    const age = snapshot ? Date.now() / 1000 - snapshot.at : Infinity;
    const fresh = age >= -30 && age < 172800;
    total.textContent = fresh ? snapshot.search_impressions.toLocaleString('ru-RU') : '—';
    asof.textContent = fresh ? 'По ' + throughLabel(snapshot.search_through) + ' включительно.' : '';
  }
  async function request(op) {
    const ctrl = new AbortController(), timer = setTimeout(() => ctrl.abort(), 4200);
    try {
      const res = await fetch(api + op, {method:op ? 'POST' : 'GET', credentials:op ? 'same-origin' : 'omit',
        headers:op ? {'X-TL-Visit':'1'} : {}, redirect:'error', referrerPolicy:'no-referrer', cache:'no-store', signal:ctrl.signal});
      if (!res.ok) throw Error('visitor request failed');
      const data = await res.json();
      if (!data || typeof data !== 'object') throw Error('invalid visitor response');
      return data;
    } finally { clearTimeout(timer); }
  }
  async function refresh() {
    const op = !allowed() && active ? '/forget' : allowed() && visible() ? '/pulse' : '';
    if (!op && !visible()) return;
    if (op === '/pulse') active = true;
    let data;
    try {
      data = await request(op);
      if (op === '/forget') active = false;
    } catch (e) {
      if (!op || !visible()) throw e;
      data = await request('');
    }
    if (valid(data.search_impressions) && /^\d{4}-\d{2}-\d{2}$/.test(data.search_through) && data.search_through >= since && valid(data.at) && data.since === since &&
        data.at > Date.now() / 1000 - 172800 && data.at <= Date.now() / 1000 + 30 &&
        (!snapshot || data.at >= snapshot.at)) snapshot = data;
    showTotal();
    if (visible()) showOnline(data.online);
  }
  async function tick() {
    if (running) { queued = true; return; }
    running = true;
    try {
      if (typeof navigator.locks?.request === 'function' && (allowed() || active))
        await navigator.locks.request('tl-live', refresh);
      else await refresh();
    } catch { showTotal(); }
    finally {
      running = false;
      if (queued) { queued = false; tick(); }
    }
  }
  document.addEventListener('click', event => {
    if (event.target.closest?.('#tl-consent-ok,#tl-consent-no')) setTimeout(tick,0);
  }, true);
  document.addEventListener('visibilitychange', () => { if (visible()) showOnline(null); tick(); });
  window.addEventListener('storage', event => {
    if (!event.key || event.key === 'tl-consent-v2') tick();
  });
  window.addEventListener('pageshow', event => { if (event.persisted) tick(); });
  setInterval(tick,20000);
  box.hidden = false;
  tick();
})();
