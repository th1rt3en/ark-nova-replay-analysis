import { bindSoundControls, fadeOutThen } from './library_audio.js?v=20261121c';
import { hideTooltip } from './tooltip.js?v=20261121c';

const rooms = {
  hall: {
    href: '/science-library',
    load: () => import('./library.js?v=snd1'),
  },
  tiles: {
    href: '/science-library/tiles/',
    load: () => import('./library_tiles.js?v=20261128e'),
  },
  cards: {
    href: '/science-library/cards/',
    load: () => import('./library_cards.js?v=20261121d'),
  },
  actions: {
    href: '/science-library/actions/',
    load: () => import('./library_actions.js?v=20261121d'),
  },
  maps: {
    href: '/science-library/maps/',
    load: () => import('./library_maps.js?v=20261128a'),
  },
};

function roomFor(url) {
  if (url.origin !== location.origin) return null;
  const path = url.pathname.replace(/\/$|\/index\.html$/, '');
  if (path === '/science-library.html') return 'hall';
  return Object.keys(rooms).find((room) => rooms[room].href.replace(/\/$/, '') === path);
}

let view = document.querySelector('[data-library-view]');
let stylesheets = [...document.querySelectorAll('[data-library-style]')];
let current = document.body.dataset.libraryRoom;
let active;
let navigation;

const styles = new Map(stylesheets.map((link) => [link.href, Promise.resolve(link)]));

function prepareStyle(href) {
  if (!styles.has(href)) {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = href;
    link.media = 'not all';
    styles.set(href, new Promise((resolve, reject) => {
      link.onload = () => resolve(link);
      link.onerror = () => {
        link.remove();
        styles.delete(href);
        reject(new Error('Could not load the Science Library room stylesheet'));
      };
      document.head.append(link);
    }));
  }
  return styles.get(href);
}

async function prepareRoom(room, signal) {
  const entry = rooms[room];
  const response = await fetch(entry.href, { signal });
  if (!response.ok) throw new Error('Could not load the Science Library room');
  const page = new DOMParser().parseFromString(await response.text(), 'text/html');
  const template = page.querySelector('[data-library-view]');
  const roomStyles = [...page.querySelectorAll('[data-library-style]')];
  if (!template || !roomStyles.length || page.body.dataset.libraryRoom !== room) {
    throw new Error('The Science Library room has no scene');
  }
  const [scene, links] = await Promise.all([
    entry.load(),
    Promise.all(roomStyles.map((style) => prepareStyle(new URL(style.getAttribute('href'), response.url).href))),
  ]);
  return { scene, links, template, title: page.title, bodyClass: page.body.className };
}

function mount(scene) {
  const controller = new AbortController();
  const { signal } = controller;
  bindSoundControls(view, signal);
  try {
    const room = current;
    const actions = scene.mount(view, {
      signal,
      navigate,
      ready: () => document.body.classList.add('ready'),
      replaceHash(hash) {
        const url = new URL(location.href);
        if (signal.aborted || roomFor(url) !== room) return;
        url.hash = hash;
        if (url.href !== location.href) history.replaceState(history.state, '', url);
      },
    });
    return { controller, ...actions };
  } catch (error) {
    controller.abort();
    throw error;
  }
}

function showRoom(room, prepared) {
  hideTooltip();
  active.controller.abort();
  for (const link of stylesheets) if (!prepared.links.includes(link)) link.media = 'not all';
  stylesheets = prepared.links;
  for (const link of stylesheets) link.media = '';
  document.body.className = prepared.bodyClass;
  document.body.dataset.libraryRoom = room;
  document.title = prepared.title;
  const next = document.importNode(prepared.template, true);
  view.replaceWith(next);
  view = next;
  current = room;
  active = mount(prepared.scene);
  const landmark = view.matches('main') ? view : view.querySelector('main');
  // Focus moves here only so keyboard users land in the new room; the box itself needs no ring.
  landmark.style.outline = 'none';
  landmark.focus({ preventScroll: true });
}

async function navigate(href, beforeLeave, fromHistory = false) {
  if (!fromHistory && navigation) return;
  navigation?.abort();
  const pending = new AbortController();
  const { signal } = pending;
  navigation = pending;
  const url = new URL(href, location.href);
  const room = roomFor(url);
  try {
    if (room === current) return;
    const leave = beforeLeave || active.beforeLeave;
    if (!room) {
      await leave?.(signal, !fromHistory);
      if (signal.aborted) return;
      await new Promise((resolve) => fadeOutThen(resolve, signal));
      if (!signal.aborted) location.assign(url);
      return;
    }
    const [prepared] = await Promise.all([prepareRoom(room, signal), leave?.(signal, !fromHistory)]);
    if (signal.aborted) return;
    if (!fromHistory) history.pushState(null, '', url);
    showRoom(room, prepared);
  } catch (error) {
    if (signal.aborted) return;
    pending.abort();
    console.error(error);
    if (fromHistory || url.href === location.href) location.reload();
    else location.assign(url);
  } finally {
    if (navigation === pending) navigation = null;
  }
}

active = mount(await rooms[current].load());

// No link preview: the browser shows the address of an <a href> in a box at the bottom of the window while the pointer is over it. Every link of the
// library (the back signs of the rooms, the paw prints back to the park, also the hall's, which library.js adds later) keeps its address in data-href
// instead, stays a tab stop with role="link", and the shell follows it: a click or Enter goes there in the same tab (sound fading out, rooms swapped
// in place), a Ctrl/Cmd click or a middle click opens a new tab. (A link without href has no right-click "open in new tab": the price of hiding it.)
function hideAddress(link) {
  if (!link.hasAttribute('href')) return;
  link.dataset.href = link.getAttribute('href');
  link.removeAttribute('href');
  if (!link.hasAttribute('role')) link.setAttribute('role', 'link');
  if (!link.hasAttribute('tabindex')) link.setAttribute('tabindex', '0');
}
function hideAddresses(root) {
  if (root.matches?.('a[href]')) hideAddress(root);
  root.querySelectorAll?.('a[href]').forEach(hideAddress);
}
hideAddresses(document.body);
new MutationObserver((records) => { for (const r of records) r.addedNodes.forEach((node) => { if (node.nodeType === 1) hideAddresses(node); }); })
  .observe(document.body, { childList: true, subtree: true });
const follow = (link, newTab) => {
  const url = new URL(link.dataset.href, location.href);
  if (newTab) { window.open(url, '_blank', 'noopener'); return; }
  navigate(url.href);
};
document.addEventListener('click', (event) => {
  const link = event.target.closest('[data-href]');
  if (!link || event.defaultPrevented || event.button) return;
  event.preventDefault();
  follow(link, event.ctrlKey || event.metaKey || event.shiftKey);
});
document.addEventListener('auxclick', (event) => {
  const link = event.target.closest('[data-href]');
  if (!link || event.button !== 1) return;
  event.preventDefault();
  follow(link, true);
});
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Enter' || event.defaultPrevented || event.repeat) return;
  const link = event.target.closest?.('[data-href]');
  if (!link) return;
  event.preventDefault();
  follow(link, event.ctrlKey || event.metaKey);
});
window.addEventListener('popstate', () => navigate(location.href, null, true));
window.addEventListener('pageshow', (event) => { if (event.persisted) active.restore?.(); });
