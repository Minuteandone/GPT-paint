"""Scan-convert closed line and cubic contours into fractional pixel coverage."""
import math


def cubic_points(start, first, second, end):
    # The second derivative bounds interpolation error for each chord.
    bend = max(math.hypot(*(a[i]-2*b[i]+c[i] for i in (0,1)))
               for a,b,c in ((start,first,second),(first,second,end)))
    count = max(1, math.ceil(math.sqrt(6*bend)))
    for step in range(1, count+1):
        t = step/count
        u = 1-t
        yield tuple(u**3*start[k]+3*u*u*t*first[k]+3*u*t*t*second[k]+t**3*end[k]
                    for k in (0,1))


def contours(commands):
    rings = []
    current = []
    for op, *values in commands:
        if op not in ("M","L","C","Z") or len(values) != {"M":2,"L":2,"C":6,"Z":0}[op]:
            raise ValueError("Expected M x y, L x y, C cx cy cx cy x y, or Z")
        if not all(math.isfinite(v) for v in values):
            raise ValueError("Path coordinates must be finite")
        if op == "M":
            current = [tuple(values)]
            rings.append(current)
        elif not current:
            raise ValueError("Begin each contour with M")
        elif op == "L":
            current.append(tuple(values))
        elif op == "C":
            current.extend(cubic_points(current[-1],values[:2],values[2:4],values[4:]))
        else:
            current = []
    return rings


def paint(canvas, rings, color, samples):
    """Even-odd fill. Accumulate a scanline before compositing translucent ink."""
    if samples not in (1,2,4,8):
        raise ValueError("samples must be 1, 2, 4 or 8")
    edges = [(a,b) for ring in rings for a,b in zip(ring,ring[1:]+ring[:1]) if a[1]!=b[1]]
    if not edges:
        return
    ys = [p[1] for edge in edges for p in edge]
    for y in range(max(0,math.floor(min(ys))), min(canvas.height,math.ceil(max(ys)))):
        counts = {}
        for j in range(samples):
            row = y+(j+.5)/samples
            hits = sorted(x+(row-a)*(u-x)/(b-a) for (x,a),(u,b) in edges
                          if min(a,b)<=row<max(a,b))
            for left,right in zip(hits[::2],hits[1::2]):
                lo = max(0,math.ceil(left*samples-.5))
                hi = min(canvas.width*samples,math.ceil(right*samples-.5))
                for x in range(lo//samples,(hi+samples-1)//samples):
                    span = min(hi,(x+1)*samples)-max(lo,x*samples)
                    if span>0:
                        counts[x] = counts.get(x,0)+span
        for x,count in counts.items():
            canvas.pixel(x,y,color,coverage=count/(samples*samples))


def outline_mask(canvas,rings,color,width,samples,alignment,join):
    """Rasterize closed-outline geometry, with a coverage clip for inside/outside."""
    from raster_core import Canvas
    if alignment not in ("inside","outside","center") or join not in ("round","miter","bevel") or width<=0:
        raise ValueError("Invalid outline alignment, join or width")
    mask = Canvas(canvas.width,canvas.height)
    radius = width/2 if alignment=="center" else width
    for ring in rings:
        pts = [p for i,p in enumerate(ring) if i==0 or p!=ring[i-1]]
        if len(pts)>1 and pts[0]==pts[-1]:
            pts.pop()
        if len(pts)<2:
            continue
        if join=="round":
            points = [(x-.5,y-.5) for x,y in pts]
            mask.stroke(points+points[:1],"#fff",radius*2)
            continue
        normals = []
        for (x,y),(u,v) in zip(pts,pts[1:]+pts[:1]):
            length = math.hypot(u-x,v-y)
            nx,ny = radius*(y-v)/length,radius*(u-x)/length
            normals.append((nx,ny))
            paint(mask,[[(x+nx,y+ny),(u+nx,v+ny),(u-nx,v-ny),(x-nx,y-ny)]],"#fff",samples)
        for i,(x,y) in enumerate(pts):
            for sign in (-1,1):
                a,b = normals[i-1]
                c,d = normals[i]
                vertices = [(x,y),(x+sign*a,y+sign*b)]
                denom = 1+(a*c+b*d)/(radius*radius)
                if join=="miter" and denom>.125:
                    vertices.append((x+sign*(a+c)/denom,y+sign*(b+d)/denom))
                vertices.append((x+sign*c,y+sign*d))
                paint(mask,[vertices],"#fff",samples)
    interior = None
    if alignment!="center":
        interior = Canvas(canvas.width,canvas.height)
        paint(interior,rings,"#fff",samples)
    for i,a in enumerate(mask.pixels[3::4]):
        if a:
            coverage = a/255
            if interior:
                inside = interior.pixels[4*i+3]/255
                coverage *= inside if alignment=="inside" else 1-inside
            canvas.pixel(i%canvas.width,i//canvas.width,color,coverage=coverage)
