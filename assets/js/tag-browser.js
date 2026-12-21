(() => {
  const root = document.querySelector("[data-tag-browser]");
  if (!root) return;

  const input = root.querySelector("[data-tag-filter]");
  const empty = root.querySelector("[data-tag-empty]");
  const items = Array.from(root.querySelectorAll("[data-tag-item]"));
  if (!input || items.length === 0) return;

  const normalize = (value) => value.trim().toLowerCase();

  const apply = () => {
    const query = normalize(input.value);
    let visible = 0;
    for (const item of items) {
      const haystack = normalize(item.getAttribute("data-tag-item") || item.textContent || "");
      const matched = !query || haystack.includes(query);
      item.hidden = !matched;
      if (matched) visible += 1;
    }
    if (empty) empty.hidden = visible !== 0;
  };

  input.addEventListener("input", apply);
})();
