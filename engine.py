"""DVD-Video authoring backend. No web server."""
import os, sys, shutil, subprocess, tempfile, time, json, re, math, threading
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw
from shapes import polygon

ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
def candidates(name, custom=""):
    suffix = ".exe" if os.name=="nt" else ""
    dirs = [Path(custom)] if custom else []
    # Bundled copies shipped inside the program folder come first.
    dirs += [ROOT/"tools"/("ffmpeg" if name=="ffmpeg" else "dvd"), ROOT/"tools", ROOT/"tools"/"bin", ROOT/"tool", ROOT/"tool"/"bin", ROOT]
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

class Cancelled(RuntimeError):pass
CANCEL=threading.Event()
_ACTIVE=set();_LOCK=threading.Lock()
def cancel():
    """Stop the running export: kill the active external process and refuse new ones."""
    CANCEL.set()
    with _LOCK:
        for p in list(_ACTIVE):
            try:p.kill()
            except Exception:pass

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
    with _LOCK:_ACTIVE.add(p)
    try:
        out,err=p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill();p.communicate();raise RuntimeError(str(exe)+": timed out")
    finally:
        with _LOCK:_ACTIVE.discard(p)
    return p.returncode,out or b"",err or b""

def failure(args, code, err, out=b""):
    unsigned=code & 0xffffffff
    reasons={0xc0000135:"Missing dependent DLL. Install DVDStyler and use its original bin folder; do not copy only the EXE.",0xc000007b:"Invalid executable or incompatible 32/64-bit DLL.",0xc0000142:"DLL initialization failed.",0xc0000005:"External tool crashed (access violation)."}
    detail=(err or out).decode(errors="replace")[-6500:].strip()
    return f"{args[0]}\nExit code: {code} (0x{unsigned:08X})\n"+reasons.get(unsigned,"")+"\n"+(detail or "No diagnostic output from the executable.")

def run(args, cwd=None, input_file=None, output_file=None):
    if CANCEL.is_set():raise Cancelled("Cancelled")
    code,out,err=launch(args,cwd,input_file,output_file)
    if CANCEL.is_set():raise Cancelled("Cancelled")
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
            if ((code & 0xffffffff)>>28)!=0xC and name.lower() in info.lower():  # spumux -h exits 255 (Linux) or -1 (Windows); 0xC... are Windows crashes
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

def motion_fit(project):
    """Filter that turns the motion video [0:v] into a 960x540 [bg]; only 'fill' crops."""
    mode=project.get("bgFit","blur")
    if mode=="fill":return "[0:v]scale=960:540:force_original_aspect_ratio=increase,crop=960:540,setsar=1[bg];"
    if mode=="stretch":return "[0:v]scale=960:540,setsar=1[bg];"
    fit="scale=960:540:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1"
    if mode=="bars":
        col="0x"+re.sub(r"[^0-9a-fA-F]","",project.get("bg","#000000"))[:6].ljust(6,"0")
        return f"[0:v]{fit},pad=960:540:(ow-iw)/2:(oh-ih)/2:color={col}[bg];"
    return ("[0:v]split[m0][m1];[m0]scale=960:540:force_original_aspect_ratio=increase,crop=960:540,scale=32:18,"
            "scale=960:540,eq=brightness=-0.12,setsar=1[blur];[m1]"+fit+"[fit];[blur][fit]overlay=(W-w)/2:(H-h)/2[bg];")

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

def make_overlay(path,rects,h,color,buttons=None):
    """2-bit highlight image. The outline follows each button's shape (scaled from the 960x540 canvas)."""
    im=Image.new("P",(720,h),0)
    rgb=tuple(bytes.fromhex(color.lstrip("#")))
    im.putpalette([0,0,0,*rgb]+[0]*762)
    im.info["transparency"]=0
    d=ImageDraw.Draw(im)
    for n,(x,y,x1,y1) in enumerate(rects):
        b=(buttons or [{}]*len(rects))[n]
        shape=b.get("shape","rect")
        if shape=="rect" and float(b.get("radius",0))<4:
            d.rectangle((x,y,x1-1,y1-1),outline=1,width=3);continue
        sx,sy=720/960,h/540
        pts=polygon(shape,b["x"],b["y"],b["w"],b["h"],float(b.get("radius",10)),inset=2)
        pts=[(min(x1-1,max(x,px*sx)),min(y1-1,max(y,py*sy))) for px,py in pts]  # stay inside the DVD button area
        d.polygon(pts,outline=1,width=3)
    im.save(path,transparency=0,bits=2)

