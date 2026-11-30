"""Full offline painting API."""
from drawing import Canvas as Drawing
from project import Project
from scene import Scene


class Canvas(Scene,Project,Drawing):
    pass
