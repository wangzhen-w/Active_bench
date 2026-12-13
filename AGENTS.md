# Project guidelines

This benchmark evaluates how well vision-language-action (VLA) models choose camera viewpoints during robotic tasks. Keep the design lightweight and modular. Researchers should be able to understand what the model observes and controls, extend the benchmark, and reproduce a run.

## Architecture and readability

- Give each module a clear responsibility. Use descriptive names and keep related code together so readers can follow a feature from configuration to implementation.
- Let the caller coordinate independent components. For example, the robot module mounts camera hardware, the camera module captures images, and the environment connects the two.
- Extract shared logic when components need the same behavior and are likely to evolve together. A few repeated lines are fine if they make each component easier to read.
- Use configuration classes to describe fields, types, and defaults. Keep runtime behavior in the component that uses those settings.
- Keep implementations direct. Avoid speculative abstractions, unnecessary defensive checks, and silent fallbacks. Error messages should explain what failed and where.

## Interfaces and dependencies

Support only the current benchmark version. Update callers and tests whenever you change an interface or file format. Remove obsolete compatibility code and retain any adapters required by pinned dependencies.

Use Isaac Lab on Isaac Sim for simulation and cuRobo for kinematics and motion planning. Check the supported APIs in the pinned versions before writing custom algorithms. Prefer mature, maintained libraries for common tasks.

Pin third-party source revisions and record exact Python package versions in `requirements.lock`.

## Runtime and experiments

Keep temporary task policies, experiments, and machine-specific tuning separate from reusable code and benchmark defaults. Callers must opt in to temporary settings.

Keep test code and test configuration under `test/`. Runtime code must never depend on tests. Do not add task-specific behavior to the runtime just to make a test pass.

## Validation

Test affected integrations end to end. When a change affects robot behavior, run the scenario in the simulator.

Choose tolerances that reflect the physical scale of the task and allow for numerical noise. Check the actual outcome even when individual measurements pass. For example, a grasp test should verify that the gripper holds the object under load.

## Repository conventions

- Preserve the source files needed to edit or rebuild runtime models. Keep source assets, persistent configuration, and disposable caches separate.
- Store configured robots under `assets/robot/<model>/`. Follow the [asset guidelines](assets/AGENTS.md) when working in `assets/`.
- Leave `code_gen/` empty. Store temporary asset-editing scripts outside runtime directories.
- Use temporary directories for scratch scenes and logs. Save reports, images, and videos to result directories only when requested.
- Create a README only when requested.
