# -*- coding: utf-8 -*-
"""
Every circuit to have hosted a Formula One World Championship Grand Prix.

Tuple order:
 id, name, official_name, locality, country, type, first_gp, last_gp,
 length_km, turns, direction, characteristics, notes, confidence

Lengths are the most recent configuration used for a championship race.
Where a circuit was substantially rebuilt, the earlier layouts are in
LAYOUTS.
"""

# What each value of `type` below means, as this register uses it (DA-41). The
# table's key is the vocabulary: a circuit given any other type fails the
# build. 'road' is F1DB's class, and tools/facts_artefact.py, which rebuilds
# the circuits from F1DB, is what uses it; that f1.db and the artefact differ
# there was accepted on CR-130 (#1437).
CIRCUIT_TYPES = [
    ("permanent", "A fixed circuit rather than one laid out for the meeting. This register also gives it to older courses over public roads, such as Reims and Pescara, to the airfield courses at Zeltweg and Sebring, and to Monsanto, in parkland above Lisbon. F1DB classes those as road circuits, and Monsanto as a street circuit."),
    ("street", "A course on a city's streets, or one laid out for the race on ground not kept for racing, such as the hotel car park at Caesars Palace."),
    ("hybrid", "Between the two: part of the lap is permanent track and part is street or park road, as at Madrid's IFEMA circuit and at Yeongam, or the course is laid out through a park, as at Albert Park and Sochi."),
    ("oval", "An oval speedway. Indianapolis has it for the 2.5-mile oval the championship used from 1950 to 1960, although the United States Grands Prix of 2000 to 2007 ran on its infield road course."),
    ("road", "F1DB's class, which its data names and does not define. It takes in courses over public roads, such as Reims, and also the airfield at Zeltweg. No circuit in this register has it: those F1DB puts here are called permanent, or hybrid."),
]

# The circuits those definitions name: type -> {circuit id: the words}.
# verify.py holds each name to its definition and each circuit to its type.
CIRCUIT_TYPES_NAME = {
    "permanent": {"reims": "Reims", "pescara": "Pescara", "zeltweg": "Zeltweg",
                  "sebring": "Sebring", "monsanto": "Monsanto"},
    "street":    {"caesars-palace": "Caesars Palace"},
    "hybrid":    {"madring": "Madrid's IFEMA circuit", "yeongam": "Yeongam",
                  "albert-park": "Albert Park", "sochi": "Sochi"},
    "oval":      {"indianapolis": "Indianapolis"},
}

