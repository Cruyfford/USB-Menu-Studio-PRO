"""Direct TMDB TV metadata; no third-party proxy."""
import json, re, hashlib, os
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

def natural_key(path):
    return [(0,int(x)) if x.isdigit() else (1,x.casefold()) for x in re.split(r"(\d+)",Path(path).name)]
@contextmanager
def busy(owner):
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:yield
    finally:QApplication.restoreOverrideCursor()
def request(path,token,params):
    url="https://api.themoviedb.org/3/"+path+"?"+urlencode(params)
    headers={"Accept":"application/json","User-Agent":"USBMenuStudioPRO/4"}
    token=token.strip()
    if re.fullmatch(r"[a-fA-F0-9]{32}",token):url+="&"+urlencode({"api_key":token})
    else:headers["Authorization"]="Bearer "+token
    req=Request(url,headers=headers)
    try:
        with urlopen(req,timeout=12) as r:
            data=r.read(4*1024*1024+1)
            if len(data)>4*1024*1024:raise ValueError("TMDB response too large")
            return json.loads(data)
    except HTTPError as e:raise RuntimeError(f"TMDB HTTP {e.code}") from None
    except URLError:raise RuntimeError("TMDB network error") from None
def locale(lang):return "ar" if lang=="ar" else "en-US"
def search(token,query,lang):
    return request("search/tv",token,dict(query=query,language=locale(lang),include_adult="false")).get("results",[])[:20]
def season(token,show,number,lang):
    eps=request(f"tv/{int(show)}/season/{int(number)}",token,dict(language=locale(lang))).get("episodes",[])
    return {int(e["episode_number"]):e for e in eps}
def still(path,root):
    if not re.fullmatch(r"/[A-Za-z0-9_-]+\.(jpg|png|webp)",path):raise ValueError("Invalid image path")
    dest=Path(root)/(hashlib.sha256(path.encode()).hexdigest()[:24]+Path(path).suffix)
    if dest.exists():return dest
    with urlopen(Request("https://image.tmdb.org/t/p/w300"+path,headers={"User-Agent":"USBMenuStudioPRO/4"}),timeout=8) as r:
        data=r.read(4*1024*1024+1)
        if len(data)>4*1024*1024 or not r.headers.get_content_type().startswith("image/"):raise ValueError("Invalid image")
    part=dest.with_suffix(".part");part.write_bytes(data);part.replace(dest);return dest

def validate_token(token):
    return bool(request("configuration",token,{}).get("images"))

def find_poster(token,title,lang,prefer_tv=True):
    """Only accept a normalized title match; avoid attaching unrelated artwork."""
    def norm(s):return "".join(c for c in str(s or "").casefold() if c.isalnum())
    query=re.sub(r"\s*[-–:]?\s*(?:season|الموسم|disc|disk|قرص)\s*\d+.*$","",title,flags=re.I).strip() or title
    if not query.strip():return ""
    for language in dict.fromkeys([locale(lang),"en-US"]):
        for kind in (("tv","movie") if prefer_tv else ("movie","tv")):
            rows=request("search/"+kind,token,dict(query=query,language=language,include_adult="false")).get("results",[])
            for r in rows:
                if r.get("poster_path") and any(norm(r.get(k))==norm(query) for k in ("name","original_name","title","original_title")):
                    return r["poster_path"]
    return ""
