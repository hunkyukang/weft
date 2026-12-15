package WeftVerification {
	private import VerificationCases::*;
	private import WeftProfile::*;
	private import WeftArchitecture::*;

	verification <'VER-001'> repositoryChecks {
		subject tested : Repository = Weft::repository;
		objective {
			verify WeftRequirements::R1::'R1.1';
			verify WeftRequirements::R1::'R1.4';
			verify WeftRequirements::R1::'R1.6';
			verify WeftRequirements::R10::'R10.4';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_pins.py::test_toolkit_and_library_pins_agree",
				"test:src/weft/test/test_pins.py::test_ci_and_the_build_script_read_the_pin_file",
				"test:src/weft/test/test_bfo_roles.py::test_no_document_has_an_ice_bear_a_role",
				"test:src/weft/test/test_bfo_roles.py::test_concretization_axioms_route_through_inherence",
				"test:src/weft/test/test_build_docs_pages.py::test_a_model_is_a_directory_of_models_that_holds_a_configuration",
				"test:src/weft/test/test_build_docs_pages.py::test_the_index_lists_each_generated_model_and_states_each_note",
				"test:src/weft/test/test_build_docs_pages.py::test_without_the_bindings_the_index_says_so_and_the_other_pages_build",
				"test:src/weft/test/test_build_docs_pages.py::test_without_a_standard_library_the_index_names_the_ways_to_get_one",
				"test:src/weft/test/test_build_docs_pages.py::test_the_pages_of_the_profile_corpus_are_those_of_the_checkouts_head",
				"test:src/weft/test/test_build_docs_pages.py::test_a_recorded_commit_the_history_lacks_is_named_and_the_other_pages_build",
				"test:src/weft/test/test_build_docs_pages.py::test_without_git_the_index_says_so",
				"test:src/weft/test/test_build_docs_pages.py::test_the_clone_is_at_the_checkouts_head_with_each_recorded_branch_at_it",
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
		}
	}

	verification <'VER-002'> toolkitBuildTests {
		subject tested : ToolkitBuild = Weft::toolkitBuild;
		objective {
			verify WeftRequirements::R1::'R1.2';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_build_toolkit.py::test_a_stale_patch_is_named_with_gits_message",
				"test:src/weft/test/test_build_toolkit.py::test_the_build_fetches_the_pinned_commit_and_checks_the_library_pin",
				"test:src/weft/test/test_build_toolkit.py::test_the_build_applies_the_patches_in_name_order_before_maturin",
				"test:src/weft/test/test_build_toolkit.py::test_ci_and_the_pixi_task_build_the_bindings_with_the_script",
				"test:src/weft/test/test_package.py::test_the_installed_bindings_are_built_with_the_patch_series",
				"test:src/weft/test/test_package.py::test_the_installed_bindings_are_the_release_the_versions_table_names"
			);
		}
	}

	verification <'VER-003'> handoffHookTests {
		subject tested : HandoffHook = Weft::handoffHook;
		objective {
			verify WeftRequirements::R1::'R1.3';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_handoff.py::test_notes_survive_and_state_is_rewritten",
				"test:src/weft/test/test_handoff.py::test_text_outside_the_generated_block_survives"
			);
		}
	}

	verification <'VER-004'> derivationTests {
		subject tested : Derivation = Weft::derivation;
		objective {
			verify WeftRequirements::R2::'R2.1';
			verify WeftRequirements::R2::'R2.2';
			verify WeftRequirements::R2::'R2.3';
			verify WeftRequirements::R2::'R2.4';
			verify WeftRequirements::R2::'R2.5';
			verify WeftRequirements::R2::'R2.6';
			verify WeftRequirements::R4::'R4.2';
			verify WeftRequirements::R4::'R4.5';
			verify WeftRequirements::R6::'R6.4';
			verify WeftRequirements::R10::'R10.2';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_normative.py::test_every_element_is_typed_by_its_metaclass_schema_id",
				"test:src/weft/test/test_metamodel.py::test_every_metaclass_is_typed_in_the_sysml_namespace",
				"test:src/weft/test/test_normative.py::test_no_reference_valued_property_is_emitted_as_a_literal",
				"test:src/weft/test/test_normative.py::test_a_reference_with_no_schema_range_fails_naming_metaclass_and_property",
				"test:src/weft/test/test_normative.py::test_a_literal_where_the_schema_declares_a_reference_fails",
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
				"test:src/weft/test/test_normative.py::test_a_membership_owning_a_library_package_and_another_element_holds_no_sole_package",
				"test:src/weft/test/test_toolkit.py::test_one_project_at_two_checkout_locations_derives_isomorphic_graphs",
				"test:src/weft/test/test_toolkit.py::test_line_ends_and_a_byte_order_mark_do_not_change_the_derived_graph",
				"test:src/weft/test/test_normative.py::test_owned_relationships_are_an_rdf_list_in_source_order",
				"test:src/weft/test/test_normative.py::test_only_owned_relationship_is_an_rdf_list",
				"test:src/weft/test/test_ontology.py::test_every_exported_iri_starts_with_the_library_packages_base",
				"test:src/weft/test/test_ontology.py::test_the_fprime_models_nested_library_package_mints_its_classes_under_its_own_base",
				"test:src/weft/test/test_ontology.py::test_a_library_package_with_no_base_fails_naming_the_setting",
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
				"test:src/weft/test/test_profile.py::test_a_specializations_own_feature_fails_the_derivation_only_with_a_value",
				"test:src/weft/test/test_profile.py::test_every_violation_shape_targets_the_corpus_and_the_corpus_conforms",
				"test:src/weft/test/test_holons.py::test_a_baseline_tag_that_resolves_to_another_commit_fails_the_derivation",
				"test:src/weft/test/test_holons.py::test_a_recorded_ref_that_does_not_resolve_fails_naming_it",
				"test:src/weft/test/test_holons.py::test_sources_are_read_at_the_commit_and_not_from_the_working_tree",
				"test:src/weft/test/test_holons.py::test_a_branch_without_a_local_branch_resolves_to_origins",
				"test:src/weft/test/test_configuration.py::test_a_project_records_its_repository_branches_and_baseline_tags",
				"test:src/weft/test/test_configuration.py::test_a_malformed_ref_or_repository_is_refused",
				"test:src/weft/test/test_configuration.py::test_a_ref_name_is_accepted_exactly_when_git_creates_it",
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
		}
	}

	verification <'VER-005'> projectionTests {
		subject tested : Projection = Weft::projection;
		objective {
			verify WeftRequirements::R3::'R3.1';
			verify WeftRequirements::R3::'R3.2';
			verify WeftRequirements::R3::'R3.3';
		}
		@TraceLinks {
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
				"test:src/weft/test/test_projection.py::test_comqueues_tests_are_reached_from_the_component_through_its_verification_case",
				"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
				"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_a_requirement_verified_in_an_objective_is_verified_by_the_case",
				"test:src/weft/test/test_projection.py::test_every_verification_case_is_typed",
				"test:src/weft/test/test_projection.py::test_a_verify_in_an_objective_of_a_case_that_verifies_nothing_links_no_verification_case"
			);
		}
	}

	verification <'VER-006'> profileTests {
		subject tested : Profile = Weft::profile;
		objective {
			verify WeftRequirements::R3::'R3.2';
			verify WeftRequirements::R4::'R4.1';
			verify WeftRequirements::R4::'R4.2';
			verify WeftRequirements::R4::'R4.4';
			verify WeftRequirements::R4::'R4.5';
			verify WeftRequirements::R4::'R4.6';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
				"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_profile.py::test_the_profile_passes_the_toolkits_check",
				"test:src/weft/test/test_profile.py::test_the_corpus_model_passes_the_toolkits_check",
				"test:src/weft/test/test_profile.py::test_the_trace_kind_in_a_dependency_body_derives_as_the_prefix_form",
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
				"test:src/weft/test/test_profile.py::test_a_specializations_own_feature_fails_the_derivation_only_with_a_value",
				"test:src/weft/test/test_profile.py::test_the_corpus_uses_every_stereotype_and_trace_property",
				"test:src/weft/test/test_profile.py::test_every_violation_shape_targets_the_corpus_and_the_corpus_conforms",
				"test:src/weft/test/test_profile.py::test_every_shape_states_a_severity",
				"test:src/weft/test/test_profile.py::test_a_requirement_without_a_verification_method_is_named",
				"test:src/weft/test/test_profile.py::test_a_method_on_the_definition_the_objective_or_a_case_usage_counts",
				"test:src/weft/test/test_profile.py::test_a_requirement_no_case_verifies_is_named",
				"test:src/weft/test/test_profile.py::test_a_requirement_without_a_short_name_is_warned_of",
				"test:src/weft/test/test_profile.py::test_a_nested_requirement_without_a_short_name_is_part_of_its_owners_statement"
			);
		}
	}

	verification <'VER-007'> dictionaryAdapterTests {
		subject tested : DictionaryAdapter = Weft::dictionaryAdapter;
		objective {
			verify WeftRequirements::R3::'R3.2';
			verify WeftRequirements::R5::'R5.1';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
				"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition",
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

	verification <'VER-008'> testInventoryAdapterTests {
		subject tested : TestInventoryAdapter = Weft::testInventoryAdapter;
		objective {
			verify WeftRequirements::R3::'R3.2';
			verify WeftRequirements::R5::'R5.2';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
				"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition",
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

	verification <'VER-009'> testResultAdapterTests {
		subject tested : TestResultAdapter = Weft::testResultAdapter;
		objective {
			verify WeftRequirements::R3::'R3.2';
			verify WeftRequirements::R5::'R5.3';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
				"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition",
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

	verification <'VER-010'> holonsTests {
		subject tested : Holons = Weft::holons;
		objective {
			verify WeftRequirements::R3::'R3.2';
			verify WeftRequirements::R6::'R6.1';
			verify WeftRequirements::R6::'R6.2';
			verify WeftRequirements::R6::'R6.3';
			verify WeftRequirements::R6::'R6.4';
			verify WeftRequirements::R6::'R6.5';
			verify WeftRequirements::R6::'R6.6';
			verify WeftRequirements::R7::'R7.6';
			verify WeftRequirements::R7::'R7.7';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
				"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition",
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
				"test:src/weft/test/test_holons.py::test_a_configuration_or_shapes_file_at_a_commit_that_is_invalid_is_named",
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
				"test:src/weft/test/test_configuration.py::test_a_malformed_source_or_shape_pattern_is_refused",
				"test:src/weft/test/test_holons.py::test_membrane_validation_names_a_requirement_without_a_verification_method",
				"test:src/weft/test/test_holons.py::test_the_profiles_component_shapes_reach_each_component_of_the_capture_ref",
				"test:src/weft/test/test_holons.py::test_every_version_holon_registers_the_one_policy_boundary_graph",
				"test:src/weft/test/test_holons.py::test_a_ref_is_validated_with_the_project_policy_at_its_commit",
				"test:src/weft/test/test_holons.py::test_a_version_configured_at_its_commit_names_the_commit_and_its_project_policy",
				"test:src/weft/test/test_service.py::test_validate_reports_a_requirement_without_a_verification_method",
				"test:src/weft/test/test_holons.py::test_a_baseline_tag_that_resolves_to_another_commit_fails_the_derivation",
				"test:src/weft/test/test_holons.py::test_a_recorded_ref_that_does_not_resolve_fails_naming_it",
				"test:src/weft/test/test_holons.py::test_sources_are_read_at_the_commit_and_not_from_the_working_tree",
				"test:src/weft/test/test_holons.py::test_a_branch_without_a_local_branch_resolves_to_origins",
				"test:src/weft/test/test_configuration.py::test_a_project_records_its_repository_branches_and_baseline_tags",
				"test:src/weft/test/test_configuration.py::test_a_malformed_ref_or_repository_is_refused",
				"test:src/weft/test/test_configuration.py::test_a_ref_name_is_accepted_exactly_when_git_creates_it",
				"test:src/weft/test/test_holons.py::test_a_sealed_portal_and_a_portal_that_is_not_traversable_are_not_traversed",
				"test:src/weft/test/test_holons.py::test_holonic_refuses_a_suspended_template_and_injects_nothing",
				"test:src/weft/test/test_holons.py::test_the_registry_with_a_suspended_template_has_no_violation_of_holonics_shapes",
				"test:src/weft/test/test_holons.py::test_a_closed_input_keeps_its_template_and_only_that_template_is_not_traversable",
				"test:src/weft/test/test_holons.py::test_the_model_holons_interior_describes_the_project_its_refs_and_its_intents",
				"test:src/weft/test/test_holons.py::test_an_intent_is_offered_one_template_per_recorded_ref_and_per_source_holon_it_names",
				"test:src/weft/test/test_holons.py::test_a_ref_removed_from_the_configuration_leaves_no_template_reading_its_version_holon",
				"test:src/weft/test/test_configuration.py::test_a_malformed_intent_or_a_closed_version_input_is_refused",
				"test:src/weft/test/test_configuration.py::test_a_project_names_the_intents_it_offers_and_closes_a_source_holons_input"
			);
		}
	}

	verification <'VER-011'> intentRunnerTests {
		subject tested : IntentRunner = Weft::intentRunner;
		objective {
			verify WeftRequirements::R6::'R6.5';
			verify WeftRequirements::R7::'R7.1';
			verify WeftRequirements::R7::'R7.3';
			verify WeftRequirements::R7::'R7.4';
			verify WeftRequirements::R7::'R7.5';
			verify WeftRequirements::R7::'R7.6';
			verify WeftRequirements::R7::'R7.7';
			verify WeftRequirements::R7::'R7.8';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_holons.py::test_a_sealed_portal_and_a_portal_that_is_not_traversable_are_not_traversed",
				"test:src/weft/test/test_holons.py::test_holonic_refuses_a_suspended_template_and_injects_nothing",
				"test:src/weft/test/test_holons.py::test_the_registry_with_a_suspended_template_has_no_violation_of_holonics_shapes",
				"test:src/weft/test/test_holons.py::test_a_closed_input_keeps_its_template_and_only_that_template_is_not_traversable",
				"test:src/weft/test/test_intent.py::test_a_runs_provenance_names_its_agent_and_the_commit_the_ref_resolved_to",
				"test:src/weft/test/test_intent.py::test_a_completed_run_leaves_no_working_holon_and_the_same_portals_and_templates",
				"test:src/weft/test/test_intent.py::test_a_conforming_run_returns_what_the_shape_reaches_from_the_focus",
				"test:src/weft/test/test_intent.py::test_a_run_with_a_violation_returns_no_content_and_names_each_missing_path",
				"test:src/weft/test/test_intent.py::test_a_run_that_raises_leaves_the_store_as_it_was",
				"test:src/weft/test/test_intent.py::test_the_verification_task_for_svc_comqueue_013_conforms_and_holds_the_drop_counts",
				"test:src/weft/test/test_intent.py::test_the_verification_task_without_the_dictionary_names_the_missing_property",
				"test:src/weft/test/test_intent.py::test_the_verification_task_for_svc_comqueue_013_holds_comqueues_existing_tests",
				"test:src/weft/test/test_intent.py::test_the_verification_task_for_a_component_with_no_verification_case_holds_no_test",
				"test:src/weft/test/test_intent.py::test_every_property_an_intent_requires_at_violation_severity_is_one_its_queries_produce",
				"test:src/weft/test/test_intent.py::test_the_satisfy_claim_query_exists_once_and_every_intent_reads_its_queries_from_one_place",
				"test:src/weft/test/test_intent.py::test_a_malformed_intent_definition_is_refused",
				"test:src/weft/test/test_intent.py::test_a_required_term_no_query_constructs_is_reported",
				"test:src/weft/test/test_intent.py::test_every_intent_weft_ships_has_a_fixture_run_on_a_model_in_this_repository",
				"test:src/weft/test/test_holons.py::test_an_intent_is_offered_one_template_per_recorded_ref_and_per_source_holon_it_names",
				"test:src/weft/test/test_holons.py::test_a_ref_removed_from_the_configuration_leaves_no_template_reading_its_version_holon",
				"test:src/weft/test/test_holons.py::test_the_fprime_holons_use_every_model_term_and_each_holon_kind",
				"test:src/weft/test/test_configuration.py::test_a_malformed_intent_or_a_closed_version_input_is_refused",
				"test:src/weft/test/test_configuration.py::test_a_project_names_the_intents_it_offers_and_closes_a_source_holons_input",
				"test:src/weft/test/test_intent.py::test_a_closed_input_ends_the_run_with_a_denial_and_no_content",
				"test:src/weft/test/test_intent.py::test_a_run_stops_at_the_first_closed_input_and_traverses_no_other",
				"test:src/weft/test/test_intent.py::test_a_template_sealed_by_its_type_is_raised_not_reported_as_a_closed_input"
			);
		}
	}

	verification <'VER-012'> reportsTests {
		subject tested : Reports = Weft::reports;
		objective {
			verify WeftRequirements::R8::'R8.1';
			verify WeftRequirements::R8::'R8.2';
			verify WeftRequirements::R8::'R8.4';
		}
		@TraceLinks {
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
				"test:src/weft/test/test_report.py::test_a_comparison_states_issue_state_test_results_and_the_test_gap_on_each_side",
				"test:src/weft/test/test_report.py::test_each_gap_of_the_fixture_appears_under_its_kind_and_no_other_entry",
				"test:src/weft/test/test_report.py::test_an_issue_snapshot_gives_each_linked_issue_its_state_and_the_issue_gaps",
				"test:src/weft/test/test_report.py::test_the_verification_case_of_comqueues_tests_verifies_and_tests_no_requirement",
				"test:src/weft/test/test_report.py::test_subrequirements_and_framed_concerns_are_satisfied_at_any_depth",
				"test:src/weft/test/test_report.py::test_components_include_unstereotyped_satisfying_elements_and_unnamed_components",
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

	verification <'VER-013'> mcpServiceTests {
		subject tested : McpService = Weft::mcpService;
		objective {
			verify WeftRequirements::R9::'R9.1';
			verify WeftRequirements::R9::'R9.2';
			verify WeftRequirements::R9::'R9.3';
			verify WeftRequirements::R9::'R9.4';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_service.py::test_the_tools_and_their_schemas_are_the_contract",
				"test:src/weft/test/test_service.py::test_check_finds_nothing_in_the_stand_in_model",
				"test:src/weft/test/test_service.py::test_check_reports_a_known_error_with_its_span",
				"test:src/weft/test/test_service.py::test_a_rename_changes_only_the_element_and_its_references",
				"test:src/weft/test/test_service.py::test_weft_mcp_serves_the_tools_over_standard_input_and_output",
				"test:src/weft/test/test_service.py::test_every_tool_runs_on_a_model_in_this_repository",
				"test:src/weft/test/test_service.py::test_check_says_to_git_add_a_source_the_patterns_select_and_git_does_not_track",
				"test:src/weft/test/test_service.py::test_the_git_add_check_names_tracks_a_source_whose_name_starts_with_a_hyphen",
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
				"test:src/weft/test/test_service.py::test_the_working_tree_derives_what_a_commit_derives_from_the_same_text",
				"test:src/weft/test/test_service.py::test_a_version_holon_built_alone_registers_its_interior_and_policy_boundaries",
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
				"test:src/weft/test/test_service.py::test_a_run_writes_no_file_in_the_checkout",
				"test:src/weft/test/test_service.py::test_a_tracked_symbolic_link_to_a_file_outside_the_checkout_refuses_every_tool",
				"test:src/weft/test/test_service.py::test_a_source_swapped_for_a_symbolic_link_before_the_write_is_refused",
				"test:src/weft/test/test_service.py::test_a_source_directory_swapped_for_a_symbolic_link_before_the_write_is_refused",
				"test:src/weft/test/test_service.py::test_a_source_directory_swapped_after_the_first_check_is_refused_before_the_rename",
				"test:src/weft/test/test_service.py::test_an_edit_of_a_packaged_source_is_refused"
			);
		}
	}

	verification <'VER-014'> cliTests {
		subject tested : Cli = Weft::cli;
		objective {
			verify WeftRequirements::R8::'R8.4';
			verify WeftRequirements::R10::'R10.1';
			verify WeftRequirements::R10::'R10.2';
			verify WeftRequirements::R10::'R10.3';
			verify WeftRequirements::R10::'R10.4';
			verify WeftRequirements::R10::'R10.5';
			verify WeftRequirements::R10::'R10.6';
			verify WeftRequirements::R10::'R10.7';
			verify WeftRequirements::R10::'R10.8';
		}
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
				"test:src/weft/test/test_guide.py::test_the_documentation_of_the_guides_project_lists_its_elements_and_links",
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
				"test:src/weft/test/test_cli.py::test_each_documented_report_of_the_f_prime_stand_in_runs_in_a_clone",
				"test:src/weft/test/test_configuration.py::test_the_model_table_states_the_sources_and_the_profile",
				"test:src/weft/test/test_configuration.py::test_a_malformed_model_table_is_refused",
				"test:src/weft/test/test_settings.py::test_an_option_overrides_the_model_table",
				"test:src/weft/test/test_settings.py::test_each_ref_is_derived_with_the_model_table_of_its_own_commit",
				"test:src/weft/test/test_settings.py::test_an_option_applies_to_every_ref",
				"test:src/weft/test/test_settings.py::test_a_commit_without_a_model_table_takes_the_working_trees",
				"test:src/weft/test/test_settings.py::test_a_ref_that_takes_the_working_trees_model_table_records_that_file",
				"test:src/weft/test/test_cli.py::test_an_option_overrides_the_model_table",
				"test:src/weft/test/test_service.py::test_a_project_without_options_reads_its_sources_from_the_model_table",
				"test:src/weft/test/test_service.py::test_validate_reads_a_ref_with_the_model_table_of_its_commit",
				"test:src/weft/test/test_settings.py::test_the_configuration_is_found_in_the_directory_or_the_nearest_one_above_it",
				"test:src/weft/test/test_settings.py::test_the_search_stops_at_the_top_level_of_the_git_working_tree",
				"test:src/weft/test/test_cli.py::test_report_finds_the_configuration_from_a_directory_below_it",
				"test:src/weft/test/test_cli.py::test_a_command_without_a_configuration_names_weft_init",
				"test:src/weft/test/test_cli.py::test_the_root_is_the_directory_of_the_configuration",
				"test:src/weft/test/test_issues.py::test_weft_sync_issues_finds_the_configuration_above_the_working_directory",
				"test:src/weft/test/test_standard_library.py::test_the_option_comes_before_the_variable_and_the_variable_before_the_installed_directory",
				"test:src/weft/test/test_standard_library.py::test_a_missing_library_names_the_three_ways_to_give_one",
				"test:src/weft/test/test_standard_library.py::test_the_per_user_data_directory_follows_the_platform",
				"test:src/weft/test/test_standard_library.py::test_install_checks_out_only_the_library_at_the_pinned_commit",
				"test:src/weft/test/test_standard_library.py::test_install_checks_out_the_library_and_no_other_directory",
				"test:src/weft/test/test_standard_library.py::test_only_install_and_weft_issues_reach_a_remote_and_only_their_commands_call_them",
				"test:src/weft/test/test_pins.py::test_the_packaged_pins_are_the_pin_file",
				"test:src/weft/test/test_cli.py::test_library_path_prints_the_directory_a_command_would_use",
				"test:src/weft/test/test_cli.py::test_library_install_fills_the_per_user_directory_and_prints_it",
				"test:src/weft/test/test_cli.py::test_check_and_validate_make_no_network_request",
				"test:src/weft/test/test_cli.py::test_init_then_report_needs_no_other_option",
				"test:src/weft/test/test_cli.py::test_init_writes_the_project_the_model_and_the_current_branch",
				"test:src/weft/test/test_cli.py::test_init_does_not_write_over_a_configuration",
				"test:src/weft/test/test_cli.py::test_init_invents_no_base",
				"test:src/weft/test/test_cli.py::test_init_refuses_a_base_that_is_not_an_absolute_iri_ending_in_a_separator",
				"test:src/weft/test/test_settings.py::test_the_first_configuration_holds_the_project_the_model_and_the_current_branch",
				"test:src/weft/test/test_configuration.py::test_every_problem_of_a_configuration_is_reported_in_one_error",
				"test:src/weft/test/test_configuration.py::test_the_problems_of_every_document_are_reported_in_one_error",
				"test:src/weft/test/test_cli.py::test_report_states_every_problem_that_stops_it_at_once",
				"test:src/weft/test/test_cli.py::test_report_states_every_problem_of_the_configuration_at_once",
				"test:src/weft/test/test_cli.py::test_init_reports_every_value_it_refuses",
				"test:src/weft/test/test_reference.py::test_a_file_that_uses_every_key_of_the_schema_is_accepted",
				"test:src/weft/test/test_reference.py::test_the_reader_refuses_a_table_and_a_key_the_schema_does_not_name",
				"test:src/weft/test/test_reference.py::test_every_key_the_reader_names_is_a_key_of_the_schema",
				"test:src/weft/test/test_reference.py::test_the_page_states_every_table_and_key_with_its_type_requirement_and_default",
				"test:src/weft/test/test_reference.py::test_a_key_added_to_the_schema_is_accepted_and_is_on_the_page",
				"test:src/weft/test/test_guide.py::test_every_command_and_model_of_the_guide_runs_and_writes_what_the_guide_quotes",
				"test:src/weft/test/test_guide.py::test_the_guides_pages_are_the_pages_the_site_lists",
				"test:src/weft/test/test_guide.py::test_every_example_file_is_shown_by_the_guide",
				"test:src/weft/test/test_guide.py::test_the_agent_configuration_starts_the_service_on_the_guides_project",
				"test:src/weft/test/test_guide.py::test_each_keyword_the_guide_names_is_refused_as_a_name"
			);
		}
	}

	verification <'VER-015'> ontologyExportTests {
		subject tested : OntologyExport = Weft::ontologyExport;
		objective {
			verify WeftRequirements::R2::'R2.6';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_ontology.py::test_every_exported_iri_starts_with_the_library_packages_base",
				"test:src/weft/test/test_ontology.py::test_the_fprime_models_nested_library_package_mints_its_classes_under_its_own_base",
				"test:src/weft/test/test_ontology.py::test_a_library_package_with_no_base_fails_naming_the_setting"
			);
		}
	}

	verification <'VER-016'> issueAdapterTests {
		subject tested : IssueAdapter = Weft::issueAdapter;
		objective {
			verify WeftRequirements::R3::'R3.2';
			verify WeftRequirements::R5::'R5.4';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_projection.py::test_every_term_of_a_shipped_vocabulary_is_labeled_draft",
				"test:src/weft/test/test_projection.py::test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition",
				"test:src/weft/test/test_projection.py::test_the_thread_queries_take_weft_namespaces_from_one_definition",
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

	verification <'VER-017'> validationTests {
		subject tested : Validation = Weft::validation;
		objective {
			verify WeftRequirements::R4::'R4.6';
			verify WeftRequirements::R6::'R6.3';
		}
		@TraceLinks {
			validatedBy = (
				"test:src/weft/test/test_profile.py::test_every_shape_states_a_severity",
				"test:src/weft/test/test_profile.py::test_a_requirement_without_a_verification_method_is_named",
				"test:src/weft/test/test_profile.py::test_a_method_on_the_definition_the_objective_or_a_case_usage_counts",
				"test:src/weft/test/test_profile.py::test_a_requirement_no_case_verifies_is_named",
				"test:src/weft/test/test_profile.py::test_a_requirement_without_a_short_name_is_warned_of",
				"test:src/weft/test/test_profile.py::test_a_nested_requirement_without_a_short_name_is_part_of_its_owners_statement",
				"test:src/weft/test/test_holons.py::test_membrane_validation_names_a_requirement_without_a_verification_method",
				"test:src/weft/test/test_holons.py::test_the_profiles_component_shapes_reach_each_component_of_the_capture_ref",
				"test:src/weft/test/test_holons.py::test_every_version_holon_registers_the_one_policy_boundary_graph",
				"test:src/weft/test/test_holons.py::test_a_ref_is_validated_with_the_project_policy_at_its_commit",
				"test:src/weft/test/test_holons.py::test_a_version_configured_at_its_commit_names_the_commit_and_its_project_policy",
				"test:src/weft/test/test_service.py::test_validate_reports_a_requirement_without_a_verification_method"
			);
		}
	}
}
