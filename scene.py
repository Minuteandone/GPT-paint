"""Editable named raster parts with hierarchical affine transforms."""
import base64
import copy
import json
import math
import zlib
from pathlib import Path
from drawing import Canvas as Drawing
from raster_core import rgba

IDENTITY = (1,0,0,1,0,0)


def compose(m,n):
    a,b,c,d,x,y = m
    e,f,g,h,u,v = n
    return a*e+c*f,b*e+d*f,a*g+c*h,b*g+d*h,a*u+c*v+x,b*u+d*v+y


def point(m,p):
    a,b,c,d,x,y = m
    return a*p[0]+c*p[1]+x,b*p[0]+d*p[1]+y


def inverse(m):
    a,b,c,d,x,y = m
    det = a*d-b*c
    if abs(det)<1e-12:
        raise ValueError("Singular transform")
    return d/det,-b/det,-c/det,a/det,(c*y-d*x)/det,(b*x-a*y)/det


def pose(x=0,y=0,angle=0,sx=1,sy=1,pivot=(0,0)):
    a = math.radians(angle)
    c,s = math.cos(a),math.sin(a)
    px,py = pivot
    return (c*sx,s*sx,-s*sy,c*sy,x+px-c*sx*px+s*sy*py,y+py-s*sx*px-c*sy*py)


def local_geometry(commands,width,height):
    """Extend the local coordinate plane to include off-canvas control points."""
    xs,ys = [0,width],[0,height]
    for cmd in commands:
        coordinates = []
        for key in ("box","points","controls","commands","start","end"):
            if key not in cmd:
                continue
            value = cmd[key]
            if key in ("box","start","end"):
                coordinates.extend(zip(value[::2],value[1::2]))
            elif key=="commands":
                for op,*vals in value:
                    coordinates.extend(zip(vals[::2],vals[1::2]))
            else:
                coordinates.extend(value)
        if "x" in cmd and "y" in cmd:
            coordinates.append((cmd["x"],cmd["y"]))
        margin = math.ceil(cmd.get("width",1))+1
        for x,y in coordinates:
            xs.extend((math.floor(x)-margin,math.ceil(x)+margin))
            ys.extend((math.floor(y)-margin,math.ceil(y)+margin))
    l,t = min(xs),min(ys)
    if l==0 and t==0:
        return 0,0,max(xs),max(ys),commands
    shifted = copy.deepcopy(commands)
    def shift_values(values):
        return [v-(l if i%2==0 else t) for i,v in enumerate(values)]
    for cmd in shifted:
        for key in ("box","start","end"):
            if key in cmd:
                cmd[key] = shift_values(cmd[key])
        for key in ("points","controls"):
            if key in cmd:
                cmd[key] = [shift_values(p) for p in cmd[key]]
        if "commands" in cmd:
            cmd["commands"] = [[op,*shift_values(v)] for op,*v in cmd["commands"]]
        if "x" in cmd:
            cmd["x"] -= l
            cmd["y"] -= t
    return l,t,max(xs)-l,max(ys)-t,shifted


class Object:
    def __init__(self,canvas,name):
        self.canvas,self.name = canvas,name

    def move(self,dx=0,dy=0):
        n = self.canvas._node(self.name)
        return self.canvas.edit_object(self.name,x=n["x"]+dx,y=n["y"]+dy)

    def rotate(self,angle):
        return self.canvas.edit_object(self.name,angle=self.canvas._node(self.name)["angle"]+angle)

    def recolor(self,color):
        return self.canvas.edit_object(self.name,tint=color)

    def replace(self,commands):
        if commands and not isinstance(commands[0],dict):
            prior = self.canvas._node(self.name)["commands"]
            style = next((cmd for cmd in prior if cmd["op"]=="path"),{})
            commands = [dict(style,op="path",commands=commands,color=style.get("color","#fff"))]
        return self.canvas.edit_object(self.name,commands=commands)

    def duplicate(self,name):
        return self.canvas.duplicate_object(self.name,name)

    def rasterize(self):
        self.canvas.rasterize(self.name)


