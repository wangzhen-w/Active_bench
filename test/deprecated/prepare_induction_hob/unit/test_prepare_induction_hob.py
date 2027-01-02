"""A magnet and a hob respond to the same cap alloy. Score the released cookware."""

from dataclasses import replace
from importlib.util import find_spec
from itertools import product
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

import numpy as np

from tasks.definitions import prepare_induction_hob as hob
from tasks.registry import load_task
from tasks.rounds import round_layouts
from test.physics.fixtures import Episode, pose

TASK = "prepare_induction_hob"


class InductionMechanics(TestCase):
    def test_magnet_side_and_steel_cap_vary_independently(self):
        keys = [hob.layout(seed) for seed in round_layouts(TASK, 0)]
        self.assertEqual({(k.setting, k.variant) for k in keys}, set(product(hob.POTS, repeat=2)))
        self.assertEqual(len({k.offsets_mm for k in keys}), 50)
        task = load_task(TASK, check_assets=False)
        self.assertEqual(len({task.instruction_for(seed) for seed in range(24)}), 1)

    def test_finite_range_pull_and_burner_footprint(self):
        pull = hob.attraction(np.array([.03, -.02, -.0015]))
        np.testing.assert_allclose(pull, [0., 0., 2.1])
        self.assertLess(hob.attraction(np.array([.03, -.02, -.006]))[2], pull[2])
        self.assertLess(hob.attraction(np.array([.061, 0., -.002]))[0], 0.)
        for offset in ((.09, 0., -.002), (0., 0., -.03)):
            np.testing.assert_array_equal(hob.attraction(np.array(offset)), np.zeros(3))
        self.assertAlmostEqual(hob.coupling(pose()), 1.)
        self.assertGreater(hob.coupling(pose(x=20, z=1)), .52)
        for delta in (pose(x=92), pose(z=6), pose(tilt=38)):
            self.assertLess(hob.coupling(delta), .52)


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class InductionScoring(TestCase):
    def test_pickup_follows_a_spun_wedge_and_keeps_the_hand_off_the_glass(self):
        from test.demos.driver import Pilot

        task = Episode(TASK, 3).task
        magnet = np.eye(4)
        p = Mock(spec=Pilot, rotation=Pilot.rotation, vertical=Pilot.vertical)
        p.pose.side_effect = {"Magnet": magnet, "Hob": np.eye(4)}.__getitem__
        straight = p.rotation("y", -48) @ p.vertical(0)
        for side in (-1, 1):
            magnet[:3, 3] = [-97., side*163., 19.]
            magnet[:3, :3] = p.rotation("z", 3.)
            normal, reach, lift = task._magnet_pickup(p, straight, 49.)
            np.testing.assert_array_equal(reach, straight)
            np.testing.assert_array_equal(lift, straight)

            # On the outer side, both the pickup point and jaws follow the wedge.
            turn = p.rotation("z", -side*26.)
            magnet[:3, :3] = turn
            xyz, reach, lift = task._magnet_pickup(p, straight, 49.)
            np.testing.assert_allclose(xyz-magnet[:3, 3], turn @ (normal-magnet[:3, 3]))
            np.testing.assert_allclose(reach[:, 1], turn[:, 1])
            np.testing.assert_allclose(reach, turn @ lift)

            # Turned towards the glass, the same grip would put a finger over it.
            magnet[:3, 3] = [-97., side*148., 19.]
            magnet[:3, :3] = p.rotation("z", side*21.)
            xyz, reach, lift = task._magnet_pickup(p, straight, 49.)
            np.testing.assert_array_equal(reach, straight)
            self.assertGreater(xyz[2], normal[2])

    def test_exchanging_caps_at_fixed_poses_leaves_the_whole_stage_unchanged(self):
        key = hob.layout(3)
        layers = []
        for side in hob.POTS:
            with patch.object(hob, "layout", return_value=replace(key, variant=side)):
                episode = Episode(TASK, 3)
            self.assertEqual(episode.task._pot, side)
            layers.append(episode.stage.GetRootLayer().ExportToString())
        self.assertEqual(*layers)

    @staticmethod
    def arrange(seed=3):
        e = Episode(TASK, seed)
        task = e.task
        zone = e.start["Hob"] @ task._zone
        e.bodies[task._pot].set(zone)
        for name in hob.FIXTURES:
            e.loads[name, hob.TABLE] = 5.
        e.loads[task._other, task._other+"Stand"] = 4.6
        e.loads["Magnet", task._seats["Magnet"]] = .29
        e.loads[task._pot, "Hob"] = 4.6
        return e, zone

    def test_final_result_allows_another_method_and_either_drip_tray(self):
        for seed in (3, 6):
            e, zone = self.arrange(seed)
            self.assertFalse(e.tick().success)
            self.assertTrue(e.wait().success, "no specific probing action required")
            self.assertGreater(e.task._pilot.Get()[1], 1.)
            e.bodies[e.task._pot].set(zone @ pose(x=8, yaw=135))
            other = e.task._other
            e.bodies[other].set(e.start[other] @ pose(yaw=180))
            station = e.task._pot+"Stand"
            e.loads.pop(("Magnet", e.task._seats["Magnet"]))
            e.loads["Magnet", station] = .29
            e.bodies["Magnet"].set(e.start[station] @ e.task._tray @ pose(x=-52, z=16, tilt=90))
            self.assertTrue(e.wait().success)

    def test_detection_is_independent_of_correct_placement_and_release(self):
        e, zone = self.arrange()
        pan = e.task._pot
        e.bodies[pan].set(zone @ pose(x=23))
        result = e.wait()
        self.assertTrue(result.metrics["detected"])
        self.assertFalse(result.success)
        for bad in (pose(z=2), pose(tilt=5), pose(tilt=180)):
            e.bodies[pan].set(zone @ bad)
            self.assertFalse(e.wait().success)
        e.bodies[pan].set(e.start[pan])
        e.bodies[e.task._other].set(zone)
        e.loads[e.task._other, "Hob"] = 4.6
        self.assertFalse(e.wait().success, "the wrong pot is on the hob")
        self.assertFalse(e.task.outcome.metrics["detected"])
        self.assertEqual(e.task._pilot.Get()[1], 0.)

    def test_support_sleep_motion_and_shared_load(self):
        e, zone = self.arrange()
        pot = e.task._pot
        e.loads[pot, "Hob"] = 0.
        self.assertFalse(e.wait().success)
        e.loads[pot, "Hob"] = 4.6
        e.loads[pot, "Magnet"] = .4
        self.assertFalse(e.wait().success)
        del e.loads[pot, "Magnet"]
        e.bodies[pot].data.root_lin_vel_w[0, 0] = .01
        self.assertFalse(e.wait().success)
        e.bodies[pot].data.root_lin_vel_w.zero_()
        self.assertTrue(e.wait().success)
        e.loads.clear()
        self.assertTrue(e.wait().success)
        e.bodies[pot].set(zone @ pose(z=.8))
        self.assertFalse(e.tick().success, "a measured load cannot travel through the air")
        e.bodies[pot].set(zone)
        self.assertFalse(e.wait().success, "fresh support is required")

    def test_other_items_and_fixtures_must_be_safe_and_released(self):
        e, zone = self.arrange()
        for name in e.bodies:
            e.fingers[name] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Hob"].set(e.start["Hob"] @ pose(x=17))
        e.bodies[e.task._pot].set(zone @ pose(x=17))
        self.assertFalse(e.wait().success)
        e.bodies["Hob"].set(e.start["Hob"])
        e.bodies[e.task._pot].set(zone)
        for item, delta in (("Magnet", pose(z=48)), ("Magnet", pose(y=62)), (e.task._other, pose(tilt=14))):
            e.bodies[item].set(e.start[item] @ delta)
            self.assertFalse(e.wait().success)
            e.bodies[item].set(e.start[item])
        e.loads["LeftStand", hob.TABLE] = .1
        self.assertFalse(e.wait().success)

    def test_reseating_the_hob_preserves_the_untouched_sleeping_drainers(self):
        e, zone = self.arrange()
        self.assertTrue(e.wait().success)
        for stand in hob.STANDS:
            del e.loads[stand, hob.TABLE]
        for distance, expected in ((17, False), (0, True)):
            e.bodies["Hob"].set(e.start["Hob"] @ pose(x=distance))
            e.bodies[e.task._pot].set(zone @ pose(x=distance))
            self.assertEqual(e.wait().success, expected)
