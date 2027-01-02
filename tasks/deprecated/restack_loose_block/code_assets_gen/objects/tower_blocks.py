"""Free-standing beech tower. Tiny thickness differences change which blocks carry load."""

from .craft import BEECH, ESTIMATES, rgb
from .instrument_parts import Assembly
from .model import Model, box, plate, save_product

NOTES = [
    ESTIMATES,
    "Satin-finished 84 by 27.2 mm beech. The broad faces of a sanded block are 0.28 mm "
    "closer together. This leaves it clear of the layer above while its neighbours support that layer.",
    "Collision boxes follow the flat faces and omit the small eased edges.",
]


def piece(path, height, *, blue=False):
    m = Model(path, "Block")
    colour = "14679d" if blue else "e3b674"
    m.material("Beech", rgb(colour), .45, 0., 710, (.34, .16), .07)
    m.finish(["Beech"], tile_mm=109, pattern="wood", seed=542 if blue else 480)
    m.part("Stock", plate(0., 0., height/2., 84., 27.2, height, 1.55, .9), "Beech")
    m.collider("Timber", (0., 0., height/2.), (84., 27.2, height), "Beech")
    if blue:
        m.coating("Inlay", rgb("f3ebcd"), .47)
        for index, end in enumerate((-42.02, 42.02)):
            outer = box(0, 0, 0, .04, 7.8, 7.8) - box(0, 0, 0, .2, 5.2, 5.2)
            mark = outer + box(0, 0, 0, .04, 2.2, 2.2)
            m.detail(f"Diamond{index}", mark.rotate((45., 0., 0.)).translate((end, 0., 11.)), "Inlay")
    m.export(NOTES, [BEECH])


def build():
    piece("beech_stack_block", 22.)
    piece("blue_stack_block/Standard", 22., blue=True)
    piece("blue_stack_block/Sanded", 21.72, blue=True)
    assembly = Assembly("blue_stack_block", "Timber")
    sizes = assembly.root.GetVariantSets().AddVariantSet("Thickness")
    for kind in ("Sanded", "Standard"):
        sizes.AddVariant(kind)
        sizes.SetVariantSelection(kind)
        with sizes.GetVariantEditContext():
            assembly.body("Block", source=kind)
    save_product(assembly.stage, assembly.directory, NOTES, [BEECH], {"links": ["Block"]})


if __name__ == "__main__":
    build()
