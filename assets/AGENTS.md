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

`meshes/` contains the manufacturer's STL or DAE mesh files, and `urdf/` contains the manufacturer's description of the robot's links and joints. The arm's `.usdc` file stores the converted base model; `robot.usda` references it, adds the benchmark's asset configuration, and serves as the entry point for loading the robot.

After URDF conversion, verify that joint limits, actuation, and coupled motion match the intended mechanism, including gripper synchronization under load. Use rigid coupling for ideal mechanical linkages unless compliance is supported by physical evidence. Keep these physical settings in the robot USD assets so they take effect without environment-specific corrections.

Keep self-collision enabled, excluding only mechanically justified link pairs. Verify the actual initial joint state and exercise contacts as well as free motion.

Choose joint gains for each robot and its control mode, using manufacturer or real-hardware references where applicable. Check units and required compensation; when values need estimation, validate holding, motion, and grasping with mounted payloads. Keep gains and their provenance in `robot.usda`, distinguishing sourced values from simulation tuning.

# camera

Keep matching `<camera>.usda` and `<camera>.usdc` files at the top level of each `assets/camera/<camera>/` directory. Use `.usda` for inspection and editing, and `.usdc` for runtime loading. Regenerate the binary after editing the text version so both represent the same model. Use manufacturer geometry when available.

`source/` retains original meshes, CAD, available URDF/Xacro files, licenses, and source links. Keep these files and check every assembly part and referenced mesh when exporting USD. Record model-specific provenance in `source/README.md`.

Include and check the physical parameters relevant to the camera's role, especially mass, center of mass, and inertia. Contact properties such as friction only need attention when relevant to the intended simulation.

Include collision geometry for camera housings so mounted hardware can contact the robot and surrounding objects. Preserve significant recesses and document geometric approximations.

Prefer manufacturer specifications and other reliable sources, and check that the values are plausible for the actual camera. When reliable data is unavailable, make reasonable estimates from geometry and known physical information. Record the sources and assumptions, clearly distinguishing estimates from verified data.

Store physical parameters and their provenance in the runtime USD without modifying retained source files. Verify that mounted cameras contribute correctly to the robot's combined mass, center of mass, and inertia.

Keep matching mount `.usda` and `.usdc` files at the top level of `bracket/`, with the same editing and runtime roles as camera models. `bracket/<robot>.usdc` models the mount for that robot and camera; when a removable gripper is installed, `bracket/<robot>_gripper.usdc` takes precedence if present. Store original and modified mount sources in separate `bracket/` subfolders for each bare-wrist or gripper variant, preserving upstream filenames and directory structure. Keep original files unchanged and retain modified geometry separately in the same source folder.

Prefer a manufacturer mount that fits the installed hardware. Adapt custom mounts from an existing bracket, preserving its broad supports and adjusting the camera mounting holes and clearances. In [bracket_sources.yaml](camera/bracket_sources.yaml), retain the official download URL in `source` for mounts derived from official geometry, including changes to hole spacing or shape. Use `custom` for mounts without an official source, and briefly describe modifications in `description`.

# room

Room models, including walls, floors, windows, and other structural elements.

# table

Table and workbench models that provide surfaces for placing objects and performing robot tasks.

# material

Material definitions and associated textures shared across models.

# lighting

Scene lighting assets, including light fixture models, lighting presets, and HDRI environment maps.
