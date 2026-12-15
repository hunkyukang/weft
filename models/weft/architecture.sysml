package WeftArchitecture {
	private import WeftProfile::*;

	item def ModelSources {
		doc /* The `.sysml` and `.kerml` files a project's source patterns select, read from the working tree or from a commit. */
	}
	item def ProjectConfiguration {
		doc /* What `weft.configuration.read_configuration` reads from a project's `weft.toml` and the configuration of each library package. */
	}
	item def ToolkitJson {
		doc /* sysml-toolkit's full interchange JSON for the sources, one object per element. */
	}
	item def ClaimVerdicts {
		doc /* The verdict sysml-toolkit's `verify` gives each `satisfy` usage. */
	}
	item def NormativeGraph {
		doc /* The model's content as RDF (`docs/graph-contract.md`, Normative graph). */
	}
	item def ProjectionGraph {
		doc /* The normative graph restated in the thread's vocabulary (`docs/graph-contract.md`, Projection vocabulary). */
	}
	item def ReportGraph {
		doc /* The terms a report or an intent reads over the projection (decision 0016). */
	}
	item def SourceGraph {
		doc /* The graph an adapter gives for one source outside the model (`docs/graph-contract.md`, Adapters). */
	}
	item def HolonDataset {
		doc /* The model holon, the version holons, and the source holons in one holonic dataset (`docs/graph-contract.md`, Holons). */
	}
	item def VersionHolonDataset {
		doc /* One version holon in a holonic dataset of its own, with the policy boundary and no model holon or source holon (`weft.holons.build_version_holon`). */
	}
	item def ValidationReport {
		doc /* The result of membrane validation of one version holon against the project's policy shapes. */
	}
	item def ThreadReport {
		doc /* The traceability matrix, the component sections, and the gap analysis of one ref. */
	}
	item def IntentResult {
		doc /* The content an intent's shape reaches from the focus element, the findings, and the provenance record of the run. */
	}

	enum def Command {
		doc /* The subcommands of the `weft` command (`weft.cli.COMMANDS`). */
		enum report;
		enum docs;
		enum mcp;
		enum check;
		enum validate;
		enum init;
		enum 'library';
		enum sync;
	}

	enum def McpTool {
		doc /* The tools `weft.service.server` registers. */
		enum check;
		enum describe_element;
		enum list_members;
		enum render_view;
		enum apply_transformation;
		enum validate;
		enum list_intents;
		enum run_intent;
	}

	port def <'Weft.ConfigurationFile'> ConfigurationFile {
		@Interface;
		doc /* A project's `weft.toml`: the IRI bases, the key kinds, the recorded refs, the sources, the intents, and the policy shapes. */
		in item configuration : ProjectConfiguration;
	}

	port def <'Weft.CommandLine'> CommandLine {
		@Interface;
		doc /* The `weft` command on a git checkout. */
		in attribute command : Command;
	}

	port def <'Weft.McpTools'> McpTools {
		@Interface;
		doc /* The MCP service's tools, served to one local client over standard input and output (decision 0017). */
		in attribute tool : McpTool;
	}

	port def <'Weft.ToolkitBindings'> ToolkitBindings {
		@Interface;
		doc /* The Python bindings of sysml-toolkit, import name `sysmlv2`, at the commit of `toolkit/pins.toml` with the patch series of `toolkit/patches/` (decisions 0002 and 0011). */
		in item sources : ModelSources;
		out item elements : ToolkitJson;
		out item verdicts : ClaimVerdicts;
	}

	port def <'Weft.HolonicApi'> HolonicApi {
		@Interface;
		doc /* `holonic.HolonicDataset`: holons, layers, portals, portal templates, and membrane validation (decision 0003). */
	}

	port def <'Weft.NormativeGraphOutput'> NormativeGraphOutput {
		@Interface;
		out item graph : NormativeGraph;
	}

	port def <'Weft.ProjectionOutput'> ProjectionOutput {
		@Interface;
		out item projection : ProjectionGraph;
		out item reportGraph : ReportGraph;
	}

	port def <'Weft.SourceGraphOutput'> SourceGraphOutput {
		@Interface;
		out item graph : SourceGraph;
	}

	port def <'Weft.HolonsOutput'> HolonsOutput {
		@Interface;
		out item dataset : HolonDataset;
		out item versionHolon : VersionHolonDataset;
	}

	port def <'Weft.ClaimVerdictsOutput'> ClaimVerdictsOutput {
		@Interface;
		out item verdicts : ClaimVerdicts;
	}

	port def <'Weft.ValidationOutput'> ValidationOutput {
		@Interface;
		out item result : ValidationReport;
	}

	port def <'Weft.IntentResultOutput'> IntentResultOutput {
		@Interface;
		out item result : IntentResult;
	}

	port def <'Weft.ReportOutput'> ReportOutput {
		@Interface;
		out item result : ThreadReport;
	}

	interface def <'Weft.ToolkitUse'> ToolkitUse {
		@Interface;
		end provider : ToolkitBindings;
		end user : ~ToolkitBindings;
	}

	interface def <'Weft.HolonicUse'> HolonicUse {
		@Interface;
		end provider : HolonicApi;
		end user : ~HolonicApi;
	}

	interface def <'Weft.NormativeGraphContract'> NormativeGraphContract {
		@Interface;
		end producer : NormativeGraphOutput;
		end consumer : ~NormativeGraphOutput;
	}

	interface def <'Weft.ProjectionContract'> ProjectionContract {
		@Interface;
		end producer : ProjectionOutput;
		end consumer : ~ProjectionOutput;
	}

	interface def <'Weft.SourceGraphContract'> SourceGraphContract {
		@Interface;
		end producer : SourceGraphOutput;
		end consumer : ~SourceGraphOutput;
	}

	interface def <'Weft.HolonsContract'> HolonsContract {
		@Interface;
		end producer : HolonsOutput;
		end consumer : ~HolonsOutput;
	}

	interface def <'Weft.ClaimVerdictsContract'> ClaimVerdictsContract {
		@Interface;
		end producer : ClaimVerdictsOutput;
		end consumer : ~ClaimVerdictsOutput;
	}

	interface def <'Weft.ValidationContract'> ValidationContract {
		@Interface;
		end producer : ValidationOutput;
		end consumer : ~ValidationOutput;
	}

	interface def <'Weft.IntentResultContract'> IntentResultContract {
		@Interface;
		end producer : IntentResultOutput;
		end consumer : ~IntentResultOutput;
	}

	interface def <'Weft.ReportContract'> ReportContract {
		@Interface;
		end producer : ReportOutput;
		end consumer : ~ReportOutput;
	}

	part def SysmlToolkit {
		doc /* sysml-toolkit, a dependency built from source (decision 0002). Not a component of Weft. */
		port bindings : ToolkitBindings;
	}

	part def Holonic {
		doc /* holonic, a dependency installed from PyPI (decision 0003). Not a component of Weft. */
		port api : HolonicApi;
	}

	part def <'src/weft/adapters.py'> AdaptersModule {
		doc /* Turns a source outside the model into the graph a source holon holds. */
	}

	part def <'src/weft/cli.py'> CliModule {
		doc /* The `weft` command. */
	}

	part def <'src/weft/configuration.py'> ConfigurationModule {
		doc /* Reads a project's `weft.toml` and the configuration of each library package. */
	}

	part def <'src/weft/settings.py'> SettingsModule {
		doc /* Finds a project's configuration and settles the model settings a command runs with (decision 0021). */
	}

	part def <'src/weft/standard_library.py'> StandardLibraryModule {
		doc /* Finds the SysML v2 standard library a derivation resolves against, and installs it for `weft library install` (decision 0021). */
	}

	part def <'src/weft/reference.py'> ReferenceModule {
		doc /* Renders the reference page of `weft.toml` from the schema the configuration reader checks a file against. */
	}

	part def <'src/weft/markdown.py'> MarkdownModule {
		doc /* Writes Markdown in which text from a model or a configuration is text and never markup. */
	}

	part def <'src/weft/junit.py'> JunitModule {
		doc /* The identifier pytest's JUnit XML report gives a test (decision 0022). */
	}

	part def <'src/weft/documentation.py'> DocumentationModule {
		doc /* Renders the documentation of one recorded ref of a model as Markdown pages for `weft docs`. */
	}

	part def <'src/weft/issues.py'> IssuesModule {
		doc /* Writes a snapshot of the state of a project's issues, read from GitHub, for `weft sync issues`. */
	}

	part def <'src/weft/pytest_plugin.py'> PytestPluginModule {
		doc /* The pytest plugin `weft-inventory`, which writes the test inventory of a collected suite. */
	}

	part def <'src/weft/holons.py'> HolonsModule {
		doc /* Organizes a project's derived graphs and its sources as holons. */
	}

	part def <'src/weft/intent.py'> IntentModule {
		doc /* Reads the intents Weft ships: a shape graph and one CONSTRUCT query per input. */
	}

	part def <'src/weft/metamodel.py'> MetamodelModule {
		doc /* Reads the SysML metaclasses of sysml-toolkit's JSON Schema from the installed package. */
	}

	part def <'src/weft/normative.py'> NormativeModule {
		doc /* Derives the normative graph from sysml-toolkit's full interchange JSON. */
	}

	part def <'src/weft/ontology.py'> OntologyModule {
		doc /* Exports the classes and object properties of one library package as OWL. */
	}

	part def <'src/weft/profile.py'> ProfileModule {
		doc /* Gives the profile library package and its SHACL shapes as the package ships them. */
	}

	part def <'src/weft/projection.py'> ProjectionModule {
		doc /* Derives the projection and the report graph from the normative graph. */
	}

	part def <'src/weft/refs.py'> RefsModule {
		doc /* Resolves a project's recorded refs and reads its files at a commit from a git checkout. */
	}

	part def <'src/weft/report.py'> ReportModule {
		doc /* Renders the traceability matrix and the gap analysis of one ref, and compares two refs. */
	}

	part def <'src/weft/runner.py'> RunnerModule {
		doc /* Runs an intent on a recorded ref and a focus element. */
	}

	part def <'src/weft/service.py'> ServiceModule {
		doc /* The MCP service's capture tools, `validate`, and serve tools. */
	}

	part def <'src/weft/sources.py'> SourcesModule {
		doc /* Reads the source holons a project's configuration names, each through its adapter. */
	}

	part def <'src/weft/toolkit.py'> ToolkitModule {
		doc /* Runs sysml-toolkit's Python bindings over a project's sources. */
	}

	part def <'src/weft/versions.py'> VersionsModule {
		doc /* Derives the version of each recorded ref from the commit it resolves to. */
	}

	part def <'src/weft/vocabulary.py'> VocabularyModule {
		doc /* The one definition of the namespace of Weft's own vocabulary. */
	}

	part def <'scripts/build_docs_pages.py'> BuildDocsPagesScript {
		doc /* Writes the reference page of `weft.toml` and the pages `weft docs` writes for each model in `models/`, which the documentation build reads. */
	}

	part def <'scripts/build_toolkit.py'> BuildToolkitScript {
		doc /* Builds the sysml-toolkit bindings at the pinned commit with the patch series applied. */
	}

	part def <'scripts/measurement.py'> MeasurementScript {
		doc /* The measurement of requirement-to-test link recovery (zwelz3/weft#127). */
	}

	part def <'scripts/schema_table.py'> SchemaTableScript {
		doc /* Generates the metaclass table the derivation reads from the toolkit's JSON Schema. */
	}

	part def <'Weft.Repository'> Repository {
		@Component { bearer = information; }
		doc /* The git repository zwelz3/weft: its documents, decision records, and pins, and the script that writes the generated pages of its documentation. */
		part docsPages : BuildDocsPagesScript;
	}

	part def <'Weft.ToolkitBuild'> ToolkitBuild {
		@Component { bearer = information; }
		doc /* The one script that builds the sysml-toolkit bindings. */
		part script : BuildToolkitScript;
	}

	part def <'Weft.HandoffHook'> HandoffHook {
		@Component { bearer = information; }
		doc /* `.claude/hooks/handoff.py`. */
	}

	part def <'Weft.IdentityPatches'> IdentityPatches {
		@Component { bearer = information; }
		doc /* The identity changes of `docs/plans/toolkit-identity-patch.md`. `toolkit/patches/` holds none of them. */
	}

	part def <'Weft.Profile'> Profile {
		@Component { bearer = information; }
		doc /* The library package `src/weft/library/WeftProfile.sysml`, its shapes in `src/weft/shapes/weft-profile.ttl`, and the module that gives both. */
		part module : ProfileModule;
	}

	part def <'Weft.Derivation'> Derivation {
		@Component { bearer = information; }
		doc /* The derivation of the normative graph from a project's sources. */
		part toolkitRunner : ToolkitModule;
		part metamodel : MetamodelModule;
		part normative : NormativeModule;
		port configuration : ConfigurationFile;
		port toolkit : ~ToolkitBindings;
		port normativeGraph : NormativeGraphOutput;
		port verdicts : ClaimVerdictsOutput;
	}

	part def <'Weft.Projection'> Projection {
		@Component { bearer = information; }
		doc /* The derivation of the projection and the report graph, with the CONSTRUCT queries of `src/weft/construct/`. */
		part module : ProjectionModule;
		port configuration : ConfigurationFile;
		port normativeGraph : ~NormativeGraphOutput;
		port verdicts : ~ClaimVerdictsOutput;
		port projectionGraphs : ProjectionOutput;
	}

	part def <'Weft.DictionaryAdapter'> DictionaryAdapter {
		@Component { bearer = information; }
		doc /* The function `read_dictionary` of the adapters module, which resolves each record's keys against the normative graph. */
		ref part module : AdaptersModule;
		port normativeGraph : ~NormativeGraphOutput;
		port records : SourceGraphOutput;
	}

	part def <'Weft.TestInventoryAdapter'> TestInventoryAdapter {
		@Component { bearer = information; }
		doc /* The function `read_test_inventory` of the adapters module, which resolves each record's keys against the normative graph, and the pytest plugin that writes the inventory it reads. */
		ref part module : AdaptersModule;
		part plugin : PytestPluginModule;
		port normativeGraph : ~NormativeGraphOutput;
		port records : SourceGraphOutput;
	}

	part def <'Weft.TestResultAdapter'> TestResultAdapter {
		@Component { bearer = information; }
		doc /* The function `read_test_results` of the adapters module. */
		ref part module : AdaptersModule;
		port records : SourceGraphOutput;
	}

	part def <'Weft.IssueAdapter'> IssueAdapter {
		@Component { bearer = information; }
		doc /* The function `read_issues` of the adapters module, which reads an issue snapshot from git, and the issues module, which writes the snapshot from GitHub as a separate step. Validation and reports call neither. */
		ref part module : AdaptersModule;
		part synchronization : IssuesModule;
		port records : SourceGraphOutput;
	}

	part def <'Weft.Holons'> Holons {
		@Component { bearer = information; }
		doc /* The version holons, the source holons, and the model holon of a project. The versions module is a part of this component because it gives what a version holon holds (`weft.holons.Version`); it calls the modules of Derivation and Projection to derive it. */
		part refs : RefsModule;
		part versions : VersionsModule;
		part sources : SourcesModule;
		part module : HolonsModule;
		port configuration : ConfigurationFile;
		port normativeGraph : ~NormativeGraphOutput;
		port projectionGraphs : ~ProjectionOutput;
		port dictionary : ~SourceGraphOutput;
		port testInventory : ~SourceGraphOutput;
		port testResults : ~SourceGraphOutput;
		port issues : ~SourceGraphOutput;
		port holonic : ~HolonicApi;
		port dataset : HolonsOutput;
	}

	part def <'Weft.Validation'> Validation {
		@Component { bearer = information; }
		doc /* No module of its own. `weft.service.validate` calls holonic's membrane validation on one version holon that `weft.holons.build_version_holon` builds. That holon's boundaries are the policy boundary, which holds the profile's shapes, and the project's policy shapes that `weft.versions.policy_at` reads. `weft.runner.run_intent` validates the membrane of its working holon, whose one boundary is a copy of the intent's shape graph, and applies no policy shape. */
		port dataset : ~HolonsOutput;
		port holonic : ~HolonicApi;
		port result : ValidationOutput;
	}

	part def <'Weft.IntentRunner'> IntentRunner {
		@Component { bearer = information; }
		doc /* The run of an intent in a working holon, with the intents of `src/weft/intents/`. */
		part intents : IntentModule;
		part runner : RunnerModule;
		port dataset : ~HolonsOutput;
		port holonic : ~HolonicApi;
		port result : IntentResultOutput;
	}

	part def <'Weft.Reports'> Reports {
		@Component { bearer = information; }
		doc /* The traceability matrix, the gap analysis, and the documentation pages of a recorded ref, with the SELECT queries of `src/weft/queries/`. */
		part module : ReportModule;
		part documentation : DocumentationModule;
		port dataset : ~HolonsOutput;
		port holonic : ~HolonicApi;
		port result : ReportOutput;
	}

	part def <'Weft.McpService'> McpService {
		@Component { bearer = information; }
		doc /* The local MCP service (decision 0017). Its tools call sysml-toolkit and the derivation, and take the holons, the validation report of Validation, and the result of the intent runner. Its module also holds `weft.service.validate`, the call of Validation, which has no module of its own. */
		part module : ServiceModule;
		port tools : McpTools;
		port configuration : ConfigurationFile;
		port toolkit : ~ToolkitBindings;
		port normativeGraph : ~NormativeGraphOutput;
		port dataset : ~HolonsOutput;
		port validation : ~ValidationOutput;
		port intentResult : ~IntentResultOutput;
	}

	part def <'Weft.Cli'> Cli {
		@Component { bearer = information; }
		doc /* The `weft` command. `report` derives the versions, reads the sources, builds the holons, and renders the report. `docs` does the same and writes the pages with the documentation module of Reports. `check` and `validate` call `weft.service.checking` and `weft.service.validation`, the functions the tools of McpService call, in the same process. `init` writes a first `weft.toml`, and `library` finds or installs the standard library. `sync issues` writes an issue snapshot with the issues module of IssueAdapter. `mcp` passes the paths and options of the command line to `weft.service.serve`, which serves the tools of McpService in the same process. McpService reads the configuration and the sources itself, so no item crosses from Cli to McpService and the model has no connection between them. */
		part module : CliModule;
		part settings : SettingsModule;
		part standardLibrary : StandardLibraryModule;
		part reference : ReferenceModule;
		port commandLine : CommandLine;
		port configuration : ConfigurationFile;
		port dataset : ~HolonsOutput;
		port report : ~ReportOutput;
		port validation : ~ValidationOutput;
	}

	part def <'Weft.OntologyExport'> OntologyExport {
		@Component { bearer = information; }
		doc /* The export of a model's definitions as OWL. */
		part module : OntologyModule;
	}

	part def <'Weft.DerivedShapes'> DerivedShapes {
		@Component { bearer = information; }
		doc /* Not built. No module derives shapes from a model's definitions. */
	}

	#Process action def <'Weft.DeriveThread'> DeriveThread {
		doc /* What `weft report` and the service's `run_intent` run for a recorded ref, in the order `weft.cli.run_report` calls it. The service's `validate` derives one ref and runs `buildVersionHolon` and `validatePolicy`; it reads no source and builds no model holon. */
		in item sources : ModelSources;
		in item configuration : ProjectConfiguration;

		action exportModel {
			doc /* `weft.toolkit.export_texts` */
			in item sources : ModelSources = DeriveThread::sources;
			out item elements : ToolkitJson;
			out item verdicts : ClaimVerdicts;
		}
		action deriveNormativeGraph {
			doc /* `weft.normative.derive` */
			in item elements : ToolkitJson;
			in item configuration : ProjectConfiguration = DeriveThread::configuration;
			out item graph : NormativeGraph;
		}
		action deriveProjection {
			doc /* `weft.projection.project` */
			in item graph : NormativeGraph;
			in item verdicts : ClaimVerdicts;
			in item configuration : ProjectConfiguration = DeriveThread::configuration;
			out item projection : ProjectionGraph;
			out item reportGraph : ReportGraph;
		}
		action readSources {
			doc /* `weft.sources.read_sources` */
			in item graph : NormativeGraph;
			in item configuration : ProjectConfiguration = DeriveThread::configuration;
			out item graphs : SourceGraph[0..*];
		}
		action buildHolons {
			doc /* `weft.holons.build_holons` */
			in item configuration : ProjectConfiguration = DeriveThread::configuration;
			in item graph : NormativeGraph;
			in item projection : ProjectionGraph;
			in item reportGraph : ReportGraph;
			in item sourceGraphs : SourceGraph[0..*];
			out item dataset : HolonDataset;
		}
		action buildVersionHolon {
			doc /* `weft.holons.build_version_holon`, with the profile's shapes and the project's policy shapes */
			in item configuration : ProjectConfiguration = DeriveThread::configuration;
			in item graph : NormativeGraph;
			out item dataset : VersionHolonDataset;
		}
		action validatePolicy {
			doc /* `weft.service.validate` */
			in item dataset : VersionHolonDataset;
			out item result : ValidationReport;
		}
		action runIntent {
			doc /* `weft.runner.run_intent` */
			in item dataset : HolonDataset;
			out item result : IntentResult;
		}
		action renderReport {
			doc /* `weft.report.report` and `weft.report.render_report` */
			in item dataset : HolonDataset;
			out item result : ThreadReport;
		}

		flow from exportModel.elements to deriveNormativeGraph.elements;
		flow from exportModel.verdicts to deriveProjection.verdicts;
		flow from deriveNormativeGraph.graph to deriveProjection.graph;
		flow from deriveNormativeGraph.graph to readSources.graph;
		flow from deriveNormativeGraph.graph to buildHolons.graph;
		flow from deriveNormativeGraph.graph to buildVersionHolon.graph;
		flow from deriveProjection.projection to buildHolons.projection;
		flow from deriveProjection.reportGraph to buildHolons.reportGraph;
		flow from readSources.graphs to buildHolons.sourceGraphs;
		flow from buildVersionHolon.dataset to validatePolicy.dataset;
		flow from buildHolons.dataset to runIntent.dataset;
		flow from buildHolons.dataset to renderReport.dataset;
	}
}

