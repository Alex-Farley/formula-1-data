# -*- coding: utf-8 -*-
"""
How tools/wikispec_fetch.py reads an infobox's single `track` field and its
list templates, tested directly (PM-68), its footnotes (CR-76), which
`Category` it admits (PM-75), which `power` it drops (AF-67), which chassis a
regulation limit is taken from (DA-47), which career figures a page states
(DA-38), the names its parameters go by (DA-59), and when the entrants stand
in for a constructor the page does not name (PM-81).

WHY THIS FILE EXISTS
    The parse runs only against the live API, and the committed harvest shows
    what it read, not what it would read from a form no page uses yet. Before
    PM-68 the front was copied into the rear on every chassis and a list
    template kept only its last item; the car-vs-chassis comparison catches
    that coming back on curated cars alone. The forms below are the ones the
    articles use, plus the both-ends label in each position.

    python3 -m unittest discover -s tests
"""
import contextlib
import io
import os
import sys
import tempfile
import unicodedata
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "tools"))

import wikispec_fetch as WS  # noqa: E402
from data import harvest as HV  # noqa: E402


class TrackEnds(unittest.TestCase):

    def ends(self, raw, front, rear):
        self.assertEqual(WS.track_ends(raw), (front, rear), raw)

    def test_labels_before_the_figures(self):
        self.ends("Front: 1,702 mm<br>Rear: 1,600 mm", 1702, 1600)
        self.ends("F: 1,702 mm R: 1,600 mm", 1702, 1600)
        self.ends("Back: 1,400 mm<br>Front: 1,500 mm", 1500, 1400)

    def test_labels_after_the_figures(self):
        self.ends("1,540 mm (Front)<br>1,520 mm (Rear)", 1540, 1520)
        self.ends("1,450 mm/1,420 mm front/rear", 1450, 1420)

    def test_a_label_naming_both_ends_gives_both_wherever_it_stands(self):
        self.ends("1,320 mm front and rear", 1320, 1320)
        self.ends("Front and rear: 1,320 mm", 1320, 1320)
        self.ends("Front/rear: 1,320 mm", 1320, 1320)

    def test_a_front_rear_label_over_two_figures_is_a_pair_not_both(self):
        self.ends("Front/rear: 1,450 mm / 1,420 mm", 1450, 1420)
        self.ends("Front/rear: 1,450/1,420 mm", 1450, 1420)
        self.ends("Front / rear: 1,450 mm, 1,420 mm", 1450, 1420)
        self.ends("Front/rear (1.5 L): 1,450/1,420 mm", 1450, 1420)
        self.ends("Track (1950): Front/rear: 1,450/1,420 mm", 1450, 1420)

    def test_a_figure_first_pair_needs_its_unit_only_once(self):
        self.ends("1,450/1,420 mm front/rear", 1450, 1420)

    def test_a_front_rear_label_over_variants_is_both_from_the_first(self):
        self.ends("Front/rear: 1,450 mm (1977), 1,480 mm (1978)", 1450, 1450)

    def test_a_front_rear_label_after_a_figure_is_not_read_as_a_later_pair(self):
        self.ends("1,450 mm front/rear; 1,380 mm / 1,350 mm", 1450, 1450)
        self.ends("1,450 mm (front/rear), 1,480 mm, 1,500 mm", 1450, 1450)

    def test_an_unlabelled_figure_is_the_front_and_the_rear_stays_empty(self):
        self.ends("1,500 mm", 1500, None)

    def test_a_figure_per_variant_takes_the_first(self):
        self.ends("Front: 1,600 mm (78), 1,650 mm (79)<br>Rear: 1,550 mm",
                  1600, 1550)

    def test_a_list_template_around_the_ends(self):
        self.ends("{{ubl|Front: 1,702 mm|Rear: 1,600 mm}}", 1702, 1600)

    def test_a_word_between_the_label_and_a_pair(self):
        self.ends("Front/rear track: 1,450/1,420 mm", 1450, 1420)
        self.ends("Front/rear track (1977): 1,450 mm / 1,420 mm", 1450, 1420)

    def test_a_pair_in_a_form_not_known_is_refused_not_both(self):
        for raw in ("Front/rear axle: 1,450/1,420 mm",
                    "Front and rear track: 1,450/1,420 mm",
                    "Front/rear: 1,450 mm (57.1 in) / 1,420 mm (55.9 in)",
                    "1,450 mm (57.1 in)/1,420 mm (55.9 in) front/rear"):
            self.ends(raw, None, None)

    def test_a_season_is_not_the_first_of_a_pair(self):
        self.ends("1950/1,420 mm front/rear", None, None)
        self.ends("Front/rear: 1950/1,420 mm", None, None)
        # its own unit, or a comma, says it is a figure
        self.ends("1950 mm/1,920 mm front/rear", 1950, 1920)
        self.ends("1,950/1,920 mm front/rear", 1950, 1920)

    def test_an_end_no_track_could_be_refuses_the_field(self):
        self.ends("Front/rear: 950/920 mm", None, None)
        self.ends("950 mm/920 mm front/rear", None, None)
        self.ends("Front: 1,450 mm; Rear: 142 mm", None, None)
        self.ends("Front: 2,743 mm", None, None)
        self.ends("Front: 1,000 mm; Rear: 2,200 mm", 1000, 2200)

    def test_no_figure(self):
        self.ends("", None, None)
        self.ends("see text", None, None)


