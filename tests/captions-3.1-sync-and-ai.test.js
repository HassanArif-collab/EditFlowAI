/**
 * tests/captions-3.1-sync-and-ai.test.js
 *
 * Verifies all 4 phases of Captions Studio 3.1:
 *  Phase 1: Chromium 88 toggle focus-scroll fix (.cc-toggle/.cc-body relative + outer scroll clamp),
 *           Motion tile active state + in-place sub-controls, export S.transcribeScope fix.
 *  Phase 2: Complete Motion + Style + Timing persistence in Saved Looks + in-place Update Look.
 *  Phase 3: Non-destructive 1-click confirmation banner on sequence switch + full state hydration.
 *  Phase 4: Ollama Cloud AI Fix Text & Auto-Highlight with single-step Ctrl+Z undo.
 */
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createBrowserEnvironment, MockDOMEvent } = require('./e2e/harness');
const { loadEsm } = require('./_load-esm');

const CAPTIONS_VIEW_PATH = path.resolve(__dirname, '..', 'cep-panel', 'client', 'src', 'captions-view.js');
const CSS_PATH = path.resolve(__dirname, '..', 'cep-panel', 'client', 'styles', 'captions.css');
const MODEL_PATH = path.resolve(__dirname, '..', 'cep-panel', 'client', 'src', 'captions', 'model.js');
const RENDER_PATH = path.resolve(__dirname, '..', 'cep-panel', 'client', 'src', 'captions', 'render.js');

const M = loadEsm(MODEL_PATH);
const R = loadEsm(RENDER_PATH, M);

function setupCaptions31({ inCep = false, apiPostImpl, apiPutImpl, apiGetImpl, callEsImpl } = {}) {
  const env = createBrowserEnvironment();
  let src = fs.readFileSync(CAPTIONS_VIEW_PATH, 'utf8');
  src = src.replace(/import\s*\{[\s\S]*?\}\s*from\s*['"][^'"]+['"];?/g, '');
  src = src.replace(/import\s+\*\s+as\s+\w+\s+from\s*['"][^'"]+['"];?/g, '');
  src = src.replace(/import\s+[^;]+?from\s*['"][^'"]+['"];?/g, '');
  src = src.replace(/^export\s+/gm, '');

  const exposed = `
    return {
      S, DEFAULTS, ensureContainer, renderShell, renderBody, bindEvents,
      onSetting, updateSubControls, currentLook, updateSavedLook, applyPreset,
      setWords, undo, redo, refreshSequence, checkSequenceSwitch, adoptSequence,
      renderSeqBanner, onAction, runAiFixText, runAiAutoHighlight,
      setLibraryLooks: (list) => { libraryLooks = list; },
      getLibraryLooks: () => libraryLooks,
      setLastAppliedUserLookId: (id) => { lastAppliedUserLookId = id; },
    };
  `;
  const fn = new Function('deps', 'with(deps) {\n' + src + '\n' + exposed + '\n}');

  const calls = { post: [], put: [], get: [], es: [] };
  const deps = {
    window: env.window,
    document: env.document,
    localStorage: env.localStorage,
    ResizeObserver: env.window.ResizeObserver,
    requestAnimationFrame: (cb) => { cb(Date.now()); return 1; },
    cancelAnimationFrame: () => {},
    apiGet: async (url, opts) => {
      calls.get.push(url);
      return apiGetImpl ? apiGetImpl(url, opts) : { looks: [] };
    },
    apiPost: async (url, body, opts) => {
      calls.post.push({ url, body });
      return apiPostImpl ? apiPostImpl(url, body, opts) : {};
    },
    apiPut: async (url, body, opts) => {
      calls.put.push({ url, body });
      return apiPutImpl ? apiPutImpl(url, body, opts) : {};
    },
    apiUpload: async () => ({}),
    getBaseUrl: () => 'http://127.0.0.1:8765',
    isExtendScriptAvailable: () => inCep,
    callExtendScript: async (fnName, payload) => {
      calls.es.push({ fnName, payload });
      return callEsImpl ? callEsImpl(fnName, payload) : {};
    },
    addCSXSEventListener: () => true,
    M,
    drawFrame: R.drawFrame,
    STYLE_DEFAULTS: R.STYLE_DEFAULTS,
    _importedNormalizeHex: R.normalizeHex,
    BUNDLED: [],
    ensureFont: async () => true,
    makeMeasurer: () => ({ measure: (t) => (t ? t.length * 24 : 20), fontMetrics: { ascent: 60, descent: 20 } }),
    listSystemFonts: async () => [],
    injectFontStyles: () => {},
    weightName: (w) => String(w),
    PRESETS: [
      { id: 'clean', name: 'Clean', style: { color: '#ffffff' }, motion: { preset: 'fade_up', highlight: 'none' } },
    ],
    loadUserPresets: () => [],
    renderOverlay: async () => ({ path: 'D:/out/test.mov', frames: 30, seconds: 1.0, renderSeconds: 0.5 }),
    SAFE_ZONES: { tiktok: { label: 'TikTok' } },
    drawSafeZones: () => {},
    getEmojiSuggestion: () => null,
    findAllSuggestions: () => [],
    fmtTimestamp: () => '00:00',
    parseTimestamp: () => 0,
    autoDetectChapters: () => [],
    formatSocialChapters: () => '',
    parseSocialChapters: () => [],
    validateYouTubeChapters: () => ({ valid: true, errors: [] }),
    root: env.root,
  };

  const mod = fn(deps);
  mod.ensureContainer();
  mod.S.settings = JSON.parse(JSON.stringify(mod.DEFAULTS));
  mod.renderShell();
  mod.bindEvents();
  return { env, mod, calls };
}