TEXT_SUBS={"ass","ssa","subrip","srt","mov_text","webvtt","text"}
def probe(ff,path):
    """Parse `ffmpeg -i` output: duration and streams (type, n within type, language, codec, default)."""
    _,_,err=launch([ff,"-hide_banner","-i",str(Path(path).resolve())],timeout=60)
    info=err.decode(errors="replace")
    m=re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",info)
    seconds=(int(m[1])*3600+int(m[2])*60+float(m[3])) if m else 0
    streams=[];count={}
    for line in info.splitlines():
        m=re.match(r"\s*Stream #\d+:\d+(?:\[\w+\])?(?:\((\w+)\))?:\s*(Video|Audio|Subtitle|Attachment|Data):\s*([\w-]+)",line)
        if not m:continue
        kind=m[2].lower();n=count.get(kind,0);count[kind]=n+1
        streams.append(dict(kind=kind,n=n,lang=(m[1] or "").lower(),codec=m[3].lower(),default="(default)" in line,
            attached="attached pic" in line))
    return seconds,streams
LANG_ALIASES={"ar":"ara","ara":"ara","arabic":"ara","en":"eng","eng":"eng","english":"eng","ja":"jpn","jpn":"jpn","japanese":"jpn"}
def pick(streams,kind,lang=""):
    items=[s for s in streams if s["kind"]==kind and not s.get("attached")]
    if not items:return None
    want=LANG_ALIASES.get(lang.lower(),lang.lower()) if lang else ""
    if want:
        for s in items:
            if s["lang"] and (s["lang"]==want or LANG_ALIASES.get(s["lang"])==want):return s
    for s in items:
        if s["default"]:return s
    return items[0]
def has_filter(ff,name):
    _,out,err=launch([ff,"-hide_banner","-filters"],timeout=30)
    return re.search(r"\s"+re.escape(name)+r"\s",(out+err).decode(errors="replace")) is not None
def free_bytes(path):
    try:return shutil.disk_usage(path).free
    except OSError:return None
def gb(n):return f"{n/1024**3:.1f} GB"

