"""Install camera housings and brackets and update the supporting robot links."""

from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

from env.paths import ASSETS
from env.camera_mounts import camera_mount_names, edit_mounts, mount_frame

if TYPE_CHECKING:
    from pxr import Gf

CAMERA_ASSETS = ASSETS / "camera"


def mass_properties(prim):
    from pxr import Gf, UsdPhysics

    api = UsdPhysics.MassAPI(prim)
    mass = api.GetMassAttr().Get()
    center = np.asarray(api.GetCenterOfMassAttr().Get(), dtype=float)
    diagonal = np.asarray(api.GetDiagonalInertiaAttr().Get(), dtype=float)
    axes = np.array(Gf.Matrix3d(api.GetPrincipalAxesAttr().Get())).T
    return float(mass), center, axes @ np.diag(diagonal) @ axes.T


def set_mass_properties(prim, mass, center, inertia):
    from pxr import Gf, UsdPhysics

    diagonal, axes = np.linalg.eigh(inertia)
    if np.linalg.det(axes) < 0:
        axes[:, 0] *= -1
    api = UsdPhysics.MassAPI.Apply(prim)
    api.CreateMassAttr().Set(float(mass))
    api.CreateCenterOfMassAttr().Set(Gf.Vec3f(*center))
    api.CreateDiagonalInertiaAttr().Set(Gf.Vec3f(*diagonal))
    api.CreatePrincipalAxesAttr().Set(Gf.Quatf(Gf.Matrix3d(*axes.T.flat).ExtractRotation().GetQuat()))


def combine_mass_properties(parts):
    mass = sum(part[0] for part in parts)
    center = sum(m * c for m, c, _ in parts) / mass
    inertia = np.zeros((3, 3))
    for m, c, tensor in parts:
        offset = c - center
        inertia += tensor + m * (np.dot(offset, offset) * np.eye(3) - np.outer(offset, offset))
    return mass, center, inertia


def transform_mass_properties(properties, transform):
    """Express a payload's mass properties in its supporting link's coordinates."""
    mass, center, inertia = properties
    matrix = np.asarray(transform)
    # Gf matrices act on row vectors. Transform the second moment so that an
    # alignment containing scale also follows the geometry, with mass unchanged.
    linear = matrix[:3, :3].T
    center = linear @ center + matrix[3, :3]
    second = linear @ (np.trace(inertia) * np.eye(3) / 2 - inertia) @ linear.T
    return mass, center, np.trace(second) * np.eye(3) - second


def _housing_mass_properties(model):
    """Read the selected housing asset's mass, center of mass, and inertia."""
    from pxr import Usd, UsdPhysics

    asset = CAMERA_ASSETS / model / f"{model}.usdc"
    stage = Usd.Stage.Open(str(asset))
    root = stage.GetDefaultPrim()
    api = UsdPhysics.MassAPI(root)
    attributes = (api.GetMassAttr(), api.GetCenterOfMassAttr(),
                  api.GetDiagonalInertiaAttr(), api.GetPrincipalAxesAttr())
    if not all(attr and attr.HasAuthoredValueOpinion() for attr in attributes):
        raise ValueError(f"{asset}: the housing must define mass, center of mass, inertia and principal axes.")
    properties = mass_properties(root)
    mass, center, inertia = properties
    diagonal = np.linalg.eigvalsh(inertia)
    if (not np.isfinite(mass) or mass <= 0 or not np.isfinite(center).all()
            or not np.isfinite(diagonal).all() or diagonal[0] <= 0
            or diagonal[2] > diagonal[0] + diagonal[1] + 1e-10):
        raise ValueError(f"{asset}: invalid housing mass properties.")
    return properties


def install_payload(link, parts, edited):
    """Retain the unloaded properties so switching a flattened rig cannot add mass twice."""
    from pxr import Gf, Sdf

    prefix = 'activeBench:unloaded'
    saved = link.GetAttribute(prefix + 'Mass')
    if saved:
        base = (saved.Get(), np.asarray(link.GetAttribute(prefix + 'CenterOfMass').Get()),
                np.asarray(link.GetAttribute(prefix + 'Inertia').Get()))
    else:
        base = mass_properties(link)
    mass, center, inertia = base
    link.CreateAttribute(prefix + 'Mass', Sdf.ValueTypeNames.Double).Set(mass)
    link.CreateAttribute(prefix + 'CenterOfMass', Sdf.ValueTypeNames.Double3).Set(Gf.Vec3d(*center))
    link.CreateAttribute(prefix + 'Inertia', Sdf.ValueTypeNames.Matrix3d).Set(Gf.Matrix3d(*inertia.flat))
    set_mass_properties(link, *combine_mass_properties([base, *parts]))
    edited.append(link)


