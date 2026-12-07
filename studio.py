import sys, os, json, copy, math, tempfile, webbrowser, urllib.parse
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QUrl, QThread, Signal, QBuffer, QIODevice
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QImage, QLinearGradient, QRadialGradient, QAction, QDesktopServices
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
from engine import ROOT, tool, export, run, check_all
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
ICONS=["","▶","▣","★","◆","●","⚙","⌂","◀","»","♫","✦","☰","➜","■","✚"]
def button(label,x,y,w,h,action,icon=""):
    return dict(label=label,x=x,y=y,w=w,h=h,action=action,icon=icon,style="",image="")
def fresh():
    return dict(title="DRAGON BALL Z",template=0,bg="#1b1227",accent="#ff903a",text="#fff4dc",style="comic",
        font="Segoe UI",fontSize=28,shadow=True,highlight="#ffd62d",pressed="#ff641e",background="",motion="",music="",intro="",
        duration=30,format="ntsc",episodes=[],custom=[],layouts={},thumbs={})
def pages(p):return 1+max(1,math.ceil(len(p["episodes"])/8))+len(p["custom"])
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
        for j,name in enumerate(p["custom"][:3]):
            bs.append(button(name,70+j*280,475,260,45,f"menu:{n+2+j}"))
        return bs
    if i>n:return [button("Main menu",60,460,230,55,"menu:1","⌂")]
    bs=[]
    for j,path in enumerate(p["episodes"][(i-1)*8:i*8]):
        k=(i-1)*8+j+1
        b=button(f"{k:02d}  {Path(path).stem[:19]}",40+(j%4)*225,110+(j//4)*155,205,130,f"episode:{k}")
        b["image"]=p["thumbs"].get(path,"");bs.append(b)
    bs.append(button("Main menu",40,460,220,50,"menu:1","⌂"))
    if i>1:bs.append(button("Previous",300,460,170,50,f"menu:{i}","◀"))
    if i<n:bs.append(button("Next",740,460,170,50,f"menu:{i+2}","»"))
    return bs
def buttons(p,i):
    return p["layouts"].setdefault(str(i),defaults(p,i))
def color(s):return QColor(s)
def rect(b):return QRectF(b["x"],b["y"],b["w"],b["h"])
def draw_cover(q,im,r):
    if im.isNull():return
    w,h=im.width(),im.height();scale=max(r.width()/w,r.height()/h)
    sw,sh=r.width()/scale,r.height()/scale
    q.drawImage(r,im,QRectF((w-sw)/2,(h-sh)/2,sw,sh))
def draw(q,p,i,selected=-1,frame=None,exporting=False):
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
    q.setPen(color(p["text"]));q.setFont(QFont(p["font"],36,QFont.Weight.Bold))
    q.drawText(QRectF(65,24,830,72),Qt.AlignmentFlag.AlignVCenter,p["title"] if i==0 else page_name(p,i))
    for j,b in enumerate(buttons(p,i)):
        r=rect(b);st=b.get("style") or p["style"];a=color(p["accent"]);fg=color(p["text"])
        q.setPen(Qt.PenStyle.NoPen)
        if b.get("image"):
            draw_cover(q,QImage(b["image"]),r);q.fillRect(QRectF(r.x(),r.bottom()-38,r.width(),38),QColor(0,0,0,175))
        elif st not in ("text","minimal"):
            g=QLinearGradient(r.topLeft(),r.bottomLeft())
            if st in ("solid","comic","retro"):g.setColorAt(0,a.lighter(110));g.setColorAt(1,a.darker(110));fg=QColor("#141820")
            elif st in ("gold","metal"):g.setColorAt(0,a.lighter(150));g.setColorAt(.45,a.darker(200));g.setColorAt(1,a);q.setPen(QPen(a.lighter(135),2))
            else:
                g.setColorAt(0,QColor(29,42,65,220));g.setColorAt(1,QColor(9,15,24,210));q.setPen(QPen(a,3 if st=="neon" else 1))
            q.setBrush(g);radius=r.height()/2 if st=="pill" else 2 if st in ("comic","retro") else 10
            q.drawRoundedRect(r,radius,radius)
        elif st=="minimal":
            q.setPen(QPen(a,3));q.drawLine(r.bottomLeft(),r.bottomRight())
        text=(b.get("icon","")+" "+b["label"]).strip()
        size=min(p["fontSize"],max(12,int(r.width()/max(1,len(text))*1.05)))
        q.setFont(QFont(p["font"],size,QFont.Weight.Bold));tr=QRectF(r.x()+4,r.bottom()-38,r.width()-8,38) if b.get("image") else r
        if p["shadow"]:
            q.setPen(QColor(0,0,0,150));q.drawText(tr.translated(2,2),Qt.AlignmentFlag.AlignCenter,text)
        q.setPen(fg);q.drawText(tr,Qt.AlignmentFlag.AlignCenter,text)
        if j==selected and not exporting:
            q.setBrush(Qt.BrushStyle.NoBrush);q.setPen(QPen(color(p["highlight"]),4));q.drawRect(r)
class Canvas(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.frame=None;self.drag=None;self.setMinimumSize(280,158);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    def geometry_scale(self):
        s=min(self.width()/960,self.height()/540);return s,(self.width()-960*s)/2,(self.height()-540*s)/2
    def paintEvent(self,e):
        q=QPainter(self);q.fillRect(self.rect(),QColor("#080d16"));s,x,y=self.geometry_scale();q.translate(x,y);q.scale(s,s)
        q.setClipRect(QRectF(0,0,960,540));draw(q,self.owner.p,self.owner.page,self.owner.selected,self.frame)
    def point(self,e):
        s,x,y=self.geometry_scale();return ((e.position().x()-x)/s,(e.position().y()-y)/s)
    def mousePressEvent(self,e):
        self.setFocus();x,y=self.point(e)
        for j,b in reversed(list(enumerate(self.owner.bs()))):
            if b["x"]<=x<=b["x"]+b["w"] and b["y"]<=y<=b["y"]+b["h"]:
                self.owner.selected=j;self.owner.props();self.update()
                if self.owner.preview:self.owner.activate();return
                self.drag=(x-b["x"],y-b["y"]);return
    def mouseMoveEvent(self,e):
        if self.drag is None:return
        b=self.owner.current()
        if b:
            x,y=self.point(e);b["x"]=int(max(0,min(960-b["w"],x-self.drag[0])));b["y"]=int(max(0,min(540-b["h"],y-self.drag[1])));self.owner.props();self.update()
    def mouseReleaseEvent(self,e):self.drag=None
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key.Key_Left,Qt.Key.Key_Up,Qt.Key.Key_Right,Qt.Key.Key_Down):
            n=len(self.owner.bs())
            if n:self.owner.selected=(self.owner.selected+(1 if e.key() in (Qt.Key.Key_Right,Qt.Key.Key_Down) else -1))%n;self.owner.props();self.update()
        elif e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):self.owner.activate()
        else:super().keyPressEvent(e)
class Worker(QThread):
    log=Signal(str);done=Signal(str)
    def __init__(self,p,s,out,custom,replace,tmp):
        super().__init__();self.args=(p,s,out,custom,replace);self.tmp=tmp
    def run(self):
        try:export(*self.args,log=self.log.emit);self.done.emit("")
        except Exception as e:self.done.emit(str(e))
        finally:self.tmp.cleanup()
class Studio(QMainWindow):
    def __init__(self):
        super().__init__();self.p=fresh();self.page=0;self.selected=0;self.preview=False;self.loading=False;self.worker=None
        self.setWindowTitle("USB MENU STUDIO PRO 3.3  •  CRUYFFORD");self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang()=="ar" else Qt.LayoutDirection.LeftToRight);self.resize(1440,850);self.setMinimumSize(950,600)
        self.setStyleSheet("QWidget{background:#111720;color:#e6edf7;font:13px 'Segoe UI'} QMainWindow{background:#0b1018} QGroupBox{border:1px solid #293748;border-radius:12px;margin-top:16px;padding:12px;background:#151e2b} QGroupBox::title{subcontrol-origin:margin;subcontrol-position:top left;left:12px;color:#a9bbd5;padding:0 5px;background:#151e2b} QPushButton,QToolButton{background:#243247;border:1px solid #36485f;border-radius:8px;padding:8px 13px;min-height:20px;font-weight:600} QPushButton:hover,QToolButton:hover{background:#344c70;border-color:#7199e8} QPushButton:pressed,QToolButton:pressed{background:#254479} QPushButton:disabled{color:#67758b;background:#202936} QComboBox,QLineEdit,QSpinBox,QListWidget,QPlainTextEdit{background:#0e1520;border:1px solid #35465c;border-radius:7px;padding:6px;min-height:23px;selection-background-color:#315fba} QComboBox QAbstractItemView{background:#182335;selection-background-color:#315fba;padding:4px} QTabWidget::pane{border:1px solid #293748;border-radius:10px;background:#151e2b;top:-1px} QTabBar::tab{background:#1a2432;color:#9fadc3;border:0;padding:10px 13px;margin:2px;border-radius:7px} QTabBar::tab:selected{background:#345ca7;color:white} QScrollArea{border:0;background:transparent} QScrollBar:vertical{background:#111720;width:9px;margin:0} QScrollBar::handle:vertical{background:#445672;border-radius:4px;min-height:24px} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0} QToolBar{spacing:8px;background:#151e2b;padding:9px;border-bottom:1px solid #293748} QMenuBar,QMenu{background:#151e2b;padding:5px} QMenu::item:selected,QMenuBar::item:selected{background:#345ca7;border-radius:4px} QLabel{background:transparent} QSplitter::handle{background:#293748;width:4px} QCheckBox{spacing:8px;padding:4px} QStatusBar{background:#151e2b;color:#9fadc3}")
        bar=self.addToolBar(T("Project"));bar.setMovable(False);bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        for label,items in [("Project",[("New",self.new),("Open project",self.open),("Save project",self.save),("Save menu PNG",self.save_png)]),("Asset library",[("Asset library",self.library),("Find online",self.online),("Import media URL",self.import_url)])]:
            btn=QToolButton();btn.setText(T(label)+"  ▾");btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup);menu=QMenu(btn)
            for name,fn in items:menu.addAction(T(name),fn)
            btn.setMenu(menu);bar.addWidget(btn)
        for label,fn in [("Preview remote",self.toggle_preview),("Settings",self.settings)]:
            btn=QPushButton(T(label));btn.clicked.connect(fn);bar.addWidget(btn)
        splitter=QSplitter();self.setCentralWidget(splitter)
        left=QTabWidget();right=QTabWidget();middle=QWidget();ml=QVBoxLayout(middle);ml.setContentsMargins(12,12,12,12);ml.setSpacing(12)
        def tab(parent,title):
            w=QWidget();layout=QVBoxLayout(w);layout.setContentsMargins(10,10,10,10);layout.setSpacing(10)
            sc=QScrollArea();sc.setWidgetResizable(True);sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);sc.setWidget(w)
            parent.addTab(sc,T(title));return layout
        ll=tab(left,"Design");media_layout=tab(left,"Media");episodes_layout=tab(left,"Episodes")
        rl=tab(right,"Buttons");build_layout=tab(right,"Export")
        left.setMinimumWidth(285);right.setMinimumWidth(285);left.setMaximumWidth(440);right.setMaximumWidth(440)
        splitter.addWidget(left);splitter.addWidget(middle);splitter.addWidget(right);splitter.setChildrenCollapsible(False);splitter.setSizes([320,810,320]);splitter.setStretchFactor(1,1)
        self.controls={}
        def group(title,layout):
            g=QGroupBox(title);f=QFormLayout(g);f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows);f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow);f.setVerticalSpacing(9);layout.addWidget(g);return f
        f=group(T("01 / MEDIA & THEME"),ll)
        self.title=QLineEdit();f.addRow(T("Disc title"),self.title);self.title.textChanged.connect(lambda v:self.setp("title",v))
        self.theme=QComboBox();self.theme.addItems([T(x[0]) for x in THEMES]);f.addRow(T("Template"),self.theme);self.theme.currentIndexChanged.connect(self.apply_theme)
        self.style=QComboBox();self.style.addItems([T(st) for st in STYLES]);f.addRow(T("Button style"),self.style);self.style.currentIndexChanged.connect(lambda i:self.setp("style",STYLES[i]) if i>=0 else None)
        self.font=QFontComboBox();f.addRow(T("Font"),self.font);self.font.currentFontChanged.connect(lambda v:self.setp("font",v.family()))
        self.size=QSpinBox();self.size.setRange(10,64);f.addRow(T("Font size"),self.size);self.size.valueChanged.connect(lambda v:self.setp("fontSize",v))
        self.shadow=QCheckBox(T("Text shadow"));f.addRow(self.shadow);self.shadow.toggled.connect(lambda v:self.setp("shadow",v))
        for key,label in [("bg",T("Background")),("accent",T("Accent")),("text",T("Text")),("highlight",T("Highlight")),("pressed",T("Pressed"))]:
            b=QPushButton();f.addRow(label,b);self.controls[key]=b;b.clicked.connect(lambda _,k=key:self.pick_color(k))
        ll.addStretch();f=group(T("Media"),media_layout)
        for key,label,pattern in [("background",T("Image"),"Images (*.png *.jpg *.jpeg *.webp)"),("motion",T("Motion MP4 / GIF"),"Video (*.mp4 *.gif *.mov *.mkv *.webm)"),("music",T("Menu music"),"Audio (*.mp3 *.wav *.aac *.m4a *.ogg)"),("intro",T("Intro video"),"Video (*.mp4 *.mkv *.mov)")]:
            line=QLineEdit();line.setReadOnly(True);line.setMinimumWidth(40);b=QPushButton("…");b.setFixedWidth(42);c=QPushButton("×");c.setFixedWidth(42);h=QHBoxLayout();h.addWidget(line);h.addWidget(b);h.addWidget(c);f.addRow(label,h);self.controls[key]=line
            b.clicked.connect(lambda _,k=key,pat=pattern:self.pick_media(k,pat));c.clicked.connect(lambda _,k=key:self.media(k,""))
        self.duration=QSpinBox();self.duration.setRange(5,600);f.addRow(T("Loop seconds"),self.duration);self.duration.valueChanged.connect(lambda v:self.setp("duration",v))
        self.format=QComboBox();self.format.addItems(["ntsc","pal"]);f.addRow(T("DVD format"),self.format);self.format.currentTextChanged.connect(lambda v:self.setp("format",v))
        music=QPushButton(T("Play / pause music"));f.addRow(music);music.clicked.connect(self.music_toggle)
        media_layout.addStretch();ep=group(T("02 / EPISODES"),episodes_layout);self.list=QListWidget();ep.addRow(self.list)
        for label,fn in [(T("Add videos"),self.add_episodes),(T("Remove selected"),self.remove_episode),(T("Move up"),lambda:self.move_episode(-1)),(T("Move down"),lambda:self.move_episode(1)),(T("Generate thumbnails"),self.thumbnails)]:
            b=QPushButton(label);b.clicked.connect(fn);ep.addRow(b)
        episodes_layout.addStretch()
        h=QHBoxLayout();ml.addLayout(h);self.pagebox=QComboBox();h.addWidget(self.pagebox,1);self.pagebox.currentIndexChanged.connect(self.switch)
        menu_button=QToolButton();menu_button.setText(T("Menu actions")+"  ▾");menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup);menu=QMenu(menu_button)
        for label,fn in [(T("+ Custom menu"),self.add_page),(T("Delete custom menu"),self.delete_page),(T("Reset layout"),self.reset_page)]:menu.addAction(label,fn)
        menu_button.setMenu(menu);h.addWidget(menu_button)
        self.canvas=Canvas(self);ml.addWidget(self.canvas,1)
        export_btn=QPushButton(T("CREATE DVD MENU ON USB"));export_btn.setStyleSheet("background:#365fc5;border:1px solid #7596ef;font-weight:bold;padding:12px");export_btn.clicked.connect(lambda:right.setCurrentIndex(1));ml.addWidget(export_btn)
        build=group(T("04 / BUILD TO USB"),build_layout)
        self.out=QLineEdit();b=QPushButton(T("Browse"));h=QHBoxLayout();h.addWidget(self.out);h.addWidget(b);build.addRow(T("USB folder"),h);b.clicked.connect(lambda:self.choose_folder(self.out))
        self.tools=QLineEdit();b=QPushButton(T("Browse"));c=QPushButton(T("Check"));h=QHBoxLayout();h.addWidget(self.tools);h.addWidget(b);h.addWidget(c);build.addRow(T("Tools folder"),h);b.clicked.connect(lambda:self.choose_folder(self.tools));c.clicked.connect(self.check_tools)
        self.replace=QCheckBox(T("Back up existing VIDEO_TS"));build.addRow(self.replace)
        self.build=QPushButton(T("CREATE DVD MENU ON USB"));self.build.setStyleSheet("background:#3366cc;font-weight:bold;padding:12px");self.build.clicked.connect(self.start_export);build.addRow(self.build)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(100);build.addRow(self.log);build_layout.addStretch()
        f=group(T("03 / BUTTON PROPERTIES"),rl)
        self.label=QLineEdit();f.addRow(T("Text"),self.label);self.label.textChanged.connect(lambda v:self.edit("label",v))
        for k,maxv in [("x",960),("y",540),("w",960),("h",540)]:
            s=QSpinBox();s.setRange(20 if k in ("w","h") else 0,maxv);f.addRow(k.upper(),s);self.controls[k]=s;s.valueChanged.connect(lambda v,key=k:self.edit(key,v))
        self.action=QComboBox();f.addRow(T("Action"),self.action);self.action.currentIndexChanged.connect(lambda _:self.edit("action",self.action.currentData()))
        self.icon=QComboBox();self.icon.addItems(ICONS);f.addRow(T("Icon"),self.icon);self.icon.currentTextChanged.connect(lambda v:self.edit("icon",v))
        self.override=QComboBox();self.override.addItems([""]+[T(st) for st in STYLES]);f.addRow(T("Design override"),self.override);self.override.currentIndexChanged.connect(lambda i:self.edit("style",([""]+STYLES)[i]) if i>=0 else None)
        for label,fn in [(T("Choose button PNG"),self.button_image),(T("Clear button PNG"),lambda:self.edit("image","")),(T("+ Add button"),self.add_button),(T("Delete button"),self.delete_button)]:
            b=QPushButton(label);f.addRow(b);b.clicked.connect(fn)
        hint=QLabel(T("Drag buttons on the canvas.\nUse arrow keys + Enter in preview.\nDVD export is standard definition."));hint.setWordWrap(True);rl.addWidget(hint);rl.addStretch()
        self.video=QMediaPlayer(self);self.sink=QVideoSink(self);self.video.setVideoSink(self.sink);self.video.setLoops(QMediaPlayer.Loops.Infinite);self.sink.videoFrameChanged.connect(self.frame)
        self.audio=QMediaPlayer(self);self.audioout=QAudioOutput(self);self.audio.setAudioOutput(self.audioout);self.audio.setLoops(QMediaPlayer.Loops.Infinite)
        self.audioout.setVolume(prefs().value("volume",80,type=int)/100)
        self.audio.setLoops(QMediaPlayer.Loops.Infinite if flag("repeat") else 1)
        self.audio.mediaStatusChanged.connect(self.audio_status)
        self.audio.errorOccurred.connect(lambda e,msg:self.statusBar().showMessage(T("Music playback error")+": "+msg,8000))
        self.audio_wanted=False
        self.p["format"]=prefs().value("format","ntsc",type=str)
        self.p["fullTrack"]=flag("fullTrack")
        self.p["videoAudio"]=flag("videoAudio")
        self.out.setText(prefs().value("output","",type=str));self.tools.setText(prefs().value("tools","",type=str))
        self.sync()
    def ui_page(self,i):
        n=max(1,math.ceil(len(self.p["episodes"])/8))
        return T("Main menu") if i==0 else T("Episodes")+" "+str(i) if i<=n else page_name(self.p,i)
    def settings(self):
        if self.worker and self.worker.isRunning():return
        d=QDialog(self);d.setWindowTitle(T("Settings"));d.resize(500,400);f=QFormLayout(d)
        language=QComboBox();language.addItem("العربية","ar");language.addItem("English","en");language.setCurrentIndex(language.findData(lang()));f.addRow(T("Language"),language)
        volume=QSpinBox();volume.setRange(0,100);volume.setSuffix("%");volume.setValue(prefs().value("volume",80,type=int));f.addRow(T("Preview volume"),volume)
        repeat=QCheckBox(T("Repeat music"));repeat.setChecked(flag("repeat"));f.addRow(repeat)
        auto=QCheckBox(T("Auto-play music"));auto.setChecked(flag("autoplay"));f.addRow(auto)
        full=QCheckBox(T("Full track in DVD menu"));full.setChecked(self.p.get("fullTrack",True));f.addRow(full)
        va=QCheckBox(T("Use video audio if no music"));va.setChecked(self.p.get("videoAudio",True));f.addRow(va)
        fmt=QComboBox();fmt.addItems(["ntsc","pal"]);fmt.setCurrentText(prefs().value("format","ntsc",type=str));f.addRow(T("Default DVD format"),fmt)
        fields={}
        for key,title,initial in [("output","Default output folder",self.out.text()),("tools","Tools folder",self.tools.text())]:
            field=QLineEdit(initial);b=QPushButton(T("Browse"));h=QHBoxLayout();h.addWidget(field);h.addWidget(b);b.clicked.connect(lambda _,v=field:self.choose_folder(v));f.addRow(T(title),h);fields[key]=field
        h=QHBoxLayout();save=QPushButton(T("Save settings"));cancel=QPushButton(T("Cancel"));h.addWidget(save);h.addWidget(cancel);f.addRow(h);save.clicked.connect(d.accept);cancel.clicked.connect(d.reject)
        if not d.exec():return
        old=lang();q=prefs()
        for k,v in {"language":language.currentData(),"volume":volume.value(),"repeat":repeat.isChecked(),"autoplay":auto.isChecked(),"fullTrack":full.isChecked(),"videoAudio":va.isChecked(),"format":fmt.currentText(),"output":fields["output"].text(),"tools":fields["tools"].text()}.items():q.setValue(k,v)
        q.sync();self.p["fullTrack"]=full.isChecked();self.p["videoAudio"]=va.isChecked()
        if old!=lang():
            w=Studio();w.p=copy.deepcopy(self.p);w.page=self.page;w.selected=self.selected;w.sync();w.show();QApplication.instance().studio=w
            w.media("motion",w.p["motion"]);w.media("music",w.p["music"]);self.audio_wanted=False;self.audio.stop();self.video.stop();self.close()
        else:
            self.audioout.setVolume(volume.value()/100);self.audio.setLoops(QMediaPlayer.Loops.Infinite if repeat.isChecked() else 1)
            self.out.setText(fields["output"].text());self.tools.setText(fields["tools"].text());self.refresh_audio()
    def audio_status(self,status):
        if status==QMediaPlayer.MediaStatus.EndOfMedia and self.audio_wanted and flag("repeat"):
            self.audio.setPosition(0);self.audio.play()
    def refresh_audio(self):
        path=self.p["music"] or (self.p["motion"] if self.p.get("videoAudio",True) else "")
        self.audio_wanted=False;self.audio.stop();self.audio.setSource(QUrl.fromLocalFile(path) if path else QUrl())
        self.audio.setLoops(QMediaPlayer.Loops.Infinite if flag("repeat") else 1)
        if path and flag("autoplay"):self.audio_wanted=True;self.audio.play()
    def bs(self):return buttons(self.p,self.page)
    def current(self):return self.bs()[self.selected] if 0<=self.selected<len(self.bs()) else None
    def setp(self,k,v):
        if not self.loading:self.p[k]=v;self.canvas.update()
    def edit(self,k,v):
        if not self.loading and self.current() is not None and v is not None:self.current()[k]=v;self.canvas.update()
    def apply_theme(self,i):
        if self.loading or i<0:return
        _,bg,ac,st,_=THEMES[i];self.p.update(template=i,bg=bg,accent=ac,style=st);self.p["layouts"].pop("0",None);self.sync()
    def pick_color(self,k):
        c=QColorDialog.getColor(color(self.p[k]),self)
        if c.isValid():self.p[k]=c.name();self.sync()
    def pick_media(self,k,pat):
        p,_=QFileDialog.getOpenFileName(self,"Choose "+k,"",pat+";;All files (*)")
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
        if self.audio.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.audio_wanted=False;self.audio.pause()
        else:self.audio_wanted=True;self.audio.play()
    def sync(self):
        self.loading=True;self.title.setText(self.p["title"]);self.theme.setCurrentIndex(self.p["template"]);self.style.setCurrentIndex(STYLES.index(self.p["style"]))
        self.font.setCurrentFont(QFont(self.p["font"]));self.size.setValue(self.p["fontSize"]);self.shadow.setChecked(self.p["shadow"]);self.duration.setValue(self.p["duration"]);self.format.setCurrentText(self.p["format"])
        for k in ("bg","accent","text","highlight","pressed"):self.controls[k].setText(self.p[k]);self.controls[k].setStyleSheet("background:"+self.p[k]+";color:#808080")
        for k in ("background","motion","music","intro"):self.controls[k].setText(self.p[k])
        self.list.clear();self.list.addItems([Path(p).name for p in self.p["episodes"]])
        self.page=min(self.page,pages(self.p)-1);self.pagebox.clear();self.pagebox.addItems([self.ui_page(i) for i in range(pages(self.p))]);self.pagebox.setCurrentIndex(self.page)
        self.loading=False;self.props();self.canvas.update()
    def props(self):
        b=self.current();self.loading=True
        if b:
            self.label.setText(b["label"])
            for k in ("x","y","w","h"):self.controls[k].setValue(b[k])
            self.icon.setCurrentText(b.get("icon",""));self.override.setCurrentIndex(([""]+STYLES).index(b.get("style","")))
            self.action.clear();self.action.addItem(T("Play all"),"all")
            for i in range(pages(self.p)):self.action.addItem(self.ui_page(i),f"menu:{i+1}")
            for i,p in enumerate(self.p["episodes"],1):self.action.addItem(Path(p).name,f"episode:{i}")
            self.action.setCurrentIndex(self.action.findData(b["action"]))
        self.loading=False
    def switch(self,i):
        if self.loading or i<0:return
        self.page=i;self.selected=0;self.props();self.canvas.update()
    def toggle_preview(self):
        self.preview=not self.preview;self.canvas.setFocus();self.statusBar().showMessage(T("Remote preview ON") if self.preview else T("Edit mode"),3000)
    def activate(self):
        b=self.current()
        if not b:return
        a=b["action"]
        if a.startswith("menu:"):self.pagebox.setCurrentIndex(int(a[5:])-1)
        elif a.startswith("episode:") or a=="all":self.statusBar().showMessage("Playback action: "+a,3000)
    def add_episodes(self):
        p,_=QFileDialog.getOpenFileNames(self,T("Add episodes"),"","Video (*.mp4 *.mkv *.avi *.mov *.mpeg *.mpg *.vob *.webm *.ts);;All files (*)")
        if p:self.p["episodes"]=(self.p["episodes"]+p)[:99];self.reset_episodes()
    def reset_episodes(self):
        self.p["layouts"]={};self.page=0;self.selected=0;self.sync()
    def remove_episode(self):
        i=self.list.currentRow()
        if i>=0:self.p["episodes"].pop(i);self.reset_episodes()
    def move_episode(self,d):
        i=self.list.currentRow();j=i+d
        if i>=0 and 0<=j<len(self.p["episodes"]):
            a=self.p["episodes"];a[i],a[j]=a[j],a[i];self.reset_episodes();self.list.setCurrentRow(j)
    def add_page(self):
        name,ok=QInputDialog.getText(self,T("Custom menu"),T("Menu name"))
        if ok and name:self.p["custom"].append(name);self.p["layouts"].pop("0",None);self.page=pages(self.p)-1;self.selected=0;self.sync()
    def delete_page(self):
        n=1+max(1,math.ceil(len(self.p["episodes"])/8))
        if self.page<n:
            QMessageBox.information(self,T("Delete menu"),T("Only custom menus can be deleted."));return
        if QMessageBox.question(self,T("Delete menu"),T("Delete this custom menu and reset menu links?"))!=QMessageBox.StandardButton.Yes:return
        self.p["custom"].pop(self.page-n);self.p["layouts"]={};self.page=0;self.selected=0;self.sync()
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
                p=fresh();p.update(json.loads(Path(path).read_text(encoding="utf-8")));self.p=p;self.page=0;self.selected=0;self.sync();self.media("motion",p["motion"]);self.media("music",p["music"])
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
        d=QDialog(self);d.setWindowTitle(T("Templates & assets"));d.resize(850,620);l=QVBoxLayout(d);tabs=QTabWidget();l.addWidget(tabs)
        scroll=QScrollArea();scroll.setWidgetResizable(True);w=QWidget();g=QGridLayout(w);scroll.setWidget(w);tabs.addTab(scroll,T("24 templates"))
        from PySide6.QtGui import QPixmap,QIcon
        from PySide6.QtCore import QSize
        for i,t in enumerate(THEMES):
            p=fresh();p.update(template=i,bg=t[1],accent=t[2],style=t[3]);im=QImage(960,540,QImage.Format.Format_ARGB32);im.fill(Qt.GlobalColor.transparent);q=QPainter(im);draw(q,p,0);q.end()
            b=QPushButton(T(t[0]));b.setIcon(QIcon(QPixmap.fromImage(im)));b.setIconSize(QSize(220,124));b.clicked.connect(lambda _,j=i:(self.apply_theme(j),d.accept()));g.addWidget(b,i//3,i%3)
        for title,kind,glob in [(T("Motion backgrounds"),"motion","*.mp4"),("Music","music","*.mp3")]:
            w=QWidget();v=QVBoxLayout(w);tabs.addTab(w,T(title))
            for p in sorted((ROOT/"assets").glob(glob)):
                b=QPushButton(p.stem);b.clicked.connect(lambda _,k=kind,p=str(p):(self.media(k,p),d.accept()));v.addWidget(b)
            v.addStretch()
        w=QWidget();v=QVBoxLayout(w);tabs.addTab(w,T("12 button styles"))
        for st in STYLES:
            b=QPushButton(T(st));b.clicked.connect(lambda _,s=st:(self.style.setCurrentIndex(STYLES.index(s)),d.accept()));v.addWidget(b)
        d.exec()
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
    def thumbnails(self):
        ff=tool("ffmpeg",self.tools.text())
        if not ff:QMessageBox.warning(self,T("Thumbnails"),T("FFmpeg not found"));return
        root=Path.home()/".usb-menu-studio"/"thumbs";root.mkdir(parents=True,exist_ok=True)
        import hashlib
        for path in self.p["episodes"]:
            dest=root/(hashlib.sha256(path.encode()).hexdigest()[:20]+".jpg")
            try:run([ff,"-y","-loglevel","error","-ss","1","-i",path,"-frames:v","1","-vf","scale=320:-2",str(dest)]);self.p["thumbs"][path]=str(dest)
            except Exception:pass
        for i in range(1,1+max(1,math.ceil(len(self.p["episodes"])/8))):
            for b in buttons(self.p,i):
                if b["action"].startswith("episode:"):
                    path=self.p["episodes"][int(b["action"][8:])-1];b["image"]=self.p["thumbs"].get(path,"")
        self.canvas.update()
    def start_export(self):
        if self.worker and self.worker.isRunning():return
        if not self.out.text() or not self.p["episodes"]:QMessageBox.warning(self,T("Export"),T("Choose USB folder and add videos."));return
        tmp=tempfile.TemporaryDirectory();screens=[]
        for i in range(pages(self.p)):
            p=str(Path(tmp.name)/f"menu{i}.png");self.render(i,True).save(p);screens.append(dict(png=p,buttons=copy.deepcopy(buttons(self.p,i))))
        self.log.clear();self.build.setEnabled(False);self.worker=Worker(copy.deepcopy(self.p),screens,self.out.text(),self.tools.text(),self.replace.isChecked(),tmp)
        self.worker.log.connect(self.log.appendPlainText);self.worker.done.connect(self.finished);self.worker.start()
    def finished(self,e):
        self.build.setEnabled(True)
        if e:
            self.log.appendPlainText(e);self.save_diagnostics()
            box=QMessageBox(self);box.setIcon(QMessageBox.Icon.Warning);box.setWindowTitle(T("Export failed"));box.setText(e.splitlines()[0]+"\n"+ "\n".join(e.splitlines()[-5:])[:650]);box.setDetailedText(e);box.setInformativeText("Log: "+str(Path.home()/".usb-menu-studio"/"export-log.txt"));box.exec()
        else:self.save_diagnostics();QMessageBox.information(self,T("Export complete"),T("VIDEO_TS created on USB."))
    def closeEvent(self,e):
        if self.worker and self.worker.isRunning():QMessageBox.warning(self,T("Export"),T("Wait for current export to finish before closing."));e.ignore()
        else:e.accept()
if __name__=="__main__":
    a=QApplication(sys.argv);w=Studio();a.studio=w;w.show()
    if "--smoke-test" in sys.argv:
        assert w.render(0).width()==960
        assert w.findChildren(QTabWidget)
        assert w.audio.loops()==QMediaPlayer.Loops.Infinite if flag("repeat") else w.audio.loops()==1
        sys.exit(0)
    sys.exit(a.exec())
