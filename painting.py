"""Seeded stamp brushes, procedural surfaces and selection-aware effects."""
import colorsys
import math
import random
from raster_core import over, rgba

PRESETS = {
    "pencil":dict(hardness=.9,texture=.12),
    "pixel":dict(hardness=1,spacing=.5,stamp=[[1]]),
    "airbrush":dict(hardness=0,opacity=.2),
    "watercolor":dict(hardness=.15,opacity=.12,scatter=.12,texture=.22),
    "charcoal":dict(hardness=.8,texture=.8,scatter=.12),
    "calligraphy":dict(stamp=[[1,1,1,1],[0,1,1,0]],rotation=-35),
    "spray":dict(hardness=.15,texture=.95,scatter=.45,spacing=.12),
}


def smooth(src,w,h,radius,gaussian):
    radius = int(radius)
    if not 0<=radius<=64:
        raise ValueError("radius must be 0..64")
    if radius==0:
        return bytearray(src)
    weights = [math.exp(-.5*(x/max(.5,radius/2))**2) if gaussian else 1 for x in range(-radius,radius+1)]
    total = sum(weights)
    # Premultiply once to avoid coloring transparent edges.
    buf = bytearray(src)
    for i in range(0,len(buf),4):
        for ch in range(3):
            buf[i+ch] = round(buf[i+ch]*buf[i+3]/255)
    for horizontal in (True,False):
        out = bytearray(len(buf))
        for y in range(h):
            for x in range(w):
                sums = [0.]*4
                for j,weight in enumerate(weights,-radius):
                    u = min(w-1,max(0,x+j)) if horizontal else x
                    v = y if horizontal else min(h-1,max(0,y+j))
                    k = 4*(v*w+u)
                    for ch in range(4):
                        sums[ch] += buf[k+ch]*weight
                i = 4*(y*w+x)
                out[i:i+4] = bytes(round(n/total) for n in sums)
        buf = out
    for i in range(0,len(buf),4):
        if buf[i+3]:
            for ch in range(3):
                buf[i+ch] = min(255,round(buf[i+ch]*255/buf[i+3]))
    return buf


