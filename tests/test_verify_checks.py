"""verify.py's checks, shown failing on the data they exist to refuse.

WHY THIS FILE EXISTS
    verify.py holds a few hundred checks, and most of its sections had never
    been seen to fail. A few have a file of their own that plants a wrong
    value and runs the section - the licence gate (test_verify_refuses.py),
    ENTRIES, PRACTICE AND SPRINT QUALIFYING, the tier sources, titles decided
    early, the prose figures - and none of the sections here had one. A check
    that only ever runs against a database that passes could have stopped
    constraining anything - a query against the wrong table, a comparison
    that is always true, a verdict that no longer reads its own result - and
    still read as a pass, run after run (CR-03). The first run of this file
    found one: "every ISO race date is a well-formed day" checked the shape
    of the string alone, and let 2019-02-30 through.

    Each test here copies the database the build last wrote, makes ONE change
    a check exists to refuse, runs that check's section as a separate process
    the way CI runs verify.py, and asserts that the run exits 1 and that the
    named check is among the failures. The clean copy is run through every
    section used here first, so each named check is known to pass before its
    mutation and the failure is the mutation's doing.

    This samples the checks rather than covering all of them: one or more
    from each of a dozen sections, across the kinds of fault they guard - an
    orphaned reference, arithmetic that no longer adds up, a result against
    an unrun race, a malformed value, a place claimed twice. A new check
    worth proving goes in as one more MUTATIONS entry.

    The rows are found by what they are (a season, a round, a finishing
    position, a driver's id), never by a row number.

    python3 -m unittest tests.test_verify_checks
"""
import os
import shutil
import subprocess
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import build  # noqa: E402

VERIFY = os.path.join(ROOT, "verify.py")
SOURCE_DB = os.path.join(ROOT, "f1.db")
SOURCE_GEO = os.path.join(ROOT, "f1-geometry.db")

# The 2019 Australian Grand Prix, the first round of a settled season with a
# full classification, times and gaps, and a pole-sitter who did not win.
R2019_1 = "(SELECT id FROM races WHERE year = 2019 AND round = 1)"


def entry(position):
    """The 2019 round-one race entry that finished in `position`."""
    return (f"(SELECT id FROM race_entries WHERE race_id = {R2019_1} "
            f"AND finish_position = {position})")


# (test name, section, the check that must fail, the SQL that breaks it).
# The section is a verify.py function name, as `verify.py --list` prints it.
PUBLISHED_CHECK = ("every race, win or pole total a car article publishes below the race "
                   "records' count for its chassis is filed carrying both")
LAYOUT_CHECK = ("every layout length and turn count F1DB gives differently is on the "
                "record")

RACE_CLAIMS = ("every circuit, weekend and sprint a race row's own source does not "
               "give is a claim citing the one that does, and no other is")

CREDIT_CLAIMS = ("every pole and fastest lap a race entry's own source does not "
                 "give is a claim citing the one that does, and no other is")

KEY_MARKS = ("meta.id_stability_keys marks `?` on each key column that holds "
             "NULL, and no other")

F1DB_COLUMNS = ("the code, number and place and country of birth on every driver "
                "are F1DB's, whatever the row cites")

PARTED_ONE_WAY = "every list in a chassis field is separated by '; ' alone"

ONE_SPELLING = ("no designer is spelt two ways that differ only by an accent, a "
                "hyphen or a capital")

def ranked(family):
    """The line a family's ranked lists are held under."""
    return (f"the {len(build.RECORD_FAMILIES[family])} ranked lists under {family} "
            "are the race records'")


WINS_RANKED = ranked("Wins")

