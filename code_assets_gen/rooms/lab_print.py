"""Instrument readouts and inspection paperwork for the fixed lab equipment."""

from math import cos, pi, sin

from PIL import Image, ImageDraw

from code_assets_gen.printing import font


INK, NAVY, RULE = "#233746", "#215076", "#adbdc2"


def cad_display():
    """Static inspection program for the stepped aluminium standard on the platen."""
    image = Image.new("RGB", (1440, 810), "#334354")
    d = ImageDraw.Draw(image)
    d.rectangle((0, 0, 1439, 102), "#e2e5e7")
    d.rectangle((0, 0, 1439, 31), NAVY)
    d.text((14, 4), "Inspection   /   Reference block     •     Plan 07", "white", font(17, True))
    d.text((16, 37), "File        Edit        View        Geometry        Features        Measure        Report",
           INK, font(16))
    for i in range(29):
        x = 24+36*i
        c = [NAVY, "#6c8793", "#b36227", "#698974"][i % 4]
        if i % 3 == 0:
            d.ellipse((x-10, 69, x+10, 89), outline=c, width=3)
        elif i % 3 == 1:
            d.polygon(((x-9, 87), (x+12, 82), (x+10, 67), (x-6, 73)), c)
        else:
            d.line((x-10, 69, x+10, 69, x+10, 88, x-2, 88), c, 4)
    d.rectangle((0, 102, 298, 809), "#ced7dd")
    d.rectangle((0, 102, 298, 137), "#527187")
    d.text((12, 108), "Features", "white", font(17, True))
    tree = ("Alignment", "Base plane", "Edge 01", "Edge 02", "Reference frame",
            "Base profile", "Length", "Width", "Height", "Step profile", "Length",
            "Width", "Height", "Plane A", "Report")
    for i, text in enumerate(tree):
        x, y = 14 if i in (0, 5, 9, 14) else 48, 151+26*i
        if i == 10:
            d.rectangle((0, y-3, 296, y+21), "#a0bed6")
        d.rectangle((x, y+2, x+14, y+16), NAVY if x == 14 else "#5b8c8b")
        d.text((x+22, y), text, INK, font(16, x == 14))
    for i, (axis, value) in enumerate(zip("XYZ", ("0.000", "0.000", "58.000"))):
        y = 622+i*46
        d.text((21, y), axis, INK, font(24, True))
        d.rectangle((76, y-4, 272, y+32), "#f2f5f6")
        d.text((248, y), value, INK, font(22), anchor="ra")
    for i in range(19):
        d.line((324, 125+34*i, 1412, 125+34*i), "#3d4b5a")
    for i in range(33):
        d.line((324+34*i, 125, 324+34*i, 738), "#3d4b5a")

    def project(x, y, z):
        return (877+3.18*y-2.24*x, 490+.94*y+1.56*x-3.72*z)

    for w, h, bottom, top in ((132, 182, 0, 20), (75, 102, 20, 54)):
        lo, hi = [[project(x*w/2, y*h/2, z) for x, y in ((-1,-1), (1,-1), (1,1), (-1,1))]
                  for z in (bottom, top)]
        d.polygon([lo[1], lo[2], hi[2], hi[1]], "#6d859a", "#cce1ef", width=2)
        d.polygon([lo[2], lo[3], hi[3], hi[2]], "#526b86", "#cce1ef", width=2)
        d.polygon(hi, "#9cafc0", "#ebf4fa", width=2)
    for x, y in ((-25,-36), (-25,36), (25,36), (25,-36)):
        u, v = project(x, y, 54)
        d.ellipse((u-6, v-4, u+6, v+4), "#48d291", INK)
    for a, b, delta, value in (((66,-91,0), (66,91,0), (-38,60), "182.000"),
                                 ((66,91,0), (-66,91,0), (38,50), "132.000"),
                                 ((-37.5,-51,54), (-37.5,51,54), (36,-83), "102.000")):
        x1, y1 = project(*a)
        x2, y2 = project(*b)
        u, v = delta
        c = "#ffe392"
        d.line((x1, y1, x1+u, y1+v, x2+u, y2+v, x2, y2), c, 2)
        x, y = (x1+x2)/2+u, (y1+y2)/2+v
        d.rectangle((x-47, y-16, x+47, y+16), "#334354")
        d.text((x, y), value, c, font(18), anchor="mm")
    for pt, colour, label in (((369, 642), "#d5857f", "X"), ((456, 650), "#84ce82", "Y"),
                               ((409, 596), "#65b0ef", "Z")):
        d.line(((409, 681), pt), colour, 4)
        d.text((pt[0]-5, pt[1]-22), label, colour, font(16, True))
    d.rectangle((0, 775, 1439, 810), NAVY)
    d.text((14, 780), "Ready          |          CNC          |          Reference 07          |          mm",
           "white", font(18))
    return image


