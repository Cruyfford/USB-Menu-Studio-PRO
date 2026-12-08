from pathlib import Path
import subprocess, shutil
root=Path(__file__).resolve().parent/"assets"
root.mkdir(exist_ok=True)
ff=shutil.which("ffmpeg")
if not ff:raise SystemExit("FFmpeg is required to generate the built-in assets")
spec=[("01-Neon-Circuit","0x071228","0x14c8f5"),("02-Royal-Orbits","0x0f122c","0xecb346"),("03-Crimson-Energy","0x280416","0xff5519"),("04-Cosmic-Nebula","0x130630","0xb253ff"),("05-Ocean-Waves","0x051f2d","0x1ecdbf"),("06-Sakura-Glow","0x311233","0xff83ba"),("07-Electric-Storm","0x081535","0x6191ff"),("08-Forest-Lights","0x071e16","0x55c886")]
for i,(name,bg,accent) in enumerate(spec):
    out=root/(name+".mp4")
    if out.exists():continue
    src=f"color=c={bg}:s=640x360:r=25:d=8"
    # Animated grid + orbiting bars; original generated graphics, no external stock media.
    filters=f"drawgrid=w={48+i*8}:h={48+i*8}:t=1:c={accent}@0.2"
    for j in range(5):
        filters+=f",drawbox=x='(iw-100)*(0.5+0.48*sin(t*{0.8+j*.25}+{j*1.2}))':y='(ih-60)*(0.5+0.46*cos(t*{0.9+j*.1}+{j}))':w=100:h=60:color={accent}@0.22:t=fill"
    # drawbox expression time support varies by ffmpeg; geq provides deterministic animated luminance instead.
    filters=f"format=yuv444p,geq=lum='clip(lum(X,Y)+38*(1+sin(X/28+Y/37+T*2+{i}))*(1+sin(X/73-Y/41-T*1.6))/4,0,255)':cb='cb(X,Y)':cr='cr(X,Y)',drawgrid=w={48+i*8}:h={48+i*8}:t=1:c={accent}@0.20,format=yuv420p"
    subprocess.run([ff,"-y","-loglevel","error","-f","lavfi","-i",src,"-vf",filters,"-c:v","libx264","-preset","fast","-crf","24","-an",str(out)],check=True)
for name,notes in [("01-Celestial",[131,165,196]),("02-Midnight",[110,131,165]),("03-Heroic",[147,185,220]),("04-Ocean",[98,147,196])]:
    out=root/(name+".mp3")
    if out.exists():continue
    expr="+".join(f"0.045*sin(2*PI*{n}*t)*(0.65+0.35*sin(2*PI*t/4+{i}))" for i,n in enumerate(notes))
    subprocess.run([ff,"-y","-loglevel","error","-f","lavfi","-i",f"aevalsrc={expr}:s=44100:d=12","-af","afade=t=in:d=0.3,afade=t=out:st=11.7:d=0.3","-b:a","128k",str(out)],check=True)

# Original button sounds and static backgrounds.
import math, struct, wave
from PIL import Image, ImageDraw
for kind,hz,duration in [("focus",660,.09),("press",990,.15)]:
    with wave.open(str(root/("button-"+kind+".wav")),"wb") as w:
        w.setparams((1,2,22050,0,"NONE","not compressed"))
        w.writeframes(b"".join(struct.pack("<h",int(7000*math.sin(2*math.pi*hz*i/22050)*(1-i/(22050*duration)))) for i in range(int(22050*duration))))
for i,(name,bg,accent) in enumerate(spec):
    for variant in range(2):
        im=Image.new("RGB",(960,540),"#"+bg[2:]);d=ImageDraw.Draw(im)
        c="#"+accent[2:]
        if variant==0:
            for n in range(1,12):d.ellipse((480-n*47,270-n*26,480+n*47,270+n*26),outline=c,width=2)
        else:
            for x in range(-540,960,72):d.line((x,540,x+540,0),fill=c,width=2)
        im.save(root/(name+("-orbits" if variant==0 else "-lines")+".png"))
