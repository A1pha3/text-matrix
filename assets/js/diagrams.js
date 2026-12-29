(() => {
  const figures = [...document.querySelectorAll('.article-diagram')];
  if (!figures.length) return;
  let library;
  const load = () => {
    if (!library) library = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = figures[0].dataset.library;
      script.onload = () => resolve(window.mermaid);
      script.onerror = () => {
        script.remove();
        library = null;
        reject(new Error('Mermaid unavailable'));
      };
      document.head.append(script);
    });
    return library;
  };

  // Move the actual SVG so its marker and gradient IDs stay unique.
  const dialog = document.createElement('dialog');
  dialog.className = 'diagram-viewer';
  dialog.setAttribute('aria-label', '图表放大查看');
  dialog.innerHTML = '<header><span>滚动或滑动查看全图</span><button type="button" autofocus>关闭</button></header><div tabindex="0" role="region" aria-label="图表内容"></div>';
  document.body.append(dialog);
  const canvas = dialog.lastElementChild;
  let active;
  dialog.querySelector('button').onclick = () => dialog.close();
  dialog.addEventListener('close', () => {
    if (!active || dialog.open) return;
    const { preview, button } = active;
    if (!preview.hasChildNodes()) preview.replaceChildren(...canvas.childNodes);
    else canvas.replaceChildren();
    preview.style.height = '';
    button.focus({ preventScroll: true });
    active = null;
    document.documentElement.classList.remove('viewing-diagram');
  });

  const draw = async (figure) => {
    const preview = figure.querySelector('.diagram-preview');
    const button = figure.querySelector('button');
    const fallback = figure.querySelector('details');
    const dark = document.body.getAttribute('theme') === 'dark';
    const token = ++sequence;
    figure.dataset.render = String(token);
    try {
      const api = await load();
      api.initialize({ startOnLoad: false, theme: dark ? 'dark' : 'neutral', securityLevel: 'strict', suppressErrorRendering: true });
      const result = await api.render('diagram-' + token, fallback.querySelector('code').textContent);
      if (figure.dataset.render !== String(token)) return;
      preview.innerHTML = result.svg;
      const svg = preview.querySelector('svg');
      const box = svg.getBBox();
      if (!box.width || !box.height) throw new Error('empty diagram');
      const pad = 14;
      const width = Math.ceil(box.width + 2 * pad);
      const height = Math.ceil(box.height + 2 * pad);
      svg.setAttribute('viewBox', [box.x - pad, box.y - pad, width, height].join(' '));
      svg.removeAttribute('height');
      svg.style.maxWidth = width + 'px';
      svg.style.setProperty('--diagram-width', width + 'px');
      svg.setAttribute('aria-label', svg.querySelector('title')?.textContent || '文章图表');
      fallback.hidden = true;
      button.textContent = '放大查看';
      button.hidden = true;
      if (!dialog.showModal || !window.ResizeObserver) {
        preview.classList.add('natural-size');
        preview.tabIndex = 0;
        return;
      }
      const resize = () => {
        if (active?.preview !== preview) button.hidden = width <= preview.clientWidth + 1 && height <= svg.clientHeight + 1;
      };
      resize();
      if (figure.observer) figure.observer.disconnect();
      figure.observer = new ResizeObserver(resize);
      figure.observer.observe(preview);
      button.onclick = () => {
        active = { preview, button };
        preview.style.height = preview.offsetHeight + 'px';
        canvas.replaceChildren(svg);
        dialog.showModal();
        document.documentElement.classList.add('viewing-diagram');
        canvas.focus({ preventScroll: true });
        canvas.scrollTop = 0;
        canvas.scrollLeft = Math.max(0, (canvas.scrollWidth - canvas.clientWidth) / 2);
      };
    } catch {
      if (figure.dataset.render !== String(token)) return;
      figure.observer?.disconnect();
      preview.innerHTML = '<span role="status">图表加载失败，可查看下方源码。</span>';
      fallback.hidden = false;
      fallback.open = true;
      button.hidden = false;
      button.textContent = '重试加载图表';
      button.onclick = async () => {
        button.disabled = true;
        preview.querySelector('span').textContent = '正在加载图表…';
        await draw(figure);
        button.disabled = false;
        if (button.hidden) {
          preview.tabIndex = -1;
          preview.focus({ preventScroll: true });
        } else button.focus({ preventScroll: true });
      };
    }
  };
  let sequence = 0;
  for (const figure of figures) figure.querySelector('details').open = false;
  if (!window.IntersectionObserver) { figures.forEach(draw); return; }
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      observer.unobserve(entry.target);
      draw(entry.target);
    }
  }, { rootMargin: '600px' });
  for (const figure of figures) observer.observe(figure);
  new MutationObserver(() => {
    if (dialog.open) dialog.close();
    for (const figure of figures) if (figure.dataset.render) draw(figure);
  }).observe(document.body, { attributes: true, attributeFilter: ['theme'] });
})();
