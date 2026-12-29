"""Room shell, glazing and standard hardware. Interior dimensions are in millimetres."""

from dataclasses import dataclass

from code_assets_gen.objects.model import box, face, union
from .geometry import blank, pin


@dataclass(frozen=True)
class Window:
    y: int
    width: int
    bottom: int
    top: int
    columns: int = 2
    rows: int = 1
    frame: str = "charcoal_powder_coat"


def shell(room, half_x, half_y):
    """Slab top is Z=0. Both ceiling drops terminate at the common fixture rail."""
    room.group("Ground").box("studio_floor", 0, 0, -55, 2*half_x, 2*half_y, 110)
    frame = room.group("Ceiling")
    frame.box("ivory_paint", 0, 0, room.ceiling+50, 2*half_x, 2*half_y, 100)
    frame = room.placement.mount(frame)
    for y in (-440, 440):
        frame.cyl("satin_steel", 0, y, room.ceiling-8, 42, 16)
        frame.cyl("charcoal_powder_coat", 0, y, room.ceiling-24, 18, 16)
        span = room.ceiling-32-2618
        frame.cyl("satin_steel", 0, y, 2618+span/2, 5, span)
        frame.cyl("satin_steel", 0, y, 2609, 13, 18)


def glazing(g, x, opening):
    """Divide a punched opening into individually glazed, gasketed lights."""
    w = opening
    height = w.top - w.bottom
    mid = (w.top + w.bottom)/2
    rim, post = 54, 38
    for side in (-1, 1):
        g.box(w.frame, x, w.y, mid+side*(height-rim)/2, 92, w.width, rim, 2)
        g.box(w.frame, x, w.y+side*(w.width-rim)/2, mid, 92, rim, height-2*rim, 2)
        # A narrow inside return covers the joint between the jamb and the plaster.
        g.box(w.frame, x-58, w.y+side*(w.width-17)/2, mid+4, 24, 17, height-40, 1.5)
        # Continuous perimeter seal and recessed glazing bead. Keep the glass clear.
        g.box("charcoal_rubber", x-46, w.y+side*(w.width/2-39), mid,
              4, 6, height-76, .8, contact=False)
        g.box("charcoal_rubber", x-46, w.y, mid+side*(height/2-39),
              4, w.width-76, 6, .8, contact=False)
    g.box(w.frame, x-58, w.y, w.top-8, 24, w.width, 16, 1.5)
    dy = (w.width-2*rim+post)/w.columns
    dz = (height-2*rim+post)/w.rows
    for col in range(w.columns):
        y = w.y + (col-(w.columns-1)/2)*dy
        if col:
            g.box(w.frame, x, y-dy/2, mid, 76, post, height-2*rim, 2)
        for row in range(w.rows):
            z = mid + (row-(w.rows-1)/2)*dz
            if row:
                g.box(w.frame, x, y, z-dz/2, 76, dy-post, post, 2)
            for side in (-1, 1):
                g.box("black_rubber", x, y, z+side*(dz-post-7)/2, 28, dy-post, 7)
                g.box("black_rubber", x, y+side*(dy-post-7)/2, z, 28, 7, dz-post-14)
            g.box("thin_window_glass", x, y, z, 6, dy-post-14, dz-post-14)
            for side in (-1, 1):
                g.box(w.frame, x-24, y, z+side*(dz-post-5)/2, 19, dy-post, 5, 1, contact=False)
                g.box(w.frame, x-24, y+side*(dy-post-5)/2, z, 19, 5, dz-post-10, 1, contact=False)
    if w.bottom < 1450 and w.columns > 1:
        y = w.y + (1-w.columns/2)*dy
        z = max(995, w.bottom+240)
        g.part("satin_metal", face(x-42, y, z, 8, 32, 112, 7, 1.5))
        g.cyl(w.frame, x-63, y, z+20, 11, 34, "x", sides=16)
        g.part(w.frame, face(x-86, y, z-32, 16, 19, 126, 8, 3))


