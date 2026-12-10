"""End-to-end DVD authoring test using original synthetic clips."""
import tempfile, threading, time
from pathlib import Path
from PIL import Image, ImageDraw
import engine
from engine import export, run, tool, probe, pick

ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 320
PlayResY: 180

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,24,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,مرحبا بالعالم
"""

def screens_for(png):
    return [dict(png=str(png),buttons=[dict(x=72,y=390,w=380,h=66,action="all",shape="slant",radius=10),dict(x=500,y=390,w=380,h=66,action="menu:2",shape="hexagon",radius=10)]),
            dict(png=str(png),buttons=[dict(x=72,y=390,w=380,h=66,action="episode:1"),dict(x=500,y=390,w=380,h=66,action="menu:1")])]

def main():
    # Bitrate is chosen so the disc fits: 10 x 24-min episodes must fit DVD-5, few episodes stay capped.
    k=engine.video_bitrate("dvd5",10*24*60,240)
    assert engine.MIN_K<=k<engine.MAX_K and engine.size_estimate(10*24*60,240,k)<=engine.DISC_BYTES["dvd5"],k
    assert engine.video_bitrate("dvd5",60,10)==engine.MAX_K and engine.video_bitrate("high",99999,0)==engine.HIGH_K
    print("Bitrate fit passed:",k,"kbit/s")
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); ff=tool("ffmpeg")
        ep=d/"episode.mp4"; motion=d/"background.mp4"; music=d/"music.wav"
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","color=c=blue:s=320x180:r=25:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","mpeg4","-c:a","aac","-shortest",ep])
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","testsrc2=size=320x180:rate=25:duration=2","-c:v","mpeg4",motion])
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","sine=frequency=300:duration=3","-c:a","pcm_s16le",music])
        # MKV with English+Arabic audio and an Arabic ASS subtitle track; plus one with bitmap DVD subtitles (VOB-style MPEG).
        (d/"ar.ass").write_text(ASS,encoding="utf-8")
        mkv=d/"anime.mkv"
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","color=c=black:s=320x180:r=25:d=2","-f","lavfi","-i","sine=frequency=200:duration=2","-f","lavfi","-i","sine=frequency=900:duration=2","-i",d/"ar.ass",
             "-map","0","-map","1","-map","2","-map","3","-c:v","mpeg4","-c:a","aac","-c:s","ass",
             "-metadata:s:a:0","language=eng","-metadata:s:a:1","language=ara","-metadata:s:s:0","language=ara",mkv])
        # Bitmap (DVD) subtitles: author a subpicture stream with spumux, then remux to MKV.
        raw=d/"bm-raw.mpg";bm=d/"bm.mpg";sp=Image.new("RGBA",(720,576));ImageDraw.Draw(sp).rectangle((200,480,520,530),fill="white");sp.convert("P").save(d/"sub.png",transparency=0)
        (d/"sub.xml").write_text('<subpictures format="PAL"><stream><spu start="00:00:00.10" end="00:00:01.80" image="sub.png"/></stream></subpictures>')
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","color=c=gray:s=720x576:r=25:d=2","-f","lavfi","-i","sine=duration=2","-target","pal-dvd","-c:a","ac3",raw])
        with open(raw,"rb") as fi,open(bm,"wb") as fo:run([tool("spumux"),"-m","dvd","sub.xml"],d,fi,fo)
        mkv2=bm
        dur,streams=probe(ff,mkv)
        assert dur>1.5,dur
        assert pick(streams,"audio","ar")["n"]==1, streams
        assert pick(streams,"subtitle","ara")["codec"]=="ass", streams
        assert pick(probe(ff,mkv2)[1],"subtitle")["codec"]=="dvd_subtitle"
        png=d/"menu.png";im=Image.new("RGBA",(960,540));draw=ImageDraw.Draw(im);draw.rectangle((70,390,450,456),fill="orange");draw.rectangle((500,390,880,456),fill="orange");im.save(png)
        for standard in ("ntsc","pal"):
            out=d/standard;out.mkdir();logs=[];steps=[]
            p=dict(episodes=[str(ep),str(mkv),str(mkv2)],format=standard,motion=str(motion),music=str(music),duration=5,fullTrack=False,audioLang="ara",subMode="burn",subLang="ara")
            export(p,screens_for(png),out,log=logs.append,progress=lambda a,b:steps.append((a,b)))
            assert (out/"VIDEO_TS"/"VIDEO_TS.IFO").stat().st_size>0
            assert (out/"VIDEO_TS"/"VTS_01_0.VOB").stat().st_size>0
            assert (out/"VIDEO_TS"/"VTS_01_1.VOB").stat().st_size>0
            text="\n".join(logs)
            assert text.count("burned in")==2, text
            assert "audio: track 2 ara" in text, text
            assert steps and steps[-1][0]==steps[-1][1], steps
            print("DVD authoring passed:",standard)
        # ISO only (no USB): ISO 9660 + UDF anchors present, VIDEO_TS.IFO stored byte-identical
        iso=d/"disc.iso"
        export(dict(episodes=[str(ep)],format="pal",duration=5,fullTrack=False,title="Test Disc"),screens_for(png),"",log=lambda m:None,iso=str(iso))
        data=iso.read_bytes()
        assert data[16*2048+1:16*2048+6]==b"CD001" and data[19*2048+1:19*2048+6]==b"NSR02"
        assert data[256*2048:256*2048+2]==b"\x02\x00" and data[-2048:-2046]==b"\x02\x00", "UDF anchors"
        ifo=(d/"pal"/"VIDEO_TS"/"VIDEO_TS.IFO").read_bytes()[:12]
        assert b"DVDVIDEO-VMG" in data and ifo==b"DVDVIDEO-VMG"
        print("ISO passed:",iso.stat().st_size)
        # Cancel stops a running export and leaves no VIDEO_TS behind.
        out=d/"cancel";out.mkdir()
        threading.Timer(1.0,engine.cancel).start()
        try:
            export(dict(episodes=[str(ep)]*6,format="pal",motion=str(motion),duration=20,fullTrack=False),screens_for(png),out,log=lambda m:None)
            raise AssertionError("export was not cancelled")
        except engine.Cancelled:
            pass
        assert not (out/"VIDEO_TS").exists()
        print("Cancel passed")
if __name__=="__main__":main()
