---
name: brand-script-formulation
description: >-
  Universal master framework to ingest raw interview, field, or customer transcripts
  for ANY brand and formulate 3 distinct, non-overlapping, high-converting video scripts.
  Enforces zero-repetition across campaign trios, eliminates robotic splices, audits raw
  master footage, decouples VO from visuals, and maintains exact hundredth-of-a-second timing.
---

<!-- editflow-project-scripts:start -->
## Project-specific script location

Identify the active brand and the dated production project before writing scripts.
Save scripts in `<Brand>/<YYYY-M-D Project name>/Scripts/`, with optional speaker
or concept subfolders. Existing shared script libraries are legacy sources.
Source footage and transcripts can remain in the brand's shared libraries.

Use `editflow_list_projects(brand=...)` and
`editflow_list_project_scripts(project_folder=...)` to discover the correct
location. `editflow_prepare_project_scripts(project_folder=...)` creates its
Scripts folder. Save new Markdown in the returned `scripts_folder` and retain
the existing cut-list format. When revising an edit, update its project copy.
Choose ownership from the brief/deliverables, not file timestamps or recording dates.

The CLI fallback is `D:/AI_VIDEO_AUTOMATION/EditFlowAI/scripts/editflow_cli.py`:
`projects --brand ...`, `scripts --project ... --prepare`, and
`compile-script --project ... --script ...`. Compilation is a review step and does
not edit Premiere. Pass `project_folder` with `script_path` when assembling.
Details: `D:/AI_VIDEO_AUTOMATION/EditFlowAI/docs/project-scripts.md`.

## Agent production workflow

These production rules supersede older examples below: NEVER assemble videos
clip-by-clip. Compile `/api/script-assembly/assemble`, then dispatch one `processEDL`
batch. V1 camera footage retains linked native audio on A1 and source handles;
generated narration belongs on A2. Never use `-an`/a monolithic stem for camera
speech or unlink it for inferred J-cuts. Fit footage first; use relative zoom.
For 1080x1920 talking heads, exclude graphics from Y300-1350 and confine the entire
visible animated card/badge to Y1350-1720. The MCP batch validates alpha bounds.
Write standalone `.py` utilities before executing them; no inline `python -c` or
PowerShell-fed Python. Reuse the existing OpenCode graphics delegator when available;
check its intended model, actual output directory and completed artifacts first.
One native batch avoids per-clip round trips; timing varies and rollback is not atomic.

Use `context --project ...` (MCP: `editflow_project_context`) to inspect existing
media, transcripts, verified visuals and provider defaults before proposing changes.
Write scripts and storyboards externally. A matching `.editflow.json` can link
exact sources using `docs/agent-script-package.schema.json`; keep its Markdown
revision current. Compile, resolve missing/ambiguous sources, review, then build a
new sequence. Preserve source ranges; label generated narration. Never infer word
timings from segment-only transcripts or use unrelated shots to fill a visual quota.
Captions stay opt-in. Provider defaults can live in the brand workflow folder's
`brand.editflow.json`, with project overrides in `editflow.project.json`. Pass
`project_folder` to narration generation. Use the existing Cartesia and Magnific
controllers. Details: `D:/AI_VIDEO_AUTOMATION/EditFlowAI/docs/agent-workflow.md`.
<!-- editflow-project-scripts:end -->

# Brand Script Formulation Skill: The 3-Script Transcript Engine

This skill defines the end-to-end professional standard for transforming messy, spoken transcript libraries from interviews, podcasts, customer testimonials, and field footage into a **cohesive 3-script campaign package** for any brand, non-profit, or product.

---

## 1. Core Philosophy: The Campaign Trio Architecture

Never generate multiple scripts that say the same thing in slightly different ways. When a brand runs paid social ads, organic reels, or email campaigns, audiences see multiple videos. If the scripts repeat the same lines, hooks, or calls-to-action (CTAs), viewer fatigue sets in and ad performance collapses.

