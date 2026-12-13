package Valves {
	package Parts {
		part def Valve;
	}
}

package Plumbing {
	private import Valves::*;

	part valve : Valve;
}
