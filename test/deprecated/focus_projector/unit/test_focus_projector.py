"""Focus has to survive release, with both the image and its supports intact."""

from importlib.util import find_spec
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

from tasks.definitions import focus_projector as focus
from tasks.registry import load_task
from tasks.rounds import round_layouts
from test.layouts.bank import seeds_for
from test.physics.check_response_pairs import other_answer
from test.physics.fixtures import Episode, pose


NAME = "focus_projector"


class Optics(TestCase):
    def test_independent_choices_and_public_request(self):
        task = load_task(NAME, check_assets=False)
        choices = [task.layout_key(s) for s in seeds_for(NAME)]
        for side in (-1, 1):
            gains = [gain for k in choices for sign, gain in [k.variant] if sign == side]
            self.assertLess(min(gains), .045)
            self.assertGreater(max(gains), .075)
        seeds = round_layouts(NAME, 0)
        self.assertEqual({task.instruction_for(seed) for seed in seeds}, {task.config.instruction})
        for i in (0, 1):
            self.assertEqual(len({task.layout_key(s).offsets_mm[i] for s in seeds}), len(seeds))
        self.assertEqual(task.config.cue.kind, "probe")

    def test_defocus_on_opposite_sides_has_identical_diameter(self):
        for distance in (.446, .45, .454):
            correct = 1./distance
            self.assertAlmostEqual(focus.blur_mm(distance, correct), 0.)
            self.assertAlmostEqual(focus.blur_mm(distance, correct+focus.DEFOCUS),
                                   focus.blur_mm(distance, correct-focus.DEFOCUS))
            self.assertGreater(focus.blur_mm(distance, correct+1.), 15.)
            self.assertLess(focus.blur_mm(distance, correct+.1), 2.)

    def test_cloth_mapping_preserves_orientation_and_moves_with_the_lens(self):
        def mapped(frame, u, v):
            coeffs = focus.screen_map(frame, (876, 519))
            x, y, z = np.append(coeffs, 1.).reshape(3, 3) @ [u, v, 1.]
            return np.array([x, y])/z

        plane = pose(x=450., z=168.)
        np.testing.assert_allclose(mapped(plane, 107, 251), [107., 251.])
        np.testing.assert_allclose(mapped(plane @ pose(y=4.), 107, 251), [101., 251.])
        # The farther edge of a pivoted screen intercepts a wider field.
        turned = plane @ pose(yaw=1.)
        self.assertLess(mapped(turned, 84, 262)[0], 84.)
        self.assertLess(mapped(turned, 792, 262)[0], 792.)

    def test_expert_has_only_the_visible_pattern_and_corrects_after_release(self):
        # No task object, hidden parameters, angle reading, state estimate or score.
        # The only feedback channel is an image with variable edge contrast.
        for optimum, slip in ((-42., 0.), (42., 0.), (-28., 7.), (28., -7.)):
            pixels = np.zeros((180, 240, 3), dtype=np.uint8)
            visible = SimpleNamespace(_picture=SimpleNamespace(pixels=pixels), _grip=np.eye(4))
            wrist = np.zeros(7)
            released = []

            def step(R):
                wrist[:] = R
                delta = -np.degrees(R[5])-optimum-(slip if released else 0.)
                pixels[:, 120:, 1] = round(240./(1.+(delta/10.)**2))

            def grip(side, gap, **kwargs):
                if gap > 50.:
                    released.append(-np.degrees(wrist[5]))
                    step(wrist)

            def wait(*args, **kwargs):
                pass

            p = SimpleNamespace(move=wait, hold=wait, mark=wait, look=wait, home=wait,
                                fixture=lambda *a: np.eye(4), current=lambda side: wrist,
                                vertical=lambda yaw: np.eye(3), rotation=lambda *a: np.eye(3),
                                grip=grip, step=step, joint=lambda side, q, **kwargs: step(q))
            step(wrist)
            focus.FocusProjector.play_once(visible, p)
            self.assertEqual(len(released), 2 if slip else 1)
            self.assertAlmostEqual(released[0], optimum, delta=.55)
            self.assertAlmostEqual(released[-1], optimum+slip, delta=.55)


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class FocusEpisode(TestCase):
    def test_watch_view_contains_wheel_and_whole_picture_before_the_closer_check(self):
        from env.camera.config import load_config
        from test.demos.kinematics import offline_chains, table
        from test.demos.views import load_views

        sensor = load_config().cameras["cam_head"]
        half = np.array(sensor.resolution)/2
        focal = half/np.tan(np.radians(sensor.fov)/2)
        head = offline_chains()["C"]
        views = {k: head.fk(v["q"][-1]) for k, v in load_views(NAME).items()}

        def width(tag, points):
            camera = views[tag]
            local = (points-camera[:3, 3]) @ camera[:3, :3]
            self.assertTrue(np.all(local[:, 2] < 0.))
            pixels = focal * local[:, :2]/-local[:, 2:]
            self.assertTrue(np.all(abs(pixels) < half-15))
            return np.ptp(pixels[:, 0])

        for seed in seeds_for(NAME):
            scene = Episode(NAME, seed)
            lens, canvas = table(scene.task._lens), table(scene.task._screen)
            distance = (canvas[:3, 3]-lens[:3, 3]) @ lens[:3, 0]
            slide = lens[:3, 3]+distance * (focus.RAYS @ lens[:3, :3].T)
            centre = table(scene.start[focus.WHEEL])[:3, 3]
            rim = centre+np.array([[x, y, 0.] for x in (-22.5, 22.5) for y in (-22.5, 22.5)])
            self.assertGreater(width("find wheel", rim), 40.)
            self.assertGreater(width("watch slide", rim), 40.)
            watch = width("watch slide", slide)
            self.assertGreater(watch, 250.)
            self.assertGreater(width("check slide", slide), watch+40.)

    @staticmethod
    def actual(e, angle, *, touching=True):
        dial = e.start[focus.WHEEL] @ pose(yaw=angle)
        e.bodies[focus.WHEEL].set(dial)
        e.fingers[focus.WHEEL] = 2 if touching else 0
        state = e.tick()
        e.task._picture.paint(e.task._lens, e.task._screen, e.task._blur, ())
        return state

    @staticmethod
    def load(e):
        e.loads[focus.BASE, "Table/tabletop"] = 18.2
        e.loads["Screen", "Table/tabletop"] = 14.5

    @staticmethod
    def nominal(e):
        return -e.task._side*focus.DEFOCUS/e.task._gain

    def test_same_start_and_same_turn_make_opposite_changes(self):
        e = Episode(NAME, 2)
        with other_answer(NAME):
            other = Episode(NAME, 2)
        self.assertEqual(e.task.instruction, other.task.instruction)
        self.assertEqual(e.stage.GetRootLayer().ExportToString(), other.stage.GetRootLayer().ExportToString())
        np.testing.assert_array_equal(e.task._picture.pixels, other.task._picture.pixels)
        before = focus.detail(e.task._picture.pixels)
        self.actual(e, 12)
        self.actual(other, 12)
        self.assertLess(focus.detail(e.task._picture.pixels), before)
        self.assertGreater(focus.detail(other.task._picture.pixels), before)
        for scene in (e, other):
            self.load(scene)
            self.actual(scene, self.nominal(e))
            scene.fingers.clear()
            self.assertEqual(scene.wait().success, scene is e)

    def test_cam_pitch_changes_travel_without_a_visible_initial_hint(self):
        def gain(seed, key, low, high):
            return high if key == "focus.cam" else sample(seed, key, low, high)

        sample = focus.sample_uniform
        first = Episode(NAME, 2)
        with patch.object(focus, "sample_uniform", gain):
            other = Episode(NAME, 2)
        self.assertEqual(first.stage.GetRootLayer().ExportToString(), other.stage.GetRootLayer().ExportToString())
        np.testing.assert_array_equal(first.task._picture.pixels, other.task._picture.pixels)
        self.assertGreater(abs(self.nominal(first)-self.nominal(other)), 20.)
        self.assertTrue(self.actual(first, self.nominal(first)).metrics["sharp"])
        self.assertFalse(self.actual(other, self.nominal(first)).metrics["sharp"])

    def test_wrong_direction_overshoot_hold_and_recontact(self):
        e = Episode(NAME, 1)
        self.load(e)
        best = self.nominal(e)
        self.actual(e, best, touching=False)
        self.assertFalse(e.wait().success, "correct appearance without operating the wheel")
        scores = []
        for angle in (-best, 0., best*.5, best*.75, best, best*1.5):
            self.actual(e, angle)
            scores.append(focus.detail(e.task._picture.pixels))
            self.assertFalse(e.wait().success)
        self.assertTrue(np.all(np.diff(scores[:5]) > 0.))
        self.assertGreater(scores[4], scores[5])
        e.fingers.clear()
        self.assertFalse(e.wait().success, "passed focus but left it blurred")
        self.actual(e, best)
        e.fingers.clear()
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        self.assertFalse(self.actual(e, best).success, "grasping the wheel again")
        e.fingers.clear()
        e.bodies[focus.WHEEL].data.root_ang_vel_w[0, 2] = .16
        self.assertFalse(e.wait().success, "still turning")
        e.bodies[focus.WHEEL].data.root_ang_vel_w.zero_()
        self.assertTrue(e.wait().success)
        self.actual(e, -best)
        e.fingers.clear()
        self.assertFalse(e.wait().success, "a previously submitted pose earns no credit")

    def test_support_must_be_measured_and_retained_only_while_seated(self):
        e = Episode(NAME, 2)
        self.actual(e, self.nominal(e))
        e.fingers.clear()
        self.assertFalse(e.wait().success)
        self.load(e)
        self.assertTrue(e.wait().success)
        e.loads.clear()
        self.assertTrue(e.wait().success, "sleeping screen")
        for link in ("Screen", focus.BASE):
            e.bodies[link].set(e.start[link] @ pose(z=2.))
            self.assertFalse(e.tick().success)
            e.bodies[link].set(e.start[link])
            self.assertFalse(e.wait().success)
            self.load(e)
            self.assertTrue(e.wait().success)
            e.loads.clear()
        for link in ("Screen", focus.BASE):
            e.fingers[link] = 1
            self.assertFalse(e.wait().success)
            self.assertFalse(e.task.outcome.metrics["released"])
            e.fingers.clear()
            self.load(e)
            self.assertTrue(e.wait().success)

    def test_small_changes_update_projection_and_excess_motion_ends_credit(self):
        for k, motion, failure in ((focus.BASE, pose(x=11.), "projector_moved"),
                                   ("Screen", pose(yaw=2.), "screen_moved")):
            e = Episode(NAME, 2)
            self.load(e)
            target = self.nominal(e)
            self.actual(e, target)
            e.fingers.clear()
            self.assertTrue(e.wait().success)
            before = e.task._picture.pixels.copy()
            if k == focus.BASE:
                shift = pose(x=4., y=2.)
                for body in (focus.BASE, focus.WHEEL):
                    e.bodies[body].set(shift @
                                       e.start[body] @ pose(yaw=target if body == focus.WHEEL else 0.))
            else:
                e.bodies[k].set(e.start[k] @ pose(yaw=.7))
            self.assertTrue(e.wait().success)
            e.task._picture.paint(e.task._lens, e.task._screen, e.task._blur, ())
            self.assertGreater(np.mean(np.abs(before.astype(float)-e.task._picture.pixels)), .2)
            e.bodies[k].set(e.start[k] @ motion)
            self.assertEqual(e.tick().failure, failure)
            e.bodies[k].set(e.start[k])
            self.assertFalse(e.wait().success)

    def test_unblocked_light_is_required_and_rest_restarts(self):
        e = Episode(NAME, 2)
        self.load(e)
        self.actual(e, self.nominal(e))
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        pixels = e.task._picture.pixels.copy()
        block = e.task._lens @ pose(x=190., z=73.)
        bounds = np.array([[[-.012, -.044, -.04], [.012, .044, .04]]])
        e.task._picture.paint(e.task._lens, e.task._screen, e.task._blur, [(block, bounds)])
        self.assertFalse(e.wait().success)
        self.assertFalse(e.task.outcome.metrics["unobstructed"])
        self.assertLess(e.task._picture.pixels[:, :, 1].mean(), .92*pixels[:, :, 1].mean())
        e.task._picture.paint(e.task._lens, e.task._screen, e.task._blur, ())
        np.testing.assert_array_equal(e.task._picture.pixels, pixels)
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)

    def test_edge_blur_and_clipping_are_checked_even_inside_the_motion_limit(self):
        e = Episode(NAME, 2)
        self.load(e)
        task = e.task
        depth = np.linalg.solve(task._lens, task._screen)[0, 3]
        almost = self.nominal(e)+3.4/(focus.PUPIL_MM*depth*task._gain)
        self.actual(e, almost)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Screen"].set(e.start["Screen"] @ pose(yaw=.9))
        result = e.wait()
        self.assertIsNone(result.failure)
        self.assertTrue(result.metrics["on_screen"])
        self.assertFalse(result.metrics["sharp"])
        self.assertFalse(result.success)
        self.actual(e, self.nominal(e))
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Screen"].set(e.start["Screen"])
        shift = e.start[focus.BASE] @ pose(yaw=2.4) @ np.linalg.inv(e.start[focus.BASE])
        e.bodies[focus.BASE].set(shift @ e.start[focus.BASE])
        e.bodies[focus.WHEEL].set(shift @ e.start[focus.WHEEL] @ pose(yaw=self.nominal(e)))
        result = e.wait()
        self.assertIsNone(result.failure)
        self.assertTrue(result.metrics["sharp"])
        self.assertFalse(result.metrics["on_screen"])
        self.assertFalse(result.success)

    def test_silent_contact_does_not_count_as_release(self):
        e = Episode(NAME, 2)
        self.load(e)
        self.actual(e, self.nominal(e))
        pad = e.start[focus.WHEEL] @ pose(y=26.5)
        bounds = np.array([[[-.006, -.004, -.008], [.006, .004, .008]]])
        with patch.object(focus, "arm_solids", return_value=[(pad, bounds)]):
            e.task._expose()
            e.tick()
        e.fingers.clear()
        state = e.wait()
        self.assertFalse(state.metrics["released"])
        self.assertFalse(state.success)
        # The bounding sphere still overlaps a pad that has backed away 2 mm.
        with patch.object(focus, "arm_solids", return_value=[(pad @ pose(y=2.), bounds)]):
            e.task._expose()
        self.assertTrue(e.wait().success)

    def test_bearing_is_passive_and_contacts_follow_visible_grip(self):
        from pxr import UsdGeom, UsdPhysics, UsdShade

        e = Episode(NAME, 2)
        self.assertEqual(set(e.bodies), {focus.BASE, focus.WHEEL, "Screen"})
        joint = UsdPhysics.RevoluteJoint.Get(e.stage, "/World/Projector/Focus")
        self.assertEqual(joint.GetAxisAttr().Get(), "Z")
        self.assertEqual(joint.GetLowerLimitAttr().Get(), -72.)
        self.assertEqual(joint.GetUpperLimitAttr().Get(), 72.)
        drive = UsdPhysics.DriveAPI(joint, "angular")
        self.assertEqual(drive.GetStiffnessAttr().Get(), 0.)
        self.assertGreater(drive.GetDampingAttr().Get(), 0.)
        for path in ("Visuals/Grip", *(f"Collision/Band{i}" for i in range(4))):
            mesh = UsdGeom.Mesh.Get(e.stage, "/World/"+focus.WHEEL+"/"+path)
            transform = np.asarray(mesh.GetLocalTransformation())
            points = np.asarray(mesh.GetPointsAttr().Get()) @ transform[:3, :3]
            self.assertAlmostEqual(1000*np.linalg.norm(points[:, :2], axis=1).max(), 22.5, places=4)
        binding = UsdShade.MaterialBindingAPI(mesh.GetPrim())
        self.assertEqual(binding.ComputeBoundMaterial("physics")[0].GetPrim().GetName(), "Rubber")