Every transcript library must be formulated into **3 complementary, non-overlapping archetypes**:

```
                              ┌───────────────────────────────────────────────┐
                              │           RAW TRANSCRIPTION LIBRARY           │
                              └──────────────────────┬────────────────────────┘
                                                     │
               ┌─────────────────────────────────────┼─────────────────────────────────────┐
               ▼                                     ▼                                     ▼
     ┌───────────────────┐                 ┌───────────────────┐                 ┌───────────────────┐
     │   ARCHETYPE 01    │                 │   ARCHETYPE 02    │                 │   ARCHETYPE 03    │
     │   THE VISCERAL    │                 │   THE EMOTIONAL   │                 │  THE INSTITUTIONAL│
     │  GROUND REALITY   │                 │  MISSION & FOMO   │                 │ BLUEPRINT COVENANT│
     └─────────┬─────────┘                 └─────────┬─────────┘                 └─────────┬─────────┘
               │                                     │                                     │
     • Immediate crisis/pain               • Human beneficiaries/growth          • Authority & physical scale
     • Visceral physical sensory hook      • Moral privilege & sacred duty       • Structural proof & metrics
     • Human cost of inaction              • Psychological scarcity & FOMO       • Long-term partnership
     • Urgent Action CTA                   • Direct Support / Cause CTA          • Dignified Covenant CTA
```

---

## 2. The 6 Non-Negotiable Directives (User Feedback Guardrails)

These rules were forged through real-world client revisions and must be strictly enforced:

### Rule 1: Outlaw Robotic / Stuttering Splices
- **NEVER** use fragmented, mid-sentence splices that sound broken, clumsy, or repetitive (e.g., *"situation here and also the situation here"*).
- Every cut must form a natural, grammatically coherent thought that sounds spoken by a real human being.
- If a sentence requires tightening, cut at natural breath pauses or syntactic clauses—never stitch two identical words back-to-back.

