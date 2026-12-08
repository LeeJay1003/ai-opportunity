(() => {
  const parser = new DOMParser();
  const ledgerPaths = new Set(['/opportunities', '/xiaoban', '/xiaoban/missing-updates']);
  const ledgerKey = () => window.location.pathname + window.location.search;
  let activeLedgerKey = ledgerKey();

  function parse(html) {
    return parser.parseFromString(html, 'text/html');
  }

  async function refreshLedger(url, push = true) {
    const scrollY = window.scrollY;
    document.body.classList.add('is-loading-ledger');
    try {
      const response = await fetch(url, {headers: {'X-Requested-With': 'fetch'}});
      if (!response.ok) throw new Error('加载失败');
      const next = parse(await response.text());
      ['xiaoban-overview', 'weekly-followup-board', 'ledger-filters', 'opportunity-ledger', 'inactive-filters', 'inactive-opportunity-list'].forEach((id) => {
        const currentNode = document.getElementById(id);
        const nextNode = next.getElementById(id);
        if (currentNode && nextNode) currentNode.replaceWith(nextNode);
      });
      if (push) history.pushState({}, '', response.url.replace(/#.*$/, ''));
      activeLedgerKey = ledgerKey();
      const anchor = !push && window.location.hash && document.getElementById(window.location.hash.slice(1));
      if (anchor) anchor.scrollIntoView({behavior: 'instant'});
      else window.scrollTo({top: scrollY, behavior: 'instant'});
    } catch (error) {
      window.location.assign(url);
    } finally {
      document.body.classList.remove('is-loading-ledger');
    }
  }

  document.addEventListener('submit', (event) => {
    const form = event.target.closest('form[data-partial-ledger]');
    if (!form || event.submitter?.formAction?.includes('/export')) return;
    event.preventDefault();
    const data = new FormData(form);
    const url = new URL(form.action, window.location.origin);
    url.search = new URLSearchParams(data).toString();
    refreshLedger(url.toString());
  });

  document.addEventListener('click', (event) => {
    const pageLink = event.target.closest('#weekly-followup-board .page-link, #opportunity-ledger .page-link, #inactive-opportunity-list .page-link');
    if (pageLink) {
      event.preventDefault();
      refreshLedger(pageLink.href);
      return;
    }
    const quick = event.target.closest('.js-quick-entry');
    if (quick && window.matchMedia('(min-width: 700px)').matches) {
      event.preventDefault();
      openQuickEntry(quick.href);
    }
  });

  window.addEventListener('popstate', () => {
    // Same-page anchors also fire popstate. Let the browser scroll to them
    // without replacing the target or restoring the previous scroll position.
    if (ledgerPaths.has(window.location.pathname) && ledgerKey() !== activeLedgerKey) {
      refreshLedger(window.location.href, false);
    }
  });

  async function openQuickEntry(url) {
    const response = await fetch(url, {headers: {'X-Requested-With': 'fetch'}});
    if (!response.ok) return window.location.assign(url);
    const source = parse(await response.text());
    const heading = source.querySelector('.page-head');
    const form = source.querySelector('.form-panel');
    if (!form) return window.location.assign(url);
    const dialog = document.createElement('dialog');
    dialog.className = 'quick-entry-dialog';
    dialog.innerHTML = `<div class="quick-dialog-head"><div>${heading ? heading.innerHTML : '<h2>快速填报</h2>'}</div><button type="button" class="dialog-close" aria-label="关闭">×</button></div><div class="quick-dialog-body"></div>`;
    const body = dialog.querySelector('.quick-dialog-body');
    form.action = url;
    body.append(form);
    document.body.append(dialog);
    const close = () => { dialog.close(); dialog.remove(); };
    dialog.querySelector('.dialog-close').addEventListener('click', close);
    dialog.addEventListener('click', (event) => { if (event.target === dialog) close(); });
    form.querySelector('.form-actions .btn')?.addEventListener('click', (event) => { event.preventDefault(); close(); });
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const submit = form.querySelector('button[type="submit"], button:not([type])');
      if (submit) { submit.disabled = true; submit.textContent = '保存中…'; }
      const saved = await fetch(form.action, {method: 'POST', body: new FormData(form), headers: {'X-Requested-With': 'fetch'}});
      if (saved.redirected && !saved.url.includes('/weekly') && !saved.url.includes('/visits/')) {
        close();
        await refreshLedger(window.location.href, false);
        return;
      }
      const failed = parse(await saved.text());
      const nextForm = failed.querySelector('.form-panel');
      const flash = failed.querySelector('.flash');
      if (nextForm) {
        nextForm.action = form.action;
        body.innerHTML = flash ? flash.outerHTML : '';
        body.append(nextForm);
        close();
        openQuickEntry(url);
      } else window.location.assign(saved.url);
    });
    dialog.showModal();
  }
})();
