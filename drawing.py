"""Extended editing tools. Import Canvas from this module for the full API."""
import math
from raster_core import Canvas as RasterCanvas, rgba

# Compact built-in 3x5 pixel font, each row encoded as a three-bit octal digit.
GLYPHS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,!?:-+/",
    "25755 65656 34443 65556 74647 74644 34553 55755 72227 11152 55655 44447 57755 57775 25552 65644 25573 65655 34216 72222 55557 55552 55775 55255 55222 71247 75557 26227 71247 71217 55711 74617 74657 71111 75757 75717 00000 00002 00024 22202 71202 02020 00700 02720 11244".split()))


class Canvas(RasterCanvas):
    quality = 4

    def text(self, x, y, message, color, scale=1):
        """ASCII pixel lettering. Newlines advance six scaled pixels."""
        if not isinstance(scale,int) or scale < 1:
            raise ValueError("Scale must be a positive integer")
        start = x
        for char in message.upper():
            if char == "\n":
                x, y = start, y+6*scale
                continue
            for row, bits in enumerate(GLYPHS.get(char, GLYPHS["?"])):
                for col in range(3):
                    if int(bits) & (4 >> col):
                        left, top = x+col*scale, y+row*scale
                        self.rectangle((left,top,left+scale,top+scale),color)
            x += 4*scale

    def configure(self, name=None, opacity=None, mode=None, visible=None):
        layer = self.layers[self.active]
        if mode is not None and mode not in ("normal","multiply","screen","overlay","add","darken","lighten","difference"):
            raise ValueError("Unknown blend mode")
        if opacity is not None and not 0 <= opacity <= 1:
            raise ValueError("Opacity must be in [0,1]")
        for key,value in (("name",name),("opacity",opacity),("mode",mode),("visible",visible)):
            if value is not None:
                layer[key] = value

    def duplicate(self):
        layer = self.layers[self.active].copy()
        layer["pixels"] = layer["pixels"].copy()
        layer["name"] += " copy"
        self.active += 1
        self.layers.insert(self.active, layer)

    def reorder(self, index):
        if not 0 <= index < len(self.layers):
            raise IndexError(index)
        self.layers.insert(index,self.layers.pop(self.active))
        self.active = index

    def delete_layer(self):
        if len(self.layers) == 1:
            raise ValueError("Keep at least one layer")
        self.layers.pop(self.active)
        self.active = min(self.active,len(self.layers)-1)

    def transform(self, dx=0, dy=0, angle=0, sx=1, sy=1, center=None):
        """Transform entire active layer around its center, nearest-neighbor.
        Positive angles turn clockwise. Negative scales mirror the layer.
        """
        if sx == 0 or sy == 0:
            raise ValueError("Scale must be nonzero")
        cx,cy = center or ((self.width-1)/2,(self.height-1)/2)
        c,s = math.cos(math.radians(angle)),math.sin(math.radians(angle))
        src = self.pixels
        selected = self.selection is not None
        dst = src.copy() if selected else bytearray(len(src))
        if selected:
            for j in range(self.height):
                for i in range(self.width):
                    if self._inside(i,j):
                        offset = 4*(j*self.width+i)
                        dst[offset:offset+4] = bytes(4)
        for y in range(self.height):
            for x in range(self.width):
                u,v = x-dx-cx,y-dy-cy
                i,j = round(cx+(c*u+s*v)/sx), round(cy+(-s*u+c*v)/sy)
                if 0 <= i < self.width and 0 <= j < self.height:
                    a,b = 4*(y*self.width+x),4*(j*self.width+i)
                    if not selected:
                        dst[a:a+4] = src[b:b+4]
                    elif self._inside(i,j):
                        from raster_core import over
                        dst[a:a+4] = over(dst[a:a+4],src[b:b+4])
        self.layers[self.active]["pixels"] = dst

    def crop(self, box):
        l,t,r,b = box
        if not (0 <= l < r <= self.width and 0 <= t < b <= self.height):
            raise ValueError("Crop outside canvas")
        active = self.active
        for self.active, layer in enumerate(self.layers):
            layer["pixels"] = bytearray(self.copy_region(box)[2])
        self.width,self.height,self.active = r-l,b-t,active
        self.select()

    def adjust(self, effect, amount=1):
        """Apply grayscale, invert, brightness or contrast to selected pixels."""
        if effect not in ("grayscale","invert","brightness","contrast"):
            raise ValueError("Unknown adjustment")
        for y in range(self.height):
            for x in range(self.width):
                if not self._inside(x,y):
                    continue
                rgb = self.sample(x,y)[:3]
                if effect == "grayscale":
                    rgb = [round(sum(a*b for a,b in zip(rgb,(.299,.587,.114))))]*3
                elif effect == "invert":
                    rgb = [255-v for v in rgb]
                elif effect == "contrast":
                    rgb = [(v-128)*amount+128 for v in rgb]
                else:
                    rgb = [v*amount for v in rgb]
                i = 4*(y*self.width+x)
                self.pixels[i:i+3] = bytes(max(0,min(255,round(v))) for v in rgb)

    def curve(self, controls, color, width=1, softness=0):
        """Cubic Bezier brush stroke from four control points."""
        a,b,c,d = controls
        length = sum(math.dist(u,v) for u,v in ((a,b),(b,c),(c,d)))
        steps = max(1, math.ceil(length/2))
        points = []
        for i in range(steps+1):
            t = i/steps
            points.append(tuple((1-t)**3*a[k]+3*(1-t)**2*t*b[k]+
                                3*(1-t)*t*t*c[k]+t**3*d[k] for k in (0,1)))
        self.stroke(points,color,width,softness)

    def import_image(self, path, x=0, y=0):
        """Optional Pillow integration for local image files, pasted on active layer."""
        from pathlib import Path
        from image_tools import decode_png
        with Path(path).open("rb") as stream:
            signature = stream.read(8)
        if signature == b"\x89PNG\r\n\x1a\n":
            self.paste(decode_png(path),x,y)
            return
        from PIL import Image
        with Image.open(path) as image:
            image = image.convert("RGBA")
            self.paste((*image.size,image.tobytes()),x,y)

    def resize(self, width, height, method="nearest"):
        """Scale every layer using nearest-neighbor resampling."""
        if width < 1 or height < 1:
            raise ValueError("Canvas dimensions must be positive")
        if method not in ("nearest","bilinear") or width*height*len(self.layers)*4>256*1024**2 or width*height>16777216:
            raise ValueError("Invalid resize method or dimensions")
        if method == "bilinear":
            from image_tools import bilinear
            for layer in self.layers:
                layer["pixels"] = bilinear(layer["pixels"],self.width,self.height,width,height)
            self.width,self.height = width,height
            self.select()
            return
        xs = [4*(x*self.width//width) for x in range(width)]
        for layer in self.layers:
            src = layer["pixels"]
            dst = bytearray()
            for y in range(height):
                row = 4*self.width*(y*self.height//height)
                for x in xs:
                    dst.extend(src[row+x:row+x+4])
            layer["pixels"] = dst
        self.width,self.height = width,height
        self.select()

    def merge_down(self):
        """Bake the two lowest layers together with their visibility and blending."""
        if self.active < 1:
            raise ValueError("Select layer 1 to merge onto the background")
        upper = self.layers.pop(self.active)
        self.active -= 1
        lower = self.layers[self.active]
        result = bytearray(len(lower["pixels"]))
        from raster_core import over
        for i in range(0,len(result),4):
            pixel = bytes(4)
            for layer in (lower, upper):
                if layer["visible"]:
                    pixel = over(pixel,layer["pixels"][i:i+4],layer["opacity"],layer["mode"])
            result[i:i+4] = pixel
        lower.update(pixels=result,opacity=1,mode="normal",visible=True)

    def clear(self):
        """Clear active pixels within the current selection."""
        for y in range(self.height):
            for x in range(self.width):
                if self._inside(x,y):
                    offset = 4*(y*self.width+x)
                    self.pixels[offset:offset+4] = bytes(4)

    def mask_from(self, index, invert=False):
        """Apply another layer's alpha as a destructive selection-clipped mask."""
        mask = self.layers[index]["pixels"]
        for y in range(self.height):
            for x in range(self.width):
                if self._inside(x,y):
                    i = 4*(y*self.width+x)+3
                    value = 255-mask[i] if invert else mask[i]
                    self.pixels[i] = round(self.pixels[i]*value/255)

    def path(self, commands, color=None, outline=None, width=1, samples=None, alignment="center", join="round"):
        """Fill and/or outline closed contours made of M, L, C and Z commands."""
        samples = self.quality if samples is None else samples
        from raster_paths import contours, paint
        rings = contours(commands)
        if color is not None:
            paint(self,rings,self.resolve_color(color),samples)
        if outline is not None and (alignment!="center" or join!="round"):
            from raster_paths import outline_mask
            outline_mask(self,rings,outline,width,samples,alignment,join)
        elif outline is not None:
            for ring in rings:
                points = [(x-.5,y-.5) for x,y in ring]
                self.stroke(points+points[:1],outline,width)

    def polygon(self, points, color, outline=None, width=1, samples=None, alignment="center", join="round"):
        points = list(points)
        if outline is None and (self.quality if samples is None else samples) == 1:
            return super().polygon(points,color)
        if len(points)<3:
            raise ValueError("Polygon requires three vertices")
        self.path([("M",*points[0])]+[("L",*p) for p in points[1:]],color,outline,width,samples,alignment=alignment,join=join)

    def rectangle(self, box, color, outline=None, width=1, samples=None, alignment="center", join="round"):
        l,t,r,b = box
        self.polygon([(l,t),(r,t),(r,b),(l,b)],color,outline,width,samples,alignment=alignment,join=join)

    def ellipse(self, box, color, outline=None, width=1, samples=None, alignment="center", join="round"):
        if outline is None and (self.quality if samples is None else samples) == 1:
            return super().ellipse(box,color)
        l,t,r,b = box
        if r<=l or b<=t:
            return
        cx,cy = (l+r)/2,(t+b)/2
        k = 4*(math.sqrt(2)-1)/3
        dx,dy = k*(r-l)/2,k*(b-t)/2
        self.path([("M",r,cy),("C",r,cy+dy,cx+dx,b,cx,b),
                   ("C",cx-dx,b,l,cy+dy,l,cy),("C",l,cy-dy,cx-dx,t,cx,t),
                   ("C",cx+dx,t,r,cy-dy,r,cy)],color,outline,width,samples,alignment=alignment,join=join)

    def layer_info(self, index=None, colors=5):
        """Measure raw layer pixels. Bounds are exclusive; centroid uses pixel centers."""
        from collections import Counter
        if index is None:
            index = self.active
        if not 0 <= index < len(self.layers) or colors < 0:
            raise ValueError("Invalid layer index or color count")
        layer = self.layers[index]
        data = layer["pixels"]
        palette = Counter()
        left,top,right,bottom = self.width,self.height,0,0
        count = alpha = sum_x = sum_y = 0
        for i in range(0,len(data),4):
            a = data[i+3]
            if a:
                y,x = divmod(i//4,self.width)
                left,top = min(left,x),min(top,y)
                right,bottom = max(right,x+1),max(bottom,y+1)
                count += 1
                alpha += a
                sum_x += x*a
                sum_y += y*a
                if colors:
                    palette[data[i:i+4].hex()] += 1
        return dict(index=index,name=layer["name"],bounds=[left,top,right,bottom] if count else None,
                    occupied_pixels=count,centroid=[sum_x/alpha+.5,sum_y/alpha+.5] if count else None,
                    transparent_percent=100*(1-count/(self.width*self.height)),
                    dominant_colors=[["#"+color,n] for color,n in palette.most_common(colors)])

    def region_preview(self, path, box=None, scale=1, grid=None):
        """Export an enlarged composite crop. Labels use original canvas coordinates."""
        if not isinstance(scale,int) or scale<1:
            raise ValueError("scale must be a positive integer")
        if grid is not None and (not isinstance(grid,int) or grid<1):
            raise ValueError("grid must be a positive integer")
        l,t,r,b = box if box is not None else (0,0,self.width,self.height)
        if not (0<=l<r<=self.width and 0<=t<b<=self.height):
            raise ValueError("Preview region outside canvas")
        out = Canvas(r-l,b-t)
        out.pixels[:] = b"".join(self.sample(x,y,True) for y in range(t,b) for x in range(l,r))
        out.resize((r-l)*scale,(b-t)*scale)
        if grid:
            def label(x,y,n):
                out.rectangle((x,y,x+4*len(str(n)),y+6),"#142034")
                out.text(x,y,str(n),"#fff")
            for x in range((-l)%grid,r-l,grid):
                u = x*scale
                out.stroke([(u,0),(u,out.height-1)],"#f9eb9d99")
            for y in range((-t)%grid,b-t,grid):
                v = y*scale
                out.stroke([(0,v),(out.width-1,v)],"#f9eb9d99")
            for x in range((-l)%grid,r-l,grid):
                label(x*scale+1,0,x+l)
            for y in range((-t)%grid,b-t,grid):
                label(0,y*scale+1,y+t)
        out.export(path)

    def difference(self, other, path=None):
        """Compare flattened projects. Optional PNG marks changed pixels in magenta."""
        if isinstance(other,(str,bytes)) or hasattr(other,"__fspath__"):
            other = type(self).load(other)
        if (self.width,self.height)!=(other.width,other.height):
            raise ValueError("Difference requires matching canvas dimensions")
        mask = Canvas(self.width,self.height)
        a,b = self.render(),other.render()
        totals = [0]*4
        peak = 0
        for i in range(0,len(a),4):
            if a[i:i+4]!=b[i:i+4]:
                delta = [abs(a[i+c]-b[i+c]) for c in range(4)]
                peak = max(peak,*delta)
                totals = [n+d for n,d in zip(totals,delta)]
                mask.pixels[i:i+4] = bytes((255,0,160,255))
        if path is not None:
            mask.export(path)
        info = mask.layer_info(colors=0)
        return {"changed_pixels":info["occupied_pixels"],"bounds":info["bounds"],"max_channel_delta":peak,
                "mean_absolute_rgba_delta":[v/(self.width*self.height) for v in totals],
                "changed_percent":100*info["occupied_pixels"]/(self.width*self.height)}