package Weft {
	private import WeftArchitecture::*;

	part sysmlToolkit : SysmlToolkit;
	part holonic : Holonic;

	part configuration : ConfigurationModule;
	part vocabulary : VocabularyModule;
	part markdown : MarkdownModule;
	part junit : JunitModule;
	part measurement : MeasurementScript;
	part schemaTable : SchemaTableScript;

	part <'weft.repository'> repository : Repository;
	part <'weft.toolkitBuild'> toolkitBuild : ToolkitBuild;
	part <'weft.handoffHook'> handoffHook : HandoffHook;
	part <'weft.identityPatches'> identityPatches : IdentityPatches;
	part <'weft.profile'> profile : Profile;
	part <'weft.derivation'> derivation : Derivation;
	part <'weft.projection'> projection : Projection;
	part <'weft.dictionaryAdapter'> dictionaryAdapter : DictionaryAdapter;
	part <'weft.testInventoryAdapter'> testInventoryAdapter : TestInventoryAdapter;
	part <'weft.testResultAdapter'> testResultAdapter : TestResultAdapter;
	part <'weft.issueAdapter'> issueAdapter : IssueAdapter;
	part <'weft.holons'> holons : Holons;
	part <'weft.validation'> validation : Validation;
	part <'weft.intentRunner'> intentRunner : IntentRunner;
	part <'weft.reports'> reports : Reports;
	part <'weft.mcpService'> mcpService : McpService;
	part <'weft.cli'> cli : Cli;
	part <'weft.ontologyExport'> ontologyExport : OntologyExport;
	part <'weft.derivedShapes'> derivedShapes : DerivedShapes;

	interface : ToolkitUse connect sysmlToolkit.bindings to derivation.toolkit;
	interface : ToolkitUse connect sysmlToolkit.bindings to mcpService.toolkit;
	interface : HolonicUse connect holonic.api to holons.holonic;
	interface : HolonicUse connect holonic.api to validation.holonic;
	interface : HolonicUse connect holonic.api to intentRunner.holonic;
	interface : HolonicUse connect holonic.api to reports.holonic;
	interface : NormativeGraphContract connect derivation.normativeGraph to projection.normativeGraph;
	interface : NormativeGraphContract connect derivation.normativeGraph to holons.normativeGraph;
	interface : NormativeGraphContract connect derivation.normativeGraph to dictionaryAdapter.normativeGraph;
	interface : NormativeGraphContract connect derivation.normativeGraph to testInventoryAdapter.normativeGraph;
	interface : NormativeGraphContract connect derivation.normativeGraph to mcpService.normativeGraph;
	interface : ClaimVerdictsContract connect derivation.verdicts to projection.verdicts;
	interface : ProjectionContract connect projection.projectionGraphs to holons.projectionGraphs;
	interface : SourceGraphContract connect dictionaryAdapter.records to holons.dictionary;
	interface : SourceGraphContract connect testInventoryAdapter.records to holons.testInventory;
	interface : SourceGraphContract connect testResultAdapter.records to holons.testResults;
	interface : SourceGraphContract connect issueAdapter.records to holons.issues;
	interface : HolonsContract connect holons.dataset to validation.dataset;
	interface : HolonsContract connect holons.dataset to intentRunner.dataset;
	interface : HolonsContract connect holons.dataset to reports.dataset;
	interface : HolonsContract connect holons.dataset to mcpService.dataset;
	interface : HolonsContract connect holons.dataset to cli.dataset;
	interface : ValidationContract connect validation.result to mcpService.validation;
	interface : ValidationContract connect validation.result to cli.validation;
	interface : IntentResultContract connect intentRunner.result to mcpService.intentResult;
	interface : ReportContract connect reports.result to cli.report;
}
