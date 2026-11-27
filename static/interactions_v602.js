(() => {
  const form = document.getElementById('detail-favorite-form');
  if (form) {
    const button = form.querySelector('button');
    const status = document.getElementById('detail-favorite-status');
    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (button.disabled) return;
      const body = new FormData(form);
      body.set('desired', button.getAttribute('aria-pressed') === 'true' ? '0' : '1');
      button.disabled = true;
      try {
        const res = await fetch(form.action, {method:'POST', body, credentials:'same-origin', headers:{'X-Requested-With':'XMLHttpRequest'}});
        if (!res.ok || res.redirected) throw Error();
        const data = await res.json();
        if (!data.ok || typeof data.is_favorite !== 'boolean') throw Error();
        button.setAttribute('aria-pressed', String(data.is_favorite));
        button.textContent = data.is_favorite ? '♥ Bỏ yêu thích' : '♡ Thêm yêu thích';
        status.textContent = data.is_favorite ? 'Đã lưu phim yêu thích.' : 'Đã bỏ yêu thích.';
      } catch (_) { status.textContent = 'Chưa xác nhận được thay đổi. Hãy thử lại hoặc kiểm tra đăng nhập.'; }
      finally { button.disabled = false; }
    });
  }
  const wrap = document.querySelector('.search-autocomplete');
  if (!wrap) return;
  const input = wrap.querySelector('input'), list = wrap.querySelector('[role=listbox]');
  let timer, controller, generation = 0, active = -1;
  function close() {
    clearTimeout(timer); if (controller) controller.abort(); generation++;
    list.replaceChildren(); list.hidden = true; active = -1;
    input.setAttribute('aria-expanded','false'); input.removeAttribute('aria-activedescendant');
  }
  function select(index) {
    const options = [...list.children];
    if (!options.length) return;
    active = (index + options.length) % options.length;
    options.forEach((a,i) => a.setAttribute('aria-selected',String(i===active)));
    input.setAttribute('aria-activedescendant',options[active].id);
    options[active].scrollIntoView({block:'nearest'});
  }
  function schedule() {
    close(); const q = input.value.trim(); if (q.length < 2) return;
    const version = generation;
    timer = setTimeout(async () => {
      controller = new AbortController();
      try {
        const res = await fetch(wrap.dataset.url+'?'+new URLSearchParams({q}), {signal:controller.signal, credentials:'same-origin'});
        if (!res.ok) return;
        const data = await res.json();
        if (version !== generation || input.value.trim() !== q || document.activeElement !== input) return;
        for (const [i,m] of (data.results || []).entries()) {
          const a = document.createElement('a'); a.href=m.url; a.id='movie-suggestion-'+i; a.setAttribute('role','option'); a.setAttribute('aria-selected','false'); a.tabIndex=-1;
          const img = document.createElement('img'); img.src=m.poster; img.alt='';
          const label = document.createElement('span'); label.textContent=m.title+(m.year?' ('+m.year+')':'');
          a.append(img,label); list.append(a);
        }
        list.hidden = !list.children.length;
        input.setAttribute('aria-expanded',String(!list.hidden));
      } catch (_) { /* Normal search remains available. */ }
    },350);
  }
  input.addEventListener('input', e => { if (!e.isComposing) schedule(); });
  input.addEventListener('compositionend',schedule);
  input.addEventListener('focus',schedule);
  input.addEventListener('keydown', e => {
    if (e.isComposing) return;
    if (e.key==='Escape' || e.key==='Tab') {close(); return;}
    if (list.hidden) return;
    if (e.key==='ArrowDown' || e.key==='ArrowUp') {e.preventDefault(); select(active===-1 && e.key==='ArrowUp'?list.children.length-1:active+(e.key==='ArrowDown'?1:-1));}
    if (e.key==='Enter' && active>=0) {e.preventDefault(); list.children[active].click();}
  });
  document.addEventListener('pointerdown', e => {if (!wrap.contains(e.target)) close();});
  input.form.addEventListener('submit',close);
})();
