"""Ground-floor prize arcade. Cabinet fronts face into a continuous customer aisle."""

from code_assets_gen.objects.model import face, plate
from . import arcade_ceiling, arcade_games, arcade_neon, arcade_print
from .architecture import Window, shell, wall
from .geometry import Room
from .placement import ARCADE


REFERENCES = (
    "Original shop based on the supplied interior reference. Additional layout and construction references:",
    "https://www.sunshineplaza.com/what-s-on/new-stores-to-explore",
    "https://tomhe.myportfolio.com/million-life",
    "https://ss.ccs-kk.co.jp/pickup-works/c-pla/",
    "https://m.thepaper.cn/newsDetail_forward_26490536",
    "https://eparku.com/products/coin-operated-compact-claw-machine",
    "https://wik.pl/product/good-show-crane-machine",
    "Fixed background machines with dressed display bays, closed doors and static controls. "
    "Only the separate foreground machine can be played. Cabinet glass encloses the display-only prizes.",
    "Dimensions, light levels and finishes are estimates. Decorative prints are original.",
)


def panelling(g, start, stop):
    """Narrow satin wall panels with shadow joints, a scuff guard and a solid oak cap."""
    centre = (start+stop)/2
    width = stop-start
    count = round(width/173)
    g.box("Marine", -2, centre, 451, 4, width, 714)
    for i in range(count):
        y = start+(i+.5)*width/count
        g.box("Celadon", -10, y, 451, 12, width/count-3, 714, 1.4)
    g.box("Marine", -11, centre, 813, 22, width, 10, 2)
    g.box("white_oak", -17, centre, 833, 34, width, 30, 3)


def picture(g, name, art, width, height):
    """Linen mat and timber snap frame for a replaceable shop poster."""
    g.box("Marine", -9, 0, 0, 18, width+44, height+50, 2)
    g.box("Milk", -19, 0, 0, 2, width+16, height+22)
    g.decal(name, art, -20.2, 0, 0, width, height)
    for side in (-1, 1):
        g.box("white_oak", -23, side*(width/2+15), 0, 10, 14, height+50, 2)
        g.box("white_oak", -23, 0, side*(height/2+18), 10, width+16, 14, 2)


def wayfinding(room):
    """Cabinet displays and the powder-coated header above the capsule vendor."""
    left = room.group("SeatWall", 90, (0, 3050, 0))
    for start, stop in ((-3310, -1860), (-370, 520), (2460, 3310)):
        panelling(left, start, stop)
    right = room.group("CapsuleWall", -90, (0, -3050, 0))
    for start, stop in ((-3310, 260), (1615, 3310)):
        panelling(right, start, stop)
    back = room.group("ShopLining", origin=(3340, 0, 0))
    for start, stop in ((-3010, -676), (860, 1120), (1940, 3010)):
        panelling(back, start, stop)

    sign = right.local(-44, 994, 2058)
    for y in (-619, 619):
        sign.cyl("satin_metal", 22, y, 0, 26, 44, "x")
    sign.part("Marine", face(-36, 0, 0, 72, 1660, 328, 162, 6))
    sign.part("IceTube", face(-76, 0, 0, 8, 1620, 288, 142, 2))
    sign.part("Marine", face(-81, 0, 0, 2, 1590, 258, 128))
    sign.label("LemonLight", "CAPSULE TOYS", -82.2, -126, 0, 104)
    sign.cyl("IceTube", -84, 601, 0, 105, 4, "x", sides=40)
    for z, colour in ((-44, "Rose"), (44, "SeaGlass")):
        half = face(0, 0, 0, 5, 183, 183, 91) - face(0, 0, -2*z, 9, 194, 191, 5)
        sign.part(colour, half.rotate((31, 0, 0)).translate((-88.5, 601, 0)))
    room.accents["CapsuleHalo"] = (sign.local(2, 0, 0).origin, (248, 1430), (0, -90, -90),
                                   960, (.12, .84, 1.))
    picture(right.local(0, -162, 1542), "CapsulePoster", arcade_print.poster(), 578, 820)
    picture(back.local(0, 2490, 1385), "TurnCard", arcade_print.how_to(), 252, 358)
    picture(right.local(0, 2114, 1518), "FairPoster", arcade_print.fair(), 440, 623)
    picture(left.local(0, 1490, 1450), "RacePoster", arcade_print.game(1), 918, 688)
    arcade_neon.signs(room)