CIRCUITS = [
    # -------------------------------------------------- on the 2026 calendar
    ("albert-park", "Albert Park", "Albert Park Grand Prix Circuit", "Melbourne", "Australia", "hybrid",
     1996, None, 5.278, 14, "clockwise",
     "Parkland roads around a lake; smooth, low-grip early in the weekend, fast flowing middle sector",
     "Australia's championship rounds ran at Adelaide 1985-1995 before moving to Melbourne. Reprofiled in 2021: the chicane at Turns 9-10 removed and several corners widened, cutting lap times by around five seconds.", "high"),
    ("shanghai", "Shanghai International Circuit", "Shanghai International Circuit", "Shanghai", "China", "permanent",
     2004, None, 5.451, 16, "clockwise",
     "Tightening 270-degree opening complex, then the longest back straight of the season into a heavy braking zone",
     "Designed by Hermann Tilke on marshland, requiring tens of thousands of concrete piles. The layout traces the Chinese character 'shang'. Absent from the calendar 2020-2023.", "high"),
    ("suzuka", "Suzuka Circuit", "Suzuka International Racing Course", "Suzuka", "Japan", "permanent",
     1987, None, 5.807, 18, "clockwise",
     "The only figure-of-eight in the championship; the Esses and 130R reward commitment above all",
     "Built by Honda in 1962 as a test track, designed by Dutchman John Hugenholtz. Has decided more championships than any other venue. Jules Bianchi was fatally injured here in 2014.", "high"),
    ("miami", "Miami International Autodrome", "Miami International Autodrome", "Miami Gardens, Florida", "United States", "street",
     2022, None, 5.412, 19, "clockwise",
     "Temporary roads around the Hard Rock Stadium; two long straights and a slow, bumpy technical section under the freeway",
     "One of three US races on the calendar since 2023 — as many as any country has held in one season.", "high"),
    ("gilles-villeneuve", "Circuit Gilles-Villeneuve", "Circuit Gilles-Villeneuve", "Montreal", "Canada", "hybrid",
     1978, None, 4.361, 14, "clockwise",
     "Semi-permanent island circuit; heavy braking, low grip, and the Wall of Champions at the final chicane",
     "Named after Gilles Villeneuve, who won the inaugural race here in 1978. The Wall of Champions earned its name in 1999 when Hill, Villeneuve Jr and Schumacher all hit it.", "high"),
    ("monaco", "Circuit de Monaco", "Circuit de Monaco", "Monte Carlo", "Monaco", "street",
     1950, None, 3.337, 19, "clockwise",
     "The slowest, narrowest and most unforgiving circuit in the championship; qualifying is decisive",
     "Run since 1929 and part of the championship from its first season, missing only 1951-54 and 2020. Senna won here six times, five of them consecutively. Overtaking is so difficult that a two-stop rule was introduced in 2025 to force strategic variation.", "high"),
    ("catalunya", "Circuit de Barcelona-Catalunya", "Circuit de Barcelona-Catalunya", "Montmelo", "Spain", "permanent",
     1991, None, 4.657, 14, "clockwise",
     "A test-track archetype: fast opening sector rewarding aerodynamic load, slow final sector rewarding traction",
     "The sport's default winter testing venue for two decades, which makes it the circuit teams understand best and the one that most reliably ranks cars by raw performance. The Turn 10 chicane added in 2007 was removed in 2023.", "high"),
    ("red-bull-ring", "Red Bull Ring", "Red Bull Ring", "Spielberg", "Austria", "permanent",
     1970, None, 4.326, 10, "clockwise",
     "Only ten corners and the shortest lap time of the season; steep gradients and three long uphill straights",
     "Originally the 5.9 km Osterreichring (1970-1987), shortened as the A1-Ring (1997-2003), then rebuilt by Red Bull and returned in 2014. Track-limits penalties at Turns 9 and 10 have become a recurring controversy.", "high"),
    ("silverstone", "Silverstone Circuit", "Silverstone Circuit", "Silverstone, Northamptonshire", "United Kingdom", "permanent",
     1950, None, 5.891, 18, "clockwise",
     "High-speed and high-energy: Copse, Maggotts-Becketts-Chapel and Stowe are among the fastest corner sequences in the sport",
     "Hosted the first ever World Championship Grand Prix on 13 May 1950, on a wartime bomber airfield. The British GP alternated with Aintree and Brands Hatch before settling here permanently in 1987.", "verified"),
    ("spa", "Circuit de Spa-Francorchamps", "Circuit de Spa-Francorchamps", "Stavelot", "Belgium", "permanent",
     1950, None, 7.004, 19, "clockwise",
     "The longest lap of the season, 100 m of elevation change, and Eau Rouge-Raidillon taken flat in modern cars",
     "The original 14.1 km road circuit ran until 1970 and was dropped as too dangerous. The shortened layout returned in 1983. Anthoine Hubert was killed here in an F2 race in 2019 at Raidillon, which was subsequently reprofiled with greater run-off.", "high"),
    ("hungaroring", "Hungaroring", "Hungaroring", "Mogyorod", "Hungary", "permanent",
     1986, None, 4.381, 14, "clockwise",
     "Tight, twisty and dusty; often described as Monaco without the walls. Track position is everything",
     "The first Grand Prix held behind the Iron Curtain, and a landmark in the sport's commercial expansion. Has been on every calendar since 1986.", "high"),
    ("zandvoort", "Circuit Zandvoort", "CM.com Circuit Zandvoort", "Zandvoort", "Netherlands", "permanent",
     1952, None, 4.259, 14, "clockwise",
     "Dune circuit with two banked corners — Hugenholtz (18 degrees) and the final Arie Luyendyk bend",
     "Ran 1952-1985, then returned in 2021 on the back of Verstappen's popularity. Banking was added to the final corner to help cars follow through it onto the main straight.", "high"),
    ("monza", "Autodromo Nazionale Monza", "Autodromo Nazionale di Monza", "Monza", "Italy", "permanent",
     1950, None, 5.793, 11, "clockwise",
     "The Temple of Speed: lowest downforce configuration of the year and the highest average speed",
     "Built in 1922, the third purpose-built permanent motor circuit in the world. Has held every Italian GP but one (Imola, 1980). The banked oval was used in combination with the road course in 1955-56 and 1960-61.", "high"),
    ("madring", "Madrid IFEMA", "Circuito del Jarama-IFEMA Madrid (Madring)", "Madrid", "Spain", "hybrid",
     2026, None, 5.414, 22, "clockwise",
     "New for 2026: a mix of public roads and permanent sections around the IFEMA exhibition centre, including a banked turn",
     "Host of the Spanish Grand Prix from 2026, the year Barcelona's race ran as the Barcelona-Catalunya Grand Prix. Contracted to become the sole Spanish round from 2027, when Barcelona's deal ends.", "verified"),
    ("baku", "Baku City Circuit", "Baku City Circuit", "Baku", "Azerbaijan", "street",
     2016, None, 6.003, 20, "anti-clockwise",
     "A 2.2 km flat-out run to Turn 1 combined with a castle section barely eight metres wide",
     "Held as the European GP in 2016 before becoming the Azerbaijan GP. Consistently produces chaotic races because of the combination of high top speed and zero margin for error.", "high"),
    ("sepang", "Sepang International Circuit", "Sepang International Circuit", "Sepang", "Malaysia", "permanent",
     1999, None, 5.543, 15, "clockwise",
     "Two enormously wide straights joined by a hairpin, extreme heat and reliable afternoon thunderstorms",
     "Tilke's first F1 commission and the template for the modern purpose-built venue. Held the Malaysian GP 1999-2017; returns to the calendar in 2026 as the host of the Bahrain Grand Prix while Sakhir is rebuilt.", "medium"),
    ("marina-bay", "Marina Bay Street Circuit", "Marina Bay Street Circuit", "Singapore", "Singapore", "street",
     2008, None, 4.927, 19, "anti-clockwise",
     "The first night race; bumpy, humid, high-downforce and physically the most demanding event of the year",
     "Drivers lose two to three kilograms in a race here. The 2008 inaugural event was later found to have been decided by a deliberately crashed Renault — the 'Crashgate' affair. Shortened and reprofiled in 2023.", "high"),
    ("cota", "Circuit of The Americas", "Circuit of The Americas", "Austin, Texas", "United States", "permanent",
     2012, None, 5.513, 20, "anti-clockwise",
     "A deliberate anthology circuit: a blind uphill Turn 1, a Silverstone-style Esses, and a Hockenheim-style stadium section",
     "The first purpose-built F1 venue in the United States. Notorious for a bumpy surface caused by ground subsidence.", "high"),
    ("rodriguez", "Autodromo Hermanos Rodriguez", "Autodromo Hermanos Rodriguez", "Mexico City", "Mexico", "permanent",
     1963, None, 4.304, 17, "clockwise",
     "2,285 m above sea level — thin air means minimum drag, maximum cooling difficulty and unusual power-unit behaviour",
     "Named for Ricardo and Pedro Rodriguez, both killed racing. Ran 1963-1970 and 1986-1992 before returning in 2015 with the final sector routed through the Foro Sol baseball stadium.", "high"),
    ("interlagos", "Autodromo Jose Carlos Pace (Interlagos)", "Autodromo Jose Carlos Pace", "Sao Paulo", "Brazil", "permanent",
     1973, None, 4.309, 15, "anti-clockwise",
     "Anti-clockwise, undulating and short; the Senna S and the long uphill run to the line make it a strong overtaking circuit",
     "Named after the Brazilian driver Jose Carlos Pace. Shortened from 7.96 km in 1990. Has hosted an unusual number of title deciders, including 2008 and 2021.", "high"),
    ("las-vegas", "Las Vegas Strip Circuit", "Las Vegas Strip Circuit", "Las Vegas, Nevada", "United States", "street",
     2023, None, 6.201, 17, "anti-clockwise",
     "Long, cold, low-grip night race down the Strip with speeds over 340 km/h",
     "The sport's third attempt at Las Vegas, after the Caesars Palace car park races of 1981-82. Promoted directly by Formula 1 itself rather than a local promoter.", "high"),
    ("lusail", "Lusail International Circuit", "Lusail International Circuit", "Lusail", "Qatar", "permanent",
     2021, None, 5.419, 16, "clockwise",
     "A motorcycle circuit adapted for F1: fast, flowing medium-speed corners that load the tyres continuously",
     "The sustained lateral loads caused tyre sidewall failures in 2023, forcing a mandatory stint-length limit.", "high"),
    ("yas-marina", "Yas Marina Circuit", "Yas Marina Circuit", "Abu Dhabi", "United Arab Emirates", "permanent",
     2009, None, 5.281, 16, "anti-clockwise",
     "Day-into-night race; reprofiled in 2021 to remove the slow hairpin section and open up the corners",
     "Has hosted the season finale every year since 2014, and did in its first two. The 2021 finish here — a safety-car restart applied contrary to the regulations — led to the removal of the race director and a restructuring of race control.", "high"),

    # ---------------------------------------- recent but not on the 2026 calendar
    ("bahrain", "Bahrain International Circuit", "Bahrain International Circuit", "Sakhir", "Bahrain", "permanent",
     2004, None, 5.412, 15, "clockwise",
     "Desert circuit with three heavy braking zones; abrasive surface and a large day-to-night temperature swing",
     "The first Grand Prix in the Middle East. Long the venue for pre-season testing. The 2020 Sakhir GP used the short 'outer' loop, producing a lap time of 53 seconds.", "high"),
    ("jeddah", "Jeddah Corniche Circuit", "Jeddah Corniche Circuit", "Jeddah", "Saudi Arabia", "street",
     2021, None, 6.174, 27, "anti-clockwise",
     "The fastest street circuit ever built, averaging over 250 km/h with blind walled kinks",
     "Its sight lines and lack of run-off have drawn sustained criticism from drivers.", "high"),
    ("imola", "Autodromo Enzo e Dino Ferrari", "Autodromo Internazionale Enzo e Dino Ferrari", "Imola", "Italy", "permanent",
     1980, None, 4.909, 19, "anti-clockwise",
     "Old-school, narrow, anti-clockwise and almost impossible to overtake on in modern cars",
     "Hosted the San Marino GP 1981-2006 and the Italian GP in 1980. Ayrton Senna and Roland Ratzenberger were killed here in the weekend of 30 April-1 May 1994; the circuit was heavily modified afterwards, with Tamburello and Villeneuve turned into chicanes. Returned in 2020.", "high"),
    ("paul-ricard", "Circuit Paul Ricard", "Circuit Paul Ricard", "Le Castellet", "France", "permanent",
     1971, 2022, 5.842, 15, "clockwise",
     "The blue-and-red striped Blue Zone run-off, abrasive by design, in place of gravel traps",
     "Hosted the French GP in two spells. The Mistral straight was split by a chicane for the modern configuration.", "medium"),
    ("sochi", "Sochi Autodrom", "Sochi Autodrom", "Sochi", "Russia", "hybrid",
     2014, 2021, 5.848, 18, "clockwise",
     "Laid out through the Winter Olympic park; a long, flat, low-degradation lap dominated by one 90-degree corner",
     "The Russian GP was cancelled in 2022 and the contract terminated following the invasion of Ukraine.", "high"),
    ("istanbul", "Istanbul Park", "Intercity Istanbul Park", "Istanbul", "Turkey", "permanent",
     2005, 2027, 5.338, 14, "anti-clockwise",
     "Turn 8: a quadruple-apex left-hander taken at over 260 km/h, one of the great modern corners",
     "Widely regarded as the best of the Tilke-designed circuits. Held the Turkish GP 2005-2011, returned as a COVID-era replacement in 2020-21, and is round 17 of the 2027 calendar subject to FIA circuit homologation.", "high"),
    ("hockenheim", "Hockenheimring", "Hockenheimring Baden-Wurttemberg", "Hockenheim", "Germany", "permanent",
     1970, 2019, 4.574, 17, "clockwise",
     "Since 2002 a short stadium-based lap; before that, 6.8 km of flat-out running through the forest",
     "Jim Clark was killed here in a Formula 2 race in 1968. The forest section was abandoned in 2002 on cost and safety grounds, to considerable regret.", "high"),
    ("nurburgring-gp", "Nurburgring (GP-Strecke)", "Nurburgring", "Nurburg", "Germany", "permanent",
     1984, 2020, 5.148, 15, "clockwise",
     "A modern circuit built alongside the Nordschleife; technical and often cold and wet",
     "Hosted the European, Luxembourg and German Grands Prix at various times.", "medium"),
    ("portimao", "Autodromo Internacional do Algarve", "Autodromo Internacional do Algarve", "Portimao", "Portugal", "permanent",
     2020, 2027, 4.653, 15, "clockwise",
     "Severe elevation change and several blind crests; a rollercoaster of a lap",
     "Added to the calendar during the COVID-affected seasons; returns in 2027 on a two-year deal, bringing the Portuguese Grand Prix back after six years away.", "high"),
    ("mugello", "Mugello Circuit", "Autodromo Internazionale del Mugello", "Scarperia", "Italy", "permanent",
     2020, 2020, 5.245, 15, "clockwise",
     "Fast, flowing and hilly; among the most highly rated circuits by drivers",
     "Ferrari-owned. Hosted a single Grand Prix, the 2020 Tuscan GP, which marked Ferrari's 1,000th championship start.", "high"),
    ("valencia", "Valencia Street Circuit", "Valencia Street Circuit", "Valencia", "Spain", "street",
     2008, 2012, 5.419, 25, "clockwise",
     "Harbour-side street circuit with a swing bridge; almost no overtaking",
     "Hosted the European GP. Widely considered one of the least successful venues of the modern era.", "medium"),
    ("yeongam", "Korea International Circuit", "Korea International Circuit", "Yeongam", "South Korea", "hybrid",
     2010, 2013, 5.615, 18, "clockwise",
     "A permanent opening section and a street-style second half through a marina development that was never built",
     "Completed so late that FIA homologation arrived days before the first race.", "medium"),
    ("buddh", "Buddh International Circuit", "Buddh International Circuit", "Greater Noida", "India", "permanent",
     2011, 2013, 5.125, 16, "clockwise",
     "Fast and undulating, with a double-apex Turn 10-11 taken at high speed",
     "Dropped after three races over a tax dispute with Indian authorities.", "medium"),
    ("magny-cours", "Circuit de Nevers Magny-Cours", "Circuit de Nevers Magny-Cours", "Magny-Cours", "France", "permanent",
     1991, 2008, 4.411, 17, "clockwise",
     "Famously smooth surface; the Adelaide hairpin was the main overtaking point",
     "Hosted the French GP after Paul Ricard, in a location chosen for regional development rather than accessibility.", "medium"),
    ("jerez", "Circuito de Jerez", "Circuito de Jerez-Angel Nieto", "Jerez de la Frontera", "Spain", "permanent",
     1986, 1997, 4.428, 15, "clockwise",
     "Technical and hard on the front tyres",
     "Site of one of the closest finishes in F1 history — 0.014 s between Mansell and Senna in 1986 — and of Schumacher's 1997 collision with Villeneuve.", "high"),
    ("estoril", "Autodromo do Estoril", "Autodromo Fernanda Pires da Silva", "Estoril", "Portugal", "permanent",
     1984, 1996, 4.360, 13, "clockwise",
     "A long, banked final corner onto an extended main straight",
     "Senna's first Grand Prix win came here in the rain in 1985, in a Lotus.", "high"),
    ("adelaide", "Adelaide Street Circuit", "Adelaide Street Circuit", "Adelaide", "Australia", "street",
     1985, 1995, 3.780, 16, "clockwise",
     "Fast street circuit with a long straight along Dequetteville Terrace",
     "Hosted the season finale for eleven years, deciding the 1986, 1990 and 1994 championships.", "high"),
    ("kyalami", "Kyalami", "Kyalami Grand Prix Circuit", "Midrand", "South Africa", "permanent",
     1967, 1993, 4.261, 13, "clockwise",
     "High altitude and a long uphill main straight",
     "Hosted the South African GP in two configurations. Not used since 1993; periodically discussed as a candidate for a return.", "medium"),
    ("aida", "TI Circuit Aida", "Okayama International Circuit", "Aida", "Japan", "permanent",
     1994, 1995, 3.703, 13, "clockwise",
     "Short, narrow and tight",
     "Hosted the Pacific Grand Prix in 1994 and 1995 so Japan could stage two races.", "medium"),
    ("donington", "Donington Park", "Donington Park", "Castle Donington", "United Kingdom", "permanent",
     1993, 1993, 4.020, 12, "clockwise",
     "Undulating parkland circuit with the fast Craner Curves",
     "Hosted one Grand Prix, the 1993 European GP, in which Senna passed four cars on the opening lap in the wet — one of the most celebrated laps in the sport.", "high"),
    ("brands-hatch", "Brands Hatch", "Brands Hatch Circuit", "West Kingsdown, Kent", "United Kingdom", "permanent",
     1964, 1986, 4.207, 9, "clockwise",
     "Natural amphitheatre; Paddock Hill Bend drops sharply away on the exit",
     "Alternated the British GP with Silverstone from 1964 to 1986 and also held the European and Race of Champions events.", "high"),
    ("long-beach", "Long Beach", "Long Beach Street Circuit", "Long Beach, California", "United States", "street",
     1976, 1983, 3.275, 18, "clockwise",
     "Harbour-side street circuit with a long Shoreline Drive straight",
     "The 'Monaco of America'; switched to IndyCar after 1983 and still runs today.", "medium"),
    ("watkins-glen", "Watkins Glen", "Watkins Glen International", "Watkins Glen, New York", "United States", "permanent",
     1961, 1980, 5.435, 11, "clockwise",
     "Fast, sweeping and hilly, with a notoriously rough surface in later years",
     "Hosted the United States GP for twenty consecutive years. Dropped after 1980 on safety and financial grounds.", "high"),
    ("detroit", "Detroit Street Circuit", "Detroit Street Circuit", "Detroit, Michigan", "United States", "street",
     1982, 1988, 4.023, 22, "clockwise",
     "Bumpy concrete-walled streets around the Renaissance Center",
     "One of four US venues used in the 1980s alongside Long Beach, Las Vegas and Dallas.", "medium"),
    ("dallas", "Fair Park", "Fair Park Circuit", "Dallas, Texas", "United States", "street",
     1984, 1984, 3.901, 23, "clockwise",
     "Temporary circuit whose surface broke up in 40 C heat during the race",
     "A single Grand Prix in 1984; Mansell collapsed pushing his car to the line.", "high"),
    ("caesars-palace", "Caesars Palace", "Caesars Palace Grand Prix Circuit", "Las Vegas, Nevada", "United States", "street",
     1981, 1982, 3.650, 14, "anti-clockwise",
     "A flat, featureless layout in a hotel car park",
     "Decided the 1981 and 1982 championships despite being widely disliked.", "medium"),
    ("phoenix", "Phoenix Street Circuit", "Phoenix Street Circuit", "Phoenix, Arizona", "United States", "street",
     1989, 1991, 3.721, 15, "clockwise",
     "Downtown grid streets in extreme heat",
     "Attendance in 1991 was reportedly beaten by a local ostrich race, and the US GP then disappeared from the calendar for nine years.", "medium"),
    ("indianapolis", "Indianapolis Motor Speedway", "Indianapolis Motor Speedway", "Speedway, Indiana", "United States", "oval",
     1950, 2007, 4.192, 13, "clockwise",
     "The championship used the 2.5-mile oval 1950-60 and an infield road course running the opposite way round 2000-2007",
     "The Indianapolis 500 counted towards the World Championship from 1950 to 1960 although F1 regulars almost never entered. The 2005 US GP was contested by six cars after Michelin declared its tyres unsafe for the banking — a reputational disaster for the sport in America.", "high"),
    ("mosport", "Mosport Park", "Canadian Tire Motorsport Park", "Bowmanville, Ontario", "Canada", "permanent",
     1967, 1977, 3.957, 10, "clockwise",
     "Fast, hilly and increasingly considered unsafe by the mid-1970s",
     "Alternated the Canadian GP with Mont-Tremblant.", "medium"),
    ("mont-tremblant", "Circuit Mont-Tremblant", "Circuit Mont-Tremblant", "Mont-Tremblant, Quebec", "Canada", "permanent",
     1968, 1970, 4.265, 15, "clockwise",
     "Extremely undulating; drivers complained of bruising from the bumps",
     "Hosted two Grands Prix before being dropped on safety grounds.", "medium"),
    ("anderstorp", "Scandinavian Raceway", "Scandinavian Raceway", "Anderstorp", "Sweden", "permanent",
     1973, 1978, 4.031, 8, "clockwise",
     "Built on a marsh with an airstrip forming the main straight",
     "The Swedish GP existed because of Ronnie Peterson and Gunnar Nilsson; it ended when both were gone.", "medium"),
    ("dijon", "Dijon-Prenois", "Circuit Dijon-Prenois", "Dijon", "France", "permanent",
     1974, 1984, 3.801, 12, "clockwise",
     "Short and hilly, with a lap so brief that the field spread quickly",
     "Site of the 1979 Villeneuve-Arnoux duel over the final two laps.", "high"),
    ("zolder", "Circuit Zolder", "Circuit Zolder", "Heusden-Zolder", "Belgium", "permanent",
     1973, 1984, 4.262, 15, "clockwise",
     "A stand-in for Spa during the years the old circuit was considered too dangerous",
     "Gilles Villeneuve was killed here in qualifying on 8 May 1982.", "high"),
    ("nivelles", "Nivelles-Baulers", "Circuit de Nivelles-Baulers", "Nivelles", "Belgium", "permanent",
     1972, 1974, 3.724, 7, "clockwise",
     "Flat and featureless, with vast run-off",
     "One of the alternatives used while Spa was off the calendar.", "medium"),
    ("jarama", "Circuito del Jarama", "Circuito Permanente del Jarama", "Madrid", "Spain", "permanent",
     1968, 1981, 3.314, 14, "clockwise",
     "Narrow and twisty; the 1981 race finished with five cars covered by 1.24 seconds",
     "Designed by John Hugenholtz.", "high"),
    ("montjuic", "Montjuic", "Circuit de Montjuic", "Barcelona", "Spain", "street",
     1969, 1975, 3.791, 12, "clockwise",
     "Fast, dangerous parkland street circuit on a hill above Barcelona",
     "The 1975 race was stopped after 29 laps when Rolf Stommelen's car went over a barrier and killed four bystanders. Lella Lombardi's half-point for sixth remains the only World Championship score by a woman.", "high"),
    ("zeltweg", "Zeltweg Airfield", "Zeltweg Airfield Circuit", "Zeltweg", "Austria", "permanent",
     1964, 1964, 3.186, 4, "clockwise",
     "A bumpy square laid out on concrete airfield runways",
     "One Grand Prix, in 1964; the surface destroyed suspensions and the race moved to the Osterreichring.", "medium"),
    ("nordschleife", "Nurburgring Nordschleife", "Nurburgring Nordschleife", "Nurburg", "Germany", "permanent",
     1951, 1976, 22.835, 160, "clockwise",
     "The Green Hell: 22.8 km, 160 corners and 300 m of elevation change",
     "Stewart's 1968 win in fog and rain by four minutes, and Fangio's 1957 charge, are among the sport's defining drives. Dropped after Lauda's near-fatal crash in 1976 — the circuit was impossible to marshal or make safe.", "high"),
    ("avus", "AVUS", "Automobil-Verkehrs- und Ubungsstrasse", "Berlin", "Germany", "permanent",
     1959, 1959, 8.300, 4, "clockwise",
     "Two long parallel straights joined by a 43-degree banked brick wall turn",
     "One Grand Prix, in 1959, run in two heats. Jean Behra was killed in a supporting sports-car race.", "high"),
    ("reims", "Reims-Gueux", "Circuit de Reims-Gueux", "Gueux", "France", "permanent",
     1950, 1966, 8.302, 7, "clockwise",
     "Public-road triangle where slipstreaming decided races",
     "The 1961 French GP finish was decided by 0.1 s after a race-long slipstreaming battle.", "medium"),
    ("rouen", "Rouen-les-Essarts", "Rouen-les-Essarts", "Rouen", "France", "permanent",
     1952, 1968, 6.542, 12, "clockwise",
     "Downhill cobbled hairpin section through a forest",
     "Jo Schlesser was killed here in 1968 in the magnesium-bodied Honda RA302.", "medium"),
    ("charade", "Charade", "Circuit de Charade", "Clermont-Ferrand", "France", "permanent",
     1965, 1972, 8.055, 48, "clockwise",
     "Laid out around an extinct volcano; nicknamed the French Nurburgring",
     "Dropped after loose volcanic stone caused injuries, including the eye injury that ended Helmut Marko's career in 1972.", "high"),
    ("le-mans-bugatti", "Bugatti Circuit", "Circuit Bugatti", "Le Mans", "France", "permanent",
     1967, 1967, 4.422, 8, "clockwise",
     "The short permanent circuit at Le Mans, using the pit straight of the 24-hour course",
     "One Grand Prix, in 1967, poorly attended and never repeated.", "medium"),
    ("aintree", "Aintree", "Aintree Motor Racing Circuit", "Liverpool", "United Kingdom", "permanent",
     1955, 1962, 4.828, 8, "clockwise",
     "Flat circuit laid out around the Grand National horse-racing course",
     "Stirling Moss's 1955 win here was the first by a British driver in a British Grand Prix.", "high"),
    ("bremgarten", "Bremgarten", "Circuit Bremgarten", "Bern", "Switzerland", "permanent",
     1950, 1954, 7.280, 13, "clockwise",
     "Fast, tree-lined roads through a forest with constantly changing light and no straights of note",
     "Switzerland banned circuit racing after the 1955 Le Mans disaster; the ban was only partially lifted in 2022 and no championship race has been held there since 1954.", "high"),
    ("pedralbes", "Pedralbes", "Circuit de Pedralbes", "Barcelona", "Spain", "street",
     1951, 1954, 6.333, 6, "clockwise",
     "Wide boulevards in the Barcelona suburbs",
     "Abandoned after the 1955 Le Mans disaster prompted a reassessment of street racing.", "medium"),
    ("pescara", "Pescara", "Circuito di Pescara", "Pescara", "Italy", "permanent",
     1957, 1957, 25.801, 24, "clockwise",
     "The longest circuit ever to hold a World Championship Grand Prix",
     "A single race in 1957, added late in the year when financial difficulties cancelled other rounds.", "high"),
    ("ain-diab", "Ain-Diab", "Circuit Ain-Diab", "Casablanca", "Morocco", "permanent",
     1958, 1958, 7.603, 18, "clockwise",
     "Coastal public roads",
     "Hosted the 1958 title decider. Stuart Lewis-Evans suffered fatal burns in the race, prompting Vanwall's withdrawal from the sport.", "high"),
    ("porto", "Boavista", "Circuito da Boavista", "Porto", "Portugal", "street",
     1958, 1960, 7.406, 19, "clockwise",
     "Cobbled city streets with tram lines",
     "Alternated the Portuguese GP with Monsanto.", "medium"),
    ("monsanto", "Monsanto Park", "Monsanto Park Circuit", "Lisbon", "Portugal", "permanent",
     1959, 1959, 5.440, 10, "clockwise",
     "Parkland circuit above Lisbon",
     "One Grand Prix, in 1959.", "medium"),
    ("sebring", "Sebring", "Sebring International Raceway", "Sebring, Florida", "United States", "permanent",
     1959, 1959, 8.356, 17, "clockwise",
     "Former airfield, notoriously bumpy where concrete meets tarmac",
     "Hosted the first United States Grand Prix in 1959, where Bruce McLaren became the youngest Grand Prix winner to that date.", "high"),
    ("riverside", "Riverside", "Riverside International Raceway", "Riverside, California", "United States", "permanent",
     1960, 1960, 5.230, 9, "clockwise",
     "Fast desert road course with a long back straight",
     "One Grand Prix, in 1960, won by Stirling Moss.", "medium"),
    ("buenos-aires", "Autodromo Oscar Galvez", "Autodromo Oscar Alfredo Galvez", "Buenos Aires", "Argentina", "permanent",
     1953, 1998, 4.259, 19, "clockwise",
     "A municipal autodrome with several selectable configurations",
     "Hosted the Argentine GP in three spells; the 1953 race saw spectators killed when a car left the road into an unprotected crowd.", "medium"),
    ("east-london", "Prince George Circuit", "Prince George Circuit", "East London", "South Africa", "permanent",
     1962, 1965, 3.920, 9, "clockwise",
     "Coastal road circuit",
     "Hosted the South African GP before Kyalami took over.", "medium"),
    ("fuji", "Fuji Speedway", "Fuji Speedway", "Oyama", "Japan", "permanent",
     1976, 2008, 4.563, 16, "clockwise",
     "One of the longest straights in the sport, running downhill from the base of Mount Fuji",
     "Hosted Japan's first two Grands Prix in 1976-77, including the 1976 title decider in torrential rain, then returned in 2007-08.", "high"),
    ("nurburgring-sudschleife", "Nurburgring Sudschleife", "Nurburgring Sudschleife", "Nurburg", "Germany", "permanent",
     None, None, 7.747, 27, "clockwise",
     "The southern loop of the Nurburgring complex",
     "Never used for a World Championship round. Held in the register because the 1960 German Grand Prix ran here: that race was run to Formula Two regulations after safety concerns at AVUS and did not count towards the championship, so it is absent from the race table.", "high"),
    ("jacarepagua", "Jacarepagua", "Autodromo Internacional Nelson Piquet", "Rio de Janeiro", "Brazil", "permanent",
     1978, 1989, 5.031, 11, "anti-clockwise",
     "Hot, nearly level and hard on tyres. The pits stood on the shorter of its two main straights, and the stands along the other looked out over the whole circuit.",
     "Opened in 1978 and originally called the Autodromo Internacional do Rio de Janeiro; renamed for Nelson Piquet in 1988 after his third title. Hosted the Brazilian Grand Prix in 1978 and from 1981 to 1989, after which the race returned permanently to Interlagos. Demolished in 2012 for the 2016 Olympic park.", "high"),
]

