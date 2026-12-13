package Valves {
	private import WeftProfile::*;

	part def <'valve'> Valve;

	part <'valve'> valve : Valve {
		@Component { bearer = material; }
	}

	requirement <'REQ-2'> closes {
		doc /* The valve shall close when the controller commands it. */
	}

	satisfy closes by valve;
}
