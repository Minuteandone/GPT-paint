"""Offline RGBA raster editor. Coordinates start at the top left."""
import argparse
import copy
import json
import math
import os
import struct
import tempfile
import zipfile
import zlib
from pathlib import Path


def rgba(value):
    if isinstance(value, str):
        s = value.removeprefix("#")
        if len(s) in (3, 4):
            s = "".join(c * 2 for c in s)
        if len(s) not in (6, 8):
            raise ValueError("Expected #RGB, #RGBA, #RRGGBB or #RRGGBBAA")
        value = bytes.fromhex(s)
    value = bytes(value)
    if len(value) == 3:
        return value + b"\xff"
    if len(value) != 4:
        raise ValueError("Expected RGB or RGBA")
    return value


def over(dst, src, opacity=1, mode="normal"):
    if src[3] == 0 or opacity == 0:
        return bytes(dst) if dst[3] else bytes(4)
    if mode == "normal" and src[3] == 255 and opacity == 1:
        return bytes(src)
    s = src[3] / 255 * opacity
    d = dst[3] / 255
    a = s + d * (1 - s)
    if not a:
        return bytes(4)
    result = []
    for x, y in zip(dst[:3], src[:3]):
        blend = y
        if mode == "multiply":
            blend = x * y / 255
        elif mode == "screen":
            blend = 255 - (255 - x) * (255 - y) / 255
        elif mode == "overlay":
            blend = 2*x*y/255 if x<128 else 255-2*(255-x)*(255-y)/255
        elif mode == "add":
            blend = min(255,x+y)
        elif mode == "darken":
            blend = min(x,y)
        elif mode == "lighten":
            blend = max(x,y)
        elif mode == "difference":
            blend = abs(x-y)
        result.append(round((s * ((1-d)*y + d*blend) + d*(1-s)*x) / a))
    return bytes(result + [round(255*a)])


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


