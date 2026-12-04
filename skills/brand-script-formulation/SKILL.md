---
name: brand-script-formulation
description: >-
  Complete transcription, raw-footage audit, and video scriptwriting engine for EditFlow AI.
  Use automatically whenever the user asks to transcribe footage, write or revise video scripts,
  create paid social / Meta (Facebook & Instagram Reels/Stories) ads, donation or fundraising ads,
  documentary/story campaign videos, hooks, CTAs, Meta Ads Manager copy, 3-slot bottom banners,
  or EditFlow-ready Markdown cut lists.
---

# Brand Script Formulation

Use this skill alongside `editflow-controller`. This skill owns transcription fidelity, source-truth verification, hook/body/CTA architecture, paid ad structures, campaign story archetypes, and EditFlow-parser-compliant Markdown formatting. `editflow-controller` owns project discovery, Visual Library search, `.editflow.json` packaging, and user-requested Premiere assembly.

---

## 1. Start With the Brief, Brand & Project Context

1. Identify the active brand and dated production project via `editflow_project_context(project_folder=...)` (or `editflow_list_projects(brand=...)` if ambiguous).
2. Read the active brand's instructions (`AGENTS.md`, `brand.editflow.json`, workflow/profile docs, and any linked campaign brief). **The campaign brief and active brand rules always override generic examples in this skill.** Never carry claims, religious/cultural phrasing, cast rules, CTAs, or visual styles from one brand into another.
3. Inspect existing transcripts, raw media, and relevant same-brand past scripts (`editflow_script_catalog`). Previous scripts provide campaign voice and history — they are **never** proof that a quote exists in current footage.
4. Confirm deliverables, count, target runtime, funnel goal, aspect ratio, tone, CTA/URL, and whether the user wants scripts only or also assembly. Infer clear items from the brief; ask only for consequential missing choices.

---

## 2. Transcription, Word-Level Evidence & Raw Media Audit

- **Reuse valid transcripts:** Do not retranscribe when an existing word-level transcript matches the current source file and revision.
- **Transcribe cleanly when needed:** Use the user's named/installed tool when accessible, otherwise EditFlow's configured transcription route. Record the actual engine, model, language, and source file in metadata/headers; never claim an engine that was not run.
- **Preserve raw ASR separately from corrections:** Never silently rewrite a raw machine transcript to disguise edits. Document meaningful ASR spelling normalizations transparently inside script notes (e.g., proper nouns, technical/domain terms).
- **Audit raw camera masters only:** Inspect source paths before scripting. **Never cut from pre-rendered exports, social downloads, or baked voiceover mixes** (`Final/`, `Exports/`) when raw camera originals exist.
- **Verify every cut against word-level timestamps:**
  - Keep exact absolute source paths and source-relative `IN → OUT` timestamps (`MM:SS.ms → MM:SS.ms`).
  - Segment-only timestamps are approximate — never invent hundredth-second precision from them, and flag uncertain lines for listening review.
  - Catch vocal stutters/repeats (e.g., *"into our, in our"*) and split them into clean micro-join rows (`1a`, `1b`) with a planned Track V2 B-roll cover over the splice.
  - Exclude off-camera crew prompts or background speakers from dialogue ranges.
- **Verbatim dialogue integrity:** Dialogue cuts must quote what the speaker actually said — never paraphrase recorded speech, merge different speakers into one quote, or drop spoken words from captions. If newly written non-dialogue voiceover is needed, label it explicitly as `Generated VO` and keep it separate from quoted footage.

---

## 3. Built-In Script Structures (Select by Campaign Goal)

Produce **exactly** the number, duration, and style of scripts requested. Never force a 3-script quota or rigid template when the brief specifies otherwise.

### Structure A — Paid Social / Meta Direct-Response Video Ads (Reels, Stories & Feed)

Use this funnel-tiered architecture whenever writing paid conversion, fundraising, or performance video ads. Across a multi-ad batch, **never paraphrase one script** — give every ad a distinct opening hook, narrative spine, and closing ask with **zero quote overlap**.

