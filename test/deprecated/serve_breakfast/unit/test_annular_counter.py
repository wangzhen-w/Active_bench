"""Check the half-ring, independent orders and cable assignments, and physical outcomes."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.definitions.serve_breakfast import JUICES, YOGURTS, layout
from tasks.definitions.unplug_fan import SIDES, layout as wiring
from tasks.registry import load_task
from test.physics.fixtures import Episode, check_view_change, pose
from test.layouts.bank import seeds_for

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class CounterTests(unittest.TestCase):
    def test_order_is_independent_of_both_shelves(self):
        config = load_task("serve_breakfast", check_assets=False).config
        self.assertEqual(config.scene_limits, {"table": ["annular_table"]})
        self.assertCountEqual([layout(s) for s in seeds_for("serve_breakfast")],
                              product(YOGURTS, JUICES, (YOGURTS, YOGURTS[::-1]), (JUICES, JUICES[::-1])))

    def test_appliances_and_wiring_vary_independently(self):
        config = load_task("unplug_fan", check_assets=False).config
        self.assertEqual(config.scene_limits, {"table": ["annular_table"]})
        self.assertCountEqual([wiring(s) for s in seeds_for("unplug_fan")], product(SIDES, SIDES, (-3, 12)))

    @USD
    def test_head_must_pan_outside_the_three_home_frusta(self):
        check_view_change(self, "serve_breakfast", {
            "breakfast ticket": ("Menu/Visuals/YogurtPrint", "Menu/Visuals/JuicePrint", "Menu/Visuals/Heading"),
            "left counter": YOGURTS, "right counter": JUICES,
        })

    @USD
    def test_look_up_at_the_order_then_lower_the_gaze_to_both_shelves(self):
        from pxr import Usd, UsdGeom

        from test.demos.kinematics import offline_chains, table
        from test.demos.views import load_views

        task = load_task("serve_breakfast")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        order = task.objects["Menu"].GetChild("OrderCentre")
        ticket = table(np.array(UsdGeom.XformCache().GetLocalToWorldTransform(order)).T)
        head = offline_chains()["C"]
        views = load_views("serve_breakfast")

        def lens(name):
            return head.fk(views[name]["q"][-1])

        read = lens("breakfast ticket")
        towards = ticket[:3, 3] - read[:3, 3]
        self.assertGreater(-read[2, 2], np.sin(np.radians(10)))
        self.assertGreater(-read[:3, 2] @ towards / np.linalg.norm(towards), np.cos(np.radians(2)))
        left, right = lens("left counter"), lens("right counter")
        for counter in (left, right):
            self.assertLess(-counter[2, 2], -np.sin(np.radians(30)))
        self.assertGreater(-left[1, 2], .5)
        self.assertLess(-right[1, 2], -.5)

    @USD
    def test_gap_is_open_and_each_surface_supports_its_load(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        from env.environment import Environment
        from test.demos.kinematics import TABLE_HEIGHT

        task = load_task("serve_breakfast")
        stage = Environment().compose(Usd.Stage.CreateInMemory(), limits=task.config.scene_limits)
        top = stage.GetPrimAtPath("/World/Table/tabletop")
        island = stage.GetPrimAtPath("/World/Table/island")
        self.assertTrue(top.HasAPI(UsdPhysics.CollisionAPI) and island.HasAPI(UsdPhysics.CollisionAPI))
        self.assertEqual(UsdPhysics.MeshCollisionAPI(top).GetApproximationAttr().Get(), "none")
        vertices = np.array(UsdGeom.Mesh(top).GetPointsAttr().Get())*1000
        self.assertAlmostEqual(float(vertices[:, 2].max()), TABLE_HEIGHT, places=3)
        self.assertGreaterEqual(float(vertices[:, 0].min()), -450.01)
        radius = np.linalg.norm(vertices[:, :2] + [450, 0], axis=1)
        self.assertAlmostEqual(float(radius.min()), 400, places=2)
        self.assertAlmostEqual(float(radius.max()), 840, places=2)
        # Convex faces cut across a ring. In particular the near edge must
        # not contain a long chord through the open space in front of the arms.
        triangles = vertices[np.array(UsdGeom.Mesh(top).GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)]
        centres = triangles.mean(axis=1)
        self.assertGreater(np.linalg.norm(centres[:, :2]+[450, 0], axis=1).min(), 399)
        island_bounds = UsdGeom.BBoxCache(0, [UsdGeom.Tokens.default_]).ComputeWorldBound(island).ComputeAlignedBox()
        self.assertAlmostEqual(island_bounds.GetMax()[2]*1000, TABLE_HEIGHT, places=3)
        self.assertLess(island_bounds.GetMax()[0], -.30)
        for key in ("Menu", "Tray", "YogurtStand", "JuiceStand"):
            x, y, z = task.config.objects[key].position
            self.assertAlmostEqual(1000*z, TABLE_HEIGHT, delta=.1)
            self.assertTrue(.4 < np.hypot(.45+x, y) < .84)


@USD
class ServiceTests(unittest.TestCase):
    def test_both_requested_foods_must_be_lifted_released_and_supported(self):
        e = Episode("serve_breakfast")
        tray = e.start["Tray"]
        for item, frame in e.task.order.items():
            e.bodies[item].set(tray @ frame)
            e.loads[item, "Tray"] = 1.
        self.assertFalse(e.wait().success)
        for item, frame in e.task.order.items():
            e.hold(item)
            e.bodies[item].set(tray @ frame)
            e.fingers[item] = 2
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            e.tick()
        self.assertTrue(e.wait().success)
        e.loads.clear()  # Sleeping bodies can stop reporting their support forces.
        self.assertTrue(e.tick().success)
        yogurt, juice = e.task.order
        e.bodies[juice].set(tray @ e.task.order[yogurt])
        self.assertFalse(e.tick().success)
        e.bodies[juice].set(tray @ e.task.order[juice])
        self.assertFalse(e.wait().success)

    def test_disturbing_a_distractor_is_irreversible(self):
        e = Episode("serve_breakfast")
        wrong = next(name for name in JUICES if name not in e.task.order)
        e.bodies[wrong].set(e.start[wrong] @ pose(y=10))
        self.assertEqual(e.tick().failure, "wrong_food_moved")
        e.bodies[wrong].set(e.start[wrong])
        self.assertEqual(e.wait().failure, "wrong_food_moved")


@USD
class CordTests(unittest.TestCase):
    def test_both_appliances_are_identifiable_only_after_panning(self):
        fan = ("Station/Fan/Visuals/Shroud", "Station/Fan/Visuals/Blades")
        radio = ("Station/Radio/Visuals/Cabinet", "Station/Radio/Visuals/Grille")
        check_view_change(self, "unplug_fan", {
            "left appliance": lambda task: fan if task.side == "Left" else radio,
            "right appliance": lambda task: fan if task.side == "Right" else radio,
        })

    def test_actual_links_follow_the_selected_cord(self):
        from pxr import UsdPhysics

        for seed in seeds_for("unplug_fan"):
            e = Episode("unplug_fan", seed)
            fan, near, _ = wiring(seed)
            for side in SIDES:
                with self.subTest(seed=seed, side=side):
                    path = "/World/Station/"
                    plug = e.start["Station/"+side+"Plug"]
                    position = np.linalg.solve(e.start["Station/Hub"], plug)
                    self.assertAlmostEqual(position[0, 3]*1000, -44 if side == near else 44, places=3)
                    parts = [side+"Plug", *(f"{side}Cord{i}" for i in range(10)), side+"Run"]
                    for first, second in zip(parts[:-1], parts[1:], strict=True):
                        joint = UsdPhysics.SphericalJoint.Get(e.stage, path+second+"/Flex")
                        self.assertEqual(str(joint.GetBody0Rel().GetTargets()[0]), path+first)
                        self.assertEqual(str(joint.GetBody1Rel().GetTargets()[0]), path+second)
                    item = "Fan" if fan == side else "Radio"
                    fixed = UsdPhysics.FixedJoint.Get(e.stage, path+item+"/StrainRelief")
                    self.assertEqual(str(fixed.GetBody0Rel().GetTargets()[0]), path+side+"Run")
                    self.assertEqual(str(fixed.GetBody1Rel().GetTargets()[0]), path+item)

    def test_unplug_and_supported_release_are_both_required(self):
        e = Episode("unplug_fan")
        plug = "Station/"+e.task.plug
        placed = pose(y=110, z=-22) @ e.start[plug]
        e.bodies[plug].set(placed)
        e.loads[plug, "Table/tabletop"] = .8
        self.assertFalse(e.wait().success)
        e.hold(plug)
        e.loads.clear()
        e.bodies[plug].set(placed)
        self.assertFalse(e.wait().success)
        e.loads[plug, "Table/tabletop"] = .8
        e.fingers[plug] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies[plug].set(pose(x=1) @ placed)
        self.assertFalse(e.tick().success)
        # Moving out and back within the dwell must not count as rest.
        e.bodies[plug].set(placed)
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)

    def test_wrong_plug_or_pulling_the_station_away_is_irreversible(self):
        for key, height, reason in (("RightPlug", 25, "radio_disconnected"), ("Hub", 7, "radio_disconnected"),
                                    ("Hub", 14, "station_moved")):
            e = Episode("unplug_fan", 0)
            body = "Station/"+key
            e.bodies[body].set(pose(z=height) @ e.start[body])
            self.assertEqual(e.tick().failure, reason)
            e.bodies[body].set(e.start[body])
            self.assertEqual(e.wait().failure, reason)
