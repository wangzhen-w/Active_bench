"""Three spring-return channel buttons and a hooded service display."""

from itertools import product
from math import cos, pi, sin, tan

from pxr import Gf, Sdf, UsdShade

from .craft import smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, footplate, front, label, link, prism
from .model import box, plate, union

FOLDER = "service_console"
BUTTON_X = (-56, 0, 56)
BUTTON_Y = 13
DECK = 70
DISPLAY_NITS = 150.  # Nominal indoor LED luminance, an engineering estimate.
REFERENCES = [
    "https://shop.se.com/pro/us/en/product/push-button-harmony-xb5-plastic-flush-black-22mm-spring-return-unmarked-1no/",
    "https://eshop.se.com/sg/double-headed-push-button-harmony-xb5-plastic-22mm-1-green-flush-marked-i-1-red-projecting-marked-o-1no-1nc-xb5al73415.html",
]


def display(m):
    # Isaac Sim 5.1 kit/mdl/rtx/UsdPreviewSurface.mdl uses an emissiveScale of
    # 1133.6. Its diffuse EDF cancels the shader's pi factor. Normalize linear
    # amber by Rec.709 luminance. Only the flush CH and numeral inlays emit.
    amber = Gf.Vec3f(1., .38, .025)
    luminance = Gf.Dot(amber, Gf.Vec3f(.2126, .7152, .0722))
    led = UsdShade.Shader.Get(m.looks, "/Looks/Ochre/Surface")
    led.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(
        amber * (DISPLAY_NITS / (1133.6 * luminance)))

    screen = front(plate(0, 0, 0, 78, 37, 2, 3), 0, -57, 40)
    bezel = plate(0, 0, 0, 84, 43, 2.5, 5) - plate(0, 0, 0, 78, 37, 5, 3)
    m.part("ScreenTrim", front(bezel, 0, -57.25, 40), "Alloy")
    m.collider("Screen", (0, -57.25, 40), (84, 2.5, 43), "Ink")
    channel = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("channel")
    for n in (1, 2, 3):
        channel.AddVariant(str(n))
        channel.SetVariantSelection(str(n))
        with channel.GetVariantEditContext():
            glyphs = front(label("CH", 12, .2), -18, -57.8, 40) + front(label(n, 25, .2), 17, -57.8, 40)
            m.part("Display", screen-glyphs, "Ink")
            m.part("Code", glyphs, "Ochre")
    # Recessed display, open only along local -Y.
    for key, z in (("Upper", 63), ("Lower", 17)):
        prism(m, key + "Lip", (0, -64, z), (91, 16, 3), "Charcoal", 1.2, .2)
    for i, side in enumerate((-1, 1)):
        prism(m, f"Cheek{i}", (44*side, -64, 40), (3, 16, 43), "Charcoal", .8, .15)


