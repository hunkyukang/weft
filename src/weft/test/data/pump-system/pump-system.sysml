// Spike 1 model: a small pump system, exercising 3 to 5 part definitions,
// 2 port/interface definitions, 1 action definition, 6 requirements each
// with a short name, satisfy and verify relationships, and one verification
// case. Definitions live in pump-library.sysml; this package holds the
// usages.
package PumpSystemModel {
	private import PumpLibrary::*;
	private import WeftProfile::*;

	part <'CMP-SYS'> pumpSystemUnderTest : PumpSystem;

	// Spike 2 step 2: a realized connection, typed by the individual
	// interface def ControllerSensorLink (decision 0006).
	#Interface individual interface <'IF-CSL-1'> controllerSensorLink : ControllerSensorLink;

	// Spike 2 step 2: the two-valued and project-declared bearer cases.
	part <'CMP-EMBD'> embeddedControllerUnderTest : EmbeddedController;
	part <'CMP-3RD'> thirdPartyModuleUnderTest : ThirdPartyModule;

	verification pumpSystemAcceptanceTest : PumpSystemAcceptance {
		subject testSystem : PumpSystem = pumpSystemUnderTest;
		objective testObjective {
			verify MaxPressure :>> acceptanceObjective.maxPressureVerdict;
			verify ResponseTime :>> acceptanceObjective.responseTimeVerdict;
		}
	}

	requirement <'REQ-001'> MaxPressure : MaxPressureDef;

	requirement <'REQ-002'> ResponseTime : ResponseTimeDef;

	requirement <'REQ-003'> PowerDraw {
		doc /* The pump shall draw no more than 500 W at rated flow. */
		subject pumpPart : Pump;
	}

	requirement <'REQ-004'> DataLatency {
		doc /* The controller's data link shall report sensor readings within 50 ms. */
		subject controllerPart : Controller;
	}

	requirement <'REQ-005'> EnclosureRating {
		doc /* The enclosure shall meet an IP65 ingress rating. */
		subject enclosurePart : Enclosure;
	}

	requirement <'REQ-006'> StartupTime {
		doc /* The system shall reach a ready state within 5 s of power-on. */
		subject system : PumpSystem;
	}

	satisfy MaxPressure by pumpSystemUnderTest;
	satisfy ResponseTime by pumpSystemUnderTest;
	satisfy PowerDraw by pumpSystemUnderTest.pump;
	satisfy DataLatency by pumpSystemUnderTest.controller;
	satisfy EnclosureRating by pumpSystemUnderTest.enclosure;
	satisfy StartupTime by pumpSystemUnderTest;
}
