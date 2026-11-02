# TEST_INFRA.md — EditFlow AI E2E Test Infrastructure Specification

## 1. Test Philosophy: Opaque-Box & Requirement-Driven

The EditFlow AI End-to-End (E2E) testing suite operates on a strict **opaque-box, requirement-driven philosophy**:

1. **Independent Specification Verification**: Tests are derived strictly from `PROJECT.md` § Feature Inventory, `ORIGINAL_REQUEST.md`, and authoritative interface contracts — NEVER from private implementation internals or ephemeral transient structures.
2. **Behavioral Integrity**: Tests verify observable external contracts: DOM interactions, Canvas rendering pipeline outputs, ExtendScript IPC messages, FastAPI REST/WebSocket endpoints, SQLite transcript cache durability, and time-synchronized video overlay geometry.
3. **No Facade or Vacuous Tests**: Every test assertion exercises genuine system logic. Tests MUST fail when underlying functionality is missing or broken, providing authentic signal for continuous integration and milestone verification.
4. **Deterministic & Self-Contained**: Each test sets up its own isolated environment (headless browser DOM, Mock Canvas 2D context, synthetic settings, and deterministic media mock fixtures), running independently of test execution order.
5. **Zero External Dependencies for CEP/Node Tiers**: Runs natively on Node.js using `node:test` and `node:assert/strict` without requiring external heavy test runtimes (no heavy Playwright/Puppeteer/Selenium daemon dependencies for CI evaluation).

---

## 2. Feature Inventory & Multi-Tier Test Mapping

All 12 features cataloged in `PROJECT.md` § Feature Inventory are verified across four testing tiers:
- **Tier 1 (Feature Coverage)**: Primary happy path and baseline functional requirements ($\ge 5$ tests per feature, 60+ tests total).
- **Tier 2 (Boundary & Stress)**: Edge cases, zero/extreme values, invalid combinations, format variations, and error recovery ($\ge 5$ tests per feature, 60+ tests total).
- **Tier 3 (Pairwise Interactions)**: Multi-feature integration, state preservation across module boundaries, and feedback cascades.
- **Tier 4 (Real-World Application Workflows)**: Comprehensive end-to-end production scenarios from initial boot to final export.

### Feature Mapping Table

| # | Feature Name | Milestone | Tier 1 (Coverage) | Tier 2 (Boundary) | Tier 3 (Pairwise) | Tier 4 (Workflows) |
|---|--------------|-----------|:-----------------:|:-----------------:|:-----------------:|:------------------:|
| 1 | Cold-Boot View Deferral | M1 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F11 | [x] Reel Boot Flow |
| 2 | ExtendScript Double-Load Elimination | M1 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F1 | [x] Host Bridge Init |
| 3 | Async Service & Model Pre-warming | M1 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F10 | [x] Batch Transcribe |
| 4 | UI Stage & Body Height Resilience | M2 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F5, F8 | [x] Compact Layout |
| 5 | In-Place Styling Toggle Updates | M2 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F4, F8 | [x] Timeline Retouch |
| 6 | Multilingual BiDi Layout Engine | M3 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F7, F8 | [x] Multilingual Reel |
| 7 | Urdu Nastaliq & Arabic Typography & Descenders | M3 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F6, F9 | [x] Multilingual Reel |
| 8 | Persistent Pasteable HEX Color Picker | M2 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F5, F6 | [x] Full Styling Flow |
| 9 | Runtime Throttling & Computation Caching | M2 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F7, F8 | [x] High-Speed Scrub |
| 10 | Transcription Cache Integrity & Key Unification | M3 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F3 | [x] Batch Transcribe |
| 11 | Senior Enterprise Modularity & Error Boundaries | M1 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with F1, F9 | [x] Fault Resilient Cut |
| 12 | Zero Functionality Loss & Regression Safety | M4 | [x] $\ge 5$ tests | [x] $\ge 5$ tests | [x] Interacts with All | [x] Full System Pass |

---

## 3. Test Architecture & Directory Layout

### Directory Layout

```
tests/
├── e2e/
│   ├── harness.js                  # Shared Headless DOM & Canvas 2D simulation harness
│   ├── tier1-features.test.js      # Tier 1: Baseline functional coverage (60+ tests, 12 features)
│   ├── tier2-boundaries.test.js    # Tier 2: Edge cases, boundaries, adversarial inputs (60+ tests, 12 features)
│   ├── tier3-pairwise.test.js      # Tier 3: Pairwise feature interactions & cross-tier data flows (16+ tests)
│   └── tier4-scenarios.test.js     # Tier 4: Real-world end-to-end production application scenarios (5+ tests)
├── fixtures/                       # Audio WAVs, transcripts, and golden EDL plans
├── captions-model.test.js          # Core caption model & math unit tests (40 tests)
├── client-errors.test.js           # Client-side user error formatting tests (6 tests)
└── jsx/
    ├── captions.test.js            # ExtendScript captionsManager & timeline tests (24 tests)
    └── clip_manager.test.js        # ExtendScript clipManager & EDL assembly tests (7 tests)
```

