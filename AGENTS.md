# Drawing with GPT-paint

Run from the repository directory with Python 3.9+. Use `python paint.py --operations` for the current JSON operation names and arguments. See README.md for project and recipe formats.

- Start from a small canvas, such as 128 × 88. Put independently movable parts on named layers.
- For a closed organic silhouette, use path(commands, color, outline, width, samples). Begin a contour with M, add L or cubic C segments and optionally close with Z. Each C takes two control points and an endpoint. Additional contours cut even-odd holes. Colors can include alpha. Samples 1, 2, 4 or 8 control fill coverage; the outline uses the round antialiased brush.
- For example, `{"op":"path","commands":[["M",8,24],["C",8,4,40,4,40,24],["C",40,38,8,38,8,24]],"color":"#a8cf80","outline":"#244741","width":2}` paints one enclosed shape.
- Use `{"op":"layer_info","index":2}` to measure a layer. Bounds are left/top inclusive and right/bottom exclusive. The centroid is alpha weighted; transparency percentage counts fully transparent pixels. Dominant colors include alpha. Measurements describe the raw layer even if it is hidden.
- Inspect the composite with `{"op":"region_preview","box":[20,10,60,40],"scale":4,"grid":10,"path":"detail.png"}`. Scale controls output magnification. Grid labels use the original canvas coordinates. Omit grid for an unobstructed close-up.
- Save a .gpaint checkpoint before revising. Use `{"op":"difference","other":"original.gpaint","path":"changes.png"}` on the revised canvas to report changed composite pixels and save a transparent difference mask.
- Return both the flattened PNG and layered .gpaint file. Run `python agent_demo.py` for a complete drawing and inspection example.
