"""Lake Days. An original title slide for a family photo album, drawn at 1280 × 720."""

import numpy as np
from PIL import Image, ImageDraw

from code_assets_gen.printing import font


def lake_days():
    rng = np.random.default_rng(617)
    slide = Image.new("RGB", (1280, 720))
    d = ImageDraw.Draw(slide)
    navy, cream = "#102942", "#fff4d1"

    def gradient(top, bottom, a, b):
        a, b = (np.frombuffer(bytes.fromhex(c), dtype=np.uint8) for c in (a, b))
        for y, colour in enumerate(np.linspace(a, b, bottom-top), top):
            d.line((0, y, 1279, y), tuple(colour.astype(int)))

    def ridge(colour, *points):
        d.polygon([*points, (1280, 500), (0, 500)], colour)

    def fir(x, y, h, colour):
        d.line((x, y, x, y-.9*h), colour, max(1, round(.043*h)))
        for i in range(4):
            width = h*(.095+.036*i)
            z = y-(.67-.175*i)*h
            d.polygon(((x-width, z), (x, z-.335*h), (x+width, z), (x, z-.024*h)), colour)

    gradient(0, 455, "134579", "ffd489")
    d.ellipse((759, 48, 1073, 362), "#ffd462")
    # Wind-stretched clouds and a flight of swifts at the pass.
    for x, y, w in ((543, 185, 73), (1064, 151, 124), (1096, 118, 56), (683, 215, 128)):
        d.polygon(((x-w, y), (x-.36*w, y-6), (x, y-23), (x+.42*w, y-6), (x+w, y)), cream)
    for x, y, w in ((577, 105, 22), (629, 79, 14), (668, 116, 17), (690, 65, 9)):
        d.polygon(((x-w, y), (x-6, y+2), (x, y+6), (x+6, y+2), (x+w, y), (x, y+14)), navy)

    ridge("#836297", (0, 305), (251, 342), (401, 304), (513, 335), (694, 189),
          (816, 285), (957, 197), (1088, 287), (1192, 171), (1280, 255))
    ridge("#414b81", (0, 347), (412, 393), (630, 298), (688, 309), (835, 146),
          (890, 196), (931, 164), (1120, 320), (1280, 258))
    d.polygon(((635, 366), (835, 146), (823, 226), (775, 277), (787, 282), (748, 323)), "#da7285")
    d.polygon(((821, 251), (931, 164), (935, 219), (977, 268), (918, 242), (849, 296)), "#db7385")
    d.polygon(((728, 266), (835, 146), (900, 205), (931, 164), (1027, 243), (969, 224),
               (953, 227), (925, 195), (887, 245), (840, 183), (819, 230), (801, 218)), cream)
    d.polygon(((640, 235), (694, 189), (743, 229), (699, 211), (674, 233), (672, 220)), "#ffd0b3")
    ridge("#205881", (0, 317), (131, 309), (365, 346), (501, 400), (674, 360),
          (828, 296), (935, 349), (1042, 325), (1198, 213), (1280, 203))
    ridge("#14727b", (0, 404), (220, 328), (460, 430), (616, 403), (728, 421),
          (953, 363), (1037, 376), (1189, 326), (1280, 343))

    gradient(451, 720, "81d9c1", "12709b")
    for _ in range(160):
        x, y = rng.integers(0, 1280), rng.integers(452, 701)
        d.line((x, y, x+rng.integers(8, 86), y), rng.choice(["#7dd7ca", "#abe4ce", "#418db0"]), 2)
    for i in range(34):
        x = rng.normal(901, 28+1.6*i)
        y, w = 452+7*i, rng.integers(8, 96)
        d.line((x-w, y, x+w, y), "#ffde8a" if i % 2 == 0 else cream, int(rng.integers(2, 8)))
    for x in range(0, 585, 12):
        fir(x, 468, (590-x)*rng.uniform(.065, .29), "#123c59")
    d.polygon(((0, 430), (601, 460), (633, 471), (76, 481), (0, 530)), "#123c59")
    for x in range(979, 1280, 13):
        fir(x, 478, (x-964)*rng.uniform(.18, .82), "#17485a")
    d.polygon(((944, 480), (1085, 449), (1280, 408), (1280, 498)), "#17485a")
    # A little red boathouse with a gable and a timber jetty.
    d.rectangle((259, 419, 375, 463), "#e4472e")
    d.polygon(((254, 423), (294, 384), (336, 423)), "#fc7038")
    d.polygon(((294, 384), (356, 384), (386, 424), (332, 424)), navy)
    d.line([(248, 427), (294, 382), (336, 427)], cream, 7)
    for x in (283, 339, 361):
        d.rectangle((x, 433, x+10, 450), "#ffd989")
    d.line((251, 464, 438, 464), "#fbb671", 5)
    for x in range(270, 438, 25):
        d.line((x, 458, x, 474), navy, 4)
    # Two paddlers. Crosswise highlights break up the reflection below the canoe.
    d.ellipse((485, 596, 868, 612), "#19446b")
    for x in (614, 735):
        d.ellipse((x-15, 502, x+14, 531), navy)
        d.polygon(((x-23, 579), (x-18, 536), (x, 524), (x+19, 539), (x+27, 579)), navy)
        d.line([(x-8, 541), (x+22, 561), (x+38, 531)], navy, 10)
        d.line((x-8, 543, x-6, 570), "#ffb932", 15)
        d.pieslice((x-17, 498, x+15, 521), 180, 360, "#fb5f32")
        d.line((x-20, 510, x+23, 510), "#ffb137", 5)
    d.polygon(((466, 552), (530, 566), (773, 565), (861, 544), (822, 588),
               (781, 599), (539, 599), (497, 583)), "#e83c29")
    d.line([(465, 552), (530, 566), (773, 565), (862, 544)], "#ffe38e", 6)
    d.line((540, 592, 776, 592), "#a62834", 4)
    for x in (614, 735):
        d.line((x+36, 531, x-36, 619), navy, 6)
        d.line((x-15, 594, x-39, 625), "#f87931", 13)
    for x, h in ((6, 342), (66, 223), (143, 264), (211, 169), (1163, 139), (1215, 303), (1266, 215)):
        fir(x, 615, h, navy)
    d.polygon(((0, 522), (152, 544), (397, 663), (582, 720), (0, 720)), navy)
    d.polygon(((789, 720), (1106, 630), (1280, 512), (1280, 720)), navy)
    for word, x, y in (("LAKE", 58, 135), ("DAYS", 58, 247)):
        d.text((x+5, y+6), word, navy, font(137, True), anchor="ls")
        d.text((x, y), word, cream, font(137, True), anchor="ls")
    d.text((67, 286), "S U M M E R   A L B U M", navy, font(26, True), anchor="ls")
    return slide