MUTATIONS = [
    # What the Honda RA108's article wrote (CR-83), and the hyphen and the
    # capital the same check is there for.
    ("a_designer_without_his_accent", "the_chassis_register", ONE_SPELLING,
     "UPDATE chassis SET designers = replace(designers, 'Loïc Bigois', "
     "'Loic Bigois') WHERE id = 'honda-ra108'"),
    # A role with brackets inside its own, and one the page never closed. No
    # other car writes either man's role this way, so a check that took off
    # only a closed pair with none inside it would pass both.
    ("a_designer_split_before_a_nested_role", "the_chassis_register", ONE_SPELLING,
     "UPDATE chassis SET designers = replace(designers, 'Paul Rosche', "
     "'Paul Rösche') WHERE id = 'benetton-b186'"),
    ("a_designer_split_before_an_unclosed_role", "the_chassis_register",
     ONE_SPELLING,
     "UPDATE chassis SET designers = replace(designers, 'Dave Robson', "
     "'Dave Róbson') WHERE id = 'williams-fw46'"),
    ("a_designer_without_his_hyphen", "the_chassis_register", ONE_SPELLING,
     "UPDATE chassis SET designers = replace(designers, 'Jean-Jacques His', "
     "'Jean Jacques His') WHERE id = 'renault-r202'"),
    ("a_designer_without_his_capital", "the_chassis_register", ONE_SPELLING,
     "UPDATE cars SET designers = replace(designers, 'Loïc Bigois', "
     "'Loïc bigois') WHERE designers LIKE '%Loïc Bigois%'"),
    # What the harvest wrote for `A <br>B` and for `A;<br>B` (CD-60).
    ("a_space_before_a_separator", "the_chassis_register", PARTED_ONE_WAY,
     "UPDATE chassis SET designers = replace(designers, '; ', ' ; ') "
     "WHERE id = 'red-bull-rb18'"),
    ("a_separator_written_twice", "the_chassis_register", PARTED_ONE_WAY,
     "UPDATE chassis SET tyres = 'Avon; ; Dunlop' "
     "WHERE id = 'red-bull-rb18'"),
    ("a_comma_after_a_separator", "the_chassis_register", PARTED_ONE_WAY,
     "UPDATE chassis SET tyres = 'Avon; , Dunlop' "
     "WHERE id = 'red-bull-rb18'"),
    # What a rollover that forgot data/current.py looks like. build.py reads
    # that constant for drivers.status and constructors.active on the
    # strength of this check (CR-39).
    ("a_current_season_left_behind", "coverage",
     "meta.current_season is the season the rows are in",
     "UPDATE meta SET value = CAST(value AS INTEGER) - 1 "
     "WHERE key = 'current_season'"),
    ("an_orphaned_champion", "referential_integrity",
     "seasons.drivers_champion -> drivers",
     "UPDATE seasons SET drivers_champion = 'no-such-driver' WHERE year = 1988"),
    ("an_entry_for_a_race_that_does_not_exist", "referential_integrity",
     "foreign keys resolve",
     f"UPDATE race_entries SET race_id = -1 WHERE id = {entry(3)}"),
    ("a_margin_that_is_not_the_difference", "arithmetic",
     "season margins equal champion minus runner-up",
     "UPDATE seasons SET margin = margin + 1 WHERE year = 1988"),
    ("a_runner_up_ahead_of_the_champion", "arithmetic",
     "no champion scored fewer points than the runner-up",
     "UPDATE seasons SET runner_up_points = champion_points + 1, margin = -1 "
     "WHERE year = 1988"),
    ("a_running_total_that_is_not_the_sum", "standings_are_the_sum_of_the_results",
     "every championship total is the sum of what the cars scored",
     "UPDATE standings SET points = points + 1 WHERE year = 2019 "
     "AND table_type = 'drivers' AND basis = 'running' AND after_round = 1 "
     "AND driver_id = 'hamilton'"),
    ("a_place_claimed_twice", "finishing_order_and_podiums",
     "no finishing position is claimed twice except by a shared drive",
     f"UPDATE race_entries SET finish_position = 2 WHERE id = {entry(3)}"),
    ("a_finishing_position_of_zero", "finishing_order_and_podiums",
     "finishing positions are positive",
     f"UPDATE race_entries SET finish_position = 0 WHERE id = {entry(10)}"),
    ("a_second_place_with_no_winner", "finishing_order_and_podiums",
     "every race with a second place has a winner",
     f"UPDATE race_entries SET finish_position = NULL WHERE id = {entry(1)}"),
    ("a_result_against_an_unrun_race", "finishing_order_and_podiums",
     "no result is recorded against an unrun race",
     f"UPDATE races SET status = 'scheduled' WHERE id = {R2019_1}"),
    ("a_death_before_a_birth", "timeline_sanity",
     "nobody died before they were born",
     "UPDATE drivers SET died = '1959-01-01' WHERE id = 'senna'"),
    ("a_birth_date_f1db_does_not_give", "timeline_sanity",
     "every driver keyed to F1DB has the dates of birth and death F1DB gives",
     "UPDATE drivers SET born = '1960-03-22' WHERE id = 'senna'"),
    ("a_dead_driver_not_marked_deceased", "timeline_sanity",
     "every driver with a date of death is deceased",
     "UPDATE drivers SET status = 'retired' WHERE id = 'senna'"),
    ("a_career_that_runs_backwards", "timeline_sanity",
     "driver careers run forwards",
     "UPDATE drivers SET last_season = first_season - 1 WHERE id = 'senna'"),
    ("a_debut_before_sixteen", "timeline_sanity",
     "nobody started before turning 16",
     "UPDATE drivers SET born = '1970-03-21' WHERE id = 'senna'"),
    ("two_drivers_on_pole", "pole_position_and_fastest_lap",
     "no race has two drivers on pole",
     f"UPDATE race_entries SET pole = 1 WHERE id = {entry(3)}"),
    ("two_cars_at_grid_one", "pole_position_and_fastest_lap",
     "no race has two cars at grid 1",
     f"UPDATE race_entries SET grid = 1 WHERE id = {entry(3)}"),
    # Two places exchanged, so every check on the shape of the result holds.
    ("a_winner_f1db_does_not_name", "pole_position_and_fastest_lap",
     "every race winner is the one F1DB names, wherever F1DB has classified the race",
     "UPDATE race_entries SET finish_position = 4 - finish_position "
     f"WHERE id IN ({entry(1)}, {entry(3)})"),
    ("a_fastest_lap_f1db_does_not_name", "pole_position_and_fastest_lap",
     "every fastest lap the season record credits is F1DB's, or the disagreement is filed",
     "UPDATE race_entries SET fastest_lap = 1 - fastest_lap "
     f"WHERE race_id = {R2019_1} AND (fastest_lap = 1 OR finish_position = 5)"),
    ("a_career_total_no_row_explains", "external_figures_vs_the_race_records",
     "every career total a source gives equals the race records' count, or the "
     "difference is filed",
     "UPDATE claims SET value_given = value_given + 1 WHERE tbl = 'drivers' "
     "AND row_key = 'senna' AND field = 'wins_external'"),
    ("a_race_whose_laps_were_lost", "external_figures_vs_the_race_records",
     "every driver's race laps add up to the total F1DB publishes",
     f"UPDATE race_entries SET laps_completed = NULL WHERE id = {entry(10)}"),
    ("an_f1db_driver_the_register_lost", "external_figures_vs_the_race_records",
     "every driver's race laps add up to the total F1DB publishes",
     "UPDATE drivers SET f1db_id = NULL WHERE id = 'alesi'"),
    ("a_best_grid_f1db_does_not_give", "external_figures_vs_the_race_records",
     "every driver's best grid position is the one F1DB publishes, or the "
     "difference is declared",
     "UPDATE race_entries SET grid = grid - 1 WHERE driver_id = 'toni-branca' "
     "AND grid = 11"),
    ("a_declared_grid_difference_that_has_gone", "external_figures_vs_the_race_records",
     "every driver's best grid position is the one F1DB publishes, or the "
     "difference is declared",
     "UPDATE race_entries SET grid = 22 WHERE driver_id = 'markus-winkelhock'"),
    ("a_filed_grid_the_entry_does_not_hold", "practice_and_sprint_qualifying",
     "every declared grid F1DB's sheets give differently is filed, as stored",
     "UPDATE discrepancies SET stored_value = '12' WHERE kind = 'session-sheet' "
     "AND field = 'grid' AND row_key LIKE '%|toni-branca'"),
    ("a_session_sheet_row_about_another_field", "practice_and_sprint_qualifying",
     "every race result F1DB's sheets contradict is filed, as stored",
     "UPDATE discrepancies SET field = 'status' WHERE kind = 'session-sheet' "
     "AND field = 'grid' AND row_key LIKE '%|toni-branca'"),
    ("a_description_the_schema_does_not_give", "data_dictionary",
     "data_dictionary is schema.sql's comments, derived again",
     "UPDATE data_dictionary SET description = 'x' || description "
     "WHERE tbl = 'races' AND position = 0"),
    ("a_column_the_dictionary_leaves_out", "data_dictionary",
     "data_dictionary has a row for every table, view and column, and no other",
     "DELETE FROM data_dictionary WHERE tbl = 'races' AND col = 'round'"),
    ("a_comment_the_dictionary_leaves_out", "data_dictionary",
     "every comment line in schema.sql outside a view's SQL is in data_dictionary",
     "UPDATE data_dictionary SET description = NULL WHERE tbl = 'race_entries' "
     "AND col = 'pole'"),
    ("a_grain_two_rows_share", "data_dictionary",
     "no two rows of a table share its grain's key",
     "UPDATE data_dictionary SET grain_key = 'year' WHERE tbl = 'season_entries' "
     "AND position = 0"),
    ("a_grain_an_empty_table_does_not_declare", "data_dictionary",
     "an empty table's grain is keyed as the schema declares it unique",
     "UPDATE data_dictionary SET grain_key = 'race_id, lap_number' WHERE tbl = 'laps' "
     "AND position = 0"),
    ("a_grain_that_is_not_the_published_key", "data_dictionary",
     "a grain is keyed on the natural key ID_STABILITY publishes, where it does",
     "UPDATE data_dictionary SET grain_key = 'id' WHERE tbl = 'qualifying' "
     "AND position = 0"),
    # DA-53. The mark taken off a key column that holds NULL, one put on a
    # column that never does, and one that is on no column.
    ("a_key_column_holding_null_and_not_marked", "identifier_stability", KEY_MARKS,
     "UPDATE meta SET value = replace(value, 'engine_id?', 'engine_id') "
     "WHERE key = 'id_stability_keys'"),
    ("a_mark_on_a_key_column_with_no_null", "identifier_stability", KEY_MARKS,
     "UPDATE meta SET value = replace(value, 'races(year,', 'races(year?,') "
     "WHERE key = 'id_stability_keys'"),
    ("a_mark_on_no_column", "identifier_stability", KEY_MARKS,
     "UPDATE meta SET value = replace(value, 'races(year,', 'races(year,?') "
     "WHERE key = 'id_stability_keys'"),
    ("a_primary_key_with_no_value", "data_dictionary",
     "no column data_dictionary calls not nullable holds NULL",
     "UPDATE glossary SET term = NULL WHERE term = (SELECT MIN(term) FROM glossary)"),
    ("a_verified_row_on_a_reference_source", "vocabulary_definitions",
     "every 'verified' row rests on an official source",
     f"UPDATE race_entries SET confidence = 'verified' WHERE id = {entry(1)}"),
    ("a_circuit_not_of_the_type_that_names_it", "vocabulary_definitions",
     "every circuit a type's definition names is of that type",
     "UPDATE circuits SET circuit_type = 'street' WHERE id = 'yeongam'"),
    ("a_circuit_type_whose_definition_names_nothing", "vocabulary_definitions",
     "every circuit a type's definition names is of that type",
     "UPDATE circuit_types SET definition = 'A speedway.' WHERE circuit_type = 'oval'"),
    ("a_circuit_of_the_type_none_has", "vocabulary_definitions",
     "'road' is the one circuit type no circuit has, as its definition says",
     "UPDATE circuits SET circuit_type = 'road' WHERE id = 'rouen'"),
    ("a_road_circuit_of_f1dbs_called_a_street", "vocabulary_definitions",
     "F1DB's road and street circuits are of the types the definitions give them",
     "UPDATE circuits SET circuit_type = 'street' WHERE id = 'rouen'"),
    ("a_street_circuit_of_f1dbs_called_permanent", "vocabulary_definitions",
     "F1DB's road and street circuits are of the types the definitions give them",
     "UPDATE circuits SET circuit_type = 'permanent' WHERE id = 'porto'"),
    ("an_origin_for_a_fact_whose_vocabulary_is_ours", "column_origin",
     "no column the declarations do not name has an origin",
     "UPDATE column_origin SET origin = 'project', rule = 'APPARATUS' "
     "WHERE tbl = 'circuits' AND col = 'circuit_type'"),
    # DA-23. A value typed over F1DB's on a row that cites another source, and
    # one on the row F1DB's register does not reach.
    ("a_place_of_birth_f1db_does_not_give", "the_driver_register", F1DB_COLUMNS,
     "UPDATE drivers SET place_of_birth = 'Elsewhere' WHERE id = "
     "(SELECT MIN(id) FROM drivers WHERE source LIKE '%formula1.com%' "
     "AND place_of_birth IS NOT NULL)"),
    ("a_code_on_a_driver_keyed_to_nobody", "the_driver_register", F1DB_COLUMNS,
     "UPDATE drivers SET abbreviation = 'XXX' WHERE f1db_id IS NULL"),
    ("a_relation_f1db_does_not_state", "driver_relations",
     "every relation F1DB states between two drivers of the register is held, and no other",
     "INSERT INTO driver_relations (driver_id, related_driver_id, relation, source) "
     "SELECT a.id, b.id, 'SIBLING', 'x' FROM drivers a, drivers b "
     "WHERE a.f1db_id = 'alain-prost' AND b.f1db_id = 'ayrton-senna'"),
    # The son's own entry gone, as when one entry carried father and son.
    ("a_son_folded_into_his_father", "driver_relations",
     "every related driver who entered a championship race has an entry of their own",
     "UPDATE drivers SET f1db_id = NULL WHERE f1db_id = 'nelson-piquet-jr'"),
    ("a_father_and_son_the_wrong_way_round", "driver_relations",
     "every parent and grandparent was born a generation or two before",
     "UPDATE driver_relations SET relation = "
     "CASE relation WHEN 'PARENT' THEN 'CHILD' ELSE 'PARENT' END "
     "WHERE relation IN ('PARENT', 'CHILD')"),
    ("a_relation_stated_from_one_side", "driver_relations",
     "every relation is stated from both sides, or the missing side is declared",
     "DELETE FROM driver_relations WHERE driver_id = "
     "(SELECT id FROM drivers WHERE f1db_id = 'damon-hill')"),
    # Of a driver still racing, where a side merely unwritten only warns.
    ("two_sides_of_a_relation_that_contradict", "driver_relations",
     "every relation is stated from both sides, or the missing side is declared",
     "UPDATE driver_relations SET relation = 'SIBLING' WHERE driver_id = "
     "(SELECT id FROM drivers WHERE f1db_id = 'jos-verstappen')"),
    # Sauber's first season as Alfa Romeo, given to the works team: the view
    # still has one constructor a season, and the wrong one in 2019.
    ("a_renamed_team_given_a_season_of_the_other", "the_constructor_register",
     "every race entry F1DB has a result for is under a constructor "
     "v_constructor_f1db_ids gives for it, or none where it gives none",
     "UPDATE season_entrants SET constructor_id = 'alfa-romeo' "
     "WHERE f1db_constructor_id = 'alfa-romeo' AND year = 2019"),
    ("an_f1db_constructor_that_is_two_in_one_season", "the_constructor_register",
     "no season gives an F1DB constructor two constructors here, or one here two of F1DB's",
     "UPDATE season_entrants SET constructor_id = 'sauber' "
     "WHERE f1db_constructor_id = 'alfa-romeo' AND year = 1980"),
    ("a_constructor_with_no_f1db_id", "the_constructor_register",
     "every constructor has an F1DB id, or a declared reason for having none",
     "UPDATE season_entrants SET constructor_id = NULL WHERE constructor_id = 'minardi'"),
    ("a_circuit_under_two_f1db_circuits", "circuits_and_venues",
     "no circuit's outlines are from two F1DB circuits",
     "UPDATE circuit_outlines SET f1db_circuit_id = 'imola' "
     "WHERE f1db_layout_id = 'monza-1'"),
    ("a_race_day_that_does_not_exist", "calendar",
     "every ISO race date is a well-formed day",
     f"UPDATE races SET date_iso = '2019-02-30' WHERE id = {R2019_1}"),
    ("a_code_in_lower_case", "the_driver_register",
     "every three-letter code is three capital letters",
     "UPDATE drivers SET abbreviation = 'Ham' WHERE id = 'hamilton'"),
    ("two_drivers_with_one_permanent_number", "the_driver_register",
     "no two drivers hold the same permanent number",
     "UPDATE drivers SET permanent_number = 44 WHERE id = 'norris'"),
    ("a_race_time_that_is_not_a_clock", "race_times_and_gaps",
     "every race time reads as a clock, minutes and seconds in two digits to "
     "the millisecond",
     f"UPDATE race_entries SET time = '1:25:27' WHERE id = {entry(1)}"),
    ("a_paid_finisher_with_no_points", "points_below_the_paid_places",
     "no finisher inside the paid places holds NULL points",
     f"UPDATE race_entries SET points = NULL WHERE id = {entry(1)}"),
    ("a_source_id_its_source_does_not_resolve_to", "provenance_resolves",
     "every stored source_id is the entry its source resolves to",
     f"UPDATE race_entries SET source_id = 1 WHERE id = {entry(3)}"),
    ("a_disagreement_about_a_column_that_does_not_exist",
     "a_disagreement_names_the_value_it_is_about",
     "every disagreement's field is a column of its table",
     "UPDATE discrepancies SET field = 'no_such_column' "
     "WHERE id = (SELECT MIN(id) FROM discrepancies WHERE field IS NOT NULL)"),
    # AF-05. The first is F1DB's reading with no row; the second a race moved
    # to a neighbouring layout, 23 m off and inside the 0.15 km.
    ("a_layout_length_f1db_gives_that_is_not_filed", "circuits_and_venues",
     LAYOUT_CHECK,
     "UPDATE discrepancies SET derived_value = '6.94' "
     "WHERE kind = 'layout-figure' AND row_key = 'spa|modern'"),
    ("a_race_on_a_neighbouring_layout", "circuits_and_venues",
     LAYOUT_CHECK,
     "UPDATE races SET f1db_layout_id = 'monza-7' "
     "WHERE year = 1995 AND circuit_id = 'monza'"),
    ("an_f1db_turn_count_that_moved", "circuits_and_venues",
     LAYOUT_CHECK,
     "UPDATE circuit_outlines SET turns = 9 WHERE f1db_layout_id = 'spielberg-3'"),
    ("a_corrected_layout_figure_put_back", "circuits_and_venues",
     "every corrected layout figure holds its correction, with the typed one on "
     "the record",
     "UPDATE circuit_layouts SET turns = 19 "
     "WHERE circuit_id = 'spa' AND layout_key = 'old'"),
    # PD-61. A record's ranked list is read off the rows the record is, so a
    # wrong place below the first shows nowhere but here: the wrong holder, a
    # figure and a rank that agree with each other, the season it is said to
    # be of, a last place dropped, and a list that no longer opens on the record.
    ("a_ranking_that_names_the_wrong_second", "record_rankings_are_recounted",
     WINS_RANKED,
     "UPDATE record_rankings SET holder_id = 'senna', holder = (SELECT full_name FROM drivers "
     "WHERE id = 'senna') WHERE record_key = 'most-wins' AND place = 2"),
    ("a_ranking_with_the_wrong_figure", "record_rankings_are_recounted", WINS_RANKED,
     "UPDATE record_rankings SET value = '90', value_num = 90 "
     "WHERE record_key = 'most-wins' AND place = 2"),
    ("a_ranking_that_names_the_wrong_season", "record_rankings_are_recounted", WINS_RANKED,
     "UPDATE record_rankings SET note = 'of the 22 races in 2021' "
     "WHERE record_key = 'most-wins-in-a-season' AND place = 2"),
    # And the rest of what a note says, each part wrong with the others right:
    # the races there were, a run said to be going on, the years, the teams of
    # a pair, the other driver, the places moved, and a note on a list with none.
    ("a_note_with_the_wrong_race_count", "record_rankings_are_recounted", ranked("Wins"),
     "UPDATE record_rankings SET note = 'of the 99 races in 2023' "
     "WHERE record_key = 'most-wins-in-a-season' AND place = 1"),
    ("a_run_that_ended_said_to_be_ongoing", "record_rankings_are_recounted", ranked("Wins"),
     "UPDATE record_rankings SET note = note || ' (ongoing)' "
     "WHERE record_key = 'most-consecutive-wins' AND place = 1"),
    ("a_note_with_the_wrong_title_years", "record_rankings_are_recounted", ranked("Championships"),
     "UPDATE record_rankings SET note = '1950, 1951' "
     "WHERE record_key = 'most-constructors-titles' AND place = 1"),
    ("a_note_with_the_wrong_seasons", "record_rankings_are_recounted", ranked("Podiums"),
     "UPDATE record_rankings SET note = '2007-2026' "
     "WHERE record_key = 'most-seasons-with-a-podium' AND place = 1"),
    ("a_pair_at_the_wrong_team", "record_rankings_are_recounted", ranked("Entries and starts"),
     "UPDATE record_rankings SET note = 'Ferrari 1950-1951' "
     "WHERE record_key = 'most-races-as-team-mates' AND place = 1"),
    ("a_note_with_the_wrong_polesitter", "record_rankings_are_recounted", ranked("Pole positions"),
     "UPDATE record_rankings SET note = 'Ayrton Senna over Alain Prost' "
     "WHERE record_key = 'closest-pole-margin' AND place = 1"),
    ("a_note_with_the_wrong_places", "record_rankings_are_recounted", ranked("Races and circuits"),
     "UPDATE record_rankings SET note = '9th to 8th, 1957 Indianapolis 500' "
     "WHERE record_key = 'most-positions-gained-in-a-race' AND place = 1"),
    ("a_note_on_a_list_that_has_none", "record_rankings_are_recounted", ranked("Wins"),
     "UPDATE record_rankings SET note = 'of the 3 races in 1950' "
     "WHERE record_key = 'most-wins' AND place = 1"),
    ("a_ranking_cut_short", "record_rankings_are_recounted", WINS_RANKED,
     "DELETE FROM record_rankings WHERE record_key = 'most-wins' AND place = "
     "(SELECT MAX(place) FROM record_rankings WHERE record_key = 'most-wins')"),
    ("a_ranking_that_does_not_open_on_its_record", "record_rankings_are_recounted",
     "the first place of each list is the record: its figure and every holder",
     "UPDATE records SET value_num = value_num + 1 WHERE key = 'most-wins'"),
    ("a_place_that_shows_another_figure", "record_rankings_are_recounted",
     "every place shows the figure it is ranked on",
     "UPDATE record_rankings SET value = '92' WHERE record_key = 'most-wins' AND place = 2"),
    ("a_record_with_no_ranking", "record_rankings_are_recounted",
     "every record has a ranked list behind it",
     "DELETE FROM record_rankings WHERE record_key = 'longest-circuit'"),
    # CR-109. Two inputs changed after stage 31 derived the records, and a
    # stored record renamed to one the build does not derive. The first is
    # the kind #1170's review found: a birth date no record or ranked list
    # turns on, so all that is stale is the count of drivers without one, in
    # the age records' `detail`.
    ("a_birth_date_changed_after_the_records_were_derived", "records_are_current",
     "every record's holder, value and detail are what the finished database derives",
     "UPDATE drivers SET born = NULL WHERE id = 'bottas'"),
    ("a_win_total_changed_after_the_records_were_ranked", "records_are_current",
     "every place in a record's ranked list is what the finished database derives",
     "UPDATE drivers SET wins = wins - 1 WHERE id = 'hamilton'"),
    ("a_record_the_build_does_not_derive", "records_are_current",
     "the records stored are the records the finished database derives",
     "UPDATE records SET key = 'most-something-else' WHERE key = 'longest-circuit'"),
    # DA-38. A published total moved below the records' with no row; a filed
    # one whose figure moved; and one filed where the article is not below.
    ("a_published_total_below_the_records_not_filed", "the_chassis_register",
     PUBLISHED_CHECK,
     "UPDATE chassis SET published_races = 1 WHERE id = 'mclaren-mp4-4'"),
    # 15 is above either MP4/2's own wins, 12 and 6, and below the two together.
    ("a_published_win_total_below_a_familys_wins", "the_chassis_register",
     PUBLISHED_CHECK,
     "UPDATE chassis SET published_wins = 15 WHERE article = 'McLaren MP4/2'"),
    ("a_filed_published_total_whose_record_moved", "the_chassis_register",
     PUBLISHED_CHECK,
     "UPDATE discrepancies SET derived_value = '6' "
     "WHERE kind = 'published-figure' AND row_key = 'matra-ms7'"),
    ("a_published_total_filed_and_not_below", "the_chassis_register",
     PUBLISHED_CHECK,
     "UPDATE chassis SET published_poles = 6 WHERE article = 'Brabham BT26'"),
    ("a_chassis_disagreement_under_another_name",
     "external_figures_vs_the_race_records",
     "every recorded disagreement the site shows can be shown beside the fact it is about",
     "UPDATE discrepancies SET subject = 'Matra MS8' "
     "WHERE kind = 'published-figure' AND row_key = 'matra-ms7'"),
    # CR-38. A race value its row's page does not give, and nothing saying so;
    # one said to be the wrong source's; and one the row no longer holds.
    ("a_circuit_its_row_cannot_source_with_no_claim", "claims", RACE_CLAIMS,
     "DELETE FROM claims WHERE tbl = 'races' AND field = 'circuit_id' "
     "AND row_key = '2025|1'"),
    ("a_sprint_with_no_claim", "claims", RACE_CLAIMS,
     "DELETE FROM claims WHERE tbl = 'races' AND field = 'sprint' "
     "AND row_key = '2024|5'"),
    ("a_race_claim_nothing_calls_for", "claims", RACE_CLAIMS,
     "INSERT INTO claims (tbl, row_key, field, value_given, source, source_id) "
     "SELECT 'races', '2019|1', 'circuit_id', circuit_id, "
     "'https://github.com/f1db/f1db', 10 FROM races WHERE year = 2019 AND round = 1"),
    ("a_weekend_no_calendar_gives", "claims", RACE_CLAIMS,
     "UPDATE races SET date_from = '2019-03-15', date_to = '2019-03-17' "
     "WHERE year = 2019 AND round = 1"),
    ("a_race_claim_citing_the_rows_own_page", "claims",
     "every races.circuit_id claim is the row's value, from a source the row "
     "does not cite",
     "UPDATE claims SET source = (SELECT source FROM races WHERE year = 2025 "
     "AND round = 1) WHERE tbl = 'races' AND field = 'circuit_id' "
     "AND row_key = '2025|1'"),
    ("a_race_claim_the_row_does_not_hold", "claims",
     "every races.circuit_id claim is the row's value, from a source the row "
     "does not cite",
     "UPDATE races SET circuit_id = 'monza' WHERE year = 2025 AND round = 1"),
    ("a_race_claim_citing_another_seasons_page", "provenance_resolves",
     "every formula1.com season page is cited by its own season's rows",
     "UPDATE claims SET source = 'https://www.formula1.com/en/racing/2026' "
     "WHERE tbl = 'races' AND field = 'circuit_id' AND row_key = '2025|1'"),
    # PM-55. A credit the entry's own source does not give, with nothing saying
    # so; one laid at another source's door; one on a driver the row's own
    # source credits; and a flag no harvest file gives that driver, which has
    # no claim to be wrong.
    ("a_pole_its_row_cannot_source_with_no_claim", "claims", CREDIT_CLAIMS,
     "DELETE FROM claims WHERE tbl = 'race_entries' AND field = 'pole' "
     f"AND row_key = {R2019_1} || '|hamilton'"),
    ("a_shared_fastest_lap_citing_the_season_article", "claims", CREDIT_CLAIMS,
     "UPDATE claims SET source = "
     "'https://en.wikipedia.org/wiki/1960_Formula_One_season' "
     "WHERE tbl = 'race_entries' AND field = 'fastest_lap' AND source = "
     "'https://en.wikipedia.org/wiki/1960_Belgian_Grand_Prix'"),
    ("a_fastest_lap_claim_nothing_calls_for", "claims", CREDIT_CLAIMS,
     "INSERT INTO claims (tbl, row_key, field, value_given, source, source_id) "
     f"SELECT 'race_entries', {R2019_1} || '|bottas', 'fastest_lap', '1', "
     "'https://github.com/f1db/f1db', 10"),
    ("a_pole_no_source_gives", "claims", CREDIT_CLAIMS,
     f"UPDATE race_entries SET pole = 1 WHERE id = {entry(3)}"),
    ("a_credit_claimed_on_a_row_that_has_none", "claims",
     "every race_entries.pole claim is the row's value, from a source the row "
     "does not cite",
     f"UPDATE race_entries SET pole = 0 WHERE race_id = {R2019_1} AND pole = 1"),
    # The rebuild writes a race's circuit from F1DB whatever its row cites,
    # and the sprint flag only on a row citing Wikipedia, so on a 2025 round
    # the artefact would carry the article's flag as stored.
    ("a_wikipedia_value_the_facts_artefact_does_not_replace", "facts_artefact",
     "the facts artefact holds NULL, or F1DB's own value, wherever a claim "
     "cites a share-alike source",
     "UPDATE claims SET source_id = 8, source = "
     "'https://en.wikipedia.org/wiki/2025_Formula_One_World_Championship' "
     "WHERE tbl = 'races' AND field = 'sprint' AND row_key = '2025|2'"),
]


