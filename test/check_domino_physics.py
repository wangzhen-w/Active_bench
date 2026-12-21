"""Drop, slide and placement tests for the exported domino set in Isaac Sim."""

import argparse
from tempfile import TemporaryDirectory

import numpy as np
import yaml

from env.paths import ASSETS
from env.scene.composition import compose_scene
from env.simulation.config import SimulationSettings
from env.simulation.runtime import SimulationRuntime, application
from tasks.registry import load_task
from tasks.core.base_task import body_pose, place_object, report_contacts
from test.test_scene_materials import wide_preset


def check_inertia(body, folder):
    props = yaml.safe_load((ASSETS / "object" / folder / "properties.yaml").read_text())
    expected = props["bodies"]["default"]
    mass = body.data.default_mass.item() * 1000
    com = body.root_physx_view.get_coms()[0, :3].cpu().numpy() * 1000
    inertia = body.data.default_inertia.cpu().numpy().reshape(3, 3)
    print(folder, "PhysX mass (g)", mass, "COM (mm)", com, flush=True)
    np.testing.assert_allclose(mass, expected["mass_g"], rtol=1e-6)
    np.testing.assert_allclose(com, expected["com_mm"], atol=1e-5)
    np.testing.assert_allclose(inertia, expected["inertia_at_com_kg_m2"], atol=inertia.max()*2e-6)


def tabletop(ctx, **layout):
    import torch
    from pxr import UsdPhysics, UsdShade

    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage, **layout)
    objects = load_task("complete_domino_chain").config.objects
    names = ["Board", "TileB"]
    for name in names:
        obj = objects[name]
        # The sliding test uses a loose, flat tile without its rack.
        pos = np.array([*obj.position[:2], .765 + (.008 if name == "TileB" else 0.) + .015])
        place_object(stage, name, obj.model_copy(update={"position": pos}))
    sim = SimulationRuntime.create(SimulationSettings())
    try:
        sim.initialize()
        bodies = [sim.scene.rigid_objects["/World/" + name] for name in names]
        for body, name in zip(bodies, names):
            check_inertia(body, objects[name].asset)
        for _ in range(150):
            sim.step(render=False)
        before = np.stack([body_pose(b)[:3, 3] for b in bodies])
        np.testing.assert_allclose(before[:, 2], [.765, .773], atol=.00015)
        for obj in bodies:
            assert obj.data.root_lin_vel_w[0].norm() < .002
            obj.write_root_velocity_to_sim(torch.tensor([[.3, 0., 0., 0., 0., 0.]], device=obj.device))
        for _ in range(150):
            sim.step(render=False)
        after = np.stack([body_pose(b)[:3, 3] for b in bodies])
        slide = 1000 * (after-before)[:, 0]
        # Table finish and pad/tile dynamic friction combine by averaging.
        top = stage.GetPrimAtPath("/World/Table/tabletop")
        material = UsdShade.MaterialBindingAPI(top).ComputeBoundMaterial("physics")[0]
        table_mu = UsdPhysics.MaterialAPI(material.GetPrim()).GetDynamicFrictionAttr().Get()
        mu = (table_mu + np.array([.66, .31])) / 2
        travel_mm = 1000 * .3**2 / (2 * 9.81 * mu)
        print("Slide at 0.3 m/s (mm), board and tile", slide, "expected", travel_mm, flush=True)
        np.testing.assert_allclose(slide, travel_mm, atol=1000 * .3 * sim.settings.dt)
        np.testing.assert_allclose(after[:, 1:], before[:, 1:], atol=.00015)
        for obj in bodies:
            assert obj.data.root_lin_vel_w[0].norm() < .002
        return slide
    finally:
        sim.stop()


def gap(ctx):
    import carb

    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage)
    task = load_task("complete_domino_chain")
    board = task.config.objects["Board"]
    tile = task.config.objects["TileA"]
    # Keep three high drops to distinguish the opening from the two canopies.
    # The controlled drop starts 0.12 mm up, slightly above the expert's final approach.
    drops = [(0., 0., 0., 0., .090), (0., .052, 0., .30, .090),
             (-.021, .084, 0., -.30, .090), (0., 0., .180, 0., .01812)]
    radians = np.deg2rad(board.yaw)
    along = np.array([np.cos(radians), np.sin(radians), 0.])
    across = np.array([-along[1], along[0], 0.])
    for i, (x, offset, longitudinal, lateral, height) in enumerate(drops):
        pos = np.array([0., 0., board.position[2]]) + along * longitudinal + across * lateral
        place_object(stage, f"Board{i}", board.model_copy(update={"position": pos}))
        start = pos + along * x + across * offset + [0., 0., height]
        spec = tile.model_copy(update={"position": start, "yaw": board.yaw})
        report_contacts(place_object(stage, f"Tile{i}", spec))
    sim = SimulationRuntime.create(SimulationSettings())
    try:
        sim.initialize()
        carb.settings.get_settings().set_bool("/physics/disableContactProcessing", False)
        objects = sim.scene.rigid_objects
        physics = sim.context.physics_sim_view
        views = [physics.create_rigid_contact_view(f"/World/Tile{i}", filter_patterns=[f"/World/Board{i}"],
                                                   max_contact_data_count=32) for i in range(len(drops))]
        hits = np.full(len(drops), np.nan)

        def relative_pose(i):
            base = body_pose(objects[f"/World/Board{i}"])
            return np.linalg.solve(base, body_pose(objects[f"/World/Tile{i}"]))

        lowest = np.inf
        for _ in range(250):
            sim.step(render=False)
            pose = relative_pose(3)
            gap_mm = pose[2, 3] * 1000 - 10 - np.abs(pose[2, :3]) @ [40., 20., 8.]
            lowest = min(lowest, gap_mm)
            for i in np.flatnonzero(np.isnan(hits)):
                force, points, normals, _, counts, starts = views[i].get_contact_data(dt=sim.settings.dt)
                start, count = int(starts[0, 0]), int(counts[0, 0])
                if not count:
                    continue
                vertical = force[start:start+count, 0] * normals[start:start+count, 2]
                if vertical.max() > .2:
                    point = points[start + int(vertical.argmax())].cpu().numpy()
                    base = body_pose(objects[f"/World/Board{i}"])
                    hits[i] = np.linalg.solve(base, np.r_[point, 1.])[2] * 1000
        results = [relative_pose(i)[:3, 3] * 1000 for i in range(len(drops))]
        print("First upward contact heights (mm)", hits, flush=True)
        print("Settled tile centres relative to base (mm)", results, flush=True)
        print("Lowest clearance during controlled placement (mm)", lowest, flush=True)
        assert lowest >= -.1, lowest
        expected = np.array([10., 60., 60., 10.])
        start_mm = np.array([d[-1]*1000 - 8 for d in drops])
        step_mm = np.sqrt(2 * 9.81 * (start_mm - expected) * .001) * sim.settings.dt * 1000
        assert np.all(np.abs(hits - expected) <= step_mm + .25), hits
        np.testing.assert_allclose(results[0], [0., 0., 18.], atol=.35)
        np.testing.assert_allclose(results[2], [-21., 84., 68.], atol=.35)
        np.testing.assert_allclose(results[3], [0., 0., 18.], atol=.05)
    finally:
        sim.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        ctx = omni.usd.get_context()
        wood = tabletop(ctx)
        with TemporaryDirectory() as folder:
            rubber = tabletop(ctx, scene_config=wide_preset(folder), mode="random", seed=0,
                              room="maker_workshop", table="circular_table", finish="black_rubber")
            assert np.all(rubber < wood), (wood, rubber)
        gap(ctx)
