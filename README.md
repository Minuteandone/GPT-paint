# GPT-paint 🎨

An offline Python raster editor for chat agents. Upload the repository ZIP to a chat with a Python sandbox and ask the agent to extract it. The agent can draw, export a PNG for inspection, and reopen the layered project to revise individual elements. The core needs Python 3.9+ with the standard library. No runtime downloads, model, GPU, display or server.

## First drawing

Run `python example.py` in the extracted directory for a five-layer frog illustration. It writes `pond.png` and `pond.gpaint`. Ask the agent to return both so a future session can reopen the layers.

```python
from studio import Canvas

page = Canvas(160, 100, "#173e53")
page.add_layer("Moon")
page.ellipse((90, 10, 125, 45), "#ffe7ac")
page.add_layer("Ripples")
page.stroke([(15, 80), (40, 78), (63, 80)], "#c9f5e0", width=3)
page.save("night.gpaint")
page.export("night.png")

page = Canvas.load("night.gpaint")
page.active = 1
page.transform(dx=-12)
page.save("night-v2.gpaint")
page.export("night-v2.png")
```

## JSON interface

Run `python paint.py recipe.json`. Command arguments are the Python method's keyword arguments. Paths resolve from the working directory. Use `"open": "moon.gpaint"` in place of `"size"` to edit an existing project. Save and preview are optional.

```json
{
  "size": [96, 64],
  "background": "#18354a",
  "commands": [
    {"op": "add_layer", "name": "Moon"},
    {"op": "ellipse", "box": [30, 8, 66, 44], "color": "#ffe7ac"},
    {"op": "sample", "x": 48, "y": 24, "merged": true},
    {"op": "inspect"}
  ],
  "save": "moon.gpaint",
  "preview": "moon.png"
}
```

## Tool reference

| Task | Python calls |
| --- | --- |
| Brushes | pixel, stroke, curve. Stroke accepts width, softness (0–1) and erase=True. Curve takes four cubic Bézier control points. |
| Fills | rectangle, ellipse, polygon, fill (connected bucket with tolerance), gradient (linear or radial). For polygon outlines, stroke a closed point list. |
| Text | text(x,y,message,color,scale) draws built-in 3 × 5 uppercase letters, digits and basic punctuation. |
| Layers | add_layer, configure, duplicate, reorder, delete_layer, merge_down (bottom pair). Configure accepts name, opacity, mode and visible. Modes are normal, multiply and screen. |
| Selections and masks | select(box), select() to reset, clear, copy_region, paste, mask_from(index,invert=False). Mask applies another layer's alpha destructively. |
| Transform | transform(dx,dy,angle,sx,sy,center) acts on the whole active layer. crop and resize affect all layers. Resampling uses nearest neighbor. |
| Color | sample(x,y,merged=False), adjust(effect,amount) for invert, grayscale, brightness or contrast. |
| History | checkpoint() before an edit group, then undo() or redo(). Snapshots last for the current process. |
| Files | save, Canvas.load, export (RGBA PNG), import_image (local raster files via optional preinstalled Pillow). |

JSON also has activate(index), inspect(), copy(box) and paste(x,y). Coordinates start at the upper left. Rectangles use left, top, right, bottom with exclusive right and bottom edges. Layer indices start at zero at the bottom. Colors accept hex strings (#RGB, #RGBA, #RRGGBB, #RRGGBBAA) and RGB/RGBA integer sequences.

Use modest canvas sizes for interactive revisions. One 1024 × 1024 layer uses 4 MiB before temporary buffers. Checkpoints copy all layers. A .gpaint project is a ZIP of versioned JSON metadata and raw layer pixels. Save separate project versions to keep history across processes.

Run `python -S -m unittest -v` for tests, or `python gpt_paint.py pond.gpaint preview.png` to flatten an existing project.

## Agent drawing and inspection

Run `python -S agent_demo.py` to generate a layered frog portrait, a magnified preview and a coordinate-labeled detail. The JSON and Python interfaces support cubic filled paths, independently colored outlines and optional supersampled fills. Use `layer_info` for exact occupied bounds, `region_preview` for detail views and `difference` to compare two composites. See [AGENTS.md](AGENTS.md) for examples and coordinate conventions, or run `python paint.py --operations` to print command signatures.