test('Phase 1: captions.css anchors .cc-toggle input inside relative .cc-toggle/.cc-body', () => {
  const css = fs.readFileSync(CSS_PATH, 'utf8');
  assert.match(css, /\.cc-body\s*\{[^}]*position:\s*relative/i, '.cc-body must be position: relative');
  assert.match(css, /\.cc-toggle\s*\{[^}]*position:\s*relative/i, '.cc-toggle must be position: relative');
  assert.match(css, /\.cc-toggle input\s*\{[^}]*top:\s*0;[^}]*left:\s*0;/i, '.cc-toggle input must pin top:0; left:0');
});

test('Phase 1: outer scroll-lock clamps root.scrollTop back to 0 so preview never scrolls offscreen', () => {
  const { env } = setupCaptions31();
  env.root.scrollTop = 320;
  env.root.scrollLeft = 40;
  env.root.dispatchEvent(new MockDOMEvent('scroll'));
  assert.equal(env.root.scrollTop, 0);
  assert.equal(env.root.scrollLeft, 0);
});

test('Phase 1: clicking a Motion tile keeps .cc-on active and toggles conditional motion controls in-place', () => {
  const { env, mod } = setupCaptions31();
  mod.S.tab = 'motion';
  mod.renderBody();

  mod.S.settings.motion.preset = 'bounce';
  mod.onSetting('motion.preset');

  const bounceBtn = env.root.querySelector('[data-motion="bounce"]');
  const fadeBtn = env.root.querySelector('[data-motion="fade_up"]');
  assert.ok(bounceBtn.classList.contains('cc-on'), 'Clicked bounce tile must stay active (.cc-on)');
  assert.ok(!fadeBtn.classList.contains('cc-on'), 'Previous tile must clear .cc-on');
  assert.ok(!env.root.querySelector('.cc-mot-int-sub').classList.contains('hidden'), 'Strength slider visible for bounce');
  assert.ok(env.root.querySelector('.cc-mot-dist-sub').classList.contains('hidden'), 'Travel slider hidden for bounce');
  assert.ok(env.root.querySelector('.cc-mot-dim-sub').classList.contains('hidden'), 'spokenDim hidden for word-level bounce');

  mod.S.settings.motion.preset = 'karaoke';
  mod.onSetting('motion.preset');
  assert.ok(env.root.querySelector('[data-motion="karaoke"]').classList.contains('cc-on'));
  assert.ok(!env.root.querySelector('.cc-mot-dim-sub').classList.contains('hidden'), 'spokenDim visible for karaoke');
  assert.ok(!env.root.querySelector('.cc-hl-color-sub').classList.contains('hidden'), 'activeColor visible for karaoke');
});

test('Phase 1: exportCaptions reads S.transcribeScope (no undefined S.scope bug)', () => {
  const src = fs.readFileSync(CAPTIONS_VIEW_PATH, 'utf8');
  assert.ok(!/\bS\.scope\b/.test(src), 'captions-view.js must never reference undefined S.scope');
  assert.match(src, /S\.transcribeScope === 'inout'/);
});

