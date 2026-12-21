package PlantRequirements {
	private import ISQ::*;
	private import SI::*;
	private import ModelingMetadata::*;
	private import RequirementDerivation::*;
	private import VerificationCases::*;
	private import WeftProfile::*;
	private import Plant::*;

	requirement def MassLimit {
		subject pump : Pump;
		attribute limit : MassValue;
		require constraint { pump.mass <= limit }
	}

	requirement <'SYS-001'> pumpMass : MassLimit {
		doc /* The pump shall have a mass of no more than 40 kg. */
		attribute :>> limit = 40 [kg];
		@VerificationMethod { kind = VerificationMethodKind::test; }
		@TraceLinks {
			trackedBy = "issue:21";
			implementedBy = "commit:fee09d3824ce3b779af326e49a16b442bea487ba";
			validatedBy = ("test:pump/test_mass.py::test_dry_mass", "test:pump/test_mass.py::test_wet_mass");
			decidedBy = "decision:0008";
		}
		requirement motorShare {
			doc /* The motor's share of the mass budget is tracked separately. */
		}
		@Implementation { status = ImplementationKind::verified; }
	}

	requirement <'SYS-002'> motorMass : MassLimit {
		doc /* The motor shall have a mass of no more than 25 kg. */
		attribute :>> limit = 25 [kg];
		@VerificationMethod { kind = VerificationMethodKind::analyze; }
		@TraceLinks { trackedBy = "ticket:PROJ-7"; }
		@Implementation { status = ImplementationKind::implemented; }
	}

	requirement <'SYS-003'> transferRate {
		doc /* The skid shall transfer fluid from the pump to the tank. */
		@VerificationMethod { kind = VerificationMethodKind::demo; }
		@Implementation {
			status = ImplementationKind::'in-progress';
			constrains = (pump1, pump2.outlet);
		}
	}

	requirement <'SYS-004'> transferRateDetail {
		doc /* The skid shall transfer at least 2 L/s. */
		@VerificationMethod { kind = VerificationMethodKind::test; }
		@Implementation { status = ImplementationKind::'not-started'; }
	}

	requirement <'SYS-005'> cabling {
		doc /* The pump and the tank shall be joined by one fluid link. */
		frame pumpAccess;
	}

	concern def <'SYS-006'> Maintainability {
		doc /* Operators need to replace the pump without draining the tank. */
	}

	concern <'SYS-007'> pumpAccess : Maintainability {
		doc /* The pump can be lifted out of the skid from above. */
	}

	#derivation connection {
		end #original ::> pumpMass;
		end #derive ::> motorMass;
	}

	#refinement dependency transferRateDetail to transferRate;
	#trace dependency cabling to transferRate;

	part pump1 : Pump {
		attribute :>> mass = 38 [kg];
	}
	satisfy pumpMass by pump1;

	part pump2 : Pump {
		attribute :>> mass = 45 [kg];
	}
	satisfy pumpMass by pump2;

	verification def <'VER-001'> CablingInspection {
		@VerificationMethod { kind = VerificationMethodKind::inspect; }
		objective {
			verify cabling;
			verify pumpAccess;
		}
	}

	verification def <'VER-002'> MassAnalysis {
		objective {
			verify pumpMass;
			verify motorMass;
		}
	}

	verification def <'VER-003'> TransferTest {
		@TraceLinks { validatedBy = "test:skid/test_transfer.py::test_transfer_rate"; }
		objective {
			verify transferRate;
			verify transferRateDetail;
		}
	}
}
