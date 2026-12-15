package ThermostatRequirements {
	private import VerificationCases::*;
	private import WeftProfile::*;
	private import Thermostat::*;

	requirement <'REQ-1'> holdTemperature {
		doc /* The thermostat shall hold the room within 0.5 K of the setpoint. */
		@VerificationMethod { kind = VerificationMethodKind::test; }
		@TraceLinks {
			trackedBy = "issue:1";
			validatedBy = "test:tests/test_control.py::test_hold";
			decidedBy = "decision:0001";
		}
	}

	part unit : Unit;
	satisfy holdTemperature by unit.controller;

	verification def <'VER-1'> HoldTest {
		@TraceLinks { validatedBy = "test:tests/test_control.py::test_hold"; }
		objective {
			verify holdTemperature;
		}
	}
}
