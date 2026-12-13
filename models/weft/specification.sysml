package SpecificationConcepts {
	private import ScalarValues::*;

	doc /* The concepts of a specl specification that neither SysML v2 nor the Weft profile defines. Weft's report and validation read none of them; the normative graph carries them. */

	enum def PriorityKind {
		enum MUST;
		enum SHOULD;
	}

	enum def ImplementationKind {
		enum 'not-started';
		enum 'in-progress';
		enum implemented;
		enum verified;
	}

	metadata def SpecificationRecord {
		doc /* The front matter of the specification. */
		attribute specId : String;
		attribute title : String;
		attribute specBase : String;
		attribute version : String;
		attribute status : String;
		attribute authors : String[1..*];
		attribute created : String;
	}

	metadata def SpecItem {
		doc /* The priority, implementation, and constrains annotations of a requirement, as written. */
		attribute priority : PriorityKind;
		attribute implementation : ImplementationKind;
		attribute constrains : String[0..*];
	}

	metadata def Labels {
		doc /* The prefLabel and altLabel annotations of a persona or an agent. */
		attribute prefLabel : String;
		attribute altLabel : String[0..*];
	}

	part def Persona {
		doc /* Who a user story is about. */
	}

	part def Agent {
		doc /* Who is accountable for an item. */
	}

	item def DesignConsideration;
}

package <'weft-001'> WeftSpecification {
	private import ScalarValues::*;
	private import SpecificationConcepts::*;

	@SpecificationRecord {
		specId = "weft-001";
		title = "Weft, a SysML v2 digital thread with git as the record";
		specBase = "https://zwelz3.github.io/weft/spec.ttl#";
		version = "0.0.3";
		status = "draft";
		authors = "zwelz3";
		created = "2026-12-03";
	}

	doc Intent /* Weft derives a digital thread from a SysML v2 model kept as textual notation in git. It parses and checks the model with sysml-toolkit, derives a normative RDF graph and a projection from it, organizes the graphs and their sources as holons with holonic, validates project policy with SHACL, and serves what one process needs from the model to a person or an agent through intents. */
	doc Purpose /* This specification states what Weft builds, as requirements with acceptance criteria and an implementation status, so that the build issues cite items rather than restating them and progress is computed from the items. The accepted decisions are in `docs/decisions/`, the open questions in `docs/OPEN-QUESTIONS.md`, and the briefs each requirement group comes from in `docs/plans/`. A requirement states what is built; the reasons are in the decision it cites (AGENTS.md rule 2). */

	package 'Design Considerations' {
		item <'DN1'> : DesignConsideration {
			doc /* Normative graph (R2). The normative graph is the model's content as RDF, derived from the SysML v2 API JSON that sysml-toolkit emits. `docs/graph-contract.md` states its IRIs and triples; spike 1 prototyped the derivation in `spike/normative/`. */
		}

		item <'DN2'> : DesignConsideration {
			doc /* Projection (R3). The projection restates the normative graph in the thread's own vocabulary, which the queries and reports read. It occupies the version holon's projection layer, which holonic defines as the data a holon offers to other holons, and a portal without `cga:sourceLayer` reads it (decision 0010). Spike 1 prototyped it in `spike/projection/`. */
		}

		item <'DN3'> : DesignConsideration {
			doc /* Profile (R4). The profile is the SysML v2 library package that marks the element kinds the thread tracks and carries trace links (`docs/plans/profile-brief.md`, zwelz3/weft#21). */
		}

		item <'DN4'> : DesignConsideration {
			doc /* Adapters (R5). An adapter turns a source outside the model into a source holon. The stand-in data is under `data/fprime-comccsds/`. */
		}

		item <'DN5'> : DesignConsideration {
			doc /* Holons (R6). Decision 0010 places each recorded ref's derived graphs in a version holon and the project's description in one model holon, which reaches the version and source holons through portals. */
		}

		item <'DN6'> : DesignConsideration {
			doc /* Intents (R7). An intent is a SHACL shape graph of what a consumer must hold to carry out one process, with one CONSTRUCT query per input, run in an ephemeral working holon (decision 0010, `docs/plans/intent-examples.md`). */
		}

		item <'DN7'> : DesignConsideration {
			doc /* Reports (R8). Each report is a set of SPARQL queries over the version holon's projection graphs (the projection and the report graph, decision 0016) and the adapter holons, rendered by a command on a git checkout (`docs/plans/adopter-capabilities.md`, capability C4). */
		}

		item <'DN8'> : DesignConsideration {
			doc /* MCP service (R9). One local MCP service gives an agent a capture direction (write and check the model) and a serve direction (run intents) (`docs/plans/mcp-service.md`). A decision record fixes the tool contract, transport, write scope, and packaging before its code. */
		}

		item <'DN9'> : DesignConsideration {
			doc /* Toolkit identity patch series (R11). `docs/plans/toolkit-identity-patch.md` states the series. Identity follows the source text, so an element keeps its id across edits that do not change it. */
		}
	}

	package 'User Stories' {
		use case <'US1'> {
			doc /* As a systems engineer, I edit the SysML v2 text in a pull request and see the policy violations and the changed thread before the change merges. */
			actor role : Personas::'P1';
			comment benefit /* the model is reviewed like code and its trace links are checked at review time */
			comment acceptance1 /* Given a pull request that removes a requirement's verification, when CI runs, then the report names the requirement and the check fails. */
		}

		use case <'US2'> {
			doc /* As a developer working with an agent, I give the agent the verification task for a requirement and it receives only what the task needs, checked for completeness, with the commit it read. */
			actor role : Personas::'P2';
			comment benefit /* the agent works from reviewed requirements and interfaces rather than from a prompt */
			comment acceptance1 /* Given the verification task intent on SVC-COMQUEUE-013, when the agent calls `run_intent`, then it receives the requirement, the component, its four channels, and its tests, with provenance. */
		}

		use case <'US3'> {
			doc /* As a program lead, I render the traceability matrix and gap analysis from a tag without a server. */
			actor role : Personas::'P3';
			comment benefit /* reports reflect the reviewed record and need no infrastructure */
			comment acceptance1 /* Given a checkout at a tag, when the reports are rendered, then they run without network access and name the tag's commit. */
		}
	}

	package Personas {
		part def <'P1'> :> Persona {
			doc /* Systems engineer */
			@Labels { prefLabel = "systems engineer"; }
		}

		part def <'P2'> :> Persona {
			doc /* Software developer */
			@Labels { prefLabel = "software developer"; altLabel = "agent operator"; }
		}

		part def <'P3'> :> Persona {
			doc /* Program lead */
			@Labels { prefLabel = "program lead"; }
		}
	}

	package Agents {
		part def <'AG1'> :> Agent {
			doc /* Zach Welz */
			@Labels { prefLabel = "zwelz3"; }
		}
	}
}
