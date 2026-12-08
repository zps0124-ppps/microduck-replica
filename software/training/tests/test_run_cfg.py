from mjlab_microduck.tasks.microduck_run_env_cfg import RUN_RL_CFG, make_microduck_run_env_cfg
from mjlab_microduck.tasks import mdp as microduck_mdp


def test_cfg_widens_velocity_commands():
    cfg = make_microduck_run_env_cfg()
    cmd = cfg.commands["twist"]
    lo, hi = cmd.ranges.lin_vel_x
    assert hi >= 0.75            # past the walk-geometry saturation ~0.4 (stage-0 sweep)
    assert lo >= 0.0             # forward-biased probe


def test_cfg_switches_running_hooks():
    cfg = make_microduck_run_env_cfg()
    pose = cfg.rewards["pose"]
    assert pose.params["running_threshold"] == 0.45
    std_run = pose.params["std_running"]
    assert isinstance(std_run, dict) and std_run[r".*knee.*"] >= 0.35  # loose regime, not walk copy
    air = cfg.rewards["air_time"]
    assert air.func is microduck_mdp.air_time_adaptive
    assert air.params["running_threshold"] == 0.45
    assert air.params["run_threshold_max"] < air.params["walk_threshold_max"]


def test_cfg_caps_impacts_and_keeps_upright():
    cfg = make_microduck_run_env_cfg()
    assert "body_impact" in cfg.rewards
    assert cfg.rewards["body_impact"].weight <= 0.0          # penalty sign convention
    assert "body_impact" in [s.name for s in cfg.scene.sensors]
    assert cfg.rewards["upright"].weight >= 2.0              # forward-fall lesson preserved


def test_run_experiment_name_is_distinct():
    assert RUN_RL_CFG.experiment_name == "microduck_hd1910_run"


def test_registered():
    from mjlab.tasks.registry import list_tasks
    assert "Mjlab-Run-Flat-MicroDuck-HD1910" in list_tasks()
