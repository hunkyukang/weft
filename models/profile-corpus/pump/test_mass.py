import pytest

DRY_MASS_KG = 38
FLUID_MASS_KG = 1.5
MASS_LIMIT_KG = 40


@pytest.mark.requirement("SYS-001")
def test_dry_mass():
    assert DRY_MASS_KG <= MASS_LIMIT_KG


@pytest.mark.requirement("SYS-001")
def test_wet_mass():
    assert DRY_MASS_KG + FLUID_MASS_KG <= MASS_LIMIT_KG
