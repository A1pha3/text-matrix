(() => {
  const isEditable = (el) => {
    if (!el || !el.tagName) return false;
    const tag = el.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
  };

  const searchInput = () => document.querySelector(".pagefind-ui__search-input");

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
    if (e.defaultPrevented || e.altKey) return;
    const withCmd = (e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K");
    const slash = e.key === "/" && !e.metaKey && !e.ctrlKey;
    if (!withCmd && !slash) return;
    if (isEditable(e.target)) return;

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
