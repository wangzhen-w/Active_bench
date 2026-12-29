"""Original reverse-printed headers and attract screens for the fixed arcade cabinets."""

from math import cos, pi, sin

from PIL import Image, ImageDraw

from code_assets_gen.printing import font


TITLES = ("ORBIT RUN", "PIER RACE")


def poster():
    """An illustrated capsule series for the vending area, independent of the playable prizes."""
    image = Image.new("RGB", (1156, 1640), "#fae7c6")
    d = ImageDraw.Draw(image)
    ink, teal, blush = "#234d56", "#56bdb2", "#f79588"
    white, gold = "#fff9ee", "#ffbd4e"
    d.rounded_rectangle((95, 62, 1061, 375), 155, white)
    d.text((578, 156), "CAPSULE", ink, font(126, True), anchor="mm")
    d.text((578, 290), "PALS", "#bf494c", font(146, True), anchor="mm")
    # A dormouse peeking out of a two-piece shell. Thick contours survive
    # the downsampling from A1 to just a few dozen pixels across the room.
    d.ellipse((105, 404, 1051, 1350), teal)
    d.ellipse((245, 1211, 912, 1288), "#388985")
    d.ellipse((267, 775, 889, 966), ink)
    for side in (-1, 1):
        x = 578+155*side
        d.ellipse((x-84, 550, x+84, 724), white, ink, 12)
        d.ellipse((x-52, 589, x+52, 694), blush)
    d.ellipse((338, 603, 818, 1032), white, ink, 12)
    for side in (-1, 1):
        x = 578+97*side
        d.ellipse((x-19, 736, x+19, 797), ink)
        d.ellipse((x-11, 748, x-2, 757), white)
        d.ellipse((x+side*60-36, 799, x+side*60+37, 835), blush)
        d.arc((528+25*side, 768, 628+25*side, 841), 60, 120, ink, 8)
    d.ellipse((552, 782, 604, 812), ink)
    d.chord((262, 606, 894, 1238), 0, 180, blush, ink, 13)
    d.rounded_rectangle((246, 899, 910, 945), 23, "#ffc9ae", ink, 9)
    d.arc((316, 712, 850, 1186), 135, 159, white, 23)
    for x, y, r in ((203, 581, 62), (970, 728, 58), (966, 525, 31), (130, 1168, 30)):
        d.polygon([(x+r*a, y+r*b) for a, b in (
            (1, 0), (.26, .26), (0, 1), (-.26, .26), (-1, 0), (-.26, -.26), (0, -1), (.26, -.26))],
                  gold)
    d.text((578, 1442), "COLLECT ALL SIX", ink, font(74, True), anchor="mm")
    for i, tone in enumerate((teal, gold, blush, "#a590be", "#72a5dc", "#ed9760")):
        x = 276+i*121
        bounds = (x-38, 1503, x+38, 1579)
        d.ellipse(bounds, white, ink, 4)
        d.chord(bounds, 0, 180, tone, ink, 4)
    return image


def header(index):
    image = Image.new("RGB", (1300, 296), "#fff8e8")
    d = ImageDraw.Draw(image)
    ink, shade = ("#af3e67", "#ffd4d9") if index < 2 else ("#277575", "#c3ede9")
    for side in (0, 1300):
        for y in range(0, 340, 42):
            d.ellipse((side-95, y-57, side+95, y+57), shade)
    for x, y, r in ((161, 79, 31), (215, 181, 21), (1083, 93, 22), (1144, 181, 34)):
        d.polygon([(x+(r if i%2 == 0 else r*.42)*cos(i*pi/4),
                    y+(r if i%2 == 0 else r*.42)*sin(i*pi/4)) for i in range(8)], "#faba58")
    title = ("STAR DROP", "LUCKY CLAW", "PRIZE CATCH", "PRIZE CATCH")[index]
    d.text((650, 129), title, ink, font(107, True), anchor="mm")
    d.rounded_rectangle((498, 216, 802, 270), 28, ink)
    d.text((650, 242), f"B    /    0{index+1}", "white", font(35, True), anchor="mm")
    return image


