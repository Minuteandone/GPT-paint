# GPT-paint project format

A project is a ZIP archive. Read project.json first. Its integer version distinguishes supported schemas. Canvas coordinates and raster bytes are row-major, top to bottom. Pixel samples are straight RGBA, eight bits per channel. Compositing uses source-over and encodes straight alpha in the output.

| Member | Meaning |
| --- | --- |
| project.json | width, height, active layer index, selection, bottom-to-top layer metadata, quality, named palettes, brushes, fonts, timeline and loop count |
| N.rgba | Dense layer N; exactly width × height × 4 bytes |
| N/B.block | Optional sparse equivalent. sparse_blocks lists the occupied 4096-byte blocks. Missing blocks contain zero. The last block can be shorter. |
| N.mask | Optional per-pixel coverage, width × height bytes |
| undo/N, redo/N | Ordered compact project snapshots without nested history. The final entry in each stack is the next restore point. |
| thumbnail.png | A fitted RGBA preview, up to 96 pixels per side, readable directly from the ZIP |

Version 1 has dense layer members and basic metadata. Loading supplies missing defaults and leaves raster data intact. Saving produces version 2 in a temporary file and atomically replaces the destination.

A node in layer metadata stores an object's commands or base raster, local transform, parent, anchors, optional anchor attachment, tags and animation tracks. The layer raster holds the evaluated base pose. Source commands remain available for revision. A clip identifies a mask source by stable layer ID. Group opacity and visibility propagate through the parent chain.

A timeline entry has a duration in milliseconds. Live entries evaluate the layer or node key tracks at the entry index. Captured entries include an editable layered project encoded as base64. The reader also accepts earlier flattened RGBA captures. Numeric tracks store property values and easing at frame indices. An asset JSON file stores a named subtree in parent-first order. Zero loops means infinite playback.
