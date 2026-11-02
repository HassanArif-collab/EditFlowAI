# Project: EditFlow AI Comprehensive Performance & Architectural Overhaul

## Architecture
EditFlow AI is a professional Adobe Premiere Pro CEP extension and high-performance Python/Node.js automation system.
The system is divided into four clean architectural tiers:
1. **CEP Client Layer (`cep-panel/client/`)**: Modern JavaScript UI featuring modular view components (`captions-view.js`, `story-cut-view.js`, `review-view.js`, `agent-client.js`), high-speed HTML5 Canvas rendering engine (`captions/render.js`, `captions/model.js`, `captions/fonts.js`), and responsive DOM controls.
2. **Premiere Pro ExtendScript Boundary (`cep-panel/extendscript/`)**: Strict ECMAScript 3 execution environment inside Premiere Pro's main thread. Dispatches commands via `editflowDispatch` and `callModule` to communicate with the Premiere Pro Project, Timeline, Markers, and Tracks.
3. **High-Performance Python Backend (`backend/`)**: FastAPI server (`127.0.0.1:8765`) hosting Whisper transcription engines (WhisperX, Stable-TS, faster-whisper), SQLite transcript cache, Win32 priority throttling, GPU VRAM protection watchdog, and ffmpeg/ProRes video export pipelines.
4. **Testing & Verification Harness (`tests/`)**: Automated multi-tier test framework including Node native unit tests (`tests/*.test.js`), in-Node ExtendScript VM host simulation (`tests/jsx/*.test.js`), and backend pytest suite (400+ tests across Tier 1 unit and Tier 2 integration).

Data Flow:
- User interaction -> View Controller -> State Model -> Canvas Render Pipeline -> Video Export Pipeline.
- Timeline/Media requests -> CEP Client -> CSInterface Promise bridge -> ExtendScript `editflowDispatch` -> Premiere Pro C++ DOM.
- Transcription/AI requests -> CEP Client -> Fetch HTTP -> FastAPI Backend -> Cache Lookup (SQLite) / Whisper Model -> Response -> Client Cache.

---