def fair():
    """Original lithograph of a midway at dusk, for the small frame behind the counter."""
    image = Image.new("RGB", (880, 1246), "#302242")
    d = ImageDraw.Draw(image)
    cream, pink, blue, gold = "#ffe7a7", "#ef7184", "#527da6", "#ffb954"
    for size, tone in ((22, pink), (35, cream)):
        d.rounded_rectangle((size, size, 880-size, 1246-size), 30, outline=tone, width=5)
    for i in range(118):
        x, y = 72+61*i**2 % 736, 53+107*i % 1104
        d.ellipse((x-4, y-4, x+4, y+4), cream)
    d.ellipse((149, 333, 731, 915), "#5d446a", gold, 10)
    for j in range(16):
        theta = pi*j/8
        x, y = 440+291*cos(theta), 624+291*sin(theta)
        d.line((440, 624, x, y), cream, 6)
        d.rounded_rectangle((x-29, y-9, x+29, y+39), 12, pink if j % 2 else blue, cream, 4)
    d.ellipse((387, 571, 493, 677), pink, cream, 5)
    for x in (120, 312, 505, 693):
        d.polygon(((x-98, 904), (x+38, 749), (x+166, 904)), pink)
        d.polygon(((x+4, 904), (x+38, 749), (x+64, 904)), cream)
    for title, y, size, tone in (("ARCADE", 170, 151, pink), ("NIGHTS", 286, 76, cream),
                                 ("PLAY & WIN", 1031, 117, gold), ("FRIDAY   6 PM", 1148, 57, cream)):
        d.text((440, y+4), title, "#993450", font(size, True), anchor="mm", stroke_width=8)
        d.text((440, y), title, tone, font(size, True), anchor="mm")
    return image


def insert(index):
    """Tone-on-tone space and confectionery patterns, printed on the interior panel."""
    base = ("#b5bedf", "#edb9b5", "#8ad8d6", "#efb6cd")[index]
    image = Image.new("RGB", (965, 1293), base)
    d = ImageDraw.Draw(image)
    ink = "#f9efe5"
    for row in range(7):
        for col in range(5):
            x = 58+col*213+95*(row % 2)
            y = 89+193*row+39*(col % 2)
            n = (col+row+index) % 3
            if n == 0:
                d.ellipse((x-41, y-41, x+41, y+41), outline=ink, width=4)
                d.arc((x-66, y-19, x+66, y+19), -32, 212, ink, 5)
            elif n == 1:
                d.rounded_rectangle((x-35, y-52, x+35, y+36), 22, outline=ink, width=4)
                d.rounded_rectangle((x-7, y+34, x+7, y+64), 5, outline=ink, width=4)
                d.line((x-20, y-16, x+20, y-16), ink, 4)
            else:
                points = [(x+(53 if i%2 == 0 else 24)*sin(i*pi/5),
                           y-(53 if i%2 == 0 else 24)*cos(i*pi/5)) for i in range(11)]
                d.line(points, ink, 5, joint="curve")
            d.ellipse((x+70, y+66, x+87, y+83), ink)
    return image


def coin_card(index):
    image = Image.new("RGB", (224, 325), "#fff6d7")
    d = ImageDraw.Draw(image)
    ink = "#255360"
    d.rectangle((0, 0, 224, 63), ink)
    d.text((112, 33), "PLAY", "white", font(45, True), anchor="mm")
    d.ellipse((44, 80, 180, 216), "#f4bd45", "#c17943", 6)
    d.text((112, 149), str(1+index%2), ink, font(94, True), anchor="mm")
    d.text((112, 252), "TOKEN" if index%2 == 0 else "TOKENS", ink, font(39, True), anchor="mm")
    d.polygon(((19, 299), (48, 281), (48, 292), (201, 292), (201, 306), (48, 306), (48, 317)), ink)
    return image