def inspection_sheet(index):
    image = Image.new("RGB", (536, 792), "#f6f5ed")
    d = ImageDraw.Draw(image)
    title = ("Ring gauge", "Temperature", "Optical scale", "Repeatability")[index]
    d.text((32, 67), "DIMENSIONAL METROLOGY     /    LAB 02", NAVY, font(17, True))
    d.rectangle((32, 99, 504, 145), NAVY)
    d.text((43, 106), title, "white", font(24, True))
    d.text((34, 164), f"INSPECTION RECORD     •     REF   M-2{index}4    /    01", INK, font(15))
    if index == 0:
        for r in (103, 99, 68):
            d.ellipse((246-r, 321-r, 246+r, 321+r), outline=INK, width=3)
        d.line((118, 321, 379, 321), RULE, 2)
        d.line((246, 188, 246, 452), RULE, 2)
        d.line((310, 294, 365, 238, 473, 238), INK, 2)
        d.text((376, 206), "Ø 80", NAVY, font(19, True))
    elif index == 2:
        for n in range(53):
            r = 14 if n % 5 else 26
            d.line((57+8*n, 260, 57+8*n, 260+r), INK, 3)
            d.line((57+8*n, 380, 57+8*n, 380-r), INK, 3)
        for j in range(11):
            d.text((57+40*j, 321), str(j), NAVY, font(16), anchor="mm")
        d.rectangle((51, 242, 481, 398), outline=INK, width=3)
    else:
        for j in range(7):
            d.line((54, 223+33*j, 487, 223+33*j), RULE, 1)
        for j in range(11):
            d.line((59+42*j, 220, 59+42*j, 424), RULE)
        d.line([(59+7*j, 324+21*cos(j*.61)+35*sin(j*.29+index)+16*sin(2.1*j)) for j in range(61)],
               NAVY, 4)
        for y in (239, 406):
            d.line((54, y, 487, y), "#b98061", 2)
    d.rectangle((32, 475, 504, 509), "#bfcdd6")
    d.text((41, 481), "Point              Reading              Limit              Status", INK, font(16, True))
    for j in range(6):
        y = 514 + 30*j
        d.line((32, y+25, 504, y+25), RULE)
        value = (80, 20, 10, 25)[index]+.0008*sin(pi*j*.6+index)
        d.text((44, y), f"   {j+1:02}                   {value:7.4f}               ±0.002              OK", INK, font(16))
    d.text((32, 728), "Instrument ID     /    QA-2   •   Record retained in laboratory", NAVY, font(13))
    return image


def climate_display():
    image = Image.new("RGB", (648, 210), "#152e3c")
    d = ImageDraw.Draw(image)
    for i, (heading, value) in enumerate((("TEMP     °C", "20.0"), ("RH       %", "45"))):
        x = 42+i*320
        d.text((x, 18), heading, "#a4c5d0", font(31))
        d.text((x, 62), value, "#c3f6dc", font(99))
    d.line((334, 24, 334, 180), "#638990", 3)
    return image
