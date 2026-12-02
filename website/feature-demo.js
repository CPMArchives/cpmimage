// Actual released-application captures; honor motion preferences and allow pausing.
(() => {
  const image = document.getElementById('workbench-feature-image');
  const toggle = document.getElementById('workbench-feature-toggle');
  if (!image || !toggle) return;
  const poster = image.getAttribute('src');
  const animation = image.dataset.animation;
  const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
  let paused = preference.matches;
  const update = () => {
    image.src = paused ? poster : animation;
    toggle.textContent = paused ? 'Play animation' : 'Pause animation';
  };
  toggle.hidden = false;
  toggle.addEventListener('click', () => { paused = !paused; update(); });
  preference.addEventListener('change', event => { paused = event.matches; update(); });
  update();
})();
