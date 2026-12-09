"""Button shapes shared by the editor (Qt drawing) and the DVD highlight overlay (Pillow).

Every shape is a polygon inside the button rectangle (x, y, w, h); the DVD button
hit-area stays rectangular, but what the viewer sees and the highlight follow the shape.
"""
import math

SHAPES = ["rect", "rounded", "pill", "slant", "chevron", "arrow", "circle", "hexagon",
          "diamond", "cut", "tech", "ribbon", "star", "shield", "bubble", "tag"]

NAMES = {"rect": "Rectangle", "rounded": "Rounded", "pill": "Pill", "slant": "Slanted (anime)",
         "chevron": "Chevron", "arrow": "Arrow", "circle": "Circle / oval", "hexagon": "Hexagon",
         "diamond": "Diamond", "cut": "Cut corners", "tech": "Sci-fi frame", "ribbon": "Ribbon",
         "star": "Star", "shield": "Shield", "bubble": "Speech bubble", "tag": "Tag"}


def _arc(cx, cy, rx, ry, a0, a1, n=8):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _rounded(x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    if r < 1:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    pts = []
    pts += _arc(x + w - r, y + r, r, r, -90, 0)
    pts += _arc(x + w - r, y + h - r, r, r, 0, 90)
    pts += _arc(x + r, y + h - r, r, r, 90, 180)
    pts += _arc(x + r, y + r, r, r, 180, 270)
    return pts


def polygon(shape, x, y, w, h, radius=10, inset=0.0):
    """Outline points for a shape inside the rectangle, optionally inset (for strokes)."""
    x, y, w, h = x + inset, y + inset, max(2.0, w - 2 * inset), max(2.0, h - 2 * inset)
    s = shape or "rect"
    k = min(w, h)
    if s == "rect":
        return _rounded(x, y, w, h, radius)
    if s == "rounded":
        return _rounded(x, y, w, h, k * 0.28)
    if s == "pill":
        return _rounded(x, y, w, h, h / 2)
    if s == "slant":
        d = min(h * 0.45, w * 0.2)
        return [(x + d, y), (x + w, y), (x + w - d, y + h), (x, y + h)]
    if s == "chevron":
        d = min(h * 0.45, w * 0.2)
        return [(x, y), (x + w - d, y), (x + w, y + h / 2), (x + w - d, y + h), (x, y + h), (x + d, y + h / 2)]
    if s == "arrow":
        d = min(h * 0.5, w * 0.25)
        return [(x, y), (x + w - d, y), (x + w, y + h / 2), (x + w - d, y + h), (x, y + h)]
    if s == "circle":
        return _arc(x + w / 2, y + h / 2, w / 2, h / 2, 0, 360, 48)[:-1]
    if s == "hexagon":
        d = min(h * 0.5, w * 0.25)
        return [(x + d, y), (x + w - d, y), (x + w, y + h / 2), (x + w - d, y + h), (x + d, y + h), (x, y + h / 2)]
    if s == "diamond":
        return [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
    if s == "cut":
        c = k * 0.3
        return [(x + c, y), (x + w - c, y), (x + w, y + c), (x + w, y + h - c), (x + w - c, y + h), (x + c, y + h), (x, y + h - c), (x, y + c)]
    if s == "tech":
        c = k * 0.35
        return [(x + c, y), (x + w, y), (x + w, y + h - c), (x + w - c, y + h), (x, y + h), (x, y + c)]
    if s == "ribbon":
        d = min(h * 0.35, w * 0.12)
        return [(x, y), (x + w, y), (x + w - d, y + h / 2), (x + w, y + h), (x, y + h), (x + d, y + h / 2)]
    if s == "star":
        cx, cy = x + w / 2, y + h / 2 + h * 0.04
        return [(cx + w / 2 * (1 if i % 2 == 0 else 0.6) * math.cos(math.radians(-90 + i * 36)),
                 cy + h / 2 * (1 if i % 2 == 0 else 0.6) * math.sin(math.radians(-90 + i * 36))) for i in range(10)]
    if s == "shield":
        r = k * 0.14
        return (_arc(x + r, y + r, r, r, 180, 270, 4) + _arc(x + w - r, y + r, r, r, 270, 360, 4) +
                [(x + w, y + h * 0.5), (x + w * 0.78, y + h * 0.84), (x + w / 2, y + h), (x + w * 0.22, y + h * 0.84), (x, y + h * 0.5)])
    if s == "bubble":
        bh = h * 0.78
        body = _rounded(x, y, w, bh, min(bh * 0.35, 18))
        # arcs: top-right, bottom-right, bottom-left, top-left (9 points each); the tail sits on the bottom edge
        tail = [(x + w * 0.34, y + bh), (x + w * 0.18, y + h), (x + w * 0.22, y + bh)]
        return body[:18] + tail + body[18:]
    if s == "tag":
        d = min(h * 0.5, w * 0.2)
        return [(x + d, y), (x + w, y), (x + w, y + h), (x + d, y + h), (x, y + h / 2)]
    return _rounded(x, y, w, h, radius)


def style_radius(style, h):
    return h / 2 if style == "pill" else 2 if style in ("comic", "retro") else 10


# Trace the largest alpha silhouette on a bounded grid. Cache by file modification.
from functools import lru_cache
from pathlib import Path

@lru_cache(maxsize=128)
def _alpha_outline(path,mtime,size):
    from PIL import Image
    with Image.open(path) as im:
        alpha=im.convert("RGBA").getchannel("A")
        alpha.thumbnail((256,256),Image.Resampling.LANCZOS)
        w,h=alpha.size
        pixels=alpha.load()
        def solid(x,y):return 0<=x<w and 0<=y<h and pixels[x,y]>=96
        edges={}
        def add(a,b):edges.setdefault(a,[]).append(b)
        for y in range(h):
            for x in range(w):
                if not solid(x,y):continue
                if not solid(x,y-1):add((x,y),(x+1,y))
                if not solid(x+1,y):add((x+1,y),(x+1,y+1))
                if not solid(x,y+1):add((x+1,y+1),(x,y+1))
                if not solid(x-1,y):add((x,y+1),(x,y))
        best=[];area=0
        while edges:
            start=next(iter(edges));cur=start;loop=[]
            while cur in edges:
                loop.append(cur)
                nxt=edges[cur].pop()
                if not edges[cur]:del edges[cur]
                cur=nxt
                if cur==start:break
            if cur!=start or len(loop)<3:continue
            a=abs(sum(x*v-u*y for (x,y),(u,v) in zip(loop,loop[1:]+loop[:1])))
            if a>area:best=loop;area=a
        if not best:return ()
        simple=[]
        for i,b in enumerate(best):
            a=best[i-1];c=best[(i+1)%len(best)]
            if (b[0]-a[0])*(c[1]-b[1])!=(b[1]-a[1])*(c[0]-b[0]):simple.append(b)
        if len(simple)>512:simple=simple[::math.ceil(len(simple)/512)]
        return tuple((x/w,y/h) for x,y in simple)

def artwork_outline(path,x,y,w,h):
    try:
        p=Path(path);s=p.stat()
        pts=_alpha_outline(str(p.resolve()),s.st_mtime_ns,s.st_size)
        if len(pts)>=3:return [(x+u*w,y+v*h) for u,v in pts]
    except (OSError,ValueError,RuntimeError):pass
    return [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
