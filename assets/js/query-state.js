(() => {
  const tags = document.querySelector('[data-tag-browser]');
  const search = document.getElementById('pagefind-search');
  const root = tags || search;
  if (!root) return;
  const input = root.querySelector('input');
  const state = () => history.state?.discovery || {};
  const save = (values, url = location.href) => {
    history.replaceState({ ...history.state, discovery: values }, '', url);
  };
  // Only q belongs in shared links. Keep the reading position in this history entry.
  const returnToLink = () => {
    const { target, offset } = state();
    if (!target) return;
    const link = Array.from(root.querySelectorAll('a')).find(a => a.href === target);
    if (!link) return;
    const details = link.closest('details');
    if (details) details.open = true;
    requestAnimationFrame(() => {
      if (!link.isConnected || state().target !== target) return;
      link.focus({ preventScroll: true });
      window.scrollBy({ top: link.getBoundingClientRect().top - offset, behavior: 'instant' });
      save({ ...state(), target: null });
    });
  };
  root.addEventListener('click', e => {
    const link = e.target.closest('#search-results a, [data-tag-item], [data-exact]');
    if (link && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
      save({ ...state(), target: link.href, offset: link.getBoundingClientRect().top });
    }
  });

  function tagBrowser() {
    const items = Array.from(tags.querySelectorAll('[data-tag-item]'));
    const expand = tags.querySelector('[data-tag-expand]');
    const limit = 18;
    tags.querySelector('[data-tag-controls]').hidden = false;
    const render = () => {
      const query = input.value.trim().toLowerCase();
      const expanded = !!state().expanded;
      let count = 0;
      for (const item of items) {
        item.hidden = query ? !item.dataset.tagItem.toLowerCase().includes(query) : !expanded && count >= limit;
        if (!item.hidden) count++;
      }
      tags.querySelector('.tag-browser-meta').textContent =
        (query ? '匹配 ' : '显示 ') + count + ' / ' + items.length + ' 个标签';
      tags.querySelector('[data-tag-empty]').hidden = count > 0;
      expand.hidden = !!query || items.length <= limit;
      expand.textContent = expanded ? '收起' : '展开全部';
      expand.setAttribute('aria-expanded', String(expanded));
      returnToLink();
    };
    expand.onclick = () => { save({ expanded: !state().expanded }); render(); };
    return render;
  }

  function fullText() {
    const form = search.querySelector('form');
    const message = search.querySelector('[role=status]');
    const results = search.querySelector('#search-results');
    const more = search.querySelector('.pagefind-ui__button');
    const clear = search.querySelector('.pagefind-ui__search-clear');
    const path = search.dataset.index;
    const pageSize = 8;
    let worker, timer, timeout, query, failed, generation = 0;
    form.hidden = false;
    const element = (tag, text, className) => {
      const el = document.createElement(tag);
      if (text) el.textContent = text;
      if (className) el.className = className;
      return el;
    };
    const link = (title, url) => {
      const a = element('a', title, 'pagefind-ui__result-link');
      const target = new URL(url, location.href);
      if (target.origin === location.origin) a.href = target.href;
      return a;
    };
    const row = item => {
      const article = element('article', '', 'pagefind-ui__result');
      const title = element('h2', '', 'pagefind-ui__result-title');
      title.append(link(item.title, item.url));
      article.append(title);
      const summary = element('p', '', 'pagefind-ui__result-excerpt');
      if (item.description && (/tmterm(csharp|cplusplus|clangonly)/.test(item.excerpt) ||
          item.title.toLowerCase().includes(query.toLowerCase()) || item.excerpt.includes('TextMatrix'))) {
        summary.textContent = item.description;
      } else {
        // Treat index text as plain text. Only Pagefind's mark delimiters become markup.
        const decode = element('textarea');
        for (const part of item.excerpt.replace(/tmterm(?:csharp|cplusplus|clangonly)/g, '').split(/(<mark>.*?<\/mark>)/g)) {
          const marked = part.startsWith('<mark>');
          decode.innerHTML = (marked ? part.slice(6, -7) : part).replace(/</g, '&lt;');
          summary.append(marked ? element('mark', decode.value) : decode.value);
        }
      }
      if (summary.textContent.trim()) article.append(summary);
      const meta = element('div', '', 'result-context');
      meta.append(element('span', [item.category, item.date].filter(Boolean).join(' · ')));
      const [first, ...rest] = item.chapters;
      if (first) {
        const anchor = link(first.title, first.url);
        anchor.classList.add('chapter-match');
        meta.append(anchor);
      }
      article.append(meta);
      if (rest.length) {
        const details = element('details');
        // Store article URLs, not result positions. Rankings can change on a new index.
        details.open = state().chapters?.includes(item.url) || false;
        details.addEventListener('toggle', () => {
          if (!details.isConnected) return;
          const chapters = new Set(state().chapters);
          if (details.open === chapters.has(item.url)) return;
          if (details.open) chapters.add(item.url);
          else chapters.delete(item.url);
          save({ ...state(), chapters: [...chapters] });
        });
        details.append(element('summary', '另有 ' + rest.length + ' 处章节匹配'));
        for (const chapter of rest) details.append(link(chapter.title, chapter.url));
        article.append(details);
      }
      return article;
    };
    const dispose = () => {
      worker?.terminate();
      worker = null;
      clearTimeout(timeout);
    };
    const failure = () => {
      dispose();
      failed = true;
      results.setAttribute('aria-busy', 'false');
      message.textContent = results.childElementCount ? '部分结果未加载，请重试。' : '搜索暂时不可用，请重试或浏览分类。';
      more.textContent = '重试';
      more.hidden = false;
    };
    const run = (start = 0) => {
      clearTimeout(timer);
      timer = null;
      if (!query) return;
      const id = ++generation;
      const limit = start ? start + pageSize : state().limit || pageSize;
      const resume = failed || start > 0;
      failed = false;
      more.hidden = true;
      results.setAttribute('aria-busy', 'true');
      message.textContent = '正在检索…';
      timeout = setTimeout(failure, 10000);
      try {
        if (!worker) {
          worker = new Worker(search.dataset.worker, { type: 'module' });
          worker.onerror = failure;
        }
        worker.onmessage = ({ data }) => {
          if (data.id && data.id !== generation) return;
          clearTimeout(timeout);
          if (data.failed) return failure();
          const batch = data.entries.map(row);
          if (!start) results.replaceChildren();
          results.append(...batch);
          save({ ...state(), limit });
          if (data.partial) return failure();
          results.setAttribute('aria-busy', 'false');
          message.textContent = data.total ? data.total + ' 条结果' : '没有找到相关结果，试试其他关键词。';
          more.textContent = '加载更多结果';
          more.hidden = limit >= data.total;
          if (state().target) returnToLink();
          else if (resume && document.activeElement === document.body) batch[0]?.querySelector('a')?.focus();
        };
        worker.postMessage({ id, term: query, start, limit, path });
      } catch { failure(); }
    };
    more.onclick = () => run(failed ? 0 : results.childElementCount);
    clear.onclick = () => { input.value = ''; input.dispatchEvent(new Event('input')); input.focus(); };
    form.onsubmit = e => { e.preventDefault(); if (timer || failed) run(); };
    return (restoring) => {
      const next = input.value.trim();
      clear.hidden = !input.value;
      if (next === query) { if (restoring) returnToLink(); return; }
      query = next;
      failed = false;
      generation++;
      clearTimeout(timer);
      if (results.getAttribute('aria-busy') === 'true') dispose();
      results.replaceChildren();
      results.setAttribute('aria-busy', 'false');
      message.textContent = '';
      more.hidden = true;
      search.querySelector('.pagefind-suggestion-row').hidden = !!query;
      for (const tag of search.querySelectorAll('[data-exact]')) tag.hidden = tag.dataset.exact !== query.toUpperCase();
      if (query) timer = setTimeout(() => run(), restoring ? 0 : 200);
    };
  }

  const render = tags ? tagBrowser() : fullText();
  let composing = false;
  const sync = () => {
    if (composing) return;
    const url = new URL(location.href);
    if (input.value.trim()) url.searchParams.set('q', input.value);
    else url.searchParams.delete('q');
    if (url.href !== location.href) {
      const old = new URL(location.href).searchParams.get('q') || '';
      save(old.trim() === input.value.trim() ? state() : {}, url);
    }
    render(false);
  };
  const restore = () => {
    composing = false;
    input.value = new URL(location.href).searchParams.get('q') || '';
    render(true);
  };
  input.addEventListener('compositionstart', () => { composing = true; });
  input.addEventListener('compositionend', () => { composing = false; sync(); });
  input.addEventListener('input', e => { if (!e.isComposing) sync(); });
  window.addEventListener('popstate', restore);
  window.addEventListener('pageshow', restore);
  restore();
  if (search && !input.value && matchMedia('(min-width: 961px) and (pointer: fine)').matches) input.focus();
})();
