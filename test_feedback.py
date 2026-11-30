import copy
import tempfile
import unittest
from pathlib import Path

from animation import evaluate
from studio import Canvas


class FeedbackRegressions(unittest.TestCase):
    def test_palette_names_match_literal_rgba(self):
        def draw(named):
            c = Canvas(20,16)
            a,b = "#73a9bbaa","#eec474"
            c.name_color("water",a)
            c.name_color("gold",b)
            if named:
                a,b = "water","gold"
            c.gradient((0,0),(18,12),[a,b])
            c.add_layer("ink",a)
            c.brush([(2,4),(17,12)],b,preset="charcoal",seed=4)
            c.effect("glow",color=b)
            c.texture("wood",[b,a],seed=2)
            c.polygon([(1,1),(8,3),(2,7)],a,outline=b,alignment="outside")
            c.replace_color(a,b)
            c.add_object("tail",[dict(op="gradient",start=(0,0),end=(9,8),colors=[a,b])])
            c.object("tail").recolor(b)
            c.object("tail").replace([dict(op="ellipse",box=(1,2,9,12),color=a,outline=b)])
            c.object("tail").move(1)
            return c
        named,literal = draw(True),draw(False)
        self.assertEqual(named.layers,literal.layers)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"palette.gpaint"
            named.save(path)
            self.assertEqual(Canvas.load(path).render(),literal.render())

    def test_failed_multikey_is_atomic(self):
        c = Canvas(8,8)
        c.add_object("wing")
        c.add_frame()
        for target,node in ((0,c.layers[0]),("wing",c._node("wing"))):
            for existing in (False,True):
                if existing:
                    c.keyframe(target,0,{"x":7})
                before = copy.deepcopy(node)
                with self.assertRaises(ValueError):
                    c.keyframe(target,0,{"x":9,"y":2,"opacity":2})
                self.assertEqual(node,before)

    def test_mirror_tracks_on_both_axes(self):
        for prop in ("sx","sy"):
            for ease in ("linear","smooth","step"):
                for target in (0,"wing"):
                    c = Canvas(12,12)
                    c.ellipse((4,4,7,7),"#abc",name="wing")
                    c.edit_object("wing",pivot=(6,6))
                    for _ in range(5):
                        c.add_frame()
                    c.keyframe(target,0,{prop:1},ease)
                    c.keyframe(target,4,{prop:-2})
                    node = c._node("wing") if target=="wing" else c.layers[0]
                    track = node["keys"][prop]
                    midpoint = evaluate(track,2,prop)
                    self.assertEqual(midpoint,1 if ease=="step" else -1.5)
                    for i in range(5):
                        self.assertEqual(len(c.frame_image(i)),12*12*4)