def offset_tool(frame, offset, edited):
    """Insert a spacer at the flange and move the tool's initial rigid-body poses with it."""
    from pxr import Gf, Sdf, UsdGeom, UsdPhysics

    relation = frame.GetRelationship('activeBench:toolJoint')
    if not relation or not relation.GetTargets():
        return
    stage = frame.GetStage()
    joint = UsdPhysics.FixedJoint(stage.GetPrimAtPath(relation.GetTargets()[0]))
    prim = joint.GetPrim()
    saved = prim.GetAttribute('activeBench:unspacedLocalPos0')
    base = saved.Get() if saved else joint.GetLocalPos0Attr().Get()
    prim.CreateAttribute('activeBench:unspacedLocalPos0', Sdf.ValueTypeNames.Float3).Set(base)
    joint.CreateLocalPos0Attr().Set(Gf.Vec3f(base) + Gf.Vec3f(*offset))
    edited.append(prim)
    wrist = UsdGeom.Xformable(frame.GetParent()).ComputeLocalToWorldTransform(0)
    for path in frame.GetRelationship('activeBench:toolBodies').GetTargets():
        body = stage.GetPrimAtPath(path)
        xform = UsdGeom.Xformable(body)
        saved = body.GetAttribute('activeBench:unspacedPose')
        base = saved.Get() if saved else xform.GetLocalTransformation()
        body.CreateAttribute('activeBench:unspacedPose', Sdf.ValueTypeNames.Matrix4d).Set(base)
        parent = UsdGeom.Xformable(body.GetParent()).ComputeLocalToWorldTransform(0)
        delta = (wrist * parent.GetInverse()).TransformDir(Gf.Vec3d(*offset))
        pose = Gf.Matrix4d(base)
        pose.SetTranslateOnly(base.ExtractTranslation() + delta)
        body.CreateAttribute('xformOp:transform', Sdf.ValueTypeNames.Matrix4d, custom=False).Set(pose)
        xform.CreateXformOpOrderAttr().Set(['xformOp:transform'])
        edited.append(body)


def _housing_asset(model):
    """Resolve the selected housing before editing the assembly."""
    if model is None:
        return None
    asset = CAMERA_ASSETS / model / f"{model}.usdc"
    if not asset.is_file():
        raise ValueError(f"Missing housing for {model!r} at {asset}.")
    return asset


def _mount_housing(frame, model, asset, alignment):
    from pxr import Sdf, Tf, UsdGeom

    stage = frame.GetStage()
    bodies_path = frame.GetPath().AppendChild("CameraHousings")
    bodies = stage.GetPrimAtPath(bodies_path)
    edited = []
    installed_body = None
    model_id = Tf.MakeValidIdentifier(model) if model else None
    if bodies:
        # A flattened input can contain the meshes from an earlier selection.
        for child in bodies.GetChildren():
            visible = asset is not None and child.GetName() == model_id
            UsdGeom.Imageable(child).CreateVisibilityAttr().Set(
                UsdGeom.Tokens.inherited if visible else UsdGeom.Tokens.invisible)
            edited.append(child)
    if asset:
        UsdGeom.Xform.Define(stage, bodies_path)
        body = UsdGeom.Xform.Define(stage, bodies_path.AppendChild(model_id))
        body.GetPrim().GetReferences().SetReferences([Sdf.Reference(str(asset))])
        body.GetPrim().CreateAttribute("xformOp:transform", Sdf.ValueTypeNames.Matrix4d, custom=False).Set(alignment)
        body.CreateXformOpOrderAttr().Set(["xformOp:transform"])
        edited.append(body.GetPrim())
        installed_body = body.GetPrim()
    return edited, installed_body


class BracketSpec(NamedTuple):
    asset: Path
    optical_pose: "Gf.Matrix4d"
    body_alignment: "Gf.Matrix4d"
    mass_properties: tuple[float, np.ndarray, np.ndarray]
    tool_offset: tuple[float, float, float]
    part_name: str


