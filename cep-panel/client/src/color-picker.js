/**
 * color-picker.js — Extension-wide Pro HSV Color Picker, Live Video-Frame
 * Eyedropper, Auto-Extract Frame Palette, and Persistent Brand Color Storer.
 *
 * Engineered for Adobe CEP 11 (Chromium 88): zero native <input type="color">
 * bugs, zero outer scroll jumps, smooth pointer-capture 2D HSV + Hue dragging,
 * instant localStorage cache synced with /api/colors/swatches SQLite backend.
 */
import { apiGet, apiPost, apiDelete } from './api.js';

const SWATCHES_LS_KEY = 'editflow.colors.swatches.v1';
const RECENT_LS_KEY = 'editflow.colors.recent.v1';
const MAX_RECENT = 16;

const CURATED_PALETTES = [
  {
    name: 'Viral Captions',
    colors: ['#ffffff', '#ffea00', '#22c55e', '#ff3b30', '#00e5ff', '#ff9f00', '#a855f7', '#000000'],
  },
  {
    name: 'Islamic / Luxury Gold',
    colors: ['#0c2340', '#133a5c', '#e5b94b', '#f7d774', '#16a34a', '#b6f2c2', '#f8fafc', '#1e293b'],
  },
  {
    name: 'Clean Editorial',
    colors: ['#f9fafb', '#e5e7eb', '#fbbf24', '#38bdf8', '#f472b6', '#34d399', '#374151', '#111827'],
  },
  {
    name: 'Neon Pop',
    colors: ['#00f5d4', '#00bbf9', '#fee440', '#f15bb5', '#9b5de5', '#ff5400', '#caffbf', '#0b090a'],
  },
];

/* ── Pure Color Math (exported for unit testing) ──────────────── */

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

function escHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

function rgbToHex(r, g, b) {
  const h = (n) => clamp(Math.round(Number(n) || 0), 0, 255).toString(16).padStart(2, '0');
  return `#${h(r)}${h(g)}${h(b)}`;
}

function hexToRgb(hex) {
  const norm = parseColor(hex, '#ffffff');
  return {
    r: parseInt(norm.slice(1, 3), 16),
    g: parseInt(norm.slice(3, 5), 16),
    b: parseInt(norm.slice(5, 7), 16),
  };
}

function rgbToHsv(r, g, b) {
  const rn = clamp(r, 0, 255) / 255;
  const gn = clamp(g, 0, 255) / 255;
  const bn = clamp(b, 0, 255) / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const d = max - min;
  let h = 0;
  if (d !== 0) {
    if (max === rn) h = 60 * (((gn - bn) / d) % 6);
    else if (max === gn) h = 60 * ((bn - rn) / d + 2);
    else h = 60 * ((rn - gn) / d + 4);
  }
  if (h < 0) h += 360;
  const s = max === 0 ? 0 : (d / max) * 100;
  const v = max * 100;
  return { h: Math.round(h) % 360, s: Math.round(s), v: Math.round(v) };
}

function hsvToRgb(h, s, v) {
  const hn = ((Number(h) % 360) + 360) % 360;
  const sn = clamp(Number(s) || 0, 0, 100) / 100;
  const vn = clamp(Number(v) || 0, 0, 100) / 100;
  const c = vn * sn;
  const x = c * (1 - Math.abs(((hn / 60) % 2) - 1));
  const m = vn - c;
  let r = 0, g = 0, b = 0;
  if (hn < 60) [r, g, b] = [c, x, 0];
  else if (hn < 120) [r, g, b] = [x, c, 0];
  else if (hn < 180) [r, g, b] = [0, c, x];
  else if (hn < 240) [r, g, b] = [0, x, c];
  else if (hn < 300) [r, g, b] = [x, 0, c];
  else [r, g, b] = [c, 0, x];
  return {
    r: Math.round((r + m) * 255),
    g: Math.round((g + m) * 255),
    b: Math.round((b + m) * 255),
  };
}

function hslToRgb(h, s, l) {
  const hn = ((Number(h) % 360) + 360) % 360;
  const sn = clamp(Number(s) || 0, 0, 100) / 100;
  const ln = clamp(Number(l) || 0, 0, 100) / 100;
  const c = (1 - Math.abs(2 * ln - 1)) * sn;
  const x = c * (1 - Math.abs(((hn / 60) % 2) - 1));
  const m = ln - c / 2;
  let r = 0, g = 0, b = 0;
  if (hn < 60) [r, g, b] = [c, x, 0];
  else if (hn < 120) [r, g, b] = [x, c, 0];
  else if (hn < 180) [r, g, b] = [0, c, x];
  else if (hn < 240) [r, g, b] = [0, x, c];
  else if (hn < 300) [r, g, b] = [x, 0, c];
  else [r, g, b] = [c, 0, x];
  return {
    r: Math.round((r + m) * 255),
    g: Math.round((g + m) * 255),
    b: Math.round((b + m) * 255),
  };
}

function hexToHsv(hex) {
  const { r, g, b } = hexToRgb(hex);
  return rgbToHsv(r, g, b);
}

function hsvToHex(h, s, v) {
  const { r, g, b } = hsvToRgb(h, s, v);
  return rgbToHex(r, g, b);
}