class Scene:
    def _layer(self,name):
        for layer in self.layers:
            if layer.get("node",{}).get("name")==name:
                return layer
        raise ValueError(f"Unknown object {name!r}")

    def _node(self,name):
        return self._layer(name)["node"]

    def object(self,name):
        self._node(name)
        return Object(self,name)

    def _object_commands(self,commands):
        commands = copy.deepcopy(list(commands))
        for command in commands:
            for key in ("color","outline"):
                if command.get(key) is not None:
                    command[key] = "#"+self.resolve_color(command[key]).hex()
            if "colors" in command:
                command["colors"] = ["#"+self.resolve_color(v).hex() for v in command["colors"]]
        return commands

    def add_object(self,name,commands=(),parent=None,pivot=(0,0),anchors=None,tags=()):
        if not name or any(l.get("node",{}).get("name")==name for l in self.layers):
            raise ValueError("Object needs a unique name")
        if parent is not None:
            self._node(parent)
        commands = self._object_commands(commands)
        previous = self.active
        self.add_layer(name)
        self.layers[-1]["node"] = dict(name=name,parent=parent,commands=list(commands),
            source_size=[self.width,self.height],pivot=list(pivot),anchors=dict(anchors or {}),tags=list(tags),x=0,y=0,sx=1,sy=1,
            angle=0,opacity=1,visible=True,tint=None,attachment=None,keys={})
        try:
            self.refresh_objects()
        except Exception:
            self.layers.pop()
            self.active = previous
            raise
        return Object(self,name)

    def _world(self,name,trail=()):
        if name in trail:
            raise ValueError("Object parenting cycle")
        n = self._node(name)
        matrix = pose(**{k:n[k] for k in ("x","y","angle","sx","sy","pivot")})
        opacity,visible = n["opacity"],n["visible"]
        if n["parent"] is not None:
            parent,alpha,shown = self._world(n["parent"],trail+(name,))
            if n["attachment"]:
                xy = self._node(n["parent"])["anchors"][n["attachment"]]
                parent = compose(parent,(1,0,0,1,*xy))
            matrix = compose(parent,matrix)
            opacity *= alpha
            visible = visible and shown
        matrix = compose(n.get("basis",IDENTITY),matrix)
        return matrix,opacity,visible

    def anchor(self,name,anchor):
        return point(self._world(name)[0],self._node(name)["anchors"][anchor])

    def edit_object(self,name,**changes):
        node = self._node(name)
        if set(changes)-set(node) or {"name","keys"} & set(changes):
            raise ValueError("Unknown or immutable object property")
        if not 0<=changes.get("opacity",1)<=1 or any(changes.get(k,1)==0 for k in ("sx","sy")):
            raise ValueError("Invalid object opacity or scale")
        if "commands" in changes:
            changes["commands"] = self._object_commands(changes["commands"])
        if changes.get("tint") is not None:
            changes["tint"] = "#"+self.resolve_color(changes["tint"]).hex()
        old = node.copy()
        node.update(copy.deepcopy(changes))
        try:
            self.refresh_objects()
        except Exception:
            node.clear()
            node.update(old)
            self.refresh_objects()
            raise
        return Object(self,name)

    def refresh_objects(self):
        cache = self.__dict__.setdefault("_object_cache",{})
        alive = set()
        for layer in self.layers:
            n = layer.get("node")
            if not n:
                continue
            matrix,opacity,visible = self._world(n["name"])
            sw,sh = n.get("source_size",(self.width,self.height))
            fingerprint = (matrix,sw,sh,self.width,self.height,self.quality,n["tint"],
                           json.dumps(n["commands"],sort_keys=True),n.get("raster"))
            alive.add(n["name"])
            previous = cache.get(n["name"])
            if previous and previous[0] is layer and previous[1]==fingerprint:
                layer.update(opacity=opacity,visible=visible)
                continue
            left,top,sw,sh,commands = local_geometry(n["commands"],sw,sh)
            matrix = compose(matrix,(1,0,0,1,left,top))
            local = Drawing(sw,sh)
            local.quality = self.quality
            if "raster" in n:
                w,h = n["raster_size"]
                raw = zlib.decompressobj().decompress(base64.b64decode(n["raster"]),4*w*h+1)
                if len(raw)!=4*w*h:
                    raise ValueError("Invalid object raster")
                local.paste((w,h,raw),-left,-top)
            for cmd in commands:
                args = dict(cmd)
                op = args.pop("op")
                if op not in ("ellipse","rectangle","polygon","path","stroke","curve","text","pixel","gradient","fill"):
                    raise ValueError(f"Unsupported object command {op}")
                getattr(local,op)(**args)
            src = local.pixels
            if n["tint"]:
                color = rgba(n["tint"])
                for i in range(0,len(src),4):
                    if src[i+3]:
                        src[i:i+4] = color[:3]+bytes([round(src[i+3]*color[3]/255)])
            if matrix != IDENTITY or (sw,sh)!=(self.width,self.height):
                inv = inverse(matrix)
                dst = bytearray(4*self.width*self.height)
                for y in range(self.height):
                    for x in range(self.width):
                        u,v = map(math.floor,point(inv,(x+.5,y+.5)))
                        if 0<=u<sw and 0<=v<sh:
                            i,j = 4*(y*self.width+x),4*(v*sw+u)
                            dst[i:i+4] = src[j:j+4]
                src = dst
            layer.update(pixels=src,opacity=opacity,visible=visible)
            cache[n["name"]] = layer,fingerprint
        for key in set(cache)-alive:
            del cache[key]

    def duplicate_object(self,source,name):
        nodes = [copy.deepcopy(l["node"]) for l in self.layers if "node" in l]
        def clone(old,new,parent):
            n = copy.deepcopy(next(n for n in nodes if n["name"]==old))
            self.add_object(new,parent=parent)
            n.update(name=new,parent=parent)
            self.layers[-1]["node"] = n
            for child in nodes:
                if child["parent"]==old:
                    clone(child["name"],new+"/"+child["name"],new)
        count,active = len(self.layers),self.active
        try:
            clone(source,name,self._node(source)["parent"])
            self.refresh_objects()
        except Exception:
            del self.layers[count:]
            self.active = active
            raise
        return self.object(name)

    def rasterize(self,name):
        # A rig parent must retain its transform until its children are baked.
        for layer in list(self.layers):
            if layer.get("node",{}).get("parent")==name:
                self.rasterize(layer["node"]["name"])
        self._layer(name).pop("node")
        self.__dict__.get("_object_cache",{}).pop(name,None)

    def align_objects(self,names,axis="x",distribute=False):
        if axis not in ("x","y") or not names:
            raise ValueError("Expected names and an x or y axis")
        k = int(axis=="y")
        centers = []
        for name in names:
            layer = self._layer(name)
            center = self.layer_info(self.layers.index(layer),colors=0)["centroid"]
            if center is None:
                raise ValueError("Cannot align an empty object")
            centers.append(center[k])
        for i,name in enumerate(names):
            target = ((min(centers)+(max(centers)-min(centers))*i/max(1,len(names)-1))
                      if distribute else sum(centers)/len(names))
            delta = target-centers[i]
            node = self._node(name)
            matrix = self._world(node["parent"])[0] if node["parent"] else IDENTITY
            a,b,c,d,_,_ = inverse(matrix)
            self.object(name).move((c if k else a)*delta,(d if k else b)*delta)

    def save_asset(self,name,path):
        nodes = [l["node"] for l in self.layers if "node" in l]
        def subtree(root):
            return [self._node(root)]+[n for child in nodes if child["parent"]==root for n in subtree(child["name"])]
        data = copy.deepcopy(subtree(name))
        data[0].update(parent=None,attachment=None)
        Path(path).write_text(json.dumps(data),encoding="utf-8")

    def load_asset(self,path,prefix=""):
        nodes = json.loads(Path(path).read_text(encoding="utf-8"))
        count,active = len(self.layers),self.active
        try:
            for n in nodes:
                n["name"] = prefix+n["name"]
                if n["parent"] is not None:
                    n["parent"] = prefix+n["parent"]
                self.add_object(n["name"],parent=n["parent"])
                self.layers[-1]["node"] = n
            self.refresh_objects()
        except Exception:
            del self.layers[count:]
            self.active = active
            raise