# ---------------------------------------------------------------------
# The page each row of CIRCUITS cites (CR-111, #1184). Decided 2026-11-16:
# formula1.com for the circuits it describes, and each circuit's Wikipedia
# article for the rest, every value read again against the page it will cite.
# Read on 2026-11-22.
#
# formula1.com describes a circuit on its page for a race weekend there, and
# the row cites the page of the latest season whose calendar held the
# circuit when read (2026's for Las Vegas, Lusail and Yas Marina, whose 2026
# races had not yet been run). Each gave the circuit's length, which the
# row holds, and the year of its first Grand Prix, which verify.py holds to
# the race records whatever a page says.
#
# Its pages for 2013 and earlier seasons gave no circuit facts, so every
# circuit last raced by then cites a dated revision of the article the List
# of Formula One circuits links for it (circuits.article), whose infobox
# gives the length and turns of each layout. The row's are those of the
# layout ARTICLE_LAYOUTS names: the last one a championship race ran on. The
# Sudschleife, which held no championship race and which the list does not
# link, cites the Nurburgring's article, which describes it.
#
# Neither page gives every column. Decided 2026-11-30 on CR-130 (#1437):
# what the cited page does not give - the turns on a row citing
# formula1.com, the turns NOT_ON_PAGE names, and the direction, circuit type
# and official name on every row - keeps the value the register held before
# it was read, declared here and in known_gaps, neither set NULL nor cited to
# another page. A row citing an article is share-alike, so the facts
# artefact rebuilds it from F1DB (tools/facts_artefact.py, RESOURCED).
#
# circuit_id -> the page
F1_RACE = "https://www.formula1.com/en/racing/{}"
WP_REVISION = "https://en.wikipedia.org/w/index.php?title={}&oldid={}"
CIRCUIT_SOURCES = {
    "albert-park": F1_RACE.format("2026/australia"),
    "shanghai": F1_RACE.format("2026/china"),
    "suzuka": F1_RACE.format("2026/japan"),
    "miami": F1_RACE.format("2026/miami"),
    "gilles-villeneuve": F1_RACE.format("2026/canada"),
    "monaco": F1_RACE.format("2026/monaco"),
    "catalunya": F1_RACE.format("2026/barcelona-catalunya"),
    "red-bull-ring": F1_RACE.format("2026/austria"),
    "silverstone": F1_RACE.format("2026/great-britain"),
    "spa": F1_RACE.format("2026/belgium"),
    "hungaroring": F1_RACE.format("2026/hungary"),
    "zandvoort": F1_RACE.format("2026/netherlands"),
    "monza": F1_RACE.format("2026/italy"),
    "madring": F1_RACE.format("2026/spain"),
    "baku": F1_RACE.format("2026/azerbaijan"),
    "sepang": F1_RACE.format("2026/bahrain"),
    "marina-bay": F1_RACE.format("2026/singapore"),
    "cota": F1_RACE.format("2026/united-states"),
    "rodriguez": F1_RACE.format("2026/mexico"),
    "interlagos": F1_RACE.format("2026/brazil"),
    "las-vegas": F1_RACE.format("2026/las-vegas"),
    "lusail": F1_RACE.format("2026/qatar"),
    "yas-marina": F1_RACE.format("2026/united-arab-emirates"),
    "bahrain": F1_RACE.format("2025/bahrain"),
    "jeddah": F1_RACE.format("2025/saudi-arabia"),
    "imola": F1_RACE.format("2025/emiliaromagna"),
    "paul-ricard": F1_RACE.format("2022/france"),
    "sochi": F1_RACE.format("2021/russia"),
    "istanbul": F1_RACE.format("2021/turkey"),
    "hockenheim": F1_RACE.format("2019/germany"),
    # The page gives 1951 as the first Grand Prix: the Nordschleife's, which
    # is a circuit of its own here. first_gp stays 1984, the race records'.
    "nurburgring-gp": F1_RACE.format("2020/germany"),
    "portimao": F1_RACE.format("2021/portugal"),
    "mugello": F1_RACE.format("2020/tuscany"),
    "valencia": WP_REVISION.format("Valencia_Street_Circuit", 1386474152),
    "yeongam": WP_REVISION.format("Korea_International_Circuit", 1386978155),
    "buddh": WP_REVISION.format("Buddh_International_Circuit", 1384150139),
    "magny-cours": WP_REVISION.format("Circuit_de_Nevers_Magny-Cours", 1377871819),
    "jerez": WP_REVISION.format("Circuito_de_Jerez", 1383734809),
    "estoril": WP_REVISION.format("Circuito_do_Estoril", 1383952048),
    "adelaide": WP_REVISION.format("Adelaide_Street_Circuit", 1383728865),
    "kyalami": WP_REVISION.format("Kyalami", 1386072378),
    "aida": WP_REVISION.format("Okayama_International_Circuit", 1379915344),
    "donington": WP_REVISION.format("Donington_Park", 1382192680),
    "brands-hatch": WP_REVISION.format("Brands_Hatch", 1383952259),
    "long-beach": WP_REVISION.format("Long_Beach_Street_Circuit", 1381878448),
    "watkins-glen": WP_REVISION.format("Watkins_Glen_International", 1386088863),
    "detroit": WP_REVISION.format("Detroit_Street_Circuit", 1386945598),
    "dallas": WP_REVISION.format("Fair_Park", 1377668806),
    "caesars-palace": WP_REVISION.format("Caesars_Palace_Grand_Prix", 1378455763),
    "phoenix": WP_REVISION.format("Phoenix_Street_Circuit", 1363563280),
    "indianapolis": WP_REVISION.format("Indianapolis_Motor_Speedway", 1386527226),
    "mosport": WP_REVISION.format("Canadian_Tire_Motorsport_Park", 1386568368),
    "mont-tremblant": WP_REVISION.format("Circuit_Mont-Tremblant", 1363411943),
    "anderstorp": WP_REVISION.format("Anderstorp_Raceway", 1374741152),
    "dijon": WP_REVISION.format("Dijon-Prenois", 1383952826),
    "zolder": WP_REVISION.format("Circuit_Zolder", 1386853078),
    "nivelles": WP_REVISION.format("Nivelles-Baulers", 1349960241),
    "jarama": WP_REVISION.format("Circuito_del_Jarama", 1383755286),
    "montjuic": WP_REVISION.format("Montju%C3%AFc_Circuit", 1377262722),
    "zeltweg": WP_REVISION.format("Zeltweg_Air_Base", 1363089033),
    "nordschleife": WP_REVISION.format("N%C3%BCrburgring", 1386612512),
    "avus": WP_REVISION.format("AVUS", 1384690543),
    "reims": WP_REVISION.format("Reims-Gueux", 1378144464),
    "rouen": WP_REVISION.format("Rouen-Les-Essarts", 1370036841),
    "charade": WP_REVISION.format("Circuit_de_Charade", 1370135025),
    "le-mans-bugatti": WP_REVISION.format("Circuit_de_la_Sarthe", 1386646550),
    "aintree": WP_REVISION.format("Aintree_Motor_Racing_Circuit", 1372575474),
    "bremgarten": WP_REVISION.format("Circuit_Bremgarten", 1384026905),
    "pedralbes": WP_REVISION.format("Pedralbes_Circuit", 1364062563),
    "pescara": WP_REVISION.format("Pescara_Circuit", 1368470794),
    "ain-diab": WP_REVISION.format("Ain-Diab_Circuit", 1370180647),
    "porto": WP_REVISION.format("Circuito_da_Boavista", 1351174232),
    "monsanto": WP_REVISION.format("Circuito_de_Monsanto", 1314916777),
    "sebring": WP_REVISION.format("Sebring_International_Raceway", 1377122006),
    "riverside": WP_REVISION.format("Riverside_International_Raceway", 1386889668),
    "buenos-aires": WP_REVISION.format("Aut%C3%B3dromo_Oscar_y_Juan_G%C3%A1lvez", 1372403954),
    "east-london": WP_REVISION.format("Prince_George_Circuit", 1370188784),
    "fuji": WP_REVISION.format("Fuji_Speedway", 1383759666),
    "nurburgring-sudschleife": WP_REVISION.format("N%C3%BCrburgring", 1386612512),
    "jacarepagua": WP_REVISION.format("Aut%C3%B3dromo_Internacional_Nelson_Piquet", 1386589717),
}

