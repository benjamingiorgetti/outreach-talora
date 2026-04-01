from talora_outreach.jobs.demo_scenario import run_demo_scenario


def test_demo_scenario_runs_full_flow_offline():
    result = run_demo_scenario()
    assert result["snapshot"]["lead"]["status"] == "booked"
    assert result["snapshot"]["booking"]["status"] == "booked"
    assert result["snapshot"]["booking"]["calendar_event_id"].startswith("evt-")
    assert len(result["messages"]) == 2
    assert len(result["bookings"]) == 1
