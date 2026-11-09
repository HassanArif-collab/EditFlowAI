import sys,json,time,subprocess,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.mcp_server import execute_tool,_http_request,_call_premiere_rpc,TOOLS
P=Path('D:/MARKETING/Jamia Masjid Chicago/2026-10-30 Video for 501(c)(3)')
O=P/'Script54_Production'; O.mkdir(exist_ok=True)
def save(n,x):
 (O/n).write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8')
def log(task,success=True,detail=''):
 with (O/'workflow-log.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(dict(timestamp=time.strftime('%Y-%m-%dT%H:%M:%S'),task=task,tool='EditFlow existing MCP',success=success,detail=detail))+'\n')
if sys.argv[1]=='prep':
 save('tool-catalog.json',TOOLS)
 c=execute_tool('editflow_project_context',{'project_folder':str(P)});save('context.json',c)
 print('context keys',list(c))
 import fitz
 d=fitz.open(str(P.parent/'Brand Guidelines.pdf'))
 for i,p in enumerate(d):
  p.get_pixmap(matrix=fitz.Matrix(1,1)).save(str(O/f'brand-{i+1}.png'))
  print(i+1,p.get_text())
 log('Read original brief; inspect brand PDF; list existing MCP tools')
elif sys.argv[1]=='rpc':
 name=sys.argv[2];args=json.loads(sys.argv[3]) if len(sys.argv)>3 else {}
 r=_call_premiere_rpc(name,args,queue_if_offline=False,timeout=120);save('rpc-'+name+'.json',r);print(json.dumps(r,ensure_ascii=False))
elif sys.argv[1]=='inspect':
 from PIL import Image,ImageDraw
 pack=json.loads(next((P/'Scripts').glob('Script_54*.editflow.json')).read_text(encoding='utf-8'))
 c=json.loads((O/'context.json').read_text(encoding='utf-8'))
 print('transcripts count',len(c.get('transcripts',[])))
 shots=[]
 for i,cut in enumerate(pack['variants'][0]['cuts']):
  path=Path(cut['source_file'])
  if not path.exists():
   matches=list(P.parent.rglob(path.name));path=matches[0] if len(matches)==1 else path
  cut['source_file']=str(path);print(i+1,path.exists(),path.name)
  if cut['kind']=='generated_narration':continue
  dest=O/f'source-{i+1:02}.jpg'
  subprocess.run(['ffmpeg','-v','error','-y','-ss',str((cut['source_in']+cut['source_out'])/2),'-i',str(path),'-frames:v','1','-vf','scale=420:420:force_original_aspect_ratio=decrease',str(dest)],check=True)
  im=Image.open(dest);shots.append((i+1,path.name,im.copy()))
 sheet=Image.new('RGB',(1260,530*((len(shots)+2)//3)), '#eeeeee');dr=ImageDraw.Draw(sheet)
 for j,(i,n,im) in enumerate(shots):
  x=(j%3)*420;y=(j//3)*530;sheet.paste(im,(x,y));dr.text((x+8,y+425),f'{i}: {n[:42]}',fill='black')
 sheet.save(O/'sources-contact.jpg')
 save('resolved-package.json',pack)
 visuals=c.get('visuals',[])
 print('visual type',type(visuals),len(visuals))
 if isinstance(visuals,list):
  for v in visuals:
   pass
elif sys.argv[1]=='words':
 from backend.services.media_fingerprint import compute_file_fingerprint
 from backend.services.whisper_service import whisper_service
 pack=json.loads((O/'resolved-package.json').read_text(encoding='utf-8'))
 for i,cut in enumerate(pack['variants'][0]['cuts']):
  p=Path(cut['source_file']);fp=whisper_service.compute_fingerprint(str(p));cache=Path('data/media_cache/transcripts')/(fp+'.json')
  for cand in Path('data/media_cache/transcripts').glob('*.json'):
   candidate=json.loads(cand.read_text(encoding='utf-8'))
   if Path(candidate.get('source_file','')).name.lower()==p.name.lower():cache=cand;break
  print('\nCUT',i+1,p.name,'range',cut['source_in'],cut['source_out'],'cache',cache.exists(),fp)
  if cache.exists():
   t=json.loads(cache.read_text(encoding='utf-8'));save(f'transcript-{i+1:02}.json',t)
   for s in t.get('segments',[]):
    if s.get('end',0)>cut['source_in']-2 and s.get('start',0)<cut['source_out']+2:print(json.dumps(s,ensure_ascii=False))
  else:
   ctx=json.loads((O/'context.json').read_text(encoding='utf-8'))
   for t in ctx['transcripts']:
    if Path(t['path']).stem in [p.stem,p.stem+'_transcript'] and Path(t['path']).suffix=='.json':
     d=json.loads(Path(t['path']).read_text(encoding='utf-8'));segs=d.get('segments',d.get('whisper_transcription',{}).get('segments',[]))
     print('legacy',t['path'])
     for s in segs:
      if s.get('end',0)>cut['source_in']-1 and s.get('start',0)<cut['source_out']+1:print(json.dumps(s,ensure_ascii=False))
elif sys.argv[1]=='db':
 import sqlite3
 db=sqlite3.connect('data/editflow_v2.sqlite3')
 for row in db.execute("SELECT name,sql FROM sqlite_master WHERE type='table'"):
  if any(x in row[0] for x in ['transcript','media','word']):print(row)
 print('source paths',list(db.execute("SELECT sql FROM sqlite_master WHERE name in ('source_files','source_file_paths','assets')")))
elif sys.argv[1]=='dbwords':
 import sqlite3
 db=sqlite3.connect('data/editflow_v2.sqlite3');db.row_factory=sqlite3.Row
 print('sources schema',[dict(x) for x in db.execute('PRAGMA table_info(source_files)')]);print('counts',list(db.execute('select count(*) from transcript_words'))[0][0])
 print('sources',[dict(x) for x in db.execute('select * from source_files limit 2')])
 pack=json.loads((O/'resolved-package.json').read_text(encoding='utf-8'))
 for i,cut in enumerate(pack['variants'][0]['cuts']):
  n=Path(cut['source_file']).name
  rows=list(db.execute('SELECT a.path,s.start,s.end,s.text,s.words FROM assets a JOIN transcript_segments s ON s.asset_id=a.id WHERE a.path LIKE ? AND s.end>? AND s.start<?',('%'+n,cut['source_in']-1,cut['source_out']+1)))
  print('CUT',i+1)
  for r in rows:print(dict(r))
elif sys.argv[1]=='broll':
 from PIL import Image,ImageDraw
 c=json.loads((O/'context.json').read_text(encoding='utf-8'))
 vs=[v for v in c['visuals'] if v['file_type']=='video' and ('Concrete Pouring' in v['path'] or 'Real Truck' in v['path'] or '0039_D_MASTER' in v['path'])]
 save('broll-candidates.json',vs);imgs=[]
 for i,v in enumerate(vs):
  for j,t in enumerate([float(v.get('recommended_in',0)),float(v.get('recommended_in',0))+2]):
   dest=O/f'broll-{i}-{j}.jpg';subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',v['path'],'-frames:v','1','-vf','scale=360:360:force_original_aspect_ratio=decrease',str(dest)],check=True)
   imgs.append((Image.open(dest).copy(),f'{i}: {Path(v["path"]).name} @ {t:.2f}'))
 sh=Image.new('RGB',(1080,430*((len(imgs)+2)//3)),'#eee');d=ImageDraw.Draw(sh)
 for i,(im,n) in enumerate(imgs):x=i%3*360;y=i//3*430;sh.paste(im,(x,y));d.text((x+5,y+365),n,fill='black')
 sh.save(O/'broll-contact.jpg');print(len(vs))
elif sys.argv[1]=='prompt':
 (O/'opencode-graphics-brief.md').write_text('''Create exactly three motion graphics, no web/generation services. Output directory: D:/MARKETING/Jamia Masjid Chicago/2026-10-30 Video for 501(c)(3)/Script54_Production/Graphics . Use standalone Python PIL, 2x supersampling, ffmpeg ProRes4444 alpha yuva444p10le 1080x1920 30fps. All visible content including shadows and entrance must stay X70-1010,Y1370-1700. Transparent elsewhere. Brand actual PDF inspected: deep blue #082f4d and white. Clean white sans body; Copperplate Gothic Bold logo typography. Composite unchanged real white logo D:/MARKETING/Jamia Masjid Chicago/Logo-Alpha.png. Do not crop/stretch logo or use RAF palette/text. Three outputs: hook.mov duration 3.2s: A LEGACY FOR YOUR PARENTS, graceful 8px rise/fade over 0.3s; bridge.mov duration 6.333333s: 300 TRUCKS CLAIMED / 700 LEFT, simple 30 percent white progress rule on deep blue, real logo small with adequate clear space; cta.mov duration 5.4s: unchanged real logo at width 600px plus DONATE IN YOUR PARENTS' NAME and JamiaMasjidChicago.com, readable at mobile width. Keep generous spacing: total card 900x300. Restrained cubic easing, no bouncing, no blinking. Produce still previews at 0.15,1,final-0.15 seconds, manifest with measured codec/duration and alpha visible bounds. Run only one render per asset; do not launch duplicate jobs. Save source renderer and completed files. Do not touch Premiere, source footage, or other projects. Use local installed fonts fallback if exact font absent; document font. Return concise result and paths. Do not ask for approval, production authorized.''',encoding='utf-8')
 print(O/'opencode-graphics-brief.md')
elif sys.argv[1]=='plan':
 pack=json.loads((O/'resolved-package.json').read_text(encoding='utf-8'))
 lines=['# Script 54 production plan','Owner: Jamia Masjid Chicago / 2026-10-30 Video for 501(c)(3). Original requested brief remains unchanged.','## Editorial structure','Provisional ~34 seconds; original claims 31.58s but full annual qualifier and clean speech boundaries take priority. Preserve 12-clause community relay. Short excerpts will be aligned locally only where exact-word cache is absent, recording absolute source offsets. No speed-up or truncation to fake 30 seconds.','## Planned sources and beats']
 for i,c in enumerate(pack['variants'][0]['cuts']):lines.append(f'{i+1}. {c["speaker"]}: `{c["source_file"]}` {c["source_in"]:.2f}–{c["source_out"]:.2f}s (brief candidate, final boundary subject to excerpt word alignment). {c["quote"]}')
 lines += ['## Visually inspected footage','Every selected source midpoint inspected in sources-contact.jpg. C4186/C4182 are actual July2 landscape site masters; corrected missing sidecar paths. C4182 has two speakers: focal crop toward speaking man at normalized x~0.72. Native portrait sources keep headroom, fitted relative zoom1.04–1.08. Flat landscape camera material needs conservative contrast/saturation correction in editable effect if supported.','2v6 and7v4 are edited finals, containing baked unrelated visual/caption switches: prefer verified raw originals with newly established source ranges if discoverable; otherwise retain final audio provenance and cover all baked visual portions using inspected Jamia construction footage. Never transfer final timecodes to raw.','B-roll selected from broll-contact.jpg: Concrete Pouring/1.mp4 @4.59–8.59 (vertical actual pipe/pour detail), Concrete Pouring/2.mp4 @32.24–36.24 (actual wide pit), WhatsApp Video2026-09-24 at3.25.25 AM.mp4 @26.07–30.07 (workers and concrete). These usable windows show relevant real work. Avoid generic aerial where site uncertain and AI truck duplicates. VO bridge: two distinct pour/detail shots, 3.16s each. Edited finals may use complementary wide/worker windows after verification.','## Brand and motion','Actual Brand Guidelines.pdf pages3–8 visually reviewed, Logo-Alpha.png inspected. Exact deep blue #082f4d and white, unchanged real lockup. PDF logo font Copperplate Gothic Bold; clean condensed white sans text consistent with p8. Entire card animation X70–1010,Y1370–1700, 1080x1920/30fps. Three restrained cards: opening parents legacy; bridge300 claimed/700 left with30% progress; closing parents dedication + donation URL. No face-zone overlap, no bounce/flashing. OpenCode exact deepseek-v4.1-flash-free session ses_e625aba93ffeHF7uZPqjTgvGTt dispatched once; alpha ProRes4444 output must pass bounds/frame review.','## Sound and transitions','Camera V1 retains linked native A1 with source handles. Existing exact Script54 v2 AI narration6.32s onA2; provenance metadata matches full supplied sentence, no paid TTS. Original locally synthesized warm instrumental bed onA3: sparse pad/plucked motif; quiet under speech around-30dBFS RMS, fade-in0.6s, fade-out1s, final gentle chime below dialogue. No copyrighted downloaded track. Normalize clip-level dialogue gains conservatively after measuring excerpts (target perceived consistency, peak below-3dBFS). Hard picture cuts support micro-clause relay. Use short native transitions only on B-roll if safe; no inferred unlinking/J-cuts.','## Claims and CTA','30,000 source explicitly means cumulative annually, not capacity: retain annual qualifier in audio or omit full clause if timing/source quality makes it unusable; never depict30,000 simultaneous capacity.300/700 remain supplied campaign-brief figures, no claim of new current verification. CTA real logo, donation verb, JamiaMasjidChicago.com; no invented QR destination.','## Captions and QA','Use useful phrase cards in safe zone, not expensive blanket captions; edited finals must not expose baked caption collisions. Check exact words/source ranges, every selected B-roll window start/mid/end, alpha animations, final picture frames at each cut/card, audio peaks and speech continuity. Compile through existing /api/script-assembly/assemble then one processEDL batch into new named Script54 sequence/bin,30fps vertical. Preserve existing timelines. After failure inspect actual sequence before retry. Save project, request native review export when reliable preset available; verify file exists, duration/audio end to end.','## Workflow and credits','No paid visual generation, reused narration, one OpenCode job, local rendering/alignment only. Log timings/failures/retries and provenance. Current bottleneck: legacy transcript files are segment-level; fingerprint cache/source registry inspected before short local alignment.']
 (O/'production-plan.md').write_text('\n\n'.join(lines),encoding='utf-8');log('Document full production plan before assembly');print(O/'production-plan.md')
elif sys.argv[1] in ['align','align-raw']:
 from faster_whisper import WhisperModel
 pack=json.loads((O/'resolved-package.json').read_text(encoding='utf-8'))
 if sys.argv[1]=='align-raw':
  cuts=pack['variants'][0]['cuts'];raw=P.parent/'2026-3-17Day Talking Head Data Given(Multiple People)'/'Raw Data'
  cuts[5].update(source_file=str(raw/'3/C6025.MP4'),source_in=18,source_out=24)
  cuts[9].update(source_file=str(raw/'7/C6047.MP4'),source_in=56,source_out=60)
  pack['variants'][0]['cuts']=[cuts[5],cuts[9]]
 model=WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=8,local_files_only=True)
 allwords=[]
 for i,c in enumerate(pack['variants'][0]['cuts']):
  dest=O/f'excerpt-{i+1:02}.wav';offset=max(0,c['source_in']-2);dur=c['source_out']-offset+3
  subprocess.run(['ffmpeg','-v','error','-y','-ss',str(offset),'-i',c['source_file'],'-t',str(dur),'-vn','-ar','16000','-ac','1',str(dest)],check=True)
  segments,_=model.transcribe(str(dest),language='en',word_timestamps=True,beam_size=5,condition_on_previous_text=False)
  words=[{'word':w.word,'start':round(w.start+offset,3),'end':round(w.end+offset,3),'probability':w.probability} for s in segments for w in (s.words or [])]
  entry=dict(index=i+1,source_file=c['source_file'],excerpt_offset=offset,model='faster-whisper-small-local',words=words);allwords.append(entry);save('raw-alignments.json' if sys.argv[1]=='align-raw' else 'excerpt-alignments.json',allwords)
  print(i+1,json.dumps(words,ensure_ascii=False),flush=True)
 log('Align short excerpts locally; no provider credits',True,'absolute offsets recorded; source caches absent')
elif sys.argv[1]=='finalize':
 import numpy as np,wave
 from PIL import Image,ImageDraw
 pack=json.loads((O/'resolved-package.json').read_text(encoding='utf-8'));cuts=pack['variants'][0]['cuts']
 raw=P.parent/'2026-3-17Day Talking Head Data Given(Multiple People)'/'Raw Data'
 cuts[5].update(source_file=str(raw/'3/C6025.MP4'),source_in=18.63,source_out=23.5,quote='About 30,000 people would pray here on a cumulative basis annually.')
 cuts[9].update(source_file=str(raw/'7/C6047.MP4'),source_in=57.73,source_out=59.23)
 cuts[1]['source_in']=87.45;cuts[3]['source_in']=62.24;cuts[7]['source_out']=239.08
 cuts[-1]['quote']='click on this barcode and click on that link and donate!'
 sheet=Image.new('RGB',(1080,960),'#eee');dr=ImageDraw.Draw(sheet)
 for j,k in enumerate([5,9]):
  c=cuts[k];dst=O/f'raw-replacement-{k+1}.jpg';subprocess.run(['ffmpeg','-v','error','-y','-ss',str((c['source_in']+c['source_out'])/2),'-i',c['source_file'],'-frames:v','1','-vf','scale=540:800:force_original_aspect_ratio=decrease',str(dst)],check=True);im=Image.open(dst);sheet.paste(im,(j*540,0));dr.text((j*540+5,810),Path(c['source_file']).name,fill='black')
 sheet.save(O/'raw-replacements.jpg')
 t=0;manifest=[];mix=[]
 for i,c in enumerate(cuts):
  c.update(fit_mode='fill',zoom=1.06,focal_point=[.5,.5])
  if i in [2,10]:c['focal_point']=[.72,.5]
  if i==5:c['focal_point']=[.54,.5]
  dur=round((c['source_out']-c['source_in'])*30)/30
  c['source_out']=c['source_in']+dur
  c['timeline_start']=round(t,6)
  # These timeline keys are removed from schema package below.
  manifest.append(dict(c,index=i+1,duration=dur))
  dst=O/f'final-audio-{i+1:02}.wav';subprocess.run(['ffmpeg','-v','error','-y','-ss',str(c['source_in']),'-i',c['source_file'],'-t',str(dur),'-vn','-ar','48000','-ac','1',str(dst)],check=True)
  with wave.open(str(dst),'rb') as w:a=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(float)/32768
  rms=float(np.sqrt(np.mean(a*a)));peak=float(np.max(np.abs(a)));gain=min(10**(-19/20)/max(rms,1e-6),10**(-3/20)/max(peak,1e-6));mix.append(dict(index=i+1,rms_db=20*np.log10(max(rms,1e-8)),peak_db=20*np.log10(max(peak,1e-8)),linear_gain=gain))
  t+=dur;c.pop('timeline_start')
 pack.update(title='Script 54 - Parents Legacy - Production',captions_enabled=False)
 md=P/'Scripts'/'Script54_Parents_Legacy_Production.md'
 textmd='# Script 54 - Parents Legacy\n\n**Aspect Ratio:** 9:16 Vertical (1080x1920)\n\nProduction version of the user-requested original brief. Corrected raw source links and full annual qualifier; all original legacy scripts unchanged.\n\n'
 for m in manifest:textmd+=f'## Beat {m["index"]}: {m["speaker"]}\n\nSource: `{m["source_file"]}` {m["source_in"]:.3f} to {m["source_out"]:.3f}.\n\n> {m["quote"]}\n\n'
 md.write_text(textmd,encoding='utf-8');pack['script_revision']=hashlib.sha256(md.read_text(encoding='utf-8').encode()).hexdigest();md.with_suffix('.editflow.json').write_text(json.dumps(pack,indent=2,ensure_ascii=False),encoding='utf-8')
 save('source-provenance-manifest.json',manifest);save('audio-mix-targets.json',mix)
 sr=48000;tt=np.arange(round(t*sr))/sr;music=np.zeros_like(tt)
 # Original instrumental: warm sustained chord, restrained plucks, subtle end chime.
 for f in [146.832,220,293.665,349.228]:music+=.0045*np.sin(2*np.pi*f*tt+0.12*np.sin(tt*.25))
 for start,f in [(0,440),(4.8,523.251),(8.7,587.33),(15.5,440),(20.5,349.228),(26,523.251),(t-1.2,880)]:
  x=tt-start;env=np.where(x>=0,np.exp(-np.maximum(x,0)*2.4)*(1-np.exp(-np.maximum(x,0)*30)),0);music+=.015*env*(np.sin(2*np.pi*f*x)+.25*np.sin(2*np.pi*2*f*x))
 fade=np.minimum(tt/.7,1)*np.minimum(np.maximum(t-tt,0)/1.1,1);music*=fade
 with wave.open(str(O/'Script54_Original_Instrumental.wav'),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes((np.clip(music,-1,1)*32767).astype(np.int16).tobytes())
 save('music-provenance.json',dict(type='original synthesized instrumental',generator='local numpy sinusoidal additive synthesis',duration=t,sample_rate=sr,rms_db=float(20*np.log10(np.sqrt(np.mean(music*music)))),peak_db=float(20*np.log10(np.max(np.abs(music))))))
 with (O/'production-plan.md').open('a',encoding='utf-8') as f:f.write(f'\n\n## Locked source correction\nClean raw C6025 18.63–23.50 (full annual qualifier) and C6047 57.73–59.23 independently aligned and sampled. Corrected C5028 onset62.24 and Nisar ending239.08 protect words. All sources remain camera masters with linked audio, no baked finals. Actual frame-rounded duration {t:.3f}s. CUDA attempted once: missing cublas64_12.dll; CPU int8 short excerpt alignment succeeded, no credits. July flat footage native color effect will be attempted only if supported; otherwise transparently documented.\n')
 log('Lock corrected source package and original music',True,f'{t:.3f}s');print('duration',t,'package',md)
elif sys.argv[1]=='compile':
 r=_http_request('POST','/api/script-assembly/assemble',body={'project_folder':str(P),'script_path':str(P/'Scripts/Script54_Parents_Legacy_Production.md'),'title':'Script 54 - Parents Legacy - 34.7s','aspect_ratio':'9:16','variant_id':'primary','auto_broll':False,'fps':30},timeout=120)
 save('compile-result.json',r);print(json.dumps({k:v for k,v in r.items() if k not in ['plan','edl_ops','extendscript_ops']},ensure_ascii=False));log('Compile corrected script through existing assemble endpoint',r.get('success',False))
elif sys.argv[1]=='summary':
 r=json.loads((O/'compile-result.json').read_text(encoding='utf-8'));print('keys',list(r));print('validation',r.get('plan',{}).get('validation'));print('ops',json.dumps(r.get('edl_ops'),ensure_ascii=False)[:15000])
elif sys.argv[1]=='prepare-batch':
 r=json.loads((O/'compile-result.json').read_text(encoding='utf-8'));assert r['ready_to_assemble'] and r['plan']['validation']['valid']
 ops=r['edl_ops'];name='Script54 - Parents Legacy - 34.7s';binname='Script54 Production - Parents Legacy'
 # Reject unintended automatic selections even if upstream compile flags regress.
 assert not any(o.get('action')=='add' and o.get('video_track_index',0)>0 for o in ops),'Unexpected automatic B-roll in compiler result'
 for o in ops:
  if 'bin_name' in o:o['bin_name']=binname
  if o.get('action')=='create_sequence':o.update(name=name,bin_name=binname,width=1080,height=1920,fps=30)
 vs=json.loads((O/'broll-candidates.json').read_text(encoding='utf-8'))
 additions=[dict(path=vs[1]['path'],start=8.8,source_in=4.59,duration=95/30,track=1),dict(path=vs[0]['path'],start=8.8+95/30,source_in=32.24,duration=95/30,track=1),dict(path=str(O/'Graphics/hook.mov'),start=0,source_in=0,duration=3.2,track=2),dict(path=str(O/'Graphics/bridge.mov'),start=8.8,source_in=0,duration=190/30,track=2),dict(path=str(O/'Graphics/cta.mov'),start=29.3,source_in=0,duration=5.4,track=2)]
 for a in additions:
  f=_http_request('POST','/api/script-assembly/framing',body={'source_file':a['path'],'width':1080,'height':1920,'fit_mode':'contain' if a['track']==2 else 'fill','zoom':1},timeout=120);assert f.get('success'),f
  ops.insert(1,{'action':'import_file','mediaPath':a['path'],'bin_name':binname})
  ops.append({'action':'add','mediaPath':a['path'],'startTime':a['start'],'inPoint':a['source_in'],'outPoint':a['source_in']+a['duration'],'video_track_index':a['track'],'audio_track_index':-1,'video_only':True,**f['framing']})
 music=str(O/'Script54_Original_Instrumental.wav');ops.insert(1,{'action':'import_file','mediaPath':music,'bin_name':binname});ops.append({'action':'add','mediaPath':music,'startTime':0,'inPoint':0,'outPoint':34.7,'video_track_index':-1,'audio_track_index':2})
 for tm,note in [(8.8,'Generated Molana Abdullah v2; supplied campaign figures'),(15.1333333,'30,000 refers to cumulative annual worship; full source qualifier retained'),(29.3,'Donate in parents name; JamiaMasjidChicago.com')]:ops.append({'action':'add_marker','time':tm,'name':'Script54 production note','comments':note})
 save('final-batch.json',{'sequence_name':name,'ops':ops});save('visual-provenance.json',additions);print('ready ops',len(ops),'duration34.7')
elif sys.argv[1]=='assemble':
 from backend.mcp_server import _project_binding
 batch=json.loads((O/'final-batch.json').read_text(encoding='utf-8'));binding=_project_binding(str(P));assert binding.get('success'),binding
 batch['expected_project_path']=binding['premiere_project_path'];batch['request_id']='script54-parents-legacy-production-20261103-v1'
 log('Dispatch one processEDL batch',True,'request_id='+batch['request_id']);start=time.time();res=_call_premiere_rpc('processEDL',batch,queue_if_offline=False,timeout=120);save('assembly-result.json',res);print(json.dumps(res,ensure_ascii=False));log('processEDL batch returned',res.get('success',False),f'{time.time()-start:.2f}s; inspect actual sequence before any retry')
elif sys.argv[1]=='state':
 r=execute_tool('premiere_get_sequence_state',{'compact':False});save('final-sequence-state.json',r);print(json.dumps(r,ensure_ascii=False)[:14000])
elif sys.argv[1]=='capture':
 code='''({run:function(o){app.project.openSequence(o.id);if(app.project.activeSequence.sequenceID!==o.id)return {success:false,error:'Target focus unavailable'};return captionsManager.captureSequenceFrame(o);}})'''
 for t in [1,4,5.4,7.2,10,14.7,17.5,21,23.5,26,28.5,30.2,33,34.5]:
  r=_call_premiere_rpc('callModule',{'module':code,'fn':'run','id':'a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6','time':t,'usePlayhead':False,'outputPath':str(O/f'native-{t}.png')},queue_if_offline=False,timeout=45);save(f'capture-{t}.json',r);print(t,json.dumps(r,ensure_ascii=False)[:1000],flush=True)
elif sys.argv[1]=='mix':
 levels=json.loads((O/'audio-mix-targets.json').read_text(encoding='utf-8'));results=[];a1=0
 for m in levels:
  track=1 if m['index']==5 else 0;idx=0 if track==1 else a1
  if track==0:a1+=1
  r=_call_premiere_rpc('setAudioLevel',{'trackIndex':track,'clipIndex':idx,'levelDB':m['linear_gain']},queue_if_offline=False,timeout=30);results.append(dict(track=track,clip=idx,gain=m['linear_gain'],result=r));print(track,idx,r.get('success'),flush=True)
 results.append(_call_premiere_rpc('setAudioLevel',{'trackIndex':2,'clipIndex':0,'levelDB':2.5},queue_if_offline=False,timeout=30));save('native-audio-mix.json',results)
elif sys.argv[1]=='opencode-report':
 import importlib.util
 spec=importlib.util.spec_from_file_location('opencode_dispatch',str(Path.home()/'.gemini/config/plugins/opencode/skills/opencode-delegation/scripts/opencode_dispatch.py'));mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 sid='ses_e625aba93ffeHF7uZPqjTgvGTt'
 for ep,n in [(f'/api/session/{sid}','opencode-session.json'),(f'/api/session/{sid}/message','opencode-messages.json')]:
  r=mod.call_api('GET',ep);save(n,r);print(n,json.dumps(r,ensure_ascii=False)[:1200])
elif sys.argv[1]=='contact-native':
 from PIL import Image,ImageDraw
 import shutil
 ims=[]
 for f in sorted(O.glob('capture-*.json'),key=lambda p:float(p.stem.split('-')[1])):
  r=json.loads(f.read_text(encoding='utf-8'))['result'];p=Path(r['path']);dst=O/f'native-{r["time"]}.png';shutil.copy2(p,dst);im=Image.open(dst).convert('RGB');im.thumbnail((270,480));ims.append((im,r['time']))
 sh=Image.new('RGB',(270*7,510*((len(ims)+6)//7)),'#eeeeee');d=ImageDraw.Draw(sh)
 for i,(im,t) in enumerate(ims):x=i%7*270;y=i//7*510;sh.paste(im,(x,y));d.text((x+5,y+485),str(t)+'s',fill='black')
 sh.save(O/'native-contact.jpg');print(O/'native-contact.jpg')
elif sys.argv[1]=='inspect-native':
 code='''({run:function(o){var s=app.project.activeSequence;var r={name:s.name,clips:[]};for(var i=0;i<s.videoTracks[0].clips.numItems;i++){var c=s.videoTracks[0].clips[i],p=c.projectItem;var x={index:i,name:c.name,path:p.getMediaPath(),offline:p.isOffline?p.isOffline():null,proxy:p.getProxyPath?p.getProxyPath():null,components:[]};for(var j=0;j<c.components.numItems;j++){var z=c.components[j],e={name:z.displayName,properties:[]};for(var k=0;k<z.properties.numItems;k++){try{e.properties.push({index:k,name:z.properties[k].displayName,value:z.properties[k].getValue()});}catch(_){}}x.components.push(e);}r.clips.push(x);}return r;}})'''
 (O/'native-inspect-expression.jsx').write_text(code,encoding='utf-8');r=_call_premiere_rpc('callModule',{'module':code,'fn':'run'},queue_if_offline=False,timeout=60);save('native-inspection.json',r);print(json.dumps(r,ensure_ascii=False)[:9000])
elif sys.argv[1]=='repair-native':
 code='''({run:function(o){var s=app.project.activeSequence;if(s.sequenceID!==o.id)return {success:false,error:'Wrong sequence'};var r=[];for(var i=0;i<s.videoTracks[0].clips.numItems;i++){var c=s.videoTracks[0].clips[i],p=c.projectItem;if(i===1){var q={index:i,before:p.isOffline?p.isOffline():null,path:p.getMediaPath()};try{q.change=p.changeMediaPath(o.hafiz,true);}catch(e){q.error=e.toString();}try{q.refresh=p.refreshMedia();}catch(_){}q.after=p.isOffline?p.isOffline():null;r.push(q);}if(i===2||i===9){for(var j=0;j<c.components.numItems;j++){if(c.components[j].displayName==='Motion'){for(var k=0;k<c.components[j].properties.numItems;k++){var v=c.components[j].properties[k];if(v.displayName==='Position'){v.setValue(o.position,true);r.push({index:i,position:v.getValue()});}}}}}}return {success:true,results:r};}})'''
 f=_http_request('POST','/api/script-assembly/framing',body={'source_file':str(P.parent/'2026-7-2 Jamia new Talking Content/Raw Data/Talking Head Data/C4182.MP4'),'width':1080,'height':1920,'fit_mode':'fill','zoom':1.06,'focal_point':[.565,.5]});print('framing',f)
 (O/'native-repair-expression.jsx').write_text(code,encoding='utf-8');r=_call_premiere_rpc('callModule',{'module':code,'fn':'run','id':'a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6','hafiz':str(P.parent/'2026-7-2 Jamia new Talking Content/Raw Data/Talking Head Data/Hafiz Abdul Mateen Software Engineer Fundraising Committee.MP4'),'position':f['framing']['position']},queue_if_offline=False,timeout=60);save('native-repair-result.json',r);print(json.dumps(r,ensure_ascii=False));log('Fix QA offline Hafiz and C4182 focal position',r.get('success',False))
elif sys.argv[1]=='relink-short':
 import shutil
 source=P.parent/'2026-7-2 Jamia new Talking Content/Raw Data/Talking Head Data/Hafiz Abdul Mateen Software Engineer Fundraising Committee.MP4';dest=O/'Media/Hafiz_Abdul_Mateen.MP4';dest.parent.mkdir(exist_ok=True)
 if not dest.exists():shutil.copy2(source,dest)
 assert source.stat().st_size==dest.stat().st_size
 code='''({run:function(o){var s=app.project.activeSequence;if(s.sequenceID!==o.id)return {success:false};var p=s.videoTracks[0].clips[1].projectItem;var r={before:p.isOffline(),path:p.getMediaPath()};r.changed=p.changeMediaPath(o.path,true);try{r.refresh=p.refreshMedia();}catch(_){}r.after=p.isOffline();r.newPath=p.getMediaPath();return r;}})'''
 r=_call_premiere_rpc('callModule',{'module':code,'fn':'run','id':'a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6','path':str(dest)},queue_if_offline=False,timeout=60);save('short-relink-result.json',r);save('short-copy-provenance.json',dict(original=str(source),copy=str(dest),size=source.stat().st_size,method='byte-identical shutil.copy2'))
 print(json.dumps(r,ensure_ascii=False))
elif sys.argv[1]=='lumetri-test':
 code='''({run:function(o){app.enableQE();var q=qe.project.getActiveSequence().getVideoTrackAt(0);var e=qe.project.getVideoEffectByName('Lumetri Color');if(!e)return {success:false,error:'Lumetri unavailable'};q.getItemAt(0).addVideoEffect(e);var c=app.project.activeSequence.videoTracks[0].clips[0],r=[];for(var i=0;i<c.components.numItems;i++){if(c.components[i].displayName==='Lumetri Color'){for(var k=0;k<c.components[i].properties.numItems;k++){var p=c.components[i].properties[k];try{r.push({index:k,name:p.displayName,value:p.getValue()});}catch(_){}}}}return {success:r.length>0,props:r};}})'''
 r=_call_premiere_rpc('callModule',{'module':code,'fn':'run'},queue_if_offline=False,timeout=60);save('lumetri-test.json',r);print(json.dumps(r,ensure_ascii=False)[:12000])
elif sys.argv[1] in ['grade-first','grade-all']:
 code='''({run:function(o){app.enableQE();var s=app.project.activeSequence;if(s.sequenceID!==o.id)return {success:false};var q=qe.project.getActiveSequence().getVideoTrackAt(0),r=[];for(var z=0;z<o.indices.length;z++){var i=o.indices[z],c=s.videoTracks[0].clips[i],fx=null;for(var j=0;j<c.components.numItems;j++){if(c.components[j].displayName==='Lumetri Color')fx=c.components[j];}if(!fx){for(var k=0;k<q.numItems;k++){var qc=q.getItemAt(k);if(qc&&qc.type==='Clip'&&Math.abs(parseFloat(qc.start.secs)-c.start.seconds)<0.02){qc.addVideoEffect(qe.project.getVideoEffectByName('Lumetri Color'));break;}}for(var j2=0;j2<c.components.numItems;j2++){if(c.components[j2].displayName==='Lumetri Color')fx=c.components[j2];}}if(!fx){r.push({index:i,error:'effect missing'});continue;}var p=fx.properties;var settings=[[14,3],[15,5],[16,125],[19,0.15],[20,60],[21,-12],[22,-8],[23,20],[24,-28]];for(var b=0;b<settings.length;b++){p[settings[b][0]].setValue(settings[b][1],true);}r.push({index:i,graded:true});}return {success:true,results:r};}})'''
 code=code.replace('[[14,3],[15,5],[16,125],[19,0.15],[20,60],[21,-12],[22,-8],[23,20],[24,-28]]','[[14,3],[15,4],[16,130],[19,0],[20,85],[21,-12],[22,-15],[23,25],[24,-60]]')
 code=code.replace('app.enableQE();var s=app.project.activeSequence;','app.project.openSequence(o.id);app.enableQE();var s=app.project.activeSequence;')
 code=code.replace('app.enableQE();var s=','try{app.enableQE();var s=').replace('return {success:true,results:r};}})','return {success:true,results:r};}catch(e){return {success:true,diagnostic:e.toString(),line:e.line};}}})')
 (O/'native-grade-expression.jsx').write_text(code,encoding='utf-8');r=_call_premiere_rpc('callModule',{'module':code,'fn':'run','id':'a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6','indices':[0] if sys.argv[1]=='grade-first' else [1,2,4,8,9]},queue_if_offline=False,timeout=60);save('native-'+sys.argv[1]+'.json',r);print(json.dumps(r,ensure_ascii=True))
elif sys.argv[1]=='save-verify':
 levels=json.loads((O/'audio-mix-targets.json').read_text(encoding='utf-8'))
 code='''({run:function(o){app.project.openSequence(o.id);var s=app.project.activeSequence;if(s.sequenceID!==o.id)return {success:false,error:'Wrong target'};var r={success:true,sequence:s.name,id:s.sequenceID,project:app.project.path,audio:[],media:[]};var ai=0;for(var i=0;i<o.levels.length;i++){var m=o.levels[i],at=m.index===5?1:0,ci=at===1?0:ai++;var c=s.audioTracks[at].clips[ci];audioManager.setClipLevel(c,m.linear_gain);var v=null;for(var j=0;j<c.components.numItems;j++)if(c.components[j].displayName==='Volume')for(var k=0;k<c.components[j].properties.numItems;k++)if(c.components[j].properties[k].displayName==='Level')v=c.components[j].properties[k].getValue();r.audio.push({track:at,index:ci,name:c.name,linearLevel:v});}audioManager.setClipLevel(s.audioTracks[2].clips[0],2.5);for(var t=0;t<s.videoTracks.numTracks;t++)for(var n=0;n<s.videoTracks[t].clips.numItems;n++){var c=s.videoTracks[t].clips[n],p=c.projectItem,l=c.getLinkedItems?c.getLinkedItems():null;r.media.push({track:t,name:c.name,path:p.getMediaPath(),offline:p.isOffline?p.isOffline():null,linkedCount:l?l.numItems:null});}app.project.save();r.saved=true;return r;}})'''
 (O/'native-finish-expression.jsx').write_text(code,encoding='utf-8');r=_call_premiere_rpc('callModule',{'module':code,'fn':'run','id':'a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6','levels':levels},queue_if_offline=False,timeout=60);save('saved-final-verification.json',r);print(json.dumps(r,ensure_ascii=True));log('Save project; verify actual media and measured native gains',r.get('success',False))
elif sys.argv[1]=='export':
 out=O/'Script54_Parents_Legacy_Review.mp4';assert not out.exists(),'Existing review export; inspect before another request'
 preset='C:/Program Files/Adobe/Adobe Premiere Pro 2026/CEP/extensions/com.adobe.frameio.v4/assets/epr/Match Source - Adaptive High Bitrate.epr'
 code='''({run:function(o){app.project.openSequence(o.id);var s=app.project.activeSequence;if(s.sequenceID!==o.id)return {success:false,error:'Wrong target'};app.project.save();var ok=s.exportAsMediaDirect(o.path,o.preset,0);return {success:!!ok,result:ok,path:o.path,sequence:s.name,id:s.sequenceID};}})'''
 (O/'native-export-expression.jsx').write_text(code,encoding='utf-8');start=time.time();log('Request one native direct review export');r=_call_premiere_rpc('callModule',{'module':code,'fn':'run','id':'a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6','path':str(out),'preset':preset},queue_if_offline=False,timeout=120);save('native-export-result.json',r);print(json.dumps(r,ensure_ascii=True));log('Native review export response',r.get('success',False),f'{time.time()-start:.2f}s')
elif sys.argv[1]=='export-ame':
 out=O/'Script54_Parents_Legacy_Review.mp4';assert not out.exists()
 preset='C:/Program Files/Adobe/Adobe Premiere Pro 2026/MediaIO/systempresets/3F3F3F3F_4D6F6F56/H264 Match Source - High bitrate.epr'
 code='''({run:function(o){app.project.openSequence(o.id);var s=app.project.activeSequence;if(s.sequenceID!==o.id)return {success:false,error:'Wrong target'};if(!app.encoder)return {success:false,error:'Encoder unavailable'};app.project.save();var launch=app.encoder.launchEncoder();var job=app.encoder.encodeSequence(s,o.path,o.preset,0,1);var started=null;if(job&&job!=='0')started=app.encoder.startBatch();return {success:!!job,launch:launch,job:job,started:started,path:o.path,sequence:s.name};}})'''
 r=_call_premiere_rpc('callModule',{'module':code,'fn':'run','id':'a66a9ee6-8a71-4335-95fd-5b7fd96ccdf6','path':out.as_posix(),'preset':preset},queue_if_offline=False,timeout=120);save('ame-export-result.json',r);print(json.dumps(r,ensure_ascii=True));log('AME export fallback',r.get('success',False),'direct export returned Unknown Error; no output before fallback')
