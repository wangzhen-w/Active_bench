"""Rebuild room finishes from local sources using scripts/usd_python.sh -m code_assets_gen.finishes.build."""

import argparse
from functools import partial

from . import building, household, timber
from .export import export


# Floor UVs span 4.5 m. Room joinery, table tops and wall plaster have dedicated UV scales.
RECIPES = {
    "appliance_paint": (household.appliance, 1., 0., "Satin paint over pressed sheet steel."),
    "white_oak": (timber.service_oak, 1., 0., "Oiled, edge-glued oak with handling wear and tool marks."),
    "ash": (partial(timber.fine_wood, "ash"), 1., 0., "Satin ash, thirteen glued strips per repeat."),
    "walnut": (partial(timber.fine_wood, "walnut"), 1., 0., "Oiled dark walnut with staggered grain."),
    "wood_strip_flooring": (timber.flooring, 2.25, 0., "Sealed oak flooring on a 133 mm module."),
    "wood_tiles_fineline": (timber.parquet, 2., 0., "Varnished finger-block parquet."),
    "lacquered_oak": (partial(timber.lacquered_oak, False), 4.5/1.792, 0., "Satin oak flooring, 112 mm strips."),
    "amber_oak": (partial(timber.lacquered_oak, True), 4.5/1.792, 0., "Amber stained oak, 112 mm strips."),
    "concrete": (building.slab, 4.5/2.6, 0., "Sealed concrete with saw cuts and aggregate."),
    "floor_paint": (building.floor_paint, 1., 0., "Weathered safety paint over concrete."),
    "terrazzo": (building.terrazzo, 2.25, 0., "Honed terrazzo with tile joints."),
    **{k: (partial(building.plaster, k), 1., 0., "Painted or exposed gypsum plaster.")
       for k in ("cool_paint", "plaster", "warm_plaster", "ivory_paint", "rose_plaster", "peach_plaster")},
    "shop_enamel": (partial(building.sheet_metal, False), 1., .02, "Scuffed industrial paint."),
    "zinc_sheet": (partial(building.sheet_metal, True), 1., .86, "Satin galvanised steel."),
    "corrugated_card": (building.corrugated_card, 1., 0., "Tintable fluted board with paper fibres."),
    "cotton_twill": (partial(building.cloth, False), 1., 0., "Tintable plain woven cloth."),
    "glazed_stoneware": (household.stoneware, 1., 0., "Hand-glazed ceramic with iron speckles."),
    "bread_crust": (household.crust, 1., 0., "Scored, lightly floured wheat crust."),
    "fruit_skin": (household.peel, 1., 0., "Tintable fruit skin with small pores."),
    "kilim": (household.runner, 1., 0., "Madder and indigo woven runner."),
    "terry_cotton": (partial(building.cloth, True), 1., 0., "Tintable loop-pile cloth."),
}


def build(names):
    for name in names:
        recipe, repeat, metallic, note = RECIPES[name]
        export(name, recipe(), note + " See code_assets_gen/finishes for recipes and scan credits.",
               repeat=repeat, metal=metallic)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="Material identifiers. Omit to rebuild every finish.")
    build(parser.parse_args().names or RECIPES)
