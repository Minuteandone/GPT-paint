"""Inverse-mapped planar warps and piecewise-affine mesh deformation."""
import math


def solve(matrix):
    for col in range(len(matrix)):
        pivot = max(range(col,len(matrix)),key=lambda row:abs(matrix[row][col]))
        matrix[col],matrix[pivot] = matrix[pivot],matrix[col]
        scale = matrix[col][col]
        if abs(scale)<1e-10:
            raise ValueError("Degenerate perspective quad")
        matrix[col] = [v/scale for v in matrix[col]]
        for i,row in enumerate(matrix):
            if i!=col:
                n = row[col]
                matrix[i] = [v-n*p for v,p in zip(row,matrix[col])]
    return [row[-1] for row in matrix]


class Geometry:
    def perspective(self,source,destination):
        if len(source)!=4 or len(destination)!=4:
            raise ValueError("Need four source and destination corners in matching order")
        rows = []
        for (x,y),(u,v) in zip(destination,source):
            rows.extend(([x,y,1,0,0,0,-u*x,-u*y,u],[0,0,0,x,y,1,-v*x,-v*y,v]))
        a,b,c,d,e,f,g,h = solve(rows)
        src = self.pixels
        out = bytearray(len(src))
        for y in range(self.height):
            for x in range(self.width):
                div = g*x+h*y+1
                if abs(div)>1e-10:
                    u,v = round((a*x+b*y+c)/div),round((d*x+e*y+f)/div)
                    if 0<=u<self.width and 0<=v<self.height:
                        i,j = 4*(y*self.width+x),4*(v*self.width+u)
                        out[i:i+4] = src[j:j+4]
        self.layers[self.active]["pixels"] = out

    def deform_mesh(self,source,destination,triangles):
        """Map source vertices to destination vertices using indexed triangles."""
        if len(source)!=len(destination):
            raise ValueError("Vertex counts differ")
        src = self.pixels
        out = bytearray(len(src))
        for ids in triangles:
            a,b,c = [destination[i] for i in ids]
            uv = [source[i] for i in ids]
            den = (b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if not den:
                raise ValueError("Degenerate mesh triangle")
            for y in range(max(0,math.floor(min(a[1],b[1],c[1]))),min(self.height,math.ceil(max(a[1],b[1],c[1]))+1)):
                for x in range(max(0,math.floor(min(a[0],b[0],c[0]))),min(self.width,math.ceil(max(a[0],b[0],c[0]))+1)):
                    s = ((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den
                    t = ((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den
                    if min(s,t,1-s-t)>=-1e-8:
                        u,v = [round(sum(p[k]*w for p,w in zip(uv,(s,t,1-s-t)))) for k in (0,1)]
                        if 0<=u<self.width and 0<=v<self.height:
                            i,j = 4*(y*self.width+x),4*(v*self.width+u)
                            out[i:i+4] = src[j:j+4]
        self.layers[self.active]["pixels"] = out
