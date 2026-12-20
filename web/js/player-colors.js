import { el } from './account.js';

const defaults = { primary: '#b91b1b', secondary: '#1863a5' };
const descriptions = {
  primary: 'You always see your pieces in this color.',
  secondary: 'When both players share the same primary color, this is the color of your pieces for your opponent and any spectators.',
};
const keys = Object.keys(descriptions);

async function colorPreferences(pair) {
  const request = pair ? {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(pair),
  } : { cache: 'no-store' };
  const response = await fetch('/api/me/colors', request);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.message || 'Player color preferences are unavailable.');
  return data;
}

export async function mountPlayerColors(root, { onSaved, onUnavailable } = {}) {
  const feedback = el('p', { className: 'player-colors-status' }, 'Loading player colors…');
  feedback.setAttribute('role', 'status');
  root.replaceChildren(feedback);
  let preferences;
  try {
    preferences = await colorPreferences();
    if (!preferences.palette?.length || preferences.palette.length < 2) throw new Error('The player color palette is unavailable.');
  } catch (error) {
    feedback.textContent = error.message || 'Could not load player colors.';
    const retry = el('button', { type: 'button', className: 'player-colors-button' }, 'Try again');
    retry.onclick = () => mountPlayerColors(root, { onSaved, onUnavailable });
    root.append(retry);
    if (onUnavailable) root.append(el('a', { className: 'color-continue', href: onUnavailable }, 'Go to the Adventure Playground'));
    return;
  }
  const { palette, names } = preferences;
  const usableColor = (saved, defaultColor) => palette.includes(saved) ? saved : palette.includes(defaultColor) ? defaultColor : palette[0];
  const primary = usableColor(preferences.primary, defaults.primary);
  const secondary = usableColor(preferences.secondary, defaults.secondary);
  const pair = { primary, secondary: primary === secondary ? palette.find(color => color !== primary) : secondary };
  const controls = new Map();
  const form = el('form', { className: 'player-color-form' });
  for (const key of keys) {
    const title = key === 'primary' ? 'Primary color' : 'Secondary color';
    const name = el('span', { className: 'color-name' });
    const grid = el('div', { className: 'color-swatches' });
    const inputs = palette.map((color, index) => {
      const label = names?.[index] || color;
      const input = el('input', { type: 'radio', name: key, value: color, checked: pair[key] === color });
      input.setAttribute('aria-label', label);
      const face = el('span', { className: 'color-swatch-face' });
      face.style.setProperty('--swatch', color);
      grid.append(el('label', { className: 'color-swatch', title: label }, input, face));
      return input;
    });
    controls.set(key, { name, inputs });
    form.append(el('fieldset', { className: 'player-color-group' },
      el('legend', { className: 'color-visually-hidden' }, title),
      el('div', { className: 'color-label' }, el('strong', {}, title), name),
      el('p', { className: 'color-hint' }, descriptions[key]), grid));
  }
  const submit = el('button', {
    type: 'submit',
    ...(onSaved ? { id: 'createbtn', className: 'go' } : { className: 'player-colors-button' }),
  }, onSaved ? 'Go to the Adventure Playground' : 'Save player colors');
  let saving = false;
  const sync = () => {
    keys.forEach((key, index) => {
      const { name, inputs } = controls.get(key);
      name.textContent = names?.[palette.indexOf(pair[key])] || pair[key];
      const other = pair[keys[1 - index]];
      inputs.forEach(input => { input.disabled = saving || input.value === other; });
    });
    submit.disabled = saving;
  };
  form.addEventListener('change', event => {
    pair[event.target.name] = event.target.value;
    feedback.textContent = '';
    sync();
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (saving) return;
    saving = true;
    feedback.textContent = 'Saving player colors…';
    sync();
    try {
      await colorPreferences(pair);
      if (onSaved) onSaved();
      else feedback.textContent = 'Player colors saved.';
    } catch (error) {
      feedback.textContent = error.message || 'Could not save player colors. Try again.';
    } finally {
      saving = false;
      sync();
    }
  });
  feedback.textContent = '';
  form.append(el('div', { className: 'color-actions' }, submit), feedback);
  root.replaceChildren(form);
  sync();
}
