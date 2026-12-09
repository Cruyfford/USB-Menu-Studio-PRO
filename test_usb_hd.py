import json,tempfile,unittest
from pathlib import Path
from usb_hd import export_hd, folder_name
from engine import Cancelled
class ExportTest(unittest.TestCase):
 def test_copy_and_cancel(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);out=root/"usb";out.mkdir();ep=root/"episode.mkv";ep.write_bytes(b"original video bytes");(root/"episode.ar.srt").write_text("test");png=root/"menu.png";png.write_bytes(b"menu")
   p={"episodes":[str(ep)],"title":"Test"};s=[{"png":str(png),"buttons":[{"action":"episode:1","label":"Play","x":0,"y":0,"w":100,"h":50,"outline":[[0,25],[50,0],[100,25],[50,50]]}]}]
   p["export_cover"]=str(png);dest=export_hd(p,s,out);self.assertEqual(dest.name,"Test");m=json.loads((dest/"menu.json").read_text());self.assertEqual(m["format"],"USB_MENU_HD");self.assertEqual(m["pages"][0]["buttons"][0]["outline"],s[0]["buttons"][0]["outline"]);self.assertEqual((dest/m["episodes"][0]["file"]).read_bytes(),ep.read_bytes());self.assertTrue((dest/"episodes/001.ar.srt").exists())
   with self.assertRaises(ValueError):export_hd(p,s,out)
   with self.assertRaises(Cancelled):export_hd(p,s,out,True,cancel=lambda:True)
   self.assertTrue((dest/"menu.json").exists());self.assertFalse(list(out.glob(".usbmenu-*")))
   self.assertEqual(m["cover"],"cover.png");self.assertTrue((dest/"cover.png").exists())
   for name in ("Dragon Ball Z - Season 2","ون بيس","USB_MENU"):
    p["hd_folder"]=name;self.assertEqual(export_hd(p,s,out).name,name)
   self.assertTrue(dest.exists())
   p["hd_folder"]="Unrelated";(out/"Unrelated").mkdir();(out/"Unrelated"/"keep.txt").write_text("keep")
   with self.assertRaises(ValueError):export_hd(p,s,out,True)
   self.assertTrue((out/"Unrelated"/"keep.txt").exists())
   for invalid in ("../bad","CON","AUX.txt","VIDEO_TS","a/b","a\\b",".hidden"):
    with self.assertRaises(ValueError):folder_name({"hd_folder":invalid})
   p["hd_folder"]="USB_MENU";export_hd(p,s,out,True);self.assertTrue(list(out.glob(".usbmenu-backup-*")))
if __name__=="__main__":unittest.main()
