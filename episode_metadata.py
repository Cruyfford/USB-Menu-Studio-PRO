"""TMDB TV metadata (read access token, never stored)."""
import json, re, hashlib, os
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode, urlsplit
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
def validate_proxy(value):
    value=value.strip().rstrip("/")
    if not value:return ""
    u=urlsplit(value)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ("","/"):
        raise ValueError("Use the HTTPS origin of your TMDB Worker, without a path.")
    return value
def request(path,token,params,proxy=""):
    proxy=validate_proxy(proxy)
    headers={"Accept":"application/json","User-Agent":"USBMenuStudioPRO/4"}
    if proxy:
        url=proxy+"/v1/"+path+"?"+urlencode(params)
    else:
        url="https://api.themoviedb.org/3/"+path+"?"+urlencode(params)
        headers["Authorization"]="Bearer "+token
    req=Request(url,headers=headers)
    try:
        with urlopen(req,timeout=12) as r:
            data=r.read(4*1024*1024+1)
            if len(data)>4*1024*1024:raise ValueError("TMDB response too large")
            return json.loads(data)
    except HTTPError as e:raise RuntimeError(f"TMDB HTTP {e.code}") from None
    except URLError:raise RuntimeError("TMDB network error") from None
def locale(lang):return "ar" if lang=="ar" else "en-US"
def search(token,query,lang,proxy=""):
    return request("search/tv",token,dict(query=query,language=locale(lang),include_adult="false"),proxy).get("results",[])[:20]
def season(token,show,number,lang,proxy=""):
    eps=request(f"tv/{int(show)}/season/{int(number)}",token,dict(language=locale(lang)),proxy).get("episodes",[])
    return {int(e["episode_number"]):e for e in eps}
def still(path,root):
    if not re.fullmatch(r"/[A-Za-z0-9_-]+\.(jpg|png|webp)",path):raise ValueError("Invalid image path")
    dest=Path(root)/(hashlib.sha256(path.encode()).hexdigest()[:24]+Path(path).suffix)
    if dest.exists():return dest
    with urlopen(Request("https://image.tmdb.org/t/p/w300"+path,headers={"User-Agent":"USBMenuStudioPRO/4"}),timeout=8) as r:
        data=r.read(4*1024*1024+1)
        if len(data)>4*1024*1024 or not r.headers.get_content_type().startswith("image/"):raise ValueError("Invalid image")
    part=dest.with_suffix(".part");part.write_bytes(data);part.replace(dest);return dest
