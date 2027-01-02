"""Vacuum lunch pot with an interrupted locking collar and a hand-operated lid."""

from math import cos, radians, sin

from manifold3d import CrossSection

from .craft import ABS, ESTIMATES, STEEL, annular_contacts, disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import MATERIALS
from .model import Model, box, plate, union
from .trim import place, ring


NOTES = [
    "Original insulated lunch pot. Four lugs have to enter the interrupted collar before the lid can lock.",
    "The collar can be fitted at different angles inside the same jacket. Opposing quarters are identical.",
    "The bottom, vacuum walls and packed food are one rigid load. No fluid or thermal behaviour is assumed.",
    "The closed skirt hides the lugs. The amber band is exposed when the lid rests above the collar.",
    "Rigid lips and end stops carry the load. The model does not check watertightness or gasket strain.",
    ESTIMATES,
]


def materials(m):
    for name in ("Rubber", "Ivory", "Amber", "Ink", "Steel"):
        m.material(name, *MATERIALS[name])
    m.material("Enamel", rgb("20645f"), .43, .25, 7850., (.45, .33))
    m.material("Nylon", rgb("343937"), .47, .01, 1120., (.31, .21))
    m.finish(["Enamel"], tile_mm=56, pattern="powder")
    m.finish(["Steel"], tile_mm=49, pattern="brushed")
    m.finish(["Ivory", "Ink", "Amber"], tile_mm=39)


def sector(inner, outer, a, b, low, high):
    corners = [(r*cos(radians(t)), r*sin(radians(t))) for r, t in
               ((inner, a), (outer, a), (outer, b), (inner, b))]
    return CrossSection([corners]).extrude(high-low).translate((0., 0., low))


def flask():
    m = Model("lunch_flask", "Flask")
    materials(m)
    m.material("Rice", rgb("dfccaf"), .86, 0., 810., (.45, .33))
    sole = lathe([(0., 0.), (52., 0.), (55., 2.), (55., 6.), (0., 6.)])
    m.part("Sole", sole, "Rubber")
    m.convex_collider("Sole", sole, "Rubber")
    outer = lathe([(0., 6.), (55., 6.), (58., 9.), (58., 81.), (57.3, 81.),
                   (57.3, 9.4), (54.8, 6.7), (0., 6.7)])
    inner = lathe([(0., 10.), (54., 10.), (54., 81.), (53.4, 81.), (53.4, 10.6), (0., 10.6)])
    m.part("Jacket", outer, "Enamel")
    m.part("Vessel", inner, "Steel")
    m.part("Contents", disk(0., 0., 38.3, 53.1, 55.4), "Rice")
    m.convex_collider("Lower", disk(0., 0., 36., 58., 60.), "Enamel")
    annular_contacts(m, "Vessel", 53.4, 58., 66., 81., "Steel", n=24)
    m.detail("Cuff", lathe([(57.9, 12.), (58.3, 12.), (58.3, 14.2), (57.9, 14.2)]), "Steel")
    m.detail("Volume", place(text_solid("480 ml", 5., .12), (-58., 0., 29.), "-x"), "Ivory")
    # Shallow debossed steam symbol on the jacket.
    icon = [plate(0., -5., .12, 21., 1.4, .24, .55)]
    for x in (-5., 0., 5.):
        icon.append(plate(x, 2., .11, 1.9, 9.5 if not x else 7., .22, .92))
    m.detail("Mark", place(union(icon), (-58., 0., 51.), "-x"), "Ivory")
    neck = lathe([(53., 81.), (58., 81.), (61., 84.), (61., 103.), (53., 103.)])
    m.part("Neck", neck, "Nylon")
    annular_contacts(m, "Neck", 53., 61., 81., 103., "Nylon", n=28)
    shield = lathe([(58.6, 103.), (61., 103.), (61., 115.), (60., 116.), (59., 116.), (58.6, 115.6)])
    m.part("Shield", shield, "Steel")
    annular_contacts(m, "Shield", 58.6, 61., 103., 116., "Steel", n=32)
    m.detail("Grip", union(box(60.9, 0., 93., .93, 1.4, 12.).rotate((0, 0, a))
                           for a in range(0, 360, 4)), "Rubber")
    for i in range(4):
        # Each lip leaves a 28 degree entry slot. The flat stop lies underneath it.
        a = i*90.
        for j in range(4):
            start = a+14.+15.5*j
            lip = sector(45., 52.9, start, start+15.5, 98., 103.)
            m.part(f"Lip{i}{j}", lip, "Nylon", "Collar")
            m.convex_collider(f"Lip{i}{j}", lip, "Nylon", "Collar")
        stop = sector(45., 52.9, a-42., a-33., 84., 98.)
        m.part(f"Stop{i}", stop, "Nylon", "Collar")
        m.convex_collider(f"Stop{i}", stop, "Nylon", "Collar")
    m.frame("Rim", (0., 0., 103.))
    smooth_turns(m, "Jacket", "Vessel", "Sole", "Shield", "Neck", "Contents")
    positions = {str(angle): {"Collar": (0., 0., 0., angle)} for angle in (16, 29, 47, 58, 74)}
    m.export(NOTES, [STEEL, ABS], positions, variant_set="Index")