def export(project, screens, out, custom="", replace=False, log=print, progress=None, iso=None):
    """Author the DVD. `out` = USB folder for VIDEO_TS (or "" for none); `iso` = path of a DVD ISO image to write (or None)."""
    CANCEL.clear()
    eps=project["episodes"]
    if not 1<=len(eps)<=99 or not screens: raise ValueError("Add 1–99 episodes and at least one menu")
    if not out and not iso: raise ValueError("Choose a USB folder or an ISO file")
    if iso:
        iso=Path(iso).resolve()
        if not iso.parent.is_dir(): raise ValueError("ISO folder does not exist: "+str(iso.parent))
    if out:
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
        duration=max(5,min(600,math.ceil(audio_length)))
    log(f"Menu cycle: {duration} seconds; audio: {Path(music).name if music else 'silent'}")
    def el(parent,tag,**attrs): return ET.SubElement(parent,tag,{k:str(v) for k,v in attrs.items()})
    def command(parent,tag,txt,**attrs): el(parent,tag,**attrs).text=txt
    sub_mode=project.get("subMode","burn")
    can_ass=None
    def encode_video(src,dst,wd,tag):
        nonlocal can_ass
        src=str(Path(src).resolve());_,streams=probe(ff,src)
        a=pick(streams,"audio",project.get("audioLang",""))
        args=[ff,"-y","-hide_banner","-loglevel","error","-i",src]
        s=pick(streams,"subtitle",project.get("subLang","ara")) if sub_mode=="burn" else None
        vf=dvd_scale(h);vmap=["-map","0:v:0"]
        if s and s["codec"] in TEXT_SUBS:
            if can_ass is None:can_ass=has_filter(ff,"subtitles")
            if not can_ass:log("Warning: this FFmpeg has no libass; subtitles skipped");s=None
            else:
                fonts=Path(wd)/f"fonts-{tag}";fonts.mkdir(exist_ok=True)
                launch([ff,"-hide_banner","-loglevel","quiet","-dump_attachment:t","","-i",src],cwd=fonts,timeout=120)  # embedded MKV fonts
                run([ff,"-y","-hide_banner","-loglevel","error","-i",src,"-map",f"0:s:{s['n']}","-c:s","ass",f"sub-{tag}.ass"],wd)
                vf=f"subtitles=sub-{tag}.ass:fontsdir=fonts-{tag},"+vf
        elif s:
            vf=None;vmap=["-filter_complex",f"[0:v:0][0:s:{s['n']}]overlay=(W-w)/2:H-h:eof_action=pass,{dvd_scale(h)}[v]","-map","[v]"]
        if s:log(f"  subtitles: track {s['n']+1} {s['lang'] or ''} ({s['codec']}) burned in")
        if a:log(f"  audio: track {a['n']+1} {a['lang'] or ''}")
        args+=vmap+(["-map",f"0:a:{a['n']}"] if a else [])+(["-vf",vf] if vf else [])
        run(args+["-target",target,"-aspect","16:9","-c:a","ac3","-ac","2","-b:a","192k",dst],wd)
    # Disk space: DVD MPEG-2 at about 6.2 Mbit/s. Temp holds encoded streams + authored DVD.
    total_seconds=duration*len(screens)
    for ep in eps:total_seconds+=probe(ff,ep)[0] or 1800
    if project.get("intro"):total_seconds+=probe(ff,project["intro"])[0] or 60
    estimate=int(total_seconds*6.4e6/8)
    work=project.get("workdir") or tempfile.gettempdir()
    if not Path(work).is_dir():raise ValueError("Working folder does not exist: "+work)
    fw,fo=free_bytes(work),(free_bytes(out) if out else None)
    if iso:
        fi=free_bytes(iso.parent)
        if fi is not None and fi<estimate*1.05:raise ValueError(f"Not enough free space for the ISO in {iso.parent}: need about {gb(estimate*1.05)}, free {gb(fi)}")
    log(f"Estimated DVD size: {gb(estimate)}")
    if fw is not None and fw<estimate*2.1:raise ValueError(f"Not enough free space in working folder {work}: need about {gb(estimate*2.1)}, free {gb(fw)}")
    if fo is not None and fo<estimate*1.05:raise ValueError(f"Not enough free space on USB: need about {gb(estimate*1.05)}, free {gb(fo)}")
    steps=len(screens)+len(eps)+(1 if project.get("intro") else 0)+1+(1 if out else 0)+(1 if iso else 0);step=[0]
    def advance(label):
        step[0]+=1;log(label)
        if progress:progress(step[0],steps)
    with tempfile.TemporaryDirectory(prefix="USBStudio-",dir=work) as wd:
        wd=Path(wd)
        xml=ET.Element("dvdauthor",dest="dvd",format=standard)
        vm=el(xml,"vmgm");command(vm,"fpc","jump titleset 1 menu entry root;")
        ts=el(xml,"titleset"); menus=el(ts,"menus")
        el(menus,"video",format=standard,aspect="16:9");el(menus,"audio",format="ac3")
        for i,s in enumerate(screens,1):
            advance(f"Rendering menu {i}/{len(screens)}")
            p=f"menu{i}"; buttons=s["buttons"]
            if not 1<=len(buttons)<=36: raise ValueError("Each menu needs 1–36 buttons")
            rects=[bounds(b,h) for b in buttons]
            for j,a in enumerate(rects):
                for b in rects[:j]:
                    if a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]:
                        raise ValueError("Overlapping DVD buttons in menu "+str(i))
            shutil.copyfile(s["png"],wd/(p+".png"))
            make_overlay(wd/(p+"-base.png"),[],h,"#ffffff")
            make_overlay(wd/(p+"-hi.png"),rects,h,project.get("highlight","#ffd62d"),buttons)
            make_overlay(wd/(p+"-sel.png"),rects,h,project.get("pressed","#ff641e"),buttons)
            sx=ET.Element("subpictures",format=standard.upper())
            spu=el(el(sx,"stream"),"spu",start="00:00:00.00",image=p+"-base.png",highlight=p+"-hi.png",select=p+"-sel.png",force="yes")
            for j,(x,y,x1,y1) in enumerate(rects,1):el(spu,"button",name=f"b{j}",x0=x,y0=y,x1=x1,y1=y1)
            ET.ElementTree(sx).write(wd/(p+".xml"),encoding="utf-8")
            args=[ff,"-y","-hide_banner","-loglevel","error"]
            motion=project.get("motion")
            if motion:
                args+=["-stream_loop","-1","-i",str(Path(motion).resolve()),"-loop","1","-i",p+".png"]
                ai=2; vf=["-filter_complex_threads","1","-filter_complex",f"{motion_fit(project)}[1:v]format=rgba[fg];[bg][fg]overlay=0:0:shortest=1,scale=720:{h},setsar=1[v]","-map","[v]"]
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
            advance("Encoding intro")
            encode_video(project["intro"],"intro.mpg",wd,"intro")
            pgc=el(menus,"pgc");el(pgc,"vob",file="intro.mpg");command(pgc,"post","jump menu 1;")
        titles=el(ts,"titles");el(titles,"video",format=standard,aspect="16:9");el(titles,"audio",format="ac3")
        for i,ep in enumerate(eps,1):
            advance(f"Encoding episode {i}/{len(eps)}: {Path(ep).name}")
            encode_video(ep,f"title{i}.mpg",wd,str(i))
            pgc=el(titles,"pgc");el(pgc,"vob",file=f"title{i}.mpg")
            command(pgc,"post",(f"if (g0 == 1) jump title {i+1}; " if i<len(eps) else "")+"g0=0; call menu entry root;")
        ET.ElementTree(xml).write(wd/"dvd.xml",encoding="utf-8")
        advance("Authoring DVD navigation ("+standard.upper()+")")
        try:
            run([tools["dvdauthor"],"-x","dvd.xml"],wd)
        except Exception:
            diagnostic=Path.home()/".usb-menu-studio";diagnostic.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(wd/"dvd.xml",diagnostic/"last-dvd.xml")
            raise
        src=wd/"dvd"/"VIDEO_TS"
        if not (src/"VIDEO_TS.IFO").is_file(): raise RuntimeError("DVD authoring did not produce IFO")
        if iso:
            advance("Creating DVD ISO image")
            from dvdiso import build_iso, disc_fit
            try:size=build_iso(src,iso,project.get("title","DVD_VIDEO"),cancel=CANCEL.is_set)
            except InterruptedError:raise Cancelled("Cancelled")
            fit=disc_fit(size)
            log(f"ISO: {iso} ({gb(size)}) - "+(f"fits a {fit} disc" if fit else "too large for a DVD disc (over 8.5 GB)"))
        if not out:
            log("Finished: "+str(iso));return
        advance("Copying to USB")
        if CANCEL.is_set():raise Cancelled("Cancelled")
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
            # Picture of the main menu for players' libraries (DiscPlayer-TV shows it as the folder's cover).
            cover=screens[0].get("cover") if screens else None
            if cover and Path(cover).is_file():shutil.copyfile(cover,out/"cover.png")
        finally:
            if stage.exists():shutil.rmtree(stage)
        log("Finished: "+str(dest))


