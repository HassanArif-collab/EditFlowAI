/**
 * tests/color-picker.test.js
 *
 * Verifies the extension-wide Pro HSV Color Picker, Dominant Frame Palette
 * extraction, and Persistent Color Storer (Saved / Recent / Brand Groups).
 */
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { createBrowserEnvironment, MockDOMEvent } = require('./e2e/harness');
const { loadEsm } = require('./_load-esm');

const PICKER_PATH = path.resolve(__dirname, '..', 'cep-panel', 'client', 'src', 'color-picker.js');

function loadPicker({ apiGetImpl, apiPostImpl, apiDeleteImpl } = {}) {
  const env = createBrowserEnvironment();
  const cp = loadEsm(PICKER_PATH, {
    window: env.window,
    document: env.document,
    localStorage: env.localStorage,
    navigator: {},
    apiGet: apiGetImpl || (async () => ({ swatches: [], groups: ['Saved'] })),
    apiPost: apiPostImpl || (async (_url, body) => ({
      swatch: { id: 'sw_test1', hex: body.hex, name: body.name || '', group: body.group || 'Saved' },
      swatches: [{ id: 'sw_test1', hex: body.hex, name: body.name || '', group: body.group || 'Saved' }],
      groups: ['Saved', body.group || 'Saved'].filter((v, i, a) => a.indexOf(v) === i),
    })),
    apiDelete: apiDeleteImpl || (async () => ({ deleted: 'sw_test1', swatches: [], groups: ['Saved'] })),
  });
  return { env, cp };
}

test('Color math: parseColor handles HEX, shorthand, RGB, RGBA, and HSL accurately', () => {
  const { cp } = loadPicker();
  assert.equal(cp.parseColor('#FFEA00'), '#ffea00');
  assert.equal(cp.parseColor('0c2340'), '#0c2340');
  assert.equal(cp.parseColor('#fff'), '#ffffff');
  assert.equal(cp.parseColor('#3b82f680'), '#3b82f6');
  assert.equal(cp.parseColor('rgb(12, 35, 64)'), '#0c2340');
  assert.equal(cp.parseColor('rgba(229, 185, 75, 0.85)'), '#e5b94b');
  assert.equal(cp.parseColor('hsl(120, 100%, 50%)'), '#00ff00');
  assert.equal(cp.parseColor('hsl(240, 100%, 50%)'), '#0000ff');
  assert.equal(cp.parseColor('not-a-color', '#123456'), '#123456');
});

test('Color math: HEX <-> RGB <-> HSV round-trips accurately', () => {
  const { cp } = loadPicker();
  for (const hex of ['#ff0000', '#00ff00', '#0000ff', '#ffea00', '#0c2340', '#e5b94b', '#ffffff', '#000000']) {
    const hsv = cp.hexToHsv(hex);
    const back = cp.hsvToHex(hsv.h, hsv.s, hsv.v);
    const a = cp.hexToRgb(hex);
    const b = cp.hexToRgb(back);
    assert.ok(Math.abs(a.r - b.r) <= 4 && Math.abs(a.g - b.g) <= 4 && Math.abs(a.b - b.b) <= 4,
      `Round-trip drift too large for ${hex} -> ${JSON.stringify(hsv)} -> ${back}`);
  }
});

test('Frame palette extraction clusters dominant distinct colors from canvas pixels', () => {
  const { cp } = loadPicker();
  // Create a mock 20x20 canvas with navy top half (#0c2340) and gold bottom half (#e5b94b)
  const w = 20, h = 20;
  const data = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const isGold = y >= 10;
      data[i] = isGold ? 229 : 12;
      data[i + 1] = isGold ? 185 : 35;
      data[i + 2] = isGold ? 75 : 64;
      data[i + 3] = 255;
    }
  }
  const fakeCanvas = {
    width: w,
    height: h,
    getContext: () => ({ getImageData: () => ({ data }) }),
  };
  const extracted = cp.extractDominantColorsFromCanvas(fakeCanvas, 6);
  assert.equal(extracted.length, 2);
  assert.ok(extracted.includes('#e5b94b'), `Expected gold #e5b94b in ${extracted}`);
  assert.ok(extracted.includes('#0c2340'), `Expected navy #0c2340 in ${extracted}`);
});

test('Persistent Color Storer saves, deduplicates, deletes swatches and records recent colors', async () => {
  let savedPayloads = [];
  let deletedIds = [];
  const { cp, env } = loadPicker({
    apiPostImpl: async (_url, body) => {
      savedPayloads.push(body);
      return {
        swatch: { id: 'sw_gold', hex: body.hex, name: body.name, group: body.group },
        swatches: [{ id: 'sw_gold', hex: body.hex, name: body.name, group: body.group }],
        groups: ['Saved', body.group],
      };
    },
    apiDeleteImpl: async (url) => {
      deletedIds.push(url);
      return { deleted: 'sw_gold', swatches: [], groups: ['Saved'] };
    },
  });

  const saved = await cp.saveSwatch('#E5B94B', 'Jamia Gold', 'Jamia Masjid');
  assert.equal(saved.hex, '#e5b94b');
  assert.equal(savedPayloads.length, 1);
  assert.equal(savedPayloads[0].group, 'Jamia Masjid');
  const cached = JSON.parse(env.localStorage.getItem('editflow.colors.swatches.v1'));
  assert.equal(cached[0].name, 'Jamia Gold');

  cp.recordRecentColor('#0c2340');
  cp.recordRecentColor('#ffea00');
  cp.recordRecentColor('#0c2340'); // moves to front, deduplicates
  const recent = JSON.parse(env.localStorage.getItem('editflow.colors.recent.v1'));
  assert.deepEqual(recent, ['#0c2340', '#ffea00']);

  await cp.deleteSwatch('sw_gold');
  assert.equal(deletedIds.length, 1);
  const afterDel = JSON.parse(env.localStorage.getItem('editflow.colors.swatches.v1'));
  assert.equal(afterDel.length, 0);
});

test('Pro Color Picker popover opens, renders HSV field + Hue bar + 4 tabs, and updates on hex/swatch interaction', () => {
  const { cp, env } = loadPicker();
  const anchor = env.document.createElement('button');
  anchor.getBoundingClientRect = () => ({ left: 20, top: 80, bottom: 104, right: 44, width: 24, height: 24 });
  const box = env.document.createElement('div');
  box.className = 'cc-picker hidden';
  env.document.body.appendChild(anchor);
  env.document.body.appendChild(box);

  let latest = null;
  cp.openColorPicker({
    anchor,
    box,
    value: '#e5b94b',
    onChange: (hex) => { latest = hex; },
    onCommit: (hex) => { latest = hex; },
  });

  assert.equal(cp.isColorPickerOpen(), true);
  assert.ok(!box.classList.contains('hidden'));
  assert.ok(box.querySelector('.ef-cp-sv'), '2D Saturation × Brightness field present');
  assert.ok(box.querySelector('.ef-cp-hue'), '360° Hue bar present');
  assert.ok(box.querySelector('.ef-cp-hex-in'), 'HEX input present');
  assert.equal(box.querySelectorAll('.ef-cp-tab').length, 4, 'Saved / Recent / Frame / Palettes tabs');

  // External sync updates picker without firing loop
  cp.syncColorPickerValue('#22c55e');
  assert.equal(box.querySelector('.ef-cp-hex-in').value, '#22C55E');

  // Clicking close hides popover
  cp.closeColorPicker(false);
  assert.equal(cp.isColorPickerOpen(), false);
  assert.ok(box.classList.contains('hidden'));
});
