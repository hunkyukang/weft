---
spec_id: weft-001
title: Weft, a SysML v2 digital thread with git as the record
spec_base: https://zwelz3.github.io/weft/spec.ttl#
version: 0.0.4
status: draft
authors: [zwelz3]
---

<!--specl
created: 2026-12-03
-->

# Intent

Weft derives a digital thread from a SysML v2 model kept as textual notation in git. It parses and checks the model with sysml-toolkit, derives a normative RDF graph and a projection from it, organizes the graphs and their sources as holons with holonic, validates project policy with SHACL, and serves what one process needs from the model to a person or an agent through intents.

# Purpose

This specification states what Weft builds, as requirements with acceptance criteria and an implementation status, so that the build issues cite items rather than restating them and progress is computed from the items. The accepted decisions are in `docs/decisions/`, the open questions in `docs/OPEN-QUESTIONS.md`, and the briefs each requirement group comes from in `docs/plans/`. A requirement states what is built; the reasons are in the decision it cites (AGENTS.md rule 2).

# Requirements

## R1 Repository and build

- R1.1 Every dependency resolved from source MUST be pinned by commit, and the pins MUST agree across the decisions, `toolkit/pins.toml`, `pyproject.toml`, `pixi.toml`, and `docs/VERSIONS.md` (AGENTS.md rule 12).
  - priority: MUST
  - implementation: verified
  - constrains: Repository
  - acceptance: Given a checkout, when the pin tests run, then they fail if any pin in one artifact differs from the same pin in another.
  - verifiedBy: src/weft/test/test_pins.py::test_toolkit_and_library_pins_agree
  - verifiedBy: src/weft/test/test_pins.py::test_ci_and_the_build_script_read_the_pin_file

- R1.2 One script MUST build the sysml-toolkit bindings from the pinned commit with the patch series in `toolkit/patches/` applied in name order, and CI and local builds MUST both use it (decision 0011).
  - priority: MUST
  - implementation: verified
  - constrains: ToolkitBuild
  - acceptance: Given the pin file and an empty patch series, when `scripts/build_toolkit.py` runs, then it produces a wheel of the toolkit at the pinned commit.
  - acceptance: Given a patch that does not apply, when the script runs, then it exits non-zero and names the patch.
  - verifiedBy: src/weft/test/test_build_toolkit.py::test_a_stale_patch_is_named_with_gits_message
  - verifiedBy: src/weft/test/test_build_toolkit.py::test_the_build_fetches_the_pinned_commit_and_checks_the_library_pin
  - verifiedBy: src/weft/test/test_build_toolkit.py::test_the_build_applies_the_patches_in_name_order_before_maturin
  - verifiedBy: src/weft/test/test_build_toolkit.py::test_ci_and_the_pixi_task_build_the_bindings_with_the_script
  - verifiedBy: src/weft/test/test_package.py::test_the_installed_bindings_are_built_with_the_patch_series
  - verifiedBy: src/weft/test/test_package.py::test_the_installed_bindings_are_the_release_the_versions_table_names

- R1.3 The handoff hook MUST rewrite the generated repository-state block of `.claude/handoff.md` from git and keep every other line (AGENTS.md rule 17).
  - priority: MUST
  - implementation: verified
  - constrains: HandoffHook
  - acceptance: Given a handoff file with notes and a stale state block, when the hook runs, then the notes survive and the state block reflects the checkout.
  - verifiedBy: src/weft/test/test_handoff.py::test_notes_survive_and_state_is_rewritten
  - verifiedBy: src/weft/test/test_handoff.py::test_text_outside_the_generated_block_survives

- R1.4 Documents in the repository MUST NOT state that an information content entity bears a role; a role inheres in the material entity that carries the information content entity's concretization (decision 0005).
  - priority: MUST
  - implementation: verified
  - constrains: Repository
  - acceptance: Given the decision records and plans, when the role check runs, then every sentence that has an information content entity bear a role either states the concretization path or rejects the claim.
  - verifiedBy: src/weft/test/test_bfo_roles.py::test_no_document_has_an_ice_bear_a_role
  - verifiedBy: src/weft/test/test_bfo_roles.py::test_concretization_axioms_route_through_inherence

- R1.5 Every check, derivation, validation, and intent run MUST resolve shapes, vocabularies, and libraries from the installed package or the checkout, with no network request (AGENTS.md rule 9).
  - priority: MUST
  - implementation: not-started
  - constrains: Derivation, Validation, IntentRunner
  - acceptance: Given a checkout and an installed package with network access disabled, when the full test suite runs, then every test that derives, validates, or runs an intent passes.

- R1.6 The documentation build MUST include the pages `weft docs` writes for each directory of `models/` that holds a `weft.toml`, at the commit the documentation is built from, with no network request. When the bindings, a standard library, git, or a recorded commit is absent, the build MUST state what is absent on the models' index page and MUST build every other page; and CI MUST fail when a model's pages are not generated (zwelz3/weft#156; AGENTS.md rule 9).
  - priority: MUST
  - implementation: verified
  - constrains: Repository
  - acceptance: Given a checkout with the bindings and a standard library, when the pages are generated, then the profile corpus has an index at the checkout's `HEAD` and one page per package.
  - acceptance: Given an environment without the bindings, when the pages are generated, then the models' index page states that the bindings are not installed, the `weft.toml` reference is written, the script exits with status 0, and with `WEFT_DOCS_REQUIRE_MODELS` set it exits with status 1.
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_a_model_is_a_directory_of_models_that_holds_a_configuration
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_the_index_lists_each_generated_model_and_states_each_note
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_without_the_bindings_the_index_says_so_and_the_other_pages_build
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_without_a_standard_library_the_index_names_the_ways_to_get_one
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_the_pages_of_the_profile_corpus_are_those_of_the_checkouts_head
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_a_recorded_commit_the_history_lacks_is_named_and_the_other_pages_build
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_without_git_the_index_says_so
  - verifiedBy: src/weft/test/test_build_docs_pages.py::test_the_clone_is_at_the_checkouts_head_with_each_recorded_branch_at_it

## R2 Normative graph

- R2.1 Weft MUST derive the normative graph from sysml-toolkit's JSON for a project, typing each element by the class IRI the toolkit's own JSON Schema gives its metaclass.
  - priority: MUST
  - implementation: verified
  - constrains: Derivation
  - acceptance: Given the stand-in model, when the derivation runs, then every element in the toolkit's JSON appears once in the graph with an `rdf:type` equal to its metaclass's schema `$id`.
  - verifiedBy: src/weft/test/test_normative.py::test_every_element_is_typed_by_its_metaclass_schema_id
  - verifiedBy: src/weft/test/test_metamodel.py::test_every_metaclass_is_typed_in_the_sysml_namespace

- R2.2 The derivation MUST decide each reference-valued property's range from the toolkit's JSON Schema before emitting it, emit references only as IRIs, and fail on a property whose range it cannot decide (AGENTS.md rule 5).
  - priority: MUST
  - implementation: verified
  - constrains: Derivation
  - acceptance: Given the stand-in model, when the derivation runs, then no reference-valued property is emitted as a literal and the range-gap report is empty.
  - acceptance: Given a JSON element whose property has no schema range, when the derivation runs, then it fails and names the metaclass and property.
  - verifiedBy: src/weft/test/test_normative.py::test_no_reference_valued_property_is_emitted_as_a_literal
  - verifiedBy: src/weft/test/test_normative.py::test_a_reference_with_no_schema_range_fails_naming_metaclass_and_property
  - verifiedBy: src/weft/test/test_normative.py::test_a_literal_where_the_schema_declares_a_reference_fails

- R2.3 The derivation MUST mint an element's IRI under the base the configuration names for the library package that owns it (or, for a source's root namespace and the elements it owns outside the package, the library package the source belongs to as a whole, which is the case when the owned relationships of its root namespace, other than imports and the memberships of comments and documentation, are exactly one membership, whose owned member is a library package), or for the project when no library package owns it, mint requirement IRIs from declared short names, keep OMG's identifiers for standard-library elements, and never invent a base (decision 0009, AGENTS.md rule 4).
  - priority: MUST
  - implementation: verified
  - constrains: Derivation
  - acceptance: Given a configuration naming a project base and a library package base, when the derivation runs, then every element of the library package has an IRI starting with the package's base, every other project element's IRI starts with the project's base except that the IRIs of the root namespace of a source that belongs to a library package as a whole, and of the elements that root namespace owns outside the package, start with that package's base, and every requirement with a declared short name is minted from it.
  - acceptance: Given a project with no configured base, when the derivation runs, then it fails and mints nothing.
  - acceptance: Given a source whose root namespace owns an import or a comment and one library package, when the derivation runs, then the root namespace's IRI starts with the package's base; given a source whose root namespace also owns a part definition, a package, or an alias, then it starts with the project's base.
  - verifiedBy: src/weft/test/test_normative.py::test_every_element_is_minted_under_its_project_or_library_packages_base
  - verifiedBy: src/weft/test/test_profile.py::test_the_profiles_elements_have_one_iri_in_every_project
  - verifiedBy: src/weft/test/test_normative.py::test_requirements_are_minted_from_declared_short_names
  - verifiedBy: src/weft/test/test_normative.py::test_the_fprime_models_requirements_are_minted_from_declared_short_names
  - verifiedBy: src/weft/test/test_normative.py::test_concerns_are_minted_from_declared_short_names
  - verifiedBy: src/weft/test/test_normative.py::test_a_standard_library_reference_keeps_omgs_identifier
  - verifiedBy: src/weft/test/test_normative.py::test_a_project_without_a_configured_base_fails_and_mints_nothing
  - verifiedBy: src/weft/test/test_normative.py::test_a_source_holding_one_library_package_with_imports_or_comments_belongs_to_it
  - verifiedBy: src/weft/test/test_normative.py::test_a_source_holding_a_library_package_and_another_member_belongs_to_the_project
  - verifiedBy: src/weft/test/test_normative.py::test_the_fprime_models_root_namespaces_take_the_base_of_a_sole_library_package
  - verifiedBy: src/weft/test/test_normative.py::test_a_membership_owning_a_library_package_and_another_element_holds_no_sole_package

- R2.4 The derivation SHOULD pass the toolkit a project-relative source name for each file, so that the same project checked out at two paths derives the same element IRIs (`docs/plans/toolkit-identity-patch.md`, What changes in Weft). The source name is the file's path relative to the project root with `/` separators, and the file is read with LF line ends (`docs/graph-contract.md`, IRI minting; OQ2).
  - priority: SHOULD
  - implementation: verified
  - constrains: Derivation
  - acceptance: Given one project checked out at two absolute paths, when each is derived, then the two graphs are isomorphic.
  - verifiedBy: src/weft/test/test_toolkit.py::test_one_project_at_two_checkout_locations_derives_isomorphic_graphs
  - verifiedBy: src/weft/test/test_toolkit.py::test_line_ends_and_a_byte_order_mark_do_not_change_the_derived_graph

- R2.5 The derivation MUST represent `ownedRelationship` as an `rdf:List` in the metamodel's order, and SHOULD decide the representation of every other ordered property from the KerML metamodel rather than an allowlist (OQ7).
  - priority: MUST
  - implementation: in-progress
  - constrains: Derivation
  - acceptance: Given an element with three owned relationships, when the derivation runs, then a SPARQL query over `rdf:rest*/rdf:first` returns them in source order.
  - verifiedBy: src/weft/test/test_normative.py::test_owned_relationships_are_an_rdf_list_in_source_order
  - verifiedBy: src/weft/test/test_normative.py::test_only_owned_relationship_is_an_rdf_list

- R2.6 The derivation MUST mint each class or property exported from a library package under the base configured for that library package, in the configuration shipped with the package, and MUST fail on a library package with no configured base with an error that names the missing setting (decision 0009).
  - priority: MUST
  - implementation: verified
  - constrains: Derivation, OntologyExport
  - acceptance: Given a library package whose configuration names a base, when its classes and properties are exported, then every exported IRI starts with that base.
  - acceptance: Given a library package with no configured base, when the derivation runs, then it fails and the error names the missing setting.
  - verifiedBy: src/weft/test/test_ontology.py::test_every_exported_iri_starts_with_the_library_packages_base
  - verifiedBy: src/weft/test/test_ontology.py::test_the_fprime_models_nested_library_package_mints_its_classes_under_its_own_base
  - verifiedBy: src/weft/test/test_ontology.py::test_a_library_package_with_no_base_fails_naming_the_setting

## R3 Projection

