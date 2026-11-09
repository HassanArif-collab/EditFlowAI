"""Read-only media QA and narrowly scoped production reference repair.

Never imports the Premiere bridge or executes script54_production.py.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

P = Path('D:/MARKETING/Jamia Masjid Chicago/2026-10-30 Video for 501(c)(3)')
O = P / 'Script54_Production'
Q = O / 'QA'
V = P / 'Finals/v3.mp4'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(name, value):
    Q.mkdir(exist_ok=True)
    (Q / name).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')


def run(args):
    return subprocess.run(args, capture_output=True, check=True)


def evidence():
    for name in ['assembly-result.json', 'final-sequence-state.json',
                 'saved-final-verification.json', 'native-inspection.json',
                 'excerpt-alignments.json', 'raw-alignments.json',
                 'Graphics/manifest.json', 'opencode-session.json']:
        value = read(O / name)
        if name.endswith('alignments.json'):
            result = [{'index': v['index'], 'source': v['source_file'],
                       'offset': v['excerpt_offset'], 'model': v['model'],
                       'words': len(v.get('words', [])),
                       'first_words': v.get('words', [])[:2],
                       'last_words': v.get('words', [])[-2:]} for v in value]
        elif name == 'assembly-result.json':
            result = {k: v for k, v in value.items() if k != 'result'}
            res = value.get('result', {})
            result['result_keys'] = list(res) if isinstance(res, dict) else type(res).__name__
            if isinstance(res, dict):
                result['summary'] = {k: v for k, v in res.items() if k not in ['results', 'operations']}
                result['operations_successful'] = sum(x.get('success') is True for x in res.get('results', []))
        elif name == 'native-inspection.json':
            res = value.get('result', value)
            result = {'name': res.get('name'), 'clips': [
                {k: v for k, v in c.items() if k != 'components'} for c in res.get('clips', [])]}
        elif name == 'final-sequence-state.json':
            res=value.get('result',value)
            result={k:v for k,v in res.items() if k not in ['tracks','videoTracks','audioTracks']}
        elif name == 'Graphics/manifest.json':
            result=dict(checks=value.get('checks'),assets=[dict(name=x['name'],frames=x['frames_decoded'],bounds=x['alpha_bbox_all_frames_xyxy'],checks=x['checks']) for x in value['assets']])
        elif name == 'opencode-session.json':
            result = value
        else:
            result = value
        print('\nFILE', name, json.dumps(result, ensure_ascii=False))


def qa():
    import numpy as np
    from PIL import Image, ImageDraw
    Q.mkdir(exist_ok=True)
    probe = json.loads(run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(V)]).stdout)
    save('v3-ffprobe.json', probe)
    dur = float(probe['format']['duration'])
    raw = run(['ffmpeg', '-v', 'error', '-i', str(V), '-vn', '-ac', '2', '-ar', '48000', '-f', 'f32le', '-']).stdout
    audio = np.frombuffer(raw, dtype='<f4').reshape(-1, 2)
    rms = np.sqrt(np.mean(audio.astype(np.float64)**2, axis=0))
    peak = np.max(np.abs(audio), axis=0)
    block = 4800
    blockrms = np.array([np.sqrt(np.mean(audio[i:i+block].astype(np.float64)**2)) for i in range(0, len(audio), block)])
    quiet = np.where(blockrms < 10**(-45/20))[0]
    ranges = []
    for n in quiet:
        if ranges and abs(ranges[-1][1] - n*.1) < .001:
            ranges[-1][1] = round((n+1)*.1, 2)
        else:
            ranges.append([round(n*.1, 2), round((n+1)*.1, 2)])
    metrics = dict(duration=dur, bytes=V.stat().st_size,
                   modified=V.stat().st_mtime, decoded_samples_per_channel=len(audio),
                   sample_peak_dbfs=(20*np.log10(np.maximum(peak, 1e-15))).tolist(),
                   rms_dbfs=(20*np.log10(np.maximum(rms, 1e-15))).tolist(),
                   samples_at_or_above_full_scale=np.sum(np.abs(audio) >= 1, axis=0).tolist(),
                   quiet_ranges_below_minus45_dbfs=ranges)
    loud = run(['ffmpeg', '-hide_banner', '-i', str(V), '-vn', '-af', 'loudnorm=I=-16:TP=-1:LRA=11:print_format=json', '-f', 'null', '-']).stderr.decode(errors='replace')
    (Q/'v3-loudness.log').write_text(loud, encoding='utf-8')
    match = re.search(r'\{\s*"input_i".*?\}', loud, re.S)
    if match:
        metrics['loudnorm_analysis'] = json.loads(match.group())
    # Decode every frame while checking black/frozen runs; this does not alter media.
    video = run(['ffmpeg', '-hide_banner', '-i', str(V), '-an', '-vf', 'blackdetect=d=0.1:pix_th=0.10,freezedetect=n=-50dB:d=0.5', '-f', 'null', '-']).stderr.decode(errors='replace')
    (Q/'v3-decode.log').write_text(video, encoding='utf-8')
    metrics['black_freeze_events'] = [line for line in video.splitlines() if any(x in line for x in ['black_start:', 'freeze_start:', 'freeze_end:', 'freeze_duration:'])]
    for start in (0, 20):
        frames = []
        for t in range(start, min(start+20, int(dur)+1)):
            dest = Q/f'v3-{t:02}.jpg'
            run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', str(V), '-frames:v', '1', '-vf', 'scale=216:384', str(dest)])
            frames.append((t, Image.open(dest).copy()))
        sheet = Image.new('RGB', (1080, 408*4), '#e5e5e5')
        draw = ImageDraw.Draw(sheet)
        for j, (t, frame) in enumerate(frames):
            x=j%5*216; y=j//5*408
            sheet.paste(frame, (x, y)); draw.text((x+6, y+388), f'{t:.1f} s', fill='black')
        sheet.save(Q/f'v3-contact-{start:02}.jpg', quality=93)
    run(['ffmpeg', '-v', 'error', '-y', '-i', str(V), '-vn', '-ac', '1', '-ar', '16000', str(Q/'v3-audio.wav')])
    save('v3-qa-metrics.json', metrics)
    print(json.dumps(metrics, indent=2))


def asr():
    from faster_whisper import WhisperModel
    model=WhisperModel('small', device='cpu', compute_type='int8', cpu_threads=8, local_files_only=True)
    segments, info=model.transcribe(str(Q/'v3-audio.wav'), language='en', word_timestamps=True, beam_size=5, condition_on_previous_text=False)
    data=[dict(start=s.start,end=s.end,text=s.text,words=[dict(word=w.word,start=w.start,end=w.end,probability=w.probability) for w in (s.words or [])]) for s in segments]
    save('v3-local-asr.json', dict(model='faster-whisper-small-local', purpose='review export speech continuity; approximate timing, not edit instructions', segments=data))
    for s in data:
        print(f"{s['start']:.2f}-{s['end']:.2f} {s['text']}")


def repair():
    md=P/'Scripts/Script54_Parents_Legacy_Production.md'
    side=md.with_suffix('.editflow.json')
    dest=O/'Media/Hafiz_Abdul_Mateen.MP4'
    provenance=read(O/'short-copy-provenance.json')
    assert dest.exists() and dest.stat().st_size == provenance['size']
    # Verify the copied media remains decodable, including the selected passage.
    run(['ffmpeg','-v','error','-ss','87.45','-i',str(dest),'-t','1.634','-f','null','-'])
    old=provenance['original']
    new=str(dest)
    text=md.read_text(encoding='utf-8')
    package=read(side)
    matches=[c for v in package['variants'] for c in v['cuts'] if Path(c['source_file']).name == Path(old).name]
    assert len(matches)==1 and text.count(old)==1
    before=dict(markdown_sha256=hashlib.sha256(text.encode()).hexdigest(),sidecar_revision=package['script_revision'],reference=matches[0]['source_file'])
    text=text.replace(old,new)
    matches[0]['source_file']=new
    package['script_revision']=hashlib.sha256(text.encode('utf-8')).hexdigest()
    md.write_text(text, encoding='utf-8')
    side.write_text(json.dumps(package,indent=2,ensure_ascii=False),encoding='utf-8')
    verify=md.read_text(encoding='utf-8')
    assert hashlib.sha256(verify.encode()).hexdigest()==read(side)['script_revision']
    save('production-reference-repair.json',dict(before=before,after=dict(reference=new,script_revision=package['script_revision']),copy_exists=True,copy_bytes=dest.stat().st_size,selected_passage_decoded=True,timings_changed=False,sequence_changed=False))
    print('Production-only reference repaired',package['script_revision'])


def finish():
    from datetime import datetime, timezone
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from backend.services.agent_script_package import load_package
    md=P/'Scripts/Script54_Parents_Legacy_Production.md'
    package=read(md.with_suffix('.editflow.json'))
    assert load_package(str(md))[2]
    assert package['script_revision']==hashlib.sha256(md.read_text(encoding='utf-8').encode()).hexdigest()
    export_hash=hashlib.file_digest(V.open('rb'),'sha256').hexdigest()
    metrics=read(Q/'v3-qa-metrics.json')
    probe=read(Q/'v3-ffprobe.json')
    final=dict(revision=package['script_revision'],export_sha256=export_hash,
                         export_streams=[{k:s.get(k) for k in ['codec_type','codec_name','width','height','r_frame_rate','sample_rate','channels','channel_layout','duration','nb_frames']} for s in probe['streams']],
                         validated_schema=True,now_utc=datetime.now(timezone.utc).isoformat())
    save('v3-final-validation.json',final)
    bad=O/'current-v3-state.json'
    renamed=O/'current-v2-state-mislabeled.json'
    if bad.exists():
        assert read(bad)['result']['id']=='45479d5f-127e-485b-89a5-019d47dfab94'
        assert not renamed.exists()
        bad.rename(renamed)
    print(json.dumps(final,indent=2))


def report():
    from datetime import datetime, timezone
    validated=read(Q/'v3-final-validation.json')
    metrics=read(Q/'v3-qa-metrics.json')
    checkpoint=dict(
        updated_utc=datetime.now(timezone.utc).isoformat(),
        audit_scope='Existing Script54 production records and prior Finals/v3.mp4; preserve later edits',
        target=dict(name='V3',sequence_id='a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6',
                    duration_seconds=39.133333,identity_source='Parent session context; fresh read-by-ID native inspection pending',
                    active_sequence_may_differ=True),
        project_file=str(P/'Finals/Video For 50(C)(3)_1.prproj'),
        prior_assembly=dict(duration_seconds=34.7,operations=55,failed=0,elapsed_seconds=12.84,
                            evidence=['assembly-result.json','workflow-log.jsonl'],historical_not_current_timeline=True),
        audited_export=dict(path=str(V),sha256=validated['export_sha256'],bytes=metrics['bytes'],
                            duration_seconds=metrics['duration'],streams=validated['export_streams'],
                            matches_current_saved_sequence='unknown',matches_unsaved_changes='unknown',
                            review=['full video/audio decode','1-second visual samples through39s','black/freeze detection','integrated loudness and peaks','one local39s ASR pass'],
                            limitations=['No realtime aural signoff','Visual sampling is not frame-by-frame creative review','No fresh V3 native media/link/effect inspection']),
        production_package=dict(markdown=str(P/'Scripts/Script54_Parents_Legacy_Production.md'),
                                sidecar=str(P/'Scripts/Script54_Parents_Legacy_Production.editflow.json'),
                                revision=validated['revision'],schema_and_revision_valid=True,
                                historical_duration_seconds=34.7,not_a_current_V3_rebuild_contract=True,
                                repaired_source=str(O/'Media/Hafiz_Abdul_Mateen.MP4'),
                                copy_bytes=2684949293,selected_passage_decode_verified=True,cut_timings_changed=False),
        audio=dict(integrated_lufs=-11.96,true_peak_dbtp=0.22,loudness_range_lu=11.90,
                   sample_peak_dbfs=metrics['sample_peak_dbfs'],channel_rms_dbfs=metrics['rms_dbfs'],
                   right_channel_rms_excess_db=round(metrics['rms_dbfs'][1]-metrics['rms_dbfs'][0],2),
                   decoded_samples_at_or_above_full_scale=metrics['samples_at_or_above_full_scale'],
                   hard_clipping_proven=False,speech_cut_defect_confirmed=False,
                   listening_check='Give-to-click join near28.76s; ASR cannot certify phoneme boundaries'),
        creative=dict(graphics='Technical pass / creative fail: repeated static blue box, logo and text rejected by user',
                      broll='User liked bridge visuals; distribute relevant B-roll across the edit instead of concentrating it in the bridge',
                      color='Opening July footage remains visibly softer/flatter than later shots; precise source color profile unverified'),
        renamed_snapshot=dict(from_name='current-v3-state.json',to_name='current-v2-state-mislabeled.json',
                              actual_name='V2',actual_id='45479d5f-127e-485b-89a5-019d47dfab94',excluded_from_V3_evidence=True),
        mutations_in_this_audit=['Production Markdown Hafiz path','Matching production sidecar Hafiz path and script_revision','Rename mislabeled V2 snapshot','QA artifacts and audit reports','Own standalone QA helper'],
        not_changed=['Premiere sequence','Cut timings','Original user Script54','Script51','Script52'],
        remaining=['Fresh native read-by-ID inspection after backend validator is loaded','Listen to speech joins and compare channel balance/peaks','Any new export only after root confirms native export changes are loaded; verify against current V3','Creative redesign and distributed B-roll require editorial work, not another replay of historical assembly'],
        qa_folder=str(Q),audit_report=str(O/'workflow-audit.md'))
    (O/'production-checkpoint.json').write_text(json.dumps(checkpoint,indent=2,ensure_ascii=False),encoding='utf-8')
    audit='''# Script54 workflow audit

Audit: 3 November 2026. Preserve V3, sequence `a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6`, reported duration 39.133s. This audit did not operate Premiere, change edits, or export. The older 34.7s production package/logs are historical evidence, not a contract for rebuilding current V3.

## Existing export QA

`Finals/v3.mp4`: 102,266,217 bytes; H.264, 1080×1920, 30fps, 1,174 frames; AAC 48kHz stereo; 39.133333s. SHA-256: `1b030332d14631348b0f669feeffb9d4da3ed41016d4d5d578739b34953d7c04`.

- Full video/audio decode completed with no black/freeze events at the configured thresholds. Contact sheets sample every second from 0–39s; this is not a frame-by-frame creative signoff.
- Audio: **−11.96 LUFS-I, +0.22 dBTP, 11.90 LU loudness range**. Channel RMS: left −18.71, right −12.57 dBFS; right is 6.14dB hotter overall. Decoded sample peaks are +0.10/+0.14 dBFS, with 156/2,602 samples at or above full scale. These show output headroom/balance problems; AAC overs do not alone prove hard clipping in the source. Inspect channel routing/mix and use a true-peak-controlled final mix after inspecting current V3.
- One local `faster-whisper-small`, CPU/int8 pass covers the 39s export. The annual/cumulative qualifier remains at roughly 14.52–19.50s; the extended closing appeal ends with thanks around 35.16s. No gross speech truncation was established. Check the tight “give”→“click” join near 28.76s by ear. ASR is approximate and cannot certify clean consonant boundaries; no realtime listening signoff was performed.
- Visual checkpoints: opening speaker and lower card at 1s; added foundation insert at 2–3s; real construction bridge at 9–14s; annual qualifier speaker at 15–19s; talking heads through 34s; extended CTA/end card at 35–39s. This export includes later captions, a top logo and other edits absent from the original package. The original Sayyid beat is not present in the export transcript; this may be an intentional later edit and was preserved.
- **Graphics: technical pass / creative fail.** The repeated static blue box, logo and text is the boring design the user rejected. Existing alpha/safe-zone compliance does not establish creative success. User liked the bridge footage and wants relevant B-roll distributed across the video; the long talking-head stretch after the bridge remains an editorial opportunity. Opening July footage looks softer/flatter than several later shots; the source color profile is not established here.

The export predates the later saved project. Matching duration does not prove it matches current saved or unsaved V3 changes. No fresh native V3 snapshot was obtained in this audit. The misnamed `current-v3-state.json` actually described V2 (`45479d5f-127e-485b-89a5-019d47dfab94`); it was renamed `current-v2-state-mislabeled.json` and excluded from V3 evidence.

## Verified workflow findings

1. **Assembly succeeded:** `assembly-result.json` records all 55 operations successful, zero failures; `workflow-log.jsonl` records 12.84s. This is not proof that every imported item decoded online. The first Hafiz repair reported `change:false, after:true` (still offline) despite wrapper success. The short-copy relink later reported `after:false`; saved native verification recorded all listed media online and camera clips with two linked items. Path length or another underlying cause was not proven.
2. **Sources and timing:** missing July source paths were resolved to actual raw masters. Edited finals `2 v6.mp4` and `7 v4.mp4` were replaced by independently aligned `C6025.MP4` 18.63–23.50 and `C6047.MP4` 57.73–59.23. Raw alignment excerpt offsets are16s and54s; the helper adds excerpt offset to local word time. Never carry edited-final timecodes into raw media. Local ASR is an estimate; retain source handles and inspect joins.
3. **Framing and color:** assembly diagnostics show the original C4182 position near −0.237X; native repair later set its two instances near0.282X. Lumetri logs record adjustments on six historical clips. Neither numerical effect success nor identical settings proves a good color match; current export still needs shot-specific visual review. Do not reuse historical clip indices after later edits.
4. **Wrong-file guard:** the helper's `words` branch chooses the first same-basename cache even after computing a fingerprint. Its `inspect` fallback accepts a unique basename search. Those are genuine matching risks, not a demonstrated cause of the offline incident. Require exact path/fingerprint, duration and visual confirmation before accepting a substitute.
5. **Export false positive:** the direct-export helper used `!!ok`; its saved result is the truthy string `Error: Unknown Error` wrapped as success. No requested review output followed. AME fallback explicitly failed. The later real `Finals/v3.mp4` is separate evidence; it does not retroactively validate that export call. Verify target identity, expected return type, completed file, ffprobe and decoded content.
6. **Graphics and cost:** the OpenCode session reports `deepseek-v4.1-flash-free`, succeeded, cost0. Manifest reports all498 frames tested across hook/bridge/CTA, ProRes4444 alpha, bounds X89–990/Y1384–1690, zero alpha pixels outside its safe box. The overly restrictive brief itself prescribed the same box/8px fade design. Technical checks passed; creative acceptance failed. Broad context was also costly to handle: context JSON3.13MB, OpenCode messages1.83MB; session counters report90,109 input tokens and2,206,080 cache-read tokens. Prefer bounded source/sequence fields and cached evidence.

## Completed repair and handoff

Only the production Markdown and matching sidecar Hafiz path now point to `Script54_Production/Media/Hafiz_Abdul_Mateen.MP4`. The working copy matches the logged2,684,949,293-byte size and its selected passage decodes. Revision `468563b35a1e8fed491deecfaa6db3de3d62b875f0ca9c2583cd58a1684075e8` passes the repository package model and normalized UTF-8 Markdown hash check. No cut timings, original user script, Script51/52, or Premiere sequence changed.

Next: inspect V3 by ID after the backend validator is loaded; listen to joins and correct the actual channel mix/peak issue; redesign graphics and distribute B-roll through reviewed editorial changes. A new export waits for root to confirm native export changes are loaded. Never replay the historical assembly or old clip-index finish command. Evidence, contact sheets, metrics, approximate ASR and repair verification are in `QA/`; current target and unknowns are in `production-checkpoint.json`.
'''
    # Keep ordinary prose spacing readable even in compact technical notes.
    for old,new in [('are16s and54s','are 16s and 54s'),('near0.282X','near 0.282X'),('cost0','cost 0'),('all498','all 448'),('JSON3.13MB','JSON 3.13MB'),('messages1.83MB','messages 1.83MB'),('report90,109','report 90,109'),('and2,206,080','and 2,206,080'),('logged2,684,949,293','logged 2,684,949,293')]:
        audit=audit.replace(old,new)
    (O/'workflow-audit.md').write_text(audit,encoding='utf-8')
    print('Wrote',O/'workflow-audit.md','and',O/'production-checkpoint.json')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action', choices=['evidence','qa','asr','repair','finish','report'])
    args=parser.parse_args()
    globals()[args.action]()
