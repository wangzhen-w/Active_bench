"""Build an open insulated picnic cooler and five independently movable contents."""

from .craft import ESTIMATES, disk, footpads, inlay, lathe, rubber, smooth_turns, wrap_grain
from .dispatch import ALUMINIUM, POLYMERS, SILICONE, trim
from .model import Model, box, plate, union

NOTES = [ESTIMATES, "Original picnic products. Each sealed package and its contents form one rigid load.",
         "Food and frozen gel use effective bulk densities. No fluid flow or temperature simulation."]


def cooler():
    m = Model("picnic_cooler", "Cooler")
    rubber(m)
    m.material("Navy", (.018, .09, .151), .48, 0, 950, (.44, .34))
    m.material("Porcelain", (.84, .846, .717), .42, 0, 950, (.43, .32))
    m.material("Reef", (.051, .312, .314), .47, 0, 950, (.47, .32))
    m.material("Foam", (.92, .92, .86), .86, 0, 42)
    m.finish(["Navy", "Porcelain", "Reef"], tile_mm=63)
    footpads(m, 83, 83, (26, 26, 2))
    # Nested food liner and outside shell, with closed-cell insulation below and around the tub.
    outside = plate(0, 0, 75, 204, 204, 146, 17, 1.2)
    inside = plate(0, 0, 78, 200, 200, 148, 15)
    liner = plate(0, 0, 82, 180, 180, 140, 5)
    hollow = plate(0, 0, 86, 176, 176, 144, 3)
    m.part("Shell", outside-inside, "Navy")
    m.part("Insulation", (inside-liner) ^ box(0, 0, 76, 210, 210, 144), "Foam")
    m.part("Liner", (liner-hollow) ^ box(0, 0, 80, 200, 200, 136), "Porcelain")
    m.part("Stripe", trim(0, 0, 149, 204, 204, 2, 17, 12), "Reef")
    m.part("Neck", trim(0, 0, 149, 180, 180, 2, 5, 2), "Porcelain")
    rim = plate(0, 0, 152, 204, 204, 4, 17, .8) - hollow
    m.part("Rim", rim, "Porcelain")
    # The four walls leave the entire floor open. No inserts or alignment keys.
    m.collider("Floor", (0, 0, 8), (204, 204, 12), "Porcelain")
    for sign, key in ((-1, "A"), (1, "B")):
        m.collider("End"+key, (sign*95, 0, 84), (14, 204, 140), "Porcelain")
        m.collider("Side"+key, (0, sign*95, 84), (176, 14, 140), "Porcelain")
        rail = plate(0, 0, 0, 102, 25, 11, 6, 1).rotate((0, 0, 90)).translate((sign*114.5, 0, 116))
        grip = rail - box(sign*106.5, 0, 116, 10, 73, 13)
        m.part("Handle"+key, grip, "Reef")
        m.collider("Grip"+key, (sign*119.5, 0, 116), (15, 102, 11), "Reef")
        for side, end in ((-1, "Inner"), (1, "Outer")):
            m.collider("Web"+key+end, (sign*107, side*43, 116), (10, 13, 11), "Reef")
        for i, h in enumerate((20, 29, 126)):
            bead = plate(0, 0, 0, 152, 2, 4, .8, .5).translate((0, sign*103, h))
            m.part(f"Bead{key}{i}", bead, "Reef")
    smooth_turns(m, "Shell", "Liner", "Stripe", "Rim", "HandleA", "HandleB")
    m.frame("Floor", (0, 0, 14))
    m.export(NOTES + ["Open 176 x 176 x 140 mm interior above a 14 mm floor. The lid is set aside.",
                      "The wall colliders use straight corners, omitting 3 mm inner fillets and exterior trim."],
             [POLYMERS, SILICONE])


def lunchbox():
    m = Model("picnic_bento", "Bento")
    m.material("Pistachio", (.405, .643, .207), .46, 0, 920, (.46, .36))
    m.material("Fern", (.041, .175, .077), .57, 0, 990, (.61, .44))
    m.material("Cream", (.894, .805, .594), .41, 0, 920, (.45, .34))
    m.material("Filling", (.65, .55, .32), .72, 0, 470)
    m.finish(["Pistachio", "Cream"], tile_mm=41)
    m.finish(["Fern"], tile_mm=24, pattern="ribbon")
    # Two stacked meal containers, each with a contrasting snap lid.
    for i, z in enumerate((0, 40)):
        tub = plate(0, 0, z+17, 130, 72, 34, 10, 1.3)
        food = plate(0, 0, z+18, 126, 68, 32, 8)
        if i == 0:
            tub -= box(0, 0, 0, 20, 78, 2.6)
        m.part(f"Tray{i}", tub-food, "Pistachio")
        m.part(f"Contents{i}", food, "Filling")
        lid = plate(0, 0, z+37, 132, 74, 6, 11, .65)
        recess = plate(0, 0, z+40, 121, 63, 3, 7)
        m.part(f"Lid{i}", lid-recess, "Cream")
        m.part(f"Seal{i}", trim(0, 0, z+38.85, 118, 60, .7, 6, 1.4), "Pistachio")
    band = box(0, 0, 80.65, 20, 77, 1.3) + box(0, 0, .65, 20, 77, 1.3)
    for sign in (-1, 1):
        band += box(0, sign*37.75, 40, 20, 1.5, 80)
    # The belt passes through a shallow tunnel under the base.
    m.part("Belt", band, "Fern")
    m.collider("Lunch", (0, 0, 40.65), (132, 77, 81.3), "Pistachio")
    smooth_turns(m, "Tray0", "Lid0", "Tray1", "Lid1", "Seal0", "Seal1")
    m.export(NOTES + ["Two filled sealed tubs. The collider spans the lids and fabric belt, omitting corner rounds."],
             [POLYMERS])


