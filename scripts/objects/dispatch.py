"""Build the independent rigid products used at the stockroom and packing workstations."""

from .craft import disk
from .model import plate

POLYMERS = ("https://www.ensingerplastics.com/en-us/-/media/ensinger/files/document-teaser-files/"
            "brochures/shapes/engineering-plastics-manual-english.ashx#page=88")
ALUMINIUM = "https://www.hydro.com/en/global/aluminium/about-aluminium/facts-about-aluminium/"
SILICONE = "https://www.nationalsilicone.com/wp-content/uploads/2023/02/81-SIL-SS.pdf"
BOARD = "https://www.fefco.org/node/1588"
CONTACT = "Dry friction, restitution and damping are estimates. Glued or locked parts form one rigid body."


def silicone(m):
    m.material("Rubber", (.016, .02, .022), .66, 0, 1150, (.86, .69), .08)


def feet(m, x, y, radius, height=2):
    for i, (cx, cy) in enumerate(((-x, -y), (-x, y), (x, -y), (x, y))):
        pad = disk(cx, cy, height/2, radius, height, 32)
        m.part(f"Foot{i}", pad, "Rubber")
        m.convex_collider(f"Foot{i}", pad, "Rubber")


def trim(x, y, z, w, d, h, radius, width):
    return (plate(x, y, z, w, d, h, radius)
            - plate(x, y, z, w - 2*width, d - 2*width, h + 1, radius - width))


def build():
    from . import bottle, parcel, ribbon, stamp, tray_rack

    stamp.build()
    parcel.build()
    tray_rack.build()
    ribbon.build()
    bottle.build()


if __name__ == "__main__":
    build()
