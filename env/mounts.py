"""Resolve layout mount frames and reconfigure their authored USD properties."""

from contextlib import contextmanager
from pathlib import Path

CAMERA_ASSETS = Path(__file__).resolve().parents[1] / "assets" / "camera"


def camera_mount_names(world):
    prefix = "activeBench:cameraMount:"
    return [rel.GetName()[len(prefix):] for rel in world.GetRelationships() if rel.GetName().startswith(prefix)]


def mount_frame(world, name):
    from pxr import UsdGeom

    rel = world.GetRelationship(f"activeBench:cameraMount:{name}")
    targets = rel.GetForwardedTargets() if rel else []
    if not targets:
        return None
    if len(targets) != 1 or not targets[0].IsPrimPath() or not targets[0].HasPrefix(world.GetPath()):
        raise ValueError(f"{rel.GetPath()} must target one optical frame in {world.GetPath()}.")
    frame = world.GetStage().GetPrimAtPath(targets[0])
    if not frame or not frame.IsDefined() or not frame.IsActive():
        return None
    if not frame.IsA(UsdGeom.Xformable):
        raise ValueError(f"Camera mount {targets[0]} must be transformable.")
    return frame


def _override_layout(layer, rig, root, properties):
    """Local properties in flattened layouts are stronger than the camera model variant."""
    from pxr import Sdf, Vt

    rig.AddVariant("original")
    backup = layer.GetPrimAtPath(root).variantSets[rig.GetName()].variants["original"].primSpec
    backup.customData["overriddenProperties"] = Vt.StringArray([str(path) for path in properties])
    with Sdf.ChangeBlock():
        for path, setting in properties.items():
            if layer.GetPropertyAtPath(path):
                original = path.ReplacePrefix(root, backup.path)
                Sdf.CreatePrimInLayer(layer, original.GetPrimPath())
                Sdf.CopySpec(layer, path, layer, original)
            Sdf.CreatePrimInLayer(layer, path.GetPrimPath())
            Sdf.CopySpec(layer, setting, layer, path)


def _restore_layout(layer, root, backup):
    from pxr import Sdf

    with Sdf.ChangeBlock():
        for path_string in backup.customData["overriddenProperties"]:
            path = Sdf.Path(path_string)
            original = path.ReplacePrefix(root, backup.path)
            if layer.GetPropertyAtPath(original):
                Sdf.CopySpec(layer, original, layer, path)
            elif current := layer.GetPropertyAtPath(path):
                owner = current.owner
                owner.RemoveProperty(current)
                layer.ScheduleRemoveIfInert(owner)


def _clear_variant(layer, root, name, backup_name):
    spec = layer.GetPrimAtPath(root)
    if spec and name in spec.variantSets:
        variants = spec.variantSets[name].variants
        if backup_name in variants:
            _restore_layout(layer, root, variants[backup_name].primSpec)
        del spec.variantSets[name]


def clear_legacy_rig(world):
    """Older exports kept both camera housings and sensors in the cameraRig variant."""
    from pxr import Usd

    rig = world.GetVariantSet("cameraRig")
    if rig.GetVariantSelection() not in ("mounted", "originalOptics"):
        return
    stage = world.GetStage()
    layer = stage.GetRootLayer()
    with Usd.EditContext(stage, layer):
        _clear_variant(layer, world.GetPath(), "cameraRig", "originalOptics")
        rig.BlockVariantSelection()


@contextmanager
def edit_mounts(world, name):
    """Replace one assembly's edits and retain stronger layout properties for later restoration."""
    from pxr import Usd

    stage = world.GetStage()
    layer = stage.GetRootLayer()
    root = world.GetPath()
    with Usd.EditContext(stage, layer):
        _clear_variant(layer, root, name, "original")
        rig = world.GetVariantSets().AddVariantSet(name)
        rig.AddVariant("mounted")
        rig.SetVariantSelection("mounted")
        with rig.GetVariantEditContext():
            edited = []
            yield edited
            shadowed = {}
            for prim in edited:
                source = layer.GetPrimAtPath(stage.GetEditTarget().MapToSpecPath(prim.GetPath()))
                for setting in source.attributes.values():
                    attr = prim.GetAttribute(setting.name)
                    if attr.GetPropertyStack()[0] != setting:
                        shadowed[attr.GetPath()] = setting.path
        if shadowed:
            _override_layout(layer, rig, root, shadowed)
