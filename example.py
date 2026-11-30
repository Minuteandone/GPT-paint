"""Draw a small pond badge. Run with python example.py."""
from studio import Canvas


def draw():
    page = Canvas(128, 96)
    page.gradient((0, 0), (0, 95), ("#183c50", "#448f83"))
    page.add_layer("Ripples")
    for x, y, width in [(5, 69, 30), (79, 49, 36), (86, 74, 23), (14, 39, 18)]:
        page.stroke([(x, y), (x+width, y)], "#a7ffee70", 1)
    page.add_layer("Lily pad")
    page.ellipse((19, 42, 107, 75), "#193f3b")
    page.ellipse((19, 39, 107, 71), "#85c789")
    page.select((64, 54, 106, 72))
    page.stroke([(65, 55), (104, 68)], "#fff", width=4, erase=True)
    page.select()
    page.add_layer("Frog")
    for x in (47, 79):
        page.ellipse((x-9, 26, x+10, 45), "#bce28a")
    page.ellipse((36, 31, 91, 59), "#bce28a")
    for x in (47, 79):
        page.ellipse((x-2, 31, x+3, 37), "#16373d")
    page.curve([(52,43),(56,51),(70,51),(74,43)], "#315c50", 2)
    page.add_layer("Caption")
    page.text(29, 80, "POND CLUB", "#def7cb", 2)
    return page


if __name__ == "__main__":
    canvas = draw()
    canvas.save("pond.gpaint")
    canvas.export("pond.png")
