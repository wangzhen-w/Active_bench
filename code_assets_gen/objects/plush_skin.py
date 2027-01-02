"""The five prize patterns. All pieces use the same broad seat and face local -X."""

import numpy as np
from scipy.interpolate import PchipInterpolator

from .plush_fabric import Cloth, signed_power


# Half sections through the seat, belly dart, cheek gusset and crown, in mm.
_SECTION = PchipInterpolator(
    [0, .8, 2, 6, 12, 20, 29, 35, 39, 42, 45, 49, 56, 63, 71, 78, 85, 92, 98, 102, 105, 106],
    [[19, 22, 25, 30, 34, 39, 41.8, 41, 39.2, 38.6, 41, 44, 45.8, 45.5, 44, 41, 37, 31, 24, 18, 9, 0],
     [21, 24, 27, 32, 37, 42, 44.1, 43, 41, 40, 43.5, 47, 49.8, 49.5, 48, 45, 40, 34, 26, 19, 10, 0]],
    axis=1,
)


class Pattern:
    def __init__(self, kind, shelf):
        self.kind = kind
        self.cloth = Cloth(shelf)

    def radii(self, z):
        x, y = _SECTION(z)
        if self.kind in {"penguin", "frog"}:
            # Shorter necks use a shallower dart.
            ease = (4.4 if self.kind == "penguin" else 2.1) * np.exp(-((z-42)/8)**2)
            x, y = x+ease, y+ease
        return x, y

    def round(self, a, z):
        """Cloth pulls in along the back seam, around the eyes and at the crown."""
        rx, ry = self.radii(z)
        c = np.cos(a)
        y = ry*np.sin(a)
        seam = np.exp(-((y-.8*np.sin(.12*z))/1.65)**2)
        pinch = np.where(c < 0, 1., np.clip((z-71)/12, 0., 1.))
        puff = .38*np.cos(6*a+.018*z) + .28*np.sin(3*a-.16*z) + .18*np.sin(7*a+.26*z)
        x = -c*rx*(1 + (puff - 1.25*seam*pinch)/45.)
        if self.kind != "frog":
            x += 1.15*np.exp(-((np.abs(y)-18)/6.5)**2-((z-69)/7)**2)*np.maximum(0., c)
        return x, y, z

    def face(self, y, z):
        return self.round(np.arcsin(np.clip(y/self.radii(z)[1], -1., 1.)), z)[0]

    def front(self, p):
        p[..., 0] += self.face(p[..., 1], p[..., 2])

    def body(self):
        cloth = self.cloth
        segments = 40 if cloth.shelf else 80
        n = 30 if cloth.shelf else 56
        a, z = np.meshgrid(np.linspace(-np.pi, np.pi, segments+1),
                           53 + 53*np.sin(np.linspace(-np.pi/2, np.pi/2, n+1)))
        p = np.stack(self.round(a, z), axis=-1)
        cloth.grid("Pile", np.concatenate((np.zeros_like(p[:1]), p), axis=0))
        if not cloth.shelf:
            # Ladder stitch on the filling opening. The two edges meet in a shallow groove.
            for i, z0 in enumerate(np.arange(23., 60., 3.2)):
                z = np.linspace(z0, z0+2.45, 5)
                y = np.linspace(-.82, .82, 5) * (-1)**i + .8*np.sin(.12*z)
                x = self.round(np.pi - np.arcsin(y/self.radii(z)[1]), z)[0]
                lift = [-.38, .32, .56, .32, -.38]
                cloth.thread("Pile", np.column_stack((x+lift, y, z)), .34, axis=(0, 1, 0))
        # Folded satin care label emerging above the seat at the rear.
        cloth.pad("Cream", (30, 18, 17.6), (8.1, 4.4, .47), (5, 28, 30), shape=.64, count=14)

    def paws(self, side):
        cloth = self.cloth
        s = side
        if self.kind == "penguin":
            cloth.pad("Pile", (-9, s*45.6, 41.5), (13, 9.1, 26), (-s*7, -10, 0), taper=.19, count=28)
            cloth.pad("Trim", (-28, s*18.5, 9), (15.2, 12, 8.7), (s*3, 6, -s*9), shape=.84, count=24)
            return
        cloth.pad("Pile", (-21.7, s*39.8, 36.8), (15, 13, 18.7), (-s*17, 24, 0), taper=.21, count=28)
        cloth.pad("Pile", (-24, s*23, 13), (19, 15, 14), (0, -9, 0), shape=.87, count=28)
        cloth.pad("Patch", (-40, s*23, 12.6), (4.4, 11.3, 10.4), (0, 5, 0), shape=.87)
        if self.kind == "bear":
            for d in (-1, 0, 1):
                cloth.pad("Rose", (-43.7, s*23+4.15*d, 17-1.35*abs(d)), (.98, 1.6, 1.95),
                          (d*13, 14, -9*d), count=14)
        elif self.kind == "frog":
            for d in (-1, 0, 1):
                cloth.pad("Patch", (-40.5, s*23+6*d, 17.7-1.5*abs(d)), (3.3, 4., 5.4),
                          (-16*d, 15, 0), count=14)

    def ears(self, s):
        cloth = self.cloth
        if self.kind == "bear":
            cloth.pad("Pile", (-1, s*33, 92), (12, 18, 18), (-s*8, 5, -s*12), count=28)
            cloth.pad("Patch", (-10.1, s*35.6, 94.3), (4.4, 11.8, 11.6), (-s*8, 10, -s*12))
        elif self.kind == "bunny":
            z, a = (113, 18) if s == 1 else (115, -8)
            cloth.pad("Pile", (2, s*19, z), (11, 12, 31), (-a, 7, 0), taper=-.13, count=30)
            cloth.pad("Patch", (-6.4, s*19, z+.9), (3.8, 7.3, 22.8), (-a, 7, 0), taper=-.17)
            if s == 1:
                for angle in np.arange(5)*2*np.pi/5.:
                    y = 29+6.8*np.sin(angle)
                    z = 93+6.8*np.cos(angle)
                    cloth.pad("Cream", (-16, y, z), (4.8, 4.6, 6.), (-np.degrees(angle), 3, 0), count=16)
                cloth.pad("Gold", (-20, 29, 93), (4., 4.9, 4.8), count=18)
        elif self.kind == "cat":
            colour = "Patch" if s == 1 else "Trim"
            cloth.pad(colour, (-4, 32*s, 91), (12.5, 14.7, 21), (-s*21, 2, 0),
                      shape=.83, taper=.62, count=28)
            cloth.pad("Rose", (-13.7, 34*s, 97), (3.4, 6.9, 9.4), (-s*22, 16, 0),
                      shape=.82, taper=.40, count=18)
        elif self.kind == "frog":
            cloth.pad("Pile", (-10, s*26, 94), (16, 16, 16), count=28)
            cloth.pad("Cream", (-23.5, s*26.6, 95), (5.7, 11.2, 11), (0, 6, -s*7))

    def eyes(self, s):
        cloth = self.cloth
        if self.kind == "frog":
            cloth.pad("Floss", (-28.5, s*25.3, 95.6), (2.3, 4.8, 5.2))
            cloth.pad("Cream", (-30.6, s*25.3+.95, 97.1), (.67, 1.12, 1.22), count=12)
        else:
            depth = 2.6 if self.kind == "penguin" else .55
            cloth.pad("Floss", (-depth, s*18, 69), (2.4, 4., 5.1), warp=self.front, count=24)
            cloth.pad("Cream", (-depth-2.28, s*18+1., 70.6), (.66, .97, 1.1), warp=self.front, count=12)
        if self.kind == "cat":
            for slope in (-1, 1):
                y = np.linspace(26.5, 39., 7)*s
                z = 59.8 + slope*np.linspace(2., 4.3, len(y))
                self.stitch(y, z, 1.07)
        elif self.kind != "penguin":
            cloth.pad("Rose", (-.32, s*30, 60), (1.68, 5.48, 3.72), (s*7, 0, 0), warp=self.front)
            if self.kind in {"bunny", "bear"} and not cloth.shelf:
                for y0 in (s*30-1.7, s*30+1.7):
                    z = np.linspace(57.5, 62.5, 7)
                    y = y0 + .3*(z-60)
                    x = self.face(y, z) - 1.8 + .13*(z-60)**2
                    cloth.thread("Cream", np.column_stack((x, y, z)), .29)

    def stitch(self, y, z, width):
        x = self.face(y, z)
        if self.kind == "bear":
            x -= .55 + 7*np.sqrt(np.maximum(0., 1-(y/16.9)**2-((z-58)/12.8)**2))
        # Bury the ends, as on a real satin stitch.
        lift = np.full(len(x), width*.91)
        lift[[0, -1]] = .01
        self.cloth.thread("Floss", np.column_stack((x-lift, y, z)), width)

    def mouth(self):
        cloth = self.cloth
        if self.kind == "penguin":
            # A folded bill. The upper flap overhangs the smaller lower one.
            cloth.pad("Trim", (-5, 0, 58.2), (6.3, 10.2, 3.9), (0, 8, 0), warp=self.front)
            cloth.pad("Trim", (-4.2, 0, 54.5), (4.9, 9, 3.1), (0, 3, 0), warp=self.front)
            return
        if self.kind == "frog":
            t = np.linspace(-1., 1., 21)
            self.stitch(t*19, 58.7+7*t*t+1.5*t**6, 1.47)
            return
        if self.kind == "bear":
            cloth.pad("Patch", (-.55, 0, 58), (7, 16.9, 12.8), shape=.98, warp=self.front, count=32)
            cloth.pad("Floss", (-7.4, 0, 62.4), (2.55, 5.9, 4.), taper=-.23, warp=self.front)
        else:
            cloth.pad("Rose", (-1.2, 0, 61.1), (1.93, 3.87, 2.73), taper=-.24, warp=self.front)
        self.stitch(np.zeros(8), np.linspace(61, 55.5, 8), 1.)
        for s in (-1, 1):
            t = np.linspace(0, np.pi, 12)
            self.stitch((1-np.cos(t))*4.3*s, 56.2 - 2.75*np.sin(t), 1.12)

    def inlay(self):
        """Single cloth panel fitted to the curved surface, with edges tucked under the nap."""
        penguin = self.kind == "penguin"
        steps = 22 if self.cloth.shelf else 38
        if not penguin:
            steps //= 2
        u, v = np.meshgrid(*[np.linspace(-np.pi/2, np.pi/2, steps+1)]*2)
        if penguin:
            # One scalloped bib runs from the belly to both sides of the brow.
            z = 48 + 40*np.sin(v)
            width = PchipInterpolator([8, 12, 23, 33, 45, 50, 60, 67],
                                      [.15, 14, 24, 27, 25, 27, 33, 33])(np.minimum(z, 67))
            top = z > 67
            width[top] = 17 + 16*np.sqrt(1.-((z[top]-67)/21)**2)
            y = width*np.sin(u)
            dip = 7.3*np.exp(-(y/7.5)**2)
            z -= dip*np.clip((z-72)/16., 0., 1.)
            hem = np.minimum(1., np.cos(v)*3)
        else:
            z = 85 + 9.7*np.sin(v)
            y = self.radii(z)[1]*np.sin(.55+.34*np.sin(v)+.46*np.sin(u)*np.cos(v))
            hem = np.cos(v)
        x = self.face(y, z) + .36 - 2.8*(np.cos(u)*hem)**.57
        self.cloth.grid("Patch", np.stack((x, y, z), axis=-1), patch=True)
        if self.kind == "cat":
            # Asymmetric charcoal panel from the kitten's dark ear over its crown.
            z = 90 + 13.7*np.sin(v)
            y = -self.radii(z)[1]*np.sin(.69-.36*np.sin(v)+.58*np.sin(u)*np.cos(v))
            x = self.face(y, z) + .38 - 2.65*(np.cos(u)*np.cos(v))**.57
            self.cloth.grid("Trim", np.stack((x, y, z), axis=-1), patch=True)

    def scarf(self):
        """Ribbed winter scarf tied over one shoulder. The ends have short tassels."""
        cloth = self.cloth
        u, v = np.meshgrid(np.linspace(-np.pi, np.pi, 97), np.linspace(-np.pi, np.pi, 25))
        z = 39.5 + 2.2*np.sin(u) + 1.15*np.cos(3*u+.4) + 10.25*signed_power(np.sin(v), .65)
        w = 4.3 + 5.7*signed_power(np.cos(v), .69) + .38*np.sin(2*v+4*u)
        p = np.stack((-(40+w)*np.cos(u), (42+w)*np.sin(u), z), axis=-1)
        cloth.grid("Trim", p)
        cloth.pad("Trim", (-43.7, -23, 39.1), (10.2, 13.5, 11.2), (-14, 0, 21), shape=.8, count=28)
        for x, y, roll, yaw in ((-47., -15., 27, 15), (-40., -32., -31, 32)):
            angles = (roll, -4, yaw)
            cloth.pad("Trim", (x, y, 27.), (4.9, 9., 15.2), angles, shape=.63, taper=-.18)
            # Cream stripe knitted into each end just above the fringe.
            angle = np.radians(roll)
            hem = (x+.3, y+8*np.sin(angle), 27.-8*np.cos(angle))
            cloth.pad("Cream", hem, (4.7, 8.4, 2.35), angles, shape=.48, taper=-.13)
            end = y + 14*np.sin(np.radians(roll))
            for d in range(-6, 7, 2):
                x0 = x+1.2-d*np.sin(np.radians(yaw))
                z = 14.5 + d*np.sin(np.radians(roll))
                t = np.linspace(0., 1., 8)
                path = np.column_stack((x0-.85*np.sin(4*t+d), end+.8*d+.38*t*d, z+2.6-7*t))
                cloth.thread("Trim", path, 1.12)

    def sew(self):
        self.body()
        if self.kind == "bear" and not self.cloth.shelf:
            self.scarf()
        elif self.kind == "penguin":
            self.inlay()
        elif self.kind == "frog":
            self.cloth.pad("Patch", (-.42, 0, 30), (2.6, 27, 20), warp=self.front, count=30)
        elif self.kind == "cat":
            self.inlay()
            t = np.linspace(0., 1., 16)
            path = np.column_stack((28+19*np.sin(2.1*t), -19+32*t*t, 22+13*np.sin(2.7*t)))
            self.cloth.thread("Trim", path, 6.6, axis=(0, 0, 1))
        for s in (-1, 1):
            self.paws(s)
            self.ears(s)
            self.eyes(s)
        self.mouth()
        return self.cloth
