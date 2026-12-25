// [module] The pages in the look of the Adventure Playground (css/playground.css + css/pg-pages.css: the tournaments, the terms, the page after Google sign-in): the page is drawn for a
// window 1920 px wide and zoomed to the window from 980 px on, as the playground does; `--vh1` is one hundredth of the window's height in the page's own pixels.
function fit() {
  const width = document.documentElement.clientWidth;
  const scale = width >= 980 ? Math.round(width / 1920 * 10000) / 10000 : 1;
  document.body.style.zoom = scale === 1 ? '' : String(scale);
  document.documentElement.style.setProperty('--vh1', innerHeight / scale / 100 + 'px');
}
fit();
addEventListener('resize', fit);