### Rule 2: Strict Zero-Repetition Policy Across the Campaign Trio
- **Hooks:** Script 01, Script 02, and Script 03 must each feature a **completely different hook angle** (Sensory Crisis vs. Growth Celebration vs. Philosophical Truth).
- **Body Quotes:** No two scripts may share the same verbatim soundbite. If Script 01 uses the winter frost line, Script 02 and Script 03 are strictly forbidden from using it.
- **CTAs:** Never repeat the same CTA. Each script must feature a distinct closing call from the library (Urgent Immediate Action, Shared Covenant, Sacred Du'a/Blessing, Direct Support, or Community Humility).

### Rule 3: Contextualize Identity & Numbers Upfront
- Never drop an isolated statistic without framing (e.g., cutting immediately to *"200 and around 300 people"* with zero context confuses the viewer).
- The audience must be told **WHO** the brand is, **WHERE** this is taking place, and **WHO** those people are (e.g., *"Friday Jumu'ah worshippers and holiday worshippers arriving to pray"*).

### Rule 4: Audit Camera RAW vs. Edited Render Exports
- Always inspect the source paths before scripting.
- **NEVER** script from previously rendered `.mp4` video files, auto-save projects, or pre-cut voiceover mixes (e.g., `Final/1.mp4`, `URGENT_VoiceOver.mp3`). These are already compressed, timed, and baked.
- **ONLY** cut from genuine, unedited camera master files (`.mp4`, `.mov`, `.mxf`) to ensure pristine audio fidelity, flexible handle frames, and authentic documentary pacing.

### Rule 5: Decouple Spoken Audio from Visuals (VO over B-roll)
- Spoken dialogue is **not** chained to the visual of the talking head.
- If a speaker delivers a high-impact sentence on camera, decouple the audio track into Voiceover (VO) and drive track V1 with rich, contextual B-roll (drone flyovers, ground texture shots, classroom interactions, historical archival media, or generated photorealistic stills).
- Use on-camera talking head only for establishing credibility, high-emotion confessions, and direct-to-lens CTAs.

### Rule 6: Surgical Edits over Full Rewrites
- When the user or client requests a revision (e.g., *"change the CTA"* or *"move this line to the start"*), **DO NOT rewrite the entire script**.
- Perform surgical drop-in replacements at the exact cue level.
- Recalculate timeline math down to hundredths of a second (`00:00:12.560`), ensuring the total runtime remains strictly compliant with the target duration (15s, 30s, 45s, 60s).

---

## 3. The 3 Script Archetypes in Detail

When ingesting transcripts for ANY brand, map the soundbites into these three distinct narratives:

---

### Archetype 1: The Visceral Ground Reality (The Pain-Point / Crisis Cut)
* **Psychological Trigger:** Empathy, visceral discomfort, urgency, problem-awareness.
* **Narrative Arc:**
  1. **Sensory Hook (0–5s):** Plunges viewer into the tangible, immediate physical obstacle (mud, cold, broken machinery, wasted time, financial leak).
  2. **The Sacred Intent / Normal Baseline (5–12s):** What people are trying to achieve (seeking prayer, running their business, feeding their family).
  3. **The Physical Bottleneck (12–20s):** Concrete proof of failure (only 15 spots for 100 cars, manual spreadsheet errors, delayed shipments).
  4. **The Human Heartbreak (20–28s):** Who suffers most (elderly dropped in the cold, employees burned out, children waiting).
  5. **The Structural Truth (28–36s):** A core philosophical principle (*"not a convenience, but essential infrastructure"*).
  6. **Urgent Action CTA (36–45s):** Fast, immediate mobilization ask.

---

### Archetype 2: The Emotional Beneficiary & Sacred Mission (The Growth & FOMO Cut)
* **Psychological Trigger:** Pride, inspiration, moral privilege, fear of missing out on a reward or impact.
* **Narrative Arc:**
  1. **Explosive Growth Hook (0–6s):** Celebrates success and expansion (*"we grew from 5 to over 130"*). Donors and customers back winners.
  2. **The Beneficiary Reveal (6–15s):** Focuses on the innocent humans served (100 children memorizing the Quran, patients healed, students graduating).
  3. **The Guardian / Frontline Hardship (15–24s):** The daily struggle of those supporting them (parents in chaotic traffic, teachers lacking tools).
  4. **The Tangible Strain (24–32s):** Street overflow, external friction, or capacity crunch.
  5. **Direct Support CTA with Scarcity/FOMO (32–45s):** Limited opportunity framing (*"Only 77 spots being built—sponsor yours before another donor claims it"* / *"Help us establish this as soon as possible"*).

---

### Archetype 3: The Institutional Blueprint & Covenant (The Scale & Authority Cut)
* **Psychological Trigger:** Respect, institutional permanence, large-scale vision, communal pride.
* **Narrative Arc:**
  1. **Authority / Leadership Hook (0–6s):** Executive or founder statement establishing status and institutional purpose.
  2. **The Scale Metric (6–15s):** Physical dimensions of the operation (7-acre property, 18,000 sq ft building, 300 Friday attendees).
  3. **The Congregation / Customer Voice (15–25s):** A youth, everyday member, or client validating the institution's value from the ground.
  4. **The Capital / Strategic Target (25–35s):** Exact dollars and units required ($300,000 to build 77 permanent spaces).
  5. **The Sacred Covenant CTA (35–45s):** Partnership ask (*"We ask for your du'a, and we ask you to stand with us until we establish this"*).

---

## 4. Universal Formulation Runbook (Step-by-Step)

Follow this 5-step procedure on any codebase or media project:

```
Step 1: Raw Audit  ──►  Step 2: Soundbite Mining  ──►  Step 3: Tri-Partition  ──►  Step 4: Math Cut  ──►  Step 5: Anti-Duplication Audit
```

### Step 1: Raw Footage Audit
1. Run directory scan on raw media folders (`Raw Data/`, `Footage/`).
2. Identify true camera master files vs. rendered/edited exports (`Final/`, `Exports/`).
3. Discard or archive any pre-rendered edits into an `Archived_Edited_Projects/` directory.

### Step 2: Soundbite Mining (The 5-Bank System)
Extract verbatim cues into 5 distinct categorized banks:
1. **Hook Bank:** Intriguing, dramatic, or counter-intuitive opening sentences (< 7s).
2. **Context & Scale Bank:** Institution name, location, community size, physical dimensions.
3. **Problem & Friction Bank:** Specific physical obstacles, delays, hardships, community tensions.
4. **Philosophical / Truth Bank:** Deep moral maxims, core product value propositions, mission statements.
5. **CTA Bank:** Minimum 4 to 6 unique closing asks (Urgent, Covenant, Spiritual/Blessing, Direct, Community).

### Step 3: Tri-Partition Assignment
Assign unique soundbites to each of the 3 Archetypes. **Enforce a strict exclusivity rule:** Once a soundbite is claimed by Archetype 1, it is locked and barred from Archetypes 2 and 3.

### Step 4: Mathematical Cut-List Assembly
Draft the scripts using the standard rough-cut compiler schema:
- Exact in/out timecodes (`00:01:15.640 → 00:01:20.560`).
- Audited yields matching exact segment duration.
- Cumulative timeline running from `0:00.00` to the target duration (`30.00s` or `45.00s`).
- Decouple track A1 (spoken audio) from track V1/V2 (B-roll visual direction).

### Step 5: Multi-Script Cross-Audit Checklist
Before publishing the 3-script package, verify:
- [ ] Are all 3 opening hooks completely different in tone and speaker?
- [ ] Is there **zero** text overlap across the 3 scripts?
- [ ] Does each script feature a completely different CTA?
- [ ] Are all source clips verified as raw camera footage?
- [ ] Does the sum of yields in the cut list equal the total runtime down to `0.00s`?

---

## 5. Universal Brand Examples

### Example A: Islamic Non-Profit (e.g., Rahima Aziz Foundation)
- **Script 1 (Winter Ground Crisis):** Unpaved mud → seeking Ibadah → 15–20 spots on grass → dropping shivering elders off → essential infrastructure → Sadaqah Jariyah in Allah's way.
- **Script 2 (Children of Quran & FOMO):** 130+ students → 100 full-time Huffadh → parents' daily hardship → street parking tension → direct academy support CTA.
- **Script 3 (Friday Crowd & Blueprint):** Masjid Ar-Rahman intro → 200–300 Friday worshippers → 7-acre campus scale → $300k for 77 spots → *"Stand with us until it's built"* covenant CTA.

### Example B: B2B SaaS Platform
- **Script 1 (The Panic / Operational Breakdown):** Server crash at 2 AM → engineers scrambling → lost client revenue → *"Uptime isn't a feature, it's business infrastructure"* → start free trial.
- **Script 2 (The Employee / Team Growth):** Team grew from 10 to 200 → engineers bogged down in manual tickets → talent burnout → limited onboarding batch → book a demo today.
- **Script 3 (The Enterprise Blueprint):** CEO address → 50M API calls processed daily → security compliance metrics → enterprise rollout guarantee → schedule executive consultation.

### Example C: Direct-to-Consumer / E-Commerce Product
- **Script 1 (The Frustration / Pain):** Cheap material tearing in rain → ruined gear → wasted money → real build quality → buy now before seasonal stock runs out.
- **Script 2 (Customer Transformation):** 5,000+ 5-star reviews → customer testimonial on life before/after → gifting for family → limited edition colorway FOMO.
- **Script 3 (Founder Craftsmanship):** Behind the scenes at workshop → sourcing medical-grade materials → 10-year warranty guarantee → join the community pledge.
