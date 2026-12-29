"""Room-scale surfaces with separate albedo, tangent relief and gloss variation."""

import numpy as np

from .maps import Maps, gradients, noise, scan, scratches, standardized


def slab():
    """Trowelled concrete with a thin sealer, saw cuts, spills and aggregate."""
    size = 2048
    rng = np.random.default_rng(7824)
    base = scan("concrete_floor", size)
    plaster = scan("white_plaster_02", size)
    variation = base.colour-base.colour.mean((0, 1))
    fine = standardized(plaster.colour[:, :, 1])
    shifted = np.roll(fine, (71, 360), axis=(0, 1))
    blotches = np.minimum(0, shifted + 1.15)
    colour = np.array([.486, .454, .409], "float32") + .93*variation
    colour += (.012*fine + .038*blotches)[:, :, None]
    # One 3 mm joint per 2.6 m slab. Disturb its edges at the scale of the aggregate.
    along = np.arange(size, dtype="float32")
    gap = np.minimum(np.abs(along[:, None] - 490), np.abs(along - 1378))
    cut = np.clip(1.68-gap+.24*noise(rng, size, 1.1), 0, 1)
    colour *= 1 - .38*cut[:, :, None]
    # Local wear breaks the soft reflection of the clerestories. Use the same
    # exposed aggregate to modulate gloss and height at the scale of small pits.
    sheen = noise(rng, size, (19., 42.))
    rough = .432 + .047*standardized(base.roughness) + .025*fine + .032*sheen
    rough += .15*cut - .038*blotches
    slopes = .47*base.slopes + .16*plaster.slopes + gradients(-.38*cut+.14*blotches)
    return Maps(colour, rough.clip(.25, .83), slopes)


def floor_paint():
    """An abraded yellow lane marking. Exposed grey aggregate shows between paint islands."""
    size = 2048
    wear = scan("concrete_floor_painted", size)
    rng = np.random.default_rng(741)
    pigment = np.clip(.79 + .41*standardized(wear.colour[:, :, 0]) + .19*noise(rng, size, 3.), 0, 1)
    pigment *= (1 - .8*scratches(rng, size, 1200, 200))
    base = np.array([.481, .45, .397], "float32")
    colour = base + pigment[:, :, None] * np.array([.35, .153, -.19], "float32")
    rough = .55 + .37*(wear.roughness-.7)
    return Maps(colour, rough, .64*wear.slopes + gradients(.064*pigment))


def terrazzo():
    stone = scan("terrazzo_tiles", 2048)
    colour = np.array([.647, .626, .587], "float32") + .88*(stone.colour-stone.colour.mean((0, 1)))
    rough = .40 + .042*standardized(stone.roughness)
    return Maps(colour, rough.clip(.26, .6), 1.36*stone.slopes)


def plaster(name):
    pigment, contrast = {
        "cool_paint": ((.731, .728, .707), .84),
        "plaster": ((.674, .649, .597), 1.1),
        "warm_plaster": ((.824, .788, .727), .37),
        "ivory_paint": ((.869, .861, .825), .35),
        "rose_plaster": ((.963, .773, .751), .34),
        "peach_plaster": ((.981, .789, .723), .32),
    }[name]
    base = scan("painted_plaster_wall", 2048)
    grain = scan("white_plaster_02", 2048, quarter_turn=True)
    tint = base.colour - base.colour.mean((0, 1))
    stipple = standardized(grain.colour[:, :, 1])
    colour = np.array(pigment, "float32") + contrast*(.84*tint + .026*stipple[:, :, None])
    rough = .782 + .034*standardized(base.roughness) + .017*stipple
    return Maps(colour, rough.clip(.54, .95), contrast*(.47*base.slopes + .50*grain.slopes))


def sheet_metal(zinc):
    size = 1024
    rng = np.random.default_rng(574 if zinc else 178)
    sheet = scan("metal_plate_02", size)
    # Suppress the panel boundaries of the donor. The fabricated part supplies its own seams.
    grain = standardized(sheet.colour[:, :, 1])
    finish = standardized(sheet.roughness)
    scuffs = scratches(rng, size, 145 if zinc else 80, 160)
    swirls = noise(rng, size, (1., 31.))
    if zinc:
        tone = .806 + .031*grain + .023*swirls - .098*scuffs
        tint = (1., .991, .964)
        rough = .438 + .046*finish + .035*swirls + .11*scuffs
        slopes = .26*sheet.slopes + gradients(.028*swirls - .11*scuffs)
    else:
        # Nearly white, so the room can supply the actual powder-coat pigment in linear RGB.
        peel = noise(rng, size, .81)
        tone = .947 + .010*grain + .013*peel - .17*scuffs
        tint = (1., 1., 1.)
        rough = .413 + .05*finish + .018*peel + .15*scuffs
        slopes = .16*sheet.slopes + gradients(.020*peel - .085*scuffs)
    return Maps(tone[:, :, None] * np.array(tint, "float32"), rough.clip(.22, .73), slopes)


def corrugated_card():
    size = 1024
    rng = np.random.default_rng(701)
    pulp = noise(rng, size, .58)
    fibre = noise(rng, size, (.61, 3.1))
    stock = noise(rng, size, 18.)
    flute = np.sin(np.arange(size, dtype="float32") * (2*np.pi*98/size) + .39*stock)
    tint = .897 + .023*pulp + .018*fibre + .014*stock + .012*flute
    creases = scratches(rng, size, 29, 314)
    relief = .027*fibre + .019*pulp + .033*flute - .09*creases
    colour = (tint-.078*creases)[:, :, None] * np.array([1., .98, .967], "float32")
    return Maps(colour, .80 + .04*pulp + .017*stock, gradients(relief))


def cloth(terry):
    base = scan("terry_cloth" if terry else "rough_linen", 1024)
    # Dye comes from the individual drape, towel or cushion.
    luma = .897 + .062*standardized(base.colour[:, :, 1])
    return Maps(np.repeat(luma[:, :, None], 3, axis=2), base.roughness, base.slopes)
