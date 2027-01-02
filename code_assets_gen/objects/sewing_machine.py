"""Unpowered domestic lockstitch machine, seen from the operator's side at -X."""

from math import cos, pi, sin

from manifold3d import Manifold
import numpy as np

from .craft import ABS, ESTIMATES, STEEL, disk, lathe, rgb, smooth_turns, text_solid
from .model import Model, box, face, plate, rounded, shaft, union


DIMENSIONS = "https://www.janome.com/product/suv1122/"
CONSTRUCTION = "https://www.janome.com/wp-content/uploads/2024/12/2212-info-sheet.pdf#page=2"


def shell(y, z, width, height, radius):
    """Round the return onto the sides as well as the corners facing the operator."""
    section = rounded(width, height, radius)
    slices = [section.offset(-7*(1.-cos(a))).extrude(102+14*sin(a)).translate((0, 0, -51-7*sin(a)))
              for a in np.linspace(0., pi/2, 6)]
    return Manifold.batch_hull(slices).rotate((90, 0, 90)).translate((0, y, z))


def bed(m):
    for i, (x, y) in enumerate(((-57, -145), (57, -145), (57, 145), (-57, 145))):
        foot = disk(x, y, 2.5, 11., 5., 28)
        m.part(f"Foot{i}", foot, "Rubber")
        m.convex_collider(f"Foot{i}", foot, "Rubber")
    plinth = plate(0, 0, 11., 145, 346, 12, 16, 2)
    bed = plate(0, 0, 42., 152, 358, 50, 16, 3)
    opening = plate(-15, 124, 66., 109., 78., 2., 6.)
    m.part("Plinth", plinth, "Trim")
    m.part("Bed", bed-opening, "Base")
    m.part("Plate", opening, "Chrome")
    m.convex_collider("Plinth", plinth, "Trim")
    m.convex_collider("Bed", bed, "Base")
    m.detail("DrawerJoint", plate(-7., -18., 42., 139., 1.2, 49., .4, .3), "Groove")
    m.detail("FingerPull", face(-76., 110., 43., 1., 66., 9., 4.), "Trim")
    # Seam allowances are engraved alongside the feed dogs on the needle plate.
    m.detail("Guides", union([box(-26, 117-i*5., 67.02, 42, .44, .06) for i in range(6)] +
                             [box(-24, 128+i*4., 67.04, 24, 2.4, .12) for i in (-1, 0, 1)]), "Groove")
    m.detail("FeedDogs", union(box(x, y, 67.45, 1.15, 1.8, .9)
                               for x in range(-34, -12, 2) for y in (124, 132)), "Chrome")
    for i, x in enumerate((-57, 27)):
        m.detail(f"PlateScrew{i}", disk(x, 147., 67.2, 3.5, .42)-box(x, 147, 67.4, .92, 8., .3), "Chrome")


def control_panel(m):
    m.detail("Bezel", face(-58.5, -55., 226., 3., 210., 75., 13, 1.), "Trim")
    m.detail("Panel", face(-60., -55., 226., 1.8, 206., 71., 11, .5), "Enamel")
    for i, y in enumerate((-121., -53.)):
        # Wide ridged rim and a recessed face on the two mechanical dials.
        boss = lathe([(0, 60.5), (24, 60.5), (24, 68), (22.8, 69), (0, 69)])
        knob = boss.rotate((0, -90, 0)).translate((0., y, 226.))
        m.detail(f"Dial{i}", knob, "Base")
        m.convex_collider(f"Dial{i}", knob, "Base")
        m.detail(f"Grip{i}", union(box(-65., 23.8, 0., 6., 1., 1.).rotate((a, 0., 0.))
                                   for a in range(0, 360, 6)).translate((0, y, 226.)), "Base")
        m.detail(f"Selection{i}", shaft(-69.6, y, 226., 18.4, 1.3), "Trim")
        m.detail(f"Pointer{i}", face(-70.1, y, 238., 1., 3., 13., 1.), "Base")
        marks = [box(-61., 0., 28., .32, 1.35, 5. if a % 30 == 0 else 2.5).rotate((a, 0, 0))
                 for a in range(-150, 151, 15)]
        m.detail(f"Graduations{i}", union(marks).translate((0, y, 226.)), "Base")
    stitches = []
    for i in range(6):
        for j in range(6):
            a = (-1)**j * 10.*i
            bar = box(-61., 0., 0., .3, .93, 4.25/cos(a*pi/180)).rotate((a, 0., 0.))
            stitches.append(bar.translate((0., 32.-8*i, 217.+4*j)))
    m.detail("Stitches", union(stitches), "Base", angle=0)
    m.detail("Model", text_solid("12", 8., .32).rotate((90, 0, -90)).translate((-60.9, 12., 205.)), "Base")
    m.detail("Reverse", face(-58., -131., 152., 1.2, 43., 36., 11.), "Trim")
    button = face(-64., -131., 154., 13., 35., 18., 5., 2.)
    m.detail("ReverseLever", button, "Enamel")
    m.convex_collider("Reverse", button, "Enamel")
    m.detail("TensionScale", shaft(-61., 93, 212, 18., 7.), "Trim")
    tension = shaft(-70., 93., 212., 15., 12.)
    m.detail("Tension", tension, "Base")
    m.convex_collider("Tension", shaft(-67, 93, 212, 16, 18.), "Base")
    m.detail("LeverSlot", face(-58., 129., 204., 1., 8., 95., 3.), "Groove")
    m.detail("TakeUp", face(-65., 129., 240., 15., 6., 7., 2.), "Chrome")
    m.detail("ThreadPath", face(-58., 118., 212., 1., 2.4, 103., 1.), "Trim")


