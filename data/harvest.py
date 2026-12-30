# -*- coding: utf-8 -*-
"""
Loader for the Wikipedia race-result harvest (harvest/races.txt).

Source: the '<year> Formula One season' articles to 1980 and the '<year>
Formula One World Championship' articles from 1981, on en.wikipedia.org,
harvested 2026-09-04. season_source() says which a season cites.

Confidence: 'reference'. Wikipedia's season results tables are transcribed
from FIA classifications and are heavily cross-checked, but they are not an
official source under this database's policy and are never promoted to
'verified' without an FIA/F1 check.

Every row is validated on load:
  - race count per season must equal seasons.rounds
  - rounds must be contiguous 1..n
  - every driver and constructor name must map to a known id, or be
    declared below as a deliberate non-mapping
"""
import datetime
import hashlib
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
RACES_FILE = os.path.join(HERE, "..", "harvest", "races.txt")

# A season's Wikipedia article is cited by the title it has, so that the link
# opens the article rather than a redirect or nothing (PM-70, #913). Read from
# the Wikipedia API on 2026-10-28: every season to 1980 is titled
# '<year> Formula One season', and from 1981 '<year> Formula One World
# Championship'. The other spelling redirects to the article for 1952, 1960,
# 1963, 1965, 1979 and every season from 1981, and is missing for the other 26
# seasons to 1980, each of which cited it until PM-70.
SEASON_TITLED_SEASON_THROUGH = 1980
SEASON_ARTICLE = "https://en.wikipedia.org/wiki/{year}_Formula_One_{title}"


def season_source(year):
    """The URL of a season's Wikipedia article, under its own title."""
    year = int(year)
    title = "season" if year <= SEASON_TITLED_SEASON_THROUGH else "World_Championship"
    return SEASON_ARTICLE.format(year=year, title=title)


CONFIDENCE = "reference"