- R3.1 Weft MUST derive the projection terms that are graph patterns over the normative graph by CONSTRUCT queries kept as `.rq` files, one per term group, and MUST take `proj:verdict` from sysml-toolkit's `verify` result for each satisfy claim; the verdict is not derived by a query (`docs/graph-contract.md`, Projection vocabulary).
  - priority: MUST
  - implementation: verified
  - constrains: Projection
  - acceptance: Given the normative graph of the stand-in model, when the projection runs, then every requirement, component, satisfy claim, and verification link in the model appears in the projection.
  - acceptance: Given a satisfy claim that sysml-toolkit's `verify` decides, when the projection runs, then the claim carries that verdict as `proj:verdict`, and a verdict that matches no claim, or that differs from another verdict for the same claim, is attached to none and is reported.
  - acceptance: Given a satisfy claim, when a member is inserted above it in its package, then the claim's IRI in the projection, which is minted from the IRIs of its requirement and its satisfying element, is unchanged (decision 0008).
  - acceptance: Given the normative graph of a model, when the projection runs, then each report term of decision 0016 is emitted in the report graph and in no other graph, and the report graph shares no term with the projection graph but `proj:shortName`.
  - verifiedBy: src/weft/test/test_projection.py::test_every_requirement_component_claim_and_verification_appears
  - verifiedBy: src/weft/test/test_projection.py::test_each_claim_carries_the_verdict_verify_gives_it
  - verifiedBy: src/weft/test/test_projection.py::test_the_corpus_claims_carry_a_satisfied_and_a_violated_verdict
  - verifiedBy: src/weft/test/test_projection.py::test_a_verdict_for_no_claim_or_differing_for_one_claim_is_attached_to_none_and_reported
  - verifiedBy: src/weft/test/test_projection.py::test_a_claims_iri_is_minted_from_its_two_ends_and_survives_an_insertion_above_it
  - verifiedBy: src/weft/test/test_projection.py::test_two_identical_satisfy_claims_are_one_claim_with_one_verdict
  - verifiedBy: src/weft/test/test_projection.py::test_a_claims_iri_escapes_each_end_as_a_name
  - verifiedBy: src/weft/test/test_projection.py::test_the_projection_of_the_pump_model_and_the_corpus_holds_their_named_terms
  - verifiedBy: src/weft/test/test_projection.py::test_a_concern_is_a_requirement_of_the_projection
  - verifiedBy: src/weft/test/test_projection.py::test_the_thread_queries_count_a_concern_as_a_requirement
  - verifiedBy: src/weft/test/test_projection.py::test_a_component_is_a_part_usage_with_the_component_stereotype_or_a_specialization_of_it
  - verifiedBy: src/weft/test/test_projection.py::test_a_negated_claim_is_no_satisfy_claim_and_its_verdict_is_reported
  - verifiedBy: src/weft/test/test_projection.py::test_each_projection_term_but_the_short_name_is_constructed_by_one_query
  - verifiedBy: src/weft/test/test_projection.py::test_the_thread_queries_answer_on_each_models_projection
  - verifiedBy: src/weft/test/test_toolkit.py::test_export_gives_each_satisfy_claim_the_verdict_verify_gives_it
  - verifiedBy: src/weft/test/test_projection.py::test_the_report_graph_of_the_corpus_and_the_report_fixtures_holds_their_report_terms
  - verifiedBy: src/weft/test/test_projection.py::test_the_report_graph_restates_every_trace_link_of_the_normative_graph
  - verifiedBy: src/weft/test/test_projection.py::test_a_dependency_the_profiles_trace_kind_annotates_is_a_trace_dependency_with_its_ends
  - verifiedBy: src/weft/test/test_projection.py::test_each_thread_requirement_carries_its_documentation_text
  - verifiedBy: src/weft/test/test_projection.py::test_the_report_graph_labels_each_element_a_report_term_or_a_claim_names
  - verifiedBy: src/weft/test/test_projection.py::test_the_report_graph_shares_only_the_short_name_with_the_projection_graph
  - verifiedBy: src/weft/test/test_projection.py::test_a_verification_cases_subject_bound_to_a_feature_is_its_case_subject
  - verifiedBy: src/weft/test/test_projection.py::test_comqueues_tests_are_reached_from_the_component_through_its_verification_case

- R3.2 Every term of Weft's own vocabulary (the projection terms, the profile terms, the adapter terms, and the model holon's terms) MUST take its namespace from one definition in the repository and MUST be labeled draft until the namespace is chosen (decision 0009, decision 0010, OQ15). The namespace is undecided, and this requirement is blocked on zwelz3/weft#15, which records the choice. The namespaces spike 1 used are not part of the contract and are not that choice (`docs/graph-contract.md`, Projection vocabulary).
  - priority: MUST
  - implementation: in-progress
  - constrains: Projection, Profile, Holons, DictionaryAdapter, TestInventoryAdapter, TestResultAdapter, IssueAdapter
  - acceptance: Given every vocabulary file Weft ships, when its terms are read, then every term in Weft's own vocabulary carries a draft status annotation.
  - acceptance: Given the one definition of the namespace and every vocabulary, shape, and query file Weft ships, when the namespace test runs, then it fails if a file states a namespace for Weft's own terms that differs from the definition.
  - verifiedBy: src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft
  - verifiedBy: src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition
  - verifiedBy: src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition

- R3.3 The projection MUST emit `proj:verifiedBy` from a requirement to each verification case that verifies it (`docs/plans/intent-examples.md`, Candidate intents). The projection types the case `proj:VerificationCase`, a triple that version 0.5.0 of `docs/graph-contract.md` adds to the contract (AGENTS.md rule 3).
  - priority: MUST
  - implementation: verified
  - constrains: Projection
  - acceptance: Given a requirement verified inside the objective of a verification case, when the projection runs, then the requirement has a `proj:verifiedBy` link to that case.
  - verifiedBy: src/weft/test/test_projection.py::test_a_requirement_verified_in_an_objective_is_verified_by_the_case
  - verifiedBy: src/weft/test/test_projection.py::test_every_verification_case_is_typed
  - verifiedBy: src/weft/test/test_projection.py::test_a_verify_in_an_objective_of_a_case_that_verifies_nothing_links_no_verification_case

## R4 Profile

- R4.1 Weft MUST ship `src/weft/library/WeftProfile.sysml` defining the Component, Interface, and Process stereotypes (decisions 0005 to 0007) and the trace metadata, and `sysmlv2 check --strict` MUST pass on the profile and on the corpus model in `models/profile-corpus/` (`docs/plans/profile-brief.md`, Acceptance criteria). The Material artifact stereotype is a candidate in that brief and is defined when its row is decided.
  - priority: MUST
  - implementation: verified
  - constrains: Profile
  - acceptance: Given the profile package, when `sysmlv2 check --strict` runs on it, then it reports no error.
  - acceptance: Given the corpus model, when `sysmlv2 check --strict` runs on it, then it reports no error.
  - acceptance: Given a dependency annotated with the trace kind as prefix metadata (`#trace dependency a to b;`) and the same dependency with `@Trace;` in its body, when the derivation runs on each, then the two graphs are the same.
  - verifiedBy: src/weft/test/test_profile.py::test_the_profile_passes_the_toolkits_check
  - verifiedBy: src/weft/test/test_profile.py::test_the_corpus_model_passes_the_toolkits_check
  - verifiedBy: src/weft/test/test_profile.py::test_the_trace_kind_in_a_dependency_body_derives_as_the_prefix_form

- R4.2 The trace metadata MUST hold external keys (an issue key, a commit hash, a test identifier), and the derivation MUST resolve each key to an IRI through the project's key configuration and emit the OSLC property as an object property (decision 0013).
  - priority: MUST
  - implementation: verified
  - constrains: Profile, Derivation
  - acceptance: Given a requirement whose trace metadata names a test identifier, when the derivation runs, then the graph links the requirement to the test's IRI by `oslc_rm:validatedBy`, the requirement holds no literal for the key, and no trace property holds a literal.
  - acceptance: Given a metadata usage of a specialization of the trace metadata, when the derivation runs, then each trace feature's keys are the usage's when the usage gives the feature a value, and otherwise those of the definition that gives it a value and is specialized by no other definition that gives it one.
  - acceptance: Given a metadata usage that gives a trace feature no value, and two of its definitions that give the feature different keys, where neither specializes the other and no other definition that gives the feature a value specializes either, when the derivation runs, then it fails with an error that names the usage, the feature, and both definitions.
  - acceptance: Given the same metadata usage where the two definitions give the feature the same keys, when the derivation runs, then it emits those keys.
  - verifiedBy: src/weft/test/test_profile.py::test_a_test_identifier_links_the_requirement_to_the_tests_iri
  - verifiedBy: src/weft/test/test_profile.py::test_a_test_key_on_a_verification_case_links_the_case_by_uses_test_script
  - verifiedBy: src/weft/test/test_pytest_plugin.py::test_a_test_the_model_names_the_inventory_and_the_junit_report_hold_is_one_iri
  - verifiedBy: src/weft/test/test_configuration.py::test_a_key_kind_states_that_its_keys_hold_pytest_node_ids
  - verifiedBy: src/weft/test/test_profile.py::test_the_corpus_emits_every_trace_property_as_an_object_property
  - verifiedBy: src/weft/test/test_profile.py::test_a_key_of_an_unconfigured_kind_names_the_setting
  - verifiedBy: src/weft/test/test_profile.py::test_trace_links_about_several_elements_link_each_of_them
  - verifiedBy: src/weft/test/test_profile.py::test_a_specialization_of_trace_links_emits_its_trace_triples
  - verifiedBy: src/weft/test/test_profile.py::test_a_key_bound_in_a_specialization_of_trace_links_is_emitted
  - verifiedBy: src/weft/test/test_profile.py::test_an_empty_trace_value_holds_no_key
  - verifiedBy: src/weft/test/test_profile.py::test_the_most_specific_definition_binding_a_trace_feature_gives_its_keys
  - verifiedBy: src/weft/test/test_profile.py::test_unrelated_definitions_that_bind_different_keys_fail
  - verifiedBy: src/weft/test/test_profile.py::test_each_unrelated_definition_is_compared
  - verifiedBy: src/weft/test/test_profile.py::test_definitions_in_a_cycle_that_bind_different_keys_fail
  - verifiedBy: src/weft/test/test_profile.py::test_unrelated_definitions_that_bind_the_same_keys_agree
  - verifiedBy: src/weft/test/test_profile.py::test_a_usage_value_replaces_the_value_of_every_definition
  - verifiedBy: src/weft/test/test_profile.py::test_a_cyclic_specialization_of_trace_links_is_traversed_once
  - verifiedBy: src/weft/test/test_profile.py::test_a_specializations_own_feature_fails_the_derivation_only_with_a_value

- R4.3 Every alignment row the stereotype decisions define MUST have exactly one axiom in `ontology/weft-profile-alignment.ttl`, and every axiom MUST name an existing row.
  - priority: MUST
  - implementation: not-started
  - constrains: Profile
  - acceptance: Given decisions 0005 to 0008 and the alignment file, when the alignment test runs, then it fails on a row with no axiom and on an axiom with no row.

- R4.4 A model in the repository MUST use every stereotype and every trace property, and a test MUST fail if one is unused (AGENTS.md rule 8).
  - priority: MUST
  - implementation: verified
  - constrains: Profile
  - acceptance: Given the corpus models, when the coverage test runs, then it fails if any stereotype or trace property appears in none of them.
  - verifiedBy: src/weft/test/test_profile.py::test_the_corpus_uses_every_stereotype_and_trace_property

- R4.5 Every property a profile or policy shape requires at Violation severity MUST be produced from SysML textual notation by the derivation (AGENTS.md rule 7).
  - priority: MUST
  - implementation: verified
  - constrains: Profile, Derivation
  - acceptance: Given every shape shipped with Weft, when the satisfiability test runs, then each property required at Violation severity appears in the derivation of the corpus models.
  - verifiedBy: src/weft/test/test_profile.py::test_every_violation_shape_targets_the_corpus_and_the_corpus_conforms

- R4.6 Weft MUST ship `src/weft/shapes/weft-profile.ttl` holding the SHACL shapes for the profile's rules, with the severity of each (`docs/plans/profile-brief.md`, Deliverables). The file includes the policy shapes that require a requirement the thread links to to have a declared short name, at Violation severity (decision 0008), and every thread requirement (a requirement other than a verification objective, the requirement a `verify` creates, and a requirement owned by another that has no declared short name of its own) to have a declared short name, a verification method, and a verification case that verifies it, each at Warning severity (`docs/plans/profile-brief.md`, Policy shapes).
  - priority: MUST
  - implementation: verified
  - constrains: Profile, Validation
  - acceptance: Given `src/weft/shapes/weft-profile.ttl`, when its shapes are read, then every shape states a severity.
  - acceptance: Given a derived graph with a requirement that has no verification method, when the shapes validate it, then the report names that requirement.
  - acceptance: Given a derived graph with a requirement that no verification case verifies, when the shapes validate it, then the report names that requirement.
  - verifiedBy: src/weft/test/test_profile.py::test_every_shape_states_a_severity
  - verifiedBy: src/weft/test/test_profile.py::test_a_requirement_without_a_verification_method_is_named
  - verifiedBy: src/weft/test/test_profile.py::test_a_method_on_the_definition_the_objective_or_a_case_usage_counts
  - verifiedBy: src/weft/test/test_profile.py::test_a_requirement_no_case_verifies_is_named
  - verifiedBy: src/weft/test/test_profile.py::test_a_requirement_without_a_short_name_is_warned_of
  - verifiedBy: src/weft/test/test_profile.py::test_a_nested_requirement_without_a_short_name_is_part_of_its_owners_statement

- R4.7 The profile MUST define the implementation status of a requirement, with the values `'not-started'`, `'in-progress'`, `implemented`, and `verified`, stated in textual notation by `Implementation` metadata on a requirement or concern usage, and the report graph MUST state each status as an object property whose value is one individual for each value (decision 0024).
  - priority: MUST
  - implementation: verified
  - constrains: Profile, Projection
  - acceptance: Given a requirement whose `Implementation` metadata gives a status, when the toolkit checks the model, then it reports no error, and when the same metadata annotates a requirement definition or a part definition, then the check reports an error on each.
  - acceptance: Given a requirement whose `Implementation` metadata gives a status, when the report graph is derived, then it links the requirement to that status's individual by `proj:implementationStatus`, and holds no literal for the status.
  - acceptance: Given an `Implementation` metadata usage whose status is a string, or that gives two statuses, or a requirement with two `Implementation` usages that each give a status, when the profile's shapes validate the model, then the report names at Violation severity each such metadata usage that gives a status, and no `Implementation` usage of that requirement that gives none, and given a requirement with no `Implementation` metadata or one that gives only one of its two features, then no implementation shape reports it.
  - acceptance: Given the corpus models, when the coverage test runs, then it fails if any status is unused.
  - verifiedBy: src/weft/test/test_implementation.py::test_the_toolkit_accepts_the_terms_and_rejects_them_on_another_metaclass
  - verifiedBy: src/weft/test/test_implementation.py::test_the_report_graph_states_each_status_and_each_constrained_usage
  - verifiedBy: src/weft/test/test_implementation.py::test_a_specialization_is_read_and_a_definitions_value_is_not
  - verifiedBy: src/weft/test/test_implementation.py::test_the_shape_reports_malformed_values_and_requires_neither_feature
  - verifiedBy: src/weft/test/test_implementation.py::test_the_corpus_uses_every_status_and_constrains_a_usage_and_a_feature_chain

