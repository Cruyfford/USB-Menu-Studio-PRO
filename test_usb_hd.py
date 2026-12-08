import json,tempfile,unittest
from pathlib import Path
from usb_hd import export_hd
from engine import Cancelled
class ExportTest(unittest.TestCase):
 def test_copy_and_cancel(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);out=root/"usb";out.mkdir();ep=root/"episode.mkv";ep.write_bytes(b"original video bytes");(root/"episode.ar.srt").write_text("test");png=root/"menu.png";png.write_bytes(b"menu")
   p={"episodes":[str(ep)],"title":"Test"};s=[{"png":str(png),"buttons":[{"action":"episode:1","label":"Play","x":0,"y":0,"w":100,"h":50}]}]
   dest=export_hd(p,s,out);m=json.loads((dest/"menu.json").read_text());self.assertEqual(m["format"],"USB_MENU_HD");self.assertEqual((dest/m["episodes"][0]["file"]).read_bytes(),ep.read_bytes());self.assertTrue((dest/"episodes/001.ar.srt").exists())
   with self.assertRaises(ValueError):export_hd(p,s,out)
   with self.assertRaises(Cancelled):export_hd(p,s,out,True,cancel=lambda:True)
   self.assertTrue((dest/"menu.json").exists());self.assertFalse(list(out.glob(".usbmenu-*")))
if __name__=="__main__":unittest.main()
