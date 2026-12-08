"""Verify repository secret without printing or packaging the value."""
import os,json,sys
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
token=os.environ.get("TMDB_API_TOKEN","").strip()
if not token:
    print("TMDB_API_TOKEN not configured; skipped")
    sys.exit(0)
try:
    req=Request("https://api.themoviedb.org/3/configuration",headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
    with urlopen(req,timeout=20) as r:
        data=json.load(r)
        if not data.get("images"):raise ValueError("unexpected response")
    print("TMDB token verified: HTTP 200")
except HTTPError as e:
    print("TMDB token verification failed: HTTP",e.code);sys.exit(1)
except Exception:
    print("TMDB verification failed: network or response error");sys.exit(1)
