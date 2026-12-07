"""End-to-end DVD authoring test using original synthetic clips."""
import tempfile, os
from pathlib import Path
from PIL import Image, ImageDraw
from engine import export, run, tool
def main():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); ff=tool("ffmpeg")
        ep=d/"episode.mp4"; motion=d/"background.mp4"; music=d/"music.wav"
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","color=c=blue:s=320x180:r=25:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","mpeg4","-c:a","aac","-shortest",ep])
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","testsrc2=size=320x180:rate=25:duration=2","-c:v","mpeg4",motion])
        run([ff,"-y","-loglevel","error","-f","lavfi","-i","sine=frequency=300:duration=3","-c:a","pcm_s16le",music])
        png=d/"menu.png";im=Image.new("RGBA",(960,540));draw=ImageDraw.Draw(im);draw.rectangle((70,390,450,456),fill="orange");draw.rectangle((500,390,880,456),fill="orange");im.save(png)
        for standard in ("ntsc","pal"):
            out=d/standard;out.mkdir()
            p=dict(episodes=[str(ep)],format=standard,motion=str(motion),music=str(music),duration=5,fullTrack=False)
            screens=[dict(png=str(png),buttons=[dict(x=72,y=390,w=380,h=66,action="all"),dict(x=500,y=390,w=380,h=66,action="menu:2")]),dict(png=str(png),buttons=[dict(x=72,y=390,w=380,h=66,action="episode:1"),dict(x=500,y=390,w=380,h=66,action="menu:1")])]
            export(p,screens,out)
            assert (out/"VIDEO_TS"/"VIDEO_TS.IFO").stat().st_size>0
            assert (out/"VIDEO_TS"/"VTS_01_0.VOB").stat().st_size>0
            assert (out/"VIDEO_TS"/"VTS_01_1.VOB").stat().st_size>0
            print("DVD authoring passed:",standard)
if __name__=="__main__":main()