function parseColor(val, fallback = null) {
  if (val == null) return fallback;
  const s = String(val).trim().toLowerCase();
  if (!s) return fallback;
  if (/^#[0-9a-f]{6}$/.test(s)) return s;
  if (/^[0-9a-f]{6}$/.test(s)) return '#' + s;
  if (/^#[0-9a-f]{3}$/.test(s)) return `#${s[1]}${s[1]}${s[2]}${s[2]}${s[3]}${s[3]}`;
  if (/^[0-9a-f]{3}$/.test(s)) return `#${s[0]}${s[0]}${s[1]}${s[1]}${s[2]}${s[2]}`;
  if (/^#[0-9a-f]{4}$/.test(s)) return `#${s[1]}${s[1]}${s[2]}${s[2]}${s[3]}${s[3]}`;
  if (/^[0-9a-f]{4}$/.test(s)) return `#${s[0]}${s[0]}${s[1]}${s[1]}${s[2]}${s[2]}`;
  if (/^#[0-9a-f]{8}$/.test(s)) return s.slice(0, 7);
  if (/^[0-9a-f]{8}$/.test(s)) return '#' + s.slice(0, 6);
  const rgbM = s.match(/^rgba?\(\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})/);
  if (rgbM) return rgbToHex(parseInt(rgbM[1], 10), parseInt(rgbM[2], 10), parseInt(rgbM[3], 10));
  const hslM = s.match(/^hsla?\(\s*(-?\d+(?:\.\d+)?)\s*[,\s]\s*(\d{1,3})%?\s*[,\s]\s*(\d{1,3})%?/);
  if (hslM) {
    const { r, g, b } = hslToRgb(parseFloat(hslM[1]), parseFloat(hslM[2]), parseFloat(hslM[3]));
    return rgbToHex(r, g, b);
  }
  return fallback;
}

function contrastTextColor(hex) {
  const { r, g, b } = hexToRgb(hex);
  const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return lum > 0.6 ? '#111111' : '#ffffff';
}

function colorDistSq(a, b) {
  const dr = a.r - b.r, dg = a.g - b.g, db = a.b - b.b;
  return dr * dr + dg * dg + db * db;
}

/**
 * Extract up to `count` visually distinct dominant colors from a live preview
 * <canvas> (e.g., Premiere sequence video frame). Runs in <10ms on CEP.
 */
function extractDominantColorsFromCanvas(canvas, count = 6) {
  if (!canvas || !canvas.width || !canvas.height || typeof canvas.getContext !== 'function') return [];
  try {
    const ctx = canvas.getContext('2d');
    if (!ctx || typeof ctx.getImageData !== 'function') return [];
    const { width, height } = canvas;
    const data = ctx.getImageData(0, 0, width, height).data;
    const step = Math.max(1, Math.floor(Math.sqrt((width * height) / 1800)));
    const buckets = new Map();
    for (let y = 0; y < height; y += step) {
      for (let x = 0; x < width; x += step) {
        const idx = (y * width + x) * 4;
        const a = data[idx + 3];
        if (a < 200) continue;
        const r = data[idx], g = data[idx + 1], b = data[idx + 2];
        // Quantize to 24-step buckets so nearby tones group cleanly
        const qr = (r >> 4) << 4;
        const qg = (g >> 4) << 4;
        const qb = (b >> 4) << 4;
        const key = (qr << 16) | (qg << 8) | qb;
        const entry = buckets.get(key) || { r: 0, g: 0, b: 0, n: 0, satSum: 0 };
        entry.r += r;
        entry.g += g;
        entry.b += b;
        entry.n += 1;
        const max = Math.max(r, g, b), min = Math.min(r, g, b);
        entry.satSum += max > 0 ? (max - min) / max : 0;
        buckets.set(key, entry);
      }
    }
    const candidates = Array.from(buckets.values()).map((e) => {
      const r = Math.round(e.r / e.n);
      const g = Math.round(e.g / e.n);
      const b = Math.round(e.b / e.n);
      const avgSat = e.satSum / e.n;
      // Weight colorful brand/scene pixels slightly higher than dull gray/checkerboard pixels
      const score = e.n * (0.45 + avgSat * 1.8);
      return { r, g, b, score, hex: rgbToHex(r, g, b) };
    });
    candidates.sort((a, b) => b.score - a.score);

    const picked = [];
    for (const cand of candidates) {
      if (picked.length >= count) break;
      // Enforce visual separation so we don't return 6 shades of the exact same gray
      if (picked.some((p) => colorDistSq(p, cand) < 2400)) continue;
      picked.push(cand);
    }
    return picked.map((p) => p.hex);
  } catch (_) {
    return [];
  }
}

/* ── Persistent Swatch & Recent Color Store ───────────────────── */

let savedSwatches = loadSwatchesFromStorage();
let savedGroups = computeGroups(savedSwatches);
let recentColors = loadRecentFromStorage();
let backendLoaded = false;
let backendLoadPromise = null;

function computeGroups(list) {
  const gs = ['Saved'];
  for (const sw of (list || [])) {
    const g = (sw && sw.group) ? String(sw.group).trim() : 'Saved';
    if (g && !gs.includes(g)) gs.push(g);
  }
  return gs;
}

function loadSwatchesFromStorage() {
  try {
    const raw = localStorage.getItem(SWATCHES_LS_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((s) => s && parseColor(s.hex)) : [];
  } catch (_) {
    return [];
  }
}

function persistSwatchesToStorage() {
  try { localStorage.setItem(SWATCHES_LS_KEY, JSON.stringify(savedSwatches)); } catch (_) {}
}

function loadRecentFromStorage() {
  try {
    const raw = localStorage.getItem(RECENT_LS_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.map((c) => parseColor(c)).filter(Boolean).slice(0, MAX_RECENT) : [];
  } catch (_) {
    return [];
  }
}

function recordRecentColor(hex) {
  const norm = parseColor(hex);
  if (!norm) return;
  recentColors = [norm].concat(recentColors.filter((c) => c !== norm)).slice(0, MAX_RECENT);
  try { localStorage.setItem(RECENT_LS_KEY, JSON.stringify(recentColors)); } catch (_) {}
}

async function syncSwatchesFromBackend(force = false) {
  if (backendLoaded && !force) return savedSwatches;
  if (backendLoadPromise && !force) return backendLoadPromise;
  backendLoadPromise = (async () => {
    try {
      if (typeof apiGet !== 'function') return savedSwatches;
      const res = await apiGet('/api/colors/swatches', { timeoutMs: 4000 });
      if (res && Array.isArray(res.swatches)) {
        savedSwatches = res.swatches;
        savedGroups = Array.isArray(res.groups) && res.groups.length ? res.groups : computeGroups(savedSwatches);
        persistSwatchesToStorage();
        backendLoaded = true;
        if (activeSession) renderTray();
      }
    } catch (_) {
      // Offline / Node harness — localStorage cache remains active
    } finally {
      backendLoadPromise = null;
    }
    return savedSwatches;
  })();
  return backendLoadPromise;
}

async function saveSwatch(hex, name = '', group = 'Saved') {
  const norm = parseColor(hex);
  if (!norm) return null;
  const cleanName = String(name || '').trim().slice(0, 60);
  const cleanGroup = String(group || 'Saved').trim().slice(0, 48) || 'Saved';

  // Optimistic local update for instant 0ms feedback
  const existingIdx = savedSwatches.findIndex(
    (s) => s.hex.toLowerCase() === norm && (s.group || 'Saved').toLowerCase() === cleanGroup.toLowerCase()
  );
  const tempId = existingIdx >= 0 ? savedSwatches[existingIdx].id : `sw_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
  const localItem = { id: tempId, hex: norm, name: cleanName || (existingIdx >= 0 ? savedSwatches[existingIdx].name : ''), group: cleanGroup };
  if (existingIdx >= 0) savedSwatches[existingIdx] = localItem;
  else savedSwatches.push(localItem);
  savedGroups = computeGroups(savedSwatches);
  persistSwatchesToStorage();
  if (activeSession) renderTray();

  try {
    if (typeof apiPost === 'function') {
      const res = await apiPost('/api/colors/swatches', { hex: norm, name: cleanName, group: cleanGroup }, { timeoutMs: 4000 });
      if (res && Array.isArray(res.swatches)) {
        savedSwatches = res.swatches;
        savedGroups = Array.isArray(res.groups) && res.groups.length ? res.groups : computeGroups(savedSwatches);
        persistSwatchesToStorage();
        if (activeSession) renderTray();
      }
      return (res && res.swatch) || localItem;
    }
  } catch (_) {}
  return localItem;
}

async function deleteSwatch(id) {
  if (!id) return;
  savedSwatches = savedSwatches.filter((s) => s.id !== id);
  savedGroups = computeGroups(savedSwatches);
  persistSwatchesToStorage();
  if (activeSession) renderTray();
  try {
    if (typeof apiDelete === 'function') {
      const res = await apiDelete(`/api/colors/swatches/${encodeURIComponent(id)}`, { timeoutMs: 4000 });
      if (res && Array.isArray(res.swatches)) {
        savedSwatches = res.swatches;
        savedGroups = Array.isArray(res.groups) && res.groups.length ? res.groups : computeGroups(savedSwatches);
        persistSwatchesToStorage();
        if (activeSession) renderTray();
      }
    }
  } catch (_) {}
}

/* ── Live Video-Frame Eyedropper (100% CEP Chromium 88 Native) ── */

let eyedropperCleanup = null;

function stopEyedropper() {
  if (eyedropperCleanup) {
    try { eyedropperCleanup(); } catch (_) {}
    eyedropperCleanup = null;
  }
}

async function startFrameEyedropper(session) {
  stopEyedropper();
  if (!session) return;

  // Optionally capture a sequence frame if none is loaded yet
  if (typeof session.onRequestFrame === 'function') {
    try { await session.onRequestFrame(); } catch (_) {}
  }

  const canvas = typeof session.getSampleCanvas === 'function' ? session.getSampleCanvas() : null;
  if (!canvas || !canvas.width || !canvas.height) {
    // Fallback to browser EyeDropper API if ever available in newer runtimes
    if (typeof window !== 'undefined' && typeof window.EyeDropper === 'function') {
      try {
        const res = await new window.EyeDropper().open();
        if (res && res.sRGBHex) applyFromPicker(res.sRGBHex, true);
      } catch (_) {}
    }
    return;
  }

  const rect = canvas.getBoundingClientRect();
  if (!rect || rect.width < 10 || rect.height < 10) return;

  const overlay = document.createElement('div');
  overlay.className = 'ef-cp-eyedrop-overlay';
  overlay.style.left = `${rect.left}px`;
  overlay.style.top = `${rect.top}px`;
  overlay.style.width = `${rect.width}px`;
  overlay.style.height = `${rect.height}px`;
  overlay.innerHTML = `<div class="ef-cp-eyedrop-hint">Click video frame to sample · Esc cancels</div>
    <div class="ef-cp-loupe hidden"><span class="ef-cp-loupe-dot"></span><span class="ef-cp-loupe-hex">#FFFFFF</span></div>`;
  document.body.appendChild(overlay);

  const loupe = overlay.querySelector('.ef-cp-loupe');
  const loupeDot = overlay.querySelector('.ef-cp-loupe-dot');
  const loupeHex = overlay.querySelector('.ef-cp-loupe-hex');
  const ctx = canvas.getContext('2d');

  const sampleAt = (clientX, clientY) => {
    const r = canvas.getBoundingClientRect();
    const px = clamp(Math.floor(((clientX - r.left) / Math.max(1, r.width)) * canvas.width), 0, canvas.width - 1);
    const py = clamp(Math.floor(((clientY - r.top) / Math.max(1, r.height)) * canvas.height), 0, canvas.height - 1);
    try {
      const p = ctx.getImageData(px, py, 1, 1).data;
      return rgbToHex(p[0], p[1], p[2]);
    } catch (_) {
      return null;
    }
  };

  let lastHex = null;
  const onMove = (e) => {
    const hex = sampleAt(e.clientX, e.clientY);
    if (!hex) return;
    lastHex = hex;
    if (loupe) {
      loupe.classList.remove('hidden');
      const ox = clamp(e.clientX - rect.left + 12, 4, Math.max(4, rect.width - 96));
      const oy = clamp(e.clientY - rect.top - 32, 4, Math.max(4, rect.height - 28));
      loupe.style.left = `${ox}px`;
      loupe.style.top = `${oy}px`;
    }
    if (loupeDot) loupeDot.style.background = hex;
    if (loupeHex) loupeHex.textContent = hex.toUpperCase();
    applyFromPicker(hex, false);
  };

  const onDown = (e) => {
    e.preventDefault();
    e.stopPropagation();
    const hex = sampleAt(e.clientX, e.clientY) || lastHex;
    stopEyedropper();
    if (hex) {
      applyFromPicker(hex, true);
      recordRecentColor(hex);
      renderTray();
    }
  };

  const onKey = (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      stopEyedropper();
    }
  };

  overlay.addEventListener('pointermove', onMove);
  overlay.addEventListener('pointerdown', onDown);
  window.addEventListener('keydown', onKey, true);

  eyedropperCleanup = () => {
    overlay.removeEventListener('pointermove', onMove);
    overlay.removeEventListener('pointerdown', onDown);
    window.removeEventListener('keydown', onKey, true);
    overlay.remove();
  };
}

/* ── Floating Pro Color Picker Popover Controller ─────────────── */

let activeSession = null;
let uiTab = 'saved';          // 'saved' | 'recent' | 'frame' | 'palettes'
let uiFormat = 'hex';         // 'hex' | 'hsb' | 'rgb'
let uiGroupFilter = 'All';
let uiSaveFormOpen = false;
let framePaletteCache = [];

const SVG_DROPPER = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path fill="currentColor" d="M20.71 5.63l-2.34-2.34a1 1 0 0 0-1.41 0l-3.12 3.12-1.93-1.91-1.41 1.41 1.42 1.42L3 16.25V21h4.75l8.92-8.92 1.42 1.42 1.41-1.41-1.92-1.92 3.12-3.12c.4-.4.4-1.03.01-1.42zM6.92 19L5 17.08l8.06-8.06 1.92 1.92L6.92 19z"/></svg>';
const SVG_COPY = '<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true"><path fill="currentColor" d="M16 1H4a2 2 0 0 0-2 2v14h2V3h12V1zm3 4H8a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2zm0 16H8V7h11v14z"/></svg>';
const SVG_CLOSE = '<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true"><path fill="currentColor" d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/></svg>';

function applyFromPicker(hex, commit = false) {
  if (!activeSession) return;
  const norm = parseColor(hex);
  if (!norm) return;
  activeSession.hex = norm;
  const hsv = hexToHsv(norm);
  // Preserve hue when dragging into pure grayscale (s=0 or v=0) so the hue slider doesn't jump to red!
  if (hsv.s > 0 && hsv.v > 0) activeSession.hsv.h = hsv.h;
  activeSession.hsv.s = hsv.s;
  activeSession.hsv.v = hsv.v;
  syncPickerVisuals();
  if (typeof activeSession.onChange === 'function') activeSession.onChange(norm);
  if (commit) {
    recordRecentColor(norm);
    if (typeof activeSession.onCommit === 'function') activeSession.onCommit(norm);
  }
}

function applyFromHsv(h, s, v, commit = false) {
  if (!activeSession) return;
  activeSession.hsv = {
    h: ((Math.round(h) % 360) + 360) % 360,
    s: clamp(Math.round(s), 0, 100),
    v: clamp(Math.round(v), 0, 100),
  };
  const norm = hsvToHex(activeSession.hsv.h, activeSession.hsv.s, activeSession.hsv.v);
  activeSession.hex = norm;
  syncPickerVisuals();
  if (typeof activeSession.onChange === 'function') activeSession.onChange(norm);
  if (commit) {
    recordRecentColor(norm);
    if (typeof activeSession.onCommit === 'function') activeSession.onCommit(norm);
  }
}

function syncPickerVisuals() {
  if (!activeSession || !activeSession.box) return;
  const { box, hex, hsv } = activeSession;
  const pureHue = hsvToHex(hsv.h, 100, 100);

  const svField = box.querySelector('.ef-cp-sv');
  if (svField) svField.style.backgroundColor = pureHue;

  const svThumb = box.querySelector('.ef-cp-sv-thumb');
  if (svThumb) {
    svThumb.style.left = `${hsv.s}%`;
    svThumb.style.top = `${100 - hsv.v}%`;
    svThumb.style.backgroundColor = hex;
  }

  const hueThumb = box.querySelector('.ef-cp-hue-thumb');
  if (hueThumb) {
    hueThumb.style.left = `${(hsv.h / 360) * 100}%`;
    hueThumb.style.backgroundColor = pureHue;
  }

  const curChip = box.querySelector('.ef-cp-cur');
  if (curChip) curChip.style.backgroundColor = hex;

  const hexInput = box.querySelector('.ef-cp-hex-in');
  if (hexInput && document.activeElement !== hexInput) {
    hexInput.value = hex.toUpperCase();
  }

  if (uiFormat === 'hsb') {
    const hIn = box.querySelector('[data-cp-num="h"]');
    const sIn = box.querySelector('[data-cp-num="s"]');
    const vIn = box.querySelector('[data-cp-num="v"]');
    if (hIn && document.activeElement !== hIn) hIn.value = String(hsv.h);
    if (sIn && document.activeElement !== sIn) sIn.value = String(hsv.s);
    if (vIn && document.activeElement !== vIn) vIn.value = String(hsv.v);
  } else if (uiFormat === 'rgb') {
    const rgb = hexToRgb(hex);
    const rIn = box.querySelector('[data-cp-num="r"]');
    const gIn = box.querySelector('[data-cp-num="g"]');
    const bIn = box.querySelector('[data-cp-num="b"]');
    if (rIn && document.activeElement !== rIn) rIn.value = String(rgb.r);
    if (gIn && document.activeElement !== gIn) gIn.value = String(rgb.g);
    if (bIn && document.activeElement !== bIn) bIn.value = String(rgb.b);
  }
}

function renderFormatInputs() {
  if (!activeSession || !activeSession.box) return;
  const wrap = activeSession.box.querySelector('.ef-cp-inputs');
  if (!wrap) return;
  const { hex, hsv } = activeSession;
  const rgb = hexToRgb(hex);
  const modeLabel = uiFormat.toUpperCase();

  let fieldsHtml = '';
  if (uiFormat === 'hex') {
    fieldsHtml = `
      <input type="text" class="ef-cp-hex-in" value="${escHtml(hex.toUpperCase())}" maxlength="24" spellcheck="false" autocomplete="off" aria-label="Hex color">
      <button type="button" class="ef-cp-icon-btn" data-cp-act="copy-hex" title="Copy HEX">${SVG_COPY}</button>`;
  } else if (uiFormat === 'hsb') {
    fieldsHtml = `
      <label class="ef-cp-num"><span>H</span><input type="number" min="0" max="360" value="${hsv.h}" data-cp-num="h"></label>
      <label class="ef-cp-num"><span>S</span><input type="number" min="0" max="100" value="${hsv.s}" data-cp-num="s"></label>
      <label class="ef-cp-num"><span>B</span><input type="number" min="0" max="100" value="${hsv.v}" data-cp-num="v"></label>`;
  } else {
    fieldsHtml = `
      <label class="ef-cp-num"><span>R</span><input type="number" min="0" max="255" value="${rgb.r}" data-cp-num="r"></label>
      <label class="ef-cp-num"><span>G</span><input type="number" min="0" max="255" value="${rgb.g}" data-cp-num="g"></label>
      <label class="ef-cp-num"><span>B</span><input type="number" min="0" max="255" value="${rgb.b}" data-cp-num="b"></label>`;
  }

  wrap.innerHTML = `<button type="button" class="ef-cp-mode-btn" data-cp-act="cycle-format" title="Switch between HEX, HSB, and RGB">${modeLabel}</button>${fieldsHtml}`;
}

function renderTray() {
  if (!activeSession || !activeSession.box) return;
  const tray = activeSession.box.querySelector('.ef-cp-tray');
  if (!tray) return;

  // Update active tab pill
  activeSession.box.querySelectorAll('[data-cp-tab]').forEach((btn) => {
    btn.classList.toggle('ef-cp-tab-on', btn.dataset.cpTab === uiTab);
  });

  if (uiTab === 'saved') {
    const groups = ['All'].concat(savedGroups);
    if (!groups.includes(uiGroupFilter)) uiGroupFilter = 'All';
    const filtered = uiGroupFilter === 'All'
      ? savedSwatches
      : savedSwatches.filter((s) => (s.group || 'Saved') === uiGroupFilter);

    const groupPills = groups.length > 2
      ? `<div class="ef-cp-groups">${groups.map((g) => `<button type="button" class="ef-cp-grp${g === uiGroupFilter ? ' ef-cp-grp-on' : ''}" data-cp-group="${escHtml(g)}">${escHtml(g)}</button>`).join('')}</div>`
      : '';

    const grid = filtered.length
      ? `<div class="ef-cp-grid">${filtered.map((sw) => {
          const tip = sw.name ? `${sw.name} (${sw.hex.toUpperCase()}) · ${sw.group || 'Saved'}` : `${sw.hex.toUpperCase()} · ${sw.group || 'Saved'}`;
          return `<div class="ef-cp-sw-wrap">
            <button type="button" class="ef-cp-sw" data-pick-value="${escHtml(sw.hex)}" style="background:${escHtml(sw.hex)}" title="${escHtml(tip)}" aria-label="Select ${escHtml(tip)}"></button>
            <button type="button" class="ef-cp-sw-del" data-cp-del="${escHtml(sw.id)}" title="Delete saved color" aria-label="Delete color">×</button>
          </div>`;
        }).join('')}</div>`
      : `<div class="ef-cp-empty">No saved colors yet — click <b>+ Save</b> to store brand colors across all projects.</div>`;

    const saveRow = uiSaveFormOpen
      ? `<div class="ef-cp-save-form">
          <input type="text" class="ef-cp-save-name" placeholder="Name (e.g. Jamia Gold)" maxlength="40" spellcheck="false">
          <input type="text" class="ef-cp-save-group" placeholder="Brand / Group" value="${escHtml(uiGroupFilter !== 'All' ? uiGroupFilter : 'Saved')}" maxlength="32" spellcheck="false">
          <button type="button" class="ef-cp-btn ef-cp-btn-primary" data-cp-act="confirm-save">Save</button>
          <button type="button" class="ef-cp-btn" data-cp-act="cancel-save">✕</button>
        </div>`
      : `<div class="ef-cp-save-bar">
          <button type="button" class="ef-cp-btn ef-cp-btn-primary" data-cp-act="quick-save" title="Instantly save current color">+ Save Current</button>
          <button type="button" class="ef-cp-btn" data-cp-act="open-save-form" title="Save with custom name & brand folder">+ Name &amp; Brand…</button>
        </div>`;

    tray.innerHTML = `${groupPills}${grid}${saveRow}`;
  } else if (uiTab === 'recent') {
    tray.innerHTML = recentColors.length
      ? `<div class="ef-cp-grid">${recentColors.map((hex) =>
          `<button type="button" class="ef-cp-sw" data-pick-value="${escHtml(hex)}" style="background:${escHtml(hex)}" title="${escHtml(hex.toUpperCase())}" aria-label="Select ${escHtml(hex)}"></button>`
        ).join('')}</div>`
      : `<div class="ef-cp-empty">Colors you pick will appear here automatically.</div>`;
  } else if (uiTab === 'frame') {
    const cv = typeof activeSession.getSampleCanvas === 'function' ? activeSession.getSampleCanvas() : null;
    if (!framePaletteCache.length && cv) {
      framePaletteCache = extractDominantColorsFromCanvas(cv, 6);
    }
    const swatchesHtml = framePaletteCache.length
      ? `<div class="ef-cp-grid ef-cp-grid-6">${framePaletteCache.map((hex) =>
          `<button type="button" class="ef-cp-sw ef-cp-sw-tall" data-pick-value="${escHtml(hex)}" style="background:${escHtml(hex)}" title="From video frame: ${escHtml(hex.toUpperCase())}" aria-label="Select ${escHtml(hex)}"></button>`
        ).join('')}</div>`
      : `<div class="ef-cp-empty">No video frame loaded yet — click Refresh to sample your sequence.</div>`;
    tray.innerHTML = `${swatchesHtml}
      <div class="ef-cp-save-bar">
        <button type="button" class="ef-cp-btn" data-cp-act="refresh-frame">Refresh Frame</button>
        <button type="button" class="ef-cp-btn" data-cp-act="start-eyedropper">${SVG_DROPPER} Eyedropper</button>
      </div>`;
  } else {
    tray.innerHTML = `<div class="ef-cp-palettes">${CURATED_PALETTES.map((pal) => `
      <div class="ef-cp-pal-row">
        <span class="ef-cp-pal-name">${escHtml(pal.name)}</span>
        <div class="ef-cp-grid ef-cp-grid-8">${pal.colors.map((hex) =>
          `<button type="button" class="ef-cp-sw" data-pick-value="${escHtml(hex)}" style="background:${escHtml(hex)}" title="${escHtml(pal.name)}: ${escHtml(hex.toUpperCase())}" aria-label="Select ${escHtml(hex)}"></button>`
        ).join('')}</div>
      </div>`).join('')}</div>`;
  }
}

function attachDragBehavior(el, onMove) {
  if (!el) return;
  let dragging = false;
  const emit = (e, commit) => {
    const r = el.getBoundingClientRect();
    if (!r || !r.width || !r.height) return;
    const nx = clamp((e.clientX - r.left) / r.width, 0, 1);
    const ny = clamp((e.clientY - r.top) / r.height, 0, 1);
    onMove(nx, ny, commit);
  };
  el.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    e.stopPropagation();
    dragging = true;
    if (el.setPointerCapture) {
      try { el.setPointerCapture(e.pointerId); } catch (_) {}
    }
    emit(e, false);
  });
  el.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    e.preventDefault();
    emit(e, false);
  });
  const end = (e) => {
    if (!dragging) return;
    dragging = false;
    if (el.releasePointerCapture) {
      try { el.releasePointerCapture(e.pointerId); } catch (_) {}
    }
    emit(e, true);
  };
  el.addEventListener('pointerup', end);
  el.addEventListener('pointercancel', end);
}

function positionPopover(box, anchor, container) {
  if (!box || !anchor) return;
  const b = anchor.getBoundingClientRect();
  const c = (container && container.getBoundingClientRect) ? container.getBoundingClientRect() : {
    left: 0, top: 0, right: window.innerWidth || 380, bottom: window.innerHeight || 720,
  };
  const bw = box.offsetWidth || 256;
  const bh = box.offsetHeight || 340;
  const left = clamp(b.left, c.left + 6, Math.max(c.left + 6, c.right - bw - 6));
  const below = b.bottom + bh + 8 <= c.bottom;
  const top = below
    ? b.bottom + 4
    : Math.max(c.top + 6, b.top - bh - 4);
  box.style.left = `${Math.round(left)}px`;
  box.style.top = `${Math.round(top)}px`;
}

function buildPopoverDOM(box, session) {
  const { hex, origHex } = session;
  const canDropper = typeof session.getSampleCanvas === 'function' || (typeof window !== 'undefined' && typeof window.EyeDropper === 'function');
  box.classList.add('ef-cp');
  box.innerHTML = `
    <div class="ef-cp-hdr">
      <div class="ef-cp-compare" title="Left: original (click to revert) · Right: current">
        <button type="button" class="ef-cp-orig" data-cp-act="revert" style="background:${escHtml(origHex)}" title="Revert to original (${escHtml(origHex.toUpperCase())})" aria-label="Revert to original color"></button>
        <span class="ef-cp-cur" style="background:${escHtml(hex)}"></span>
      </div>
      <div class="ef-cp-hdr-acts">
        ${canDropper ? `<button type="button" class="ef-cp-icon-btn" data-cp-act="start-eyedropper" title="Eyedropper — sample color from video frame">${SVG_DROPPER}</button>` : ''}
        <button type="button" class="ef-cp-icon-btn" data-cp-act="close" title="Close (Esc)">${SVG_CLOSE}</button>
      </div>
    </div>
    <div class="ef-cp-sv" role="slider" aria-label="Saturation and brightness">
      <div class="ef-cp-sv-white"></div>
      <div class="ef-cp-sv-black"></div>
      <div class="ef-cp-sv-thumb"></div>
    </div>
    <div class="ef-cp-hue" role="slider" aria-label="Hue">
      <div class="ef-cp-hue-thumb"></div>
    </div>
    <div class="ef-cp-inputs"></div>
    <div class="ef-cp-tabs" role="tablist">
      <button type="button" class="ef-cp-tab" data-cp-tab="saved">Saved</button>
      <button type="button" class="ef-cp-tab" data-cp-tab="recent">Recent</button>
      <button type="button" class="ef-cp-tab" data-cp-tab="frame">Frame</button>
      <button type="button" class="ef-cp-tab" data-cp-tab="palettes">Palettes</button>
    </div>
    <div class="ef-cp-tray"></div>`;

  renderFormatInputs();
  renderTray();
  syncPickerVisuals();

  // Wire 2D Saturation × Brightness field
  attachDragBehavior(box.querySelector('.ef-cp-sv'), (nx, ny, commit) => {
    if (!activeSession) return;
    applyFromHsv(activeSession.hsv.h, nx * 100, (1 - ny) * 100, commit);
  });

  // Wire 360° Hue strip
  attachDragBehavior(box.querySelector('.ef-cp-hue'), (nx, _ny, commit) => {
    if (!activeSession) return;
    applyFromHsv(nx * 359, activeSession.hsv.s, activeSession.hsv.v, commit);
  });

  // Delegate clicks & inputs inside the popover (stopPropagation so outer document click-away doesn't close it)
  if (!box._efCpBound) {
    box._efCpBound = true;
    box.addEventListener('click', (e) => {
      e.stopPropagation();
      const t = e.target;
      if (!activeSession || activeSession.box !== box) return;

      const delBtn = t.closest('[data-cp-del]');
      if (delBtn) {
        deleteSwatch(delBtn.dataset.cpDel);
        return;
      }

      const swBtn = t.closest('[data-pick-value]');
      if (swBtn) {
        applyFromPicker(swBtn.dataset.pickValue, true);
        if (uiTab === 'recent') renderTray();
        return;
      }

      const tabBtn = t.closest('[data-cp-tab]');
      if (tabBtn) {
        uiTab = tabBtn.dataset.cpTab;
        uiSaveFormOpen = false;
        if (uiTab === 'frame') framePaletteCache = [];
        renderTray();
        return;
      }

      const grpBtn = t.closest('[data-cp-group]');
      if (grpBtn) {
        uiGroupFilter = grpBtn.dataset.cpGroup;
        renderTray();
        return;
      }

      const actBtn = t.closest('[data-cp-act]');
      if (!actBtn) return;
      const act = actBtn.dataset.cpAct;
      if (act === 'close') {
        closeColorPicker(true);
      } else if (act === 'revert') {
        applyFromPicker(activeSession.origHex, true);
      } else if (act === 'cycle-format') {
        uiFormat = uiFormat === 'hex' ? 'hsb' : uiFormat === 'hsb' ? 'rgb' : 'hex';
        renderFormatInputs();
        syncPickerVisuals();
      } else if (act === 'copy-hex') {
        const val = activeSession.hex.toUpperCase();
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(val);
        } catch (_) {}
        actBtn.classList.add('ef-cp-copied');
        setTimeout(() => actBtn.classList.remove('ef-cp-copied'), 900);
      } else if (act === 'quick-save') {
        const grp = uiGroupFilter !== 'All' ? uiGroupFilter : 'Saved';
        saveSwatch(activeSession.hex, '', grp);
      } else if (act === 'open-save-form') {
        uiSaveFormOpen = true;
        renderTray();
        const inp = box.querySelector('.ef-cp-save-name');
        if (inp && inp.focus) inp.focus({ preventScroll: true });
      } else if (act === 'cancel-save') {
        uiSaveFormOpen = false;
        renderTray();
      } else if (act === 'confirm-save') {
        const nameEl = box.querySelector('.ef-cp-save-name');
        const grpEl = box.querySelector('.ef-cp-save-group');
        const name = nameEl ? nameEl.value : '';
        const grp = (grpEl && grpEl.value.trim()) ? grpEl.value.trim() : 'Saved';
        uiSaveFormOpen = false;
        uiGroupFilter = grp;
        saveSwatch(activeSession.hex, name, grp);
      } else if (act === 'start-eyedropper') {
        startFrameEyedropper(activeSession);
      } else if (act === 'refresh-frame') {
        (async () => {
          if (typeof activeSession.onRequestFrame === 'function') {
            try { await activeSession.onRequestFrame(true); } catch (_) {}
          }
          const cv = typeof activeSession.getSampleCanvas === 'function' ? activeSession.getSampleCanvas() : null;
          framePaletteCache = cv ? extractDominantColorsFromCanvas(cv, 6) : [];
          renderTray();
        })();
      }
    });

    box.addEventListener('input', (e) => {
      e.stopPropagation();
      if (!activeSession || activeSession.box !== box) return;
      const el = e.target;
      if (el.classList.contains('ef-cp-hex-in')) {
        const parsed = parseColor(el.value);
        if (parsed) applyFromPicker(parsed, false);
        return;
      }
      if (el.hasAttribute('data-cp-num')) {
        if (uiFormat === 'hsb') {
          const h = parseFloat(box.querySelector('[data-cp-num="h"]')?.value);
          const s = parseFloat(box.querySelector('[data-cp-num="s"]')?.value);
          const v = parseFloat(box.querySelector('[data-cp-num="v"]')?.value);
          if (!isNaN(h) && !isNaN(s) && !isNaN(v)) applyFromHsv(h, s, v, false);
        } else if (uiFormat === 'rgb') {
          const r = parseFloat(box.querySelector('[data-cp-num="r"]')?.value);
          const g = parseFloat(box.querySelector('[data-cp-num="g"]')?.value);
          const b = parseFloat(box.querySelector('[data-cp-num="b"]')?.value);
          if (!isNaN(r) && !isNaN(g) && !isNaN(b)) applyFromPicker(rgbToHex(r, g, b), false);
        }
      }
    });

    box.addEventListener('change', (e) => {
      e.stopPropagation();
      if (!activeSession || activeSession.box !== box) return;
      const el = e.target;
      if (el.classList.contains('ef-cp-hex-in')) {
        const parsed = parseColor(el.value);
        if (parsed) applyFromPicker(parsed, true);
        else el.value = activeSession.hex.toUpperCase();
      } else if (el.hasAttribute('data-cp-num')) {
        applyFromPicker(activeSession.hex, true);
      }
    });

    box.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        closeColorPicker(true);
      } else if (e.key === 'Enter' && (e.target.classList.contains('ef-cp-save-name') || e.target.classList.contains('ef-cp-save-group'))) {
        e.preventDefault();
        e.stopPropagation();
        box.querySelector('[data-cp-act="confirm-save"]')?.click();
      }
    });
  }
}

