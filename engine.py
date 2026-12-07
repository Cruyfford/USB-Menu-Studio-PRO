"""DVD-Video authoring backend. No web server."""
import os, sys, shutil, subprocess, tempfile, time, json, re, math
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw

ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
def candidates(name, custom=""):
    suffix = ".exe" if os.name=="nt" else ""
    dirs = [Path(custom)] if custom else []
    dirs += [ROOT/"tools", ROOT/"tools"/"bin", ROOT/"tool", ROOT/"tool"/"bin", ROOT]
    if name=="ffmpeg" and os.name=="nt":
        dirs += [Path("C:/ffmpeg/bin"),Path("C:/ffmpeg")]
        if os.getenv("LOCALAPPDATA"):
            local=Path(os.environ["LOCALAPPDATA"])
            dirs += [local/"Microsoft"/"WinGet"/"Links",local/"Microsoft"/"WindowsApps"]
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.getenv(key):
            d=Path(os.environ[key])/"DVDStyler"
            dirs += [d/"bin", d]
    seen=set()
    for d in dirs:
        for p in (d/(name+suffix), d/"bin"/(name+suffix)):
            if p.is_file() and str(p.resolve()).lower() not in seen:
                p=str(p.resolve());seen.add(p.lower());yield p
    p=shutil.which(name) or shutil.which(name+suffix)
    if p and p.lower() not in seen:yield p

def tool(name, custom=""):
    return next(candidates(name,custom),None)

