(() => {
  const bar = document.querySelector('.reading-resume');
  if (!bar) return;
  const content = document.querySelector('.reading-page #content');
  const link = bar.querySelector('a');
  const root = bar.dataset.homeUrl;
  const key = 'txtmix:reading:v1:' + root;
  const path = location.pathname;
  const offset = 80;
  const marker = '#tm-resume';
  const read = () => {
    try {
      const records = JSON.parse(localStorage.getItem(key) || '[]');
      const active = records.filter(item => {
        if (!item || typeof item.path !== 'string' || !item.path.startsWith(root + 'posts/')) return false;
        const url = new URL(item.path, location.origin);
        return url.origin === location.origin && url.pathname === item.path &&
          typeof item.title === 'string' && typeof item.id === 'string' &&
          Number.isFinite(item.ratio) && item.ratio >= 0 && item.ratio <= 1 &&
          Number.isInteger(item.percent) && item.percent > 0 && item.percent < 100 &&
          item.time > Date.now() - 30 * 86400000;
      }).slice(0, 12);
      if (active.length !== records.length) write(active);
      return active;
    } catch { return []; }
  };
  const write = records => {
    try {
      if (records.length) localStorage.setItem(key, JSON.stringify(records.slice(0, 12)));
      else localStorage.removeItem(key);
    } catch { /* 浏览器可禁用存储，阅读不依赖此功能。 */ }
  };
  const headings = content ? [...content.querySelectorAll('h2[id], h3[id], h4[id]')] : [];
  const sectionEnd = (index, rect) => headings[index + 1]?.getBoundingClientRect().top ?? rect.bottom;
  let saved;
  const show = () => {
    const records = read();
    saved = content ? records.find(item => item.path === path) : records[0];
    bar.hidden = !saved || !!location.hash || (content && scrollY > offset);
    if (bar.hidden) return;
    link.href = saved.path + marker;
    link.querySelector('strong').textContent = '接着读 · ' + saved.percent + '%';
    const section = headings.find(node => node.id === saved.id);
    link.querySelector('span').textContent = section?.textContent || saved.title;
  };
  bar.querySelector('button').onclick = () => {
    write(read().filter(item => item.path !== saved.path));
    show();
    if (!bar.hidden) link.focus();
    else (content || document.querySelector('.home-grid a'))?.focus({ preventScroll: true });
  };
  const resume = () => {
    if (!content || !saved) return;
    bar.hidden = true;
    const rect = content.getBoundingClientRect();
    const i = headings.findIndex(node => node.id === saved.id);
    const target = headings[i] || content;
    const start = target.getBoundingClientRect().top;
    const y = i < 0 && saved.id ? rect.top + (rect.height - innerHeight + offset) * saved.percent / 100 :
      start + (sectionEnd(i, rect) - start) * saved.ratio;
    target.tabIndex = -1;
    target.focus({ preventScroll: true });
    window.scrollBy({ top: y - offset, behavior: 'instant' });
  };
  show();
  window.addEventListener('pageshow', event => { if (event.persisted) show(); });
  window.addEventListener('storage', event => {
    if ((event.key === key || event.key === null) && scrollY <= offset) show();
  });
  if (!content) return;
  if (location.hash === marker) {
    history.replaceState(history.state, '', path + location.search);
    if (saved) requestAnimationFrame(() => {
      if (!interacted && !location.hash) resume();
    });
  }
  link.onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    resume();
  };

  let pending = false;
  let timer;
  const save = () => {
    if (!pending) return;
    pending = false;
    const rect = content.getBoundingClientRect();
    if (rect.height < innerHeight * 2) return;
    const percent = Math.round(100 * (offset - rect.top) / (rect.height - innerHeight + offset));
    if (percent < 5) return;
    const records = read().filter(item => item.path !== path);
    if (percent < 97) {
      const next = headings.findIndex(node => node.getBoundingClientRect().top > offset);
      const i = (next < 0 ? headings.length : next) - 1;
      const start = headings[i]?.getBoundingClientRect().top ?? rect.top;
      const ratio = (offset - start) / Math.max(1, sectionEnd(i, rect) - start);
      records.unshift({ path, title: document.querySelector('.single-title').textContent.trim(),
        id: headings[i]?.id || '', ratio, percent, time: Date.now() });
    }
    write(records);
    if (!bar.hidden && percent < 97) {
      saved = records[0];
      link.querySelector('strong').textContent = '接着读 · ' + saved.percent + '%';
      link.querySelector('span').textContent = document.getElementById(saved.id)?.textContent || saved.title;
    }
    if (percent >= 97) bar.hidden = true;
  };
  // Opening a shared fragment or restoring history alone must not replace a bookmark.
  let interacted = false;
  for (const type of ['wheel', 'touchmove', 'pointerdown', 'keydown']) {
    window.addEventListener(type, () => { interacted = true; }, { passive: true });
  }
  window.addEventListener('scroll', () => {
    if (!interacted) return;
    pending = true;
    clearTimeout(timer);
    timer = setTimeout(save, 500);
  }, { passive: true });
  window.addEventListener('pagehide', save);
  document.addEventListener('visibilitychange', () => { if (document.hidden) save(); });
})();
