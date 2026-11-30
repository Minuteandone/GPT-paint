"""Frame timeline with object and raster-layer tracks, GIF89a and APNG encoders."""
import base64
import copy
import io
import zipfile
import math
import struct
import zlib
from pathlib import Path
from raster_core import png_chunk
from scene import pose, point, inverse

PROPERTIES = {"x","y","sx","sy","angle","opacity","visible"}


def evaluate(track,frame,property_name=None):
    keys = sorted((int(f),v) for f,v in track.items())
    if frame<=keys[0][0]:
        return keys[0][1][0]
    for (a,(left,easing)),(b,(right,_)) in zip(keys,keys[1:]):
        if frame<b:
            t = (frame-a)/(b-a)
            if easing=="step" or isinstance(left,bool):
                t = 0
            elif easing=="smooth":
                t = t*t*(3-2*t)
            if property_name in ("sx","sy") and (left<0)!=(right<0):
                # Interpolate size continuously and flip orientation at the midpoint.
                magnitude = abs(left)*(1-t)+abs(right)*t
                return math.copysign(magnitude,left if t<.5 else right)
            return left+(right-left)*t
    return keys[-1][1][0]


def gif_indices(data):
    # Reserve index 0 for transparency; a 6x7x6 palette fills indices 1..252.
    return bytes(0 if data[i+3]<128 else 1+42*round(data[i]*5/255)
                 +6*round(data[i+1]*6/255)+round(data[i+2]*5/255)
                 for i in range(0,len(data),4))


def gif_blocks(indices):
    # Literal LZW with periodic resets keeps code width at nine bits.
    codes = (code for i in range(0,len(indices),240) for code in (256,*indices[i:i+240]))
    buf = bytearray()
    acc = bits = 0
    from itertools import chain
    for code in chain(codes,[257]):
        acc |= code<<bits
        bits += 9
        while bits>=8:
            buf.append(acc&255)
            acc >>= 8
            bits -= 8
    if bits:
        buf.append(acc)
    return b"".join(bytes([len(buf[i:i+255])])+buf[i:i+255] for i in range(0,len(buf),255))+b"\0"


