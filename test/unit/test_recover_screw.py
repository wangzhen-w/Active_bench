"""Checking the switch, the beam, the hex nut and blade retention."""

from importlib.util import find_spec
import unittest

import numpy as np

from test.physics.fixtures import Episode, pose


@unittest.skipUnless(find_spec("pxr"), "Use bash scripts/usd_python.sh")
class SmallRepairs(unittest.TestCase):
    def test_light_starts_off_and_only_full_strokes_toggle_it(self):
        from pxr import UsdLux, UsdPhysics

        e = Episode("recover_screw")
        torch = e.task.objects["Torch"]
        beam = torch.GetChild("Barrel").GetChild("Beam")
        self.assertTrue(beam.IsA(UsdLux.DiskLight))
        self.assertTrue(beam.HasAPI(UsdLux.ShapingAPI))
        slide = UsdPhysics.PrismaticJoint(torch.GetChild("Return"))
        self.assertEqual(slide.GetAxisAttr().Get(), "Z")
        self.assertLess(slide.GetLowerLimitAttr().Get(), -.00145)
        self.assertGreater(UsdPhysics.DriveAPI(slide, "linear").GetStiffnessAttr().Get(), 0.)

        def depress(travel, expected, clicks):
            # The circuit responds to travel relative to the barrel, even when carried.
            carry = pose(x=17., y=24., z=90., yaw=71., tilt=47.)
            e.bodies["Torch/Barrel"].set(carry @ e.start["Torch/Barrel"])
            e.bodies["Torch/Switch"].set(carry @ e.start["Torch/Switch"] @ pose(z=-travel))
            e.task.before_step()
            self.assertEqual(e.task._light.Get() > 0., expected)
            self.assertEqual(min(e.task._emitter.Get()) > 0., expected)
            self.assertEqual(e.task._clicks, clicks)
            self.assertFalse(e.tick().success)

        self.assertEqual(e.task._light.Get(), 0.)
        self.assertEqual(max(e.task._emitter.Get()), 0.)
        depress(0., False, 0)
        depress(1.35, False, 0)
        depress(1.6, True, 1)
        depress(2., True, 1)
        depress(.85, True, 1)
        depress(1.6, True, 1)
        depress(.22, True, 1)
        depress(1.6, False, 2)
        depress(0., False, 2)

    def test_hex_flats_clear_bore_and_threads(self):
        from pxr import UsdGeom, UsdPhysics

        e = Episode("recover_screw")
        nut = e.task.objects["Nut"]
        self.assertTrue(4.6 < UsdPhysics.MassAPI(nut).GetMassAttr().Get()*1000 < 5.1)
        points = 1000*np.array(UsdGeom.Mesh(nut.GetChild("Visuals").GetChild("Hex")).GetPointsAttr().Get())
        self.assertGreater(np.linalg.norm(points[:, :2], axis=1).min(), 4.09)
        directions = np.arange(6)*np.pi/3
        width = np.ptp(points[:, :2] @ np.array([np.sin(directions), np.cos(directions)]), axis=0)
        np.testing.assert_allclose(width, 13., atol=.001)
        np.testing.assert_allclose(np.ptp(points[:, 2]), 6.5, atol=.001)
        for name, turns in (("Nut", 5), ("Pivot", 3)):
            contacts = e.task.objects[name].GetChild("Collision")
            flights = [p for p in contacts.GetChildren() if p.GetName().startswith("Flight")]
            self.assertEqual(len(flights), 20*turns)
            self.assertTrue(all(f.HasAPI(UsdPhysics.CollisionAPI) for f in flights))

    def test_cutting_area_and_support(self):
        from pxr import UsdGeom
        from test.layouts.bank import seeds_for

        for seed in seeds_for("recover_screw"):
            e = Episode("recover_screw", seed)
            self.assertEqual(set(e.task.objects),
                             {"Nut", "Cloth", "Pivot", "Blade", "Torch", "Machine", "Tape", "Chalk"})
            bounds = UsdGeom.BBoxCache(0., [UsdGeom.Tokens.default_])

            def extent(key):
                box = bounds.ComputeWorldBound(e.stage.GetPrimAtPath("/World/"+key)).ComputeAlignedRange()
                return np.array([box.GetMin(), box.GetMax()])

            # Flat fabric covers most of the 1.1 x 1.4 m bench. The machine
            # stands entirely on wood behind it. Leave the arm bases clear.
            ply = e.task.objects["Cloth"].GetPrimAtPath("Collision/Ply2")
            frame = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(ply)).T
            self.assertGreater(np.linalg.det(frame[:2, :2]), .5*1.1*1.4)
            front, back = extent("Cloth")
            self.assertGreater(front[0], -.39)
            self.assertLess(np.max(np.abs([front[1], back[1]])), .70)
            machine, far = extent("Machine")
            self.assertGreater(machine[0], back[0])
            self.assertLess(far[0], .5)
            self.assertAlmostEqual(machine[2], .76504)

            # Check support under the whole footprint, including both anti-roll
            # ends of the torch and the loose tail of the measuring tape.
            for key in ("Pivot", "Torch/Barrel", "Nut", "Tape", "Chalk"):
                low, high = extent(key)
                gap = low[2] - (frame[2, 3] + .5*frame[2, 2])
                self.assertGreaterEqual(gap, 0., key)
                self.assertLess(gap, .0002, key)
                for x in (low[0], high[0]):
                    for y in (low[1], high[1]):
                        local = np.linalg.solve(frame, [x, y, low[2], 1.])
                        self.assertLess(max(abs(local[:2])), .5, key)

    def test_beam_reaches_different_drop_points_on_the_cloth(self):
        from pxr import UsdGeom, UsdLux
        from tasks.definitions.recover_screw import SEARCH, light_for_shadow
        from test.layouts.bank import seeds_for

        positions = []
        for seed in seeds_for("recover_screw"):
            e = Episode("recover_screw", seed)
            beam = e.task.objects["Torch"].GetChild("Barrel").GetChild("Beam")
            transform = np.array(UsdGeom.Xformable(beam).GetLocalTransformation()).T
            np.testing.assert_allclose(-transform[:3, 2], [1., 0., 0.], atol=1e-6)
            x, y = 1000*e.start["Nut"][:2, 3]
            self.assertLessEqual(np.hypot(x+450., y+300.), 485.001)
            ply = e.task.objects["Cloth"].GetPrimAtPath("Collision/Ply2")
            frame = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(ply)).T
            centre = np.linalg.solve(frame, e.start["Nut"][:, 3])
            self.assertAlmostEqual((centre[2]-.5)*frame[2, 2], .00007, places=7)
            radius = 1000*UsdLux.DiskLight(beam).GetRadiusAttr().Get()
            cone = UsdLux.ShapingAPI(beam).GetShapingConeAngleAttr().Get()

            def casts_shadow(point):
                # Account for the pitched barrel and both edges of the emitting disk.
                px, py, pz, yaw, pitch = point
                a, b = np.radians([yaw, pitch])
                direction = np.array([np.cos(a), np.sin(a)])
                lens = 1000*transform[0, 3]
                ray = np.array([x-px, y-py]) - lens*np.cos(b)*direction
                reach = np.linalg.norm(ray)
                height = pz - lens*np.sin(b) - 3.6
                distance = np.hypot(reach, height)
                cosine = (np.cos(b)*(ray @ direction) + np.sin(b)*height)/distance
                angle = np.arccos(np.clip(cosine, -1., 1.)) + np.arcsin(radius/distance)
                shortest = (reach-radius)*6.5/(height+radius-6.5)
                if reach > 175. or angle >= np.radians(cone) or shortest <= 23.:
                    return False
                longest = (reach+radius)*6.5/(height-radius-6.5)
                end = np.array([x, y]) + longest*ray/reach
                tip = np.linalg.solve(frame, [*(end*.001), .76864, 1.])
                margin = (.5-abs(tip[:2]))*np.linalg.norm(frame[:3, :2], axis=0)
                return margin.min() > .008

            # Find where a fixed pass crosses the nut before the scripted return.
            crossings = []
            for (start, _, _), (end, _, _) in zip(SEARCH[::2], SEARCH[1::2], strict=True):
                px, py, pz, yaw, pitch = start
                self.assertEqual((px, *start[2:]), (end[0], *end[2:]))
                aligned = y - (x-px)*np.tan(np.radians(yaw))
                if min(py, end[1]) <= aligned <= max(py, end[1]):
                    crossings.append((px, aligned, pz, yaw, pitch))
            self.assertTrue(any(casts_shadow(point) for point in crossings))
            self.assertTrue(casts_shadow(light_for_shadow(x, y)))
            positions.append((x, y))
        self.assertGreater(np.ptp(positions, axis=0)[0], 100.)
        self.assertGreater(np.ptp(positions, axis=0)[1], 175.)

    @staticmethod
    def turn(e, turns=2., travel=2., *, clearance=0., offset=0., tilt=0.):
        e.hold("Nut")
        e.fingers["Nut"] = 2
        stud = e.start["Pivot"] @ e.task.seat
        for u in np.linspace(0., 1., 81):
            e.bodies["Nut"].set(stud @ pose(x=offset, z=clearance+travel*(1.-u), yaw=-360*turns*u, tilt=tilt))
            e.tick()
        e.fingers.clear()
        return stud

    def test_placing_pushing_and_turning_in_air_fail_even_with_load(self):
        for motion in [dict(turns=0.), dict(turns=-2.), dict(turns=.8), dict(turns=4.),
                       dict(travel=0.), dict(travel=.5), dict(clearance=5.), dict(offset=1.), dict(tilt=8.)]:
            with self.subTest(motion=motion):
                e = Episode("recover_screw")
                stud = self.turn(e, **motion)
                e.bodies["Nut"].set(stud)
                e.loads["Nut", "Blade"] = .16
                e.loads["Blade", "Pivot"] = .65
                self.assertFalse(e.wait().success)

    def test_requires_blade_contact_release_and_rest(self):
        e = Episode("recover_screw")
        stud = self.turn(e)
        result = e.wait()
        self.assertFalse(result.success)
        self.assertAlmostEqual(result.metrics["turns"], 2., places=5)
        self.assertAlmostEqual(result.metrics["travel_mm"], 2., places=4)
        e.loads["Nut", "Blade"] = .16
        self.assertFalse(e.wait().success)
        e.loads["Blade", "Pivot"] = .65
        e.fingers["Nut"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        e.bodies["Nut"].data.root_ang_vel_w[0, 2] = 1.
        self.assertFalse(e.wait().success)
        e.bodies["Nut"].data.root_ang_vel_w.zero_()
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.bodies["Blade"].set(e.start["Blade"] @ pose(x=4))
        self.assertFalse(e.wait().success)
        e.bodies["Blade"].set(e.start["Blade"])
        self.assertTrue(e.wait().success)
        e.bodies["Nut"].set(stud @ pose(z=6.))
        self.assertFalse(e.tick().success)
        e.bodies["Nut"].set(stud)
        self.assertFalse(e.wait().success)

    def test_backing_off_subtracts_turns(self):
        e = Episode("recover_screw")
        stud = self.turn(e)
        for u in np.linspace(0., 1., 41):
            e.bodies["Nut"].set(stud @ pose(z=u, yaw=360*u))
            result = e.tick()
        self.assertAlmostEqual(result.metrics["turns"], 1., places=5)
        self.assertAlmostEqual(result.metrics["travel_mm"], 1., places=4)
        self.assertFalse(e.wait().success)
