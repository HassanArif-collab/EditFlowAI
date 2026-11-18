---
name: brand-script-formulation
description: Transcribe and turn brand footage and verified transcripts into accurate, engaging, brand-aware video scripts for EditFlow. Use when a user asks to transcribe, write, revise, or format video scripts.
---

# Brand Script Formulation

Use this skill with the EditFlow Controller skill. This skill handles source truth and creative writing; the controller handles project discovery, files, EditFlow packages, and optional assembly.

## Start with the brief and project

1. Identify the brand and dated production project from the user's paths or EditFlow project context. If either is ambiguous, inspect available projects before asking.
2. Read the active brand instructions (`AGENTS.md`, brand workflow/profile files, and any linked campaign brief). The campaign brief and brand-specific rules control over generic examples in this skill. Never carry a rule, claim, cast restriction, CTA, or visual style from another brand into this campaign.
3. Inspect the project context, existing transcripts, raw footage, and relevant same-brand script references. Previous scripts provide style and campaign history; they are not proof that a quote appears in current footage.
4. Confirm the requested deliverables, count, runtime, audience, platform/aspect ratio, tone, CTA, and whether the user wants files only or also assembly. Infer from the brief where clear; ask only for consequential missing choices.

## Transcription and source accuracy

- Reuse a current transcript when its source file and revision match the footage. Do not retranscribe merely to repeat work.
- If transcription is requested and needed, use the user's named/installed transcription tool when accessible; otherwise use the configured EditFlow transcription route. Record the actual engine, model, language, and source in transcript metadata or a short header. Never claim an engine was used unless the output reports it.
- Preserve the machine transcript as the raw record. Put punctuation, spelling, proper-name normalization, or corrections in a separate reviewed transcript or script. Make meaningful word corrections traceable; do not silently make a polished rewrite look like verbatim ASR.
- Verify selected dialogue against word-timed evidence and the actual source. Keep exact source paths and source-relative in/out times. Segment-only timing is approximate; do not invent hundredth/frame precision from it. Mark uncertain wording or timing for review.
- Dialogue scripts quote what the speaker actually said. Do not silently repair grammar, combine separate speakers into a quote, remove a repeated word that affects the edit, or manufacture missing speech. A non-dialogue voiceover may be newly written, but label it clearly as generated narration and keep it separate from quoted footage.

## Write to the requested campaign

- Produce exactly the number and duration of scripts requested. Do not impose a default three-script package or fixed archetypes.
- Give each requested video a distinct opening hook within its first 2–3 seconds when appropriate, then a clear narrative progression and the brand-approved CTA. For multiple videos, avoid reusing the same hook, quote, or CTA unless the user requests a consistent campaign line.
- Build emotional force from verified human impact, place, need, purpose, or progress. Use figures, dates, event details, construction claims, urgency, scarcity, and donation language only when supplied or verified in the project's sources.
- Keep edits speakable and coherent. Prefer complete thoughts and natural breaths; do not create choppy mid-sentence joins. Fit duration by selecting verified phrases and measuring their actual source ranges, not by inventing faster delivery or false timestamps.
- Follow the requested tone and platform. Suggest visuals only when requested; visual suggestions must match the words and available footage. Identify whether each suggestion is real library/raw footage, generated media, or an idea requiring new assets.

## Deliverables

- Save editable scripts as Markdown in the active project's canonical `Scripts` folder returned by EditFlow context. Do not save new campaign scripts into a shared legacy library unless explicitly asked.
- Use the repository's established cut-list format. Include title/concept, target duration and aspect ratio when known, CTA, and a table with line number, speaker, exact source file, source IN→OUT, measured yield, cumulative timeline, verbatim dialogue/VO label, and concise edit notes.
- Use exact hundredth-second or frame-accurate ranges only when supported by source evidence. Ensure cut yield and timeline math reconcile with the requested duration; show any intentional pause/tail.
- Create a matching `.editflow.json` sidecar only if the user wants EditFlow compilation/assembly or requests the package. Validate it against `docs/agent-script-package.schema.json` and refresh its Markdown revision through the package writer.
- Do not assemble, create a Premiere sequence, generate a voiceover, or generate visuals merely because a script is ready. Those are separate actions requiring the user's request.

## Final review

Before delivery, check spelling against brand vocabulary, quote accuracy, source paths, timing evidence, hook/CTA, script distinctness, runtime math, and consistency with the active brief. State what remains unverified, such as a phrase needing listening review.
