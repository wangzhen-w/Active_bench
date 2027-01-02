"""Release horizontal cable samples under gravity and measure bending and rebound."""

import argparse

import numpy as np

from env.paths import ASSETS
from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from test.physics.fixtures import add, physics, scene


def specimen(stage, name, product, source, section, y):
    """Clamp one link and leave eight interior links free, away from strain reliefs."""
    from pxr import Gf, Usd, UsdPhysics

    asset = ASSETS / "object" / product / "object.usda"
    assembly = Usd.Stage.Open(str(asset))
    sample = assembly.GetDefaultPrim().GetChild(section)
    joint = UsdPhysics.Joint(sample.GetChild("Flex"))
    # USB and power cords use opposite directions for the link's local X axis.
    pitch = 1000. * joint.GetLocalPos0Attr().Get()[0]
    previous = None
    for index in range(9):
        link = add(stage, f"{name}{index}", f"{product}/{source}", index*pitch, y, 200.)
        # An assembly can override the common jacket's solver and damping values.
        for prop in ("angularDamping", "linearDamping", "solverPositionIterationCount"):
            attr = "physxRigidBody:" + prop
            link.GetAttribute(attr).Set(sample.GetAttribute(attr).Get())
        if previous is None:
            UsdPhysics.RigidBodyAPI(link).CreateKinematicEnabledAttr(True)
            link.GetAttribute("physxRigidBody:enableCCD").Set(False)
        else:
            hinge = UsdPhysics.Joint.Define(stage, link.GetPath().AppendChild("Flex"))
            hinge.GetPrim().GetReferences().AddReference(str(asset), joint.GetPath())
            hinge.CreateBody0Rel().SetTargets([previous.GetPath()])
            hinge.CreateBody1Rel().SetTargets([link.GetPath()])
            # Remove set from the storage loop for the straight test sample.
            hinge.CreateLocalRot0Attr(Gf.Quatf(1.))
            hinge.CreateLocalRot1Attr(Gf.Quatf(1.))
        previous = link
    return str(link.GetPath()), pitch


def release(ctx):
    stage = scene(ctx)
    tips = [
        specimen(stage, "USB", "wired_desktop", "Lead", "Lead0_08", -80.),
        specimen(stage, "Video", "wired_desktop", "Cord", "Video_08", 0.),
        specimen(stage, "Power", "monitor_lead", "Segment", "Cord06", 80.),
    ]
    with physics() as sim:
        def heights():
            result = []
            for path, pitch in tips:
                pose = body_pose(sim.scene.rigid_objects[path])
                result.append(1000.*pose[2, 3] + pitch*pose[2, 0])
            return np.array(result)

        initial = heights()
        drops = []
        for _ in range(round(2.4 / sim.control_dt)):
            sim.step(render=False)
            drops.append(initial - heights())
        for (path, pitch), sag in zip(tips, np.array(drops).T, strict=True):
            span = 8.*abs(pitch)
            rebound = sag.max() - sag[sag.argmax():].min()
            drift = np.ptp(sag[-round(.4 / sim.control_dt):])
            print(f"{path} span {span:.1f} mm, sag {sag[-1]:.2f} mm, peak {sag.max():.2f} mm, "
                  f"rebound {rebound:.2f} mm, final excursion {drift:.3f} mm", flush=True)
            # Regression bounds for these samples, independent of task scores.
            assert .25 < sag[-1]/span < .72, path
            assert 3. < rebound < 2.*abs(pitch), path
            assert drift < .5, path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        release(omni.usd.get_context())