class ListTemplates(unittest.TestCase):

    def reads(self, raw, text):
        self.assertEqual(WS.strip(raw), text, raw)

    def test_every_item_not_the_last(self):
        self.reads("{{ubl|[[Adrian Newey]] (CTO)|[[Pierre Waché|Pierre Wache]]"
                   "|Toyoharu Tanabe}}",
                   "Adrian Newey (CTO); Pierre Wache; Toyoharu Tanabe")

    def test_plainlist_carries_its_items_as_bullets(self):
        self.reads("{{plainlist|\n* [[Adrian Newey]]\n* Rob Marshall\n}}",
                   "Adrian Newey; Rob Marshall")

    def test_named_parameters_are_not_items(self):
        self.reads("{{ubl|class=x|A|B}}", "A; B")
        self.reads("{{collapsible list|title=Drivers|A|B}}", "A; B")

    def test_ill_renders_its_english_name_inside_a_list(self):
        self.reads("{{ill|Jean Dupont|fr|Jean Dupont (ingénieur)}}", "Jean Dupont")
        self.reads("{{ubl|{{ill|Hans Mezger|de}}|Other}}", "Hans Mezger; Other")


class RenderedTemplates(unittest.TestCase):
    """{{nowrap}} and {{small}} render the text they hold (DA-48)."""

    def reads(self, raw, text):
        self.assertEqual(WS.strip(raw), text, raw)

    def test_the_content_is_kept(self):
        self.reads("{{nowrap|1,500 mm}}", "1,500 mm")
        self.reads("{{Nowrap|1=n = 3}}", "n = 3")
        self.reads("Cosworth {{small|(1977)}}", "Cosworth (1977)")

    def test_what_stands_inside_is_read_too(self):
        self.reads("{{nowrap|{{convert|550|kg|lb}}}}", "550 kg")
        self.reads("{{nowrap|{{flagicon|UK}} [[Derek Gardner (designer)|"
                   "Derek Gardner]]}}", "Derek Gardner")
        self.reads("{{ubl|{{nowrap|[[A|B]]}}|{{small|C}}}}", "B; C")

    def test_a_role_on_its_own_line_stays_with_its_name(self):
        # the Lotus 49's designers, as the article writes them
        raw = ("[[Colin Chapman]]<br>{{small|(Technical director)}}<br>"
               "[[Maurice Philippe]]<br>{{small|(Chief designer)}}")
        self.assertEqual(WS.role_with_name(WS.strip(raw)),
                         "Colin Chapman (Technical director); "
                         "Maurice Philippe (Chief designer)")
        self.assertEqual(WS.role_with_name("A; B (chassis)"), "A; B (chassis)")
        self.assertIsNone(WS.role_with_name(None))

    def test_what_renders_nothing_is_still_dropped(self):
        self.reads("{{nowrap begin}}A{{nowrap end}} {{flagicon|UK}}{{cn}}", "A")


