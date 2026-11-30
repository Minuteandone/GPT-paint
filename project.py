"""Versioned project archives, compressed edit history and cached tile composites."""
import hashlib
import struct
import zlib
from history import Snapshot, WeakValueDictionary
from sparse import SparseRaster
from raster_core import png_chunk
import io
import json
import os
import time
import tempfile
import zipfile
from pathlib import Path
from raster_core import over, rgba

MAX_BYTES = 256*1024**2


class Project:
    def __init__(self,width,height,background="#0000",quality=4):
        if quality not in (1,2,4,8):
            raise ValueError("quality must be 1, 2, 4 or 8")
        self.quality = quality
        self.palette = {}
        self.brushes = {}
        self.fonts = {}
        self.frames = []
        self.loop = 0
        self._tiles = {}
        self._history_tiles = WeakValueDictionary()
        self.render_seconds = 0
        super().__init__(width,height,background)

    def _archive(self,target,history):
        with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as z:
            layers = []
            for i,layer in enumerate(self.layers):
                layers.append({k:v for k,v in layer.items() if k not in ("pixels","mask")})
                pixels = layer["pixels"]
                if isinstance(pixels,SparseRaster):
                    layers[-1]["sparse_blocks"] = list(pixels.blocks)
                    for n,block in pixels.blocks.items():
                        z.writestr(f"{i}/{n}.block",block)
                else:
                    z.writestr(f"{i}.rgba",pixels)
                if "mask" in layer:
                    z.writestr(f"{i}.mask",layer["mask"])
            meta = dict(version=2,width=self.width,height=self.height,active=self.active,
                        selection=self.selection,layers=layers,quality=self.quality,
                        palette=self.palette,brushes=self.brushes,fonts=self.fonts,frames=self.frames,loop=self.loop)
            z.writestr("project.json",json.dumps(meta))
            if history:
                w,h = self.width,self.height
                ratio = min(1,96/max(w,h))
                tw,th = max(1,round(w*ratio)),max(1,round(h*ratio))
                rows = b"".join(b"\0"+b"".join(self._compose(4*((j*h//th)*w+x*w//tw)) for x in range(tw)) for j in range(th))
                header = struct.pack(">IIBBBBB",tw,th,8,6,0,0,0)
                z.writestr("thumbnail.png",b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR",header)+png_chunk(b"IDAT",zlib.compress(rows))+png_chunk(b"IEND",b""))
                for key,stack in (("undo",self._undo),("redo",self._redo)):
                    for i,data in enumerate(stack):
                        z.writestr(f"{key}/{i}",data.encode(),zipfile.ZIP_STORED)

    def _snapshot(self):
        buf = io.BytesIO()
        self._archive(buf,False)
        return Snapshot(buf.getvalue(),self._history_tiles)

    def checkpoint(self):
        self._undo.append(self._snapshot())
        self._redo.clear()
        while len(self._undo)>1 and (len(self._undo)>32 or sum(map(len,self._undo))>64*1024**2):
            self._undo.pop(0)

    def _restore(self,source,target):
        if not source:
            return False
        restored = type(self).load(io.BytesIO(source[-1].encode()))
        target.append(self._snapshot())
        source.pop()
        undo,redo,pool = self._undo,self._redo,self._history_tiles
        self.__dict__.update(restored.__dict__)
        self._undo,self._redo,self._history_tiles = undo,redo,pool
        return True

    def save(self,path):
        with tempfile.NamedTemporaryFile(dir=Path(path).parent,delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            self._archive(temp,True)
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)

    @classmethod
    def load(cls,path):
        with zipfile.ZipFile(path) as z:
            if sum(e.file_size for e in z.infolist())>2*MAX_BYTES:
                raise ValueError("Project exceeds memory budget")
            m = json.loads(z.read("project.json"))
            if m["version"] not in (1,2):
                raise ValueError("Unsupported project version")
            c = cls(m["width"],m["height"],quality=m.get("quality",1))
            count = c.width*c.height
            layers = m["layers"]
            if not layers or count*4*len(layers)>MAX_BYTES or not 0<=m["active"]<len(layers):
                raise ValueError("Invalid project layers")
            for i,layer in enumerate(layers):
                for key,suffix,size in (("pixels","rgba",count*4),("mask","mask",count)):
                    name = f"{i}.{suffix}"
                    if key=="pixels" and "sparse_blocks" in layer:
                        pixels = SparseRaster(b"")
                        pixels.length = size
                        for n in layer.pop("sparse_blocks"):
                            if not isinstance(n,int) or not 0<=n*pixels.block_size<size:
                                raise ValueError("Invalid sparse tile")
                            block = z.read(f"{i}/{n}.block")
                            if len(block)!=min(size-n*pixels.block_size,pixels.block_size):
                                raise ValueError("Invalid sparse tile length")
                            pixels.blocks[n] = bytearray(block)
                        layer[key] = pixels
                        continue
                    if key=="mask" and name not in z.namelist():
                        continue
                    if z.getinfo(name).file_size!=size:
                        raise ValueError("Invalid raster length")
                    layer[key] = bytearray(z.read(name))
            c.layers,c.active,c.selection = layers,m["active"],m["selection"]
            for field in ("palette","brushes","fonts","frames","loop"):
                if field in m:
                    setattr(c,field,m[field])
            for key,stack in (("undo",c._undo),("redo",c._redo)):
                names = [n for n in z.namelist() if n.startswith(key+"/")]
                stack.extend(Snapshot(z.read(n),c._history_tiles) for n in sorted(names,key=lambda s:int(s.split("/")[1])))
            return c

    def set_mask(self,index=None,invert=False):
        layer = self.layers[self.active]
        if index is None:
            layer.pop("mask",None)
        else:
            a = self.layers[index]["pixels"][3::4]
            layer["mask"] = bytearray(255-v for v in a) if invert else a

    def select_polygon(self,points):
        if len(points)<3:
            raise ValueError("Need at least three vertices")
        self.selection = {"polygon":[list(p) for p in points]}

    def _inside(self,x,y):
        if not isinstance(self.selection,dict):
            return super()._inside(x,y)
        if not 0<=x<self.width or not 0<=y<self.height:
            return False
        pts = self.selection["polygon"]
        hits = 0
        for (a,b),(u,v) in zip(pts,pts[1:]+pts[:1]):
            if min(b,v)<=y+.5<max(b,v) and x+.5<a+(y+.5-b)*(u-a)/(v-b):
                hits += 1
        return bool(hits%2)

    def clip_to(self,index=None):
        """Use the current alpha of another raster layer as a live clipping mask."""
        import uuid
        layer = self.layers[self.active]
        if index is None:
            layer.pop("clip",None)
            return
        other = self.layers[index]
        if other is layer:
            raise ValueError("A layer cannot clip itself")
        layer["clip"] = other.setdefault("id",uuid.uuid4().hex)

    def _alpha(self,layer,i):
        alpha = layer["opacity"]
        if "mask" in layer:
            alpha *= layer["mask"][i]/255
        if "clip" in layer:
            source = next((l for l in self.layers if l.get("id")==layer["clip"]),None)
            alpha *= source["pixels"][4*i+3]/255 if source is not None else 0
        return alpha

    def _compose(self,k):
        dst = bytes(4)
        for layer in self.layers:
            if layer["visible"]:
                opacity = self._alpha(layer,k//4)
                dst = over(dst,layer["pixels"][k:k+4],opacity,layer["mode"])
        return dst

    def sample(self,x,y,merged=False):
        if merged and 0<=x<self.width and 0<=y<self.height:
            return self._compose(4*(y*self.width+x))
        return super().sample(x,y,merged)

    def render(self,backend="python"):
        if backend=="numpy":
            from accelerated import render_numpy
            return render_numpy(self)
        if backend!="python":
            raise ValueError("Unknown renderer backend")
        start = time.perf_counter()
        result = bytearray(self.width*self.height*4)
        # Hash horizontal strips to catch direct edits through the public pixel buffer.
        for y in range(0,self.height,8):
            a,b = y*self.width,min(y+8,self.height)*self.width
            digest = hashlib.blake2b(digest_size=16)
            for layer in self.layers:
                if layer["visible"]:
                    if "clip" in layer:
                        src = next((l for l in self.layers if l.get("id")==layer["clip"]),None)
                        if src is not None:
                            digest.update(src["pixels"][4*a+3:4*b:4])
                    digest.update(str((layer["mode"],layer["opacity"],"mask" in layer)).encode())
                    digest.update(layer["pixels"][4*a:4*b])
                    if "mask" in layer:
                        digest.update(memoryview(layer["mask"])[a:b])
            key = (self.width,b-a,digest.digest())
            cached = self._tiles.get(y)
            if cached is None or cached[0]!=key:
                cached = key,b"".join(self._compose(4*i) for i in range(a,b))
                self._tiles[y] = cached
            result[4*a:4*b] = cached[1]
        self.render_seconds = time.perf_counter()-start
        return bytes(result)

    def name_color(self,name,color):
        self.palette[name] = "#"+self.resolve_color(color).hex()

    def extract_palette(self,colors=8):
        return [c for c,n in self.layer_info(colors=colors)["dominant_colors"]]

    def replace_color(self,original,color,all_layers=False):
        old,new = self.resolve_color(original),self.resolve_color(color)
        for layer in (self.layers if all_layers else [self.layers[self.active]]):
            p = layer["pixels"]
            for i in range(0,len(p),4):
                if p[i:i+4]==old:
                    p[i:i+4] = new

    def statistics(self):
        return dict(layers=len(self.layers),frames=len(self.frames),
                    raster_bytes=sum((sum(map(len,l["pixels"].blocks.values())) if isinstance(l["pixels"],SparseRaster) else len(l["pixels"]))+len(l.get("mask",())) for l in self.layers),
                    history_bytes=sum(len(tile.data) for tile in self._history_tiles.values()),last_render_seconds=self.render_seconds)

    def compact_layer(self):
        """Keep only occupied 4 KiB blocks until a whole-layer edit replaces the buffer."""
        from sparse import SparseRaster
        layer = self.layers[self.active]
        if not isinstance(layer["pixels"],SparseRaster):
            layer["pixels"] = SparseRaster(layer["pixels"])

    def project_thumbnail(self,path):
        """Extract the stored PNG thumbnail without opening any layer raster."""
        with zipfile.ZipFile(path) as archive:
            return archive.read("thumbnail.png")
