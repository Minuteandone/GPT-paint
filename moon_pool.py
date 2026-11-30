"""Moon Pool, an editable after-dark pond miniature drawn with GPT-paint."""
import math
import random
from pathlib import Path
from studio import Canvas


def paint():
    c = Canvas(160,100)
    palette = {"night":"#17203e","dusk":"#b58c99","far":"#50516d","ridge":"#393f59",
               "water":"#454760","deep":"#1b3041","glint":"#e2b88c","reed":"#203746",
               "leaf":"#43615f","gold":"#f5c07f","fin":"#ba6864","ink":"#482f41"}
    for name,value in palette.items():
        c.name_color(name,value)
    rng = random.Random(57)
    c.gradient((0,0),(0,61),["night","dusk"])
    for _ in range(45):
        c.pixel(rng.randrange(160),rng.randrange(28),"#ffeac29f")
    c.ellipse((105,9,125,29),"#fce0aa")
    for i,(height,color) in enumerate([(37,"far"),(43,"ridge")]):
        ridge = [(x,height+4*math.sin(x/(12+i*3))+3*math.cos(x/7+i)) for x in range(-2,164,3)]
        c.polygon(ridge+[(163,60),(-2,60)],color)
    c.add_layer("Water and moonlight")
    c.select((0,50,160,100))
    c.gradient((0,50),(0,99),["water","deep"])
    for y in range(51,98,2):
        for _ in range(2):
            x = 115+rng.gauss(0,(y-44)/5)
            c.stroke([(x,y),(x+rng.uniform(1,8),y)],"#edbb8c75",.7)
    for _ in range(65):
        x,y = rng.randrange(160),rng.randrange(52,99)
        c.stroke([(x,y),(x+rng.randrange(2,9),y)],"#a4adb437",.7)
    c.select()
    c.add_layer("Reeds")
    for base in (1,7,11,146,154,160):
        for _ in range(4):
            x,y = base+rng.uniform(-5,5),rng.uniform(53,72)
            dx,h = rng.uniform(-9,9),rng.uniform(7,26)
            c.brush([(x,y,1),(x+dx*.65,y-h*.6,.7),(x+dx,y-h,.3)],"reed",size=2,seed=base)
            if rng.random()<.35:
                c.stroke([(x+dx,y-h),(x+dx*.9,y-h+4)],"ridge",2.3)
    # One local object keeps the fish's painted markings attached when it turns.
    marks = [dict(op="path",color="fin",outline="ink",commands=[
        ["M",60,71],["C",53,69,51,65,46,64],["L",48,72],["L",45,78],
        ["C",52,78,56,75,60,74]]),
        dict(op="path",color="gold",outline="ink",commands=[
        ["M",56,73],["C",63,67,75,64,83,67],["C",91,69,91,73,87,75],
        ["C",78,78,65,78,56,73]]),
        dict(op="path",color="fin",commands=[["M",66,68],["L",70,62],["L",77,66],["L",72,68]]),
        dict(op="path",color="fin",commands=[["M",70,73],["L",65,80],["L",76,75]]),
        dict(op="ellipse",box=[82,69,85,72],color="ink")]
    for x,y in [(62,72),(66,70),(69,72),(72,69),(76,71),(79,68)]:
        marks.append(dict(op="stroke",points=[(x,y),(x+1,y+1),(x+2,y)],color="#c38366",width=.8))
    c.add_object("Copper minnow",marks,pivot=(68,72))
    for _ in range(9):
        c.add_frame(140)
    for frame,x,scale,angle in [(0,-6,1,-3),(3,4,1,0),(5,8,-1,2),(8,-6,-1,-3)]:
        c.keyframe("Copper minnow",frame,{"x":x,"sx":scale,"angle":angle},"smooth")
    return c


if __name__=="__main__":
    import sys
    out = Path(sys.argv[1] if len(sys.argv)>1 else ".")
    out.mkdir(parents=True,exist_ok=True)
    c = paint()
    c.save(out/"moon-pool.gpaint")
    c.preview(out/"moon-pool.png",480)
    c.export_animation(out/"moon-pool.apng")