def _norm(s):
    """Strip accents, punctuation and honorifics for name matching."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace(".", "").replace("'", "").replace("-", " ")
    # 'sir' is an honorific and is dropped. 'jr' is NOT: it is the only thing
    # separating Nelson Piquet from Nelson Piquet Jr, and stripping it used to
    # give the son his father's 23 wins.
    s = s.replace("sir ", "")
    return " ".join(s.split())


# Names in the harvest that map to a driver id that _norm() alone won't find
DRIVER_ALIASES = {
    "giuseppe farina": "farina",
    "nino farina": "farina",
    "jose froilan gonzalez": "gonzalez",
    "bruce mclaren": "mclaren-d",
    "phil hill": "p-hill",
    "graham hill": "g-hill",
    "damon hill": "d-hill",
    "gilles villeneuve": "villeneuve-g",
    "jacques villeneuve": "villeneuve-j",
    "pedro rodriguez": "rodriguez-p",
    "michael schumacher": "schumacher",
    "ralf schumacher": "r-schumacher",
    "nico rosberg": "n-rosberg",
    "keke rosberg": "k-rosberg",
    "elio de angelis": "de-angelis",
    "alessandro nannini": "nannini",
    "carlos sainz": "sainz",
    "andrea kimi antonelli": "antonelli",
    "kimi antonelli": "antonelli",
}

# Drivers the harvest reveals that were not previously in the register.
# id, full_name, nationality, code, born, died, first, last, wins, poles,
# titles, status, notes, confidence
NEW_DRIVERS = [
    ("beltoise", "Jean-Pierre Beltoise", "France", "FRA", "1937-04-26", "2015-01-05", 1966, 1974,
     1, 0, 0, "deceased",
     "Won the 1972 Monaco Grand Prix for BRM in torrential rain — the team's last victory. Raced with a permanently weakened left arm after a sports-car crash.", "reference"),
    ("gethin", "Peter Gethin", "United Kingdom", "GBR", "1940-02-21", "2011-12-05", 1970, 1974,
     1, 0, 0, "deceased",
     "Won the 1971 Italian Grand Prix by 0.01 seconds — the closest finish in the sport's history, with the top five covered by 0.61 s.", "reference"),
    ("brambilla", "Vittorio Brambilla", "Italy", "ITA", "1937-11-11", "2001-05-26", 1974, 1980,
     1, 1, 0, "deceased",
     "'The Monza Gorilla'. Won the rain-shortened 1975 Austrian Grand Prix for March and crashed on the slowing-down lap while waving to the crowd.", "reference"),
    ("pace", "Carlos Pace", "Brazil", "BRA", "1944-10-06", "1977-03-18", 1972, 1977,
     1, 1, 0, "deceased",
     "Won his home Grand Prix at Interlagos in 1975 for Brabham. Killed in a light-aircraft crash; the Interlagos circuit is named after him.", "reference"),
    ("baghetti", "Giancarlo Baghetti", "Italy", "ITA", "1934-12-25", "1995-11-27", 1961, 1967,
     1, 0, 0, "deceased",
     "Won the 1961 French Grand Prix at Reims in his first World Championship race. Only Nino Farina and Johnnie Parsons, both in the championship's first season, had done the same, and nobody has since.", "reference"),
]

# Indianapolis 500 winners, 1950-1960, when the race counted towards the
# World Championship. Almost none of them contested a European Grand Prix.
INDY_WINNERS = [
    ("parsons", "Johnnie Parsons", "United States", "USA", 1950),
    ("wallard", "Lee Wallard", "United States", "USA", 1951),
    ("ruttman", "Troy Ruttman", "United States", "USA", 1952),
    ("vukovich", "Bill Vukovich", "United States", "USA", 1953),
    ("sweikert", "Bob Sweikert", "United States", "USA", 1955),
    ("flaherty", "Pat Flaherty", "United States", "USA", 1956),
    ("hanks", "Sam Hanks", "United States", "USA", 1957),
    ("bryan", "Jimmy Bryan", "United States", "USA", 1958),
    ("ward", "Rodger Ward", "United States", "USA", 1959),
    ("rathmann", "Jim Rathmann", "United States", "USA", 1960),
]

INDY_NOTE = ("Won the Indianapolis 500 in the years it counted towards the Formula One "
             "World Championship (1950-1960). Recorded as a World Championship race "
             "winner in the official record; did not contest European Grands Prix.")

# Constructor name (chassis part) -> constructor id.
# A few need to be resolved by year because the name was reused.
CONSTRUCTOR_MAP = {
    "alfa romeo": "alfa-romeo", "ferrari": "ferrari", "maserati": "maserati",
    "mercedes": "mercedes", "vanwall": "vanwall", "cooper": "cooper",
    "brm": "brm", "brabham": "brabham", "matra": "matra", "honda": "honda-works",
    "eagle": "eagle", "mclaren": "mclaren", "tyrrell": "tyrrell", "march": "march",
    "williams": "williams", "hesketh": "hesketh", "penske": "penske",
    "shadow": "shadow", "wolf": "wolf", "ligier": "ligier", "renault": "renault",
    "benetton": "benetton", "jordan": "jordan", "stewart": "stewart-gp",
    "sauber": "sauber", "bmw sauber": "bmw-sauber", "toro rosso": "toro-rosso",
    "brawn": "brawn", "red bull": "red-bull", "red bull racing": "red-bull",
    "mercedes benz": "mercedes", "scuderia ferrari": "ferrari",
    "racing point": "racing-point", "alphatauri": "alphatauri", "alpine": "alpine",
    "porsche": "porsche", "toleman": "toleman", "arrows": "arrows",
    "aston martin": "aston-martin", "haas": "haas", "audi": "audi",
    "cadillac": "cadillac", "racing bulls": "racing-bulls", "minardi": "minardi",
}

# 'Lotus' is two different teams. Team Lotus (Hethel) to 1994; the Enstone
# team raced as Lotus F1 Team 2012-2015.
def constructor_id_for(name, year):
    key = _norm(name)
    if key == "lotus":
        return "lotus" if year <= 1994 else "lotus-f1"
    return CONSTRUCTOR_MAP.get(key)


# Chassis that only ever appeared at the Indianapolis 500 in the years it
# counted. Deliberately not given constructor rows: they were never Formula
# One constructors, and inventing rows for them would corrupt the
# constructor statistics.
INDY_CHASSIS = {"kurtis kraft", "kuzma", "watson", "salih", "epperly", "phillips"}


def load():
    """Return a list of dicts, one per harvested race."""
    rows = []
    with open(os.path.abspath(RACES_FILE), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            year, rnd, gp, driver, constructor = line.split("|")
            year, rnd = int(year), int(rnd)
            # shared drives, e.g. 1957 British GP (Brooks / Moss)
            names = [n.strip() for n in driver.split("/")]
            rows.append({
                "year": year,
                "round": rnd,
                "gp_name": gp,
                "winner_name": names[0],
                "co_winner_name": names[1] if len(names) > 1 else None,
                "entrant": constructor,
                "chassis": constructor.split("-")[0].strip(),
                "source": season_source(year),
                "confidence": CONFIDENCE,
            })
    return rows


# =====================================================================
# Pole position and fastest lap harvest (harvest/poles.txt)
#
# Same sources as the race harvest, re-read for the pole and fastest-lap
# columns. Each row also carries the winner, which is checked against the
# winner already stored in race_results — so every row self-validates.
# =====================================================================
POLES_FILE = os.path.join(HERE, "..", "harvest", "poles.txt")


def load_poles():
    rows = []
    applied = set()
    with open(os.path.abspath(POLES_FILE), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            year, rnd, pole, fl, winner = line.split("|")
            fl = None if fl.strip() in ("?", "") else fl.strip()
            fl_source = season_source(year)
            shared = SHARED_FASTEST_LAPS.get((int(year), int(rnd)))
            if shared:
                held, names, src, _ = shared
                if fl != held:
                    raise SystemExit(
                        f"poles harvest: shared fastest lap override for "
                        f"{year} r{rnd} expects {held!r}, row holds {fl!r}; "
                        f"the harvest has changed, re-check the override")
                # The season table is the source for the one name it gives;
                # the race article is the source for the share.
                fl, fl_source = names, src
                applied.add((int(year), int(rnd)))
            rows.append({
                "year": int(year),
                "round": int(rnd),
                "pole": None if pole.strip() in ("?", "") else pole.strip(),
                "fastest_lap": fl,
                "fastest_lap_source": fl_source,
                "shared_override": bool(shared),
                "winner_check": winner.strip(),
                "source": season_source(year),
            })
    missing = sorted(set(SHARED_FASTEST_LAPS) - applied)
    if missing:
        raise SystemExit(
            f"poles harvest: shared fastest lap override(s) for {missing} "
            f"name a race the harvest no longer has a row for")
    return rows


# =====================================================================
# Race venue harvest (harvest/venues.txt)
#
# year|round|venue|winner, one row per championship race, read from the
# same season articles. The winner column is checked against the winner
# already stored, so every row self-validates before its circuit is used.
#
# VENUE_MAP resolves the harvested venue string to a circuit id in the
# register. Two venues need the year as well as the name and are handled
# by venue_circuit_id(): the Nurburgring (Nordschleife before 1977, the
# GP-Strecke from 1984) and the Osterreichring site, which is a distinct
# circuit from the A1-Ring/Red Bull Ring rebuilt on it.
# =====================================================================
VENUES_FILE = os.path.join(HERE, "..", "harvest", "venues.txt")

VENUE_MAP = {
    "a1-ring": "red-bull-ring",
    "avus": "avus",
    "adelaide street circuit": "adelaide",
    "ain-diab circuit": "ain-diab",
    "aintree motor racing circuit": "aintree",
    "albert park circuit": "albert-park",
    "autodromo dino ferrari": "imola",
    "autodromo hermanos rodriguez": "rodriguez",
    "autodromo internacional do algarve": "portimao",
    "autodromo internazionale del mugello": "mugello",
    "autodromo jose carlos pace": "interlagos",
    "autodromo nazionale di monza": "monza",
    "autodromo oscar alfredo galvez": "buenos-aires",
    "autodromo de buenos aires": "buenos-aires",
    "autodromo de interlagos": "interlagos",
    "autodromo de jacarepagua": "jacarepagua",
    "autodromo do estoril": "estoril",
    "bahrain international circuit": "bahrain",
    "baku city circuit": "baku",
    "brands hatch": "brands-hatch",
    "buddh international circuit": "buddh",
    "bugatti circuit": "le-mans-bugatti",
    "caesars palace grand prix circuit": "caesars-palace",
    "charade circuit": "charade",
    "circuit bremgarten": "bremgarten",
    "circuit gilles villeneuve": "gilles-villeneuve",
    "circuit mont-tremblant": "mont-tremblant",
    "circuit paul ricard": "paul-ricard",
    "circuit zandvoort": "zandvoort",
    "circuit zolder": "zolder",
    "circuit de barcelona-catalunya": "catalunya",
    "circuit de monaco": "monaco",
    "circuit de nevers magny-cours": "magny-cours",
    "circuit de spa-francorchamps": "spa",
    "circuit of the americas": "cota",
    "circuito permanente del jarama": "jarama",
    "circuito da boavista": "porto",
    "circuito de jerez": "jerez",
    "detroit street circuit": "detroit",
    "dijon-prenois": "dijon",
    "donington park": "donington",
    "fair park street circuit": "dallas",
    "fuji speedway": "fuji",
    "hockenheimring": "hockenheim",
    "hungaroring": "hungaroring",
    "ile notre-dame circuit": "gilles-villeneuve",
    "indianapolis motor speedway": "indianapolis",
    "istanbul park": "istanbul",
    "jacarepagua": "jacarepagua",
    "jeddah corniche circuit": "jeddah",
    "korea international circuit": "yeongam",
    "kyalami grand prix circuit": "kyalami",
    "las vegas strip circuit": "las-vegas",
    "long beach street circuit": "long-beach",
    "lusail international circuit": "lusail",
    "magdalena mixhuca": "rodriguez",
    "marina bay street circuit": "marina-bay",
    "miami international autodrome": "miami",
    "monsanto park circuit": "monsanto",
    "montjuic circuit": "montjuic",
    "mosport park": "mosport",
    "nivelles-baulers": "nivelles",
    "nurburgring gp-strecke": "nurburgring-gp",
    "osterreichring": "red-bull-ring",
    "pedralbes circuit": "pedralbes",
    "pescara circuit": "pescara",
    "phoenix street circuit": "phoenix",
    "prince george circuit": "east-london",
    "red bull ring": "red-bull-ring",
    "reims-gueux": "reims",
    "riverside international raceway": "riverside",
    "rouen-les-essarts": "rouen",
    "scandinavian raceway": "anderstorp",
    "sebring international raceway": "sebring",
    "sepang international circuit": "sepang",
    "shanghai international circuit": "shanghai",
    "silverstone circuit": "silverstone",
    "sochi autodrom": "sochi",
    "suzuka circuit": "suzuka",
    "suzuka international racing course": "suzuka",
    "ti circuit": "aida",
    "valencia street circuit": "valencia",
    "watkins glen international": "watkins-glen",
    "yas marina circuit": "yas-marina",
    "zeltweg air base": "zeltweg",
}

# Venues whose name alone does not identify the circuit.
VENUE_BY_YEAR = {
    "nurburgring": [(1951, 1976, "nordschleife"), (1984, None, "nurburgring-gp")],
}


def _vnorm(s):
    """Fold a venue string for matching: accents out, lower case, one space.

    Unlike _norm() this keeps hyphens, which distinguish real venue names
    (Reims-Gueux, Dijon-Prenois, Nivelles-Baulers).
    """
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace(".", "").replace("'", "")
    # season articles sometimes append the town: "Hungaroring, Mogyorod"
    s = s.split(",")[0]
    return " ".join(s.split())


def venue_circuit_id(venue, year):
    """Resolve a harvested venue string to a circuit id, or None."""
    key = _vnorm(venue)
    if key in VENUE_BY_YEAR:
        for lo, hi, cid in VENUE_BY_YEAR[key]:
            if year >= lo and (hi is None or year <= hi):
                return cid
        return None
    return VENUE_MAP.get(key)


def load_venues():
    rows = []
    with open(os.path.abspath(VENUES_FILE), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            year, rnd, venue, winner = line.split("|")
            year = int(year)
            rows.append({
                "year": year,
                "round": int(rnd),
                "venue": venue.strip(),
                "circuit_id": venue_circuit_id(venue, year),
                "winner_check": winner.strip(),
                "source": season_source(year),
            })
    return rows


def split_names(s):
    """Shared poles/fastest laps are recorded as 'A / B'."""
    if not s:
        return []
    return [n.strip() for n in s.split("/") if n.strip()]


# ---------------------------------------------------------------------
# Drivers revealed by the pole / fastest-lap harvest who had not appeared
# before, because none of them ever won a championship race.
#
# Their pole and fastest-lap records are 'reference' — derived from the
# harvested race rows and therefore checkable. The biographical detail
# (nationality) is hand-entered and unverified, so these rows carry
# confidence 'medium'.
# The note is about the driver, not the row: how the row got here is
# POLE_ONLY_PROVENANCE below, in drivers.provenance. It carries no figure
# the page derives - starts, podiums, poles - because the strip beside the
# lede shows the derived one and a typed one goes stale (Amon's said 96
# starts beside a strip that counted 108).
#   id, full_name, nationality, code, note
# ---------------------------------------------------------------------
POLE_ONLY_DRIVERS = [
    ("amon", "Chris Amon", "New Zealand", "NZL",
     "A regular answer to the question of who was the best driver without a win in a World Championship race."),
    ("jarier", "Jean-Pierre Jarier", "France", "FRA",
     "Led races for Shadow and Lotus without ever converting one into a win."),
    ("fabi", "Teo Fabi", "Italy", "ITA", "Took pole at Indianapolis and in Formula One."),
    ("heidfeld", "Nick Heidfeld", "Germany", "GER",
     # The register's own figure: 13 podiums and no win, ahead of Johansson's
     # 12. The first rewrite said "most starts without a win", which the
     # race records disprove - de Cesaris held that from 1990.
     "Holds the record for most podium finishes without a win."),
    ("magnussen", "Kevin Magnussen", "Denmark", "DEN",
     "Scored a podium on debut in Australia in 2014."),
    ("lewis-evans", "Stuart Lewis-Evans", "United Kingdom", "GBR",
     "Vanwall driver who died of burns after the 1958 Moroccan Grand Prix, prompting the team's withdrawal."),
    ("de-cesaris", "Andrea de Cesaris", "Italy", "ITA",
     # 214 entries and no win in the race records, the most of anyone until
     # Hulkenberg passed it; the figure is the page's to show.
     "Took pole at Long Beach in 1982, and held the record for most Grand "
     "Prix entries without a win until Nico Hulkenberg passed it."),
    ("warwick", "Derek Warwick", "United Kingdom", "GBR", "Later won Le Mans."),
    ("zhou", "Zhou Guanyu", "China", "CHN", "China's first full-time Formula One driver."),
    ("parkes", "Mike Parkes", "United Kingdom", "GBR", "Ferrari engineer and driver."),
    ("attwood", "Richard Attwood", "United Kingdom", "GBR", "Won Le Mans for Porsche in 1970."),
    ("oliver", "Jackie Oliver", "United Kingdom", "GBR", "Later co-founded Arrows."),
    ("pescarolo", "Henri Pescarolo", "France", "FRA", "Four-time Le Mans winner."),
    ("hailwood", "Mike Hailwood", "United Kingdom", "GBR",
     "Nine-time motorcycle World Champion; awarded the George Medal for pulling Clay Regazzoni from a burning car at Kyalami in 1973."),
    ("pryce", "Tom Pryce", "United Kingdom", "GBR",
     "Killed at Kyalami in 1977 when he struck a marshal crossing the track."),
    ("giacomelli", "Bruno Giacomelli", "Italy", "ITA", "Took pole for Alfa Romeo at Watkins Glen in 1980."),
    ("surer", "Marc Surer", "Switzerland", "SUI", None),
    ("henton", "Brian Henton", "United Kingdom", "GBR", None),
    ("palmer", "Jonathan Palmer", "United Kingdom", "GBR", "Later a circuit owner and broadcaster."),
    ("gugelmin", "Mauricio Gugelmin", "Brazil", "BRA", None),
    ("nakajima", "Satoru Nakajima", "Japan", "JPN", "Japan's first full-time Formula One driver."),
    ("gachot", "Bertrand Gachot", "France", "FRA",
     "His imprisonment in 1991 freed the Jordan seat that gave Michael Schumacher his debut. "
     "He raced on a Belgian licence through 1991 and a French one from 1992."),
    ("moreno", "Roberto Moreno", "Brazil", "BRA", None),
    ("wurz", "Alexander Wurz", "Austria", "AUT", "Twice a Le Mans winner."),
    ("de-la-rosa", "Pedro de la Rosa", "Spain", "ESP", None),
    ("glock", "Timo Glock", "Germany", "GER",
     "His slide on dry tyres at Interlagos in 2008 handed Lewis Hamilton the championship."),
    ("sutil", "Adrian Sutil", "Germany", "GER", None),
    ("petrov", "Vitaly Petrov", "Russia", "RUS", "Russia's first Formula One driver."),
    ("senna-b", "Bruno Senna", "Brazil", "BRA", "Nephew of Ayrton Senna."),
    ("gutierrez", "Esteban Gutierrez", "Mexico", "MEX", None),
    ("kvyat", "Daniil Kvyat", "Russia", "RUS", "Briefly Vettel's replacement at Red Bull."),
    ("behra", "Jean Behra", "France", "FRA",
     "Killed in a supporting sports-car race at AVUS in 1959."),
    ("castellotti", "Eugenio Castellotti", "Italy", "ITA", "Killed testing at Modena in 1957."),
    ("herrmann", "Hans Herrmann", "Germany", "GER", "Won Le Mans outright for Porsche in 1970."),
    ("kling", "Karl Kling", "Germany", "GER", "Mercedes team-mate to Fangio in 1954-55."),
    ("marimon", "Onofre Marimon", "Argentina", "ARG",
     "The first driver to be killed at a World Championship event, in practice at the Nurburgring in 1954."),
    ("mieres", "Roberto Mieres", "Argentina", "ARG", None),
    # Indianapolis 500 specialists who took pole or fastest lap in the years
    # the race counted towards the championship.
    ("faulkner", "Walt Faulkner", "United States", "USA", None),
    ("nalon", "Duke Nalon", "United States", "USA", None),
    ("agabashian", "Fred Agabashian", "United States", "USA", None),
    ("mcgrath", "Jack McGrath", "United States", "USA", None),
    ("hoyt", "Jerry Hoyt", "United States", "USA", None),
    ("russo", "Paul Russo", "United States", "USA", None),
    ("oconnor", "Pat O'Connor", "United States", "USA", None),
    ("rathmann-d", "Dick Rathmann", "United States", "USA", None),
    ("bettenhausen", "Tony Bettenhausen", "United States", "USA", None),
    ("sachs", "Eddie Sachs", "United States", "USA", None),
    ("thomson", "Johnny Thomson", "United States", "USA", None),
    ("kobayashi", "Kamui Kobayashi", "Japan", "JPN",
     "A podium at Suzuka in 2012 in front of his home crowd; later won Le Mans with Toyota."),
]

POLE_ONLY_PROVENANCE = ("Added to the register from the pole position and fastest lap harvest. "
                        "Never won a World Championship Grand Prix. Pole and fastest-lap counts "
                        "are derived from the race records; other career figures are not held.")


# ---------------------------------------------------------------------
# What the database does not hold, and why. One tuple per row of known_gaps:
#   id, key, field, area, state, reader, description, resolution
# races_affected is not in the tuple: it is measured, by GAP_RACES below.
# `id` is written here, not counted: it used to come from the list position,
# so filing a gap mid-list renumbered every `known_gaps #N` citation after
# it, and nine had drifted by the time #87 read them (PM-30). A new gap takes
# the next number and keeps it; verify.py requires the ids to be unique and
# contiguous and every citation in the tree to name a row that exists.
# `key` is the name a reader cites the gap by (DA-24): lower-case words and
# digits joined by hyphens, saying what is missing rather than where it sits
# in this list. Like the id it is written once and never changed or reused,
# including when the gap closes.
# `state` is 'open' (a fact nobody holds yet - the gaps the site counts),
# 'closed' (filled since; the row stays, and `resolution` says when and how)
# or 'position' (a deliberate absence, which is the right state and not a
# gap). `reader` is the paragraph a reader of the site is shown; the
# description and resolution are the maintainer's note and are kept whole.
# A row is never deleted: a closed gap is recorded as closed.
# The one exception is a hold (HELD_FILE, AF-90): build.py adds its row
# after these and it goes with the hold.
# ---------------------------------------------------------------------
KNOWN_GAPS = [
    (1, "fastest-lap-before-the-harvest", "fastest_lap", "the fastest lap of a race the pole harvest has not "
     "reached yet",
     "closed",
     "Closed: every completed race now carries a fastest lap, read from F1DB "
     "wherever the hand-written harvest is silent. The one completed race "
     "without one is the 2021 Belgian Grand Prix, in which no racing lap "
     "was set.",
     "The fastest lap of every race comes from harvest/poles.txt, which is "
     "written by hand. Everything else about a completed race - the "
     "classification, the qualifying sheet, the standings, and since this "
     "version the driver at the front of the grid - is refreshed from F1DB by "
     "a scheduled job within a day or two of the flag. So for the week "
     "between a Grand Prix and somebody editing that file, the site shows a "
     "completed race with no fastest lap. Pole used to sit in the same hole "
     "and no longer does: F1DB may now fill grid 1 where nothing else has.",
     "CLOSED in v2.18, the same way pole was closed. tools/f1db_fetch.py now "
     "reads the fastest-lap results beside race-results.yml and writes "
     "harvest/fastest_laps.txt, 1950 to the latest round F1DB holds; build.py fills "
     "race_entries.fastest_lap ONLY where the pole harvest is silent, and "
     "records a discrepancy rather than choosing where the two disagree - "
     "two did, at 1960 round 5 and 1970 round 1, and both are open. The one "
     "completed race still without a fastest lap is 2021 Belgium, where no "
     "racing lap was ever set, which is the true null this gap always "
     "excluded."),
    (2, "shared-drives", "finish_position", "shared drives, and where two sources read a race "
     "differently",
     "closed",
     "Closed: the full classification of every race ships in the database, "
     "from F1DB under a licence that permits passing it on. Two things "
     "remain by design rather than by omission - a driver who drove two "
     "cars in one Grand Prix, normal before 1965, keeps one row and one "
     "result; and where a second source orders a classification "
     "differently, formula1.com's result agrees with the one stored here "
     "in every race read, apart from three cars stored as classified with "
     "no lap completed, which are recorded as disagreements.",
     "CLOSED in v2.15, and by a licence rather than a harvest. The full "
     "classification - {{fig:race_entries}} entries across all {{fig:races_completed}} races, 1950 to 2026 - "
     "now ships in the committed database. It comes from F1DB, which is CC "
     "BY 4.0: attribution only. The same facts via Jolpica-F1 carry Ergast's "
     "CC BY-NC-SA, and that non-commercial clause is the whole reason this "
     "gap stood for seven versions; nothing about the data was ever hard to "
     "get. The winner of {{fig:races_winner_held}} of those races was already "
     "held here, from the Wikipedia harvest and from formula1.com for the "
     "seasons after it, and F1DB agrees with every one; a round run since "
     "formula1.com was last read has F1DB's winner alone. "
     "What remains is not missing data. race_entries is ONE ROW PER DRIVER "
     "PER RACE, so a driver who drove two cars in one Grand Prix - normal "
     "before 1965, and the 1955 Argentine Grand Prix in particular - can "
     "only keep one result. And Jolpica-F1, loaded on top, gave a "
     "different finishing position for 118 of 26,082 entries at v2.15, and "
     "for 131 of 26,346 on 2026-12-21, when every one was read against "
     "formula1.com (PM-06). 72 are shared drives: formula1.com lists the "
     "driver in more than one car, and the position stored is one of them. "
     "12 are Jolpica against itself, a driver it lists twice in one race "
     "where F1DB holds no classified position for him. 44, in 14 races from 1954 "
     "to 2018, put the field in another order, and formula1.com's "
     "result gives the stored position in every one - the 1983 Brazilian "
     "Grand Prix among them, where F1DB and formula1.com both leave second "
     "place vacant after Rosberg's disqualification and Jolpica promotes "
     "everyone below. The last 3 are F1DB's: Streiff in Austria in 1987, "
     "Arnoux in Spain in 1988 and de Cesaris in Japan in 1993, each "
     "classified at his place on the grid with no lap completed, where "
     "formula1.com lists no row and the race's Wikipedia article gives him "
     "retired. Each is a disagreement filed on its race.",
     "CLOSED in v2.15: the full classification comes from F1DB under CC BY "
     "4.0, so the rows could be committed. "
     "Nothing to fetch. Run tools/ergast_load.py --from-dump to put Jolpica "
     "alongside: it no longer overwrites, it records every disagreement in "
     "`discrepancies` and leaves the stored value alone. Every row it "
     "recorded on 2026-12-21 has been read (PM-06); the three that are "
     "F1DB's are declared in data/harvest.py "
     "RACE_CLASSIFICATION_DISAGREEMENTS, and a later load that records "
     "anything else is new reading."),

    (3, "winning-chassis", "chassis_id", "the chassis each race was won in, where a season is ambiguous",
     "open",
     "For some races we do not know which car won. Where a team ran more "
     "than one design in a season and neither the entry lists nor the car's "
     "own article settles which raced which round, the winning chassis is "
     "left blank rather than guessed.",
     "The winning chassis is known for {{fig:races_winning_chassis}} of "
     "{{fig:races_completed}} races. Three rules give it. F1DB's entry lists "
     "record which chassis a constructor ran in a SEASON and which driver an "
     "entrant ran in which ROUND, and the second is far sharper than the "
     "first. Where an entrant ran more than one design, the third reads the "
     "results table on the car's own Wikipedia article, which has a row for "
     "each driver who raced that car and a cell for each round "
     "(harvest/chassis_rounds.txt): Rindt's 1970 Monaco win is in the Lotus "
     "49 article's table, so it resolves to the 49C. A row is taken only "
     "where its result is the classified one and it narrows the entrant's "
     "chassis to exactly one. What is left is what no table narrows: an "
     "article that covers a family in one row - the Lotus 72's, with the 72, "
     "72B and 72C together - cannot say which variant raced, so Rindt's "
     "wins in the 72 stay NULL. v_ambiguous_seasons lists the "
     "constructor-seasons that still hold such an entry.",
     "Per-round chassis data at the level of the variant, which no source in "
     "use here has: the entry lists name the variants but not the rounds, "
     "and the car articles name the rounds but often not the variant. Where "
     "an article and the entry lists disagree, the entry list stands and "
     "CHASSIS_ROUND_DISAGREEMENTS in data/harvest.py says what each gives."),
    (4, "pole-car", "cars.poles", "the car each pole was taken in, where the season is ambiguous",
     "open",
     "For some poles we cannot say which car took them. Where a team ran "
     "two designs in a season and neither the entry lists nor the car's own "
     "article settles which car the pole was taken in, attributing it to "
     "one of them would be a guess.",
     "This was the largest gap in the car data. The pole and fastest-lap "
     "harvest recorded who set them but not what they drove, so 1,260 of "
     "2,424 entries carried no constructor at all and could not reach a car. "
     "F1DB's per-round driver data supplies the constructor, and the three "
     "chassis rules of known_gaps #3 the chassis, the third of them from the "
     "car articles' results tables. What is left is the poles taken in a "
     "season a constructor ran more than one chassis that no table narrows "
     "to one. The cost of guessing showed before the season claims were "
     "checked: McLaren ran the M23 and the M26 through 1976 and 1977, and "
     "the blanket season claim gave the M23 sixteen poles against a "
     "published fourteen.",
     "Per-round chassis data at the level of the variant, as for known_gaps "
     "#3. The constructor-seasons that still hold an entry no rule resolves "
     "are listed in v_ambiguous_seasons, and the curated cars' seasons the "
     "entry lists do not corroborate in car_seasons where corroborated = 0."),
    (5, "lap-timing", "laps", "lap times, tyre stints, pit stops, radio and telemetry",
     "position",
     "No lap times, tyre stints, race control messages or telemetry. Nobody "
     "publishes Formula One race timing under a licence that permits passing "
     "it on, so this database holds none: the tables exist and stay empty "
     "by design. Pit stops - lap, order and pit-lane time, from F1DB, a time "
     "that includes any red-flag wait or repair in the pit lane - and six radio "
     "exchanges quoted from Wikipedia are the exceptions, and may be passed "
     "on.",
     "The laps, stints and race_control_messages tables are EMPTY in the "
     "distributed database, and that is a licensing and reproducibility "
     "decision rather than a missing harvest. (pit_stops holds F1DB's stops - "
     "lap, order and pit-lane time - and team_radio six exchanges quoted from "
     "Wikipedia; both may be passed on.) Two "
     "sources fill them, and between them they reach further back than the "
     "2018 floor this gap used to describe. "
     "Jolpica's database dump has 628,454 race laps from 1996 and 12,627 pit "
     "stops from 2011 - twenty-two seasons more than was previously thought "
     "available - but its Ergast lineage is CC BY-NC-SA, non-commercial, so "
     "the rows are loaded locally and never committed. "
     "FastF1 reads the F1 live timing API, which begins in 2018 and for "
     "which nothing earlier exists in any retrievable form; it adds sectors, "
     "tyre compound, stints and race control, none of which Jolpica has. "
     "Both may hold the same race at once - the schema keys a lap on "
     "(race, source, driver, lap) precisely so they can be compared rather "
     "than one overwriting the other. "
     "Car telemetry (speed, throttle, brake, gear at about 4 Hz) is "
     "deliberately NOT stored here at all: it is hundreds of megabytes per "
     "weekend and fastf1_load.py writes it to Parquet beside the database.",
     "LOCALLY ONLY, and there is no version of this that ends in a shipped "
     "table: no source has lap times under a licence that permits passing "
     "them on. F1DB is the one source here that does permit it - which is "
     "why {{fig:pit_stops}} of its pit stops ARE committed - and it has no lap times. "
     "So this is not an unfinished harvest, it is the correct state until "
     "that changes. On your own machine: "
     "python3 tools/ergast_load.py --from-dump --timing   (1996-, one "
     "hash-verified zip, about fifteen seconds), and/or "
     "pip install fastf1 && python3 tools/fastf1_load.py --years 2018-2026 "
     "--results --radio. Then ./f1 laps. verify.py re-derives each race's "
     "fastest lap from the lap times and checks it against the setter "
     "already stored from the pole harvest - 446 races, no disagreement. "
     "docs/TIMING-ARCHITECTURE.md has the measurements and the design this "
     "would take if a redistributable source ever appears."),
    (6, "race-timing", "race_timing", "pole and fastest-lap times per race, as a timing feed gives them",
     # A position, not an open gap: the table is one of the four verify.py
     # keeps empty, because per-race timing is FOM's data. The review of #72
     # caught it filed as fillable. The pre-2018 race-report route is a
     # separate question the maintainer note still records.
     "position",
     "The race_timing table is kept empty, by decision: it is shaped for a "
     "timing feed, and per-race timing is Formula One's own data, as gap 5 "
     "says. Each entry's finishing time and gap are held all the same, on "
     "race_entries, because F1DB publishes them in its race classification "
     "under CC BY 4.0 (AF-157); that covers the winner's time and margin the "
     "table has columns for. Race reports are a different source and have "
     "not been read.",
     "The race_timing table is empty. Its winner's time and margin are held "
     "on race_entries from F1DB's classification since AF-157. Its pole and "
     "fastest-lap times are published per race rather than per season, so "
     "filling them for 1950-2017 from race reports means reading "
     "{{fig:races_before_2018}} individual race articles, which was judged too expensive against "
     "what it returns. From 2018 the FastF1 loader supplies them at far "
     "greater resolution, on a local copy only (gap 5).",
     "For the pole and fastest-lap times, harvest race articles for the "
     "pre-2018 seasons; tools/fastf1_load.py fills the table from 2018 on a "
     "local copy, which may not be published (gap 5)."),
    (7, "layout-as-raced", "layout_name", "circuit configuration as raced, for most circuits",
     "open",
     "For most circuits we hold one shape - the current one - so a 1978 "
     "Montreal lap is reported at the length of the circuit today. "
     "{{fig:layout_timelines}} circuits have a full configuration timeline; "
     "elsewhere a race page says 'current layout' where it cannot say 'as "
     "raced'.",
     "{{fig:layout_timelines}} circuits have a complete configuration "
     "timeline. For every other circuit the database holds one set of "
     "figures - the most recent - so a 1978 Montreal lap is reported at the "
     "length of the circuit today. v_race_venues is explicit about this: its "
     "'figures' column reads 'as raced' where a layout row covers the year "
     "and 'current layout' where it does not. F1DB draws more than one "
     "layout for the races at {{fig:layouts_not_broken_out}} of the circuits "
     "with no timeline here, so each of those changed shape between "
     "championship races and is not yet broken out.",
     "Research the configuration history of each circuit F1DB draws in more "
     "than one layout and add the rows; verify.py already enforces that a "
     "circuit's layout rows, once present, form a complete non-overlapping "
     "timeline."),
    (8, "fastest-lap-2021-belgian-gp", "fastest_lap", "fastest lap, 2021 round 12 (Belgian Grand Prix)",
     "position",
     "The 2021 Belgian Grand Prix has no fastest lap because none was set: "
     "the race was abandoned after two laps behind the safety car, half "
     "points were awarded and no racing lap was completed. The blank is "
     "correct.",
     "No fastest lap is recorded because none was set. The race was abandoned after "
     "two laps behind the safety car, half points were awarded and no racing lap was "
     "completed. This is a true null, not missing data.",
     "Nothing to fix - the absence is correct."),

    (9, "qualifying-before-1996", "qualifying.q1", "qualifying session detail before 2006, and sector times",
     "open",
     "No sector times, tyre compounds or qualifying session detail before "
     "2006. Before the knockout format a qualifying result is held as a single "
     "time, so there are no Q1, Q2 or Q3 figures to hold; sector times were never published "
     "before the live-timing era.",
     "Qualifying is held for every completed race - but its SHAPE "
     "changes. Before the knockout format a session is a single time, so q1, "
     "q2 and q3 are NULL and there is nothing to put in them; from 2006, the "
     "first knockout season, the three segments are recorded and `time` is "
     "NULL instead. Neither is "
     "back-filled from the other, and verify.py fails the build if a row "
     "ever carries both. What is missing throughout is sector times, tyre "
     "compound and the lap a time was set on, none of which was published "
     "before the live timing era.",
     "From 2018, tools/fastf1_load.py has all of it at far greater "
     "resolution. Before that it does not exist in any retrievable form."),

    (10, "historic-centrelines", "centreline", "the shape of a circuit, for anything but the present day",
     "position",
     "A traced circuit is always the circuit as it is today. OpenStreetMap "
     "maps what is on the ground, and Spa's 14.1 km road course is not on "
     "the ground any more, so a historic layout has no trace rather than a "
     "modern shape standing in for it.",
     "circuit_geometry traces a circuit from OpenStreetMap and checks the "
     "trace against the length this database already held. It can only ever "
     "be the CURRENT configuration, because OSM maps what is on the ground: "
     "Spa's 14.1 km Ardennes road course, Monza's banked sopraelevata and "
     "the 1976 Kyalami are not mapped and cannot be. Wikidata does model "
     "historic layouts as their own entities - 'Circuit de Monaco Grand "
     "Prix Circuit (1929-1972)' is Q66712049 - but those entities carry a "
     "length and a date range and NO coordinates, so there is no geometry "
     "source for them anywhere. A trace is therefore attached to a layout "
     "only where that layout is still current, and historic layouts have no "
     "row rather than a modern shape standing in for them.",
     "Nothing available. A historic centreline would have to be traced from "
     "period maps or aerial survey, which is a research project rather than "
     "a harvest, and any such trace would have no independent length to be "
     "checked against - the one thing that makes the current ones "
     "trustworthy. Leaving them absent is the correct answer."),

    (11, "photograph-shows-the-car", "article_images.name_matches", "whether a photograph shows the car",
     "open",
     "We cannot confirm that the {{fig:article_route_images}} photographs leading car articles "
     "show the car they are filed under, and {{fig:images_to_check}} of them do not even name "
     "it in their file name. The article is verified; the picture in it is not, and there "
     "is no second source to check it against. An AI model has looked at "
     "{{fig:images_looked}} photographs whose file name does not name the "
     "car: {{fig:images_no_car}} had no car in them and are not shown, and "
     "in {{fig:images_cannot_tell}} it could not tell whether the car was "
     "the right one.",
     "{{fig:article_route_images}} car articles carry a lead photograph from Wikimedia Commons, with "
     "its licence and photographer. The ARTICLE is well constrained - it "
     "passed the constructor, seasons and name checks in "
     "tools/wikispec_fetch.py before it was accepted - so the recorded claim "
     "is 'the article proved to describe this chassis leads with this file'. "
     "What is NOT established is that the photograph shows the car. Nothing "
     "in this database constrains the content of an image and there is no "
     "second source to disagree with, which makes this the only part of the "
     "database with no cross-check available at all. Testing whether the "
     "file name mentions the chassis finds {{fig:article_route_named}} of "
     "{{fig:article_route_images}}, because most correct "
     "images are filed under the driver - "
     "File:Jos_Verstappen_2000_Monza_(cropped).jpg really is an Arrows A21 - "
     "so the test cannot be a rule without discarding half the good rows. "
     "It is stored as name_matches and enforced nowhere. On "
     "2026-12-30 a model looked at the ones it did not pass (image_looks, "
     "PM-07, the maintainer's ruling of that day), and each verdict is "
     "recorded as a model's. No car in the picture drops the photograph; "
     "that day it dropped two, a drawing of the Coloni C3 and a scale model "
     "of the Renault RE20. A car in it "
     "promotes nothing, because a model can say that a car is there and not "
     "which chassis it is. This entry said until then that the ATS D5 "
     "article leads with a photograph of officials and police. That was "
     "read off the file's name, which describes other frames of the "
     "same set; the picture is of two cars.",
     "A person looking. v_images_to_check lists the {{fig:images_to_check}} whose file name does "
     "not name the car, with what the model made of each: any it has not "
     "looked at first, then the ones it could not tell, then by how many chassis depend on the "
     "article. Every row sits at 'unverified' until then, which is where "
     "this database puts what it cannot prove; a row taken from a Commons "
     "category for a chassis with no article sits lower still, at "
     "'catalogued'."),

    (12, "underivable-records", "records", "the records the database cannot derive",
     "open",
     "Five records the authored table used to carry are not published, "
     "because the database does not derive them: the youngest and oldest "
     "champion need the round at which the title was clinched, the closest "
     "finish and the longest race wait on a derivation from the race times "
     "race_entries has held since AF-157 (CR-132), and "
     "'only woman to score points' needs an attribute no table models. Nor "
     "are the race-leader records in Wikipedia's lists of driver and "
     "constructor records - laps and distance led, races led, leading every "
     "lap and so the grand slam - which need the running order lap by lap.",
     "records is derived from the race records on every build - every row is "
     "one query, with its rule in `detail` - and a record the tables cannot "
     "support is not shipped rather than typed in from memory, which is how "
     "the table came to say Hamilton had 105 wins beside a drivers.wins of "
     "106. Five that the authored table carried are not derived here. The "
     "youngest and oldest World Champion need the round at which the title "
     "was clinched, which would have to be computed from the points still "
     "available under each season's scoring system; the database holds the "
     "standings after every round but not that calculation. The closest race "
     "finish needs the winning margin, and the longest race by duration the "
     "winner's time: race_entries has held each entry's finishing time and "
     "gap, from F1DB's classification, since AF-157, and neither record is "
     "derived from them yet. The race_timing table stays EMPTY; see gap #6. "
     "'Only woman to score points' needs a gender attribute, which no table "
     "holds and no source in use publishes as data. The closest qualifying "
     "margin IS derived - qualifying.gap holds a parseable gap for second "
     "place in all but one completed race - and stands as a record. WK-06 "
     "read Wikipedia's lists of driver and constructor records against this "
     "table and added the headline records the race records can derive, "
     "leaving which of the lists' many variants belong here to WK-08 (#643); "
     "what they cannot derive is the race-leader family - laps and distance led, in "
     "a career, a season or a run, races led, leading every lap, and the "
     "grand slam, which is pole, win and fastest lap while leading every lap. "
     "All of it needs the running order lap by lap, which is lap timing and "
     "which `laps` holds none of by licence (gap #5); pole, win and fastest "
     "lap together IS derived. The list's records that need the clinching "
     "round - the youngest champion, the most races left when a title was "
     "won - wait on the same derivation as the youngest and oldest champion "
     "above, and its pit-stop records, which time the car standing still "
     "rather than its run through the pit lane, need timing too.",
     "The clinching round is computable from `standings` and `points_systems`, "
     "and the per-season maximum-points rule that route was waiting on is now "
     "written down: points_systems.win_points and .fastest_lap_points carry as "
     "figures what `scoring` and `fastest_lap` carry as sentences, and the "
     "season page already adds them up to say who can still win (PD-28). What "
     "is left is walking the standings back round by round to find the first "
     "at which the gap exceeded what remained; this gap stays open until that "
     "is derived and checked. The closest finish and the longest race are a "
     "query over race_entries' times and gaps, filed as CR-132 (#1440). The "
     "others need race timing, which no source publishes under a licence "
     "that permits passing it on (known_gaps #5), or an attribute the "
     "project does not model."),
    (13, "team-entry-fee", "governance", "what a new team pays to enter",
     "open",
     "The sum a new team pays to join - the anti-dilution fund - is a term "
     "of the Concorde Agreement, a private contract. The figures in print, "
     "US$200 million under the 2021 agreement and US$450 million under the "
     "2026 one, are reported by the press and confirmed by no published "
     "document, so this database does not carry them.",
     "The Wikipedia Formula One page states US$450 million as the up-front "
     "payment a new team makes, describing it as a payment to the FIA; press "
     "reports describe the same sum as the Concorde Agreement's anti-dilution "
     "fund, compensating the existing teams - which is the point: the "
     "recipient, like the figure, is reported rather than published. The "
     "2021 agreement's US$200 million is likewise widely reported. Neither "
     "the FIA nor Formula One has published the agreement or the figure, and "
     "the project's rule is that a fact needs a source before it needs a row: "
     "a governance row would carry a newspaper's number as if it were the "
     "contract's. Filed from the survey of the Wikipedia page (WK-04).",
     "Closes if the FIA or Formula One publishes the figure, or if the "
     "Concorde Agreement is published; the row would then go in governance "
     "citing that document."),
    (14, "107-per-cent-2011-australian-gp", "race_entries", "the two 2011 Australian Grand Prix entries that failed "
     "the 107 per cent rule",
     "open",
     "Two HRT cars, Vitantonio Liuzzi's and Narain Karthikeyan's, set "
     "qualifying times at the 2011 Australian Grand Prix that lay outside 107 "
     "per cent of the fastest first-segment time, and the stewards did not "
     "allow them to start. The qualifying table holds both times; the race "
     "classification has no entry for either car, because the source it comes "
     "from omits them for this race, so the race shows 22 entries where 24 "
     "cars took part in the weekend.",
     "F1DB's qualifying rows for 2011 round 1 carry both HRT cars as not "
     "classified, with times of 1:32.978 and 1:34.293 against a fastest Q1 "
     "of 1:25.296 - 107 per cent of which is 1:31.267. Its race classification "
     "for the same round omits them, while its 2012 round 1 classification "
     "lists the same team's two cars as DNQ in the same circumstances. The "
     "two rows are not added by hand: the classification is loaded whole from "
     "harvest/race_results.txt, which tools/f1db_fetch.py rewrites, and there "
     "is no curated path for a classification entry as there is for a winner, "
     "a pole or a fastest lap. A hand-written row would be overwritten at the "
     "next fetch. verify.py pins the pair by identity, so a third orphan "
     "qualifying row fails the build.",
     "Closes when F1DB's classification for 2011 round 1 carries the two DNQ "
     "rows, which the next fetch would pick up; or by a curated-entry "
     "mechanism with its own source column, if a second case appears."),
    (15, "session-timetable", "sessions", "the weekend timetable, checked against one source only",
     "open",
     "The start time of every 2026 session is held from formula1.com's race "
     "pages and reproduced from them by machine. The FIA publishes the same "
     "timetable for each event as a document, and this database has not yet "
     "read those documents, so a start time here has one source behind it "
     "where most figures have two.",
     "sessions carries {{fig:sessions}} rows read from formula1.com's per-event pages "
     "(LV-02, #91), whose schema.org markup states each start in UTC; the "
     "review of #91 reproduced all 115 it then held from that markup. verify.py holds the "
     "structure - the five sessions a sprint flag implies, their order, and "
     "the race's local day against races.date_to - but no non-race start is "
     "constrained by anything independent of the source it came from. The "
     "FIA's per-event 'Event & Timing Information' PDFs carry the same "
     "timetable and are the independent source; the project has no tool "
     "that reads them yet.",
     "Closes when a tool reads the FIA event timetable and verify.py compares "
     "every start against it, with a disagreement filed in discrepancies."),
    (16, "cost-cap-indexation", "regulation_limits.cost_cap_usd", "the cost cap after Indexation",
     "open",
     "The cost cap shown for each year is the figure the FIA Financial "
     "Regulations state before Indexation. Those regulations adjust it for "
     "inflation in 2023 to 2025 and from 2027, and the adjusted figures are "
     "not held here.",
     "The 2023-2025 issues (18 and 25 read) and Section D issue 07 each set "
     "the cap as adjusted, where applicable, for Indexation, with the rate "
     "communicated by the Cost Cap Administration by Determination rather "
     "than written in the regulations. Section D's Indexation does not reach "
     "2026, so the 2026 figure is final; the 2027 one cannot be known until "
     "2026 inflation is determined, and the rate to 30 June 2027 can raise "
     "it. The stored values are the regulations' own figures, which "
     "verify.py and the 2026 regulation_changes prose agree on.",
     "Closes when the indexed figure for each indexed year is read from an "
     "FIA Determination or an FIA statement of the adjusted cap, and stored "
     "beside the base."),
    (17, "career-figure-no-named-source", "drivers.*_external",
     "a typed career figure that no named source gives",
     "open",
     "Maria de Villota tested for Marussia in 2012 and never entered a "
     "championship race. The career wins and poles once typed for her came "
     "from reference records nobody named, and F1DB, the source every other "
     "typed figure was checked against, holds only drivers who entered, so "
     "no second figure is held to compare hers with. Her totals counted from "
     "the race records are unaffected.",
     "PM-57 (#624). Every career figure typed into data/drivers.py was "
     "checked against a named source that publishes that figure: F1DB's own "
     "career totals (harvest/f1db_driver_totals.txt), or where F1DB differs "
     "a second one (RESOURCED_ELSEWHERE). Where one matched, the figure "
     "cites it. These two - de-villota's wins and poles, both 0 - have no "
     "F1DB driver to be checked against and no other named source, so the "
     "build removes them (NULL, not established) rather than leave a figure "
     "no source stands behind. CAREER_FIGURES_NO_SOURCE lists them and the "
     "build refuses any other.",
     "Closes when a named, classified source publishes a career total for "
     "her, and that figure is read and cited."),
    (18, "qualifying-format-before-1996", "qualifying_formats",
     "how the grid was set before 1996",
     "open",
     "How qualifying worked before 1996 is not recorded here. The grids "
     "themselves are, race by race; what is missing is the rule that set "
     "them - how many sessions, and which time counted - season by season "
     "from 1950 to 1995.",
     "WK-01 (#186). qualifying_formats starts in 1996 because that is the "
     "first change Formula 1's own history of qualifying formats dates: the "
     "single one-hour session of that season. For the years before, the "
     "article gives one pattern, with exceptions it places by decade but "
     "not by year, so it cannot bound a period, and no row "
     "was written for any part of the span. The FIA's Sporting Regulations "
     "read for this table begin with 1997.",
     "Closes when a source that states the format season by season - the "
     "FIA's yearbooks or its Sporting Regulations for those years - is read "
     "for 1950 to 1995 and each span is written as a row."),
    (19, "qualifying-107-before-2009", "qualifying_formats.rule_107",
     "whether the 107% rule applied in 1996 and 1999",
     "open",
     "For 1996 and 1999 this database does not say whether a driver outside "
     "107 per cent of the pole position time could be kept off the grid: the "
     "column is empty rather than guessed. The seasons either side of 1999 "
     "had the rule.",
     "WK-01 (#186), narrowed by WK-07 (#642). rule_107 is read only from the "
     "FIA Sporting Regulations. The issues of 1997, 1998 and 2000 to 2002 set "
     "the limit, those of 2003 to 2010 do not, and every issue read from 2011 "
     "does. No issue of 1996 or 1999 was found, on fia.com or in the Internet "
     "Archive's copies of it. Those two periods rest on Formula 1's history "
     "of qualifying formats, which does not mention the rule, and hold NULL.",
     "Closes when the Sporting Regulations for 1996 and 1999 are read and "
     "each row's rule_107 is set from them."),

    (20, "circuit-article-sudschleife", "circuits.article",
     "which Wikipedia article describes the Nurburgring Sudschleife",
     "position",
     "The Nurburgring's southern loop is held in the register for a race "
     "that did not count towards the championship, so no list of "
     "championship circuits names an article for it, and none is guessed.",
     "VD-47 (#420). Every other circuit is mapped to its Wikipedia article "
     "by the List of Formula One circuits, matched on country, seasons and "
     "races held rather than on the name (tools/circuit_articles.py). The "
     "Sudschleife held no championship Grand Prix - the 1960 German Grand "
     "Prix run on it was a Formula Two race - so the list does not carry "
     "it, and a source that does is what the ruling of 2026-09-24 asks for. "
     "Wikipedia has no article of its own for it: the title redirects into "
     "a section of the Nurburgring article, the same article the list gives "
     "the Nordschleife and the GP-Strecke. A redirect found by trying a "
     "title is a name match, which is the thing the mapping refuses.",
     "A source that names the article for this circuit - a list of "
     "circuits beyond the championship, or the Nurburgring article's own "
     "account of its layouts read as one. Until then this is the position, "
     "not an omission: CIRCUIT_ARTICLE_GAPS declares it and verify.py "
     "fails on any circuit neither mapped nor declared."),

    (21, "f1db-layout-unchecked", "races.f1db_layout_id",
     "which of a circuit's F1DB layouts a race ran",
     "open",
     "The outline drawn for a race is the layout F1DB says it ran. Where this "
     "database knows the length raced that year, F1DB's length for the layout "
     "must agree within 150 metres, and a difference of ten metres or a turn "
     "must be on the record. Where it holds only the current figures, or where "
     "another layout of the circuit differs from this "
     "database's figures by less than that, or is on the record already, F1DB's "
     "choice is taken as given, not checked.",
     "AF-06 (#277). races.f1db_layout_id is F1DB's own circuitLayoutId, "
     "refreshed with the calendar, so it is trusted rather than established. "
     "verify.py holds the circuit the layout belongs to, and where "
     "v_race_venues reads 'as raced' it holds F1DB's length for the layout "
     "to the register's within 0.15 km, and holds every length 10 metres "
     "or more and every turn count one or more from the register's to its "
     "row in discrepancies (AF-05). Nothing else constrains it: an "
     "outline no race names is skipped by build.py, not refused. A race at "
     "a circuit with no layout timeline here ('current layout') is not "
     "reached by either check, so Montreal's six layouts could swap "
     "unseen. Where they do reach, two F1DB layouts swap unseen where the "
     "second gives nothing that is not on record for the same row of the "
     "timeline, as among spa-francorchamps-2 to -4, spielberg-1 and -2, "
     "marina-bay-1 to -3 and zandvoort-2 and -3, and "
     "as monza-5 and monza-6 or catalunya-4 and -5 do. A race of the season "
     "being run is held only to the 0.15 km, and a new difference there is a "
     "warning. races_affected counts the completed races "
     "neither check would stop from naming another layout of the same "
     "circuit; a race at a circuit F1DB draws once is held by the circuit "
     "alone.",
     "Extending the layout timelines (known_gaps #7) brings a circuit's "
     "races under both checks, and dividing a row that covers two lengths "
     "takes its readings off the record; a figure that tells layouts of nearly "
     "one length apart - the turns, or the years each layout was raced, read from a "
     "source other than F1DB - would close the rest."),
    (22, "tie-break-before-2009", "tie_breaks",
     "how a tie on points was settled before 2009",
     "open",
     "How a tie on points at the end of a season was settled before 2009 is "
     "not recorded here, so where a title before then could have finished "
     "level, the season page does not say who the tie would have favoured, "
     "and a race page does not say its round settled a title a tie could "
     "still have decided.",
     "AF-137 (#1143). tie_breaks is read only from the FIA's Sporting "
     "Regulations, and the earliest issue read is 2009's, whose Article 7.2 "
     "counts first places, then second places, and so on. The issues of "
     "1997, 1998 and 2000 to 2008 have since been found, for the weekend's "
     "limits (WK-07, #642), and were not read for this article, so no row "
     "covers the seasons before 2009.",
     "Closes when the Sporting Regulations for the seasons before 2009 are "
     "read and each span of them is written as a row."),
    (23, "pit-stop-not-listed", "pit_stops.stop_number",
     "a pit stop numbered in Formula 1's own pit stop summary but not listed in it",
     "open",
     "The pit stops shown are F1DB's. Formula 1's own pit stop summary "
     "numbers some stops it does not list, and at each race named here F1DB "
     "held the same rows as that summary, numbering included, when the two "
     "were last compared. At the 2026 Dutch "
     "Grand Prix, red-flagged on its opening lap according to Wikipedia, no "
     "driver's first stop is listed, so the race's stops begin at stop 2; "
     "the Italian Grand Prix read the same until F1DB listed its first stops. "
     "At the 2025 Monaco Grand Prix and the "
     "2026 Australian, Monaco, Barcelona-Catalunya, British, Bahrain and "
     "Mexico City Grands Prix, one or more drivers' stops skip a number in "
     "the same way. A stop that is not listed is not held here, and none is "
     "filled in from a source that may not be passed on.",
     "LV-18 (#1376). F1DB v2026.20.0's pit-stops.yml for 2026 round 12 "
     "(12-netherlands) and round 13 (13-italy) holds no stop 1 for any "
     "driver: every driver's first row is numbered 2 or later, and F1DB's "
     "main branch read the same on 2026-11-18. formula1.com's pit stop "
     "summary for each race (results/2026/races/1292/netherlands and "
     "1293/italy, read 2026-11-18) is the same: no row numbered 1, and "
     "Colapinto at Zandvoort listed at stops 3 and 4 only, as here. So F1DB "
     "reproduces the official table rather than dropping rows from it. "
     "According to the English Wikipedia article on each race, Zandvoort was "
     "red-flagged at the end of the opening lap and Monza at the end of lap "
     "3. F1DB v2026.21.0, read 2026-11-22 (AF-186, #1443), lists a stop 1 at "
     "Monza for 21 drivers, on lap 3, each between 30:39 and 30:47 in the "
     "pit lane, and still none at Zandvoort; formula1.com's summary for "
     "Monza was not read again. No official source was read for the suspensions: the FIA's documents "
     "page returned an error, and neither formula1.com results page mentions "
     "them. Jolpica, licence class no, holds a stop 1 for 21 drivers at each "
     "race - on lap 2 at Zandvoort, every one over 26 minutes in the pit "
     "lane, and on lap 3 at Monza, every one over 30 minutes - which reads as "
     "the cars entering the pit lane under the red flag. F1DB's rows for the "
     "2024 Japanese and Monaco Grands Prix, both red-flagged on lap 1, do "
     "hold each car's red-flag entry to the pit lane as stop 1, with the "
     "wait in its time, so leaving one out is not a rule of F1DB's. "
     "LV-19 (#1402) read formula1.com's pit stop summary on 2026-11-18 for "
     "the seven other races where a driver's F1DB stops skip a number - 2025 "
     "round 8 (results/2025/races/1261/monaco) and 2026 rounds 1, 6, 7, 9, "
     "16 and 19 (races/1279/australia, 1286/monaco, 1287/barcelona-"
     "catalunya, 1289/great-britain, 1308/bahrain and 1298/mexico) - and "
     "compared all nine races with F1DB row by row. Each official table "
     "holds the same rows as F1DB, with the same stop numbers, laps and "
     "times, and skips the same numbers: Russell's stop 1 at Monaco in 2025; "
     "in 2026 Stroll's stop 3 in Australia, Bortoleto's 3 and Perez's 2 at "
     "Monaco, Albon's 3 at Barcelona-Catalunya, Hadjar's 2 at the British "
     "Grand Prix, Perez's 2 in Bahrain, and Hulkenberg's 2, Perez's 3 and 4 "
     "and Hirakawa's 3 and 4 in Mexico City. At each of those seven, the "
     "official Total column at the next listed stop exceeds the listed "
     "stops' times, by between 19.5 seconds and 38 minutes, so the summary "
     "counts in its total a stop it does not list. Why each was left out "
     "was not read. A race this gap's measure comes to count after "
     "2026-11-18 has not been read against the official table.",
     "Closes when F1DB, or the official pit stop summary it follows, lists "
     "the stops it numbers - a refresh then takes them, this gap's measure "
     "falls to none and verify.py requires the row closed - or when a source "
     "that may be passed on holds them. Never by typing in Jolpica's rows."),
    (24, "circuit-register-unread", "circuits.source",
     "circuit facts no page a circuit cites gives",
     "open",
     "A circuit raced in 2019 or later cites formula1.com's page for its "
     "latest race weekend when this was read, and its length is the one that "
     "page gives. A circuit last raced before then cites a dated revision of "
     "its Wikipedia article, and its length and number of turns are the "
     "article's. The pages do not give everything a circuit's row holds: "
     "formula1.com's gives no number of turns, three articles give none "
     "either (Caesars Palace, Pescara and Monsanto), and neither kind of page "
     "gives the direction, the type of circuit or the official name. Those "
     "are the values the register held before the pages were read, and were "
     "not checked against the page the row cites.",
     "CR-111 (#1184), ruled 2026-11-16: formula1.com for the circuits it "
     "describes, each circuit's Wikipedia article for the rest, every value "
     "read again against the page it will cite. On 2026-11-22 formula1.com's "
     "race pages were found for every circuit raced from 2019 and read for "
     "their length (data/circuits.py CIRCUIT_SOURCES); three changed - the "
     "Red Bull Ring 4.318 to 4.326 km, the Madring 5.474 to 5.414 km and "
     "Marina Bay 4.940 to 4.927 km. The pages tried for 2013 and earlier "
     "seasons gave no circuit facts, so the other circuits were read against "
     "a revision of their article, for the layout ARTICLE_LAYOUTS names, and "
     "most of the values that changed were turns. CR-130 (#1437), ruled "
     "2026-11-30: a value the cited page does not give keeps the register's, "
     "declared here and in data/circuits.py (NOT_ON_PAGE for the three "
     "articles), rather than being set NULL or cited to another page; and the "
     "facts artefact rebuilds the rows citing an article from F1DB, as it "
     "does the race rows that cite one.",
     "Closes when a page a circuit's row may cite gives these values and "
     "they are read against it. Never by citing the page for a value it "
     "does not hold."),
    (25, "constructor-lineage-not-researched", "constructors.lineage_chain",
     "which constructors were one racing operation under another name",
     "open",
     "{{fig:constructors_unchained}} of the {{fig:constructors}} constructors "
     "are in no lineage chain, because none has been worked out for them. "
     "That does not say the team raced under one name throughout: where this "
     "database says so, the team has a chain of its own with one step in it. "
     "A constructor with no chain may have raced under another name before or "
     "after, and the blank does not say whether it did.",
     "DA-33 (#652), scoped 2026-10-15: declare what the NULL means rather than "
     "generate a chain of one for every constructor, which would claim that "
     "each never changed identity, a fact nobody has sourced. The chains are "
     "written in data/teams.py: LINEAGE, and the chain ids CONSTRUCTORS "
     "carries. The constructors admitted from NEW_CONSTRUCTORS "
     "(data/results.py) and from F1DB's register (F1DB_CONSTRUCTORS) are "
     "given none, so one of those is in a chain only where a LINEAGE period "
     "names it, as Midland, Spyker and Frank Williams Racing Cars are. When "
     "this was filed, on 2026-12-24, two with no chain had a note naming "
     "another constructor they had been: Leyton House, the renamed March "
     "team, and Footwork, the same operation as Arrows (#1600).",
     "Closes when every constructor is in a chain a source supports. F1DB "
     "publishes a chronology for some constructors, which tools/f1db_fetch.py "
     "does not read; it is the first place to look. A constructor F1DB gives "
     "no chronology is not thereby shown to have had one identity."),
    (26, "weekend-limits-before-1997", "regulation_limits",
     "the weekend's limits before 1997 and in 1999",
     "open",
     "The rules for a race weekend - how much of the distance a car must "
     "cover to be classified, and the 107 per cent limit in qualifying - are "
     "given here from 1997, with 1999 missing. 1997 is where the reading "
     "starts; when either rule began is not established here. The number of tyre sets a driver "
     "may use starts at 2005, because the rules read before that counted "
     "single tyres.",
     "WK-07 (#642). The limits are read only from the FIA's Sporting "
     "Regulations, season by season. No issue before 1997's and none for "
     "1999 was found, on fia.com, on the FIA's older document server, in its "
     "historic database (whose Formula One section holds only Technical "
     "Regulations) or in the Internet Archive's copies of fia.com. Secondary accounts date the 107% "
     "rule from 1996; no FIA text read here does.",
     "Closes when the Sporting Regulations for 1999, and for the seasons "
     "before 1997, are read in the FIA's own text and each limit's span is "
     "extended or a row is added."),

    (27, "circuit-gallery-photographs", "article_images.circuit_id",
     "photographs of the circuits Wikimedia Commons has nothing usable of",
     "open",
     "{{fig:circuits_without_gallery}} of the {{fig:circuits}} circuits have "
     "no gallery of photographs. For most, what Wikimedia Commons files under "
     "the circuit is of cars, people and race meetings, or there is nothing, "
     "or there is a photograph of the place that the rules used here cannot "
     "tell from those. The one photograph of Baku that passes them is "
     "already at the head of its page. The others have no article about the circuit as a whole to find "
     "its photographs by, or share one set of them with another circuit.",
     "AF-97 (#978). The gallery takes files filed directly under the Commons "
     "category the circuit's own Wikidata item names, whose name names the "
     "circuit and which Commons files under nothing but places, parts of a "
     "circuit and dates (data/harvest.py, The circuit gallery). It fails "
     "closed: some circuits here have a photograph on Commons that a person "
     "would accept and a rule cannot, such as a grandstand filed as "
     "'Grand Stand' at Lusail, 'Nivelles circuit' where the circuit's names "
     "all say Nivelles-Baulers, or a view of Jeddah's that is a PNG. The Nurburgring's two circuits carry one "
     "Wikidata item; Commons keeps the Nordschleife a category of its own, "
     "which is taken, and keeps the GP-Strecke none. "
     "harvest/circuit_gallery.log gives the reason for every file, and "
     "CIRCUIT_GALLERY_NONE names every circuit.",
     "Closes circuit by circuit as Commons files a photograph the rules "
     "admit and the harvest is rerun (tools/wikimedia_images.py --route "
     "circuit_gallery); verify.py fails while CIRCUIT_GALLERY_NONE and the "
     "database disagree about which circuits have none."),
]

# known_gaps.races_affected, measured rather than typed (DA-16, #210).
#
# It was typed, and it said 0 on twelve of the twenty rows - including the winning
# chassis gap, whose own description counted 287 races without one, and the
# lap timing gap, which covers every race. A 0 is a claim that no race is
# affected, so a typed one is only ever the figure nobody checked.
#
# Each entry is a query returning the number of races the gap touches, run
# by build.py to fill the column and re-run by verify.py against it. A gap
# with no entry holds NULL: either it is not counted in races - a photograph,
# a circuit's shape, a fee - or no query here can yet say which races it
# touches (the pole car, the layout as raced, qualifying detail), and a count
# nobody can reproduce is the thing this replaced. verify.py fails an open
# or position gap that measures 0 - the gap has closed, or its query has
# stopped finding it - and a closed one that measures anything else.
_RUN = "SELECT r.id FROM races r WHERE r.status = 'completed'"

# Every race that names an F1DB layout at a circuit with a timeline: its row of
# the timeline, that row's figures and F1DB's.
_LAYOUT_RAN = """SELECT r.id AS race_id, l.id AS lid, l.length_km AS our_length_km,
           l.turns AS our_turns, o.length_km, o.turns
      FROM races r JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
      JOIN circuit_layouts l ON l.circuit_id = r.circuit_id
       AND CASE WHEN r.layout_key IS NOT NULL THEN l.layout_key = r.layout_key
           ELSE l.by_year = 1 AND r.year BETWEEN l.from_year
                AND COALESCE(l.to_year, 9999) END"""


def _swap_unseen(field, apart):
    """SQL: naming layout x for race r, in place of its own o, leaves F1DB's
    readings of `field` against the race's timeline row `h` as they are on
    file. A swap is seen where it brings a reading no race of the row gives,
    before the season being run, where verify.py only warns of one. The race's
    own reading counts as given: it is on file either way, and verify.py only
    warns of one that has gone."""
    return f"""NOT (h.our_{field} IS NOT NULL AND x.{field} IS NOT NULL
                   AND ROUND(ABS(x.{field} - h.our_{field}), 3) >= {apart}
                   AND NOT EXISTS (SELECT 1 FROM ran k WHERE k.lid = h.lid
                                   AND k.{field} = x.{field})
                   AND r.year <
                    (SELECT MAX(year) FROM races WHERE status = 'completed'))"""


GAP_RACES = {
    # a race won in a car nobody here can name
    "winning-chassis": f"""SELECT COUNT(*) FROM ({_RUN}) r WHERE EXISTS (
        SELECT 1 FROM race_entries e WHERE e.race_id = r.id
        AND e.finish_position = 1 AND e.chassis_id IS NULL)""",
    # a run race with no lap in the table - every one, by design
    "lap-timing": f"""SELECT COUNT(*) FROM ({_RUN}) r WHERE NOT EXISTS (
        SELECT 1 FROM laps l WHERE l.race_id = r.id)""",
    "race-timing": f"""SELECT COUNT(*) FROM ({_RUN}) r WHERE NOT EXISTS (
        SELECT 1 FROM race_timing t WHERE t.race_id = r.id)""",
    # a settled race - not the season in progress, which the pole and
    # fastest-lap refresh may simply not have reached - with no fastest lap
    "fastest-lap-2021-belgian-gp": f"""SELECT COUNT(*) FROM ({_RUN}
        AND r.year < (SELECT CAST(value AS INTEGER) FROM meta
                      WHERE key = 'current_season')) r
        WHERE NOT EXISTS (SELECT 1 FROM race_entries e
                          WHERE e.race_id = r.id AND e.fastest_lap = 1)""",
    # a race whose qualifying sheet names a driver its classification omits
    "107-per-cent-2011-australian-gp": f"""SELECT COUNT(*) FROM ({_RUN}) r
        WHERE EXISTS (SELECT 1 FROM qualifying q WHERE q.race_id = r.id
            AND NOT EXISTS (SELECT 1 FROM race_entries e
                WHERE e.race_id = q.race_id AND e.driver_id = q.driver_id))""",
    # a race whose F1DB layout could be swapped for another of its circuit's
    # and pass: not reached by the length check, or within its 0.15 km of
    # another layout with the readings on file unchanged - verify.py's two
    # checks, read the other way round
    "f1db-layout-unchecked": f"""WITH ran AS ({_LAYOUT_RAN})
        SELECT COUNT(*) FROM ({_RUN}) q
        JOIN races r ON r.id = q.id
        JOIN v_race_venues v ON v.race_id = r.id
        JOIN circuit_outlines o ON o.f1db_layout_id = r.f1db_layout_id
        LEFT JOIN ran h ON h.race_id = r.id
        WHERE EXISTS (SELECT 1 FROM circuit_outlines x
            WHERE x.circuit_id = r.circuit_id AND x.f1db_layout_id <> o.f1db_layout_id
              AND (v.figures <> 'as raced'
                   OR ((v.length_km IS NULL OR o.length_km IS NULL OR x.length_km IS NULL
                        OR ABS(x.length_km - v.length_km) <= 0.15)
              AND {_swap_unseen("length_km", 0.01)}
              AND {_swap_unseen("turns", 1)})))""",
    # a race where a driver's F1DB stops skip a number: a stop the official
    # summary numbers and does not list - every driver's stop 1 at 2026
    # round 12, one or more drivers' at seven other races (LV-19); round 13's
    # stop 1 rows arrived with F1DB v2026.21.0 (AF-186)
    "pit-stop-not-listed": """SELECT COUNT(*) FROM races r WHERE EXISTS (
        SELECT 1 FROM pit_stops p WHERE p.race_id = r.id AND p.source = 'f1db'
        GROUP BY p.driver_key
        HAVING MAX(p.stop_number) <> COUNT(DISTINCT p.stop_number))""",
    # a weekend whose timetable rests on formula1.com's page alone
    "session-timetable": """SELECT COUNT(*) FROM races r
        WHERE EXISTS (SELECT 1 FROM sessions s WHERE s.race_id = r.id)
          AND NOT EXISTS (SELECT 1 FROM sessions s WHERE s.race_id = r.id
              AND s.source NOT LIKE 'https://www.formula1.com/%')""",
}

# Shared fastest laps the season tables render as ONE name. harvest/poles.txt
# is read from the season summary tables, and where two or three drivers set
# the same time those tables can carry a single driver, so the other names
# were lost before the row was written. Each entry names the single driver
# the harvest holds - load_poles() refuses an override whose row has changed,
# so a re-harvest that fixes the cell fails loudly and the entry is removed
# rather than silently doubling - then the shared reading, the race article
# that establishes it, and why.
#
# Found from the outside in. The reference record gave Brabham 12 fastest
# laps against 11 in the race data and Phil Hill 6 against 5, and F1DB named
# Hill at Spa 1960 where the harvest named Brabham. The 1960 Belgian Grand
# Prix article credits Brabham, Ireland and Hill jointly at 3:51.9, which
# closes Hill. The 1969 Canadian Grand Prix article credits Brabham with the
# 1:18.1 that both harvests credit to Ickx: both are true of the same time,
# and the share closes Brabham without moving Ickx off his reference 14.
# The third was found the other way round, once the F1DB fetch kept every
# row of a tie (PD-53): F1DB credits Ascari and González jointly at Monza in
# 1952, the harvest Ascari alone, and the race article sides with F1DB.
# build.py records each as a resolved row in `discrepancies`.
#   (year, round): (name the harvest holds, shared names, source, why)
SHARED_FASTEST_LAPS = {
    (1960, 5): (
        "Jack Brabham", "Jack Brabham / Innes Ireland / Phil Hill",
        "https://en.wikipedia.org/wiki/1960_Belgian_Grand_Prix",
        "Three drivers lapped in 3:51.9 and the race article credits all "
        "three; the season table the harvest read carries Brabham alone. "
        "Restoring the share takes Phil Hill to the 6 fastest laps of his "
        "reference record and Innes Ireland to his 1. Brabham is unchanged."),
    (1969, 9): (
        "Jacky Ickx", "Jacky Ickx / Jack Brabham",
        "https://en.wikipedia.org/wiki/1969_Canadian_Grand_Prix",
        "Ickx on lap 30 and Brabham on lap 62 both lapped in 1:18.1. The "
        "season table and F1DB credit Ickx; the race article credits Brabham. "
        "The share takes Brabham to the 12 fastest laps of his reference "
        "record and leaves Ickx on his 14."),
    (1952, 8): (
        "Alberto Ascari", "Alberto Ascari / Jose Froilan Gonzalez",
        "https://en.wikipedia.org/wiki/1952_Italian_Grand_Prix",
        "Ascari and González both lapped in 2:06.1. The race article credits "
        "both, and its classification gives Ascari half a point for a shared "
        "fastest lap; F1DB credits both too. The season table the harvest "
        "read carries Ascari alone. Restoring the share takes González to "
        "the 6 fastest laps his career infobox and F1DB both give, and leaves "
        "Ascari unchanged."),
}

# The shares above whose added names build.py inserts an entry for when it
# reads the poles harvest (stage 17), ahead of the classification. That is
# how these two were built when race_entries ids were promised stable, and
# their rows keep the ids they were given. Every share added since waits for
# the classification to create the entry and credits that row, so restoring
# a share moves no id (DA-39). Nothing is added here.
SHARED_FASTEST_LAPS_INSERTED = {(1960, 5), (1969, 9)}

# Races where F1DB names a different fastest-lap setter from the harvest and
# the disagreement has been LOOKED AT. build.py records every such race in
# `discrepancies`; an entry here replaces the generic open assessment with
# what the check found, and says whether the row is still open. A race not
# listed here stays open with the generic text.
#   (year, round): (status, status_note, assessment)
# status is open, resolved or explained; the note is the short phrase saying
# how, and None where the status says it all (DA-09).
FASTEST_LAP_DISAGREEMENTS = {
    (1970, 1): (
        "open", "sources differ, reference record favours the stored value",
        "The harvest credits Brabham alone with the 1:20.8; F1DB credits "
        "Surtees and Brabham both, as a shared fastest lap (until PD-53 the "
        "fetch kept only the first row of a tie, so this read as Surtees "
        "alone). The race article credits Brabham and footnotes that some "
        "sources credit both, so this is a real disagreement between sources "
        "and stays open. The single-name reading is kept because the reference "
        "record sides with it: Surtees's total is 10 on formula1.com and in "
        "his career infobox, and the hand-entered 11 was already corrected to "
        "10 on that evidence (CORRECTIONS). That is a reason to prefer one "
        "reading, not proof the other is wrong. "
        "Source: https://en.wikipedia.org/wiki/1970_South_African_Grand_Prix"),
    (1953, 5): (
        "open", "sources differ",
        "The harvest credits Fangio alone with the 2:41.1; F1DB credits Fangio "
        "and Ascari both, as a shared fastest lap. The race article credits "
        "Fangio and footnotes that some sources credit Ascari with an equal "
        "fastest lap, so this is a real disagreement between sources and stays "
        "open. It is the race behind Ascari's open career row: F1DB's 13 "
        "fastest laps for him against the 12 of his career infobox and the "
        "race records (RESOURCED_ELSEWHERE). "
        "Source: https://en.wikipedia.org/wiki/1953_French_Grand_Prix"),
}

# Where F1DB's race result and its own session sheets contradict each other
# about how a driver's weekend ended (PM-62, #716). Found by the review of
# #714, which loaded the pre-qualifying sheets beside the race results. The
# build reads every entry against the sheets and stops on a contradiction not
# declared here, or a declaration the rows no longer bear out. A
# contradiction is one of three things:
#   - a DNPQ in the race result, beside a qualifying row that weekend, which
#     says he went through pre-qualifying (the sheets read DNQ);
#   - a place on the pre-qualifying sheet, no qualifying row, and a driver
#     below him who went through - the order verify.py holds, which a
#     declaration here explains (the sheets have him through, then read no
#     result);
#   - otherwise, a row on the pre-qualifying sheet and no qualifying row,
#     beside a race result that is neither DNPQ nor an exclusion (the sheets
#     read DNPQ).
# Each is one source against itself, and the stored values stay F1DB's as
# published: the race result and the sheets are both held, and the row says
# which a second source sides with. Worth reporting upstream.
#
# Two more were declared here until F1DB v2026.21.0 corrected both, each the
# way the race article read it (AF-186, #1443): Gianfranco Brancatelli at
# Monaco in 1979, DNPQ in the race result, has no qualifying row now; Alex
# Caffi at the Hungaroring in 1991, DNQ there with no qualifying row, is DNPQ.
#   (year, round, driver_id): (status, status_note, assessment)
_F1DB_RACES = "https://github.com/f1db/f1db/tree/main/src/data/seasons/"
SESSION_SHEET_DISAGREEMENTS = {
    (1990, 6, "moreno"): (
        "explained", "went through pre-qualifying, excluded in qualifying",
        "F1DB's pre-qualifying sheet has Moreno third, inside the four who "
        "went through, and its qualifying sheet has no row for him: by the "
        "sheets alone he went through and then has no result, placed above "
        "Aguri Suzuki, who qualified, which is why verify.py declares his "
        "place as published. The race result explains it: DSQ, for a push "
        "start. "
        "The race article says he was disqualified for receiving a push start "
        "in qualifying, and its qualifying table lists him as excluded after "
        "a first-session 1:21.142. F1DB holds no qualifying row for him, and "
        "no reading is wrong. "
        "Source: " + _F1DB_RACES + "1990/races/06-mexico (race-results.yml, "
        "pre-qualifying-results.yml and qualifying-results.yml); "
        "https://en.wikipedia.org/wiki/1990_Mexican_Grand_Prix"),
}

# Where F1DB's race result and its own starting-grid sheet put a driver in two
# places on one grid, found by holding the race records' best grid to the best
# F1DB publishes (PD-45, #520). The build stores the race result's `grid` and
# does not read the grid sheet; the qualifying sheet, which it does hold, puts
# both men where the grid sheet does, and F1DB records no grid penalty for
# either. So the build holds each declaration to those two rows - the stored
# grid and the qualifying place must be the ones named here, or it stops.
# Twenty other entries differ between the two files and move no driver's best
# grid; they are PM-107 (#1613).
#   (year, round, driver_id): (the race result's grid, the sheets' place,
#                              status, status_note, assessment)
_SPA_1950 = (
    "F1DB's race result starts {name} {ours} and its starting-grid sheet {theirs}, "
    "the place its qualifying sheet gives him too, with a lap of {lap}. Its "
    "race result has Eugène Chaboud and Toni Branca the other way round from "
    "both sheets, and F1DB records no grid penalty for either. Wikipedia's "
    "race article is divided the same way: {ours} in its race table, "
    "{theirs} in its qualifying table. The race result's figure is kept as "
    "F1DB publishes it. "
    "Source: " + _F1DB_RACES + "1950/races/05-belgium (race-results.yml, "
    "starting-grid-positions.yml and qualifying-results.yml); "
    "https://en.wikipedia.org/wiki/1950_Belgian_Grand_Prix")
_SHEETS_SWAP = "F1DB's race result and grid sheet swap two drivers"
GRID_SHEET_DISAGREEMENTS = {
    (1950, 5, "toni-branca"): (
        11, 13, "open", _SHEETS_SWAP,
        _SPA_1950.format(name="Branca", ours="11th", theirs="13th", lap="5:45")),
    (1950, 5, "eugene-chaboud"): (
        13, 11, "open", _SHEETS_SWAP,
        _SPA_1950.format(name="Chaboud", ours="13th", theirs="11th", lap="5:13")),
}

# Where the best grid position in a driver's race records is not the best F1DB
# publishes for him (PD-45, #520). F1DB counts places on its starting-grid
# sheets; race_entries.grid is the slot the race result says the car started
# from, so the two part where a car placed on the grid did not start from it.
# verify.py holds each to exactly the pair named here, and refuses one that no
# longer differs.
#   driver_id: (the race records' best, F1DB's best, why)
BEST_GRID_DIFFERENCES = {
    "markus-winkelhock": (
        None, 22, "2007 round 10, his only race: 22nd on the grid sheet, "
        "and the race result starts him from the pit lane"),
    "monteiro": (
        14, 11, "2005 round 17: 11th on the grid sheet, and the race result "
        "starts him from the pit lane"),
    "sebastien-bourdais": (
        8, 4, "2008 round 14: 4th on the grid sheet, and the race result "
        "starts him from the pit lane"),
    "eugene-chaboud": (
        13, 10, "1950 round 6: 10th on the grid sheet, and the race result has "
        "his own car not starting and gives him no grid place in Etancelin's, "
        "which he shared"),
    "toni-branca": (
        11, 13, "1950 round 5, his best: F1DB's race result and grid sheet "
        "differ (GRID_SHEET_DISAGREEMENTS)"),
}

# Where a second source classifies a driver's race otherwise than F1DB's race
# result does, and the reading moves whether it is a start (DA-44, #753).
# Found as the two open `stored-total` starts rows below: each was one race
# read two ways, filed only against a career. Nothing in the data names the
# second reading, so the build cannot find these on its own; what it does is
# hold each declaration to the row - the entry must exist and carry the
# result named here, or the build stops - and file it on the race, where the
# race page shows it. The stored values stay F1DB's as published, as they do
# for SESSION_SHEET_DISAGREEMENTS: race_results.txt is written by
# tools/f1db_fetch.py alone, and no FIA classification read settles either.
#   (year, round, driver_id): (F1DB's position_text, the other reading,
#                              status, status_note, assessment)
_BELGIUM_2001 = (
    "F1DB's race result, which the race records follow, has {name} retiring "
    "with no lap completed, from his place on the original grid, which "
    "counts as a start. The race was stopped on lap five for Irvine's and "
    "Burti's accident, declared null and void, and run again from the start "
    "over 36 laps. {what} The race's Wikipedia article, citing the 2001 "
    "Formula One Annual, says the official results list Raikkonen, Irvine, "
    "Burti and Alonso as not having started, because each took part only in "
    "the voided race. The FIA's provisional race classification after 36 "
    "laps, and formula1.com's result, list none of the four - nor Heidfeld, "
    "who retired without completing a lap of the restarted race - beside "
    "13 classified and 4 not classified, so neither settles the reading. "
    "The race result is kept as F1DB publishes it. "
    "Source: https://en.wikipedia.org/wiki/2001_Belgian_Grand_Prix; "
    "https://web.archive.org/web/20050302104816/http://www.fia.com/resources/documents/1804534710__Belgium_Class_2001.pdf; "
    "https://www.formula1.com/en/results/2001/races/716/belgium/race-result")
_FAVOURS_DNS = "a second source favours a non-start"
# Three F1DB classifies at their place on the grid with no lap completed,
# found by reading every finishing position Jolpica-F1 reads otherwise
# (PM-06, #240). F1DB classifies no other car with no lap completed outside
# the 1957 and 1958 Indianapolis 500s.
_NO_LAP_CLASSIFIED = (
    "F1DB's race result, which the race records follow, classifies {name} "
    "{pos} with no lap completed and the reason '{why}', the same place he "
    "held on the grid. formula1.com's result, read on 2026-12-21, lists no "
    "row for him at all, classified or not. The race's Wikipedia article, "
    "citing formula1.com's page for the race as archived in {archived}, "
    "gives him retired, with no lap and the same reason, from {pos} on the "
    "grid.{what} Jolpica-F1 places him below every classified car. The race "
    "result is kept as F1DB publishes it. Source: {f1db} (race-results.yml); "
    "{f1com}; {wiki}")
_GIVES_RETIREMENT = "a second source gives a retirement"
RACE_CLASSIFICATION_DISAGREEMENTS = {
    (1985, 5, "piquet"): (
        "DNS", "DNF", "open", "a contemporary report favours a start",
        "F1DB's race result, which the race records follow, has Piquet DNS, "
        "with a transmission failure, from ninth on the grid, and "
        "formula1.com's results archive, read on 2026-10-09, gives him DNS "
        "with no laps. formula1.com's page for the same race as archived in "
        "February 2014, which the race's Wikipedia article cites, gave him "
        "retired on lap 0 with a transmission failure from ninth on the grid, "
        "which is a start, and so does the article. Alan Henry's report in "
        "Motor Sport, July 1985, says that in the race he succumbed to "
        "terminal gearbox problems on the opening lap. One race read two "
        "ways, and formula1.com has given both. The race result is kept as "
        "F1DB publishes it. Source: "
        "https://www.formula1.com/en/results/1985/races/486/canada/race-result; "
        "https://web.archive.org/web/20140218000549/http://www.formula1.com/results/season/1985/299/; "
        "https://www.motorsportmagazine.com/archive/article/july-1985/33/canadian-grand-prix-ferrari-command"),
    (2001, 14, "raikkonen"): (
        "DNF", "DNS", "open", _FAVOURS_DNS, _BELGIUM_2001.format(
            name="Raikkonen",
            what="He stopped in the first race with a transmission "
                 "failure and took no part in the second.")),
    (2001, 14, "irvine"): (
        "DNF", "DNS", "open", _FAVOURS_DNS, _BELGIUM_2001.format(
            name="Irvine",
            what="His Jaguar lost its right-hand wheels in the accident, and "
                 "he took no part in the second race.")),
    (2001, 14, "luciano-burti"): (
        "DNF", "DNS", "open", _FAVOURS_DNS, _BELGIUM_2001.format(
            name="Burti",
            what="He was taken to hospital after the accident and took no "
                 "part in the second race.")),
    (2001, 14, "alonso"): (
        "DNF", "DNS", "open", _FAVOURS_DNS, _BELGIUM_2001.format(
            name="Alonso",
            what="He retired from the first race with a broken gearshaft "
                 "and took no part in the second.")),
    (1987, 10, "streiff"): (
        "25", "DNF", "open", _GIVES_RETIREMENT, _NO_LAP_CLASSIFIED.format(
            name="Streiff", pos="25th", why="Accident", archived="November 2014",
            what=" Its account of the race says he collided with Palmer, "
                 "his team-mate, at the first of three starts, and was "
                 "missing from the third because Tyrrell had run out of "
                 "usable cars.",
            f1db=_F1DB_RACES + "1987/races/10-austria",
            f1com="https://www.formula1.com/en/results/1987/races/520/austria/race-result",
            wiki="https://en.wikipedia.org/wiki/1987_Austrian_Grand_Prix")),
    (1988, 14, "arnoux"): (
        "19", "DNF", "open", _GIVES_RETIREMENT, _NO_LAP_CLASSIFIED.format(
            name="Arnoux", pos="19th", why="Throttle", archived="January 2015",
            what="",
            f1db=_F1DB_RACES + "1988/races/14-spain",
            f1com="https://www.formula1.com/en/results/1988/races/540/spain/race-result",
            wiki="https://en.wikipedia.org/wiki/1988_Spanish_Grand_Prix")),
    (1993, 15, "de-cesaris"): (
        "18", "DNF", "open", _GIVES_RETIREMENT, _NO_LAP_CLASSIFIED.format(
            name="de Cesaris", pos="18th", why="Collision",
            archived="December 2014", what="",
            f1db=_F1DB_RACES + "1993/races/15-japan",
            f1com="https://www.formula1.com/en/results/1993/races/603/japan/race-result",
            wiki="https://en.wikipedia.org/wiki/1993_Japanese_Grand_Prix")),
}

# Reference fastest-lap totals for the three drivers a restored share above
# also names and whose rows in data/drivers.py carry no fastest-lap figure.
# With these, every name the shares credit sits under the same external
# cross-check that pins Brabham and Phil Hill; without them Ireland's 1,
# Ickx's 14 and González's 6 were asserted in the reasoning and checked by
# nothing.
#   driver_id: (fastest laps, source)
EXTERNAL_FASTEST_LAPS = {
    "ireland": (1, "https://en.wikipedia.org/wiki/Innes_Ireland"),
    "ickx": (14, "https://en.wikipedia.org/wiki/Jacky_Ickx"),
    "gonzalez": (6, "https://en.wikipedia.org/wiki/Jos%C3%A9_Froil%C3%A1n_Gonz%C3%A1lez"),
}

# The career figures typed into data/drivers.py came from reference records
# nobody named, and a claim is the value a SOURCE gave (PM-57, #624). So the
# build checks every one of them against F1DB's own published career totals,
# harvest/f1db_driver_totals.txt, and:
#   - where F1DB gives the same figure, the figure cites F1DB;
#   - where F1DB gives a larger one for a driver still racing, and the race
#     records have reached it, the typed figure was an earlier total and
#     F1DB's replaces it, with the typed one kept in `discrepancies`;
#   - where F1DB gives a different figure otherwise, a second named source
#     must be read and declared here, or the build fails;
#   - where F1DB holds no such driver, the figure is removed and
#     CAREER_FIGURES_NO_SOURCE names it, beside known gap 17.
# A declaration here keeps the typed figure, cites the source that gives it,
# and files F1DB's figure against it as an open disagreement: two named
# sources differ, and neither is an official one.
#   (driver_id, field): (the typed figure, the named source that gives it, why)
RESOURCED_ELSEWHERE = {
    ("ascari", "fastest_laps"): (
        12, "https://en.wikipedia.org/wiki/Alberto_Ascari",
        "His Wikipedia career infobox gives 12, which is also the count in the "
        "race records; F1DB's published total is 13. The difference is the "
        "1953 French Grand Prix: F1DB credits Ascari and Fangio jointly with "
        "the 2:41.1, while the race article credits Fangio and footnotes that "
        "some sources credit Ascari with an equal lap. Two sources read one "
        "lap differently, and neither is an official one. "
        "Source: https://en.wikipedia.org/wiki/1953_French_Grand_Prix"),
}

# Typed career figures no named source gives, removed by the build (known gap
# 17). The build refuses a removal not listed here, and a listing that did not
# happen.
#   (driver_id, field)
CAREER_FIGURES_NO_SOURCE = (
    ("de-villota", "wins"),
    ("de-villota", "poles"),
)

# Differences between a hand-entered career figure and the figure derived
# from the race records that are NOT explained by the gaps above. Declared
# here so that verify.py can assert no NEW unexplained difference appears:
# a regression fails the build, while these stay visible. Empty since the two
# it held - Brabham 12 v 11 and Phil Hill 6 v 5 - turned out to be the two
# shared fastest laps in SHARED_FASTEST_LAPS; the mechanism stays.
#   driver_id, field, assessment
DECLARED_DISCREPANCIES = [
]

# Where the register's seasons and the race records' differ and neither is
# wrong: each side is right about something, the driver page shows both
# (CD-22), and this puts the reason beside the fact, in `discrepancies`,
# rather than in a code comment no reader meets (CD-25). verify.py derives
# the pair it pins from these rows, so a third driver whose spans differ
# needs a row here before the build passes.
#   driver_id, field ('first_season' or 'last_season'), register value,
#   race-records value, why
EXPLAINED_SPANS = [
    ("cevert", "first_season", 1970, 1969,
     "The published 1970 is his Formula One debut, the Dutch Grand Prix in a "
     "March run by Tyrrell. The race records hold a 1969 entry: that year's "
     "German Grand Prix admitted Formula 2 cars alongside the Formula One "
     "field, and he drove a Tecno TF69, one of them, retiring with a gearbox "
     "failure. It was a championship race and he was entered, so the records "
     "count it and the published span does not. "
     "Source: https://en.wikipedia.org/wiki/1969_German_Grand_Prix"),
    ("alexander-rossi", "first_season", 2014, 2015,
     "The published 2014 comes from F1DB's entry lists, which name him as "
     "entered for two rounds that year for Marussia, the Belgian and Russian "
     "Grands Prix; he started neither, so the race records hold nothing for "
     "him until 2015, when he started five Grands Prix for the same team, by "
     "then Manor Marussia. His earlier seasons as a Caterham reserve carry no "
     "round and count for neither span. An entry is not a start. "
     "Source: https://github.com/f1db/f1db, seasons/2014/entrants.yml"),
]

# A driver who raced on more than one country's licence (PM-72). The
# `nationality` column holds one country, so it holds the one formula1.com's
# results give, and the other licence is filed in `discrepancies` as an
# explained row: neither country is wrong. verify.py holds a driver's country
# to F1DB's, bar the exceptions build.py's COUNTRY_EXCEPTIONS declares for
# drivers.nationality, and for a driver here F1DB may give either of the two.
# (driver, the nationality held, the other licence's country, why.)
NATIONALITY_READINGS = [
    ("gachot", "France", "Belgium",
     "He raced on a Belgian licence through 1991, while carrying a French "
     "passport, and on a French one from 1992. The register gave him as "
     "Belgian. Formula1.com gives him as French in its standings for 1991 as "
     "well as 1992, and F1DB's register gives France, so the one country this "
     "column can hold is France. "
     "Sources: https://www.formula1.com/en/results/1991/drivers, "
     "https://www.formula1.com/en/results/1992/drivers, "
     "https://en.wikipedia.org/wiki/Bertrand_Gachot"),
]

# Where a record WK-12 added gives another figure than Wikipedia's List of
# Formula One driver records (revision 1384674133) or List of Formula One
# constructor records (revision 1384670102) gave when they were read on
# 2026-11-09, with the 2026 Sao Paulo Grand Prix the last race in both. The
# lists are the checklist, never the source: the record is computed from the
# race records, and a figure the list gives otherwise is filed here rather
# than picked between (WK-08's ruling, #643). Where they agreed - the most
# entries before a first podium and before a first points finish, and the
# most without either - there is no row.
#
# WK-14's six were read the same day, against the driver list at the same
# revision and the constructor list at revision 1384688527. Five agree on
# figure and holder: the most drivers' titles with one constructor, the
# drivers' titles by constructor, the fewest and most seasons before a first
# title, and the largest gap between two drivers' titles. Where a title is
# credited otherwise, RECORDS_LIST_CREDITS below has the row.
#
# WK-15's nine were read on 2026-11-11 against the constructor list at the
# same revision, 1384688527, still the latest that day and still ending at
# the 2026 Sao Paulo Grand Prix, as the database then did. Six agree on figure
# and holder: the most one-twos in a season and in a row, the most fastest
# laps in a season and in a row, the most podiums in a season and the most
# without a win. The three below do not. The build
# files each in
# `discrepancies` under the holder the list and the record both named, so an
# open one is shown on that driver's or constructor's page, with the
# record's figure as it now stands beside the list's: the reading is in the
# past tense and the record is not. A record that has since passed to
# another holder files its row resolved.
#
# WK-17's six were read on 2026-11-12 against the driver list at revision
# 1385127434, still ending at the 2026 Sao Paulo Grand Prix, as the database
# then did. Five agree on figure and holder: the most career points, the most
# consecutive points finishes, the youngest and the oldest driver to score
# points, and the most points without a win. The most points finishes does
# not, and is the row below.
#
# WK-22's one was read against the driver list's revision 1384674133, the
# revision WK-12 read. The list numbers each driver's first win by entry and by
# start; its next three - Carlos Sainz's 151st entry, Mark Webber's 132nd and
# Rubens Barrichello's 125th - are each one past the entries the record counts
# before the win. Perez's is not, and is the last row below.
#
# WK-28 re-read the fifty records WK-06, WK-09, WK-10 and WK-11 added, and
# WK-16's three sprint records with them, on 2026-12-03 against the driver
# list at revision 1388877375 and the constructor list at revision 1388862876.
# Both fill a current driver's or constructor's figures from shared templates,
# so these are the figures they gave that day, when both said they were
# accurate as of the 2026 Qatar Grand Prix, as the database then was. Each was
# compared on figure and holder, and fifty-one agree: from WK-06,
# most-wins-with-one-constructor, highest-season-win-share-driver,
# most-entries-without-a-win, most-wins-without-a-title,
# most-wins-at-one-grand-prix, most-wins-from-pole, most-pole-win-fastest-lap,
# most-poles-in-a-season, most-podiums-in-a-season,
# most-fastest-laps-in-a-season, most-consecutive-poles,
# most-consecutive-podiums, most-consecutive-fastest-laps,
# most-consecutive-starts, most-podiums-without-a-win,
# most-driver-points-in-a-season, most-consecutive-drivers-titles, the
# youngest and oldest polesitter, podium and fastest lap, most-sprint-wins,
# most-constructor-poles, most-constructor-poles-in-a-season,
# most-constructor-podiums, most-one-two-finishes and the most consecutive
# constructor wins, poles and podiums; from WK-16, the most sprint podiums,
# points and poles; from WK-10, all four; from WK-09, highest-podium-rate,
# highest-fastest-lap-rate, highest-pole-conversion,
# highest-constructor-win-rate, highest-pole-conversion-constructor and the
# five season shares; and from WK-11, all three. The two that do not,
# highest-pole-rate and highest-constructor-pole-rate, are the last two rows
# below.
#
# WK-23's two were read on 2026-12-06 against the driver list at revision
# 1389897499, which said it was accurate as of the 2026 Abu Dhabi Grand Prix,
# a race after the last the database then held, the 2026 Qatar. Both agree on
# figure and holder. Lewis Hamilton's 126 races as leader include the 2017
# Chinese Grand Prix, after which F1DB's table places him and Sebastian
# Vettel first together; without it he has 125, so the list's 126 counts that
# joint lead as his, as the record does. Max Verstappen's 63 in a row the
# list runs to the 2025 Australian Grand Prix, the race at which he lost the
# lead, and the record to the 2024 Abu Dhabi, the last after which he held
# it: the same 63 races, named by their other end.
#
# WK-25's four were read on 2026-12-06 against the driver list's Teammates
# table at the same revision, 1389897499. Three agree on figure and pair:
# Michael Schumacher and Rubens Barrichello's 104 races together, and Lewis
# Hamilton and Nico Rosberg's 31 one-two finishes and 27 one-two finishes
# from the front row. Their front rows together do not, and are the last row
# below, filed under Hamilton, whom the list puts first in the pair.
#   record key, holder table, holder id, the list's figure on the day it was read,
#   why they differ, status, note
RECORDS_LIST_READINGS = [
    ("most-entries-before-first-pole", "drivers", "perez",
     "218: the list numbers his first pole his 219th entry",
     "Wikipedia's List of Formula One driver records numbered the 2022 Saudi Arabian Grand Prix, Perez's first "
     "pole, his 219th entry; race_entries holds 216 entries for him before it, so "
     "the list counts two entries race_entries does not hold. It counts two more than "
     "race_entries before his first win as well, as the reading of "
     "most-entries-before-first-win sets out. "
     "The list does not name them. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384674133",
     "open", "sources differ"),
    ("most-entries-without-a-pole", "drivers", "ocon",
     "199 entries, 198 of them starts",
     "Wikipedia's List of Formula One driver records gave Ocon 199 entries and 198 starts without a pole; "
     "race_entries held 198 of each. The starts agree, and the list counts one "
     "entry race_entries does not hold. The list does not name it. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384674133",
     "open", "sources differ"),
    ("most-entries-before-first-fastest-lap", "drivers", "trulli",
     "202: the list numbers his first fastest lap his 203rd race",
     "Wikipedia's List of Formula One driver records numbered the 2009 Bahrain Grand Prix, Trulli's first fastest "
     "lap, his 203rd race, in a column headed Entry; race_entries holds 205 entries "
     "and 202 starts for him before it, so the list's figure is the count of starts. "
     "Its next three - Jenson Button's 155th, Esteban Ocon's 152nd and Nick "
     "Heidfeld's 134th race - are each one past the starts race_entries holds before "
     "the first fastest lap as well. The record counts entries, as "
     "most-entries-before-first-win does. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384674133",
     "explained", "the list counts starts"),
    ("most-entries-without-a-fastest-lap", "drivers", "stroll",
     "213 entries, 209 of them starts",
     "Wikipedia's List of Formula One driver records gave Stroll 213 entries and 209 starts without a fastest lap; "
     "race_entries held 212 entries and 209 starts. The starts agree, and the list "
     "counts one entry race_entries does not hold. The list does not name it. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384674133",
     "open", "sources differ"),
    ("most-races-before-first-win-constructor", "constructors", "jordan",
     "127 races started",
     "Wikipedia's List of Formula One constructor records gave Jordan 127 races started before its first win, the "
     "1998 Belgian Grand Prix; race_entries holds 126 races entered before it, a car "
     "starting in each. The list's figures for Shadow (69), Toro Rosso (49), Stewart "
     "(47) and Racing Point (37) are likewise each one above race_entries' count, "
     "which is what counting the race won would give, but its Red Bull Racing "
     "figure, 74, is the count before the win, and its Williams figure, 50, is far "
     "above the 24 race_entries holds under the williams id before the 1979 British "
     "Grand Prix. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384670102",
     "open", "sources differ"),
    ("most-races-without-a-pole-constructor", "constructors", "sauber",
     "Minardi, 340 races started: Sauber is not in the list's table",
     "Wikipedia's List of Formula One constructor records led its table of races "
     "started without a pole with Minardi, 340, and did not include Sauber. The "
     "table's note says its source separates Sauber, BMW Sauber and Kick Sauber "
     "statistics and that the team took its only pole as BMW Sauber; it does not say "
     "why Sauber is then left out. race_entries holds 547 races entered under the "
     "sauber constructor id, a car starting in 544, with no pole among them. The id "
     "covers the team's Sauber years and the Alfa Romeo and Kick Sauber names "
     "(constructors.notes), and race_entries files 1993-2005 and 2010-2025 under it; "
     "BMW Sauber, 2006-2009, is an id of its own, and its pole at the 2008 Bahrain "
     "Grand Prix is under that. The record counts by constructor id, as "
     "most-races-without-a-win-constructor does. Minardi's own figure differs as "
     "well: race_entries holds 346 races entered, a car starting in 339, against the "
     "list's 340 started. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384670102",
     "open", "sources differ"),
    ("most-races-without-a-podium-constructor", "constructors", "minardi",
     "340 races started",
     "Wikipedia's List of Formula One constructor records gave Minardi 340 races started without a podium; the "
     "record counts races entered, 346, as most-races-without-a-win-constructor "
     "does, and race_entries holds a Minardi car starting in 339 of them, one "
     "fewer than the list's 340. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384670102",
     "open", "sources differ"),
    ("largest-gap-between-constructors-titles", "constructors", "mclaren",
     "26 seasons, 1998 to 2024",
     "Wikipedia's List of Formula One constructor records gave McLaren 26 seasons "
     "between its constructors' titles of 1998 and 2024, which is the difference of "
     "the two years; the record counts the 25 championships between them, neither "
     "title counted. Every other row of the list's table is likewise one above the "
     "championships between: Ferrari 16 for 1983 to 1999, and 11 for 1964 to 1975, "
     "McLaren 10 for 1974 to 1984, and 7 for 1991 to 1998, Red Bull Racing 9 for 2013 "
     "to 2022, and Lotus (1973 to 1978), Williams (1981 to 1986, 1987 to 1992) and "
     "Mercedes (2021 to 2026) 5 each, where the record counts four. The driver list's "
     "table of the gap "
     "between drivers' titles counts the championships between, as the record does, "
     "and agrees with it. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384688527",
     "explained", "the list counts the difference of the years"),
    ("most-constructor-fastest-laps", "constructors", "ferrari",
     "271",
     "Wikipedia's List of Formula One constructor records gave Ferrari 271 fastest laps. "
     "race_entries held 272 Ferrari fastest-lap credits in 270 races: at the 1954 British "
     "Grand Prix two Ferrari drivers were among the seven who shared the fastest lap, and at "
     "the 1970 Austrian Grand Prix two Ferrari drivers shared it. The record counts races, "
     "so each counts once; the list's 271 is neither count, and the list does not say how "
     "it counts a fastest lap shared within a team. Its figures for McLaren (185), Williams "
     "(134), Mercedes (125) and Red Bull Racing (104) agreed with race_entries'. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384688527",
     "open", "sources differ"),
    ("most-front-row-lockouts", "constructors", "mercedes",
     "86 front-row lockouts",
     "Wikipedia's List of Formula One constructor records gave Mercedes 86 front-row "
     "lockouts, McLaren 70, Ferrari 68, Williams 62, Red Bull Racing 28 and Renault 22, and "
     "noted that the front row has been two cars since the 1973 German Grand Prix and was "
     "two, three or four before it. race_entries gave a constructor grid 1 and 2 in 87 "
     "races for Mercedes, 71 for McLaren, 83 for Ferrari, 62 for Williams, 28 for Red Bull "
     "Racing and 22 for Renault, and from the 1973 German Grand Prix on in 83, 70, 59, 62, "
     "28 and 22. The list's McLaren, Williams, Red Bull Racing and Renault figures were the "
     "count from that race; its Mercedes and Ferrari figures lay between the two counts. It "
     "does not say how it counts a front row wider than two. The record counts grid 1 and 2 "
     "in every season, as the ruling on WK-08 (#643) has it. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384688527",
     "open", "sources differ"),
    ("most-qualifying-one-twos", "constructors", "mercedes",
     "88 1-2 qualifying results",
     "Wikipedia's List of Formula One constructor records gave Mercedes 88 1-2 qualifying "
     "results, Ferrari 83, McLaren 71, Williams 62, Red Bull Racing 28 and Renault 22. The "
     "qualifying table gave a constructor first and second place in 92 races for Mercedes, "
     "four of them in 1954-55, 85 for Ferrari, 73 for McLaren, 62 for Williams, 27 for Red "
     "Bull Racing and 22 for Renault. The list does not say how it counts. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384688527",
     "open", "sources differ"),
    ("most-points-finishes", "drivers", "hamilton",
     "353 points-scoring races",
     "Wikipedia's List of Formula One driver records gave Hamilton 353 points-scoring races, "
     "Alonso 278, Schumacher 221, Raikkonen and Vettel 219 each, Verstappen 215, Perez 188, "
     "Massa 165, Button 162 and Sainz 160. race_entries held a Grand Prix points finish in "
     "347, 277, 221, 219, 219, 211, 186, 165, 162 and 153 races, and sprint_results a weekend "
     "that scored in the sprint alone 6, 1, 0, 0, 0, 4, 2, 0, 0 and 7 times: each of the "
     "list's figures is the sum of the two. The list's table of consecutive points finishes "
     "counts the race alone, and notes that a sprint's points do not count; the record "
     "counts the race alone throughout. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1385127434",
     "explained", "the list counts a sprint's points"),
    ("most-constructors-with-a-pole", "drivers", "moss",
     "5, Moss alone",
     "Wikipedia's List of Formula One driver records gave Moss alone as taking pole "
     "positions with five constructors - Mercedes, Maserati, Vanwall, Cooper and Lotus - "
     "which race_entries agrees with. race_entries holds John Surtees on pole with five as "
     "well: Team Lotus at the 1960 Portuguese Grand Prix, Lola at the 1962 Dutch, Ferrari "
     "from the 1963 Italian, Cooper at the 1966 Mexican and Honda at the 1968 Italian. The "
     "list does not name Surtees, and does not say why. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1385127434",
     "open", "sources differ"),
    ("most-constructors-with-a-podium", "drivers", "moss",
     "6, Moss alone",
     "Wikipedia's List of Formula One driver records gave Moss alone as finishing on the "
     "podium with six constructors - Mercedes, Maserati, Vanwall, Cooper, Lotus and BRM - "
     "which race_entries agrees with. race_entries holds John Surtees on the podium with six "
     "as well: Team Lotus at the 1960 British Grand Prix, Lola from the 1962 British, Ferrari "
     "from the 1963 Dutch, Cooper from the 1966 German, Honda from the 1967 South African "
     "and BRM at the 1969 United States. The list does not name Surtees, and does not say why. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1385127434",
     "open", "sources differ"),
    ("most-entries-before-first-win", "drivers", "perez",
     "193: the list numbers his first win his 194th entry",
     "Wikipedia's List of Formula One driver records numbered the 2020 Sakhir Grand Prix, "
     "Perez's first win, his 194th entry and 190th start; race_entries holds 191 entries "
     "and 189 starts for him before it. The starts agree, and the list counts two entries "
     "before that race that race_entries does not hold, as it does before his first pole. "
     "The list does not name them. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384674133",
     "open", "sources differ"),
    ("highest-pole-rate", "drivers", "fangio",
     "55.77%, 29 poles from 52 entries",
     "Wikipedia's List of Formula One driver records gave Fangio 29 poles from 52 entries, "
     "55.77%; race_entries holds 51 entries for him, with the same 29 poles, 56.86%. The "
     "list's 52 is the entries figure his Wikipedia article gives, which counts the 1958 "
     "Indianapolis 500, where he did not qualify and race_entries has no row for him; the "
     "list does not itself name the entries it counts. Its Alberto Ascari figure, 42.42%, "
     "14 poles from 33 entries, is likewise on more entries than the 32 race_entries "
     "holds, and on fewer than the 34 his Wikipedia article gives. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1388877375",
     "open", "sources differ"),
    ("highest-constructor-pole-rate", "constructors", "mercedes",
     "Lancia, 50.00%, 2 poles from 4 entries",
     "Wikipedia's List of Formula One constructor records led its table of the percentage "
     "of pole positions with Lancia, 2 poles from 4 entries, 50.00%, and put Mercedes "
     "second, 156 from 363, 42.98%, the record's figure. The list sets no minimum for the "
     "table; the record ranks only constructors with at least 15 entries, the floor the "
     "driver list uses for drivers, so Lancia is not ranked, whatever its entries. Lancia's "
     "entries differ as well, and that difference is not accounted for: the list counts "
     "4, race_entries holds Lancia in 5 races, and the list does not say which races it "
     "counts. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1388862876",
     "explained", "the list sets no floor"),
    ("most-front-rows-as-team-mates", "drivers", "hamilton",
     "44, Lewis Hamilton and Nico Rosberg at Mercedes, 2013-2016",
     "Wikipedia's List of Formula One driver records gave Lewis Hamilton and Nico Rosberg "
     "44 grid front rows together, at Mercedes from 2013 to 2016; race_entries holds 43 "
     "races in which the two started from grid slots 1 and 2. The qualifying table places "
     "them first and second at two more races in those seasons, 45 in all: the 2014 "
     "Singapore Grand Prix, which race_entries has Rosberg start from the pit lane, and the "
     "2016 Austrian Grand Prix, which it has him start sixth. The list does not name the "
     "races it counts. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1389897499",
     "open", "sources differ"),
]

# WK-14: a drivers' title Wikipedia's driver list, read as above, credits to
# another constructor than the records do. The records credit a title to
# every constructor under whose id the champion scored points that season
# (derive_records); a row here is filed against the champion's
# drivers.titles, after RECORDS_LIST_READINGS, with the records' credit for
# the season as it now stands beside the list's.
#   season, champion's driver id, the list's credit, why, status, note
RECORDS_LIST_CREDITS = [
    (1954, "fangio",
     "Mercedes alone: the list gives Fangio two titles with Mercedes and does not "
     "list him with Maserati",
     "Wikipedia's List of Formula One driver records, in its table of multiple "
     "drivers' titles with a single constructor, gave Fangio two with Mercedes, 1954 "
     "and 1955, and did not list him with Maserati, so it credited his 1954 title to "
     "Mercedes alone. Fangio scored for Maserati in the Argentine and Belgian Grands "
     "Prix of 1954, the first two he entered, and for Mercedes in all six he entered "
     "after, and the records credit the title to both, which "
     "gives him two with Maserati as well, 1954 and 1957. Wikipedia's List of "
     "Formula One constructor records counts the 1954 title for each of the two in its "
     "table of drivers' titles by constructor, as the records do. "
     "Source: https://en.wikipedia.org/w/index.php?oldid=1384674133 and "
     "https://en.wikipedia.org/w/index.php?oldid=1384688527",
     "explained", "the driver list credits one constructor"),
]

# Corrections made to hand-entered career figures after checking them against an
# external reference. Kept as a record of what changed and why.
#
# The last field is where the corrected value came from, and it is what the
# claim backing the external column cites from then on (PM-14). None means
# the SAME source, mistyped: the figure was transcribed wrongly and the source
# itself gives the new value, so the claim keeps its source and takes the
# value. A URL means a different source outranked the first, so the claim
# changes source - Russell's 11 poles are Wikipedia's figure, not
# formula1.com's, and the row-grain drivers.external_source cannot say so.
#   driver_id, field, old_value, new_value, reason, source of the new value
CORRECTIONS = [
    ("russell", "poles", 12, 11,
     "The formula1.com driver page gave 12. That same fetch returned internally "
     "inconsistent 2026 figures (160 points against the standings' 183, and third "
     "place against second), so it was not reliable. The Wikipedia career infobox "
     "independently gives 11 poles and 7 wins, both matching the figures derived "
     "from the race records. Corrected to 11.",
     "https://en.wikipedia.org/wiki/George_Russell_(racing_driver)"),
    ("surtees", "fastest_laps", 11, 10,
     "The hand-entered total of 11 was wrong by the race records and by his "
     "Wikipedia career infobox, which both give 10. F1DB's published total is "
     "11: it credits him with the fastest lap of the 1970 South African Grand "
     "Prix, which the harvest gives Brabham, and that race-level disagreement "
     "is on the record and open. Corrected to 10, the figure the infobox and "
     "the race records agree on.",
     "https://en.wikipedia.org/wiki/John_Surtees"),
]


# The three career figures stored as a source gave them and never recounted
# (DA-16) - drivers.entries, drivers.starts and drivers.career_points -
# compared with what the race records give for the same driver (DA-42): the
# rows race_entries holds for him, the ones of them that are starts by
# build.STARTED, and the points of those rows and of his sprint_results. The
# build files every difference in `discrepancies` and fails on one that is not
# accounted for, as it does for wins, poles and fastest laps.
#
# Accounted for means one of three things:
#   - a current driver's formula1.com figure (VERIFIED_STATS) that equals the
#     race records counted to the day it was read, the races run since being
#     the whole of the difference: explained, and nothing to declare;
#   - a typed figure no source gives, corrected below to the one a named
#     source does, with the typed value kept on the record;
#   - a difference declared below with the reason for it. Most are each
#     source counting by its own rule - a championship total net of the
#     scores the best-results rule dropped, an entry at a race the driver
#     never reached the grid of - and are explained; where two named sources
#     disagree about the race itself, the row is open.
#
# The figures F1DB publishes, quoted below, are its career totals in release
# v2026.14.0, f1db-drivers.csv in f1db-csv.zip (totalRaceEntries,
# totalRaceStarts, totalPoints, totalChampionshipPoints): the release
# harvest/f1db_driver_totals.txt was at when they were read. That file now
# moves with every refresh (CR-69), so a later release may publish other
# figures for a driver still racing. The infobox figures are
# Wikipedia's, read on 2026-10-01, where the figure outside the brackets is
# the championship total and the one inside it everything scored.
#
# A declaration names both readings, and the build refuses one the database
# no longer holds - so a refresh that moves either side reopens the question
# rather than carrying the old answer past it.
#   driver_id, field, typed value, corrected value, why
STORED_TOTALS_CORRECTED = [
    ("ascari", "career_points", 140.64, 140.14,
     "No source gives 140.64. His Wikipedia infobox gives 107 9/14 (140 1/7) "
     "- a championship total of 107 9/14 out of 140 1/7 scored - and F1DB's "
     "published totals are the same, 107.64 and 140.14, as is the sum of the "
     "race records. The typed figure is the scored total with the fraction "
     "of the championship one. Corrected to 140.14, the points he scored, "
     "held to two places as the race records hold a seventh of a point. "
     "Source: https://en.wikipedia.org/wiki/Alberto_Ascari"),
    ("ascari", "entries", 33, 34,
     "No source gives 33. His Wikipedia infobox gives 34 entries and 32 "
     "starts, the 34 counting the two races he was entered for and did not "
     "start: the 1950 French Grand Prix, where he did not start, and the "
     "1953 Indianapolis 500, where he was entered and did not arrive. That "
     "is the rule every other champion's stored entries follow, so the "
     "figure is corrected to 34. The difference from the race records' 32 "
     "is declared beside it. "
     "Source: https://en.wikipedia.org/wiki/Alberto_Ascari"),
    ("fangio", "career_points", 245.14, 245,
     "No source gives 245.14. His Wikipedia infobox gives 245 (277 9/14), "
     "F1DB's published totals give 245 championship points of 277.64 "
     "scored, and the final tables here sum to 245. Corrected to 245, the "
     "championship total the typed figure's whole points are; the "
     "difference from the race records' 277.64 is declared beside it. "
     "Source: https://en.wikipedia.org/wiki/Juan_Manuel_Fangio"),
    ("hulme", "entries", 114, 112,
     "No source gives 114. His Wikipedia infobox gives 112 entries, every "
     "one a start, F1DB's published total is 112, and the race records hold "
     "112 rows for him. Corrected to 112. "
     "Source: https://en.wikipedia.org/wiki/Denny_Hulme"),
    ("p-hill", "entries", 51, 52,
     "No source gives 51. His Wikipedia infobox gives 52 entries, F1DB's "
     "published total is 52, and the race records hold 52 rows for him, "
     "four of them races he did not start - the 1962 United States Grand Prix, "
     "the 1966 Monaco and Belgian Grands Prix, where he drove a camera car "
     "for the film Grand Prix, and the 1966 Italian Grand Prix, which he "
     "did not qualify for. Corrected to 52. "
     "Source: https://en.wikipedia.org/wiki/Phil_Hill"),
]

# For a dated figure - a current driver's - the race-records value is the
# count to the day stats_as_of gives, so the declaration holds from one race
# to the next; the row filed carries the count as it is now.
#   driver_id, field, stored value, race-records value, status, status_note,
#   why
STORED_TOTALS_DECLARED = [
    ("senna", "career_points", 610, 614, "explained", "net of dropped scores",
     "The stored 610 is his championship total and the race records' 614 "
     "everything he scored: in 1988 only the best eleven of sixteen results "
     "counted, and four of his 94 points that year were dropped. Both are "
     "his - his Wikipedia infobox gives 610 (614), and F1DB's published "
     "totals give 610 championship points of 614 scored. "
     "Source: https://en.wikipedia.org/wiki/Ayrton_Senna"),
    ("fangio", "career_points", 245, 277.64, "explained", "net of dropped scores",
     "The stored 245 is his championship total and the race records' 277.64 "
     "everything he scored: the best-results rule dropped points from six "
     "of his eight seasons, 1951 and 1953 to 1957, 32 9/14 of them in all. "
     "Both are his - his Wikipedia infobox gives 245 (277 9/14), and F1DB's "
     "published totals give 245 championship points of 277.64 scored. "
     "Source: https://en.wikipedia.org/wiki/Juan_Manuel_Fangio"),
    ("farina", "career_points", 127.33, 126, "explained",
     "a car the records do not hold",
     "He finished the 1955 Argentine Grand Prix in two cars, each shared "
     "three ways and its points divided: second in the Ferrari he shared "
     "with Gonzalez and Trintignant, for 2 points, and third in the one he "
     "shared with Maglioli and Trintignant, for 1 1/3. The race records hold "
     "one row per driver per race, so they carry the 2 and not the 1 1/3. "
     "The stored 127 1/3 is everything he scored: his Wikipedia infobox "
     "gives 115 1/3 (127 1/3), and F1DB, which holds both cars, publishes "
     "127.33. Source: https://en.wikipedia.org/wiki/Giuseppe_Farina"),
    ("ascari", "entries", 34, 32, "explained", "an entry the records do not hold",
     "Wikipedia's 34 counts two races he was entered for and did not start: "
     "the 1950 French Grand Prix and the 1953 Indianapolis 500, where he did "
     "not arrive. The race records hold neither, and F1DB's published "
     "total, 32, counts neither. "
     "Source: https://en.wikipedia.org/wiki/Alberto_Ascari"),
    ("fangio", "entries", 52, 51, "explained", "an entry the records do not hold",
     "Wikipedia's 52 counts the 1958 Indianapolis 500, which he went to, "
     "tried cars at and did not qualify for. The race records hold no "
     "Indianapolis non-qualifier and have no row for him there; F1DB's "
     "published total, 51, does not count it either. "
     "Source: https://en.wikipedia.org/wiki/Juan_Manuel_Fangio"),
    ("farina", "entries", 35, 34, "explained", "an entry the records do not hold",
     "Wikipedia's 35 counts the 1956 Indianapolis 500, which he did not "
     "qualify for. The race records hold no Indianapolis non-qualifier and "
     "have no row for him there; F1DB's published total, 34, does not count "
     "it either. Source: https://en.wikipedia.org/wiki/Giuseppe_Farina"),
    ("lauda", "entries", 177, 176, "explained", "an entry the records do not hold",
     "Wikipedia's 177 counts the 1979 Canadian Grand Prix, where he stopped "
     "during practice, told Ecclestone he was retiring, and left: it lists "
     "him as withdrawn. The race records have no row for him there, and "
     "F1DB's published total, 176, does not count it. "
     "Source: https://en.wikipedia.org/wiki/Niki_Lauda"),
    ("raikkonen", "entries", 353, 352, "explained", "an entry the records do not hold",
     "Wikipedia's 353 counts the 2021 Dutch Grand Prix, which he was entered "
     "for and withdrew from during the weekend after testing positive for "
     "COVID-19, Robert Kubica driving his car. F1DB's entry list names him "
     "for the round, but its race results, which its published total of 352 "
     "counts, and the race records name Kubica. "
     "Source: https://en.wikipedia.org/wiki/Kimi_R%C3%A4ikk%C3%B6nen"),
    ("alonso", "entries", 439, 440, "open", "sources differ",
     "formula1.com's driver page, read on 2026-09-04 after round 12, gave "
     "439; counted to that day, the race records hold 440 rows for him, two "
     "of them races he did not start, the 2005 United States and 2017 "
     "Russian Grands Prix. The page's figure is one fewer, and which race it "
     "leaves out is not established. Source: "
     "https://www.formula1.com/en/drivers"),
    ("leclerc", "entries", 183, 185, "open", "sources differ",
     "formula1.com's driver page, read on 2026-09-04 after round 12, gave "
     "183; counted to that day, the race records hold 185 rows for him, two "
     "of them races he did not start, the 2021 Monaco and 2023 Sao Paulo "
     "Grands Prix, and the page's figure is two fewer. Hamilton's and "
     "Verstappen's pages, read the same day, agree with the records, and "
     "neither has a race he did not start; but Alonso's and Russell's "
     "differences do not follow the non-starts, so that the page counts only "
     "starts is not established. Source: https://www.formula1.com/en/drivers"),
    ("norris", "entries", 163, 164, "open", "sources differ",
     "formula1.com's driver page, read on 2026-09-04 after round 12, gave "
     "163; counted to that day, the race records hold 164 rows for him, one "
     "of them a race he did not start, the 2026 Chinese Grand Prix, and the "
     "page's figure is one fewer. Hamilton's and Verstappen's pages, read "
     "the same day, agree with the records, and neither has a race he did "
     "not start; but Alonso's and Russell's differences do not follow the "
     "non-starts, so that the page counts only starts is not established. "
     "Source: https://www.formula1.com/en/drivers"),
    ("piastri", "entries", 80, 82, "open", "sources differ",
     "formula1.com's driver page, read on 2026-09-04 after round 12, gave "
     "80; counted to that day, the race records hold 82 rows for him, two of "
     "them races he did not start, the 2026 Australian and Chinese Grands "
     "Prix, and the page's figure is two fewer. Hamilton's and Verstappen's "
     "pages, read the same day, agree with the records, and neither has a "
     "race he did not start; but Alonso's and Russell's differences do not "
     "follow the non-starts, so that the page counts only starts is not "
     "established. Source: https://www.formula1.com/en/drivers"),
    ("russell", "entries", 163, 164, "open", "sources differ",
     "formula1.com's driver page, read on 2026-09-04 after round 12, gave "
     "163; counted to that day, the race records hold 164 rows for him, "
     "every one a start. The page's figure is one fewer, and which race it "
     "leaves out is not established. Source: "
     "https://www.formula1.com/en/drivers"),
    ("piastri", "career_points", 903, 905, "open", "sources differ",
     "formula1.com's driver page, read on 2026-09-04 after round 12, gave "
     "903; counted to that day, the race records give 905. The 2 points are "
     "the 2026 Monaco Grand Prix: formula1.com's own table after round 12 "
     "gives him 104 points for the season and F1DB's, which the race records "
     "follow, 106, and that disagreement is open on the race, 2026 round 6. "
     "Source: https://www.formula1.com/en/results/2026/drivers"),
    ("russell", "career_points", 1193, 1216, "open", "sources differ",
     "formula1.com's driver page, read on 2026-09-04 after round 12, gave "
     "1193; counted to that day, the race records give 1216, 23 more. The "
     "same fetch gave his 2026 total as 160 points against the standings' "
     "183 - the inconsistency that had his pole count corrected - and the "
     "career figure is short by the same 23. The records' 2026 figure, 183, "
     "agrees with formula1.com's and F1DB's tables; the page has not been "
     "read again. Source: https://www.formula1.com/en/drivers"),
    ("raikkonen", "starts", 349, 350, "open", "sources differ",
     "The 2001 Belgian Grand Prix was stopped on lap five, declared void "
     "and run again from the start. He retired from the first race with a "
     "transmission failure and took no part in the second, and the official "
     "results list him as not having started, which is the 349 Wikipedia "
     "gives. F1DB's "
     "published total, 350, and the race records count it as a start he "
     "retired from. One race read two ways, and that disagreement is open "
     "on the race, 2001 round 14. "
     "Source: https://en.wikipedia.org/wiki/2001_Belgian_Grand_Prix"),
    ("piquet", "starts", 204, 203, "open", "sources differ",
     "The race records, and F1DB's published total of 203, hold his 1985 "
     "Canadian Grand Prix as a race he did not start, with a transmission "
     "failure, as formula1.com's results archive now does. The race's "
     "Wikipedia article, citing formula1.com's page for the race as it stood "
     "in 2014, has him retiring on lap 0 from ninth on the grid, which is a "
     "start, as does Motor Sport's report at the time, and his own "
     "article's infobox gives 204 starts. One race read two ways, and that "
     "disagreement is open on the race, 1985 round 5. "
     "Source: https://en.wikipedia.org/wiki/1985_Canadian_Grand_Prix"),
]


# =====================================================================
# The chassis, engine and entrant register (harvest/chassis.txt,
# harvest/engines.txt, harvest/f1db_constructors.txt, harvest/entrants.txt,
# and the entrant and tyre names in harvest/f1db_entrants.txt and
# harvest/f1db_tyre_manufacturers.txt)
#
# Source: F1DB (https://github.com/f1db/f1db), CC BY 4.0, re-released after
# every race. Fetched by tools/f1db_fetch.py, which writes these files and is
# the only thing that ever writes them: 1,153 chassis and 1,925 entrant rows
# are far past the scale CONTRIBUTING.md allows a person to move by hand.
#
# Confidence: 'reference'. F1DB is a maintained, versioned community database
# with an explicit licence and a public revision history, which is better
# provenance than most of what is available here - but it is not an FIA
# source and is not promoted to 'verified'.
#
# What the entrant data does and does not settle
# ----------------------------------------------
# known_gaps #3 records that the chassis-per-race harvest was abandoned
# because the winner cross-check does not constrain the chassis: a 1952 trial
# returned "Ferrari 125 F2" for races Ascari won in a Ferrari 500, and every
# winner still matched. F1DB's season -> constructor -> chassis mapping is the
# second source that check was missing.
#
# It is not a complete answer, and pretending otherwise would repeat the
# original mistake in a new form. **F1DB records which chassis a constructor
# ran in a season. It does not record which chassis ran in which round.**
# Where a team ran more than one design in a year the entrant block lists
# them all with no round attribution.
#
# The drivers inside those blocks DO carry rounds, though, and that is what
# makes the mapping work. Resolving through (season, round, driver) picks out
# one ENTRANT rather than a whole constructor, and an entrant is a far
# smaller thing:
#
#   Lotus in 1970 ran a 49C, a 72B and a 72C, so the constructor-season
#   settles nothing. But only Gold Leaf Team Lotus entered all three. Garvey
#   Team Lotus entered a 49C for Soler-Roig in round 2, Pete Lovely a 49B,
#   Team Gunston a 49 - every one of those resolves. Only Rindt's own entries
#   stay ambiguous, correctly, because he moved from the 49C to the 72
#   mid-season.
#
# So there are two rules, and the second is strictly sharper than the first:
# a constructor-season naming exactly one chassis, and a (season, round,
# driver) whose entrant names exactly one. A third (PM-09) reads the car
# articles' own results tables, harvest/chassis_rounds.txt, and settles a
# (season, round, driver) whose entrant names several only where the article
# narrows them to one. Whatever none settles stays NULL and the ambiguity is
# stored, not dropped.
# =====================================================================
CHASSIS_FILE = os.path.join(HERE, "..", "harvest", "chassis.txt")
F1DB_DRIVERS_FILE = os.path.join(HERE, "..", "harvest", "f1db_drivers.txt")
F1DB_RELATIONS_FILE = os.path.join(HERE, "..", "harvest", "f1db_driver_relations.txt")
F1DB_TOTALS_FILE = os.path.join(HERE, "..", "harvest", "f1db_driver_totals.txt")
F1DB_CONS_TOTALS_FILE = os.path.join(HERE, "..", "harvest", "f1db_constructor_totals.txt")
F1DB_COUNTRIES_FILE = os.path.join(HERE, "..", "harvest", "f1db_countries.txt")
ENTRANT_DRIVERS_FILE = os.path.join(HERE, "..", "harvest", "entrant_drivers.txt")
ENGINES_FILE = os.path.join(HERE, "..", "harvest", "engines.txt")
F1DB_CONS_FILE = os.path.join(HERE, "..", "harvest", "f1db_constructors.txt")
F1DB_ENTRANTS_FILE = os.path.join(HERE, "..", "harvest", "f1db_entrants.txt")
F1DB_TYRES_FILE = os.path.join(HERE, "..", "harvest", "f1db_tyre_manufacturers.txt")
ENTRANTS_FILE = os.path.join(HERE, "..", "harvest", "entrants.txt")
SPECS_FILE = os.path.join(HERE, "..", "harvest", "car_specs.txt")
CHASSIS_ROUNDS_FILE = os.path.join(HERE, "..", "harvest", "chassis_rounds.txt")
IMAGES_FILE = os.path.join(HERE, "..", "harvest", "article_images.txt")
IMAGE_LOOKS_FILE = os.path.join(HERE, "..", "harvest", "image_looks.txt")
CIRCUIT_ARTICLES_FILE = os.path.join(HERE, "..", "harvest", "circuit_articles.txt")
CATEGORY_IMAGES_FILE = os.path.join(HERE, "..", "harvest", "category_images.txt")
CIRCUIT_IMAGES_FILE = os.path.join(HERE, "..", "harvest", "circuit_images.txt")
DRIVER_IMAGES_FILE = os.path.join(HERE, "..", "harvest", "driver_images.txt")
CIRCUIT_GALLERY_FILE = os.path.join(HERE, "..", "harvest",
                                    "circuit_gallery.txt")
RACE_IMAGES_FILE = os.path.join(HERE, "..", "harvest", "race_images.txt")
GEOMETRY_FILE = os.path.join(HERE, "..", "harvest", "circuit_geometry.txt")
RESULTS_FILE = os.path.join(HERE, "..", "harvest", "race_results.txt")
SPRINT_FILE = os.path.join(HERE, "..", "harvest", "sprint_results.txt")
QUALIFYING_FILE = os.path.join(HERE, "..", "harvest", "qualifying.txt")
PRACTICE_FILE = os.path.join(HERE, "..", "harvest", "practice.txt")
SPRINT_QUALIFYING_FILE = os.path.join(HERE, "..", "harvest", "sprint_qualifying.txt")
STANDINGS_FILE = os.path.join(HERE, "..", "harvest", "standings.txt")
F1DB_PITS_FILE = os.path.join(HERE, "..", "harvest", "f1db_pit_stops.txt")
RACE_DATES_FILE = os.path.join(HERE, "..", "harvest", "race_dates.txt")
FASTEST_LAPS_FILE = os.path.join(HERE, "..", "harvest", "fastest_laps.txt")
OUTLINES_FILE = os.path.join(HERE, "..", "harvest", "circuit_outlines.txt")
RACE_LAYOUTS_FILE = os.path.join(HERE, "..", "harvest", "race_layouts.txt")

# What an outline may hold: SVG path commands, numbers, separators. The path
# is written into a `d` attribute on every page that draws it, so anything
# else is refused at the fetch, at the build and in verify.py.
SVG_PATH_DATA = r"[MmZzLlHhVvCcSsQqTtAa0-9eE.,\- ]+"

# Every F1DB asset draws in the same box: <svg width="500" height="500">,
# with no viewBox; tools/f1db_fetch.py refuses an asset that does not.
OUTLINE_BOX = 500.0

_SVG_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_SVG_ARGS = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7, "Z": 0}


def svg_path_segments(d):
    """Yield (command, arguments) for every segment of SVG path data.

    Implicit repeats are expanded - "M1 2 3 4" is an M and an L, "m1 2 3 4"
    an m and an l - and an arc's two flags are read as the single digits the
    grammar makes them, so "a1 1 0 011 1" is not misread as one number.
    Raises ValueError on anything the grammar does not allow: the fetch
    refuses such a path and verify.py reports it as outside its box (the
    build applies only SVG_PATH_DATA).
    """
    pos, n, cmd = 0, len(d), None
    while pos < n:
        ch = d[pos]
        if ch in " ,\t\n\r":
            pos += 1
            continue
        if ch.isalpha():
            if ch.upper() not in _SVG_ARGS:
                raise ValueError(f"unknown path command {ch!r} at {pos}")
            cmd, pos = ch, pos + 1
            if cmd.upper() == "Z":
                yield cmd, []
                continue
        elif cmd is None or cmd.upper() == "Z":
            raise ValueError(f"number without a command at {pos}")
        args = []
        for i in range(_SVG_ARGS[cmd.upper()]):
            while pos < n and d[pos] in " ,\t\n\r":
                pos += 1
            if cmd.upper() == "A" and i in (3, 4):
                if pos >= n or d[pos] not in "01":
                    raise ValueError(f"arc flag expected at {pos}")
                args.append(float(d[pos]))
                pos += 1
                continue
            m = _SVG_NUMBER.match(d, pos)
            if not m:
                raise ValueError(f"number expected at {pos}")
            args.append(float(m.group()))
            pos = m.end()
        yield cmd, args
        if cmd == "M":
            cmd = "L"
        elif cmd == "m":
            cmd = "l"


def _svg_number(v):
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


def svg_path_translate(d, dx, dy):
    """Return `d` moved by (dx, dy): a translate() applied to the path itself.

    Only absolute coordinates move - a relative command is a displacement and
    a translate leaves it alone. The first `m` of a path is absolute by the
    grammar and moves with the rest. Arc radii, rotation and flags are not
    coordinates. The result is re-serialised at three decimals, which is what
    F1DB's assets carry.
    """
    out, first = [], True
    for cmd, args in svg_path_segments(d):
        moved = list(args)
        upper = cmd.upper()
        absolute = cmd.isupper() or (first and cmd == "m")
        if absolute and upper in ("M", "L", "T", "C", "S", "Q"):
            moved = [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(args)]
        elif absolute and upper == "H":
            moved = [args[0] + dx]
        elif absolute and upper == "V":
            moved = [args[0] + dy]
        elif absolute and upper == "A":
            moved = args[:5] + [args[5] + dx, args[6] + dy]
        first = False
        out.append(cmd + " ".join(_svg_number(v) for v in moved))
    return " ".join(out)


def svg_path_extent(d):
    """(min_x, min_y, max_x, max_y) over every point the path names.

    Control points bound a Bezier curve, so this is an outer bound of the
    drawn shape; an arc is traced through its centre (SVG 1.1, F.6.5) and
    sampled, because F1DB's near-straight arcs carry radii in the tens of
    thousands and their endpoints plus radii would bound nothing. Where a
    stored outline lies is the one geometric fact the build can check - the
    box every F1DB asset draws in is OUTLINE_BOX square, and a path outside it
    renders as an empty figure.
    """
    x = y = sx = sy = 0.0
    xs, ys = [], []
    first = True
    for cmd, args in svg_path_segments(d):
        upper = cmd.upper()
        rel = cmd.islower() and not (first and cmd == "m")
        ox, oy = (x, y) if rel else (0.0, 0.0)
        first = False
        if upper == "Z":
            x, y = sx, sy
            continue
        if upper == "H":
            x = ox + args[0]
            xs.append(x)
            continue
        if upper == "V":
            y = oy + args[0]
            ys.append(y)
            continue
        if upper == "A":
            ex, ey = ox + args[5], oy + args[6]
            for px, py in _svg_arc_points(x, y, ex, ey, *args[:5]):
                xs.append(px)
                ys.append(py)
            x, y = ex, ey
            continue
        pts = [(ox + args[i], oy + args[i + 1]) for i in range(0, len(args), 2)]
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]
        x, y = pts[-1]
        if upper == "M":
            sx, sy = x, y
    if not xs or not ys:
        raise ValueError("a path with no coordinates")
    return min(xs), min(ys), max(xs), max(ys)


def _svg_arc_points(x1, y1, x2, y2, rx, ry, phi, large, sweep, samples=64):
    """Points along an elliptical arc, endpoints included.

    The endpoint-to-centre conversion of SVG 1.1 appendix F.6.5, radii scaled
    up where they cannot span the chord as the same appendix says a renderer
    must. Zero radius is a straight line, per F.6.2.
    """
    import math
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0 or (x1, y1) == (x2, y2):
        return [(x1, y1), (x2, y2)]
    p = math.radians(phi)
    cp, sp = math.cos(p), math.sin(p)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    coef = (-1 if large == sweep else 1) * math.sqrt(max(0.0, num / den)) if den else 0.0
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2
    t1 = math.atan2((y1p - cyp) / ry, (x1p - cxp) / rx)
    t2 = math.atan2((-y1p - cyp) / ry, (-x1p - cxp) / rx)
    dt = t2 - t1
    if sweep and dt < 0:
        dt += 2 * math.pi
    elif not sweep and dt > 0:
        dt -= 2 * math.pi
    pts = []
    for i in range(samples + 1):
        t = t1 + dt * i / samples
        pts.append((cx + rx * cp * math.cos(t) - ry * sp * math.sin(t),
                    cy + rx * sp * math.cos(t) + ry * cp * math.sin(t)))
    return pts


def svg_path_in_box(d, box=OUTLINE_BOX, margin=5.0):
    """True when the path lies inside [0, box] on both axes, give or take `margin`.

    The extent is an outer bound - a control point may sit outside the curve
    it shapes - and F1DB draws to within two units of the edge (buenos-aires-1,
    kyalami-1), so a few units are allowed. A path drawn elsewhere entirely,
    which is what a transform left unapplied produces, is hundreds out.
    """
    try:
        x0, y0, x1, y1 = svg_path_extent(d)
    except ValueError:
        return False
    return x0 >= -margin and y0 >= -margin and x1 <= box + margin and y1 <= box + margin

F1DB_SOURCE = "https://github.com/f1db/f1db"
F1DB_CONFIDENCE = "reference"

def race_clock(t):
    """A race time as F1DB publishes it, with every field after the first
    written in two digits: "2:4:44.859" is 2:04:44.859 and "2:00:0.189"
    2:00:00.189. Some of F1DB's race times drop the leading zero of a minute
    or a second; the value is the same, and the build holds it in the form
    the rest take, so a page never prints 2:4:44.859 (AF-157).
    Anything else, None included, comes back as it was given."""
    if not t or ":" not in t:
        return t or None
    head, *rest = t.split(":")
    *mins, secs = rest
    whole, dot, frac = secs.partition(".")
    if not (head.isdigit() and all(m.isdigit() for m in mins) and whole.isdigit()):
        return t
    return ":".join([head] + [m.zfill(2) for m in mins] + [whole.zfill(2) + dot + frac])


# A race gap in laps F1DB publishes that its own lap counts do not bear out
# (AF-157). A gap of "+N laps" is the most laps any car of the race
# completed less the entry's own, and verify.py holds every one to that but
# these, where F1DB's gap and its laps disagree with each other and nothing
# read here says which is right. Both are kept as F1DB publishes them, as
# the session sheets' disagreements are; verify.py refuses one not named
# here, and a name here the data no longer bears out.
#   (year, round, our driver id): (F1DB's gap, its laps, the race's most laps)
RACE_GAP_LAPS_DISAGREE = {
    (1963, 9, "jim-hall"): ("+4 laps", 60, 65),
    (1983, 7, "roberto-guerrero"): ("+12 laps", 38, 60),
    (2005, 18, "antonio-pizzonia"): ("+1 lap", 9, 53),
    (2006, 12, "webber"): ("+1 lap", 59, 67),
    (2006, 12, "sato"): ("+2 laps", 38, 67),
}

# A driver F1DB enters twice in one race, in cars of two constructors this
# database holds (CR-62). race_entries is one row per driver per race
# (known_gaps #2), so build.py merges a driver's later rows in a race into
# the first, which keeps that row's car. Where both cars were one
# constructor's, or the constructor is one the register does not hold (the
# Indianapolis makes), nothing a constructor is counted by is lost. These are
# the entries that are: the other constructor's car is not this driver's row.
# build.py refuses one not named here, and a name here F1DB no longer bears
# out, so a new case arrives as a question and not as a silent merge.
# Keyed (year, round, our driver id, constructor of the entry NOT kept).
SECOND_ENTRIES = {
    (1961, 5, "moss", "ferguson"):
        "F1DB lists Moss in a Lotus, DNF, and in the Ferguson, DSQ, that Jack "
        "Fairman also drove; the Lotus row is kept, and Fairman's row holds "
        "the Ferguson's entry.",
    (1978, 14, "harald-ertl", "ensign"):
        "F1DB lists Ertl in an ATS, DNQ, and an Ensign, DNPQ; the ATS row is "
        "kept, and the practice table holds the Ensign's pre-qualifying run "
        "(verify.py PRACTICE_TEAM_EXCEPTIONS).",
}

# A classified finisher inside the paid places whom F1DB gives no points
# (DA-37). The points system's scale says the place was paid, so the 0 that
# build.py writes below the paid places (DA-08) does not reach these: what
# the race's own rules did to the entry is a fact about that entry, and each
# one here is sourced to the race's own article, which states it. build.py
# writes the note to race_entries.note, cites the article for it in
# `claims`, and writes the 0 the cause establishes; it refuses a name here
# F1DB no longer bears out - a row gone, moved out of the paid places, or
# given points - and verify.py refuses a finisher inside the paid places
# holding no points that is not named here, so a new one arrives as a row
# to read and not as a blank or a guessed 0. The note is this project's
# wording of what the article states. Keyed (year, round, our driver id).
_F2 = ("A Formula Two car, run in the same race as the Formula One field and "
       "not eligible for championship points.")
_SHARED = "A shared drive, for which no championship points were awarded."
# The 1960 article states the rule's age; the 1958 one states only the
# outcome, so each note says what its own article does.
_SHARED_SINCE_1958 = ("A shared drive: under a rule in place since 1958, no "
                      "championship points were awarded for it.")
_SECOND_CAR = ("The team's second car, when the team had entered only one car "
               "for the championship, so not eligible for points.")
_WP = "https://en.wikipedia.org/wiki/"
UNPAID_INSIDE_THE_PAID_PLACES = {
    (1957, 5, "collins"): (
        "Shared Trintignant's car and drove 3 of its 88 laps: Trintignant "
        "received all 3 points for fourth, as Collins was judged not to have "
        "driven a significant number of laps.", _WP + "1957_British_Grand_Prix"),
    (1958, 8, "mclaren-d"): (_F2, _WP + "1958_German_Grand_Prix"),
    (1958, 10, "gregory"): (_SHARED, _WP + "1958_Italian_Grand_Prix"),
    (1958, 10, "carroll-shelby"): (_SHARED, _WP + "1958_Italian_Grand_Prix"),
    (1960, 1, "moss"): (_SHARED_SINCE_1958, _WP + "1960_Argentine_Grand_Prix"),
    (1960, 1, "trintignant"): (_SHARED_SINCE_1958, _WP + "1960_Argentine_Grand_Prix"),
    (1963, 4, "g-hill"): (
        "Push-started on the grid, for which the organisers gave a one-minute "
        "penalty; no championship points were awarded for his third place.",
        _WP + "1963_French_Grand_Prix"),
    # The 1967 article marks the car Formula Two and pays fifth place's 2
    # points to Bonnier, sixth on the road; it does not state the rule.
    (1967, 7, "oliver"): (
        "A Formula Two car, run in the same race as the Formula One field; "
        "the 2 points for fifth went to the next Formula One car.",
        _WP + "1967_German_Grand_Prix"),
    (1969, 7, "pescarolo"): (_F2, _WP + "1969_German_Grand_Prix"),
    (1969, 7, "attwood"): (_F2, _WP + "1969_German_Grand_Prix"),
    (1984, 14, "jo-gartner"): (_SECOND_CAR, _WP + "1984_Italian_Grand_Prix"),
    (1984, 14, "berger"): (_SECOND_CAR, _WP + "1984_Italian_Grand_Prix"),
    (1987, 16, "yannick-dalmas"): (_SECOND_CAR, _WP + "1987_Australian_Grand_Prix"),
}

# F1DB constructor id -> this database's constructor id, for the seven that
# do not already share one. Six are spelling; the seventh is not.
F1DB_CONSTRUCTORS = {
    "honda": "honda-works",
    "talbot-lago": "lago",
    "leyton-house": "leyton",
    "prost": "prost-gp",
    "stewart": "stewart-gp",
    "surtees": "surtees-team",
    # F1DB splits the Faenza team's 2024 name from its 2025 one; this
    # register holds the continuing team under a single id.
    "rb": "racing-bulls",
}

# Constructors this database holds that F1DB has no constructor for, with the
# reason. Declared rather than forced: a mapping invented to make a join
# succeed is a fabrication with a foreign key on it.
F1DB_NON_MAPPING = {
    "rob-walker":
        "F1DB models R.R.C. Walker Racing Team as an ENTRANT, not a "
        "constructor, which is right: Rob Walker never built a car. He "
        "entered other people's - the Cooper T51 Moss won Argentina 1958 in, "
        "and later Lotuses. This database records him as a constructor "
        "because the race records credit the win to 'Cooper-Climax' entered "
        "by Walker and the constructor column had to hold something. The two "
        "models disagree; neither is wrong on the facts.",
}


def _read_pipe(path, fields):
    """Read one of the generated register files, checking the field count on
    every line. A short row is a truncated file, not something to pad."""
    rows = []
    with open(os.path.abspath(path), encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("|")
            if len(parts) != fields:
                raise SystemExit(
                    f"{os.path.basename(path)}:{n}: {len(parts)} fields, "
                    f"expected {fields}. Rerun tools/f1db_fetch.py.")
            rows.append([p.strip() or None for p in parts])
    return rows


def load_chassis():
    """chassis_id, constructor_id, name, full_name"""
    return _read_pipe(CHASSIS_FILE, 4)


def load_engines():
    """engine_id, manufacturer_id, name, full_name, capacity_l, config, aspiration"""
    return _read_pipe(ENGINES_FILE, 7)


def load_f1db_constructors():
    """constructor_id, name, full_name, country_id"""
    return _read_pipe(F1DB_CONS_FILE, 4)


def load_f1db_entrant_names():
    """{entrant_id: name}, off F1DB's entrant register (UR-14)."""
    return {eid: name for eid, name in _read_pipe(F1DB_ENTRANTS_FILE, 2)}