USBHD_FORMAT="usbhd"
def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]+',"_",s or "").strip(" .") or "USB HD"

def export_usbhd(project, screens, out, replace=False, log=print, progress=None):
    """USB HD: the episodes copied as they are (original quality, no DVD conversion) with the designed menu
    as pictures + button positions in menu.json. DiscPlayer-TV opens it with music, motion and remote navigation.

    <out>/<title>/cover.png, menu.json, episodes/NN_name.ext, menus/pageN.png, media/(music|motion|intro).ext
    """
    CANCEL.clear()
    eps=project["episodes"]
    if not eps or not screens:raise ValueError("Add episodes and at least one menu")
    out=Path(out).resolve() if out else None
    if not out or not out.is_dir():raise ValueError("Choose an existing USB folder")
    missing=[x for x in eps if not Path(x).is_file()]
    if missing:raise ValueError("These files were not found:\n"+"\n".join(missing[:15]))
    extras={k:project.get(k,"") for k in ("music","motion","intro")}
    extras={k:v for k,v in extras.items() if v and Path(v).is_file()}
    need=sum(Path(x).stat().st_size for x in eps)+sum(Path(v).stat().st_size for v in extras.values())+20*1024**2
    fo=free_bytes(out)
    if fo is not None and fo<need:raise ValueError(f"Not enough free space on USB: need about {gb(need)}, free {gb(fo)}")
    dest=out/safe_name(project.get("title"))
    if dest.exists() and any(dest.iterdir()) and not replace:
        raise ValueError(f"Folder exists: {dest}\nEnable backup to replace it, or change the disc title")
    stage=out/(".USBHD-"+str(time.time_ns()))
    total=len(eps)+len(extras)+2;step=0
    def advance(msg):
        nonlocal step
        if CANCEL.is_set():raise Cancelled("Cancelled")
        step+=1;log(msg)
        if progress:progress(step,total)
    def copy(src,dst):
        # Chunked copy so Cancel works on big films.
        with open(src,"rb") as a,open(dst,"wb") as b:
            while True:
                if CANCEL.is_set():raise Cancelled("Cancelled")
                buf=a.read(8*1024*1024)
                if not buf:break
                b.write(buf)
        shutil.copystat(src,dst)
    try:
        for d in ("episodes","menus","media"):(stage/d).mkdir(parents=True,exist_ok=True)
        files=[]
        for k,src in enumerate(eps,1):
            name=f"{k:02d}_{Path(src).name}"
            advance(f"Copying episode {k}/{len(eps)}: {Path(src).name}")
            copy(src,stage/"episodes"/name);files.append("episodes/"+name)
        media={}
        for key,src in extras.items():
            advance(f"Copying {key}: {Path(src).name}")
            name=key+Path(src).suffix.lower();copy(src,stage/"media"/name);media[key]="media/"+name
        advance("Writing menus")
        pages=[]
        for i,sc in enumerate(screens):
            shutil.copyfile(sc["png"],stage/"menus"/f"page{i}.png")
            page=dict(image=f"menus/page{i}.png")
            # The whole page as one picture (background included), for players that can't play the motion video.
            if sc.get("still") and Path(sc["still"]).is_file():
                shutil.copyfile(sc["still"],stage/"menus"/f"page{i}-full.png");page["still"]=f"menus/page{i}-full.png"
            bs=[dict(x=b["x"],y=b["y"],w=b["w"],h=b["h"],action=b["action"],label=b.get("label",""),
                     shape=b.get("shape","rect"),radius=b.get("radius",0)) for b in sc["buttons"]]
            page["buttons"]=bs;pages.append(page)
        cover=screens[0].get("cover") or screens[0]["png"]
        shutil.copyfile(cover,stage/"cover.png")
        menu=dict(format=USBHD_FORMAT,version=1,title=project.get("title",""),width=960,height=540,
                  bg=project.get("bg","#000000"),highlight=project.get("highlight","#ffd62d"),pressed=project.get("pressed","#ff641e"),
                  repeat=bool(project.get("repeat",True)),episodes=files,pages=pages,**media)
        (stage/"menu.json").write_text(json.dumps(menu,ensure_ascii=False,indent=2),encoding="utf-8")
        advance("Finishing")
        backup=None
        if dest.exists():
            backup=out/(dest.name+".backup-"+str(time.time_ns()));dest.rename(backup)
        try:stage.rename(dest)
        except Exception:
            if backup:backup.rename(dest)
            raise
    finally:
        if stage.exists():shutil.rmtree(stage,ignore_errors=True)
    log("Finished: "+str(dest))
    return dest
