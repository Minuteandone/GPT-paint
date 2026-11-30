import io
import json
import struct
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from paint import run
from studio import Canvas


class AgentToolTests(unittest.TestCase):
    def test_coverage_hole_and_selection(self):
        c = Canvas(8,8)
        c.select((0,0,6,8))
        c.path([["M",.5,0],["L",8,0],["L",8,8],["L",.5,8],["Z"],
                ["M",2,2],["L",5,2],["L",5,5],["L",2,5]],"#ff000080")
        self.assertEqual([c.sample(x,3)[3] for x in (0,1,2,5,6)],[64,128,0,128,0])

    def test_preview_diff_and_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d)/"project.gpaint"
            crop = Path(d)/"detail.png"
            c = Canvas(12,8)
            c.save(file)
            output = io.StringIO()
            with redirect_stdout(output):
                edited = run({"open":str(file),"commands":[
                    {"op":"path","commands":[["M",1,4],["C",1,0,9,0,9,4],["L",1,4]],"color":"#abc"},
                    {"op":"region_preview","box":[0,0,10,6],"scale":3,"grid":2,"path":str(crop)},
                    {"op":"layer_info"},{"op":"difference","other":str(file)}]})
            info,diff = map(json.loads,output.getvalue().splitlines())
            self.assertEqual(info["bounds"],[1,1,9,4])
            self.assertEqual(info["occupied_pixels"],diff["changed_pixels"])
            self.assertEqual(info["bounds"],diff["bounds"])
            self.assertEqual(struct.unpack(">II",crop.read_bytes()[16:24]),(30,18))
            self.assertEqual(edited.difference(edited)["changed_pixels"],0)
            self.assertEqual(c.layer_info()["centroid"],None)
