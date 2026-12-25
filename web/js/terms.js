// [module] Terms and privacy (web/terms.html): the index at the left shows one topic at a time at the right (a window from 981 px on); on a phone, or without this script, all of them stand
// one below the other. The address names the topic (/terms.html#pictures), so a link can point to it.
const box = document.getElementById('terms');
const tabs = [...box.querySelectorAll('[role=tab]')], panels = tabs.map((t) => document.getElementById(t.getAttribute('aria-controls')));
const wide = matchMedia('(min-width: 981px)');
let at = 0;
function show(i, focus) {
  at = i;
  box.classList.toggle('on', wide.matches);
  panels.forEach((p, k) => {
    p.hidden = wide.matches && k !== i;
    if (wide.matches) { p.setAttribute('role', 'tabpanel'); p.setAttribute('aria-labelledby', tabs[k].id); } else { p.removeAttribute('role'); p.removeAttribute('aria-labelledby'); }
  });
  tabs.forEach((t, k) => { t.setAttribute('aria-selected', String(k === i)); t.tabIndex = k === i ? 0 : -1; });
  if (focus) tabs[i].focus();
}
const fromHash = () => Math.max(0, panels.findIndex((p) => '#' + p.id === location.hash));
tabs.forEach((t, i) => {
  t.onclick = () => { show(i); history.replaceState(null, '', '#' + panels[i].id); };
  t.onkeydown = (e) => {
    const to = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault(); show((to + tabs.length) % tabs.length, true);
  };
});
wide.addEventListener('change', () => show(at));
addEventListener('hashchange', () => show(fromHash()));
show(fromHash());
