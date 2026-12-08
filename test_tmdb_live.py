"""Verify repository secret without printing or packaging the value."""
import os,json,sys,re
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
token=os.environ.get("TMDB_API_TOKEN","").strip()
if not token:
    print("TMDB_API_TOKEN not configured; skipped")
    sys.exit(0)
try:
    url="https://api.themoviedb.org/3/configuration"
    headers={"Accept":"application/json"}
    if re.fullmatch(r"[a-fA-F0-9]{32}",token):url+="?"+urlencode({"api_key":token})
    else:headers["Authorization"]="Bearer "+token
    req=Request(url,headers=headers)
    with urlopen(req,timeout=20) as r:
        data=json.load(r)
        if not data.get("images"):raise ValueError("unexpected response")
    print("TMDB token verified: HTTP 200")
except HTTPError as e:
    print("TMDB token verification failed: HTTP",e.code);sys.exit(1)
except Exception:
    print("TMDB verification failed: network or response error");sys.exit(1)
