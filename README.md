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

## Editable monster and animation

Run `python -S marsh_demo.py output`. This writes an editable monster project, a still, a seven-frame GIF and APNG, a sprite sheet, and an onion-skin preview. The body moves in the water, the arm rotates about the shoulder, and the lantern follows the hand.

```python
from gpt_paint import Canvas

c = Canvas(64, 64)
c.add_object("head", anchors={"eye_socket": (29, 23)})
c.ellipse((-2, -4, 3, 4), "#273441", name="left_eye")
c.edit_object("left_eye", parent="head", attachment="eye_socket")
c.checkpoint()
c.object("head").move(dx=4, dy=-2)
c.object("left_eye").recolor("#513640")
print(c.object_info("left_eye")["bounds"])
c.save("monster.gpaint")

for _ in range(5):
    c.add_frame(duration=100)
c.keyframe("head", 0, {"angle": -5}, "smooth")
c.keyframe("head", 4, {"angle": 5}, "smooth")
c.set_loop(0)
c.export_animation("blink-and-bob.apng")
c.save("animated-monster.gpaint")
```

Names identify editable parts across sessions. One object can contain many commands, and an empty object acts as a group or rigid bone. An attached child uses its parent's anchor as its local origin. Pivot coordinates are local to the part. Group opacity multiplies child opacity. Use `object_info` for world-space bounds, anchor positions and visibility. Use `save_asset` and `load_asset` to reuse a subtree. Ordinary paint layers support direct pixel editing. Call `rasterize(name)` to bake a part and its descendants before painting on them.

## Drawing and revision tools

| Area | Tools and conventions |
| --- | --- |
| Shapes | Ellipses, rectangles, polygons and cubic paths. New canvases use 4×4 fill sampling. Use `set_quality(1)` for hard pixel edges. Closed outlines support center, inside or outside alignment and round, bevel or limited-miter joins. |
| Brushes | Pencil, pixel, airbrush, watercolor, charcoal, spray and calligraphy. Brush points accept pressure. Set spacing, hardness, opacity, scatter, rotation, stamp and texture. A seed reproduces a mark; `symmetry="x"` mirrors horizontally. Brush texture controls random grain. |
| Paint and effects | Directional smudge, bucket fill, gradients, repeating patterns and seeded clouds, wood, stone and grass. Effects include box/Gaussian blur, sharpening, glow, bloom, shadow, alpha outline, hue, saturation, channel curves, noise, displacement and point lighting. |
| Layers and masks | Rectangular and polygonal selections; move the selected source pixels with `transform`. `set_mask(index)` copies alpha into an editable mask slot; `clip_to(index)` links to the source layer's current raw alpha. Pass `None` to remove either. `mask_from` bakes alpha. |
| Merging | Select any layer above index zero and call `merge_down()`. The editor composites the pair over transparency with their masks, visibility and opacity, then replaces the pair with a normal layer. Backdrop-dependent blend modes can change appearance when isolated this way. Merging rigged layers bakes their affected subtrees. |
| Geometry | Nearest or premultiplied-alpha bilinear resize, crop, affine transform, perspective quad warp and indexed triangle mesh deformation. |
| Color and assets | Named palettes, complement calculation, dominant-color extraction and exact color replacement. Save brush settings as JSON, texture tiles as PNG, and editable object groups as JSON. Define bitmap fonts with binary row strings. |
| Agent inspection | `region_preview` supports a labeled coordinate grid. `difference` returns bounds, changed percentage and per-channel error. Use `contact_sheet` for layers/frames, `preview` for a small composite, and `statistics` for memory and timing. |
| History and recording | `checkpoint()` before a group of edits. Undo and redo survive save/load. With `with c.record("edits.json","start.gpaint"):`, supported public drawing calls become a replayable recipe. Direct byte-buffer writes bypass recording. |
| Animation | Use a live timeline with keyed layers or named bones, or `add_frame(capture=True)` for an independently editable layered frame. `edit_frame(index, commands)` edits a captured frame or freezes an evaluated pose. Easing options are linear, smooth and step. Index zero is the first frame. Durations use milliseconds. `set_loop(0)` repeats forever; positive values count total plays. |
| Exports | RGBA PNG, sprite sheets, GIF89a and APNG. GIF uses a fixed palette, one-bit transparency and centisecond timing. APNG retains RGBA and millisecond timing. The native PNG reader supports grayscale, indexed, RGB, gray-alpha, RGBA, filters and Adam7. Other image formats use optional local Pillow. |

The origin is the upper left. A box is left/top inclusive and right/bottom exclusive. Layer indices start at the bottom. Both `gpt_paint.Canvas` and `studio.Canvas` expose the full API. JSON command signatures are discoverable with `python paint.py --operations`. Examples for common workflows appear in [AGENTS.md](AGENTS.md).

## Performance, compatibility and tests

Canvas creation caps the image at 16,777,216 pixels. Dense layer allocation has a 256 MiB pixel budget. Peak process memory also includes temporary images, animation frames and caches. Use `compact_layer()` for a mostly transparent raster layer. The renderer caches eight-row strips and compares their source bytes on subsequent renders. Explicit `render(backend="numpy")` uses NumPy if locally installed. The standard-library backend is the default.

Current projects use format version 2 and read version 1. Existing version 1 files retain their original pixels and default to single-sample drawing when reopened. See [FORMAT.md](FORMAT.md) for the on-disk layout.

```sh
python -S -m unittest -v
python -S benchmark.py --size 96 --repeats 5
python -S gpt_paint.py monster.gpaint preview.png
```

Running tests with normal site packages also exercises independent Pillow animation decoding and NumPy parity when those packages are available. The tests cover a reference-image checksum, random cache edits, legacy projects, persistent history, the recipe command catalog, masks, sparse layers, named attachments and animation round trips.