def load_f1db_tyre_names():
    """{tyre_manufacturer_id: name}, off F1DB's register of them (UR-14)."""
    return {tid: name for tid, name in _read_pipe(F1DB_TYRES_FILE, 2)}


def load_entrants():
    """year, entrant_id, constructor_id, engine_manufacturer_id,
    [chassis_ids], [engine_ids], [tyre_ids]

    The three id lists are lists because F1DB writes them as lists whenever a
    constructor ran more than one in a season and does not say which ran
    where. Splitting them into separate rows here would invent the pairing.
    """
    out = []
    for (year, entrant, cons, eng_man, chassis, engines,
         tyres) in _read_pipe(ENTRANTS_FILE, 7):
        out.append((int(year), entrant, cons, eng_man,
                    (chassis or "").split("+") if chassis else [],
                    (engines or "").split("+") if engines else [],
                    (tyres or "").split("+") if tyres else []))
    return out


def constructor_for_f1db(f1db_id, year=None):
    """This database's constructor id for an F1DB one.

    `year` matters for the same reason it does in constructor_id_for() above:
    one name can be two teams. F1DB's `alfa-romeo` covers three entities -
    the works team that won the first two championships, the works return of
    1979-85, and the naming rights Sauber raced under from 2019. This
    register's `alfa-romeo` is only the first two, and its own note says so.

    Without the year, Zhou Guanyu's fastest laps at Suzuka 2022 and Bahrain
    2023 were credited to a constructor whose last entry was 1985, thirty-
    seven years earlier. Nothing caught it, because no check asked whether an
    entry's constructor was actually racing that season. One does now.
    """
    from data import teams as _T
    if year is not None:
        renamed = F1DB_CONSTRUCTORS_BY_YEAR.get(f1db_id)
        if renamed:
            for lo, hi, target in renamed:
                if lo <= year <= (hi or year):
                    return target
    if f1db_id in _T.F1DB_CONSTRUCTOR_ALIASES:
        return _T.F1DB_CONSTRUCTOR_ALIASES[f1db_id]
    return F1DB_CONSTRUCTORS.get(f1db_id, f1db_id)


