"""Build and animate an editable marsh monster. Run with an output directory argument."""
import json
import sys
from pathlib import Path
from studio import Canvas


def ellipse(box,color,outline=None,width=1):
    return dict(op="ellipse",box=box,color=color,outline=outline,width=width)


def path(commands,color,outline=None,width=1):
    return dict(op="path",commands=commands,color=color,outline=outline,width=width)


def monster():
    c = Canvas(112,88)
    c.gradient((0,0),(0,87),["#17243c","#507370"])
    c.add_layer("Distant rushes")
    for x,y in [(3,29),(10,38),(15,27),(89,34),(101,24),(109,37)]:
        c.stroke([(x,64),(x-3,y)],"#475f65",1)
        c.stroke([(x-3,y+4),(x-4,y-2)],"#657c75",3)
    c.add_layer("Water")
    c.rectangle((0,61,112,88),"#284951")
    for x,y,w in [(3,69,20),(64,81,31),(88,69,18),(13,82,21),(34,73,46)]:
        c.stroke([(x,y),(x+w,y)],"#72918a80")
    c.ellipse((22,61,78,75),"#152f39")
    c.add_object("body",[
        path([["M",23,57],["C",21,49,26,45,30,40],["C",28,26,38,24,44,33],
              ["C",48,29,56,28,61,30],["C",72,21,80,30,76,38],
              ["C",90,60,74,69,54,69],["C",37,70,25,67,23,57]],"#83bc99","#172f3d",2),
        ellipse((35,47,70,65),"#bfd0a6"),
        path([["M",44,50],["C",49,53,61,52,65,47],["C",64,58,49,60,44,50]],"#263944"),
        ellipse((39,43,46,46),"#d8967a"),ellipse((66,40,73,43),"#d8967a")],
        pivot=(52,62),anchors={"shoulder":(72,48)})
    for name,x,y in [("eye_left",36,34),("eye_right",68,32)]:
        c.add_object(name,[ellipse((x-2,y-3,x+4,y+5),"#203443"),ellipse((x-1,y-2,x+1,y),"#fff0b6")],
                     parent="body",pivot=(x,y))
    c.add_object("arm",[path([["M",0,0],["C",4,1,7,-1,11,-5],["L",14,-3],
                        ["C",10,4,4,8,0,5]],"#78af91","#243c47")],parent="body",anchors={"hand":(12,-4)})
    # Commands use local canvas coordinates. Offset the small limb geometry away
    # from its edges to give the source raster room for negative brush extents.
    c.edit_object("arm",commands=[dict(op="stroke",points=[(4,12),(9,15),(17,8)],color="#233e46",width=6),
        dict(op="stroke",points=[(4,12),(9,15),(17,8)],color="#8ab798",width=3)],
        pivot=(4,12),x=-4,y=-12,attachment="shoulder",anchors={"hand":(17,8)})
    c.add_object("lantern",[dict(op="stroke",points=[(8,3),(8,8)],color="#edd6a3",width=1.5),
        ellipse((2,7,15,23),"#ffcc71","#514b4a",2),ellipse((6,10,11,19),"#fff0ad"),
        dict(op="rectangle",box=(4,6,13,9),color="#56575a"),
        dict(op="rectangle",box=(5,21,12,24),color="#56575a")],parent="arm",pivot=(8,3))
    c.edit_object("lantern",attachment="hand",x=-8,y=-3)
    for duration in [120,100,100,140,100,100,120]:
        c.add_frame(duration)
    for f,dy,angle in [(0,0,0),(3,-3,-24),(6,0,0)]:
        c.keyframe("body",f,{"y":dy},"smooth")
        c.keyframe("arm",f,{"angle":angle},"smooth")
        c.keyframe("lantern",f,{"angle":-angle*.7},"smooth")
    return c


def export(directory):
    directory = Path(directory)
    directory.mkdir(exist_ok=True,parents=True)
    c = monster()
    c.save(directory/"marsh.gpaint")
    restored = Canvas.load(directory/"marsh.gpaint")
    restored.preview(directory/"marsh.png",336)
    restored.export_animation(directory/"marsh.gif")
    restored.export_animation(directory/"marsh.apng")
    restored.contact_sheet(directory/"timeline.png",columns=4)
    restored.onion_skin(3,directory/"onion.png")
    return restored


if __name__=="__main__":
    export(sys.argv[1] if len(sys.argv)>1 else ".")
