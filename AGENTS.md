# Drawing with GPT-paint

Run from the repository directory with Python 3.9+. Use `python paint.py --operations` for the current JSON operation names and arguments. See README.md for project and recipe formats.

- Start from a small canvas, such as 128 × 88. Put independently movable parts on named layers.
- For a closed organic silhouette, use path(commands, color, outline, width, samples). Begin a contour with M, add L or cubic C segments and optionally close with Z. Each C takes two control points and an endpoint. Additional contours cut even-odd holes. Colors can include alpha. Samples 1, 2, 4 or 8 control fill coverage; the outline uses the round antialiased brush.
- For example, `{"op":"path","commands":[["M",8,24],["C",8,4,40,4,40,24],["C",40,38,8,38,8,24]],"color":"#a8cf80","outline":"#244741","width":2}` paints one enclosed shape.
- Use `{"op":"layer_info","index":2}` to measure a layer. Bounds are left/top inclusive and right/bottom exclusive. The centroid is alpha weighted; transparency percentage counts fully transparent pixels. Dominant colors include alpha. Measurements describe the raw layer even if it is hidden.
- Inspect the composite with `{"op":"region_preview","box":[20,10,60,40],"scale":4,"grid":10,"path":"detail.png"}`. Scale controls output magnification. Grid labels use the original canvas coordinates. Omit grid for an unobstructed close-up.
- Save a .gpaint checkpoint before revising. Use `{"op":"difference","other":"original.gpaint","path":"changes.png"}` on the revised canvas to report changed composite pixels and save a transparent difference mask.
- Return both the flattened PNG and layered .gpaint file. Run `python agent_demo.py` for a complete drawing and inspection example.

## Edit a character across turns

1. Run `python -S marsh_demo.py output`. Reopen `output/marsh.gpaint` using `Canvas.load`, then call `object_info("lantern")`. Its world transform includes the arm, the hand anchor and the body.
2. Call `checkpoint()`, then `object("arm").rotate(-8)` or `object("eye_left").recolor("#ffc479")`. Save another .gpaint file and use `difference` against the first. Undo can be restored in a later Python process.
3. Keys drive the animated pose. To change a keyed arm angle in frame 3, run `keyframe("arm",3,{"angle":-32},"smooth")`. A base-pose edit and a key edit affect different outputs. To paint one frame independently, use `edit_frame(3,[{"op":"add_layer","name":"Spark"},{"op":"pixel","x":90,"y":36,"color":"#fff"}])`.
4. Export an APNG for full color, a GIF for chat playback, or a sheet with `contact_sheet("sheet.png",columns=4)`. Return the editable project alongside the preview.

Use `add_object(name,commands,parent=...,anchors=...)` for parts that should follow each other. Put several shapes in a single object's command list when they move as one. Use raw paint layers for brushwork and filters. A named object's base pixels are regenerated from its source when its pose changes; its public drawing methods require rasterizing before direct painting.

Use `set_quality(1)` for pixel art. New illustrations default to 4×4 coverage. For a soft halo, place the light on its own paint layer, call `effect("glow",radius=5,color="#ffb259",amount=1.5)`, and use `region_preview` to inspect it.

Palette names work anywhere drawing commands accept a color, including brush ink, gradient stops, and effect tints. Object sources capture the resolved RGBA colors when edited. A rejected multi-property keyframe leaves all tracks unchanged. Across opposite-sign scale keys, linear and smooth tracks interpolate the absolute size and flip direction at the midpoint. Step easing holds the original pose until the destination key.