| Funnel Tier | Target Length | Core Spine (Hook → Body → CTA) |
| :--- | :--- | :--- |
| **BOFU Direct Conversion / Urgency** | `20–32s` | `0–3s` **Cold-Open Hook** (zero greetings/warm-ups; lead immediately with the highest-stakes emotional, spiritual, or pain-point line) → **Immediate Tangible Proof** (where every dollar/unit goes right now) → **Emotional Beneficiary / Family Multiplier** (self, family, community) → **Price-Anchor Objection Crusher** (`high anchor → mid anchor → ultra-low entry`, e.g., `$5,000 → half → $10`) → **3-Beat Closing CTA** (perpetual payoff + explicit action/donation verb + scarcity/FOMO punch). |
| **MOFU Scarcity & Live Progress Proof** | `30–45s` | `0–3s` **Loss-Aversion / Closing-Window Hook** (what is happening right now before the window closes) → **Current Active-Stage Proof ONLY** (show the live current milestone; never lead with outdated completed stages unless explicitly framed as completed history) → **Direct Allocation Transparency** → **Explicit Contribution & Legacy CTA**. |
| **TOFU Flagship Story / Trust-Builder** | `45–60s` | `0–3s` **Raw On-Site Authenticity Hook** (visceral real-world transparency proving responsibility) → **4-Stage Retention Escalation** (behind-the-scenes proof → physical scale/metrics → real demand/audience number → deep identity/generational urgency) → **Active Ongoing-Expense / Momentum CTA**. |
| **Recurring / Monthly Donor** | `25–55s` | `0–3s` **Habit Pattern-Interrupt Triple Hook** (*"We don't just do X once..."*) → **Continuous Progress = Continuous Giving Bridge** → **Low-Friction Recurring Social Proof** (e.g., `$1/day` consistent supporter) → **Optional Verified Authority / Citation On-Screen Card** (trim confusing sub-clauses cleanly) → **Continuous Payoff + Ongoing Expense CTA**. |

**Paid Ad Non-Negotiables:**
1. **0–3s Cold Open:** Never open a paid social ad with a greeting, intro, or slow throat-clearing. Start directly on the scroll-stopping claim with motion or zoom (`100→110%`) and a face-safe hook banner (`Y: 1380–1580`).
2. **Current-Stage Fidelity:** Always verify which phase/offer is *currently active* before quoting older stages or superseded details.
3. **Zero Soft Endings:** Every paid ad **must** close on an explicit action or donation verb (`Donate`, `Contribute`, `Support`, `Give`, `Join`, `Book`, `Claim`) — never trail off on a passive description.
4. **Surgical Revisions:** When the user asks to swap a single beat or ending, perform a surgical cue-level replacement and recalculate timeline math to `0.00s` — do not rewrite approved sections.

---

### Structure B — Classic Campaign Story Archetypes (Documentary / Organic Multi-Video Trios)

Use when the brief calls for an organic or documentary multi-video story series built from interview/field transcripts:

1. **Archetype 1 — Visceral Ground Reality (Pain-Point / Crisis Cut):** Sensory obstacle hook (`0–5s`) → normal baseline/intent → concrete physical bottleneck → human cost/heartbreak → structural truth → urgent action CTA.
2. **Archetype 2 — Emotional Beneficiary & Mission (Growth & FOMO Cut):** Explosive growth/momentum hook → beneficiary reveal → frontline/guardian hardship → tangible capacity strain → direct support CTA with scarcity/mission urgency.
3. **Archetype 3 — Institutional Blueprint & Covenant (Scale & Authority Cut):** Leadership/authority hook → physical scale metrics → everyday community/customer voice → exact capital/strategic target → long-term partnership/covenant CTA.

**5-Bank Soundbite Mining (for Multi-Script Batches):** Extract verified quotes into 5 exclusive banks — **Hooks**, **Context & Scale**, **Problem & Friction**, **Philosophical Truth**, and **CTAs** — and lock each soundbite to a single script to enforce zero overlap.