- R4.8 The profile MUST let a requirement state the usages it constrains, apart from any `satisfy` claim, as references in textual notation, and the report graph MUST state each as an object property from the requirement to the usage; Weft MUST NOT derive a `satisfy` claim from it. The report MUST tell a requirement that is not built from one that is built and has no satisfying element and from one that is built and has no traced test, and the report of a model that states no status and no constrained usage, and that declares no member named `ImplementationKind` or `Implementation`, MUST be the same as before this item. A model that declares a member of either name and imports `WeftProfile::*` does not resolve until it removes or qualifies its own declaration. This item narrows R8.2: a requirement that is not built and has no satisfying element is listed under `not-built` ("Requirements not built, by constrained usage") and not under `unsatisfied` ("Requirements with no satisfying element") (decision 0024).
  - priority: MUST
  - implementation: verified
  - constrains: Profile, Projection, Reports
  - acceptance: Given a requirement whose `Implementation` metadata constrains a package-level usage and a feature chain, when the report graph is derived, then it links the requirement by `proj:constrains` to the usage and to the feature the chain ends at, and the projection holds no `proj:SatisfyClaim` for either; given a requirement that constrains only a feature chain, then it is not linked to the chain's first step.
  - acceptance: Given requirements that are not built, built with no satisfy claim, and built with no test, when the report is analyzed, then the first is listed under `not-built` once for each usage it constrains and not under `unsatisfied`, the second under `unsatisfied`, the third under `built-untested`, and a stereotyped component that only a requirement's `constrains` names is not listed under `unconcerned-component`.
  - acceptance: Given a report whose requirements have no status and constrain no usage, when it is rendered as Markdown and as JSON, then the Markdown has no Status column and no implementation gap kind, and the JSON rows have no `status` or `constrains` field.
  - acceptance: Given a model that declares its own `ImplementationKind` and imports it and `WeftProfile::*` by wildcard, when the toolkit checks a reference to one of its literals, then the check reports an ambiguous reference, and when the declaration is removed or the reference is qualified, then it reports no error.
  - verifiedBy: src/weft/test/test_implementation.py::test_the_report_graph_states_each_status_and_each_constrained_usage
  - verifiedBy: src/weft/test/test_implementation.py::test_a_chain_gives_the_feature_it_ends_at_and_not_its_first_step
  - verifiedBy: src/weft/test/test_implementation.py::test_a_models_own_implementation_kind_is_ambiguous_under_the_profiles_wildcard_import
  - verifiedBy: src/weft/test/test_implementation.py::test_the_terms_state_no_satisfy_claim
  - verifiedBy: src/weft/test/test_implementation.py::test_the_gap_analysis_tells_not_built_from_unsatisfied_from_untested
  - verifiedBy: src/weft/test/test_implementation.py::test_a_report_without_the_terms_writes_neither_column_nor_field
  - verifiedBy: src/weft/test/test_implementation.py::test_the_corpus_uses_every_status_and_constrains_a_usage_and_a_feature_chain

## R5 Adapters

- R5.1 A dictionary adapter MUST turn the F Prime dictionary into a source holon whose channels, events, and commands are linked to the component that defines them.
  - priority: MUST
  - implementation: verified
  - constrains: DictionaryAdapter
  - acceptance: Given the stand-in dictionary, when the adapter runs, then the source holon holds the four drop-count telemetry channels of the component that satisfies SVC-COMQUEUE-013.
  - verifiedBy: src/weft/test/test_adapters.py::test_the_dictionary_holds_the_drop_count_channels_of_the_component_satisfying_013
  - verifiedBy: src/weft/test/test_adapters.py::test_every_dictionary_entry_is_linked_to_the_part_named_by_its_component_instance
  - verifiedBy: src/weft/test/test_adapters.py::test_a_dictionary_entry_is_minted_as_the_target_of_its_key
  - verifiedBy: src/weft/test/test_adapters.py::test_the_fprime_data_uses_every_adapter_term_and_each_property_with_its_range
  - verifiedBy: src/weft/test/test_holons.py::test_the_dictionary_source_holon_holds_the_drop_count_channels
  - verifiedBy: src/weft/test/test_holons.py::test_a_source_read_from_git_holds_the_graph_its_file_gives
  - verifiedBy: src/weft/test/test_adapters.py::test_an_adapter_reads_a_documents_contents_as_it_reads_the_file

- R5.2 A test inventory adapter MUST turn the test inventory into a source holon in which each test is linked to the requirement identifiers it is tagged with.
  - priority: MUST
  - implementation: verified
  - constrains: TestInventoryAdapter
  - acceptance: Given `trace/tests.csv` from the stand-in data, when the adapter runs, then five tests are linked to SVC-COMQUEUE-013.
  - verifiedBy: src/weft/test/test_adapters.py::test_five_tests_are_tagged_with_svc_comqueue_013
  - verifiedBy: src/weft/test/test_adapters.py::test_a_test_has_the_iri_a_validated_by_key_for_it_resolves_to
  - verifiedBy: src/weft/test/test_adapters.py::test_the_fprime_data_uses_every_adapter_term_and_each_property_with_its_range
  - verifiedBy: src/weft/test/test_holons.py::test_the_test_inventory_source_holon_tags_five_tests_with_svc_comqueue_013
  - verifiedBy: src/weft/test/test_pytest_plugin.py::test_collect_only_writes_one_row_per_test_with_its_requirement_markers
  - verifiedBy: src/weft/test/test_pytest_plugin.py::test_the_inventory_and_the_junit_report_of_a_run_mint_one_iri_per_test
  - verifiedBy: src/weft/test/test_pytest_plugin.py::test_a_test_is_identified_as_pytests_junit_xml_identifies_it
  - verifiedBy: src/weft/test/test_pytest_plugin.py::test_two_tests_with_one_junit_identifier_are_refused
  - verifiedBy: src/weft/test/test_pytest_plugin.py::test_the_corpus_inventory_is_the_one_the_plugin_writes_for_the_corpus_tests
  - verifiedBy: src/weft/test/test_issues.py::test_the_corpus_inventory_tags_each_test_with_a_requirement_of_the_model
  - verifiedBy: src/weft/test/test_holons.py::test_a_source_read_from_git_holds_the_graph_its_file_gives
  - verifiedBy: src/weft/test/test_adapters.py::test_an_adapter_reads_a_documents_contents_as_it_reads_the_file

- R5.3 A test result adapter MUST turn CI test results into a source holon recording each test's latest outcome and the commit it ran at (`docs/plans/intent-examples.md`, Candidate intents).
  - priority: MUST
  - implementation: verified
  - constrains: TestResultAdapter
  - acceptance: Given a test report for the five tests of SVC-COMQUEUE-013, when the adapter runs, then each test's outcome and commit are in the source holon.
  - verifiedBy: src/weft/test/test_adapters.py::test_each_tagged_test_has_its_outcome_and_commit
  - verifiedBy: src/weft/test/test_adapters.py::test_a_junit_report_gives_each_test_its_outcome
  - verifiedBy: src/weft/test/test_adapters.py::test_two_reports_of_one_test_at_two_commits_give_two_results_of_the_test_a_key_names
  - verifiedBy: src/weft/test/test_adapters.py::test_a_result_has_the_start_time_its_report_gives_with_a_utc_offset
  - verifiedBy: src/weft/test/test_report.py::test_the_corpus_keys_inventory_and_reports_meet_on_each_test_the_model_names
  - verifiedBy: src/weft/test/test_adapters.py::test_the_fprime_data_uses_every_adapter_term_and_each_property_with_its_range
  - verifiedBy: src/weft/test/test_holons.py::test_the_test_result_source_holon_holds_each_tests_outcome_and_commit
  - verifiedBy: src/weft/test/test_holons.py::test_a_source_read_from_git_holds_the_graph_its_file_gives
  - verifiedBy: src/weft/test/test_adapters.py::test_an_adapter_reads_a_documents_contents_as_it_reads_the_file

- R5.4 An issue synchronization step SHOULD read issue state from an issue system and write it, with its synchronization time and the issue system it was read from, as a snapshot file in the checkout, and validation and reports MUST NOT call that step or make a network request. An issue adapter SHOULD read the snapshot from git into a source holon whose context holds the synchronization time (OQ13).
  - priority: SHOULD
  - implementation: verified
  - constrains: IssueAdapter
  - acceptance: Given a recorded issue snapshot and the key kind its source names, when the adapter runs, then each issue is minted as the target of its key of that kind, which need not be a number, each issue's key, status, and resolution are in the source holon, and the snapshot's synchronization time is in the source holon's context.
  - verifiedBy: src/weft/test/test_issues.py::test_a_synchronization_pages_through_every_issue_and_pull_request
  - verifiedBy: src/weft/test/test_issues.py::test_weft_sync_issues_writes_the_snapshot_the_configuration_names
  - verifiedBy: src/weft/test/test_issues.py::test_an_issue_is_minted_as_the_target_of_its_key_with_its_state
  - verifiedBy: src/weft/test/test_issues.py::test_weft_sync_issues_reads_the_repository_whose_issues_the_issue_base_names
  - verifiedBy: src/weft/test/test_issues.py::test_a_snapshot_is_refused_under_the_base_of_another_issue_system
  - verifiedBy: src/weft/test/test_issues.py::test_the_corpus_source_holons_load_and_a_report_shows_the_tracked_issues_state
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_refuses_two_issue_snapshots_of_one_base_paired_with_one_ref
  - verifiedBy: src/weft/test/test_issues.py::test_the_corpus_snapshots_hold_the_issues_the_model_tracks_and_use_every_issue_term
  - verifiedBy: src/weft/test/test_issues.py::test_a_key_that_is_not_a_number_resolves_under_the_key_kind_its_source_names
  - verifiedBy: src/weft/test/test_issues.py::test_a_snapshot_written_before_the_key_column_gives_its_triples_and_each_issues_key
  - verifiedBy: src/weft/test/test_issues.py::test_a_snapshot_is_read_under_the_base_of_its_key_kind
  - verifiedBy: src/weft/test/test_issues.py::test_weft_sync_issues_writes_only_the_snapshots_of_the_issue_key_kind
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_reads_issue_snapshots_of_two_key_kinds_paired_with_one_ref
  - verifiedBy: src/weft/test/test_configuration.py::test_an_issue_snapshots_key_kind_may_take_its_base_from_another_file
  - verifiedBy: src/weft/test/test_holons.py::test_an_issue_snapshots_source_holon_states_its_synchronization_time_in_its_context
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_shows_each_linked_issues_state_without_a_network_request
  - verifiedBy: src/weft/test/test_cli.py::test_validation_and_a_report_neither_synchronize_issues_nor_make_a_network_request

## R6 Holons

- R6.1 Weft MUST mint one version holon per recorded ref that holds a model, holding that ref's normative graph as an interior graph and its projection in the holon's projection layer (decision 0003), and naming the commit the ref resolved to. The projection layer holds two graphs, the projection and the report graph (decision 0016). A recorded ref holds no model when the source patterns it is derived with select no file at its commit. `weft report` and `weft docs` MUST skip such a ref and name it on standard error, and MUST fail when the ref they are given, or the ref `--compare` names, holds no model (decision 0010).
  - priority: MUST
  - implementation: verified
  - constrains: Holons
  - acceptance: Given two tags of the stand-in model, when the holons are built, then each tag has its own version holon and each names its commit.
  - acceptance: Given a version holon, when its layers are read, then the normative graph is registered by `cga:hasInterior` and the projection and the report graph by `cga:hasProjection`.
  - acceptance: Given a project whose current ref `main` holds no model and whose recorded branch `feature` holds one, when `weft report feature` and `weft docs feature` run, then each succeeds and names `main` on standard error, and the model holon holds no version holon of `main`; when `weft report main`, `weft report feature --compare main`, or `weft docs main` runs, then it fails.
  - verifiedBy: src/weft/test/test_holons.py::test_each_tag_of_the_fprime_model_has_its_own_version_holon_naming_its_commit
  - verifiedBy: src/weft/test/test_holons.py::test_only_the_capture_holon_holds_svc_comqueue_013
  - verifiedBy: src/weft/test/test_holons.py::test_each_fprime_ref_holds_the_verification_case_of_comqueues_existing_tests
  - verifiedBy: src/weft/test/test_holons.py::test_a_version_holon_registers_its_normative_graph_and_its_projection
  - verifiedBy: src/weft/test/test_holons.py::test_each_version_holons_report_graph_is_a_projection_layer_under_the_holons_iri
  - verifiedBy: src/weft/test/test_holons.py::test_the_fprime_holons_use_every_model_term_and_each_holon_kind
  - verifiedBy: src/weft/test/test_holons.py::test_building_the_fprime_holons_takes_a_bounded_time
  - verifiedBy: src/weft/test/test_holons.py::test_each_ref_is_derived_with_the_configuration_at_its_commit
  - verifiedBy: src/weft/test/test_holons.py::test_each_fprime_tag_is_derived_with_the_configuration_its_commit_holds
  - verifiedBy: src/weft/test/test_holons.py::test_a_commit_without_a_configuration_uses_the_working_trees_and_records_it
  - verifiedBy: src/weft/test/test_holons.py::test_a_version_holons_context_names_its_ref_commit_configuration_and_weft
  - verifiedBy: src/weft/test/test_holons.py::test_a_configuration_or_shapes_file_at_a_commit_that_is_invalid_is_named
  - verifiedBy: src/weft/test/test_cli.py::test_a_recorded_ref_that_holds_no_model_is_skipped_and_named
  - verifiedBy: src/weft/test/test_cli.py::test_a_named_ref_that_holds_no_model_fails_report_and_docs
  - verifiedBy: src/weft/test/test_cli.py::test_the_model_holon_holds_no_version_holon_for_a_skipped_ref

- R6.2 Weft MUST build one model holon per project configuration that reaches each version holon and each source holon through a portal.
  - priority: MUST
  - implementation: verified
  - constrains: Holons
  - acceptance: Given a project with two refs and two source holons, when the model holon is built, then a portal query from it reaches all four.
  - verifiedBy: src/weft/test/test_holons.py::test_a_portal_query_from_the_model_holon_reaches_every_version_and_source_holon
  - verifiedBy: src/weft/test/test_holons.py::test_a_version_holons_portal_is_labeled_with_its_ref
  - verifiedBy: src/weft/test/test_holons.py::test_the_model_and_version_holons_carry_the_holon_types_of_decision_0010
  - verifiedBy: src/weft/test/test_holons.py::test_every_holon_portal_and_layer_graph_is_minted_under_the_projects_base
  - verifiedBy: src/weft/test/test_holons.py::test_the_minted_iris_and_labels_are_the_contracts
  - verifiedBy: src/weft/test/test_holons.py::test_the_fprime_source_holons_are_those_its_configuration_names
  - verifiedBy: src/weft/test/test_holons.py::test_a_change_to_the_pairing_applies_only_to_refs_at_or_after_it
  - verifiedBy: src/weft/test/test_holons.py::test_only_the_sources_the_configuration_names_are_accepted
  - verifiedBy: src/weft/test/test_holons.py::test_the_sources_of_each_ref_come_from_the_configuration_it_is_derived_with
  - verifiedBy: src/weft/test/test_holons.py::test_sources_that_do_not_name_one_holon_each_are_refused
  - verifiedBy: src/weft/test/test_holons.py::test_a_source_naming_a_recorded_branch_and_tag_by_their_short_name_is_refused
  - verifiedBy: src/weft/test/test_configuration.py::test_a_project_names_its_source_holons_and_its_policy_shapes
  - verifiedBy: src/weft/test/test_configuration.py::test_a_malformed_source_or_shape_pattern_is_refused

