"""USB HD v1: original media plus rendered menus. Never transcodes episode files."""
import json, shutil, tempfile, time, re
from pathlib import Path
from engine import Cancelled

VIDEO={".mp4",".mkv",".avi",".mov",".mpeg",".mpg",".vob",".webm",".ts",".m2ts",".m4v",".wmv"}
SUBS={".srt",".ass",".ssa",".vtt",".sub",".idx"}
def folder_name(project):
    override=str(project.get("hd_folder","")).strip()
    name=override or re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",str(project.get("title",""))).strip(" .")[:70].rstrip(" .") or "USB_MENU"
    if (len(name)>100 or len(name.encode("utf-8"))>240 or name.startswith(".") or name.endswith((".", " "))
        or re.search(r'[<>:"/\\|?*\x00-\x1f]',name)
        or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?',name)
        or name.upper() in ("VIDEO_TS","AUDIO_TS","SYSTEM VOLUME INFORMATION","$RECYCLE.BIN")):
        raise ValueError("Invalid USB HD folder name. Choose a normal folder name.")
    return name

def existing_menu(dest):
    if not dest.is_dir() or dest.is_symlink():return False
    try:
        manifest=dest/"menu.json"
        if manifest.stat().st_size>2*1024*1024:return False
        data=json.loads(manifest.read_text(encoding="utf-8"))
        return data.get("format")=="USB_MENU_HD" and data.get("version")==1
    except (OSError,ValueError,AttributeError):return False

def export_hd(project,screens,out,replace=False,log=print,progress=None,cancel=lambda:False):
    root=Path(out).resolve()
    if not root.is_dir():raise ValueError("Choose an existing USB folder")
    dest=root/folder_name(project)
    if dest.exists() or dest.is_symlink():
        if not existing_menu(dest):raise ValueError("Destination is not a USB HD menu. Choose another folder name.")
        if not replace:raise ValueError(dest.name+" already exists. Choose another name or enable backup.")
    if not 1<=len(project["episodes"])<=99 or not screens:raise ValueError("Add 1–99 videos and a menu")
    jobs=[]
    def add(source,relative):
        source=Path(source)
        if not source.is_file():raise ValueError("Missing file: "+str(source))
        jobs.append((source,relative))
        return relative
    eps=[]
    for n,path in enumerate(project["episodes"],1):
        p=Path(path)
        if p.suffix.lower() not in VIDEO:raise ValueError("Unsupported video extension: "+p.suffix)
        target=f"episodes/{n:03d}{p.suffix.lower()}"
        add(p,target)
        # Preserve companion subtitles and language suffixes for VLC.
        for sub in p.parent.iterdir():
            if sub.is_file() and sub.suffix.lower() in SUBS and (sub.stem==p.stem or sub.name.startswith(p.stem+".")):
                tail=sub.name[len(p.stem):]
                if re.fullmatch(r"[.A-Za-z0-9_-]+",tail):add(sub,f"episodes/{n:03d}"+tail)
        eps.append({"file":target,"name":project.get("episode_names",{}).get(path) or p.stem})
    media={}
    for key in ("motion","music","intro"):
        path=project.get(key)
        if path:
            suffix=Path(path).suffix.lower()
            if not re.fullmatch(r"\.[a-z0-9]{1,8}",suffix):raise ValueError("Invalid media extension")
            media[key]=add(path,"media/"+key+suffix)
    pages=[]
    for i,screen in enumerate(screens):
        bs=[]
        for b in screen["buttons"]:
            action=b["action"]
            if action!="all":
                m=re.fullmatch(r"(menu|episode):([1-9][0-9]*)",action)
                if not m or int(m[2])>(len(screens) if m[1]=="menu" else len(eps)):raise ValueError("Invalid menu action: "+action)
            bs.append({k:b[k] for k in ("x","y","w","h","action","label","shape","radius","outline") if k in b})
        pages.append({"image":add(screen["png"],f"menus/{i:03d}.png"),"buttons":bs})
    cover=project.get("export_cover")
    cover_path=""
    if cover and Path(cover).is_file() and Path(cover).suffix.lower() in (".png",".jpg",".jpeg",".webp"):
        cover_path=add(cover,"cover"+Path(cover).suffix.lower())
    total=sum(p.stat().st_size for p,_ in jobs)
    if shutil.disk_usage(root).free<total+1024*1024:raise ValueError("Not enough USB space for original files and menus")
    log(f"USB HD: {total/1024**3:.2f} GiB; no video conversion")
    # Stage on USB, not on C:. Keep previous export untouched until completion.
    stage=Path(tempfile.mkdtemp(prefix=".usbmenu-",dir=root))
    manifest={"format":"USB_MENU_HD","version":1,"title":project.get("title",""),"width":960,"height":540,"highlight":project.get("highlight","#ffd62d"),"pressed":project.get("pressed","#ff641e"),"effect":project.get("effect","none"),"button_sound":bool(project.get("button_sound",False)),"episodes":eps,"pages":pages,"media":media,"cover":cover_path or pages[0]["image"]}
    backup=None
    try:
        for n,(src,rel) in enumerate(jobs,1):
            if cancel():raise Cancelled("Cancelled")
            dst=stage/rel;dst.parent.mkdir(parents=True,exist_ok=True)
            log("Copy "+src.name)
            with src.open("rb") as a,dst.open("xb") as b:
                while True:
                    if cancel():raise Cancelled("Cancelled")
                    chunk=a.read(4*1024*1024)
                    if not chunk:break
                    b.write(chunk)
            if progress:progress(n,len(jobs))
        (stage/"menu.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
        if cancel():raise Cancelled("Cancelled")
        if dest.exists() or dest.is_symlink():
            if not replace or not existing_menu(dest):raise ValueError("Destination appeared during export; original folder preserved")
            backup=root/(".usbmenu-backup-"+str(time.time_ns()));dest.rename(backup)
        try:stage.rename(dest)
        except OSError:
            if backup is not None and not dest.exists():backup.rename(dest)
            raise
        log('USB HD created: '+str(dest))
        return dest
    finally:
        if stage.exists():shutil.rmtree(stage,ignore_errors=True)