class OneSeparator(unittest.TestCase):
    """A list reads the same whether the page used <br> or a template
    (CD-60)."""

    def reads(self, raw, text):
        self.assertEqual(WS.strip(raw), text, raw)

    def test_the_space_around_a_break_goes_with_it(self):
        # "<br/ >" is how the Ferrari SF90's page writes it (DA-48)
        for br in ("<br>", " <br>", "<br /> ", " <br/>\n", " <BR> ", "<br/ >"):
            self.reads(f"[[Adrian Newey]]{br}Rob Marshall",
                       "Adrian Newey; Rob Marshall")

    def test_a_mark_the_page_put_beside_the_break_is_not_a_second_one(self):
        self.reads("John Barnard;<br>Ross Brawn", "John Barnard; Ross Brawn")
        self.reads("Pirelli P Zero (dry),<br>Pirelli Cinturato (wet)",
                   "Pirelli P Zero (dry); Pirelli Cinturato (wet)")
        self.reads("Colin Chapman <br><br> Maurice Philippe",
                   "Colin Chapman; Maurice Philippe")

    def test_a_comma_inside_an_item_stays(self):
        self.reads("Wishbones, springs<br>Rockers, dampers",
                   "Wishbones, springs; Rockers, dampers")

    def test_an_entity_keeps_its_semicolon(self):
        self.reads("750&nbsp;hp @ 15,300&nbsp;rpm <br>850&#160;hp",
                   "750&nbsp;hp @ 15,300&nbsp;rpm; 850&#160;hp")
        self.reads("Rd. 1&ndash;2<br>Rd. 3&ndash;17",
                   "Rd. 1&ndash;2; Rd. 3&ndash;17")

    def test_a_space_written_as_an_entity_goes_with_the_break(self):
        self.reads("Avon&nbsp;<br>Dunlop", "Avon; Dunlop")
        self.reads("Avon<br>&#160;Dunlop", "Avon; Dunlop")

    def test_an_ampersand_in_an_item_is_not_an_entity(self):
        self.reads("John Davis, R&D;<br>Colin Chapman",
                   "John Davis, R&D; Colin Chapman")


class Footnotes(unittest.TestCase):
    """A footnote is not the value, and a link inside a template is not one
    of its parameters (CR-76)."""

    def reads(self, raw, text):
        self.assertEqual(WS.strip(raw), text, raw)

    def test_a_footnote_holding_a_template_is_dropped(self):
        # The Aston Martin AMR22's fuel, as the article writes it.
        self.reads("[[Petronas]] [[E10 fuel|E10]]{{refn|name=2022 oils|"
                   "group=note|Despite with [[Saudi Aramco|Aramco]] branding, "
                   "the car uses [[Petronas]] fuel before supplied by Aramco "
                   "from {{F1|2023}}}}", "Petronas E10")
        self.reads("Shell{{efn|Supplied from {{F1|1996}}}}", "Shell")

    def test_a_piped_link_in_the_last_parameter_is_not_split(self):
        self.reads("{{abbr|X|[[Saudi Aramco|Aramco]] fuel}}", "Aramco fuel")


class DistinctItems(unittest.TestCase):
    """A designer named once per role is written out once (PM-75)."""

    def test_a_repeated_name_is_kept_once_at_its_first_place(self):
        self.assertEqual(
            WS.distinct_items("Bob Bell ; Loïc Bigois ; David Jeffrey ; David Jeffrey"),
            "Bob Bell ; Loïc Bigois ; David Jeffrey")
        self.assertEqual(WS.distinct_items("A; B; a ; C; B"), "A; B; C")

    def test_distinct_items_are_left_as_the_page_had_them(self):
        self.assertEqual(WS.distinct_items("A (TD); A (CD); B"), "A (TD); A (CD); B")
        self.assertEqual(WS.distinct_items("Ross Brawn; John Owen"),
                         "Ross Brawn; John Owen")
        self.assertIsNone(WS.distinct_items(None))


