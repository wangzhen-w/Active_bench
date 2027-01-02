"""Exercise the dispenser, dipstick and felt jaws with independent mechanical fixtures."""

import argparse
from math import pi

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.core.contact_sensors import Contacts
from tasks.definitions.top_up_oil import BED, CASE, PADS, PISTON, STICK, read_line
from tasks.registry import load_task
from test.physics.fixtures import check_mass, physics, ram, scene, slide


def world(prim):
    from pxr import UsdGeom

    return np.asarray(UsdGeom.XformCache().GetLocalToWorldTransform(prim)).T


def advance(sim, task, ticks=1):
    for _ in range(ticks):
        task.before_step()
        sim.step(render=False)
        result = task.evaluate()
    return result


def setup(ctx):
    stage = scene(ctx)
    task = load_task("top_up_oil")
    task.setup(stage, seed=3)
    return stage, task


def pump(ctx):
    """Two half strokes and four full strokes should fill this sample even with no reading."""
    stage, task = setup(ctx)
    start = (world(task._links[PISTON]) @ task._button)[:3, 3] + [0., 0., .012]
    finger = ram(stage, "Press", start, (.016, .016, .012))
    motor = slide(stage, finger, None, "Z", start, 7800., 45., 8.)
    with physics() as sim:
        task.settle(sim, 100)
        task.reset(sim)
        for key in (CASE, PISTON, STICK):
            asset = "oil_dipstick" if key == STICK else "compressor_pump/"+key.split("/")[-1]
            check_mass(task._body[key], asset, "default")
        read = Contacts(sim, "/World/"+PISTON, "/World/Press")
        seat = Contacts(sim, "/World/"+STICK, "/World/"+CASE)
        first = advance(sim, task, 180)
        assert first.metrics["dispensed_ml"] == 0. and first.metrics["seated"], first
        seat_load = float(seat.read(.01).support[0, 2])
        weight = task._body[STICK].data.default_mass.item()*9.81
        np.testing.assert_allclose(seat_load, weight, rtol=.12)
        gone = 0.
        for i, expected in enumerate([16., 16., 32., 32., 32., 32.]):
            force, travel = [], []
            for action in np.linspace(0., expected+6.8, 130):
                motor.Set(-action*.001)
                out = advance(sim, task)
                force.append(-float(read.read(.01).support[0, 2]))
                travel.append(out.metrics["stroke_mm"])
            peak = max(travel)
            assert abs(peak-expected) < 1., (peak, expected)
            assert max(force) > 1.4, max(force)
            down = advance(sim, task, 30)
            for action in np.linspace(expected+6.8, 0., 135):
                motor.Set(-action*.001)
                advance(sim, task)
            up = advance(sim, task, 160)
            last = up.metrics["dispensed_ml"]
            np.testing.assert_allclose(last-gone, peak*pi*20.**2*.001, atol=.65)
            np.testing.assert_allclose(last, down.metrics["dispensed_ml"], atol=.2)
            assert abs(up.metrics["stroke_mm"]) < .05, up
            assert up.success == (i == 5), up
            print(f"Press {i+1}  {peak:.2f} mm  {max(force):.2f} N  {last-gone:.2f} ml  "
                  f"level {up.metrics['level_mm']:.2f} mm", flush=True)
            gone = last
        assert up.metrics["front_ul"] == up.metrics["back_ul"] == 0.
        print(f"Original dipstick support {seat_load:.3f} N. Correct blind volume accepted.", flush=True)
        motor.Set(-.04)
        over = advance(sim, task, 120)
        assert over.failure == "overfilled" and not over.success, over
        motor.Set(0.)
        assert advance(sim, task, 280).failure == "overfilled"


def wipe(ctx):
    """Drive a tool carriage. Both felt pads open solely under contact with the blade."""
    from pxr import UsdGeom

    stage, task = setup(ctx)
    origin = world(task.objects[STICK])[:3, 3]
    slit = (world(task._links[BED]) @ task._slit)[:3, 3]
    x = ram(stage, "Rail", origin)
    y = ram(stage, "Carriage", origin)
    dx = slide(stage, x, None, "X", origin, 12000., 85., 12.)
    dy = slide(stage, y, x, "Y", (0., 0., 0.), 12000., 85., 12.)
    dz = slide(stage, UsdGeom.Xform(task.objects[STICK]), y, "Z", (0., 0., 0.), 5000., 38., 4.)
    with physics() as sim:
        task.settle(sim, 100)
        task.reset(sim)
        for key in (BED, *PADS):
            check_mass(task._body[key], "dipstick_wiper/"+key.split("/")[-1], "default")
        load = Contacts(sim, "/World/"+STICK, *("/World/"+k for k in PADS))
        jaws = [task._body[k] for k in PADS]
        tip = task._body[STICK]
        start = [body_pose(b)[0, 3] for b in jaws]
        contact = []
        opened = []

        def move(to, steps):
            position = np.array([a.Get() for a in (dx, dy, dz)])
            for target in np.linspace(position, to-origin, steps):
                for attr, value in zip((dx, dy, dz), target, strict=True):
                    attr.Set(float(value))
                advance(sim, task)
                contact.append(load.read(.01).support[:, 0])
                opened.append([body_pose(b)[0, 3]-s for b, s in zip(jaws, start, strict=True)])
            advance(sim, task, 45)
            np.testing.assert_allclose(body_pose(tip)[:3, 3], to, atol=.0005)

        high = np.array([*origin[:2], origin[2]+.11])
        # Enter slightly off-centre so the oil stain has to follow the contact.
        slit[1] += .007
        over = np.array([*slit[:2], high[2]])
        move(high, 250)
        old = read_line(task._marks[0])
        assert old > 40., old
        move(origin, 250)
        move(high, 250)
        assert read_line(task._marks[0]) == old
        move(over, 360)
        assert np.allclose(task._film.absorbed_ul, 0.)
        move(slit+[0., 0., .004], 300)
        load_n = np.mean(np.abs(contact[-30:]), axis=0)
        spread = np.mean(np.abs(opened[-30:]), axis=0)*1000.
        np.testing.assert_allclose(spread, 1.4, atol=.25)
        np.testing.assert_allclose(load_n, (spread+.4)*.130, atol=.06)
        move(over, 270)
        np.testing.assert_allclose(opened[-1], 0., atol=.0001)
        assert all(read_line(mesh) == 0. for mesh in task._marks)
        stains = [np.mean(task._film.stain(i, True)[:, :, 1]) for i in (0, 1)]
        np.testing.assert_allclose(stains, 7., atol=1.)
        move(high, 350)
        move(origin+[0., 0., .005], 250)
        move(high, 250)
        short = [read_line(m) for m in task._marks]
        np.testing.assert_allclose(short, 8., atol=1.)
        move(origin, 250)
        move(high, 250)
        fresh = [read_line(m) for m in task._marks]
        np.testing.assert_allclose(fresh, 13., atol=1.)
        print(f"Wiper opening {spread.round(2)} mm each side, forces {load_n.round(3)} N. "
              f"Stains at {np.round(stains, 1)} mm. Splash {old:.0f} mm, "
              f"shallow dip {short} mm, seated {fresh} mm.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        ctx = omni.usd.get_context()
        wipe(ctx)
        pump(ctx)
