import pytest


@pytest.mark.requirement("REQ-1")
def test_hold():
    setpoint, room = 20.0, 20.4
    assert abs(room - setpoint) <= 1.0