class Canvas:
    def __init__(self, width, height, background="#0000"):
        if not all(isinstance(n,int) and n>0 for n in (width,height)) or width*height > 16777216:
            raise ValueError("Canvas dimensions must be positive")
        self.width, self.height = width, height
        self.layers = []
        self.active = 0
        self.selection = None
        self.add_layer("Background", background)
        self._undo, self._redo = [], []

    def resolve_color(self,value):
        if isinstance(value,str):
            value = getattr(self,"palette",{}).get(value,value)
        return rgba(value)

    def add_layer(self, name, color="#0000"):
        if (len(self.layers)+1)*self.width*self.height*4 > 256*1024**2:
            raise ValueError("Layer memory budget exceeded")
        self.layers.append(dict(name=name, opacity=1, visible=True, mode="normal",
                                pixels=bytearray(self.resolve_color(color) * (self.width*self.height))))
        self.active = len(self.layers)-1
        return self.active

    @property
    def pixels(self):
        return self.layers[self.active]["pixels"]

    def _state(self):
        return copy.deepcopy((self.width, self.height, self.layers, self.active, self.selection))

    def checkpoint(self):
        """Mark the start of an undoable group of edits."""
        self._undo.append(self._state())
        self._redo.clear()

    def _restore(self, source, target):
        if not source:
            return False
        target.append(self._state())
        self.width, self.height, self.layers, self.active, self.selection = source.pop()
        return True

    def undo(self):
        return self._restore(self._undo, self._redo)

    def redo(self):
        return self._restore(self._redo, self._undo)

    def select(self, box=None):
        """Select a rectangle (left, top, right, bottom), upper bounds exclusive."""
        self.selection = tuple(box) if box is not None else None

    def _inside(self, x, y):
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        if self.selection is None:
            return True
        l, t, r, b = self.selection
        return l <= x < r and t <= y < b

    def sample(self, x, y, merged=False):
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError((x, y))
        i = 4*(y*self.width+x)
        if not merged:
            return bytes(self.pixels[i:i+4])
        dst = bytes(4)
        for layer in self.layers:
            if layer["visible"]:
                dst = over(dst, layer["pixels"][i:i+4], layer["opacity"], layer["mode"])
        return dst

    def pixel(self, x, y, color, erase=False, coverage=1):
        if not self._inside(x, y):
            return
        c = self.resolve_color(color)
        i = 4*(y*self.width+x)
        p = self.pixels
        if erase:
            p[i+3] = round(p[i+3]*(1-coverage*c[3]/255))
        else:
            p[i:i+4] = over(p[i:i+4], c, coverage)

    def stroke(self, points, color, width=1, softness=0, erase=False):
        """Round brush with antialiased edges. One stroke applies opacity once."""
        if width <= 0 or not 0 <= softness <= 1:
            raise ValueError("Invalid brush width or softness")
        points = list(points)
        mask = {}
        radius = width/2
        for (x,y), (u,v) in zip(points, points[1:] or points):
            dx, dy = u-x, v-y
            length = dx*dx + dy*dy
            reach = radius + .5
            for j in range(max(0, math.floor(min(y,v)-reach)), min(self.height, math.ceil(max(y,v)+reach)+1)):
                # Only visit the portion of a long diagonal near this scanline.
                if dy:
                    near, far = sorted(((j-reach-y)/dy, (j+reach-y)/dy))
                    start = x + dx*max(0,min(1,near))
                    end = x + dx*max(0,min(1,far))
                else:
                    start,end = x,u
                left = max(0, math.floor(min(start,end)-reach))
                right = min(self.width, math.ceil(max(start,end)+reach)+1)
                for i in range(left,right):
                    t = max(0, min(1, ((i-x)*dx+(j-y)*dy)/length)) if length else 0
                    distance = math.hypot(i-x-t*dx, j-y-t*dy)
                    amount = min(1, (radius+.5-distance)/max(1, radius*softness))
                    if amount > mask.get((i,j), 0):
                        mask[i,j] = amount
        for (i,j), amount in mask.items():
            self.pixel(i, j, color, erase, amount)

    def polygon(self, points, color):
        """Even-odd scanline fill."""
        points = list(points)
        if len(points) < 3:
            raise ValueError("Polygon requires three vertices")
        for y in range(max(0, math.floor(min(p[1] for p in points))),
                       min(self.height, math.ceil(max(p[1] for p in points)))):
            row = y + .5
            hits = []
            for (x,a), (u,b) in zip(points, points[1:]+points[:1]):
                if min(a,b) <= row < max(a,b):
                    hits.append(x+(row-a)*(u-x)/(b-a))
            hits.sort()
            for left, right in zip(hits[::2], hits[1::2]):
                for x in range(max(0, math.ceil(left-.5)), min(self.width, math.ceil(right-.5))):
                    self.pixel(x, y, color)

    def rectangle(self, box, color):
        l,t,r,b = box
        self.polygon([(l,t),(r,t),(r,b),(l,b)], color)

    def ellipse(self, box, color):
        l,t,r,b = box
        if r <= l or b <= t:
            return
        for y in range(max(0,math.floor(t)), min(self.height,math.ceil(b))):
            for x in range(max(0,math.floor(l)), min(self.width,math.ceil(r))):
                if ((2*x+1-l-r)/(r-l))**2 + ((2*y+1-t-b)/(b-t))**2 <= 1:
                    self.pixel(x,y,color)

    def fill(self, x, y, color, tolerance=0):
        if not self._inside(x,y):
            return
        original = self.sample(x,y)
        visited = bytearray(self.width*self.height)
        stack = [(x,y)]
        def matches(u,v):
            return self._inside(u,v) and not visited[v*self.width+u] and all(
                abs(a-b)<=tolerance for a,b in zip(original,self.sample(u,v)))
        while stack:
            u,v = stack.pop()
            if not matches(u,v):
                continue
            while matches(u-1,v):
                u -= 1
            above = below = False
            while matches(u,v):
                visited[v*self.width+u] = 1
                self.pixel(u,v,color)
                up,down = matches(u,v-1),matches(u,v+1)
                if up and not above:
                    stack.append((u,v-1))
                if down and not below:
                    stack.append((u,v+1))
                above,below = up,down
                u += 1

    def gradient(self, start, end, colors, radial=False):
        a,b = map(self.resolve_color, colors)
        x,y = start
        dx,dy = end[0]-x,end[1]-y
        length = dx*dx+dy*dy
        if not length:
            raise ValueError("Gradient needs distinct endpoints")
        for j in range(self.height):
            for i in range(self.width):
                t = (math.hypot(i-x,j-y)/math.sqrt(length) if radial else
                     ((i-x)*dx+(j-y)*dy)/length)
                t = max(0,min(1,t))
                self.pixel(i,j,bytes(round(u+(v-u)*t) for u,v in zip(a,b)))

    def copy_region(self, box):
        l,t,r,b = box
        if not (0 <= l < r <= self.width and 0 <= t < b <= self.height):
            raise ValueError("Copy region outside canvas")
        return (r-l,b-t,b"".join(self.pixels[4*(y*self.width+l):4*(y*self.width+r)]
                                 for y in range(t,b)))

    def paste(self, region, x, y):
        w,h,data = region
        for j in range(h):
            for i in range(w):
                k = 4*(j*w+i)
                self.pixel(x+i,y+j,data[k:k+4])

    def render(self):
        return b"".join(self.sample(x,y,True) for y in range(self.height) for x in range(self.width))

    def export(self, path):
        data = self.render()
        stride = self.width*4
        rows = b"".join(b"\0"+data[i:i+stride] for i in range(0,len(data),stride))
        header = struct.pack(">IIBBBBB", self.width,self.height,8,6,0,0,0)
        Path(path).write_bytes(b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR",header)
                               +png_chunk(b"IDAT",zlib.compress(rows))+png_chunk(b"IEND",b""))

    def save(self, path):
        path = Path(path)
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as archive:
                meta = []
                for i, layer in enumerate(self.layers):
                    archive.writestr(f"{i}.rgba", layer["pixels"])
                    meta.append({k:v for k,v in layer.items() if k != "pixels"})
                archive.writestr("project.json",json.dumps(dict(version=1,width=self.width,
                    height=self.height,active=self.active,selection=self.selection,layers=meta)))
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)

    @classmethod
    def load(cls, path):
        with zipfile.ZipFile(path) as archive:
            m = json.loads(archive.read("project.json"))
            if m["version"] != 1:
                raise ValueError("Unknown project format")
            doc = cls(m["width"],m["height"])
            doc.layers = m["layers"]
            for i, layer in enumerate(doc.layers):
                data = archive.read(f"{i}.rgba")
                if len(data) != doc.width*doc.height*4:
                    raise ValueError("Invalid layer size")
                layer["pixels"] = bytearray(data)
            doc.active = m["active"]
            doc.select(m["selection"])
            return doc