- R6.3 Membrane validation of a version holon MUST apply the project's policy shapes from its boundary to its interior and report each violation with the focus node's IRI.
  - priority: MUST
  - implementation: verified
  - constrains: Holons, Validation
  - acceptance: Given a model with a requirement that has no verification method, when the version holon is validated, then the report names that requirement.
  - verifiedBy: src/weft/test/test_holons.py::test_membrane_validation_names_a_requirement_without_a_verification_method
  - verifiedBy: src/weft/test/test_holons.py::test_the_profiles_component_shapes_reach_each_component_of_the_capture_ref
  - verifiedBy: src/weft/test/test_holons.py::test_every_version_holon_registers_the_one_policy_boundary_graph
  - verifiedBy: src/weft/test/test_holons.py::test_a_ref_is_validated_with_the_project_policy_at_its_commit
  - verifiedBy: src/weft/test/test_holons.py::test_a_version_configured_at_its_commit_names_the_commit_and_its_project_policy
  - verifiedBy: src/weft/test/test_service.py::test_validate_reports_a_requirement_without_a_verification_method

- R6.4 The project configuration MUST record the commit of each baseline tag, and the derivation MUST fail when a baseline tag resolves to another commit (decision 0010, References to versions).
  - priority: MUST
  - implementation: verified
  - constrains: Derivation, Holons
  - acceptance: Given a configuration that records a baseline tag's commit and a checkout in which the tag resolves to another commit, when the derivation runs, then it fails.
  - verifiedBy: src/weft/test/test_holons.py::test_a_baseline_tag_that_resolves_to_another_commit_fails_the_derivation
  - verifiedBy: src/weft/test/test_holons.py::test_a_recorded_ref_that_does_not_resolve_fails_naming_it
  - verifiedBy: src/weft/test/test_holons.py::test_sources_are_read_at_the_commit_and_not_from_the_working_tree
  - verifiedBy: src/weft/test/test_holons.py::test_a_branch_without_a_local_branch_resolves_to_origins
  - verifiedBy: src/weft/test/test_configuration.py::test_a_project_records_its_repository_branches_and_baseline_tags
  - verifiedBy: src/weft/test/test_configuration.py::test_a_malformed_ref_or_repository_is_refused
  - verifiedBy: src/weft/test/test_configuration.py::test_a_ref_name_is_accepted_exactly_when_git_creates_it

- R6.5 Weft MUST NOT traverse a portal typed `cga:SealedPortal`, a portal typed a subclass of `cga:SealedPortal` when one named graph states the whole `rdfs:subClassOf` chain from its type, a portal that has `cga:isTraversable false`, or a portal template that has `cga:isTraversable false`. Weft MUST seal a portal with the exact type `cga:SealedPortal`, MUST write `cga:isTraversable` as an `xsd:boolean`, and MUST suspend a portal template only with `cga:isTraversable false`, never by typing it `cga:SealedPortal` or a subclass of it (decision 0010, Guidance, not enforcement).
  - priority: MUST
  - implementation: verified
  - constrains: Holons, IntentRunner
  - acceptance: Given a sealed portal and a portal with `cga:isTraversable false`, when Weft is asked to traverse each, then it traverses neither.
  - acceptance: Given a portal template with `cga:isTraversable false`, when holonic's `traverse_template` is called on it, then it raises `SealedPortalError` naming the template and injects nothing.
  - acceptance: Given the model holon of a project whose configuration marks a source-holon input closed, when the registry is validated against holonic's `cga-shapes.ttl`, then no result has Violation severity, and the closed input's template has `cga:isTraversable "false"^^xsd:boolean` and no type but `cga:PortalTemplate`.
  - verifiedBy: src/weft/test/test_holons.py::test_a_sealed_portal_and_a_portal_that_is_not_traversable_are_not_traversed
  - verifiedBy: src/weft/test/test_holons.py::test_holonic_refuses_a_suspended_template_and_injects_nothing
  - verifiedBy: src/weft/test/test_holons.py::test_the_registry_with_a_suspended_template_has_no_violation_of_holonics_shapes
  - verifiedBy: src/weft/test/test_holons.py::test_a_closed_input_keeps_its_template_and_only_that_template_is_not_traversable

- R6.6 The model holon's interior MUST hold the model's description: its project and repository, its recorded refs that hold a model (R6.1) with the commit each resolved to at the last derivation, which ref is current when that ref holds a model, and one `cga:Capability` per intent the model offers, whose `cga:producesOutput` is the intent's shape graph and whose `cga:requiresInput` values are the source holons (decision 0010, The model and its holon; Intents).
  - priority: MUST
  - implementation: verified
  - constrains: Holons
  - acceptance: Given a project configuration with two recorded refs and two intents, when the model holon is built, then its interior names both refs with their commits, marks one ref current, and holds one `cga:Capability` per intent.
  - verifiedBy: src/weft/test/test_holons.py::test_the_model_holons_interior_describes_the_project_its_refs_and_its_intents
  - verifiedBy: src/weft/test/test_holons.py::test_the_fprime_source_holons_are_those_its_configuration_names
  - verifiedBy: src/weft/test/test_holons.py::test_the_minted_iris_and_labels_are_the_contracts
  - verifiedBy: src/weft/test/test_cli.py::test_the_model_holon_holds_no_version_holon_for_a_skipped_ref

## R7 Intents

- R7.1 The intent runner MUST run an intent on a recorded ref and a focus element in an ephemeral working holon: it registers a copy of the intent's shape graph as the holon's boundary, traverses the intent's portal template for each input into the holon with an agent IRI minted under the project's base, validates the holon's membrane, and removes the holon after the run, registering no portal (decision 0010, Intents). The run's result MUST carry the provenance record that names the agent and the commit the ref resolved to (`docs/plans/mcp-service.md`, Tools).
  - priority: MUST
  - implementation: verified
  - constrains: IntentRunner
  - acceptance: Given an intent and a ref, when the runner runs it, then the provenance record in the result holds a `prov:Activity` associated with the agent and names the commit the ref resolved to.
  - acceptance: Given a completed run, when the store is read, then the working holon is absent and the store holds the same portals and templates as before the run.
  - verifiedBy: src/weft/test/test_intent.py::test_a_runs_provenance_names_its_agent_and_the_commit_the_ref_resolved_to
  - verifiedBy: src/weft/test/test_intent.py::test_a_completed_run_leaves_no_working_holon_and_the_same_portals_and_templates
  - verifiedBy: src/weft/test/test_intent.py::test_a_conforming_run_returns_what_the_shape_reaches_from_the_focus
  - verifiedBy: src/weft/test/test_intent.py::test_a_run_with_a_violation_returns_no_content_and_names_each_missing_path
  - verifiedBy: src/weft/test/test_intent.py::test_a_run_that_raises_leaves_the_store_as_it_was

- R7.2 Weft MUST ship the verification status intent for a requirement, which holds the requirement, its satisfy claims, the verification cases that verify it, and the latest result of each case's tests.
  - priority: MUST
  - implementation: not-started
  - constrains: IntentRunner
  - acceptance: Given the complete fixture for SVC-COMQUEUE-013, when the intent runs, then the working holon conforms.
  - acceptance: Given the fixture with the test results removed, when the intent runs, then the report has a Violation that names the missing property and no content is returned.

- R7.3 Weft MUST ship the verification task intent for a requirement, which holds the requirement, its verification method, the satisfying component, the dictionary rows that component defines, and its existing tests.
  - priority: MUST
  - implementation: verified
  - constrains: IntentRunner
  - acceptance: Given the stand-in model, dictionary, and test inventory, when the intent runs on SVC-COMQUEUE-013, then the working holon conforms and holds the four drop-count channels.
  - acceptance: Given the dictionary removed, when the intent runs, then the report has a Violation that names the missing property.
  - verifiedBy: src/weft/test/test_intent.py::test_the_verification_task_for_svc_comqueue_013_conforms_and_holds_the_drop_counts
  - verifiedBy: src/weft/test/test_intent.py::test_the_verification_task_without_the_dictionary_names_the_missing_property
  - verifiedBy: src/weft/test/test_intent.py::test_the_verification_task_for_svc_comqueue_013_holds_comqueues_existing_tests
  - verifiedBy: src/weft/test/test_intent.py::test_the_verification_task_for_a_component_with_no_verification_case_holds_no_test
  - verifiedBy: src/weft/test/test_intent.py::test_a_conforming_run_returns_what_the_shape_reaches_from_the_focus

- R7.4 Every property an intent requires at Violation severity MUST be produced by one of the intent's queries, and intents MUST reuse a shared query rather than restate it.
  - priority: MUST
  - implementation: verified
  - constrains: IntentRunner
  - acceptance: Given every intent Weft ships, when the intent test runs, then each required property is produced by one of that intent's queries and the satisfy-claim query exists once.
  - verifiedBy: src/weft/test/test_intent.py::test_every_property_an_intent_requires_at_violation_severity_is_one_its_queries_produce
  - verifiedBy: src/weft/test/test_intent.py::test_the_satisfy_claim_query_exists_once_and_every_intent_reads_its_queries_from_one_place
  - verifiedBy: src/weft/test/test_intent.py::test_a_malformed_intent_definition_is_refused
  - verifiedBy: src/weft/test/test_intent.py::test_a_required_term_no_query_constructs_is_reported

- R7.5 A test MUST run every intent Weft ships against a model in this repository (AGENTS.md rule 8).
  - priority: MUST
  - implementation: verified
  - constrains: IntentRunner
  - acceptance: Given the intents directory, when the coverage test runs, then it fails if an intent has no fixture run.
  - verifiedBy: src/weft/test/test_intent.py::test_every_intent_weft_ships_has_a_fixture_run_on_a_model_in_this_repository

- R7.6 The model holon's boundary MUST offer, for each intent, one `cga:PortalTemplate` per source holon the intent names and one per recorded ref whose source is that ref's version holon, each carrying the intent's query for that input and serving the intent's `cga:Capability` through `cga:servesCapability` (decision 0010, Intents).
  - priority: MUST
  - implementation: verified
  - constrains: Holons, IntentRunner
  - acceptance: Given a project with two recorded refs and an intent that names one source holon, when the model holon is built, then three templates serve the intent's capability, one from each version holon and one from the source holon.
  - acceptance: Given a recorded ref removed from the configuration, when the model holon is rebuilt, then no template's source is that ref's version holon.
  - verifiedBy: src/weft/test/test_holons.py::test_an_intent_is_offered_one_template_per_recorded_ref_and_per_source_holon_it_names
  - verifiedBy: src/weft/test/test_holons.py::test_a_ref_removed_from_the_configuration_leaves_no_template_reading_its_version_holon
  - verifiedBy: src/weft/test/test_holons.py::test_the_fprime_holons_use_every_model_term_and_each_holon_kind

- R7.7 The project configuration MUST be able to mark a source-holon input of an intent closed, and the model holon's boundary MUST then still offer that input's template, marked `cga:isTraversable false`. The configuration MUST NOT be able to close the input that reads the selected ref's version holon (decision 0010, Guidance, not enforcement).
  - priority: MUST
  - implementation: verified
  - constrains: Holons, IntentRunner
  - acceptance: Given a configuration that marks one source-holon input of an intent closed, when the model holon is built, then that input's template still serves the intent's capability and has `cga:isTraversable false`, and no other template of the intent has `cga:isTraversable false`.
  - acceptance: Given a configuration that marks closed the input of an intent that reads the selected ref's version holon, when the configuration is read, then it is refused and the error names the setting.
  - verifiedBy: src/weft/test/test_holons.py::test_a_closed_input_keeps_its_template_and_only_that_template_is_not_traversable
  - verifiedBy: src/weft/test/test_configuration.py::test_a_malformed_intent_or_a_closed_version_input_is_refused
  - verifiedBy: src/weft/test/test_configuration.py::test_a_project_names_the_intents_it_offers_and_closes_a_source_holons_input

- R7.8 When `traverse_template` raises `SealedPortalError` for an input's template, the intent runner MUST end the run with a denial report that names the template and the input it serves, return no content, and remove the working holon (decision 0010, Guidance, not enforcement).
  - priority: MUST
  - implementation: verified
  - constrains: IntentRunner
  - acceptance: Given an intent whose source-holon input the configuration marks closed, when the runner runs it, then the result is a denial report that names that input's template and the source holon the input reads, it carries no content, and the store holds no working holon.
  - verifiedBy: src/weft/test/test_intent.py::test_a_closed_input_ends_the_run_with_a_denial_and_no_content
  - verifiedBy: src/weft/test/test_intent.py::test_a_run_stops_at_the_first_closed_input_and_traverses_no_other
  - verifiedBy: src/weft/test/test_intent.py::test_a_template_sealed_by_its_type_is_raised_not_reported_as_a_closed_input

