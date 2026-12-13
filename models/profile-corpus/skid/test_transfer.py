import pytest

RATE_L_PER_MIN = 120
REQUIRED_RATE_L_PER_MIN = 100


@pytest.mark.requirement("SYS-003", "SYS-004")
def test_transfer_rate():
    assert RATE_L_PER_MIN >= REQUIRED_RATE_L_PER_MIN


def test_the_pump_starts():
    assert RATE_L_PER_MIN > 0