def entry(g, x, y, width, height, finish, plaque=None):
    """Closed flush door set into a full-height cutout, with return lever and hinges."""
    jamb = 45
    for side in (-1, 1):
        g.box("satin_metal", x+60, y+side*(width-jamb)/2, height/2, 128, jamb, height, 3)
    g.box("satin_metal", x+60, y, height-jamb/2, 128, width-2*jamb, jamb, 3)
    g.box(finish, x+31, y, (height-jamb)/2, 52, width-2*jamb-6, height-jamb-8, 2)
    g.box("satin_metal", x-6, y, 2, 150, width-2*jamb, 4, 1)
    for z in (270, 1020, height-270):
        g.cyl("satin_steel", x-3, y+width/2-jamb-2, z, 9, 105)
    handle = y-width/2+jamb+72
    for z in (920, 1000):
        g.cyl("satin_steel", x, handle, z, 30, 10, "x")
    g.cyl("charcoal_powder_coat", x-7, handle, 920, 10, 4, "x")
    g.cyl("satin_steel", x-32, handle, 1000, 12, 54, "x")
    g.cyl("satin_steel", x-59, handle+60, 1000, 11, 142, "y")
    g.box("satin_metal", x+3, y, 128, 4, width-2*jamb-18, 244, 1)
    switch = y-width/2-130
    g.part("ivory_paint", face(x-6, switch, 1100, 12, 93, 98, 9, 2))
    for dy in (-18, 18):
        g.box("cream_enamel", x-15, switch+dy, 1100, 6, 34, 59, 1.5)
    if plaque:
        # The nearer arm of the overhead closer pivots on its case and the return on the jamb.
        g.box("warm_gray_metal", x-21, y+235, height-115, 52, 218, 68, 5)
        g.rod("dark_steel", (x-27, y+173, height-81), (x-152, y+288, height-65), 7)
        g.rod("dark_steel", (x-152, y+288, height-65), (x-4, y+356, height-24), 6)
        g.part("charcoal_metal", face(x+1, y, 1540, 8, 360, 99, 9, 1))
        g.label("cream_enamel", plaque, x-3, y, 1540, 33)
    else:
        # Shallow matching oak mouldings on the pantry door.
        for lo, hi in ((345, 925), (1080, height-180)):
            for side in (-1, 1):
                g.box(finish, x-2, y+side*280, (lo+hi)/2, 14, 36, hi-lo, 4)
                g.box(finish, x-2, y, (lo+hi+side*(hi-lo-36))/2, 14, 524, 36, 4)


def wall(room, yaw, depth, half_width, *, windows=(), door=None, skirting="charcoal_powder_coat"):
    """Side walls stop at the corners, the front and back walls cap them."""
    name = {0: "FrontWall", 90: "LeftWall", 180: "RearWall", -90: "RightWall"}[yaw]
    g = room.group(name, yaw)
    span = 2 * half_width
    h = room.ceiling
    body = box(depth+70, 0, h/2, 140, span+(0 if yaw % 180 else 280), h)
    base = box(depth-8, 0, 47, 16, span-(0 if yaw % 180 else 32), 94)
    cuts = []
    for w in windows:
        if abs(w.y)+w.width/2 > half_width or w.top > h:
            raise ValueError(f"Opening outside {room.name}/{name}")
        cuts.append(box(depth+70, w.y, (w.bottom+w.top)/2, 200, w.width, w.top-w.bottom))
        glazing(g, depth+70, w)
        if w.bottom > 0:
            g.box(w.frame, depth-18, w.y, w.bottom+12, 84, w.width, 24, 3)
    if door:
        y, width, height = door[:3]
        cuts.append(box(depth+70, y, height/2-1, 200, width, height+2))
        entry(g, depth, *door)
    if cuts:
        apertures = union(cuts)
        body -= apertures
        base -= apertures
    g.part("studio_plaster", body)
    g.part(skirting, base)


def pull(g, x, y, z, width=154, *, finish="satin_steel", vertical=False):
    """Return bar mounted on a cabinet door whose front lies at x."""
    for side in (-1, 1):
        offset = side*(width-26)/2
        g.cyl(finish, x-15, y if vertical else y+offset, z+offset if vertical else z, 6, 30, "x")
    g.cyl(finish, x-30, y, z, 7, width, "z" if vertical else "y")


def caster(g, x, y):
    """100 mm fixed wheel, steel fork and flange. Load-bearing deck starts at 130 mm."""
    wheel = pin(50, 32, 32) - pin(30, 38, 24)
    hub = pin(30, 38, 24) - pin(8, 42, 8)
    g.part("black_rubber", wheel.rotate((0, 90, 0)).translate((x, y, 50)))
    g.part("satin_metal", hub.rotate((0, 90, 0)).translate((x, y, 50)))
    for sign in (-1, 1):
        g.box("satin_steel", x+sign*21, y, 77, 4, 36, 78, 1.5)
    g.cyl("charcoal_powder_coat", x, y, 50, 8, 54, "x", sides=8)
    g.box("satin_metal", x, y, 119, 46, 36, 6, 1)
    g.box("charcoal_powder_coat", x, y, 126, 68, 70, 8, 2)


def louvres(g, x, y, z, width, count, finish):
    """Shallow ventilation grille on an appliance or metal panel."""
    g.box("black_rubber", x-1.5, y, z, 3, width, count*15)
    for i in range(count):
        rib = blank(10, width, 5, 1).rotate((0, -28, 0))
        g.part(finish, rib.translate((x-7, y, z+(i-(count-1)/2)*15)))
