import os,sys,json,subprocess,tempfile
from pathlib import Path
os.environ['REEL_CONTENT']='relationship'
os.environ.setdefault('CHROMIUM_PATH','/usr/bin/chromium')
import generate as g, relationship as r, character_factory as c
from reel_growth import duration
out=Path(sys.argv[1]).resolve(); out.mkdir(exist_ok=True,parents=True)
history=[]; table=[]; jobs=[]
for kind,stories in r.FALLBACK.items():
 prior=[]
 for i,(topic,title,rows) in enumerate(stories):
  data=r._fallback(kind,prior); prior.append(topic)
  g.reel_rules.edit_script(data,kind)
  with tempfile.TemporaryDirectory() as tmp:
   raw=tmp+'/raw.wav'; fitted=tmp+'/fit.wav'
   subprocess.run(['espeak','-v','ta','-s','165','-w',raw,' '.join(scene['voice_text'] for scene in data['scenes'])],check=True)
   cleaned=g.reel_rules.tighten_voice(raw,tmp+'/tight.wav')
   d=duration(cleaned); _,final=g.lock_audio_tempo(cleaned,fitted)
   g.reel_rules.check_voice(fitted,final)
   table.append(dict(category=kind,topic=topic,raw_seconds=d,ratio=d/58.2,final_seconds=final))
   if (kind,i) in [('relationship',0),('relationship',2),('psychology',2)]:
    sig=c.plan(data,history); history.append(sig); n=len(history); (out/f'preview_{n}_signature.json').write_text(json.dumps(sig,indent=2)); audio=out/f'voice_{n}.wav'; audio.write_bytes(Path(fitted).read_bytes()); jobs.append((n,kind,data,audio,final))
(out/'fallback_durations.json').write_text(json.dumps(table,indent=2))
for n,kind,data,audio,final in jobs:
 with tempfile.TemporaryDirectory() as tmp:
  old=os.getcwd(); os.chdir(tmp)
  try:
   timings=g.align_scenes_to_audio(data['scenes'],final,str(audio)); assets=g.render_story_assets(data['scenes'],timings)
   clips=[g.render_story_clip(j,a,st,dur,str(audio)) for j,(a,(st,_,dur)) in enumerate(zip(assets,timings))]
   accent=c.PALETTES[data['scenes'][0]['palette_id']][2]
   captions='mg_scene_captions.ass'
   g.reel_rules.write_captions(captions,data['scenes'],timings,kind,accent)
   video=out/f'preview_{n}.mp4'
   g.assemble_final_reel(clips,timings,assets,str(video),str(audio),captions)
   g.check_final_mp4(str(video))
   g.reel_rules.media_checks(video)
   (out/f'preview_{n}_ffprobe.json').write_bytes(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(video)]))
   for t in (4,25,49): subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',str(video),'-frames:v','1','-q:v','2',str(out/f'preview_{n}_{t}s.jpg')],check=True)
  finally: os.chdir(old)