def failed_checks(output):
    """The names verify.py lists under `N CHECK(S) FAILED:`, one per line."""
    lines = output.splitlines()
    for i, line in enumerate(lines):
        if line.endswith("CHECK(S) FAILED:"):
            return [ln.strip()[2:] for ln in lines[i + 1:] if ln.startswith("   - ")]
    return []


def copy_database(into):
    """f1.db and f1-geometry.db beside it, as verify.py expects to find them."""
    db = os.path.join(into, "f1.db")
    shutil.copyfile(SOURCE_DB, db)
    if os.path.exists(SOURCE_GEO):
        shutil.copyfile(SOURCE_GEO, os.path.join(into, "f1-geometry.db"))
    return db


def run_section(db, section):
    env = {k: v for k, v in os.environ.items() if k != "F1_LOCAL_TIMING"}
    proc = subprocess.run(
        [sys.executable, VERIFY, "--db", db, "--only", section, "--quiet"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=300, check=False)
    return proc.returncode, proc.stdout + proc.stderr


class TheChecksFire(unittest.TestCase):
    clean = {}

    @classmethod
    def setUpClass(cls):
        # Every section once against the untouched copy: a check that already
        # failed there proves nothing by failing after a mutation.
        tmp = tempfile.mkdtemp(prefix="lapledger-checks-")
        try:
            db = copy_database(tmp)
            for section in sorted({m[1] for m in MUTATIONS}):
                cls.clean[section] = run_section(db, section)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_every_section_named_here_is_one_verify_has(self):
        proc = subprocess.run([sys.executable, VERIFY, "--list"], cwd=ROOT,
                              capture_output=True, text=True, timeout=60, check=True)
        listed = {line.split()[0] for line in proc.stdout.splitlines() if line.strip()}
        self.assertEqual(sorted({m[1] for m in MUTATIONS} - listed), [])

    def test_the_clean_copy_passes_every_section_named_here(self):
        for section, (code, out) in self.clean.items():
            with self.subTest(section=section):
                self.assertEqual(code, 0, out[-2000:])

    def assert_refused(self, section, name, sql):
        code, out = self.clean[section]
        self.assertEqual(code, 0, f"{section} fails on the clean copy:\n{out[-2000:]}")
        tmp = tempfile.mkdtemp(prefix="lapledger-checks-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        db = copy_database(tmp)
        con = sqlite3.connect(db)
        con.execute("PRAGMA foreign_keys=OFF")
        changed = con.execute(sql).rowcount
        con.commit()
        con.close()
        # A mutation that matched no row tests nothing; say so rather than
        # report the check as unbroken.
        self.assertGreater(changed, 0, f"the mutation changed no row: {sql}")
        code, out = run_section(db, section)
        self.assertEqual(code, 1, out[-2000:])
        self.assertIn(name, failed_checks(out), out[-2000:])


    def test_a_view_that_falls_back_to_the_current_figure_is_refused(self):
        """CR-119: a view cannot be UPDATEd, so it is made again as it was."""
        section = "circuits_and_venues"
        self.assertEqual(self.clean[section][0], 0)
        tmp = tempfile.mkdtemp(prefix="lapledger-checks-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        db = copy_database(tmp)
        con = sqlite3.connect(db)
        sql = con.execute("SELECT sql FROM sqlite_master "
                          "WHERE name = 'v_race_venues'").fetchone()[0]
        now = "CASE WHEN l.id IS NOT NULL THEN l.turns ELSE c.turns END"
        self.assertEqual(sql.count(now), 1)
        con.execute("DROP VIEW v_race_venues")
        con.execute(sql.replace(now, "COALESCE(l.turns, c.turns)"))
        con.commit()
        con.close()
        code, out = run_section(db, section)
        self.assertEqual(code, 1, out[-2000:])
        self.assertIn("every figure v_race_venues gives as raced is the layout's own, and "
                      "blank where the layout holds none", failed_checks(out), out[-2000:])


def _make(section, name, sql):
    def test(self):
        self.assert_refused(section, name, sql)
    test.__doc__ = f"{section}: {name}"
    return test


for _test, _section, _name, _sql in MUTATIONS:
    setattr(TheChecksFire, f"test_{_test}_is_refused", _make(_section, _name, _sql))


if __name__ == "__main__":
    unittest.main()