def launch(args,cwd=None,input_file=None,output_file=None,timeout=None):
    # PyInstaller's Windows bootloader changes DLL lookup globally. External
    # DVDStyler programs must use their own libraries, not bundled Qt/Python DLLs.
    exe=Path(args[0]).resolve()
    env=os.environ.copy()
    bundle=str(getattr(sys,"_MEIPASS",""))
    parts=[p for p in env.get("PATH","").split(os.pathsep) if p and not (bundle and (p.lower().rstrip("\\/")==bundle.lower().rstrip("\\/") or p.lower().startswith(bundle.lower()+os.sep)))]
    env["PATH"]=os.pathsep.join([str(exe.parent),str(exe.parent/"bin"),str(exe.parent.parent),str(exe.parent.parent/"bin")]+parts)
    kernel=None
    if os.name=="nt" and getattr(sys,"frozen",False):
        import ctypes
        kernel=ctypes.windll.kernel32
        kernel.SetDllDirectoryW(None)
    try:
        p=subprocess.Popen([str(a) for a in args],cwd=cwd,env=env,stderr=subprocess.PIPE,stdout=output_file if output_file is not None else subprocess.PIPE,stdin=input_file if input_file is not None else subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    finally:
        if kernel is not None:kernel.SetDllDirectoryW(bundle or None)
    try:
        out,err=p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill();p.communicate();raise RuntimeError(str(exe)+": timed out")
    return p.returncode,out or b"",err or b""

def failure(args, code, err, out=b""):
    unsigned=code & 0xffffffff
    reasons={0xc0000135:"Missing dependent DLL. Install DVDStyler and use its original bin folder; do not copy only the EXE.",0xc000007b:"Invalid executable or incompatible 32/64-bit DLL.",0xc0000142:"DLL initialization failed.",0xc0000005:"External tool crashed (access violation)."}
    detail=(err or out).decode(errors="replace")[-6500:].strip()
    return f"{args[0]}\nExit code: {code} (0x{unsigned:08X})\n"+reasons.get(unsigned,"")+"\n"+(detail or "No diagnostic output from the executable.")

def run(args, cwd=None, input_file=None, output_file=None):
    code,out,err=launch(args,cwd,input_file,output_file)
    if code:raise RuntimeError(failure(args,code,err,out))
    return out

def check_tool(name,custom=""):
    notes=[]; valid=[]
    for exe in candidates(name,custom):
        try:
            args=[exe,"-version" if name=="ffmpeg" else "-h"]
            code,out,err=launch(args,timeout=12)
            info=(out+err).decode(errors="replace")
            # DVD authoring tools may return 1 for help, but must actually
            # identify themselves; a loader failure often has empty stderr.
            if code in (0,1,2) and name.lower() in info.lower():
                if name!="ffmpeg":return exe,notes
                m=re.search(r"ffmpeg version\s+(?:n|v)?(\d+)\.(\d+)(?:\.(\d+))?",info,re.I)
                version=tuple(int(x or 0) for x in m.groups()) if m else (0,0,0)
                valid.append((version, "dvdstyler" not in exe.lower(), exe))
                continue
            notes.append(failure(args,code,err,out))
        except Exception as e:notes.append(exe+": "+str(e))
    if valid:
        version,_,exe=max(valid,key=lambda item:(item[0],item[1]))
        notes.append("Selected FFmpeg "+(".".join(map(str,version)) if version[0] else "(version string not parsed)")+" - "+exe)
        return exe,notes
    if not notes:notes.append(name+": executable not found")
    return None,notes

def check_all(custom=""):
    found={};notes=[]
    for name in ("ffmpeg","spumux","dvdauthor"):
        path,errors=check_tool(name,custom)
        if path:found[name]=path;notes.append(name+": OK - "+path)
        notes.extend(errors)
    return found,notes

def dvd_scale(h):
    # Compatible with older FFmpeg builds shipped with DVDStyler.
    # Fit display aspect ratio into a square-pixel 16:9 canvas and round
    # each dimension to an even number without force_divisible_by.
    return ("scale=w='max(2,trunc(min(1024,576*dar)/2)*2)':"
            "h='max(2,trunc(min(576,1024/dar)/2)*2)',setsar=1,"
            "pad=1024:576:(ow-iw)/2:(oh-ih)/2,"
            f"scale=720:{h},setsar=1")

def bounds(b,h):
    x,y,w,ht=[int(b[k]) for k in ("x","y","w","h")]
    if min(x,y)<0 or min(w,ht)<20 or x+w>960 or y+ht>540:
        raise ValueError("Button outside canvas or too small")
    return tuple(int(v)//2*2 for v in (x*720/960,y*h/540,(x+w)*720/960,(y+ht)*h/540))

def make_overlay(path,rects,h,color):
    im=Image.new("P",(720,h),0)
    rgb=tuple(bytes.fromhex(color.lstrip("#")))
    im.putpalette([0,0,0,*rgb]+[0]*762)
    im.info["transparency"]=0
    d=ImageDraw.Draw(im)
    for x,y,x1,y1 in rects:
        d.rectangle((x,y,x1-1,y1-1),outline=1,width=3)
    im.save(path,transparency=0,bits=2)

def export(project, screens, out, custom="", replace=False, log=print):
    eps=project["episodes"]
    if not 1<=len(eps)<=99 or not screens: raise ValueError("Add 1–99 episodes and at least one menu")
    out=Path(out).resolve()
    if not out.is_dir(): raise ValueError("Choose an existing USB folder")
    dest=out/"VIDEO_TS"
    if dest.exists() and not replace: raise ValueError("VIDEO_TS exists; choose another folder or enable backup")
    tools,notes=check_all(custom)
    for note in notes:log(note)
    if len(tools)!=3:raise RuntimeError("Authoring tools failed preflight:\n"+"\n".join(notes))
    ff=tools["ffmpeg"]
    standard=project.get("format","ntsc").lower()
    if standard not in ("ntsc","pal"):raise ValueError("Invalid DVD format")
    h=576 if standard=="pal" else 480
    target=standard+"-dvd"
    duration=max(5,min(600,int(project.get("duration",30))))
    for ep in eps:
        if not Path(ep).is_file(): raise ValueError("Missing episode: "+ep)
    for name in ("motion","music","intro"):
        if project.get(name) and not Path(project[name]).is_file(): raise ValueError("Missing "+name)
    # Probe audio independently: an MP4 background may itself contain music.
    def probe_audio(path):
        if not path:return False,0
        _,_,err=launch([ff,"-hide_banner","-i",str(Path(path).resolve())],timeout=30)
        info=err.decode(errors="replace")
        m=re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",info)
        seconds=(int(m[1])*3600+int(m[2])*60+float(m[3])) if m else 0
        return bool(re.search(r"Stream .*Audio:",info)),seconds
    music=project.get("music")
    if music:
        has_audio,audio_length=probe_audio(music)
        if not has_audio:raise ValueError("Selected music has no readable audio track")
    elif project.get("videoAudio",True) and project.get("motion"):
        has_audio,audio_length=probe_audio(project["motion"])
        music=project["motion"] if has_audio else None
    else:
        audio_length=0
    if music and project.get("fullTrack",True) and audio_length>0:
        duration=max(1,math.ceil(audio_length))
    log(f"Menu cycle: {duration} seconds; audio: {Path(music).name if music else 'silent'}")
    def el(parent,tag,**attrs): return ET.SubElement(parent,tag,{k:str(v) for k,v in attrs.items()})
    def command(parent,tag,txt,**attrs): el(parent,tag,**attrs).text=txt
    def encode_video(src,dst,wd):
        run([ff,"-y","-hide_banner","-loglevel","error","-i",str(Path(src).resolve()),"-map","0:v:0","-map","0:a:0?","-vf",dvd_scale(h),"-target",target,"-aspect","16:9","-c:a","ac3","-ac","2",dst],wd)
    with tempfile.TemporaryDirectory(prefix="USBStudio-") as wd:
        wd=Path(wd)
        xml=ET.Element("dvdauthor",dest="dvd",format=standard)
        vm=el(xml,"vmgm");command(vm,"fpc","jump titleset 1 menu entry root;")
        ts=el(xml,"titleset"); menus=el(ts,"menus")
        el(menus,"video",format=standard,aspect="16:9");el(menus,"audio",format="ac3")
        for i,s in enumerate(screens,1):
            log(f"Rendering menu {i}/{len(screens)}")
            p=f"menu{i}"; buttons=s["buttons"]
            if not 1<=len(buttons)<=36: raise ValueError("Each menu needs 1–36 buttons")
            rects=[bounds(b,h) for b in buttons]
            for j,a in enumerate(rects):
                for b in rects[:j]:
                    if a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]:
                        raise ValueError("Overlapping DVD buttons in menu "+str(i))
            shutil.copyfile(s["png"],wd/(p+".png"))
            make_overlay(wd/(p+"-base.png"),[],h,"#ffffff")
            make_overlay(wd/(p+"-hi.png"),rects,h,project.get("highlight","#ffd62d"))
            make_overlay(wd/(p+"-sel.png"),rects,h,project.get("pressed","#ff641e"))
            sx=ET.Element("subpictures",format=standard.upper())
            spu=el(el(sx,"stream"),"spu",start="00:00:00.00",image=p+"-base.png",highlight=p+"-hi.png",select=p+"-sel.png",force="yes")
            for j,(x,y,x1,y1) in enumerate(rects,1):el(spu,"button",name=f"b{j}",x0=x,y0=y,x1=x1,y1=y1)
            ET.ElementTree(sx).write(wd/(p+".xml"),encoding="utf-8")
            args=[ff,"-y","-hide_banner","-loglevel","error"]
            motion=project.get("motion")
            if motion:
                args+=["-stream_loop","-1","-i",str(Path(motion).resolve()),"-loop","1","-i",p+".png"]
                ai=2; vf=["-filter_complex_threads","1","-filter_complex",f"[0:v]scale=960:540:force_original_aspect_ratio=increase,crop=960:540,setsar=1[bg];[1:v]format=rgba[fg];[bg][fg]overlay=0:0:shortest=1,scale=720:{h},setsar=1[v]","-map","[v]"]
            else:
                args+=["-loop","1","-i",p+".png"];ai=1;vf=["-vf",f"scale=720:{h},setsar=1","-map","0:v:0"]
            if music: args+=["-stream_loop","-1","-i",str(Path(music).resolve())]
            else: args+=["-f","lavfi","-i","anullsrc=r=48000:cl=stereo"]
            args+=vf+["-map",f"{ai}:a:0","-t",str(duration),"-target",target,"-aspect","16:9","-af","aresample=48000:async=1:first_pts=0","-ar","48000","-ac","2","-c:a","ac3","-b:a","192k",p+"-raw.mpg"]
            run(args,wd)
            with open(wd/(p+"-raw.mpg"),"rb") as src,open(wd/(p+".mpg"),"wb") as dst:
                run([tools["spumux"],"-m","dvd","-v","2",p+".xml"],wd,src,dst)
            if (wd/(p+".mpg")).stat().st_size==0:raise RuntimeError("spumux produced an empty menu stream")
            pgc=el(menus,"pgc",**({"entry":"root"} if i==1 else {}))
            if i==1 and project.get("intro"):command(pgc,"pre",f"if (g1 == 0) {{ g1=1; jump menu {len(screens)+1}; }}")
            el(pgc,"vob",file=p+".mpg")
            for j,b in enumerate(buttons,1):
                a=b["action"]
                if a=="all": txt="g0=1; jump title 1;"
                elif a.startswith("menu:") and 1<=int(a[5:])<=len(screens):txt=f"jump menu {int(a[5:])};"
                elif a.startswith("episode:") and 1<=int(a[8:])<=len(eps):txt=f"g0=0; jump title {int(a[8:])};"
                else: raise ValueError("Invalid button action "+a)
                command(pgc,"button",txt,name=f"b{j}")
            command(pgc,"post",f"jump menu {i};")
        if project.get("intro"):
            log("Encoding intro")
            encode_video(project["intro"],"intro.mpg",wd)
            pgc=el(menus,"pgc");el(pgc,"vob",file="intro.mpg");command(pgc,"post","jump menu 1;")
        titles=el(ts,"titles");el(titles,"video",format=standard,aspect="16:9");el(titles,"audio",format="ac3")
        for i,ep in enumerate(eps,1):
            log(f"Encoding episode {i}/{len(eps)}")
            encode_video(ep,f"title{i}.mpg",wd)
            pgc=el(titles,"pgc");el(pgc,"vob",file=f"title{i}.mpg")
            command(pgc,"post",(f"if (g0 == 1) jump title {i+1}; " if i<len(eps) else "")+"g0=0; call menu entry root;")
        ET.ElementTree(xml).write(wd/"dvd.xml",encoding="utf-8")
        log("Authoring DVD navigation ("+standard.upper()+")")
        try:
            run([tools["dvdauthor"],"-x","dvd.xml"],wd)
        except Exception:
            diagnostic=Path.home()/".usb-menu-studio";diagnostic.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(wd/"dvd.xml",diagnostic/"last-dvd.xml")
            raise
        src=wd/"dvd"/"VIDEO_TS"
        if not (src/"VIDEO_TS.IFO").is_file(): raise RuntimeError("DVD authoring did not produce IFO")
        stage=out/(".USBStudio-"+str(time.time_ns()))
        backup=None
        try:
            shutil.copytree(src,stage)
            if dest.exists():
                backup=out/("VIDEO_TS.backup-"+str(time.time_ns()));dest.rename(backup)
            try:stage.rename(dest)
            except Exception:
                if backup:backup.rename(dest)
                raise
            (out/"AUDIO_TS").mkdir(exist_ok=True)
            (out/"USBMenuStudio.project.json").write_text(json.dumps(project,ensure_ascii=False,indent=2),encoding="utf-8")
        finally:
            if stage.exists():shutil.rmtree(stage)
        log("Finished: "+str(dest))