def fittings(m):
    wheel = lathe([(0., 179.), (44., 179.), (44., 196.), (41., 199.), (35., 199.),
                   (32., 196.), (17., 196.), (16., 202.), (0., 202.)])
    wheel = wheel.rotate((90., 0., 0.)).translate((0., 0., 226.))
    m.part("Handwheel", wheel, "Base")
    m.convex_collider("Handwheel", wheel, "Base")
    m.detail("Belt", disk(0, 0, 181., 44.2, 4.).rotate((90., 0., 0.)).translate((0., 0., 226.)), "Trim")
    m.detail("Switch", face(0, 0, 0, 3, 53, 22, 4.).rotate((0, 0, 90)).translate((0, -178., 106.)), "Groove")
    m.detail("Socket", union(shaft(0, -16+i*8, 0, 2, 4) for i in range(3))
             .rotate((0, 0, 90)).translate((0, -179., 106.)), "Chrome")
    m.detail("Rocker", box(-14., -181., 106., 14., 4., 16.), "Trim")
    # The upper carry handle is recessed into the machine while in use.
    m.detail("Recess", plate(-16., 0., 279., 25., 146., 2., 8.), "Trim")
    m.detail("Handle", plate(-16., 0., 280.5, 21., 142., 4., 6., 1.6), "Base")
    m.detail("BobbinStop", plate(0., -141., 285., 18., 9., 12., 4.), "Trim")
    m.detail("BobbinWinder", disk(0, -122., 289., 3., 20.), "Chrome")
    m.detail("ThreadGuide", disk(-29., 118., 283., 4., 8.), "Chrome")
    # A vertical spool sits on a felt washer on the unpowered machine.
    m.detail("Washer", disk(31., -86., 280., 17., 2.), "Trim")
    spool = lathe([(0., 281.), (16., 281.), (16., 284.), (13., 284.), (13., 325.),
                   (16., 325.), (16., 328.), (0., 328.)]).translate((31., -86., 0.))
    m.part("Spool", spool, "Base")
    m.convex_collider("Spool", spool, "Base")
    thread = [(0., 284.)] + [(14.-.38*(i%2), 284.+41*i/90.) for i in range(91)] + [(0., 325.)]
    m.detail("Cotton", lathe(thread, 48).translate((31., -86., 0.)), "Cotton")
    m.detail("Spindle", disk(31., -86., 330., 3., 4.), "Chrome")
    m.detail("FaceSeam", face(-58., 147., 199., 1., 1., 121., .36), "Trim")
    # Needle bar and spring-loaded presser foot, at rest on the work surface.
    collar = disk(-25., 128., 130., 11., 13.)
    bar = disk(-25., 128., 112., 4., 26.)
    clamp = shaft(-27., 128., 99., 5., 18.)
    post = disk(-8., 128., 106., 4., 61.)
    foot = (plate(-19., 128., 71., 34., 13., 6., 3., 1.) + box(-8., 128., 77., 7., 10., 10.)
            - box(-31., 128., 71., 17., 5., 9.))
    m.detail("Needle", union([collar, bar, clamp, post, foot, disk(-25., 128., 84., .55, 28.)]), "Chrome")
    m.convex_collider("NeedleBar", Manifold.batch_hull([bar, clamp, collar]), "Chrome")
    m.convex_collider("Foot", Manifold.batch_hull([post, foot]), "Chrome")


def sewing_machine():
    m = Model("sewing_machine", "SewingMachine")
    # Effective densities include the die-cast frame, motor and empty space.
    m.material("Base", rgb("e6e2d8"), .31, .04, 480., (.45, .35))
    m.material("Case", rgb("efece3"), .37, .02, 660., (.45, .35))
    m.material("Trim", rgb("626867"), .50, .01, 530., (.48, .38))
    m.material("Enamel", rgb("285b60"), .27, .15, 1060., (.42, .32))
    m.material("Rubber", rgb("3a3938"), .65, 0., 1190., (.96, .77))
    m.material("Chrome", rgb("bcc1c3"), .24, .86, 7770., (.34, .25))
    m.coating("Groove", rgb("272a2b"), .58)
    m.coating("Cotton", rgb("832839"), .83)
    m.finish(["Base", "Case", "Trim", "Enamel"], tile_mm=115.)
    m.finish(["Chrome"], tile_mm=137., pattern="brushed")
    m.finish(["Cotton"], tile_mm=54., pattern="linen")
    bed(m)
    arm = shell(0., 225., 358., 108., 24.)
    column = shell(-119., 153., 120., 172., 16.)
    head = shell(126., 186., 106., 106., 20.)
    m.part("Housing", column+arm+head, "Case")
    for name, body in (("Bridge", arm), ("Column", column), ("Head", head)):
        m.convex_collider(name, body, "Case")
    control_panel(m)
    fittings(m)
    smooth_turns(m, "Housing", "Handwheel", "Plinth", "Bed", "Spool")
    m.export(["Freestanding mechanical sewing machine with removable power cord stored away.",
              "Approximate proportions of a 15 inch domestic model. Effective densities include internal "
              "mechanisms and void space. The controls, bobbin and presser foot are parked.",
              "One rigid appliance. The collision volumes preserve the throat between the needle and column.",
              ESTIMATES], [DIMENSIONS, CONSTRUCTION, ABS, STEEL])


if __name__ == "__main__":
    sewing_machine()
