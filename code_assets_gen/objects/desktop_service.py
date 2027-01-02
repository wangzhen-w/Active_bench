"""Front fascia, non-removable display wiring and the desk cable entry. Millimetres."""

from manifold3d import Manifold
from pxr import Usd, UsdPhysics

from .craft import disk, smooth_turns, text_solid
from .desktop_devices import FOLDER, NOTES, SOURCES, _device, cable_link
from .model import Model, box, face, plate, shaft, union
from .trim import place, ring, surround


PITCH = 19.
RADIUS = 2.5


def fascia():
    """A brushed aluminium front with accessible controls on the sloping lip."""
    m = _device("Fascia")
    m.material("Metal", (.095, .10, .116), .38, .66, 2700, (.37, .28))
    m.material("Blue", (.021, .134, .46), .39, 0., 1130)
    m.finish(["Metal"], tile_mm=72., pattern="brushed")
    # The panel origin is the plane of the front wall of the mini PC.
    slope = (0., 48., 0.)
    centre = (-9.5, 0., 131.)
    def incline(shape):
        return shape.rotate(slope).translate(centre)

    cap = plate(-9.5, 0., 73., 19., 113., 134., 5., .88)
    cut = incline(box(-20, 0, 0, 40, 130, 65))
    outer = cap-cut
    # Empty space behind the folded skin includes the recessed power switch.
    interior = plate(-7.8, 0., 73., 18.4, 109., 130., 3.5)
    interior -= incline(box(-17.7, 0, 0, 40., 125., 58.))
    window = face(-19., 0, 59, 5., 98, 68, 5.)
    cutouts = incline(shaft(0, 33., 0., 8.3, 8.) + shaft(0, 8.5, 0., 3.85, 8.)
                      + face(0., -12., 0., 8., 10.13, 4.40, 2.15)
                      + face(0., -35., 0., 8., 15.25, 7.85, 1.))
    m.part("Bezel", outer-interior-window-cutouts, "Metal")
    m.convex_collider("Front", outer, "Metal")
    grille = face(-18.3, 0., 59, 1.4, 97.9, 67.9, 4.9, .3)
    vents = union(face(-18., y, z, 4., 40., 2.3, 1.12) for y in (-22., 22.) for z in range(32, 90, 5))
    m.part("Vents", grille-vents, "Charcoal")
    m.part("AcousticBaffle", face(-17., 0, 59, 1., 98, 68, 5.), "Boot")
    m.detail("Wordmark", place(text_solid("M I C R O", 5.5), (-19., 0., 107.), "-x"), "Pearl")
    m.detail("Edge", place(surround(108., 128., 5.2, .57, .18), (0., 0., 72.), "-x"), "Charcoal")

    def angled(name, body, material):
        m.part(name, incline(body), material)
    angled("PowerTrim", shaft(.55, 33., 0., 8.15, 2.)-shaft(0., 33., 0., 7.42, 5.), "Satin")
    angled("Switch", shaft(.5, 33., 0., 7.27, 1.9), "Charcoal")
    symbol = ring(4.15, .72, .12)-box(0., 3.9, 0., 3.25, 2.1, 1.)
    symbol += plate(0., 2.86, .06, .82, 4.25, .12, .39)
    m.detail("Power", incline(place(symbol, (-.46, 33., 0.), "-x")), "Pearl")
    m.detail("Indicator", incline(shaft(-.17, 20., 0., 1., .4)), "Teal")
    angled("JackTrim", shaft(.7, 8.5, 0, 3.67, 2.2)-shaft(0, 8.5, 0, 2.55, 4.), "Satin")
    angled("Jack", shaft(2., 8.5, 0., 2.52, 4.)-shaft(1., 8.5, 0., 1.79, 4.), "Boot")
    rims = face(1., -35., 0., 2.4, 15., 7.41, .85)-face(1., -35., 0., 4., 13.9, 6.32, .36)
    rims += face(1., -12., 0., 2.4, 9.88, 4.2, 2.)-face(1., -12., 0., 4., 9., 3.42, 1.68)
    angled("Receptacles", rims, "Satin")
    angled("TypeA", box(1.6, -35., 1.48, 3., 11.5, 1.65), "Blue")
    angled("TypeC", face(1.65, -12., 0., 2.8, 7.5, .93, .43), "Charcoal")
    angled("Recesses", face(3.6, -35., 0., .8, 14.9, 7.2, .8)+face(3.6, -12., 0., .8, 9.6, 4., 1.98), "Boot")
    smooth_turns(m, "Bezel", "PowerTrim", "Switch", "JackTrim", "Receptacles")
    m.export([*NOTES, "Folded metal front attached over the recessed switches. The front I/O is non-actuating."],
             SOURCES)


