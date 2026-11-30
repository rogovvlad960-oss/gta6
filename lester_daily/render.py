"""Free deterministic 1080x1920 preview rendering; only supplied audio is audible."""
import hashlib,json,math,re,subprocess
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).parent

def run(args):subprocess.run(args,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=900)
def duration(path):return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(path)]))
def ass_time(t):
 cs=int(round(t*100));return f'{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'
def captions(words,target,settings):
 size=settings.get('subtitle_size',52);y=settings.get('subtitle_y',1430);font=ImageFont.truetype(str(ROOT/'assets/body.ttf'),size);events=[];groups=[];group=[]
 for item in words:
  word=item['word']
  if word.startswith('[')or word.startswith('<'):continue
  if word in('гэ-тэ-а','гэ-тэ-а́'):word='GTA'
  elif word.lower()=='шесть'and group and group[-1]['word']=='GTA':group[-1]['word']='GTA 6';group[-1]['end']=item['end'];continue
  word=re.sub(r'[.,!?;:…]','',word).lower()if word not in('GTA','GTA 6')and not re.fullmatch(r'[LR][12]',word)else word
  if not word:continue
  proposed=' '.join([x['word']for x in group]+[word])
  if group and(len(group)>=3 or font.getlength(proposed)>880):groups.append(group);group=[]
  group.append({**item,'word':word})
 if group:groups.append(group)
 for group in groups:
  start=group[0]['start'];end=max(group[-1]['end'],start+.12);widths=[font.getlength(x['word'])for x in group];gap=font.getlength(' ');x=540-(sum(widths)+gap*(len(widths)-1))/2
  focus=next((i for i,v in enumerate(group)if re.search(r'ошибк|важно|проверь',v['word'],re.I)),next((i for i,v in enumerate(group)if re.search(r'\d|GTA',v['word'],re.I)),-1))
  for index,(item,width) in enumerate(zip(group,widths)):
   word=item['word'].replace('{','').replace('}','');accent=index==focus;style='Accent'if accent else'Default'
   events.append(f'Dialogue: 1,{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{{\\an7\\pos({int(x)},{y})\\fad(70,70)}}{word}')
   x+=width+gap
 header='''[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n'''
 header+=f'Style: Default,Inter,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H99000000,-1,0,0,0,100,100,0,0,1,2,1,7,20,20,20,1\n'
 header+=f'Style: Accent,Inter,{size},&H00BA64FF,&H00BA64FF,&H00251624,&H00251624,-1,0,0,0,100,100,0,0,3,5,0,7,20,20,20,1\n'
 header+='[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n';target.write_text(header+'\n'.join(events))

def overlay(headline,target):
 im=Image.new('RGBA',(1080,1920),(0,0,0,0));d=ImageDraw.Draw(im);body=ImageFont.truetype(str(ROOT/'assets/body.ttf'),23);d.text((56,48),'ДОСЬЕ / ЛЕСТЕР',font=body,fill='#f0edf4');d.text((800,48),'@lesterdossier',font=body,fill='#f486ca')
 size=54
 while size>=32:
  face=ImageFont.truetype(str(ROOT/'assets/headline.otf'),size);lines=[];line=''
  for word in headline.upper().split():
   if face.getlength((line+' '+word).strip())>960 and line:lines.append(line);line=word
   else:line=(line+' '+word).strip()
  if line:lines.append(line)
  if len(lines)<=2:break
  size-=2
 for i,line in enumerate(lines[:2]):d.text(((1080-face.getlength(line))/2,115+i*(size+14)),line,font=face,fill='#ffffff',stroke_width=2,stroke_fill='#17111e')
 im.save(target)