## Feature Inventory
Every feature from the Survey phase and user mandates is cataloged below with its assigned milestone:

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Cold-Boot View Deferral | Defer eager dynamic imports of non-active views (`story-cut-view.js`, `review-view.js`, `agent-client.js`) in `main.js`; lazy-load only the active tab on startup. | M1 | Survey (Explorer 1) |
| 2 | ExtendScript Double-Load Elimination | Eliminate `forceReload=true` on cold boot in `main.js`, using fast-path evaluation since `manifest.xml` already evaluated modules. | M1 | Survey (Explorer 1 & 3) |
| 3 | Async Service & Model Pre-warming | Non-blocking background warmup for Whisper models and backend services during idle/startup without blocking CEP navigation or Premiere playback. | M1 | Survey (Explorer 1 & 3) |
| 4 | UI Stage & Body Height Resilience | Guarantee `#cc-body` never starves/collapses in standard Premiere Pro panel heights by clamping `#cc-stage` ceiling (`rootH - 290`), preventing 0px ResizeObserver feedback loops. | M2 | Survey (Explorer 2) |
| 5 | In-Place Styling Toggle Updates | Prevent DOM re-serialization or screen blanking when toggling styling switches (gradient, shadow, glow, auto-emojis, speaker coloring); update DOM in-place without calling full `renderBody()`. | M2 | Survey (Explorer 2) |
| 6 | Multilingual BiDi Layout Engine | Implement directional run segmentation (UAX #9 rules) in `captions/model.js` so embedded English phrases inside Urdu/Arabic captions preserve LTR word reading order ("AI tool" not "tool AI"). | M3 | Survey (Explorer 1 & 2) |
| 7 | Urdu Nastaliq & Arabic Typography & Descenders | Add `Noto Nastaliq Urdu` / Arabic font fallback chain to `captions/render.js` and extend baseline descent clearance to $\ge 0.52 \times \text{fontSize}$ in preview canvas and video export. | M3 | Survey (Explorer 2) |
| 8 | Persistent Pasteable HEX Color Picker | Create coupled color swatch + text input in `ctlColor` supporting `#RRGGBB`, `RRGGBB`, `#RGB`, with persistence across blur, click-away, and tab switching, and synchronized live canvas preview. | M2 | Survey (Explorer 1 & 2) |
| 9 | Runtime Throttling & Computation Caching | Implement `requestAnimationFrame` debouncing on drag/pointermove handlers, cache canvas bounding client rects, persistent memoized text measurer in `captions/fonts.js`, and cache parsed color conversions. | M2 | Survey (Explorer 2) |
| 10 | Transcription Cache Integrity & Key Unification | Fix WhisperX cache-bypass bug in `backend/routes/captions.py` so cache saves to SQLite registry, and unify media fingerprint algorithms across mixdowns and clips. | M3 | Survey (Explorer 3) |
| 11 | Senior Enterprise Modularity & Error Boundaries | Implement defensive error boundaries around view mounts and IPC calls; eliminate redundant view re-renders, duplicate initializations, and brittle globals. | M1 | Survey (Explorer 1 & 3) |
| 12 | Zero Functionality Loss & 100% E2E Pass | Ensure 100% passage across 50+ Node unit tests, 28 JSX tests, 400+ backend pytest tests, and comprehensive E2E test suite. | M4 | Survey (Explorer 3) |

---

## Milestones

| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| E2E | E2E Testing Track | Requirement-driven test harness, test runner, Tiers 1-4 test suite covering all inventoried features, publish TEST_READY.md. | none | DONE |
| M1 | UI Stability & Canvas Resilience | Fix `#cc-stage` / `#cc-body` collapse, in-place toggle styling, `.cc-stage-collapsed` smooth CSS height transitions, zero DOMExceptions. | none | DONE |
| M2 | BiDi Typography & Persistent HEX Color Picker | UAX #9 run segmentation in `model.js`, Noto Nastaliq Urdu fallbacks & descender clearance ($\ge 0.52 \times \text{fontSize}$), coupled pasteable HEX color picker with blur/tab persistence. | none | DONE |
| M3 | Cold-Boot Optimization & Backend Cache Parity | Lazy `loadView()`, ExtendScript fast-path (`initExtendScript(false)` resolving `F2-TC1`), View error boundaries, idle Whisper pre-warming, and WhisperX cache persistence in SQLite. | M1, M2 | DONE |
| M4 | Final Milestone: 100% E2E Pass & Adversarial Hardening | Phase 1: Pass 100% of E2E Test Suite (Tiers 1-4). Phase 2: Tier 5 adversarial coverage hardening with Challengers. | M1, M2, M3, E2E | DONE |

---

## Interface Contracts

### 1. View Loader & Main Shell Contract (`main.js` ↔ View Modules)
- `loadView(viewName: 'captions' | 'storyCut' | 'review' | 'agent'): Promise<ViewModule>`
  - Must lazy-load module on-demand with cache-busting.
  - Must wrap view mount in an `ErrorBoundary` catching unhandled render exceptions.
  - Must never block `DOMContentLoaded` or initial paint.
- `initExtendScript(forceReload: boolean = false): Promise<boolean>`
  - Cold boot must pass `forceReload: false`.
  - ExtendScript returns `{ success: true, scriptDir: string }` without reloading files if already configured.

### 2. Styling & Color Persistence Contract (`captions-view.js` ↔ `S.settings.style`)
- `ctlColor(path: string, label: string): string`
  - Emits `<div class="cc-color-group"><input type="color" ...><input type="text" class="cc-hex-input" ...></div>`.
  - Normalizes any input (`#ffffff`, `ffffff`, `#fff`, `rgb(...)`) to standard `#RRGGBB`.
  - Commits synchronously to `setPath(S.settings, path, normalizedHex)` on input, change, blur, and tab switch.
  - Immediately dispatches `drawScene()` without triggering DOM recreation or `renderBody()`.

### 3. BiDi Segmentation Contract (`captions/model.js` ↔ `captions/render.js`)
- `buildVisualLines(line: LineObject, textMeasurer: Measurer): VisualWordItem[]`
  - Segments line tokens into directional runs (LTR runs vs RTL runs).
  - RTL runs step position right-to-left: $x \leftarrow x - \text{runWidth}$.
  - Words within an embedded LTR run step left-to-right: $x_{\text{word}} \leftarrow x_{\text{run}} + \text{offset}$, maintaining logical reading order for Latin/English words.
  - Computes `descentHeadroom = Math.max(descent, fontSize * 0.52)` when RTL or Nastaliq is detected.

### 4. Background Whisper Pre-warming Contract (`backend/main.py` ↔ `backend/services/whisper_service.py`)
- `GET /health` and `POST /api/warmup`:
  - Returns `{"status": "ok", "model_loaded": boolean, "gpu_available": boolean}`.
  - Asynchronously schedules background model weight loading on idle thread with `BELOW_NORMAL_PRIORITY_CLASS`.
  - Does not block HTTP event loop or CEP requests.

### 5. Transcription Cache Contract (`backend/routes/captions.py` ↔ `whisper_service.py`)
- `transcribe_audio(file_path: str, options: dict) -> TranscriptResult`:
  - Computes unified SHA-256 media fingerprint.
  - Checks SQLite cache registry before transcription.
  - On cache miss, upon completion of WhisperX / Stable-TS, executes `_save_transcript_cache(fingerprint, transcript_result)` and commits to SQLite.
  - Subsequent requests with same audio fingerprint return cached `TranscriptResult` in $< 100\text{ms}$.

---

## Code Layout
- `cep-panel/client/src/main.js`: CEP panel entry point, tab switching, lazy module loader.
- `cep-panel/client/src/extendscript.js`: CSInterface bridge and ExtendScript IPC calls.
- `cep-panel/client/src/captions-view.js`: Captions controller, DOM events, UI controls, color picker.
- `cep-panel/client/src/captions/model.js`: Caption timing, word layout, BiDi directional run segmentation.
- `cep-panel/client/src/captions/render.js`: Canvas drawing engine, font fallbacks, Nastaliq descenders, color blending.
- `cep-panel/client/src/captions/fonts.js`: Font loading, metric calculation, persistent memoized text measurer.
- `cep-panel/client/styles/captions.css`: Layout sizing, `#cc-stage`, `#cc-body`, color picker styles.
- `cep-panel/extendscript/index.jsx`: ExtendScript router and module loader.
- `backend/main.py`: FastAPI application server and lifespan startup.
- `backend/routes/captions.py`: Transcription and caption generation endpoints, cache persistence.
- `backend/services/whisper_service.py`: Whisper engine cascade, pre-warming, cache registry.
- `tests/`: Automated unit and integration tests (Node, JSX, Pytest).
