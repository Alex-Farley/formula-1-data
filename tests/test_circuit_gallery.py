# -*- coding: utf-8 -*-
"""
The circuit gallery's rules (AF-97), tested directly.

WHY THIS FILE EXISTS
    The harvest applies these against the live Commons API, and build.py and
    verify.py re-apply only the ones a stored row can show, so a rule about
    the categories a file is filed under, or about the order and the cap,
    would regress unseen until the next harvest. The file names, categories
    and descriptions below are ones the route met.

    python3 -m unittest discover -s tests
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from data import harvest as H  # noqa: E402
import wikimedia_images as WI  # noqa: E402

MONZA = H.circuit_gallery_forms("Category:Autodromo Nazionale Monza",
                                "Monza Circuit", "Monza",
                                "Autodromo Nazionale di Monza")
SILVERSTONE = H.circuit_gallery_forms("Category:Silverstone Circuit",
                                      "Silverstone Circuit", "Silverstone",
                                      "Silverstone Circuit")


class TheNameNamesTheCircuit(unittest.TestCase):
    def test_only_the_words_that_tell_it_apart_are_kept(self):
        self.assertEqual(MONZA, ["monza"])
        self.assertEqual(SILVERSTONE, ["silverstone"])

    def test_a_name_of_nothing_but_common_words_is_no_form(self):
        self.assertEqual(H.circuit_gallery_forms(
            "Category:Circuit Park", "International Raceway", "", None), [])

    def test_names(self):
        long_beach = ["long beach"]
        for name, forms, want in (
                ("File:Monza pitlane.jpg", MONZA, True),
                ("File:Autodromo di Monza.JPG", MONZA, True),
                ("File:Lotus F1 Team (15051671121).jpg", MONZA, False),
                ("File:LongBeachCircuit-BackStraight.jpg", long_beach, True),
                ("File:Circuito de Monza10.jpg", MONZA, True),
                ("File:Longbeachwood.jpg", long_beach, False)):
            self.assertEqual(H.circuit_gallery_names(name, forms), want, name)

    def test_why_a_name_is_refused(self):
        for name, want in (
                ("File:Silverstone Circuit grandstand.jpg", None),
                ("File:Silverstone.png", "is not a JPEG"),
                ("File:Silverstone \u00a9 A Photographer.jpg",
                 "carries a copyright mark in its name"),
                ("File:Silverstone 2010 - GD Bordeaux Superleague Formula "
                 "car.jpg", "says in its name it is of something else"),
                ("File:Silverstone 2014 Le Mans Series.jpg",
                 "says in its name it is of something else"),
                ("File:Sochi-Autodrom Rest on Grass.jpg", "is of a visitor"),
                ("File:Porsche-911.jpg", "does not name the circuit")):
            self.assertEqual(
                H.circuit_gallery_name_refusal(name, SILVERSTONE), want, name)


class TheCategoryIsTheCircuits(unittest.TestCase):
    """Wikidata names the category, and its words count among the circuit's
    names, so a wrong one must not get to vouch for its own files."""

    def refusal(self, cid, category, *names):
        return H.circuit_gallery_category_refusal(cid, category, *names)

    def test_a_title_that_is_one_of_its_names(self):
        self.assertIsNone(self.refusal(
            "monza", "Category:Autodromo Nazionale Monza", "Monza Circuit",
            "Monza", "Autodromo Nazionale di Monza"))

    def test_a_title_that_is_not(self):
        for c in ("Category:Villa Borghese gardens", "Category:Monza",
                  "Category:Parco della Villa Reale (Monza)",
                  "Category:Circuit", "", None):
            self.assertIsNotNone(self.refusal(
                "monza", c, "Monza Circuit", "Monza", None), c)

    def test_one_word_that_is_the_articles_whole_title(self):
        self.assertIsNone(self.refusal(
            "hungaroring", "Category:Hungaroring", "Hungaroring",
            "Hungaroring", None))

    def test_a_declared_one_and_no_other(self):
        names = ("Circuit de Barcelona-Catalunya",) * 3
        self.assertIsNone(self.refusal(
            "catalunya", "Category:Circuit de Catalunya", *names))
        self.assertIsNotNone(self.refusal(
            "catalunya", "Category:Catalunya", *names))


class FiledUnderNothingElse(unittest.TestCase):
    """What is let through is a list, so what is not on it fails closed."""
    OWN = {"Category:Silverstone Circuit"}

    def elsewhere(self, *categories):
        return H.circuit_gallery_filed_elsewhere(
            ["Category:Silverstone Circuit", *categories], self.OWN)

    def test_places_parts_and_dates_pass(self):
        self.assertEqual(self.elsewhere(
            "Category:Grandstands in England", "Category:Pit lanes",
            "Category:Buildings in Northamptonshire",
            "Category:2015 in Northamptonshire",
            "Category:July 2019 in England"), [])

    def test_cars_people_and_meetings_do_not(self):
        for c in ("Category:Ginetta G55 in competition",
                  "Category:S\u00e9rgio Sette C\u00e2mara in 2019",
                  "Category:2016 British GP2 round",
                  "Category:1999 in motorsports",
                  "Category:2018 in FIA European Formula 3 Championship",
                  "Category:A category nobody foresaw"):
            self.assertEqual(self.elsewhere(c), [c])


class TheDescription(unittest.TestCase):
    def test_the_first_sentence_that_says_what_it_shows(self):
        self.assertEqual(
            H.circuit_gallery_description(
                "The pit lane , seen from the bridge. Taken on a phone.",
                MONZA),
            "The pit lane, seen from the bridge.")

    def test_a_stop_after_a_year_ends_it(self):
        self.assertEqual(
            H.circuit_gallery_description(
                "The pit straight in March 2010. It shows the cars.", MONZA),
            "The pit straight in March 2010.")

    def test_a_stop_inside_an_abbreviation_does_not_end_it(self):
        self.assertEqual(
            H.circuit_gallery_description("Monza, St. Mary side", MONZA),
            "Monza, St. Mary side")

    def test_what_says_nothing_of_the_photograph_is_not_kept(self):
        for text in ("default", "", None, "A sunny afternoon",
                     "Uploaded own work with UploadWizard",
                     "Monza, see https://example.org/monza"):
            self.assertIsNone(H.circuit_gallery_description(text, MONZA), text)

    def test_a_long_one_is_cut_at_a_word(self):
        got = H.circuit_gallery_description("Monza " + "grandstand " * 40,
                                            MONZA)
        self.assertLessEqual(len(got), H.CIRCUIT_GALLERY_DESCRIPTION + 1)
        self.assertTrue(got.endswith("grandstand\u2026"), got)


class TheOrderAndTheCap(unittest.TestCase):
    @staticmethod
    def info(artist, **more):
        return {"host": WI.COMMONS_HOST, "namespace": 6,
                "repository": "local", "licence": "CC BY-SA 4.0",
                "licence_url": "https://creativecommons.org/licenses/by-sa/4.0",
                "artist": artist, "credit": "", "assessed": False,
                "description_url": "https://commons.wikimedia.org/wiki/File:X",
                "thumb_url": "", "attribution_required": "true",
                "width": 1000, "height": 700, **more}

    def test_used_then_assessed_then_a_part_then_title(self):
        files = ["File:Monza A.jpg", "File:Monza pit lane.jpg",
                 "File:Monza Y.jpg", "File:Monza Z.jpg"]
        info = {"File:Monza Y.jpg": {"assessed": True}}
        self.assertEqual(
            WI.gallery_order(files, {"File:Monza Z.jpg"}, info, H),
            ["File:Monza Z.jpg", "File:Monza Y.jpg",
             "File:Monza pit lane.jpg", "File:Monza A.jpg"])

    def pick(self, credits, held=None):
        log = []
        rows = WI.gallery_pick("monza", list(credits),
                               {f: self.info(a) for f, a in credits.items()},
                               held, H, log)
        return [r["file_name"] for r in rows], log

    def test_no_more_than_two_by_one_photographer(self):
        got, log = self.pick({"File:Monza 1.jpg": "Ank Kumar",
                              "File:Monza 2.jpg": "Ank  Kumar",
                              "File:Monza 3.jpg": "ank kumar",
                              "File:Monza 4.jpg": "Somebody Else"})
        self.assertEqual(got, ["File:Monza 1.jpg", "File:Monza 2.jpg",
                               "File:Monza 4.jpg"])
        self.assertTrue(any("File:Monza 3.jpg is a third" in x for x in log))

    def test_one_version_and_none_of_the_header_photograph(self):
        got, _ = self.pick({"File:Monza SkySat (rotated).jpg": "A",
                            "File:Monza pits.jpg": "B",
                            "File:Monza pits (cropped).jpg": "C"},
                           held="File:Monza SkySat.jpg")
        self.assertEqual(got, ["File:Monza pits.jpg"])

    def test_eight_at_most(self):
        got, _ = self.pick({f"File:Monza {c}.jpg": c for c in "abcdefghijk"})
        self.assertEqual(len(got), H.CIRCUIT_GALLERY_KEPT)


if __name__ == "__main__":
    unittest.main()