test('Phase 2: currentLook and updateSavedLook persist full Style + Motion + Layout + Grouping + Timing', async () => {
  const lookId = 'user_' + 'a'.repeat(32);
  const { mod, calls } = setupCaptions31({
    apiPutImpl: async (url, body) => ({ look: { id: lookId, isUser: true, ...body } }),
  });

  mod.S.settings.style.fontFamily = 'Inter';
  mod.S.settings.motion.preset = 'pop';
  mod.S.settings.motion.intensity = 1.4;
  mod.S.settings.motion.highlight = 'box';
  mod.S.settings.timing.exit = 'cut';

  const snap = mod.currentLook('Jamia Motion');
  assert.equal(snap.motion.preset, 'pop');
  assert.equal(snap.motion.intensity, 1.4);
  assert.equal(snap.motion.highlight, 'box');
  assert.equal(snap.timing.exit, 'cut');
  assert.equal(snap.layout.posY, 72);
  assert.equal(snap.grouping.maxWords, 4);

  mod.setLibraryLooks([{ id: lookId, name: 'Jamia Motion', isUser: true, style: { color: '#ffffff' }, motion: { preset: 'fade_up' } }]);
  mod.setLastAppliedUserLookId(lookId);
  await mod.updateSavedLook();

  const putCall = calls.put.find((c) => c.url.includes(`/api/captions/looks/${lookId}`));
  assert.ok(putCall, 'updateSavedLook must PUT to /api/captions/looks/{id}');
  assert.equal(putCall.body.motion.preset, 'pop');
  assert.equal(putCall.body.motion.highlight, 'box');
  assert.equal(putCall.body.timing.exit, 'cut');
});

test('Phase 3: switching Premiere sequence shows 1-click confirmation banner without clobbering current work', async () => {
  const seqA = { id: 'seq-A', name: 'Reel A', projectPath: 'D:/p.prproj', width: 1080, height: 1920, fps: 30, duration: 20, overlayClips: [] };
  const seqB = {
    id: 'seq-B',
    name: 'CU-07 Zafir',
    projectPath: 'D:/p.prproj',
    width: 1080,
    height: 1920,
    fps: 30,
    duration: 30,
    overlayClips: [{ path: 'D:/out/zafir.mov', name: 'zafir.mov', track: 1, trackName: 'V2', start: 0, end: 15 }],
  };
  let activeInPremiere = seqA;

  const { env, mod } = setupCaptions31({
    inCep: true,
    callEsImpl: async (fnName, payload) => {
      if (payload && payload.fn === 'sequenceCaptionContext') return activeInPremiere;
      return { success: true };
    },
    apiPostImpl: async (url, body) => {
      if (url === '/api/captions/sequence-state/resolve' && body.sequence_id === 'seq-B') {
        return {
          found: true,
          source: 'timeline_overlay',
          summary: { word_count: 2, emphasis_count: 1, preset_name: 'Rahima Aziz', motion_preset: 'pop', motion_highlight: 'box', track_name: 'V2' },
          state: {
            words: [
              { id: 0, text: 'Jamia', start: 0.2, end: 0.6, emphasis: true },
              { id: 1, text: 'Masjid', start: 0.6, end: 1.0 },
            ],
            settings: {
              preset: 'user_rahima',
              style: { color: '#97e487', fontSize: 60 },
              motion: { preset: 'pop', highlight: 'box' },
            },
            overlay_path: 'D:/out/zafir.mov',
          },
          resolved_overlays: [],
          legacy_overlays: [],
        };
      }
      return { found: false, source: 'none', state: null, resolved_overlays: [], legacy_overlays: [] };
    },
  });

  // Load Sequence A with user's active edits
  await mod.refreshSequence(true);
  mod.setWords([{ text: 'Working', start: 0.1, end: 0.4 }]);
  assert.equal(mod.S.seq.id, 'seq-A');
  assert.equal(mod.S.words[0].text, 'Working');

  // Switch Premiere to Sequence B -> panel MUST NOT overwrite Sequence A, must show 1-click banner!
  activeInPremiere = seqB;
  await mod.checkSequenceSwitch();
  assert.equal(mod.S.seq.id, 'seq-A', 'Current sequence must stay intact until user confirms');
  assert.equal(mod.S.words[0].text, 'Working', 'Current words must not be overwritten before confirmation');
  const banner = env.root.querySelector('#cc-seq-banner');
  assert.ok(!banner.classList.contains('hidden'), '1-click confirmation banner must be visible');
  assert.match(banner.innerHTML, /CU-07 Zafir/);
  assert.match(banner.innerHTML, /Load Captions/);

  // User clicks 1-click Load Captions -> Sequence B hydrates completely (words, highlights, style, motion)
  mod.onAction('confirm-seq-switch');
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(mod.S.seq.id, 'seq-B');
  assert.equal(mod.S.words.length, 2);
  assert.equal(mod.S.words[0].text, 'Jamia');
  assert.equal(mod.S.words[0].emphasis, true);
  assert.equal(mod.S.settings.motion.preset, 'pop');
  assert.equal(mod.S.settings.motion.highlight, 'box');
  assert.ok(banner.classList.contains('hidden'), 'Banner hides after loading');
});