def _bracket_spec(frame, model):
    """Resolve the camera/robot pair before changing the composed stage."""
    from pxr import Usd

    robot = frame.GetAttribute("activeBench:robotModel").Get()
    if not robot or model is None:
        return None
    asset = CAMERA_ASSETS / model / "bracket" / f"{robot}.usdc"
    gripper_mount = asset.with_stem(f"{robot}_gripper")
    tool_joint = frame.GetRelationship("activeBench:toolJoint")
    if tool_joint and tool_joint.GetForwardedTargets() and gripper_mount.is_file():
        asset = gripper_mount
    if not asset.is_file():
        raise ValueError(f"{frame.GetPath()}: no bracket for {robot!r} + {model!r} at {asset}.")
    stage = Usd.Stage.Open(str(asset))
    root = stage.GetDefaultPrim()
    pose = root.GetAttribute("activeBench:opticalPose").Get()
    alignment = root.GetAttribute("activeBench:bodyAlignment").Get()
    if pose is None or alignment is None:
        raise ValueError(f"{asset}: the bracket must define its optical pose and body alignment.")
    offset = root.GetAttribute("activeBench:toolOffset").Get() or (0, 0, 0)
    part_name = f"{model}_{asset.stem}" if asset == gripper_mount else model
    return BracketSpec(asset, pose, alignment, mass_properties(root), tuple(offset), part_name)


def _mount_pair_bracket(frame, installed, edited, spec):
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    stage = frame.GetStage()
    path = frame.GetPath().AppendChild("Bracket")
    bracket = stage.GetPrimAtPath(path)
    if spec:
        frame.CreateAttribute("xformOp:transform", Sdf.ValueTypeNames.Matrix4d, custom=False).Set(spec.optical_pose)
        UsdGeom.Xformable(frame).CreateXformOpOrderAttr().Set(["xformOp:transform"])
        edited.append(frame)
        if installed:
            bracket = UsdGeom.Xform.Define(stage, path).GetPrim()
            transform = bracket.CreateAttribute("xformOp:transform", Sdf.ValueTypeNames.Matrix4d, custom=False)
            transform.Set(spec.optical_pose.GetInverse())
            UsdGeom.Xformable(bracket).CreateXformOpOrderAttr().Set(["xformOp:transform"])
            part = UsdGeom.Xform.Define(stage, path.AppendChild(spec.part_name)).GetPrim()
            part.GetReferences().SetReferences([Sdf.Reference(str(spec.asset))])
    if not bracket:
        return
    UsdGeom.Imageable(bracket).CreateVisibilityAttr().Set("inherited" if installed else "invisible")
    edited.append(bracket)
    # Distinct model children also replace geometry retained in flattened stages.
    for child in bracket.GetChildren():
        visible = installed and child.GetName() == spec.part_name
        if child.IsA(UsdGeom.Imageable):
            UsdGeom.Imageable(child).CreateVisibilityAttr().Set("inherited" if visible else "invisible")
            edited.append(child)
        for prim in Usd.PrimRange(child):
            if prim.HasAPI(UsdPhysics.CollisionAPI):
                UsdPhysics.CollisionAPI(prim).CreateCollisionEnabledAttr().Set(visible)
                edited.append(prim)


def assemble_camera_housings(world, models, *, brackets=None):
    """Install bodies on physical mounts. Optical-only frames do not require a mesh."""
    from pxr import UsdGeom

    housings = []
    camera_properties = {}
    for name in camera_mount_names(world):
        model = models.get(name)
        frame = mount_frame(world, name)
        if frame and frame.HasAttribute("activeBench:robotModel"):
            asset = _housing_asset(model)
            spec = _bracket_spec(frame, model)
            install_bracket = spec is not None and (brackets is None or name in brackets)
            if model and model not in camera_properties:
                camera_properties[model] = _housing_mass_properties(model)
            housings.append((frame, model, asset, install_bracket, spec))

    if housings or "robotCameraBodies" in world.GetVariantSets().GetNames():
        with edit_mounts(world, "robotCameraBodies") as edited:
            payloads = {}
            for frame, model, asset, install_bracket, spec in housings:
                _mount_pair_bracket(frame, install_bracket, edited, spec)
                link = frame.GetParent()
                payloads.setdefault(link, [])
                if install_bracket:
                    payloads[link].append(spec.mass_properties)
                offset_tool(frame, spec.tool_offset if install_bracket else (0, 0, 0), edited)
                housing_edits, body = _mount_housing(frame, model, asset, spec.body_alignment if spec else None)
                edited.extend(housing_edits)
                if body:
                    # Flattened local opinions shadow the pending variant's new
                    # pose until edit_mounts exits. Use the transforms being
                    # installed, retaining any intermediate housing-group pose.
                    group_pose = UsdGeom.Xformable(body.GetParent()).GetLocalTransformation()
                    transform = spec.body_alignment * group_pose * spec.optical_pose
                    set_mass_properties(body, *camera_properties[model])
                    payloads[link].append(transform_mass_properties(camera_properties[model], transform))
            for link, parts in payloads.items():
                install_payload(link, parts, edited)
