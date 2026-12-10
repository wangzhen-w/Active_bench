# Project direction

Build a lightweight, modular robotics benchmark that is easy to understand, extend, and reproduce. Prefer clear responsibilities and established implementations over custom infrastructure.

Support only the current benchmark version. When an interface or format changes, update its callers and tests together and remove obsolete compatibility code. Retain integration code required by the project's pinned dependencies.

# Architecture

Organize modules around cohesive responsibilities. Names and file boundaries should make each feature's implementation easy to find; avoid unnecessary layers and excessive fragmentation.

Keep independent components independent and coordinate them through higher-level composition. Introduce shared abstractions for stable, meaningful common behavior, not merely to eliminate a few repeated lines.

Keep implementations direct. Avoid speculative defensive branches, silent fallbacks, and abstractions for requirements the benchmark does not have. Report failures clearly.

# Dependencies and correctness

Use mature, supported libraries for general capabilities. Use Isaac Lab on Isaac Sim for simulation environments and cuRobo for kinematics and motion planning; keep benchmark code focused on integrating these capabilities. Check their supported APIs before adding custom algorithms.

Pin third-party source revisions and Python dependencies. Validate affected integrations end to end, including actual simulation when robot behavior changes. Use physically meaningful tolerances and judge results by intended behavior, not numerical noise or an isolated test threshold.

# Runtime and experiments

Separate reusable runtime functionality and lasting configuration from temporary task policies, experiments, and machine-specific tuning. Development constraints must not silently become benchmark defaults.

Keep test code and test configuration under `test/`, with temporary settings enabled explicitly by the caller. Runtime code must not depend on test code. Do not add task-specific runtime behavior just to make a temporary test pass.

# Repository hygiene

Preserve source assets needed to rebuild or edit runtime models. Keep persistent configuration, source assets, and disposable generated caches distinct.

Keep `code_gen/` empty. Store configured robot assets under `assets/robot/<model>/` and keep temporary asset-editing scripts out of runtime directories.

Do not create a README unless requested. Put temporary scenes and logs in temporary directories; save reports, images, and videos to result directories only when requested.
