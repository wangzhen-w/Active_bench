"""A sprung jewellery box with an adjustable strike and a pad of red transfer ink."""

from pxr import Gf, UsdGeom, UsdPhysics

from .craft import BEECH, ESTIMATES, STEEL, disk, rgb, smooth_turns
from .instrument_parts import MATERIALS, STOCK, Assembly, front, prism
from .model import Model, box, plate, union
from .trim import ring, screws, surround

HINGE = (80., 0., 65.)
SLIDE = (-62., 0., 65.)
NOTES = [
    "Original small box with a sprung stay, magnetic buttons and a horizontal slotted strike.",
    "The brass pin and socket bear directly on one another. Adjusting-screw friction is a limited damper.",
    "The stay is a torsion spring. Magnetic pull is approximated from the distance between the two faces.",
    "Rolled suede and transfer felt use rigid backing. Transfer ink is a thin surface deposit.",
    "Longitudinal wood grain, decorative fillets, thin inlay and hinge knuckles are finish detail.", ESTIMATES,
]
SOURCES = [BEECH, STEEL, *STOCK]


def stock(path, name):
    m = Model(path, name)
    for mat in ("Rubber", "Brass", "Steel", "Ink"):
        m.material(mat, *MATERIALS[mat])
    m.material("Walnut", rgb("774027"), .39, 0., 655., (.49, .37))
    m.material("Beech", rgb("dfad76"), .49, 0., 705., (.51, .41))
    m.material("Suede", rgb("294c47"), .91, 0., 175., (.61, .48))
    m.material("Vermilion", rgb("d72326"), .72, 0., 322., (.58, .42))
    m.finish(["Walnut", "Beech"], pattern="wood", tile_mm=92.)
    m.finish(["Brass", "Steel"], pattern="brushed", tile_mm=36.)
    m.finish(["Suede", "Vermilion"], tile_mm=17.)
    return m


def base():
    m = stock("jewel_case/Box", "Box")
    prism(m, "Foot", (0, 0, 1.5), (152, 216, 3), "Rubber", 7, .7)
    prism(m, "Floor", (0, 0, 10), (160, 224, 14), "Walnut", 9, 1.2)
    # The front rail leaves a pocket under the receiver over the entire adjustment stroke.
    stock_box = plate(0, 0, 40.5, 160, 224, 47, 9, .7)
    stock_box -= plate(9, 0, 42, 112, 195, 55, 7)
    stock_box -= box(-65, 0, 56, 33, 132, 22)
    m.part("Stiles", stock_box, "Walnut")
    for i, s in enumerate((-1, 1)):
        m.collider(f"End{i}", (0, s*104., 40.5), (150, 14, 47), "Walnut")
        m.collider(f"Shoulder{i}", (-64., s*81.5, 54.5), (32, 31, 19), "Walnut")
        prism(m, f"Magnet{i}", (-62, s*80, 64.5), (12, 13, 1), "Steel", 3)
        hinge = front(disk(0, 0, 0, 4.2, 39.), 80, s*74., 65)
        m.detail(f"Hinge{i}", hinge, "Brass")
    m.collider("Back", (72.5, 0, 40.5), (15, 194, 47), "Walnut")
    m.collider("Front", (-63.5, 0, 31), (33, 194, 28), "Walnut")
    m.collider("Rail", (-47.8, 0, 54.5), (1.4, 194, 19), "Walnut")
    m.detail("TopLip", box(-64., 0, 45.05, 30, 132, .1), "Ink")
    m.detail("Shoe", box(-54., 0, 51.4, 5.5, 130, 12.6), "Brass")
    m.detail("Trim", surround(160.25, 224.25, 9.12, .16, 1.25).translate((0, 0, 18.2)), "Brass")
    prism(m, "Liner", (9, 0, 23), (111, 193, 12), "Suede", 6)
    # Upholstered rolls, separated by narrow slits for rings.
    for i in range(7):
        x = -38.+i*15.6
        roll = front(disk(0, 0, 0, 7.75, 185), x, 0., 36.75)
        m.part(f"Roll{i}", roll, "Suede")
        m.convex_collider(f"Roll{i}", roll, "Suede")
    m.frame("Pivot", HINGE)
    m.frame("Socket", SLIDE)
    m.export(NOTES, SOURCES)


