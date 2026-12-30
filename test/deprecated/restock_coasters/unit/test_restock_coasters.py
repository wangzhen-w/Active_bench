import unittest
from importlib.util import find_spec

from tasks.definitions import restock_coasters
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose
from test.layouts.bank import seeds_for

USD = unittest.skipUnless(find_spec('pxr'), 'Run with bash scripts/usd_python.sh')


@USD
class ScoringTests(unittest.TestCase):
    def test_fill_to_line_in_different_orders_and_invalidate_broken_links(self):
        for seed in seeds_for("restock_coasters"):
            stock, required = restock_coasters.layout(seed)
            for spares in (restock_coasters.SPARES, restock_coasters.SPARES[::-1]):
                e = Episode("restock_coasters", seed)
                self.assertEqual(e.task.seed, seed)
                base = e.start["Holder"] @ e.task._deck
                support = "Holder"
                for k in restock_coasters.ORIGINAL[:stock]:
                    e.loads[k, support] = .105
                    support = k
                self.assertFalse(e.tick().success)
                for i, k in enumerate(spares[:required]):
                    e.hold(k)
                    e.bodies[k].set(base @ pose(z=10*(stock+i)))
                    e.loads[k, support] = .105
                    self.assertEqual(e.tick().metrics["supported_layers"], stock+i+1)
                    e.loads.clear()
                    support = k
                result = e.wait()
                self.assertTrue(result.success, result)
                self.assertAlmostEqual(result.metrics["target_mm"], 10*(stock+required))
                if required < len(spares):
                    extra = spares[required]
                    e.hold(extra)
                    e.bodies[extra].set(base @ pose(z=10*(stock+required)))
                    e.loads[extra, support] = .105
                    self.assertFalse(e.wait().success)
                else:
                    e.bodies[spares[0]].set(e.start[spares[0]])
                    state = e.tick()
                    self.assertFalse(state.success)
                    self.assertEqual(state.metrics["supported_layers"], stock)

    def test_overturned_or_offset_layers_do_not_contribute(self):
        limits = load_task("restock_coasters").config.success
        for top in (pose(z=10, tilt=90), pose(z=20), pose(z=10, x=5)):
            self.assertEqual(restock_coasters.layers({"A": pose(), "B": top}, limits), ("A",))
