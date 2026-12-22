# Asset guidelines

The runtime loads robots through `robot.usda`. For camera housings and mounting brackets, edit the `.usda` files and load the corresponding `.usdc` files at runtime.

## Visual realism

Aim for the appearance of a real, working space photographed by the robot. Judge the whole frame at the benchmark's native resolution. Even when fine print is soft, the scale, construction, materials and lighting should still be convincing. Apply the same standard to rooms, furniture, background equipment, robots, cameras and task objects.

- **Construction.** Use real examples to set proportions, edge radii, thicknesses and clearances. Model features that change the silhouette, cast shadows or reveal depth as the camera moves. Include panel seams, recessed ports and shelf brackets where the real assembly has them. Route cables between actual attachment points with plausible slack. Check the backs and undersides that an active camera can reach.
- **Materials.** Use physically based rendering (PBR) throughout the scene. Match base color, roughness, metalness, surface relief and transmission to each finish. Distinguish painted steel from exposed metal and molded plastic from rubber. Use measured or scanned maps where useful, with consistent physical scale and grain direction. Check for stretched UVs, visible tiling and highlights baked into color maps.
- **Use and wear.** Place details where real work leaves them. A workbench can have cut marks near the working area, polished edges and worn paint at contact points. Keep clean equipment clean. Avoid uniform grime, identical scratches and repeated prop arrangements. Preserve the distinction between incidental wear and a task cue such as a surface defect.
- **Lighting and placement.** Relate light direction, size and color to windows and fixtures. Check contact shadows, reflections and the relative brightness of the room and exterior. Make objects sit on their supports. Inspect for floating parts, intersections, light leaks and implausibly bright screens.

### Review in simulation

1. Compare native Isaac Sim RGB frames with real references. For before-and-after comparisons, hold the layout, scene seed, camera pose, exposure, resolution and antialiasing fixed. Judge asset changes separately from DLAA, sharpening or higher resolution. Keep reference images and any postprocessed illustrations separate from simulator evidence.
2. Check the full room, the robot's initial head and wrist views, and a moving approach to the relevant detail. Watch for flicker, sliding textures and inconsistent reflections. Use [free camera views](../docs/scenes.md) for inspection and label them explicitly.
3. Preserve the intended need to move the camera. Verify that the cue stays hidden or ambiguous where intended and becomes legible from a reachable view. Keep decorative details independent of the answer. Check ordinary labels and reflection-dependent cues under the task lighting.
4. Keep cosmetic detail separate from the physical model. Recheck collision, mass, contact and clearance when a change affects functional geometry. Preserve support heights, mounting points, optical centers and task criteria. Document approximations and the sources and licenses of external assets.

## Objects

Store object models, materials, and textures in `object/`. Compare the loaded model with the real object. Keep editable product definitions under [code_assets_gen/objects](../code_assets_gen/objects). Describe the appearance and function of each product and rigid component in [descriptions.yaml](../code_assets_gen/objects/descriptions.yaml), without disclosing hidden episode choices.

The simulator loads the composed USD. Keep contact properties and mass distributions there. Export `properties.yaml` as an inspection record. Put source references, assumptions and simplifications in the generator and USD documentation. Maintain filename-relative texture and geometry references. See [material conventions](../docs/materials.md).

| Property | What to verify |
| --- | --- |
| Dimensions and structure | Overall size, orientation, wall thickness, and structural details match the real object. |
| Collision geometry | Colliders follow visible surfaces and preserve openings, cavities, and thin walls. |
| Mass and inertia | Each part's mass reflects its volume and material density. The object's center of mass and inertia match its mass distribution. |
| Friction | Each pair of contacting surfaces has realistic static and sliding friction, as well as rolling resistance where relevant. |
| Impact and settling | Restitution, damping, and contact stiffness produce realistic rebound, deceleration, and settling. |
| Appearance | Color, texture, gloss, and transparency match the real material under scene lighting. |
| Moving and flexible parts | Joints move along the intended axes and stay within their limits. Flexible parts bend or stretch realistically. |

## Robots

Keep each robot's source files and runtime model together in `robot/<model>/`.

| File or directory | Purpose |
| --- | --- |
| `meshes/` | Original STL or DAE meshes from the manufacturer. |
| `urdf/` | The manufacturer's description of the robot's links and joints. |
| Arm `.usdc` file | Base model converted from URDF. |
| `robot.usda` | Runtime entry point. It references the base model and defines the benchmark's robot configuration. |

