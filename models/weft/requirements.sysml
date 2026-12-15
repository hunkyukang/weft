package WeftRequirements {
	private import ScalarValues::*;
	private import VerificationCases::*;
	private import WeftProfile::*;
	private import SpecificationConcepts::*;

	package <'R1'> 'Repository and build' {
		requirement <'R1.1'> {
			doc /* Every dependency resolved from source MUST be pinned by commit, and the pins MUST agree across the decisions, `toolkit/pins.toml`, `pyproject.toml`, `pixi.toml`, and `docs/VERSIONS.md` (AGENTS.md rule 12). */
			comment acceptance1 /* Given a checkout, when the pin tests run, then they fail if any pin in one artifact differs from the same pin in another. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Repository";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_pins.py::test_toolkit_and_library_pins_agree",
					"test:src/weft/test/test_pins.py::test_ci_and_the_build_script_read_the_pin_file"
				);
			}
		}

		requirement <'R1.2'> {
			doc /* One script MUST build the sysml-toolkit bindings from the pinned commit with the patch series in `toolkit/patches/` applied in name order, and CI and local builds MUST both use it (decision 0011). */
			comment acceptance1 /* Given the pin file and an empty patch series, when `scripts/build_toolkit.py` runs, then it produces a wheel of the toolkit at the pinned commit. */
			comment acceptance2 /* Given a patch that does not apply, when the script runs, then it exits non-zero and names the patch. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "ToolkitBuild";
			}
			@VerificationMethod { kind = (VerificationMethodKind::test, VerificationMethodKind::inspect); }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_build_toolkit.py::test_a_stale_patch_is_named_with_gits_message",
					"test:src/weft/test/test_build_toolkit.py::test_the_build_fetches_the_pinned_commit_and_checks_the_library_pin",
					"test:src/weft/test/test_build_toolkit.py::test_the_build_applies_the_patches_in_name_order_before_maturin",
					"test:src/weft/test/test_build_toolkit.py::test_ci_and_the_pixi_task_build_the_bindings_with_the_script",
					"test:src/weft/test/test_package.py::test_the_installed_bindings_are_built_with_the_patch_series",
					"test:src/weft/test/test_package.py::test_the_installed_bindings_are_the_release_the_versions_table_names"
				);
				decidedBy = "decision:0011";
			}
		}

		requirement <'R1.3'> {
			doc /* The handoff hook MUST rewrite the generated repository-state block of `.claude/handoff.md` from git and keep every other line (AGENTS.md rule 17). */
			comment acceptance1 /* Given a handoff file with notes and a stale state block, when the hook runs, then the notes survive and the state block reflects the checkout. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HandoffHook";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_handoff.py::test_notes_survive_and_state_is_rewritten",
					"test:src/weft/test/test_handoff.py::test_text_outside_the_generated_block_survives"
				);
			}
		}

		requirement <'R1.4'> {
			doc /* Documents in the repository MUST NOT state that an information content entity bears a role; a role inheres in the material entity that carries the information content entity's concretization (decision 0005). */
			comment acceptance1 /* Given the decision records and plans, when the role check runs, then every sentence that has an information content entity bear a role either states the concretization path or rejects the claim. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Repository";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_bfo_roles.py::test_no_document_has_an_ice_bear_a_role",
					"test:src/weft/test/test_bfo_roles.py::test_concretization_axioms_route_through_inherence"
				);
				decidedBy = "decision:0005";
			}
		}

		requirement <'R1.5'> {
			doc /* Every check, derivation, validation, and intent run MUST resolve shapes, vocabularies, and libraries from the installed package or the checkout, with no network request (AGENTS.md rule 9). */
			comment acceptance1 /* Given a checkout and an installed package with network access disabled, when the full test suite runs, then every test that derives, validates, or runs an intent passes. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'not-started';
				constrains = (
					"Derivation",
					"Validation",
					"IntentRunner"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:47";
			}
		}

		requirement <'R1.6'> {
			doc /* The documentation build MUST include the pages `weft docs` writes for each directory of `models/` that holds a `weft.toml`, at the commit the documentation is built from, with no network request. When the bindings, a standard library, git, or a recorded commit is absent, the build MUST state what is absent on the models' index page and MUST build every other page; and CI MUST fail when a model's pages are not generated (zwelz3/weft#156; AGENTS.md rule 9). */
			comment acceptance1 /* Given a checkout with the bindings and a standard library, when the pages are generated, then the profile corpus has an index at the checkout's `HEAD` and one page per package. */
			comment acceptance2 /* Given an environment without the bindings, when the pages are generated, then the models' index page states that the bindings are not installed, the `weft.toml` reference is written, the script exits with status 0, and with `WEFT_DOCS_REQUIRE_MODELS` set it exits with status 1. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Repository";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_build_docs_pages.py::test_a_model_is_a_directory_of_models_that_holds_a_configuration",
					"test:src/weft/test/test_build_docs_pages.py::test_the_index_lists_each_generated_model_and_states_each_note",
					"test:src/weft/test/test_build_docs_pages.py::test_without_the_bindings_the_index_says_so_and_the_other_pages_build",
					"test:src/weft/test/test_build_docs_pages.py::test_without_a_standard_library_the_index_names_the_ways_to_get_one",
					"test:src/weft/test/test_build_docs_pages.py::test_the_pages_of_the_profile_corpus_are_those_of_the_checkouts_head",
					"test:src/weft/test/test_build_docs_pages.py::test_a_recorded_commit_the_history_lacks_is_named_and_the_other_pages_build",
					"test:src/weft/test/test_build_docs_pages.py::test_without_git_the_index_says_so",
					"test:src/weft/test/test_build_docs_pages.py::test_the_clone_is_at_the_checkouts_head_with_each_recorded_branch_at_it"
				);
			}
		}
	}

	package <'R2'> 'Normative graph' {
		requirement <'R2.1'> {
			doc /* Weft MUST derive the normative graph from sysml-toolkit's JSON for a project, typing each element by the class IRI the toolkit's own JSON Schema gives its metaclass. */
			comment acceptance1 /* Given the stand-in model, when the derivation runs, then every element in the toolkit's JSON appears once in the graph with an `rdf:type` equal to its metaclass's schema `$id`. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Derivation";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_normative.py::test_every_element_is_typed_by_its_metaclass_schema_id",
					"test:src/weft/test/test_metamodel.py::test_every_metaclass_is_typed_in_the_sysml_namespace"
				);
			}
		}

		requirement <'R2.2'> {
			doc /* The derivation MUST decide each reference-valued property's range from the toolkit's JSON Schema before emitting it, emit references only as IRIs, and fail on a property whose range it cannot decide (AGENTS.md rule 5). */
			comment acceptance1 /* Given the stand-in model, when the derivation runs, then no reference-valued property is emitted as a literal and the range-gap report is empty. */
			comment acceptance2 /* Given a JSON element whose property has no schema range, when the derivation runs, then it fails and names the metaclass and property. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Derivation";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_normative.py::test_no_reference_valued_property_is_emitted_as_a_literal",
					"test:src/weft/test/test_normative.py::test_a_reference_with_no_schema_range_fails_naming_metaclass_and_property",
					"test:src/weft/test/test_normative.py::test_a_literal_where_the_schema_declares_a_reference_fails"
				);
			}
		}

		requirement <'R2.3'> {
			doc /* The derivation MUST mint an element's IRI under the base the configuration names for the library package that owns it (or, for a source's root namespace and the elements it owns outside the package, the library package the source belongs to as a whole, which is the case when the owned relationships of its root namespace, other than imports and the memberships of comments and documentation, are exactly one membership, whose owned member is a library package), or for the project when no library package owns it, mint requirement IRIs from declared short names, keep OMG's identifiers for standard-library elements, and never invent a base (decision 0009, AGENTS.md rule 4). */
			comment acceptance1 /* Given a configuration naming a project base and a library package base, when the derivation runs, then every element of the library package has an IRI starting with the package's base, every other project element's IRI starts with the project's base except that the IRIs of the root namespace of a source that belongs to a library package as a whole, and of the elements that root namespace owns outside the package, start with that package's base, and every requirement with a declared short name is minted from it. */
			comment acceptance2 /* Given a project with no configured base, when the derivation runs, then it fails and mints nothing. */
			comment acceptance3 /* Given a source whose root namespace owns an import or a comment and one library package, when the derivation runs, then the root namespace's IRI starts with the package's base; given a source whose root namespace also owns a part definition, a package, or an alias, then it starts with the project's base. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Derivation";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_normative.py::test_every_element_is_minted_under_its_project_or_library_packages_base",
					"test:src/weft/test/test_profile.py::test_the_profiles_elements_have_one_iri_in_every_project",
					"test:src/weft/test/test_normative.py::test_requirements_are_minted_from_declared_short_names",
					"test:src/weft/test/test_normative.py::test_the_fprime_models_requirements_are_minted_from_declared_short_names",
					"test:src/weft/test/test_normative.py::test_concerns_are_minted_from_declared_short_names",
					"test:src/weft/test/test_normative.py::test_a_standard_library_reference_keeps_omgs_identifier",
					"test:src/weft/test/test_normative.py::test_a_project_without_a_configured_base_fails_and_mints_nothing",
					"test:src/weft/test/test_normative.py::test_a_source_holding_one_library_package_with_imports_or_comments_belongs_to_it",
					"test:src/weft/test/test_normative.py::test_a_source_holding_a_library_package_and_another_member_belongs_to_the_project",
					"test:src/weft/test/test_normative.py::test_the_fprime_models_root_namespaces_take_the_base_of_a_sole_library_package",
					"test:src/weft/test/test_normative.py::test_a_membership_owning_a_library_package_and_another_element_holds_no_sole_package"
				);
				decidedBy = "decision:0009";
			}
		}

		requirement <'R2.4'> {
			doc /* The derivation SHOULD pass the toolkit a project-relative source name for each file, so that the same project checked out at two paths derives the same element IRIs (`docs/plans/toolkit-identity-patch.md`, What changes in Weft). The source name is the file's path relative to the project root with `/` separators, and the file is read with LF line ends (`docs/graph-contract.md`, IRI minting; OQ2). */
			comment acceptance1 /* Given one project checked out at two absolute paths, when each is derived, then the two graphs are isomorphic. */
			@SpecItem {
				priority = PriorityKind::SHOULD;
				implementation = ImplementationKind::verified;
				constrains = "Derivation";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_toolkit.py::test_one_project_at_two_checkout_locations_derives_isomorphic_graphs",
					"test:src/weft/test/test_toolkit.py::test_line_ends_and_a_byte_order_mark_do_not_change_the_derived_graph"
				);
			}
		}

		requirement <'R2.5'> {
			doc /* The derivation MUST represent `ownedRelationship` as an `rdf:List` in the metamodel's order, and SHOULD decide the representation of every other ordered property from the KerML metamodel rather than an allowlist (OQ7). */
			attribute acceptance1 : String = "Given an element with three owned relationships, when the derivation runs, then a SPARQL query over `rdf:rest*/rdf:first` returns them in source order.";
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = "Derivation";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_normative.py::test_owned_relationships_are_an_rdf_list_in_source_order",
					"test:src/weft/test/test_normative.py::test_only_owned_relationship_is_an_rdf_list"
				);
			}
		}

		requirement <'R2.6'> {
			doc /* The derivation MUST mint each class or property exported from a library package under the base configured for that library package, in the configuration shipped with the package, and MUST fail on a library package with no configured base with an error that names the missing setting (decision 0009). */
			comment acceptance1 /* Given a library package whose configuration names a base, when its classes and properties are exported, then every exported IRI starts with that base. */
			comment acceptance2 /* Given a library package with no configured base, when the derivation runs, then it fails and the error names the missing setting. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Derivation",
					"OntologyExport"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_ontology.py::test_every_exported_iri_starts_with_the_library_packages_base",
					"test:src/weft/test/test_ontology.py::test_the_fprime_models_nested_library_package_mints_its_classes_under_its_own_base",
					"test:src/weft/test/test_ontology.py::test_a_library_package_with_no_base_fails_naming_the_setting"
				);
				decidedBy = "decision:0009";
			}
		}
	}

	package <'R3'> Projection {
		requirement <'R3.1'> {
			doc /* Weft MUST derive the projection terms that are graph patterns over the normative graph by CONSTRUCT queries kept as `.rq` files, one per term group, and MUST take `proj:verdict` from sysml-toolkit's `verify` result for each satisfy claim; the verdict is not derived by a query (`docs/graph-contract.md`, Projection vocabulary). */
			comment acceptance1 /* Given the normative graph of the stand-in model, when the projection runs, then every requirement, component, satisfy claim, and verification link in the model appears in the projection. */
			comment acceptance2 /* Given a satisfy claim that sysml-toolkit's `verify` decides, when the projection runs, then the claim carries that verdict as `proj:verdict`, and a verdict that matches no claim, or that differs from another verdict for the same claim, is attached to none and is reported. */
			comment acceptance3 /* Given a satisfy claim, when a member is inserted above it in its package, then the claim's IRI in the projection, which is minted from the IRIs of its requirement and its satisfying element, is unchanged (decision 0008). */
			comment acceptance4 /* Given the normative graph of a model, when the projection runs, then each report term of decision 0016 is emitted in the report graph and in no other graph, and the report graph shares no term with the projection graph but `proj:shortName`. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Projection";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:105",
					"issue:106",
					"issue:114"
				);
				validatedBy = (
					"test:src/weft/test/test_projection.py::test_every_requirement_component_claim_and_verification_appears",
					"test:src/weft/test/test_projection.py::test_each_claim_carries_the_verdict_verify_gives_it",
					"test:src/weft/test/test_projection.py::test_the_corpus_claims_carry_a_satisfied_and_a_violated_verdict",
					"test:src/weft/test/test_projection.py::test_a_verdict_for_no_claim_or_differing_for_one_claim_is_attached_to_none_and_reported",
					"test:src/weft/test/test_projection.py::test_a_claims_iri_is_minted_from_its_two_ends_and_survives_an_insertion_above_it",
					"test:src/weft/test/test_projection.py::test_two_identical_satisfy_claims_are_one_claim_with_one_verdict",
					"test:src/weft/test/test_projection.py::test_a_claims_iri_escapes_each_end_as_a_name",
					"test:src/weft/test/test_projection.py::test_the_projection_of_the_pump_model_and_the_corpus_holds_their_named_terms",
					"test:src/weft/test/test_projection.py::test_a_concern_is_a_requirement_of_the_projection",
					"test:src/weft/test/test_projection.py::test_the_thread_queries_count_a_concern_as_a_requirement",
					"test:src/weft/test/test_projection.py::test_a_component_is_a_part_usage_with_the_component_stereotype_or_a_specialization_of_it",
					"test:src/weft/test/test_projection.py::test_a_negated_claim_is_no_satisfy_claim_and_its_verdict_is_reported",
					"test:src/weft/test/test_projection.py::test_each_projection_term_but_the_short_name_is_constructed_by_one_query",
					"test:src/weft/test/test_projection.py::test_the_thread_queries_answer_on_each_models_projection",
					"test:src/weft/test/test_toolkit.py::test_export_gives_each_satisfy_claim_the_verdict_verify_gives_it",
					"test:src/weft/test/test_projection.py::test_the_report_graph_of_the_corpus_and_the_report_fixtures_holds_their_report_terms",
					"test:src/weft/test/test_projection.py::test_the_report_graph_restates_every_trace_link_of_the_normative_graph",
					"test:src/weft/test/test_projection.py::test_a_dependency_the_profiles_trace_kind_annotates_is_a_trace_dependency_with_its_ends",
					"test:src/weft/test/test_projection.py::test_each_thread_requirement_carries_its_documentation_text",
					"test:src/weft/test/test_projection.py::test_the_report_graph_labels_each_element_a_report_term_or_a_claim_names",
					"test:src/weft/test/test_projection.py::test_the_report_graph_shares_only_the_short_name_with_the_projection_graph",
					"test:src/weft/test/test_projection.py::test_a_verification_cases_subject_bound_to_a_feature_is_its_case_subject",
					"test:src/weft/test/test_projection.py::test_comqueues_tests_are_reached_from_the_component_through_its_verification_case"
				);
			}
		}

		requirement <'R3.2'> {
			doc /* Every term of Weft's own vocabulary (the projection terms, the profile terms, the adapter terms, and the model holon's terms) MUST take its namespace from one definition in the repository and MUST be labeled draft until the namespace is chosen (decision 0009, decision 0010, OQ15). The namespace is undecided, and this requirement is blocked on zwelz3/weft#15, which records the choice. The namespaces spike 1 used are not part of the contract and are not that choice (`docs/graph-contract.md`, Projection vocabulary). */
			comment acceptance1 /* Given every vocabulary file Weft ships, when its terms are read, then every term in Weft's own vocabulary carries a draft status annotation. */
			comment acceptance2 /* Given the one definition of the namespace and every vocabulary, shape, and query file Weft ships, when the namespace test runs, then it fails if a file states a namespace for Weft's own terms that differs from the definition. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = (
					"Projection",
					"Profile",
					"Holons",
					"DictionaryAdapter",
					"TestInventoryAdapter",
					"TestResultAdapter",
					"IssueAdapter"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:114";
				validatedBy = (
					"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
					"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
					"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition"
				);
				decidedBy = (
					"decision:0009",
					"decision:0010"
				);
			}
		}

		requirement <'R3.3'> {
			doc /* The projection MUST emit `proj:verifiedBy` from a requirement to each verification case that verifies it (`docs/plans/intent-examples.md`, Candidate intents). The projection types the case `proj:VerificationCase`, a triple that version 0.5.0 of `docs/graph-contract.md` adds to the contract (AGENTS.md rule 3). */
			comment acceptance1 /* Given a requirement verified inside the objective of a verification case, when the projection runs, then the requirement has a `proj:verifiedBy` link to that case. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Projection";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_projection.py::test_a_requirement_verified_in_an_objective_is_verified_by_the_case",
					"test:src/weft/test/test_projection.py::test_every_verification_case_is_typed",
					"test:src/weft/test/test_projection.py::test_a_verify_in_an_objective_of_a_case_that_verifies_nothing_links_no_verification_case"
				);
			}
		}
	}

	package <'R4'> Profile {
		requirement <'R4.1'> {
			doc /* Weft MUST ship `src/weft/library/WeftProfile.sysml` defining the Component, Interface, and Process stereotypes (decisions 0005 to 0007) and the trace metadata, and `sysmlv2 check --strict` MUST pass on the profile and on the corpus model in `models/profile-corpus/` (`docs/plans/profile-brief.md`, Acceptance criteria). The Material artifact stereotype is a candidate in that brief and is defined when its row is decided. */
			comment acceptance1 /* Given the profile package, when `sysmlv2 check --strict` runs on it, then it reports no error. */
			comment acceptance2 /* Given the corpus model, when `sysmlv2 check --strict` runs on it, then it reports no error. */
			comment acceptance3 /* Given a dependency annotated with the trace kind as prefix metadata (`#trace dependency a to b;`) and the same dependency with `@Trace;` in its body, when the derivation runs on each, then the two graphs are the same. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Profile";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_profile.py::test_the_profile_passes_the_toolkits_check",
					"test:src/weft/test/test_profile.py::test_the_corpus_model_passes_the_toolkits_check",
					"test:src/weft/test/test_profile.py::test_the_trace_kind_in_a_dependency_body_derives_as_the_prefix_form"
				);
				decidedBy = (
					"decision:0005",
					"decision:0006",
					"decision:0007"
				);
			}
		}

		requirement <'R4.2'> {
			doc /* The trace metadata MUST hold external keys (an issue key, a commit hash, a test identifier), and the derivation MUST resolve each key to an IRI through the project's key configuration and emit the OSLC property as an object property (decision 0013). */
			comment acceptance1 /* Given a requirement whose trace metadata names a test identifier, when the derivation runs, then the graph links the requirement to the test's IRI by `oslc_rm:validatedBy`, the requirement holds no literal for the key, and no trace property holds a literal. */
			comment acceptance2 /* Given a metadata usage of a specialization of the trace metadata, when the derivation runs, then each trace feature's keys are the usage's when the usage gives the feature a value, and otherwise those of the definition that gives it a value and is specialized by no other definition that gives it one. */
			comment acceptance3 /* Given a metadata usage that gives a trace feature no value, and two of its definitions that give the feature different keys, where neither specializes the other and no other definition that gives the feature a value specializes either, when the derivation runs, then it fails with an error that names the usage, the feature, and both definitions. */
			comment acceptance4 /* Given the same metadata usage where the two definitions give the feature the same keys, when the derivation runs, then it emits those keys. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Profile",
					"Derivation"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:64",
					"issue:115"
				);
				validatedBy = (
					"test:src/weft/test/test_profile.py::test_a_test_identifier_links_the_requirement_to_the_tests_iri",
					"test:src/weft/test/test_profile.py::test_a_test_key_on_a_verification_case_links_the_case_by_uses_test_script",
					"test:src/weft/test/test_pytest_plugin.py::test_a_test_the_model_names_the_inventory_and_the_junit_report_hold_is_one_iri",
					"test:src/weft/test/test_configuration.py::test_a_key_kind_states_that_its_keys_hold_pytest_node_ids",
					"test:src/weft/test/test_profile.py::test_the_corpus_emits_every_trace_property_as_an_object_property",
					"test:src/weft/test/test_profile.py::test_a_key_of_an_unconfigured_kind_names_the_setting",
					"test:src/weft/test/test_profile.py::test_trace_links_about_several_elements_link_each_of_them",
					"test:src/weft/test/test_profile.py::test_a_specialization_of_trace_links_emits_its_trace_triples",
					"test:src/weft/test/test_profile.py::test_a_key_bound_in_a_specialization_of_trace_links_is_emitted",
					"test:src/weft/test/test_profile.py::test_an_empty_trace_value_holds_no_key",
					"test:src/weft/test/test_profile.py::test_the_most_specific_definition_binding_a_trace_feature_gives_its_keys",
					"test:src/weft/test/test_profile.py::test_unrelated_definitions_that_bind_different_keys_fail",
					"test:src/weft/test/test_profile.py::test_each_unrelated_definition_is_compared",
					"test:src/weft/test/test_profile.py::test_definitions_in_a_cycle_that_bind_different_keys_fail",
					"test:src/weft/test/test_profile.py::test_unrelated_definitions_that_bind_the_same_keys_agree",
					"test:src/weft/test/test_profile.py::test_a_usage_value_replaces_the_value_of_every_definition",
					"test:src/weft/test/test_profile.py::test_a_cyclic_specialization_of_trace_links_is_traversed_once",
					"test:src/weft/test/test_profile.py::test_a_specializations_own_feature_fails_the_derivation_only_with_a_value"
				);
				decidedBy = "decision:0013";
			}
		}

		requirement <'R4.3'> {
			doc /* Every alignment row the stereotype decisions define MUST have exactly one axiom in `ontology/weft-profile-alignment.ttl`, and every axiom MUST name an existing row. */
			comment acceptance1 /* Given decisions 0005 to 0008 and the alignment file, when the alignment test runs, then it fails on a row with no axiom and on an axiom with no row. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'not-started';
				constrains = "Profile";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:60";
			}
		}

		requirement <'R4.4'> {
			doc /* A model in the repository MUST use every stereotype and every trace property, and a test MUST fail if one is unused (AGENTS.md rule 8). */
			comment acceptance1 /* Given the corpus models, when the coverage test runs, then it fails if any stereotype or trace property appears in none of them. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Profile";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:111";
				validatedBy = "test:src/weft/test/test_profile.py::test_the_corpus_uses_every_stereotype_and_trace_property";
			}
		}

		requirement <'R4.5'> {
			doc /* Every property a profile or policy shape requires at Violation severity MUST be produced from SysML textual notation by the derivation (AGENTS.md rule 7). */
			comment acceptance1 /* Given every shape shipped with Weft, when the satisfiability test runs, then each property required at Violation severity appears in the derivation of the corpus models. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Profile",
					"Derivation"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/weft/test/test_profile.py::test_every_violation_shape_targets_the_corpus_and_the_corpus_conforms";
			}
		}

		requirement <'R4.6'> {
			doc /* Weft MUST ship `src/weft/shapes/weft-profile.ttl` holding the SHACL shapes for the profile's rules, with the severity of each (`docs/plans/profile-brief.md`, Deliverables). The file includes the policy shapes that require a requirement the thread links to to have a declared short name, at Violation severity (decision 0008), and every thread requirement (a requirement other than a verification objective, the requirement a `verify` creates, and a requirement owned by another that has no declared short name of its own) to have a declared short name, a verification method, and a verification case that verifies it, each at Warning severity (`docs/plans/profile-brief.md`, Policy shapes). */
			comment acceptance1 /* Given `src/weft/shapes/weft-profile.ttl`, when its shapes are read, then every shape states a severity. */
			comment acceptance2 /* Given a derived graph with a requirement that has no verification method, when the shapes validate it, then the report names that requirement. */
			comment acceptance3 /* Given a derived graph with a requirement that no verification case verifies, when the shapes validate it, then the report names that requirement. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Profile",
					"Validation"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:111";
				validatedBy = (
					"test:src/weft/test/test_profile.py::test_every_shape_states_a_severity",
					"test:src/weft/test/test_profile.py::test_a_requirement_without_a_verification_method_is_named",
					"test:src/weft/test/test_profile.py::test_a_method_on_the_definition_the_objective_or_a_case_usage_counts",
					"test:src/weft/test/test_profile.py::test_a_requirement_no_case_verifies_is_named",
					"test:src/weft/test/test_profile.py::test_a_requirement_without_a_short_name_is_warned_of",
					"test:src/weft/test/test_profile.py::test_a_nested_requirement_without_a_short_name_is_part_of_its_owners_statement"
				);
				decidedBy = "decision:0008";
			}
		}
	}

	package <'R5'> Adapters {
		requirement <'R5.1'> {
			doc /* A dictionary adapter MUST turn the F Prime dictionary into a source holon whose channels, events, and commands are linked to the component that defines them. */
			comment acceptance1 /* Given the stand-in dictionary, when the adapter runs, then the source holon holds the four drop-count telemetry channels of the component that satisfies SVC-COMQUEUE-013. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "DictionaryAdapter";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:112";
				validatedBy = (
					"test:src/weft/test/test_adapters.py::test_the_dictionary_holds_the_drop_count_channels_of_the_component_satisfying_013",
					"test:src/weft/test/test_adapters.py::test_every_dictionary_entry_is_linked_to_the_part_named_by_its_component_instance",
					"test:src/weft/test/test_adapters.py::test_a_dictionary_entry_is_minted_as_the_target_of_its_key",
					"test:src/weft/test/test_adapters.py::test_the_fprime_data_uses_every_adapter_term_and_each_property_with_its_range",
					"test:src/weft/test/test_holons.py::test_the_dictionary_source_holon_holds_the_drop_count_channels",
					"test:src/weft/test/test_holons.py::test_a_source_read_from_git_holds_the_graph_its_file_gives",
					"test:src/weft/test/test_adapters.py::test_an_adapter_reads_a_documents_contents_as_it_reads_the_file"
				);
			}
		}

		requirement <'R5.2'> {
			doc /* A test inventory adapter MUST turn the test inventory into a source holon in which each test is linked to the requirement identifiers it is tagged with. */
			comment acceptance1 /* Given `trace/tests.csv` from the stand-in data, when the adapter runs, then five tests are linked to SVC-COMQUEUE-013. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "TestInventoryAdapter";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:112";
				validatedBy = (
					"test:src/weft/test/test_adapters.py::test_five_tests_are_tagged_with_svc_comqueue_013",
					"test:src/weft/test/test_adapters.py::test_a_test_has_the_iri_a_validated_by_key_for_it_resolves_to",
					"test:src/weft/test/test_adapters.py::test_the_fprime_data_uses_every_adapter_term_and_each_property_with_its_range",
					"test:src/weft/test/test_holons.py::test_the_test_inventory_source_holon_tags_five_tests_with_svc_comqueue_013",
					"test:src/weft/test/test_pytest_plugin.py::test_collect_only_writes_one_row_per_test_with_its_requirement_markers",
					"test:src/weft/test/test_pytest_plugin.py::test_the_inventory_and_the_junit_report_of_a_run_mint_one_iri_per_test",
					"test:src/weft/test/test_pytest_plugin.py::test_a_test_is_identified_as_pytests_junit_xml_identifies_it",
					"test:src/weft/test/test_pytest_plugin.py::test_two_tests_with_one_junit_identifier_are_refused",
					"test:src/weft/test/test_pytest_plugin.py::test_the_corpus_inventory_is_the_one_the_plugin_writes_for_the_corpus_tests",
					"test:src/weft/test/test_issues.py::test_the_corpus_inventory_tags_each_test_with_a_requirement_of_the_model",
					"test:src/weft/test/test_holons.py::test_a_source_read_from_git_holds_the_graph_its_file_gives",
					"test:src/weft/test/test_adapters.py::test_an_adapter_reads_a_documents_contents_as_it_reads_the_file"
				);
			}
		}

		requirement <'R5.3'> {
			doc /* A test result adapter MUST turn CI test results into a source holon recording each test's latest outcome and the commit it ran at (`docs/plans/intent-examples.md`, Candidate intents). */
			comment acceptance1 /* Given a test report for the five tests of SVC-COMQUEUE-013, when the adapter runs, then each test's outcome and commit are in the source holon. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "TestResultAdapter";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:112",
					"issue:115"
				);
				validatedBy = (
					"test:src/weft/test/test_adapters.py::test_each_tagged_test_has_its_outcome_and_commit",
					"test:src/weft/test/test_adapters.py::test_a_junit_report_gives_each_test_its_outcome",
					"test:src/weft/test/test_adapters.py::test_two_reports_of_one_test_at_two_commits_give_two_results_of_the_test_a_key_names",
					"test:src/weft/test/test_adapters.py::test_a_result_has_the_start_time_its_report_gives_with_a_utc_offset",
					"test:src/weft/test/test_report.py::test_the_corpus_keys_inventory_and_reports_meet_on_each_test_the_model_names",
					"test:src/weft/test/test_adapters.py::test_the_fprime_data_uses_every_adapter_term_and_each_property_with_its_range",
					"test:src/weft/test/test_holons.py::test_the_test_result_source_holon_holds_each_tests_outcome_and_commit",
					"test:src/weft/test/test_holons.py::test_a_source_read_from_git_holds_the_graph_its_file_gives",
					"test:src/weft/test/test_adapters.py::test_an_adapter_reads_a_documents_contents_as_it_reads_the_file"
				);
			}
		}

		requirement <'R5.4'> {
			doc /* An issue adapter SHOULD read issue state from an issue system as a separate step that writes a source holon with its synchronization time, and validation and reports MUST NOT call it (OQ13). */
			comment acceptance1 /* Given a recorded issue export, when the adapter runs, then each issue's key, status, and resolution are in the source holon with the export's timestamp. */
			@SpecItem {
				priority = PriorityKind::SHOULD;
				implementation = ImplementationKind::'in-progress';
				constrains = "IssueAdapter";
			}
			@VerificationMethod { kind = (VerificationMethodKind::test, VerificationMethodKind::inspect); }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_issues.py::test_a_synchronization_pages_through_every_issue_and_pull_request",
					"test:src/weft/test/test_issues.py::test_weft_sync_issues_writes_the_snapshot_the_configuration_names",
					"test:src/weft/test/test_issues.py::test_an_issue_is_minted_as_the_target_of_its_key_with_its_state",
					"test:src/weft/test/test_issues.py::test_weft_sync_issues_reads_the_repository_whose_issues_the_issue_base_names",
					"test:src/weft/test/test_issues.py::test_a_snapshot_is_refused_under_the_base_of_another_issue_system",
					"test:src/weft/test/test_issues.py::test_the_corpus_source_holons_load_and_a_report_shows_the_tracked_issues_state",
					"test:src/weft/test/test_report.py::test_weft_report_refuses_two_issue_snapshots_paired_with_one_ref",
					"test:src/weft/test/test_issues.py::test_the_corpus_snapshot_holds_the_issue_the_model_tracks_and_uses_every_issue_term",
					"test:src/weft/test/test_holons.py::test_an_issue_snapshots_source_holon_states_its_synchronization_time_in_its_context",
					"test:src/weft/test/test_report.py::test_weft_report_shows_each_linked_issues_state_without_a_network_request"
				);
			}
		}
	}

	package <'R6'> Holons {
		requirement <'R6.1'> {
			doc /* Weft MUST mint one version holon per recorded ref, holding that ref's normative graph as an interior graph and its projection in the holon's projection layer (decision 0003), and naming the commit the ref resolved to. The projection layer holds two graphs, the projection and the report graph (decision 0016). */
			comment acceptance1 /* Given two tags of the stand-in model, when the holons are built, then each tag has its own version holon and each names its commit. */
			comment acceptance2 /* Given a version holon, when its layers are read, then the normative graph is registered by `cga:hasInterior` and the projection and the report graph by `cga:hasProjection`. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Holons";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:39",
					"issue:113",
					"issue:114"
				);
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_each_tag_of_the_fprime_model_has_its_own_version_holon_naming_its_commit",
					"test:src/weft/test/test_holons.py::test_only_the_capture_holon_holds_svc_comqueue_013",
					"test:src/weft/test/test_holons.py::test_each_fprime_ref_holds_the_verification_case_of_comqueues_existing_tests",
					"test:src/weft/test/test_holons.py::test_a_version_holon_registers_its_normative_graph_and_its_projection",
					"test:src/weft/test/test_holons.py::test_each_version_holons_report_graph_is_a_projection_layer_under_the_holons_iri",
					"test:src/weft/test/test_holons.py::test_the_fprime_holons_use_every_model_term_and_each_holon_kind",
					"test:src/weft/test/test_holons.py::test_building_the_fprime_holons_takes_a_bounded_time",
					"test:src/weft/test/test_holons.py::test_each_ref_is_derived_with_the_configuration_at_its_commit",
					"test:src/weft/test/test_holons.py::test_each_fprime_tag_is_derived_with_the_configuration_its_commit_holds",
					"test:src/weft/test/test_holons.py::test_a_commit_without_a_configuration_uses_the_working_trees_and_records_it",
					"test:src/weft/test/test_holons.py::test_a_version_holons_context_names_its_ref_commit_configuration_and_weft",
					"test:src/weft/test/test_holons.py::test_a_configuration_or_shapes_file_at_a_commit_that_is_invalid_is_named"
				);
				decidedBy = (
					"decision:0003",
					"decision:0016"
				);
			}
		}

		requirement <'R6.2'> {
			doc /* Weft MUST build one model holon per project configuration that reaches each version holon and each source holon through a portal. */
			comment acceptance1 /* Given a project with two refs and two source holons, when the model holon is built, then a portal query from it reaches all four. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Holons";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:39",
					"issue:112"
				);
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_a_portal_query_from_the_model_holon_reaches_every_version_and_source_holon",
					"test:src/weft/test/test_holons.py::test_a_version_holons_portal_is_labeled_with_its_ref",
					"test:src/weft/test/test_holons.py::test_the_model_and_version_holons_carry_the_holon_types_of_decision_0010",
					"test:src/weft/test/test_holons.py::test_every_holon_portal_and_layer_graph_is_minted_under_the_projects_base",
					"test:src/weft/test/test_holons.py::test_the_minted_iris_and_labels_are_the_contracts",
					"test:src/weft/test/test_holons.py::test_the_fprime_source_holons_are_those_its_configuration_names",
					"test:src/weft/test/test_holons.py::test_a_change_to_the_pairing_applies_only_to_refs_at_or_after_it",
					"test:src/weft/test/test_holons.py::test_only_the_sources_the_configuration_names_are_accepted",
					"test:src/weft/test/test_holons.py::test_the_sources_of_each_ref_come_from_the_configuration_it_is_derived_with",
					"test:src/weft/test/test_holons.py::test_sources_that_do_not_name_one_holon_each_are_refused",
					"test:src/weft/test/test_holons.py::test_a_source_naming_a_recorded_branch_and_tag_by_their_short_name_is_refused",
					"test:src/weft/test/test_configuration.py::test_a_project_names_its_source_holons_and_its_policy_shapes",
					"test:src/weft/test/test_configuration.py::test_a_malformed_source_or_shape_pattern_is_refused"
				);
			}
		}

		requirement <'R6.3'> {
			doc /* Membrane validation of a version holon MUST apply the project's policy shapes from its boundary to its interior and report each violation with the focus node's IRI. */
			comment acceptance1 /* Given a model with a requirement that has no verification method, when the version holon is validated, then the report names that requirement. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Holons",
					"Validation"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:39",
					"issue:111",
					"issue:113"
				);
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_membrane_validation_names_a_requirement_without_a_verification_method",
					"test:src/weft/test/test_holons.py::test_the_profiles_component_shapes_reach_each_component_of_the_capture_ref",
					"test:src/weft/test/test_holons.py::test_every_version_holon_registers_the_one_policy_boundary_graph",
					"test:src/weft/test/test_holons.py::test_a_ref_is_validated_with_the_project_policy_at_its_commit",
					"test:src/weft/test/test_holons.py::test_a_version_configured_at_its_commit_names_the_commit_and_its_project_policy",
					"test:src/weft/test/test_service.py::test_validate_reports_a_requirement_without_a_verification_method"
				);
			}
		}

		requirement <'R6.4'> {
			doc /* The project configuration MUST record the commit of each baseline tag, and the derivation MUST fail when a baseline tag resolves to another commit (decision 0010, References to versions). */
			comment acceptance1 /* Given a configuration that records a baseline tag's commit and a checkout in which the tag resolves to another commit, when the derivation runs, then it fails. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Derivation",
					"Holons"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:39",
					"issue:113"
				);
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_a_baseline_tag_that_resolves_to_another_commit_fails_the_derivation",
					"test:src/weft/test/test_holons.py::test_a_recorded_ref_that_does_not_resolve_fails_naming_it",
					"test:src/weft/test/test_holons.py::test_sources_are_read_at_the_commit_and_not_from_the_working_tree",
					"test:src/weft/test/test_holons.py::test_a_branch_without_a_local_branch_resolves_to_origins",
					"test:src/weft/test/test_configuration.py::test_a_project_records_its_repository_branches_and_baseline_tags",
					"test:src/weft/test/test_configuration.py::test_a_malformed_ref_or_repository_is_refused",
					"test:src/weft/test/test_configuration.py::test_a_ref_name_is_accepted_exactly_when_git_creates_it"
				);
				decidedBy = "decision:0010";
			}
		}

		requirement <'R6.5'> {
			doc /* Weft MUST NOT traverse a portal typed `cga:SealedPortal`, a portal typed a subclass of `cga:SealedPortal` when one named graph states the whole `rdfs:subClassOf` chain from its type, a portal that has `cga:isTraversable false`, or a portal template that has `cga:isTraversable false`. Weft MUST seal a portal with the exact type `cga:SealedPortal`, MUST write `cga:isTraversable` as an `xsd:boolean`, and MUST suspend a portal template only with `cga:isTraversable false`, never by typing it `cga:SealedPortal` or a subclass of it (decision 0010, Guidance, not enforcement). */
			comment acceptance1 /* Given a sealed portal and a portal with `cga:isTraversable false`, when Weft is asked to traverse each, then it traverses neither. */
			comment acceptance2 /* Given a portal template with `cga:isTraversable false`, when holonic's `traverse_template` is called on it, then it raises `SealedPortalError` naming the template and injects nothing. */
			comment acceptance3 /* Given the model holon of a project whose configuration marks a source-holon input closed, when the registry is validated against holonic's `cga-shapes.ttl`, then no result has Violation severity, and the closed input's template has `cga:isTraversable "false"^^xsd:boolean` and no type but `cga:PortalTemplate`. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Holons",
					"IntentRunner"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:39";
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_a_sealed_portal_and_a_portal_that_is_not_traversable_are_not_traversed",
					"test:src/weft/test/test_holons.py::test_holonic_refuses_a_suspended_template_and_injects_nothing",
					"test:src/weft/test/test_holons.py::test_the_registry_with_a_suspended_template_has_no_violation_of_holonics_shapes",
					"test:src/weft/test/test_holons.py::test_a_closed_input_keeps_its_template_and_only_that_template_is_not_traversable"
				);
				decidedBy = "decision:0010";
			}
		}

		requirement <'R6.6'> {
			doc /* The model holon's interior MUST hold the model's description: its project and repository, its recorded refs with the commit each resolved to at the last derivation, which ref is current, and one `cga:Capability` per intent the model offers, whose `cga:producesOutput` is the intent's shape graph and whose `cga:requiresInput` values are the source holons (decision 0010, The model and its holon; Intents). */
			comment acceptance1 /* Given a project configuration with two recorded refs and two intents, when the model holon is built, then its interior names both refs with their commits, marks one ref current, and holds one `cga:Capability` per intent. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Holons";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:39",
					"issue:112"
				);
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_the_model_holons_interior_describes_the_project_its_refs_and_its_intents",
					"test:src/weft/test/test_holons.py::test_the_fprime_source_holons_are_those_its_configuration_names",
					"test:src/weft/test/test_holons.py::test_the_minted_iris_and_labels_are_the_contracts"
				);
				decidedBy = "decision:0010";
			}
		}
	}

	package <'R7'> Intents {
		requirement <'R7.1'> {
			doc /* The intent runner MUST run an intent on a recorded ref and a focus element in an ephemeral working holon: it registers a copy of the intent's shape graph as the holon's boundary, traverses the intent's portal template for each input into the holon with an agent IRI minted under the project's base, validates the holon's membrane, and removes the holon after the run, registering no portal (decision 0010, Intents). The run's result MUST carry the provenance record that names the agent and the commit the ref resolved to (`docs/plans/mcp-service.md`, Tools). */
			comment acceptance1 /* Given an intent and a ref, when the runner runs it, then the provenance record in the result holds a `prov:Activity` associated with the agent and names the commit the ref resolved to. */
			comment acceptance2 /* Given a completed run, when the store is read, then the working holon is absent and the store holds the same portals and templates as before the run. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "IntentRunner";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:40";
				validatedBy = (
					"test:src/weft/test/test_intent.py::test_a_runs_provenance_names_its_agent_and_the_commit_the_ref_resolved_to",
					"test:src/weft/test/test_intent.py::test_a_completed_run_leaves_no_working_holon_and_the_same_portals_and_templates",
					"test:src/weft/test/test_intent.py::test_a_conforming_run_returns_what_the_shape_reaches_from_the_focus",
					"test:src/weft/test/test_intent.py::test_a_run_with_a_violation_returns_no_content_and_names_each_missing_path",
					"test:src/weft/test/test_intent.py::test_a_run_that_raises_leaves_the_store_as_it_was"
				);
				decidedBy = "decision:0010";
			}
		}

		requirement <'R7.2'> {
			doc /* Weft MUST ship the verification status intent for a requirement, which holds the requirement, its satisfy claims, the verification cases that verify it, and the latest result of each case's tests. */
			comment acceptance1 /* Given the complete fixture for SVC-COMQUEUE-013, when the intent runs, then the working holon conforms. */
			comment acceptance2 /* Given the fixture with the test results removed, when the intent runs, then the report has a Violation that names the missing property and no content is returned. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'not-started';
				constrains = "IntentRunner";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:40",
					"issue:115"
				);
			}
		}

		requirement <'R7.3'> {
			doc /* Weft MUST ship the verification task intent for a requirement, which holds the requirement, its verification method, the satisfying component, the dictionary rows that component defines, and its existing tests. */
			comment acceptance1 /* Given the stand-in model, dictionary, and test inventory, when the intent runs on SVC-COMQUEUE-013, then the working holon conforms and holds the four drop-count channels. */
			comment acceptance2 /* Given the dictionary removed, when the intent runs, then the report has a Violation that names the missing property. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "IntentRunner";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:40";
				validatedBy = (
					"test:src/weft/test/test_intent.py::test_the_verification_task_for_svc_comqueue_013_conforms_and_holds_the_drop_counts",
					"test:src/weft/test/test_intent.py::test_the_verification_task_without_the_dictionary_names_the_missing_property",
					"test:src/weft/test/test_intent.py::test_the_verification_task_for_svc_comqueue_013_holds_comqueues_existing_tests",
					"test:src/weft/test/test_intent.py::test_the_verification_task_for_a_component_with_no_verification_case_holds_no_test",
					"test:src/weft/test/test_intent.py::test_a_conforming_run_returns_what_the_shape_reaches_from_the_focus"
				);
			}
		}

		requirement <'R7.4'> {
			doc /* Every property an intent requires at Violation severity MUST be produced by one of the intent's queries, and intents MUST reuse a shared query rather than restate it. */
			comment acceptance1 /* Given every intent Weft ships, when the intent test runs, then each required property is produced by one of that intent's queries and the satisfy-claim query exists once. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "IntentRunner";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:40";
				validatedBy = (
					"test:src/weft/test/test_intent.py::test_every_property_an_intent_requires_at_violation_severity_is_one_its_queries_produce",
					"test:src/weft/test/test_intent.py::test_the_satisfy_claim_query_exists_once_and_every_intent_reads_its_queries_from_one_place",
					"test:src/weft/test/test_intent.py::test_a_malformed_intent_definition_is_refused",
					"test:src/weft/test/test_intent.py::test_a_required_term_no_query_constructs_is_reported"
				);
			}
		}

		requirement <'R7.5'> {
			doc /* A test MUST run every intent Weft ships against a model in this repository (AGENTS.md rule 8). */
			comment acceptance1 /* Given the intents directory, when the coverage test runs, then it fails if an intent has no fixture run. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "IntentRunner";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:40";
				validatedBy = "test:src/weft/test/test_intent.py::test_every_intent_weft_ships_has_a_fixture_run_on_a_model_in_this_repository";
			}
		}

		requirement <'R7.6'> {
			doc /* The model holon's boundary MUST offer, for each intent, one `cga:PortalTemplate` per source holon the intent names and one per recorded ref whose source is that ref's version holon, each carrying the intent's query for that input and serving the intent's `cga:Capability` through `cga:servesCapability` (decision 0010, Intents). */
			comment acceptance1 /* Given a project with two recorded refs and an intent that names one source holon, when the model holon is built, then three templates serve the intent's capability, one from each version holon and one from the source holon. */
			comment acceptance2 /* Given a recorded ref removed from the configuration, when the model holon is rebuilt, then no template's source is that ref's version holon. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Holons",
					"IntentRunner"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:40";
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_an_intent_is_offered_one_template_per_recorded_ref_and_per_source_holon_it_names",
					"test:src/weft/test/test_holons.py::test_a_ref_removed_from_the_configuration_leaves_no_template_reading_its_version_holon",
					"test:src/weft/test/test_holons.py::test_the_fprime_holons_use_every_model_term_and_each_holon_kind"
				);
				decidedBy = "decision:0010";
			}
		}

		requirement <'R7.7'> {
			doc /* The project configuration MUST be able to mark a source-holon input of an intent closed, and the model holon's boundary MUST then still offer that input's template, marked `cga:isTraversable false`. The configuration MUST NOT be able to close the input that reads the selected ref's version holon (decision 0010, Guidance, not enforcement). */
			comment acceptance1 /* Given a configuration that marks one source-holon input of an intent closed, when the model holon is built, then that input's template still serves the intent's capability and has `cga:isTraversable false`, and no other template of the intent has `cga:isTraversable false`. */
			comment acceptance2 /* Given a configuration that marks closed the input of an intent that reads the selected ref's version holon, when the configuration is read, then it is refused and the error names the setting. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Holons",
					"IntentRunner"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:40";
				validatedBy = (
					"test:src/weft/test/test_holons.py::test_a_closed_input_keeps_its_template_and_only_that_template_is_not_traversable",
					"test:src/weft/test/test_configuration.py::test_a_malformed_intent_or_a_closed_version_input_is_refused",
					"test:src/weft/test/test_configuration.py::test_a_project_names_the_intents_it_offers_and_closes_a_source_holons_input"
				);
				decidedBy = "decision:0010";
			}
		}

		requirement <'R7.8'> {
			doc /* When `traverse_template` raises `SealedPortalError` for an input's template, the intent runner MUST end the run with a denial report that names the template and the input it serves, return no content, and remove the working holon (decision 0010, Guidance, not enforcement). */
			comment acceptance1 /* Given an intent whose source-holon input the configuration marks closed, when the runner runs it, then the result is a denial report that names that input's template and the source holon the input reads, it carries no content, and the store holds no working holon. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "IntentRunner";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:40";
				validatedBy = (
					"test:src/weft/test/test_intent.py::test_a_closed_input_ends_the_run_with_a_denial_and_no_content",
					"test:src/weft/test/test_intent.py::test_a_run_stops_at_the_first_closed_input_and_traverses_no_other",
					"test:src/weft/test/test_intent.py::test_a_template_sealed_by_its_type_is_raised_not_reported_as_a_closed_input"
				);
				decidedBy = "decision:0010";
			}
		}
	}

	package <'R8'> Reports {
		requirement <'R8.1'> {
			doc /* Weft MUST render a requirements traceability matrix with one row per requirement, listing its parent, derived requirements, satisfying elements with the verdict of each claim, verification cases, issues, commits, and tests. */
			comment acceptance1 /* Given the stand-in model and its adapters, when the matrix is rendered, then SVC-COMQUEUE-013's row lists its satisfying component and its five tests. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Reports";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:41",
					"issue:114"
				);
				validatedBy = (
					"test:src/weft/test/test_report.py::test_svc_comqueue_013s_row_lists_its_satisfying_component_and_its_five_tests",
					"test:src/weft/test/test_report.py::test_the_captured_ref_shows_svc_comqueue_013_with_method_test_and_no_traced_test",
					"test:src/weft/test/test_report.py::test_svc_comqueue_013_is_new_between_the_base_and_the_captured_ref",
					"test:src/weft/test/test_report.py::test_svc_comqueue_013_is_removed_between_the_captured_and_the_base_ref",
					"test:src/weft/test/test_report.py::test_the_fixtures_rows_carry_each_column",
					"test:src/weft/test/test_report.py::test_a_test_inventory_and_test_reports_give_each_linked_test_its_state_and_the_test_gap",
					"test:src/weft/test/test_report.py::test_a_result_is_a_latest_result_unless_another_of_the_test_started_later",
					"test:src/weft/test/test_report.py::test_weft_report_shows_each_linked_tests_inventory_state_and_latest_result",
					"test:src/weft/test/test_report.py::test_a_results_commit_is_labeled_by_its_short_hash_lengthened_until_two_labels_differ",
					"test:src/weft/test/test_report.py::test_a_subrequirement_of_a_satisfied_requirement_is_satisfied_through_it",
					"test:src/weft/test/test_report.py::test_the_method_is_read_wherever_the_profile_accepts_it",
					"test:src/weft/test/test_report.py::test_a_usage_of_a_verification_case_is_listed_with_the_case",
					"test:src/weft/test/test_report.py::test_a_requirement_with_no_short_name_has_a_row_by_its_qualified_name",
					"test:src/weft/test/test_report.py::test_the_repositorys_models_use_every_column_and_every_gap_kind",
					"test:src/weft/test/test_report.py::test_a_report_reads_the_projection_graphs_and_no_normative_graph_term",
					"test:src/weft/test/test_report.py::test_weft_report_renders_a_ref_and_its_comparison",
					"test:src/weft/test/test_report.py::test_rows_values_and_gaps_are_in_natural_order_of_their_identifiers",
					"test:src/weft/test/test_report.py::test_a_link_with_no_label_renders_as_its_key_linked_to_its_iri_and_json_keeps_the_iri",
					"test:src/weft/test/test_report.py::test_weft_report_renders_the_models_trace_keys",
					"test:src/weft/test/test_report.py::test_the_name_and_dictionary_columns_are_rendered_only_when_a_report_has_values_for_them",
					"test:src/weft/test/test_report.py::test_the_matrix_states_the_verdict_once_when_every_claim_is_undecided",
					"test:src/weft/test/test_report.py::test_texts_that_differ_only_in_leading_zeros_have_one_order",
					"test:src/weft/test/test_report.py::test_a_run_of_digits_of_any_length_is_ordered_as_a_number",
					"test:src/weft/test/test_report.py::test_a_key_is_the_literal_text_of_its_markdown_link",
					"test:src/weft/test/test_report.py::test_a_key_is_of_the_kind_with_the_longest_base_that_resolves_to_the_iri",
					"test:src/weft/test/test_report.py::test_a_linked_test_is_its_key_linked_to_its_iri_with_its_inventory_state_and_results",
					"test:src/weft/test/test_report.py::test_one_report_states_issue_state_and_test_results_without_a_network_request",
					"test:src/weft/test/test_report.py::test_a_comparison_states_issue_state_test_results_and_the_test_gap_on_each_side"
				);
			}
		}

		requirement <'R8.2'> {
			doc /* Weft MUST render a gap analysis listing requirements with no satisfying element, no verification, or no issue; requirements whose verification method includes `test` and that no test traces to, by a `validatedBy` link in the model or by a tag in the paired test inventory; elements stereotyped as components that no requirement concerns; derived requirements with no original; issue keys in the model that resolve to no synchronized issue; and satisfy claims that `verify` reports as violated (`docs/plans/adopter-capabilities.md`, C4). */
			comment acceptance1 /* Given a model with exactly one gap of each of the eight kinds, when the gap analysis is rendered, then each gap appears under its kind and no other entry appears. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = "Reports";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = (
					"issue:41",
					"issue:107",
					"issue:108",
					"issue:109",
					"issue:114"
				);
				validatedBy = (
					"test:src/weft/test/test_report.py::test_each_gap_of_the_fixture_appears_under_its_kind_and_no_other_entry",
					"test:src/weft/test/test_report.py::test_an_issue_snapshot_gives_each_linked_issue_its_state_and_the_issue_gaps",
					"test:src/weft/test/test_report.py::test_a_test_inventory_and_test_reports_give_each_linked_test_its_state_and_the_test_gap",
					"test:src/weft/test/test_report.py::test_a_linked_test_is_its_key_linked_to_its_iri_with_its_inventory_state_and_results",
					"test:src/weft/test/test_report.py::test_the_verification_case_of_comqueues_tests_verifies_and_tests_no_requirement",
					"test:src/weft/test/test_report.py::test_subrequirements_and_framed_concerns_are_satisfied_at_any_depth",
					"test:src/weft/test/test_report.py::test_components_include_unstereotyped_satisfying_elements_and_unnamed_components",
					"test:src/weft/test/test_report.py::test_the_repositorys_models_use_every_column_and_every_gap_kind",
					"test:src/weft/test/test_report.py::test_a_report_reads_the_projection_graphs_and_no_normative_graph_term"
				);
			}
		}

		requirement <'R8.3'> {
			doc /* Weft SHOULD measure architecture maturity with a registry of query files, each with an identifier, a description, and the element kinds it applies to, and a test MUST run every registered query against the corpus. */
			comment acceptance1 /* Given the registry, when the maturity report runs, then every registered query reports a value for the corpus model. */
			@SpecItem {
				priority = PriorityKind::SHOULD;
				implementation = ImplementationKind::'not-started';
				constrains = "Reports";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}

		requirement <'R8.4'> {
			doc /* `weft docs REF --output DIR` MUST write the documentation of a recorded ref as Markdown pages: an index; the traceability matrix and the gap analysis as `weft report REF` renders them; one page per package that lists each element the package declares by name, and one page for the named elements no package owns, with its metaclass, short name, annotating metadata definitions, documentation, and links (a requirement's satisfying elements, verification cases, issues, commits, tests, and decision records; an element's satisfied requirements; an interface's ends); and the PlantUML text of each of sysml-toolkit's tree, interconnection, state, action, sequence, and case views that the model has content for. It MUST read the package pages by SELECT queries over the ref's normative graph, projection, and report graph, MUST read the ref at its commit, MUST NOT render an image or make a network request, MUST write every value it reads from the model, the configuration, or git (a name, a short name, a qualified name, a trace key, documentation text, a ref name) as text on one line, with each run of whitespace, line breaks among it, as one space, and with a numeric character reference for each ASCII character `weft.markdown.ACTIVE` lists (the ampersand, the angle brackets, the backtick, the tilde, the vertical bar, the backslash, the braces, the asterisk, the square brackets, the number sign, and the dollar sign), for an underscore that does not stand between two letters or digits, for the value's first character when it is ASCII punctuation, and for the `.` or `)` that follows the value's leading digits, MUST write no such value inside a Markdown code span other than a git object id that is hexadecimal digits alone, MUST write a link's destination between `<` and `>` with every character outside those of an IRI percent-encoded and MUST link a value only when it is an `http` or `https` IRI, and MUST write the PlantUML text in a fenced code block whose fence is longer than every run of backticks in the text, so that a CommonMark or MyST parser reads no markup, no HTML element, and no directive in a value, no text closes the block, and each table row is one record. It MUST state no date of the run, no hash of the commit it documents, and no object id of the working tree's configuration file, so that a second run on an unchanged model with the same configuration writes the same bytes at any commit. It MUST list the pages it writes in the file `.weft-docs` of the output directory, MUST remove a page that file lists from an earlier run and the run does not write, MUST remove no other file and no file outside the output directory, and MUST write no file when the path of a page or of `.weft-docs`, or a directory on the way to it below the output directory, is a symbolic link (zwelz3/weft#156). */
			comment acceptance1 /* Given the profile corpus, when its pages are rendered, then there is one page per package, the requirement `SYS-001` is listed with its text, its satisfying elements, its verification case, its issue, its commit, its tests, and its decision record, and the interface usage `Skid::supply` with its two ends and the features they connect. */
			comment acceptance2 /* Given the stand-in model, when its pages are rendered, then the page of `ComCcsds` lists `ComCcsds.comQueue` with the requirements it satisfies, and the traceability page is the text `weft report` renders without the sentence that states the commit. */
			comment acceptance3 /* Given a project in a git repository, when `weft docs` runs, its pages are committed, and it runs again, then the second run changes no file, and an uncommitted edit to a source changes no page. */
			comment acceptance4 /* Given a model with no package whose documentation holds `<script>`, when its pages are rendered, then its named elements are listed on one page and no page holds `<script>`. */
			comment acceptance5 /* Given a model whose package documentation is `~~~{raw} html`, whose short name and element name hold a line break and `<script>`, whose documentation text holds a code span, a backslash before `<script>`, and a final backslash, and whose trace key holds a line break, when `weft docs` and `weft report` run, then each element is one table row, and markdown-it-py and MyST read no HTML other than the `<br>` between the values of a cell, no code block, and no directive on any page or in the report. */
			comment acceptance6 /* Given every string of up to two characters over an alphabet that holds LF, CR, and the ASCII punctuation Markdown reads as markup, every string of three over a shorter one, and 1,500 longer ones, when each is written in a paragraph, a heading, a sentence, a link, and a table cell, then markdown-it-py with tables, and MyST with its default configuration and with every syntax extension but `smartquotes`, `replacements`, and `linkify`, read each as its text with whitespace as one space, and each table has one row per record. */
			comment acceptance7 /* Given a recorded ref whose name holds `<script>` and a line break, when its pages are rendered, then the title of the index, of the traceability page, and of the views page holds the name as text on one line. */
			comment acceptance8 /* Given PlantUML text that holds a line of three backticks and a line of four, when the views page is rendered, then the block's fence is five backticks and the block ends where the text ends. */
			comment acceptance9 /* Given an output directory in which `index.md`, `packages`, or `.weft-docs` is a symbolic link, when the pages are written, then the run is refused with a message that names the link, and no file is written or removed. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Reports",
					"Cli"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_documentation.py::test_the_corpus_has_an_index_the_report_the_views_and_a_page_per_package",
					"test:src/weft/test/test_documentation.py::test_a_configuration_read_from_the_working_tree_is_stated_without_an_object_id",
					"test:src/weft/test/test_documentation.py::test_a_package_page_lists_each_named_element_with_its_kind_and_metadata",
					"test:src/weft/test/test_documentation.py::test_an_interface_is_listed_with_its_ends",
					"test:src/weft/test/test_documentation.py::test_a_requirement_is_listed_with_its_text_and_its_links",
					"test:src/weft/test/test_documentation.py::test_the_corpus_uses_every_relation_and_both_kinds_of_end",
					"test:src/weft/test/test_documentation.py::test_the_views_page_holds_the_plantuml_text_of_each_view_with_content",
					"test:src/weft/test/test_documentation.py::test_the_pages_are_the_same_on_a_second_run",
					"test:src/weft/test/test_documentation.py::test_writing_removes_only_the_pages_an_earlier_run_wrote",
					"test:src/weft/test/test_documentation.py::test_a_manifest_line_that_is_not_a_page_below_the_directory_removes_nothing",
					"test:src/weft/test/test_documentation.py::test_a_listed_path_that_a_link_takes_outside_or_that_is_a_directory_is_left",
					"test:src/weft/test/test_documentation.py::test_a_manifest_that_is_not_utf_8_is_named",
					"test:src/weft/test/test_documentation.py::test_no_text_of_a_model_is_markup_on_a_page_or_in_a_report",
					"test:src/weft/test/test_documentation.py::test_a_ref_name_is_text_in_the_title_of_each_page",
					"test:src/weft/test/test_documentation.py::test_the_plantuml_text_cannot_close_its_code_block",
					"test:src/weft/test/test_documentation.py::test_no_page_is_written_through_a_symbolic_link",
					"test:src/weft/test/test_report.py::test_no_text_of_a_report_or_a_comparison_is_markup",
					"test:src/weft/test/test_report.py::test_a_results_commit_is_text_in_its_label_and_linked_only_when_it_is_an_http_iri",
					"test:src/weft/test/test_markdown.py::test_a_value_is_read_as_its_text_on_every_kind_of_line",
					"test:src/weft/test/test_markdown.py::test_a_table_has_one_row_per_record_whatever_a_cell_holds",
					"test:src/weft/test/test_markdown.py::test_myst_reads_no_directive_no_role_and_no_html_in_a_value",
					"test:src/weft/test/test_markdown.py::test_text_writes_one_line_and_a_reference_for_each_markup_character",
					"test:src/weft/test/test_markdown.py::test_a_code_span_holds_a_git_object_id_and_no_other_text",
					"test:src/weft/test/test_markdown.py::test_a_link_destination_holds_nothing_that_ends_it_and_only_http_is_linked",
					"test:src/weft/test/test_markdown.py::test_a_fence_is_longer_than_every_run_of_backticks_in_its_content",
					"test:src/weft/test/test_markdown.py::test_a_page_refuses_a_line_no_writer_function_made",
					"test:src/weft/test/test_markdown.py::test_a_writer_makes_markdown_only_by_the_functions_that_escape_a_value",
					"test:src/weft/test/test_markdown.py::test_every_function_that_returns_a_page_returns_what_page_assembled",
					"test:src/weft/test/test_markdown.py::test_the_pages_of_a_ref_are_what_those_functions_return",
					"test:src/weft/test/test_documentation.py::test_a_trace_key_is_labeled_by_the_kind_with_the_longest_base",
					"test:src/weft/test/test_documentation.py::test_named_elements_outside_a_package_have_a_page_and_html_in_text_is_escaped",
					"test:src/weft/test/test_documentation.py::test_page_file_names_are_distinct_without_case",
					"test:src/weft/test/test_documentation.py::test_every_documentation_query_selects_the_columns_its_header_states",
					"test:src/weft/test/test_documentation.py::test_the_fprime_model_has_a_page_per_package_and_its_components_links",
					"test:src/weft/test/test_documentation.py::test_weft_docs_writes_the_pages_of_a_ref_and_a_second_run_changes_nothing",
					"test:src/weft/test/test_documentation.py::test_weft_docs_reads_the_commit_and_not_the_working_tree",
					"test:src/weft/test/test_documentation.py::test_weft_docs_states_every_problem_that_stops_it_at_once",
					"test:src/weft/test/test_documentation.py::test_the_model_is_read_by_the_documentation_queries_and_no_other",
					"test:src/weft/test/test_guide.py::test_the_documentation_of_the_guides_project_lists_its_elements_and_links"
				);
			}
		}
	}

	package <'R9'> 'MCP service' {
		requirement <'R9.1'> {
			doc /* The service MUST offer `check`, `lint`, `describe_element`, `list_members`, `apply_transformation`, and `render_view` over sysml-toolkit, running as a local process over standard input and output. */
			comment acceptance1 /* Given a file with a known error, when an MCP client in the same process calls `check`, then the finding carries a source span; given the stand-in model, then there is none. */
			comment acceptance2 /* Given a `rename` through `apply_transformation`, when the files are compared, then only the renamed element's text and its references changed. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = "McpService";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:42";
				validatedBy = (
					"test:src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract",
					"test:src/weft/test/test_service.py::test_check_finds_nothing_in_the_stand_in_model",
					"test:src/weft/test/test_service.py::test_check_reports_a_known_error_with_its_span",
					"test:src/weft/test/test_service.py::test_a_rename_changes_only_the_element_and_its_references",
					"test:src/weft/test/test_service.py::test_weft_mcp_serves_the_tools_over_standard_input_and_output",
					"test:src/weft/test/test_service.py::test_every_tool_runs_on_a_model_in_this_repository",
					"test:src/weft/test/test_service.py::test_check_says_to_git_add_a_source_the_patterns_select_and_git_does_not_track",
					"test:src/weft/test/test_service.py::test_the_git_add_check_names_tracks_a_source_whose_name_starts_with_a_hyphen"
				);
			}
		}

		requirement <'R9.2'> {
			doc /* The service MUST offer `validate`, which runs the project's policy shapes over a version holon derived from the working tree or a recorded ref. Its report MUST give each policy node shape, under the node shape's IRI, the number of focus nodes that shape's target selects in the version holon. A property shape, or a member of a node shape's `sh:or` list, MUST NOT be given a count of its own. */
			comment acceptance1 /* Given a model that passes sysml-toolkit's checks and has a requirement with no verification method, when `validate` runs, then it reports that requirement. */
			comment acceptance2 /* Given a policy shape whose target matches no node in the version holon, when `validate` runs, then the report gives that shape a count of 0. */
			comment acceptance3 /* Given a version holon whose model has two thread requirements (R4.6), when `validate` runs, then the report gives `RequirementVerificationMethodShape` in `src/weft/shapes/weft-profile.ttl` a count of 2. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "McpService";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:90";
				validatedBy = (
					"test:src/weft/test/test_service.py::test_validate_reports_a_requirement_without_a_verification_method",
					"test:src/weft/test/test_service.py::test_validate_counts_two_thread_requirements_and_a_shape_that_targets_nothing",
					"test:src/weft/test/test_service.py::test_validate_applies_the_project_policy_and_counts_no_member_of_an_or_list",
					"test:src/weft/test/test_service.py::test_validate_gives_the_untargeted_nodes_count_and_severity",
					"test:src/weft/test/test_service.py::test_validate_refuses_a_shape_whose_targets_cannot_be_evaluated",
					"test:src/weft/test/test_service.py::test_validate_refuses_a_policy_shape_pyshacl_cannot_load_and_states_why",
					"test:src/weft/test/test_service.py::test_validate_refuses_a_policy_shape_pyshacl_cannot_load_on_a_ref",
					"test:src/weft/test/test_service.py::test_validate_names_the_one_shape_whose_property_chain_reaches_a_blank_shape",
					"test:src/weft/test/test_service.py::test_validate_fails_a_ref_whose_policy_gives_a_violation_and_orders_the_results",
					"test:src/weft/test/test_service.py::test_validate_gives_the_untargeted_severity_a_ref_declares",
					"test:src/weft/test/test_service.py::test_the_working_tree_takes_the_untargeted_severity_of_the_current_ref",
					"test:src/weft/test/test_service.py::test_a_severity_declared_for_the_working_trees_holon_precedes_the_current_refs",
					"test:src/weft/test/test_service.py::test_validate_refuses_the_working_tree_when_the_current_ref_declares_two_untargeted_severities",
					"test:src/weft/test/test_service.py::test_one_severity_for_the_working_trees_holon_precedes_two_for_the_current_refs",
					"test:src/weft/test/test_service.py::test_validate_names_no_holon_for_the_working_tree_and_lists_untracked_sources",
					"test:src/weft/test/test_service.py::test_validate_derives_a_recorded_ref_and_only_that_ref",
					"test:src/weft/test/test_service.py::test_validate_refuses_a_ref_the_configuration_does_not_record",
					"test:src/weft/test/test_service.py::test_validate_passes_the_stand_in_models_working_tree_with_warnings",
					"test:src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract",
					"test:src/weft/test/test_service.py::test_the_working_tree_derives_what_a_commit_derives_from_the_same_text",
					"test:src/weft/test/test_service.py::test_a_version_holon_built_alone_registers_its_interior_and_policy_boundaries"
				);
			}
		}

		requirement <'R9.3'> {
			doc /* The service MUST offer `list_intents` and `run_intent`, and `run_intent` MUST read recorded refs only and return no content when the working holon's report has a Violation. */
			comment acceptance1 /* Given the verification status intent with test results removed, when `run_intent` is called, then it returns the Violation and no content. */
			comment acceptance2 /* Given a successful run, when its provenance is read, then it names the agent and the commit. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::implemented;
				constrains = "McpService";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:43";
				validatedBy = (
					"test:src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract",
					"test:src/weft/test/test_service.py::test_list_intents_gives_the_offered_intents_their_required_properties_and_the_refs",
					"test:src/weft/test/test_service.py::test_a_run_on_a_recorded_ref_returns_the_content_the_shape_reaches",
					"test:src/weft/test/test_service.py::test_a_successful_runs_provenance_names_the_agent_and_the_commit",
					"test:src/weft/test/test_service.py::test_a_run_on_a_ref_no_dictionary_is_paired_with_names_the_missing_property",
					"test:src/weft/test/test_service.py::test_a_run_reports_a_warning_finding_and_returns_the_content",
					"test:src/weft/test/test_service.py::test_a_run_whose_input_the_configuration_closes_returns_the_denial_and_no_content",
					"test:src/weft/test/test_service.py::test_a_run_on_a_ref_the_configuration_does_not_record_is_refused",
					"test:src/weft/test/test_service.py::test_a_focus_is_resolved_in_the_selected_ref",
					"test:src/weft/test/test_service.py::test_a_run_without_a_focus_is_refused_and_names_the_focus_shape",
					"test:src/weft/test/test_service.py::test_a_run_from_a_client_the_sdk_names_by_default_is_refused",
					"test:src/weft/test/test_service.py::test_a_client_on_the_legacy_handshake_is_named_by_its_initialize_request",
					"test:src/weft/test/test_service.py::test_a_run_writes_no_file_in_the_checkout"
				);
			}
		}

		requirement <'R9.4'> {
			doc /* The capture tools MUST write only inside the checkout the service was started in, and the service MUST NOT commit, push, or open pull requests. */
			comment acceptance1 /* Given a transformation whose target path is outside the checkout, when it is called, then it is refused and no file is written. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "McpService";
			}
			@VerificationMethod { kind = (VerificationMethodKind::test, VerificationMethodKind::inspect); }
			@TraceLinks {
				trackedBy = "issue:42";
				validatedBy = (
					"test:src/weft/test/test_service.py::test_a_tracked_symbolic_link_to_a_file_outside_the_checkout_refuses_every_tool",
					"test:src/weft/test/test_service.py::test_a_source_swapped_for_a_symbolic_link_before_the_write_is_refused",
					"test:src/weft/test/test_service.py::test_a_source_directory_swapped_for_a_symbolic_link_before_the_write_is_refused",
					"test:src/weft/test/test_service.py::test_a_source_directory_swapped_after_the_first_check_is_refused_before_the_rename",
					"test:src/weft/test/test_service.py::test_an_edit_of_a_packaged_source_is_refused"
				);
			}
		}
	}

	package <'R10'> 'Command line' {
		requirement <'R10.1'> {
			doc /* Weft MUST expose the agent's tool surface (check, lint, describe an element, list members, apply a transformation, render a view) as a CLI, and MUST render each report by a command that runs on a git checkout (`docs/plans/adopter-capabilities.md`, C1 and C4). */
			comment acceptance1 /* Given the stand-in project in a git checkout, when the CLI's check runs on a file with a known error, then it reports the finding with its source span. */
			comment acceptance2 /* Given the stand-in project in a git checkout with network access disabled, when each report's command runs, then it renders the report. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = "Cli";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:44";
				validatedBy = (
					"test:src/weft/test/test_report.py::test_weft_report_renders_a_ref_and_its_comparison",
					"test:src/weft/test/test_report.py::test_weft_report_fails_on_a_source_file_it_cannot_read",
					"test:src/weft/test/test_report.py::test_weft_report_writes_a_toolkit_error_of_several_lines_as_one_line",
					"test:src/weft/test/test_report.py::test_weft_report_reads_a_source_holon_paired_with_a_ref",
					"test:src/weft/test/test_report.py::test_weft_report_shows_each_linked_issues_state_without_a_network_request",
					"test:src/weft/test/test_report.py::test_one_report_states_issue_state_and_test_results_without_a_network_request",
					"test:src/weft/test/test_report.py::test_an_uncommitted_source_table_reaches_only_a_ref_whose_commit_has_no_configuration",
					"test:src/weft/test/test_cli.py::test_check_writes_one_line_per_finding_and_fails",
					"test:src/weft/test/test_cli.py::test_check_writes_the_tools_output_as_json",
					"test:src/weft/test/test_cli.py::test_check_exits_with_2_when_it_cannot_run",
					"test:src/weft/test/test_cli.py::test_validate_fails_on_a_violation_and_groups_the_results_by_severity",
					"test:src/weft/test/test_cli.py::test_validate_writes_the_tools_output_as_json",
					"test:src/weft/test/test_cli.py::test_validate_reads_a_recorded_ref_at_its_commit",
					"test:src/weft/test/test_cli.py::test_validate_counts_the_rules_of_the_shapes_it_does_not_run",
					"test:src/weft/test/test_cli.py::test_check_and_validate_run_without_the_mcp_sdk",
					"test:src/weft/test/test_cli.py::test_a_command_without_the_bindings_writes_one_line_and_no_traceback",
					"test:src/weft/test/test_cli.py::test_an_exception_main_does_not_name_writes_one_line_and_no_traceback",
					"test:src/weft/test/test_cli.py::test_validate_writes_one_line_for_a_policy_shape_that_cannot_be_applied",
					"test:src/weft/test/test_cli.py::test_a_shape_whose_literals_rdflib_logs_writes_one_line_per_record",
					"test:src/weft/test/test_cli.py::test_a_shape_pyshacl_refuses_with_its_own_log_handler_writes_one_line_per_record",
					"test:src/weft/test/test_cli.py::test_a_constraint_pyshacl_skips_is_one_warning_line_beside_a_passing_validation",
					"test:src/weft/test/test_cli.py::test_each_documented_report_of_the_f_prime_stand_in_runs_in_a_clone"
				);
			}
		}

		requirement <'R10.2'> {
			doc /* A project's `weft.toml` MUST be able to state, in a `[model]` table, the patterns that select the model's sources and whether the model uses the packaged profile; a command-line option MUST override the table; and each recorded ref MUST be derived with the table of the configuration at its own commit, or with the working tree's table when that commit's configuration holds none (decision 0021). */
			comment acceptance1 /* Given a project whose `weft.toml` holds a `[model]` table, when a command runs with no `--sources` and no `--profile`, then it derives the sources the table selects, with the profile when the table states it. */
			comment acceptance2 /* Given the same project, when the command is given `--sources` or `--no-profile`, then the option replaces the table's value for every ref. */
			comment acceptance3 /* Given two recorded refs whose commits hold different `[model]` tables, when both are derived with no option, then each is derived from the sources its own commit's table selects. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Cli",
					"Derivation"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_configuration.py::test_the_model_table_states_the_sources_and_the_profile",
					"test:src/weft/test/test_configuration.py::test_a_malformed_model_table_is_refused",
					"test:src/weft/test/test_settings.py::test_an_option_overrides_the_model_table",
					"test:src/weft/test/test_settings.py::test_each_ref_is_derived_with_the_model_table_of_its_own_commit",
					"test:src/weft/test/test_settings.py::test_an_option_applies_to_every_ref",
					"test:src/weft/test/test_settings.py::test_a_commit_without_a_model_table_takes_the_working_trees",
					"test:src/weft/test/test_settings.py::test_a_ref_that_takes_the_working_trees_model_table_records_that_file",
					"test:src/weft/test/test_cli.py::test_an_option_overrides_the_model_table",
					"test:src/weft/test/test_service.py::test_a_project_without_options_reads_its_sources_from_the_model_table",
					"test:src/weft/test/test_service.py::test_validate_reads_a_ref_with_the_model_table_of_its_commit"
				);
				decidedBy = "decision:0021";
			}
		}

		requirement <'R10.3'> {
			doc /* Without `--configuration`, a command MUST use the `weft.toml` in the working directory or in the nearest directory above it inside the git working tree, MUST take that file's directory as the project's root unless `--root` is given, and MUST fail with a message that names `weft init` when it finds none (decision 0021). */
			comment acceptance1 /* Given a project with a `weft.toml` and a working directory below it, when `weft report` runs with no `--configuration`, then it renders the report of that project. */
			comment acceptance2 /* Given a `weft.toml` above the top level of the git working tree and none inside it, when a command runs, then it fails and names `weft init` and `--configuration`. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Cli";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_settings.py::test_the_configuration_is_found_in_the_directory_or_the_nearest_one_above_it",
					"test:src/weft/test/test_settings.py::test_the_search_stops_at_the_top_level_of_the_git_working_tree",
					"test:src/weft/test/test_cli.py::test_report_finds_the_configuration_from_a_directory_below_it",
					"test:src/weft/test/test_cli.py::test_a_command_without_a_configuration_names_weft_init",
					"test:src/weft/test/test_cli.py::test_the_root_is_the_directory_of_the_configuration",
					"test:src/weft/test/test_issues.py::test_weft_sync_issues_finds_the_configuration_above_the_working_directory"
				);
				decidedBy = "decision:0021";
			}
		}

		requirement <'R10.4'> {
			doc /* A command MUST resolve the standard library from `--library`, then from `WEFT_SYSML_LIBRARY`, then from a per-user directory keyed by the pinned library commit, and MUST name all three when none gives a directory. `weft library install` MUST fill that directory from the commit the package pins, which MUST agree with `toolkit/pins.toml`. `weft library install` and `weft sync issues` MUST be the only commands that make network requests, and validation, checks, reports, the service, and derivation MUST make none (decision 0021; AGENTS.md rule 9 and rule 12). */
			comment acceptance1 /* Given a library directory named by the option, by the variable, and present in the per-user directory, when the library is resolved, then the option's directory is used, then the variable's, then the per-user directory. */
			comment acceptance2 /* Given no library, when a command that derives runs, then its error names `--library`, `WEFT_SYSML_LIBRARY`, and `weft library install`. */
			comment acceptance3 /* Given a checkout, when the pin tests run, then they fail if the packaged pin file differs from `toolkit/pins.toml`. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = (
					"Cli",
					"Repository"
				);
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_standard_library.py::test_the_option_comes_before_the_variable_and_the_variable_before_the_installed_directory",
					"test:src/weft/test/test_standard_library.py::test_a_missing_library_names_the_three_ways_to_give_one",
					"test:src/weft/test/test_standard_library.py::test_the_per_user_data_directory_follows_the_platform",
					"test:src/weft/test/test_standard_library.py::test_install_checks_out_only_the_library_at_the_pinned_commit",
					"test:src/weft/test/test_standard_library.py::test_install_checks_out_the_library_and_no_other_directory",
					"test:src/weft/test/test_standard_library.py::test_only_install_and_weft_issues_reach_a_remote_and_only_their_commands_call_them",
					"test:src/weft/test/test_pins.py::test_the_packaged_pins_are_the_pin_file",
					"test:src/weft/test/test_cli.py::test_library_path_prints_the_directory_a_command_would_use",
					"test:src/weft/test/test_cli.py::test_library_install_fills_the_per_user_directory_and_prints_it",
					"test:src/weft/test/test_cli.py::test_check_and_validate_make_no_network_request"
				);
				decidedBy = "decision:0021";
			}
		}

		requirement <'R10.5'> {
			doc /* `weft init` MUST write a `weft.toml` that holds the base and the repository it is given, the model's source patterns and profile use, and the current branch as the recorded ref marked current. It MUST NOT write over an existing file, MUST NOT invent a base, and MUST refuse a base that is not an absolute IRI ending in `/` or `#` (decision 0021; AGENTS.md rule 4). */
			comment acceptance1 /* Given a new git repository with one SysML file that uses the profile, when `weft init` runs with a base, a repository, and `--profile`, the files are committed, and `weft report` runs on the branch with no other option, then it renders the report. */
			comment acceptance2 /* Given a directory that holds a `weft.toml`, when `weft init` runs, then it fails and the file is unchanged. */
			comment acceptance3 /* Given no `--base`, or a base without a trailing `/` or `#`, when `weft init` runs, then it fails and writes no file. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Cli";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_cli.py::test_init_then_report_needs_no_other_option",
					"test:src/weft/test/test_cli.py::test_init_writes_the_project_the_model_and_the_current_branch",
					"test:src/weft/test/test_cli.py::test_init_does_not_write_over_a_configuration",
					"test:src/weft/test/test_cli.py::test_init_invents_no_base",
					"test:src/weft/test/test_cli.py::test_init_refuses_a_base_that_is_not_an_absolute_iri_ending_in_a_separator",
					"test:src/weft/test/test_settings.py::test_the_first_configuration_holds_the_project_the_model_and_the_current_branch"
				);
				decidedBy = "decision:0021";
			}
		}

		requirement <'R10.6'> {
			doc /* A command MUST report every problem of the configuration, and every failed precondition it checks before it derives, in one run (decision 0021). */
			comment acceptance1 /* Given a `weft.toml` with an invalid base, an invalid repository, and a malformed source table, when it is read, then one error names all three. */
			comment acceptance2 /* Given no standard library and a configuration with no repository and no source pattern, when `weft report` runs on a ref that is not recorded, then its output names all four problems. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Cli";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_configuration.py::test_every_problem_of_a_configuration_is_reported_in_one_error",
					"test:src/weft/test/test_configuration.py::test_the_problems_of_every_document_are_reported_in_one_error",
					"test:src/weft/test/test_cli.py::test_report_states_every_problem_that_stops_it_at_once",
					"test:src/weft/test/test_cli.py::test_report_states_every_problem_of_the_configuration_at_once",
					"test:src/weft/test/test_cli.py::test_init_reports_every_value_it_refuses"
				);
				decidedBy = "decision:0021";
			}
		}

		requirement <'R10.7'> {
			doc /* One declarative description of `weft.toml` MUST state every table and key with its type, whether it is required, its default, and its meaning; the reader MUST refuse a table or a key the description does not name; and the reference page of `weft.toml` MUST be generated from the description, with the precedence of command-line options over the `[model]` table (zwelz3/weft#156). */
			comment acceptance1 /* Given a `weft.toml` that uses every key of the description, when it is read, then it is accepted, and a table or a key outside the description is refused by name. */
			comment acceptance2 /* Given a key added to the description, when the page is generated and a file that uses the key is read, then the page has the key's row and the reader accepts the key. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Cli";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_reference.py::test_a_file_that_uses_every_key_of_the_schema_is_accepted",
					"test:src/weft/test/test_reference.py::test_the_reader_refuses_a_table_and_a_key_the_schema_does_not_name",
					"test:src/weft/test/test_reference.py::test_every_key_the_reader_names_is_a_key_of_the_schema",
					"test:src/weft/test/test_reference.py::test_the_page_states_every_table_and_key_with_its_type_requirement_and_default",
					"test:src/weft/test/test_reference.py::test_a_key_added_to_the_schema_is_accepted_and_is_on_the_page"
				);
			}
		}

		requirement <'R10.8'> {
			doc /* The documentation MUST hold a getting-started guide that starts a project, builds a first model with the profile, checks and validates it, reports on it, generates its documentation, and connects an agent to the MCP service; and a test MUST run every command and write every model fragment the guide shows, in a new git repository, and compare the output the guide quotes with the output of the command (zwelz3/weft#156). */
			comment acceptance1 /* Given the guide's pages in the order the site lists them, when each command is run and each model fragment written in a new git repository, then every command writes the lines the guide quotes, and exits with status 0 or with the status the guide states for it. */
			comment acceptance2 /* Given the guide's troubleshooting page, when the page is followed in page order, with the commands it gives before its first section run again before each section to return the project to the tag the page creates, then each command writes the message and exits with the status the section quotes. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "Cli";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = (
					"test:src/weft/test/test_guide.py::test_every_command_and_model_of_the_guide_runs_and_writes_what_the_guide_quotes",
					"test:src/weft/test/test_guide.py::test_the_guides_pages_are_the_pages_the_site_lists",
					"test:src/weft/test/test_guide.py::test_every_example_file_is_shown_by_the_guide",
					"test:src/weft/test/test_guide.py::test_the_agent_configuration_starts_the_service_on_the_guides_project",
					"test:src/weft/test/test_guide.py::test_each_keyword_the_guide_names_is_refused_as_a_name"
				);
			}
		}
	}

	package <'R11'> 'Toolkit identity patch series' {
		requirement <'R11.1'> {
			doc /* Identity change 1 MUST keep each element's id across the toolkit's own transformations by span correspondence. */
			comment acceptance1 /* Given a package with three positional `satisfy` usages, when a member is inserted above them through the transformation API, then each usage keeps its id. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'not-started';
				constrains = "IdentityPatches";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:45";
			}
		}

		requirement <'R11.2'> {
			doc /* Identity change 2 MUST persist only the ids that diverge from the derived ones in a sidecar, which records, per source name, each divergent element's derived key, identifier, and metaclass (`docs/plans/toolkit-identity-patch.md`, Design). */
			comment acceptance1 /* Given an edit that moves one element's derived id, when the sidecar is written, then it holds exactly that element's id. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'not-started';
				constrains = "IdentityPatches";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:45";
			}
		}

		requirement <'R11.3'> {
			doc /* Identity change 3 MUST rebase ids across an edit made outside the toolkit by diffing the text. */
			comment acceptance1 /* Given a member added above three `satisfy` usages in an editor, when the rebase runs, then each usage keeps its id. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'not-started';
				constrains = "IdentityPatches";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:45";
			}
		}

		requirement <'R11.4'> {
			doc /* Identity change 4 SHOULD carry explicit ids through elided CBOR in an exception section, and waits on acceptance of its design. */
			comment acceptance1 /* Given a session holding explicit ids, when it is written as elided CBOR and read back, then every explicit id survives and elision is kept. */
			@SpecItem {
				priority = PriorityKind::SHOULD;
				implementation = ImplementationKind::'not-started';
				constrains = "IdentityPatches";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}
	}

	package <'R12'> 'Ontology export and derived shapes' {
		requirement <'R12.1'> {
			doc /* Weft SHOULD export a model's definitions as OWL classes, specialization as `rdfs:subClassOf`, and usages as restrictions on their owner's class, inheriting the profile's alignment (OQ4). */
			comment acceptance1 /* Given the pump library model, when the export runs, then each definition is an `owl:Class` and each stereotyped definition carries its alignment axiom. */
			@SpecItem {
				priority = PriorityKind::SHOULD;
				implementation = ImplementationKind::'not-started';
				constrains = "OntologyExport";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:46";
			}
		}

		requirement <'R12.2'> {
			doc /* Weft SHOULD derive SHACL shapes for instance data from a model's definitions (OQ6). */
			comment acceptance1 /* Given a part definition with a mandatory attribute, when shapes are derived, then an instance without that attribute fails validation. */
			@SpecItem {
				priority = PriorityKind::SHOULD;
				implementation = ImplementationKind::'not-started';
				constrains = "DerivedShapes";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:46";
			}
		}
	}
}