def relief():
    """Rubber cable boot running along +X from the connector shoulder."""
    cone = Manifold.cylinder(14., 4.55, RADIUS+.32, circular_segments=36).rotate((0, 90, 0))
    grooves = union(shaft(x, 0, 0, 5., .79) for x in (3., 5.6, 8.2, 10.8))
    core = shaft(7., 0., 0., RADIUS+.22, 14.)
    return cone-grooves+core


def elbow(video):
    """Right-angle plugs below the rear USB rail. Both boots point down."""
    m = _device("VideoElbow" if video else "PowerElbow")
    m.material("Grip", (.046, .052, .060), .51, 0., 1210, (.64, .47))
    m.finish(["Grip"], tile_mm=35., pattern="powder")
    if video:
        m.part("Connector", face(.92, 0., 0., 1.84, 15.85, 6.73, .86), "Satin")
        housing = face(10.87, 0., -1.2, 18.06, 20.3, 12.3, 2., .8)
        housing += plate(15., 0., -7.5, 9.8, 16.4, 11., 3., .45)
        m.detail("Type", place(text_solid("HD", 3.7), (19.9, 0., -1.2), "x"), "Pearl")
        m.detail("Collar", face(5., 0., -1.2, .46, 20.46, 12.44, 2.), "Charcoal")
        x, z = 15., -13.
    else:
        m.part("Barrel", shaft(.7, 0., 0., 3., 1.4), "Satin")
        housing = shaft(6.4, 0., 0., 5.4, 10.)+disk(9., 0., -3.35, 5.3, 11.3)
        housing += Manifold.sphere(5.3, 40).translate((9., 0., 0.))
        m.detail("Joint", shaft(3.2, 0., 0., 5.55, .48), "Charcoal")
        x, z = 9., -9.
    boot = relief().rotate((0, 90, 0)).translate((x, 0., z))
    m.part("Housing", housing, "Grip")
    m.part("Boot", boot, "Boot")
    m.convex_collider("Housing", housing, "Grip")
    m.convex_collider("Relief", boot, "Boot")
    m.frame("Outlet", (x, 0., z-14.))
    smooth_turns(m, "Housing", "Boot")
    m.export([*NOTES, "Desk-side plug and downturned relief stay installed below the removable USB row."], SOURCES)


def grommet():
    m = _device("Grommet")
    rim = disk(0., 0., 1.05, 31.5, 2.1, 96)
    lid = disk(0., 0., 2.675, 28., 1.15, 96)
    notch = plate(-17., -17., 2., 24., 24., 6., 7.)
    m.part("Brush", rim, "Boot")
    m.part("Lid", lid-notch, "Charcoal")
    m.detail("Rim", ring(30.6, .92, .23, 96).translate((0., 0., 2.1)), "Satin")
    m.detail("Hub", disk(0., 0., 3.4, 3.2, .3), "Boot")
    m.convex_collider("Lid", rim, "Boot")
    m.frame("PC", (-22., -10., 4.68))
    m.frame("Screen", (-10., -22., 4.68))
    smooth_turns(m, "Lid", "Brush")
    m.export([*NOTES, "Fixed desk insert. Cable simulation ends in the brush cut-out above the table.",
              "The recessed barrel, concealed adapters and under-desk installation are omitted."], SOURCES)
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    root = stage.GetDefaultPrim()
    UsdPhysics.RigidBodyAPI(root).CreateKinematicEnabledAttr(True)
    root.GetAttribute("physxRigidBody:enableCCD").Set(False)
    stage.GetRootLayer().Save()


def cable():
    m = Model(FOLDER+"/Cord", "Cord")
    m.material("PVC", (.056, .062, .072), .55, 0., 1500, (.51, .36), .015)
    m.finish(["PVC"], tile_mm=39.)
    cable_link(m, PITCH, RADIUS, "19 mm pitch, 5 mm outside diameter. Effective density includes copper and PVC.")


def build():
    fascia()
    grommet()
    elbow(False)
    elbow(True)
    cable()
