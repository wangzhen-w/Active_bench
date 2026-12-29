"""Rebuild the furnished room sets with scripts/usd_python.sh -m code_assets_gen.rooms.build."""

import argparse
from importlib import import_module

from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics

from env.paths import ASSETS
from code_assets_gen.lighting import radiance


SETS = {
    "maker_workshop": "workshop",
    "pantry_studio": "pantry",
    "inspection_lab": "lab",
    "arcade_hall": "arcade",
}
TABLES = ("rectangular_table", "circular_table", "semicircular_table", "annular_table", "robot_island")


def assemble(path, room):
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    stage.GetRootLayer().customLayerData = {"cameraSettings": {
        "Perspective": {"position": Gf.Vec3d(-1.83, -1.24, 1.54), "target": Gf.Vec3d(.35, 0, .88)},
        "boundCamera": "/OmniverseKit_Persp",
    }}
    stage.GetRootLayer().documentation = f"Editable source in code_assets_gen/rooms for {room.name}."
    if room.references:
        stage.GetRootLayer().documentation += "\n" + "\n".join(room.references)
    structure = stage.CreateClassPrim("/RoomStructure")
    structure.SetTypeName("Xform")
    structure.GetReferences().AddReference("./interior.usdc")
    structure.CreateAttribute("activeBench:worldAxes", Sdf.ValueTypeNames.Token).Set("x_forward_y_left_z_up")
    structure.CreateAttribute("activeBench:ceilingHeight", Sdf.ValueTypeNames.Double).Set(room.ceiling/1000)

    # Fixed room luminaires stay on the structure. The episode selects the suspended light and sky.
    UsdGeom.Scope.Define(stage, "/RoomStructure/Lights")
    x, z = room.fill_mount
    for side, offset in (("East", x), ("West", -x)):
        fixture = UsdGeom.Xform.Define(stage, "/RoomStructure/Lights/RoomFill" + side)
        fixture.GetPrim().GetReferences().AddReference(f"../../lighting/room_light/{room.name}.usda")
        fixture.AddTranslateOp().Set(room.placement.point(offset/1000, 0, z/1000))
        if room.placement.yaw:
            fixture.AddRotateZOp().Set(room.placement.yaw)
    for name, (x, y, z, width, length, intensity, kelvin) in room.luminaires.items():
        light = UsdLux.RectLight.Define(stage, "/RoomStructure/Lights/" + name)
        light.AddTranslateOp().Set(room.placement.point(x/1000, y/1000, z/1000))
        if room.placement.yaw:
            light.AddRotateZOp().Set(room.placement.yaw)
        light.CreateWidthAttr(width * .001)
        light.CreateHeightAttr(length * .001)
        radiance(light, intensity, kelvin)
    for name, (position, size, orientation, intensity, tint) in room.accents.items():
        light = UsdLux.RectLight.Define(stage, "/RoomStructure/Lights/" + name)
        light.AddTranslateOp().Set(room.placement.point(*(q/1000 for q in position)))
        x, y, z = orientation
        light.AddRotateXYZOp().Set(Gf.Vec3f(x, y, z+room.placement.yaw))
        light.CreateWidthAttr(size[0]*.001)
        light.CreateHeightAttr(size[1]*.001)
        light.CreateColorAttr(Gf.Vec3f(*tint))
        light.CreateNormalizeAttr(False)
        light.CreateIntensityAttr(intensity)
        light.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(False)
    stage.OverridePrim("/RoomStructure/Lights/Studio")
    mount = UsdGeom.Xform.Define(stage, "/RoomStructure/Lights/CeilingMount")
    mount.AddTranslateOp().Set(Gf.Vec3d(0, 0, 2.6))
    UsdGeom.Xform.Define(stage, "/RoomStructure/Lights/CeilingMount/Fixture")
    variants = structure.GetVariantSets().AddVariantSet("table")
    for table in TABLES:
        variants.AddVariant(table)
        variants.SetVariantSelection(table)
        with variants.GetVariantEditContext():
            desk = stage.OverridePrim("/RoomStructure/Table")
            desk.GetReferences().SetReferences([Sdf.Reference(f"../../table/{table}.usda")])
    variants.SetVariantSelection(room.default_table)

    # A standalone room also has usable light sources when opened in a USD viewer.
    root = "/" + "".join(part.title() for part in room.name.split("_"))
    world = UsdGeom.Xform.Define(stage, root).GetPrim()
    world.GetReferences().AddInternalReference("/RoomStructure")
    stage.SetDefaultPrim(world)
    sky = stage.OverridePrim(root + "/Lights/Studio")
    sky.GetReferences().AddReference(f"../../lighting/environment_light/{room.name}/overcast.usda")
    rig = stage.OverridePrim(root + "/Lights/CeilingMount/Fixture")
    rig.GetReferences().AddReference("../../lighting/ceiling_lamp/bench_key.usda")
    stage.GetRootLayer().Save()


def build(name):
    room = import_module(f".{SETS[name]}", __package__).build()
    folder = ASSETS / "room" / room.name
    folder.mkdir(parents=True, exist_ok=True)
    room.write(folder / "interior.usdc")
    assemble(folder / "room.usda", room)
    triangles = sum(len(faces) for group in room.meshes.values() for _, faces in group)
    print(f"{room.name}: {len(room.meshes)} static meshes, {triangles} triangles", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rooms", nargs="*", help="Room names. Omit to rebuild all rooms.")
    args = parser.parse_args()
    for name in args.rooms or SETS:
        build(name)
