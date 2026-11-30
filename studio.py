"""Full offline painting API."""
from drawing import Canvas as Drawing
from project import Project
from scene import Scene
from animation import Animation


class Canvas(Animation,Scene,Project,Drawing):
    pass
