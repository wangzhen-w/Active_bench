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

Use Isaac Lab on Isaac Sim for simulation. When a feature needs kinematics or motion planning, use the pinned cuRobo integration. Check the pinned APIs before writing custom algorithms.

Pin third-party source revisions and record exact Python package versions in `requirements.lock`.

## Task design and evaluation

Read the [task catalogue](docs/task_ideas.md) and [authoring workflow](docs/task_workflow.md) when adding a task. Start with a common real-world job and its useful end state. Describe the decision that changes when the robot moves a camera, the two views that reveal the difference, and what a plausible wrong action would do. Keep hand-only probes outside the scored suite. Reject contrived malfunctions, rare arrangements introduced to hide a cue and tasks that stop at selecting an object without using it. Build difficulty from natural occlusion, reflection, alignment, or decisions that depend on earlier views. In each expert demonstration use the smallest practical change of viewpoint, follow the reference during precise manipulation, and verify the released result, visual geometry and load-bearing contacts. Vary the hidden answer independently of unrelated appearance, placement and background. Human judgement of the cue and manipulation is sufficient for inclusion. Reserve recognition pipelines and planner rollouts for explicitly requested experiments.

Keep the [public policy interface](docs/evaluation.md) limited to instructions, sensor observations, joint state and actions. Keep variants, scene metadata, contacts, diagnostics and scoring inside the evaluator. A policy submits with `None`. Score on submission, irreversible failure or the final frame. Pair active and fixed runs by task, layout and scene seed. Keep wrist observations available in both.

## Runtime and experiments

Keep temporary task policies, experiments, and machine-specific tuning separate from reusable code and benchmark defaults. Callers must opt in to temporary settings.

Define each task's `play_once(self, p)` and scoring logic together in its named class under `tasks/definitions/`. Keep the privileged [demonstration runner](docs/demonstrations.md), pilot, camera paths and recording tools in `test/demos/` separate from evaluated policies. The runner supplies the pilot. Keep test code and test configuration under [test/](test/guide.md), including the [development layouts and sampling order](test/layouts/). Runtime code must never depend on tests. Do not add task-specific behavior to the runtime just to make a test pass.

## Validation

Run the applicable offline tests with `bash scripts/usd_python.sh -m unittest discover -s test`. Check complete scene assembly with `bash scripts/usd_python.sh -m test.checks.check_scene_catalog` when layouts, rigs or light constraints change. Exercise affected robot or contact behavior in the simulator. Use the [scene guide](docs/scenes.md) for native RGB captures and identify any illustrative states or free camera viewpoints.

Choose tolerances that reflect the physical scale of the task and allow for numerical noise. Check the actual outcome even when individual measurements pass. For example, a grasp test should verify that the gripper holds the object under load.

## Repository conventions

- Preserve the source files needed to edit or rebuild runtime models. Keep source assets, persistent configuration, and disposable caches separate.
- Store configured robots under `assets/robot/<model>/`. Follow the [asset guidelines](assets/AGENTS.md) when working in `assets/`.
- Leave `code_gen/` empty. Store temporary asset-editing scripts outside runtime directories.
- Use temporary directories for scratch scenes and logs. Save reports, images, and videos to result directories only when requested.
- Create a README only when requested.