---

### Optional Domain Preset — Nonprofit / Islamic Charity Fundraising

*Activate ONLY when the active brand or campaign brief is an Islamic nonprofit, masjid, or charity (never commercial clients):*
- Verify current construction/program stage (e.g., active rebar/concrete vs. completed excavation/caissons) before selecting takes.
- Leverage authentic spiritual hooks, parents/grandparents/children Sadaqah Jariyah framing, concrete price-tier anchors, and direct-to-ground transparency when present in verified footage.
- **ASR Watchlist:** Audit common mis-transcriptions (`risk` → `rizq`, `mother's side` → `madrasah`, `town much` → `town masjid`, `sadaqa` → `Sadaqah`, `inshallah`).
- **Scripture / Citation Cards:** Only cite verified Qur'an verses or Hadith directly relevant to the spoken line; trim tangled spoken clauses cleanly if a simpler verified line lands stronger.
- **Arabic Honorifics in Captions:** When rendering captions with Arabic honorifics (`سُبْحَانَهُ وَتَعَالَىٰ`, `صَلَّى اللهُ عَلَيْهِ وَسَلَّمَ`), keep every spoken English word intact and ensure proper HarfBuzz/DirectWrite RTL shaping.

---

## 4. Mandatory EditFlow-Parser-Compliant Script Format

Save editable Markdown scripts in `<Brand>/<YYYY-M-D Project>/Scripts/` using this exact schema so EditFlow's Rough Cut Compiler parses every A-roll cut and B-roll cue with zero errors:

````markdown
# Script [ID] ([Hook Code]) — "[Title]" ([XX.XXs] [Platform/Funnel Role]) - [Speaker(s)]
**Length:** [XX.XX] seconds
**Aspect Ratio:** 9:16 Vertical (1080x1920)
**Frame Rate:** 30 fps
**Funnel Stage:** [BOFU / MOFU / TOFU / Recurring / Organic Story]
**Concept:** [Concise numbered beat spine from 0s hook through CTA]
**Goal:** [Campaign objective]
**CTA:** [Action phrase + exact verified URL]
**Footage:** [Verified raw camera master filenames + planned Track V2 B-roll]
**Cast:**
- **[Speaker Name]** ([Beats covered])

> **Creative & Retention Engineering Notes:**
> - **0–3s Visual + Verbal Lock:** [Opening shot, framing, hook banner text in Y: 1380–1580]
> - **Surgical Micro-Joins:** [Any stutter trims split into 1a/1b + V2 B-roll cover]
> - **ASR Corrections:** [Any verified raw-transcript spelling fixes]
> - **Zero-Overlap Audit:** [Confirmation of distinct hooks/quotes/CTAs vs. sibling scripts]

---

## SEGMENTS & EDITING DIRECTION

**00:00.00–00:XX.XX | ACT 1: [ACT TITLE IN ALL-CAPS] — [SPEAKER]**
- **Visual & Framing Direction:** [Camera framing, safe-zone notes: face zone Y: 300–1350 clear, graphics Y: 1350–1720]
- **Visual Cue (for Track V2 B-Roll):** [Specific visual keywords matching real raw footage or labeled generated/unmade ideas]
- **Audio — [Speaker] (`[Clip.MP4]` `MM:SS.ms → MM:SS.ms`):**
  > "[Exact verbatim spoken quote from verified transcript]"
- **Source:** `[Transcript Path]` / [Speaker] / `MM:SS.ms–MM:SS.ms`
- **Caption:** `[VERBATIM SPOKEN CAPTION TEXT — ZERO DROPPED WORDS]`

---

### CUT LIST (total XX.XXs):

