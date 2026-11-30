"""Exception rules and the approval workflow."""
import pytest

from backend import exceptions


def one(found, exception_id):
    """The single row with this id."""
    return found[found["exception_id"] == exception_id].iloc[0]


def test_rules_flag_expected_problems(tiny_data):
    found = exceptions.detect_exceptions(tiny_data)
    assert one(found, "SLA_Breach|O1")["severity"] == "High"          # 25 min late
    assert one(found, "SLA_Breach|O1")["root_cause"] == "Slow picking"
    assert one(found, "SLA_Breach|O2")["severity"] == "Low"           # 5 min late
    assert one(found, "SLA_Breach|O2")["root_cause"] == "Rider allocation delay"
    assert one(found, "Long_Pick_Duration|O1")["severity"] == "High"  # 32 min
    assert one(found, "Assignment_Delay|O2")["severity"] == "High"    # 19 min
    assert one(found, "Stockout|ST002/S3")["severity"] == "High"
    assert one(found, "Stock_Variance|ST001/S2")["severity"] == "Medium" or \
        one(found, "Stock_Variance|ST001/S2")["severity"] == "Low"    # 12 units
    assert one(found, "High_Pending_Tasks|ST001/E1/Morning")["severity"] == "High"  # 15 tasks


def test_rules_ignore_normal_records(tiny_data):
    ids = set(exceptions.detect_exceptions(tiny_data)["exception_id"])
    assert "SLA_Breach|O4" not in ids           # cancelled order
    assert "Stock_Variance|ST001/S1" not in ids  # no variance
    assert "High_Pending_Tasks|ST002/E2/Night" not in ids


def test_workflow_needs_each_step_in_order(tmp_path):
    log = tmp_path / "log.csv"
    with pytest.raises(ValueError):
        exceptions.advance_status("X|1", "Approved", "Asha", path=log)  # cannot skip a step
    exceptions.advance_status("X|1", "Recommended", "", path=log)
    with pytest.raises(ValueError):
        exceptions.advance_status("X|1", "Approved", "", path=log)      # approval needs a name
    exceptions.advance_status("X|1", "Approved", "Asha", path=log)
    with pytest.raises(ValueError):
        exceptions.advance_status("X|1", "Resolved", "Asha", "", path=log)  # needs a note
    exceptions.advance_status("X|1", "Resolved", "Asha", "Recounted stock", path=log)
    assert exceptions.current_status("X|1", path=log) == "Resolved"
    assert len(exceptions.read_log(log)) == 3
    with pytest.raises(ValueError):
        exceptions.advance_status("X|1", "Resolved", "Asha", "again", path=log)