# The infobox layout each article row was read for, as the revision titles it.
ARTICLE_LAYOUTS = {
    "valencia": "Grand Prix Circuit (2008–2012)",
    "yeongam": "Grand Prix Circuit (2010–present)",
    "buddh": "Grand Prix Circuit (2011–present)",
    "magny-cours": "Grand Prix Circuit (2003–present)",
    "jerez": "Grand Prix Circuit (1994–present)",
    "estoril": "Grand Prix Circuit (1994–1999)",
    "adelaide": "Formula One Grand Prix Circuit (1985–1995, 2000)",
    "kyalami": "Grand Prix Circuit (1992–1993 and 2009–2015)",
    "aida": "Grand Prix Circuit (1990–present)",
    "donington": "Grand Prix Circuit (1986–present)",
    "brands-hatch": "Grand Prix Circuit (1976–1987)",
    "long-beach": "Grand Prix Circuit (1983)",
    "watkins-glen": "Grand Prix Circuit (with Esses Chicane) (1975–1985)",
    "detroit": "Grand Prix Circuit (1983–1991)",
    "dallas": "Grand Prix Circuit (1984)",
    "caesars-palace": "the race's infobox",
    "phoenix": "Grand Prix Circuit (1991)",
    "indianapolis": "Grand Prix Road Course (2000–2007)",
    "mosport": "Clockwise Grand Prix Circuit (1961–present)",
    "mont-tremblant": "Road Course (1965–2003)",
    "anderstorp": "Grand Prix Circuit (1978–1997)",
    "dijon": "Grand Prix Circuit (1976–present)",
    "zolder": "Grand Prix Circuit (1975–1985)",
    "nivelles": "Grand Prix Circuit (1972–1981)",
    "jarama": "Grand Prix Circuit (1980–1990)",
    "montjuic": "Temporary Street Circuit (1933–1950, 1953–1986)",
    "zeltweg": "Grand Prix Circuit (1957–1968)",
    "nordschleife": "Nordschleife (1971–1982)",
    "avus": "Grand Prix Circuit (1951–1967)",
    "reims": "Grand Prix Circuit (1954–1972)",
    "rouen": "Grand Prix Circuit (1955–1971)",
    "charade": "Original Circuit (1958–1988)",
    "le-mans-bugatti": "Bugatti Circuit (1965–1985)",
    "aintree": "Grand Prix Circuit (1954–1964)",
    "bremgarten": "Grand Prix Circuit (1931–1955)",
    "pedralbes": "Grand Prix Circuit (1954–1955)",
    "pescara": "Grand Prix Circuit (1934–1961)",
    "ain-diab": "Grand Prix Circuit (1957–1958)",
    "porto": "Second Grand Prix Circuit (1952–1960)",
    "monsanto": "Grand Prix Circuit (1953–1959)",
    "sebring": "1st variation (1952–1966)",
    "riverside": "Original Grand Prix Road Course (1957–1968)",
    "buenos-aires": "No. 6 circuit with Senna S (1995–present)",
    "east-london": "Grand Prix Circuit (1959–present)",
    "fuji": "4th and current configuration (2005–present)",
    "nurburgring-sudschleife": "Südschleife (1927–1982)",
    "jacarepagua": "Original Grand Prix Circuit (1978–1995)",
}