def bezel(m, i, x):
    ring = disk(x, BUTTON_Y, DECK+2.25, 18, 4.5) - disk(x, BUTTON_Y, DECK+2.25, 14.7, 6)
    m.part(f"Bezel{i}", ring, "Ink")
    # Sector boxes leave an open bore throughout the full 4.3 mm stroke.
    for j in range(16):
        phase = j*pi/8
        m.collider(f"Bezel{i}_{j}", (x+16.35*cos(phase), BUTTON_Y+16.35*sin(phase), DECK+2.25),
                   (3.3, 36*tan(pi/16), 4.5), "Ink", angles=(0, 0, j*22.5))
    # Enclosed switch housing and plunger guide, spring represented in the joint.
    cartridge = disk(x, BUTTON_Y, 47, 11, 39) - disk(x, BUTTON_Y, 56, 7.8, 31)
    m.part(f"Cartridge{i}", cartridge, "Ink")


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Alloy", "Slate", "Ivory", "Amber", "Ochre", "Steel", "Rubber", "Ink"))
    footplate(m, 210, 132, 13, "Charcoal")
    shell = plate(0, 0, 39.75, 196, 112, 53.5, 9, .7) - plate(0, 0, 39.75, 190, 106, 56, 6)
    m.part("Case", shell, "Slate")
    for i, s in enumerate((-1, 1)):
        m.collider(f"LongWall{i}", (0, 54.5*s, 39.75), (190, 3, 53.5), "Slate")
        m.collider(f"ShortWall{i}", (96.5*s, 0, 39.75), (3, 102, 53.5), "Slate")

    sheet = plate(0, 0, 68.25, 196, 112, 3.5, 9, .65)
    m.part("DeckPlate", sheet-union(disk(x, BUTTON_Y, 68, 7.8, 6) for x in BUTTON_X), "Alloy")
    # Split the plate round the plunger openings. Remaining internal faces are inaccessible.
    m.collider("FrontDeck", (0, -25.5, 68.25), (192, 61, 3.5), "Alloy")
    m.collider("RearDeck", (0, 38.5, 68.25), (192, 35, 3.5), "Alloy")
    for i, (x, w) in enumerate(((-81, 34), (-28, 40), (28, 40), (81, 34))):
        m.collider(f"Web{i}", (x, 13, 68.25), (w, 16, 3.5), "Alloy")
    for i, x in enumerate(BUTTON_X):
        bezel(m, i, x)
    bolts(m, "Screws", [(x, y, 70) for x, y in product((-87, 87), (-45, 45))])
    m.part("Legend", label("CHANNEL RESET", 7).translate((0, -28, 70)), "Ink")
    m.part("Trim", union(box(x, -28, 70.04, 30, 1.2, .08) for x in (-62, 62)), "Amber")
    display(m)
    smooth_turns(m, "Case", "DeckPlate", "ScreenTrim")
    m.export(NOTES + [f"The hood is open on one side. Amber LED glyphs target {DISPLAY_NITS:g} cd/m² in Isaac Sim RTX.",
                      "The three equal-density inserts differ in the numeral. Parts list describes channel 3.",
                      "Mounting plate and bezels have clearance for each stem and moving cap."], REFERENCES + STOCK)


def button(i):
    m = link(FOLDER, f"Key{i}", ("Ivory", "Ink", "Steel", "Amber"))
    # At full travel the cap clears the deck by 0.5 mm and still projects above the bezel.
    stem = disk(0, 0, -8.6, 7.2, 26.8)
    m.part("Stem", stem, "Steel")
    m.convex_collider("Stem", stem, "Steel")
    base = disk(0, 0, 6.4, 14, 3.2)
    band = disk(0, 0, 8.6, 14, 1.2)
    face = disk(0, 0, 10.1, 13.8, 1.8)
    number = label(i, 15, .25).translate((0, 0, 10.75))
    m.part("Cap", base, "Ivory")
    m.part("Band", band, "Amber")
    m.part("Face", face-number, "Ivory")
    m.part("Number", number, "Ink")
    m.convex_collider("Cap", disk(0, 0, 7.9, 14, 6.2), "Ivory")
    smooth_turns(m, "Stem", "Cap", "Band", "Face")
    m.export(NOTES + ["28 mm cap for a nominal 22 mm switch cartridge, marked for one service channel."],
             REFERENCES + STOCK)


def build():
    frame()
    for i in range(1, 4):
        button(i)
    assy = Assembly(FOLDER, "Console")
    base = assy.body("Frame")
    for i, x in enumerate(BUTTON_X, 1):
        seat = (x, BUTTON_Y, DECK)
        key = assy.body(f"Key{i}", seat)
        assy.bearing(f"Return{i}", base, key, "Z", seat, (-4.3, 0), stiffness=1300, damping=6., target=.6)
    assy.save([
        "Desktop channel reset box. Nominal 22 mm class spring-return switches, enlarged 28 mm caps.",
        "Reference family informs 4.3 mm travel, 2.6 mm actuation and approx. 3.8 N operating force.",
        "Spring 1300 N/m, preload 0.6 mm, damping 6 N s/m. Only mechanical actuation is scored.",
        "The amber LED channel readout stays fixed. No electrical circuit or thermal model is simulated.",
    ], REFERENCES)


if __name__ == "__main__":
    build()
