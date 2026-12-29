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
// A missing or slow catalog must never turn a full-text match into an error.
async function loadCatalog(path) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 3000);
  try {
    const response = await request(path + 'catalog.json', { signal: controller.signal });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

const normalize = text => text.normalize('NFKC').toLowerCase().trim().replace(/\s+/g, ' ');
function rank(results, catalog, term) {
  const query = normalize(term);
  if (!catalog || !query) return results;
  const word = /[a-z0-9_+#]/;
  const tiers = [[], [], [], [], [], [], []];
  function tier(meta) {
    if (!Array.isArray(meta) || typeof meta[0] !== 'string') return 6;
    const title = normalize(meta[0]);
    if (title === query) return 0;
    const tagged = normalize(String(meta[1])).split(/,\s*/).includes(query);
    for (let i = title.indexOf(query); i >= 0; i = title.indexOf(query, i + 1)) {
      if (word.test(query[0]) && word.test(title.charAt(i - 1))) continue;
      if (word.test(query.slice(-1)) && word.test(title.charAt(i + query.length))) continue;
      if (query === 'c' && title.charAt(i - 1) === '.') continue;
      if (i === 0) return 1;
      return tagged ? 2 : 3;
    }
    if (tagged) return 4;
    return title.includes(query) ? 5 : 6;
  }
  // Preserve Pagefind relevance within each tier, then paginate once.
  for (const result of results) tiers[tier(catalog[result.id])].push(result);
  return tiers.flat();
}
// Chinese word segmentation can omit a literal title match. Pagefind's null
// search returns handles only, without fetching every article's fragment.
let allPages;
async function completeTitles(hits, catalog, term) {
  const query = normalize(term);
  if (!catalog || query.length < 2 || !/[\u3400-\u9fff]/.test(query)) return hits;
  const missing = new Set(Object.keys(catalog).filter(id => {
    const title = catalog[id]?.[0];
    return typeof title === 'string' && normalize(title).includes(query);
  }));
  for (const item of hits) missing.delete(item.id);
  if (!missing.size) return hits;
  if (!allPages) allPages = (await engine.search(null)).results;
  return hits.concat(allPages.filter(item => missing.has(item.id)));
}
let catalog;
let engine;
let results;
let current;
self.onmessage = async ({ data: { id, path, term, start, limit } }) => {
  current = id;
  try {
    if (!engine) {
      catalog = loadCatalog(path);
      engine = await import(path + 'pagefind.js');
      await engine.options({ basePath: path, language: 'zh-cn', excerptLength: 24 });
    }
    if (!start) {
      const query = term.replace(/(^|[^a-z0-9_.])c(\+\+|#)?(?![a-z0-9_+#])/gi,
        (_, prefix, suffix) => prefix + (suffix === '#' ? 'tmtermcsharp' : suffix ? 'tmtermcplusplus' : 'tmtermclangonly'));
      // Include terminology used by the articles without dropping literal matches.
      const alias = new Map([['网页抓取', '爬虫'], ['网页爬取', '爬虫'], ['web scraping', '爬虫']]).get(normalize(term));
      const [found, metadata, extra] = await Promise.all([engine.search(query), catalog, alias && engine.search(alias)]);
      if (id !== current) return;
      const hits = await completeTitles(found.results, metadata, term);
      if (id !== current) return;
      if (extra) {
        const related = rank(extra.results, metadata, alias);
        const combined = new Map([...related, ...hits].map(item => [item.id, item]));
        results = rank([...combined.values()], metadata, term);
      } else results = rank(hits, metadata, term);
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
    self.postMessage({ id, entries, total: results.length, partial: entries.length < batch.length });
  } catch {
    self.postMessage({ id, failed: true });
  }
};
