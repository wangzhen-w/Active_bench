"""A physical display fed by its own lens, visible only through the scene."""

from itertools import count

import numpy as np
from PIL import Image

from .warmup import frame_attempts


def _panel_transfer():
    """Map camera sRGB to linear screen emission, preserving the alpha channel."""
    encoded = np.arange(256) / 255.
    linear = np.where(encoded <= .04045, encoded / 12.92, ((encoded + .055) / 1.055) ** 2.4)
    # The live image and the thumbnail share the same panel brightness.
    channel = np.rint(255 * .48 * linear).astype(int).tolist()
    return channel * 3 + list(range(256))


_PANEL = _panel_transfer()
_WIDTH, _HEIGHT = 900, 1200
_THUMBNAIL = (_WIDTH // 4, _HEIGHT // 4)
_FLASH = 21


class Viewfinder:
    """Drive the phone's two UV windows with a live preview and a shutter thumbnail."""

    _ids = count()

    def __init__(self, lens, material):
        self.lens, self.material = lens, material
        self.sensor = self._product = self._provider = None
        self._pending = False
        self._blink = 0
        # The live window takes the top four fifths of the UV atlas. Keep
        # every lens pixel so close inspection can resolve fine print.
        self._texture = np.zeros((_HEIGHT + _THUMBNAIL[1], _WIDTH, 4), dtype=np.uint8)
        self._texture[:, :, 3] = 255

    def initialize(self, stage):
        import omni.replicator.core as rep
        import omni.ui as ui
        from pxr import Sdf, UsdShade

        self._product = rep.create.render_product(self.lens, (_WIDTH, _HEIGHT))
        self.sensor = rep.AnnotatorRegistry.get_annotator("rgb")
        self.sensor.attach(self._product)
        name = f"ActiveBenchPreview{next(self._ids)}"
        self._provider = ui.DynamicTextureProvider(name)
        self._publish()

        # Bind in the live stage only. The authored asset has no unresolved
        # external texture, and a newly opened episode has no old photograph.
        value = Sdf.ValueTypeNames
        uv = UsdShade.Shader.Define(stage, self.material + "/UV")
        uv.CreateIdAttr("UsdPrimvarReader_float2")
        uv.CreateInput("varname", value.Token).Set("st")
        tex = UsdShade.Shader.Define(stage, self.material + "/Image")
        tex.CreateIdAttr("UsdUVTexture")
        tex.CreateInput("file", value.Asset).Set(Sdf.AssetPath("dynamic://" + name))
        tex.CreateInput("sourceColorSpace", value.Token).Set("raw")
        for axis in ("wrapS", "wrapT"):
            tex.CreateInput(axis, value.Token).Set("clamp")
        tex.CreateInput("st", value.Float2).ConnectToSource(uv.CreateOutput("result", value.Float2))
        surface = UsdShade.Shader.Get(stage, self.material + "/Surface")
        surface.CreateInput("emissiveColor", value.Color3f).ConnectToSource(tex.CreateOutput("rgb", value.Float3))

    def shutter(self):
        """Latch the next rendered frame on any press, even an unsuccessful one."""
        self._pending = True

    def _publish(self):
        self._provider.set_data_array(self._texture.ravel(), [_WIDTH, self._texture.shape[0]])

    def update(self, *, warmup_render=None):
        # Like a real viewfinder the observed display trails the lens by a
        # frame. Never paint a synthetic worksheet or a score-derived cue.
        for _ in frame_attempts(warmup_render):
            pixels = np.asarray(self.sensor.get_data())
            if pixels.shape == (_HEIGHT, _WIDTH, 4):
                break
        else:
            raise RuntimeError(f"Missing viewfinder frame from {self.lens}, received shape {pixels.shape}")
        live = self._texture[:_HEIGHT]
        # The pointwise transfer needs no overlap. Split it to avoid full-frame
        # temporary copies on every simulation step.
        for row in range(0, _HEIGHT, _HEIGHT // 2):
            rows = slice(row, row + _HEIGHT // 2)
            live[rows] = Image.fromarray(pixels[rows]).point(_PANEL)
        if self._pending:
            thumbnail = Image.fromarray(live).resize(_THUMBNAIL, Image.Resampling.BOX)
            self._texture[_HEIGHT:, :_THUMBNAIL[0]] = thumbnail
            self._pending = False
            self._blink = 5
        if self._blink:
            live[:_FLASH] = live[-_FLASH:] = 255
            live[:, :_FLASH] = live[:, -_FLASH:] = 255
            self._blink -= 1
        self._publish()

    def close(self):
        if self.sensor is not None:
            self.sensor.detach()
            self.sensor = None
        if self._product is not None:
            self._product.destroy()
            self._product = None
        self._provider = None
