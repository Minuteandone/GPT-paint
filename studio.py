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
    def ellipse(self,box,color,outline=None,width=1,samples=None,name=None):
        if name is not None:
            return self.add_object(name,[dict(op="ellipse",box=box,color=color,outline=outline,
                       width=width,samples=samples)],pivot=((box[0]+box[2])/2,(box[1]+box[3])/2))
        return super().ellipse(box,color,outline,width,samples)

    def rectangle(self,box,color,outline=None,width=1,samples=None,name=None):
        if name is not None:
            return self.add_object(name,[dict(op="rectangle",box=box,color=color,outline=outline,
                       width=width,samples=samples)],pivot=((box[0]+box[2])/2,(box[1]+box[3])/2))
        return super().rectangle(box,color,outline,width,samples)

    def path(self,commands,color=None,outline=None,width=1,samples=None,name=None):
        if name is not None:
            return self.add_object(name,[dict(op="path",commands=commands,color=color,outline=outline,width=width,samples=samples)])
        return super().path(commands,color,outline,width,samples)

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
                        raster=base64.b64encode(zlib.compress(layer["pixels"])).decode(),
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