- R7.9 A project MUST be able to define an intent in its own repository, in the definition format of an intent Weft ships, and offer it through its configuration, and Weft MUST offer, list, and run it as it does an intent Weft ships. The intent's shape graph MUST be `{project base}intent/{name}` and its shapes MUST be under `{project base}intent/{name}/`, and a project intent with the name of an intent Weft ships MUST be refused (decision 0010, Project intents).
  - priority: MUST
  - implementation: verified
  - constrains: Holons, IntentRunner, McpService
  - acceptance: Given the profile corpus, whose configuration names a project intent, in a git repository that the test builds from the corpus's files with a ref it records, when the model holon is built for a run, then it offers the intent's capability and templates as R6.6 and R7.6 state, and when `run_intent` runs the intent on that ref and a focus element, then the result is as R7.1 states.
  - acceptance: Given a project intent whose shape graph or one of whose shapes is not under `{project base}intent/{name}`, when the intent is read, then it is refused and the error names the IRI.
  - acceptance: Given an `[intent.<name>]` table whose name is both an intent Weft ships and a directory under the `intents` directory, when `list_intents` is called, or `run_intent` is called for a project intent, then the call is refused and the error names the intent and both definitions. When `run_intent` is called with that name, the intent Weft ships is run.
  - acceptance: Given a directory under the `intents` directory that no table names and whose `shape.ttl` is malformed, when `list_intents` is called, then the directory is not read and the call lists the offered intents.
  - acceptance: Given a project intent with one input that names a shipped query in the table form and another that names, as a string, a file of the project's `queries` directory with the name of a shipped query, when the intent is read, then the first input carries the shipped query and the second the project's file.
  - acceptance: Given a project intent one of whose files differs in the working tree from `HEAD`, when the intent runs, then the run reads the working tree's file and its provenance names the commit `HEAD` names and states that the definition differs from it.
  - acceptance: Given a repository whose `HEAD` names no commit, when a project intent runs, then its provenance states that `HEAD` names no commit and that the definition differs.
  - acceptance: Given a project intent whose `shape.ttl` or a query file it names is not tracked by the index, when the intent is read, then it is refused and the error names the file.
  - acceptance: Given a configuration that marks a source-holon input of a project intent closed, when the intent runs, then the result is the denial R7.8 states.
  - acceptance: Given this repository, when the coverage test runs, then it fails unless a model in the repository defines a project intent that reads a query of its own and a shipped query, and a test runs that intent (AGENTS.md rule 8).
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_corpus_intent_runs_on_a_requirement_that_holds_what_it_requires
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_model_holon_of_a_run_offers_the_corpus_intent_and_that_of_a_report_does_not
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_projects_intent_is_read_with_its_iris_under_the_projects_base
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_projects_intent_the_rules_refuse_is_refused_naming_the_intent_and_the_file
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_listing_and_a_projects_run_refuse_a_table_or_a_value_that_names_no_one_intent
  - verifiedBy: src/weft/test/test_project_intents.py::test_no_problem_with_a_projects_intents_stops_a_run_of_a_shipped_intent
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_malformed_intent_fails_its_own_run_and_the_listing_and_no_other_run
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_string_names_the_projects_query_and_the_table_a_shipped_one_of_the_same_name
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_run_reads_the_working_trees_definition_and_its_provenance_states_the_difference
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_file_of_the_definition_that_git_does_not_track_is_refused
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_link_that_leads_outside_the_repository_is_refused
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_closed_input_of_the_corpus_intent_ends_the_run_with_a_denial
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_model_of_this_repository_defines_an_intent_with_its_own_and_a_shipped_query
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_command_runs_the_corpus_intent_and_passes

- R7.10 When Weft reads an intent, it MUST refuse a project intent whose definition the rules for an intent Weft ships refuse; it MUST refuse a project intent in which a property shape at Violation severity, which a property shape without `sh:severity` has, has a path predicate that is the predicate of no CONSTRUCT template triple of the intent's queries, or an `sh:hasValue` IRI that no such triple whose predicate is the path's last step holds at that step's far end; and it MUST refuse, in the queries of every intent, shipped intents included, a `FROM` clause, a `FROM NAMED` clause, and a `SERVICE` pattern. The error MUST name the file, and for the second refusal the shape and the term (decision 0010, Project intents; AGENTS.md rules 7 and 9).
  - priority: MUST
  - implementation: verified
  - constrains: IntentRunner
  - acceptance: Given a project intent whose `intent.toml` holds a key the definition format does not define, whose query holds a `#` outside the IRI of a `PREFIX` or `BASE` line, or whose shape graph holds a triple the walk from the focus shape does not reach, when the intent is read, then it is refused and the error names the file.
  - acceptance: Given a project intent with a property shape at Violation severity whose path predicate no query of the intent constructs, when the intent is read, then it is refused and the error names the shape and the predicate.
  - acceptance: Given the same property shape with no `sh:severity`, when the intent is read, then it is refused as at Violation severity, and given it at Warning severity, then the intent is read.
  - acceptance: Given a property shape at Violation severity whose `sh:hasValue` IRI a query constructs only as the object of a triple whose predicate is not the path's last step, when the intent is read, then it is refused and the error names the shape and the IRI.
  - acceptance: Given a project intent with a query that holds a `FROM` clause, when the intent is read, then it is refused and the error names the query file.
  - acceptance: Given a project intent with a query that holds a `FROM NAMED` clause, when the intent is read, then it is refused and the error names the query file.
  - acceptance: Given a project intent with a query that holds a `SERVICE` pattern, when the intent is read, then it is refused and the error names the query file.
  - acceptance: Given the intents Weft ships, when they are read, then each is read, and a copy of a shipped query with a `FROM` clause added is refused.
  - verifiedBy: src/weft/test/test_intent.py::test_every_shipped_query_and_intent_is_read_and_a_copy_with_a_from_clause_is_refused
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_projects_intent_the_rules_refuse_is_refused_naming_the_intent_and_the_file
  - verifiedBy: src/weft/test/test_project_intents.py::test_an_unproduced_warning_and_an_earlier_patch_version_are_read

- R7.11 A project intent MUST remain an extension of Weft: `check` and `validate` MUST give the same result whether or not the configuration names project intents; `report` and `docs` MUST give that result whenever each `[intent.<name>]` table names an intent Weft ships or a directory under the `intents` directory, whatever the definitions hold, and MUST refuse a table that names neither; a run of a project intent MUST read no other project intent's definition; a run of an intent Weft ships MUST read no project intent, and `list_intents` and the result of `run_intent` MUST state for each intent whether Weft ships it or the project defines it (decision 0010, Project intents).
  - priority: MUST
  - implementation: verified
  - constrains: Cli, IntentRunner, McpService
  - acceptance: Given a project whose configuration names an intent Weft ships and a project intent whose `shape.ttl` is malformed, when `weft check`, `weft validate`, `weft report`, and `weft docs` run, then each gives the output and the status it gives when the configuration names no project intent.
  - acceptance: Given the same project, when `run_intent` runs the intent Weft ships, then the run completes as it does without the project intent, and when `list_intents` is called, then it fails and the error names the project intent.
  - acceptance: Given a project with a second, well-formed project intent beside the malformed one, when `run_intent` runs the well-formed intent, then the run completes.
  - acceptance: Given an `[intent.<name>]` table whose name is neither an intent Weft ships nor a directory under the `intents` directory, when `weft report` or `weft docs` runs, then it is refused and the error names the table.
  - acceptance: Given an `intents` value that is not a path `checked_path` accepts or that names no directory, when `weft check` and `weft validate` run, then each gives the output and the status it gives without the key.
  - acceptance: Given a project whose configuration names an intent Weft ships and a well-formed project intent, when `list_intents` is called and each intent is run, then the listing gives `origin` `shipped` for the first and `project` for the second, and each run's result gives the same `origin` as the listing.
  - verifiedBy: src/weft/test/test_project_intents.py::test_no_core_command_changes_with_a_malformed_project_intent
  - verifiedBy: src/weft/test/test_project_intents.py::test_every_holon_graph_holds_the_triples_it_held_without_the_projects_intent
  - verifiedBy: src/weft/test/test_project_intents.py::test_no_core_command_changes_with_the_corpus_intent
  - verifiedBy: src/weft/test/test_project_intents.py::test_check_and_validate_do_not_read_the_intents_value
  - verifiedBy: src/weft/test/test_project_intents.py::test_report_and_docs_refuse_a_table_that_names_no_intent_and_name_it
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_malformed_intent_fails_its_own_run_and_the_listing_and_no_other_run
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_run_of_a_shipped_intent_reads_no_project_intent
  - verifiedBy: src/weft/test/test_project_intents.py::test_no_problem_with_a_projects_intents_stops_a_run_of_a_shipped_intent
  - verifiedBy: src/weft/test/test_project_intents.py::test_no_core_command_changes_with_a_shared_name_or_an_unused_intents_value
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_table_that_names_no_shipped_intent_stops_every_run_without_the_intents_key
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_listing_and_each_run_state_the_same_origin
  - verifiedBy: src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract

- R7.12 A project MUST be able to run one of its intents on a recorded ref and a focus element of a project, such as a fixture project, from Python and with the command `weft intent run INTENT REF --focus FOCUS` without starting the MCP service, and receive the run's findings, content, denial, and provenance; the command MUST write them as one JSON object with the fields of the output of `run_intent`, and its runs MUST name the agent `weft/{package version}`. The command MUST end with status 0 when the run passes and with status 1 when the run is denied, its report has a Violation, or the run cannot start, and when the run cannot start it MUST write the error to standard error and nothing to standard output (decision 0010, Project intents).
  - priority: MUST
  - implementation: verified
  - constrains: Cli, IntentRunner
  - acceptance: Given the profile corpus's project intent in a git repository that the test builds from the corpus's files with a ref it records, and a focus element that holds every property the intent requires, when the command runs the intent on that ref, then it ends with status 0 and writes a JSON object whose `passed` is true and whose `agent.iri` is `{project base}agent/` followed by the escaped `weft/{package version}`.
  - acceptance: Given a focus element that lacks a property the intent requires at Violation severity, when the Python function runs the intent, then the result holds a finding that names the property's path and no content, and when the command runs it, then it ends with status 1 and names the path.
  - acceptance: Given a configuration that marks a source-holon input of the intent closed, when the command runs the intent, then it ends with status 1 and names the template of the closed input.
  - acceptance: Given a project intent the reader refuses, or a ref the configuration does not record, when the command runs, then it ends with status 1, writes the error to standard error, and writes nothing to standard output.
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_command_runs_the_corpus_intent_and_passes
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_requirement_without_a_property_fails_the_function_and_the_command_by_its_path
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_closed_input_ends_the_command_with_a_denial_that_names_the_template
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_run_that_cannot_start_writes_the_error_the_function_raises_and_no_output
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_command_the_function_and_the_service_give_one_result
  - verifiedBy: src/weft/test/test_project_intents.py::test_the_function_names_the_agent_and_reads_the_files_its_caller_gives

- R7.13 A project intent MUST state, in the key `contract` of its `intent.toml`, the version of the graph contract it was written against, and while the installed contract's major version is 0, Weft MUST read the intent only when that version has the installed contract's major and minor version and a patch version not later than the installed one; the rule for a contract at 1.0 or later is set with the 1.0 criteria. Weft MUST otherwise refuse the intent when it reads it, with a message that names the file, the stated version, and the installed contract's version, and MUST refuse a `contract` key in an intent Weft ships (decision 0010, Project intents; decision 0020).
  - priority: MUST
  - implementation: verified
  - constrains: IntentRunner
  - acceptance: Given a project intent that states the installed contract's version, or an earlier patch version of the same major and minor version, when the intent is read, then it is read.
  - acceptance: Given a project intent that states an earlier minor version, a later minor version, or a later patch version of the installed contract's major and minor version, when the intent is read, then it is refused and the message names `intent.toml`, the stated version, and the installed contract's version.
  - acceptance: Given a project intent with no `contract` key, or with a value that is not three non-negative integers joined by `.`, when the intent is read, then it is refused and the message names the file and the key.
  - acceptance: Given an intent Weft ships, when the shipped intents are read, then no definition holds a `contract` key, and a copy of one with the key added is refused.
  - acceptance: Given the installed package, when the contract version test runs, then the version the package holds is the version `docs/graph-contract.md` states.
  - verifiedBy: src/weft/test/test_intent.py::test_a_malformed_intent_definition_is_refused
  - verifiedBy: src/weft/test/test_intent.py::test_every_shipped_query_and_intent_is_read_and_a_copy_with_a_from_clause_is_refused
  - verifiedBy: src/weft/test/test_intent.py::test_the_package_holds_the_version_the_graph_contract_states
  - verifiedBy: src/weft/test/test_project_intents.py::test_a_projects_intent_the_rules_refuse_is_refused_naming_the_intent_and_the_file
  - verifiedBy: src/weft/test/test_project_intents.py::test_an_unproduced_warning_and_an_earlier_patch_version_are_read

## R8 Reports

- R8.1 Weft MUST render a requirements traceability matrix with one row per requirement, listing its parent, derived requirements, satisfying elements with the verdict of each claim, verification cases, issues, commits, and tests.
  - priority: MUST
  - implementation: verified
  - constrains: Reports
  - acceptance: Given the stand-in model and its adapters, when the matrix is rendered, then SVC-COMQUEUE-013's row lists its satisfying component and its five tests.
  - verifiedBy: src/weft/test/test_report.py::test_svc_comqueue_013s_row_lists_its_satisfying_component_and_its_five_tests
  - verifiedBy: src/weft/test/test_report.py::test_the_captured_ref_shows_svc_comqueue_013_with_method_test_and_no_traced_test
  - verifiedBy: src/weft/test/test_report.py::test_svc_comqueue_013_is_new_between_the_base_and_the_captured_ref
  - verifiedBy: src/weft/test/test_report.py::test_svc_comqueue_013_is_removed_between_the_captured_and_the_base_ref
  - verifiedBy: src/weft/test/test_report.py::test_the_fixtures_rows_carry_each_column
  - verifiedBy: src/weft/test/test_report.py::test_a_test_inventory_and_test_reports_give_each_linked_test_its_state_and_the_test_gap
  - verifiedBy: src/weft/test/test_report.py::test_a_result_is_a_latest_result_unless_another_of_the_test_started_later
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_shows_each_linked_tests_inventory_state_and_latest_result
  - verifiedBy: src/weft/test/test_report.py::test_a_results_commit_is_labeled_by_its_short_hash_lengthened_until_two_labels_differ
  - verifiedBy: src/weft/test/test_report.py::test_a_subrequirement_of_a_satisfied_requirement_is_satisfied_through_it
  - verifiedBy: src/weft/test/test_report.py::test_the_method_is_read_wherever_the_profile_accepts_it
  - verifiedBy: src/weft/test/test_report.py::test_a_usage_of_a_verification_case_is_listed_with_the_case
  - verifiedBy: src/weft/test/test_report.py::test_a_requirement_with_no_short_name_has_a_row_by_its_qualified_name
  - verifiedBy: src/weft/test/test_report.py::test_the_repositorys_models_use_every_column_and_every_gap_kind
  - verifiedBy: src/weft/test/test_report.py::test_a_report_reads_the_projection_graphs_and_no_normative_graph_term
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_renders_a_ref_and_its_comparison
  - verifiedBy: src/weft/test/test_report.py::test_rows_values_and_gaps_are_in_natural_order_of_their_identifiers
  - verifiedBy: src/weft/test/test_report.py::test_a_link_with_no_label_renders_as_its_key_linked_to_its_iri_and_json_keeps_the_iri
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_renders_the_models_trace_keys
  - verifiedBy: src/weft/test/test_report.py::test_the_optional_columns_are_rendered_only_when_a_report_has_values_for_them
  - verifiedBy: src/weft/test/test_report.py::test_the_matrix_states_the_verdict_once_when_every_claim_is_undecided
  - verifiedBy: src/weft/test/test_report.py::test_texts_that_differ_only_in_leading_zeros_have_one_order
  - verifiedBy: src/weft/test/test_report.py::test_a_run_of_digits_of_any_length_is_ordered_as_a_number
  - verifiedBy: src/weft/test/test_report.py::test_a_key_is_the_literal_text_of_its_markdown_link
  - verifiedBy: src/weft/test/test_report.py::test_a_key_is_of_the_kind_with_the_longest_base_that_resolves_to_the_iri
  - verifiedBy: src/weft/test/test_report.py::test_a_linked_test_is_its_key_linked_to_its_iri_with_its_inventory_state_and_results
  - verifiedBy: src/weft/test/test_report.py::test_one_report_states_issue_state_and_test_results_without_a_network_request
  - verifiedBy: src/weft/test/test_report.py::test_a_comparison_states_issue_state_test_results_and_the_test_gap_on_each_side

