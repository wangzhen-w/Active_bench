"""Practice tennis ball and a reusable, vented two-ball travel tube."""

import numpy as np
from manifold3d import CrossSection, Manifold, Mesh64
from pxr import Sdf, Usd, UsdGeom

from .craft import ABS, ESTIMATES, STEEL, annular_contacts, disk, front_print, lathe, rgb, smooth_turns, wrap_grain
from .model import Model, _physx, face, union
from .trim import ring

ITF = "https://m.itftennis.com/media/7221/2025-rules-of-tennis-english.pdf#page=22"


def seam():
    """Sweep a narrow white bond along the join between two dumbbell-shaped felt panels."""
    t = np.arange(240) * (2*np.pi/240)
    a, b = .83, .17
    normal = np.stack([a*np.cos(t)+b*np.cos(3*t), a*np.sin(t)-b*np.sin(3*t),
                       2*np.sqrt(a*b)*np.sin(2*t)], axis=1)
    side = np.cross(np.roll(normal, -1, axis=0)-np.roll(normal, 1, axis=0), normal)
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    phase = np.arange(12) * (2*np.pi/12)
    xyz = (normal[:, None, :]*(32.72+.48*np.cos(phase))[:, None] +
           side[:, None, :]*(1.58*np.sin(phase))[:, None])
    i = np.arange(len(t)*len(phase)).reshape(len(t), len(phase))
    j = np.roll(i, -1, axis=1)
    k, l = np.roll(j, -1, axis=0), np.roll(i, -1, axis=0)
    faces = np.stack((i, j, k, i, k, l), axis=2).reshape(-1, 3)
    return Manifold(Mesh64(xyz.reshape(-1, 3), faces.astype(np.uint64)))


def ball():
    m = Model("tennis_ball", "TennisBall")
    m.material("Core", rgb("49392f"), .58, 0., 1080.)
    m.material("Felt", rgb("daee31"), .82, 0., 430., (.72, .55), .755)
    m.coating("Bond", rgb("fffde7"), .67)
    m.finish(["Felt"], tile_mm=37, pattern="felt")
    outer, rubber, cavity = (Manifold.sphere(r, 88) for r in (33., 31.35, 27.2))
    m.part("Shell", rubber-cavity, "Core")
    m.part("Cloth", outer-rubber, "Felt")
    smooth_turns(m, "Shell", "Cloth")
    m.detail("Seam", seam(), "Bond", angle=65)
    sphere = UsdGeom.Sphere.Define(m.geometry, m._path("", "Collision", "Ball"))
    sphere.CreateRadiusAttr(.033)
    m._bind(sphere.GetPrim(), "Felt", True)
    # Use the ball's restitution on a hard table. Pressure loss changes
    # this one coefficient in the scene, without changing the visual mesh.
    felt = m.looks.GetPrimAtPath("/Looks/Felt")
    felt.AddAppliedSchema("PhysxMaterialAPI")
    felt.CreateAttribute("physxMaterial:restitutionCombineMode", Sdf.ValueTypeNames.Token, custom=False).Set("max")
    m.export(["Hollow rubber ball with a felt cover. Nominal 66 mm diameter, approximately 57 g.",
              "Mass and diameter chosen within the ITF Type 2 ranges. This is a practice prop.",
              "Restitution approximates internal pressure. Angular damping approximates rolling resistance.",
              "Small surface relief is omitted from the spherical contact.", ESTIMATES], [ITF])
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", angularDamping=3.4, sleepThreshold=0.)
    stage.GetRootLayer().Save()


