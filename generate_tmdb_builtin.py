"""Generate build-only module from the authorized GitHub Actions secret; never print it."""
import os
from pathlib import Path
token=os.environ.get("TMDB_API_TOKEN","").strip()
Path("tmdb_builtin.py").write_text("TOKEN = "+repr(token)+"\n",encoding="utf-8")
print("TMDB built-in key configured" if token else "No built-in TMDB key")