def structure(room):
    shell(room, 3340, 3050)
    wall(room, 0, 3340, 3050, skirting="Ink")
    wall(room, 90, 3050, 3340, skirting="Ink",
         windows=(Window(560, 3200, 2050, 2780, 4, frame="satin_metal"),))
    wall(room, -90, 3050, 3340, skirting="Ink",
         windows=(Window(-2430, 1440, 1430, 2610, 2, frame="satin_metal"),))
    wall(room, 180, 3340, 3050, skirting="Ink",
         windows=(Window(-850, 3520, 120, 2730, 4, frame="satin_metal"),),
         door=(1610, 1150, 2340, "Marine", "ENTRY"))
    arcade_ceiling.build(room)
    g = room.group("Banquette", 90, (-1490, 3050, 0))
    g.box("dark_timber", -258, 0, 171, 384, 1790, 342, 4)
    g.part("white_oak", plate(-292.5, 0, 365, 513, 1900, 46, 44, 5))
    g.part("white_oak", face(-18, 0, 608, 36, 1900, 586, 41, 6))
    for y in (-622, 0, 622):
        g.part("MarineVinyl", plate(-333, y, 431, 430, 610, 86, 32, 16))
        g.part("MarineVinyl", face(-78, y, 666, 84, 610, 380, 42, 13))
        g.box("Marine", -334, y, 410, 431, 542, 4, 1, contact=False)


def build():
    room = Room("arcade_hall", 3120, "lacquered_oak", "rose_plaster", fill_mount=(1760, 3120),
                default_table="robot_island", references=REFERENCES, placement=ARCADE)
    for name, pigment in {
        "Milk": (.94, .941, .895), "Marine": (.055, .235, .275), "Rose": (.94, .435, .488),
        "SeaGlass": (.267, .763, .73), "Ginger": (.985, .68, .195), "Ink": (.049, .073, .098),
        "Celadon": (.48, .79, .728), "Petal": (.99, .642, .691), "Shell": (.96, .758, .719),
        "Berry": (.29, .164, .21), "Lilac": (.53, .49, .848), "Lemon": (.961, .786, .428),
    }.items():
        room.colour(name, "appliance_paint", pigment)
    room.colour("MarineVinyl", "gray_rubber", (.068, .271, .291))
    room.colour("RoseSteel", "satin_steel", (.73, .507, .486))
    room.proxies.add("PlushContact")
    room.surfaces["PlushContact"] = "cotton_twill"
    room.surfaces["CaseGlass"] = "thin_window_glass"
    for name, pigment in {
        "Mochi": (.97, .91, .78), "BannerRose": (1., .31, .402), "BannerMint": (.28, .78, .85),
        "BannerGold": (1., .739, .212),
    }.items():
        room.colour(name, "cotton_twill", pigment)
    for name, tint, level in (
        ("Opal", (.98, .98, 1.), 1.16), ("MintLight", (.37, .97, .92), 1.26),
        ("RoseLight", (.98, .39, .42), 1.26), ("LemonLight", (1., .81, .53), 1.67),
        ("PinkTube", (1., .265, .559), 2.65), ("IceTube", (.286, .876, 1.), 2.65),
        ("GoldTube", (1., .78, .19), 2.74), ("LilacTube", (.694, .465, 1.), 2.25),
    ):
        room.colour(name, "white_plastic", tint, emission=tuple(c*level for c in tint))
    structure(room)
    wayfinding(room)
    # The open corner keeps a clear path between the cranes and the capsule vendors.
    for index, y in enumerate((-275, 475), start=2):
        arcade_games.prize_game(room, index, y)
    arcade_games.tokens(room)
    arcade_games.capsules(room)
    arcade_games.uprights(room)
    return room
