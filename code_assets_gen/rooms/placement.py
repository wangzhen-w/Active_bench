"""A shop's floor plan relative to the fixed robot and overhead rig. Distances in metres."""

from dataclasses import dataclass
from math import cos, radians, sin

from pxr import Gf


@dataclass(frozen=True)
class Placement:
    yaw: float = 0.
    offset_y: float = 0.

    def point(self, x, y, z):
        c, s = cos(radians(self.yaw)), sin(radians(self.yaw))
        return Gf.Vec3d(x*c-y*s, x*s+y*c+self.offset_y, z)

    def mount(self, group):
        """The ceiling lamp hangs over the robot, independent of the walls."""
        a = radians(self.yaw)
        d = -self.offset_y*1000
        return group.local(d*sin(a), d*cos(a), 0, -self.yaw)

    def place(self, item):
        if self.offset_y:
            item.AddTranslateOp().Set(Gf.Vec3d(0, self.offset_y, 0))
        if self.yaw:
            item.AddRotateZOp().Set(self.yaw)


ARCADE = Placement(-16, .156)
