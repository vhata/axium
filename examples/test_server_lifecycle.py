"""End-to-end server acceptance through real process and HTTP boundaries."""

from examples.server_lifecycle import demonstrate


def test_live_server_pause_step_restart_and_failure() -> None:
    result = demonstrate(duration=0)
    assert result["pause_step_downtime_memory_continuity"] == "verified"
    assert result["missing_artifact_no_reset"] == "verified"
    assert result["initial_deployments"] == result["final_deployments"] == 2
    assert result["checkpoint_interval"] == 5
    processes = result["process_ids"]
    assert isinstance(processes, list) and len(set(processes)) == 3
