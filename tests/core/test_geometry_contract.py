import numpy as np

from core.geometry.triangle import Triangle
from core.image import check_geometry_pixels


def test_triangle_pixels_matches_geometry_checker_contract():
    triangle = Triangle([(1, 1), (6, 1), (1, 6)])
    y, x_min, x_max = triangle.pixels()
    assert y == 1 and len(x_min) == len(x_max) == 6
    frame = np.full((8, 8, 3), 127, dtype=np.uint8)
    assert check_geometry_pixels(frame, triangle, (0, 255, 0, 255, 0, 255))
