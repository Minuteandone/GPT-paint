"""Draw an editable frog using cubic contours, then inspect its eyes."""
from studio import Canvas


def draw():
    c = Canvas(128,88,"#172e39")
    c.gradient((0,0),(0,88),["#243747","#2b6662"])
    for x,y,w in [(6,61,25),(90,52,28),(14,36,19),(57,76,43)]:
        c.stroke([(x,y),(x+w,y)],"#83cbb350",1)
    c.add_layer("Lily pad")
    c.path([["M",12,57],["C",14,44,74,36,108,44],["C",135,53,98,71,61,72],
            ["C",39,74,17,69,12,62],["L",49,57],["Z"]],"#519d77","#193f41",2)
    c.add_layer("Frog")
    c.path([["M",32,48],["C",31,38,37,36,38,29],["C",39,14,54,14,59,28],
            ["C",66,29,75,26,78,24],["C",84,9,98,16,97,29],
            ["C",96,37,107,41,100,48],["C",92,58,46,65,34,55],
            ["C",31,53,31,49,32,48]],"#a8cf80","#244741",2)
    c.add_layer("Eyes")
    for x,y in [(47,26),(87,23)]:
        c.ellipse((x-3,y-4,x+4,y+5),"#213d3b",samples=4)
        c.pixel(x-1,y-2,"#f6f1b9")
    c.add_layer("Smile")
    c.curve([(48,44),(61,52),(79,45),(84,38)],"#365649",2)
    return c


if __name__ == "__main__":
    c = draw()
    c.save("frog.gpaint")
    c.region_preview("frog.png",scale=3)
    c.region_preview("eyes-grid.png",box=(36,12,102,38),scale=5,grid=10)
    print(c.layer_info(3))
