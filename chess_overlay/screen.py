"""Physical-pixel screen capture. Only an explicit search reads complete displays."""
from dataclasses import dataclass

import cv2
import mss
import numpy as np

from .detection import find_boards


@dataclass(frozen=True)
class Area:
    left: int
    top: int
    size: int

    @property
    def box(self):
        return (self.left, self.top, self.left + self.size, self.top + self.size)


def capture(area: Area) -> np.ndarray:
    with mss.mss() as screen:
        return cv2.cvtColor(np.asarray(screen.grab(area.box)), cv2.COLOR_BGRA2RGB)


def locate() -> Area:
    regions = []
    with mss.mss() as screen:
        for monitor in screen.monitors[1:]:
            rgb = cv2.cvtColor(np.asarray(screen.grab(monitor)), cv2.COLOR_BGRA2RGB)
            for x, y, side in find_boards(rgb):
                regions.append(Area(monitor["left"] + x, monitor["top"] + y, side))
    if not regions:
        raise ValueError("Board not found. Use Select area to mark the 8 × 8 grid without its border.")
    return max(regions, key=lambda a: a.size)