# F1DB ids whose meaning depends on the season. from_year, to_year, target.
F1DB_CONSTRUCTORS_BY_YEAR = {
    "alfa-romeo": [(2019, 2023, "sauber")],
}


def load_f1db_countries():
    """country_id, name, alpha3, demonym"""
    return _read_pipe(F1DB_COUNTRIES_FILE, 4)


def load_f1db_drivers():
    """driver_id, name, first_name, last_name, date_of_birth, date_of_death,
    abbreviation, nationality_country_id, place_of_birth,
    country_of_birth_country_id, permanent_number"""
    return _read_pipe(F1DB_DRIVERS_FILE, 11)


# How F1DB states a relation between two drivers, and how it states the same
# relation from the other driver's side (PD-46). The keys are the whole of
# F1DB's vocabulary (FamilyRelationshipType in its schema), used or not, so
# that a type is refused only when F1DB adds one. None is a type whose other
# side F1DB has no word for: it can name a sibling's child-in-law, and not a
# parent-in-law's sibling.
RELATION_INVERSES = {
    "PARENT": "CHILD", "CHILD": "PARENT",
    "PARENT_IN_LAW": "CHILD_IN_LAW", "CHILD_IN_LAW": "PARENT_IN_LAW",
    "SPOUSE": "SPOUSE",
    "SIBLING": "SIBLING", "HALF_SIBLING": "HALF_SIBLING",
    "SIBLING_IN_LAW": "SIBLING_IN_LAW",
    "GRANDPARENT": "GRANDCHILD", "GRANDCHILD": "GRANDPARENT",
    "PARENTS_SIBLING": "SIBLINGS_CHILD", "SIBLINGS_CHILD": "PARENTS_SIBLING",
    "PARENTS_SIBLINGS_CHILD": "PARENTS_SIBLINGS_CHILD",
    "GRANDPARENTS_SIBLING": "SIBLINGS_GRANDCHILD",
    "SIBLINGS_GRANDCHILD": "GRANDPARENTS_SIBLING",
    "SIBLINGS_CHILD_IN_LAW": None,
}

