"""Public GPT-paint API and command-line project renderer."""
from raster_core import over, png_chunk, rgba
from studio import Canvas

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Render a GPT-paint project to PNG")
    parser.add_argument("project")
    parser.add_argument("png")
    args = parser.parse_args()
    Canvas.load(args.project).export(args.png)