class Animation:
    def _editable_frame(self):
        doc = type(self)(self.width,self.height,quality=self.quality)
        doc.layers = self.layers
        doc.active,doc.selection = self.active,self.selection
        doc.fonts,doc.brushes,doc.palette = self.fonts,self.brushes,self.palette
        stream = io.BytesIO()
        doc._archive(stream,False)
        return base64.b64encode(stream.getvalue()).decode()

    def open_frame(self,frame):
        spec = self.frames[frame]
        if "project" in spec:
            return type(self).load(io.BytesIO(base64.b64decode(spec["project"])))
        if "image" in spec:
            return self._flat(self.frame_image(frame))
        return self._pose(frame)

    def edit_frame(self,frame,commands):
        doc = self.open_frame(frame)
        results = doc.batch(commands)
        if (doc.width,doc.height)!=(self.width,self.height):
            raise ValueError("Edited frame must retain timeline dimensions")
        self.frames[frame] = {"duration":self.frames[frame]["duration"],"project":doc._editable_frame()}
        return results

    def add_frame(self,duration=100,capture=False):
        if not isinstance(duration,int) or not 1<=duration<=65535 or len(self.frames)>=4096:
            raise ValueError("Expected 1–65535 milliseconds and at most 4096 frames")
        frame = {"duration":duration}
        if capture:
            frame["project"] = self._editable_frame()
        self.frames.append(frame)
        return len(self.frames)-1

    def keyframe(self,target,frame,values,easing="linear"):
        if not isinstance(frame,int) or not 0<=frame<len(self.frames) or easing not in ("linear","smooth","step"):
            raise ValueError("Invalid keyframe or easing")
        if not values or set(values)-PROPERTIES:
            raise ValueError("Unknown keyframe property")
        layer = self.layers[target] if isinstance(target,int) else self._layer(target)
        for prop,value in values.items():
            if not isinstance(value,(float,int)) or not math.isfinite(value) or (prop in ("sx","sy") and value==0) or (prop=="opacity" and not 0<=value<=1):
                raise ValueError("Invalid keyframe value")
        tracks = layer.get("node",layer).setdefault("keys",{})
        for prop,value in values.items():
            tracks.setdefault(prop,{})[str(frame)] = [value,easing]

    def frame_image(self,frame):
        spec = self.frames[frame]
        if "project" in spec:
            return self.open_frame(frame).render()
        if "image" in spec:
            if spec["size"]!=[self.width,self.height]:
                raise ValueError("Captured frame dimensions differ from canvas")
            raw = zlib.decompressobj().decompress(base64.b64decode(spec["image"]),self.width*self.height*4+1)
            if len(raw)!=self.width*self.height*4:
                raise ValueError("Invalid frame pixels")
            return raw
        return self._pose(frame).render()

    def _pose(self,frame):
        # Evaluate a disposable pose. Rendering a preview never edits the project.
        doc = type(self)(self.width,self.height,quality=self.quality)
        doc.layers = copy.deepcopy(self.layers)
        for idx,layer in enumerate(doc.layers):
            node = layer.get("node",layer)
            values = {p:evaluate(track,frame,p) for p,track in node.get("keys",{}).items()}
            if "node" in layer:
                node.update(values)
            else:
                for prop in ("visible","opacity"):
                    if prop in values:
                        layer[prop] = values.pop(prop)
                if values:
                    dx,dy = values.pop("x",0),values.pop("y",0)
                    doc.active = idx
                    doc.transform(dx,dy,**values)
        doc.refresh_objects()
        return doc

    def _flat(self,data):
        out = type(self)(self.width,self.height)
        out.pixels[:] = data
        return out

    def onion_skin(self,frame,path,opacity=.3):
        if not 0<=opacity<=1:
            raise ValueError("Opacity must be between zero and one")
        current = self.frame_image(frame)
        out = self._flat(current)
        for f,tint in ((frame-1,(255,94,119)),(frame+1,(77,202,255))):
            if 0<=f<len(self.frames):
                neighbor = self.frame_image(f)
                out.add_layer("Previous" if f<frame else "Next")
                for i in range(0,len(current),4):
                    if neighbor[i:i+4]!=current[i:i+4]:
                        out.pixels[i:i+4] = bytes((*tint,max(neighbor[i+3],current[i+3])))
                out.configure(opacity=opacity)
        out.export(path)

    def contact_sheet(self,path,columns=4,layers=False):
        count = len(self.layers) if layers else len(self.frames)
        if count<1 or columns<1:
            raise ValueError("Empty contact sheet or invalid columns")
        columns = min(columns,count)
        sheet = type(self)(self.width*columns,self.height*math.ceil(count/columns))
        for i in range(count):
            data = self.layers[i]["pixels"] if layers else self.frame_image(i)
            sheet.paste((self.width,self.height,data),(i%columns)*self.width,(i//columns)*self.height)
        sheet.export(path)

    def export_animation(self,path):
        if not self.frames:
            raise ValueError("Timeline has no frames")
        w,h = self.width,self.height
        fmt = Path(path).suffix.lower()
        if fmt not in (".gif",".apng",".png"):
            raise ValueError("Choose GIF or APNG")
        out = io.BytesIO()
        if fmt==".gif":
            palette = bytes(3)+bytes(v for r in range(6) for g in range(7) for b in range(6)
                                    for v in (round(r*255/5),round(g*255/6),round(b*255/5)))+bytes(9)
            out.write(b"GIF89a"+struct.pack("<HHBBB",w,h,247,0,0)+palette)
            if self.loop!=1:
                repeats = max(0,self.loop-1)
                out.write(b"!\xff\x0bNETSCAPE2.0\x03\x01"+struct.pack("<H",repeats)+b"\0")
            for i,f in enumerate(self.frames):
                out.write(b"!\xf9\x04\x09"+struct.pack("<H",max(1,round(f["duration"]/10)))+bytes(2))
                out.write(b","+struct.pack("<HHHHBB",0,0,w,h,0,8)+gif_blocks(gif_indices(self.frame_image(i))))
            out.write(b";")
        else:
            out.write(b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,6,0,0,0)))
            out.write(png_chunk(b"acTL",struct.pack(">II",len(self.frames),self.loop)))
            seq = 0
            for i,f in enumerate(self.frames):
                out.write(png_chunk(b"fcTL",struct.pack(">IIIIIHHBB",seq,w,h,0,0,f["duration"],1000,0,0)))
                seq += 1
                data = self.frame_image(i)
                pixels = zlib.compress(b"".join(b"\0"+data[k:k+w*4] for k in range(0,len(data),w*4)))
                if i:
                    out.write(png_chunk(b"fdAT",struct.pack(">I",seq)+pixels))
                    seq += 1
                else:
                    out.write(png_chunk(b"IDAT",pixels))
            out.write(png_chunk(b"IEND",b""))
        Path(path).write_bytes(out.getvalue())