# The relations F1DB states on one driver's entry and not on the other's,
# though it has a word for the other side: (driver, related driver, type), in
# F1DB's ids, and what the rows around it say. The missing side is not filled
# in - the table holds what F1DB states - and verify.py refuses one that is
# not named here.
ONE_SIDED_RELATIONS = {
    ("pietro-fittipaldi", "max-papis", "PARENTS_SIBLING"):
        "F1DB gives Emerson Fittipaldi as Pietro's grandparent and as Papis's "
        "parent-in-law, so Papis is his uncle by marriage; Papis's own entry "
        "names Emerson alone",
}


def load_f1db_driver_relations():
    """driver_id, related_driver_id, type: what the second driver is to the
    first, as the first one's F1DB entry states it. In F1DB's ids."""
    return _read_pipe(F1DB_RELATIONS_FILE, 3)


def load_f1db_driver_totals():
    """(release, {driver_id: (wins, poles, fastest_laps)}): F1DB's own career
    totals, from the release tools/f1db_totals_fetch.py read. The release is
    returned because the totals come from a release artefact, not the clone
    the rest of the F1DB files are read from; the refresh fetches both for the
    same release, and verify.py fails when they differ (CR-69)."""
    return _totals_release(F1DB_TOTALS_FILE), {
        r[0]: tuple(int(v) for v in r[1:4]) for r in _read_pipe(F1DB_TOTALS_FILE, 6)}


def load_f1db_driver_grid_laps():
    """{driver_id: (best_grid, laps)}: F1DB's own best starting grid position
    and race laps per driver, from the same file as the totals above. The
    grid is None for a driver F1DB never places on one. verify.py holds the
    race records to both (PD-45)."""
    return {r[0]: (int(r[4]) if r[4] else None, int(r[5]))
            for r in _read_pipe(F1DB_TOTALS_FILE, 6)}


def load_f1db_constructor_totals():
    """(release, {f1db_constructor_id: wins}): F1DB's own published race wins
    per constructor, read by tools/f1db_totals_fetch.py from the same release
    artefact as the driver totals. The ids are F1DB's; constructor_for_f1db()
    maps them. verify.py holds a constructor still racing to them (CR-117)."""
    return _totals_release(F1DB_CONS_TOTALS_FILE), {
        r[0]: int(r[1]) for r in _read_pipe(F1DB_CONS_TOTALS_FILE, 2)}


def _totals_release(path):
    with open(os.path.abspath(path), encoding="utf-8") as f:
        m = re.search(r"^# Source: F1DB (\S+) \(", f.read(), re.M)
    if not m:
        raise SystemExit(f"{os.path.basename(path)} names no F1DB release. "
                         f"Rerun tools/f1db_totals_fetch.py.")
    return m.group(1)


def f1db_harvest_release():
    """The F1DB release tools/f1db_fetch.py read the harvest from, as
    harvest/f1db_drivers.txt's header names it - the release
    tools/f1db_totals_fetch.py reads by default, and the one verify.py holds
    the career totals to (CR-69)."""
    with open(os.path.abspath(F1DB_DRIVERS_FILE), encoding="utf-8") as f:
        m = re.search(r"^# Source: F1DB (\S+) \(", f.read(), re.M)
    if not m:
        raise SystemExit("f1db_drivers.txt names no F1DB release. Rerun "
                         "tools/f1db_fetch.py.")
    return m.group(1)


def load_entrant_drivers():
    """year, entrant_id, constructor_id, engine_manufacturer_id, driver_id,
    {rounds}, test_driver

    `rounds` comes back as a set of integers. An empty set means the source
    gave no rounds at all - a test driver who never entered a race - and the
    caller must skip the row rather than read it as "every round"."""
    out = []
    for (year, entrant, cons, eng_man, driver, rounds,
         test) in _read_pipe(ENTRANT_DRIVERS_FILE, 7):
        out.append((int(year), entrant, cons, eng_man, driver,
                    parse_rounds(rounds), test == "1"))
    return out


def parse_rounds(spec):
    """'1-10' / '1,4-5' / '3' -> {1..10} / {1,4,5} / {3}. Empty -> set()."""
    out = set()
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, _, hi = part.partition("-")
            out.update(range(int(lo), int(hi) + 1))
        else:
            out.add(int(part))
    return out


def format_rounds(rounds):
    """{1, 2, 4, 5, 6} -> '1-2,4-6': a set of rounds written back as ranges,
    every unbroken run as one, which is how season_entries.rounds carries
    it. It is not F1DB's text verbatim: entrant_drivers.txt as harvested
    from v2026.23.0 writes one pair of adjacent rounds as '9,10'."""
    runs, out = sorted(rounds), []
    i = 0
    while i < len(runs):
        j = i
        while j + 1 < len(runs) and runs[j + 1] == runs[j] + 1:
            j += 1
        out.append(str(runs[i]) if i == j else f"{runs[i]}-{runs[j]}")
        i = j + 1
    return ",".join(out)


# F1DB driver id -> this database's driver id, where the names do not match
# on their own. Three of them; written out and checked one at a time.
F1DB_DRIVER_ALIASES = {
    "jj-lehto": "jarvilehto",       # JJ Lehto raced as Jyrki Jarvilehto
    "carlos-sainz-jr": "sainz",     # this register holds only the son
    "guanyu-zhou": "zhou",          # given name first in one, family in the other
}

# F1DB drivers that look like a register entry and are NOT one. Declared, so
# that a later widening of the name match cannot quietly pick them up.
F1DB_DRIVER_NON_MAPPING = {
    "emilio-de-villota":
        "Kept out of the NAME-based resolver, not out of the register. This "
        "register's `de-villota` is MARIA de Villota, who tested for Marussia "
        "and never entered a Grand Prix. Emilio is a different person - her "
        "father - who entered fifteen between 1976 and 1982, and he now has "
        "his own row under his own F1DB id. The two must never be joined, "
        "which is what this entry prevents.",
}


def resolve_f1db_drivers(our_drivers):
    """F1DB driver id -> this database's driver id, by normalised name.

    `our_drivers` is {our_id: full_name}. Only names that match are returned;
    F1DB holds 917 drivers and this register holds a few hundred, so most
    have no counterpart and that is not an error.

    Two safeguards, both learned the hard way. If two F1DB drivers normalise
    onto the same register entry, NEITHER is mapped - that is the Piquet and
    Piquet Jr failure, where stripping a suffix gave the son his father's 23
    wins. And a register name that no F1DB driver matches is simply left
    unmapped; nothing is created from a bulk feed.
    """
    ours_by_id = set(our_drivers)
    ours = {}
    for did, name in our_drivers.items():
        key = _norm(name)
        ours.setdefault(key, []).append(did)
    aliases = {_norm(k): v for k, v in DRIVER_ALIASES.items()}

    hits = {}
    for f1db_id, name, first, last, *_rest in load_f1db_drivers():
        if f1db_id in ours_by_id:
            # Admitted under its own F1DB id, so it maps to itself and can
            # never be pulled onto a namesake by the name match below.
            hits.setdefault(f1db_id, set()).add(f1db_id)
            continue
        if f1db_id in F1DB_DRIVER_NON_MAPPING:
            continue
        if f1db_id in F1DB_DRIVER_ALIASES:
            hits.setdefault(F1DB_DRIVER_ALIASES[f1db_id], set()).add(f1db_id)
            continue
        for candidate in (name, f"{first or ''} {last or ''}"):
            key = _norm(candidate or "")
            target = aliases.get(key) or (ours[key][0] if key in ours
                                          and len(ours[key]) == 1 else None)
            if target:
                hits.setdefault(target, set()).add(f1db_id)
                break
    out, collisions = {}, {}
    for our_id, f1db_ids in hits.items():
        if len(f1db_ids) > 1:
            collisions[our_id] = sorted(f1db_ids)
            continue
        out[f1db_ids.pop()] = our_id
    return out, collisions


def _read_named(path, rerun):
    """Read a generated file by its column HEADER, not by position.

    Positional reads of a file another tool writes are a standing trap: adding
    engine_manufacturer_id to entrants.txt once shifted every field the spec
    harvest read, so every chassis looked never-entered and a seventy-minute
    run returned nothing. Reading by name costs one line and cannot do that.

    Returns [] when the harvest has not been run - these files are optional
    and the build must work without them.
    """
    path = os.path.abspath(path)
    if not os.path.exists(path):
        return []
    name = os.path.basename(path)
    cols, rows = None, []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#"):
                if "|" in line:
                    # The header may carry a trailing note after the last
                    # column, separated by run of spaces - entrants.txt has
                    # done so since v2.9. Positional readers never saw it;
                    # this one would take the note as part of the name.
                    cols = [re.split(r"\s{2,}", c.strip())[0]
                            for c in line.lstrip("# ").split("|")]
                continue
            if not line.strip():
                continue
            parts = line.split("|")
            if cols is None or len(parts) != len(cols):
                raise SystemExit(
                    f"{name}: {len(parts)} fields, expected "
                    f"{len(cols) if cols else '?'}. Rerun {rerun}.")
            rows.append({c: (v.strip() or None) for c, v in zip(cols, parts)})
    return rows


# Markup in a text value: an HTML or wikitext tag, a comment, or a character
# entity. No column of the database holds one - a value that reaches a page
# or a meta description is printed as written, so a tag in one is a tag on
# the page (CD-54). build.py refuses one in the spec harvest; verify.py holds
# every text column of every table to it. A wikitext link's bracket is
# WIKILINK's, below.
MARKUP = re.compile(r"<\s*/?\s*[A-Za-z][A-Za-z0-9]*(\s[^<>]*)?/?\s*>|<!--"
                    r"|&[A-Za-z]+;|&#[0-9]+;|&#x[0-9A-Fa-f]+;")

# A wikitext link's bracket, left in a value by a harvest that did not pair
# it (CR-76): "Petronas E10Aramco]] branding" in a car's fuel, "Harry Pot for
# Anefo ]]" in a photograph's credit, printed as written on the page. The
# spec harvest's reader (build.py's _plain()) and the credit rule
# (clean_credit below) remove one, and verify.py holds every text column to
# it.
# MARKUP's sibling rather than part of it, because a JSON value may hold
# "]]" as its own syntax - the geometry overlay's coordinates do, in a merged
# local copy - and verify.py exempts a value that parses as JSON.
WIKILINK = re.compile(r"\[\[|\]\]")

# A template Commons could not fill in, printed instead of a value (CR-81):
# a parameter nobody gave it, "{{{photographer}}}", or its complaint about
# one it does not know, "Error in template * unknown parameter name". A
# "}}}" alone counts too: it is the end of one, or of raw wikitext's nested
# templates, and is no more a value. The credit rule (clean_credit below) reads a field holding either as naming
# nobody, and verify.py holds every text column to it, a value that parses
# as JSON exempt as it is from WIKILINK: "}}}" closes a nested object there.
TEMPLATE_RESIDUE = re.compile(r"\{\{\{|\}\}\}|\bError in template\b", re.I)


def page_title(title):
    """A Wikipedia article's title in the one spelling the harvests use.

    MediaWiki reads an underscore as a space, a run of either as one, and the
    first letter as a capital, so "Toro_Rosso_STR2" and "Toro Rosso STR2" are
    one page. tools/wikispec_fetch.py keys its rows on this spelling.
    """
    t = " ".join(title.replace("_", " ").split())
    return t[:1].upper() + t[1:]


def load_car_specs():
    """The Wikipedia infobox harvest, keyed by the file's own column names.

    One row to an article, under the title page_title() gives it. The STR2's
    page was once held twice, in two spellings, and its two chassis were then
    two families to everything that groups chassis by article (PM-58).
    """
    rows = _read_named(SPECS_FILE, "tools/wikispec_fetch.py")
    held = {}
    for row in rows:
        article = row["article"]
        page = page_title(article)
        if page in held:
            raise SystemExit(
                f"harvest/car_specs.txt: {held[page]!r} and {article!r} are "
                f"one article; its chassis belong on one row, joined with '+'")
        held[page] = article
        if article != page:
            raise SystemExit(
                f"harvest/car_specs.txt: write {article!r} as {page!r}, "
                f"the spelling page_title() in data/harvest.py gives it")
    return rows


# One designer, one spelling (CR-83). The car articles spell a few designers
# with an accent on one page and without it on another, or with a hyphen on
# one and a space on the next, and the harvest file keeps what each page
# wrote. So the correction is made here, on the way into the database, where
# the next harvest cannot undo it. Only an accent, a hyphen or a capital is
# corrected: two names that differ by a letter ("David Neilsen", "David
# Neilson") are not known to be one person until a source says so.
# spelling an article uses -> (the one kept, why)
DESIGNER_SPELLINGS = {
    "Loic Bigois": ("Loïc Bigois",
                    "his own article's title; 'Loic Bigois' redirects to it"),
    "Gerard Ducarouge": ("Gérard Ducarouge",
                         "his own article's title; 'Gerard Ducarouge' "
                         "redirects to it"),
    "Nicoló Petrucci": ("Nicolò Petrucci", "his own article's title"),
    "Jean Jacques His": ("Jean-Jacques His",
                         "no article of his own; the spelling of three of the "
                         "six car articles that name him, and how a French "
                         "compound forename is usually written"),
    "Rene Hilhorst": ("René Hilhorst",
                      "no article of his own; the spelling of the three "
                      "Toyota articles, where the Minardi and Sauber ones "
                      "leave the accent off"),
}


def one_designer_spelling(rows, spellings=None):
    """`rows` of load_car_specs() with each designer spelt one way.

    A declared spelling no article uses any longer stops the build, so the
    list cannot outlive the pages it corrects.
    """
    spellings = DESIGNER_SPELLINGS if spellings is None else spellings
    used, out = set(), []
    for row in rows:
        held = row["designers"]
        for wrong, (right, _why) in spellings.items() if held else ():
            held, n = re.subn(rf"(?<![\w-]){re.escape(wrong)}(?![\w-])", right, held)
            if n:
                used.add(wrong)
        out.append({**row, "designers": held})
    idle = sorted(set(spellings) - used)
    if idle:
        raise SystemExit(f"DESIGNER_SPELLINGS in data/harvest.py: no car "
                         f"article names {', '.join(idle)}; take it out")
    return out


def car_specs_read_on():
    """The ISO day the car articles were read, from the harvest's header.

    An article read in mid-season gives a car's figures to that day, so the
    records it is compared with are counted to it too (DA-38).
    """
    with open(SPECS_FILE, encoding="utf-8") as f:
        head = f.readline()
    m = re.search(r" on (\d{4}-\d{2}-\d{2})\.", head)
    if m is None:
        raise SystemExit(f"harvest/car_specs.txt: its first line names no day "
                         f"it was read: {head.strip()!r}")
    return m.group(1)


def load_chassis_rounds():
    """The car articles' results tables, a row per driver per round
    (tools/wikichassis_fetch.py, PM-09)."""
    return _read_named(CHASSIS_ROUNDS_FILE, "tools/wikichassis_fetch.py")


# Where a car article's results table and F1DB's entry list disagree about
# which car a driver raced in a round, F1DB's entry list stands, and that
# article's table for that season fills nothing (build.py, rule three of the
# chassis linkage). Each (article, season) the two disagree on is declared
# here with what each side says. An undeclared one stops the build, and so
# does a declaration the harvest no longer bears out: either is the two
# sources moving, which is a person's to read.
CHASSIS_ROUND_DISAGREEMENTS = {
    # A name each side gives the same car differently.
    ("Eagle Mk1", 1967): "The article is the Eagle Mk1's; F1DB enters the "
        "car as the T1F or the T1G.",
    ("Eagle Mk1", 1968): "The article is the Eagle Mk1's; F1DB enters the "
        "car as the T1F or the T1G.",
    ("Eagle Mk1", 1969): "The article is the Eagle Mk1's; F1DB enters the "
        "car as the T1F.",
    ("McLaren M7A", 1969): "The article is the M7A's, matched to the M7A "
        "alone; F1DB enters some of the cars in its 1969 rows as the M7B.",
    ("McLaren M7A", 1970): "The article is the M7A's, matched to the M7A "
        "alone; F1DB enters the cars in its 1970 rows as the M7C, or gives "
        "the entrant the M7D and the M14D.",
    ("McLaren M7A", 1971): "The article is the M7A's, matched to the M7A "
        "alone; F1DB enters the cars in its 1971 rows as the M7C.",
    ("Ferrari 312", 1969): "The article is the Ferrari 312's, matched to the "
        "312/66 and 312/67; F1DB enters the 1969 car as the 312/69, and "
        "gives some 1969 entrants the 312/68 beside it.",
    ("Hill GH1", 1975): "The article puts Stommelen in the GH1 at round 3; "
        "F1DB's entry list gives his entrant the Lola T370 and T371 there.",
    ("Lola T370", 1975): "The article puts Graham Hill in the T370 at round "
        "5; F1DB's entry list gives him the Hill GH1.",
    ("Lancia D50", 1956): "The article puts Scuderia Ferrari's drivers in "
        "the Lancia D50; F1DB's entry list gives the team the Ferrari 555 "
        "alone.",
    ("Lancia D50", 1957): "The article puts Scuderia Ferrari's drivers in "
        "the Lancia D50; F1DB's entry list gives the team the Ferrari 801 "
        "alone.",
    ("Coloni C4", 1992): "The article puts Andrea Moda's drivers in the "
        "Coloni C4; F1DB's entry list gives the team the Andrea Moda C4B and "
        "S921.",
    ("McLaren M14A", 1970): "The table's chassis cell names the M14D; "
        "F1DB's entry list gives the entrant the M14A.",
    ("Shadow DN3", 1976): "The table's chassis cell names the DN3; F1DB's "
        "entry list gives the entrant the DN3B.",
    ("Ferrari 312T", 1978): "The table's chassis cell names the 312T2B; "
        "F1DB's entry list gives Ferrari the 312T2 and the 312T3 that year.",
    ("Lola LC88", 1989): "The table's chassis cell names the LC88C; F1DB's "
        "entry list gives the entrant the LC88B and the LC89.",
    # A car each side names differently for one driver in one round.
    ("Arrows A6", 1984): "The article puts Surer in the A6 at round 6; "
        "F1DB's entry list gives him the A7.",
    ("Cooper T45", 1959): "The article puts Keith Greene and another driver "
        "in the T45; F1DB's entry lists give them the T43, or the T43 and "
        "the T51.",
    ("Ferrari 156 F1", 1961): "The article puts Mairesse in the 156 at "
        "round 3; F1DB's entry list gives him a Lotus 18.",
    ("Ferrari 156 F1", 1964): "The article puts Pedro Rodriguez in the 156 "
        "at round 10; F1DB's entry list gives his entrant the 1512 and the "
        "158.",
    ("Lotus 18", 1962): "The article puts two drivers in the Lotus 18; "
        "F1DB's entry lists give one the ENB F1 and the other the Lotus 24.",
    ("Lotus 72", 1970): "The article puts Soler-Roig in the 72 at round 4; "
        "F1DB's entry list gives his entrant the 49C alone.",
    ("Matra MS10", 1968): "The article puts Beltoise in the MS10 at round "
        "2; F1DB's entry list gives him the MS7.",
}


def load_article_images():
    """The Commons lead-image references and their attribution.

    Every row is a licence obligation, not a decoration: where a file's
    licence requires attribution, the artist line travels with it or the row
    was refused at harvest time.
    """
    return _read_named(IMAGES_FILE, "tools/wikimedia_images.py")


IMAGE_VERDICTS = ("shows_car", "no_car", "cannot_tell")


def load_image_looks(path=IMAGE_LOOKS_FILE):
    """What a model saw in each car article's photograph (PM-07).

    Kept by hand, so held to its shape here: a verdict outside the three, a
    second look at one article, a look with no model or no day, or a verdict
    other than 'shows_car' that does not say what was seen, stops the build.
    """
    rows, seen_articles = _read_named(path, "nothing: it is kept by hand"), set()
    for r in rows:
        where = f"image_looks: {r['article']}"
        if not r["article"] or not r["file_name"]:
            raise SystemExit(f"{where} names no article or no file.")
        if r["article"] in seen_articles:
            raise SystemExit(f"{where} has two verdicts.")
        seen_articles.add(r["article"])
        if r["verdict"] not in IMAGE_VERDICTS:
            raise SystemExit(f"{where} has the verdict {r['verdict']!r}, not "
                             f"one of {', '.join(IMAGE_VERDICTS)}.")
        if r["verdict"] != "shows_car" and not r["seen"]:
            raise SystemExit(f"{where} is {r['verdict']} and does not say "
                             f"what was seen.")
        if not r["looked_by"] or not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}", r["looked_on"] or ""):
            raise SystemExit(f"{where} does not say which model looked, or "
                             f"on what day.")
    return rows


def load_category_images():
    """The Commons-category photographs of chassis no article describes.

    The same licence obligation as load_article_images(), on a weaker claim:
    a Commons editor filed the file under a category named for the chassis.
    The build holds these rows at 'catalogued'.
    """
    return _read_named(CATEGORY_IMAGES_FILE,
                       "tools/wikimedia_images.py --route category")


def load_circuit_images():
    """The aerial photograph of each circuit whose article carries one
    (VD-61): the same licence obligation as load_article_images(), keyed on
    the circuit. See CIRCUIT_PHOTOGRAPH below for which file qualifies."""
    return _read_named(CIRCUIT_IMAGES_FILE,
                       "tools/wikimedia_images.py --route circuit")


# =====================================================================
# Circuit articles (harvest/circuit_articles.txt, VD-47)
#
# Which Wikipedia article describes each circuit, read from the List of
# Formula One circuits by tools/circuit_articles.py and matched on country,
# seasons and races held - never on the name. build.py loads it into
# circuits.article and circuits.article_section (VD-61), and verify.py
# cross-checks every row against the register and the loaded columns against
# the file. What follows are the declared exceptions the harvest and the
# check both read.
# =====================================================================

# One list row that this register holds as several circuits. The list's
# Nurburgring row covers 1951-2020 and 41 races: the Nordschleife's 22 and
# the GP-Strecke's 19. Wikipedia has one article for both - "Nurburgring
# Nordschleife" redirects into a section of it - so both map to it, and the
# check compares the row with the union of their seasons and the sum of
# their races, never with either alone.
CIRCUIT_ARTICLE_SPLITS = [
    ("nordschleife", "nurburgring-gp"),
]

# A country the list names by the state of the day, and the register's
# country for the same ground. Not a COUNTRY_ALIASES entry: that is a
# spelling of a registry country, and West Germany is not one.
HISTORIC_COUNTRIES = {
    "West Germany": "Germany",     # AVUS, 1959
}

# A circuit no source maps to an article, and the known_gaps key that says
# why. verify.py fails on a circuit that is neither mapped nor named here,
# unless it has races and every one of them postdates the list read - a new
# venue, which the next harvest reaches. A circuit with no race at all, like
# this one, has no such excuse.
CIRCUIT_ARTICLE_GAPS = {
    "nurburgring-sudschleife": "circuit-article-sudschleife",
}

# An admitted Wikidata id (data/circuits.py WIKIDATA_CIRCUITS) that is known
# to be wrong, and the issue that will correct it. The article check compares
# each mapped article's Wikidata entity with the admitted one; a declared
# disagreement holds the article to the right id instead, so the row keeps an
# independent check until the admission is corrected. verify.py fails on a
# declaration that no longer matches what data/circuits.py admits, so the fix
# deletes its line here too.
#
# Empty since PM-63 (#727): Long Beach had been admitted as Q16739, which is
# the CITY, with the circuit's own OSM relation - so the length check, which
# measures the relation and not the entity, passed it. The circuit is
# Q173889, the entity its article carries.
CIRCUIT_WIKIDATA_WRONG = {
    # circuit_id: (the admitted id, which is wrong; the article's, which is right)
}


# A mapped row whose article is not the circuit's, and why, so that the
# circuit route of tools/wikimedia_images.py takes no photograph from it. A
# photograph of the wrong place under the circuit's name is what the ruling
# of 2026-09-24 exists to prevent. The three rows that link a SECTION of a
# larger article - Fair Park, the Bugatti Circuit, Zeltweg Air Base - need
# no line here: `section` already says so, and the route refuses every one.
# verify.py fails on a line here that no longer names a mapped circuit.
CIRCUIT_ARTICLE_NOT_THE_CIRCUIT = {
    "caesars-palace": "the list links the race, Caesars Palace Grand Prix, "
                      "and not an article about the circuit",
}

# Which body image of a circuit's article stands for the circuit (VD-61,
# ruled 2026-09-30): a JPEG whose file name names the circuit and says one of
# these words - an aerial or satellite photograph, which shows the whole
# circuit. Nothing else. The article's lead image is a track map beside the
# outline the circuit page already draws; any other named body JPEG picks
# cars, a music festival, a statue and a road car. A circuit with no such
# file has no photograph, which fails closed. The harvest applies it, the
# build refuses a row that breaks it, and verify.py re-applies it.
CIRCUIT_PHOTOGRAPH = re.compile(r"skysat|aerial|luftaufnahme", re.I)
CIRCUIT_PHOTOGRAPH_SUFFIX = (".jpg", ".jpeg")

# A file whose own name carries a copyright mark is refused on the circuit
# route, whatever its licence says. `Luftaufnahme (c)Red Bull Ring.jpg` is
# uploaded as its uploader's own work under CC BY-SA 4.0 while its
# description says "(c) Red Bull Ring", with no permission ticket: the grant
# is in doubt, and a reference that states a licence to every reader of this
# database is not the place to settle it (VD-61 review). Refusing fails
# closed, as the GFDL Nurburgring file's missing author does.
CIRCUIT_PHOTOGRAPH_MARKED = re.compile(r"\(c\)|\u00a9", re.I)

