"""Run an offline JSON drawing recipe with python paint.py recipe.json."""
import argparse
import json
import inspect
from pathlib import Path
from studio import Canvas

from commands import OPERATIONS, REPORTS, dispatch


def run(recipe):
    if "open" in recipe:
        canvas = Canvas.load(recipe["open"])
    else:
        canvas = Canvas(*recipe["size"],background=recipe.get("background","#0000"),quality=recipe.get("quality",4))
    for result in dispatch(canvas,recipe.get("commands",[])):
        print(json.dumps(result))
    if "save" in recipe:
        canvas.save(recipe["save"])
    if "preview" in recipe:
        canvas.export(recipe["preview"])
    return canvas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe",type=Path,nargs="?")
    parser.add_argument("--operations",action="store_true",help="list JSON command signatures")

    args = parser.parse_args()
    if args.operations:
        for name in sorted(OPERATIONS | REPORTS):
            signature = inspect.signature(getattr(Canvas,name))
            print(name, signature.replace(parameters=list(signature.parameters.values())[1:]))
        print("activate(index)\ncopy(box)\npaste(x,y)\ninspect()")
        print('Example: {"op":"ellipse","box":[4,4,20,16],"color":"#8c9","samples":4}')
    elif args.recipe:
        run(json.loads(args.recipe.read_text(encoding="utf-8")))
    else:
        parser.error("supply a recipe or --operations")
