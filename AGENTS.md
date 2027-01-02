# Project guidelines

This benchmark evaluates how vision-language-action (VLA) models seek and use information to complete robotic tasks. Keep the design lightweight and modular. Researchers should be able to understand what the model observes and controls, extend the benchmark, and reproduce a run.

## Architecture and readability

- Give each module a clear responsibility. Use descriptive names and keep related code together so readers can follow a feature from configuration to implementation.
- Let the caller coordinate independent components. For example, the robot module mounts camera hardware, the camera module captures images, and the environment connects the two.
- Extract shared logic when components need the same behavior and are likely to evolve together. A few repeated lines are fine if they make each component easier to read.
- Use configuration classes to describe fields, types, and defaults. Keep runtime behavior in the component that uses those settings.
- Keep implementations direct. Avoid speculative abstractions, unnecessary defensive checks, and silent fallbacks. Error messages should explain what failed and where.

## Interfaces and dependencies

Support only the current benchmark version. Update callers and tests whenever you change an interface or file format. Remove obsolete compatibility code and retain any adapters required by pinned dependencies.

Use Isaac Lab on Isaac Sim for simulation. When a feature needs kinematics or motion planning, use the pinned cuRobo integration. Check the pinned APIs before writing custom algorithms.

Pin third-party source revisions and record exact Python package versions in `requirements.lock`.

## Task design

Start with something people actually do, even one step in a larger activity. Would they have the same goal, use these objects this way and encounter the same difficulty without the benchmark?

Keep the setup simple. State the goal and leave the method open. What does the robot need to learn? What action reveals it? How would different evidence change the next move?

Base expert trajectories on observed human behavior. When unsure, watch someone do the task. Match where and when they look, what they try and how they adjust. Check that the robot can observe the cue before the expert acts on it.

## Evaluation

Vary the hidden answer independently of unrelated appearance, placement and background.

Keep the [public policy interface](scripts/evaluate.py) limited to instructions, sensor observations, joint state and actions. Keep variants, scene metadata, contacts, diagnostics and scoring inside the evaluator. A policy submits with `None`. Score on submission, irreversible failure or the final frame. Pair active and fixed runs by task, layout and scene seed. Keep wrist observations available in both.

## Runtime and experiments

Keep temporary task policies, experiments, and machine-specific tuning separate from reusable code and benchmark defaults. Callers must opt in to temporary settings. Reserve recognition pipelines and planner rollouts for explicitly requested experiments.

Define each task's `play_once(self, p)` and scoring logic together in its named class under `tasks/definitions/`. Keep the privileged [demonstration runner](test/demos/runner.py), pilot, camera paths and recording tools in `test/demos/` separate from evaluated policies. The runner supplies the pilot. Keep test code and test configuration under [test/](test/), including the [development layouts and sampling order](test/layouts/). Runtime code must never depend on tests. Do not add task-specific behavior to the runtime just to make a test pass.

## Validation

Run the applicable offline tests with `bash scripts/usd_python.sh -m unittest discover -s test`. Check complete scene assembly with `bash scripts/usd_python.sh -m test.checks.check_scene_catalog` when layouts, rigs or light constraints change. Exercise affected robot or contact behavior in the simulator. Use native RGB captures and identify any illustrative states or free camera viewpoints.

Choose tolerances that reflect the physical scale of the task and allow for numerical noise. Check the actual outcome even when individual measurements pass. For example, a grasp test should verify that the gripper holds the object under load.

## Repository conventions

- Preserve the source files needed to edit or rebuild runtime models. Keep source assets, persistent configuration, and disposable caches separate.
- Store configured robots under `assets/robot/<model>/`. Follow the [asset guidelines](assets/AGENTS.md) when working in `assets/`.
- Leave `code_gen/` empty. Store temporary asset-editing scripts outside runtime directories.
- Use temporary directories for scratch scenes and logs. Save reports, images, and videos to result directories only when requested.
- Create a README only when requested.