- R8.2 Weft MUST render a gap analysis listing requirements with no satisfying element, no verification, or no issue; requirements whose verification method includes `test` and that no test traces to, by a `validatedBy` link in the model or by a tag in the paired test inventory; elements stereotyped as components that no requirement concerns; derived requirements with no original; issue keys in the model that resolve to no synchronized issue; and satisfy claims that `verify` reports as violated (`docs/plans/adopter-capabilities.md`, C4).
  - priority: MUST
  - implementation: verified
  - constrains: Reports
  - acceptance: Given a model with exactly one gap of each of the eight kinds, when the gap analysis is rendered, then each gap appears under its kind, and every other kind the report computes is empty.
  - verifiedBy: src/weft/test/test_report.py::test_each_gap_of_the_eight_kinds_appears_under_its_kind_and_every_other_kind_is_empty
  - verifiedBy: src/weft/test/test_report.py::test_an_issue_snapshot_gives_each_linked_issue_its_state_and_the_issue_gaps
  - verifiedBy: src/weft/test/test_report.py::test_a_test_inventory_and_test_reports_give_each_linked_test_its_state_and_the_test_gap
  - verifiedBy: src/weft/test/test_report.py::test_a_linked_test_is_its_key_linked_to_its_iri_with_its_inventory_state_and_results
  - verifiedBy: src/weft/test/test_report.py::test_the_verification_case_of_comqueues_tests_verifies_and_tests_no_requirement
  - verifiedBy: src/weft/test/test_report.py::test_subrequirements_and_framed_concerns_are_satisfied_at_any_depth
  - verifiedBy: src/weft/test/test_report.py::test_components_include_unstereotyped_satisfying_elements_and_unnamed_components
  - verifiedBy: src/weft/test/test_report.py::test_the_repositorys_models_use_every_column_and_every_gap_kind
  - verifiedBy: src/weft/test/test_report.py::test_a_report_reads_the_projection_graphs_and_no_normative_graph_term

- R8.3 Weft SHOULD measure architecture maturity with a registry of query files, each with an identifier, a description, and the element kinds it applies to, and a test MUST run every registered query against the corpus.
  - priority: SHOULD
  - implementation: not-started
  - constrains: Reports
  - acceptance: Given the registry, when the maturity report runs, then every registered query reports a value for the corpus model.