# What "names the circuit" may be named BY: the article's title, the list's
# link text, the register's name and official name - but only a form that
# names a venue rather than a place. A third of the register's short names
# are the town, the suburb or the hill (Long Beach, Sebring, Kyalami,
# Montjuic), and "Long Beach aerial view.jpg" is the city. A form counts when
# it carries one of these words, or is one of the one-word -ring names in
# CIRCUIT_RING_NAMES - listed, because a word ending in -ring is as often a
# town: Sebring is one. "Park" stays: every such name in the register is a circuit's
# (Istanbul Park, Donington Park), Albert Park's included, whose roads are
# the circuit. A circuit none of whose forms counts (AVUS, Rouen-les-Essarts)
# takes no photograph, which fails closed.
CIRCUIT_VENUE_WORD = re.compile(
    r"\b(circuit|circuito|autodromo|autodrom|autodrome|speedway|raceway|"
    r"racing course|international|park|ring)\b", re.I)
CIRCUIT_RING_NAMES = {"hungaroring", "hockenheimring", "nurburgring",
                      "madring"}


def _fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c))


def circuit_name_forms(article, linked_as, name, official_name):
    """The names a circuit's photograph may be named by, in a stable order:
    those of the four that name a venue (CIRCUIT_VENUE_WORD)."""
    out = []
    for f in (article, (linked_as or "").split("#")[0], name, official_name):
        if f and f not in out and (CIRCUIT_VENUE_WORD.search(_fold(f))
                                   or _fold(f).lower() in CIRCUIT_RING_NAMES):
            out.append(f)
    return out


def circuit_file_names(file_name, forms):
    """Does the file name hold one of `forms`, letters and digits only? The
    build's and verify.py's test, looser than the harvest's word-boundary
    one, so it is a second route to the same answer."""
    def alnum(s):
        return re.sub(r"[^a-z0-9]", "", _fold(s).lower())
    have = alnum(file_name)
    return any(alnum(f) and alnum(f) in have for f in forms)


# =====================================================================
# The circuit gallery (harvest/circuit_gallery.txt, AF-97)
#
# More photographs of a circuit than the one aerial view: the grandstands,
# the pit lane, a corner, the circuit in an earlier decade. The gallery route
# of tools/wikimedia_images.py takes them from the Wikimedia Commons category
# that the circuit's own Wikidata item names (P373) - the item its mapped
# article carries - and never from a search. The rules are here, once: the
# harvest applies them, the build refuses a row that breaks the ones a row
# can show, and verify.py re-applies those from the database.
#
# A circuit's category holds what was photographed at the circuit as well as
# what is of it: on the first run, 160 of the files filed directly under
# Silverstone's said in their names or their other categories that they were
# of something else: a car, a race meeting, an ice cream van. Three rules
# keep to the place:
#
#   1. The file is filed directly under the circuit's category. Its
#      subcategories are races, people and circuit maps, and are not read.
#   2. Its name names the circuit (circuit_gallery_forms).
#   3. Every other visible category it is filed under is about a place, a
#      part of a circuit or a date (CIRCUIT_GALLERY_FILED). A photograph
#      filed as a Porsche, a driver or a race meeting too is of that. This
#      is a list of what is let through rather than of what is not, because
#      the names of cars and people have no end, so it fails closed.
#
# Nothing here establishes what a photograph shows. The claim is a Commons
# editor's filing, so the rows sit at 'catalogued', the race route's rung.
# =====================================================================

# How many photographs a circuit keeps, and how many of them one
# photographer may have taken. Eight is the figure the item asked for; the
# second keeps eight frames of one afternoon from being the whole gallery -
# Monza's category holds eight that one visitor numbered in turn.
CIRCUIT_GALLERY_KEPT = 8
CIRCUIT_GALLERY_PER_AUTHOR = 2

# A circuit whose photographs are in a category narrower than the one its
# Wikidata item names. The Nurburgring's item is the whole complex and both
# circuits there carry it, so a file under `Category:Nürburgring` says which
# of the two it is of to neither, and neither takes it. Commons keeps the
# Nordschleife its own subcategory of that one, which the harvest checks. It
# keeps none for the GP-Strecke, which therefore has no gallery.
CIRCUIT_GALLERY_CATEGORY = {
    "nordschleife": "Category:Nordschleife",
}

# The categories whose title is not one of the circuit's names here, each
# read and accepted. Wikidata's P373 is one editor's line, and the words of
# the category count among the names a file may carry, so a category that
# named another place would bring in that place's photographs and vouch for
# them too. Any other category has to be named as the circuit is
# (circuit_gallery_category_refusal).
CIRCUIT_GALLERY_CATEGORY_NAMED = {
    # Commons' title is the track's; the article's is the park's.
    "albert-park": "Category:Melbourne Grand Prix Circuit",
    # Without Barcelona, which the article's title and the register carry.
    "catalunya": "Category:Circuit de Catalunya",
    # Commons' own titles for these four. None has a photograph the rules
    # admit so far, and a declared category is what lets one in later.
    "jeddah": "Category:Jeddah Street Circuit",
    "las-vegas": "Category:Las Vegas Street Circuit",
    "lusail": "Category:Losail International Circuit",
    "yeongam": "Category:Korean International Circuit",
}

# Files the rules let through that somebody looked at and that are not of
# the place, or whose credit names nobody. A list, because no word in their
# names tells them from the files beside them.
CIRCUIT_GALLERY_NOT_TAKEN = {
    "File:Sochi-Autodrom Rest on Grass.jpg": "is of a visitor",
    "File:500 mile race, Indianapolis LCCN2014693034.jpg": "is of a race",
    "File:Indianapolis 500 - Race Day (5820237056).jpg": "is of a race",
    "File:Suzuka Circuit Track Action 21-09-2024 (1).jpg":
        "is of cars waiting to practise",
    "File:Suzuka Circuit Track Action 21-09-2024.jpg":
        "is of a practice session",
    "File:Autodromo oscar y juan galvez gcba.jpg":
        "is credited to a page of a tourism site and to nobody",
}

# The words of a circuit's names that any circuit's may hold. What is left
# is what tells one from another, and a file must carry it whole.
CIRCUIT_GENERIC_WORDS = frozenset(
    "circuit circuito circuits autodromo autodromos autodrom autodrome "
    "international internacional internazionale nazionale permanente "
    "national speedway raceway racing race course street motor sports sport "
    "motorsport park ring grand prix gp strecke city airfield of the and de do da "
    "di del della du la le el e y".split())

# Rule 3: what else a file may be filed under. A part of a circuit, a view,
# an advertisement on a wall; what stands around it; and a date in a place -
# but not a date in a sport, which is a race meeting.
CIRCUIT_GALLERY_FILED = re.compile(
    r"circuits?\b|race ?tracks?\b|strecke\b|\baerial\b|satellite|grandstands?\b|"
    r"trib[uü]ne|towers?\b|start-finish|curbs?\b|kerbs?\b|\bpit lanes?\b|"
    r"inspection pits|grid boxes|pole position|escape roads?|gravel traps?|"
    r"media centers|\bviews? (of|from)\b|panoram|advertis(ing|ements)\b|"
    r"^(buildings|streets|roads|trees|arches|entrances|bridges|"
    r"(foot|overpass )bridges|(street )?signs|zebra crossings|avenues) in |"
    r"^images from the government of ", re.I)
CIRCUIT_GALLERY_DATED = re.compile(
    r"^((january|february|march|april|may|june|july|august|september|"
    r"october|november|december) )?\d{4} (in|at) "
    r"(?!.*\b(racing|motorsports?|sports?|formula|championship|series|"
    r"motorcycl\w*|cycling|automobiles?|transport|music|britcar)\b)", re.I)

# Rule 3's counterpart in the file's own name, for the files Commons has
# filed under the circuit alone: a map, a logo, a statue, a car, an accident,
# a concert or a meal is not the circuit, whatever its name also says. Nor is
# what a race series' name says it is of, a meeting: Monza's gallery held the
# badge on a car's wing under "Blancpain Gt Series Endurance Cup".
CIRCUIT_GALLERY_ELSEWHERE = re.compile(
    r"\b(maps?|logos?|plans?|layouts?|stamps?|statues?|busts?|memorials?|"
    r"monuments?|plaques?|accidents?|crash\w*|deaths?|fatal|podi\w*|cars?|"
    r"autos?|bikes?|motorcycles?|trucks?|vans?|drivers?|riders?|helmets?|"
    r"girls?|displays?|lap times?|charts?|diagrams?|concerts?|festivals?|hotels?|restaurants?|bars?|champagne|"
    r"spitfire|signage|merchandise|series|endurance|championships?|"
    r"\w*le ?mans\w*|motogp|imsa|wtcc\w*|btcc|dtm|wec|fim|super gt|"
    r"zweikampf|driving experience)\b", re.I)

# What a photograph of the circuit is a photograph OF: a part of it. Files
# that say so are taken before those that name the circuit and no more.
CIRCUIT_GALLERY_PART = re.compile(
    r"\b(corners?|curv[ae]s?|kurven?|turns?|virage|bends?|esses|straight|"
    r"gerade|reta|recta|pits?|pit ?lane|box(es)?|paddock|grandstands?|"
    r"tribun\w*|arquibancadas|stands?|mainstand|towers?|torre\w*|"
    r"chicane|hairpin|bank(ing)?|start|finish|track|pista|entrance|"
    r"entrata|aerial|aerea|aerienne|luftbild|air|panorama)\b", re.I)


def _telling_words(text):
    """A name's words without those any circuit's may hold, spaced."""
    return " ".join(w for w in name_words(text).split()
                    if w not in CIRCUIT_GENERIC_WORDS)


def circuit_gallery_forms(category, article, name, official_name):
    """What tells this circuit's names from another's, as lower-case words:
    each of its names without the words any circuit's may hold
    (CIRCUIT_GENERIC_WORDS), and none shorter than four letters. A town's
    name counts where it is all that is left of one of them ("Monza"), as it
    does not on the circuit route: the file is already filed under the
    circuit. The register's id is not a name here: "dijon" and "porto" let
    in the race meetings held in the town."""
    out = []
    for f in ((category or "").removeprefix("Category:"), article, name,
              official_name):
        kept = _telling_words(f)
        if len(kept.replace(" ", "")) >= 4 and kept not in out:
            out.append(kept)
    return out


def circuit_gallery_category_refusal(cid, category, article, name,
                                     official_name):
    """Why a Commons category is not this circuit's by what is held here, or
    None: its title is one of the circuit's names, set beside them without
    the words any circuit's may hold, or it is declared for the circuit. A
    title with none of those words - "Monza", which is the town's category -
    has to be the article's own title, as "Hungaroring" is."""
    declared = (CIRCUIT_GALLERY_CATEGORY.get(cid)
                or CIRCUIT_GALLERY_CATEGORY_NAMED.get(cid))
    if declared:
        return None if category == declared else f"is not the {declared} declared for it"
    title = name_words((category or "").removeprefix("Category:"))
    told = _telling_words(title)
    if told and told in {_telling_words(n) for n in (article, name, official_name)}:
        if told != title or title == name_words(article):
            return None
        return "is named as a place that need not be the circuit"
    return "is not named as the circuit is, nor declared for it"


def circuit_gallery_names(file_name, forms):
    """Does the file's name carry one of `forms`? Whole words, with the
    words any circuit's name may hold set aside in both, or run together as
    "LongBeachCircuit-BackStraight" and "Monza10" write them: a form may not
    begin or end inside a longer word unless a capital or a figure parts it
    from the rest."""
    base = _fold(re.sub(r"\.[A-Za-z0-9]+$", "",
                        (file_name or "").removeprefix("File:")))
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", base)
    return any(f" {f} " in f" {_telling_words(text)} "
               for f in forms for text in (base, spaced))


def circuit_gallery_name_refusal(file_name, forms):
    """Why a file's own name keeps it out of a circuit's gallery, or None.
    The rules a stored row can be held to, so the harvest, the build and
    nothing else decide by them."""
    f = file_name or ""
    if not f.lower().endswith(CIRCUIT_PHOTOGRAPH_SUFFIX):
        return "is not a JPEG"
    if CIRCUIT_PHOTOGRAPH_MARKED.search(f):
        return "carries a copyright mark in its name"
    if f in CIRCUIT_GALLERY_NOT_TAKEN:
        return CIRCUIT_GALLERY_NOT_TAKEN[f]
    if (CIRCUIT_GALLERY_ELSEWHERE.search(name_words(
            f.removeprefix("File:").rsplit(".", 1)[0]))
            or RACE_PHOTOGRAPH_ELSEWHERE.search(f)):
        return "says in its name it is of something else"
    if not circuit_gallery_names(f, forms):
        return "does not name the circuit"
    return None


def circuit_gallery_filed_elsewhere(categories, own):
    """The categories a file is filed under beside the circuit's `own` - the
    one its photographs are taken from, and its item's where that is wider -
    that say it is of something other than the place (rule 3)."""
    return [c for c in categories if c not in own
            and not CIRCUIT_GALLERY_FILED.search(c.removeprefix("Category:"))
            and not CIRCUIT_GALLERY_DATED.search(c.removeprefix("Category:"))]


def circuit_gallery_twin_key(file_name):
    """The photograph a file is a version of: race_twin_key, and "(rotated)"
    too, which is how the satellite views are filed beside their
    originals."""
    base, dot, ext = (file_name or "").rpartition(".")
    return race_twin_key(re.sub(r"\s*\(rotated\)$", "", base, flags=re.I)
                         + dot + ext)


def circuit_gallery_author(artist, credit):
    """One photographer, however the credit is spaced or cased."""
    return name_words(credit_shown(artist, credit)) or credit_shown(artist, credit)


# How much of a photograph's description is kept, for its alt text. An alt
# is read aloud, whole, with no way to skim it.
CIRCUIT_GALLERY_DESCRIPTION = 200


def circuit_gallery_description(text, forms):
    """A Commons description in English as the gallery stores it: its first
    sentence, or None where that does not say what the photograph shows -
    which is read as naming the circuit or a part of one. An uploader also
    writes "default", "Uploaded own work with UploadWizard" and an address
    there. One longer than CIRCUIT_GALLERY_DESCRIPTION is cut at a word."""
    t = " ".join((text or "").replace("|", " ").split())
    # The space before a comma or a stop is where Commons' markup was.
    t = re.sub(r" (?=[,.;:])", "", t)
    stop = re.search(r"(?:(?<=[^\W\d_]{3}[.!?])|(?<=\d{4}[.!?]))(?= [A-Z])", t)
    t = t[:stop.end()] if stop else t
    if (re.search(r"https?:|www\.|^title:|File:|\.jpe?g\b", t, re.I)
            or not (circuit_gallery_names(t, forms)
                    or CIRCUIT_GALLERY_PART.search(name_words(t)))):
        return None
    if len(t) <= CIRCUIT_GALLERY_DESCRIPTION:
        return t
    return (t[:CIRCUIT_GALLERY_DESCRIPTION].rsplit(" ", 1)[0]
            .rstrip(" ,;:-\u2013\u2014") + "\u2026")


# The circuits with no gallery, and why. verify.py fails on a circuit mapped
# or not that has neither photographs nor a line here, and on a line here for
# a circuit that has some, so a circuit is never left silently empty;
# known_gaps #27 is the reader's account of it.
_NO_FILE = "its Commons category holds no photograph every rule admits"
_IN_HEADER = "the one file the rules admit already heads its page"
_NOT_WHOLE = "its mapped article is not about the circuit as a whole"
CIRCUIT_GALLERY_NONE = {
    "ain-diab": _NO_FILE,
    "aintree": _NO_FILE,
    "anderstorp": _NO_FILE,
    "baku": _IN_HEADER,
    "bremgarten": _NO_FILE,
    "caesars-palace": _NOT_WHOLE,
    "dallas": _NOT_WHOLE,
    "detroit": _NO_FILE,
    "east-london": _NO_FILE,
    "jacarepagua": _NO_FILE,
    "jeddah": _NO_FILE,
    "las-vegas": _NO_FILE,
    "le-mans-bugatti": _NOT_WHOLE,
    "lusail": _NO_FILE,
    "madring": _NO_FILE,
    "magny-cours": _NO_FILE,
    "monsanto": _NO_FILE,
    "montjuic": _NO_FILE,
    "nivelles": _NO_FILE,
    "nurburgring-gp": "its Commons category is the Nordschleife's too",
    "nurburgring-sudschleife": "no article is mapped to it",
    "pedralbes": _NO_FILE,
    "pescara": _NO_FILE,
    "phoenix": _NO_FILE,
    "rouen": _NO_FILE,
    "yeongam": _NO_FILE,
    "zeltweg": _NOT_WHOLE,
}


def load_circuit_gallery():
    """The photographs of each circuit filed under its Commons category
    (AF-97): the same licence obligation as load_article_images(), keyed on
    the circuit, held at 'catalogued' because the claim is a Commons
    editor's filing."""
    return _read_named(CIRCUIT_GALLERY_FILE,
                       "tools/wikimedia_images.py --route circuit_gallery")


# =====================================================================
# The track over the photograph (AF-96)
#
# Since AF-177 the site draws F1DB's outline over the photograph instead
# (PHOTO_OUTLINE, below). These placings are still built and checked, and no
# longer drawn, until AF-179 (#1395) removes them with OpenStreetMap.
#
# The circuit page draws the OpenStreetMap centreline over the circuit's
# aerial photograph. The photographs are not georeferenced - a SkySat file on
# Commons is cropped and often rotated, with no corner coordinates - so each
# is placed by this project: points on the middle of the track in the
# photograph, spread round the lap, and the affine transform that
# tools/photo_trace.py fits from the centreline's coordinates onto them. The
# placing is this project's own derivation (source 18), held at no more than
# 'medium'; nothing here is a fact about the photograph.
#
# Monza's points were marked by eye. The other six were found by a script
# that is not part of the build: the line was laid on the photograph by eye
# from three or more corners, then moved onto the asphalt by a search over
# affine transforms for the one with the most asphalt-coloured pixels under
# it; stations were spaced evenly along that line, and each point is the
# middle of the band of asphalt-coloured pixels across the track at a
# station. A station where that band was missing, off to one side or unlike
# the track's usual width gave no point, and no point is given twice. The
# transform beside the points is what tools/photo_trace.py fits onto them.
# Every placing was then checked by eye over its photograph.
#
# Five circuits with both a photograph and a centreline have no placing yet:
# baku and monaco, street circuits where a band of asphalt is not the
# track's alone, so a point found that way could lie on the next street; and
# gilles-villeneuve, spa and suzuka, where that method did not put the line
# on the track within the tolerance below. Their photographs are shown plain (#1385).
#
# Keyed to the file. A transform belongs to the pixels it was fitted on, so
# build.py stores one only while the circuit's photograph is still `file`; a
# new photograph drops it, and the page shows the new one plain until it is
# placed again. So does a new stored size for the same file: `frame` is the
# `width` by `height` the points were marked in, and a placing is stored only
# while article_images holds that size.
#
# `points` are pixels in that frame, y downwards, and never a coordinate.
# The transform maps (lon, lat) onto that frame:
#     x = x[0] * (lon - origin[0]) + x[1] * (lat - origin[1]) + x[2]
#     y = y[0] * (lon - origin[0]) + y[1] * (lat - origin[1]) + y[2]
# Being fitted from OpenStreetMap's coordinates, it is ODbL's too: build.py
# writes it into circuit_geometry, which ships as f1-geometry.db, never into
# f1.db. So, in this file, is every transform below and every placing's
# points but Monza's, whose stations were spaced along the centreline
# (LICENSE-DATA, ATTRIBUTION.md; AF-174 #1387 asks whether they need to be).
# =====================================================================

# How far, in pixels of that frame, a marked point may lie from the drawn
# line before the line is not drawn at all. Six in an 800-pixel frame comes to
# two or three pixels at the size the circuit page shows the photograph, less
# than the line drawn over it with its casing.
PHOTO_TRACE_TOLERANCE_PX = 6.0

# Fewer marked points than this cannot speak for a whole lap: an affine
# transform has six unknowns, and every point past them is a check.
PHOTO_TRACE_MIN_POINTS = 10

# No point of the drawn lap - its vertices and the line between them,
# sampled every few pixels - may lie further than this share of the
# photograph's width from a marked point, so that no stretch of it goes
# unchecked.
PHOTO_TRACE_MAX_GAP = 0.2

# How far apart photo_trace_gap samples the drawn line, in pixels of the frame.
PHOTO_TRACE_GAP_STEP = 4.0

PHOTO_TRACE = {
    # Rung one of AF-96. Seventeen points round the lap, at the Lesmos,
    # through the Ascari chicane and at the Parabolica among them; the oval's
    # banking, which the photograph shows and this lap does not run, carries
    # none.
    "monza": {
        "file": "File:Autodromo Nazionale Monza, April 22, 2018 SkySat (cropped).jpg",
        "frame": (800, 450),
        "points": (
            (83.3, 54.6), (50.0, 60.4), (18.3, 76.7), (16.7, 104.2),
            (31.7, 129.2), (151.7, 98.3), (333.3, 283.3), (721.7, 341.7),
            (633.3, 390.0), (541.7, 309.2), (74.2, 216.7), (77.5, 258.3),
            (94.2, 333.3), (126.7, 375.0), (183.3, 396.7), (366.7, 290.8),
            (391.7, 297.5),
        ),
        "transform": {"origin": (9.287213, 45.623132),
                      "x": (-2415.216, -34812.955, 322.024),
                      "y": (-24021.625, 3566.603, 261.746)},
    },
    "bahrain": {
        "file": "File:Bahrain International Circuit, November 2, 2017 SkySat (cropped).jpg",
        "frame": (800, 600),
        "points": (
            (539.2, 175.5), (604.9, 282.5), (669.5, 389.8), (729.0, 498.1),
            (484.0, 525.4), (358.8, 524.1), (233.0, 524.2), (107.8, 522.2),
            (89.5, 326.5), (107.2, 202.7), (229.5, 176.2), (287.8, 267.5),
            (380.2, 348.3), (294.4, 367.2), (174.4, 374.0), (247.3, 411.8),
            (373.1, 411.1), (498.3, 411.3), (551.0, 342.8), (446.6, 278.2),
            (456.0, 161.6),
        ),
        "transform": {"origin": (50.514203, 26.032077),
                      "x": (-2170.477, -61465.76, 353.547),
                      "y": (-56330.671, 2406.769, 313.272)},
    },
    "buddh": {
        "file": "File:Buddh International Circuit aerial.jpg",
        "frame": (800, 496),
        "points": (
            (540.7, 370.6), (481.1, 372.4), (421.1, 373.4), (361.3, 373.5),
            (301.4, 378.2), (241.8, 372.3), (194.3, 360.7), (232.1, 315.1),
            (276.3, 274.6), (198.6, 132.9), (139.6, 120.9), (204.1, 106.0),
            (246.2, 151.0), (305.8, 135.2), (361.8, 157.0), (371.3, 198.2),
            (332.6, 244.2), (370.8, 281.2), (430.1, 275.8), (490.1, 272.0),
            (549.8, 268.4), (598.8, 345.8), (562.4, 291.4), (591.3, 336.4),
            (562.4, 275.0),
        ),
        "transform": {"origin": (77.533905, 28.348066),
                      "x": (-7875.452, 37968.123, 332.518),
                      "y": (33681.988, 10146.58, 219.225)},
    },
    "cota": {
        "file": "File:Circuit of the Americas, April 22, 2018 SkySat (cropped2).jpg",
        "frame": (800, 450),
        "points": (
            (65.3, 273.5), (236.7, 403.5), (281.8, 433.8), (276.5, 388.7),
            (265.3, 333.0), (644.6, 153.8), (684.6, 117.2), (745.7, 29.8),
            (704.2, 30.5), (443.2, 93.4), (390.2, 102.1), (295.5, 125.6),
            (311.6, 197.3), (280.2, 154.9), (255.8, 173.8), (45.7, 236.9),
        ),
        "transform": {"origin": (-97.634955, 30.135286),
                      "x": (37667.855, -221.389, 354.173),
                      "y": (-271.644, -43545.141, 205.113)},
    },
    "paul-ricard": {
        "file": "File:Circuit Paul Ricard, April 22, 2018 SkySat (cropped).jpg",
        "frame": (800, 450),
        "points": (
            (658.6, 364.2), (709.8, 373.9), (709.6, 360.4), (701.3, 283.3),
            (686.9, 265.8), (400.4, 169.3), (517.3, 207.8), (633.7, 246.5),
            (320.8, 142.5), (77.2, 30.4), (52.0, 50.2), (82.5, 91.2),
            (177.9, 141.9), (202.4, 160.7), (296.8, 176.6), (500.2, 321.9),
            (485.8, 311.4), (659.8, 301.8),
        ),
        "transform": {"origin": (5.792312, 43.252582),
                      "x": (26322.543, -873.96, 405.744),
                      "y": (-813.872, -35663.274, 219.92)},
    },
    "rodriguez": {
        "file": "File:Autódromo Hermanos Rodríguez, June 4, 2018 SkySat (cropped).jpg",
        "frame": (800, 600),
        "points": (
            (22.6, 69.8), (42.4, 39.4), (188.7, 46.8), (411.6, 70.1),
            (448.1, 78.3), (485.1, 82.0), (522.0, 89.4), (633.2, 103.0),
            (669.9, 108.0), (707.1, 113.7), (743.9, 120.2), (750.3, 155.9),
            (766.1, 179.8), (766.8, 216.2), (752.3, 251.2), (714.3, 315.2),
            (694.5, 347.2), (676.1, 379.4), (655.9, 410.8), (629.6, 529.8),
            (601.2, 554.7), (565.4, 568.9), (566.8, 529.6), (571.6, 492.7),
            (582.0, 418.8), (540.8, 364.1), (310.6, 211.6), (163.1, 190.1),
        ),
        "transform": {"origin": (-99.089748, 19.402639),
                      "x": (54669.573, 66.32, 405.719),
                      "y": (-100.524, -57887.321, 247.101)},
    },
    "shanghai": {
        "file": "File:Shanghai International Circuit, April 7, 2018 SkySat (rotated).jpg",
        "frame": (800, 512),
        "points": (
            (318.8, 254.3), (334.1, 214.4), (348.8, 174.7), (378.3, 94.7),
            (415.6, 117.3), (391.0, 116.7), (461.2, 137.7), (503.4, 131.9),
            (546.5, 129.0), (585.9, 146.3), (587.9, 175.0), (545.2, 173.6),
            (465.5, 367.5), (599.9, 335.2), (616.8, 405.1), (531.7, 407.5),
            (488.8, 406.5), (446.2, 407.5), (403.6, 407.8), (233.2, 404.3),
            (190.3, 404.4), (234.6, 379.3), (270.3, 372.8),
        ),
        "transform": {"origin": (121.219571, 31.340191),
                      "x": (-20723.728, 34917.688, 455.106),
                      "y": (30953.298, 24450.598, 249.581)},
    },
}


def photo_trace_point(transform, lon, lat):
    """Where (lon, lat) falls on the photograph: pixels in its stored frame."""
    lon0, lat0 = transform["origin"]
    ax, bx, cx = transform["x"]
    ay, by, cy = transform["y"]
    return (ax * (lon - lon0) + bx * (lat - lat0) + cx,
            ay * (lon - lon0) + by * (lat - lat0) + cy)


