"""Bounded PNG input and premultiplied-alpha resampling."""
import math
import struct
import zlib
from pathlib import Path


def bilinear(src,w,h,width,height):
    out = bytearray()
    for y in range(height):
        v = max(0,min(h-1,(y+.5)*h/height-.5))
        j = int(v)
        fy = v-j
        for x in range(width):
            u = max(0,min(w-1,(x+.5)*w/width-.5))
            i = int(u)
            fx = u-i
            samples = [(4*(b*w+a),weight) for a,wx in ((i,1-fx),(min(i+1,w-1),fx))
                       for b,wy in ((j,1-fy),(min(j+1,h-1),fy)) for weight in [wx*wy]]
            alpha = sum(src[k+3]*n for k,n in samples)
            out.extend(round(sum(src[k+c]*src[k+3]*n for k,n in samples)/alpha) if alpha else 0 for c in range(3))
            out.append(round(alpha))
    return out


def decode_png(path):
    data = Path(path).read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected PNG")
    pos, chunks, packed = 8, {}, bytearray()
    while pos+12 <= len(data):
        size,kind = struct.unpack_from(">I4s",data,pos)
        body = data[pos+8:pos+8+size]
        if pos+12+size>len(data) or struct.unpack_from(">I",data,pos+8+size)[0]!=zlib.crc32(kind+body):
            raise ValueError("Invalid PNG chunk")
        pos += size+12
        if kind==b"IDAT":
            packed.extend(body)
        elif kind==b"IEND":
            break
        else:
            chunks[kind] = body
    else:
        raise ValueError("Missing PNG end")
    w,h,depth,kind,compression,filters,interlace = struct.unpack(">IIBBBBB",chunks[b"IHDR"])
    channels = {0:1,2:3,3:1,4:2,6:4}.get(kind)
    legal = {0:(1,2,4,8,16),2:(8,16),3:(1,2,4,8),4:(8,16),6:(8,16)}
    if not channels or depth not in legal[kind] or not 0<w*h<=16777216 or compression or filters or interlace not in (0,1):
        raise ValueError("Invalid PNG header")
    passes = [(0,0,1,1)] if not interlace else [(0,0,8,8),(4,0,8,8),(0,4,4,8),(2,0,4,4),(0,2,2,4),(1,0,2,2),(0,1,1,2)]
    layout = []
    for x,y,dx,dy in passes:
        cols,rows = len(range(x,w,dx)),len(range(y,h,dy))
        if cols and rows:
            layout.append((x,y,dx,dy,cols,rows,(cols*channels*depth+7)//8))
    expected = sum(rows*(stride+1) for *_,rows,stride in layout)
    stream = zlib.decompressobj()
    raw = stream.decompress(packed,expected+1)
    if len(raw)!=expected or not stream.eof:
        raise ValueError("Invalid PNG raster length")
    out = bytearray(w*h*4)
    cursor,limit,bpp = 0,(1<<depth)-1,max(1,(channels*depth+7)//8)
    palette,trans = chunks.get(b"PLTE",b""),chunks.get(b"tRNS",b"")
    for x,y,dx,dy,cols,rows,stride in layout:
        prev = bytes(stride)
        for j in range(rows):
            f = raw[cursor]
            row = bytearray(raw[cursor+1:cursor+1+stride])
            cursor += stride+1
            if f>4:
                raise ValueError("Invalid PNG filter")
            for k in range(stride):
                a,b,c = row[k-bpp] if k>=bpp else 0,prev[k],prev[k-bpp] if k>=bpp else 0
                if f==4:
                    p = a+b-c
                    pred = min((a,b,c),key=lambda n:abs(p-n))
                else:
                    pred = (0,a,b,(a+b)//2)[f]
                row[k]=(row[k]+pred)&255
            prev = row
            for i in range(cols):
                vals = []
                for ch in range(channels):
                    bit = (i*channels+ch)*depth
                    vals.append(int.from_bytes(row[bit//8:bit//8+2],"big") if depth==16 else
                                (row[bit//8]>>(8-depth-bit%8))&limit)
                if kind==3:
                    n = vals[0]
                    if 3*n+3>len(palette):
                        raise ValueError("Invalid palette index")
                    color = palette[3*n:3*n+3]+bytes([trans[n] if n<len(trans) else 255])
                else:
                    scaled = [round(v*255/limit) for v in vals]
                    rgb = scaled[:1]*3 if kind in (0,4) else scaled[:3]
                    alpha = scaled[-1] if kind in (4,6) else (0 if trans==b"".join(v.to_bytes(2,"big") for v in vals) else 255)
                    color = bytes(rgb+[alpha])
                k = 4*((y+j*dy)*w+x+i*dx)
                out[k:k+4] = color
    return w,h,out