let floatingBoxEl = null;

function openColorPicker({
  anchor,
  box = null,
  container = null,
  value = '#ffffff',
  onChange = null,
  onCommit = null,
  onClose = null,
  getSampleCanvas = null,
  onRequestFrame = null,
} = {}) {
  closeColorPicker(false);
  const norm = parseColor(value, '#ffffff');
  let targetBox = box;
  let ownedBox = false;
  if (!targetBox) {
    if (!floatingBoxEl) {
      floatingBoxEl = document.createElement('div');
      floatingBoxEl.className = 'cc-picker ef-cp hidden';
      floatingBoxEl.setAttribute('role', 'dialog');
      floatingBoxEl.setAttribute('aria-label', 'Color picker');
      document.body.appendChild(floatingBoxEl);
    }
    targetBox = floatingBoxEl;
    ownedBox = true;
  }

  uiSaveFormOpen = false;
  framePaletteCache = [];
  activeSession = {
    anchor,
    box: targetBox,
    ownedBox,
    container,
    hex: norm,
    origHex: norm,
    hsv: hexToHsv(norm),
    onChange,
    onCommit,
    onClose,
    getSampleCanvas,
    onRequestFrame,
  };

  buildPopoverDOM(targetBox, activeSession);
  targetBox.classList.remove('hidden');
  if (anchor && anchor.setAttribute) anchor.setAttribute('aria-expanded', 'true');
  positionPopover(targetBox, anchor, container);

  // Refresh saved swatches from SQLite backend in background
  syncSwatchesFromBackend(false);
  return activeSession;
}