def how_to():
    """An unbranded, three-step instruction sheet at the end of the vending bank."""
    image = Image.new("RGB", (630, 895), "#fff9ee")
    d = ImageDraw.Draw(image)
    ink = "#265864"
    d.rectangle((0, 0, 630, 150), ink)
    d.text((315, 75), "HOW TO PLAY", "#fff9ee", font(68, True), anchor="mm")
    for i, (title, note, tone) in enumerate((("Insert", "your token", "#f3cf68"),
                                             ("Turn", "the handle", "#91d3c8"),
                                             ("Collect", "your toy", "#f3a497"))):
        y = 270+236*i
        d.rounded_rectangle((20, y-103, 610, y+103), 27, tone)
        d.ellipse((46, y-74, 194, y+74), "#fff9ee")
        d.text((120, y), str(i+1), ink, font(97, True), anchor="mm")
        d.text((238, y-34), title, ink, font(74, True), anchor="lm")
        d.text((238, y+40), note, ink, font(45), anchor="lm")
    return image


def pricing():
    image = Image.new("RGB", (960, 540), "#e8e6da")
    d = ImageDraw.Draw(image)
    navy = "#19455a"
    d.rectangle((0, 0, 960, 109), navy)
    d.text((52, 53), "How many tokens?", "white", font(45, True), anchor="lm")
    for i, n in enumerate((10, 20, 50)):
        x = 193+287*i
        d.rounded_rectangle((x-129, 151, x+129, 426), 22, "white")
        d.ellipse((x-78, 185, x+78, 341), "#ffc14e", "#d68b21", 7)
        d.text((x, 263), str(n), "#965627", font(69, True), anchor="mm")
        d.text((x, 372), "tokens", navy, font(33), anchor="mm")
    d.text((480, 485), "Tap to select", navy, font(35, True), anchor="mm")
    return image


def game(index):
    """Attract mode of two original games on a 4:3 LCD."""
    image = Image.new("RGB", (800, 600), "#142238")
    d = ImageDraw.Draw(image)
    colour = ("#87ece8", "#ffb79e")[index]
    if index == 0:
        for i in range(68):
            x, y = 31*i**2 % 800, 97*i % 520
            r = 1+i%3
            d.ellipse((x-r, y-r, x+r, y+r), "#aecef1")
        d.ellipse((295, 129, 525, 359), "#ba87de")
        d.arc((201, 174, 614, 317), 0, 180, "#fcb479", 19)
        for i in range(17):
            x = 24+47*i
            d.line((x, 496, 398+(x-398)*.27, 380), "#24707a", 3)
        for y in (380, 391, 406, 428, 457, 496):
            d.line((0, y, 799, y), "#24707a", 3)
    else:
        d.ellipse((308, 132, 492, 313), "#ffab72")
        for i in range(24):
            x = 33*i
            top = 164+(i*81+i**2*311) % 96
            d.rectangle((x, top, x+36, 355), "#313452")
            for y in range(top+11, 281, 16):
                d.rectangle((x+6, y, x+12, y+5), "#ffa876")
        d.rectangle((0, 308, 799, 524), "#2a767c")
        for i in range(40):
            x, y = 31*i**2 % 800, 308+109*i%216
            d.rectangle((x, y, x+53, y+4), "#53a99f")
        d.polygon([(52, 432), (206, 432), (272, 384), (644, 384), (722, 351),
                   (625, 446), (149, 446)], "#e46b53")
        d.polygon([(287, 379), (351, 330), (412, 330), (472, 379)], "#d5efef")
    for y, ink in ((84, "#25304c"), (73, colour)):
        d.text((400, y), TITLES[index], ink, font(88, True), anchor="mm", stroke_width=2)
    d.text((400, 553), "INSERT COIN", "#ffebba", font(41, True), anchor="mm")
    return image
