(() => {
  const frame = document.querySelector('[data-scene-base]');
  if (!frame) return;

  // 北京时间的周一到周日统一映射为 1–7，与访客的系统时区无关。
  const dayMs = 86400000;
  const offset = 8 * 3600000;
  let timer;
  let currentDay;

  function syncScene() {
    clearTimeout(timer);
    if (document.hidden) return;

    const now = Date.now() + offset;
    const day = new Date(now).getUTCDay() || 7;
    timer = setTimeout(syncScene, dayMs - now % dayMs);
    if (day === currentDay) return;

    currentDay = day;
    const image = new Image();
    image.alt = '';
    image.onload = () => {
      if (day === currentDay) frame.replaceChildren(image);
    };
    image.onerror = () => {
      if (day === currentDay) currentDay = undefined;
    };
    image.src = frame.dataset.sceneBase + day + '.webp';
  }

  document.addEventListener('visibilitychange', syncScene);
  window.addEventListener('pageshow', syncScene);
  window.addEventListener('online', syncScene);
  syncScene();
})();
