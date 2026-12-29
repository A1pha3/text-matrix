(() => {
  // 主题控制菜单开合。同步遮罩点击及键盘操作后的无障碍状态。
  const toggle = document.getElementById('menu-toggle-mobile');
  const isOpen = () => toggle?.classList.contains('active');
  if (toggle) {
    const menu = document.getElementById('menu-mobile');
    // 普通展开式导航。离开导航时立即关闭遮罩，保持原生 Tab 顺序。
    document.addEventListener('focusin', event => {
      if (isOpen() && event.target !== toggle && !menu.contains(event.target)) toggle.click();
    });
    document.getElementById('mask')?.addEventListener('click', () => {
      if (isOpen()) toggle.focus();
    }, true);
    new MutationObserver(() => {
      toggle.setAttribute('aria-expanded', String(isOpen()));
    }).observe(toggle, { attributes: true, attributeFilter: ['class'] });
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape' || !isOpen()) return;
      toggle.click();
      toggle.focus();
    });
    window.matchMedia('(min-width: 681px)').addEventListener('change', (event) => {
      if (event.matches && isOpen()) {
        toggle.click();
        document.querySelector('#header-desktop .header-brand')?.focus();
      }
    });
  }

  const isEditable = (el) => {
    if (!el || !el.tagName) return false;
    const tag = el.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
  };

  const searchInput = () => document.querySelector(".pagefind-ui__search-input, .portal-search input");

  const searchHref = () => {
    const link = document.querySelector("a.search-entry, a.pagefind-search-link");
    return link ? link.getAttribute("href") : "/search/";
  };

  const goSearch = () => {
    try {
      sessionStorage.setItem("tm-focus-search", "1");
    } catch (err) {
      /* 隐私模式等场景忽略 */
    }
    window.location.href = searchHref();
  };

  document.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || e.altKey || e.isComposing || e.target.closest?.("dialog[open]")) return;
    const withCmd = (e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K");
    const slash = e.key === "/" && !e.metaKey && !e.ctrlKey;
    if (!withCmd && !slash) return;
    if (isEditable(e.target)) return;

    if (isOpen()) toggle.click();
    const input = searchInput();
    if (input) {
      e.preventDefault();
      input.focus();
      if (input.select) input.select();
      return;
    }
    e.preventDefault();
    goSearch();
  });

  // 从快捷键跳转到搜索页后，等 Pagefind 渲染完输入框再聚焦
  try {
    if (sessionStorage.getItem("tm-focus-search") === "1") {
      sessionStorage.removeItem("tm-focus-search");
      let tries = 0;
      const timer = setInterval(() => {
        const input = searchInput();
        tries += 1;
        if (input) {
          input.focus();
          clearInterval(timer);
        } else if (tries > 50) {
          clearInterval(timer);
        }
      }, 80);
    }
  } catch (err) {
    /* 忽略 */
  }
})();