def drink():
    m = Model("picnic_drink", "Drink")
    m.material("Lemon", (.93, .505, .028), .38, .18, 2700, (.39, .31))
    m.material("Silver", (.57, .6, .65), .31, .91, 2700, (.39, .31))
    m.material("Juice", (.88, .33, .05), .31, 0, 960)
    m.finish(["Silver"], tile_mm=37, pattern="brushed")
    m.finish(["Lemon"], tile_mm=32, pattern="powder")
    body = lathe([(22, 0), (25, .2), (28, 5), (28, 91), (24, 98), (24, 99),
                  (0, 99), (0, 2), (18, 2)])
    fill = lathe([(22, .4), (24.7, .6), (27.8, 5.2), (27.8, 90.9), (23.8, 98), (0, 98), (0, 2.4), (18, 2.4)])
    coat, ends = (body-fill).split(box(0, 0, 48, 62, 62, 84))
    m.part("Beverage", fill, "Juice")
    m.part("Can", coat, "Lemon")
    m.part("Ends", ends, "Silver")
    m.part("Seam", disk(0, 0, 100, 24.6, 2)-disk(0, 0, 100, 23, 3), "Silver")
    tab = plate(0, 0, 99.7, 24, 12, 1.4, 5, .23)
    tab -= plate(-5.6, 0, 99.7, 9, 7, 2, 3) + disk(5, 0, 99.7, 2, 2)
    m.part("Tab", tab + disk(5, 0, 99.95, 1.8, 1.9), "Silver")
    m.convex_collider("Can", body+disk(0, 0, 100, 24.6, 2), "Lemon")
    wrap_grain(m, "Can", 28)
    smooth_turns(m, "Can", "Ends", "Tab", "Seam")
    m.export(NOTES + ["Filled 56 mm citrus soda can. The contact hull bridges the recessed pull tab and dished base."],
             [ALUMINIUM])


def bar():
    m = Model("picnic_bar", "Snack")
    m.material("Paprika", (.78, .02, .025), .37, .04, 940, (.50, .39))
    m.material("Gold", (.98, .64, .135), .42, 0, 940)
    m.material("Oats", (.424, .26, .102), .69, 0, 655)
    m.finish(["Paprika"], tile_mm=27.)
    core = plate(0, 0, 12, 86, 20, 24, 4, 2)
    inside = plate(0, 0, 12, 85, 19, 23, 3.6, 1.8)
    m.part("Bar", inside, "Oats")
    grains = [plate(0, 0, 24, 18, 3.4, 1, 1.55).rotate((0, 0, a)).translate((x, 0, 0))
              for x, a in ((-16, 37), (0, -37), (16, 37))]
    inlay(m, "Wrapper", core-inside, "Paprika", "Grain", union(grains), "Gold")
    crimps = []
    for sign in (-1, 1):
        lip = box(sign*46, 0, 12, 6, 15, .6)
        ribs = [box(sign*(44+i*1.15), 0, 12.43, .44, 14.5, .26) for i in range(5)]
        crimps.append(lip+union(ribs))
    m.part("Crimps", union(crimps), "Paprika")
    m.collider("Snack", (0, 0, 12), (86, 20, 24), "Paprika")
    smooth_turns(m, "Wrapper")
    m.export(NOTES + ["Single 86 mm oat bar. The contact box omits the two thin ends of the wrapper."], [POLYMERS])


def ice_pack():
    m = Model("picnic_ice", "IcePack")
    m.material("Frost", (.024, .352, .857), .46, 0, 940, (.62, .5))
    m.material("Snow", (.842, .967, .981), .46, 0, 940, (.62, .5))
    m.material("Gel", (.186, .46, .85), .57, 0, 860)
    m.finish(["Frost", "Snow"], tile_mm=31.)
    body = plate(0, 0, 59, 84, 20, 118, 5, 1.8)
    gel = plate(0, 0, 59, 81, 17, 115, 3.5, 1.4)
    m.part("Coolant", gel, "Gel")
    spoke = box(0, 13, 0, 3.8, 26, 1)
    for sign in (-1, 1):
        spoke += box(0, 0, 0, 3.2, 13, 1).rotate((0, 0, sign*43)).translate((-sign*4.4, 18, 0))
    flake = union(spoke.rotate((0, 0, 60*i)) for i in range(6))
    prints = union(flake.rotate((90, 0, 0)).translate((0, sign*10, 46)) for sign in (-1, 1))
    inlay(m, "Bottle", body-gel, "Frost", "Snowflake", prints, "Snow")
    cap = disk(28, 0, 120, 7.5, 4)
    m.part("Cap", cap, "Snow")
    m.collider("Block", (0, 0, 59), (84, 20, 118), "Frost")
    m.convex_collider("Cap", cap, "Snow")
    smooth_turns(m, "Bottle", "Cap")
    m.export(NOTES + ["Reusable frozen 84 x 20 x 118 mm ice pack with a sealed filler cap.",
                      "Gel is a trapped solid. The gripper bears on flat HDPE faces with a small bevel omitted."],
             [POLYMERS])


def build():
    cooler()
    lunchbox()
    drink()
    bar()
    ice_pack()


if __name__ == "__main__":
    build()
