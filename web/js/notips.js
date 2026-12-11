// [module] No native tooltips on pictures. One rule: a PICTURE never has a tooltip (the text a browser shows after a hover), so the tooltip is removed from
//   - every <img> and every SVG (the boards, tracks, cubes, zoo maps: the `title` attribute and the <title> child elements),
//   - everything inside the conservation project panel and the reputation upgrade marker (PICTURE_ZONES),
//   - any element that holds an image / SVG and has no text of its own (cards, icons).
// Buttons, links, inputs and elements with text keep theirs, except in the move bar (SILENT), where nothing has a tooltip. The code sets no `title` in the move bar or on a picture (removed
// at the source, owner 2026-12-03: these tooltips are unwanted for good); this module is the guard that catches one added later.
const PICTURE_ZONES = '.projpanel, .repupgrade';       // add a selector here to silence a whole area
const SILENT = '.movepill, .draftbox';                             // the move bar and every lightbox (`.draftbox`: draft, Adapt, Perception, ...): no tooltip at all, not even on buttons (owner, 2026-11-30 / 2026-12-07)
const PICTURE = 'img, svg';
const KEEP = new Set(['BUTTON', 'A', 'INPUT', 'SELECT', 'TEXTAREA', 'LABEL']);

const isPicture = (n) => n.matches(PICTURE) || !!n.closest(PICTURE + ', ' + PICTURE_ZONES) || (!!n.querySelector(PICTURE) && !n.textContent.trim());

function strip(root) {
  root.querySelectorAll('svg title').forEach((t) => t.remove());                          // (SVG tooltips are <title> children)
  for (const n of [root, ...root.querySelectorAll('[title]')]) {
    if (n.hasAttribute && n.hasAttribute('title') && (n.closest(SILENT) || (!KEEP.has(n.tagName) && isPicture(n)))) n.removeAttribute('title');
  }
}

// The new and changed elements are stripped at once, in the observer (it runs in the same task as the change, before the browser handles the next mouse move): when it waited
// for the next frame, a mouse move at the start of that frame could still read the `title` of a button just drawn and the browser kept showing that tooltip after the attribute
// was gone, as long as the pointer stayed still (Chrome sends its mouse moves before the frame's callbacks; seen now and then on the action cards of the move bar). The whole page is
// still checked once a frame, for the elements whose rule changed because of what was added inside them (an element that gets a picture).
export function setupNoTips() {
  let queued = false;
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === 'attributes') { if (r.target.isConnected) strip(r.target); }
      else for (const n of r.addedNodes) if (n.nodeType === 1 && n.isConnected) strip(n);
    }
    if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; strip(document.body); }); }
  })
    .observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['title'] });
  strip(document.body);
}
