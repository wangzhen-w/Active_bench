"""Fixed, in-world print and instrument displays. No episode inputs."""

from functools import lru_cache
from pathlib import Path

from matplotlib import get_data_path
from PIL import ImageFont


@lru_cache(maxsize=48)
def font(size, bold=False):
    file = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(Path(get_data_path()) / "fonts/ttf" / file), size)
