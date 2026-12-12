import sys, os, re, json, copy, math, tempfile, webbrowser, urllib.parse, hashlib
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QUrl, QThread, Signal, QBuffer, QIODevice, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QImage, QLinearGradient, QRadialGradient, QAction, QDesktopServices, QPainterPath, QPolygonF, QPixmap
from PySide6.QtCore import QPointF, QTimer
from PySide6.QtMultimedia import QSoundEffect
import v4_assets as V4
import usb_hd as HD
import episode_metadata as META
import tmdb_credentials as CREDS
import time
import shapes as SH
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink, QMediaDevices
from engine import ROOT, tool, export, run, check_all, probe, cancel as cancel_export, Cancelled
from localization import T, lang, prefs, flag

THEMES=[
("Anime Action","#1b1227","#ff903a","comic","bottom"),("Royal Fantasy","#101b38","#e4b75a","gold","ring"),
("Neon Cyber","#071428","#36e8ff","neon","left"),("Cinema Gold","#181318","#dcbf82","minimal","left"),
("Crimson Hero","#23091a","#ff4256","solid","bottom"),("Ocean Blue","#071e32","#51cafa","glass","right"),
("Sakura Dream","#37203d","#ff9aca","pill","bottom"),("Dark Steel","#141b24","#b1c6dc","metal","left"),
("Retro Arcade","#20143c","#c2ff42","retro","left"),("Space Odyssey","#0e1030","#ac77ff","neon","right"),
("Forest Spirit","#0b261e","#8cdd9b","outline","left"),("Ice Crystal","#12263a","#a6ebff","glass","bottom"),
("Sunset Orange","#321a23","#ffae52","comic","right"),("Black & White","#15171a","#e3e5e8","text","left"),
("Classic DVD","#151a31","#f8c95c","solid","bottom"),("Violet Galaxy","#251335","#e495ff","pill","ring"),
("Red Samurai","#240f13","#f54b42","outline","left"),("Electric Storm","#09132f","#6a88ff","neon","bottom"),
("Emerald Realm","#102d28","#5df3b6","gold","ring"),("Manga Ink","#231b26","#fff2d8","comic","bottom"),
("Blue Horizon","#0c1e40","#5aa8ff","minimal","right"),("Midnight Cinema","#10141f","#b8b9dc","glass","left"),
("Golden Dragon","#311a12","#ffcc58","gold","bottom"),("Minimal Modern","#17212f","#85aaff","tile","right")]
STYLES="glass solid text neon gold comic pill outline tile metal retro minimal".split()
THEMES.extend(V4.extra_themes(THEMES))
EFFECTS=V4.EFFECTS
ICONS=["","▶","▣","★","◆","●","⚙","⌂","◀","»","♫","✦","☰","➜","■","✚"]
def button(label,x,y,w,h,action,icon=""):
    return dict(label=label,x=x,y=y,w=w,h=h,action=action,icon=icon,style="",image="")
def fresh():
    return dict(title="DRAGON BALL Z",template=0,bg="#1b1227",accent="#ff903a",text="#fff4dc",style="comic",
        font="Segoe UI",fontSize=28,shadow=True,highlight="#ffd62d",pressed="#ff641e",background="",motion="",music="",intro="",
        duration=30,format="ntsc",episodes=[],custom=[],layouts={},thumbs={},episode_names={},shape="rect",effect="none",button_sound=False,hd_folder="",hd_cover="",tmdb_poster="",tmdb_poster_title="",audioLang="ara",subMode="burn",subLang="ara")
def epages(p):return max(1,math.ceil(len(p["episodes"])/8))
def pages(p):return 1+epages(p)+len(p["custom"])
def ep_label(p,k):
    """Short button label: drop the name prefix shared by all episodes (e.g. 'Dragon Ball Z - Episode ')."""
    named=p.get("episode_names",{}).get(p["episodes"][k-1])
    if named:return f"{k:02d}  {named}"
    stems=[Path(x).stem for x in p["episodes"]];stem=stems[k-1]
    if len(stems)>1:
        pre=os.path.commonprefix(stems)
        cut=max(pre.rfind(" "),pre.rfind("-"),pre.rfind("_"),pre.rfind("."))+1 if pre else 0
        rest=stem[cut:].strip(" -_.")
        stem="" if rest.isdigit() and int(rest)==k else rest
    return f"{k:02d}  {stem[:18]}".strip()
def remap_layouts(p,page_map,episode_map=None,keep_episode_pages=False,old_n=None):
    """Keep user edits when pages/episodes change: drop regenerated episode pages, re-point menu/episode links."""
    old_n=epages(p) if old_n is None else old_n;new={}
    def fix(b):
        a=b["action"]
        if a.startswith("menu:"):
            t=page_map(int(a[5:])-1);b["action"]=f"menu:{(t if t is not None else 0)+1}"
        elif a.startswith("episode:") and episode_map:
            k=episode_map(int(a[8:]));b["action"]=f"episode:{k}" if k else "all"
    for key,layout in p["layouts"].items():
        i=int(key)
        if 1<=i<=old_n and not keep_episode_pages:continue
        t=page_map(i)
        if t is None:continue
        for b in layout:fix(b)
        new[str(t)]=layout
    p["layouts"]=new
def problems(p,i):
    """Overlapping or off-canvas buttons on page i (DVD players cannot use them)."""
    bs=buttons(p,i);bad=set()
    for j,a in enumerate(bs):
        if a["x"]<0 or a["y"]<0 or a["x"]+a["w"]>960 or a["y"]+a["h"]>540:bad.add(j)
        for k in range(j):
            b=bs[k]
            if a["x"]<b["x"]+b["w"] and b["x"]<a["x"]+a["w"] and a["y"]<b["y"]+b["h"] and b["y"]<a["y"]+a["h"]:bad|={j,k}
    return bad
def page_name(p,i):
    if i==0:return "Main menu"
    n=max(1,math.ceil(len(p["episodes"])/8))
    return f"Episodes {i}" if i<=n else p["custom"][i-n-1]