test('Phase 4: AI Fix Text & Auto-Highlight apply edits cleanly and revert in 1 click via Ctrl+Z undo', async () => {
  const { mod } = setupCaptions31({
    apiPostImpl: async (url) => {
      if (url === '/api/captions/correct') {
        return {
          words: [
            { text: 'Jamia', start: 0.1, end: 0.4 },
            { text: 'Masjid', start: 0.4, end: 0.8 },
            { text: 'Chicago.', start: 0.8, end: 1.3 },
          ],
          applied: 3,
          changes: [
            { i: 0, from: 'jamia', to: 'Jamia' },
            { i: 1, from: 'masjid', to: 'Masjid' },
            { i: 2, from: 'chicago', to: 'Chicago.' },
          ],
          failures: [],
          model: 'deepseek-v4.1-flash:cloud',
        };
      }
      if (url === '/api/captions/auto-highlight') {
        return {
          indices: [0, 2],
          highlighted_count: 2,
          model: 'deepseek-v4.1-flash:cloud',
        };
      }
      return {};
    },
  });

  mod.setWords([
    { text: 'jamia', start: 0.1, end: 0.4 },
    { text: 'masjid', start: 0.4, end: 0.8 },
    { text: 'chicago', start: 0.8, end: 1.3 },
  ]);

  await mod.runAiFixText();
  assert.deepEqual(mod.S.words.map((w) => w.text), ['Jamia', 'Masjid', 'Chicago.']);
  assert.deepEqual(mod.S.words.map((w) => [w.start, w.end]), [[0.1, 0.4], [0.4, 0.8], [0.8, 1.3]]);

  await mod.runAiAutoHighlight();
  assert.equal(mod.S.words[0].emphasis, true);
  assert.equal(mod.S.words[1].emphasis, undefined);
  assert.equal(mod.S.words[2].emphasis, true);

  // Undo 1 -> removes AI highlights
  mod.undo();
  assert.equal(mod.S.words[0].emphasis, undefined);
  assert.equal(mod.S.words[2].text, 'Chicago.');

  // Undo 2 -> restores original lowercase text
  mod.undo();
  assert.deepEqual(mod.S.words.map((w) => w.text), ['jamia', 'masjid', 'chicago']);
});

test('Phase 3 (live-bug regression): banner detects pre-3.1 localStorage draft & CSInterface exposes addEventListener', async () => {
  const csCode = fs.readFileSync(
    path.resolve(__dirname, '..', 'cep-panel', 'client', 'lib', 'CSInterface.js'),
    'utf8'
  );
  assert.match(csCode, /CSInterface\.prototype\.addEventListener/);
  assert.match(csCode, /CSInterface\.prototype\.removeEventListener/);

  const seqA = { id: 'seq-A', name: 'Seq A', width: 1080, height: 1920, fps: 30, duration: 20, overlayClips: [] };
  const seqLegacy = { id: 'seq-legacy-draft', name: 'Naveed CPA', width: 1080, height: 1920, fps: 30, duration: 55, overlayClips: [] };
  let active = seqA;

  const { env, mod } = setupCaptions31({
    inCep: true,
    callEsImpl: async (_cmd, opts) => {
      if (opts?.fn === 'activeSequenceId') return { success: true, id: active.id, name: active.name };
      if (opts?.fn === 'sequenceCaptionContext' || opts?.fn === 'sequenceInfo') return active;
      return { success: true };
    },
    apiPostImpl: async () => ({ found: false, source: 'none', state: null, resolved_overlays: [], legacy_overlays: [] }),
  });

  // Pre-seed a pre-3.1 localStorage draft for seqLegacy
  env.localStorage.setItem(
    'editflow.captions.words.seq-legacy-draft',
    JSON.stringify([
      { text: 'If', start: 0.1, end: 0.3 },
      { text: 'you', start: 0.3, end: 0.5 },
      { text: 'donate', start: 0.5, end: 0.9 },
    ])
  );

  await mod.refreshSequence(true);
  mod.setWords([{ text: 'Active', start: 0.1, end: 0.3 }]);

  active = seqLegacy;
  await mod.checkSequenceSwitch();
  const banner = env.root.querySelector('#cc-seq-banner');
  assert.ok(!banner.classList.contains('hidden'));
  assert.match(banner.innerHTML, /Found saved draft: 3 words/);
  assert.match(banner.innerHTML, /Load Captions/);
});