def _segment_distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, (
        (p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return ((p[0] - a[0] - t * dx) ** 2 + (p[1] - a[1] - t * dy) ** 2) ** 0.5


def photo_trace_errors(transform, points, lines):
    """Each marked point's distance, in pixels, from the drawn line: the
    centreline's `lines` of (lon, lat) carried onto the photograph."""
    drawn = [[photo_trace_point(transform, lon, lat) for lon, lat in line]
             for line in lines]
    segments = [(a, b) for line in drawn for a, b in zip(line, line[1:])]
    return [min(_segment_distance(p, a, b) for a, b in segments)
            for p in points]


def photo_trace_gap(transform, points, lines):
    """The furthest any point of the drawn lap lies from a marked point, in
    pixels: its vertices, and the line between them every
    PHOTO_TRACE_GAP_STEP pixels."""
    samples = []
    for line in lines:
        drawn = [photo_trace_point(transform, lon, lat) for lon, lat in line]
        samples.append(drawn[0])
        for (ax, ay), (bx, by) in zip(drawn, drawn[1:]):
            n = max(1, int(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
                           // PHOTO_TRACE_GAP_STEP) + 1)
            samples.extend((ax + (bx - ax) * i / n, ay + (by - ay) * i / n)
                           for i in range(1, n + 1))
    return max(min(((x - px) ** 2 + (y - py) ** 2) ** 0.5
                   for px, py in points)
               for x, y in samples)


# =====================================================================
# F1DB's outline over the photograph (AF-177)
#
# Ruled on AF-174 (#1387) and approved on its mockup (AF-177, #1393): the
# line drawn over a circuit's aerial photograph is F1DB's outline of the
# layout, not the OpenStreetMap centreline, so that the drawing owes nothing
# under ODbL and survives OpenStreetMap's removal (AF-179, #1395). The outline
# is a schematic drawing in a 500 x 500 box with no scale or position, and
# the photograph is not georeferenced, so each placing is this project's own
# (source 18), held at no more than 'medium', and no fact about either.
#
# Each placing was made from the photograph alone, with no OpenStreetMap
# input: points were marked by eye on the middle of the track, spread round
# the lap, and the outline was fitted onto them by least squares, each mark
# paired with the point of the drawn outline nearest it. `pairs` are those
# pairs, ((x, y) in the outline's box, (x, y) in the photograph's frame),
# and the build fits the transform from them again, which is arithmetic:
# the affine that carries the outline's box onto the frame with the least
# squared distance over the pairs (photo_outline_transform). The fit is a
# drawing laid over a photograph, not a survey: the outline is a drawing of
# the layout and not of the tarmac, which is why its tolerance below is
# wider than the trace's, and why the caption says it was placed by eye.
#
# Keyed to the file and the frame, as PHOTO_TRACE is: a new photograph, or
# a new stored size for the same file, drops the placing and the page shows
# the photograph plain until it is placed again. `layout` is F1DB's id of
# the outline placed, the one the circuit's latest race ran when it was, and
# `drawing` is the digest of the path the pairs were read from
# (photo_outline_digest): the pairs' box points lie on that drawing and on
# no other, so a refresh that redraws the layout, or an entry moved to
# another layout, drops the placing the same way rather than laying an old
# fit over a new drawing.
#
# AF-182 (#1405) placed seven more the same way: catalunya,
# gilles-villeneuve, hungaroring, silverstone, spa, suzuka and yas-marina.
# Two of those photographs (2018) predate the layout raced now. At
# catalunya the outline (2023) takes the fast final corner, whose tarmac
# lies beside the chicane in the photograph. At yas-marina the outline
# (2021) leaves the 2018 tarmac at two corners: the hairpin at the east
# end, and the south-west corner by the marina, where its worst pair is.
# gilles-villeneuve's photograph is cropped through the hairpin, so the
# placed line runs about ten pixels past the right edge of the frame there.
# Five circuits with both an outline and an aerial photograph are shown
# plain. At baku, marina-bay, monaco and sochi the lap runs on streets and
# park roads that nothing in the photograph tells apart from the others, so
# marking it would take a street map, and the ruling (#1387) takes no
# OpenStreetMap input. istanbul's photograph is an oblique view at low
# resolution: its perspective is not an affine, and its track edges cannot
# be read.
# =====================================================================

# How far, in pixels of the frame, a marked point may lie from its paired
# point of the placed outline before the outline is not drawn at all.
# Twenty-four in an 800-pixel frame is three per cent of its width.
PHOTO_OUTLINE_TOLERANCE_PX = 24.0

# Fewer pairs than this cannot speak for a whole lap: the affine has six
# unknowns, and every pair past them is a check.
PHOTO_OUTLINE_MIN_POINTS = 15

PHOTO_OUTLINE = {
    "monza": {
        "file": "File:Autodromo Nazionale Monza, April 22, 2018 SkySat (cropped).jpg",
        "frame": (800, 450),
        "layout": "monza-7",
        "drawing": "2ee1a1d9659a0284",
        "pairs": (
            ((376.0, 21.0), (20.0, 72.0)), ((381.3, 31.2), (33.0, 60.0)),
            ((383.3, 54.4), (67.0, 55.0)), ((385.5, 84.3), (110.0, 51.0)),
            ((361.1, 100.9), (140.0, 80.0)), ((347.9, 108.1), (153.0, 98.0)),
            ((328.9, 119.2), (173.0, 123.0)), ((307.5, 133.0), (193.0, 155.0)),
            ((283.1, 153.1), (227.0, 187.0)), ((259.9, 173.4), (260.0, 217.0)),
            ((230.7, 198.9), (300.0, 257.0)), ((201.6, 228.6), (350.0, 292.0)),
            ((201.4, 245.5), (372.0, 300.0)), ((186.1, 275.5), (420.0, 305.0)),
            ((176.6, 364.1), (550.0, 306.0)), ((167.0, 452.8), (680.0, 307.0)),
            ((162.7, 476.8), (715.0, 312.0)), ((149.2, 484.6), (727.0, 330.0)),
            ((132.9, 479.2), (725.0, 355.0)), ((121.8, 466.9), (710.0, 375.0)),
            ((114.3, 432.7), (660.0, 388.0)), ((121.6, 336.7), (520.0, 390.0)),
            ((129.8, 240.4), (380.0, 393.0)), ((138.6, 151.5), (250.0, 396.0)),
            ((141.0, 110.4), (190.0, 397.0)), ((150.2, 83.0), (150.0, 388.0)),
            ((165.4, 67.3), (123.0, 370.0)), ((186.5, 56.5), (105.0, 340.0)),
            ((215.1, 50.8), (93.0, 300.0)), ((242.9, 48.6), (85.0, 260.0)),
            ((264.1, 46.8), (77.0, 230.0)), ((296.3, 39.9), (60.0, 190.0)),
            ((311.8, 33.6), (50.0, 163.0)), ((330.5, 27.7), (37.0, 137.0)),
            ((345.0, 22.5), (27.0, 117.0)), ((359.2, 16.6), (17.0, 97.0)),
        ),
    },
    "bahrain": {
        "file": "File:Bahrain International Circuit, November 2, 2017 SkySat (cropped).jpg",
        "frame": (800, 600),
        "layout": "bahrain-1",
        "drawing": "c7df121749a04dec",
        "pairs": (
            ((91.0, 401.1), (150.0, 522.0)), ((184.9, 401.1), (300.0, 522.0)),
            ((278.8, 401.1), (450.0, 522.0)), ((373.3, 401.1), (600.0, 522.0)),
            ((448.4, 340.5), (715.0, 440.0)), ((410.5, 273.9), (660.0, 340.0)),
            ((386.6, 232.0), (620.0, 280.0)), ((185.3, 314.6), (300.0, 405.0)),
            ((110.1, 311.4), (180.0, 405.0)), ((121.0, 291.6), (200.0, 372.0)),
            ((185.4, 297.0), (300.0, 375.0)), ((71.9, 111.5), (110.0, 100.0)),
            ((61.5, 177.4), (100.0, 200.0)), ((51.4, 244.8), (95.0, 300.0)),
            ((43.6, 315.5), (80.0, 400.0)), ((44.0, 373.8), (70.0, 480.0)),
            ((101.2, 103.1), (165.0, 95.0)), ((124.3, 129.4), (205.0, 130.0)),
            ((147.6, 156.5), (240.0, 170.0)), ((175.8, 173.2), (285.0, 195.0)),
            ((186.0, 190.6), (300.0, 220.0)), ((87.7, 99.0), (145.0, 88.0)),
            ((289.3, 135.8), (465.0, 140.0)), ((310.3, 120.1), (500.0, 117.0)),
            ((328.2, 129.8), (530.0, 130.0)), ((342.7, 155.0), (555.0, 165.0)),
            ((362.0, 188.9), (585.0, 215.0)), ((382.6, 225.1), (615.0, 270.0)),
            ((272.6, 170.3), (440.0, 190.0)), ((264.4, 197.4), (430.0, 230.0)),
            ((277.1, 231.4), (445.0, 280.0)),
        ),
    },
    "buddh": {
        "file": "File:Buddh International Circuit aerial.jpg",
        "frame": (800, 496),
        "layout": "buddh-1",
        "drawing": "b83d1e733b66168c",
        "pairs": (
            ((90.7, 370.8), (200.0, 375.0)), ((212.6, 405.2), (350.0, 375.0)),
            ((334.5, 439.7), (500.0, 377.0)), ((441.9, 434.7), (620.0, 378.0)),
            ((464.2, 455.8), (655.0, 380.0)), ((50.1, 359.3), (150.0, 370.0)),
            ((54.7, 45.8), (105.0, 75.0)), ((92.8, 27.4), (150.0, 52.0)),
            ((111.0, 36.4), (175.0, 53.0)), ((123.2, 58.8), (195.0, 70.0)),
            ((134.8, 82.2), (205.0, 97.0)), ((152.3, 117.4), (233.0, 125.0)),
            ((175.3, 137.9), (265.0, 140.0)), ((232.4, 154.1), (333.0, 147.0)),
            ((275.7, 184.5), (392.0, 161.0)), ((421.6, 360.8), (595.0, 300.0)),
            ((433.4, 427.2), (620.0, 350.0)),
        ),
    },
    "cota": {
        "file": "File:Circuit of the Americas, April 22, 2018 SkySat (cropped2).jpg",
        "frame": (800, 450),
        "layout": "austin-1",
        "drawing": "9283522f8e44c20d",
        "pairs": (
            ((270.7, 173.6), (450.0, 80.0)), ((331.1, 134.0), (550.0, 62.0)),
            ((360.3, 113.1), (600.0, 52.0)), ((416.8, 69.0), (700.0, 34.0)),
            ((461.9, 59.9), (747.0, 22.0)), ((457.4, 75.3), (740.0, 45.0)),
            ((449.3, 103.1), (720.0, 80.0)), ((442.1, 127.7), (700.0, 110.0)),
            ((435.6, 149.8), (680.0, 135.0)), ((287.1, 237.1), (440.0, 180.0)),
            ((278.9, 259.3), (415.0, 195.0)), ((265.6, 313.6), (360.0, 254.0)),
            ((263.4, 332.5), (350.0, 277.0)), ((252.8, 347.2), (330.0, 294.0)),
            ((239.6, 364.8), (301.0, 306.0)), ((228.6, 381.2), (273.0, 317.0)),
            ((226.7, 394.3), (257.0, 334.0)), ((233.0, 408.9), (261.0, 360.0)),
            ((249.0, 427.6), (276.0, 389.0)), ((63.1, 406.0), (65.0, 270.0)),
            ((144.9, 429.5), (150.0, 340.0)), ((203.0, 446.2), (210.0, 390.0)),
            ((248.3, 459.2), (260.0, 425.0)), ((264.6, 456.0), (285.0, 435.0)),
            ((198.5, 319.7), (291.7, 236.7)), ((199.6, 333.5), (283.3, 261.7)),
            ((190.2, 346.9), (258.3, 280.4)), ((169.8, 358.0), (216.7, 280.4)),
            ((149.5, 355.4), (183.3, 263.8)), ((125.2, 340.8), (162.5, 236.7)),
            ((104.1, 328.1), (145.8, 209.6)), ((81.3, 335.6), (120.8, 203.3)),
            ((65.6, 352.5), (87.5, 207.5)), ((47.8, 371.7), (54.2, 224.2)),
            ((35.9, 385.4), (33.3, 242.9)), ((205.9, 212.2), (350.0, 113.8)),
            ((173.2, 232.9), (297.5, 118.8)), ((188.8, 252.1), (307.5, 145.0)),
            ((204.2, 261.8), (322.5, 162.5)), ((216.5, 270.3), (335.0, 177.5)),
            ((434.4, 153.9), (667.5, 132.5)), ((425.1, 165.7), (650.0, 142.5)),
            ((406.2, 178.9), (620.0, 156.0)), ((394.9, 186.9), (600.0, 158.0)),
            ((386.9, 192.3), (587.0, 157.0)), ((374.9, 190.2), (575.0, 150.0)),
            ((364.1, 186.1), (562.0, 140.0)), ((357.3, 189.0), (550.0, 137.0)),
            ((354.3, 193.4), (540.0, 142.0)), ((350.0, 205.5), (528.0, 155.0)),
            ((346.0, 216.6), (515.0, 165.0)), ((334.5, 228.5), (500.0, 173.0)),
            ((322.9, 229.7), (485.0, 178.0)),
        ),
    },
    "paul-ricard": {
        "file": "File:Circuit Paul Ricard, April 22, 2018 SkySat (cropped).jpg",
        "frame": (800, 450),
        "layout": "paul-ricard-3",
        "drawing": "1d8238ce2cec4748",
        "pairs": (
            ((480.9, 308.3), (725.0, 300.0)), ((485.0, 344.8), (735.0, 350.0)),
            ((484.0, 381.0), (725.0, 400.0)), ((460.9, 398.6), (690.0, 425.0)),
            ((470.5, 295.9), (715.0, 275.0)), ((396.6, 266.6), (600.0, 240.0)),
            ((333.4, 239.5), (500.0, 210.0)), ((266.3, 217.1), (400.0, 180.0)),
            ((25.9, 102.1), (36.0, 14.0)), ((44.4, 107.5), (64.0, 26.0)),
            ((57.5, 127.2), (90.0, 49.0)), ((83.3, 147.4), (124.0, 75.0)),
            ((113.0, 158.8), (169.0, 92.0)), ((151.0, 173.2), (226.0, 113.0)),
            ((199.0, 191.5), (297.0, 145.0)), ((213.9, 234.6), (320.0, 198.0)),
            ((235.2, 251.2), (350.0, 223.0)), ((258.6, 269.4), (384.0, 249.0)),
            ((279.9, 285.9), (418.0, 270.0)),
        ),
    },
    "rodriguez": {
        "file": "File:Autódromo Hermanos Rodríguez, June 4, 2018 SkySat (cropped).jpg",
        "frame": (800, 600),
        "layout": "mexico-city-3",
        "drawing": "03089143e7aec8fe",
        "pairs": (
            ((84.0, 76.9), (100.0, 37.0)), ((143.2, 85.6), (200.0, 47.0)),
            ((202.3, 94.3), (300.0, 57.0)), ((262.5, 103.2), (400.0, 75.0)),
            ((321.1, 111.9), (500.0, 85.0)), ((380.3, 120.7), (600.0, 95.0)),
            ((439.9, 129.6), (700.0, 105.0)), ((471.7, 145.8), (750.0, 130.0)),
            ((479.2, 174.8), (770.0, 165.0)), ((480.2, 199.3), (765.0, 210.0)),
            ((463.8, 227.5), (750.0, 260.0)), ((447.7, 254.7), (720.0, 300.0)),
            ((418.9, 303.1), (680.0, 380.0)), ((389.6, 351.3), (640.0, 460.0)),
            ((388.6, 407.6), (625.0, 535.0)), ((367.8, 420.2), (600.0, 570.0)),
            ((352.3, 424.3), (565.0, 570.0)), ((351.7, 398.1), (560.0, 525.0)),
            ((360.7, 349.9), (570.0, 450.0)), ((366.1, 322.2), (575.0, 405.0)),
            ((334.2, 282.0), (530.0, 345.0)), ((323.3, 262.2), (510.0, 315.0)),
            ((139.8, 181.6), (200.0, 187.0)), ((97.9, 175.7), (130.0, 185.0)),
            ((168.7, 185.7), (250.0, 190.0)), ((211.2, 195.4), (325.0, 200.0)),
            ((250.7, 211.7), (395.0, 225.0)), ((287.1, 253.7), (450.0, 290.0)),
        ),
    },
    "shanghai": {
        "file": "File:Shanghai International Circuit, April 7, 2018 SkySat (rotated).jpg",
        "frame": (800, 512),
        "layout": "shanghai-1",
        "drawing": "6ff4dfd72004775f",
        "pairs": (
            ((83.2, 434.2), (150.0, 404.0)), ((194.1, 385.7), (300.0, 404.0)),
            ((305.1, 337.2), (450.0, 404.0)), ((409.2, 205.5), (640.0, 300.0)),
            ((463.0, 223.1), (685.0, 350.0)), ((451.1, 269.8), (650.0, 395.0)),
            ((131.4, 249.2), (318.0, 250.0)), ((128.9, 213.1), (333.0, 210.0)),
            ((126.5, 177.0), (347.0, 170.0)), ((124.9, 154.0), (357.0, 145.0)),
            ((48.4, 418.8), (120.0, 382.0)), ((105.0, 389.8), (200.0, 380.0)),
            ((139.3, 366.7), (260.0, 372.0)), ((254.7, 295.3), (400.0, 348.0)),
            ((319.4, 279.1), (500.0, 349.0)), ((394.2, 248.3), (600.0, 350.0)),
            ((35.1, 442.2), (72.0, 398.0)), ((121.7, 106.1), (380.0, 95.0)),
            ((121.9, 87.1), (390.0, 72.5)), ((129.9, 72.2), (410.0, 59.0)),
            ((144.5, 61.1), (435.0, 57.5)), ((161.7, 57.6), (455.0, 67.5)),
            ((281.4, 60.2), (583.0, 128.0)), ((218.7, 94.2), (498.0, 129.0)),
            ((365.2, 56.6), (690.0, 145.0)), ((334.3, 92.0), (625.0, 161.0)),
            ((270.1, 117.5), (540.0, 162.0)), ((134.2, 291.2), (300.0, 295.0)),
            ((136.5, 324.7), (285.0, 330.0)), ((138.4, 352.9), (273.0, 360.0)),
        ),
    },
    "catalunya": {
        "file": "File:Circuit de Barcelona-Catalunya, April 19, 2018 SkySat (cropped).jpg",
        "frame": (800, 346),
        "layout": "catalunya-6",
        "drawing": "c390528984708667",
        "pairs": (
            ((311.4, 303.3), (400.0, 289.0)), ((271.1, 367.4), (300.0, 290.0)),
            ((230.6, 431.8), (200.0, 290.0)), ((209.1, 462.9), (150.0, 288.0)),
            ((63.5, 459.7), (47.0, 120.0)), ((57.6, 437.3), (65.0, 92.0)),
            ((59.5, 411.3), (100.0, 80.0)), ((79.3, 371.2), (160.0, 78.0)),
            ((105.5, 329.4), (225.0, 78.0)), ((125.7, 300.1), (272.0, 82.0)),
            ((143.8, 296.6), (290.0, 100.0)), ((160.5, 309.8), (289.0, 130.0)),
            ((165.2, 329.1), (270.0, 150.0)), ((153.7, 360.1), (225.0, 156.0)),
            ((129.9, 399.1), (165.0, 156.0)), ((118.8, 424.2), (135.0, 167.0)),
            ((139.6, 434.6), (131.0, 192.0)), ((162.3, 423.7), (155.0, 217.0)),
            ((188.9, 410.9), (190.0, 235.0)), ((218.1, 387.8), (240.0, 246.0)),
            ((239.6, 356.5), (290.0, 246.0)), ((240.1, 329.5), (315.0, 230.0)),
            ((215.6, 307.6), (330.0, 190.0)), ((202.2, 276.3), (350.0, 150.0)),
            ((187.9, 241.9), (380.0, 112.0)), ((188.8, 211.4), (415.0, 92.0)),
            ((185.4, 235.1), (388.6, 107.1)), ((186.5, 216.4), (408.6, 96.3)),
            ((196.8, 201.6), (431.4, 95.1)), ((210.2, 193.3), (451.4, 102.0)),
            ((233.4, 181.6), (480.0, 121.4)), ((255.5, 170.5), (508.6, 137.1)),
            ((280.0, 158.0), (540.0, 155.7)), ((307.5, 143.8), (574.3, 178.6)),
            ((325.5, 134.4), (597.0, 193.0)), ((332.4, 130.8), (608.2, 194.2)),
            ((358.7, 117.0), (641.5, 215.5)), ((379.7, 105.4), (668.8, 230.6)),
            ((386.0, 94.3), (693.0, 245.8)), ((382.7, 85.6), (706.7, 227.6)),
            ((371.6, 78.0), (703.6, 203.3)), ((349.5, 76.2), (680.9, 177.6)),
            ((327.2, 86.7), (650.6, 163.9)), ((306.8, 98.1), (623.3, 147.3)),
            ((290.1, 93.4), (615.8, 124.5)), ((282.7, 81.7), (623.3, 106.4)),
            ((286.8, 61.3), (650.6, 101.2)), ((308.1, 43.1), (687.0, 107.9)),
            ((328.6, 26.0), (720.3, 120.0)), ((342.0, 17.0), (735.5, 135.2)),
            ((357.3, 14.8), (747.6, 148.8)), ((374.7, 20.6), (755.2, 170.0)),
            ((392.7, 31.9), (756.7, 197.3)), ((412.1, 44.2), (755.2, 227.6)),
            ((427.8, 54.5), (750.6, 251.8)), ((440.9, 71.7), (741.5, 273.0)),
            ((441.5, 93.6), (723.3, 288.2)), ((428.7, 116.9), (690.0, 294.8)),
            ((412.9, 142.1), (650.6, 295.8)), ((395.7, 169.4), (608.2, 295.8)),
            ((351.9, 239.0), (500.0, 292.0)), ((95.6, 484.3), (50.0, 173.3)),
            ((116.9, 483.8), (64.4, 195.6)), ((135.1, 473.2), (86.7, 211.1)),
            ((153.0, 460.0), (113.3, 223.3)), ((167.8, 453.9), (130.0, 235.6)),
            ((182.0, 457.7), (135.6, 253.3)), ((196.0, 465.8), (141.1, 273.3)),
        ),
    },
    "gilles-villeneuve": {
        "file": "File:Circuit Gilles-Villeneuve, May 29, 2018 SkySat (cropped).jpg",
        "frame": (800, 400),
        "layout": "montreal-6",
        "drawing": "03acd7515c952934",
        "pairs": (
            ((305.8, 481.9), (20.0, 210.0)), ((294.1, 478.0), (30.0, 193.3)),
            ((277.4, 468.6), (50.0, 173.3)), ((256.1, 450.5), (80.0, 146.7)),
            ((249.8, 427.3), (110.0, 128.3)), ((235.6, 408.0), (140.0, 113.3)),
            ((216.7, 392.7), (173.3, 100.0)), ((209.4, 366.7), (213.3, 91.7)),
            ((190.3, 329.4), (266.7, 69.3)), ((178.5, 308.6), (310.0, 65.0)),
            ((174.7, 278.8), (360.0, 67.3)), ((174.3, 249.1), (410.0, 76.7)),
            ((177.1, 220.0), (460.0, 89.3)), ((181.2, 200.2), (493.3, 103.3)),
            ((185.4, 183.7), (523.3, 111.7)), ((205.2, 162.8), (563.3, 150.0)),
            ((213.7, 138.6), (603.3, 170.0)), ((219.9, 111.9), (646.7, 193.3)),
            ((223.6, 86.6), (686.7, 216.7)), ((224.8, 63.7), (726.7, 225.0)),
            ((221.5, 40.3), (766.7, 227.3)), ((227.0, 27.8), (788.3, 235.0)),
            ((227.4, 32.2), (780.0, 243.3)), ((236.1, 59.1), (736.7, 245.0)),
            ((248.3, 88.2), (686.7, 249.3)), ((259.9, 117.7), (636.7, 255.0)),
            ((267.9, 148.1), (586.7, 260.0)), ((274.4, 180.0), (533.3, 263.3)),
            ((279.3, 203.7), (493.3, 260.7)), ((291.5, 263.2), (393.3, 261.7)),
            ((294.9, 322.4), (293.3, 260.7)), ((306.9, 377.9), (200.0, 243.3)),
            ((313.2, 436.7), (100.0, 241.7)),
        ),
    },
    "hungaroring": {
        "file": "File:Hungaroring, April 28, 2018 SkySat (cropped).jpg",
        "frame": (800, 800),
        "layout": "hungaroring-3",
        "drawing": "2030b2ec2e4ea6dc",
        "pairs": (
            ((273.5, 20.4), (91.0, 50.0)), ((294.6, 15.8), (115.0, 15.0)),
            ((320.3, 30.9), (175.0, 9.0)), ((350.0, 61.0), (260.0, 18.0)),
            ((368.5, 90.2), (322.0, 42.0)), ((369.4, 130.2), (380.0, 100.0)),
            ((375.5, 152.9), (415.0, 132.0)), ((265.6, 36.7), (95.0, 85.0)),
            ((269.7, 57.1), (125.0, 115.0)), ((276.4, 80.2), (165.0, 142.0)),
            ((283.2, 104.3), (205.0, 172.0)), ((274.7, 123.0), (218.0, 210.0)),
            ((258.4, 145.1), (220.0, 265.0)), ((245.6, 169.7), (226.0, 320.0)),
            ((234.5, 192.7), (237.0, 370.0)), ((225.6, 211.1), (247.0, 410.0)),
            ((374.4, 149.1), (410.0, 125.0)), ((388.3, 166.6), (450.0, 135.0)),
            ((409.2, 168.9), (490.0, 120.0)), ((430.2, 176.4), (530.0, 105.0)),
            ((434.5, 194.3), (560.0, 125.0)), ((431.1, 217.5), (585.0, 165.0)),
            ((427.5, 243.0), (610.0, 210.0)), ((433.4, 268.2), (650.0, 242.0)),
            ((448.4, 290.4), (700.0, 262.0)), ((458.8, 310.6), (740.0, 282.0)),
            ((453.2, 332.3), (754.0, 320.0)), ((433.6, 354.6), (756.0, 380.0)),
            ((223.3, 215.8), (252.0, 420.0)), ((211.1, 241.0), (262.0, 475.0)),
            ((198.5, 267.7), (277.0, 532.0)), ((202.7, 288.0), (305.0, 562.0)),
            ((214.0, 309.4), (350.0, 582.0)), ((220.7, 330.1), (385.0, 605.0)),
            ((213.9, 341.3), (391.0, 630.0)), ((202.3, 345.6), (380.0, 655.0)),
            ((185.2, 337.8), (340.0, 662.0)), ((153.9, 313.3), (260.0, 662.0)),
            ((122.5, 289.3), (180.0, 662.0)), ((91.3, 274.9), (110.0, 670.0)),
            ((70.4, 271.7), (70.0, 690.0)), ((51.7, 271.3), (45.0, 720.0)),
            ((41.2, 281.9), (45.0, 747.0)), ((52.1, 295.0), (75.0, 759.0)),
            ((81.2, 317.9), (150.0, 760.0)), ((120.3, 348.7), (250.0, 759.0)),
            ((159.2, 379.3), (350.0, 758.0)), ((277.8, 472.7), (655.0, 758.0)),
            ((305.4, 484.8), (715.0, 745.0)), ((321.0, 475.3), (727.0, 710.0)),
            ((326.0, 459.5), (717.0, 677.0)), ((317.1, 442.4), (680.0, 662.0)),
            ((291.9, 422.4), (615.0, 662.0)), ((271.3, 401.8), (555.0, 657.0)),
            ((274.2, 388.3), (547.0, 630.0)), ((290.1, 383.7), (565.0, 605.0)),
            ((312.9, 399.4), (620.0, 600.0)), ((337.0, 424.4), (690.0, 605.0)),
            ((358.6, 437.6), (737.0, 602.0)), ((374.1, 421.9), (747.0, 560.0)),
            ((393.9, 399.6), (751.0, 500.0)), ((417.0, 373.4), (754.0, 430.0)),
            ((198.1, 409.9), (450.0, 758.0)), ((237.0, 440.6), (550.0, 758.0)),
        ),
    },
    "silverstone": {
        "file": "File:Silverstone Circuit, July 2, 2018 SkySat (cropped).jpg",
        "frame": (800, 531),
        "layout": "silverstone-8",
        "drawing": "ebec4ce5096866f1",
        "pairs": (
            ((308.1, 17.1), (53.0, 217.0)), ((338.7, 15.5), (53.0, 173.0)),
            ((353.5, 23.9), (62.0, 150.0)), ((359.4, 37.0), (80.0, 137.0)),
            ((366.6, 62.8), (117.0, 125.0)), ((372.0, 96.8), (167.0, 118.0)),
            ((374.0, 131.5), (217.0, 117.0)), ((377.3, 161.4), (260.0, 110.0)),
            ((384.8, 174.0), (280.0, 102.0)), ((294.9, 144.0), (240.0, 233.0)),
            ((272.7, 123.9), (213.0, 267.0)), ((387.8, 178.6), (286.7, 99.0)),
            ((382.2, 203.6), (320.0, 104.0)), ((377.3, 221.6), (346.7, 106.0)),
            ((383.2, 238.8), (370.0, 97.3)), ((392.4, 253.7), (393.3, 88.0)),
            ((389.8, 268.1), (413.3, 88.3)), ((380.8, 276.2), (426.7, 100.0)),
            ((364.9, 285.7), (440.0, 123.3)), ((353.2, 298.5), (460.0, 136.7)),
            ((341.3, 321.3), (493.3, 153.3)), ((328.9, 344.1), (526.7, 170.0)),
            ((326.2, 172.1), (280.0, 186.7)), ((344.6, 188.6), (300.0, 156.7)),
            ((351.4, 207.1), (326.7, 146.7)), ((346.6, 229.5), (360.0, 150.0)),
            ((340.3, 243.9), (378.3, 163.3)), ((327.7, 238.0), (373.3, 183.3)),
            ((322.3, 218.5), (346.7, 196.7)), ((307.8, 213.7), (333.3, 213.3)),
            ((296.2, 223.2), (343.3, 233.3)), ((276.8, 238.5), (366.7, 260.0)),
            ((293.2, 407.5), (620.0, 218.3)), ((258.1, 466.6), (706.7, 266.7)),
            ((255.1, 471.2), (713.3, 271.0)), ((241.4, 483.5), (730.0, 294.3)),
            ((222.8, 483.2), (726.7, 321.0)), ((208.4, 467.7), (706.7, 342.7)),
            ((196.7, 446.4), (676.7, 361.0)), ((180.8, 427.1), (646.7, 382.7)),
            ((164.0, 407.9), (620.0, 407.7)), ((151.6, 393.2), (605.0, 431.0)),
            ((133.7, 402.9), (616.7, 454.3)), ((120.9, 395.8), (610.0, 477.7)),
            ((110.0, 377.4), (580.0, 489.3)), ((112.4, 355.6), (546.7, 490.3)),
            ((122.4, 342.4), (521.7, 484.3)), ((143.3, 315.3), (493.3, 439.3)),
            ((163.2, 289.6), (453.3, 414.3)), ((182.5, 264.8), (416.7, 387.7)),
            ((197.8, 248.7), (396.7, 366.0)), ((216.1, 247.9), (390.0, 341.0)),
            ((238.8, 251.7), (390.7, 307.7)), ((260.9, 249.3), (386.7, 277.7)),
            ((266.7, 118.5), (200.0, 271.0)), ((246.3, 100.1), (173.3, 301.0)),
            ((228.1, 83.7), (150.0, 327.7)), ((214.5, 72.0), (137.3, 351.0)),
            ((197.3, 70.8), (140.0, 374.3)), ((188.3, 87.5), (160.0, 387.7)),
            ((183.8, 105.3), (186.7, 392.7)), ((172.0, 111.3), (196.7, 411.0)),
            ((159.2, 103.9), (183.3, 427.7)), ((162.8, 82.4), (153.3, 426.0)),
            ((172.3, 64.9), (126.7, 414.3)), ((185.5, 44.2), (100.0, 391.0)),
            ((202.9, 30.2), (80.0, 367.7)), ((227.2, 24.2), (68.3, 334.3)),
            ((254.8, 21.7), (63.3, 294.3)), ((280.0, 19.5), (60.0, 257.7)),
        ),
    },
    "spa": {
        "file": "File:Circuit de Spa-Francorchamps, April 22, 2018 SkySat (cropped).jpg",
        "frame": (800, 533),
        "layout": "spa-francorchamps-4",
        "drawing": "056565186759ec6a",
        "pairs": (
            ((177.6, 19.7), (50.0, 390.0)), ((207.4, 38.5), (80.0, 345.0)),
            ((240.1, 63.0), (115.0, 295.0)), ((262.5, 89.6), (150.0, 255.0)),
            ((279.5, 108.8), (180.0, 230.0)), ((295.1, 115.3), (195.0, 210.0)),
            ((305.4, 139.9), (225.0, 190.0)), ((314.0, 167.4), (265.0, 172.0)),
            ((329.7, 189.7), (300.0, 150.0)), ((344.9, 216.0), (340.0, 127.5)),
            ((354.3, 243.4), (380.0, 110.0)), ((361.9, 269.9), (420.0, 97.5)),
            ((215.0, 138.1), (230.0, 325.0)), ((225.6, 122.1), (210.0, 320.0)),
            ((210.3, 97.7), (170.0, 340.0)), ((196.0, 71.9), (130.0, 360.0)),
            ((181.0, 44.8), (90.0, 385.0)), ((218.7, 185.6), (300.0, 307.5)),
            ((234.4, 224.7), (360.0, 292.5)), ((241.7, 263.3), (420.0, 282.5)),
            ((363.9, 276.8), (430.0, 92.5)), ((377.9, 325.6), (505.0, 72.5)),
            ((391.8, 374.7), (580.0, 52.5)), ((391.9, 396.5), (615.0, 42.5)),
            ((381.7, 411.5), (635.0, 57.5)), ((386.7, 433.9), (670.0, 59.0)),
            ((375.5, 449.9), (700.0, 65.0)), ((355.0, 463.7), (725.0, 95.0)),
            ((330.0, 480.4), (750.0, 135.0)), ((315.4, 483.7), (762.5, 165.0)),
            ((308.7, 474.6), (740.0, 177.5)), ((315.9, 462.5), (712.5, 165.0)),
            ((333.6, 452.3), (700.0, 135.0)), ((344.7, 438.4), (680.0, 117.5)),
            ((333.7, 407.1), (630.0, 127.5)), ((324.4, 367.2), (570.0, 140.0)),
            ((318.0, 332.8), (515.0, 150.0)), ((309.4, 322.1), (494.0, 170.0)),
            ((287.7, 318.5), (489.0, 210.0)), ((268.9, 322.3), (497.5, 245.0)),
            ((255.0, 337.9), (530.0, 267.5)), ((240.4, 375.4), (590.0, 287.5)),
            ((229.2, 404.6), (635.0, 305.0)), ((206.9, 415.6), (652.5, 330.0)),
            ((228.5, 292.1), (470.0, 292.5)), ((213.1, 317.1), (510.0, 320.0)),
            ((189.5, 330.2), (530.0, 360.0)), ((167.1, 340.1), (537.5, 400.0)),
            ((157.2, 346.1), (555.0, 410.0)), ((135.6, 362.6), (580.0, 445.0)),
            ((117.9, 383.1), (615.0, 470.0)), ((105.8, 411.3), (660.0, 484.0)),
            ((109.6, 438.2), (700.0, 481.0)), ((126.0, 450.6), (725.0, 460.0)),
            ((144.3, 458.3), (732.5, 425.0)),
        ),
    },
    "suzuka": {
        "file": "File:Suzuka International Racing Course, July 10, 2018 SkySat (cropped).jpg",
        "frame": (800, 1422),
        "layout": "suzuka-2",
        "drawing": "befeda7f95f027f6",
        "pairs": (
            ((141.9, 203.3), (522.5, 400.0)), ((115.7, 200.0), (533.0, 325.0)),
            ((94.6, 190.3), (552.0, 262.5)), ((79.2, 177.7), (586.0, 215.6)),
            ((68.1, 158.6), (642.5, 187.5)), ((60.0, 139.2), (699.0, 172.0)),
            ((51.5, 124.2), (736.0, 147.0)), ((35.9, 121.5), (747.5, 106.0)),
            ((21.6, 125.4), (733.0, 65.6)), ((15.2, 140.8), (692.5, 47.0)),
            ((22.1, 154.2), (649.0, 56.0)), ((33.8, 164.3), (617.5, 87.5)),
            ((50.8, 177.1), (586.0, 137.5)), ((67.5, 188.1), (561.0, 187.5)),
            ((85.0, 197.3), (539.0, 237.5)), ((104.6, 205.4), (520.6, 294.0)),
            ((123.5, 212.6), (508.0, 350.0)), ((144.6, 220.4), (495.6, 412.5)),
            ((177.9, 185.4), (567.5, 519.0)), ((187.5, 169.2), (617.5, 544.0)),
            ((194.5, 157.4), (655.0, 559.0)), ((201.6, 152.4), (670.6, 578.0)),
            ((205.4, 158.1), (655.0, 590.6)), ((200.7, 169.3), (617.5, 584.0)),
            ((195.2, 193.8), (555.0, 569.0)), ((199.6, 216.1), (492.5, 572.0)),
            ((213.2, 244.7), (400.0, 597.5)), ((219.9, 264.1), (365.0, 615.0)),
            ((235.4, 262.7), (367.5, 660.0)), ((251.3, 259.1), (375.0, 705.0)),
            ((262.4, 245.0), (415.0, 740.0)), ((275.2, 229.0), (465.0, 775.0)),
            ((288.5, 218.5), (497.5, 815.0)), ((302.7, 213.2), (510.0, 860.0)),
            ((319.4, 213.0), (515.0, 910.0)), ((216.9, 245.2), (422.5, 610.0)),
            ((237.4, 238.7), (430.0, 670.0)), ((255.9, 226.4), (465.0, 725.0)),
            ((272.3, 210.6), (510.0, 775.0)), ((286.4, 197.9), (550.0, 815.0)),
            ((299.5, 188.3), (577.5, 855.0)), ((318.8, 189.4), (587.5, 900.0)),
            ((331.8, 182.7), (587.5, 950.0)), ((348.3, 186.0), (582.5, 995.0)),
            ((362.0, 194.2), (565.0, 1035.0)), ((372.5, 205.2), (535.0, 1065.0)),
            ((385.0, 220.2), (490.0, 1095.0)), ((397.4, 235.5), (445.0, 1125.0)),
            ((410.9, 252.2), (395.0, 1157.5)), ((433.5, 280.3), (333.0, 1238.0)),
            ((448.6, 298.9), (278.0, 1274.4)), ((463.6, 317.6), (222.0, 1310.5)),
            ((478.6, 336.4), (167.0, 1346.7)), ((484.5, 356.8), (111.0, 1374.4)),
            ((480.7, 370.4), (64.0, 1369.0)), ((473.9, 377.6), (47.0, 1335.5)),
            ((460.5, 377.1), (61.0, 1297.0)), ((447.7, 359.7), (100.0, 1255.0)),
            ((437.2, 342.4), (144.0, 1219.0)), ((419.1, 331.2), (183.0, 1180.0)),
            ((398.5, 321.2), (206.0, 1117.6)), ((395.0, 309.2), (237.5, 1096.0)),
            ((384.0, 289.4), (281.0, 1077.0)), ((368.1, 287.4), (303.0, 1039.5)),
            ((354.3, 284.2), (312.5, 1002.0)), ((344.8, 269.3), (350.0, 970.0)),
            ((351.5, 244.2), (425.0, 985.0)), ((351.1, 231.0), (465.0, 1010.0)),
        ),
    },
    "yas-marina": {
        "file": "File:Yas Marina Circuit, October 12, 2018 SkySat (cropped).jpg",
        "frame": (800, 450),
        "layout": "yas-marina-2",
        "drawing": "87d936976790dd07",
        "pairs": (
            ((163.7, 347.4), (255.0, 122.5)), ((158.1, 326.6), (285.0, 114.5)),
            ((151.5, 322.5), (296.0, 100.0)), ((139.6, 313.8), (302.5, 85.0)),
            ((143.7, 301.2), (322.5, 87.5)), ((150.3, 280.7), (352.5, 98.8)),
            ((158.5, 255.0), (390.0, 113.8)), ((167.0, 229.1), (427.5, 128.8)),
            ((178.4, 194.2), (480.0, 145.0)), ((195.5, 143.3), (555.0, 172.5)),
            ((212.7, 92.7), (630.0, 200.0)), ((228.5, 46.5), (700.0, 220.0)),
            ((238.7, 19.2), (745.0, 230.0)), ((246.4, 15.0), (765.0, 245.0)),
            ((252.0, 17.3), (750.0, 260.0)), ((258.1, 43.7), (705.0, 261.0)),
            ((262.0, 74.0), (660.0, 265.0)), ((260.7, 174.4), (510.0, 262.5)),
            ((273.8, 186.5), (485.0, 280.0)), ((293.0, 193.3), (470.0, 310.0)),
            ((313.0, 219.3), (445.0, 340.0)), ((319.5, 243.9), (410.0, 355.0)),
            ((238.8, 428.3), (135.0, 230.0)), ((272.6, 452.4), (100.0, 280.0)),
            ((307.5, 469.6), (70.0, 330.0)), ((337.8, 483.4), (50.0, 375.0)),
            ((194.1, 392.2), (190.0, 165.0)), ((352.7, 483.8), (45.0, 405.0)),
            ((362.2, 463.1), (85.0, 411.0)), ((353.2, 445.1), (125.0, 409.0)),
            ((328.7, 440.3), (140.0, 365.0)), ((302.2, 438.9), (135.0, 325.0)),
            ((277.9, 433.6), (131.0, 290.0)), ((258.3, 421.0), (140.0, 255.0)),
            ((249.1, 407.1), (165.0, 240.0)), ((244.3, 379.8), (210.0, 235.0)),
            ((201.3, 283.7), (350.0, 175.0)), ((234.2, 279.2), (352.0, 225.0)),
            ((267.1, 274.6), (355.0, 275.0)), ((300.3, 270.0), (360.0, 325.0)),
            ((174.8, 287.4), (347.5, 135.0)), ((167.2, 293.5), (335.0, 120.0)),
            ((167.6, 302.0), (320.0, 122.5)), ((177.1, 319.6), (290.0, 130.0)),
            ((218.2, 344.3), (257.5, 200.0)), ((244.5, 341.1), (258.0, 240.0)),
            ((268.9, 340.0), (260.0, 275.0)),
        ),
    },
}


def photo_outline_transform(pairs):
    """The least-squares affine carrying the outline's box onto the frame,
    over `pairs` of ((x, y) in the box, (x, y) in the frame): SVG's
    matrix(a b c d e f), so that x' = a x + c y + e and y' = b x + d y + f.
    Solved from the normal equations, which is arithmetic: the same pairs
    give the same six numbers on every machine."""
    sums = [[0.0] * 3 for _ in range(3)]
    to_x, to_y = [0.0] * 3, [0.0] * 3
    for (ox, oy), (px, py) in pairs:
        v = (ox, oy, 1.0)
        for i in range(3):
            for j in range(3):
                sums[i][j] += v[i] * v[j]
            to_x[i] += v[i] * px
            to_y[i] += v[i] * py

    def solve(rhs):
        m = [row[:] + [r] for row, r in zip(sums, rhs)]
        for i in range(3):
            pivot = max(range(i, 3), key=lambda r: abs(m[r][i]))
            m[i], m[pivot] = m[pivot], m[i]
            if abs(m[i][i]) < 1e-9:
                raise ValueError("the pairs do not fix an affine: "
                                 "they lie on one line")
            for r in range(3):
                if r != i:
                    f = m[r][i] / m[i][i]
                    m[r] = [a - f * b for a, b in zip(m[r], m[i])]
        return [m[i][3] / m[i][i] for i in range(3)]

    a, c, e = solve(to_x)
    b, d, f = solve(to_y)
    return [round(v, 4) for v in (a, b, c, d, e, f)]


def photo_outline_digest(path):
    """The first sixteen hex digits of the SHA-256 of an outline's path
    data: what ties a placing to the drawing its pairs were read from."""
    return hashlib.sha256(path.encode("utf-8")).hexdigest()[:16]


def photo_outline_errors(matrix, pairs):
    """Each marked point's distance, in pixels of the frame, from its paired
    point of the outline once `matrix` has placed it."""
    a, b, c, d, e, f = matrix
    return [((a * ox + c * oy + e - px) ** 2
             + (b * ox + d * oy + f - py) ** 2) ** 0.5
            for (ox, oy), (px, py) in pairs]


# =====================================================================
# Race photographs (harvest/race_images.txt, PD-64)
#
# The race page showed the lead photograph of each car that entered, which
# is a photograph of the car taken wherever it was taken - a launch, a
# museum, another race - on a page a reader takes to be about one
# afternoon. Wikimedia Commons keeps a category per Grand Prix, and the
# race route of tools/wikimedia_images.py takes its photographs from that.
# The rules are here, once, because the harvest applies them, the build
# refuses a row that breaks them and verify.py re-applies them from the
# database.
# =====================================================================

def race_category(year, name_used):
    """The Commons category a race's photographs are taken from: the season
    and the name the race was run under, exactly - `Category:1967 Dutch
    Grand Prix`. Matched from the race and never chosen per file, so a race
    whose category Commons spells otherwise (`São Paulo` for the register's
    `Sao Paulo`) has none, which fails closed."""
    return f"Category:{year} {name_used}"


def race_category_parents(year):
    """Check b of the race route: a visible parent that files the category
    as that season's Formula One. Commons uses both forms. A category filed
    under another season's races - `1994 Monaco Grand Prix` sits in `1995
    Formula One races` - is refused rather than corrected here."""
    return (f"Category:{year} Formula One races",
            f"Category:{year} in Formula One")


# A photograph or nothing: Commons race categories also hold PDFs of the
# FIA's documents, PNG maps and logos, and SVG flags. The circuit route's
# suffixes, for the circuit route's reason.
RACE_PHOTOGRAPH_SUFFIX = (".jpg", ".jpeg")

# The circuit route's copyright-mark refusal applies here unchanged, for its
# reason: a file whose own name says (c) or carries the sign has a grant in
# doubt whatever licence its uploader stated, and a reference that states a
# licence to every reader is not the place to settle it. One pattern, so the
# two routes cannot come to disagree about what a mark is.
RACE_PHOTOGRAPH_MARKED = CIRCUIT_PHOTOGRAPH_MARKED

# The narrowing rules: a file whose name says it was not taken at the race.
# A race's category holds what its editors filed there, and the first full
# run took the winner's trophy photographed in a private collection in
# 2019, the same race's ticket, a track map and a museum's pace car - each
# of the race, none from it. A heading that says "from this race" over them
# is the defect PD-64 was filed about, so they are passed over. As on the
# category route (REPLICA), this narrows; it is not a check that the rest
# were taken there. A real podium photograph that names its trophy is lost
# with them, which fails closed.
# Trophy, ticket and museum match inside a word as well - a file name run
# together, "1988F1JapaneseGrandPrixWinnerTrophyHCH", still says it. The
# second run's review added the Indianapolis 500's own kind: the winning car
# in the Speedway's museum ("Indy500winningcar1956", "... 1950 Indy 500
# Winner - Johnnie Parsons") and the pace car at a show decades later, which
# had left every photograph of four of its races a museum or show shot; and
# documents rather than photographs - a lap chart (Rundentabelle), a
# magazine cover, a German ticket (Eintrittskarte).
RACE_PHOTOGRAPH_ELSEWHERE = re.compile(
    r"troph|ticket|museum|museo|eintrittskarte|rundentabelle|"
    r"winning ?car|indy ?500 winner|pace ?car|lap ?chart|"
    r"\b(collections?|exhibitions?|posters?|programmes?|stamps?|covers?|"
    r"(track)?maps?|replicas?|models?|diecast|die-cast|lego)\b", re.I)

# Two files that are one photograph: "X.jpg" and "X (cropped).jpg", or "X
# (cropped2).jpg" and "X restored.jpg" beside them. race_twin_key() is what
# they share, and a race keeps one of them - the first derivative by title,
# an editor's framing of the subject, or the original where there is none.
#
# The markers are any run of "(cropped)", "(crop 2)", " restored", "_edited"
# and the like at the end of the name. They are matched on the name reversed,
# from its first character, so the pattern is anchored and every step of it
# is unambiguous: a file name is outside input, and the unreversed pattern,
# a repeated group in which a run of spaces could be split more than one way
# ("\s*\d*\s*"), can be made to backtrack exponentially (CR-96). The
# optional newline first is where "$" would have matched, before a final
# one; .strip() drops it either way.
_TWIN_WORDS_REVERSED = r"(?:depporc|porc|derotser|dehcuoter|detide)"
_TWIN_TAILS_REVERSED = re.compile(
    r"\A\n?(?:\)\s*(?:\d+\s*)?" + _TWIN_WORDS_REVERSED + r"\s*\(\s*"
    r"|\d*" + _TWIN_WORDS_REVERSED + r"[\s_-]+)+", re.I)


def race_twin_key(file_name):
    """The photograph a file is a version of: its name without the extension
    and without a trailing crop, restoration or edit marker, folded."""
    base = re.sub(r"\.[A-Za-z0-9]+$", "", file_name.removeprefix("File:"))
    tails = _TWIN_TAILS_REVERSED.match(base[::-1])
    if tails:
        base = base[:len(base) - tails.end()]
    return base.strip().lower()


# A credit line is what the page shows beside the photograph, and Commons
# sometimes puts its own boilerplate in the field it is read from: "Own
# work", or the opening of its licence sentence, "I, the copyright holder of
# this work, hereby publish it ...". Shown alone, either credits nobody.
# Every route's harvest reads such a field as empty (clean_credit), so the
# other field speaks or the file is refused for naming nobody; build.py and
# verify.py refuse a row whose shown credit is boilerplate.
CREDIT_BOILERPLATE = re.compile(
    r"^\s*(own work|i,? the copyright holder of this work\b.*)\s*$", re.I)

# Three more ways a field names nobody, or names somebody inside something
# else (CR-70, ruled 2026-10-05):
#
# A licence paragraph. An uploader can write the whole licence into the
# author field - "Kolforn ( Kolforn ) I'd appreciate if you could mail me
# ... This file is licensed under the Creative Commons Attribution-Share
# Alike 4.0 International license. You are free: ..." - and a page that
# shows the field prints a paragraph as the credit. The field is cut to the
# name: the text before the licence, up to its first bracket. The file page
# the credit line links keeps the full terms and any request readable; the
# licence link shows as for every photograph.
CREDIT_LICENCE = re.compile(
    r"\bthis (file|work|image|photograph) is licensed under\b"
    r"|\byou are free\s*:", re.I)

# Commons' unknown-author value, as its templates render it ("Unknown author
# Unknown author", "Anonymous Unknown author", "Unknown photographer"), names
# nobody. Where the credit field names the source - El Grafico, Corsa, a
# newspaper - the artist field is read as empty so that source is shown with
# the public-domain mark. Where the credit names nobody either, the artist
# stays: refusing the file was ruled out, and there is nothing better to show.
# The other languages' word for it as Commons' Italian, Spanish, French,
# German and Dutch uploads write it alone in a field ("sconosciuta").
CREDIT_UNKNOWN = re.compile(
    r"^\s*(template:\s*)?(anonymous\s+)?"
    r"(unknown\s+(author|photographer|photograph|source)\s*)+$"
    r"|^\s*(anonymous|unknown)\s*$"
    r"|^\s*((autore|autor|auteur|fotografo|fot[oó]grafo)\s+)?"
    r"(sconosciut[oa]|ignot[oa]|desconocid[oa]|inconnue?|unbekannt|onbekend)"
    r"\s*\.?\s*$", re.I)

# A footnote marker left where the source should be ("[2]"): names nobody.
# The harvest stores the address of a numbered link instead of its marker
# (tools/wikimedia_images.py link_address, CR-71), so a marker it stores is
# one with no web address behind it.
CREDIT_REFERENCE = re.compile(r"^\s*\[\d+\]\s*$")

# A credit field that says only how the file reached Commons, or keeps the
# text of a link whose address was lost: "Transferred from it.wikipedia to
# Commons.", "here". Names nobody (CR-70 review). A transfer note followed
# by its original source - "Transferred from it.wikipedia La Stampa del
# 12-09-1976" - names one, and is not matched.
CREDIT_NOBODY = re.compile(
    r"^\s*(here|transferr?ed from \S+( to commons)?)\s*\.?\s*$", re.I)


def credit_without_licence(text):
    """A credit field cut to the name before any licence paragraph in it, or
    None where nothing comes before it. A field with no licence paragraph is
    returned as it is."""
    if not text:
        return text
    m = CREDIT_LICENCE.search(text)
    if not m:
        return text
    name = text[:m.start()].split("(", 1)[0].strip(" \t.,;:-\u2013\u2014")
    return name or None


def credit_without_link_residue(text):
    """A credit field without the wikitext link brackets Commons' own page
    left unpaired (WIKILINK, CR-76), or None where nothing else is left.
    Commons renders "Harry Pot for Anefo ]] / neg. stroken, ..." with the
    stray "]]" as written; the credit is the rest of it. A field with no such
    bracket is returned as it is."""
    if not text or not WIKILINK.search(text):
        return text
    return " ".join(WIKILINK.sub(" ", text).split()) or None


def credit_without_template_residue(text):
    """A credit field, or None where it holds a template Commons could not
    fill in (TEMPLATE_RESIDUE, CR-81). The whole field goes, not the broken
    part: Commons answered these with the file page's description table -
    "Description ... This file has no description ... Author
    {{{photographer}}} Error in template ..." - and what is left of one names
    the file and its date, not who took it."""
    return None if text and TEMPLATE_RESIDUE.search(text) else text


def credit_names_somebody(text):
    """Does a credit field, shown alone, name a person or a source? A bare
    URL does: a link is an acceptable CC BY credit (CR-70)."""
    return bool(text and text.strip()
                and not CREDIT_BOILERPLATE.match(text)
                and not CREDIT_UNKNOWN.match(text)
                and not CREDIT_REFERENCE.match(text)
                and not CREDIT_NOBODY.match(text)
                and not TEMPLATE_RESIDUE.search(text)
                and not CREDIT_LICENCE.search(text))


def clean_credit(artist, credit):
    """(artist, credit) as every route's harvest stores them, given the two
    fields as Commons answered them: a field holding an unfilled template
    read as empty, an unpaired wikitext link bracket removed, a licence
    paragraph cut to the name, boilerplate read as empty, and the
    unknown-author value read as empty where the credit names somebody. A
    field no rule touches comes back as it went in, so a stored row is its
    own image under this function, which is what build.py and verify.py hold
    it to."""
    artist = credit_without_template_residue(artist)
    credit = credit_without_template_residue(credit)
    artist = credit_without_licence(credit_without_link_residue(artist))
    credit = credit_without_licence(credit_without_link_residue(credit))
    if artist and CREDIT_BOILERPLATE.match(artist):
        artist = None
    if credit and CREDIT_BOILERPLATE.match(credit):
        credit = None
    if artist and CREDIT_UNKNOWN.match(artist) and credit_names_somebody(credit):
        artist = None
    return artist, credit


def credit_shown(artist, credit):
    """The credit a page shows: web/src/lib/commons.js attribution(), which
    takes the artist and falls back to the credit."""
    return (artist or "").strip() or (credit or "").strip() or None


# A credit that says the file was uploaded on somebody else's permission is
# a grant in doubt unless a permission ticket stands behind it, and nothing
# here reads tickets: the copyright-mark rule's reasoning, applied to the
# credit rather than the name. The review of the race route found one, a
# team's livery image "uploaded with permission given by original author".
CREDIT_PERMISSION = re.compile(r"\bpermission\b", re.I)

# A season named in a file's name, whole: not inside a longer run of digits,
# so an archive's reference number or a Flickr id names none.
_SEASON_IN_NAME = re.compile(r"(?<![0-9])((?:19|20)[0-9]{2})(?![0-9])")

# A photographer's frame number after the initials they file under - "Grosser
# Preis der Niederlande 2026 STP 2058" - is four digits too (PM-91). One that
# follows a run of capitals and is later than the season after the current
# one is read as that rather than as a year. A number at or under that bound
# still reads as a year, which fails closed: "Anthony Davidson USA 2005",
# filed under the 2006 race, still names 2005, and a frame numbered under the
# bound is still passed over.
_FRAME_AFTER = re.compile(r"(?<![A-Za-z])[A-Z]{2,} $")


def race_file_names_another_season(file_name, year):
    """Does the file's name name a season that is not the race's? "Clay
    Regazzoni 1975 Watkins Glen" filed under the 1974 race, or a trophy
    "2019 Michael Schumacher Private Collection" under the 1995 one, was
    photographed another year. An archive caption that names the year it was
    donated is lost with them, which fails closed. A frame number after a
    photographer's initials is not a season (_FRAME_AFTER)."""
    from data.current import CURRENT_SEASON
    for m in _SEASON_IN_NAME.finditer(file_name):
        y = int(m.group(1))
        if y == int(year):
            continue
        if (y > CURRENT_SEASON + 1
                and _FRAME_AFTER.search(file_name, 0, m.start())):
            continue
        return True
    return False

# How many photographs a race keeps. The strip draws six (PHOTOGRAPHS_SHOWN
# in web/src/lib/site.js) and the rest sit behind a disclosure, so twelve is
# six more than the strip, not a figure about Commons: the largest category
# holds 669 files and the median seven, and f1.db travels to every reader's
# browser whole. The page links the category for the rest.
RACE_PHOTOGRAPHS_KEPT = 12


def load_race_images():
    """The photographs filed under each race's Commons category (PD-64): the
    same licence obligation as load_article_images(), keyed on the season and
    round, held at 'catalogued' because the claim is a Commons editor's
    filing."""
    return _read_named(RACE_IMAGES_FILE,
                       "tools/wikimedia_images.py --route race")


# =====================================================================
# Driver portraits (harvest/driver_images.txt, PD-18)
#
# An identification portrait for the driver page, ruled on 2026-09-20: the
# grid of one season is the pilot, before the rest of the register is taken
# on. The rules are here, once, because the harvest applies them, the build
# refuses a row that breaks them and verify.py checks the result by another
# route.
#
# A photograph of the wrong person under a name is worse than none, so a
# portrait needs two statements that agree: the driver's own article (or,
# where that file cannot be used, the driver's Wikidata item) carries the
# file, and Commons files it under a category named for the driver. Neither
# proves what the photograph shows, so the rows sit at 'unverified'.
# =====================================================================

# The pilot: the drivers with a race entry in this season.
DRIVER_PORTRAIT_SEASON = 2026

# JPEGs only, as on the circuit and race routes, for weight: a photograph
# saved as a PNG stays one at every width Commons serves, and the first run's
# was 6.3 MB at the width the other routes ask for.
DRIVER_PORTRAIT_SUFFIX = (".jpg", ".jpeg")

# The width asked of the API for a portrait's thumb_url, one of the widths
# Commons serves. The page draws it at 120 px and less, so this is enough for
# a screen of two pixels to the point and more; the other routes' 800 is not
# a thumbnail's. PORTRAIT_WIDTH in web/src/lib/commons.js must agree.
DRIVER_PORTRAIT_WIDTH = 330


def name_words(text):
    """A name as lower-case words, accents folded and punctuation dropped:
    'Carlos Sainz, Jr. in 2026' is 'carlos sainz jr in 2026'."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return " ".join(re.findall(r"[a-z0-9]+", t))


def driver_name_forms(full_name, article):
    """The names a Commons category may call a driver by: the register's,
    without a title of honour, and the article's, without its disambiguator.
    Where the article's carries Jr. the register's is given it too, because
    the name without it is the father's: Commons files the two Carlos
    Sainzes as `Carlos Sainz` and `Carlos Sainz, Jr.`"""
    by_article = name_words(re.sub(r"\s*\([^)]*\)\s*$", "", article or ""))
    by_register = name_words(re.sub(r"^Sir\s+", "", full_name or ""))
    if by_article.endswith(" jr") and not by_register.endswith(" jr"):
        by_register += " jr"
    return sorted({by_article, by_register} - {""})


# What may follow the name in the category's title: a year, or an event that
# carries one. Anything else - a driver's helmets, statues or cars, or the
# driver at a waxworks - is not a photograph filed as being of them.
_DRIVER_CATEGORY_TAIL = re.compile(
    r"(?: racing driver)?(?: in \d{4}| at the \d{4} .+)?")


def driver_category_names(category, forms):
    """Whether a Commons category's title is the driver's name, alone or by
    year or event: `Category:Max Verstappen (racing driver) in 2024`."""
    if not (category or "").startswith("Category:"):
        return False
    bare = name_words(category.removeprefix("Category:"))
    return any(bare.startswith(f) and _DRIVER_CATEGORY_TAIL.fullmatch(bare[len(f):])
               for f in forms)


def driver_file_names(file_name, full_name):
    """Whether the file's own name carries the driver's family name. Recorded
    as name_matches and enforced nowhere, as on the article route: a good
    portrait may be numbered by its photographer or named for the event."""
    words = name_words(full_name).split()
    return bool(words) and words[-1] in name_words(
        (file_name or "").removeprefix("File:")).split()


def load_driver_images():
    """The portrait of each driver of the pilot season (PD-18): the same
    licence obligation as load_article_images(), keyed on the driver, with
    the article, the Wikidata item and the date of birth the driver was
    matched on."""
    return _read_named(DRIVER_IMAGES_FILE,
                       "tools/wikimedia_images.py --route driver")


def load_circuit_articles():
    """circuit_id, article, section, linked_as, wikidata_id, country,
    seasons, held, as_of, source - by the file's own header."""
    return _read_named(CIRCUIT_ARTICLES_FILE, "tools/circuit_articles.py")


def load_race_results():
    """The full classification, 1950-2026, from F1DB.

    CC BY 4.0 - attribution only. That is the whole reason these rows are in
    the repository rather than only on a local copy: the same facts via
    Jolpica are CC BY-NC-SA, and a non-commercial clause is why known_gaps #2
    stood for seven versions.
    """
    return _read_named(RESULTS_FILE, "tools/f1db_fetch.py")


def load_sprint_results():
    """The sprint race classification, 2021-2026, from F1DB.

    A sprint is a separate race on the grand prix weekend with its own grid,
    its own classification and its own points, and those points count towards
    the championship. Same licence and same source file tree as the grand
    prix results beside it.
    """
    return _read_named(SPRINT_FILE, "tools/f1db_fetch.py")


def load_qualifying():
    """Qualifying results, 1950-2026, from F1DB."""
    return _read_named(QUALIFYING_FILE, "tools/f1db_fetch.py")


def load_practice():
    """Every practice, warm-up and pre-qualifying classification, 1977-2026, from F1DB (LV-03)."""
    return _read_named(PRACTICE_FILE, "tools/f1db_fetch.py")


def load_sprint_qualifying():
    """Sprint qualifying and the 2023 sprint shootout, from F1DB (LV-03)."""
    return _read_named(SPRINT_QUALIFYING_FILE, "tools/f1db_fetch.py")


def load_standings():
    """Championship standings after every round, and at season end."""
    return _read_named(STANDINGS_FILE, "tools/f1db_fetch.py")


def load_f1db_pit_stops():
    """Pit stops from F1DB. Distinct from the FastF1 and Jolpica loads, which
    write the same table under their own `source`, so the three can be
    compared rather than overwriting one another."""
    return _read_named(F1DB_PITS_FILE, "tools/f1db_fetch.py")


# Where F1DB's pit stops list one stop more than once (LV-13, #1159).
# pit_stops is keyed on (race, source, driver, stop), so INSERT OR IGNORE
# used to keep the first row and drop the rest without a word. build.py now
# counts, race by race, the rows that repeat a stop already read among those
# that reach the table, and stops on a count that differs from the one
# declared here - an undeclared repeat, or a declaration the rows no longer
# bear out, which is how this one comes out when F1DB corrects its file -
# and on a repeat that differs from the row it repeats in lap or time, which
# is two readings of one stop and a choice, not a repeat. A correction to a
# race already committed cannot be held back, so it fails each refresh whole
# until the declaration is removed (#1375).
#   (year, round): rows that repeat a stop, and are dropped
#
# None is declared now. The one there was - 2026 round 13, the Italian
# Grand Prix, where F1DB v2026.20.0 listed nine drivers' stop 2 twice each -
# was removed when v2026.21.0 corrected the file: each of those nine stops is
# listed once, at the lap and time it had (AF-186, #1443).
F1DB_PIT_STOP_REPEATS = {}


def load_race_dates():
    """The day each race was held, 1950-2026, from F1DB.

    1,149 of 1,172 races had no date before this: the value sits in the
    round's own race.yml and the results loader only ever read
    race-results.yml beside it. A race that has been run has a date, and
    verify.py now says so.
    """
    return _read_named(RACE_DATES_FILE, "tools/f1db_fetch.py")


def load_fastest_laps():
    """The fastest lap of each race, 1950-2026, from F1DB.

    A second source for a fact the hand-written pole harvest already carries,
    and deliberately subordinate to it: build.py fills only where the harvest
    is silent, which is the week after each Grand Prix, and records a
    discrepancy rather than choosing where the two disagree.
    """
    return _read_named(FASTEST_LAPS_FILE, "tools/f1db_fetch.py")


# ---------------------------------------------------------------------
# What a refresh held back (AF-90, [D-56]). Before AF-90 one failing check
# held back the whole refresh: from 2026-10-11 to 2026-10-14 Singapore's
# result, sprint and standings passed every check and still went unpublished
# behind one row of its sprint qualifying sheet (#965). tools/refresh_hold.py
# now runs the build and the checks for refresh.yml, and when they fail it
# tries leaving out, one at a time, the rows F1DB has just added for one race
# to one of the files below. If exactly one such set, left out, lets the rest
# pass every check, those rows are left out of the harvest file and recorded
# here; anything else fails the run whole, as before. The rows that failed
# never publish - the checks are not loosened - and the rest of the race
# does not wait on them.
#
# harvest/held.txt is rewritten by every refresh that rebuilds, and holds at
# most one line: one race's rows in one file, which is what the maintainer's
# ruling on #969 allows. build.py turns each line into an open known_gaps row
# after the ones written above, and verify.py rebuilds that row from the line
# and compares it whole. It is never edited by hand: every refresh that
# rebuilds tries the rows again, and a hold ends on the first that finds
# they pass - after F1DB corrects them, or after the check is corrected.
# ---------------------------------------------------------------------
HELD_FILE = os.path.join(HERE, "..", "harvest", "held.txt")

# The F1DB files a race's new rows can be held back from: each one's
# known_gaps `field`, what its rows are of, as a reader is told, and the
# verb that agrees with it. The
# per-race files tools/f1db_fetch.py writes, and no other - the calendar
# files (race dates, layouts, grands prix) describe the race before it is
# run, and a hold is for what the race weekend produced.
HOLDABLE = {
    "race_results.txt": ("race_entries", "race classification", "is"),
    "sprint_results.txt": ("sprint_results", "sprint classification", "is"),
    "qualifying.txt": ("qualifying", "qualifying classification", "is"),
    "sprint_qualifying.txt": ("sprint_qualifying", "sprint qualifying classification", "is"),
    "practice.txt": ("practice", "practice classifications", "are"),
    "standings.txt": ("standings", "championship standings after the race", "are"),
    "f1db_pit_stops.txt": ("pit_stops", "pit stops", "are"),
    "fastest_laps.txt": ("race_entries.fastest_lap", "fastest lap", "is"),
}


def load_held():
    """harvest/held.txt as (file, year, round, rows, failed) tuples, or []
    when the file is absent. A line this cannot read whole is refused, not
    skipped: a hold the build did not record would be rows missing without
    a word."""
    if not os.path.exists(HELD_FILE):
        return []
    out = []
    for file_, year, round_, rows, failed in _read_pipe(HELD_FILE, 5):
        if file_ not in HOLDABLE:
            raise SystemExit(f"held.txt names {file_!r}, which is not a file a race's rows "
                             f"can be held back from: {', '.join(HOLDABLE)}")
        if not all(v and v.isdigit() for v in (year, round_, rows)) or int(rows) < 1 \
                or not failed:
            raise SystemExit(f"held.txt: {file_}|{year}|{round_}|{rows}|{failed} is not "
                             "file|year|round|rows|failed with a row count of one or more "
                             "and the checks the rows failed")
        out.append((file_, int(year), int(round_), int(rows), failed))
    if len(out) > 1:
        raise SystemExit(f"held.txt holds {len(out)} lines. A refresh holds back one race's "
                         "rows in one file or nothing (AF-90); more is a run that should "
                         "have failed whole.")
    return out


def held_gap(gap_id, held, race_name):
    """The known_gaps tuple - KNOWN_GAPS's shape - for one line of
    held.txt. One function, so build.py writes it and verify.py rebuilds it
    and compares the two whole."""
    file_, year, round_, rows, failed = held
    field, what, verb = HOLDABLE[file_]
    they, them = ("it", "it") if verb == "is" else ("they", "them")
    count = f"{rows} row" + ("" if rows == 1 else "s")
    key = f"held-{year}-{round_}-" + file_[:-len(".txt")].replace("_", "-")
    return (
        gap_id, key, field, f"the {what} of the {year} {race_name}", "open",
        f"The {what} of the {year} {race_name} {verb} held back. F1DB has published "
        f"{them}, but {they} failed a check this database makes, so {they} {verb} left "
        "out rather than published unchecked. Everything else about the race is "
        f"published as normal, and {they} {verb} added once {they} pass"
        + ("es." if verb == "is" else "."),
        f"Held by refresh.yml (tools/refresh_hold.py, AF-90): leaving out the {count} "
        f"F1DB had just added to harvest/{file_} for {year} round {round_}, and only "
        f"those, let the rest of the refresh pass every check. What they failed: {failed}",
        "Goes when a refresh finds these rows pass - F1DB corrects them, or the check "
        "is corrected - and publishes them. A hold is the one kind of known_gaps row "
        "that is removed rather than closed: it records rows that are on their way, "
        "not a fact nobody holds, and refresh.yml keeps its failure alarm open "
        "until the rows land.")


def load_circuit_outlines():
    """F1DB's drawing of every circuit layout: one SVG path per layout id.

    A drawing, not a measurement - no scale, no position, no direction - and
    a different fact from the OpenStreetMap trace load_circuit_geometry()
    returns. CC BY 4.0, so unlike the trace it may live in f1.db. The circuit
    id on each row is F1DB's, which differs from this register's for ten
    venues; build.py derives the register's from the races that ran the
    layout and never reads it from here.
    """
    return _read_named(OUTLINES_FILE, "tools/f1db_fetch.py")


def load_race_layouts():
    """The F1DB layout id each race ran, keyed by year and round."""
    return _read_named(RACE_LAYOUTS_FILE, "tools/f1db_fetch.py")


def load_circuit_geometry():
    """Circuit centrelines from OpenStreetMap, already length-checked.

    The check is re-run in build.py against the length this database holds,
    because a harvest file is an input like any other and the constraint
    belongs where the row is admitted, not only where it was written.
    """
    return _read_named(GEOMETRY_FILE, "tools/osm_geometry.py")


# ---------------------------------------------------------------------
# Race-day weather (AF-136). Two harvests by tools/race_weather.py, one per
# source, each for what it is good at (the maintainer's ruling, 2026-10-24):
# a race article's infobox reports the weather, and decides wet or dry; ERA5's
# reanalysis, through Open-Meteo, models the day's air temperature, rain and
# wind at the circuit. build.py loads the first into race_weather_reported
# and the second into race_weather_modelled, and files a discrepancy where
# the two cannot both be true.
WEATHER_REPORTED_FILE = os.path.join(HERE, "..", "harvest", "race_weather_reported.txt")
WEATHER_REPORTED_LOG = os.path.join(HERE, "..", "harvest", "race_weather_reported.log")
WEATHER_MODELLED_FILE = os.path.join(HERE, "..", "harvest", "race_weather_modelled.txt")
WEATHER_MODELLED_LOG = os.path.join(HERE, "..", "harvest", "race_weather_modelled.log")

# The request, one place, so the URL a row cites is the one that was asked.
# era5_seamless is ERA5-Land where it covers the point and ERA5 elsewhere;
# one model for every race, so 1950 and 2026 are read alike.
WEATHER_MODEL = "era5_seamless"
WEATHER_MODEL_DAILY = ("temperature_2m_max", "precipitation_sum",
                       "precipitation_hours", "wind_speed_10m_max")
WEATHER_MODEL_API = "https://archive-api.open-meteo.com/v1/archive"
# Open-Meteo asks for a link to it beside wherever its data is shown. A
# discrepancy's assessment is shown wherever the row is - a race page's
# disagreement box, /data/quality, the API - so the credit is in its text,
# as every assessment's source is.
WEATHER_CREDIT_URL = "https://open-meteo.com/"
# The figures are ERA5's, and the Licence to use Copernicus Products asks for
# its own credit for modified information, carried with the dataset where
# ATTRIBUTION.md says, not beside every figure (AF-187). Its
# year is the harvest's, read off the date the file's first line gives, not
# typed: a later harvest moves it (AF-149, ruled on #1200). build.py stores
# it as meta.copernicus_credit, which the race page and the facts artefact
# read, and tools/readme_figures.py writes its year into the documents.
COPERNICUS_CREDIT = ("Contains modified Copernicus Climate Change Service information {year}. "
                     "Neither the European Commission nor ECMWF is responsible for any use "
                     "that may be made of the Copernicus information or data it contains.")
WEATHER_MODELLED_ON = re.compile(
    r"# Generated by tools/race_weather\.py modelled on (\d{4})-\d{2}-\d{2}\. ")


def weather_model_source(lat, lon, day):
    """What a race_weather_modelled row cites: the point, the local day and
    the model it was asked for. The request adds the four daily figures,
    which are the row's columns; cited without them, the URL stays short
    enough to read as an address rather than prose (the facts artefact's
    screen, verify.py)."""
    return WEATHER_MODEL_API + "?" + "&".join([
        f"latitude={lat}", f"longitude={lon}",
        f"start_date={day}", f"end_date={day}",
        f"models={WEATHER_MODEL}", "timezone=auto",
    ])


def weather_model_url(lat, lon, day):
    """The Open-Meteo request for one point and one local day."""
    return (weather_model_source(lat, lon, day)
            + "&daily=" + ",".join(WEATHER_MODEL_DAILY))


def weather_day(date_iso, circuit_id, after_midnight, date_to=None):
    """The race's local day, which is the day the model is asked for.
    date_iso is F1DB's, the UTC day; at a circuit in `after_midnight` -
    data/current.py RACE_DAY_AFTER_WEEKEND, whose race starts after midnight
    UTC - the local day is the one before. Only where date_iso is that UTC
    day, though: a round dated off formula1.com's calendar carries the
    weekend's last local day as date_iso, the same day as its date_to, and
    that is already the local day (Las Vegas 2027 until F1DB re-dates it)."""
    if circuit_id in after_midnight and (date_to is None or date_iso > date_to):
        return (datetime.date.fromisoformat(date_iso)
                - datetime.timedelta(days=1)).isoformat()
    return date_iso


# WET OR DRY, FROM THE WORDS. A race is 'wet' where its article's infobox
# mentions rain, showers, drizzle, a damp, wet, drying or humid track or a
# thunderstorm at all - "Wet at start, dry later" and "Dry, rain later" are
# both wet races, because rain fell on them - and 'dry' where it mentions none
# of those and
# does describe the conditions: sunny, dry, cloudy, hot. A phrase that only
# gives figures - "Temperatures up to 75.9 °F; wind speeds up to 11.39 mph" -
# says neither, and the reading is NULL. The phrase itself is stored beside
# the reading, so the page can show what the article said and not only the
# word this rule made of it.
# "Drying" says the track was wet ("Cloudy, drying"), and a "humid track" is a
# damp one ("Partly cloudy with humid track", 2025 Belgium, whose start was
# delayed by rain).
WEATHER_WET = re.compile(
    r"\b(rain\w*|wet\w*|showers?|drizzl\w*|damp\w*|thunderstorms?|monsoon|"
    r"drying|humid\s+track)\b", re.I)
WEATHER_STATED = re.compile(
    r"\b(dry|sunny|sunshine|clear|fine|cloud\w*|overcast|hot|warm|mild|cool|"
    r"cold|chilly|fresh|hazy|humid|dull|grey|gray|windy|bright|fair|misty|"
    r"foggy)\b", re.I)

# The phrases the rule above reads wrongly, each with what it does say. Keyed
# by race, and holding the phrase, so a declaration whose article has since
# been edited stops the build rather than overruling words it never read.
#   (year, round): (phrase, reading or None, why)
WEATHER_READINGS = {
    (2002, 4): ("Scattered thunderstorms, but remaining dry. Air Temp: 18°C", "dry",
                "the thunderstorms were in the area; the race stayed dry"),
    (2003, 6): ("Mostly cloudy with isolated showers in the area", None,
                "showers in the area, and nothing said of the track"),
    (2005, 12): ("Cloudy with drizzle, but staying dry during the race. Air temp: 24°C", "dry",
                 "the drizzle was not during the race"),
    (2012, 6): ("Fine and Dry, showers threatening at end", "dry",
                "the showers threatened; the phrase does not say they came"),
    (1998, 3): ("Cloudy with variable levels of dryness; temperatures reaching up to 19 °C",
                None, "variable dryness says the track was not dry throughout, "
                "and not that rain fell"),
}


def weather_rule(phrase):
    """'wet', 'dry' or None for a phrase by the rule alone, before any
    declaration."""
    if WEATHER_WET.search(phrase):
        return "wet"
    if WEATHER_STATED.search(phrase):
        return "dry"
    return None


def weather_reading(year, rnd, phrase):
    """'wet', 'dry' or None for one race's reported phrase, by the rule above
    and its declared exceptions."""
    declared = WEATHER_READINGS.get((year, rnd))
    if declared is not None and declared[0] == phrase:
        return declared[1]
    return weather_rule(phrase)


# WHICH ARTICLE IS THE RACE'S. The harvest asks for "<year> <name the race
# ran under>" and follows Wikipedia's redirects, so a row's article is that
# title up to accents and hyphens ("2021 São Paulo Grand Prix" for "Sao Paulo
# Grand Prix", "Emilia-Romagna" for "Emilia Romagna"), or a redirect declared
# here by race. The build holds every row to it, so a harvest read before a
# round was renumbered cannot hand one race's weather to another.
#   (year, round): the article the race's title redirects to
WEATHER_ARTICLES = {
    (2020, 5): "70th Anniversary Grand Prix",
    (2026, 16): "2026 Bahrain Grand Prix in Malaysia",
}


def _title_key(title):
    plain = unicodedata.normalize("NFKD", title)
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    return " ".join(plain.replace("-", " ").replace("_", " ").casefold().split())


def weather_article_is_the_races(year, rnd, name_used, article):
    """Whether `article` is the race's own: its title, or its declared
    redirect."""
    if (year, rnd) in WEATHER_ARTICLES:
        return article == WEATHER_ARTICLES[(year, rnd)]
    return _title_key(article) == _title_key(f"{year} {name_used}")


# WHEN THE TWO DISAGREE. A model's day and an article's race can both be
# true where they look different: rain at dawn and a dry race in the
# afternoon. A discrepancy is filed only where they cannot be:
#   - the article reports a wet race and the model has no rain at all that
#     day at the circuit, 0.0 mm; and
#   - the article reports a dry race and the model has a heavy-precipitation
#     day there, 10 mm or more - the ETCCDI's R10mm, the climate-index
#     threshold for one - which is more rain than a dry race-day afternoon
#     leaves room for, though a daily total cannot say when it fell.
WEATHER_HEAVY_MM = 10.0


def load_weather_reported():
    """year, round, article, revision, reported - one row per race whose
    article's infobox states the weather."""
    return _read_named(WEATHER_REPORTED_FILE, "tools/race_weather.py reported")


def load_weather_modelled():
    """year, round, day, f1db_circuit, latitude, longitude, timezone,
    air_max_c, rain_mm, rain_hours, wind_max_kmh - one row per race ERA5
    covers."""
    return _read_named(WEATHER_MODELLED_FILE, "tools/race_weather.py modelled")


def copernicus_credit(path=WEATHER_MODELLED_FILE):
    """The Copernicus credit, its year the one the harvest file was written
    in; None where the harvest has not been run. A file whose first line
    gives no date is refused rather than credited with a year nobody read."""
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        first = f.readline()
    m = WEATHER_MODELLED_ON.match(first)
    if m is None:
        raise SystemExit(f"{os.path.basename(path)}: its first line gives no harvest "
                         f"date, which the Copernicus credit's year is read from: "
                         f"{first.strip()!r}")
    return COPERNICUS_CREDIT.format(year=m.group(1))
