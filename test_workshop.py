"""Cross-feature regressions for the offline editor."""
import base64
import hashlib
import io
import json
import random
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from commands import dispatch, OPERATIONS, REPORTS
from image_tools import decode_png
from gpt_paint import Canvas
from raster_core import png_chunk
from studio import Canvas as Studio


class Workshop(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def test_public_api_and_fractional_rasterization(self):
        self.assertIs(Canvas,Studio)
        for quality in (1,2,4,8):
            c = Canvas(10,10,quality=quality)
            c.ellipse((1.5,1.5,8.5,8.5),"#fff")
            self.assertEqual(c.sample(5,5)[3],255)
            self.assertEqual(c.sample(0,0)[3],0)

    def test_legacy_project_and_persistent_redo(self):
        project = self.dir/"old.gpaint"
        with zipfile.ZipFile(project,"w") as z:
            z.writestr("project.json",json.dumps(dict(version=1,width=2,height=1,active=0,
                selection=None,layers=[dict(name="old",opacity=1,visible=True,mode="normal")])))
            z.writestr("0.rgba",bytes.fromhex("ff00ffff00ff0080"))
        c = Canvas.load(project)
        self.assertEqual(c.quality,1)
        c.checkpoint()
        c.pixel(0,0,"#000")
        c.undo()
        c.save(project)
        restored = Canvas.load(project)
        self.assertTrue(restored.redo())
        self.assertEqual(restored.sample(0,0),bytes((0,0,0,255)))
        self.assertTrue(restored.undo())
        self.assertEqual(restored.render(),bytes.fromhex("ff00ffff00ff0080"))

    def test_mask_resize_crop_and_sparse(self):
        c = Canvas(80,80)
        c.pixel(1,1,"#fff")
        c.add_layer("Red","#f00")
        c.set_mask(0)
        c.resize(40,40,"bilinear")
        c.crop((0,0,30,30))
        self.assertEqual(len(c.layers[1]["mask"]),900)
        c.active = 0
        c.compact_layer()
        expected = c.render()
        c.save(self.dir/"s.gpaint")
        d = Canvas.load(self.dir/"s.gpaint")
        self.assertEqual(d.render(),expected)
        d.pixel(0,0,"#0f0")
        self.assertNotEqual(d.render(),expected)
        self.assertTrue(d.project_thumbnail(self.dir/"s.gpaint").startswith(b"\x89PNG"))

    def test_nonbottom_merge_live_clipping_and_selected_transform(self):
        c = Canvas(12,12,"#123")
        c.add_layer("Shape")
        c.rectangle((2,2,5,5),"#fff")
        c.add_layer("Shade","#e00")
        c.clip_to(1)
        first = c.render()
        c.active = 1
        c.pixel(7,7,"#fff")
        self.assertNotEqual(first,c.render())
        c.active = 2
        before = c.render()
        c.merge_down()
        self.assertEqual(before,c.render())
        c.select_polygon([(1,1),(6,1),(6,6),(1,6)])
        c.transform(dx=3)
        self.assertEqual(c.sample(2,2)[3],0)
        self.assertEqual(c.sample(5,2)[3],255)
        self.assertEqual(c.sample(7,7)[3],255)

    def test_transparent_bilinear_and_outlines(self):
        c = Canvas(2,1)
        c.pixels[:] = bytes.fromhex("ff0000ff0000ff00")
        c.resize(3,1,"bilinear")
        self.assertEqual(c.sample(1,0),bytes((255,0,0,128)))
        for join in ("round","miter","bevel"):
            c = Canvas(13,13)
            c.rectangle((3,3,10,10),None,outline="#fff",width=2,alignment="inside",join=join)
            self.assertEqual(c.sample(2,5)[3],0)
            self.assertGreater(c.sample(3,5)[3],0)

    def test_objects_assets_anchors_cycles_and_frames(self):
        c = Canvas(16,16)
        c.add_object("bone",anchors={"tip":(5,6)})
        eye = c.ellipse((0,0,3,3),"#fff",name="eye")
        c.edit_object("eye",parent="bone",attachment="tip")
        c.object("bone").move(2,0)
        self.assertEqual(c.anchor("bone","tip"),(7,6))
        self.assertEqual(c.sample(8,7)[3],255)
        with self.assertRaises(ValueError):
            c.edit_object("bone",parent="eye")
        eye.recolor("#f00")
        c.save_asset("bone",self.dir/"rig.json")
        d = Canvas(16,16)
        d.load_asset(self.dir/"rig.json","copy/")
        self.assertEqual(c.render(),d.render())
        for _ in range(3):
            c.add_frame(80)
        c.keyframe("bone",0,{"x":2})
        c.keyframe("bone",2,{"x":6})
        before = c.render()
        middle = c.frame_image(1)
        self.assertNotEqual(before,middle)
        self.assertEqual(before,c.render())
        c.save(self.dir/"a.gpaint")
        reopened = Canvas.load(self.dir/"a.gpaint")
        self.assertEqual(middle,reopened.frame_image(1))
        c.crop((2,2,14,14))
        self.assertEqual(c.anchor("bone","tip"),(5,4))
        c.resize(24,24)
        self.assertEqual(c.anchor("bone","tip"),(10,8))

    def test_seeded_brushes_filters_and_cache(self):
        from painting import PRESETS
        for name in PRESETS:
            c,d = Canvas(12,12),Canvas(12,12)
            for doc in (c,d):
                doc.brush([(2,4,.5),(8,9,1)],"#abc",preset=name,seed=31,symmetry="x")
            self.assertEqual(c.render(),d.render())
            self.assertGreater(c.layer_info()["occupied_pixels"],0)
        for kind in ("gaussian","box","glow","shadow","sharpen","bloom","outline","hue",
                     "curves","saturation","noise","displace","lighting","smudge"):
            c.effect(kind,curve=list(range(256)))
            raw = b"".join(c.sample(x,y,True) for y in range(12) for x in range(12))
            self.assertEqual(c.render(),raw)
        rng = random.Random(4321)
        for _ in range(30):
            i = rng.randrange(144)
            c.pixels[4*i:4*i+4] = bytes(rng.randrange(256) for _ in range(4))
            self.assertEqual(c.render()[4*i:4*i+4],c.sample(i%12,i//12,True))

    def test_native_png_readback_and_metadata(self):
        c = Canvas(6,6)
        c.ellipse((1,1,5,5),"#ec8a")
        c.export(self.dir/"a.png")
        self.assertEqual(bytes(decode_png(self.dir/"a.png")[2]),c.render())
        doc = Canvas(6,6)
        doc.import_image(self.dir/"a.png")
        self.assertEqual(doc.render(),c.render())
        def png(payload,filter_kind=0):
            return (b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR",struct.pack(">IIBBBBB",2,1,1,3,0,0,0))+
                    png_chunk(b"PLTE",bytes.fromhex("000000ff00aa"))+png_chunk(b"tRNS",b"\0")+
                    png_chunk(b"IDAT",zlib.compress(bytes([filter_kind,payload])))+png_chunk(b"IEND",b""))
        p = self.dir/"palette.png"
        p.write_bytes(png(64))
        self.assertEqual(bytes(decode_png(p)[2]),bytes.fromhex("00000000ff00aaff"))
        p.write_bytes(png(64,5))
        with self.assertRaises(ValueError):
            decode_png(p)

    def test_recorder_and_geometry(self):
        from paint import run
        c = Canvas(8,8)
        path = self.dir/"recipe.json"
        with c.record(path,self.dir/"base.gpaint"):
            c.add_layer("a")
            c.pixel(2,2,"#fff")
            c.ellipse((2,3,7,7),"#fc9",name="hand")
            c.object("hand").move(1,-1)
        self.assertEqual(c.render(),run(json.loads(path.read_text())).render())
        d = Canvas(8,8)
        d.pixel(2,2,"#fff")
        expected = d.render()
        quad = [(0,0),(7,0),(7,7),(0,7)]
        d.perspective(quad,quad)
        d.deform_mesh(quad,quad,[(0,1,2),(0,2,3)])
        self.assertEqual(d.render(),expected)

    def test_durations_and_decoders(self):
        c = Canvas(8,8)
        for x in (1,3,5):
            c.clear()
            c.pixel(x,2,"#fff")
            c.add_frame(120,capture=True)
        for ext in ("gif","apng"):
            p = self.dir/("a."+ext)
            c.export_animation(p)
            data = p.read_bytes()
            self.assertTrue(data.startswith(b"GIF89a" if ext=="gif" else b"\x89PNG"))
            try:
                from PIL import Image
            except ImportError:
                continue
            with Image.open(p) as img:
                self.assertEqual(img.n_frames,3)
                for i,x in enumerate((1,3,5)):
                    img.seek(i)
                    self.assertEqual(img.convert("RGBA").tobytes(),c.frame_image(i))
                    self.assertEqual(img.info["duration"],120)

    def test_optional_accelerator(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("optional NumPy unavailable")
        c = Canvas(5,5,"#edc9")
        c.add_layer("color","#234a")
        for mode in ("normal","multiply","screen","overlay","add","difference","lighten","darken"):
            c.configure(mode=mode,opacity=.6)
            self.assertEqual(c.render("numpy"),c.render())

    def test_reference_image(self):
        c = Canvas(16,12)
        c.ellipse((1.5,2.5,10.5,9.5),"#9abe")
        c.path([["M",4,5],["C",5,0,11,1,14,5],["L",10,10]],"#ffc080aa")
        self.assertEqual(hashlib.sha256(c.render()).hexdigest(),"935b7436ee28999ab312affe89576c0b01b669dddceafea8b14c8e4798d21ba5")

    def test_json_command_catalog(self):
        # Every discoverable operation runs through the same dispatcher used by the CLI.
        c = Canvas(12,12)
        seen = set()
        def go(op,**args):
            seen.add(op)
            return dispatch(c,[dict(op=op,**args)])
        box = [1,1,7,7]
        pts = [[1,1],[6,2],[5,6]]
        quad = [[0,0],[11,0],[11,11],[0,11]]
        p = lambda n:str(self.dir/n)
        c.export(p("in.png"))
        go("set_quality",samples=2)
        go("name_color",name="leaf",color="#abc")
        go("complementary",color="leaf")
        go("define_font",name="small",glyphs={"X":["10","01"]})
        go("bitmap_text",font="small",x=1,y=1,message="X",color="#fff")
        go("configure",mode="multiply")
        go("tag_layer",tags=["ground"])
        go("add_layer",name="paint")
        go("pixel",x=2,y=3,color="leaf")
        go("stroke",points=pts,color="#af5")
        go("curve",controls=quad,color="#dec")
        go("path",commands=[["M",1,1],["L",6,2],["L",5,6]],color="#fff")
        go("polygon",points=pts,color="#345")
        go("rectangle",box=box,color="#eee")
        go("ellipse",box=box,color="#123")
        go("fill",x=1,y=1,color="#fff")
        go("gradient",start=[1,1],end=[8,1],colors=["#fff","#afc"])
        go("text",x=1,y=1,message="hi",color="#fff")
        go("select_polygon",points=pts)
        go("transform",dx=1)
        go("select")
        go("adjust",effect="invert")
        go("extract_palette")
        go("replace_color",original="#fff",color="#000")
        go("pattern",tile=[["#000","#fff"]])
        go("texture",kind="wood",colors=["#432","#975"])
        go("save_texture",box=box,path=p("tile.png"))
        go("load_texture",path=p("tile.png"))
        go("define_brush",name="stamp",stamp=[[1]])
        go("save_brush",name="stamp",path=p("brush.json"))
        go("load_brush",name="stamp2",path=p("brush.json"))
        go("brush",points=pts,color="#fff",preset="stamp2")
        go("effect",kind="glow")
        go("smudge",points=pts)
        go("perspective",source=quad,destination=quad)
        go("deform_mesh",source=quad,destination=quad,triangles=[[0,1,2],[0,2,3]])
        go("set_mask",index=0)
        go("clip_to",index=0)
        go("mask_from",index=0)
        go("import_image",path=p("in.png"))
        go("checkpoint")
        go("clear")
        go("undo")
        go("redo")
        go("duplicate")
        go("reorder",index=1)
        go("merge_down")
        go("add_layer",name="keep")
        go("delete_layer")
        go("crop",box=[0,0,10,10])
        go("resize",width=12,height=12,method="bilinear")
        go("compact_layer")
        go("region_preview",path=p("region.png"))
        go("preview",path=p("preview.png"),width=6)
        part = [dict(op="ellipse",box=box,color="#ccc")]
        go("add_object",name="part",commands=part,anchors={"tip":[2,2]})
        go("edit_object",name="part",x=1)
        go("anchor",name="part",anchor="tip")
        go("object_info",name="part")
        go("duplicate_object",source="part",name="twin")
        go("align_objects",names=["part","twin"])
        go("save_asset",name="part",path=p("asset.json"))
        go("load_asset",path=p("asset.json"),prefix="new")
        go("rasterize",name="twin")
        go("group_layers",name="group",indices=[0])
        go("set_loop",count=0)
        go("add_frame",duration=50)
        go("keyframe",target="part",frame=0,values={"x":0})
        go("edit_frame",frame=0,commands=[{"op":"add_layer","name":"Spark"}])
        go("onion_skin",frame=0,path=p("onion.png"))
        go("contact_sheet",path=p("sheet.png"))
        go("export_animation",path=p("a.gif"))
        go("statistics")
        go("layer_info")
        go("sample",x=1,y=1,merged=True)
        c.save(p("c.gpaint"))
        go("difference",other=p("c.gpaint"))
        self.assertEqual(OPERATIONS|REPORTS,seen)

    def test_invalid_sizes_and_inputs(self):
        with self.assertRaises(ValueError):
            Canvas(100000,100000)
        c = Canvas(4,4)
        for command in ({"op":"set_quality","samples":9},{"op":"missing"},
                        {"op":"perspective","source":[],"destination":[]},
                        {"op":"activate","index":123}):
            with self.assertRaisesRegex(ValueError,"Command 1"):
                dispatch(c,[command])

    def test_tile_history_dedup_and_asset_rollback(self):
        c = Canvas(128,128)
        c.checkpoint()
        c.pixel(2,2,"#fff")
        c.checkpoint()
        self.assertIs(c._undo[0].files["0.rgba"][-1],c._undo[1].files["0.rgba"][-1])
        c.add_object("root")
        c.add_object("child",parent="root")
        c.add_object("other/child")
        names = [l["name"] for l in c.layers]
        with self.assertRaises(ValueError):
            c.duplicate_object("root","other")
        self.assertEqual(names,[l["name"] for l in c.layers])

    def test_object_local_negative_coordinates_and_paint_guard(self):
        c = Canvas(16,16)
        c.add_object("tip",[dict(op="rectangle",box=(-3,-3,1,1),color="#fff")])
        c.object("tip").move(7,7)
        self.assertEqual(c.object_info("tip")["bounds"],[4,4,8,8])
        with self.assertRaises(ValueError):
            c.pixel(4,4,"#f00")
        c.object("tip").rasterize()
        c.pixel(4,4,"#f00")
        self.assertEqual(c.sample(4,4),bytes.fromhex("ff0000ff"))
