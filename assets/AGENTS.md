# object

Object models used in the benchmark, along with their materials and textures.

1. **Dimensions and structure** — Verify that the loaded object's dimensions, orientation, wall thickness, and structural features match the real object.
2. **Collision geometry** — Check that colliders follow visible surfaces and preserve openings, cavities, and thin walls.
3. **Mass distribution** — Check that each part's mass, the overall center of mass, and the moment of inertia are consistent with the object's size, shape, and material density.
4. **Contact friction** — Check that each pair of contact surfaces has realistic static and sliding friction and, where relevant, rolling resistance.
5. **Impact and energy loss** — Check that restitution, damping, and contact stiffness produce realistic rebound, deceleration, and settling.
6. **Surface appearance** — Verify that colors, textures, gloss, and transparency match the real material under scene lighting.
7. **Moving and deformable parts** — Check that joints move along the intended axes and within their limits, and that flexible parts bend or stretch realistically.

# robot

`meshes/` contains the manufacturer's STL or DAE mesh files, and `urdf/` contains the manufacturer's description of the robot's links and joints. The arm's `.usdc` file stores its binary USD model for simulation, and `robot.usda` references that model as the entry point for loading the robot.

# camera

Keep only the runtime camera model (`<camera>.usdc`) as a top-level file in each `assets/camera/<camera>/` directory. Use manufacturer geometry when available.

`source/` retains original meshes, CAD, available URDF/Xacro files, licenses, and source links. Keep these files and check every assembly part and referenced mesh when exporting USD. Record model-specific provenance in `source/README.md`.

Keep only runtime mount `.usdc` files at the top level of `bracket/`. `bracket/<robot>.usdc` models the mount for that robot and camera; when a removable gripper is installed, `bracket/<robot>_gripper.usdc` takes precedence if present. Store original and modified mount sources in separate `bracket/` subfolders for each bare-wrist or gripper variant, preserving upstream filenames and directory structure. Keep original files unchanged and retain modified geometry separately in the same source folder.

Prefer a manufacturer mount that fits the installed hardware. Adapt custom mounts from an existing bracket, preserving its broad supports and adjusting the camera mounting holes and clearances. In [bracket_sources.yaml](camera/bracket_sources.yaml), retain the official download URL in `source` for mounts derived from official geometry, including changes to hole spacing or shape. Use `custom` for mounts without an official source, and briefly describe modifications in `description`.

# room

Room models, including walls, floors, windows, and other structural elements.

# table

Table and workbench models that provide surfaces for placing objects and performing robot tasks.

# material

Material definitions and associated textures shared across models.

# lighting

Scene lighting assets, including light fixture models, lighting presets, and HDRI environment maps.