# The article rows whose page gives no figure for a column the other
# articles give: these three infoboxes give no turns for the layout raced, so
# the row keeps the register's (the ruling of 2026-11-30). The columns no
# cited page gives on any row of its kind are named above.
NOT_ON_PAGE = {
    "caesars-palace": ("turns",),
    "pescara": ("turns",),
    "monsanto": ("turns",),
}

# circuit_id, layout_key, layout_name, from_year, to_year, by_year,
#   length_km, turns, change_reason
#
# Where a circuit appears here at all, the by_year=1 rows form a COMPLETE and
# non-overlapping timeline of the configurations used for World Championship
# races there: every championship race at that circuit falls inside exactly
# one of them. verify.py enforces that.
#
# by_year=0 marks a one-off used for particular races rather than a whole
# season. Those rows sit outside the timeline and are reached only by an
# entry in RACE_LAYOUTS below, because a year alone cannot pick them out:
# Bahrain ran the Grand Prix circuit and the Outer circuit in the same
# fortnight of December 2020.
LAYOUTS = [
    ("spa", "old", "Original road circuit", 1950, 1970, 1, 14.100, 21, "Public roads through the Ardennes; abandoned as unmarshallable at modern speeds"),
    ("spa", "modern", "Modern circuit", 1983, None, 1, 7.004, 19, "Shortened permanent circuit retaining Eau Rouge and Blanchimont"),

    ("monza", "road", "Road course", 1950, 1954, 1, 6.300, None, "The pre-war road course, without chicanes"),
    ("monza", "banked-1", "Road course with banked oval", 1955, 1956, 1, 10.000, None, "The road course combined with the new banked sopraelevata"),
    ("monza", "road-2", "Road course, banking unused", 1957, 1959, 1, 5.750, None, "Three seasons on the road course alone; the banking was not used"),
    ("monza", "banked-2", "Road course with banked oval", 1960, 1961, 1, 10.000, None, "The combined layout returned, then was abandoned for good after tyre and structural concerns"),
    ("monza", "road-3", "Road course, no banking", 1962, 1971, 1, 5.750, None, "The 1971 race was decided by 0.01 s after a full slipstreaming tow"),
    ("monza", "chicane-1", "First chicane layout", 1972, 1973, 1, 5.775, None, "Variante del Rettifilo and Variante Ascari added to break up the slipstreaming packs"),
    ("monza", "chicane-2", "Revised chicanes", 1974, 1993, 1, 5.800, None, "Chicanes reprofiled and the Roggia variante added"),
    ("monza", "chicane-3", "Gravel-trap revisions", 1994, 1999, 1, 5.770, None, "Corners tightened and run-off enlarged in the safety review that followed Imola 1994"),
    ("monza", "current", "Current layout", 2000, None, 1, 5.793, 11, "Rettifilo rebuilt as a single left-right after a startline accident killed a marshal in 2000"),

    ("silverstone", "perimeter-1", "Airfield perimeter", 1950, 1951, 1, 4.649, None, "The original wartime airfield perimeter road"),
    ("silverstone", "perimeter-2", "Perimeter, pits moved", 1952, 1974, 1, 4.711, 8, "Start line moved from Farm to the Woodcote straight"),
    ("silverstone", "woodcote", "With Woodcote chicane", 1975, 1986, 1, 4.719, None, "Chicane inserted at Woodcote after the 1973 first-lap pile-up"),
    ("silverstone", "bridge-chicane", "With Bridge chicane", 1987, 1990, 1, 4.778, None, "Second chicane added at Bridge as speeds rose again"),
    ("silverstone", "bridge-1", "Bridge circuit", 1991, 1993, 1, 5.226, None, "Wholesale redesign: the Becketts complex, Vale and Priory replace the flat-out perimeter"),
    ("silverstone", "bridge-2", "Bridge circuit, Abbey chicane", 1994, 1995, 1, 5.057, None, "Copse tightened and an Abbey chicane added in the 1994 safety review"),
    ("silverstone", "bridge-3", "Bridge circuit, revised", 1996, 1996, 1, 5.072, None, "Abbey chicane reprofiled"),
    ("silverstone", "bridge-4", "Bridge circuit, final form", 1997, 2009, 1, 5.141, None, "Abbey rebuilt as a left-right chicane; the layout of the Schumacher-Hakkinen era"),
    ("silverstone", "arena", "Arena layout", 2010, None, 1, 5.891, 18, "New infield loop between Abbey and Brooklands; the pit complex moved to the Wellington Straight for 2011"),

    ("hockenheim", "forest-1", "Forest circuit", 1970, 1981, 1, 6.790, 14, "Long flat-out blasts through pine forest, linked by a stadium complex"),
    ("hockenheim", "forest-2", "Forest circuit, Ostkurve chicane", 1982, 1991, 1, 6.802, 16, "Chicane added at the Ostkurve after Patrick Depailler was killed testing there in 1980"),
    ("hockenheim", "forest-3", "Forest circuit, third chicane", 1992, 2001, 1, 6.823, 16, "Ostkurve rebuilt again as a right-left-right after Erik Comas's 1991 crash"),
    ("hockenheim", "short", "Shortened circuit", 2002, None, 1, 4.574, 17, "Tilke redesign cutting the forest section for a stadium-side hairpin complex"),

    ("interlagos", "long", "Original long circuit", 1973, 1980, 1, 7.960, 26, "A vast, bumpy anticlockwise sprawl of a lap"),
    ("interlagos", "short-1", "Shortened circuit", 1990, 1995, 1, 4.325, 15, "Rebuilt to a third of its length for safety after the race left the venue in 1981"),
    ("interlagos", "short-2", "Revised", 1996, 1998, 1, 4.292, 15, "Minor corner revisions"),
    ("interlagos", "current", "Current layout", 1999, None, 1, 4.309, 15, "Present configuration; the Senna S and the long uphill run to the line unchanged"),

    ("indianapolis", "oval", "Oval", 1950, 1960, 1, 4.023, 4, "The Indianapolis 500 as a World Championship round"),
    ("indianapolis", "road", "Infield road course", 2000, 2007, 1, 4.192, 13, "Runs anti-clockwise on the oval's main straight with an infield section"),

    ("catalunya", "original", "Original layout", 1991, 1993, 1, 4.747, 14, "As opened, with the fast Nissan and La Caixa sequence"),
    ("catalunya", "nissan-chicane", "With Nissan chicane", 1994, 1994, 1, 4.745, 16, "Temporary chicane in the 1994 safety review"),
    ("catalunya", "gp", "Grand Prix circuit", 1995, 2003, 1, 4.730, 13, "Nissan reprofiled permanently"),
    ("catalunya", "final-sector", "Revised final sector", 2004, 2006, 1, 4.627, 14, "New Turn 14-15 complex before the pit straight"),
    ("catalunya", "t10-chicane", "With Turn 10 chicane", 2007, 2022, 1, 4.675, 16, "Chicane added after Alonso's 2007 testing accident"),
    ("catalunya", "current", "Chicane removed", 2023, None, 1, 4.657, 14, "Final corners restored to the original fast sweep"),

    ("albert-park", "original", "Original layout", 1996, 2019, 1, 5.303, 16, "As first laid out through the parkland"),
    ("albert-park", "current", "Reprofiled", 2022, None, 1, 5.278, 14, "Turn 9-10 chicane removed and several corners widened, cutting about five seconds a lap"),

    ("red-bull-ring", "osterreichring", "Osterreichring", 1970, 1987, 1, 5.942, 12, "Extremely fast sweeping curves through the Styrian hills, averaging over 250 km/h"),
    ("red-bull-ring", "a1-ring", "A1-Ring", 1997, 2003, 1, 4.326, 9, "Shortened by Hermann Tilke, cutting the fastest curves for three heavy braking zones"),
    ("red-bull-ring", "current", "Red Bull Ring", 2014, None, 1, 4.318, 10, "Bought and rebuilt by Red Bull; the A1-Ring layout with revised kerbs and facilities"),

    ("rodriguez", "original", "Original circuit", 1963, 1970, 1, 5.000, 14, "Ran the full Peraltada, a long banked final corner taken flat"),
    ("rodriguez", "short", "Shortened circuit", 1986, 1992, 1, 4.421, 14, "Chicane added before the Peraltada; the layout of Mansell's 1990 pass around the outside of Berger"),
    ("rodriguez", "stadium", "Stadium layout", 2015, None, 1, 4.304, 17, "Returned with the final sector routed slowly through the Foro Sol baseball stadium"),

    ("bahrain", "gp", "Grand Prix circuit", 2004, None, 1, 5.412, 15, "The standard configuration; realigned five metres at Turn 4 after the first race"),
    ("bahrain", "endurance", "Endurance circuit", 2010, 2010, 0, 6.299, 23, "A longer loop used only for the 2010 race, marking the championship's sixtieth season; widely disliked and dropped at once"),
    ("bahrain", "outer", "Outer circuit", 2020, 2020, 0, 3.543, 11, "Used only for the 2020 Sakhir GP, a week after the Bahrain GP on the full circuit, giving a lap of about 53 seconds"),

    ("marina-bay", "original", "Original layout", 2008, 2022, 1, 5.063, 23, "Twenty-three corners round the bay, including the Singapore Sling chicane until 2013"),
    ("marina-bay", "current", "Raffles Avenue straight", 2023, None, 1, 4.940, 19, "Turns 16-19 replaced by a straight for the Bay East development"),

    ("yas-marina", "original", "Original layout", 2009, 2020, 1, 5.554, 21, "Twenty-one corners, widely criticised for producing processional races"),
    ("yas-marina", "current", "Reprofiled", 2021, None, 1, 5.281, 16, "Hairpin, banked curve and faster final sector to improve overtaking, in place for the 2021 title decider"),

    # PM-08 (#242): ten circuits more. Which layout each championship race
    # ran is F1DB's (harvest/race_layouts.txt), so a row's years are the
    # first and last race F1DB places on it; the name, length and turns are
    # the layout's own in the infobox of the circuit's article, at the
    # revision named beside each circuit, and the name carries the
    # article's years where it gives two layouts one name. A row splits
    # finer than F1DB where the article does - Kyalami 1967, Suzuka 2002 -
    # and coarser where it does not, as at Zandvoort in 1979. An open
    # to_year is a layout the article lists as in use today. No
    # change_reason: none was written for these rows, and NULL says so.
    # Kyalami, oldid 1386072378
    ("kyalami", "original", "Original Grand Prix Circuit", 1967, 1967, 1, 4.094, 9, None),
    ("kyalami", "gp-1968", "Grand Prix Circuit (1968–1988)", 1968, 1985, 1, 4.104, 9, None),
    ("kyalami", "gp-1992", "Grand Prix Circuit (1992–1993 and 2009–2015)", 1992, 1993, 1, 4.261, 13, None),
    # Circuit Zandvoort, oldid 1389468480
    ("zandvoort", "gp-1948", "Grand Prix Circuit (1948–1971)", 1952, 1971, 1, 4.193, 19, None),
    ("zandvoort", "gp-1972", "Grand Prix Circuit (1972–1979)", 1973, 1979, 1, 4.226, 19, None),
    ("zandvoort", "gp-1980", "Grand Prix Circuit (1980–1989)", 1980, 1985, 1, 4.252, 19, None),
    ("zandvoort", "gp-2020", "Grand Prix Circuit (2020–present)", 2021, None, 1, 4.259, 14, None),
    # Suzuka Circuit, oldid 1385953632
    ("suzuka", "gp-1987", "Grand Prix Circuit (1987–2001)", 1987, 2001, 1, 5.860, 18, None),
    ("suzuka", "gp-2002", "Grand Prix Circuit (2002)", 2002, 2002, 1, 5.821, 18, None),
    ("suzuka", "gp-2003", "Grand Prix Circuit (2003–present)", 2003, None, 1, 5.807, 18, None),
    # Imola Circuit, oldid 1388393120
    ("imola", "gp-1980", "Grand Prix Circuit (1980–1994)", 1980, 1994, 1, 5.040, 22, None),
    ("imola", "gp-1995", "Grand Prix Circuit (1995–2006)", 1995, 2006, 1, 4.959, 22, None),
    ("imola", "gp-2008", "Grand Prix Circuit (2008–present)", 2020, None, 1, 4.909, 19, None),
    # Circuito de Jerez, oldid 1383734809
    ("jerez", "gp-1985", "Grand Prix Circuit (1985–1991)", 1986, 1990, 1, 4.218, 16, None),
    ("jerez", "gp-1994", "Grand Prix Circuit (1994–present)", 1994, None, 1, 4.428, 15, None),
    # Circuito do Estoril, oldid 1389294324
    ("estoril", "gp-1972", "Grand Prix Circuit (1972–1993)", 1984, 1993, 1, 4.349, 11, None),
    ("estoril", "gp-1994", "Grand Prix Circuit (1994–1999)", 1994, 1996, 1, 4.360, 13, None),
    # Circuit Paul Ricard, oldid 1385863685
    ("paul-ricard", "original", "Original Grand Prix Circuit", 1971, 1985, 1, 5.809, 14, None),
    ("paul-ricard", "short", "Short Grand Prix Circuit", 1986, 1990, 1, 3.812, 9, None),
    ("paul-ricard", "1c-v2", "Current layout with Mistral chicane (1C-V2)", 2018, None, 1, 5.842, 15, None),
    # Circuit Zolder, oldid 1387381968
    ("zolder", "gp-1973", "Grand Prix Circuit (1973–1974)", 1973, 1973, 1, 4.220, 14, None),
    ("zolder", "gp-1975", "Grand Prix Circuit (1975–1985)", 1975, 1984, 1, 4.262, 15, None),
    # Brands Hatch, oldid 1387677483
    ("brands-hatch", "gp-1960", "Grand Prix Circuit (1960–1975)", 1964, 1974, 1, 4.265, 9, None),
    ("brands-hatch", "gp-1976", "Grand Prix Circuit (1976–1987)", 1976, 1986, 1, 4.207, 9, None),
    # Autódromo Oscar y Juan Gálvez, oldid 1389141857
    ("buenos-aires", "no-2", "No. 2 circuit", 1953, 1960, 1, 3.912, 13, None),
    ("buenos-aires", "no-9", "No. 9 circuit", 1972, 1973, 1, 3.353, 14, None),
    ("buenos-aires", "no-15", "No. 15 circuit", 1974, 1981, 1, 5.968, 16, None),
    ("buenos-aires", "no-6-senna", "No. 6 circuit with Senna S", 1995, None, 1, 4.259, 19, None),
]

