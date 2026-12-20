// A classic script that puts the page's zoom on <body> before js/main.js has loaded, so the "Loading ..." chip is drawn at its final size and does not jump when layout.js `fitScale` runs
// (it sets the same value: the window's width / 1920 from 900 px on; keep the two the same). It runs by itself on pages whose chip is visible from the start (the replay, the fork);
// play.html and reconstruction.html call `window.preScale()` when they show the chip (their lobby is not zoomed).
(function () {
  function preScale() {
    var w = document.documentElement.clientWidth;
    if (document.body && w >= 900) document.body.style.zoom = String(w / 1920);
  }
  window.preScale = preScale;
  var chip = document.getElementById('loading');
  if (chip && !chip.hidden) preScale();
})();