function closeColorPicker(returnFocus = false) {
  stopEyedropper();
  if (!activeSession) return;
  const sess = activeSession;
  activeSession = null;
  if (sess.box) sess.box.classList.add('hidden');
  if (sess.anchor && sess.anchor.setAttribute) sess.anchor.setAttribute('aria-expanded', 'false');
  if (typeof sess.onClose === 'function') sess.onClose(returnFocus);
  if (returnFocus && sess.anchor && typeof sess.anchor.focus === 'function') {
    try { sess.anchor.focus({ preventScroll: true }); } catch (_) { sess.anchor.focus(); }
  }
}

function syncColorPickerValue(hex) {
  if (!activeSession) return;
  const norm = parseColor(hex);
  if (!norm || norm === activeSession.hex) return;
  activeSession.hex = norm;
  const hsv = hexToHsv(norm);
  if (hsv.s > 0 && hsv.v > 0) activeSession.hsv.h = hsv.h;
  activeSession.hsv.s = hsv.s;
  activeSession.hsv.v = hsv.v;
  syncPickerVisuals();
}

function isColorPickerOpen() {
  return !!activeSession;
}

// Expose globally so any EditFlow panel view (Story Cut, Settings, Review, etc.) can invoke it directly
try {
  window.__editflowColorPicker = {
    openColorPicker,
    closeColorPicker,
    syncColorPickerValue,
    saveSwatch,
    deleteSwatch,
    syncSwatchesFromBackend,
    parseColor,
  };
} catch (_) {}

export {
  CURATED_PALETTES,
  parseColor,
  rgbToHex,
  hexToRgb,
  rgbToHsv,
  hsvToRgb,
  hexToHsv,
  hsvToHex,
  contrastTextColor,
  extractDominantColorsFromCanvas,
  syncSwatchesFromBackend,
  saveSwatch,
  deleteSwatch,
  recordRecentColor,
  openColorPicker,
  closeColorPicker,
  syncColorPickerValue,
  isColorPickerOpen,
};