class NumberlessPower(unittest.TestCase):
    """A power note with no ASCII digit is cleared and logged (AF-67)."""

    def after(self, note):
        row, log = {"power_note": note, "power_bhp": None}, []
        WS.drop_numberless_power(row, "mclaren-m29", "McLaren M29", log)
        return row["power_note"], log

    def test_a_note_naming_no_number_is_dropped_and_logged(self):
        for note in ("NNN hp", "See Table", "\u00b2 hp", "NNN&#160;hp"):
            self.assertEqual(self.after(note), (None, [
                f"mclaren-m29|power_note dropped|McLaren M29: '{note}' "
                "names no number"]), note)

    def test_a_note_with_a_figure_is_kept_and_not_logged(self):
        for note in ("625 bhp @ 12,500 rpm", "over 900 hp", "625&#160;bhp"):
            self.assertEqual(self.after(note), (note, []), note)

    def test_an_absent_note_is_not_logged(self):
        self.assertEqual(self.after(None), (None, []))

    def test_a_harvest_writes_the_drop_to_both_files(self):
        page = ("{{Racing car\n| Constructor = [[McLaren]]\n"
                "| Category = [[Formula One]]\n| Fuel = Texaco\n"
                "| Power = See Table\n}}")
        inputs = {
            "chassis.txt": "mclaren-m29|mclaren|M29|McLaren M29\n",
            "f1db_constructors.txt":
                "mclaren|McLaren|McLaren Racing|united-kingdom\n",
            "entrants.txt": "# year|chassis_ids\n1979|mclaren-m29\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in inputs.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                    f.write(text)
            with mock.patch.object(WS, "HARVEST", tmp), \
                    mock.patch.object(WS, "fetch", lambda title: page), \
                    mock.patch.object(WS, "search", lambda term: []), \
                    mock.patch.object(WS, "limits", dict), \
                    mock.patch.object(sys, "argv", ["wikispec_fetch.py"]), \
                    contextlib.redirect_stdout(io.StringIO()):
                WS.main()
            _cols, rows = self.read(tmp, "car_specs.txt")
            with open(os.path.join(tmp, "car_specs.log"),
                      encoding="utf-8") as f:
                log = f.read()
        self.assertEqual([(r["article"], r["fuel"], r["power_note"])
                          for r in rows], [("McLaren M29", "Texaco", "")])
        self.assertIn("mclaren-m29|power_note dropped|McLaren M29: "
                      "'See Table' names no number\n", log)

    def read(self, folder, name):
        with mock.patch.object(WS, "HARVEST", folder):
            return WS.read_pipe_named(name)


class LimitPerChassis(unittest.TestCase):
    """A regulation limit is taken from the chassis it bound, not from every
    chassis that shares the article (DA-47)."""

    LIMITS = {1971: {"minimum_weight_kg": 530.0},
              1972: {"minimum_weight_kg": 550.0},
              1973: {"minimum_weight_kg": 575.0}}
    CHASSIS = {"brm-p160b": ("P160B", 1972), "brm-p160c": ("P160C", 1972),
               "brm-p160": ("P160", 1971)}

    def harvest(self, order, weight="550 kg; 573 kg (P160E)"):
        page = ("{{Racing car\n| Constructor = [[British Racing Motors|BRM]]\n"
                "| Category = [[Formula One]]\n| Debut = 1971\n"
                f"| Weight = {weight}\n}}}}")
        inputs = {
            "chassis.txt": "".join(
                f"{c}|brm|{self.CHASSIS[c][0]}|BRM {self.CHASSIS[c][0]}\n"
                for c in order),
            "f1db_constructors.txt":
                "brm|BRM|British Racing Motors|united-kingdom\n",
            "entrants.txt": "# year|chassis_ids\n" + "".join(
                f"{self.CHASSIS[c][1]}|{c}\n" for c in order),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in inputs.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                    f.write(text)
            with mock.patch.object(WS, "HARVEST", tmp), \
                    mock.patch.object(
                        WS, "resolve", lambda t: ("BRM P160", page)), \
                    mock.patch.object(WS, "search", lambda term: []), \
                    mock.patch.object(WS, "limits", lambda: self.LIMITS), \
                    mock.patch.object(sys, "argv", ["wikispec_fetch.py"]), \
                    contextlib.redirect_stdout(io.StringIO()):
                WS.main()
                _cols, rows = WS.read_pipe_named("car_specs.txt")
            with open(os.path.join(tmp, "car_specs.log"),
                      encoding="utf-8") as f:
                dropped = [line.split("|")[0] for line in f
                           if "weight_kg dropped" in line]
        self.assertEqual(len(rows), 1)
        return rows[0]["weight_kg"], sorted(dropped)

    def test_the_row_keeps_a_figure_one_chassis_can_hold(self):
        # whichever chassis the register lists first
        for order in (["brm-p160b", "brm-p160c", "brm-p160"],
                      ["brm-p160", "brm-p160b", "brm-p160c"],
                      ["brm-p160b", "brm-p160", "brm-p160c"]):
            self.assertEqual(self.harvest(order),
                             ("550", ["brm-p160b", "brm-p160c"]), order)

    def test_a_figure_every_chassis_was_bound_to_is_not_kept(self):
        self.assertEqual(self.harvest(["brm-p160b", "brm-p160c"]),
                         ("", ["brm-p160b", "brm-p160c"]))

    def test_a_figure_that_is_no_limit_is_kept(self):
        self.assertEqual(self.harvest(["brm-p160b", "brm-p160"], "565 kg"),
                         ("565", []))

    def test_a_track_at_the_maximum_width_is_dropped_end_by_end(self):
        # the McLaren MCL33's 2,000 mm is the width of the whole car (DA-60)
        reg = {2018: {"maximum_width_mm": 2000.0}}
        for year, front, rear, kept in (
                (2018, 2000.0, 2000.0, (None, None)),
                (2018, 1650.0, 2000.0, (1650.0, None)),
                (2018, 2000.0, 1600.0, (None, 1600.0)),
                (2016, 2000.0, 2000.0, (2000.0, 2000.0))):
            row = {"first_year": year, "last_year": year, "weight_kg": None,
                   "wheelbase_mm": 3580.0, "track_front_mm": front,
                   "track_rear_mm": rear}
            log = []
            WS.drop_limits(row, "mclaren-mcl33", "McLaren MCL33", reg, log)
            self.assertEqual((row["track_front_mm"], row["track_rear_mm"]),
                             kept, (year, front, rear))
            self.assertEqual(row["wheelbase_mm"], 3580.0)
            self.assertEqual(len(log), kept.count(None))


class OnePageOneRow(unittest.TestCase):
    """An article is one row however its title is spelt (PM-58)."""

    def test_the_spellings_of_one_page(self):
        for t in ("Toro_Rosso_STR2", " Toro  Rosso_ STR2", "toro Rosso STR2"):
            self.assertEqual(HV.page_title(t), "Toro Rosso STR2", t)
        self.assertEqual(HV.page_title("Alfa Romeo 158/159 Alfetta"),
                         "Alfa Romeo 158/159 Alfetta")

    def test_a_redirect_is_returned_in_the_one_spelling(self):
        pages = {"Toro Rosso STR2B": "#REDIRECT [[Toro_Rosso_STR2]]",
                 "Toro Rosso STR2": "the page"}
        with mock.patch.object(WS, "fetch", pages.get):
            self.assertEqual(WS.resolve("Toro Rosso STR2B"),
                             ("Toro Rosso STR2", "the page"))
            self.assertEqual(WS.resolve("Toro_Rosso_STR2"),
                             ("Toro Rosso STR2", "the page"))

    def load(self, *articles):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "car_specs.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("# article|chassis_ids\n")
                for n, a in enumerate(articles):
                    f.write(f"{a}|chassis-{n}\n")
            with mock.patch.object(HV, "SPECS_FILE", path):
                return HV.load_car_specs()

    def test_the_build_refuses_one_page_on_two_rows(self):
        for pair in (("Toro Rosso STR2", "Toro_Rosso_STR2"),
                     ("Toro Rosso STR2", "Toro Rosso STR2")):
            with self.assertRaisesRegex(SystemExit, "are one article"):
                self.load(*pair)

    def test_the_build_refuses_a_second_spelling_on_its_own(self):
        with self.assertRaisesRegex(SystemExit, "as 'Toro Rosso STR2'"):
            self.load("Toro_Rosso_STR2")

    def test_two_pages_are_two_rows(self):
        self.assertEqual(len(self.load("Toro Rosso STR2", "Toro Rosso STR3")), 2)


class OneDesignerSpelling(unittest.TestCase):
    """A designer the articles spell two ways is held one way (CR-83)."""

    SPELLINGS = {"Loic Bigois": ("Loïc Bigois", "his own article")}

    def held(self, *designers):
        rows = [{"article": str(n), "designers": d}
                for n, d in enumerate(designers)]
        return [r["designers"]
                for r in HV.one_designer_spelling(rows, self.SPELLINGS)]

    def test_the_name_is_corrected_and_the_rest_left(self):
        self.assertEqual(
            self.held("Kazuo Sakurahara; Loic Bigois (Head of Aerodynamics)",
                      "Loïc Bigois", "Loic Bigoisson; Loic Bigois-Roux", None),
            ["Kazuo Sakurahara; Loïc Bigois (Head of Aerodynamics)",
             "Loïc Bigois", "Loic Bigoisson; Loic Bigois-Roux", None])

    def test_a_spelling_no_article_uses_stops_the_build(self):
        with self.assertRaisesRegex(SystemExit, "no car article names Loic"):
            self.held("Loïc Bigois", None)

    def test_each_declared_spelling_differs_by_an_accent_or_a_hyphen(self):
        def bare(name):
            return "".join(ch for ch in unicodedata.normalize("NFKD", name).casefold()
                           if ch.isalnum())
        for wrong, (right, _why) in HV.DESIGNER_SPELLINGS.items():
            self.assertNotEqual(wrong, right)
            self.assertEqual(bare(wrong), bare(right))


class CareerFigures(unittest.TestCase):
    """A count the page works out as it renders is not one its wikitext
    states (DA-38)."""

    def test_a_typed_figure_is_read(self):
        for raw, want in (("22", 22), (" 0", 0), ("40 (39 starts)", 40),
                          ("{{nowrap|16}}", 16), ("<b>5</b><ref>x</ref>", 5),
                          ("0<!-- {{F1cstat|ALP|poles}} -->", 0),
                          ("22<ref>{{F1stat|HAM|wins}}</ref>", 22)):
            self.assertEqual(WS.career(raw), want, raw)

    def test_a_computed_figure_is_not_established(self):
        for raw in ("{{sum|{{F1cstat|ALP|poles}}|0}}", "{{F1stat|HAM|wins}}",
                    "{{Sum|1|0}}", "{{#expr:3+4}}",
                    # read as its last parameter, 4039
                    "40{{#tag:ref|39 starts}}", "", None, "TBD"):
            self.assertIsNone(WS.career(raw), raw)


class ParameterNames(unittest.TestCase):
    """The template renamed its parameters with underscores; both spellings
    are the same field (DA-59)."""

    # Parameters as Template:Infobox racing car now spells them, and the
    # column each fills, with a value that column reads.
    RENAMED = {
        "engine_name": ("engine_name", "Cosworth DFV"),
        "engine_position": ("engine_position", "mid-engine"),
        "gearbox_name": ("gearbox", "Hewland FG 400"),
        "front_suspension": ("susp_front", "Double wishbone"),
        "rear_suspension": ("susp_rear", "Twin link"),
        "fastest_laps": ("fastest_laps", "7"),
        "drivers_championships": ("drivers_titles", "2"),
        "constructors_championships": ("constructors_titles", "3"),
    }

    def box(self, *lines):
        return WS.parse_infobox("{{Infobox racing car\n"
                                + "".join(f"| {k} = {v}\n" for k, v in lines)
                                + "}}")

    def test_each_name_is_read_in_either_spelling(self):
        keys = {c: k for c, k in WS.TEXT_FIELDS + WS.CAREER_FIELDS}
        for name, (column, value) in self.RENAMED.items():
            for spelt in (name, name.replace("_", " ")):
                self.assertEqual(
                    WS.first(self.box((spelt, value)), keys[column]),
                    value, spelt)

    def test_every_key_looked_for_is_one_the_parse_can_give(self):
        fields = [k for _c, k in WS.TEXT_FIELDS + WS.CAREER_FIELDS]
        fields += [k for _c, k, _u in WS.NUM_FIELDS]
        for key in (k for keys in fields for k in keys):
            self.assertIn(key, self.box((key, "x")), key)

    def test_an_empty_spelling_does_not_hide_a_filled_one(self):
        for pair in ((("engine_name", "DFV"), ("engine name", "")),
                     (("engine name", ""), ("engine_name", "DFV"))):
            self.assertEqual(self.box(*pair), {"engine name": "DFV"})

    def test_the_kind_of_transmission_is_not_read_as_the_gearbox(self):
        # "Type" until the rename, and never read then either
        box = self.box(("gearbox_name", ""), ("transmission_type", "manual"))
        self.assertIsNone(WS.first(box, dict(WS.TEXT_FIELDS)["gearbox"]))


class EntrantsForConstructor(unittest.TestCase):
    """Check 1 reads `entrants` only where the page names no constructor, and
    only when every article linked is the constructor's own (PM-81)."""

    MCLAREN = ("McLaren", "McLaren Racing")

    def test_every_link_must_be_exactly_the_constructor(self):
        for raw, want in (
                ("[[McLaren|McLaren Mastercard F1 Team]]", ["McLaren"]),
                ("{{ubl|[[McLaren]]|[[McLaren#Racing|Works]]}}",
                 ["McLaren", "McLaren"]),
                # a footnote or a comment is not the field's value
                ("[[McLaren]]<ref>[[Autosport]]</ref><!-- [[Lola]] -->",
                 ["McLaren"]),
                # the MP4-26 and MP4-27, as they read on 2026-12-30
                ("[[Vodafone]] [[McLaren]] [[Mercedes-Benz "
                 "HighPerformanceEngines|Mercedes]]", None),
                ("[[Vodafone McLaren Mercedes]]", None),
                # a customer's entry beside the works one
                ("[[McLaren]]<br>[[BS Fabrications]]", None),
                ("[[McLaren]]<br>{{ill|BS Fabrications|de}}", None),
                ("[[McLaren]]<br>{{Interlanguage_link|BS Fabrications|de}}",
                 None),
                # a template nobody has listed may link anywhere
                ("[[McLaren]]<br>{{Illm|BS Fabrications|de}}", None),
                ("{{nowrap|[[McLaren]] {{Illm|BS Fabrications|de}}}}", None),
                # the flag links to the country's article
                ("{{flagicon|GBR}} [[McLaren]]", None),
                ("{{ Unbulleted_list |{{small|[[McLaren]]}}}}", ["McLaren"]),
                # the title contains the name and is not the name
                ("[[McLaren in Formula One|McLaren]]", None),
                # the text shown is not evidence, nor is a field with no link
                ("[[Mastercard|McLaren]]", None),
                ("McLaren", None), ("", None), (None, None)):
            self.assertEqual(
                WS.entrants_name_constructor(raw, self.MCLAREN), want, raw)

    def test_a_name_that_normalises_to_nothing_matches_nothing(self):
        self.assertIsNone(WS.entrants_name_constructor("[[Racing Team]]",
                                                       ("Racing", "")))

    def harvest(self, *lines):
        page = ("{{Racing car\n| category = [[Formula One]]\n"
                + "".join(f"| {line}\n" for line in lines) + "}}")
        inputs = {
            "chassis.txt": "mclaren-mcl40|mclaren|MCL40|McLaren MCL40\n",
            "f1db_constructors.txt":
                "mclaren|McLaren|McLaren Racing|united-kingdom\n",
            "entrants.txt": "# year|chassis_ids\n2026|mclaren-mcl40\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in inputs.items():
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                    f.write(text)
            with mock.patch.object(WS, "HARVEST", tmp), \
                    mock.patch.object(WS, "fetch", lambda title: page), \
                    mock.patch.object(WS, "search", lambda term: []), \
                    mock.patch.object(WS, "limits", dict), \
                    mock.patch.object(sys, "argv", ["wikispec_fetch.py"]), \
                    contextlib.redirect_stdout(io.StringIO()):
                WS.main()
                _cols, rows = WS.read_pipe_named("car_specs.txt")
            with open(os.path.join(tmp, "car_specs.log"),
                      encoding="utf-8") as f:
                log = [line.rstrip("\n") for line in f if line[0] != "#"]
        return [r["article"] for r in rows], log

    WORKS = "entrants = [[McLaren|McLaren Mastercard F1 Team]]"

    def test_a_page_accepted_by_its_entrants_is_logged(self):
        used = ["mclaren-mcl40|constructor read from entrants|McLaren MCL40: "
                "links to McLaren"]
        for constructor in ((), ("constructor = ",),
                            ("constructor = <!-- TBC -->",)):
            self.assertEqual(self.harvest(*constructor, self.WORKS),
                             (["McLaren MCL40"], used), constructor)

    def test_a_constructor_the_page_names_is_the_one_read(self):
        self.assertEqual(self.harvest("constructor = [[McLaren]]", self.WORKS),
                         (["McLaren MCL40"], []))
        rows, log = self.harvest("constructor = [[Lola Cars|Lola]]", self.WORKS)
        self.assertEqual(rows, [])
        self.assertIn("|constructor disagrees|", log[0])
        # a constructor norm_team() reduces to nothing is still one named
        self.assertEqual(
            self.harvest("constructor = Racing Team", self.WORKS),
            ([], ["mclaren-mcl40|infobox names no constructor|McLaren MCL40"]))

    def test_an_entrant_who_is_not_the_constructor_is_refused(self):
        self.assertEqual(
            self.harvest("entrants = [[BS Fabrications]]"),
            ([], ["mclaren-mcl40|infobox names no constructor|McLaren MCL40"]))

    def test_the_years_are_still_checked(self):
        rows, log = self.harvest(self.WORKS, "debut = 1988")
        self.assertEqual(rows, [])
        self.assertIn("|years disagree|", log[0])


class CategoryGate(unittest.TestCase):
    """A Formula Two infobox is a championship car only for a chassis entered
    in 1952 or 1953, the seasons run to Formula Two rules (PM-75)."""

    def test_formula_one_is_admitted_in_any_season(self):
        self.assertTrue(WS.category_admits("Formula One", {1988}))
        self.assertTrue(WS.category_admits("[[Formula One]]", {1952}))

    def test_formula_two_is_admitted_for_a_1952_or_1953_entry(self):
        # The Ferrari Tipo 500 (1952-57) and the Connaught Type A (1952-54).
        self.assertTrue(WS.category_admits("Formula Two", set(range(1952, 1958))))
        self.assertTrue(WS.category_admits("Formula 2", {1953, 1954}))

    def test_formula_two_is_refused_outside_those_seasons(self):
        # A Formula Two car in the F2 class of a later German Grand Prix.
        self.assertFalse(WS.category_admits("Formula Two", {1957, 1958}))
        self.assertFalse(WS.category_admits("Formula Two", {1951, 1954}))
        self.assertFalse(WS.category_admits("Formula Two", set()))

    def test_another_category_is_refused_even_in_1952(self):
        self.assertFalse(WS.category_admits("Sports car", {1952}))
        self.assertFalse(WS.category_admits("", {1952}))
        self.assertFalse(WS.category_admits("Formula 2000", {1952}))


if __name__ == "__main__":
    unittest.main()
