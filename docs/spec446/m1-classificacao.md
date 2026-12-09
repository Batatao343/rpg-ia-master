# SPEC-446: classificação dos testes da M1

Marcador de texto em todo pino: `SPEC-446: caminho antigo até o corte`. "Mecânica comum" também ganhou pino `off` nesta spec (D3), para a spec do corte migrar.

| teste | classe | onde está o pino |
|---|---|---|
| `test_ambient_consumers.py::test_combat_world_ctx_has_ambient` | caminho antigo | 1ª linha do teste |
| `test_bug_combate_morte_aliados.py::test_scene_ally_damage_persists_between_rounds` | mecânica comum | 1ª linha do teste |
| `test_card_effects_grammar.py::test_equivalencia_das_308_cartas_legadas_contra_o_motor_anterior` | golden 330 (caminho antigo) | 1ª linha do teste (`monkeypatch.setenv`); o gerador `tests/spec330_equivalence.py` não muda |
| `test_card_effects_grammar.py::test_equivalencia_forma_lista_igual_a_forma_legada` | golden 330 (caminho antigo) | 1ª linha do teste (`monkeypatch.setenv`); o gerador `tests/spec330_equivalence.py` não muda |
| `test_card_piles.py::test_flag_default_off_e_invalida_vira_off` | virada do default (Etapa 4) | sem pino: o teste passou a afirmar o default `on` |
| `test_combat_xp_outside_prose.py::test_combat_logs_have_no_reward_lines` | mecânica comum | 1ª linha do teste |
| `test_conflict_summary_lifecycle.py::test_grafo_real_consume_combate_loot_e_summary_no_mesmo_invoke` | mecânica comum | 1ª linha do teste |
| `test_encounter_identity_repro.py::test_h7_inimigo_ativo_nao_causa_dano` | mecânica comum | 1ª linha do teste |
| `test_encounter_lifecycle_reload.py::test_fluxo_completo_ate_exploracao[plan0-victory]` | mecânica comum | 1ª linha do teste |
| `test_encounter_lifecycle_reload.py::test_fluxo_completo_ate_exploracao[plan1-surrendered_enemy]` | mecânica comum | 1ª linha do teste |
| `test_encounter_lifecycle_reload.py::test_fluxo_derrota_morte_mantem_death_pending` | mecânica comum | 1ª linha do teste |
| `test_encounter_lifecycle_reload.py::test_replay_action_id_nao_duplica_resultado` | mecânica comum | 1ª linha do teste |
| `test_enemy_intent_node.py::test_on_roundtrip_through_node_and_save` | mecânica comum | 1ª linha do teste |
| `test_fase51.py::test_cli_run_devolve_exit_0` | prova da G4 (sem pino; roda no default `on` desde o conserto do bot de fuga) | pino removido (revisão 09/12, P1-4) |
| `test_fase52.py::test_campanha_com_invariantes_zero_errors` | prova da G4 (sem pino; roda no default `on` desde o conserto do bot de fuga) | pino removido (revisão 09/12, P1-4) |
| `test_review_high_integration.py::test_combat_sem_inimigo_ativo_produz_summary_antes_do_loot` | mecânica comum | 1ª linha do teste |
| `test_routing_tiers.py::test_combat_usa_classify_e_fast_sem_smart` | caminho antigo | 1ª linha do teste |
| `test_scene_cards_node.py::test_objetivo_cumprido_encerra_sem_espolio_sem_queda` | mecânica comum | 1ª linha do teste |
| `test_scene_cards_node.py::test_objetivo_falho_vira_defeat_sem_loot` | mecânica comum | 1ª linha do teste |
| `test_spec309_prompts.py::test_combat_narration_has_block` | caminho antigo | 1ª linha do teste |
| `test_spec325_abandon.py::test_abandon_event_without_fate` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_abandon_off_ignores_declaration` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_abandon_removes_luck_this_round` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_abandon_shadow_logs_without_state_change` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_accept_sacrifice_escapes_and_seals_fate` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_fate_applied_after_one_day_via_304` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_fate_not_applied_same_day_but_telegraphed` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_fate_sealed_not_in_narration_or_api` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_no_damage_fates_return_to_waiting` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_only_complicacao_ally_can_be_abandoned` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_other_companions_get_abandon_tag` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_other_fates_use_304_pipeline[capturado-capturado]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_other_fates_use_304_pipeline[ferido-ativo]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_recalled_companion_cancels_fate` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_refuse_no_penalty` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_return_before_day_rescues` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_sacrifice_offer_once_for_loyal_brave` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_same_seed_same_fate` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon.py::test_scene_ally_cannot_be_abandoned` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_leave_and_return_rescues[abandon]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_leave_and_return_rescues[sacrifice]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_leaving_then_one_day_applies_fate[abandon]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_leaving_then_one_day_applies_fate[sacrifice]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_sacrifice_emits_perceived_event_and_chronicle` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_save_load_mid_seal_then_fate_applies` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_staying_in_place_never_rescues_nor_applies[abandon]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_abandon_review.py::test_staying_in_place_never_rescues_nor_applies[sacrifice]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_chase_choices.py::test_approach_not_sticky_between_rounds` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_chase_choices.py::test_melee_afastado_refused_without_spending_round` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_chase_choices.py::test_resume_old_chase_snapshot` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_nonlethal.py::test_shadow_no_state_change` | caminho antigo | 1ª linha do teste |
| `test_spec325_objects.py::test_chip_name_resolves_object_step_without_llm` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_objects.py::test_classify_object_invalid_falls_back_to_attack` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_objects.py::test_classify_object_valid_is_used` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_objects.py::test_classify_prompt_lists_visible_objects_without_effect` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_objects.py::test_free_text_conjugated_verb_resolves` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_objects.py::test_object_use_consumes_single_use` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_objects.py::test_offensive_object_self_side_refused` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_objects.py::test_unused_effect_never_reaches_narrator_or_api` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_absolute_restriction_refuses_and_ally_uses_profile` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_lost_command_ignores_order` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_order_attack_resolves_attack_by_ally` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_order_becomes_ally_declaration` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_order_clause_not_sent_to_player_classify` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_order_ignored_when_flag_off` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_order_only_skips_classify` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_order_text_still_classified_when_flag_off` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_player_action_unchanged_on_refusal` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_resistant_yields_with_loyalty` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_orders.py::test_scene_ally_without_soul_has_no_restriction` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_playtest.py::test_scenario_on_fires_capability_without_errors[combate_nao_letal-nonlethal]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_playtest.py::test_scenario_on_fires_capability_without_errors[combate_objeto-objects]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_playtest.py::test_scenario_on_fires_capability_without_errors[combate_ordem-companion_orders]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_playtest.py::test_scenario_on_fires_capability_without_errors[combate_resistencia-reveal_resist]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_playtest.py::test_scenario_on_fires_capability_without_errors[fuga_abandono-chase_abandon]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_playtest.py::test_scenario_on_fires_capability_without_errors[fuga_escolhas-chase_approach]` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_playtest.py::test_scenario_shadow_counts_only_shadow_keys` | caminho antigo | fixture `_flags`/`_caminho_antigo` do arquivo |
| `test_spec325_reinforcements.py::test_not_in_narration_before_warn` | caminho antigo | 1ª linha do teste |
| `test_spec325_reinforcements.py::test_warn_then_fire_next_round` | caminho antigo | 1ª linha do teste |
| `test_spec325_resist.py::test_resist_shadow_full_update_equals_off` | caminho antigo | 1ª linha do teste |
| `test_spec341_balanco.py::test_legadas_intactas` | mecânica comum | 1ª linha do teste |
| `test_spec360_flags_off.py::test_golden_flags_off_byte_identico` | golden 360 (caminho antigo) | tests/test_spec360_flags_off.py::_flags |
| `test_spec360_flags_off.py::test_zero_chamada_llm_nova` | golden 360 (caminho antigo) | tests/test_spec360_flags_off.py::_flags |
| `test_spec371_flags_off.py::test_golden_360_inalterado_com_a_flag_off` | golden 360 (caminho antigo) | via tests/test_spec360_flags_off.py::_flags |
| `test_spec371_pressagio.py::test_combate_real_grava_o_saber_e_o_fim` | mecânica comum | 1ª linha do teste |
| `test_spec371_pressagio.py::test_r14_linha_chega_ao_registro_do_jogador` | mecânica comum | 1ª linha do teste |
| `test_spec371_pressagio.py::test_revelacao_no_meio_da_luta_recarimba_os_inimigos` | mecânica comum | 1ª linha do teste |
| `test_spec382_node_golden.py::test_round_cases[round_boss_extra_decks]` | golden 382 (caminho antigo) | test_round_cases (1ª linha) |
| `test_spec382_node_golden.py::test_round_cases[round_interromper_queda]` | golden 382 (caminho antigo) | test_round_cases (1ª linha) |
| `test_spec382_node_golden.py::test_round_cases[round_interromper_stun]` | golden 382 (caminho antigo) | test_round_cases (1ª linha) |
| `test_spec382_node_golden.py::test_round_cases[round_taunt_after_acted]` | golden 382 (caminho antigo) | test_round_cases (1ª linha) |
| `test_spec382_node_golden.py::test_round_cases[round_taunt_same_round]` | golden 382 (caminho antigo) | test_round_cases (1ª linha) |
