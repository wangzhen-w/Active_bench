"""Assemble camera hardware and update its supporting robot links."""

import numpy as np

from env.mounts import CAMERA_ASSETS, camera_mount_names, edit_mounts, mount_frame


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


def _housing_asset(frame, model):
    """Resolve the installed visual and its replacement before editing the rig."""
    stock_rel = frame.GetRelationship("activeBench:stockHousing")
    targets = stock_rel.GetForwardedTargets() if stock_rel else []
    if len(targets) > 1:
        raise ValueError(f"{frame.GetPath()}: stockHousing must identify the installed housing.")
    stock = frame.GetStage().GetPrimAtPath(targets[0]) if targets else None
    if model is None or (stock and model == frame.GetAttribute("activeBench:stockModel").Get()):
        return stock, None
    asset = CAMERA_ASSETS / model / f"{model}.usdc"
    if not asset.is_file():
        raise ValueError(f"{frame.GetPath()}: missing housing for {model!r} at {asset}.")
    return stock, asset


def _mount_housing(frame, model, stock, asset, alignment=None):
    from pxr import Sdf, Tf, UsdGeom

    stage = frame.GetStage()
    bodies_path = frame.GetPath().AppendChild("CameraHousings")
    bodies = stage.GetPrimAtPath(bodies_path)
    edited = []
    if stock:
        visibility = UsdGeom.Tokens.inherited if model and asset is None else UsdGeom.Tokens.invisible
        UsdGeom.Imageable(stock).CreateVisibilityAttr().Set(visibility)
        edited.append(stock)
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
        if alignment is None:
            alignment = frame.GetAttribute(f"activeBench:bodyAlignment:{model_id}").Get()
        if alignment is None:
            alignment = frame.GetAttribute("activeBench:bodyAlignment:default").Get()
        if alignment is not None:
            body.GetPrim().CreateAttribute("xformOp:transform", Sdf.ValueTypeNames.Matrix4d, custom=False).Set(alignment)
            body.CreateXformOpOrderAttr().Set(["xformOp:transform"])
        edited.append(body.GetPrim())
    return edited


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
    # A flattened scene can still own the old mount's geometry at the original path.
    baked_path = frame.GetPath().AppendChild("Bracket").AppendChild(part_name)
    source_hash = stage.GetRootLayer().customLayerData.get("sourceSHA256")
    if source_hash and frame.GetStage().GetRootLayer().GetPrimAtPath(baked_path):
        part_name = f"{part_name}_{source_hash[:12]}"
    return asset, pose, alignment, mass_properties(root), offset, part_name


def _mount_pair_bracket(frame, installed, edited, spec):
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    stage = frame.GetStage()
    path = frame.GetPath().AppendChild("Bracket")
    bracket = stage.GetPrimAtPath(path)
    part_name = None
    if spec:
        asset, pose, _, _, _, part_name = spec
        frame.CreateAttribute("xformOp:transform", Sdf.ValueTypeNames.Matrix4d, custom=False).Set(pose)
        UsdGeom.Xformable(frame).CreateXformOpOrderAttr().Set(["xformOp:transform"])
        edited.append(frame)
        if installed:
            bracket = UsdGeom.Xform.Define(stage, path).GetPrim()
            bracket.CreateAttribute("xformOp:transform", Sdf.ValueTypeNames.Matrix4d, custom=False).Set(pose.GetInverse())
            UsdGeom.Xformable(bracket).CreateXformOpOrderAttr().Set(["xformOp:transform"])
            part = UsdGeom.Xform.Define(stage, path.AppendChild(part_name)).GetPrim()
            part.GetReferences().SetReferences([Sdf.Reference(str(asset))])
    if not bracket:
        return
    UsdGeom.Imageable(bracket).CreateVisibilityAttr().Set("inherited" if installed else "invisible")
    edited.append(bracket)
    # Distinct model children also replace geometry retained in flattened stages.
    for child in bracket.GetChildren():
        visible = installed and child.GetName() == part_name
        if child.IsA(UsdGeom.Imageable):
            UsdGeom.Imageable(child).CreateVisibilityAttr().Set("inherited" if visible else "invisible")
            edited.append(child)
        for prim in Usd.PrimRange(child):
            if prim.HasAPI(UsdPhysics.CollisionAPI):
                UsdPhysics.CollisionAPI(prim).CreateCollisionEnabledAttr().Set(visible)
                edited.append(prim)


def _mount_bracket(frame, installed, edited):
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    asset = frame.GetAttribute("activeBench:bracketAsset").Get()
    if asset is None:
        return
    stage = frame.GetStage()
    path = frame.GetPath().AppendChild("Bracket")
    bracket = stage.GetPrimAtPath(path)
    if installed:
        if not asset.resolvedPath:
            raise ValueError(f"{frame.GetPath()}: cannot resolve bracket asset {asset.path!r}.")
        bracket = UsdGeom.Xform.Define(stage, path).GetPrim()
        bracket.GetReferences().SetReferences([Sdf.Reference(asset.resolvedPath)])
    if bracket:
        # On a flat export, the mesh and its collider survive removal of the reference.
        visibility = UsdGeom.Tokens.inherited if installed else UsdGeom.Tokens.invisible
        UsdGeom.Imageable(bracket).CreateVisibilityAttr().Set(visibility)
        edited.append(bracket)
        for prim in Usd.PrimRange(bracket):
            if prim.HasAPI(UsdPhysics.CollisionAPI):
                UsdPhysics.CollisionAPI(prim).CreateCollisionEnabledAttr().Set(installed)
                edited.append(prim)


def assemble_camera_housings(world, models, *, brackets=None):
    """Install bodies on physical mounts. Optical-only frames do not require a mesh."""
    housings = []
    for name in camera_mount_names(world):
        model = models.get(name)
        frame = mount_frame(world, name)
        if frame and (frame.HasAttribute("activeBench:robotModel")
                      or frame.HasRelationship("activeBench:stockHousing")
                      or frame.HasAttribute("activeBench:bodyAlignment:default")):
            stock, asset = _housing_asset(frame, model)
            install_bracket = model is not None and (brackets is None or name in brackets)
            spec = _bracket_spec(frame, model)
            housings.append((frame, model, stock, asset, install_bracket, spec))

    if housings or "robotCameraBodies" in world.GetVariantSets().GetNames():
        with edit_mounts(world, "robotCameraBodies") as edited:
            payloads = {}
            for frame, model, stock, asset, install_bracket, spec in housings:
                if frame.HasAttribute("activeBench:robotModel"):
                    _mount_pair_bracket(frame, install_bracket, edited, spec)
                    link = frame.GetParent()
                    payloads.setdefault(link, [])
                    if spec and install_bracket:
                        payloads[link].append(spec[3])
                    offset_tool(frame, spec[4] if spec and install_bracket else (0, 0, 0), edited)
                else:
                    _mount_bracket(frame, install_bracket, edited)
                edited.extend(_mount_housing(frame, model, stock, asset, spec[2] if spec else None))
            for link, parts in payloads.items():
                install_payload(link, parts, edited)