| # | Person | Source file | Cut IN → OUT | Yields | Timeline | Quote / Dialogue | Role / Notes |
|---|---|---|---|---|---|---|---|
| 1a | **[Speaker]** | `D:\MARKETING\...\Raw\C5528.MP4` | `00:53.20 → 01:00.90` | 7.70s | 00:00.00–00:07.70 | "[Exact verbatim quote]" | 0–3s Hook (Zoom In 100→110%) |
| 1b | **[Speaker]** | `D:\MARKETING\...\Raw\C5528.MP4` | `01:01.80 → 01:06.46` | 4.66s | 00:07.70–00:12.36 | "[Continuation after stutter trim]" | Covers stutter join under V2 B-roll |
````

**CUT LIST Golden Rules (Strict):**
1. **Exact 8-column header:** `| # | Person | Source file | Cut IN → OUT | Yields | Timeline | Quote / Dialogue | Role / Notes |`.
2. **Exact absolute source file paths** in `Source file` (e.g., `` `D:\MARKETING\...\C5528.MP4` ``) — bare filenames trigger `source_unresolved` during `compile-script` / `prepare-edit`. Never put `.json` or `.srt` in `Source file`.
3. **One cut per row:** Split micro-joins into `1a`, `1b`, `4a`, `4b`.
4. **Exact timecodes & math:** Use `MM:SS.ms → MM:SS.ms`; sum of `Yields` must equal total runtime to `0.00s` (note any intentional breath/tail).
5. **Verbatim quotes in quotation marks (`"..."`)** in `Quote / Dialogue`.

### Post-Table Paid Ad Deployment Block (Include for Paid Social Ads)

Place this block **strictly AFTER the `CUT LIST` table** so it never interferes with EditFlow's table parser:

````markdown
---

**Meta Ads Manager Copy (Ready to Paste — [Funnel Stage]):**
- **0–3s On-Screen Hook Banner (`Y: 1380–1580`):** `[SHORT ALL-CAPS HOOK LINE]`
- **Primary Text:**
  > [Hook quote]
  >
  > [Tangible current-stage proof + beneficiary value]
  >
  > [Price/friction crusher + explicit CTA]
- **Headline:** [≤ 40 chars punchy benefit/urgency line]
- **Description:** [Trust/credibility badge, e.g., 501(c)(3) Tax-Deductible • Brand Name]
- **CTA Button:** `[Donate Now / Learn More / Sign Up]` → `[Exact Verified URL]`

**3-Slot Persistent Bottom Banner Copy (`Y: 1350–1720`):**
- **Top Gold Kicker:** `[2–4 UPPERCASE WORDS — STAGE OR CAMPAIGN CONTEXT]`
- **2-Line Bold White Headline:** `[LINE 1 (2–4 WORDS)] / [LINE 2 (2–4 WORDS)]`
- **Bottom White Pill CTA:** `[ACTION VERB] • [BRANDDOMAIN.COM]`
````

---

## 5. Stage Boundaries & Final Pre-Delivery QA

- **Respect stage boundaries:** Writing a script does **not** authorize Premiere assembly, voiceover generation, caption rendering, or AI visual generation. Create a `.editflow.json` sidecar via `editflow_write_script_package` only when requested or preparing for compilation.
- **Visuals rule (when visual planning is requested):** Match suggestions to real raw library footage (distinguishing real clips from generated/unmade ideas), use **100% original raw source clips** (never exported intermediates), and vet candidates via contact sheets to catch watermarks or wrong construction/product stages.
- **Pre-Delivery QA Checklist:**
  - [ ] Active brand rules, vocabulary, URL, and current stage/offer verified.
  - [ ] Every spoken line verified verbatim against word-level transcript evidence (zero dropped words, zero paraphrasing).
  - [ ] All `Source file` paths are exact absolute paths to raw camera originals (zero `.json`/`.srt`, zero pre-rendered exports).
  - [ ] `Yields` and cumulative `Timeline` reconcile exactly to `0.00s`.
  - [ ] Paid ads open cold in `0–3s`, close with an explicit action/donation verb, and include ready-to-paste Meta Ads Manager copy + 3-slot bottom banner copy *below* the `CUT LIST`.
  - [ ] Multi-script batches have zero duplicate hooks, quotes, or CTAs.
  - [ ] Any phrases or timings needing human listening review are flagged explicitly.