def render(work,plan,settings=None):
 settings=settings or{};work=Path(work);voice=work/'voice.wav';total=duration(voice);front=plan['front_duration'];outro_start=plan['outro_start'];tail=1.4;parts=[]
 def normalize(src,name,length):
  out=work/name;run(['ffmpeg','-v','error','-y','-i',str(src),'-an','-vf','scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1','-t',str(length),'-c:v','libx264','-preset','fast','-crf','18','-threads','2','-pix_fmt','yuv420p',str(out)]);return out
 parts.append(normalize(work/'front.mp4','front-ready.mp4',front))
 length=outro_start-front;count=max(1,math.ceil(length/3.3));images=[]
 for i,value in enumerate(plan['images']):
  if value.startswith('https://resource2.heygen.ai/'):
   import urllib.request
   path=work/f'picture-{i}.jpg'
   with urllib.request.urlopen(value,timeout=60)as r:path.write_bytes(r.read(9_000_000))
   images.append(path)
  else:images.append(ROOT.parent/value)
 story=None;story_length=0
 if plan.get('video_url'):
  import urllib.request
  story=work/'story.mp4'
  with urllib.request.urlopen(plan['video_url'],timeout=120)as r:story.write_bytes(r.read(49_000_000))
  story_length=duration(story)
 for i in range(count):
  shot=work/f'scene-{i}.mp4';seconds=min(3.3,length-i*3.3);image=images[i%len(images)]
  filters='[0:v]tpad=stop_mode=clone:stop_duration=3.3,split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=28[bg];[b]scale=1020:1080:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,zoompan=z=1.025+0.0003*on:x=iw/2-iw/zoom/2:y=ih/2-ih/zoom/2:d=1:s=1080x1920:fps=30,setsar=1[v]'
  if story and i*3.3<story_length-1:
   source=['-ss',str(i*3.3),'-i',str(story)];filters='[0:v]tpad=stop_mode=clone:stop_duration=3.3,split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=28[bg];[b]scale=1020:1200:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,fps=30,setsar=1[v]'
  else:source=['-loop','1','-i',str(image)]
  run(['ffmpeg','-v','error','-y',*source,'-filter_complex',filters,'-map','[v]','-t',str(seconds),'-an','-c:v','libx264','-preset','fast','-crf','18','-threads','2','-pix_fmt','yuv420p',str(shot)]);parts.append(shot)
 parts.append(normalize(work/'outro.mp4','outro-ready.mp4',total-outro_start));concat=work/'concat.txt';concat.write_text(''.join("file '"+str(x)+"'\n"for x in parts));joined=work/'joined.mp4';run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(joined)])
 overlay(settings.get('headline',plan['headline']),work/'overlay.png');captions(plan['words'],work/'captions.ass',settings)
 cta=Image.new('RGBA',(660,130),(0,0,0,0));draw=ImageDraw.Draw(cta);draw.rounded_rectangle((2,2,658,128),radius=34,fill='#17101fee',outline='#f486ca',width=2);avatar=Image.open(ROOT/'assets/avatar.jpg').convert('RGBA').resize((98,98));mask=Image.new('L',(98,98));ImageDraw.Draw(mask).ellipse((0,0,98,98),fill=255);cta.paste(avatar,(18,16),mask);font=ImageFont.truetype(str(ROOT/'assets/body.ttf'),45);draw.text((142,39),'@lesterdossier',font=font,fill='white');cta.save(work/'cta.png')
 filters=f"[0:v]tpad=stop_mode=clone:stop_duration={tail},split[clear][blur];[blur]gblur=sigma=6[soft];[clear][soft]overlay=enable='gte(t,{total-1.2})'[scene];[scene][2:v]overlay=0:0,ass={work/'captions.ass'}:fontsdir={ROOT/'assets'}[sub];[sub][3:v]overlay=(W-w)/2:1550:enable='gte(t,{total})',drawbox=color=white@0.35:t=fill:enable='between(t,{total*.28},{total*.28+.055})+between(t,{total*.59},{total*.59+.055})'[v]"
 if not settings.get('hide_sfx'):
  filters+=f";[4:a]volume=0.7,adelay={int(total*1000)}|{int(total*1000)}[fx];[1:a][fx]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.89[a]";audio=['-map','[a]']
 else:audio=['-map','1:a']
 result=work/'lester-daily.mp4';args=['ffmpeg','-v','error','-y','-i',str(joined),'-i',str(voice),'-loop','1','-i',str(work/'overlay.png'),'-loop','1','-i',str(work/'cta.png')]
 if not settings.get('hide_sfx'):args+=['-i',str(ROOT/'assets/sound16.mp3')]
 args+=['-filter_complex',filters,'-map','[v]',*audio,'-t',str(total+tail),'-c:v','libx264','-preset','fast','-crf','18','-threads','2','-c:a','aac','-b:a','192k','-movflags','+faststart',str(result)];run(args)
 run(['ffmpeg','-v','error','-i',str(result),'-f','null','-']);return result