class Painting:
    def define_brush(self,name,**settings):
        self.brushes[name] = dict(settings)

    def brush(self,points,color,size=5,preset="pencil",seed=0,symmetry=None,**settings):
        """Points are (x,y) or (x,y,pressure). Symmetry is x, y or both."""
        if preset not in self.brushes and preset not in PRESETS:
            raise ValueError("Unknown brush")
        opts = dict(spacing=.25,scatter=0,texture=0,rotation=0,opacity=1,hardness=1,stamp=None)
        opts.update(self.brushes.get(preset,PRESETS.get(preset,{})))
        opts.update(settings)
        if size<=0 or opts["spacing"]<=0 or symmetry not in (None,"x","y","both"):
            raise ValueError("Invalid brush size, spacing or symmetry")
        for key in ("opacity","hardness","texture"):
            if not 0<=opts[key]<=1:
                raise ValueError(f"Invalid brush {key}")
        rng = random.Random(seed)
        stamp = opts["stamp"]
        if stamp and (not stamp[0] or any(len(row)!=len(stamp[0]) or any(not 0<=v<=1 for v in row) for row in stamp)):
            raise ValueError("Stamp must be a rectangular array of coverage values")
        pts = [(p[0],p[1],p[2] if len(p)>2 else 1) for p in points]
        ink = self.resolve_color(color)
        angle = math.radians(opts["rotation"])
        ca,sa = math.cos(angle),math.sin(angle)

        def dab(x,y,pressure):
            if pressure<=0:
                return
            rad = max(.5,size*pressure/2)
            x += rng.uniform(-1,1)*rad*opts["scatter"]
            y += rng.uniform(-1,1)*rad*opts["scatter"]
            reach = math.ceil(rad*1.42)
            for j in range(max(0,math.floor(y)-reach),min(self.height,math.ceil(y)+reach+1)):
                for i in range(max(0,math.floor(x)-reach),min(self.width,math.ceil(x)+reach+1)):
                    u,v = (i-x)/rad,(j-y)/rad
                    if stamp:
                        a,b = (ca*u+sa*v+1)/2,(-sa*u+ca*v+1)/2
                        strength = stamp[int(b*len(stamp))][int(a*len(stamp[0]))] if 0<=a<1 and 0<=b<1 else 0
                    else:
                        strength = min(1,max(0,(1-math.hypot(u,v))/max(.0001,1-opts["hardness"])))
                    if strength:
                        strength *= opts["opacity"]*min(1,pressure)*(1-rng.random()*opts["texture"])
                        xs = (i,self.width-1-i) if symmetry in ("x","both") else (i,)
                        ys = (j,self.height-1-j) if symmetry in ("y","both") else (j,)
                        for px,py in {(px,py) for px in xs for py in ys}:
                            self.pixel(px,py,ink,coverage=strength)
        if pts:
            dab(*pts[0])
        step = max(.25,size*opts["spacing"])
        carry = step
        for (x,y,p),(u,v,q) in zip(pts,pts[1:]):
            length = math.hypot(u-x,v-y)
            while carry<=length and length:
                t = carry/length
                dab(x+t*(u-x),y+t*(v-y),p+t*(q-p))
                carry += step
            carry -= length

    def pattern(self,tile):
        if not tile or not tile[0] or any(len(row)!=len(tile[0]) for row in tile):
            raise ValueError("Expected rectangular color tile")
        for y in range(self.height):
            for x in range(self.width):
                self.pixel(x,y,tile[y%len(tile)][x%len(tile[0])])

    def texture(self,kind,colors,seed=0,scale=8):
        if kind not in ("clouds","wood","stone","grass") or scale<=0:
            raise ValueError("Unknown texture or invalid scale")
        a,b = map(self.resolve_color,colors)
        rng = random.Random(seed)
        field = {}
        def value(i,j):
            if (i,j) not in field:
                field[i,j] = rng.random()
            return field[i,j]
        for y in range(self.height):
            for x in range(self.width):
                u,v = x/scale,y/scale
                i,j = math.floor(u),math.floor(v)
                fx,fy = u-i,v-j
                t = sum(value(i+du,j+dv)*wx*wy for du,wx in ((0,1-fx),(1,fx))
                        for dv,wy in ((0,1-fy),(1,fy)))
                if kind=="wood":
                    t = .5+.5*math.sin(5*u+2*t)
                elif kind=="stone":
                    t = .7*t+.3*rng.random()
                elif kind=="grass":
                    t = .35*t+.65*(math.sin(x*9+y*.6)>0)
                self.pixel(x,y,bytes(round(v+(w-v)*t) for v,w in zip(a,b)))

    def effect(self,kind,radius=2,amount=1,color="#fff",dx=2,dy=2,seed=0,curve=None):
        src,w,h = self.pixels,self.width,self.height
        allowed = {"gaussian","box","sharpen","bloom","glow","shadow","outline","hue","saturation",
                   "curves","noise","displace","lighting","smudge"}
        if kind not in allowed or not 0<=radius<=64:
            raise ValueError("Unknown effect or invalid radius")
        if kind=="curves" and (curve is None or len(curve)!=256 or any(not 0<=v<=255 for v in curve)):
            raise ValueError("curves needs a 256-entry lookup table")
        ink,rng = self.resolve_color(color),random.Random(seed)
        blurred = smooth(src,w,h,radius,kind!="box") if kind in ("gaussian","box","sharpen","bloom","glow","shadow") else None
        out = src.copy()
        for y in range(h):
            for x in range(w):
                if not self._inside(x,y):
                    continue
                i = 4*(y*w+x)
                pix = src[i:i+4]
                if kind in ("gaussian","box"):
                    pix = blurred[i:i+4]
                elif kind in ("glow","shadow","outline"):
                    if kind=="outline":
                        alpha = max(src[4*(j*w+k)+3] for j in range(max(0,y-radius),min(h,y+radius+1))
                                    for k in range(max(0,x-radius),min(w,x+radius+1)))
                    else:
                        u,v = (x-dx,y-dy) if kind=="shadow" else (x,y)
                        alpha = blurred[4*(v*w+u)+3] if 0<=u<w and 0<=v<h else 0
                    halo = ink[:3]+bytes([round(min(255,max(0,alpha*amount*ink[3]/255)))])
                    pix = over(halo,pix)
                elif kind in ("smudge","displace"):
                    u = round(x-dx*(math.sin(y/max(1,radius)) if kind=="displace" else 1))
                    v = round(y-dy*(math.cos(x/max(1,radius)) if kind=="displace" else 1))
                    j = 4*(min(h-1,max(0,v))*w+min(w-1,max(0,u)))
                    pix = bytes(round(a+(b-a)*min(1,max(0,amount))) for a,b in zip(pix,src[j:j+4]))
                else:
                    rgb = pix[:3]
                    if kind in ("hue","saturation"):
                        hue,sat,val = colorsys.rgb_to_hsv(*(v/255 for v in rgb))
                        rgb = [255*v for v in colorsys.hsv_to_rgb((hue+(amount/360 if kind=="hue" else 0))%1,
                               min(1,max(0,sat*amount)) if kind=="saturation" else sat,val)]
                    elif kind=="curves":
                        rgb = [curve[v] for v in rgb]
                    elif kind=="noise":
                        rgb = [v+rng.uniform(-amount,amount) for v in rgb]
                    elif kind=="lighting":
                        gain = amount/(1+math.hypot(x-dx,y-dy)/max(1,radius))
                        rgb = [v+gain*c for v,c in zip(rgb,ink)]
                    else:
                        rgb = [v+amount*(v-b if kind=="sharpen" else b) for v,b in zip(rgb,blurred[i:i+3])]
                    pix = bytes(min(255,max(0,round(v))) for v in rgb)+pix[3:4]
                out[i:i+4] = pix
        self.layers[self.active]["pixels"] = out
