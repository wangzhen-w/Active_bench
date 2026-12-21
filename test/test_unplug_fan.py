"""Check rear shelf sight lines, plug fit, lead continuity and release on the shelf."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.definitions.unplug_fan import DEPTHS, OFFSETS, SIDES, layout
from tasks.registry import load_task
from test.fixtures import Episode, check_view_change, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class PlacementTests(unittest.TestCase):
    def test_appliances_and_wiring_vary_independently(self):
        config = load_task("unplug_fan", check_assets=False).config
        self.assertEqual(config.scene_limits, {"table": ["robot_island"]})
        settings = [layout(s) for s in config.evaluation_seeds]
        self.assertEqual(len(set(settings)), len(settings))
        # Even knowing both coordinates of the cabinet and seeing which
        # side holds the fan must leave both sockets equally likely.
        placements = {(x, y) for _, _, x, y in settings}
        for fan, near in product(SIDES, SIDES):
            positions = [(x, y) for side, plug, x, y in settings if (side, plug) == (fan, near)]
            self.assertEqual(set(positions), placements)
            self.assertCountEqual([x for x, _ in positions], DEPTHS*2)
            self.assertCountEqual([y for _, y in positions], OFFSETS*4)


@USD
class CordTests(unittest.TestCase):
    def test_cord_bears_on_visible_socket_bevel(self):
        from pxr import UsdGeom

        e = Episode("unplug_fan")
        hub = "/World/Station/Hub/"

        def points(path):
            shape = e.stage.GetPrimAtPath(hub + path)
            if shape.IsA(UsdGeom.Cube):
                corners = np.array(list(product((-1., 1.), repeat=3)))
                local = corners * (UsdGeom.Cube(shape).GetSizeAttr().Get() / 2)
            else:
                local = np.asarray(UsdGeom.Mesh(shape).GetPointsAttr().Get(), dtype=float)
            transform = np.asarray(UsdGeom.Xformable(shape).GetLocalTransformation()).T
            return local @ transform[:3, :3].T + transform[:3, 3]

        # Either lead can bend over either rim. The top and the side alone
        # cannot distinguish a sharp box corner from the 2 mm bevel.
        deck = points("Visuals/Deck")
        angles = np.linspace(0, np.pi/2, 17)
        for end, sign in enumerate((-1, 1)):
            directions = np.array([sign*np.cos(angles), np.sin(angles)])
            visible = (deck[:, 1:] @ directions).max(axis=0)
            for name in ("Bridge", "Side0", "Side1", f"End0_{end}", f"End1_{end}"):
                rim = points("Collision/" + name)
                np.testing.assert_allclose((rim[:, 1:] @ directions).max(axis=0), visible,
                                           atol=1.e-7, err_msg=name)

    def test_visible_plug_and_colliders_share_their_bearing_surfaces(self):
        from pxr import UsdGeom

        e = Episode("unplug_fan")
        root = "/World/Station/LeftPlug/"

        def points(name):
            return np.asarray(UsdGeom.Mesh.Get(e.stage, root + name).GetPointsAttr().Get())

        for index, y in enumerate((-.0095, .0095)):
            shaft = UsdGeom.Capsule.Get(e.stage, root + f"Collision/Pin{index}")
            self.assertEqual(shaft.GetAxisAttr().Get(), "Z")
            radius, length = shaft.GetRadiusAttr().Get(), shaft.GetHeightAttr().Get()
            centre = np.array(shaft.GetLocalTransformation().ExtractTranslation())
            np.testing.assert_allclose(centre, [0., y, -.0075], atol=1e-8)
            self.assertAlmostEqual(radius, .0022)
            shape = points(f"Visuals/Prong{index}")
            tip = centre[2] - length/2 - radius
            self.assertAlmostEqual(tip, -.015)
            self.assertAlmostEqual(shape[:, 2].min(), tip)
            self.assertAlmostEqual(shape[:, 2].max(), centre[2] + length/2 + radius)
            # Even when the plug leans, each round tip must touch the shelf
            # at the same height as the corresponding physics capsule.
            end = centre - [0, 0, length/2]
            arc = shape[shape[:, 2] < end[2] - 1.e-7]
            self.assertGreater(len(arc), 20)
            np.testing.assert_allclose(np.linalg.norm(arc-end, axis=1), radius, atol=1e-7)

        # Check the flats as well as the vertices of the folded edges.
        angles = np.arange(32) * np.pi / 16
        directions = np.array([np.cos(angles), np.sin(angles)])
        for visible, hull in (("Elbow", "Elbow"), ("Grip", "Top")):
            mesh = points("Visuals/" + visible)
            collider = points("Collision/" + hull)
            np.testing.assert_allclose((mesh[:, :2] @ directions).max(axis=0),
                                       (collider[:, :2] @ directions).max(axis=0), atol=1e-7)
            self.assertAlmostEqual(mesh[:, 2].max(), collider[:, 2].max())

    def test_each_joint_accounts_for_one_length_of_insulation(self):
        from pxr import UsdGeom

        e = Episode("unplug_fan")
        root = "/World/Station/LeftCord0/"
        mesh = UsdGeom.Mesh.Get(e.stage, root+"Visuals/Insulation")
        points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        volume = np.linalg.det(points[indices]).sum()/6
        shape = UsdGeom.Capsule.Get(e.stage, root+"Collision/Link")
        # The socket at the start should offset the extra hemisphere at
        # the far end. Allow for the polygonal approximation of a circle.
        nominal = np.pi * shape.GetRadiusAttr().Get()**2 * shape.GetHeightAttr().Get()
        self.assertAlmostEqual(volume/nominal, 1., delta=.006)

    def test_both_appliances_are_identifiable_only_after_panning(self):
        fan = ("Station/Fan/Visuals/Shroud", "Station/Fan/Visuals/Blades")
        radio = ("Station/Radio/Visuals/Cabinet", "Station/Radio/Visuals/Grille")
        check_view_change(self, "unplug_fan", {
            "left appliance": lambda task: fan if task.side == "Left" else radio,
            "right appliance": lambda task: fan if task.side == "Right" else radio,
        })

    def test_lens_must_clear_cabinet_edge_to_follow_each_lead(self):
        from pxr import UsdGeom

        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        camera = offline_chains()["C"]
        views = load_views("unplug_fan")

        def eye(q):
            return (camera.fk(q)[:3, 3] + [0, 0, TABLE_HEIGHT]) / 1000

        home = eye(camera.home)
        over = {s: eye(views[s.lower()+" cord"]["q"][-1]) for s in SIDES}
        furniture = set()
        for seed in load_task("unplug_fan").config.evaluation_seeds:
            e = Episode("unplug_fan", seed)
            bounds = UsdGeom.BBoxCache(0, [UsdGeom.Tokens.guide, UsdGeom.Tokens.default_])

            def box(part, name):
                prim = e.stage.GetPrimAtPath(f"/World/Station/{part}/Collision/{name}")
                return bounds.ComputeWorldBound(prim).ComputeAlignedBox()

            edge = box("Console", "Top").GetMax()
            gap = box("Sofa", "Back").GetMin()[0] - box("Console", "PowerShelf").GetMax()[0]
            self.assertTrue(.01999 <= gap <= .06401)
            furniture.add(tuple((e.start["Station/Sofa"]-e.start["Station/Console"])[:2, 3]))
            for side in SIDES:
                cable = np.array(box(side+"Run", "Cord9").GetMidpoint())

                def clearance(lens):
                    t = (edge[0]-lens[0]) / (cable[0]-lens[0])
                    self.assertTrue(0 < t < 1)
                    return lens[2] + t*(cable[2]-lens[2]) - edge[2]

                with self.subTest(seed=seed, side=side):
                    self.assertLess(clearance(home), -.025)
                    self.assertGreater(clearance(over[side]), .045)
        self.assertEqual(len(furniture), len(load_task("unplug_fan").config.evaluation_seeds))

    def test_wiring_is_continuous_and_both_pins_sit_in_their_bores(self):
        from pxr import Gf, UsdGeom, UsdPhysics

        for seed in load_task("unplug_fan").config.evaluation_seeds:
            e = Episode("unplug_fan", seed)
            fan, near, _, _ = layout(seed)
            transforms = UsdGeom.XformCache()

            def check_joint(kind, joint_name, first, second):
                path = "/World/Station/"
                joint = kind.Get(e.stage, path+second+"/"+joint_name)
                self.assertEqual(str(joint.GetBody0Rel().GetTargets()[0]), path+first)
                self.assertEqual(str(joint.GetBody1Rel().GetTargets()[0]), path+second)
                a = e.start["Station/"+first] @ np.r_[joint.GetLocalPos0Attr().Get(), 1.]
                b = e.start["Station/"+second] @ np.r_[joint.GetLocalPos1Attr().Get(), 1.]
                np.testing.assert_allclose(a, b, atol=1e-7)
                # An overbent link would snap back and pull on its plug at startup.
                if kind is UsdPhysics.SphericalJoint:
                    self.assertEqual(joint.GetAxisAttr().Get(), "X")
                    axis = Gf.Vec3f(1, 0, 0)
                    a = e.start["Station/"+first][:3, :3] @ joint.GetLocalRot0Attr().Get().Transform(axis)
                    b = e.start["Station/"+second][:3, :3] @ joint.GetLocalRot1Attr().Get().Transform(axis)
                    limit = min(joint.GetConeAngle0LimitAttr().Get(), joint.GetConeAngle1LimitAttr().Get())
                    self.assertLess(np.degrees(np.arccos(np.clip(a @ b, -1., 1.))), limit)
                    # Adjacent capsules share one pivot ball. Both ends of
                    # each segment must coincide with its two bending axes.
                    for body, local, sign in ((first, joint.GetLocalPos0Attr(), 1),
                                              (second, joint.GetLocalPos1Attr(), -1)):
                        if "Cord" not in body:
                            continue
                        shape = UsdGeom.Capsule.Get(e.stage, path+body+"/Collision/Link")
                        self.assertEqual(shape.GetAxisAttr().Get(), "X")
                        self.assertAlmostEqual(shape.GetRadiusAttr().Get(), .0042)
                        half = .5 * shape.GetHeightAttr().Get()
                        frame = np.asarray(transforms.GetLocalToWorldTransform(shape.GetPrim())).T
                        point = frame @ [sign*half, 0, 0, 1]
                        np.testing.assert_allclose(point, e.start["Station/"+body] @ np.r_[local.Get(), 1.], atol=1e-7)

            for side in SIDES:
                with self.subTest(seed=seed, side=side):
                    plug = e.start["Station/"+side+"Plug"]
                    position = np.linalg.solve(e.start["Station/Hub"], plug)
                    x = -44 if side == near else 44
                    np.testing.assert_allclose(position[:3, 3]*1000, [x, 0, 37], atol=1e-5)
                    pins = position @ e.task._pins
                    tips = pins[np.argsort(pins[:, 0, 3]), :3, 3]*1000
                    np.testing.assert_allclose(tips, [[x-9.5, 0, 22], [x+9.5, 0, 22]], atol=1e-5)
                    parts = [side+"Plug", *(f"{side}Cord{i}" for i in range(10)), side+"Run"]
                    for first, second in zip(parts[:-1], parts[1:], strict=True):
                        check_joint(UsdPhysics.SphericalJoint, "Flex", first, second)
                    # The lead must have slack even at the highest point of
                    # the lift. Stretching the chain would drag the appliance.
                    cable = [e.start["Station/"+name] for name in parts[1:-1]]
                    joints = [frame[:3, 3] for frame in cable]
                    joints.append(joints[-1] + .024*cable[-1][:3, 0])
                    length = np.linalg.norm(np.diff(joints, axis=0), axis=1).sum()
                    lifted = joints[0] + [0, 0, .055]
                    self.assertGreater(length - np.linalg.norm(lifted-joints[-1]), .006)
                    item = "Fan" if fan == side else "Radio"
                    check_joint(UsdPhysics.FixedJoint, "StrainRelief", side+"Run", item)

    def test_placement_on_the_upper_top_is_rejected(self):
        e = Episode("unplug_fan")
        plug = "Station/"+e.task.plug
        e.hold(plug)
        e.bodies[plug].set(pose(x=-175, y=110, z=213) @ e.start[plug])
        e.loads[plug, "Station/Console"] = .8
        result = e.wait()
        self.assertFalse(result.metrics["on_shelf"])
        self.assertFalse(result.success)

    def test_raising_the_centre_is_insufficient_until_both_prongs_are_clear(self):
        e = Episode("unplug_fan")
        plug = "Station/"+e.task.plug
        e.fingers[plug] = 2
        # At 30 degrees the midpoint clears the socket by 11 mm. The lower
        # pin is only 6.3 mm above the deck.
        e.bodies[plug].set(e.start[plug] @ pose(z=24, tilt=30))
        self.assertFalse(e.tick().metrics["lifted_clear"])
        e.bodies[plug].set(e.start[plug] @ pose(z=29, tilt=30))
        self.assertTrue(e.tick().metrics["lifted_clear"])

    def test_unplug_and_supported_release_are_both_required(self):
        e = Episode("unplug_fan")
        plug = "Station/"+e.task.plug
        placed = pose(y=110, z=-22) @ e.start[plug]
        e.bodies[plug].set(placed)
        e.loads[plug, "Station/Console"] = .8
        self.assertFalse(e.wait().success)
        e.hold(plug)
        e.loads.clear()
        e.bodies[plug].set(placed)
        self.assertFalse(e.wait().success)
        e.loads[plug, "Station/Console"] = .8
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

    def test_turning_the_sofa_counts_motion_at_the_far_corners(self):
        e = Episode("unplug_fan")
        sofa = "Station/Sofa"
        e.bodies[sofa].set(e.start[sofa] @ pose(yaw=.56))
        result = e.tick()
        self.assertEqual(result.failure, "station_moved")
        self.assertGreater(result.metrics["station_motion_mm"], 12.)