- R8.4 `weft docs REF --output DIR` MUST write the documentation of a recorded ref as Markdown pages: an index; the traceability matrix and the gap analysis as `weft report REF` renders them; one page per package that lists each element the package declares by name, and one page for the named elements no package owns, with its metaclass, short name, annotating metadata definitions, documentation, and links (a requirement's satisfying elements, verification cases, issues, commits, tests, and decision records; an element's satisfied requirements; an interface's ends); and the PlantUML text of each of sysml-toolkit's tree, interconnection, state, action, sequence, and case views that the model has content for. It MUST read the package pages by SELECT queries over the ref's normative graph, projection, and report graph, MUST read the ref at its commit, MUST NOT render an image or make a network request, MUST write every value it reads from the model, the configuration, or git (a name, a short name, a qualified name, a trace key, documentation text, a ref name) as text on one line, with each run of whitespace, line breaks among it, as one space, and with a numeric character reference for each ASCII character `weft.markdown.ACTIVE` lists (the ampersand, the angle brackets, the backtick, the tilde, the vertical bar, the backslash, the braces, the asterisk, the square brackets, the number sign, and the dollar sign), for an underscore that does not stand between two letters or digits, for the value's first character when it is ASCII punctuation, and for the `.` or `)` that follows the value's leading digits, MUST write no such value inside a Markdown code span other than a git object id that is hexadecimal digits alone, MUST write a link's destination between `<` and `>` with every character outside those of an IRI percent-encoded and MUST link a value only when it is an `http` or `https` IRI, and MUST write the PlantUML text in a fenced code block whose fence is longer than every run of backticks in the text, so that a CommonMark or MyST parser reads no markup, no HTML element, and no directive in a value, no text closes the block, and each table row is one record. It MUST state no date of the run, no hash of the commit it documents, and no object id of the working tree's configuration file, so that a second run on an unchanged model with the same configuration writes the same bytes at any commit. It MUST list the pages it writes in the file `.weft-docs` of the output directory, MUST remove a page that file lists from an earlier run and the run does not write, MUST remove no other file and no file outside the output directory, and MUST write no file when the path of a page or of `.weft-docs`, or a directory on the way to it below the output directory, is a symbolic link (zwelz3/weft#156).
  - priority: MUST
  - implementation: verified
  - constrains: Reports, Cli
  - acceptance: Given the profile corpus, when its pages are rendered, then there is one page per package, the requirement `SYS-001` is listed with its text, its satisfying elements, its verification case, its issue, its commit, its tests, and its decision record, and the interface usage `Skid::supply` with its two ends and the features they connect.
  - acceptance: Given the stand-in model, when its pages are rendered, then the page of `ComCcsds` lists `ComCcsds.comQueue` with the requirements it satisfies, and the traceability page is the text `weft report` renders without the sentence that states the commit.
  - acceptance: Given a project in a git repository, when `weft docs` runs, its pages are committed, and it runs again, then the second run changes no file, and an uncommitted edit to a source changes no page.
  - acceptance: Given a model with no package whose documentation holds `<script>`, when its pages are rendered, then its named elements are listed on one page and no page holds `<script>`.
  - acceptance: Given a model whose package documentation is `~~~{raw} html`, whose short name and element name hold a line break and `<script>`, whose documentation text holds a code span, a backslash before `<script>`, and a final backslash, and whose trace key holds a line break, when `weft docs` and `weft report` run, then each element is one table row, and markdown-it-py and MyST read no HTML other than the `<br>` between the values of a cell, no code block, and no directive on any page or in the report.
  - acceptance: Given every string of up to two characters over an alphabet that holds LF, CR, and the ASCII punctuation Markdown reads as markup, every string of three over a shorter one, and 1,500 longer ones, when each is written in a paragraph, a heading, a sentence, a link, and a table cell, then markdown-it-py with tables, and MyST with its default configuration and with every syntax extension but `smartquotes`, `replacements`, and `linkify`, read each as its text with whitespace as one space, and each table has one row per record.
  - acceptance: Given a recorded ref whose name holds `<script>` and a line break, when its pages are rendered, then the title of the index, of the traceability page, and of the views page holds the name as text on one line.
  - acceptance: Given PlantUML text that holds a line of three backticks and a line of four, when the views page is rendered, then the block's fence is five backticks and the block ends where the text ends.
  - acceptance: Given an output directory in which `index.md`, `packages`, or `.weft-docs` is a symbolic link, when the pages are written, then the run is refused with a message that names the link, and no file is written or removed.
  - verifiedBy: src/weft/test/test_documentation.py::test_the_corpus_has_an_index_the_report_the_views_and_a_page_per_package
  - verifiedBy: src/weft/test/test_documentation.py::test_a_configuration_read_from_the_working_tree_is_stated_without_an_object_id
  - verifiedBy: src/weft/test/test_documentation.py::test_a_package_page_lists_each_named_element_with_its_kind_and_metadata
  - verifiedBy: src/weft/test/test_documentation.py::test_an_interface_is_listed_with_its_ends
  - verifiedBy: src/weft/test/test_documentation.py::test_a_requirement_is_listed_with_its_text_and_its_links
  - verifiedBy: src/weft/test/test_documentation.py::test_the_corpus_uses_every_relation_and_both_kinds_of_end
  - verifiedBy: src/weft/test/test_documentation.py::test_the_views_page_holds_the_plantuml_text_of_each_view_with_content
  - verifiedBy: src/weft/test/test_documentation.py::test_the_pages_are_the_same_on_a_second_run
  - verifiedBy: src/weft/test/test_documentation.py::test_writing_removes_only_the_pages_an_earlier_run_wrote
  - verifiedBy: src/weft/test/test_documentation.py::test_a_manifest_line_that_is_not_a_page_below_the_directory_removes_nothing
  - verifiedBy: src/weft/test/test_documentation.py::test_a_listed_path_that_a_link_takes_outside_or_that_is_a_directory_is_left
  - verifiedBy: src/weft/test/test_documentation.py::test_a_manifest_that_is_not_utf_8_is_named
  - verifiedBy: src/weft/test/test_documentation.py::test_no_text_of_a_model_is_markup_on_a_page_or_in_a_report
  - verifiedBy: src/weft/test/test_documentation.py::test_a_ref_name_is_text_in_the_title_of_each_page
  - verifiedBy: src/weft/test/test_documentation.py::test_the_plantuml_text_cannot_close_its_code_block
  - verifiedBy: src/weft/test/test_documentation.py::test_no_page_is_written_through_a_symbolic_link
  - verifiedBy: src/weft/test/test_report.py::test_no_text_of_a_report_or_a_comparison_is_markup
  - verifiedBy: src/weft/test/test_report.py::test_a_results_commit_is_text_in_its_label_and_linked_only_when_it_is_an_http_iri
  - verifiedBy: src/weft/test/test_markdown.py::test_a_value_is_read_as_its_text_on_every_kind_of_line
  - verifiedBy: src/weft/test/test_markdown.py::test_a_table_has_one_row_per_record_whatever_a_cell_holds
  - verifiedBy: src/weft/test/test_markdown.py::test_myst_reads_no_directive_no_role_and_no_html_in_a_value
  - verifiedBy: src/weft/test/test_markdown.py::test_text_writes_one_line_and_a_reference_for_each_markup_character
  - verifiedBy: src/weft/test/test_markdown.py::test_a_code_span_holds_a_git_object_id_and_no_other_text
  - verifiedBy: src/weft/test/test_markdown.py::test_a_link_destination_holds_nothing_that_ends_it_and_only_http_is_linked
  - verifiedBy: src/weft/test/test_markdown.py::test_a_fence_is_longer_than_every_run_of_backticks_in_its_content
  - verifiedBy: src/weft/test/test_markdown.py::test_a_page_refuses_a_line_no_writer_function_made
  - verifiedBy: src/weft/test/test_markdown.py::test_a_writer_makes_markdown_only_by_the_functions_that_escape_a_value
  - verifiedBy: src/weft/test/test_markdown.py::test_every_function_that_returns_a_page_returns_what_page_assembled
  - verifiedBy: src/weft/test/test_markdown.py::test_the_pages_of_a_ref_are_what_those_functions_return
  - verifiedBy: src/weft/test/test_documentation.py::test_a_trace_key_is_labeled_by_the_kind_with_the_longest_base
  - verifiedBy: src/weft/test/test_documentation.py::test_named_elements_outside_a_package_have_a_page_and_html_in_text_is_escaped
  - verifiedBy: src/weft/test/test_documentation.py::test_page_file_names_are_distinct_without_case
  - verifiedBy: src/weft/test/test_documentation.py::test_every_documentation_query_selects_the_columns_its_header_states
  - verifiedBy: src/weft/test/test_documentation.py::test_the_fprime_model_has_a_page_per_package_and_its_components_links
  - verifiedBy: src/weft/test/test_documentation.py::test_weft_docs_writes_the_pages_of_a_ref_and_a_second_run_changes_nothing
  - verifiedBy: src/weft/test/test_documentation.py::test_weft_docs_reads_the_commit_and_not_the_working_tree
  - verifiedBy: src/weft/test/test_documentation.py::test_weft_docs_states_every_problem_that_stops_it_at_once
  - verifiedBy: src/weft/test/test_documentation.py::test_the_model_is_read_by_the_documentation_queries_and_no_other
  - verifiedBy: src/weft/test/test_guide.py::test_the_documentation_of_the_guides_project_lists_its_elements_and_links

- R8.5 `weft report REF --compare BASE` MUST list each element that either ref declares by name and that is new, removed, renamed, or changed between the two refs. An element of one ref is matched to the element of the other with the same qualified name. A removed and an added element that share a short name MUST be listed as one renamed element. This matching holds until element identifiers are stable across refs (R11.1 to R11.3, zwelz3/weft#45). From then, elements are matched by IRI. An element MUST be listed as changed when its metaclass, short name, types, specialized definitions, direction, literal value, documentation texts, annotating metadata definitions and their feature values, or trace links differ, or when the connections, interfaces, bindings, and `satisfy` usages it owns differ, each identified by its kind, its definitions, and the feature chain of each end in order, whether or not it declares a name. Identical connections, interfaces, bindings, or `satisfy` usages in one owner are counted. A requirement that the comparison lists by its row MUST be listed among the elements only for a difference its row does not show. An element of the standard library that a type or a definition names MUST be compared by its IRI and shown by its qualified name. A value that is an expression MUST be shown as changed, without its text. Each difference MUST be listed with `+` for the value only REF has and `-` for the value only BASE has. The comparison MUST NOT list a difference that comes only from changed element identifiers: a renamed source file, a member inserted above an element that declares no name, or a changed project base. It MUST read these values by SELECT queries over each ref's normative graph, as R8.4 reads the package pages, and MUST emit no triple.
  - priority: MUST
  - implementation: not-started
  - constrains: Reports
  - acceptance: Given a model and a commit that renames one of its source files, when the two refs are compared, then no element, component, or requirement is listed as new, removed, renamed, or changed.
  - acceptance: Given a commit that changes an attribute's literal value, the documentation text of a part definition, and the type of a port, when the two refs are compared, then exactly those three elements are listed as changed, each with its old value marked `-` and its new value marked `+`.
  - acceptance: Given a package that owns three interface usages that declare no name and a commit that adds a fourth above them, when the two refs are compared, then the package is listed as changed with one interface added, given by its definition and its two end chains, and no other element is listed.
  - acceptance: Given a part that owns one connection and a commit that adds a second connection identical to it, when the two refs are compared, then the part is listed as changed with one connection added.
  - acceptance: Given a commit that adds a port to a part definition and removes an attribute from it, when the two refs are compared, then the port is listed as new and the attribute as removed under their qualified names.
  - acceptance: Given a commit that changes the name of a part usage that declares a short name, when the two refs are compared, then the part usage is listed once, as renamed.
  - acceptance: Given a commit that changes a requirement's text and the definition it specializes, when the two refs are compared, then the requirement's row shows the text and the requirement is listed among the elements with the specialization only.
  - acceptance: Given a commit that changes an attribute's type from `ScalarValues::Real` to `ScalarValues::Integer`, when the two refs are compared, then the attribute is listed as changed with `- ScalarValues::Real` and `+ ScalarValues::Integer`.
  - acceptance: Given a commit that changes the value of a feature of a metadata usage that annotates a part definition, when the two refs are compared, then the part definition is listed as changed with the feature's old and new value.

## R9 MCP service

- R9.1 The service MUST offer `check`, `lint`, `describe_element`, `list_members`, `apply_transformation`, and `render_view` over sysml-toolkit, running as a local process over standard input and output.
  - priority: MUST
  - implementation: in-progress
  - constrains: McpService
  - acceptance: Given a file with a known error, when an MCP client in the same process calls `check`, then the finding carries a source span; given the stand-in model, then there is none.
  - acceptance: Given a `rename` through `apply_transformation`, when the files are compared, then only the renamed element's text and its references changed.
  - verifiedBy: src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract
  - verifiedBy: src/weft/test/test_service.py::test_check_finds_nothing_in_the_stand_in_model
  - verifiedBy: src/weft/test/test_service.py::test_check_reports_a_known_error_with_its_span
  - verifiedBy: src/weft/test/test_service.py::test_check_notes_that_collisions_were_checked_per_package_without_a_configuration
  - verifiedBy: src/weft/test/test_service.py::test_a_rename_changes_only_the_element_and_its_references
  - verifiedBy: src/weft/test/test_service.py::test_weft_mcp_serves_the_tools_over_standard_input_and_output
  - verifiedBy: src/weft/test/test_service.py::test_every_tool_runs_on_a_model_in_this_repository
  - verifiedBy: src/weft/test/test_service.py::test_check_says_to_git_add_a_source_the_patterns_select_and_git_does_not_track
  - verifiedBy: src/weft/test/test_service.py::test_the_git_add_check_names_tracks_a_source_whose_name_starts_with_a_hyphen

- R9.2 The service MUST offer `validate`, which runs the project's policy shapes over a version holon derived from the working tree or a recorded ref. Its report MUST give each policy node shape, under the node shape's IRI, the number of focus nodes that shape's target selects in the version holon. A property shape, or a member of a node shape's `sh:or` list, MUST NOT be given a count of its own.
  - priority: MUST
  - implementation: verified
  - constrains: McpService
  - acceptance: Given a model that passes sysml-toolkit's checks and has a requirement with no verification method, when `validate` runs, then it reports that requirement.
  - acceptance: Given a policy shape whose target matches no node in the version holon, when `validate` runs, then the report gives that shape a count of 0.
  - acceptance: Given a version holon whose model has two thread requirements (R4.6), when `validate` runs, then the report gives `RequirementVerificationMethodShape` in `src/weft/shapes/weft-profile.ttl` a count of 2.
  - verifiedBy: src/weft/test/test_service.py::test_validate_reports_a_requirement_without_a_verification_method
  - verifiedBy: src/weft/test/test_service.py::test_validate_counts_two_thread_requirements_and_a_shape_that_targets_nothing
  - verifiedBy: src/weft/test/test_service.py::test_validate_applies_the_project_policy_and_counts_no_member_of_an_or_list
  - verifiedBy: src/weft/test/test_service.py::test_validate_gives_the_untargeted_nodes_count_and_severity
  - verifiedBy: src/weft/test/test_service.py::test_validate_refuses_a_shape_whose_targets_cannot_be_evaluated
  - verifiedBy: src/weft/test/test_service.py::test_validate_refuses_a_policy_shape_pyshacl_cannot_load_and_states_why
  - verifiedBy: src/weft/test/test_service.py::test_validate_refuses_a_policy_shape_pyshacl_cannot_load_on_a_ref
  - verifiedBy: src/weft/test/test_service.py::test_validate_names_the_one_shape_whose_property_chain_reaches_a_blank_shape
  - verifiedBy: src/weft/test/test_service.py::test_validate_fails_a_ref_whose_policy_gives_a_violation_and_orders_the_results
  - verifiedBy: src/weft/test/test_service.py::test_validate_gives_the_untargeted_severity_a_ref_declares
  - verifiedBy: src/weft/test/test_service.py::test_the_working_tree_takes_the_untargeted_severity_of_the_current_ref
  - verifiedBy: src/weft/test/test_service.py::test_a_severity_declared_for_the_working_trees_holon_precedes_the_current_refs
  - verifiedBy: src/weft/test/test_service.py::test_validate_refuses_the_working_tree_when_the_current_ref_declares_two_untargeted_severities
  - verifiedBy: src/weft/test/test_service.py::test_one_severity_for_the_working_trees_holon_precedes_two_for_the_current_refs
  - verifiedBy: src/weft/test/test_service.py::test_validate_names_no_holon_for_the_working_tree_and_lists_untracked_sources
  - verifiedBy: src/weft/test/test_service.py::test_validate_derives_a_recorded_ref_and_only_that_ref
  - verifiedBy: src/weft/test/test_service.py::test_validate_refuses_a_ref_the_configuration_does_not_record
  - verifiedBy: src/weft/test/test_service.py::test_validate_passes_the_stand_in_models_working_tree_with_warnings
  - verifiedBy: src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract
  - verifiedBy: src/weft/test/test_service.py::test_the_working_tree_derives_what_a_commit_derives_from_the_same_text
  - verifiedBy: src/weft/test/test_service.py::test_a_version_holon_built_alone_registers_its_interior_and_policy_boundaries

- R9.3 The service MUST offer `list_intents` and `run_intent`, and `run_intent` MUST read recorded refs only and return no content when the working holon's report has a Violation.
  - priority: MUST
  - implementation: implemented
  - constrains: McpService
  - acceptance: Given the verification status intent with test results removed, when `run_intent` is called, then it returns the Violation and no content.
  - acceptance: Given a successful run, when its provenance is read, then it names the agent and the commit.
  - verifiedBy: src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract
  - verifiedBy: src/weft/test/test_service.py::test_list_intents_gives_the_offered_intents_their_required_properties_and_the_refs
  - verifiedBy: src/weft/test/test_service.py::test_a_run_on_a_recorded_ref_returns_the_content_the_shape_reaches
  - verifiedBy: src/weft/test/test_service.py::test_a_successful_runs_provenance_names_the_agent_and_the_commit
  - verifiedBy: src/weft/test/test_service.py::test_a_run_on_a_ref_no_dictionary_is_paired_with_names_the_missing_property
  - verifiedBy: src/weft/test/test_service.py::test_a_run_reports_a_warning_finding_and_returns_the_content
  - verifiedBy: src/weft/test/test_service.py::test_a_run_whose_input_the_configuration_closes_returns_the_denial_and_no_content
  - verifiedBy: src/weft/test/test_service.py::test_a_run_on_a_ref_the_configuration_does_not_record_is_refused
  - verifiedBy: src/weft/test/test_service.py::test_a_focus_is_resolved_in_the_selected_ref
  - verifiedBy: src/weft/test/test_service.py::test_a_run_without_a_focus_is_refused_and_names_the_focus_shape
  - verifiedBy: src/weft/test/test_service.py::test_a_run_from_a_client_the_sdk_names_by_default_is_refused
  - verifiedBy: src/weft/test/test_service.py::test_a_client_on_the_legacy_handshake_is_named_by_its_initialize_request
  - verifiedBy: src/weft/test/test_service.py::test_a_run_writes_no_file_in_the_checkout

- R9.4 The capture tools MUST write only inside the checkout the service was started in, and the service MUST NOT commit, push, or open pull requests.
  - priority: MUST
  - implementation: verified
  - constrains: McpService
  - acceptance: Given a transformation whose target path is outside the checkout, when it is called, then it is refused and no file is written.
  - verifiedBy: src/weft/test/test_service.py::test_a_tracked_symbolic_link_to_a_file_outside_the_checkout_refuses_every_tool
  - verifiedBy: src/weft/test/test_service.py::test_a_source_swapped_for_a_symbolic_link_before_the_write_is_refused
  - verifiedBy: src/weft/test/test_service.py::test_a_source_directory_swapped_for_a_symbolic_link_before_the_write_is_refused
  - verifiedBy: src/weft/test/test_service.py::test_a_source_directory_swapped_after_the_first_check_is_refused_before_the_rename
  - verifiedBy: src/weft/test/test_service.py::test_an_edit_of_a_packaged_source_is_refused

## R10 Command line

- R10.1 Weft MUST expose the agent's tool surface (check, lint, describe an element, list members, apply a transformation, render a view) as a CLI, and MUST render each report by a command that runs on a git checkout (`docs/plans/adopter-capabilities.md`, C1 and C4).
  - priority: MUST
  - implementation: in-progress
  - constrains: Cli
  - acceptance: Given the stand-in project in a git checkout, when the CLI's check runs on a file with a known error, then it reports the finding with its source span.
  - acceptance: Given the stand-in project in a git checkout with network access disabled, when each report's command runs, then it renders the report.
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_renders_a_ref_and_its_comparison
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_fails_on_a_source_file_it_cannot_read
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_writes_a_toolkit_error_of_several_lines_as_one_line
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_reads_a_source_holon_paired_with_a_ref
  - verifiedBy: src/weft/test/test_report.py::test_weft_report_shows_each_linked_issues_state_without_a_network_request
  - verifiedBy: src/weft/test/test_report.py::test_one_report_states_issue_state_and_test_results_without_a_network_request
  - verifiedBy: src/weft/test/test_report.py::test_an_uncommitted_source_table_reaches_only_a_ref_whose_commit_has_no_configuration
  - verifiedBy: src/weft/test/test_cli.py::test_check_writes_one_line_per_finding_and_fails
  - verifiedBy: src/weft/test/test_cli.py::test_check_writes_the_tools_output_as_json
  - verifiedBy: src/weft/test/test_cli.py::test_check_exits_with_2_when_it_cannot_run
  - verifiedBy: src/weft/test/test_cli.py::test_validate_fails_on_a_violation_and_groups_the_results_by_severity
  - verifiedBy: src/weft/test/test_cli.py::test_validate_writes_the_tools_output_as_json
  - verifiedBy: src/weft/test/test_cli.py::test_validate_reads_a_recorded_ref_at_its_commit
  - verifiedBy: src/weft/test/test_cli.py::test_validate_counts_the_rules_of_the_shapes_it_does_not_run
  - verifiedBy: src/weft/test/test_cli.py::test_check_and_validate_run_without_the_mcp_sdk
  - verifiedBy: src/weft/test/test_cli.py::test_a_command_without_the_bindings_writes_one_line_and_no_traceback
  - verifiedBy: src/weft/test/test_cli.py::test_an_exception_main_does_not_name_writes_one_line_and_no_traceback
  - verifiedBy: src/weft/test/test_cli.py::test_validate_writes_one_line_for_a_policy_shape_that_cannot_be_applied
  - verifiedBy: src/weft/test/test_cli.py::test_a_shape_whose_literals_rdflib_logs_writes_one_line_per_record
  - verifiedBy: src/weft/test/test_cli.py::test_a_shape_pyshacl_refuses_with_its_own_log_handler_writes_one_line_per_record
  - verifiedBy: src/weft/test/test_cli.py::test_a_constraint_pyshacl_skips_is_one_warning_line_beside_a_passing_validation
  - verifiedBy: src/weft/test/test_cli.py::test_each_documented_report_of_the_f_prime_stand_in_runs_in_a_clone

- R10.2 A project's `weft.toml` MUST be able to state, in a `[model]` table, the patterns that select the model's sources and whether the model uses the packaged profile; a command-line option MUST override the table; and each recorded ref MUST be derived with the table of the configuration at its own commit, or with the working tree's table when that commit's configuration holds none (decision 0021).
  - priority: MUST
  - implementation: verified
  - constrains: Cli, Derivation
  - acceptance: Given a project whose `weft.toml` holds a `[model]` table, when a command runs with no `--sources` and no `--profile`, then it derives the sources the table selects, with the profile when the table states it.
  - acceptance: Given the same project, when the command is given `--sources` or `--no-profile`, then the option replaces the table's value for every ref.
  - acceptance: Given two recorded refs whose commits hold different `[model]` tables, when both are derived with no option, then each is derived from the sources its own commit's table selects.
  - verifiedBy: src/weft/test/test_configuration.py::test_the_model_table_states_the_sources_and_the_profile
  - verifiedBy: src/weft/test/test_configuration.py::test_a_malformed_model_table_is_refused
  - verifiedBy: src/weft/test/test_settings.py::test_an_option_overrides_the_model_table
  - verifiedBy: src/weft/test/test_settings.py::test_each_ref_is_derived_with_the_model_table_of_its_own_commit
  - verifiedBy: src/weft/test/test_settings.py::test_an_option_applies_to_every_ref
  - verifiedBy: src/weft/test/test_settings.py::test_a_commit_without_a_model_table_takes_the_working_trees
  - verifiedBy: src/weft/test/test_settings.py::test_a_ref_that_takes_the_working_trees_model_table_records_that_file
  - verifiedBy: src/weft/test/test_cli.py::test_an_option_overrides_the_model_table
  - verifiedBy: src/weft/test/test_service.py::test_a_project_without_options_reads_its_sources_from_the_model_table
  - verifiedBy: src/weft/test/test_service.py::test_validate_reads_a_ref_with_the_model_table_of_its_commit

- R10.3 Without `--configuration`, a command MUST use the `weft.toml` in the working directory or in the nearest directory above it inside the git working tree, MUST take that file's directory as the project's root unless `--root` is given, and MUST fail with a message that names `weft init` when it finds none (decision 0021).
  - priority: MUST
  - implementation: verified
  - constrains: Cli
  - acceptance: Given a project with a `weft.toml` and a working directory below it, when `weft report` runs with no `--configuration`, then it renders the report of that project.
  - acceptance: Given a `weft.toml` above the top level of the git working tree and none inside it, when a command runs, then it fails and names `weft init` and `--configuration`.
  - verifiedBy: src/weft/test/test_settings.py::test_the_configuration_is_found_in_the_directory_or_the_nearest_one_above_it
  - verifiedBy: src/weft/test/test_settings.py::test_the_search_stops_at_the_top_level_of_the_git_working_tree
  - verifiedBy: src/weft/test/test_cli.py::test_report_finds_the_configuration_from_a_directory_below_it
  - verifiedBy: src/weft/test/test_cli.py::test_a_command_without_a_configuration_names_weft_init
  - verifiedBy: src/weft/test/test_cli.py::test_the_root_is_the_directory_of_the_configuration
  - verifiedBy: src/weft/test/test_issues.py::test_weft_sync_issues_finds_the_configuration_above_the_working_directory

- R10.4 A command MUST resolve the standard library from `--library`, then from `WEFT_SYSML_LIBRARY`, then from a per-user directory keyed by the pinned library commit, and MUST name all three when none gives a directory. `weft library install` MUST fill that directory from the commit the package pins, which MUST agree with `toolkit/pins.toml`. `weft library install` and `weft sync issues` MUST be the only commands that make network requests, and validation, checks, reports, the service, and derivation MUST make none (decision 0021; AGENTS.md rule 9 and rule 12).
  - priority: MUST
  - implementation: verified
  - constrains: Cli, Repository
  - acceptance: Given a library directory named by the option, by the variable, and present in the per-user directory, when the library is resolved, then the option's directory is used, then the variable's, then the per-user directory.
  - acceptance: Given no library, when a command that derives runs, then its error names `--library`, `WEFT_SYSML_LIBRARY`, and `weft library install`.
  - acceptance: Given a checkout, when the pin tests run, then they fail if the packaged pin file differs from `toolkit/pins.toml`.
  - verifiedBy: src/weft/test/test_standard_library.py::test_the_option_comes_before_the_variable_and_the_variable_before_the_installed_directory
  - verifiedBy: src/weft/test/test_standard_library.py::test_a_missing_library_names_the_three_ways_to_give_one
  - verifiedBy: src/weft/test/test_standard_library.py::test_the_per_user_data_directory_follows_the_platform
  - verifiedBy: src/weft/test/test_standard_library.py::test_install_checks_out_only_the_library_at_the_pinned_commit
  - verifiedBy: src/weft/test/test_standard_library.py::test_install_checks_out_the_library_and_no_other_directory
  - verifiedBy: src/weft/test/test_standard_library.py::test_only_install_and_weft_issues_reach_a_remote_and_only_their_commands_call_them
  - verifiedBy: src/weft/test/test_pins.py::test_the_packaged_pins_are_the_pin_file
  - verifiedBy: src/weft/test/test_cli.py::test_library_path_prints_the_directory_a_command_would_use
  - verifiedBy: src/weft/test/test_cli.py::test_library_install_fills_the_per_user_directory_and_prints_it
  - verifiedBy: src/weft/test/test_cli.py::test_check_and_validate_make_no_network_request

- R10.5 `weft init` MUST write a `weft.toml` that holds the base and the repository it is given, the model's source patterns and profile use, and the current branch as the recorded ref marked current. It MUST NOT write over an existing file, MUST NOT invent a base, and MUST refuse a base that is not an absolute IRI ending in `/` or `#` (decision 0021; AGENTS.md rule 4).
  - priority: MUST
  - implementation: verified
  - constrains: Cli
  - acceptance: Given a new git repository with one SysML file that uses the profile, when `weft init` runs with a base, a repository, and `--profile`, the files are committed, and `weft report` runs on the branch with no other option, then it renders the report.
  - acceptance: Given a directory that holds a `weft.toml`, when `weft init` runs, then it fails and the file is unchanged.
  - acceptance: Given no `--base`, or a base without a trailing `/` or `#`, when `weft init` runs, then it fails and writes no file.
  - verifiedBy: src/weft/test/test_cli.py::test_init_then_report_needs_no_other_option
  - verifiedBy: src/weft/test/test_cli.py::test_init_writes_the_project_the_model_and_the_current_branch
  - verifiedBy: src/weft/test/test_cli.py::test_init_does_not_write_over_a_configuration
  - verifiedBy: src/weft/test/test_cli.py::test_init_invents_no_base
  - verifiedBy: src/weft/test/test_cli.py::test_init_refuses_a_base_that_is_not_an_absolute_iri_ending_in_a_separator
  - verifiedBy: src/weft/test/test_settings.py::test_the_first_configuration_holds_the_project_the_model_and_the_current_branch

- R10.6 A command MUST report every problem of the configuration, and every failed precondition it checks before it derives, in one run (decision 0021).
  - priority: MUST
  - implementation: verified
  - constrains: Cli
  - acceptance: Given a `weft.toml` with an invalid base, an invalid repository, and a malformed source table, when it is read, then one error names all three.
  - acceptance: Given no standard library and a configuration with no repository and no source pattern, when `weft report` runs on a ref that is not recorded, then its output names all four problems.
  - verifiedBy: src/weft/test/test_configuration.py::test_every_problem_of_a_configuration_is_reported_in_one_error
  - verifiedBy: src/weft/test/test_configuration.py::test_the_problems_of_every_document_are_reported_in_one_error
  - verifiedBy: src/weft/test/test_cli.py::test_report_states_every_problem_that_stops_it_at_once
  - verifiedBy: src/weft/test/test_cli.py::test_report_states_every_problem_of_the_configuration_at_once
  - verifiedBy: src/weft/test/test_cli.py::test_init_reports_every_value_it_refuses

- R10.7 One declarative description of `weft.toml` MUST state every table and key with its type, whether it is required, its default, and its meaning; the reader MUST refuse a table or a key the description does not name; and the reference page of `weft.toml` MUST be generated from the description, with the precedence of command-line options over the `[model]` table (zwelz3/weft#156).
  - priority: MUST
  - implementation: verified
  - constrains: Cli
  - acceptance: Given a `weft.toml` that uses every key of the description, when it is read, then it is accepted, and a table or a key outside the description is refused by name.
  - acceptance: Given a key added to the description, when the page is generated and a file that uses the key is read, then the page has the key's row and the reader accepts the key.
  - verifiedBy: src/weft/test/test_reference.py::test_a_file_that_uses_every_key_of_the_schema_is_accepted
  - verifiedBy: src/weft/test/test_reference.py::test_the_reader_refuses_a_table_and_a_key_the_schema_does_not_name
  - verifiedBy: src/weft/test/test_reference.py::test_every_key_the_reader_names_is_a_key_of_the_schema
  - verifiedBy: src/weft/test/test_reference.py::test_the_page_states_every_table_and_key_with_its_type_requirement_and_default
  - verifiedBy: src/weft/test/test_reference.py::test_a_key_added_to_the_schema_is_accepted_and_is_on_the_page

- R10.8 The documentation MUST hold a getting-started guide that starts a project, builds a first model with the profile, checks and validates it, reports on it, generates its documentation, and connects an agent to the MCP service; and a test MUST run every command and write every model fragment the guide shows, in a new git repository, and compare the output the guide quotes with the output of the command (zwelz3/weft#156).
  - priority: MUST
  - implementation: verified
  - constrains: Cli
  - acceptance: Given the guide's pages in the order the site lists them, when each command is run and each model fragment written in a new git repository, then every command writes the lines the guide quotes, and exits with status 0 or with the status the guide states for it.
  - acceptance: Given the guide's troubleshooting page, when the page is followed in page order, with the commands it gives before its first section run again before each section to return the project to the tag the page creates, then each command writes the message and exits with the status the section quotes.
  - verifiedBy: src/weft/test/test_guide.py::test_every_command_and_model_of_the_guide_runs_and_writes_what_the_guide_quotes
  - verifiedBy: src/weft/test/test_guide.py::test_the_guides_pages_are_the_pages_the_site_lists
  - verifiedBy: src/weft/test/test_guide.py::test_every_example_file_is_shown_by_the_guide
  - verifiedBy: src/weft/test/test_guide.py::test_the_agent_configuration_starts_the_service_on_the_guides_project
  - verifiedBy: src/weft/test/test_guide.py::test_each_keyword_the_guide_names_is_refused_as_a_name

## R11 Toolkit identity patch series

- R11.1 Identity change 1 MUST keep each element's id across the toolkit's own transformations by span correspondence.
  - priority: MUST
  - implementation: not-started
  - constrains: IdentityPatches
  - acceptance: Given a package with three positional `satisfy` usages, when a member is inserted above them through the transformation API, then each usage keeps its id.

- R11.2 Identity change 2 MUST persist only the ids that diverge from the derived ones in a sidecar, which records, per source name, each divergent element's derived key, identifier, and metaclass (`docs/plans/toolkit-identity-patch.md`, Design).
  - priority: MUST
  - implementation: not-started
  - constrains: IdentityPatches
  - acceptance: Given an edit that moves one element's derived id, when the sidecar is written, then it holds exactly that element's id.

- R11.3 Identity change 3 MUST rebase ids across an edit made outside the toolkit by diffing the text.
  - priority: MUST
  - implementation: not-started
  - constrains: IdentityPatches
  - acceptance: Given a member added above three `satisfy` usages in an editor, when the rebase runs, then each usage keeps its id.

- R11.4 Identity change 4 SHOULD carry explicit ids through elided CBOR in an exception section, and waits on acceptance of its design.
  - priority: SHOULD
  - implementation: not-started
  - constrains: IdentityPatches
  - acceptance: Given a session holding explicit ids, when it is written as elided CBOR and read back, then every explicit id survives and elision is kept.

## R12 Ontology export and derived shapes

- R12.1 Weft SHOULD export a model's definitions as OWL classes, specialization as `rdfs:subClassOf`, and usages as restrictions on their owner's class, inheriting the profile's alignment (OQ4).
  - priority: SHOULD
  - implementation: not-started
  - constrains: OntologyExport
  - acceptance: Given the pump library model, when the export runs, then each definition is an `owl:Class` and each stereotyped definition carries its alignment axiom.

- R12.2 Weft SHOULD derive SHACL shapes for instance data from a model's definitions (OQ6).
  - priority: SHOULD
  - implementation: not-started
  - constrains: DerivedShapes
  - acceptance: Given a part definition with a mandatory attribute, when shapes are derived, then an instance without that attribute fails validation.

# Design Considerations

- DN1 Normative graph (R2). The normative graph is the model's content as RDF, derived from the SysML v2 API JSON that sysml-toolkit emits. `docs/graph-contract.md` states its IRIs and triples; spike 1 prototyped the derivation in `spike/normative/`.
- DN2 Projection (R3). The projection restates the normative graph in the thread's own vocabulary, which the queries and reports read. It occupies the version holon's projection layer, which holonic defines as the data a holon offers to other holons, and a portal without `cga:sourceLayer` reads it (decision 0010). Spike 1 prototyped it in `spike/projection/`.
- DN3 Profile (R4). The profile is the SysML v2 library package that marks the element kinds the thread tracks and carries trace links (`docs/plans/profile-brief.md`, zwelz3/weft#21).
- DN4 Adapters (R5). An adapter turns a source outside the model into a source holon. The stand-in data is under `data/fprime-comccsds/`.
- DN5 Holons (R6). Decision 0010 places each recorded ref's derived graphs in a version holon and the project's description in one model holon, which reaches the version and source holons through portals.
- DN6 Intents (R7). An intent is a SHACL shape graph of what a consumer must hold to carry out one process, with one CONSTRUCT query per input, run in an ephemeral working holon (decision 0010, `docs/plans/intent-examples.md`).
- DN7 Reports (R8). Each report is a set of SPARQL queries over the version holon's projection graphs (the projection and the report graph, decision 0016) and the adapter holons, rendered by a command on a git checkout (`docs/plans/adopter-capabilities.md`, capability C4). The comparison of architecture elements (R8.5) reads each ref's normative graph by SELECT queries and emits no triple, by the maintainer's ruling of 2026-12-18 that amends decision 0016 (zwelz3/weft#202). It matches elements by qualified name until element identifiers are stable across refs (R11.1 to R11.3, zwelz3/weft#45), which the maintainer asked to be prioritized.
- DN8 MCP service (R9). One local MCP service gives an agent a capture direction (write and check the model) and a serve direction (run intents) (`docs/plans/mcp-service.md`). A decision record fixes the tool contract, transport, write scope, and packaging before its code.
- DN9 Toolkit identity patch series (R11). `docs/plans/toolkit-identity-patch.md` states the series. Identity follows the source text, so an element keeps its id across edits that do not change it.

# User Stories

- US1 As a systems engineer, I edit the SysML v2 text in a pull request and see the policy violations and the changed thread before the change merges.
  - role: P1
  - benefit: the model is reviewed like code and its trace links are checked at review time
  - acceptance: Given a pull request that removes a requirement's verification, when CI runs, then the report names the requirement and the check fails.

- US2 As a developer working with an agent, I give the agent the verification task for a requirement and it receives only what the task needs, checked for completeness, with the commit it read.
  - role: P2
  - benefit: the agent works from reviewed requirements and interfaces rather than from a prompt
  - acceptance: Given the verification task intent on SVC-COMQUEUE-013, when the agent calls `run_intent`, then it receives the requirement, the component, its four channels, and its tests, with provenance.

- US3 As a program lead, I render the traceability matrix and gap analysis from a tag without a server.
  - role: P3
  - benefit: reports reflect the reviewed record and need no infrastructure
  - acceptance: Given a checkout at a tag, when the reports are rendered, then they run without network access and name the tag's commit.

# Personas
<!--specl: prose-->

- P1 Systems engineer
  - prefLabel: systems engineer
- P2 Software developer
  - prefLabel: software developer
  - altLabel: agent operator
- P3 Program lead
  - prefLabel: program lead

# Agents
<!--specl: prose-->

- AG1 Zach Welz
  - prefLabel: zwelz3