### Mechanism and contacts

After URDF conversion, verify joint limits, actuation, and coupled motion. Check that the gripper fingers stay synchronized under load. Use rigid coupling for ideal mechanical linkages unless physical evidence supports compliance.

Keep self-collision enabled. Exclude a pair of links only when there is a mechanical reason to do so. Check the actual joint state at startup, then test the robot in free motion and in contact with other objects.

Store these settings in the robot USD so the mechanism behaves consistently across environments without local corrections.

### Joint gains

Choose gains for each robot and control mode. Use manufacturer data or hardware measurements where available. Check units and account for any required compensation.

Validate estimated gains by testing how the robot holds position, moves, and grasps with the payloads mounted. Record the gains and their sources in `robot.usda`. Clearly label any values tuned in simulation.

## Cameras

Store each camera model in `camera/<camera>/`. Use geometry supplied by the manufacturer when available.

### Files and export

Keep `<camera>.usda` and `<camera>.usdc` at the top level of the camera directory. Inspect and edit the text file (`.usda`), then regenerate the runtime binary (`.usdc`). Verify that both files represent the same model.

Keep the original meshes, CAD files, licenses, and any available URDF and Xacro files in `source/`. Document the model's origin and source links in `source/README.md`. Check every assembly part and referenced mesh when exporting to USD.

### Physical properties

- Use manufacturer specifications or other reliable references for mass, center of mass, inertia, and any other properties that affect the simulation. Check that the values are plausible for the camera model.
- Estimate missing values from the geometry and known physical properties. Label estimates clearly. Record the values, sources, and assumptions in the runtime USD and leave the original files unchanged.
- Add colliders to the housing so it can contact the robot and nearby objects. Preserve significant recesses and document any geometric approximations. Set contact properties such as friction when they affect the simulation.
- With the camera mounted, verify its contribution to the robot's total mass, center of mass, and inertia.

### Mounting brackets

Prefer a manufacturer bracket when it fits the wrist and camera and meets the alignment requirements. Preserve the wrist interface when adapting a bracket.

- Center the housing and support on the gripper midplane. Check symmetry in a straight rear view. Keep the mounting holes and optical center at their actual positions on the housing, even when they are offset from its center.
- Keep the upright short and join it directly to the camera plate. Add ribs only where they connect two supported surfaces.
- Check the seating surfaces, screw pattern, tool access and clearance throughout gripper travel. Include the installed fasteners in the assembly and its mass properties. Document any simplified hardware in the USD.

Check bending and vibration separately from rigid-body motion. State the assumed loads, material and constraints when reporting estimates.

Keep matching `.usda` and `.usdc` files directly under `bracket/`. Edit and export them just as you would the camera housing.

The default bracket for each robot is `bracket/<robot>.usdc`. If a removable gripper is installed, `bracket/<robot>_gripper.usdc` takes precedence when available.

Give each bare-wrist or gripper variant its own source directory under `bracket/`. Preserve the original filenames, directory structure, and file contents. Save modified geometry as separate files in the same variant directory.

Record the installed bracket in [camera/bracket_sources.yaml](camera/bracket_sources.yaml). Give each gripper and bare-wrist variant its own entry.

- Use a manufacturer download URL in `source` only when the installed bracket retains the original geometry. Coordinate transforms, unit conversion and separate fasteners do not change that geometry.
- For a modified bracket, name the original design in `source`, for example `Adapted from the official ARX D405 bracket`. Keep the original model and its provenance in the variant's source directory.
- For an original project design, use `source: custom`.
- Describe the installed part and any design changes briefly in `description`.

## Scene assets

Preserve the common support height, mounting locations, camera settings and room-specific palettes. Keep visible and collision surfaces in agreement. Register material estimates in [scene_materials.py](../code_assets_gen/scene_materials.py). When changing a lamp, check both reflection-dependent clues and ordinary labels at the benchmark exposure. See [scene assembly and rebuilds](../docs/scenes.md).

| Directory | Contents |
| --- | --- |
| `room/` | Room structures, including walls, floors, and windows. |
| `table/` | Tables and workbenches where robots interact with objects. |
| `material/` | Material definitions and textures shared across models. |
| `lighting/` | Light fixtures, lighting presets, and HDRI environment maps. |
