package WeftSatisfaction {

	satisfy WeftRequirements::R1::'R1.1' by Weft::repository;
	satisfy WeftRequirements::R1::'R1.2' by Weft::toolkitBuild;
	satisfy WeftRequirements::R1::'R1.3' by Weft::handoffHook;
	satisfy WeftRequirements::R1::'R1.4' by Weft::repository;
	allocate WeftRequirements::R1::'R1.5' to Weft::derivation;
	allocate WeftRequirements::R1::'R1.5' to Weft::validation;
	allocate WeftRequirements::R1::'R1.5' to Weft::intentRunner;
	satisfy WeftRequirements::R1::'R1.6' by Weft::repository;

	satisfy WeftRequirements::R2::'R2.1' by Weft::derivation;
	satisfy WeftRequirements::R2::'R2.2' by Weft::derivation;
	satisfy WeftRequirements::R2::'R2.3' by Weft::derivation;
	satisfy WeftRequirements::R2::'R2.4' by Weft::derivation;
	allocate WeftRequirements::R2::'R2.5' to Weft::derivation;
	satisfy WeftRequirements::R2::'R2.6' by Weft::derivation;
	satisfy WeftRequirements::R2::'R2.6' by Weft::ontologyExport;

	satisfy WeftRequirements::R3::'R3.1' by Weft::projection;
	allocate WeftRequirements::R3::'R3.2' to Weft::projection;
	allocate WeftRequirements::R3::'R3.2' to Weft::profile;
	allocate WeftRequirements::R3::'R3.2' to Weft::holons;
	allocate WeftRequirements::R3::'R3.2' to Weft::dictionaryAdapter;
	allocate WeftRequirements::R3::'R3.2' to Weft::testInventoryAdapter;
	allocate WeftRequirements::R3::'R3.2' to Weft::testResultAdapter;
	allocate WeftRequirements::R3::'R3.2' to Weft::issueAdapter;
	satisfy WeftRequirements::R3::'R3.3' by Weft::projection;

	satisfy WeftRequirements::R4::'R4.1' by Weft::profile;
	satisfy WeftRequirements::R4::'R4.2' by Weft::profile;
	satisfy WeftRequirements::R4::'R4.2' by Weft::derivation;
	allocate WeftRequirements::R4::'R4.3' to Weft::profile;
	satisfy WeftRequirements::R4::'R4.4' by Weft::profile;
	satisfy WeftRequirements::R4::'R4.5' by Weft::profile;
	satisfy WeftRequirements::R4::'R4.5' by Weft::derivation;
	satisfy WeftRequirements::R4::'R4.6' by Weft::profile;
	satisfy WeftRequirements::R4::'R4.6' by Weft::validation;

	satisfy WeftRequirements::R5::'R5.1' by Weft::dictionaryAdapter;
	satisfy WeftRequirements::R5::'R5.2' by Weft::testInventoryAdapter;
	satisfy WeftRequirements::R5::'R5.3' by Weft::testResultAdapter;
	allocate WeftRequirements::R5::'R5.4' to Weft::issueAdapter;

	satisfy WeftRequirements::R6::'R6.1' by Weft::holons;
	satisfy WeftRequirements::R6::'R6.2' by Weft::holons;
	satisfy WeftRequirements::R6::'R6.3' by Weft::holons;
	satisfy WeftRequirements::R6::'R6.3' by Weft::validation;
	satisfy WeftRequirements::R6::'R6.4' by Weft::derivation;
	satisfy WeftRequirements::R6::'R6.4' by Weft::holons;
	satisfy WeftRequirements::R6::'R6.5' by Weft::holons;
	satisfy WeftRequirements::R6::'R6.5' by Weft::intentRunner;
	satisfy WeftRequirements::R6::'R6.6' by Weft::holons;

	satisfy WeftRequirements::R7::'R7.1' by Weft::intentRunner;
	allocate WeftRequirements::R7::'R7.2' to Weft::intentRunner;
	satisfy WeftRequirements::R7::'R7.3' by Weft::intentRunner;
	satisfy WeftRequirements::R7::'R7.4' by Weft::intentRunner;
	satisfy WeftRequirements::R7::'R7.5' by Weft::intentRunner;
	satisfy WeftRequirements::R7::'R7.6' by Weft::holons;
	satisfy WeftRequirements::R7::'R7.6' by Weft::intentRunner;
	satisfy WeftRequirements::R7::'R7.7' by Weft::holons;
	satisfy WeftRequirements::R7::'R7.7' by Weft::intentRunner;
	satisfy WeftRequirements::R7::'R7.8' by Weft::intentRunner;

	satisfy WeftRequirements::R8::'R8.1' by Weft::reports;
	allocate WeftRequirements::R8::'R8.2' to Weft::reports;
	allocate WeftRequirements::R8::'R8.3' to Weft::reports;
	satisfy WeftRequirements::R8::'R8.4' by Weft::reports;
	satisfy WeftRequirements::R8::'R8.4' by Weft::cli;

	allocate WeftRequirements::R9::'R9.1' to Weft::mcpService;
	satisfy WeftRequirements::R9::'R9.2' by Weft::mcpService;
	satisfy WeftRequirements::R9::'R9.3' by Weft::mcpService;
	satisfy WeftRequirements::R9::'R9.4' by Weft::mcpService;

	allocate WeftRequirements::R10::'R10.1' to Weft::cli;
	satisfy WeftRequirements::R10::'R10.2' by Weft::cli;
	satisfy WeftRequirements::R10::'R10.2' by Weft::derivation;
	satisfy WeftRequirements::R10::'R10.3' by Weft::cli;
	satisfy WeftRequirements::R10::'R10.4' by Weft::cli;
	satisfy WeftRequirements::R10::'R10.4' by Weft::repository;
	satisfy WeftRequirements::R10::'R10.5' by Weft::cli;
	satisfy WeftRequirements::R10::'R10.6' by Weft::cli;
	satisfy WeftRequirements::R10::'R10.7' by Weft::cli;
	satisfy WeftRequirements::R10::'R10.8' by Weft::cli;

	allocate WeftRequirements::R11::'R11.1' to Weft::identityPatches;
	allocate WeftRequirements::R11::'R11.2' to Weft::identityPatches;
	allocate WeftRequirements::R11::'R11.3' to Weft::identityPatches;
	allocate WeftRequirements::R11::'R11.4' to Weft::identityPatches;

	allocate WeftRequirements::R12::'R12.1' to Weft::ontologyExport;
	allocate WeftRequirements::R12::'R12.2' to Weft::derivedShapes;
}
