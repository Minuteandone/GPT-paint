"""Full offline painting API."""
import colorsys
import copy
from drawing import Canvas as Drawing
from project import Project
from scene import Scene
from animation import Animation
from painting import Painting
from geometry import Geometry
from commands import AgentTools
from raster_core import rgba,over


class Canvas(AgentTools,Geometry,Painting,Animation,Scene,Project,Drawing):
    def ellipse(self,box,color,outline=None,width=1,samples=None,name=None,alignment="center",join="round"):
        color = self.palette.get(color,color) if isinstance(color,str) else color
        outline = self.palette.get(outline,outline) if isinstance(outline,str) else outline
        if name is not None:
            return self.add_object(name,[dict(op="ellipse",box=box,color=color,outline=outline,
                       width=width,samples=samples,alignment=alignment,join=join)],pivot=((box[0]+box[2])/2,(box[1]+box[3])/2))
        return super().ellipse(box,color,outline,width,samples,alignment=alignment,join=join)

    def rectangle(self,box,color,outline=None,width=1,samples=None,name=None,alignment="center",join="round"):
        color = self.palette.get(color,color) if isinstance(color,str) else color
        outline = self.palette.get(outline,outline) if isinstance(outline,str) else outline
        if name is not None:
            return self.add_object(name,[dict(op="rectangle",box=box,color=color,outline=outline,
                       width=width,samples=samples,alignment=alignment,join=join)],pivot=((box[0]+box[2])/2,(box[1]+box[3])/2))
        return super().rectangle(box,color,outline,width,samples,alignment=alignment,join=join)

    def path(self,commands,color=None,outline=None,width=1,samples=None,name=None,alignment="center",join="round"):
        color = self.palette.get(color,color) if isinstance(color,str) else color
        outline = self.palette.get(outline,outline) if isinstance(outline,str) else outline
        if name is not None:
            return self.add_object(name,[dict(op="path",commands=commands,color=color,outline=outline,width=width,samples=samples,alignment=alignment,join=join)])
        return super().path(commands,color,outline,width,samples,alignment=alignment,join=join)

    def complementary(self,color):
        r,g,b,a = rgba(self.palette.get(color,color) if isinstance(color,str) else color)
        h,s,v = colorsys.rgb_to_hsv(r/255,g/255,b/255)
        return "#"+bytes([*(round(i*255) for i in colorsys.hsv_to_rgb((h+.5)%1,s,v)),a]).hex()

    def pixel(self,x,y,color,erase=False,coverage=1):
        if isinstance(color,str):
            color = self.palette.get(color,color)
        super().pixel(x,y,color,erase,coverage)

    def tag_layer(self,tags):
        self.layers[self.active]["tags"] = list(tags)

    def group_layers(self,name,indices):
        """Turn existing raster layers into editable parts under a single group."""
        import base64,zlib
        layers = [self.layers[i] for i in indices]
        if not layers or any("node" in l for l in layers) or len(set(indices))!=len(indices):
            raise ValueError("Select distinct raster layers")
        names = [name+"/"+l["name"] for l in layers]
        existing = {l["node"]["name"] for l in self.layers if "node" in l}
        if len(set(names))!=len(names) or existing.intersection(names+[name]):
            raise ValueError("Part names must be unique")
        self.add_object(name)
        for layer,part in zip(layers,names):
            node = copy.deepcopy(self._node(name))
            node.update(name=part,parent=name,opacity=layer["opacity"],visible=layer["visible"],
                        raster=base64.b64encode(zlib.compress(bytes(layer["pixels"]))).decode(),
                        raster_size=[self.width,self.height])
            layer["node"] = node
        self.refresh_objects()

    def merge_down(self):
        if self.active<1:
            raise ValueError("Choose a layer above the background")
        idx = self.active
        for layer in self.layers[idx-1:idx+1]:
            if "node" in layer:
                self.rasterize(layer["node"]["name"])
        lower,upper = self.layers[idx-1:idx+1]
        pixels = bytearray(self.width*self.height*4)
        for i in range(0,len(pixels),4):
            value = bytes(4)
            for l in (lower,upper):
                if l["visible"]:
                    alpha = self._alpha(l,i//4)
                    value = over(value,l["pixels"][i:i+4],alpha,l["mode"])
            pixels[i:i+4] = value
        lower.update(pixels=pixels,opacity=1,visible=True,mode="normal")
        lower.pop("mask",None)
        lower.pop("clip",None)
        lower.pop("keys",None)
        self.layers.pop(idx)
        self.active -= 1

    def duplicate(self):
        layer = self.layers[self.active]
        if "node" in layer:
            return self.duplicate_object(layer["node"]["name"],layer["node"]["name"]+" copy")
        self.layers.insert(self.active+1,copy.deepcopy(layer))
        self.active += 1
        self.layers[self.active].pop("id",None)
        self.layers[self.active]["name"] += " copy"

    def delete_layer(self):
        layer = self.layers[self.active]
        if "node" in layer:
            self.rasterize(layer["node"]["name"])
        super().delete_layer()

    def _geometry_update(self,old_size,basis,box=None,method="nearest"):
        """Carry auxiliary rasters and root coordinate systems through a canvas edit."""
        import base64,zlib
        from scene import compose,IDENTITY
        def change(data):
            tmp = Drawing(*old_size)
            tmp.pixels[:] = data
            if box is not None:
                tmp.crop(box)
            else:
                tmp.resize(self.width,self.height,method)
            return tmp.pixels
        for layer in self.layers:
            if "mask" in layer:
                mask = layer["mask"]
                pixels = bytearray(len(mask)*4)
                pixels[3::4] = mask
                layer["mask"] = change(pixels)[3::4]
            node = layer.get("node")
            if node is not None and node["parent"] is None:
                node["basis"] = compose(basis,node.get("basis",IDENTITY))
        for f in self.frames:
            if "project" in f:
                import io
                doc = type(self).load(io.BytesIO(base64.b64decode(f["project"])))
                if box is not None:
                    doc.crop(box)
                else:
                    doc.resize(self.width,self.height,method)
                f["project"] = doc._editable_frame()
            if "image" in f:
                src = zlib.decompressobj().decompress(base64.b64decode(f["image"]),4*old_size[0]*old_size[1]+1)
                if len(src)!=4*old_size[0]*old_size[1]:
                    raise ValueError("Invalid captured frame")
                f.update(image=base64.b64encode(zlib.compress(change(src))).decode(),size=[self.width,self.height])
        self._tiles.clear()
        self.refresh_objects()

    def resize(self,width,height,method="nearest"):
        old = self.width,self.height
        super().resize(width,height,method)
        self._geometry_update(old,(width/old[0],0,0,height/old[1],0,0),method=method)

    def crop(self,box):
        old = self.width,self.height
        super().crop(box)
        self._geometry_update(old,(1,0,0,1,-box[0],-box[1]),box)

    def configure(self,name=None,opacity=None,mode=None,visible=None):
        super().configure(name,opacity,mode,visible)
        layer = self.layers[self.active]
        if "node" in layer:
            changes = {k:v for k,v in (("opacity",opacity),("visible",visible)) if v is not None}
            if changes:
                self.edit_object(layer["node"]["name"],**changes)

    def smudge(self,points,radius=3,strength=.5):
        """Drag pigment along a stroke by picking up and mixing local neighborhoods."""
        if not 0<radius<=64 or not 0<=strength<=1:
            raise ValueError("Invalid smudge radius or strength")
        import math
        points = list(points)
        if len(points)<2:
            return
        x,y = (round(v) for v in points[0])
        offsets = [(u,v) for u in range(-radius,radius+1) for v in range(-radius,radius+1)
                   if u*u+v*v<=radius*radius]
        carried = {p:self.sample(x+p[0],y+p[1]) for p in offsets if self._inside(x+p[0],y+p[1])}
        for (a,b),(u,v) in zip(points,points[1:]):
            steps = max(1,math.ceil(math.hypot(u-a,v-b)))
            for step in range(1,steps+1):
                x,y = round(a+(u-a)*step/steps),round(b+(v-b)*step/steps)
                for off in offsets:
                    i,j = x+off[0],y+off[1]
                    if self._inside(i,j):
                        local = self.sample(i,j)
                        ink = carried.get(off,local)
                        weight = strength*(1-math.hypot(*off)/(radius+1))
                        self.pixel(i,j,ink,coverage=weight)
                        carried[off] = bytes(round(.75*m+.25*n) for m,n in zip(ink,local))

    def save_texture(self,box,path):
        w,h,data = self.copy_region(box)
        tile = type(self)(w,h)
        tile.pixels[:] = data
        tile.export(path)

    def load_texture(self,path):
        from image_tools import decode_png
        w,h,data = decode_png(path)
        for y in range(self.height):
            for x in range(self.width):
                i = 4*((y%h)*w+x%w)
                self.pixel(x,y,data[i:i+4])

    def object_info(self,name):
        layer = self._layer(name)
        node = layer["node"]
        info = self.layer_info(self.layers.index(layer))
        matrix,opacity,visible = self._world(name)
        info.update(parent=node["parent"],tags=node["tags"],world_matrix=list(matrix),
                    opacity=opacity,visible=visible,anchors={k:self.anchor(name,k) for k in node["anchors"]})
        return info
