"""Save a TMDB read token using Windows per-user DPAPI; no plaintext fallback."""
import ctypes, os
from ctypes import wintypes
from pathlib import Path
class Blob(ctypes.Structure):
    _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
def _crypt(data,protect):
    if os.name!="nt":raise OSError("Secure token storage requires Windows")
    if not data:return b""
    source=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    inp=Blob(len(data),ctypes.cast(source,ctypes.POINTER(ctypes.c_ubyte)));out=Blob()
    crypt=ctypes.WinDLL("crypt32",use_last_error=True);kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    fn=crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype=wintypes.BOOL
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if not fn(ctypes.byref(inp),None,None,None,None,1,ctypes.byref(out)):raise ctypes.WinError(ctypes.get_last_error())
    try:return ctypes.string_at(out.pbData,out.cbData)
    finally:kernel.LocalFree(ctypes.cast(out.pbData,ctypes.c_void_p))
def location():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home())/"CRUYFFORD"/"USBMenuStudioPRO"/"tmdb-token.bin"
def load():
    p=location()
    return _crypt(p.read_bytes(),False).decode("utf-8") if p.is_file() else ""
def effective():
    try:
        local=load()
        if local:return local
    except Exception:pass
    try:
        from tmdb_builtin import TOKEN
        return TOKEN.strip()
    except ImportError:return ""
def save(token):
    p=location()
    if not token:p.unlink(missing_ok=True);return
    encrypted=_crypt(token.encode("utf-8"),True)
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(".tmp")
    try:tmp.write_bytes(encrypted);tmp.replace(p)
    finally:tmp.unlink(missing_ok=True)