def defaults(p,i):
    n=max(1,math.ceil(len(p["episodes"])/8))
    if i==0:
        layout=THEMES[p["template"]][4]
        if layout=="bottom":bs=[button("Play All",72,390,380,66,"all","▶"),button("Episode Selection",500,390,380,66,"menu:2","▣")]
        elif layout=="ring":bs=[button("Play All",120,250,310,80,"all","▶"),button("Episode Selection",530,250,310,80,"menu:2","▣")]
        else:
            x=70 if layout=="left" else 535
            bs=[button("Play All",x,220,350,65,"all","▶"),button("Episode Selection",x,305,350,65,"menu:2","▣")]
        m=min(len(p["custom"]),6);w=(840-(m-1)*12)//m if m else 0
        for j,name in enumerate(p["custom"][:6]):
            bs.append(button(name,60+j*(w+12),475,w,45,f"menu:{n+2+j}"))
        return bs
    if i>n:return [button("Main menu",60,460,230,55,"menu:1","⌂")]
    bs=[]
    for j,path in enumerate(p["episodes"][(i-1)*8:i*8]):
        k=(i-1)*8+j+1
        b=button(ep_label(p,k),40+(j%4)*225,110+(j//4)*155,205,130,f"episode:{k}")
        b["image"]=p["thumbs"].get(path,"");b["image_mode"]="thumbnail" if b["image"] else "";bs.append(b)
    bs.append(button("Main menu",40,460,220,50,"menu:1","⌂"))
    if i>1:bs.append(button("Previous",300,460,170,50,f"menu:{i}","◀"))
    if i<n:bs.append(button("Next",740,460,170,50,f"menu:{i+2}","»"))
    return bs
def buttons(p,i):
    return p["layouts"].setdefault(str(i),defaults(p,i))
def color(s):return QColor(s)
def shape_of(p,b):
    st=b.get("style") or p["style"]
    return "rect" if st in ("text","minimal") else (b.get("shape") or p.get("shape") or "rect")
def shape_path(p,b,r,inset=0.0):
    st=b.get("style") or p["style"]
    pts=SH.polygon(shape_of(p,b),r.x(),r.y(),r.width(),r.height(),SH.style_radius(st,r.height()),inset)
    path=QPainterPath();path.addPolygon(QPolygonF([QPointF(x,y) for x,y in pts]));path.closeSubpath();return path
def shape_icon(name,fg="#8fb0ff"):
    from PySide6.QtGui import QIcon
    pm=QPixmap(44,22);pm.fill(Qt.GlobalColor.transparent);q=QPainter(pm);q.setRenderHint(QPainter.RenderHint.Antialiasing)
    q.setPen(QPen(QColor(fg),1.5));q.setBrush(QColor(fg).darker(170))
    pts=SH.polygon(name,2,2,40,18,5);q.drawPolygon(QPolygonF([QPointF(x,y) for x,y in pts]));q.end();return QIcon(pm)
def rect(b):return QRectF(b["x"],b["y"],b["w"],b["h"])
def draw_cover(q,im,r):
    if im.isNull():return
    w,h=im.width(),im.height();scale=max(r.width()/w,r.height()/h)
    sw,sh=r.width()/scale,r.height()/scale
    q.drawImage(r,im,QRectF((w-sw)/2,(h-sh)/2,sw,sh))
def is_episode_thumbnail(p,b):
    mode=b.get("image_mode")
    if mode in ("thumbnail","artwork"):return mode=="thumbnail"
    # Legacy projects: only a matching generated thumbnail gets the caption strip.
    action=b.get("action","")
    if action.startswith("episode:"):
        try:
            n=int(action[8:])
            if 1<=n<=len(p["episodes"]):return bool(b.get("image")) and b["image"]==p.get("thumbs",{}).get(p["episodes"][n-1])
        except (ValueError,IndexError):pass
    return False

def draw_artwork(q,im,r):
    if not im.isNull():q.drawImage(r,im)

def focus_points(p,b,r):
    if b.get("image") and not is_episode_thumbnail(p,b):
        return SH.artwork_outline(b["image"],r.x(),r.y(),r.width(),r.height())
    return SH.polygon(shape_of(p,b),r.x(),r.y(),r.width(),r.height(),SH.style_radius(b.get("style") or p["style"],r.height()))

def focus_path(p,b,r):
    pts=focus_points(p,b,r)
    path=QPainterPath();path.addPolygon(QPolygonF([QPointF(x,y) for x,y in pts]));path.closeSubpath();return path

def button_text_layout(p,b):
    r=rect(b);text=(b.get("icon","")+" "+b["label"]).strip()
    size=int(b.get("text_size",0) or 0)
    if size<=0:size=min(p["fontSize"],max(12,int(r.width()/max(1,len(text))*1.05)))
    thumbnail=bool(b.get("image")) and is_episode_thumbnail(p,b)
    tr=QRectF(r.x()+4,r.bottom()-38,r.width()-8,38) if thumbnail else r
    tr=tr.translated(int(b.get("text_x",0)),int(b.get("text_y",0)))
    font=QFont(p["font"],max(6,min(144,size)),QFont.Weight.Bold)
    return text,font,tr

def draw(q,p,i,selected=-1,frame=None,exporting=False,phase=None):
    q.setRenderHint(QPainter.RenderHint.Antialiasing)
    q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    full=QRectF(0,0,960,540)
    if p["motion"]:
        if frame is not None and not exporting:draw_cover(q,frame,full)
        elif not exporting:q.fillRect(full,color(p["bg"]))
    else:
        g=QRadialGradient(735,245,780);a=color(p["accent"]);a.setAlpha(135)
        g.setColorAt(0,a);g.setColorAt(1,color(p["bg"]));q.fillRect(full,color(p["bg"]));q.fillRect(full,g)
        a.setAlpha(45);q.setPen(QPen(a,12))
        for x in range(-500,1200,110):q.drawLine(x,540,x+400,0)
        if p["background"]:draw_cover(q,QImage(p["background"]),full)
    # Episode page names are editor navigation labels, not part of the authored menu.
    if i==0 or i>epages(p):
        q.setPen(color(p["text"]));q.setFont(QFont(p["font"],36,QFont.Weight.Bold))
        q.drawText(QRectF(65,24,830,72),Qt.AlignmentFlag.AlignVCenter,p["title"] if i==0 else page_name(p,i))
    for j,b in enumerate(buttons(p,i)):
        r=rect(b);st=b.get("style") or p["style"];a=color(p["accent"]);fg=color(p["text"])
        q.setPen(Qt.PenStyle.NoPen)
        path=shape_path(p,b,r)
        thumbnail=bool(b.get("image")) and is_episode_thumbnail(p,b)
        if b.get("image"):
            if thumbnail:
                q.save();q.setClipPath(path);draw_cover(q,QImage(b["image"]),r);q.fillRect(QRectF(r.x(),r.bottom()-38,r.width(),38),QColor(0,0,0,175));q.restore()
            else:
                # Custom button art owns its alpha/shape; never crop or dim it.
                draw_artwork(q,QImage(b["image"]),r)
        elif st not in ("text","minimal"):
            g=QLinearGradient(r.topLeft(),r.bottomLeft())
            if st in ("solid","comic","retro"):g.setColorAt(0,a.lighter(110));g.setColorAt(1,a.darker(110));fg=QColor("#141820")
            elif st in ("gold","metal"):g.setColorAt(0,a.lighter(150));g.setColorAt(.45,a.darker(200));g.setColorAt(1,a);q.setPen(QPen(a.lighter(135),2))
            else:
                g.setColorAt(0,QColor(29,42,65,220));g.setColorAt(1,QColor(9,15,24,210));q.setPen(QPen(a,3 if st=="neon" else 1))
            q.setBrush(g);q.drawPath(path)
        elif st=="minimal":
            q.setPen(QPen(a,3));q.drawLine(r.bottomLeft(),r.bottomRight())
        text,font,tr=button_text_layout(p,b)
        q.setFont(font)
        flags=int(Qt.AlignmentFlag.AlignCenter)|int(Qt.TextFlag.TextDontClip)
        if p["shadow"]:
            q.setPen(QColor(0,0,0,150));q.drawText(tr.translated(2,2),flags,text)
        q.setPen(fg);q.drawText(tr,flags,text)
        if not exporting and j in problems(p,i):
            q.setBrush(Qt.BrushStyle.NoBrush);q.setPen(QPen(QColor("#ff4d5e"),3,Qt.PenStyle.DashLine));q.drawRect(r.adjusted(-3,-3,3,3))
        if j==selected and not exporting:
            q.setBrush(Qt.BrushStyle.NoBrush);q.setPen(QPen(color(p["highlight"]),4));q.drawPath(focus_path(p,b,r))
            if phase is not None:draw_effect(q,p,b,r,phase)

def draw_effect(q,p,b,r,phase):
    effect=p.get("effect","none")
    if effect=="none":return
    a=color(p["highlight"]);pulse=(1+math.sin(phase*2*math.pi))/2
    q.save();q.setBrush(Qt.BrushStyle.NoBrush)
    if effect in ("glow","pulse","fire","ice"):
        if effect=="fire":a=QColor("#ff641e")
        if effect=="ice":a=QColor("#65dbff")
        for width in (16,10,5):
            c=QColor(a);c.setAlpha(int((30+60*pulse)*5/width));q.setPen(QPen(c,width));q.drawPath(focus_path(p,b,r))
        a.setAlpha(int(110+145*pulse));q.setPen(QPen(a,2+4*pulse));q.drawPath(focus_path(p,b,r))
        if effect=="fire":
            for k in range(12):
                x=r.x()+r.width()*(k+.5)/12;y=r.bottom()-((phase*30+k*17)%36)
                c=QColor("#ffb347");c.setAlpha(int(60+130*pulse));q.setPen(QPen(c,2));q.drawLine(QPointF(x,y),QPointF(x+3,y-8))
    elif effect=="zoom":
        scale=1+0.035*pulse;q.translate(r.center());q.scale(scale,scale);q.translate(-r.center());q.setPen(QPen(a,4));q.drawPath(focus_path(p,b,r))
    elif effect=="lightning":
        q.setPen(QPen(QColor("#bdeaff"),3));pts=[QPointF(r.left()+r.width()*k/10,r.top()+5*math.sin(k*5+phase*20)) for k in range(11)];q.drawPolyline(QPolygonF(pts))
    elif effect=="scan":
        q.setClipPath(focus_path(p,b,r));x=r.left()+r.width()*(phase%1);q.setPen(QPen(a,5));q.drawLine(QPointF(x,r.top()),QPointF(x,r.bottom()))
    q.restore()
class Canvas(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.frame=None;self.drag=None;self.setMinimumSize(280,158);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.timer=QTimer(self);self.timer.setInterval(40);self.timer.timeout.connect(self.animate);self.timer.start()
    def animate(self):
        if self.owner.preview and self.owner.p.get("effect","none")!="none":self.update()
    def geometry_scale(self):
        s=min(self.width()/960,self.height()/540);return s,(self.width()-960*s)/2,(self.height()-540*s)/2
    def paintEvent(self,e):
        q=QPainter(self);q.setRenderHint(QPainter.RenderHint.Antialiasing);q.fillRect(self.rect(),QColor("#0e131b"));s,x,y=self.geometry_scale()
        frame=QRectF(x,y,960*s,540*s)
        for k in range(1,9):q.setPen(QPen(QColor(0,0,0,int(70/k)),k*2));q.setBrush(Qt.BrushStyle.NoBrush);q.drawRoundedRect(frame.adjusted(-k,-k,k,k),6+k,6+k)
        q.setPen(QPen(QColor("#2a3547"),1));q.drawRect(frame.adjusted(-1,-1,1,1));q.translate(x,y);q.scale(s,s)
        q.setClipRect(QRectF(0,0,960,540));draw(q,self.owner.p,self.owner.page,self.owner.selected,self.frame,phase=time.monotonic()%12 if self.owner.preview else None)
    def point(self,e):
        s,x,y=self.geometry_scale();return ((e.position().x()-x)/s,(e.position().y()-y)/s)
    def mousePressEvent(self,e):
        self.setFocus();x,y=self.point(e)
        if not self.owner.preview and self.owner.text_move.isChecked():
            b=self.owner.current()
            if b:
                text,font,tr=button_text_layout(self.owner.p,b)
                from PySide6.QtGui import QFontMetricsF
                bounds=QFontMetricsF(font).boundingRect(tr, int(Qt.AlignmentFlag.AlignCenter),text)
                if bounds.adjusted(-8,-8,8,8).contains(QPointF(x,y)) or tr.contains(QPointF(x,y)):
                    self.drag=("text",x,y,b.get("text_x",0),b.get("text_y",0));return
        for j,b in reversed(list(enumerate(self.owner.bs()))):
            if b["x"]<=x<=b["x"]+b["w"] and b["y"]<=y<=b["y"]+b["h"]:
                changed=self.owner.selected!=j;self.owner.selected=j;self.owner.props();self.update()
                if changed:self.owner.play_button_sound("focus")
                if self.owner.preview:self.owner.activate();return
                if self.owner.text_move.isChecked():self.drag=("text",x,y,b.get("text_x",0),b.get("text_y",0))
                else:self.drag=("button",x-b["x"],y-b["y"])
                return
    def mouseMoveEvent(self,e):
        if self.drag is None:return
        b=self.owner.current()
        if b:
            x,y=self.point(e)
            if self.drag[0]=="text":
                _,sx,sy,ox,oy=self.drag
                b["text_x"]=max(-960,min(960,round(ox+x-sx)));b["text_y"]=max(-540,min(540,round(oy+y-sy)))
            else:
                b["x"]=int(max(0,min(960-b["w"],x-self.drag[1])));b["y"]=int(max(0,min(540-b["h"],y-self.drag[2])))
            self.owner.props();self.update()
    def mouseReleaseEvent(self,e):self.drag=None
    def wheelEvent(self,e):
        if not self.owner.preview and (self.owner.text_move.isChecked() or e.modifiers() & Qt.KeyboardModifier.ControlModifier):
            b=self.owner.current()
            if b:
                _,font,_=button_text_layout(self.owner.p,b)
                delta=1 if e.angleDelta().y()>0 else -1
                self.owner.edit("text_size",max(6,min(144,font.pointSize()+delta)));self.owner.props();e.accept();return
        super().wheelEvent(e)
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key.Key_Left,Qt.Key.Key_Up,Qt.Key.Key_Right,Qt.Key.Key_Down):
            n=len(self.owner.bs())
            if n:
                self.owner.selected=(self.owner.selected+(1 if e.key() in (Qt.Key.Key_Right,Qt.Key.Key_Down) else -1))%n;self.owner.props();self.update();self.owner.play_button_sound("focus")
        elif e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):self.owner.activate()
        else:super().keyPressEvent(e)
class Worker(QThread):
    log=Signal(str);done=Signal(str);step=Signal(int,int)
    def __init__(self,p,s,out,custom,replace,tmp,iso=None,hd=False,cover=None):
        super().__init__();self.args=(p,s,out,custom,replace);self.tmp=tmp;self.iso=iso;self.hd=hd;self.cover=cover;self.locale=lang();self.destination=None
    def run(self):
        try:
            if self.hd:
                from engine import CANCEL
                project=self.args[0]
                project["export_cover"]=str(self.cover or "")
                if not project.get("hd_cover"):
                    try:
                        token=CREDS.effective()
                        poster=project.get("tmdb_poster","") if project.get("tmdb_poster_title")==project.get("title") else ""
                        if token and not poster and not CANCEL.is_set():
                            self.log.emit("TMDB: searching cover")
                            poster=META.find_poster(token,project.get("title",""),self.locale,len(project["episodes"])>1)
                        if poster and not CANCEL.is_set():
                            project["export_cover"]=str(META.still(poster,self.tmp.name))
                            self.log.emit("TMDB: cover downloaded")
                    except Exception:self.log.emit("TMDB cover unavailable; using menu image")
                else:self.log.emit("Using custom cover")
                self.destination=HD.export_hd(project,self.args[1],self.args[2],self.args[4],log=self.log.emit,progress=self.step.emit,cancel=CANCEL.is_set)
            else:export(*self.args,log=self.log.emit,progress=self.step.emit,iso=self.iso)
            self.done.emit("")
        except Cancelled:self.done.emit("__cancelled__")
        except Exception as e:self.done.emit(str(e))
        finally:self.tmp.cleanup()
ICON_PATHS={
"new":'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M12 11v6M9 14h6"/>',
"open":'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
"save":'<path d="M5 3h11l3 3v13a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M7 3v5h8V3M7 21v-7h10v7"/>',
"image":'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>',
"grid":'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
"globe":'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
"link":'<path d="M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1"/><path d="M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1"/>',
"eye":'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
"sliders":'<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
"usb":'<path d="M12 2v14M12 2l-3 3M12 2l3 3"/><path d="M8 10v2l4 3 4-3V9"/><circle cx="12" cy="19" r="2.5"/><rect x="15" y="7" width="2.5" height="2.5"/><circle cx="8" cy="9" r="1.3"/>',
"plus":'<path d="M12 5v14M5 12h14"/>',
"trash":'<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
"up":'<path d="m6 15 6-6 6 6"/>',"down":'<path d="m6 9 6 6 6-6"/>',
"film":'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
"music":'<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
"play":'<path d="M7 4v16l13-8z"/>',"folder":'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
"x":'<path d="M6 6l12 12M18 6 6 18"/>',"check":'<path d="m5 12 5 5 9-10"/>',"menu":'<path d="M4 6h16M4 12h16M4 18h16"/>',
"chev":'<path d="m6 9 6 6 6-6"/>',"layers":'<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',"tool":'<path d="M14 6a4 4 0 0 0 5 5l-9 9a2 2 0 0 1-3-3z"/>',
}
_ICON_DIR=Path(tempfile.gettempdir())/"usb-menu-studio-ui"
def icon_file(name,stroke="#c9d4e5",fill="none"):
    _ICON_DIR.mkdir(parents=True,exist_ok=True)
    p=_ICON_DIR/f"{name}-{stroke.strip('#')}-{fill.strip('#')}.svg"
    if not p.exists():
        p.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="{fill}" stroke="{stroke}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ICON_PATHS[name]}</svg>',encoding="utf-8")
    return p.as_posix()
def icon(name,stroke="#c9d4e5",fill="none"):
    from PySide6.QtGui import QIcon
    return QIcon(icon_file(name,stroke,fill))
def stylesheet():
    chev=icon_file("chev","#8b98ad");check=icon_file("check","#ffffff")
    return """
*{font-family:'Segoe UI','Segoe UI Variable Text','Tahoma';font-size:13px;color:#e6ecf5}
QMainWindow,QDialog{background:#0b0f16}
QWidget#Body,QWidget#Side,QScrollArea>QWidget>QWidget{background:#0b0f16}
QLabel{background:transparent}
QLabel#Muted{color:#7f8ba0;font-size:12px}
QLabel#Brand{font-size:15px;font-weight:700;letter-spacing:.5px}
QLabel#BrandSub{color:#6f7b90;font-size:11px}
QLabel#Logo{border-radius:10px;background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #5b8cff,stop:1 #9b5cff);color:white;font-weight:800;font-size:16px}
QLabel#CardTitle{color:#9fb0c9;font-size:11px;font-weight:700;letter-spacing:1px}
QLabel#Pill{background:#18202d;border:1px solid #263042;border-radius:10px;padding:3px 10px;color:#9fb0c9;font-size:11px}
QFrame#Header{background:#0f141d;border-bottom:1px solid #1d2533}
QFrame#Card{background:#121823;border:1px solid #1f2838;border-radius:14px}
QFrame#Stage{background:#0e131b;border:1px solid #1f2838;border-radius:16px}
QFrame#Sep{background:#232d3d;max-width:1px;min-width:1px}
QPushButton,QToolButton{background:#1a2230;border:1px solid #273244;border-radius:9px;padding:7px 12px;font-weight:600}
QPushButton:hover,QToolButton:hover{background:#222d40;border-color:#3a4a66}
QPushButton:pressed,QToolButton:pressed{background:#1b2944}
QPushButton:disabled{color:#5d687a;background:#151b25;border-color:#1f2838}
QToolButton#Ghost{background:transparent;border:1px solid transparent;padding:7px 10px}
QToolButton#Ghost:hover{background:#1a2230;border-color:#273244}
QToolButton::menu-indicator{image:none;width:0}
QPushButton#Primary{color:white;border:0;padding:10px 18px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #4f7dff,stop:1 #8b5cf6)}
QPushButton#Primary:hover{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #6a90ff,stop:1 #9d74f8)}
QPushButton#Primary:disabled{background:#2a3347;color:#8792a6}
QPushButton#Toggle:checked{background:#1d3a2c;border-color:#2fbf71;color:#7ff0b0}
QPushButton#Danger:hover{background:#3a1a22;border-color:#a8404f}
QPushButton#Swatch{border:2px solid #2a3547;border-radius:15px;min-width:30px;max-width:30px;min-height:30px;max-height:30px;padding:0}
QPushButton#Swatch:hover{border-color:#9fb0c9}
QPushButton#IconBtn{padding:6px;min-width:22px}
QLineEdit,QSpinBox,QComboBox,QFontComboBox,QPlainTextEdit,QListWidget{background:#0c1119;border:1px solid #253043;border-radius:9px;padding:6px 9px;selection-background-color:#3d63c9}
QLineEdit:focus,QSpinBox:focus,QComboBox:focus,QPlainTextEdit:focus{border-color:#5b8cff}
QLineEdit[readOnly="true"]{color:#9aa7bb}
QComboBox::drop-down{border:0;width:26px}
QComboBox::down-arrow{image:url(CHEV);width:14px;height:14px}
QComboBox QAbstractItemView{background:#141b27;border:1px solid #273244;border-radius:8px;padding:4px;outline:0;selection-background-color:#2c4685}
QListWidget{padding:4px;outline:0}
QListWidget::item{padding:8px;border-radius:7px;margin:1px 0}
QListWidget::item:selected{background:#233a6b;color:white}
QListWidget::item:hover:!selected{background:#161e2b}
QPlainTextEdit{font-family:'Cascadia Mono','Consolas',monospace;font-size:11px;color:#a9b6c9}
QCheckBox{spacing:9px;padding:3px 0}
QCheckBox::indicator{width:18px;height:18px;border-radius:5px;border:1px solid #34425a;background:#0c1119}
QCheckBox::indicator:checked{background:#4f7dff;border-color:#4f7dff;image:url(CHECK)}
QTabWidget::pane{border:0;background:transparent;top:4px}
QTabWidget::tab-bar{alignment:center}
QTabBar{background:transparent}
QTabBar::tab{background:#121823;color:#8b98ad;border:1px solid #1f2838;padding:8px 10px;margin:0 2px;border-radius:9px;font-weight:600}
QTabBar::tab:selected{background:#1f2c45;color:white;border-color:#3d5a94}
QTabBar::tab:hover:!selected{color:#d3dbe8}
QTabBar#PageTabs::tab{padding:7px 14px;border-radius:15px}
QTabBar QToolButton{background:#121823;border:1px solid #1f2838;border-radius:6px;padding:2px}
QScrollArea{border:0;background:transparent}
QScrollBar:vertical{background:transparent;width:8px;margin:2px}
QScrollBar::handle:vertical{background:#2a3547;border-radius:4px;min-height:30px}
QScrollBar::handle:vertical:hover{background:#3a4a66}
QScrollBar::add-line,QScrollBar::sub-line{height:0;width:0}
QScrollBar:horizontal{background:transparent;height:8px;margin:2px}
QScrollBar::handle:horizontal{background:#2a3547;border-radius:4px;min-width:30px}
QSplitter::handle{background:transparent;width:6px}
QMenu{background:#141b27;border:1px solid #273244;border-radius:10px;padding:6px}
QMenu::item{padding:8px 22px 8px 14px;border-radius:6px}
QMenu::item:selected{background:#233a6b}
QMenu::separator{height:1px;background:#273244;margin:5px 8px}
QStatusBar{background:#0f141d;color:#7f8ba0;border-top:1px solid #1d2533}
QStatusBar::item{border:0}
QProgressBar{background:#0c1119;border:1px solid #253043;border-radius:6px;height:8px;max-height:8px;text-align:center;color:transparent}
QProgressBar::chunk{border-radius:5px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #4f7dff,stop:1 #8b5cf6)}
QToolTip{background:#141b27;color:#e6ecf5;border:1px solid #273244;padding:6px;border-radius:6px}
QMessageBox QPushButton,QDialog QPushButton{min-width:80px}
""".replace("CHEV",chev).replace("CHECK",check)
class PageTabs(QTabBar):
    """Pill tabs used as the menu-page switcher; combo-like API."""
    def __init__(self):
        super().__init__();self.setObjectName("PageTabs");self.setExpanding(False);self.setUsesScrollButtons(True);self.setDrawBase(False);self.setElideMode(Qt.TextElideMode.ElideNone)
    def clear(self):
        while self.count():self.removeTab(0)
    def addItems(self,items):
        for t in items:self.addTab(t)
class Studio(QMainWindow):
    def __init__(self):
        super().__init__();self.p=fresh();self.page=0;self.selected=0;self.preview=False;self.loading=False;self.worker=None
        self.setWindowTitle("USB MENU STUDIO PRO 4.0  •  CRUYFFORD");self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang()=="ar" else Qt.LayoutDirection.LeftToRight);self.resize(1440,860);self.setMinimumSize(1050,640)
        self.setStyleSheet(stylesheet());self.setAcceptDrops(True)
        self.controls={}
        # ---------- header ----------
        root=QWidget();root.setObjectName("Body");self.setCentralWidget(root);rv=QVBoxLayout(root);rv.setContentsMargins(0,0,0,0);rv.setSpacing(0)
        header=QFrame();header.setObjectName("Header");hl=QHBoxLayout(header);hl.setContentsMargins(16,10,16,10);hl.setSpacing(6);rv.addWidget(header)
        logo=QLabel("U");logo.setObjectName("Logo");logo.setFixedSize(36,36);logo.setAlignment(Qt.AlignmentFlag.AlignCenter);hl.addWidget(logo)
        bt=QVBoxLayout();bt.setSpacing(0);a=QLabel("USB Menu Studio PRO");a.setObjectName("Brand");b=QLabel("v4.0  •  CRUYFFORD");b.setObjectName("BrandSub");bt.addWidget(a);bt.addWidget(b);hl.addLayout(bt);hl.addSpacing(14)
        def sep():
            s=QFrame();s.setObjectName("Sep");s.setFixedHeight(24);hl.addWidget(s)
        def tbtn(ic,label,fn,shortcut=None,tip=None):
            b=QToolButton();b.setObjectName("Ghost");b.setIcon(icon(ic));b.setIconSize(QSize(18,18));b.setText(T(label));b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(T(label)+(f"  ({shortcut})" if shortcut else ""));b.clicked.connect(fn);hl.addWidget(b)
            if shortcut:
                act=QAction(self);act.setShortcut(shortcut);act.triggered.connect(fn);self.addAction(act)
            return b
        sep()
        tbtn("new","New",self.new,"Ctrl+N");tbtn("open","Open",self.open,"Ctrl+O");tbtn("save","Save",self.save,"Ctrl+S")
        sep()
        lib=tbtn("grid","Asset library",self.library,"Ctrl+L")
        more=QToolButton();more.setObjectName("Ghost");more.setIcon(icon("globe"));more.setIconSize(QSize(18,18));more.setText(T("Online")+"  ▾");more.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        m=QMenu(more);m.addAction(icon("globe"),T("Find online"),self.online);m.addAction(icon("link"),T("Import media URL"),self.import_url);m.addAction(T("Configure TMDB key"),self.configure_tmdb);more.setMenu(m);hl.addWidget(more)
        tbtn("image","Save menu PNG",self.save_png,"Ctrl+E")
        hl.addStretch(1)
        self.preview_btn=QPushButton(T("Preview remote"));self.preview_btn.setObjectName("Toggle");self.preview_btn.setCheckable(True);self.preview_btn.setIcon(icon("eye"));self.preview_btn.setToolTip("F5");self.preview_btn.clicked.connect(self.toggle_preview);hl.addWidget(self.preview_btn)
        act=QAction(self);act.setShortcut("F5");act.triggered.connect(self.toggle_preview);self.addAction(act)
        st=QToolButton();st.setObjectName("Ghost");st.setIcon(icon("sliders"));st.setIconSize(QSize(18,18));st.setToolTip(T("Settings"));st.clicked.connect(self.settings);hl.addWidget(st)
        hl.addSpacing(6)
        cta=QPushButton(T("CREATE DVD MENU ON USB"));cta.setObjectName("Primary");cta.setIcon(icon("usb","#ffffff"));cta.setCursor(Qt.CursorShape.PointingHandCursor);hl.addWidget(cta)
        # ---------- body ----------
        splitter=QSplitter();splitter.setHandleWidth(8);body=QWidget();bl=QHBoxLayout(body);bl.setContentsMargins(12,12,12,8);bl.addWidget(splitter);rv.addWidget(body,1)
        left=QTabWidget();right=QTabWidget();middle=QFrame();middle.setObjectName("Stage");ml=QVBoxLayout(middle);ml.setContentsMargins(14,12,14,12);ml.setSpacing(10)
        def tab(parent,title,ic):
            w=QWidget();layout=QVBoxLayout(w);layout.setContentsMargins(2,6,6,6);layout.setSpacing(12)
            sc=QScrollArea();sc.setWidgetResizable(True);sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if title=="Export" else Qt.ScrollBarPolicy.ScrollBarAlwaysOff);sc.setWidget(w)
            if title=="Export":self.export_scroll=sc;self.export_tabs=parent
            parent.addTab(sc,icon(ic),T(title));return layout
        ll=tab(left,"Design","layers");media_layout=tab(left,"Media","film");episodes_layout=tab(left,"Episodes","menu")
        rl=tab(right,"Buttons","tool");build_layout=tab(right,"Export","usb")
        for t in (left,right):t.setMinimumWidth(325);t.setMaximumWidth(430);t.tabBar().setExpanding(True);t.tabBar().setUsesScrollButtons(False);t.setIconSize(QSize(16,16))
        splitter.addWidget(left);splitter.addWidget(middle);splitter.addWidget(right);splitter.setChildrenCollapsible(False);splitter.setSizes([340,760,340]);splitter.setStretchFactor(1,1)
        self.export_cta=cta;cta.clicked.connect(lambda:(right.setCurrentIndex(1),self.out.setFocus()))
        def card(title,layout,wrap=True):
            c=QFrame();c.setObjectName("Card");v=QVBoxLayout(c);v.setContentsMargins(14,12,14,14);v.setSpacing(10)
            h=QLabel(title.upper() if lang()!="ar" else title);h.setObjectName("CardTitle");v.addWidget(h)
            f=QFormLayout();f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows if wrap else QFormLayout.RowWrapPolicy.DontWrapRows);f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow);f.setVerticalSpacing(8);f.setHorizontalSpacing(10);f.setContentsMargins(0,0,0,0)
            v.addLayout(f);layout.addWidget(c);return f
        def label(text):
            l=QLabel(text);l.setObjectName("Muted");return l
        def spin(lo,hi,suffix=""):
            s=QSpinBox();s.setRange(lo,hi);s.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons);s.setSuffix(suffix);s.setAlignment(Qt.AlignmentFlag.AlignCenter);return s
        # ----- Design tab -----
        f=card(T("Disc"),ll)
        self.title=QLineEdit();self.title.setPlaceholderText(T("Disc title"));f.addRow(label(T("Disc title")),self.title);self.title.textChanged.connect(lambda v:self.setp("title",v))
        self.theme=QComboBox();self.theme.addItems([T(x[0]) for x in THEMES]);self.theme.currentIndexChanged.connect(self.apply_theme)
        gal=QPushButton(icon("grid"),"");gal.setObjectName("IconBtn");gal.setToolTip(T("Asset library"));gal.clicked.connect(self.library)
        h=QHBoxLayout();h.setSpacing(6);h.addWidget(self.theme,1);h.addWidget(gal);f.addRow(label(T("Template")),h)
        self.style=QComboBox();self.style.addItems([T(s) for s in STYLES]);f.addRow(label(T("Button style")),self.style);self.style.currentIndexChanged.connect(lambda i:self.setp("style",STYLES[i]) if i>=0 else None)
        self.shape=QComboBox();self.shape.setIconSize(QSize(36,18))
        for n in SH.SHAPES:self.shape.addItem(shape_icon(n),T(SH.NAMES[n]),n)
        f.addRow(label(T("Button shape")),self.shape);self.shape.currentIndexChanged.connect(lambda _:self.setp("shape",self.shape.currentData()))
        f=card(T("Remote effects (preview)"),ll)
        self.effect=QComboBox()
        for key in EFFECTS:self.effect.addItem(T(key.title()),key)
        f.addRow(label(T("Focus effect")),self.effect);self.effect.currentIndexChanged.connect(lambda _:self.setp("effect",self.effect.currentData()))
        self.button_sound=QCheckBox(T("Button sounds"));self.button_sound.toggled.connect(lambda v:self.setp("button_sound",v));f.addRow(self.button_sound)
        hint=label(T("Animated focus and sounds are preview-only for DVD."));hint.setWordWrap(True);f.addRow(hint)
        f=card(T("Typography"),ll)
        self.font=QFontComboBox();f.addRow(label(T("Font")),self.font);self.font.currentFontChanged.connect(lambda v:self.setp("font",v.family()))
        self.size=spin(10,64," pt");self.shadow=QCheckBox(T("Text shadow"))
        h=QHBoxLayout();h.setSpacing(10);h.addWidget(self.size,1);h.addWidget(self.shadow,1);f.addRow(label(T("Font size")),h)
        self.size.valueChanged.connect(lambda v:self.setp("fontSize",v));self.shadow.toggled.connect(lambda v:self.setp("shadow",v))
        f=card(T("Colors"),ll);g=QGridLayout();g.setHorizontalSpacing(6);g.setVerticalSpacing(4)
        for col,(key,name) in enumerate([("bg","Background"),("accent","Accent"),("text","Text"),("highlight","Highlight"),("pressed","Pressed")]):
            b=QPushButton();b.setObjectName("Swatch");b.setCursor(Qt.CursorShape.PointingHandCursor);b.clicked.connect(lambda _,k=key:self.pick_color(k));self.controls[key]=b
            l=QLabel(T(name));l.setObjectName("Muted");l.setAlignment(Qt.AlignmentFlag.AlignCenter);l.setWordWrap(True)
            g.addWidget(b,0,col,Qt.AlignmentFlag.AlignHCenter);g.addWidget(l,1,col)
        f.addRow(g);ll.addStretch()
        # ----- Media tab -----
        f=card(T("Background media"),media_layout)
        for key,name,ic,pattern in [("background","Image","image","Images (*.png *.jpg *.jpeg *.webp)"),("motion","Motion MP4 / GIF","film","Video (*.mp4 *.gif *.mov *.mkv *.webm)"),("music","Menu music","music","Audio (*.mp3 *.wav *.aac *.m4a *.ogg)"),("intro","Intro video","play","Video (*.mp4 *.mkv *.mov)")]:
            line=QLineEdit();line.setReadOnly(True);line.setMinimumWidth(40);line.setPlaceholderText(T("Not selected"));line.addAction(icon(ic,"#6f7b90"),QLineEdit.ActionPosition.LeadingPosition)
            b=QPushButton(icon("folder"),"");b.setObjectName("IconBtn");b.setToolTip(T("Browse"));c=QPushButton(icon("x"),"");c.setObjectName("IconBtn");c.setToolTip(T("Clear"))
            h=QHBoxLayout();h.setSpacing(6);h.addWidget(line,1);h.addWidget(b);h.addWidget(c);f.addRow(label(T(name)),h);self.controls[key]=line
            b.clicked.connect(lambda _,k=key,pat=pattern:self.pick_media(k,pat));c.clicked.connect(lambda _,k=key:self.media(k,""))
        self.music_btn=QPushButton(icon("play"),T("Play music"));self.music_btn.clicked.connect(self.music_toggle)
        self.vol=QSlider(Qt.Orientation.Horizontal);self.vol.setRange(0,100);self.vol.setValue(prefs().value("volume",80,type=int));self.vol.setToolTip(T("Preview volume"))
        self.vol.valueChanged.connect(lambda v:(self.audioout.setVolume(v/100),prefs().setValue("volume",v)))
        h=QHBoxLayout();h.setSpacing(10);h.addWidget(self.music_btn,1);vi=QLabel();vi.setPixmap(icon("music","#6f7b90").pixmap(16,16));h.addWidget(vi);h.addWidget(self.vol,1);f.addRow(h)
        f=card(T("DVD"),media_layout)
        self.duration=spin(5,600," s");self.format=QComboBox();self.format.addItems(["ntsc","pal"])
        h=QHBoxLayout();h.setSpacing(10)
        v1=QVBoxLayout();v1.setSpacing(6);v1.addWidget(label(T("Loop seconds")));v1.addWidget(self.duration)
        v2=QVBoxLayout();v2.setSpacing(6);v2.addWidget(label(T("DVD format")));v2.addWidget(self.format)
        h.addLayout(v1,1);h.addLayout(v2,1);f.addRow(h)
        self.duration.valueChanged.connect(lambda v:self.setp("duration",v));self.format.currentTextChanged.connect(lambda v:self.setp("format",v))
        hint=label(T("Drop videos, images or music on the window."));hint.setWordWrap(True);media_layout.addWidget(hint);media_layout.addStretch()
        # ----- Episodes tab -----
        ep=card(T("02 / EPISODES"),episodes_layout)
        self.ep_count=QLabel("0");self.ep_count.setObjectName("Pill")
        self.list=QListWidget();self.list.setMinimumHeight(300);self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);self.list.setAlternatingRowColors(False);ep.addRow(self.list)
        h=QHBoxLayout();h.setSpacing(6)
        add=QPushButton(icon("plus","#ffffff"),T("Add videos"));add.setObjectName("Primary");add.clicked.connect(self.add_episodes);h.addWidget(add,1)
        for ic,tip,fn,obj in [("up","Move up",lambda:self.move_episode(-1),"IconBtn"),("down","Move down",lambda:self.move_episode(1),"IconBtn"),("trash","Remove selected",self.remove_episode,"Danger")]:
            b=QPushButton(icon(ic),"");b.setObjectName(obj);b.setToolTip(T(tip));b.clicked.connect(fn);h.addWidget(b)
        ep.addRow(h)
        self.rename_ep_btn=QPushButton(T("Rename episode"));self.rename_ep_btn.clicked.connect(lambda:self.rename_episode());ep.addRow(self.rename_ep_btn)
        self.list.itemDoubleClicked.connect(lambda it:self.rename_episode(self.list.row(it)))
        rename_action=QAction(self.list);rename_action.setShortcut("F2");rename_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut);rename_action.triggered.connect(lambda:self.rename_episode());self.list.addAction(rename_action)
        self.list.itemSelectionChanged.connect(self.update_rename_episode)
        self.rename_ep_btn.setEnabled(False)
        th=QPushButton(icon("image"),T("Generate thumbnails"));th.clicked.connect(self.thumbnails);ep.addRow(th)
        meta=QPushButton(T("Fetch episode names & images (TMDB)"));meta.clicked.connect(self.fetch_metadata);ep.addRow(meta)
        sorter=QPushButton(T("Sort by filename"));sorter.clicked.connect(lambda:self.set_episodes(sorted(self.p["episodes"],key=META.natural_key)));ep.addRow(sorter)
        h=QHBoxLayout();h.addWidget(label(T("Episodes")));h.addStretch();h.addWidget(self.ep_count);ep.addRow(h)
        episodes_layout.addStretch()
        # ----- Stage (canvas) -----
        h=QHBoxLayout();h.setSpacing(8);ml.addLayout(h)
        self.pagebox=PageTabs();h.addWidget(self.pagebox,1);self.pagebox.currentChanged.connect(self.switch)
        menu_button=QToolButton();menu_button.setIcon(icon("menu"));menu_button.setText(T("Menu actions"));menu_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup);menu=QMenu(menu_button)
        menu.addAction(icon("plus"),T("+ Custom menu"),self.add_page);menu.addAction(icon("trash"),T("Delete custom menu"),self.delete_page);menu.addSeparator();menu.addAction(icon("layers"),T("Reset layout"),self.reset_page)
        menu_button.setMenu(menu);h.addWidget(menu_button)
        self.canvas=Canvas(self);ml.addWidget(self.canvas,1)
        h=QHBoxLayout();h.setSpacing(8);ml.addLayout(h)
        self.mode_pill=QLabel();self.mode_pill.setObjectName("Pill");self.info_pill=QLabel();self.info_pill.setObjectName("Pill")
        h.addWidget(self.mode_pill);h.addWidget(self.info_pill);h.addStretch()
        tip=label(T("Drag buttons on the canvas • arrows + Enter in preview"));h.addWidget(tip)
        # ----- Buttons (inspector) tab -----
        f=card(T("03 / BUTTON PROPERTIES"),rl)
        self.label=QLineEdit();f.addRow(label(T("Text")),self.label);self.label.textChanged.connect(lambda v:self.edit("label",v))
        self.icon=QComboBox();self.icon.addItems(ICONS);self.icon.currentTextChanged.connect(lambda v:self.edit("icon",v))
        self.action=QComboBox();self.action.currentIndexChanged.connect(lambda _:self.edit("action",self.action.currentData()))
        f.addRow(label(T("Action")),self.action)
        self.shape_override=QComboBox();self.shape_override.setIconSize(QSize(36,18));self.shape_override.addItem(T("Default"),"")
        for n in SH.SHAPES:self.shape_override.addItem(shape_icon(n),T(SH.NAMES[n]),n)
        f.addRow(label(T("Shape")),self.shape_override);self.shape_override.currentIndexChanged.connect(lambda _:self.edit("shape",self.shape_override.currentData()))
        self.override=QComboBox();self.override.addItems([T("Default")]+[T(s) for s in STYLES]);self.override.currentIndexChanged.connect(lambda i:self.edit("style",([""]+STYLES)[i]) if i>=0 else None)
        h=QHBoxLayout();h.setSpacing(10)
        v1=QVBoxLayout();v1.setSpacing(6);v1.addWidget(label(T("Icon")));v1.addWidget(self.icon)
        v2=QVBoxLayout();v2.setSpacing(6);v2.addWidget(label(T("Design override")));v2.addWidget(self.override)
        h.addLayout(v1,1);h.addLayout(v2,2);f.addRow(h)
        f=card(T("Position & size"),rl);g=QGridLayout();g.setHorizontalSpacing(8);g.setVerticalSpacing(8)
        for n,(k,maxv) in enumerate([("x",960),("y",540),("w",960),("h",540)]):
            s=spin(20 if k in ("w","h") else 0,maxv);self.controls[k]=s;s.valueChanged.connect(lambda v,key=k:self.edit(key,v))
            l=QLabel(k.upper());l.setObjectName("Muted");l.setFixedWidth(16)
            g.addWidget(l,n//2,(n%2)*2);g.addWidget(s,n//2,(n%2)*2+1)
        f.addRow(g)
        f=card(T("Button text controls"),rl)
        self.text_size=spin(0,144," pt");self.text_size.setSpecialValueText(T("Automatic"));self.text_size.valueChanged.connect(lambda v:self.edit("text_size",v))
        f.addRow(label(T("Button font size")),self.text_size)
        self.text_x=spin(-960,960," px");self.text_x.valueChanged.connect(lambda v:self.edit("text_x",v))
        self.text_y=spin(-540,540," px");self.text_y.valueChanged.connect(lambda v:self.edit("text_y",v))
        f.addRow(label(T("Text horizontal offset")),self.text_x);f.addRow(label(T("Text vertical offset")),self.text_y)
        self.text_move=QCheckBox(T("Drag text only"));f.addRow(self.text_move)
        hint=label(T("Drag text in the preview. Use the mouse wheel to resize in text mode."));hint.setWordWrap(True);f.addRow(hint)
        reset=QPushButton(T("Reset text position and size"));reset.clicked.connect(self.reset_button_text);f.addRow(reset)
        f=card(T("Button image"),rl);h=QHBoxLayout();h.setSpacing(6)
        b=QPushButton(icon("image"),T("Choose button PNG"));b.clicked.connect(self.button_image);h.addWidget(b,1)
        c=QPushButton(icon("x"),"");c.setObjectName("IconBtn");c.setToolTip(T("Clear button PNG"));c.clicked.connect(lambda:(self.edit("image",""),self.canvas.update()));h.addWidget(c);f.addRow(h)
        h=QHBoxLayout();h.setSpacing(8)
        b=QPushButton(icon("plus"),T("+ Add button").replace("+ ",""));b.clicked.connect(self.add_button);h.addWidget(b,1)
        c=QPushButton(icon("trash"),T("Delete button"));c.setObjectName("Danger");c.clicked.connect(self.delete_button);h.addWidget(c,1)
        rl.addLayout(h)
        hint=label(T("Drag buttons on the canvas.\nUse arrow keys + Enter in preview.\nDVD export is standard definition."));hint.setWordWrap(True);rl.addWidget(hint);rl.addStretch()
        # ----- Export tab -----
        build=card(T("04 / BUILD TO USB"),build_layout)
        self.target=QComboBox()
        for name,key in [(T("USB HD (original video quality)"),"hd"),(T("USB flash drive (VIDEO_TS folder)"),"usb"),(T("DVD ISO image (to burn on a disc)"),"iso"),(T("Both: USB + ISO"),"both")]:self.target.addItem(name,key)
        build.addRow(label(T("Output")),self.target)
        self.out=QLineEdit();self.out.setPlaceholderText("E:\\");self.out.addAction(icon("usb","#6f7b90"),QLineEdit.ActionPosition.LeadingPosition)
        b=QPushButton(icon("folder"),"");b.setObjectName("IconBtn");b.setToolTip(T("Browse"));h=QHBoxLayout();h.setSpacing(6);h.addWidget(self.out,1);h.addWidget(b);self.usb_label=label(T("USB folder"));build.addRow(self.usb_label,h);b.clicked.connect(lambda:self.choose_folder(self.out));self.usb_row=[self.out,b]
        self.iso=QLineEdit();self.iso.setPlaceholderText("D:\\MyDVD.iso");self.iso.addAction(icon("save","#6f7b90"),QLineEdit.ActionPosition.LeadingPosition)
        b=QPushButton(icon("folder"),"");b.setObjectName("IconBtn");b.setToolTip(T("Browse"));h=QHBoxLayout();h.setSpacing(6);h.addWidget(self.iso,1);h.addWidget(b)
        self.iso_label=label(T("ISO file"));build.addRow(self.iso_label,h);b.clicked.connect(self.choose_iso);self.iso_row=[self.iso,b]
        self.hd_name=QLineEdit();self.hd_name_label=label(T("USB HD folder name"));build.addRow(self.hd_name_label,self.hd_name)
        self.hd_name.setToolTip(T("Leave empty to use the disc title."));self.hd_name.textChanged.connect(lambda v:self.setp("hd_folder",v))
        self.hd_cover_label=label(T("USB HD cover"))
        self.hd_cover_preview=QLabel();self.hd_cover_preview.setFixedSize(78,112);self.hd_cover_preview.setAlignment(Qt.AlignmentFlag.AlignCenter);self.hd_cover_preview.setStyleSheet("background:#171e2b;border:1px solid #334155;border-radius:6px")
        self.hd_cover_text=QLineEdit();self.hd_cover_text.setReadOnly(True);self.hd_cover_text.setMinimumWidth(0);self.hd_cover_text.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);self.hd_cover_text.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.hd_cover_pick=QPushButton(T("Choose cover image"));self.hd_cover_pick.clicked.connect(self.choose_hd_cover)
        self.hd_cover_reset=QPushButton(T("Use automatic cover"));self.hd_cover_reset.clicked.connect(self.reset_hd_cover)
        self.hd_cover_panel=QWidget();ch=QVBoxLayout(self.hd_cover_panel);ch.setContentsMargins(0,0,0,0);ch.setSpacing(6)
        ch.addWidget(self.hd_cover_preview,0,Qt.AlignmentFlag.AlignHCenter)
        ch.addWidget(self.hd_cover_text)
        ch.addWidget(self.hd_cover_pick);ch.addWidget(self.hd_cover_reset)
        build.addRow(self.hd_cover_label,self.hd_cover_panel)
        self.target.currentIndexChanged.connect(self.target_changed);self.target.setCurrentIndex(max(0,self.target.findData(prefs().value("target","hd",type=str))))
        self.tools=QLineEdit();self.tools.setPlaceholderText(T("Auto-detect"));self.tools.addAction(icon("tool","#6f7b90"),QLineEdit.ActionPosition.LeadingPosition)
        b=QPushButton(icon("folder"),"");b.setObjectName("IconBtn");b.setToolTip(T("Browse"));c=QPushButton(T("Check"));h=QHBoxLayout();h.setSpacing(6);h.addWidget(self.tools,1);h.addWidget(b);h.addWidget(c);build.addRow(label(T("Tools folder")),h);b.clicked.connect(lambda:self.choose_folder(self.tools));c.clicked.connect(self.check_tools)
        self.replace=QCheckBox(T("Back up existing VIDEO_TS"));build.addRow(self.replace);self.hd_hint=label(T("USB HD copies videos without conversion. Requires DiscPlayer-TV Premium with USB HD support."));self.hd_hint.setWordWrap(True);build.addRow(self.hd_hint);self.target_changed()
        langs=[(T("Default track"),""),("العربية / Arabic","ara"),("English","eng"),("日本語 / Japanese","jpn")]
        self.audio_lang=QComboBox();self.sub_lang=QComboBox()
        for n,code in langs:self.audio_lang.addItem(n,code);self.sub_lang.addItem(n,code)
        self.sub_burn=QCheckBox(T("Burn subtitles into the video (MKV/MP4)"))
        h=QHBoxLayout();h.setSpacing(10)
        v1=QVBoxLayout();v1.setSpacing(6);v1.addWidget(label(T("Audio language")));v1.addWidget(self.audio_lang)
        v2=QVBoxLayout();v2.setSpacing(6);v2.addWidget(label(T("Subtitle language")));v2.addWidget(self.sub_lang)
        self.dvd_audio_panel=QWidget();audio_layout=QVBoxLayout(self.dvd_audio_panel);audio_layout.setContentsMargins(0,0,0,0);audio_layout.setSpacing(8);audio_layout.addLayout(v1);audio_layout.addLayout(v2);build.addRow(self.sub_burn);build.addRow(self.dvd_audio_panel)
        self.audio_lang.currentIndexChanged.connect(lambda _:self.setp("audioLang",self.audio_lang.currentData()))
        self.sub_lang.currentIndexChanged.connect(lambda _:self.setp("subLang",self.sub_lang.currentData()))
        self.sub_burn.toggled.connect(lambda v:(self.setp("subMode","burn" if v else "off"),self.sub_lang.setEnabled(v)))
        self.build=QPushButton(icon("usb","#ffffff"),T("CREATE DVD MENU ON USB"));self.build.setObjectName("Primary");self.build.setMinimumHeight(44);self.build.setCursor(Qt.CursorShape.PointingHandCursor);self.build.clicked.connect(self.start_export);self.target_changed()
        self.cancel_btn=QPushButton(icon("x"),T("Cancel"));self.cancel_btn.setObjectName("Danger");self.cancel_btn.setMinimumHeight(44);self.cancel_btn.setVisible(False);self.cancel_btn.clicked.connect(self.cancel)
        build.addRow(self.build);build.addRow(self.cancel_btn)
        self.progress=QProgressBar();self.progress.setRange(0,1);self.progress.setValue(0);self.progress.setTextVisible(False);build.addRow(self.progress)
        f=card(T("Log"),build_layout)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMinimumHeight(180);self.log.setPlaceholderText("—");f.addRow(self.log);build_layout.addStretch()
        for c in self.findChildren(QComboBox):
            c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);c.setMinimumContentsLength(12 if c in (self.shape,self.shape_override) else 4)
        for c in (self.shape,self.shape_override):c.setLayoutDirection(Qt.LayoutDirection.LeftToRight)  # Qt clips icon+text combos in RTL
        for e in self.findChildren(QLineEdit):e.setMinimumWidth(60)
        # ---------- status bar ----------
        self.status_pill=QLabel(T("Ready"));self.status_pill.setObjectName("Muted");self.statusBar().addPermanentWidget(self.status_pill)
        self.video=QMediaPlayer(self);self.sink=QVideoSink(self);self.video.setVideoSink(self.sink);self.video.setLoops(QMediaPlayer.Loops.Infinite);self.sink.videoFrameChanged.connect(self.frame)
        self.audio=QMediaPlayer(self);self.audioout=QAudioOutput(self);self.audio.setAudioOutput(self.audioout);self.audio.setLoops(QMediaPlayer.Loops.Infinite)
        self.audioout.setVolume(prefs().value("volume",80,type=int)/100)
        self.audio.setLoops(QMediaPlayer.Loops.Infinite if flag("repeat") else 1)
        self.audio.mediaStatusChanged.connect(self.audio_status)
        self.audio.errorOccurred.connect(self.audio_error)
        self.audio.playbackStateChanged.connect(self.music_state)
        # Follow the Windows default output (HDMI/TV, headphones, Bluetooth) when it changes after start-up.
        self.devices=QMediaDevices(self);self.devices.audioOutputsChanged.connect(self.pick_audio_device);self.pick_audio_device()
        self.button_sfx={}
        for kind in ("focus","press"):
            snd=QSoundEffect(self);snd.setSource(QUrl.fromLocalFile(str(ROOT/"assets"/("button-"+kind+".wav"))));snd.setVolume(.25);self.button_sfx[kind]=snd
        self.audio_wanted=False
        self.p["format"]=prefs().value("format","ntsc",type=str)
        self.p["fullTrack"]=flag("fullTrack")
        self.p["videoAudio"]=flag("videoAudio")
        self.out.setText(prefs().value("output","",type=str));self.tools.setText(prefs().value("tools","",type=str))
        self.sync()
    def update_info(self):
        self.mode_pill.setText(("● "+T("Remote preview ON")) if self.preview else ("✎ "+T("Edit mode")))
        self.mode_pill.setStyleSheet("color:#7ff0b0;border-color:#2fbf71" if self.preview else "")
        self.info_pill.setText(f"960×540  •  {self.p['format'].upper()}  •  {len(self.bs())} {T('buttons')}")
        self.ep_count.setText(str(len(self.p["episodes"])))
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        vids=[];
        for u in e.mimeData().urls():
            p=u.toLocalFile();ext=Path(p).suffix.lower()
            if not p:continue
            if ext in (".png",".jpg",".jpeg",".webp"):self.media("background",p)
            elif ext in (".mp3",".wav",".aac",".m4a",".ogg"):self.media("music",p)
            elif ext==".gif":self.media("motion",p)
            elif ext in (".mp4",".mkv",".avi",".mov",".mpeg",".mpg",".vob",".webm",".ts"):vids.append(p)
        if vids:self.set_episodes(self.p["episodes"]+vids)
    def ui_page(self,i):
        n=max(1,math.ceil(len(self.p["episodes"])/8))
        return T("Main menu") if i==0 else T("Episodes")+" "+str(i) if i<=n else page_name(self.p,i)
    def settings(self):
        if self.worker and self.worker.isRunning():return
        d=QDialog(self);d.setWindowTitle(T("Settings"));d.resize(540,460);f=QFormLayout(d);f.setContentsMargins(20,20,20,20);f.setVerticalSpacing(10);f.setHorizontalSpacing(14)
        language=QComboBox();language.addItem("العربية","ar");language.addItem("English","en");language.setCurrentIndex(language.findData(lang()));f.addRow(T("Language"),language)
        volume=QSpinBox();volume.setRange(0,100);volume.setSuffix("%");volume.setValue(prefs().value("volume",80,type=int));f.addRow(T("Preview volume"),volume)
        dev=QComboBox();dev.addItem(T("System default"),"")
        for d in QMediaDevices.audioOutputs():dev.addItem(d.description(),d.description())
        dev.setCurrentIndex(max(0,dev.findData(prefs().value("audioDevice","",type=str))));f.addRow(T("Audio output"),dev)
        repeat=QCheckBox(T("Repeat music"));repeat.setChecked(flag("repeat"));f.addRow(repeat)
        auto=QCheckBox(T("Auto-play music"));auto.setChecked(flag("autoplay"));f.addRow(auto)
        full=QCheckBox(T("Full track in DVD menu"));full.setChecked(self.p.get("fullTrack",True));f.addRow(full)
        va=QCheckBox(T("Use video audio if no music"));va.setChecked(self.p.get("videoAudio",True));f.addRow(va)
        fmt=QComboBox();fmt.addItems(["ntsc","pal"]);fmt.setCurrentText(prefs().value("format","ntsc",type=str));f.addRow(T("Default DVD format"),fmt)
        fields={}
        for key,title,initial in [("output","Default output folder",self.out.text()),("workdir","Working folder (temporary files)",prefs().value("workdir","",type=str)),("tools","Tools folder",self.tools.text())]:
            field=QLineEdit(initial);b=QPushButton(T("Browse"));h=QHBoxLayout();h.addWidget(field);h.addWidget(b);b.clicked.connect(lambda _,v=field:self.choose_folder(v));f.addRow(T(title),h);fields[key]=field
        h=QHBoxLayout();save=QPushButton(T("Save settings"));save.setObjectName("Primary");cancel=QPushButton(T("Cancel"));h.addStretch();h.addWidget(save);h.addWidget(cancel);f.addRow(h);save.clicked.connect(d.accept);cancel.clicked.connect(d.reject)
        if not d.exec():return
        old=lang();q=prefs()
        for k,v in {"language":language.currentData(),"volume":volume.value(),"repeat":repeat.isChecked(),"autoplay":auto.isChecked(),"fullTrack":full.isChecked(),"videoAudio":va.isChecked(),"format":fmt.currentText(),"audioDevice":dev.currentData(),"output":fields["output"].text(),"workdir":fields["workdir"].text(),"tools":fields["tools"].text()}.items():q.setValue(k,v)
        q.sync();self.p["fullTrack"]=full.isChecked();self.p["videoAudio"]=va.isChecked()
        if old!=lang():
            w=Studio();w.p=copy.deepcopy(self.p);w.page=self.page;w.selected=self.selected;w.sync();w.show();QApplication.instance().studio=w
            w.media("motion",w.p["motion"]);w.media("music",w.p["music"]);self.audio_wanted=False;self.audio.stop();self.video.stop();self.close()
        else:
            self.vol.setValue(volume.value());self.pick_audio_device();self.audio.setLoops(QMediaPlayer.Loops.Infinite if repeat.isChecked() else 1)
            self.out.setText(fields["output"].text());self.tools.setText(fields["tools"].text());self.refresh_audio()
    def pick_audio_device(self):
        want=prefs().value("audioDevice","",type=str);outs=QMediaDevices.audioOutputs()
        dev=next((d for d in outs if d.description()==want),None) or QMediaDevices.defaultAudioOutput()
        if outs and not dev.isNull():self.audioout.setDevice(dev)
        if not outs and hasattr(self,"status_pill"):self.statusBar().showMessage(T("No audio output device found"),8000)
    def audio_error(self,e,msg):
        self.audio_wanted=False;self.statusBar().showMessage(T("Music playback error")+": "+msg,10000)
        QMessageBox.warning(self,T("Music playback error"),(msg or str(e))+"\n\n"+(self.p["music"] or self.p["motion"]))
    def music_state(self,st):
        playing=st==QMediaPlayer.PlaybackState.PlayingState
        self.music_btn.setText(T("Pause music") if playing else T("Play music"));self.music_btn.setIcon(icon("x" if playing else "play"))
    def audio_status(self,status):
        if status==QMediaPlayer.MediaStatus.EndOfMedia and self.audio_wanted and flag("repeat"):
            self.audio.setPosition(0);self.audio.play()
    def refresh_audio(self):
        path=self.p["music"] or (self.p["motion"] if self.p.get("videoAudio",True) else "")
        self.audio_wanted=False;self.audio.stop();self.audio.setSource(QUrl.fromLocalFile(path) if path else QUrl())
        self.audio.setLoops(QMediaPlayer.Loops.Infinite if flag("repeat") else 1)
        if path and flag("autoplay"):self.audio_wanted=True;self.audio.play()
    def play_button_sound(self,kind):
        if self.preview and self.p.get("button_sound") and kind in self.button_sfx:self.button_sfx[kind].play()
    def bs(self):return buttons(self.p,self.page)
    def current(self):return self.bs()[self.selected] if 0<=self.selected<len(self.bs()) else None
    def setp(self,k,v):
        if not self.loading:
            self.p[k]=v;self.canvas.update()
            if k=="title" and hasattr(self,"hd_name"):self.hd_name.setPlaceholderText(v or "USB_MENU")
    def edit(self,k,v):
        b=self.current()
        if self.loading or b is None or v is None:return
        b[k]=v
        if k=="image":b["image_mode"]="artwork" if v else ""
        if k in ("x","y","w","h"):
            # keep the button inside the 960x540 canvas
            b["w"]=min(b["w"],960);b["h"]=min(b["h"],540);b["x"]=max(0,min(b["x"],960-b["w"]));b["y"]=max(0,min(b["y"],540-b["h"]))
            if b[k]!=v:self.props()
        self.canvas.update();self.update_info()
    def apply_theme(self,i):
        if self.loading or i<0:return
        _,bg,ac,st,_=THEMES[i];self.p.update(template=i,bg=bg,accent=ac,style=st);self.p["layouts"].pop("0",None);self.sync()
    def pick_color(self,k):
        c=QColorDialog.getColor(color(self.p[k]),self)
        if c.isValid():self.p[k]=c.name();self.sync()
    def pick_media(self,k,pat):
        p,_=QFileDialog.getOpenFileName(self,T("Choose file"),"",pat+";;All files (*)")
        if p:self.media(k,p)
    def media(self,k,p):
        self.p[k]=p;self.controls[k].setText(p);self.canvas.update()
        if k=="motion":
            self.video.stop();self.canvas.frame=None;self.video.setSource(QUrl.fromLocalFile(p) if p else QUrl())
            if p:self.video.play()
        if k in ("motion","music"):self.refresh_audio()
    def frame(self,f):
        if self.p["motion"] and f.isValid():self.canvas.frame=f.toImage();self.canvas.update()
    def music_toggle(self):
        if self.audio.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.audio_wanted=False;self.audio.pause();return
        if self.audio.source().isEmpty():
            QMessageBox.information(self,T("Menu music"),T("Choose menu music first (Media tab)."));return
        if not QMediaDevices.audioOutputs():QMessageBox.warning(self,T("Menu music"),T("No audio output device found"));return
        self.pick_audio_device();self.audioout.setMuted(False);self.audio_wanted=True;self.audio.play()
    def choose_hd_cover(self):
        path,_=QFileDialog.getOpenFileName(self,T("Choose cover image"),"","Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:return
        if QImage(path).isNull():
            QMessageBox.warning(self,T("Export"),T("Invalid cover image"));return
        self.p["hd_cover"]=path;self.refresh_hd_cover()
    def reset_hd_cover(self):
        self.p["hd_cover"]="";self.refresh_hd_cover()
    def refresh_hd_cover(self):
        path=self.p.get("hd_cover","")
        self.hd_cover_preview.clear()
        if path:
            image=QPixmap(path)
            self.hd_cover_text.setText(Path(path).name);self.hd_cover_text.setCursorPosition(0)
            self.hd_cover_text.setToolTip(path)
            if not image.isNull():self.hd_cover_preview.setPixmap(image.scaled(74,108,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            else:self.hd_cover_preview.setText("!")
        else:
            self.hd_cover_preview.setText("TMDB");self.hd_cover_text.setText(T("Automatic cover (TMDB)"));self.hd_cover_text.setToolTip("")
        self.hd_cover_reset.setEnabled(bool(path))
    def sync(self):
        self.loading=True;self.refresh_hd_cover();self.hd_name.setText(self.p.get("hd_folder",""));self.hd_name.setPlaceholderText(self.p["title"] or "USB_MENU");self.title.setText(self.p["title"]);self.theme.setCurrentIndex(self.p["template"]);self.style.setCurrentIndex(STYLES.index(self.p["style"]))
        self.font.setCurrentFont(QFont(self.p["font"]));self.size.setValue(self.p["fontSize"]);self.shadow.setChecked(self.p["shadow"]);self.duration.setValue(self.p["duration"]);self.format.setCurrentText(self.p["format"])
        for k in ("bg","accent","text","highlight","pressed"):self.controls[k].setToolTip(self.p[k].upper());self.controls[k].setStyleSheet("background:"+self.p[k])
        for k in ("background","motion","music","intro"):self.controls[k].setText(self.p[k])
        self.shape.setCurrentIndex(max(0,self.shape.findData(self.p.get("shape","rect"))))
        self.effect.setCurrentIndex(max(0,self.effect.findData(self.p.get("effect","none"))));self.button_sound.setChecked(self.p.get("button_sound",False))
        self.audio_lang.setCurrentIndex(max(0,self.audio_lang.findData(self.p.get("audioLang",""))));self.sub_lang.setCurrentIndex(max(0,self.sub_lang.findData(self.p.get("subLang",""))))
        self.sub_burn.setChecked(self.p.get("subMode","burn")=="burn");self.sub_lang.setEnabled(self.sub_burn.isChecked())
        self.list.clear()
        for n,path in enumerate(self.p["episodes"],1):
            it=QListWidgetItem(icon("film","#6f7b90"),f"{n:02d}   {self.p.get('episode_names',{}).get(path) or Path(path).name}");it.setToolTip(path);self.list.addItem(it)
        self.page=min(self.page,pages(self.p)-1);self.pagebox.clear();self.pagebox.addItems([self.ui_page(i) for i in range(pages(self.p))]);self.pagebox.setCurrentIndex(self.page)
        self.loading=False;self.target_changed();self.props();self.update_info();self.canvas.update()
    def reset_button_text(self):
        b=self.current()
        if b:
            for key in ("text_size","text_x","text_y"):b.pop(key,None)
            self.props();self.canvas.update()
    def props(self):
        b=self.current();self.loading=True
        if b:
            self.text_size.setValue(b.get("text_size",0));self.text_x.setValue(b.get("text_x",0));self.text_y.setValue(b.get("text_y",0))
            self.label.setText(b["label"])
            for k in ("x","y","w","h"):self.controls[k].setValue(b[k])
            self.icon.setCurrentText(b.get("icon",""));self.override.setCurrentIndex(([""]+STYLES).index(b.get("style","")));self.shape_override.setCurrentIndex(max(0,self.shape_override.findData(b.get("shape",""))))
            self.action.clear();self.action.addItem(T("Play all"),"all")
            for i in range(pages(self.p)):self.action.addItem(self.ui_page(i),f"menu:{i+1}")
            for i,p in enumerate(self.p["episodes"],1):self.action.addItem(Path(p).name,f"episode:{i}")
            self.action.setCurrentIndex(self.action.findData(b["action"]))
        self.loading=False
        if hasattr(self,"info_pill"):self.update_info()
    def switch(self,i):
        if self.loading or i<0:return
        self.page=i;self.selected=0;self.props();self.canvas.update()
    def toggle_preview(self):
        self.preview=not self.preview;self.preview_btn.setChecked(self.preview);self.canvas.setFocus();self.update_info();self.statusBar().showMessage(T("Remote preview ON") if self.preview else T("Edit mode"),3000)
    def activate(self):
        b=self.current()
        if not b:return
        self.play_button_sound("press")
        a=b["action"]
        if a.startswith("menu:"):self.pagebox.setCurrentIndex(int(a[5:])-1)
        elif a.startswith("episode:") or a=="all":self.statusBar().showMessage(T("Playback action")+": "+a,3000)
    def add_episodes(self):
        p,_=QFileDialog.getOpenFileNames(self,T("Add episodes"),"","Video (*.mp4 *.mkv *.avi *.mov *.mpeg *.mpg *.vob *.webm *.ts);;All files (*)")
        if p:self.set_episodes(self.p["episodes"]+p)
    def set_episodes(self,new):
        """Change the episode list while keeping edits on the main and custom menus."""
        old=list(self.p["episodes"]);old_n=epages(self.p);self.p["episodes"]=list(dict.fromkeys(new))[:99];new_n=epages(self.p)
        def page_map(i):return i if i==0 else min(i,new_n) if i<=old_n else i-old_n+new_n
        def ep_map(k):
            path=old[k-1] if 0<k<=len(old) else None
            return self.p["episodes"].index(path)+1 if path in self.p["episodes"] else None
        remap_layouts(self.p,page_map,ep_map,old_n=old_n)
        self.page=0 if self.page<=old_n else page_map(self.page);self.selected=0;self.sync()
    def update_rename_episode(self):
        self.rename_ep_btn.setEnabled(len(self.list.selectedItems())==1)
    def rename_episode(self,row=None):
        if row is None:
            selected=self.list.selectedIndexes()
            if len(selected)!=1:return
            row=selected[0].row()
        if not 0<=row<len(self.p["episodes"]):return
        path=self.p["episodes"][row]
        old=self.p.get("episode_names",{}).get(path) or Path(path).stem
        name,ok=QInputDialog.getText(self,T("Rename episode"),T("Episode display name (empty restores filename)"),text=old)
        if ok:self.set_episode_name(row,name)
    def set_episode_name(self,row,name):
        if not 0<=row<len(self.p["episodes"]):return
        path=self.p["episodes"][row];name=" ".join(str(name).split())
        names=self.p.setdefault("episode_names",{})
        if name:names[path]=name
        else:names.pop(path,None)
        action=f"episode:{row+1}"
        for i in range(pages(self.p)):
            for b in buttons(self.p,i):
                if b.get("action")==action:b["label"]=ep_label(self.p,row+1)
        self.sync();self.list.setCurrentRow(row)
    def reset_episodes(self):self.set_episodes(self.p["episodes"])
    def remove_episode(self):
        rows=sorted({i.row() for i in self.list.selectedIndexes()} or ({self.list.currentRow()}-{-1}))
        if rows:self.set_episodes([x for n,x in enumerate(self.p["episodes"]) if n not in rows])
    def move_episode(self,d):
        i=self.list.currentRow();j=i+d
        if i>=0 and 0<=j<len(self.p["episodes"]):
            a=list(self.p["episodes"]);a[i],a[j]=a[j],a[i];self.set_episodes(a);self.list.setCurrentRow(j)
    def add_page(self):
        name,ok=QInputDialog.getText(self,T("Custom menu"),T("Menu name"))
        if not(ok and name):return
        self.p["custom"].append(name);target=pages(self.p)-1
        main=self.p["layouts"].get("0")
        if main is not None and len(main)<36:
            # link the new menu from the main menu without wiping its edits
            free=[y for y in (475,410,345,280,215,150) if not any(b["y"]<y+45 and y<b["y"]+b["h"] and b["x"]<260+20 for b in main)]
            main.append(button(name,20,free[0] if free else 20,240,45,f"menu:{target+1}"))
        self.page=target;self.selected=0;self.sync()
    def delete_page(self):
        n=1+epages(self.p)
        if self.page<n:
            QMessageBox.information(self,T("Delete menu"),T("Only custom menus can be deleted."));return
        if QMessageBox.question(self,T("Delete menu"),T("Delete this custom menu? Buttons that opened it will go to the main menu."))!=QMessageBox.StandardButton.Yes:return
        d=self.page;self.p["custom"].pop(d-n)
        for key,layout in list(self.p["layouts"].items()):
            if key!=str(d):self.p["layouts"][key]=[b for b in layout if b["action"]!=f"menu:{d+1}" or key not in ("0",)]
        remap_layouts(self.p,lambda i:None if i==d else i if i<d else i-1,keep_episode_pages=True)
        self.page=0;self.selected=0;self.sync()
    def reset_page(self):self.p["layouts"].pop(str(self.page),None);self.selected=0;self.props();self.canvas.update()
    def add_button(self):
        if len(self.bs())>=36:return
        self.bs().append(button("New button",350,150,250,55,"menu:1"));self.selected=len(self.bs())-1;self.props();self.canvas.update()
    def delete_button(self):
        if self.current() is not None:self.bs().pop(self.selected);self.selected=max(0,self.selected-1);self.props();self.canvas.update()
    def button_image(self):
        p,_=QFileDialog.getOpenFileName(self,T("Button PNG"),"","Images (*.png *.jpg *.jpeg *.webp)")
        if p:self.edit("image",p)
    def new(self):
        self.p=fresh();self.p.update(format=prefs().value("format","ntsc",type=str),fullTrack=flag("fullTrack"),videoAudio=flag("videoAudio"));self.page=0;self.selected=0;self.media("motion","");self.media("music","");self.sync()
    def open(self):
        path,_=QFileDialog.getOpenFileName(self,T("Open project"),"","Project (*.json)")
        if path:
            try:
                p=fresh();p.update(json.loads(Path(path).read_text(encoding="utf-8")))
                missing=[x for x in p["episodes"]+[p[k] for k in ("background","motion","music","intro")] if x and not Path(x).is_file()]
                for k in ("background","motion","music","intro"):
                    if p[k] in missing:p[k]=""
                self.p=p;self.page=0;self.selected=0;self.sync();self.media("motion",p["motion"]);self.media("music",p["music"])
                if missing:QMessageBox.warning(self,T("Open project"),T("These files were not found:")+"\n\n"+"\n".join(missing[:15])+("\n…" if len(missing)>15 else ""))
            except Exception as e:QMessageBox.warning(self,T("Open"),str(e))
    def save(self):
        path,_=QFileDialog.getSaveFileName(self,T("Save project"),"USBMenuStudio.project.json","Project (*.json)")
        if path:Path(path).write_text(json.dumps(self.p,ensure_ascii=False,indent=2),encoding="utf-8")
    def render(self,i,transparent=False):
        im=QImage(960,540,QImage.Format.Format_ARGB32);im.fill(Qt.GlobalColor.transparent);q=QPainter(im);draw(q,self.p,i,-1,self.canvas.frame,transparent);q.end();return im
    def save_png(self):
        p,_=QFileDialog.getSaveFileName(self,T("Save menu"),"menu.png","PNG (*.png)")
        if p:self.render(self.page).save(p)
    def library(self):
        d=QDialog(self);d.setWindowTitle(T("Templates & assets"));d.resize(900,640);l=QVBoxLayout(d);l.setContentsMargins(14,14,14,14);tabs=QTabWidget();l.addWidget(tabs)
        scroll=QScrollArea();scroll.setWidgetResizable(True);w=QWidget();g=QGridLayout(w);scroll.setWidget(w);tabs.addTab(scroll,T("100 templates"))
        from PySide6.QtGui import QPixmap,QIcon
        from PySide6.QtCore import QSize
        for i,t in enumerate(THEMES):
            p=fresh();p.update(template=i,bg=t[1],accent=t[2],style=t[3]);im=QImage(960,540,QImage.Format.Format_ARGB32);im.fill(Qt.GlobalColor.transparent);q=QPainter(im);draw(q,p,0);q.end()
            b=QPushButton(T(t[0]));b.setIcon(QIcon(QPixmap.fromImage(im)));b.setIconSize(QSize(220,124));b.clicked.connect(lambda _,j=i:(self.apply_theme(j),d.accept()));g.addWidget(b,i//3,i%3)
        for title,kind,glob in [(T("Motion backgrounds"),"motion","*.mp4"),("Music","music","*.mp3"),(T("Backgrounds"),"background","*.png")]:
            w=QWidget();v=QVBoxLayout(w);tabs.addTab(w,T(title))
            for p in sorted((ROOT/"assets").glob(glob)):
                b=QPushButton(p.stem);b.clicked.connect(lambda _,k=kind,p=str(p):(self.media(k,p),d.accept()));v.addWidget(b)
            v.addStretch()
        scroll=QScrollArea();scroll.setWidgetResizable(True);w=QWidget();g=QGridLayout(w);scroll.setWidget(w);tabs.addTab(scroll,T("200 button presets"))
        for j,(st,sh,accent) in enumerate(V4.button_presets(STYLES,SH.SHAPES)):
            b=QPushButton(T(st)+" / "+T(SH.NAMES[sh])+(" +" if accent else ""));b.setIcon(shape_icon(sh,accent or "#8fb0ff"));b.setIconSize(QSize(48,24));b.clicked.connect(lambda _,s=st,h=sh,c=accent:(self.apply_preset(s,h,c),d.accept()));g.addWidget(b,j//4,j%4)
        d.exec()
    def apply_preset(self,style,shape,accent):
        self.p.update(style=style,shape=shape)
        if accent:self.p["accent"]=accent
        self.sync()
    def online(self):
        q,ok=QInputDialog.getText(self,T("Find online assets"),T("Search images or backgrounds (opens optional web search)"))
        if ok and q:QDesktopServices.openUrl(QUrl("https://www.google.com/search?tbm=isch&q="+urllib.parse.quote(q)))
    def import_url(self):
        url,ok=QInputDialog.getText(self,T("Import media"),T("Direct HTTPS media URL (not a webpage)"))
        if not ok or not url:return
        from urllib.request import urlopen, Request
        from urllib.parse import urlsplit
        import hashlib
        p=urlsplit(url)
        ext=Path(p.path).suffix.lower()
        allowed={".png":"background",".jpg":"background",".jpeg":"background",".webp":"background",".gif":"motion",".mp4":"motion",".webm":"motion",".mov":"motion",".mp3":"music",".wav":"music",".m4a":"music",".ogg":"music"}
        if p.scheme!="https" or not p.netloc or ext not in allowed:
            QMessageBox.warning(self,T("Import"),T("Use an HTTPS link to a supported media file."));return
        choices={"background":["background","button"],"motion":["motion","intro"],"music":["music"]}[allowed[ext]]
        kind,ok=QInputDialog.getItem(self,T("Use media as"),T("Asset type"),choices,0,False)
        if not ok:return
        root=Path.home()/".usb-menu-studio"/"imports";root.mkdir(parents=True,exist_ok=True)
        dest=root/(hashlib.sha256(url.encode()).hexdigest()[:24]+ext);part=dest.with_suffix(ext+".part")
        try:
            with urlopen(Request(url,headers={"User-Agent":"USBMenuStudio/3"}),timeout=15) as res,part.open("wb") as f:
                if urlsplit(res.geturl()).scheme!="https":raise ValueError("HTTPS redirect required")
                if res.headers.get_content_type() in ("text/html","application/json"):raise ValueError("Link is not a media file")
                total=0
                while True:
                    chunk=res.read(1024*1024)
                    if not chunk:break
                    total+=len(chunk)
                    if total>100*1024*1024:raise ValueError("File exceeds 100 MB")
                    f.write(chunk)
            part.replace(dest)
            if kind=="button":self.edit("image",str(dest))
            else:self.media(kind,str(dest))
        except Exception as e:
            part.unlink(missing_ok=True);QMessageBox.warning(self,T("Import failed"),str(e))
    def choose_folder(self,field):
        p=QFileDialog.getExistingDirectory(self,T("Choose folder"))
        if p:field.setText(p)
    def check_tools(self):
        _,notes=check_all(self.tools.text());self.log.setPlainText("\n".join(notes));self.save_diagnostics()
    def save_diagnostics(self):
        try:
            root=Path.home()/".usb-menu-studio";root.mkdir(parents=True,exist_ok=True)
            (root/"export-log.txt").write_text(self.log.toPlainText(),encoding="utf-8")
        except OSError:pass
    def configure_tmdb(self):
        value,ok=QInputDialog.getText(self,"TMDB",T("Enter TMDB API Read Access Token (saved on this PC only)"),QLineEdit.EchoMode.Password)
        if not ok:return
        token=value.strip()
        if not token:
            if QMessageBox.question(self,"TMDB",T("Remove saved TMDB key?"))==QMessageBox.StandardButton.Yes:
                try:CREDS.save("")
                except Exception:QMessageBox.warning(self,"TMDB",T("Could not save or remove local key."))
            return
        try:
            with META.busy(self):valid=META.validate_token(token)
            if not valid:raise RuntimeError("TMDB validation failed")
            CREDS.save(token)
            QMessageBox.information(self,"TMDB",T("TMDB connected. Key saved on this PC."))
        except Exception as e:QMessageBox.warning(self,"TMDB",str(e))
    def fetch_metadata(self):
        if not self.p["episodes"]:
            QMessageBox.warning(self,T("Episodes"),T("Add videos first."));return
        try:token=CREDS.effective()
        except Exception:
            token="";QMessageBox.warning(self,"TMDB",T("Could not read local key. Please enter it again."))
        if not token:
            self.configure_tmdb()
            try:token=CREDS.effective()
            except Exception:token=""
        if not token:return
        query,ok=QInputDialog.getText(self,"TMDB",T("Series name"),text=self.p["title"])
        if not ok or not query.strip():return
        try:
            with META.busy(self):shows=META.search(token.strip(),query.strip(),lang())
            if not shows:QMessageBox.information(self,"TMDB",T("No results"));return
            labels=[f"{x.get('name','')} ({x.get('first_air_date','')[:4]}) — {x['id']}" for x in shows]
            choice,ok=QInputDialog.getItem(self,"TMDB",T("Choose series"),labels,0,False)
            if not ok:return
            season,ok=QInputDialog.getInt(self,"TMDB",T("Season number"),1,0,999)
            if not ok:return
            first,ok=QInputDialog.getInt(self,"TMDB",T("First episode number (current file order)"),1,1,9999)
            if not ok:return
            if QMessageBox.question(self,"TMDB",T("Match files in their current order? Existing episode names and images will be replaced where available."))!=QMessageBox.StandardButton.Yes:return
            with META.busy(self):data=META.season(token.strip(),shows[labels.index(choice)]["id"],season,lang())
            self.p["tmdb_poster"]=shows[labels.index(choice)].get("poster_path") or "";self.p["tmdb_poster_title"]=self.p["title"]
            root=Path.home()/".usb-menu-studio"/"tmdb";root.mkdir(parents=True,exist_ok=True)
            names=self.p.setdefault("episode_names",{});thumbs=self.p["thumbs"];count=0;image_count=0;failures=0
            progress=QProgressDialog(T("Fetching episode images…"),T("Cancel"),0,len(self.p["episodes"]),self);progress.setWindowModality(Qt.WindowModality.ApplicationModal);progress.setMinimumDuration(0)
            for n,path in enumerate(self.p["episodes"]):
                progress.setValue(n);QApplication.processEvents()
                if progress.wasCanceled():break
                ep=data.get(first+n)
                if not ep:continue
                if ep.get("name"):names[path]=ep["name"];count+=1
                if ep.get("still_path"):
                    try:
                        dest=META.still(ep["still_path"],root);thumbs[path]=str(dest);image_count+=1
                    except Exception:failures+=1
                for i in range(1,1+epages(self.p)):
                    for b in buttons(self.p,i):
                        if b.get("action")==f"episode:{n+1}":
                            if path in names:b["label"]=ep_label(self.p,n+1)
                            if path in thumbs and (not b.get("image") or is_episode_thumbnail(self.p,b) or b.get("image_mode")=="thumbnail"):
                                b["image"]=thumbs[path];b["image_mode"]="thumbnail"
            progress.close();self.sync();QMessageBox.information(self,"TMDB",f"{T('Episode names')}: {count} / {T('Images')}: {image_count} / {T('Image errors')}: {failures}\nThis product uses the TMDB API but is not endorsed or certified by TMDB.")
        except Exception as e:QMessageBox.warning(self,"TMDB",str(e))
    def thumbnails(self):
        ff=tool("ffmpeg",self.tools.text())
        if not ff:QMessageBox.warning(self,T("Thumbnails"),T("FFmpeg not found"));return
        root=Path.home()/".usb-menu-studio"/"thumbs";root.mkdir(parents=True,exist_ok=True)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for n,path in enumerate(self.p["episodes"],1):
                self.statusBar().showMessage(f"{T('Thumbnails')} {n}/{len(self.p['episodes'])}");QApplication.processEvents()
                dest=root/(hashlib.sha256(path.encode()).hexdigest()[:20]+".jpg")
                try:seconds=probe(ff,path)[0]
                except Exception:seconds=0
                for at in ([max(1,seconds*0.15)] if seconds>10 else [])+[1,0]:
                    try:run([ff,"-y","-loglevel","error","-ss",f"{at:.1f}","-i",path,"-frames:v","1","-vf","scale=320:-2",str(dest)])
                    except Exception:continue
                    if dest.is_file():self.p["thumbs"][path]=str(dest);break
        finally:QApplication.restoreOverrideCursor();self.statusBar().clearMessage()
        for i in range(1,1+max(1,math.ceil(len(self.p["episodes"])/8))):
            for b in buttons(self.p,i):
                if b["action"].startswith("episode:"):
                    path=self.p["episodes"][int(b["action"][8:])-1]
                    if not b.get("image") or is_episode_thumbnail(self.p,b) or b.get("image_mode")=="thumbnail":
                        b["image"]=self.p["thumbs"].get(path,"");b["image_mode"]="thumbnail"
        self.canvas.update()
    def start_export(self):
        if self.worker and self.worker.isRunning():return
        mode=self.target.currentData();prefs().setValue("target",mode)
        if not self.p["episodes"]:QMessageBox.warning(self,T("Export"),T("Choose USB folder and add videos."));return
        if mode in ("usb","both","hd") and not self.out.text():QMessageBox.warning(self,T("Export"),T("Choose USB folder and add videos."));return
        if mode in ("iso","both") and not self.iso.text().strip():
            self.choose_iso()
            if not self.iso.text().strip():return
        bad=[self.ui_page(i) for i in range(pages(self.p)) if problems(self.p,i)]
        if bad:
            QMessageBox.warning(self,T("Export"),T("Some buttons overlap or leave the screen (red dashed outline). Fix them on:")+"\n\n"+"\n".join(bad))
            self.pagebox.setCurrentIndex([self.ui_page(i) for i in range(pages(self.p))].index(bad[0]));return
        missing=[x for x in self.p["episodes"] if not Path(x).is_file()]
        if missing:QMessageBox.warning(self,T("Export"),T("These files were not found:")+"\n\n"+"\n".join(missing[:15]));return
        if mode=="hd":
            try:HD.folder_name(self.p)
            except ValueError as e:QMessageBox.warning(self,T("Export"),str(e));return
        self.p["workdir"]=prefs().value("workdir","",type=str)
        tmp=tempfile.TemporaryDirectory();screens=[]
        for i in range(pages(self.p)):
            p=str(Path(tmp.name)/f"menu{i}.png")
            if not self.render(i,True).save(p):tmp.cleanup();QMessageBox.warning(self,T("Export"),"Could not render menu");return
            bs=copy.deepcopy(buttons(self.p,i))
            for b in bs:
                b["outline"]=[[round(x,2),round(y,2)] for x,y in focus_points(self.p,b,rect(b))]
                b["shape"]=shape_of(self.p,b);b["radius"]=SH.style_radius(b.get("style") or self.p["style"],b["h"])
            screens.append(dict(png=p,buttons=bs))
        if mode=="hd":
            from engine import CANCEL
            CANCEL.clear()
            cover=Path(tmp.name)/"cover.png"
            custom=self.p.get("hd_cover","")
            img=QImage(custom) if custom else self.render(0,False)
            if img.isNull():
                tmp.cleanup();QMessageBox.warning(self,T("Export"),T("Invalid cover image"));return
            img=img.scaled(900,1200,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
            if not img.save(str(cover),"PNG"):
                tmp.cleanup();QMessageBox.warning(self,T("Export"),T("Invalid cover image"));return
        else:cover=None
        self.log.clear();self.build.setEnabled(False);self.build.setVisible(False);self.cancel_btn.setVisible(True);self.cancel_btn.setEnabled(True);self.progress.setRange(0,0);self.status_pill.setText(T("Exporting…"));self.worker=Worker(copy.deepcopy(self.p),screens,self.out.text() if mode in ("usb","both","hd") else "",self.tools.text(),self.replace.isChecked(),tmp,self.iso.text().strip() if mode in ("iso","both") else None,hd=(mode=="hd"),cover=cover)
        self.worker.log.connect(self.log.appendPlainText);self.worker.step.connect(self.on_step);self.worker.done.connect(self.finished);self.worker.start()
    def on_step(self,a,b):
        self.progress.setRange(0,b);self.progress.setValue(a-1);self.status_pill.setText(f"{T('Exporting…')} {a}/{b}")
    def cancel(self):
        if self.worker and self.worker.isRunning():
            self.cancel_btn.setEnabled(False);self.status_pill.setText(T("Cancelling…"));cancel_export()
    def finished(self,e):
        self.build.setEnabled(True);self.build.setVisible(True);self.cancel_btn.setVisible(False)
        if e=="__cancelled__":
            self.progress.setRange(0,1);self.progress.setValue(0);self.status_pill.setText(T("Cancelled"));self.log.appendPlainText(T("Cancelled"));return
        self.progress.setRange(0,1);self.progress.setValue(0 if e else 1);self.status_pill.setText(T("Export failed") if e else T("Export complete"))
        if e:
            self.log.appendPlainText(e);self.save_diagnostics()
            box=QMessageBox(self);box.setIcon(QMessageBox.Icon.Warning);box.setWindowTitle(T("Export failed"));box.setText(e.splitlines()[0]+"\n"+ "\n".join(e.splitlines()[-5:])[:650]);box.setDetailedText(e);box.setInformativeText("Log: "+str(Path.home()/".usb-menu-studio"/"export-log.txt"));box.exec()
        else:
            self.save_diagnostics();iso=self.worker.iso
            if self.worker.hd:QMessageBox.information(self,T("Export complete"),T("USB HD created. Open this folder in the compatible TV player:")+"\n"+str(self.worker.destination));return
            if not iso:QMessageBox.information(self,T("Export complete"),T("VIDEO_TS created on USB."));return
            box=QMessageBox(self);box.setIcon(QMessageBox.Icon.Information);box.setWindowTitle(T("Export complete"))
            box.setText(T("DVD ISO image created:")+"\n"+iso+"\n\n"+T("Burn it to a blank DVD and the menu opens automatically when the disc is inserted."))
            burn=box.addButton(T("Burn to DVD…"),QMessageBox.ButtonRole.AcceptRole) if os.name=="nt" else None
            folder=box.addButton(T("Open folder"),QMessageBox.ButtonRole.ActionRole);box.addButton(QMessageBox.StandardButton.Close);box.exec()
            if burn is not None and box.clickedButton() is burn:self.burn(iso)
            elif box.clickedButton() is folder:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(iso).parent)))
    def burn(self,iso):
        """Windows' own disc image burner (isoburn.exe is part of Windows)."""
        exe=Path(os.environ.get("SystemRoot","C:/Windows"))/"System32"/"isoburn.exe"
        try:
            import subprocess;subprocess.Popen([str(exe),str(Path(iso))])
        except Exception as e:QMessageBox.warning(self,T("Burn to DVD…"),str(e))
    def target_changed(self,*_):
        mode=self.target.currentData()
        for w in self.usb_row+[self.usb_label]:w.setVisible(mode in ("usb","both","hd"))
        if hasattr(self,"hd_name"):
            self.hd_name.setVisible(mode=="hd");self.hd_name_label.setVisible(mode=="hd");self.hd_cover_label.setVisible(mode=="hd");self.hd_cover_panel.setVisible(mode=="hd")
        if hasattr(self,"replace"):
            self.replace.setVisible(mode in ("usb","both","hd"));self.replace.setText(T("Back up existing USB HD menu") if mode=="hd" else T("Back up existing VIDEO_TS"))
        if hasattr(self,"hd_hint"):self.hd_hint.setVisible(mode=="hd")
        if hasattr(self,"sub_burn"):
            self.sub_burn.setVisible(mode!="hd");self.dvd_audio_panel.setVisible(mode!="hd");self.sub_burn.setEnabled(mode!="hd");self.audio_lang.setEnabled(mode!="hd");self.sub_lang.setEnabled(mode!="hd" and self.sub_burn.isChecked())
        for w in self.iso_row+[self.iso_label]:w.setVisible(mode in ("iso","both"))
        caption=T({"usb":"CREATE DVD MENU ON USB","iso":"CREATE DVD ISO","both":"CREATE ON USB + ISO","hd":"CREATE USB HD"}[mode])
        if hasattr(self,"build"):self.build.setText(caption)
        if hasattr(self,"export_cta"):self.export_cta.setText(caption)
    def choose_iso(self):
        name=re.sub(r'[\\/:*?"<>|]+',"_",self.p.get("title") or "DVD").strip() or "DVD"
        p,_=QFileDialog.getSaveFileName(self,T("ISO file"),str(Path(self.iso.text()).parent/ (name+".iso")) if self.iso.text() else name+".iso","DVD ISO (*.iso)")
        if p:self.iso.setText(p if p.lower().endswith(".iso") else p+".iso")
    def closeEvent(self,e):
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self,T("Export"),T("An export is running. Cancel it and close?"))==QMessageBox.StandardButton.Yes:
                cancel_export();self.worker.wait(15000)
                if not self.worker.isRunning():e.accept();return
            e.ignore()
        else:e.accept()
if __name__=="__main__":
    a=QApplication(sys.argv);a.setStyle("Fusion");w=Studio();a.studio=w;w.show()
    if "--smoke-test" in sys.argv:
        try:
            assert len(THEMES)==100 and len(V4.button_presets(STYLES,SH.SHAPES))==200
            w.p["effect"]="glow";w.p["button_sound"]=True;w.sync();assert w.effect.currentData()=="glow"
            w.p["episode_names"]["a.mp4"]="Test title";assert META.natural_key("ep2.mp4")<META.natural_key("ep10.mp4")
            assert w.render(0).width()==960
            # Transparent export must not contain the automatic Episodes heading.
            heading_test=fresh();heading_test["motion"]="test.mp4";heading_test["episodes"]=["ep%d.mp4"%i for i in range(9)]
            heading_test["layouts"]={"1":[],"2":[],"0":[]}
            for page_index in (1,2):
                heading_image=QImage(960,540,QImage.Format.Format_ARGB32);heading_image.fill(Qt.GlobalColor.transparent)
                heading_painter=QPainter(heading_image);draw(heading_painter,heading_test,page_index,exporting=True);heading_painter.end()
                assert all(heading_image.pixelColor(x,y).alpha()==0 for y in range(24,96) for x in range(65,895)), "Automatic episode heading must not render"
            assert page_name(heading_test,1)=="Episodes 1"
            b=w.current();old_rect=rect(b);_,_,base_text=button_text_layout(w.p,b)
            w.edit("text_size",42);w.edit("text_x",19);w.edit("text_y",-8)
            _,font,offset_rect=button_text_layout(w.p,b)
            assert font.pointSize()==42 and offset_rect==base_text.translated(19,-8) and rect(b)==old_rect
            w.props();assert w.text_size.value()==42 and w.text_x.value()==19 and w.text_y.value()==-8
            w.reset_button_text();assert w.text_size.value()==0 and w.text_x.value()==0 and w.text_y.value()==0
            with tempfile.TemporaryDirectory() as td:
                art=QImage(380,66,QImage.Format.Format_ARGB32);art.fill(QColor("#f88020"));art.setPixelColor(0,0,Qt.GlobalColor.transparent)
                png=str(Path(td)/"button.png");assert art.save(png)
                test=fresh();b=button("",72,390,380,66,"all");b["image"]=png;test["layouts"]={"0":[b]}
                rendered=QImage(960,540,QImage.Format.Format_ARGB32);rendered.fill(Qt.GlobalColor.transparent)
                painter=QPainter(rendered);draw(painter,test,0,exporting=True);painter.end()
                assert rendered.pixelColor(260,450).name()=="#f88020", "Custom button bottom was darkened"
                assert rendered.pixelColor(260,400).name()=="#f88020"
                test["episodes"]=["episode.mkv"];test["thumbs"]={"episode.mkv":png};b["action"]="episode:1"
                assert is_episode_thumbnail(test,b)
                b["image_mode"]="artwork";assert not is_episode_thumbnail(test,b)
                art.fill(Qt.GlobalColor.transparent);ap=QPainter(art);ap.setPen(Qt.PenStyle.NoPen);ap.setBrush(QColor("#f88020"));ap.drawEllipse(QRectF(0,0,380,66));ap.end();assert art.save(png)
                b["w"]=200;b["h"]=100
                outline=focus_points(test,b,rect(b))
                assert len(outline)>4 and (72,390) not in outline
                assert max(x for x,y in outline)-min(x for x,y in outline)>190
                assert max(y for x,y in outline)-min(y for x,y in outline)>90
                scaled=QImage(200,100,QImage.Format.Format_ARGB32);scaled.fill(Qt.GlobalColor.transparent);ap=QPainter(scaled);draw_artwork(ap,art,QRectF(0,0,200,100));ap.end()
                assert scaled.pixelColor(100,5).alpha()>96 and scaled.pixelColor(100,95).alpha()>96
            w.target.setCurrentIndex(w.target.findData("hd"));assert w.build.text()==T("CREATE USB HD")
            w.export_tabs.setCurrentIndex(1)
            w.p["hd_cover"]="a"*150+".jpg";w.refresh_hd_cover();a.processEvents()
            assert w.hd_cover_panel.minimumSizeHint().width()<=280, w.hd_cover_panel.minimumSizeHint().width()
            assert w.hd_cover_text.sizePolicy().horizontalPolicy()==QSizePolicy.Policy.Ignored
            assert w.sub_burn.isHidden() and w.dvd_audio_panel.isHidden()
            w.reset_hd_cover();w.target.setCurrentIndex(w.target.findData("usb"));assert not w.sub_burn.isHidden()
            w.target.setCurrentIndex(w.target.findData("hd"));assert w.findChildren(QTabWidget)
            w.toggle_preview();assert w.preview and w.preview_btn.isChecked();w.toggle_preview()
            # edits survive episode changes; inspector cannot push a button off-canvas; overlaps are detected
            w.set_episodes(["a.mp4"]);w.bs()[0]["label"]="EDIT";w.set_episodes(["a.mp4","b.mp4"]);assert w.bs()[0]["label"]=="EDIT"
            before=copy.deepcopy(buttons(w.p,1)[0])
            w.set_episode_name(0,"الحلقة الأولى")
            assert w.p["episodes"][0]=="a.mp4" and w.p["episode_names"]["a.mp4"]=="الحلقة الأولى"
            assert buttons(w.p,1)[0]["label"]=="01  الحلقة الأولى"
            assert all(buttons(w.p,1)[0][k]==before[k] for k in ("x","y","w","h","action","image"))
            w.set_episode_name(0,"");assert "a.mp4" not in w.p["episode_names"]
            w.selected=0;w.edit("x",950);b=w.current();assert b["x"]+b["w"]<=960
            w.bs()[1].update(x=b["x"],y=b["y"]);assert problems(w.p,0)
            w.p["custom"]=list("ABCD");w.p["layouts"]={};assert len([x for x in buttons(w.p,0) if x["action"].startswith("menu:")])==5
            assert w.audio.loops()==QMediaPlayer.Loops.Infinite if flag("repeat") else w.audio.loops()==1
            # the bundled Qt media backend must decode music (catches a broken packaged build)
            song=next(iter(sorted((ROOT/"assets").glob("*.mp3"))),None)
            if song:
                from PySide6.QtCore import QEventLoop,QTimer as _T
                ok=(QMediaPlayer.MediaStatus.LoadedMedia,QMediaPlayer.MediaStatus.BufferedMedia)
                w.media("music",str(song));loop=QEventLoop();_T.singleShot(8000,loop.quit)
                w.audio.mediaStatusChanged.connect(lambda st:loop.quit() if st in ok+(QMediaPlayer.MediaStatus.InvalidMedia,) else None)
                if w.audio.mediaStatus() not in ok:loop.exec()
                assert w.audio.duration()>0 and w.audio.error()==QMediaPlayer.Error.NoError,(w.audio.mediaStatus(),w.audio.errorString())
                print("music backend OK",song.name,w.audio.duration())
        except Exception:
            import traceback;traceback.print_exc();sys.exit(1)
        sys.exit(0)
    sys.exit(a.exec())