# circuit_id, layout_key, year, round — races that did not use the layout the
# by_year timeline gives for that season. Every by_year=0 layout above must be
# claimed by at least one of these; verify.py checks that too.
RACE_LAYOUTS = [
    ("bahrain", "endurance", 2010, 1),   # Bahrain GP, the 60th-season long loop
    ("bahrain", "outer", 2020, 16),      # Sakhir GP, a week after the Bahrain GP
]

# AF-05: where a figure in LAYOUTS and F1DB's figure for the layout its races
# ran are two readings of one fact. F1DB's are circuit_outlines.length_km and
# .turns, reached through races.f1db_layout_id. A length is a reading of its
# own from 10 metres, and a turn count from one turn; a figure either side
# does not hold is not compared.
#
# Each row is filed in `discrepancies` against its circuit_layouts row, and
# verify.py compares the two sides again and fails on a reading not declared
# here. Two cases only warn, because either can arrive with a refresh as
# correct data: a reading that only the season being run, or a later one,
# gives, and one declared here that F1DB no longer gives.
#
# The article links are the revisions read on 2026-12-23. Each circuit's
# article is where LAYOUTS says its figures come from (source 17).
_ARTICLE = "https://en.wikipedia.org/w/index.php?oldid="
_F1_PAGE = "https://www.formula1.com/en/racing/"