def lid():
    m = Model("flask_lid", "Lid")
    materials(m)
    collar = lathe([(0., -17.), (39., -17.), (41.2, -14.), (41.2, 0.), (38.4, 0.),
                    (38.4, -13.9), (0., -13.9)])

    m.convex_collider("Pilot", disk(0., 0., -8.5, 41.2, 17.), "Nylon")
    for i in range(4):
        tab = sector(40.5, 49.7, 90*i-4., 90*i+4., -14., -9.)
        collar += tab
        m.convex_collider(f"Lug{i}", tab, "Nylon")
    m.part("Pilot", collar, "Nylon")
    band = lathe([(0., 0.), (55., 0.), (56.4, 2.), (56.4, 13.), (54., 13.),
                  (54., 2.), (0., 2.)])
    m.part("Band", band, "Amber")
    m.convex_collider("Band", disk(0., 0., 6.5, 56.4, 13.), "Amber")
    crown = lathe([(0., 13.), (56.4, 13.), (56.4, 17.), (55., 20.), (52., 21.), (0., 21.)])
    m.part("Crown", crown, "Ivory")
    m.convex_collider("Crown", crown, "Ivory")
    knob = lathe([(0., 21.), (22., 21.), (23., 22.), (23., 50.), (21., 52.), (0., 52.)])
    m.part("Knob", knob, "Rubber")
    m.convex_collider("Knob", disk(0., 0., 36.5, 23., 31., 48), "Rubber")
    m.detail("Knurl", union(box(23., 0., 36., .46, .95, 22.).rotate((0, 0, a))
                            for a in range(0, 360, 6)), "Rubber")
    m.detail("Inset", disk(0., 0., 52.1, 18.8, .2), "Ink")
    m.detail("Turn", plate(0., 0., 52.31, 33., 4., .24, 1.9), "Ivory")
    m.detail("Accent", ring(51., .67).translate((0., 0., 21.)), "Steel")
    arc = union(sector(42., 43.6, i, i+4., 21., 21.14) for i in range(66, 114, 4))
    head = CrossSection([[(19.4, 41.7), (14.5, 35.7), (25.3, 34.8)]]).extrude(.14).translate((0., 0., 21.))
    m.detail("Arrow", arc+head, "Ink")
    m.detail("Lock", place(text_solid("LOCK", 4.5, .14), (0., 34., 21.)), "Ink")
    smooth_turns(m, "Crown", "Band", "Pilot", "Knob")
    m.export(NOTES, [ABS, STEEL])


def build():
    flask()
    lid()


if __name__ == "__main__":
    build()
