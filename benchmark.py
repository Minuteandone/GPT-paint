"""Report measured render times and memory on the current Python installation."""
import argparse
import json
import random
import statistics
import time
from studio import Canvas


def benchmark(size,repeats):
    c = Canvas(size,size,"#234")
    rng = random.Random(5)
    for i in range(5):
        c.add_layer(f"Ink {i}")
        for _ in range(8):
            x,y = rng.randrange(size),rng.randrange(size)
            c.ellipse((x,y,x+12,y+12),"#a7de",samples=1)
    def measure(fn):
        times = []
        for _ in range(repeats):
            start = time.perf_counter()
            fn()
            times.append((time.perf_counter()-start)*1000)
        return round(statistics.median(times),3)
    def cold():
        c._tiles.clear()
        c.render()
    def dirty():
        x,y = rng.randrange(size),rng.randrange(size)
        c.pixel(x,y,bytes([rng.randrange(256),2,3,255]))
        c.render()
    return {"canvas":[size,size],"layers":len(c.layers),"cold_ms":measure(cold),
            "cached_ms":measure(c.render),"one_edit_ms":measure(dirty),"bytes":c.statistics()["raster_bytes"]}


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--size",type=int,default=96)
    p.add_argument("--repeats",type=int,default=5)
    args = p.parse_args()
    print(json.dumps(benchmark(args.size,args.repeats),indent=2))