def lid():
    m = stock("jewel_case/Lid", "Lid")
    prism(m, "Panel", (-80., 0, 5), (160, 224, 10), "Walnut", 9, 1.1)
    m.detail("Fillet", surround(139., 203., 7., 1.35, .16).translate((-80., 0, 10.)), "Brass")
    m.detail("String", surround(132., 196., 6., .74, .16).translate((-80., 0, 10.)), "Beech")
    ornament = ring(13, .7, .18)
    for a in range(0, 360, 45):
        ornament += ring(6., .56, .18).translate((6., 0., 0.)).rotate((0, 0, a))
    m.detail("Rosette", ornament.translate((-80., 0., 10.)), "Brass")
    for i, s in enumerate((-1, 1)):
        m.detail(f"Button{i}", disk(-142., s*80., -.02, 6., .1), "Steel")
    m.detail("Escutcheon", plate(-142., 0., -.06, 22, 81, .15, 5), "Brass")
    pin = disk(-142., 0., -6., 4., 12., 32)
    m.part("Stud", pin, "Brass", "Latch")
    m.convex_collider("Stud", pin, "Brass", "Latch", cook_scale=5.)
    smooth_turns(m, "Stud")
    variants = {str(i): {"Latch": (0., y, 0.)} for i, y in enumerate((-20., -15., -10., 10., 15., 20.))}
    m.export(NOTES, SOURCES, variants, variant_set="Pin")


def keeper():
    m = stock("jewel_case/Keeper", "Keeper")
    # The 14 x 13 mm throat leaves room for the sweep of the pin about the hinge.
    face = plate(0., 0., -3., 31., 86., 6., 4., .5) - plate(0., 0., -3., 14., 13., 9., 2.)
    m.part("Face", face, "Brass")
    for i, s in enumerate((-1, 1)):
        m.collider(f"Side{i}", (0., s*24.75, -3.), (31., 36.5, 6.), "Brass")
        m.collider(f"Edge{i}", (s*11.25, 0., -3.), (8.5, 13., 6.), "Brass")
        m.detail(f"Slide{i}", plate(0., s*33., .03, 4., 14., .08, 1.95), "Ink")
    screws(m, "Retainers", [(0, y, .05) for y in (-32., 32.)], "Steel", "Ink", radius=2.7)
    prism(m, "Bracket", (-22., 0., -4.), (13., 22., 4.), "Brass", 1.5)
    prism(m, "Tab", (-39., 0., -19.), (21., 23., 34.), "Brass", 4., 1.)
    m.detail("Knurl", union(box(-49.5, 0, z, .4, 16., .77) for z in range(-31, -5, 3)), "Ink")
    m.frame("Grip", (-39., 0., -19.))
    m.export(NOTES, SOURCES)


def pad():
    m = stock("inking_pad", "Pad")
    prism(m, "Back", (0., 0., 3.), (34., 66., 6.), "Beech", 5., .9)
    prism(m, "Felt", (0., 0., 10.), (32., 64., 8.), "Vermilion", 4., 1.)
    prism(m, "Neck", (-45., 0., 3.), (56., 17., 6.), "Beech", 2., .6)
    prism(m, "Handle", (-91., 0., 21.), (36., 23., 42.), "Beech", 6., 1.3)
    m.detail("Ferrule", surround(34.4, 66.4, 5., .38, 2.3).translate((0, 0, 3.8)), "Brass")
    m.detail("Spot", disk(-91., 0., 42.05, 5., .15), "Vermilion")
    m.frame("Grip", (-91., 0., 24.))
    m.frame("Face", (0., 0., 14.))
    m.export(NOTES, SOURCES)


def build():
    base()
    lid()
    keeper()
    pad()
    a = Assembly("jewel_case", "Case")
    body = a.body("Box")
    cover = a.body("Lid", HINGE)
    UsdGeom.XformCommonAPI(cover).SetRotate(Gf.Vec3f(0., 32., 0.))
    catch = a.body("Keeper", SLIDE)
    a.bearing("Hinge", body, cover, "Y", HINGE, (-1., 32.), angular=True,
              stiffness=.19, damping=.14, target=130.)
    UsdPhysics.Joint(a.root.GetChild("Hinge")).CreateCollisionEnabledAttr(True)
    a.bearing("Guide", body, catch, "Y", SLIDE, (-22., 22.), damping=3800., max_force=3.)
    a.save(NOTES, SOURCES)


if __name__ == "__main__":
    build()
