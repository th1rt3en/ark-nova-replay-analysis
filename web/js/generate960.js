// The shared board renderer imports the viewer. Keep its replay bootstrap off
// while drawing stand-alone maps.
window.MAP_EDITOR = true;

const row = document.querySelector('#board');
const list = document.querySelector('#maps');
const generate = document.querySelector('#generate');
const status = document.querySelector('.g-status');
const order = ['1a', '2a', '3a', '4a', '5a', '6a', '7a', '8a', '9', '10', '11', '12', '13', '14', 'T1'];
const decoded = new Map();
const standards = new Map();
const drawingBoardEnclosure = { type: 'size-2', x: 4, y: 5, rotation: 0, cells: [[4, 5], [4, 7]], occupied: false };
let activeRequest;

function fitPage() {
  const root = document.documentElement;
  const width = root.clientWidth;
  const scale = width >= 980 ? Math.round(width / 1920 * 10000) / 10000 : 1;
  document.body.style.zoom = scale === 1 ? '' : String(scale);
  root.style.setProperty('--vh1', innerHeight / scale / 100 + 'px');
}
fitPage();
addEventListener('resize', fitPage);

async function get(url, signal) {
  const response = await fetch(url, { signal, cache: 'no-store' });
  if (!response.ok) throw new Error('Could not load the map. Please try again.');
  return response.json();
}

function announce(message, error = false) {
  status.textContent = message;
  status.classList.toggle('g-error', error);
}

function prepareStrip(strip) {
  const [left, , width, height] = strip.getAttribute('viewBox').split(' ').map(Number);
  // Both strip variants have the same 53-unit margin from the slot frames.
  strip.setAttribute('viewBox', `-25 0 401 ${height}`);
  strip.style.overflow = 'visible';
  strip.style.position = 'relative';
  strip.style.zIndex = '1';
  for (const rect of strip.querySelectorAll(':scope > rect')) {
    if (+rect.getAttribute('x') !== left || +rect.getAttribute('width') !== width ||
        +rect.getAttribute('height') !== height) continue;
    rect.setAttribute('x', '-25');
    rect.setAttribute('width', '401');
  }
  return strip;
}

function preload(parts) {
  const urls = new Set(parts.flatMap(part =>
    Array.from(part.querySelectorAll('image[href]'), image => image.getAttribute('href'))));
  return Promise.all(Array.from(urls, url => {
    if (!decoded.has(url)) {
      const image = new Image();
      image.src = url;
      decoded.set(url, image.decode().catch(() => { decoded.delete(url); }));
    }
    return decoded.get(url);
  }));
}

async function init() {
  const [{ S }, { applyIconNames, pieceUrl }, { zooBoard }, { bonusPanel, associationStrip }, icons, names, catalog] = await Promise.all([
    import('./state.js'), import('./icons.js'), import('./board.js'), import('./association.js'),
    get('/icons/icons.json'), get('/icons/names.json'), get('/api/ark960/layout'),
  ]);
  applyIconNames(names);
  S.iconNames = names;
  for (const [id, icon] of Object.entries(icons)) S.iconSizes[id] = icon.size;
  const previewSeat = { name: 'You', color: '#000000' };
  S.replay = { players: [previewSeat], marine_worlds: true, steps: [] };
  const mapNames = new Map(catalog.maps.map(map => [map.id, map.name]));
  const buttons = new Map();
  let colorRequest = 0;

  function applyColor(color) {
    previewSeat.color = color;
    for (const cube of row.querySelectorAll('[data-bcube]')) cube.setAttribute('href', pieceUrl('cubes', color));
  }

  async function updateColor(account) {
    const request = ++colorRequest;
    if (!account) {
      applyColor('#000000');
      return;
    }
    try {
      const { primary } = await get('/api/me/colors');
      if (request === colorRequest && /^#[0-9a-f]{6}$/i.test(primary)) applyColor(primary);
    } catch {
      if (request === colorRequest) applyColor('#000000');
    }
  }
  document.addEventListener('account-changed', event => updateColor(event.detail));
  updateColor(window.arkAccount);

  async function show(id, randomized) {
    activeRequest?.abort();
    const request = new AbortController();
    activeRequest = request;
    generate.setAttribute('aria-disabled', 'true');
    announce(randomized ? 'Generating Ark960 configuration.' : 'Loading standard configuration.');
    try {
      const encoded = encodeURIComponent(id);
      let view;
      if (randomized) {
        const layout = await get('/api/ark960/layout?map=' + encoded, request.signal);
        if (layout.problems?.length) throw new Error('Could not generate a valid layout. Please try again.');
        view = layout.view;
      } else {
        view = standards.get(id) ?? await get('/api/sandbox/map/' + encoded, request.signal);
        standards.set(id, view);
      }

      if (id === '13' && !S.sprites['size-2_empty']) {
        const { sprites } = await get('/enclosures/sprites.json', request.signal);
        S.sprites = sprites;
      }
      const player = { flags: { bonus_used: 0 }, tokens: [], buildings: id === '13' ? [drawingBoardEnclosure] : [], seat: 0 };
      const nextBoard = zooBoard(view, player, 0);
      nextBoard.setAttribute('preserveAspectRatio', 'xMidYMid slice');
      const nextBonus = bonusPanel(view, player, 0);
      const nextStrip = prepareStrip(associationStrip(player, view, 0));
      await preload([nextBonus, nextBoard, nextStrip]);
      if (request.signal.aborted) return;
      for (const cube of nextBonus.querySelectorAll('[data-bcube]')) cube.setAttribute('href', pieceUrl('cubes', previewSeat.color));

      if (row.dataset.map === id) {
        const [bonus, board, strip] = row.children;
        const terrainCount = Number(Boolean(view.image)) + (view.custom_terrain?.length ?? 0);
        const overlays = Array.from(nextBoard.children).slice(terrainCount);
        for (const node of Array.from(board.children).slice(terrainCount)) node.remove();
        board.append(...overlays);
        bonus.replaceWith(nextBonus);
        strip.replaceWith(nextStrip);
      } else {
        row.replaceChildren(nextBonus, nextBoard, nextStrip);
        row.dataset.map = id;
      }
      list.querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed', 'false');
      buttons.get(id).setAttribute('aria-pressed', 'true');
      announce(randomized ? 'Ark960 configuration.' : 'Standard configuration.');
    } catch (error) {
      if (!request.signal.aborted) announce(error.message, true);
    } finally {
      if (activeRequest === request) {
        activeRequest = undefined;
        generate.disabled = !row.dataset.map;
        generate.removeAttribute('aria-disabled');
      }
    }
  }

  for (const id of order) {
    if (!mapNames.has(id)) continue;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'g-map';
    button.setAttribute('aria-pressed', 'false');
    button.textContent = 'Map ' + id + ': ' + mapNames.get(id);
    button.addEventListener('click', () => show(id, false));
    buttons.set(id, button);
    list.append(button);
  }
  generate.addEventListener('click', () => {
    if (!activeRequest && row.dataset.map) show(row.dataset.map, true);
  });
  if (!buttons.size) throw new Error('No Ark960 maps are available.');
  await show(buttons.keys().next().value, false);
}

init().catch(error => announce(error.message, true));
