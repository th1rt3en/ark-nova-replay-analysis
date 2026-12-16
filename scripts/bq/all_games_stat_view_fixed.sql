-- 2026-12-16: duplicates are removed once, first (latest_raw), and every column below is computed on the deduplicated rows:
-- total_breaks and last_x_games used to count each copy of a duplicated row; the opponents' Elo now uses the same choice of row (processed_at, then elo).
WITH latest_raw AS (
  SELECT *
  FROM `ark_nova.all_games_stat_raw`
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY table_id, player_id
    ORDER BY processed_at DESC, elo DESC
  ) = 1
),

latest_players AS (
  SELECT
    table_id,
    player_id,
    elo
  FROM latest_raw
),
oppo_rank AS (
  SELECT
    p.table_id,
    p.player_id,
    p.elo,
    o.player_id AS oppo_id,
    o.elo AS oppo_elo,
    ROW_NUMBER() OVER (
      PARTITION BY p.table_id, p.player_id
      ORDER BY o.player_id
    ) AS oppo_seq
  FROM latest_players p
  JOIN latest_players o
  ON p.table_id = o.table_id
  AND p.player_id != o.player_id
),

oppo_enrich AS (
  SELECT 
    table_id,
    player_id,
    MAX(CASE WHEN oppo_seq = 1 THEN oppo_id END) AS oppo_1_id,
    MAX(CASE WHEN oppo_seq = 1 THEN oppo_elo END) AS oppo_1_elo,
    MAX(CASE WHEN oppo_seq = 2 THEN oppo_id END) AS oppo_2_id,
    MAX(CASE WHEN oppo_seq = 2 THEN oppo_elo END) AS oppo_2_elo,
    MAX(CASE WHEN oppo_seq = 3 THEN oppo_id END) AS oppo_3_id,
    MAX(CASE WHEN oppo_seq = 3 THEN oppo_elo END) AS oppo_3_elo
  FROM oppo_rank
  GROUP BY ALL
),

