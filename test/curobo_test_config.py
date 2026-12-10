"""Optional resource limits for probes running beside GPU training jobs.

None of these settings are imported by env/. Without --low-memory, probes use
cuRobo's normal search configuration and only fix the seed for reproducibility.
"""


def planner_options(low_memory=False):
    options = {'random_seed': 42}
    if low_memory:
        from pathlib import Path
        from curobo.config_io import load_yaml
        from curobo.content import get_task_configs_path

        resources = load_yaml(str(Path(get_task_configs_path()) / 'graph_planner/resources.yml'))
        resources['graph_planner_resources'].update(steer_buffer_size=1024, feasibility_buffer_size=1024)
        options.update(
            graph_planner_algorithm='rrt', num_trajopt_seeds=2,
            graph_planner_resources_config=resources,
            rrt_planner_config={'samples_per_iteration': 8, 'max_iterations': 36,
                                'failure_extension_iterations': 60, 'max_batched_lanes': 2,
                                'shortcut_state_capacity': 1024})
    return options
