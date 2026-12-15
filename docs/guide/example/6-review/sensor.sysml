package SensorRequirements {
	private import VerificationCases::*;
	private import WeftProfile::*;
	private import Thermostat::*;

	requirement <'REQ-2'> measureRange {
		doc /* The sensor shall measure from 5 °C to 35 °C. */
		@VerificationMethod { kind = VerificationMethodKind::test; }
		@TraceLinks { trackedBy = "issue:2"; }
	}

	part unit : Unit;
	satisfy measureRange by unit.sensor;
}
