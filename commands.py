"""Recipe dispatch shared by the CLI, batch edits and the Python recorder."""
import copy
import inspect
import json
from contextlib import contextmanager
from pathlib import Path
from functools import wraps

OPERATIONS = set("""
add_layer configure duplicate reorder delete_layer pixel stroke curve path polygon rectangle ellipse
fill gradient text transform crop adjust select checkpoint undo redo import_image resize merge_down
clear mask_from region_preview set_mask select_polygon name_color replace_color add_object edit_object
duplicate_object rasterize align_objects save_asset load_asset tag_layer group_layers add_frame
keyframe onion_skin contact_sheet export_animation define_brush brush pattern texture effect
perspective deform_mesh set_quality set_loop define_font bitmap_text clip_to preview
save_brush load_brush compact_layer smudge edit_frame save_texture load_texture
""".split())
REPORTS = {"sample","layer_info","object_info","difference","anchor","statistics","extract_palette","complementary"}


def dispatch(canvas,commands):
    results = []
    clipboard = None
    for i,command in enumerate(commands,1):
        args = dict(command)
        try:
            op = args.pop("op")
            if op=="activate":
                index = args["index"]
                if not 0<=index<len(canvas.layers):
                    raise ValueError("Invalid layer")
                canvas.active = index
            elif op=="copy":
                clipboard = canvas.copy_region(args["box"])
            elif op=="paste":
                if clipboard is None:
                    raise ValueError("Copy a region first")
                canvas.paste(clipboard,**args)
            elif op=="inspect":
                results.append(dict(size=[canvas.width,canvas.height],active=canvas.active,selection=canvas.selection,
                    layers=[{k:v for k,v in l.items() if k not in ("pixels","mask","node")} |
                            ({"object":l["node"]["name"]} if "node" in l else {}) for l in canvas.layers]))
            elif op in REPORTS:
                result = getattr(canvas,op)(**args)
                results.append({"command":i,"rgba":list(result)} if op=="sample" else result)
            elif op in OPERATIONS:
                getattr(canvas,op)(**args)
            else:
                raise ValueError(f"Unknown operation {op}")
        except (KeyError,IndexError,ValueError,TypeError,OSError) as exc:
            raise ValueError(f"Command {i} ({command.get('op')}): {exc}") from exc
    return results


RASTER_EDITS = set("""pixel stroke curve path polygon rectangle ellipse fill gradient text transform adjust
    clear mask_from paste import_image brush pattern texture effect perspective deform_mesh bitmap_text
    load_texture smudge""".split())


class AgentTools:
    def set_quality(self,samples):
        if samples not in (1,2,4,8):
            raise ValueError("Choose 1, 2, 4 or 8")
        self.quality = samples

    def set_loop(self,count=0):
        if not isinstance(count,int) or not 0<=count<=65535:
            raise ValueError("Invalid loop count")
        self.loop = count

    def preview(self,path,width):
        if not isinstance(width,int) or width<1:
            raise ValueError("Invalid preview width")
        out = self._flat(self.render())
        out.resize(width,max(1,round(self.height*width/self.width)),"bilinear")
        out.export(path)

    def define_font(self,name,glyphs):
        if not glyphs or any(len(c)!=1 or not rows or not rows[0] or
            any(len(row)!=len(rows[0]) or set(row)-set("01") for row in rows) for c,rows in glyphs.items()):
            raise ValueError("Glyphs map single characters to rectangular binary strings")
        self.fonts[name] = copy.deepcopy(glyphs)

    def bitmap_text(self,font,x,y,message,color,scale=1):
        glyphs = self.fonts[font]
        origin = x
        for ch in message:
            if ch=="\n":
                x,y = origin,y+(1+max(map(len,glyphs.values())))*scale
                continue
            rows = glyphs.get(ch,glyphs.get("?"))
            if rows is None:
                x += 2*scale
                continue
            for j,row in enumerate(rows):
                for i,v in enumerate(row):
                    if v=="1":
                        u,b = x+i*scale,y+j*scale
                        self.rectangle((u,b,u+scale,b+scale),color)
            x += (len(rows[0])+1)*scale

    def save_brush(self,name,path):
        Path(path).write_text(json.dumps(self.brushes[name]),encoding="utf8")

    def load_brush(self,name,path):
        self.define_brush(name,**json.loads(Path(path).read_text(encoding="utf8")))

    def batch(self,commands):
        return dispatch(self,commands)

    @contextmanager
    def record(self,recipe_path,project_path):
        """Record public editing calls against an exact starting project."""
        if getattr(self,"_recording",None) is not None:
            raise ValueError("Recording is already active")
        self.save(project_path)
        self._recording = []
        try:
            yield self
        finally:
            commands,self._recording = self._recording,None
            Path(recipe_path).write_text(json.dumps({"open":str(project_path),"commands":commands},indent=2),encoding="utf8")

    def __getattribute__(self,name):
        value = super().__getattribute__(name)
        if name in RASTER_EDITS and self.layers and "node" in self.layers[self.active]:
            original = value
            @wraps(original)
            def edit_raster(*args,**kwargs):
                if name in ("ellipse","rectangle","path") and inspect.signature(original).bind(*args,**kwargs).arguments.get("name") is not None:
                    return original(*args,**kwargs)
                raise ValueError("Select a paint layer or rasterize the object before editing its pixels")
            value = edit_raster
        if name not in OPERATIONS or self.__dict__.get("_recording") is None:
            return value
        @wraps(value)
        def recorded(*args,**kwargs):
            calls = self._recording
            active = self.active
            self._recording = None
            try:
                arguments = dict(inspect.signature(value).bind(*args,**kwargs).arguments)
                for param in inspect.signature(value).parameters.values():
                    if param.kind==param.VAR_KEYWORD:
                        arguments.update(arguments.pop(param.name,{}))
                output = value(*args,**kwargs)
                calls.extend(({"op":"activate","index":active},{"op":name,**copy.deepcopy(arguments)}))
                return output
            finally:
                self._recording = calls
        return recorded
