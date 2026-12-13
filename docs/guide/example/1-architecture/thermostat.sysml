package Thermostat {
	private import WeftProfile::*;

	port def <'IF-1'> TemperaturePort {
		@Interface;
	}

	part def Sensor {
		port reading : TemperaturePort;
	}

	part def Controller {
		port reading : TemperaturePort;
	}

	part def Unit {
		part <'CMP-1'> sensor : Sensor {
			@Component { bearer = material; }
		}
		part <'CMP-2'> controller : Controller {
			@Component { bearer = (material, information); }
		}
		interface <'IF-2'> wiring connect sensor.reading to controller.reading {
			@Interface;
		}
	}
}