# circuit_id, layout_key, field, F1DB's readings that differ, in the order
# they were first raced, why. All open.
LAYOUT_READINGS = [
    ("spa", "old", "length_km", (14.12,),
     "The circuit's Wikipedia article gives the old road circuit 14.100 km, the figure "
     "held here; F1DB gives the layout 14.12 km. No official figure was found. Source: "
     + _ARTICLE + "1388358715"),
    ("spa", "modern", "length_km", (6.94, 6.976),
     "7.004 km is the circuit's length since 2007, and the entry here gives it to every race "
     "since 1983. F1DB gives 6.94 km for the races of 1983 to 2002 and 6.976 km for those "
     "of 2004 and 2005. The circuit's own history says the shortened track measured 6.947 "
     "km and reached 7.004 km after later modifications, and the Wikipedia article gives "
     "the Grand Prix circuit five lengths since 1981. One entry here covers them all. "
     "Sources: https://www.spa-francorchamps.be/en/circuit-history, "
     + _ARTICLE + "1388358715"),
    ("monza", "chicane-2", "length_km", (5.78,),
     "One entry here covers 1974 to 1993 at 5.8 km. F1DB gives 5.78 km for the races of 1974 and "
     "1975 and 5.8 km from 1976. The circuit's own history says the chicanes built in 1976 "
     "brought the lap to 5,800 metres, and the Wikipedia article gives 5.780 km before "
     "them. The entry covers both lengths. Sources: "
     "https://www.monzanet.it/en/history/, " + _ARTICLE + "1389123764"),
    ("monza", "chicane-3", "length_km", (5.8,),
     "The circuit's own history says the works of 1994 and 1995 took 30 metres off the "
     "earlier 5,800 and left 5,770, the figure held here; F1DB draws one layout from 1976 "
     "to 1999 and gives it 5.8 km. The Wikipedia article gives 5.834 km for 1994 and 1995 "
     "and 5.770 km from 1996, so the length of the first two seasons is not settled. "
     "Sources: https://www.monzanet.it/en/history/, " + _ARTICLE + "1389123764"),
    ("silverstone", "perimeter-2", "length_km", (4.649,),
     "The circuit's Wikipedia article gives 4.711 km for 1952 to 1974, the figure held "
     "here, and 4.649 km for the layout before it. F1DB draws one layout for the races of "
     "1950 to 1973 and gives it 4.649 km. No official figure was found. Source: "
     + _ARTICLE + "1388359052"),
    ("interlagos", "long", "length_km", (7.873,),
     "The page of the city that owns the circuit says the original track measured 7,960 "
     "metres and was cut to 7,873 in 1979, though the same page also gives 7,823. The "
     "Wikipedia article puts the shorter length from 1980. The entry here gives every race of "
     "1973 to 1980 the longer figure and F1DB gives every one the shorter. Which race was "
     "the first on the shorter track is not settled. Sources: "
     "https://prefeitura.sp.gov.br/web/autodromodeinterlagos/circuito, "
     + _ARTICLE + "1391328849"),
    ("interlagos", "short-1", "length_km", (4.309,),
     "The page of the city that owns the circuit says the rebuilding at the end of the "
     "1980s left 4,325 metres, and the Wikipedia article gives 4.325 km for 1990 to 1995, "
     "the figure held here. F1DB draws one layout for every race since 1990 and gives it "
     "4.309 km, the circuit's length today. The city's page is not consistent about the "
     "circuit's lengths, so it does not settle this one. Sources: "
     "https://prefeitura.sp.gov.br/web/autodromodeinterlagos/circuito, "
     + _ARTICLE + "1391328849"),
    ("interlagos", "short-2", "length_km", (4.309,),
     "The circuit's Wikipedia article gives 4.292 km for 1996 to 1998, the figure held "
     "here. F1DB draws one layout for every race since 1990 and gives it 4.309 km, the "
     "circuit's length today. No official figure was found. Source: "
     + _ARTICLE + "1391328849"),
    ("catalunya", "nissan-chicane", "turns", (14,),
     "The circuit's Wikipedia article counts 16 turns with the chicane added for 1994, the "
     "figure held here. F1DB places the 1994 race on the layout of 1991 to 1993 and counts "
     "14. No official count was found. Source: " + _ARTICLE + "1387091170"),
    ("catalunya", "t10-chicane", "length_km", (4.655,),
     "One entry here covers 2007 to 2022 at 4.675 km. F1DB gives 4.655 km for the races of 2007 "
     "to 2020 and 4.675 km for 2021 and 2022. formula1.com gives 4.655 km on its pages for "
     "2018, 2019 and 2020 and 4.675 km on those for 2021 and 2022, and the Wikipedia "
     "article gives 4.655 km from 2007. The entry covers both lengths. "
     "Sources: " + _F1_PAGE + "2020/spain, " + _F1_PAGE + "2021/spain, "
     + _ARTICLE + "1387091170"),
    ("red-bull-ring", "osterreichring", "length_km", (5.911,),
     "One entry here covers 1970 to 1987 at 5.942 km. F1DB gives 5.911 km for the races of 1970 "
     "to 1976 and 5.942 km for those from 1977, when the Hella-Licht chicane was in place. "
     "The Wikipedia article gives 5.911 km and 5.941 km for the same two periods. The entry "
     "covers both lengths. Source: " + _ARTICLE + "1386171865"),
    ("red-bull-ring", "osterreichring", "turns", (16, 18),
     "F1DB counts 16 turns for the races of 1970 to 1976 and 18 for those from 1977, and "
     "the Wikipedia article gives the same two counts. No source was found for the 12 held "
     "here. One entry covers both layouts, so no one count is right "
     "for all of it. Source: " + _ARTICLE + "1386171865"),
    ("red-bull-ring", "a1-ring", "turns", (10,),
     "The circuit's Wikipedia article counts nine turns for the A1-Ring, the figure held "
     "here, and ten only from August 2016. F1DB draws one layout for every race since 1997 "
     "and counts ten. No official count for the A1-Ring was found. Source: "
     + _ARTICLE + "1386171865"),
    ("marina-bay", "original", "length_km", (5.073,),
     "One entry here covers 2008 to 2022 at 5.063 km. F1DB gives 5.073 km for the races of 2008 "
     "to 2012, and so does the Wikipedia article. formula1.com gives 5.063 km on its pages "
     "for 2018, 2019 and 2022; none was found for the seasons to 2012. Sources: "
     + _F1_PAGE + "2018/singapore, " + _ARTICLE + "1385585142"),
    ("marina-bay", "current", "length_km", (4.927,),
     "formula1.com gives 4.94 km on its pages for 2023 and 2024 and 4.927 km on those for "
     "2025 and 2026, and the Wikipedia article gives the same. The entry here gives every race "
     "since 2023 the first figure and F1DB gives every one the second. Each is official "
     "for its own seasons. Sources: "
     + _F1_PAGE + "2024/singapore, " + _F1_PAGE + "2025/singapore, "
     + _ARTICLE + "1385585142"),
    ("kyalami", "gp-1968", "length_km", (4.094,),
     "The circuit's Wikipedia article gives 4.104 km from 1968, the figure held here, and "
     "4.094 km for the layout before it. F1DB draws one layout for the races of 1967 to "
     "1985 and gives it 4.094 km. No official figure was found. Source: "
     + _ARTICLE + "1386072378"),
    ("suzuka", "gp-2002", "length_km", (5.86,),
     "The circuit's Wikipedia article gives 5.821 km for 2002 alone, the figure held here. "
     "F1DB places the 2002 race on the layout of 1987 to 2001 and gives it 5.86 km. No "
     "official figure was found. Source: " + _ARTICLE + "1385953632"),
]

