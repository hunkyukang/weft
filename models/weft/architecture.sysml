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
		enum mcp;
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

	part def SysmlToolkit {
		doc /* sysml-toolkit, a dependency built from source (decision 0002). Not a component of Weft. */
		port bindings : ToolkitBindings;
	}

	part def Holonic {
		doc /* holonic, a dependency installed from PyPI (decision 0003). Not a component of Weft. */
		port api : HolonicApi;
	}

	part def <'Weft.Repository'> Repository {
		@Component { bearer = information; }
		doc /* The git repository zwelz3/weft: its documents, decision records, and pins. */
	}

	part def <'Weft.ToolkitBuild'> ToolkitBuild {
		@Component { bearer = information; }
		doc /* `scripts/build_toolkit.py`. */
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
		doc /* `weft.profile`, `src/weft/library/WeftProfile.sysml`, and `src/weft/shapes/weft-profile.ttl`. */
	}

	part def <'Weft.Derivation'> Derivation {
		@Component { bearer = information; }
		doc /* `weft.normative`, with `weft.toolkit`, `weft.metamodel`, and `weft.configuration`, and with `weft.versions` and `weft.refs`, which derive each recorded ref from its commit. */
		port configuration : ConfigurationFile;
		port toolkit : ~ToolkitBindings;
		port normativeGraph : NormativeGraphOutput;
	}

	part def <'Weft.Projection'> Projection {
		@Component { bearer = information; }
		doc /* `weft.projection`, with the CONSTRUCT queries of `src/weft/construct/` and `weft.vocabulary`. */
		port normativeGraph : ~NormativeGraphOutput;
		port projectionGraphs : ProjectionOutput;
	}

	part def <'Weft.DictionaryAdapter'> DictionaryAdapter {
		@Component { bearer = information; }
		doc /* `weft.adapters.read_dictionary`. */
		port records : SourceGraphOutput;
	}

	part def <'Weft.TestInventoryAdapter'> TestInventoryAdapter {
		@Component { bearer = information; }
		doc /* `weft.adapters.read_test_inventory`. */
		port records : SourceGraphOutput;
	}

	part def <'Weft.TestResultAdapter'> TestResultAdapter {
		@Component { bearer = information; }
		doc /* `weft.adapters.read_test_results`. */
		port records : SourceGraphOutput;
	}

	part def <'Weft.IssueAdapter'> IssueAdapter {
		@Component { bearer = information; }
		doc /* Not built. `weft.adapters` holds no issue adapter. */
		port records : SourceGraphOutput;
	}

	part def <'Weft.Holons'> Holons {
		@Component { bearer = information; }
		doc /* `weft.holons`, with `weft.sources`, which reads each configured source through its adapter. */
		port configuration : ConfigurationFile;
		port normativeGraph : ~NormativeGraphOutput;
		port projectionGraphs : ~ProjectionOutput;
		port dictionary : ~SourceGraphOutput;
		port testInventory : ~SourceGraphOutput;
		port testResults : ~SourceGraphOutput;
		port holonic : ~HolonicApi;
		port dataset : HolonsOutput;
	}

	part def <'Weft.Validation'> Validation {
		@Component { bearer = information; }
		doc /* No module of its own: `weft.service.validate` and `weft.runner.run_intent` call holonic's membrane validation on the policy boundary `weft.holons` registers from the shapes `weft.versions.policy_at` reads. */
		port dataset : ~HolonsOutput;
		port holonic : ~HolonicApi;
	}

	part def <'Weft.IntentRunner'> IntentRunner {
		@Component { bearer = information; }
		doc /* `weft.runner`, with `weft.intent` and the intents of `src/weft/intents/`. */
		port dataset : ~HolonsOutput;
		port holonic : ~HolonicApi;
	}

	part def <'Weft.Reports'> Reports {
		@Component { bearer = information; }
		doc /* `weft.report`, with the SELECT queries of `src/weft/queries/`. */
		port dataset : ~HolonsOutput;
		port holonic : ~HolonicApi;
	}

	part def <'Weft.McpService'> McpService {
		@Component { bearer = information; }
		doc /* `weft.service`. */
		port tools : McpTools;
		port toolkit : ~ToolkitBindings;
	}

	part def <'Weft.Cli'> Cli {
		@Component { bearer = information; }
		doc /* `weft.cli`. */
		port commandLine : CommandLine;
	}

	part def <'Weft.OntologyExport'> OntologyExport {
		@Component { bearer = information; }
		doc /* `weft.ontology`, which exports the classes and object properties of one library package. */
	}

	part def <'Weft.DerivedShapes'> DerivedShapes {
		@Component { bearer = information; }
		doc /* Not built. No module derives shapes from a model's definitions. */
	}

	#Process action def <'Weft.DeriveThread'> DeriveThread {
		doc /* What `weft report` and the service's `validate` and `run_intent` run for a recorded ref, in the order `weft.cli.run_report` calls it. */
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
			out item projection : ProjectionGraph;
			out item reportGraph : ReportGraph;
		}
		action readSources {
			doc /* `weft.sources.read_sources` */
			in item configuration : ProjectConfiguration = DeriveThread::configuration;
			out item graphs : SourceGraph[0..*];
		}
		action buildHolons {
			doc /* `weft.holons.build_holons` */
			in item graph : NormativeGraph;
			in item projection : ProjectionGraph;
			in item reportGraph : ReportGraph;
			in item sourceGraphs : SourceGraph[0..*];
			out item dataset : HolonDataset;
		}
		action validatePolicy {
			doc /* `weft.service.validate` */
			in item dataset : HolonDataset;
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
		flow from deriveNormativeGraph.graph to buildHolons.graph;
		flow from deriveProjection.projection to buildHolons.projection;
		flow from deriveProjection.reportGraph to buildHolons.reportGraph;
		flow from readSources.graphs to buildHolons.sourceGraphs;
		flow from buildHolons.dataset to validatePolicy.dataset;
		flow from buildHolons.dataset to runIntent.dataset;
		flow from buildHolons.dataset to renderReport.dataset;
	}
}

package Weft {
	private import WeftArchitecture::*;

	part sysmlToolkit : SysmlToolkit;
	part holonic : Holonic;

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
	interface : ProjectionContract connect projection.projectionGraphs to holons.projectionGraphs;
	interface : SourceGraphContract connect dictionaryAdapter.records to holons.dictionary;
	interface : SourceGraphContract connect testInventoryAdapter.records to holons.testInventory;
	interface : SourceGraphContract connect testResultAdapter.records to holons.testResults;
	interface : HolonsContract connect holons.dataset to validation.dataset;
	interface : HolonsContract connect holons.dataset to intentRunner.dataset;
	interface : HolonsContract connect holons.dataset to reports.dataset;
}