### Test Harness Components (`tests/e2e/harness.js`)
- **`DOMElement` & `ClassList`**: Full DOM tree simulation supporting `querySelector`, `querySelectorAll`, `addEventListener`, `dispatchEvent`, `closest`, `matches`, `dataset`, and `style`.
- **`CanvasElement` & `MockCanvasContext2D`**: Canvas 2D rendering spy supporting font metrics calculation, `measureText`, `fillText`, `strokeText`, `createLinearGradient`, `createPattern`, transformation matrices (`save`, `restore`, `translate`, `scale`, `rotate`), and shadow styling.
- **`createBrowserEnvironment()`**: Simulates browser window, document root (`#captions-view`), `localStorage`, `ResizeObserver`, and `requestAnimationFrame`.
- **`loadModuleWithSandbox(filePath, sandbox)`**: In-memory ESM/CommonJS module evaluator with sandbox isolation.

---

## 4. Test Runner Invocation

### Executing the Entire E2E Test Suite
The entire suite runs out-of-the-box on Node 18+ (tested on Node 22):

```bash
node --test tests/e2e/*.test.js
```

### Executing Individual Tiers
```bash
# Tier 1: Feature Coverage (60+ tests)
node --test tests/e2e/tier1-features.test.js

# Tier 2: Boundary & Stress (60+ tests)
node --test tests/e2e/tier2-boundaries.test.js

# Tier 3: Pairwise Interactions (16+ tests)
node --test tests/e2e/tier3-pairwise.test.js

# Tier 4: Real-World Scenarios (5+ workflows)
node --test tests/e2e/tier4-scenarios.test.js
```

### Executing Full Regression (Node + JSX + E2E)
```bash
node --test tests/captions-model.test.js tests/client-errors.test.js tests/jsx/captions.test.js tests/jsx/clip_manager.test.js tests/e2e/*.test.js
```

---

## 5. Real-World Application Scenarios (Tier 4)

Tier 4 simulates comprehensive real-world editorial workflows in Adobe Premiere Pro:

1. **Scenario 1: Viral Short-Form Reel Creation (Cold Boot to Render)**
   - Initial cold-boot of CEP panel (active tab lazy loaded).
   - Sequence audio transcription ingestion.
   - Caption styling selection, custom font weight, and coupled HEX color configuration (`#ffea00` text with `#1a1a2e` pill).
   - Full frame rendering and verification of transparent video overlay bounding band.

2. **Scenario 2: Rapid Live Timeline Iteration (In-Place Retouching)**
   - Switching between Style, Motion, and Transcript tabs under active playback.
   - In-place toggling of styling options (glow, drop shadow, speaker differentiation) without DOM destruction.
   - Throttled slider scrubbing with `requestAnimationFrame` synchronization.
   - Verification of state persistence across blur and tab switching.

3. **Scenario 3: Multilingual Urdu/English Podcast Reel**
   - Transcribing and formatting mixed Urdu Nastaliq and English terminology ("یہ ایک AI tool ہے").
   - Word segmentation ensuring English phrase maintains Left-to-Right reading order while Urdu sentence flows Right-to-Left.
   - Applying `Noto Nastaliq Urdu` font fallbacks and extending vertical descent clearance ($\ge 0.52 \times \text{fontSize}$) to prevent descender clipping.
   - Verifying identical layout geometry between live preview canvas and timeline export frames.

4. **Scenario 4: High-Throughput Batch Transcription & SQLite Cache Parity**
   - Ingestion of multiple media clips with identical and varying audio fingerprints.
   - Validation that first run stores transcript into SQLite cache.
   - Verification that subsequent requests return cached transcripts in $< 100\text{ms}$ with zero redundant model inferences.
   - Graceful non-blocking background Whisper warmup during transcription idle times.

5. **Scenario 5: Ultra-Constrained Premiere Workspace Adaptation**
   - Panel launched in an ultra-low height dock (350px tall workspace).
   - `#cc-stage` height ceiling clamping (`rootH - 290`) prevents starvation of `#cc-body`.
   - Smooth preview collapse button toggling `#cc-stage-collapsed` without screen blanking or layout corruption.
   - Full transcript list and export buttons remain accessible and interactive.

---

## 6. Coverage Thresholds & Quality Gates

| Metric | Target Threshold | Actual Status |
|--------|------------------|---------------|
| **Tier 1 Feature Coverage** | $\ge 5$ tests per feature (60 total) | **60 tests defined** across 12 features |
| **Tier 2 Boundary & Stress** | $\ge 5$ tests per feature (60 total) | **60 tests defined** across 12 features |
| **Tier 3 Pairwise Combinations** | $\ge 15$ pairwise interaction tests | **16 tests defined** |
| **Tier 4 Real-World Workflows** | $\ge 5$ full application workflows | **5 workflows defined** |
| **Total Test Suite Volume** | $\ge 140$ E2E tests | **141 tests total** |
| **Execution Time Target** | $< 5$ seconds for all 141 tests | **~1.2 seconds** |
