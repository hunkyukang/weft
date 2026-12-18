package ThermostatStatus {
	private import WeftProfile::*;
	private import ThermostatRequirements::*;

	requirement <'REQ-2'> showSetpoint {
		doc /* The thermostat shall show the setpoint. */
		@Implementation {
			status = ImplementationKind::'not-started';
			constrains = unit.controller;
		}
	}

	requirement <'REQ-3'> reportFault {
		doc /* The thermostat shall report a fault of the sensor. */
		@Implementation {
			status = ImplementationKind::implemented;
			constrains = unit.sensor;
		}
	}
}
