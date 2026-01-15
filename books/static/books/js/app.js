// Thème clair/sombre + rendu étoiles
(() => {
  const root = document.documentElement;
  const btn = document.getElementById('themeToggle');

  function setTheme(theme){
    root.setAttribute('data-theme', theme);
    localStorage.setItem('sl_theme', theme);
    if (btn){
      const icon = btn.querySelector('.theme-icon');
      if (icon) icon.textContent = theme === 'dark' ? '☀️' : '🌙';
    }
  }

  const saved = localStorage.getItem('sl_theme');
  if (saved === 'dark' || saved === 'light') setTheme(saved);

  if (btn){
    btn.addEventListener('click', () => {
      const current = root.getAttribute('data-theme') || 'light';
      setTheme(current === 'dark' ? 'light' : 'dark');
    });
  }

  function renderStars(el){
    const raw = el.getAttribute('data-rating');
    const rating = raw ? Number(raw) : NaN;
    if (!Number.isFinite(rating)) {
      el.innerHTML = '☆☆☆☆☆';
      return;
    }
    const rounded = Math.max(0, Math.min(5, rating));
    const full = Math.floor(rounded);
    const half = (rounded - full) >= 0.5 ? 1 : 0;
    const empty = 5 - full - half;

    let out = '';
    out += '★'.repeat(full);
    out += half ? '⯨' : '';
    out += '☆'.repeat(empty);
    el.innerHTML = out;
    el.title = `${rounded.toFixed(1)} / 5`;
  }

  document.querySelectorAll('.stars').forEach(renderStars);
})();
