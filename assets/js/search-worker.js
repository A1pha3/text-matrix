// Pagefind can return an empty set after a failed index request. Observe only
// this worker's requests, and discard its cached chunks on a failed search.
const request = self.fetch.bind(self);
self.fetch = async (...args) => {
  try {
    const response = await request(...args);
    if (!response.ok) throw new Error(String(response.status));
    return response;
  } catch (error) {
    if (!String(args[0]).endsWith('.pf_fragment')) self.postMessage({ failed: true });
    throw error;
  }
};
// Pagefind starts asynchronous initialization without returning its promise.
self.addEventListener('unhandledrejection', event => {
  event.preventDefault();
  self.postMessage({ failed: true });
});
let engine;
let results;
let current;
self.onmessage = async ({ data: { id, path, term, start, limit } }) => {
  current = id;
  try {
    if (!engine) {
      engine = await import(path + 'pagefind.js');
      await engine.options({ basePath: path, language: 'zh-cn', excerptLength: 24 });
    }
    if (!start) {
      const query = term.replace(/(^|[^a-z0-9_.])c(\+\+|#)?(?![a-z0-9_+#])/gi,
        (_, prefix, suffix) => prefix + (suffix === '#' ? 'tmtermcsharp' : suffix ? 'tmtermcplusplus' : 'tmtermclangonly'));
      const found = await engine.search(query);
      if (id !== current) return;
      results = found.results;
    }
    const batch = await Promise.allSettled(results.slice(start, limit).map(item => item.data()));
    if (id !== current) return;
    const entries = [];
    for (const item of batch) {
      if (item.status !== 'fulfilled') continue;
      const { url, meta, excerpt, sub_results } = item.value;
      const chapters = (sub_results || []).filter(part => part.anchor?.id && part.anchor.element !== 'h1')
        .sort((a, b) => b.locations.length - a.locations.length)
        .map(part => ({ title: part.anchor.text, url: part.url }));
      entries.push({ url, title: meta.title, description: meta.description, date: meta.date?.slice(0, 10),
        category: meta.category, excerpt, chapters });
    }
    // Prefer exact title matches within each batch, preserving the order of
    // earlier pages when the reader loads more.
    const exact = entry => {
      const title = (entry.title || '').toLowerCase();
      if (term.toLowerCase() === 'c') return /(^|[^a-z0-9_.])c(?![a-z0-9_+#])/.test(title);
      return title.includes(term.toLowerCase());
    };
    for (let i = 0; i < entries.length; i += 8) {
      const group = entries.slice(i, i + 8).sort((a, b) => Number(exact(b)) - Number(exact(a)));
      entries.splice(i, group.length, ...group);
    }
    self.postMessage({ id, entries, total: results.length, partial: entries.length < batch.length });
  } catch {
    self.postMessage({ id, failed: true });
  }
};
