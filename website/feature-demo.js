// Match the feature tour to the selected page theme; honor motion preferences and allow pausing.
(() => {
  const image = document.getElementById('workbench-feature-image');
  const toggle = document.getElementById('workbench-feature-toggle');
  if (!image || !toggle) return;

  const posters = {
    dark: image.dataset.darkPoster,
    light: image.dataset.lightPoster
  };
  const animations = {
    dark: image.dataset.darkAnimation,
    light: image.dataset.lightAnimation
  };
  const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
  let paused = preference.matches;
  const theme = () => document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';

  const update = () => {
    const selectedTheme = theme();
    image.src = paused ? posters[selectedTheme] : animations[selectedTheme];
    toggle.textContent = paused ? 'Play animation' : 'Pause animation';
  };

  toggle.hidden = false;
  toggle.addEventListener('click', () => { paused = !paused; update(); });
  preference.addEventListener('change', event => { paused = event.matches; update(); });
  new MutationObserver(update).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['data-theme']
  });
  update();
})();
