"""Capture actual Premiere frames with exact target guards; never assemble or trim."""
import argparse
import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.mcp_server import _call_premiere_rpc

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-path', required=True)
    parser.add_argument('--sequence-id', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--times', type=float, nargs='*')
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    module = r'''({run:function(o){
      var s=app.project.activeSequence;
      if(!s || s.sequenceID!==o.id)return {success:false,error:'Open the exact target sequence first. No sequence was changed.'};
      var state=JSON.parse(sequenceReader.readCurrentSequence()), points=o.times||[];
      if(!points.length){
        for(var v=0;v<Math.min(2,state.videoTracks.length);v++){
          var clips=state.videoTracks[v].clips;
          for(var c=0;c<clips.length;c++){
            var a=clips[c].startTime,b=clips[c].endTime;
            points.push((a+b)/2);
            if(v===1){points.push(a+0.05);points.push(Math.max(a,b-0.05));}
          }
        }
      }
      points.sort(function(a,b){return a-b;});var frames=[],last=-1;
      for(var i=0;i<points.length && frames.length<24;i++){
        var t=points[i];if(t<0 || t>=state.duration || t-last<0.12)continue;last=t;
        if(app.project.activeSequence.sequenceID!==o.id)return {success:false,error:'Active sequence changed',frames:frames};
        var r=captionsManager.captureSequenceFrame({time:t,usePlayhead:false,outputPath:o.output+'/frame-'+frames.length+'.png'});
        if(typeof r==='string')r=JSON.parse(r);
        if(r.method==='exportFramePNG' && r.path){var dest=o.output+'/frame-'+frames.length+'.png';if(new File(r.path).copy(dest))r.path=dest;}
        frames.push(r);
      }
      return {success:true,sequence:state,frames:frames};
    }})'''
    result = _call_premiere_rpc('callModule', {'module':module,'fn':'run','id':args.sequence_id,
        'expected_project_path':args.project_path,'expected_sequence_id':args.sequence_id,
        'output':output.as_posix(),'times':args.times or []},queue_if_offline=False,timeout=90)
    (output/'inspection.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    data=result.get('result',{})
    if not result.get('success') or not data.get('success'):
        print(json.dumps({'success':False,'report':str(output/'inspection.json'),'error':data.get('error',result.get('error'))}));return
    tiles=[]
    for frame in data['frames']:
        # Source extraction does not prove final crops, effects, graphics or layering.
        if frame.get('method')!='exportFramePNG' or not Path(frame.get('path','')).is_file():continue
        with Image.open(frame['path']) as source:
            tile=source.convert('RGB');tile.thumbnail((216,384));tiles.append((tile,frame.get('time')))
    if tiles:
        sheet=Image.new('RGB',(216*4,412*((len(tiles)+3)//4)),(24,24,24));draw=ImageDraw.Draw(sheet)
        for i,(tile,t) in enumerate(tiles):
            x=(i%4)*216;y=(i//4)*412;sheet.paste(tile,(x,y));draw.text((x+5,y+386),f'{t:.3f}s',fill='white')
        sheet.save(output/'native-contact.jpg')
    print(json.dumps({'success':True,'native_frames':len(tiles),'requested':len(data['frames']),
        'contact_sheet':str(output/'native-contact.jpg') if tiles else None,'report':str(output/'inspection.json'),
        'warning':'Human/vision review still required; occupancy is not visual quality.'}))

if __name__=='__main__': main()