# A figure LAYOUTS held that no source read gives, corrected there and kept on
# the record as resolved: circuit_id, layout_key, field, what was typed, the
# figure now in LAYOUTS, why.
LAYOUT_FIGURES_CORRECTED = [
    ("spa", "old", "turns", 19, 21,
     "No source read gives the old road circuit 19 turns, which is the count of the modern "
     "one. Its Wikipedia article gives 21 and so does F1DB. Corrected to 21. Source: "
     + _ARTICLE + "1388358715"),
    ("monza", "chicane-1", "length_km", 5.755, 5.775,
     "No source read gives 5.755 km. The circuit's own history says the track with the two "
     "chicanes built in 1972 measured 5,775 metres, and the Wikipedia article and F1DB give "
     "the same. Corrected to 5.775. Sources: https://www.monzanet.it/en/history/, "
     + _ARTICLE + "1389123764"),
    ("rodriguez", "original", "turns", 15, 14,
     "No source read gives the original circuit 15 turns. Its Wikipedia article gives 14 "
     "and so does F1DB. Corrected to 14. Source: " + _ARTICLE + "1390447327"),
    ("rodriguez", "short", "turns", 15, 14,
     "No source read gives the circuit of 1986 to 1992 15 turns. Its Wikipedia article "
     "gives 14 and so does F1DB. Corrected to 14. Source: " + _ARTICLE + "1390447327"),
]


# ---------------------------------------------------------------------
# Wikidata entity and OpenStreetMap relation for each circuit whose shape
# can be traced. Authored ids, generated geometry - the same split the
# constructor and driver registers use: a person decides which entities
# exist, the machine supplies the measurements.
#
# Admitted only where BOTH hold: the entity is in the country this database
# already records for the circuit, AND the traced centreline measures to the
# length this database already holds, within two per cent. The measurement
# is the identity check. A stated length on Wikidata is corroboration where
# it exists and is missing for a third of these, but a measured one is the
# thing being stored, so it is the thing that has to agree.
#
# 25 of 80. That is not a shortfall to close - it is what exists.
# OpenStreetMap maps what is on the ground, so Adelaide's street circuit,
# AVUS, Ain-Diab and forty-odd other venues that stopped hosting Grands Prix
# have no geometry anywhere. See known_gaps and tools/osm_geometry.py.
#
# Two thirds of these were found by searching OSM near the coordinates
# Wikidata holds, not by its relation property: P402 covers only seven of
# the eighty. Searching for "Suzuka International Racing Course" offers the
# CITY of Suzuka first, whose P402 is its administrative boundary - 114 km
# round. The length check refused it and the coordinate search then found
# the track.
#
# circuit_id -> (wikidata entity, osm relation)
#
# A traced circuit whose timeline is still open names its current layout
# on the trace, tools/osm_geometry.py writing the key - except where the
# trace is not that layout, named here with the reason. The trace then names
# none, and verify.py holds the geometry to this list both ways.
TRACE_NOT_CURRENT_LAYOUT = {
    # The trace runs the Mistral straight unbroken and measures 5.764 km:
    # the article's layout without the Mistral chicane (1A-V2, 5.770 km),
    # not the 1C-V2 the championship raced from 2018 (PR #1513's review).
    "paul-ricard": "OpenStreetMap maps the layout without the Mistral chicane",
}

WIKIDATA_CIRCUITS = {
    "albert-park": ("Q171288", 280443),          # 5.308 km, +0.58%
    "bahrain": ("Q171332", 284538),              # 5.420 km, +0.14%
    "baku": ("Q17004958", 11266687),             # 6.003 km, +0.01%
    "buddh": ("Q172906", 2532569),               # 5.136 km, +0.21%
    "cota": ("Q59626", 6537729),                 # 5.502 km, -0.20%
    "donington": ("Q173202", 51165),             # 3.995 km, -0.69%
    "east-london": ("Q172865", 2579523),         # 3.900 km, -0.52%
    "gilles-villeneuve": ("Q172860", 284595),    # 4.362 km, +0.03%
    "interlagos": ("Q171387", 6781071),          # 4.308 km, -0.03%
    "las-vegas": ("Q113112116", 16696508),       # 6.323 km, +1.96%
    "long-beach": ("Q173889", 18052024),         # 3.258 km, +0.23%
    "magny-cours": ("Q172876", 11249753),        # 4.458 km, +1.06%
    "monaco": ("Q171400", 148194),               # 3.388 km, +1.54%
    "montjuic": ("Q172892", 1147249),            # 3.767 km, -0.63%
    "monza": ("Q171417", 284565),                # 5.794 km, +0.02%
    "mugello": ("Q782455", 8487163),             # 5.245 km, -0.00%
    "nurburgring-gp": ("Q152207", 38567),        # 5.116 km, -0.63%
    "paul-ricard": ("Q171424", 10316343),        # 5.764 km, -1.33%
    "portimao": ("Q789427", 7509968),            # 4.648 km, -0.12%
    "rodriguez": ("Q173099", 16251935),          # 4.312 km, +0.18%
    "sepang": ("Q172738", 284496),               # 5.554 km, +0.20%
    "shanghai": ("Q171358", 2094941),            # 5.459 km, +0.15%
    "spa": ("Q172851", 284560),                  # 6.995 km, -0.13%
    "suzuka": ("Q174170", 284570),               # 5.807 km, -0.01%
    "zandvoort": ("Q173083", 13545573),          # 4.253 km, -0.14%
}