final AS (
  SELECT 
    SUM(`Number of breaks triggered`) OVER (PARTITION BY raw.table_id) AS total_breaks,
    LOGICAL_OR(`Triggered end of game`) OVER (PARTITION BY raw.table_id) AS end_game_triggered,
    SAFE_DIVIDE((Score + 14), `Number of turns`) AS points_per_turn, 
    SAFE_DIVIDE((Score + 14), (`Money gained` + 25)) AS points_per_money,
    GREATEST(`Build actions` + `Animals actions` + `Cards actions` + `Association actions` + `Sponsors actions` + `X-Tokens gained instead of action` - `Number of turns`, 0) AS determinations,
    Map LIKE "Map %a: %" AS is_alt_map,
    Map IN ("Map 9: Geographical Zoo", "Map 10: Rescue Station") AS is_map_pack_1,
    Map IN ("Map 11: Caves", "Map 12: Artificial Intelligence", "Map 13: Drawing Board", "Map 14: Lagoon", "Map T1: Tournament 1") AS is_map_pack_2,
    Map IN ("Map 0", "Map A") AS is_beginner_map,
    is_mw,
    concede,
    raw.elo,
    game_ended_at,
    raw.table_id,
    ROW_NUMBER() OVER (PARTITION BY raw.player_id ORDER BY raw.table_id DESC) AS last_x_games,
    url,
    `Science icons` AS Science_icons,
    `Water icons` AS Water_icons,
    `Petting Zoo icons` AS Petting_Zoo_icons,
    `Herbivore icons` AS Herbivore_icons,
    `Predator icons` AS Predator_icons,
    `Europe icons` AS Europe_icons,
    `Upgraded Sponsors action card` AS Upgraded_Sponsors_action_card,
    `Upgraded Cards action card` AS Upgraded_Cards_action_card,
    `Snapped cards` AS Snapped_cards,
    `Upgraded Animals action card` AS Upgraded_Animals_action_card,
    `Built kiosks` AS Built_kiosks,
    `Empty hexes` AS Empty_hexes,
    `Reptile icons` AS Reptile_icons,
    `Built unique buildings` AS Built_unique_buildings,
    `Sponsors actions` AS Sponsors_actions,
    `Built enclosures` AS Built_enclosures,
    `University association tasks` AS University_association_tasks,
    `Upgraded action cards` AS Upgraded_action_cards,
    `X-Tokens used` AS  X_Tokens_used,
    `Partner zoo association tasks` AS Partner_zoo_association_tasks,
    `Reputation association tasks` AS  Reputation_association_tasks,
    `Donation association tasks` AS  Donation_association_tasks,
    `Released animals` AS  Released_animals,
    `Money gained` AS  Money_gained,
    `Covered hexes` AS  Covered_hexes,
    `Played sponsors` AS  Played_sponsors,
    `Asia icons` AS  Asia_icons,
    `Conservation project association tasks` AS  Conservation_project_association_tasks,
    `Discarded cards` AS  Discarded_cards,
    `Cards drawn from deck` AS  Cards_drawn_from_deck,
    `Money spent for playing cards from reputation range` AS  Money_spent_for_playing_cards_from_reputation_range,
    `Bird icons` AS  Bird_icons,
    `Association workers` AS  Association_workers,
    `Money spent on donations` AS  Money_spent_on_donations,
    `Money spent on enclosures` AS  Money_spent_on_enclosures,
    `Money gained through income` AS  Money_gained_through_income,
    `Reputation` AS  Reputation,
    `X-Tokens gained instead of action` AS  X_Tokens_gained_instead_of_action,
    `Number of turns` AS  Number_of_turns,
    Conservation,
    `Game result` AS Game_result,
    `Money spent on animals` AS Money_spent_on_animals,
    `Upgraded Association action card` AS Upgraded_Association_action_card,
    `Association actions` AS Association_actions,
    `Sea Animal icons` AS Sea_Animal_icons,
    `Cards actions` AS Cards_actions,
    `Build actions` AS Build_actions,
    Score,
    `Cards taken from reputation range` AS Cards_taken_from_reputation_range,
    Appeal,
    `Primate icons` AS Primate_icons,
    `Animals actions` AS Animals_actions,
    `Bear icons` AS Bear_icons,
    `Number of breaks triggered` AS Number_of_breaks_triggered,
    Map,
    `Played animals` AS Played_animals,
    `Starting position in first round` AS Starting_position_in_first_round,
    `Built pavilions` AS Built_pavilions,
    `Rock icons` AS Rock_icons,
    `Upgraded Build action card` AS Upgraded_Build_action_card,
    player,
    `Triggered end of game` AS Triggered_end_of_game,
    `Africa icons` AS Africa_icons,
    `X-Tokens gained` AS X_Tokens_gained,
    `Americas icons` AS Americas_icons,
    `Australia icons` AS Australia_icons,
    `Thinking time` AS Thinking_time,
    pre_match_elo,
    post_match_elo, 
    elo_delta,
    pre_match_arena_rating,
    post_match_arena_rating,
    arena_rating_delta,
    `First drafted action card` AS First_drafted_action_card,
    `Second drafted action card` AS Second_drafted_action_card,
    `Third drafted action card` AS Third_drafted_action_card,
    `Animals Action Card Number` AS Animals_Action_Card_Number,
    `Build Action Card Number` AS Build_Action_Card_Number,
    `Association Action Card Number` AS Association_Action_Card_Number,
    `Cards Action Card Number` AS Cards_Action_Card_Number,
    `Sponsors Action Card Number` AS Sponsors_Action_Card_Number,
    raw.player_id,
    oppo_1_id AS opponent_player_id,
    oppo_2_id AS opponent_player_id_2,
    oppo_3_id AS opponent_player_id_3,
    oppo_1_elo AS opponent_elo,
    oppo_2_elo AS opponent_elo_2,
    oppo_3_elo AS opponent_elo_3,
    num_players,
    is_ranked,
    is_abandoned,
    endgame_reason,
    processed_at,
    SAFE_DIVIDE(
      (IFNULL(oppo_1_elo, 0) + IFNULL(oppo_2_elo, 0) + IFNULL(oppo_3_elo, 0)), 
      (IF(oppo_1_elo IS NULL, 0, 1) + IF(oppo_2_elo IS NULL, 0, 1) + IF(oppo_3_elo IS NULL, 0, 1))
    ) AS avg_oppo_elo
  FROM latest_raw raw
  JOIN oppo_enrich
  ON oppo_enrich.table_id = raw.table_id
  AND oppo_enrich.player_id = raw.player_id
)

SELECT *
FROM final
