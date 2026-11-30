"""Run an offline JSON drawing recipe with python paint.py recipe.json."""
import argparse
import json
import inspect
from pathlib import Path
from studio import Canvas

OPERATIONS = set("""
add_layer configure duplicate reorder delete_layer pixel stroke curve path polygon
rectangle ellipse fill gradient text transform crop adjust select checkpoint
undo redo import_image resize merge_down clear mask_from region_preview
""".split())


def run(recipe):
    if "open" in recipe:
        canvas = Canvas.load(recipe["open"])
    else:
        canvas = Canvas(*recipe["size"], background=recipe.get("background","#0000"))
    clipboard = None
    for number, command in enumerate(recipe.get("commands", []), 1):
        args = command.copy()
        op = args.pop("op")
        try:
            if op == "activate":
                index = args["index"]
                if not 0 <= index < len(canvas.layers):
                    raise IndexError(index)
                canvas.active = index
            elif op == "copy":
                clipboard = canvas.copy_region(args["box"])
            elif op == "paste":
                if clipboard is None:
                    raise ValueError("Copy a region first")
                canvas.paste(clipboard, **args)
            elif op == "sample":
                print(json.dumps({"command":number,"rgba":list(canvas.sample(**args))}))
            elif op in ("layer_info","difference"):
                print(json.dumps(getattr(canvas,op)(**args)))
            elif op == "inspect":
                print(json.dumps({"size":[canvas.width,canvas.height],"active":canvas.active,
                    "selection":canvas.selection,"layers":[{k:v for k,v in item.items() if k!="pixels"}
                    for item in canvas.layers]}))
            elif op in OPERATIONS:
                getattr(canvas,op)(**args)
            else:
                raise ValueError(f"Unknown operation {op!r}")
        except (ValueError, TypeError, KeyError, IndexError, OSError) as exc:
            raise ValueError(f"Command {number} ({op}): {exc}") from exc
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
        for name in sorted(OPERATIONS | {"sample","layer_info","difference"}):
            signature = inspect.signature(getattr(Canvas,name))
            print(name, signature.replace(parameters=list(signature.parameters.values())[1:]))
        print("activate(index)\ncopy(box)\npaste(x,y)\ninspect()")
        print('Example: {"op":"ellipse","box":[4,4,20,16],"color":"#8c9","samples":4}')
    elif args.recipe:
        run(json.loads(args.recipe.read_text(encoding="utf-8")))
    else:
        parser.error("supply a recipe or --operations")
