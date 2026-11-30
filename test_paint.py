import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from example import draw
from studio import Canvas


class PaintTests(unittest.TestCase):
    def test_demo_round_trip_and_png(self):
        doc = draw()
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)/"pond.gpaint"
            png = project.with_suffix(".png")
            doc.save(project)
            restored = Canvas.load(project)
            self.assertEqual(doc.layers, restored.layers)
            restored.export(png)
            data = png.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            offset = 8
            while offset < len(data):
                length,kind = struct.unpack_from(">I4s",data,offset)
                payload = data[offset+8:offset+8+length]
                crc, = struct.unpack_from(">I",data,offset+8+length)
                self.assertEqual(crc,zlib.crc32(kind+payload))
                if kind == b"IDAT":
                    rows = zlib.decompress(payload)
                    stride = 1+4*doc.width
                    self.assertEqual(b"".join(rows[i+1:i+stride] for i in range(0,len(rows),stride)),doc.render())
                offset += length+12

    def test_alpha_selection_transform_and_history(self):
        c = Canvas(5,4,"#00f")
        c.add_layer("Ink")
        c.checkpoint()
        c.select((0,0,1,1))
        c.fill(0,0,"#ff000080")
        self.assertEqual(c.sample(0,0,True),bytes((128,0,127,255)))
        self.assertEqual(c.sample(1,0),bytes(4))
        c.select()
        c.transform(dx=2)
        self.assertEqual(c.sample(2,0),bytes((255,0,0,128)))
        c.crop((1,0,4,3))
        self.assertEqual(c.sample(1,0),bytes((255,0,0,128)))
        self.assertTrue(c.undo())
        self.assertEqual(c.width,5)
        self.assertTrue(c.redo())
        self.assertEqual(c.width,3)

    def test_recipe_reopens_project_for_revision(self):
        from paint import run
        with tempfile.TemporaryDirectory() as directory:
            project = str(Path(directory)/"draft.gpaint")
            preview = str(Path(directory)/"revision.png")
            run({"size":[8,8], "commands":[{"op":"add_layer","name":"Ink"},
                {"op":"rectangle","box":[1,1,4,4],"color":"#fed"}], "save":project})
            doc = run({"open":project,"commands":[{"op":"copy","box":[1,1,3,3]},
                {"op":"paste","x":5,"y":5},{"op":"resize","width":16,"height":16}],
                "preview":preview})
            self.assertEqual(doc.sample(10,10), bytes((255,238,221,255)))
            self.assertTrue(Path(preview).is_file())

    def test_eraser_and_layer_controls(self):
        c = Canvas(5,5,"#fff")
        c.add_layer("Color","#f00")
        c.duplicate()
        c.stroke([(2,2)],"#fff",2,erase=True)
        self.assertEqual(c.sample(2,2)[3],0)
        c.reorder(0)
        c.configure(visible=False)
        c.delete_layer()
        self.assertEqual(len(c.layers),2)


if __name__ == "__main__":
    unittest.main()