def tube():
    m = Model("tennis_tube", "TennisTube")
    m.material("Navy", rgb("17366c"), .4, .03, 1060., (.5, .36))
    m.material("Orange", rgb("ff6b31"), .39, .03, 1030., (.5, .36))
    m.material("Steel", rgb("c6cedd"), .33, .9, 7800., (.38, .28))
    m.material("Grip", rgb("24314a"), .64, .0, 1120., (.79, .62))
    m.coating("White", rgb("fff9ef"), .5)
    m.coating("Lime", rgb("daee31"), .65)
    m.material("Ivory", rgb("f5f0df"), .39, .03, 1190., (.45, .32))
    m.finish(["Navy", "Orange", "Ivory"], tile_mm=45)
    m.finish(["Steel"], tile_mm=44, pattern="brushed")
    # A rubber foot, rolled steel base and injection-moulded interior floor.
    m.part("Foot", disk(0, 0, .65, 39., 1.3), "Grip")
    m.part("Base", lathe([(0, 1.3), (39., 1.3), (41., 2.2), (41., 6.8),
                          (40., 7.3), (40., 2.55), (0, 2.55)], 96), "Steel")
    m.part("Floor", disk(0, 0, 4.275, 40., 3.45, 96), "Navy")
    m.convex_collider("Foot", disk(0, 0, .65, 39., 1.3, 32), "Grip")
    m.convex_collider("Floor", disk(0, 0, 3.65, 40., 4.7, 32), "Navy")
    m.frame("FloorCentre", (0, 0, 6.))
    # Wide, radiused vents let damp balls dry. The ribs are closer together
    # than a ball diameter. Preserve all four openings in the contact model.
    holes = union(face(36., 0., 43., 23., 40., 54., 5.5).rotate((0, 0, a))
                  for a in range(0, 360, 90))
    m.part("Wall", ring(40., 1.7, 73., 96).translate((0, 0, 6.))-holes, "Ivory")
    m.part("Neck", ring(40., 1.7, 8., 96).translate((0, 0, 127.)), "Ivory")
    m.part("Rim", lathe([(38.3, 135.), (41.1, 135.), (42., 136.), (42., 146.),
                         (41., 147.), (39.2, 147.), (38.3, 146.)], 96), "Orange")
    m.part("Sleeve", ring(40.24, 1.94, 48., 96).translate((0, 0, 79.)), "Navy")
    annular_contacts(m, "Skirt", 38.3, 40., 6., 16., "Ivory", n=24)
    annular_contacts(m, "Upper", 38.3, 40., 70., 135., "Navy", n=24)
    annular_contacts(m, "Lip", 38.3, 42., 135., 147., "Orange", n=24)
    for i in range(24):
        if i % 6 not in (2, 3):
            continue
        arc = [(r*np.cos(t), r*np.sin(t)) for r, t in
               ((38.3, i*np.pi/12), (40., i*np.pi/12),
                (40., (i+1)*np.pi/12), (38.3, (i+1)*np.pi/12))]
        rib = CrossSection([arc]).extrude(54.).translate((0, 0, 16.))
        m.convex_collider(f"Rib{i}", rib, "Ivory")
    m.frame("Mouth", (0, 0, 147.))
    wrap_grain(m, "Sleeve", 40.24)
    m.detail("Stripes", union(ring(40.32, .09, 1.2, 96).translate((0, 0, z))
                              for z in (81., 124.)), "Lime")
    film = ring(40.35, .13, 42., 96).translate((0, 0, 82.))
    logo = front_print("COURT", 11.5, (0, -30., 109.), 12.)
    size = front_print("2  BALLS", 5.5, (0, -30., 94.), 12.)
    artwork = (logo+size) ^ film
    m.detail("Type", union(artwork.rotate((0, 0, a)) for a in (-114, 66)), "White")
    smooth_turns(m, "Base", "Wall", "Neck", "Sleeve", "Rim")
    m.export(["Ventilated two-ball case with a slotted plastic wall, a rolled base and a wraparound sleeve.",
              "The floor is 6 mm above the table. Convex sectors keep the 76.6 mm bore open.",
              "The moulded wall uses a nominal plastic density. Vent corner radii are omitted from contact.", ESTIMATES],
             [ABS, STEEL])


def build():
    ball()
    tube()


if __name__ == "__main__":
    build()
