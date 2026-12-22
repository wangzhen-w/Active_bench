"""Seat a real wedge under a raised pad, including the wrong diagonal."""

import argparse
from unittest.mock import patch

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.core.transfer_task import arrange
from tasks.definitions.steady_monitor_riser import FEET, desk_pose, layout, placement
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import check_mass, physics, ram, scene, slide


def trial(ctx, seed, *, wrong):
    stage = scene(ctx)
    task = load_task("steady_monitor_riser")
    task.setup(stage, seed=seed)
    variant, _ = layout(seed)
    foot = FEET.index(variant[:-1])
    raised = 3-foot if wrong else foot
    # Approach front feet from the front and rear feet from the side, just
    # as in the full task. Leave a 28 mm gap between toe and pad centre.
    back = raised >= 2
    sign = 1 if raised % 2 == 0 else -1
    axis = np.array([0., -sign, 0.]) if back else np.array([1., 0., 0.])
    dx, dy, *_ = placement(seed)
    spec = task.config.objects["Wedge"]
    initial = task.config.objects["Riser"].position
    centres = initial[:2] + (task._centres[:, :2] + [dx, dy])*.001
    origin = centres[raised] - axis[:2]*.129
    arrange(task.objects["Wedge"], spec, dx_mm=(origin[0]-spec.position[0])*1000,
            dy_mm=(origin[1]-spec.position[1])*1000, yaw_deg=-sign*90 if back else 0)
    start = (*map(float, origin-.018*axis[:2]), .777)
    size = (.022, .008, .016) if back else (.008, .022, .016)
    finger = ram(stage, "Finger", start, size)
    target = slide(stage, finger, None, "Y" if back else "X", start, 10000., 34., 10.)
    contacts = ["/World/Finger"]
    if back:
        # Counter the display's weight by pressing the opposite front
        # corner. This opens the rear gap without pinning any shelf body.
        above = (*map(float, centres[3-raised]), .905)
        hold = ram(stage, "Hold", above, (.014, .014, .012))
        press = slide(stage, hold, None, "Z", above, 4000., 25., 13.)
        contacts.append("/World/Hold")
    with physics() as sim:
        for _ in range(400):
            sim.step(render=False)
        links = (contacts, [(i, i) for i in range(len(contacts))])
        with patch("tasks.core.contact_sensors.robot_links", return_value=links):
            task.reset(sim)
        bodies = sim.scene.rigid_objects
        check_mass(bodies["/World/Riser"], "monitor_riser/adjustable", variant)
        # The steel sphere is tessellated for mass integration. Its analytic
        # collider has radius 4 mm. Check against the exact solid sphere.
        bead = bodies["/World/Ball"].data.default_mass.item()
        np.testing.assert_allclose(bead, 4*np.pi*.004**3*7850/3, rtol=.007)
        initial_state = task.evaluate()
        assert not initial_state.success
        assert (initial_state.metrics["ball_mm"] > 6.) == (foot >= 2)
        if back:
            # 20 mm of free travel, the opposite foot's actual deficit,
            # then 2.5 mm of spring compression to keep it seated.
            depth = .0225 + task._centres[3-raised, 2]*.001
            for z in np.r_[np.linspace(0., -depth, 310), np.full(220, -depth)]:
                press.Set(float(z))
                sim.step(render=False)
                assert not task.evaluate().success
        shelf = desk_pose(body_pose(bodies["/World/Riser"]))
        rim = task._pads(shelf)[raised]
        # 2 mm pusher clearance, then slightly compress the physical contacts.
        travel = np.min((rim[:, :2]-origin*1000) @ axis[:2] - 101 + 5*(rim[:, 2]-1)) + 2.45
        stroke = np.r_[np.linspace(0., travel, 390), np.full(110, travel),
                       np.linspace(travel, travel-14., 110)]
        ever = False

        def advance():
            sim.step(render=False)
            result = task.evaluate()
            assert result.failure is None
            return result

        for p in stroke:
            target.Set(float(p*.001)*(-sign if back else 1))
            ever |= advance().success
        if back:
            for z in np.linspace(-depth, 0., 221):
                press.Set(float(z))
                ever |= advance().success
        for _ in range(624):
            state = advance()
            ever |= state.success
        m = state.metrics
        print("Seed", seed, "foot", variant, "shim under", FEET[raised], m, flush=True)
        assert m["play_mm"] < task.config.success.play_mm
        assert m["wedge_under_foot"] and m["wedge_loaded"]
        assert m["released"] and m["monitor_supported"]
        assert (m["shelf_tilt_deg"] > 1.) == wrong
        assert (m["ball_mm"] > 6.) == wrong
        assert state.success == ever == (not wrong)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-layouts", action="store_true", help="Check both placements in every registered layout")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        seen = set()
        for seed in seeds_for("steady_monitor_riser"):
            variant, _ = layout(seed)
            if not args.all_layouts and variant in seen:
                continue
            seen.add(variant)
            for wrong in (False, True):
                trial(context, seed, wrong=wrong)
        assert seen == {foot+gap for foot in FEET for gap in ("5", "8")}
