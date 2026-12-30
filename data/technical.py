# -*- coding: utf-8 -*-
"""
Regulatory, technical, safety and governance history.
"""

# year, category, title, detail, impact
REGULATIONS = [
    (1950, "sporting", "World Championship established", "The FIA created a Drivers' World Championship over six European Grands Prix plus the Indianapolis 500.", "Turned a loose calendar of national Grands Prix into a single competition."),
    (1950, "sporting", "Points to the top five plus fastest lap", "8-6-4-3-2 with one point for fastest lap, shared if tied. Only a driver's best four results counted.", "Dropped scores would remain in some form until 1990."),
    (1952, "technical", "Championship run to Formula 2", "2.0 L naturally aspirated, adopted for 1952-53 after Alfa Romeo's withdrawal left too few competitive F1 cars.", "Ascari won 11 of the two years' 17 championship rounds."),
    (1954, "technical", "2.5 L naturally aspirated formula", "New capacity limit; supercharging limited to 750 cc and effectively abandoned.", "Drew Mercedes and Lancia into the championship."),
    (1958, "sporting", "International Cup for F1 Manufacturers", "The first Constructors' Championship, awarded to Vanwall.", "Made the constructor, not just the driver, a championship competitor."),
    (1958, "sporting", "Commercial fuel mandated", "Avgas replaced exotic alcohol fuel blends; race distances cut from 500 km to 300 km.", "Cut power and cost, and shortened races to roughly two hours."),
    (1961, "technical", "1.5 L formula", "Capacity halved and a minimum weight of 450 kg imposed.", "Fiercely opposed by British teams, who were unprepared; Ferrari dominated 1961."),
    (1966, "technical", "3.0 L formula", "Capacity doubled, or 1.5 L with forced induction.", "'The return of power'; the Cosworth DFV followed in 1967."),
    (1968, "sporting", "Commercial sponsorship permitted", "The FIA allowed liveries other than national racing colours.", "Gold Leaf Team Lotus appeared in red, white and gold. The sport's commercial model begins here."),
    (1969, "technical", "High wings banned mid-season", "Following strut failures for both Lotus drivers at Barcelona, tall aerofoils on unsprung mountings were outlawed.", "Aerodynamic devices were henceforth required to be fixed to the sprung mass and limited in height."),
    (1970, "safety", "Mandatory deformable structure and fuel bag tanks", "Crushable structures around fuel cells and self-sealing bag tanks required.", "Directly reduced fire deaths, the era's dominant killer."),
    (1972, "technical", "Airbox regulations and safety structures", "Rollover bar dimensions specified; onboard fire extinguishers and electrical cut-off required.", ""),
    (1973, "safety", "Deformable structures around the cockpit", "Side crash structures mandated.", ""),
    (1976, "technical", "Tall airboxes banned", "Mid-season ban following the airbox height arms race.", ""),
    (1977, "technical", "First turbocharged car", "Renault exploited the long-dormant 1.5 L forced-induction option with the RS01.", "Began an eleven-year turbo arms race."),
    (1981, "sporting", "First Concorde Agreement", "Settled the FISA-FOCA war over commercial rights and rule-making between the governing body, the teams and the commercial rights holder.", "Established the tripartite governance model that still applies."),
    (1981, "technical", "Sliding skirts banned; 6 cm ride height minimum", "Aimed at killing ground effect.", "Circumvented by hydropneumatic suspension that lowered the car at speed."),
    (1983, "technical", "Flat bottoms mandated", "Underbody had to be flat between the axles, ending Venturi tunnels.", "Cornering speeds fell sharply; downforce moved back to wings."),
    (1984, "technical", "Refuelling banned; 220 litre fuel limit", "Race fuel capped to restrain turbo power.", "Turbo engines were detuned for races and unleashed in qualifying."),
    (1986, "technical", "3.0 L naturally aspirated engines no longer permitted", "Every engine limited to 1.5 L, with turbocharging permitted.", ""),
    (1987, "technical", "4.0 bar boost limit; naturally aspirated cars readmitted", "3.5 L atmospheric engines permitted alongside boost-limited turbos, with separate trophies.", "Began the managed phase-out of turbos."),
    (1988, "technical", "2.5 bar boost limit and 150 litre fuel limit", "Final year of turbo eligibility.", "McLaren-Honda still won 15 of 16 races."),
    (1989, "technical", "Turbocharging banned", "3.5 L naturally aspirated only.", "Ended the highest-power era in the sport's history."),
    (1990, "sporting", "Dropped scores abolished", "All results counted towards the championship for the first time.", "Simplified the championship and ended the era of gross-versus-net point totals."),
    (1994, "sporting", "Refuelling reintroduced", "Mid-race refuelling permitted from 1994.", "Made race strategy a central competitive variable for sixteen years."),
    (1994, "technical", "Electronic driver aids banned", "Active suspension, traction control, ABS, four-wheel steering and launch control outlawed.", "Cars became markedly harder to drive; the enforcement difficulty led to traction control being legalised again in 2001."),
    (1994, "safety", "Emergency in-season rule changes", "After Imola: plank under the floor, reduced airbox and diffuser, larger cockpit opening, restricted front wing endplates.", "The most abrupt safety intervention in the sport's history."),
    (1995, "technical", "3.0 L capacity limit", "Engine capacity cut from 3.5 L.", "A direct response to the 1994 accidents."),
    (1996, "safety", "Higher cockpit sides mandated", "Head protection raised around the cockpit rim.", ""),
    (1998, "technical", "Narrow-track cars and grooved tyres", "Track cut from 2.0 m to 1.8 m; three grooves front and four rear.", "Cut cornering speed at the expense of mechanical grip."),
    (2001, "technical", "Traction control legalised", "Reinstated from the Spanish GP because the ban had become unpoliceable.", "Banned again in 2008 with the standard ECU."),
    (2003, "sporting", "Points to the top eight; single-lap qualifying", "10-8-6-5-4-3-2-1 introduced; parc ferme rules restricted set-up changes after qualifying.", "Deliberately designed to reduce Ferrari's margin."),
    (2003, "sporting", "Team orders banned", "Teams were barred from settling a finishing order by instruction, the season after Ferrari had Barrichello give up the 2002 Austrian GP to Schumacher.", "Repealed in 2011 as unenforceable."),
    (2005, "sporting", "One engine per two race weekends; tyre changes banned", "Engines had to last two events; tyres could not be changed during a race.", "The tyre rule was abandoned after the 2005 US GP fiasco."),
    (2006, "technical", "2.4 L V8 engines", "V10s replaced to cut power and cost.", ""),
    (2007, "sporting", "Single tyre supplier", "Bridgestone became the sole supplier after Michelin's withdrawal.", "Ended tyre-war development and made tyres a controlled variable."),
    (2008, "technical", "Standard ECU", "A single McLaren Electronic Systems ECU for all cars.", "Made traction control and engine braking control enforceable to ban."),
    (2009, "technical", "Aerodynamic overhaul and KERS", "Wide low front wing, narrow high rear wing, most bodywork appendages removed; optional 60 kW kinetic energy recovery.", "First serious attempt to design for following another car. The double-diffuser loophole dominated the season."),
    (2010, "sporting", "Refuelling banned; new points system", "Race refuelling prohibited; 25-18-15-12-10-8-6-4-2-1 introduced with the field expanded to 24 cars.", "Fuel loads at the start became a major performance factor."),
    (2011, "technical", "DRS and Pirelli high-degradation tyres", "A driver-adjustable rear wing usable within one second of the car ahead in designated zones, and tyres designed to fall off deliberately.", "Both were explicit attempts to manufacture overtaking; both remain contested on sporting-purity grounds."),
    (2014, "technical", "1.6 L V6 turbo-hybrid power units", "ERS with MGU-K and MGU-H, 100 kg fuel limit and 100 kg/h flow limit; five power-unit elements per season.", "The most radical technical change in the sport's history. Thermal efficiency passed 50%. Development costs pushed several independent engine builders out."),
    (2014, "sporting", "Double points at the finale", "The last race awarded double points.", "Used once, universally disliked, and dropped."),
    (2015, "safety", "Virtual Safety Car", "A field-wide delta-time speed restriction introduced after Jules Bianchi's accident at Suzuka.", "Allows yellow-flag conditions to be enforced without bunching the field."),
    (2017, "technical", "Wider cars and tyres", "Cars widened to 2.0 m, wider tyres, larger diffuser and lower rear wing.", "Lap records fell across the calendar; following became harder."),
    (2018, "safety", "Halo mandated", "A titanium cockpit protection structure able to withstand 12 tonnes.", "Initially unpopular on aesthetic grounds; credited with saving Leclerc at Spa 2018, Grosjean at Bahrain 2020 and Zhou at Silverstone 2022."),
    (2019, "sporting", "Point for fastest lap", "One point for the fastest lap, if finishing in the top ten.", "Removed again from 2025."),
    (2021, "financial", "Cost cap introduced", "A budget cap of $145 m for 2021, excluding driver salaries, marketing and the three highest-paid staff.", "The most consequential governance change since the Concorde Agreement; designed to compress the competitive order."),
    (2021, "sporting", "Sprint format trialled", "Three events ran a short Saturday race setting the grid, with points to the top three.", "Extended to six events; sprint results decoupled from the Grand Prix grid from 2024."),
    (2022, "technical", "Ground effect returns", "Venturi tunnels reinstated with simplified over-body aerodynamics, 18-inch wheels and standardised parts.", "Intended to let cars follow closely. Porpoising — aerodynamic bouncing — dominated the first season and forced a mid-2022 technical directive on floor stiffness and a vertical-oscillation metric."),
    (2023, "sporting", "Floor edge and stiffness rules tightened", "Floor edges raised and diffuser throat height increased to curb porpoising.", ""),
    (2025, "sporting", "Fastest lap point removed", "The bonus point introduced in 2019 was dropped.", "Removed an incentive for late 'free' pit stops by out-of-contention cars."),
    (2026, "financial", "Cost cap set at US$215 million", "US$215,000,000 for a reporting year of up to 24 Competitions, plus US$1,800,000 for each Competition above 24, in the 2026 Financial Regulations (Section D, issue 07); 2025 was US$135,000,000 at 21 Competitions.", "The first change to the headline figure since 2023. The schedule year by year is in regulation_limits."),
    (2026, "technical", "New chassis formula", "Wheelbase capped at 3,400 mm, width reduced to 1,900 mm, minimum weight 768 kg (722 kg car and driver plus 46 kg estimated tyre mass in the FIA overview).", "The first deliberate reduction in car size and weight in decades."),
    (2026, "technical", "Active aerodynamics replace DRS", "Driver-operable front and rear wing systems with distinct low-drag and high-downforce modes.", "Removes the DRS proximity mechanism in favour of a mode both cars can use."),
    (2026, "sporting", "Overtake Mode", "A driver within one second at the detection point receives additional energy deployment — the FIA/F1 overview describes an extra 0.5 MJ and a raised deployment profile.", "The successor mechanism to DRS's overtaking assistance."),
    (2026, "technical", "MGU-H removed", "The turbo-driven heat-energy recovery unit is deleted from the power unit.", "Cut cost and complexity; explicitly credited with attracting Audi, Ford and General Motors."),
    (2026, "technical", "Roughly 50/50 power split", "Electrical output raised to approximately 350 kW, against a comparable figure from the internal combustion engine.", ""),
    (2026, "technical", "100% advanced sustainable fuel", "Fully sustainable drop-in fuel mandated.", "The sport's principal decarbonisation claim for the ruleset."),
    (2026, "safety", "Tougher homologation tests", "Roll-hoop vertical impact requirement raised from 16 g to 20 g; a two-stage nose-cone concept introduced.", ""),
    (2027, "financial", "Unused cost cap carried forward; Indexation resumes", "A team may deduct the previous year's unused cap, up to US$2,000,000 adjusted for Indexation, from its Relevant Costs (Article D6.1.1.n), and the US$215,000,000 cap is again adjusted for Indexation, which Section D does not apply to the 2026 reporting year (Article D4.1.2 and Appendix D1), both in the 2026 Financial Regulations (Section D, issue 07).", "The headline figure is unchanged from 2026. The 2023-2025 regulations indexed the cap too; Section D's Indexation for 2027 is the 2026 inflation rate, or the rate to 30 June 2027 where that exceeds it by two points or more."),
    (2027, "technical", "More fuel energy flow and ERS-K power", "Fuel energy flow may reach 3,150 MJ/h, up from 3,000 MJ/h (Article C5.2.3); the absolute electrical DC power of the ERS-K rises from 350 kW to 375 kW (C5.2.7); the Energy Store's state-of-charge window widens from 4 MJ to 4.5 MJ (C5.2.9); and engine intake air pressure may reach 5.0 barA, up from 4.8 barA (C5.3.2), all in the 2027 Technical Regulations (Section C, issue 04).", "Appendix C7 of the same issue already approves further rises for 2028: 3,400 MJ/h of fuel energy flow and 400 kW from the ERS-K."),
    (2027, "technical", "Flat ERS-K limits replace the speed curves with and without Overtake", "The ERS-K power used to propel the car is capped at 350 kW when Overtake is active in the Race or Sprint, and at 300 kW when it is not and during any power limited period in Qualifying and Sprint Qualifying, replacing the 2026 limits, which fell with car speed and reached zero at 345 km/h without Overtake and 355 km/h with it (Article C5.2.8, the 2027 Technical Regulations (Section C, issue 04)).", "Further limits for power limited periods, curves dependent on car speed among them, are set out in FIA-F1-DOC-111."),
    (2027, "technical", "Compression ratio measured hot", "The 16.0 limit on geometric compression ratio is measured with the Engine at 130 °C; in 2026 it was measured at ambient temperature until 31 May and at both ambient temperature and 130 °C from 1 June. Dead volumes connected to the combustion chamber, the pre-chamber included, are sealed before measurement and a fixed 1.2 is deducted from the measured ratio (Article C5.4.3, the 2027 Technical Regulations (Section C, issue 04)).", "Any component designed or functioning to raise the ratio beyond 16.0 in operating conditions remains prohibited, as it was from 1 June 2026."),
    (2027, "technical", "Damper behaviour constrained", "A suspension element's force-velocity or force-displacement characteristic may respond only to the relative velocity and distance between its nodes; a damper's force must tend to zero as its nodal velocity does, save for force from a permitted anti-cavitation spring, from end stops and from incidental effects such as hysteresis; above 8 mm/s and below 200 mm/s the damping force in one direction may be no more than ten times that in the other, roll dampers excepted; and no internal linkage may reach a remote body, nor a fluid channel be shaped to add an inertial effect (Article C10.4.3, the 2027 Technical Regulations (Section C, issue 04)).", "Each team shows its dampers comply by documenting them to the FIA under FIA-F1-DOC-001."),
    (2027, "sporting", "Race distance cut to 290 km", "A Race is the least number of complete laps exceeding 290 km, down from 305 km; Monaco stays at 260 km (Article B2.5.2, the 2027 Sporting Regulations (Section B, issue 01)).", ""),
    (2027, "sporting", "Race Session Cut-Off Time replaces the three-hour limit", "A suspension is no longer added to the two-hour period up to a three-hour total. Instead the leader is shown the end-of-session signal at the end of the lap after the one in which the Race Session Cut-Off Time, a time of day given in each Competition visa, is reached (Article B2.5.3b and Appendix B1, the 2027 Sporting Regulations (Section B, issue 01)).", "The two-hour limit on running from the start signal is unchanged (Article B2.5.3a)."),
    (2027, "sporting", "One pre-season test of four days", "Pre-Season Public Collective Testing becomes one test of four consecutive days, between 1 February and seven days before the first Competition, where 2026 had two tests of three days from 7 February; the 2026 Pre-Season Private Collective Testing in January is removed (Article B11.2.7, the 2027 Sporting Regulations (Section B, issue 01)).", ""),
    (2027, "sporting", "Fewer exceptions to the Restricted Periods", "Each Competitor's exceptions to the three Restricted Periods fall from six, five and four to five, four and three (Article B9.5.3, the 2027 Sporting Regulations (Section B, issue 01)).", ""),
    (2027, "sporting", "Additional power unit elements extended to 2027 and 2028", "The additional unit of each power unit element that each driver was permitted in 2026 is permitted in the 2027 and 2028 Championships too (Article B8.2.3a, the 2027 Sporting Regulations (Section B, issue 01)).", ""),
    (2028, "technical", "Further rises in fuel energy flow, ERS-K power and intake air pressure", "Fuel energy flow may reach 3,400 MJ/h, up from 3,150 MJ/h in 2027 (Article C5.2.3); the absolute electrical DC power of the ERS-K rises from 375 kW to 400 kW (C5.2.7); the Energy Store's state-of-charge window widens from 4.5 MJ to 5 MJ (C5.2.9); and the limit on engine intake air pressure rises from 5.0 barA to 5.5 barA (C5.3.2), all approved for 2028 in Appendix C7 of the 2027 Technical Regulations (Section C, issue 05).", "Each of the four limits also rose for 2027."),
    (2028, "technical", "Larger turbocharger wheels allowed", "Four upper limits on the turbocharger's wheels each rise by 5 mm: the compressor's exducer diameter to 115 mm and its axial length to 40 mm, and the turbine's inducer diameter to 105 mm and its axial length to 45 mm. The lower limits do not move (Article C5.3.5, approved for 2028 in Appendix C7 of the 2027 Technical Regulations (Section C, issue 05)).", ""),
    (2028, "technical", "Power unit minimum mass raised to 187 kg", "The minimum overall mass of the power unit rises from 185 kg to 187 kg (Article C5.5.2, approved for 2028 in Appendix C7 of the 2027 Technical Regulations (Section C, issue 05)).", ""),
    (2028, "safety", "Survival cell core replaced only by a structure at least as strong in shear", "In a homologated survival cell laminate built as a sandwich, the core may be replaced only by a structure whose through-thickness shear strength is equal or higher. The 2027 permissions to increase the core's density, and to add reinforcing structures and inserts within the core or replace it locally with them where the panel loses no mass, are removed (Article C12.3.1f, approved for 2028 in Appendix C7 of the 2027 Technical Regulations (Section C, issue 05)).", ""),
    (2028, "sporting", "Race distance returns to 305 km", "A Race is again the least number of complete laps exceeding 305 km, as in 2026, after 290 km in 2027; Monaco stays at 260 km (Article B2.5.2, approved for 2028 in Appendix B5 of the 2027 Sporting Regulations (Section B, issue 02)).", ""),
    (2028, "sporting", "Fewer exceptions to the Restricted Periods again", "Each Competitor's exceptions to the three Restricted Periods fall from five, four and three to four, three and two (Article B9.5.3, approved for 2028 in Appendix B5 of the 2027 Sporting Regulations (Section B, issue 02)).", ""),
]

# year, innovation, originator, description, legacy, banned_year
INNOVATIONS = [
    (1950, "Mid-engined layout (in embryo)", "Cooper", "Cooper's rear-engined 500 cc cars scaled up to Grand Prix racing by 1958-59.", "Universal from 1961; every F1 car since has had the engine behind the driver.", None),
    (1954, "Desmodromic valves and fuel injection", "Mercedes-Benz W196", "Positively closed valves and direct fuel injection derived from aero-engine work.", "Injection became universal; desmodromics did not.", None),
    (1962, "Monocoque chassis", "Lotus 25 (Colin Chapman)", "A stressed-skin aluminium tub replacing the spaceframe.", "Halved chassis weight and roughly trebled torsional stiffness. Now universal, in carbon fibre.", None),
    (1967, "The Cosworth DFV as a stressed member", "Lotus 49 / Cosworth", "The engine bolted directly to the rear of the monocoque and carried the suspension loads.", "Made the small independent constructor viable for two decades.", None),
    (1968, "Aerofoil wings", "Lotus and Ferrari", "Inverted aerofoils generating downforce.", "The single most important performance concept in the sport's history.", None),
    (1970, "Side-mounted radiators", "Lotus 72", "Radiators moved from the nose to the flanks, giving a wedge profile and cleaner front-end airflow.", "Standard layout ever since.", None),
    (1976, "Six-wheeled car", "Tyrrell P34", "Four small front wheels to cut frontal area while retaining braking and grip.", "Won the 1976 Swedish GP. Tyre development killed it; four-wheel cars mandated from 1983.", 1983),
    (1977, "Ground effect", "Lotus 78/79 (Peter Wright, Colin Chapman)", "Inverted-wing underbody profiles with sliding skirts sealing the low-pressure area.", "Transformed cornering speed. Banned in 1983, reintroduced in modified form in 2022.", 1983),
    (1977, "Turbocharging", "Renault RS01", "1.5 L forced-induction engine exploiting a long-ignored rule.", "Defined 1980s F1 and produced the highest power figures ever seen in the sport.", 1989),
    (1978, "Fan car", "Brabham BT46B (Gordon Murray)", "A fan at the tail drew on the air under the floor, which pulled the car down onto the track; Brabham's explanation for it was cooling.", "Won its only race, the 1978 Swedish GP, and was withdrawn under pressure.", 1978),
    (1981, "Carbon-fibre monocoque", "McLaren MP4/1 (John Barnard)", "The first F1 chassis made from carbon composite.", "Vastly stronger and lighter than aluminium; the foundation of modern survival-cell safety. Universal within four years.", None),
    (1989, "Semi-automatic gearbox", "Ferrari 640 (John Barnard)", "Electrohydraulic paddle-shift with no clutch pedal for upshifts.", "Universal by the mid-1990s.", None),
    (1992, "Active suspension", "Williams FW14B", "Computer-controlled hydraulic ride height maintaining optimum aerodynamic platform.", "Devastatingly effective; banned for 1994.", 1994),
    (1997, "Brake steer", "McLaren MP4/12", "A second brake pedal acting on one rear wheel to rotate the car.", "Banned once revealed, as a four-wheel-steering device.", 1998),
    (1998, "Mass damper", "Renault R25/R26", "A sprung mass in the nose damping tyre oscillation and stabilising the aerodynamic platform.", "Banned mid-2006 as a movable aerodynamic device.", 2006),
    (2003, "Twin-keel and zero-keel front suspension", "Various", "Front wishbone mounting philosophies to clean up airflow under the nose.", "Superseded by pull-rod and high-nose concepts.", None),
    (2009, "Double diffuser", "Brawn, Toyota, Williams", "A second-tier diffuser exploiting a gap in the wording of the 2009 rules.", "Effectively decided the 2009 championship; banned for 2011.", 2011),
    (2009, "KERS", "Multiple", "60 kW kinetic energy recovery under braking.", "The bridgehead to the hybrid era.", None),
    (2010, "F-duct", "McLaren MW23", "A driver-operated duct stalling the rear wing on the straights for less drag.", "Banned for 2011 as a movable aerodynamic device operated by the driver.", 2011),
    (2010, "Blown diffuser", "Red Bull RB6", "Exhaust gases routed into the diffuser to energise it, including off-throttle.", "Progressively restricted 2011-2013 through exhaust position rules.", 2014),
    (2011, "DRS", "FIA regulation", "Driver-adjustable rear wing within one second of the car ahead.", "Replaced by active aerodynamics and Overtake Mode in 2026.", 2026),
    (2014, "Split-turbo layout", "Mercedes PU106A", "Compressor at the front of the engine and turbine at the rear, joined by a shaft through the vee, with the MGU-H between them.", "Gave Mercedes a package advantage that took rivals several seasons to answer.", None),
    (2014, "Pre-chamber / jet ignition combustion", "Mercedes and others", "A small pre-combustion chamber igniting an ultra-lean main charge.", "Took thermal efficiency past 50%, roughly double a typical road petrol engine.", None),
    (2017, "Bargeboard complexity", "Multiple", "Elaborate flow-conditioning structures ahead of the sidepods.", "Largely legislated away for 2022 to reduce wake sensitivity.", 2022),
    (2020, "DAS (dual-axis steering)", "Mercedes W11", "Pushing and pulling the steering column altered front wheel toe on the move.", "Legal in 2020, explicitly banned for 2021.", 2021),
    (2022, "Zero-sidepod concept", "Mercedes W13", "A radical narrow-sidepod interpretation of the ground-effect rules.", "Abandoned after two seasons; a rare example of a distinctive concept that simply did not work.", None),
]

# year, milestone, trigger_event, description
SAFETY = [
    (1961, "Fuel and crowd control questions raised", "Von Trips's Monza crash killing 15 spectators", "Spectator placement began to be treated as a design problem rather than a local matter."),
    (1967, "Grand Prix Drivers' Association reactivated", "Rising fatality rate", "Jackie Stewart's campaign for barriers, run-off, medical facilities and marshalling standards begins in earnest."),
    (1968, "Full-face helmets and rollover bars", "Multiple fatalities including Clark, Spence, Schlesser and Bandini", "Rollover protection specified; full-face helmets adopted."),
    (1970, "Bag fuel tanks and deformable structures", "Fire deaths through the 1960s", "Self-sealing fuel cells became mandatory."),
    (1972, "Six-point harnesses and onboard extinguishers", None, "Standardised restraint and fire suppression."),
    (1973, "Deformable side structures", "Roger Williamson's death in a fire at Zandvoort with no marshal intervention", "Marshalling and fire-crew standards overhauled alongside the car rules."),
    (1977, "Permanent medical car and travelling medical delegate", "Tom Pryce's death at Kyalami", "Professor Sid Watkins appointed in 1978; a doctor now travels with the championship."),
    (1978, "Standardised race-start procedure and medical helicopter", "Ronnie Peterson's death after a delayed extraction at Monza", "A helicopter capable of flying must be on site or the race does not start."),
    (1981, "Survival cell strength test", None, "Minimum crash structure ahead of the driver's feet."),
    (1985, "Frontal crash test introduced", None, "Cars had to pass a static and then dynamic impact test to be eligible."),
    (1988, "Driver's feet behind the front axle line", None, "Ended the practice of pedals ahead of the front wheels."),
    (1994, "Comprehensive post-Imola overhaul", "Deaths of Senna and Ratzenberger, injuries to Wendlinger, Barrichello and Lehto", "Immediate aerodynamic cuts, then a multi-year programme: higher cockpit sides, larger cockpit template, wheel tethers, stronger side impact structures, and the FIA Institute's crash-research programme."),
    (1996, "Raised cockpit sides", None, "Head and neck protection around the cockpit rim."),
    (1997, "Wheel tethers", "Wheels leaving cars in accidents", "Tethers to retain wheels; strengthened repeatedly since, with double tethers from 2011."),
    (1999, "Higher cockpit sides and headrest energy absorption", None, ""),
    (2003, "HANS device mandated", "Basilar skull fractures in motorsport worldwide", "Head and neck support tethering the helmet to the shoulders; the single most effective driver-protection device of its generation."),
    (2005, "Stronger side-impact and rear-impact structures", None, ""),
    (2009, "Zylon anti-penetration visor panel", "Felipe Massa struck by a loose spring at the Hungaroring; Henry Surtees killed in F2", "A ballistic strip added to helmet visors."),
    (2011, "Double wheel tethers", None, ""),
    (2014, "Virtual Safety Car and closed pit-lane research", "Jules Bianchi's accident at Suzuka", "VSC introduced for 2015; the accident also began the closed-cockpit research programme."),
    (2015, "Standardised recovery-vehicle procedures", "Bianchi", "Recovery vehicles may not be on track without VSC or safety car."),
    (2018, "Halo", "Bianchi's death and the Justin Wilson and Henry Surtees fatalities in other categories", "A titanium structure withstanding 12 tonnes, roughly the weight of a London bus. Credited with saving lives at Spa 2018, Bahrain 2020 and Silverstone 2022."),
    (2019, "Stronger chassis and higher-load survival cell", None, "Front and side impact loads increased substantially."),
    (2021, "Roll hoop load test increase", None, "Preceded further increases after Zhou Guanyu's 2022 Silverstone crash, in which the roll hoop failed."),
    (2022, "Aeroscreen research and roll-hoop redesign", "Zhou Guanyu's inverted crash at Silverstone", "Roll-hoop homologation revised to eliminate pointed designs that could dig into the surface."),
    (2026, "Roll-hoop vertical test raised to 20 g", None, "Up from 16 g, alongside a two-stage nose-cone concept in the 2026 framework."),
]

# ---------------------------------------------------------------------
# Numeric limits the regulations impose on every car in a season.
#
# These exist as a table of their own for one reason. Modern Formula One
# cars are documented far more thinly than historic ones: current-era
# specifications are competitive secrets, and most "weight" quoted for a
# recent car is simply that season's regulation minimum. The 2026 figures in
# circulation - 768 kg, a 3,400 mm wheelbase, 1,900 mm of width - are limits
# in the rules, not measurements of any particular car.
#
# Putting one of them in a per-car field would be inference presented as
# fact, which is the failure this project has already hit twice. So a
# regulation limit is stored here, where it applies to the whole grid, and
# tools/wikispec_fetch.py drops a harvested car figure that merely restates
# one. A car field left NULL means the car's own figure is not established.
#
# A row covers from_year..to_year inclusive. `to_year` is set ONLY where the
# source records the next change; where it does not, the row covers the one
# year it was stated for and stops. Carrying a value forward across a change
# the source does not mention would invent a limit. That is why the series
# has holes - 1989-2003, 2005-2009, 2011-2012, 2015-2016, 2018-2023 - and
# the holes are the honest shape of what has been established, not an
# oversight.
#
# `source` holds one document, and a span can rest on more than one. The
# weekend rows are the case: each was read in every season's own Sporting
# Regulations across its span, the row stores the first of those issues, and
# the rest are named in `_SPORT`, `_SPORT_EARLIER` and `_SPORT_ARCHIVED` below
# and by article in the row's note. The first issue alone does not state the
# later years.
#
# from_year, to_year, field, value, unit, note, confidence, source
# ---------------------------------------------------------------------
_HFOR = "https://en.wikipedia.org/wiki/History_of_Formula_One_regulations"
_FIA2026 = "https://www.fia.com/regulations/formula-1"

# The FIA Financial Regulations, one issue per reporting year. Each states the
# cap for its own year in Article 2 - "in the event that N Competitions take
# place ... US Dollars X" - with the per-Competition adjustment beside it. The
# figures below were read from these documents, not from a summary of them.
_FIN = {
    2021: "https://www.fia.com/sites/default/files/formula_1_-_financial_regulations_-_2021_-_iss_8_-_2021-10-15.pdf",
    2022: "https://www.fia.com/sites/default/files/fia_formula_1_financial_regulations_iss.12.pdf",
    2023: "https://www.fia.com/sites/default/files/fia_formula_1_financial_regulations_-_issue_18_-_2023-12-06.pdf",
    2024: "https://www.fia.com/sites/default/files/fia_formula_1_financial_regulations_-_issue_22_-_2024-12-11.pdf",
    2025: "https://www.fia.com/system/files/documents/2025_fia_formula_1_financial_regulations_-_issue_25_-_2025-07-31.pdf",
    2026: "https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_d_financial_-_f1_teams_-_iss_07_-_2026-06-25.pdf",
}

# The FIA Sporting Regulations, read for the weekend's limits. Every year
# inside a weekend row's span was read in that season's own issue, so a span is
# a run of issues that agree, not a value carried across years nobody read.
# `_SPORT` is the last issue of each season the FIA's own archive page lists,
# from 2018, where that page begins, to the current 2026 issue. The 2025 rows
# came first; their review caught a first cut that cited 30.5 for the tyre
# allocation and merged the stewards' separate power into the 107% rule.
_SPORT = {
    2018: "https://www.fia.com/sites/default/files/1-2018_sporting_regulations_2018-07-17.pdf",
    2019: "https://www.fia.com/sites/default/files/2019_sporting_regulations_-_2019-03-12.pdf",
    2020: "https://www.fia.com/sites/default/files/2020_formula_1_sporting_regulations_-_iss_14_-_2020-11-23.pdf",
    2021: "https://www.fia.com/sites/default/files/2021_formula_1_sporting_regulations_-_iss_13_-_2021-12-08.pdf",
    2022: "https://www.fia.com/sites/default/files/fia_2022_formula_1_sporting_regulations_-_issue_9_-_2022-10-19_0.pdf",
    2023: "https://www.fia.com/sites/default/files/fia_2023_formula_1_sporting_regulations_-_issue_8_-_2023-12-06_0.pdf",
    2024: "https://www.fia.com/sites/default/files/fia_2024_formula_1_sporting_regulations_-_issue_7_-_2024-07-31.pdf",
    2025: "https://www.fia.com/system/files/documents/fia_2025_formula_1_sporting_regulations_-_issue_5_-_2025-04-30.pdf",
    2026: "https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_b_sporting_-_iss_08_-_2026-08-05_7.pdf",
}

# The issues before 2018, which that page does not list (WK-07, #642). Each is
# the issue named, not necessarily the season's last.
#
# `_SPORT_EARLIER` the FIA still serves, from fia.com or from its older
# document server.
_SPORT_EARLIER = {
    2007: "https://argent.fia.com/web/fia-public.nsf/1754DB4574B7A2C0C1257329003642F0/$FILE/2007-F1-SPORTING_REG_13-07-2007.pdf",
    2008: "https://argent.fia.com/web/fia-public.nsf/475632E46002BEDAC125744F004312F4/$FILE/F1.SPORTING.REGULATIONS.19-05-2008.pdf",
    2009: "https://argent.fia.com/web/fia-public.nsf/0F0F8C66C7F4661DC125753C0056E87E/$FILE/1-2009%20F1%20SPORTING%20REGULATIONS%2012-12-2008.pdf",
    2010: "https://argent.fia.com/web/fia-public.nsf/65EE8F15945D0941C12576C7005308AE/$FILE/1-2010%20SPORTING%20REGULATIONS%2023-06-2010.pdf",
    2011: "https://argent.fia.com/web/fia-public.nsf/9A195FD4A47DA4E1C12577F8004AA63E/$FILE/1-2011%20SPORTING%20REGULATIONS%2010-12-2010.pdf",
    2012: "https://argent.fia.com/web/fia-public.nsf/FE4C9612DB18AD8BC125797B00344B65/$FILE/1-2012%20SPORTING%20REGULATIONS%2007-12-2011.pdf",
    2013: "https://argent.fia.com/web/fia-public.nsf/25823CA4432F6548C1257A85005177ED/$FILE/2013%20SPORTING%20REGULATIONS.pdf",
    2014: "https://www.fia.com/sites/default/files/regulation/file/1-2014%20SPORTING%20REGULATIONS%202014-02-28.pdf",
    2015: "https://www.fia.com/sites/default/files/regulation/file/2015%20SPORTING%20REGULATIONS%202014-12-03.pdf",
    2016: "https://www.fia.com/file/40714/download/14519",
    2017: "https://www.fia.com/file/54256/download/18381",
}
# `_SPORT_ARCHIVED` the FIA published on fia.com and has since taken down, read
# in the Internet Archive's copy of the FIA's own page; a copy on anybody
# else's site is not read. The key is the season, or the season and the issue
# where the season has two because qualifying changed inside it. 2002 is the
# French text: no capture found of the English file holds it. No capture found
# holds a 1999 issue - the page's address is archived with 1998's text and
# with 2000's - nor one before 1997's, so those seasons are holes: known_gaps
# #26.
_SPORT_ARCHIVED = {
    1997: "https://web.archive.org/web/19970510190234/http://www.fia.com/regle/reg_spt/f197a.htm",
    1998: "https://web.archive.org/web/19980214231818/http://www3.fia.com/regle/reg_spt/F1spt-a.htm",
    2000: "https://web.archive.org/web/20001205154600/http://www.fia.com/regle/reg_spt/F1spt-a.htm",
    2001: "https://web.archive.org/web/20020124214337/http://www.fia.com/regle/REG_SPT/F1-Reglement-Sportif-a.pdf",
    2002: "https://web.archive.org/web/20030318054725/http://www.fia.com/Reglements-sportifs/2002%20F1%20R%E8glement%20Sportif.pdf",
    2003: "https://web.archive.org/web/20030403070115/http://www.fia.com/Regle/REG_SPT/2003%20F1%20Sporting%20Regulations%2019-03-2003.pdf",
    2004: "https://web.archive.org/web/20050119232202/http://www.fia.com/resources/documents/1195189551__F1_Sport_Reg_a.pdf",
    (2005, "15 December 2004"): "https://web.archive.org/web/20050111092503/http://www.fia.com/resources/documents/1929919630__2005F1SportingRegulations_a.pdf",
    (2005, "25 May 2005"): "https://web.archive.org/web/20051003225655/http://www.fia.com/resources/documents/1929919630__2005F1SportingRegulations_a.pdf",
    2006: "https://web.archive.org/web/20051126132851/http://www.fia.com/resources/documents/548514743__2006_F1_SPORTING_REGULATIONS.pdf",
    (2016, "11 March 2016"): "https://web.archive.org/web/20160316052942/http://www.fia.com/file/39240/download?token=OMe7pg3R",
}

# The FIA Technical Regulations, read for the minimum weight in Article 4.1,
# for the seasons whose limit a car's weight was withdrawn against (2010 and
# 2014 on PM-13, 2020 and 2023 on PM-77, 2005 on PM-78, 2021 on PM-82). Each
# row covers its one season, because only that season's issue was read. 2005's
# is the Internet Archive's copy of the FIA's own address, as _SPORT_ARCHIVED's
# are; the FIA's index of regulations dated the file 1 January 2005.
_TECH = {
    2005: "https://web.archive.org/web/20050119235821/http://www.fia.com/resources/documents/1368441606__2005F1TechnicalRegulations.pdf",
    2010: "https://argent.fia.com/web/fia-public.nsf/4ADA53A7369DCE8EC12576C700535E67/$FILE/1-2010%20TECHNICAL%20REGULATIONS%2023-06-2010.pdf",
    2014: "https://www.fia.com/sites/default/files/regulation/file/1-2014%20TECHNICAL%20REGULATIONS%202014-01-23.pdf",
    2020: "https://www.fia.com/sites/default/files/2020_formula_1_technical_regulations_-_iss_5_-_2020-06-19_1.pdf",
    2021: "https://www.fia.com/sites/default/files/2021_formula_1_technical_regulations_-_iss_10_-_2021-06-28.pdf",
    2023: "https://www.fia.com/sites/default/files/fia_2023_formula_1_technical_regulations_-_issue_7_-_2023-08-31.pdf",
}

REGULATION_LIMITS = [
    (1961, 1965, "minimum_weight_kg", 450.0, "kg",
     "The first minimum weight in Formula One; there was none before 1961.",
     "reference", _HFOR),
    (1966, 1969, "minimum_weight_kg", 500.0, "kg",
     "Raised with the 3.0-litre formula.", "reference", _HFOR),
    (1970, 1971, "minimum_weight_kg", 530.0, "kg",
     "Raised alongside mandatory bladder fuel cells.", "reference", _HFOR),
    (1972, 1972, "minimum_weight_kg", 550.0, "kg",
     "Raised alongside safety foam in the fuel tanks.", "reference", _HFOR),
    (1973, 1980, "minimum_weight_kg", 575.0, "kg",
     "Raised with the mandatory crushable structure around the fuel tanks. "
     "The 1980 regulations restate it unchanged, which is what bounds this "
     "row rather than an assumption that nothing happened in between.",
     "reference", _HFOR),
    (1981, 1981, "minimum_weight_kg", 585.0, "kg",
     "Raised with the survival cell extending to the driver's feet.",
     "reference", _HFOR),
    (1982, 1982, "minimum_weight_kg", 580.0, "kg",
     "Reduced when rigid skirts were legalised.", "reference", _HFOR),
    (1983, 1986, "minimum_weight_kg", 540.0, "kg",
     "Reduced when ground-effect undertrays were outlawed.",
     "reference", _HFOR),
    (1987, 1987, "minimum_weight_kg", 500.0, "kg",
     "Reduced when naturally aspirated engines were re-allowed at 3,500 cc.",
     "reference", _HFOR),
    (1988, 1988, "minimum_weight_kg", 540.0, "kg",
     "Raised with the mandatory static crash test. The next change this "
     "source records is 2004, so the row stops here rather than carry a "
     "1988 figure through the 1990s.", "reference", _HFOR),
    (2004, 2004, "minimum_weight_kg", 605.0, "kg",
     "605 kg in qualifying, and not below 600 kg at any other time, "
     "including driver and fuel.", "reference", _HFOR),
    (2013, 2013, "minimum_weight_kg", 642.0, "kg",
     "The last year of the V8 formula. The hybrid rules raised it again for "
     "2014; this source does not give that figure, so the row stops here.",
     "reference", _HFOR),
    (2017, 2017, "minimum_weight_kg", 728.0, "kg",
     "Raised with the wider car and wider tyres.", "reference", _HFOR),
    (2024, 2024, "minimum_weight_kg", 798.0, "kg",
     "Recorded only because the 2025 change is stated as an increase FROM "
     "798 kg, which fixes the 2024 figure.", "reference", _HFOR),
    (2025, 2025, "minimum_weight_kg", 800.0, "kg",
     "Raised by 2 kg for the higher driver allowance and 5 kg for the "
     "mandated driver cooling system.", "reference", _HFOR),
    (2026, 2026, "minimum_weight_kg", 768.0, "kg",
     "The first deliberate weight reduction in decades: 722 kg of car and "
     "driver plus 46 kg of estimated tyre mass in the FIA overview. Every "
     "2026 car will be built to this number, so it says nothing about any "
     "one of them.", "reference", _FIA2026),

    (2017, 2025, "maximum_width_mm", 2000.0, "mm",
     "Widened from 1,800 mm for 2017; reduced again for 2026, which is what "
     "bounds this row.", "reference", _HFOR),
    (2026, 2026, "maximum_width_mm", 1900.0, "mm",
     "Part of the 2026 reduction in car size.", "reference", _FIA2026),
    (2026, 2026, "maximum_wheelbase_mm", 3400.0, "mm",
     "The first wheelbase cap in the modern rules. A 2026 car quoted at "
     "3,400 mm is being quoted the rule.", "reference", _FIA2026),

    # The cost cap. The headline figure is for a reporting year with the
    # stated number of Competitions; the second field is what each Competition
    # above or below that number adds or removes. The 2026 figure is not
    # comparable with 2025's on its face - the 2026 regulations were rewritten
    # as Section D of a single rulebook - so the two are separate rows rather
    # than one span with a note. 2027 is a row of its own for the same kind of
    # reason: Section D's Article D4.1.2 sets the same figures for every
    # reporting year, but its Indexation (Appendix D1) does not reach 2026 and
    # applies from the year ending 31 December 2027. Every figure here is the
    # one the regulations state before Indexation; the indexed figures are
    # known_gaps #16.
    (2021, 2021, "cost_cap_usd", 145_000_000.0, "USD",
     "For a 21-Competition reporting year (FIA Financial Regulations 2021, "
     "issue 8).", "reference", _FIN[2021]),
    (2022, 2022, "cost_cap_usd", 140_000_000.0, "USD",
     "For a 21-Competition reporting year (issue 12).", "reference", _FIN[2022]),
    (2023, 2025, "cost_cap_usd", 135_000_000.0, "USD",
     "For a 21-Competition reporting year, before Indexation. Issue 18 sets "
     "it for 2023 'and each subsequent' year; issues 22 and 25 restate it "
     "for 2024 and 2025.",
     "reference", _FIN[2023]),
    (2026, 2026, "cost_cap_usd", 215_000_000.0, "USD",
     "For a reporting year of 24 Competitions or fewer, under the 2026 "
     "Financial Regulations (Section D, issue 07).", "reference", _FIN[2026]),
    (2027, 2027, "cost_cap_usd", 215_000_000.0, "USD",
     "For a reporting year of 24 Competitions or fewer, before Indexation: "
     "Article D4.1.2 of the 2026 Financial Regulations (Section D, issue 07) "
     "adjusts it by the 2026 inflation rate, or by the rate to 30 June 2027 "
     "where that exceeds it by two points or more, as the Cost Cap "
     "Administration communicates them. The adjusted figure is not held here.",
     "reference", _FIN[2026]),
    (2021, 2022, "cost_cap_per_competition_usd", 1_200_000.0, "USD",
     "Added or removed for each Competition above or below 21 (issue 8 "
     "states it for 2021 and 2022).", "reference", _FIN[2021]),
    (2023, 2025, "cost_cap_per_competition_usd", 1_800_000.0, "USD",
     "Added or removed for each Competition above or below 21.", "reference",
     _FIN[2025]),
    (2026, 2026, "cost_cap_per_competition_usd", 1_800_000.0, "USD",
     "Added for each Competition above 24.", "reference", _FIN[2026]),
    (2027, 2027, "cost_cap_per_competition_usd", 1_800_000.0, "USD",
     "Added for each Competition above 24, before Indexation (Article "
     "D4.1.2, issue 07).", "reference", _FIN[2026]),

    # The weekend's limits, from the Sporting Regulations, 1997 to 2026. A
    # "Competition" is the FIA's word for a Grand Prix weekend; until the 2022
    # issue it was "Event". A span runs while the issues read agree on the
    # figure and cites the first of them; a note names what the later issues
    # added around it. 2026 is a row of its own for each limit, as it is for
    # the cost cap: the 2026 rules were rewritten as Section B of a single
    # rulebook, so a figure there is not the earlier one restated.
    (2014, 2025, "tyre_sets_dry_per_competition", 13.0, "sets",
     "Per driver per Event (Article 25.2(a) of the 2014 and 2015 issues, "
     "24.2(a) of the 2016 to 2021 issues) and per Competition (Article 30.2(a) from 2022), where no sprint is "
     "scheduled and no additional tyres are made available. The 2014 and "
     "2015 issues, like the two before them, allow one set more where the "
     "tyre supplier recommends it. Throughout, two sets of an extra "
     "specification may also be given out for evaluation. The later "
     "issues add the exceptions: twelve where sprint qualifying (from 2022 a sprint "
     "session) is scheduled, from 2021; twelve where additional tyres are "
     "made available under Article 30.1(a)(iii), from 2022; eleven where an "
     "Alternative Tyre Allocation is scheduled, in the 2023 issue only.",
     "reference", _SPORT_EARLIER[2014]),
    (2026, 2026, "tyre_sets_dry_per_competition", 13.0, "sets",
     "Per driver at a Standard Format Competition; twelve at an Alternative "
     "Format Competition (one with a sprint) and twelve at a Standard Format "
     "Competition with In-Competition Tyre Testing (Article B6.3.4).",
     "reference", _SPORT[2026]),
    (2005, 2023, "tyre_sets_intermediate_per_competition", 4.0, "sets",
     "Per driver per Event (Article 74(a) in 2005, 75(a) in 2006, 25.3 in "
     "2007, 25.2 from 2008 to 2015, 24.2(a) from 2016 to 2021) and per "
     "Competition (Article 30.2(a) of the 2022 and 2023 issues), at every "
     "format. The 2005 to 2009 issues call this tyre the wet-weather tyre, "
     "beside a separate extreme-weather one. The 2012 to 2023 issues add one "
     "set where the first or second practice session is declared wet: for "
     "all drivers to 2017, and from 2018 for those who used intermediates in "
     "either. From 2017, where neither is but the third is judged likely to "
     "be, every driver gets one; from 2021 weekends with a sprint have "
     "conditions of their own. The 2024 issue raised the limit to five.",
     "reference", _SPORT_ARCHIVED[2005, "15 December 2004"]),
    (2024, 2025, "tyre_sets_intermediate_per_competition", 5.0, "sets",
     "Per driver per Competition (Article 30.2(a)); the 2025 issue restates "
     "it. Only a weekend with a sprint can add a set, one at most, for a "
     "driver who used intermediates in a wet P1 or sprint qualifying, or in "
     "the sprint (Article 30.5(f)).", "reference", _SPORT[2024]),
    (2026, 2026, "tyre_sets_intermediate_per_competition", 5.0, "sets",
     "Per driver per Competition at every format (Article B6.3.4). At an "
     "Alternative Format Competition one additional set is made available "
     "to a driver who used intermediates in a wet FP1 or Sprint Qualifying, "
     "or in the Sprint (Article B6.3.9b).", "reference", _SPORT[2026]),
    (2005, 2023, "tyre_sets_wet_per_competition", 3.0, "sets",
     "Per driver per Event and per Competition, in the same articles as the "
     "intermediate limit, at every format. The 2005 to 2009 issues call this "
     "tyre the extreme-weather tyre. The 2024 issue cut it to two.",
     "reference", _SPORT_ARCHIVED[2005, "15 December 2004"]),
    (2024, 2025, "tyre_sets_wet_per_competition", 2.0, "sets",
     "Per driver per Competition (Article 30.2(a)). The 2025 issue makes it "
     "three at Monaco; the 2024 issue has no exception.",
     "reference", _SPORT[2024]),
    (2026, 2026, "tyre_sets_wet_per_competition", 2.0, "sets",
     "Per driver per Competition at every format, Monaco included: the 2026 "
     "issue carries no Monaco exception (Article B6.3.4).",
     "reference", _SPORT[2026]),
    (2000, 2025, "classification_min_distance_pct", 90.0, "%",
     "A car that has covered less than 90% of the winner's laps, rounded "
     "down to whole laps, is not classified: Article 168 of the 2000 to 2002 "
     "issues, 166 in 2003, 178 in 2004, 159 in 2005 and 2006; 45.2 from 2007 "
     "to 2020, but 46.2 in 2015; 55.2 for the race and 54.2 for sprint qualifying in "
     "2021; 62.2 for the race and 61.2 for the sprint from 2022.",
     "reference", _SPORT_ARCHIVED[2000]),
    (2026, 2026, "classification_min_distance_pct", 90.0, "%",
     "The same rule for the Race (Article B2.5.5b) and the Sprint (Article "
     "B2.3.5b).", "reference", _SPORT[2026]),
    (2018, 2022, "qualifying_107_pct", 107.0, "%",
     "A driver knocked out in Q1 is barred from the race if their best lap "
     "there was more than 107% of the session's fastest, or they set no time "
     "at all, unless the track was declared wet; in exceptional "
     "circumstances the stewards can still admit them. Article 35.1 of the 2018 to "
     "2020 issues; 36.2 in 2021, where 35.2 also bars such a driver from "
     "sprint qualifying; 42.2 for the race and 41.2 for the sprint in 2022, "
     "whose Article 39.3(b)(i) also declares the driver unclassified.",
     "reference", _SPORT[2018]),
    (2023, 2025, "qualifying_107_pct", 107.0, "%",
     "A driver knocked out in Q1 or SQ1 with a best lap more than 107% of "
     "that session's fastest is left unclassified, unless the Race Director "
     "had declared the track wet (Article 39.4(c)(i) in 2023, 39.4(b)(i) in "
     "2024 and 2025). Whether an unclassified driver takes "
     "part in the rest of the Competition is a separate decision for the "
     "stewards; the bar on starting the race that the 2018 to 2022 issues "
     "carried is gone.", "reference", _SPORT[2023]),
    (2026, 2026, "qualifying_107_pct", 107.0, "%",
     "The same rule for Q1 (Article B2.4.3b.i) and SQ1 (Article "
     "B2.2.3b.i), with participation in the rest of the Competition still "
     "left to the stewards.", "reference", _SPORT[2026]),

    # Four seasons of the minimum weight read from the FIA's own Technical
    # Regulations (_TECH above). They sit at the end of the list rather than
    # among the other weight rows so that no row before them is renumbered:
    # a row's id is its place in this list. The view orders them by season.
    (2010, 2010, "minimum_weight_kg", 620.0, "kg",
     "The weight of the car with the driver in his racing apparel, at all "
     "times during the Event (Articles 1.9 and 4.1 of the 2010 Technical "
     "Regulations, 23 June 2010).", "reference", _TECH[2010]),
    (2014, 2014, "minimum_weight_kg", 691.0, "kg",
     "Car and driver, without fuel, at all times during the Event (Articles "
     "1.9 and 4.1 of the 2014 Technical Regulations, 23 January 2014). The "
     "first year of the hybrid power units.", "reference", _TECH[2014]),
    (2020, 2020, "minimum_weight_kg", 746.0, "kg",
     "Car and driver, without fuel, at all times during the Event (Articles "
     "1.9 and 4.1 of the 2020 Technical Regulations, issue 5, 19 June "
     "2020).", "reference", _TECH[2020]),
    (2023, 2023, "minimum_weight_kg", 798.0, "kg",
     "Car and driver, without fuel, at all times during the Competition; "
     "the 2023 issue calls it the minimum mass (Articles 2.4 and 4.1 of the "
     "2023 Technical Regulations, issue 7, 31 August 2023).",
     "reference", _TECH[2023]),

    # The weekend's limits as the issues before 2018 set them, where they do
    # not run on into a row above (WK-07, #642). At the end for the same
    # reason: no row's id moves.
    (2005, 2005, "tyre_sets_dry_per_competition", 4.0, "sets",
     "Per driver per Event (Article 74(a)), in the season when one set had to "
     "last qualifying and the race. The issues read before 2005 count single "
     "tyres instead of sets, and limit wet-weather tyres without an "
     "intermediate, so no row is written from them.",
     "reference", _SPORT_ARCHIVED[2005, "15 December 2004"]),
    (2006, 2006, "tyre_sets_dry_per_competition", 7.0, "sets",
     "Per driver per Event (Article 75(a)).",
     "reference", _SPORT_ARCHIVED[2006]),
    (2007, 2009, "tyre_sets_dry_per_competition", 14.0, "sets",
     "Per driver per Event (Article 25.3 in 2007, 25.2 in 2008 and 2009).",
     "reference", _SPORT_EARLIER[2007]),
    (2010, 2013, "tyre_sets_dry_per_competition", 11.0, "sets",
     "Per driver per Event, six of the prime specification and five of the "
     "option (Article 25.2). The 2012 and 2013 issues allow one set more "
     "where the tyre supplier recommends it.",
     "reference", _SPORT_EARLIER[2010]),
    (1997, 1998, "classification_min_distance_pct", 90.0, "%",
     "A car that has covered less than 90% of the winner's laps, rounded "
     "down to whole laps, is not classified (Article 171 of both issues). No "
     "1999 issue was found, so the row stops at 1998.",
     "reference", _SPORT_ARCHIVED[1997]),
    (1997, 1998, "qualifying_107_pct", 107.0, "%",
     "A driver whose best qualifying lap was more than 107% of the pole "
     "position time could not take part in the race, unless the stewards "
     "accepted exceptional circumstances (Article 134 of both issues). No "
     "1999 issue was found, so the row stops at 1998.",
     "reference", _SPORT_ARCHIVED[1997]),
    (2000, 2002, "qualifying_107_pct", 107.0, "%",
     "The same limit against the pole position time, which now barred the "
     "driver from the warm-up as well as the race; in exceptional "
     "circumstances the stewards could still admit the car (Article 131 of "
     "all three issues). The issues read from 2003 to 2010 have no 107% "
     "limit.", "reference", _SPORT_ARCHIVED[2000]),
    (2011, 2017, "qualifying_107_pct", 107.0, "%",
     "The limit's return, now measured against the fastest time in Q1: a "
     "driver outside it there could not take part in the race, though in "
     "exceptional circumstances the stewards could admit the car. From 2012 "
     "it also caught a driver who set no time. Article 36.3 in 2011, 36.1 "
     "from 2012 to 2015, 35.1 in 2016 and 2017. None of these issues lifts "
     "it on a wet track, as the 2018 issue does.",
     "reference", _SPORT_EARLIER[2011]),

    # Two more seasons of the minimum weight, read as the four above were
    # (PM-78, PM-82), and at the end for the same reason.
    (2005, 2005, "minimum_weight_kg", 605.0, "kg",
     "The figure for qualifying, as in 2004; at every other time of the Event "
     "the minimum was 600 kg (Article 4.1 of the 2005 Technical "
     "Regulations).", "reference", _TECH[2005]),
    (2021, 2021, "minimum_weight_kg", 752.0, "kg",
     "Car and driver, without fuel, at all times during the Event (Articles "
     "1.9 and 4.1 of the 2021 Technical Regulations, issue 10, 28 June "
     "2021).", "reference", _TECH[2021]),
]


# supplier, from_year, to_year, exclusive, notes
TYRES = [
    ("Pirelli", 1950, 1958, 0, "Present at the championship's founding."),
    ("Dunlop", 1950, 1970, 0, "Dominant through the late 1950s and 1960s."),
    ("Englebert", 1950, 1958, 0, "Belgian supplier, closely associated with Ferrari."),
    ("Firestone", 1950, 1974, 0, "Present at Indianapolis from the start and in Grand Prix racing from 1966."),
    ("Goodyear", 1959, 1998, 0, "The most successful tyre supplier in the sport's history; sole supplier 1988-1996 apart from Pirelli's brief return."),
    ("Michelin", 1977, 2006, 0, "Introduced radial tyres to F1 in 1977. Withdrew after the 2005 Indianapolis failure and the 2006 season."),
    ("Pirelli", 1981, 1991, 0, "Second spell."),
    ("Bridgestone", 1997, 2010, 0, "Sole supplier 2007-2010 after Michelin's withdrawal."),
    ("Pirelli", 2011, None, 1, "Sole supplier since 2011, contracted to design deliberately high-degradation tyres to generate strategic variation."),
]

# from_year, to_year, scoring, scale, win_points, fastest_lap,
# fastest_lap_points, dropped_scores, notes
#
# `scale` is the scoring rule itself as numbers: the points for first, second,
# third and on down to the last place paid (DA-08). Its length is how far down
# the order the system paid, which is what lets the build write 0 - not NULL -
# for a classified finisher below that line: the rule paid them nothing, and
# a blank would say nobody knows. verify.py holds it to the sentence beside
# it figure by figure, and to the "top n" the sentence ends on.
#
# `win_points` and `fastest_lap_points` are the same rule as the prose beside
# them, written as numbers so a query can add them up: known_gaps #12 records
# that the clinching round and the title permutations are computable from
# `standings` and `points_systems` "once the per-season maximum-points rule is
# written down", and this is that rule written down. They are not a second
# source: verify.py holds `win_points` to the leading figure of `scoring` and
# `fastest_lap_points` to whether `fastest_lap` names a rule at all, so the
# number and the sentence cannot drift apart.
TOP_TEN = (25, 18, 15, 12, 10, 8, 6, 4, 2, 1)

# What `fastest_lap` and `dropped_scores` say where a system had no such rule
# (DA-18). Until then they said the string 'None', beside a SQL NULL on the
# sprint rows for the same absence: two spellings of one fact in one column,
# one of them the value this database reserves for *not established*. That
# there was no fastest-lap point, or that every result counted, is
# established, so it is said in words, on every row it is true of, sprint rows
# included. verify.py holds `fastest_lap_points` to the first, and the season
# page's title arithmetic runs only on the second.
NO_FASTEST_LAP = "No point"
EVERY_RESULT_COUNTS = "Every result counts"

POINTS = [
    (1950, 1959, "8-6-4-3-2 to the top five", (8, 6, 4, 3, 2), 8, "1 point, shared equally if tied", 1, "Best 4 of 7 (1950), varying through the decade",
     "Shared drives split the points equally between the drivers involved."),
    (1960, 1960, "8-6-4-3-2-1 to the top six", (8, 6, 4, 3, 2, 1), 8, NO_FASTEST_LAP, 0, "Best 6 of 10", "The fastest-lap point was dropped."),
    (1961, 1990, "9-6-4-3-2-1 to the top six", (9, 6, 4, 3, 2, 1), 9, NO_FASTEST_LAP, 0, "Varied: typically best n from each half of the season",
     "The long-running classic system. Dropped scores caused several championships to be decided on net rather than gross points, notably 1988."),
    (1991, 2002, "10-6-4-3-2-1 to the top six", (10, 6, 4, 3, 2, 1), 10, NO_FASTEST_LAP, 0, EVERY_RESULT_COUNTS, "The win was revalued to discourage points-accumulation racing."),
    (2003, 2009, "10-8-6-5-4-3-2-1 to the top eight", (10, 8, 6, 5, 4, 3, 2, 1), 10, NO_FASTEST_LAP, 0, EVERY_RESULT_COUNTS, "Widened deliberately to reduce Ferrari's dominance."),
    (2010, 2018, "25-18-15-12-10-8-6-4-2-1 to the top ten", TOP_TEN, 25, NO_FASTEST_LAP, 0, EVERY_RESULT_COUNTS, "Introduced with the expansion to 24 cars."),
    (2019, 2024, "25-18-15-12-10-8-6-4-2-1 to the top ten", TOP_TEN, 25, "1 point for fastest lap if classified in the top ten", 1, EVERY_RESULT_COUNTS, ""),
    (2025, None, "25-18-15-12-10-8-6-4-2-1 to the top ten", TOP_TEN, 25, NO_FASTEST_LAP, 0, EVERY_RESULT_COUNTS, "The fastest-lap point was removed."),
]

# from_year, to_year, scoring, scale, win_points, notes. The sprint's own
# period table: the build writes these with session 'sprint', and with the two
# rules above, since no sprint has carried a fastest-lap point or dropped a
# result.
SPRINT_POINTS = [
    (2021, 2021, "3-2-1 to the top three", (3, 2, 1), 3, "The sprint set the Grand Prix grid and its winner was credited with pole position."),
    (2022, None, "8-7-6-5-4-3-2-1 to the top eight", (8, 7, 6, 5, 4, 3, 2, 1), 8, "From 2024 the sprint runs to its own qualifying session and no longer sets the Grand Prix grid."),
]

# Qualifying: how the grid was set, period by period (WK-01). Shaped like
# points_systems after DA-18: `session` says whose grid a row sets - 'race'
# for the Grand Prix, 'sprint' for the sprint - and a season is never covered
# twice within one session. Twice the format changed mid-season, in 2005 and
# 2016, so a period starts at a round as well as a year; `from_round` is 1
# unless the source dates the change to an event, and verify.py holds that
# event's name to the round.
#
# `sessions` is how many timed sessions' times went into the grid - not how
# many were run. A knockout is one session in three parts, Q1 to Q3, as the
# FIA's own text puts it; in 2003 and 2004 the first single-lap session set
# only the running order for the second, so it is not counted; only the 2005
# aggregate counts two.
#
# `rule_107` is 1 where the Sporting Regulations set a 107% limit for that
# grid, and 0 where the issue read has none. To 2002 it was 107% of the pole
# position time; since 2011, of the fastest time in the first qualifying part
# (Q1, or SQ1 for the sprint). What it cost a driver changed: to 2022 the
# start was barred unless the stewards admitted the car (the 2022 issue also
# leaves the driver unclassified); from 2023 the bar on starting is gone, the
# driver is unclassified and the stewards decide whether they take part. The
# notes and regulation_limits' `qualifying_107_pct` rows say which. It is
# read only from the FIA's text, so a period read in any other source holds
# NULL - not established - and known_gaps #19 says so.
#
# Sources. Every row but 1996's and 1999's was read in each season's own
# Sporting Regulations, a span being a run of issues that agree; the row cites
# the first and its note names the articles. The issues are `_SPORT`,
# `_SPORT_EARLIER` and `_SPORT_ARCHIVED` above. No issue of 1996 or 1999 was
# found, and for those two the source is Formula 1's own history of qualifying
# formats (formula1.com, facts-only), which dates every change from 1996 to
# 2016 but says nothing about the 107% rule. Two things in the FIA's rows rest
# on it as well: that the change inside 2005 came at the European Grand Prix,
# four days after the 25 May issue that row cites, and what the notes from
# 2003 to 2008 say of the fuel a car qualified on. The return to the
# knockout at the 2016 Chinese Grand Prix is dated by the FIA's announcement
# of 11 April 2016 (`_FIA_2016_CHINA`); the 20 April issue that row cites is
# the rule text.
# Nothing before 1996: the history describes those years without dating any
# period of them, and known_gaps #18 holds the span.
_F1_QUALI = ("https://www.formula1.com/en/latest/article/"
             "deciding-the-grid-a-history-of-f1-qualifying-formats."
             "1oh1hemlnZ4x9rt2nff8vn")
_FIA_2016_CHINA = ("https://www.fia.com/news/"
                   "qualifying-officially-reverts-previous-format-chinese-gp")

# session, from_year, from_round, to_year, format, sessions, rule_107, note, source
QUALIFYING_FORMATS = [
    ("race", 1996, 1, 1996, "single session", 1, None,
     "One hour on the day before the race, each driver limited to twelve "
     "laps, his best time setting the grid. It replaced a grid taken from "
     "the better of two sessions on consecutive days.", _F1_QUALI),
    ("race", 1997, 1, 1998, "single session", 1, 1,
     "The same hour and the same twelve laps, a thirteenth cancelling every "
     "time the driver had set (Article 120). One whose best lap was more "
     "than 107% of the pole position time could not race unless the stewards "
     "admitted the car (Article 134).", _SPORT_ARCHIVED[1997]),
    ("race", 1999, 1, 1999, "single session", 1, None,
     "The same single hour. The 1999 Sporting Regulations were not found, so "
     "whether they set a 107% limit is not recorded.", _F1_QUALI),
    ("race", 2000, 1, 2002, "single session", 1, 1,
     "The hour and the twelve laps again (Article 116), and a 107% limit "
     "against the pole position time that now barred a driver from the "
     "warm-up too, unless the stewards admitted the car (Article 131).",
     _SPORT_ARCHIVED[2000]),
    ("race", 2003, 1, 2003, "single lap", 1, 0,
     "Each driver ran alone for one timed lap on the day before the race, "
     "carrying the fuel he would start with, and that lap set the grid. A "
     "single-lap session the previous day, run in championship order, set "
     "only the order of the second, slowest first (Articles 114 and 127). "
     "The issue sets no 107% limit.", _SPORT_ARCHIVED[2003]),
    ("race", 2004, 1, 2004, "single lap", 1, 0,
     "Both single-lap sessions moved to the day before the race. The first, "
     "run in the order of the previous race's finish, again set only the "
     "running order of the second, whose lap set the grid (Articles 119 and "
     "141).", _SPORT_ARCHIVED[2004]),
    ("race", 2005, 1, 2005, "single lap, aggregate", 2, 0,
     "The grid was the sum of two single laps: one the day before the race "
     "on low fuel, and one on race morning with the fuel for the start "
     "(Articles 113 and 129 of the 15 December 2004 issue).",
     _SPORT_ARCHIVED[2005, "15 December 2004"]),
    ("race", 2005, 7, 2005, "single lap", 1, 0,
     "From the seventh round, the European Grand Prix, the race-morning lap "
     "was dropped: one lap each on race fuel the day before, the previous "
     "race's winner running last (Articles 113 and 129 of the 25 May 2005 "
     "issue).", _SPORT_ARCHIVED[2005, "25 May 2005"]),
    ("race", 2006, 1, 2008, "knockout", 1, 0,
     "One session in three parts: the slowest cars are eliminated at the end "
     "of the first and second, and the ten left set the top of the grid in "
     "the third (Articles 115 and 130 in 2006, 33.1 and 36.2 from 2007). The "
     "last ten ran on their starting fuel; from 2008 none could be added "
     "after the session.", _SPORT_ARCHIVED[2006]),
    ("race", 2009, 1, 2010, "knockout", 1, 0,
     "One hour on the day before the race: Q1 of 20 minutes, Q2 of 15 and "
     "Q3 of 10, with seven cars eliminated after each of the first two for "
     "24 entries in 2009 and eight for 26 in 2010. Neither issue sets a "
     "107% limit (Articles 33.1 and 36).", _SPORT_EARLIER[2009]),
    ("race", 2011, 1, 2015, "knockout", 1, 1,
     "The 107% limit returned: a driver whose best Q1 lap was more than 107% "
     "of the fastest in Q1 could not start the race unless the stewards "
     "admitted the car (Article 36.3 in 2011; 36.1 from 2012, which adds a "
     "driver who set no time). From 2014 the parts ran 18, 15 and 12 "
     "minutes.", _SPORT_EARLIER[2011]),
    ("race", 2016, 1, 2016, "knockout, elimination", 1, 1,
     "Used at the first two rounds only. Of 22 cars, 15 went through to "
     "the second part and eight to the third, but cars dropped out one at a "
     "time within each part: after an opening five minutes or more, one "
     "every 90 seconds, the slowest then running (Article 33.1 of the 11 "
     "March 2016 issue, whose Article 35.1 keeps the 107% limit).",
     _SPORT_ARCHIVED[2016, "11 March 2016"]),
    ("race", 2016, 3, 2017, "knockout", 1, 1,
     "The 2015 knockout returned from the Chinese Grand Prix, as the FIA "
     "announced on 11 April 2016: Article 33.1 of the 20 April issue, "
     "restated in 2017, with the 107% limit at Article 35.1.",
     _SPORT_EARLIER[2016]),
    ("race", 2018, 1, 2020, "knockout", 1, 1,
     "Parts of 18, 15 and 12 minutes, five cars eliminated after each of the "
     "first two. The 107% limit no longer applies once the track has been "
     "declared wet (Article 35.1 of the 2018 to 2020 issues).", _SPORT[2018]),
    ("race", 2021, 1, 2022, "knockout", 1, 1,
     "Where a sprint was held - called sprint qualifying in 2021 - the "
     "qualifying session set the sprint's grid and the sprint's result set "
     "the race's; everywhere else qualifying set the race grid as before "
     "(Articles 35 and 36 in 2021, 41 and 42 in 2022).", _SPORT[2021]),
    ("race", 2023, 1, 2023, "knockout", 1, 1,
     "Qualifying sets the race grid at every Competition again, sprint "
     "weekends included, where it ran on the first day, after P1 (Article "
     "39.1(a)). A driver outside 107% in Q1 is unclassified, and whether "
     "they race is for the stewards (Articles 39.4 and 42.1).", _SPORT[2023]),
    ("race", 2024, 1, 2025, "knockout", 1, 1,
     "At sprint weekends qualifying moved to the second day, after the "
     "sprint (Article 39.1(a)); the race grid is still set by it, and the "
     "107% limit is unchanged (Articles 39.4 and 42.1 of the 2024 and 2025 "
     "issues).", _SPORT[2024]),
    ("race", 2026, 1, None, "knockout", 1, 1,
     "Written for 22 cars: six eliminated after each of Q1 and Q2, and a Q3 "
     "of 13 minutes (Article B2.4.2).", _SPORT[2026]),
    ("sprint", 2021, 1, 2022, "knockout", 1, 1,
     "No session of its own: the qualifying session set the sprint's grid, "
     "and a driver outside 107% in Q1 could not take part in the sprint "
     "unless the stewards admitted the car (Article 35.2 in 2021, 41.2 in "
     "2022).", _SPORT[2021]),
    ("sprint", 2023, 1, 2023, "knockout", 1, 1,
     "The sprint shootout, on the second day: SQ1, SQ2 and SQ3 of 12, 10 and "
     "8 minutes, five cars eliminated after each of the first two (Article "
     "39.3).", _SPORT[2023]),
    ("sprint", 2024, 1, 2025, "knockout", 1, 1,
     "Renamed sprint qualifying and moved to the first day, after P1 "
     "(Article 39.1(b)); its parts are unchanged.",
     _SPORT[2024]),
    ("sprint", 2026, 1, None, "knockout", 1, 1,
     "Written for 22 cars: six eliminated after each of SQ1 and SQ2 (Article "
     "B2.2.2).", _SPORT[2026]),
]

# How a tie on points at the end of a season is settled (AF-137), period by
# period, as the FIA's own text sets it. The season page reads it to settle
# a title a rival could at best draw level for, as do a race's page, for the
# round that settled the title, and verify.py's arithmetic of a title decided
# with rounds to run (AF-176); each declines a season no row covers.
#
# `countback` is what is counted, as one of the spellings schema.sql allows:
# 'race places' is the holder of the most first places, then of the most
# second places, and so on down the order. The issues from 2021 count places
# "in a race", the wording that came in with the first sprint weekends; this
# database reads that as the Grand Prix alone, which is what race_entries
# holds, and a sprint's places as not counted. Before 2021 the count is of
# first places with no such words, in seasons that had no sprint. `rule` says
# the rest of the article in this database's words: what follows when the
# count settles nothing. `to_year` is the last season whose issue was read,
# never a guess at the next change.
#
# Sources: every season's Sporting Regulations from 2009 to 2025, the issues
# `_SPORT_EARLIER` and `_SPORT` name, a span being a run of issues that
# agree, and the row citing the first. In 2026 the championship articles
# moved out of the sporting section into Section A, the General Regulatory
# Provisions, which is `_GENERAL_2026`. Nothing before 2009: known_gaps #22
# holds that span.
_GENERAL_2026 = ("https://www.fia.com/system/files/documents/"
                 "fia_2026_f1_regulations_-_section_a_general_provisions_-_iss_03_-_2026-06-25.pdf")

# from_year, to_year, countback, article, rule, source
TIE_BREAKS = [
    (2009, 2020, "race places", "7.2",
     "Drivers or constructors level on points at the end of the season are "
     "placed by who has more first places, then more second places, and so "
     "on down the order. If that settles nothing, the FIA decides the higher "
     "place itself.", _SPORT_EARLIER[2009]),
    (2021, 2025, "race places", "7.2",
     "The same count, now of first places in a race, then of second places "
     "in a race, and so on. If that settles nothing, the FIA still decides "
     "it.", _SPORT[2021]),
    (2026, 2026, "race places", "A2.1.4(c)",
     "The same count of places in a race, for drivers and teams alike. If "
     "that settles nothing, the same count is made of the drivers' "
     "qualifying results over the season, where the earlier issues left it "
     "to the FIA.", _GENERAL_2026),
]

# from_year, to_year, era_name, summary, dominant_teams, defining_features
ERAS = [
    (1950, 1957, "The front-engined era", "Grand Prix racing resumed with pre-war machinery and pre-war attitudes to risk. Fangio won five titles in eight seasons.", "Alfa Romeo, Ferrari, Mercedes, Maserati", "Front engines, drum brakes, no seatbelts, treaded road-style tyres, races of 500 km"),
    (1958, 1965, "The rear-engine revolution", "Cooper put the engine behind the driver and the entire grid followed within three years. British 'garagiste' teams displaced the Italian manufacturers.", "Cooper, Lotus, BRM, Ferrari", "Mid-engined layout, monocoque chassis, the 1.5 L formula, the first Constructors' Championship"),
    (1966, 1976, "The DFV and the birth of aerodynamics", "The Cosworth DFV made independent constructors competitive; wings and then ground effect turned the car into an aerodynamic device. Fatality rates were at their worst.", "Lotus, Brabham, Tyrrell, Ferrari, McLaren", "3.0 L formula, wings, sponsorship liveries, the beginning of the safety movement"),
    (1977, 1988, "Ground effect and turbos", "Two revolutions at once: underbody downforce and forced induction. Power outputs reached figures never approached since.", "Lotus, Williams, Brabham, McLaren, Ferrari", "Venturi tunnels, sliding skirts, 1,400 bhp qualifying engines, carbon-fibre chassis"),
    (1989, 1997, "The electronic era and its aftermath", "Active suspension, traction control and semi-automatic gearboxes arrived and were then banned. The 1994 accidents redefined the sport's relationship with risk.", "McLaren, Williams, Benetton", "Driver aids and their prohibition, the post-Imola safety programme, refuelling"),
    (1998, 2008, "Ferrari's dominance and the manufacturer boom", "Schumacher and Ferrari won five consecutive titles; car makers poured in money.", "Ferrari, McLaren, Renault", "Grooved tyres, tyre wars, V10 then V8 engines, unlimited testing, escalating budgets"),
    (2009, 2013, "Aerodynamic ingenuity under constraint", "Rule packages designed to cut downforce were repeatedly outwitted — double diffusers, F-ducts, blown floors.", "Brawn, Red Bull", "KERS, DRS, exhaust-blown diffusers, the arrival of Pirelli's degradation tyres"),
    (2014, 2021, "The hybrid era", "The most complex power units ever raced, and the longest period of single-team dominance in the sport's history.", "Mercedes, Red Bull", "1.6 L V6 turbo hybrids, 50%+ thermal efficiency, eight consecutive Mercedes constructors' titles"),
    (2022, 2025, "Ground effect returns and the cost cap bites", "New aerodynamics intended to allow close following, alongside a budget cap that began to compress the field. Red Bull's 2023 was the most dominant season on record; by 2025 the top three drivers finished within thirteen points.", "Red Bull, McLaren", "Venturi tunnels, porpoising, 18-inch wheels, the $135-145 m cost cap, sprint weekends"),
    (2026, None, "The new formula", "A smaller, lighter car, an even power split between combustion and electrical energy, sustainable fuel, and two new manufacturers.", "TBD — Mercedes leads the opening half of 2026", "Active aerodynamics, Overtake Mode, no MGU-H, 100% sustainable fuel, twelve teams"),
]

# There is no RECORDS list here any more. The thirty rows it held were typed
# from general knowledge and one of them (Hamilton, 105 wins) contradicted the
# `drivers.wins` the same build computed. `records` is derived in build.py -
# see derive_records() - from the tables the site's leaderboards read.

GLOSSARY = [
    ("Apex", "driving", "The point at which a car is closest to the inside of a corner; the geometry of the apex determines corner entry and exit speed."),
    ("Blue flag", "flags", "In a race, the signal to a car that is about to go a lap down. Its driver has to give way, and one who keeps ignoring it can be penalised."),
    ("Bargeboard", "aerodynamics", "Air the front tyres have churned up costs downforce if it reaches the floor, and bargeboards are the bodywork that steers it away, standing in the gap behind the front wheels. The 2022 rules largely did away with them; formula1.com describes them as back on the cars from 2026."),
    ("Blistering", "tyres", "Tyre surface failure caused by overheating from the inside out."),
    ("Box", "strategy", "The radio call that brings a driver into the pits on this lap, usually said twice ('box, box'). The word is taken from the German Boxenstopp."),
    ("Brake bias", "setup", "The front-to-rear distribution of braking force, adjustable from the cockpit."),
    ("Chicane", "circuit", "A place where a straight or a fast bend is broken by two or three tight turns that switch direction, so that cars brake hard there and arrive slower at what follows. Most were added later, for safety."),
    ("Clean air", "aerodynamics", "Undisturbed airflow; a car in clean air produces full downforce, one following closely does not."),
    ("Concorde Agreement", "governance", "The commercial and governance contract between the FIA, the commercial rights holder and the teams. First signed 1981."),
    ("Cost cap", "governance", "The limit on what a team may spend in a year, in force since 2021. It is not the whole budget: the financial regulations leave a long list of costs outside it, among them marketing, the drivers' pay, the three highest earners on the team, finance costs and corporate income tax."),
    ("Delta time", "sporting", "A target lap time drivers must not beat, used to enforce Virtual Safety Car conditions."),
    ("Dirty air", "aerodynamics", "Air already churned up by a car in front. A car running in it close behind gets less downforce from its wings and floor, and loses grip in the corners."),
    # The results abbreviations: every code a classification prints in its
    # Pos, Grid or Result column, in the source's own spelling (CD-09). They are
    # what a newcomer trips on here, and verify.py fails the build on a code any
    # results table prints that this list does not define, so the next one a
    # harvest brings in arrives with its definition or not at all.
    ("DNF", "results", "Did not finish: retired from the race and not classified. A driver who retires late enough is still classified and has a finishing position (see Classified), so a DNF is a retirement with no place in the result."),
    ("Classified", "results", "Ranked in a race's final order. A driver who retired is still classified if they had covered enough of the distance - under the current rules, 90% of the winner's laps - which is why a car that stopped can have a finishing position."),
    ("NC", "results", "Not classified. In a race, a driver who covered too little of the distance to be given a position - usually one still running at the end, a retirement being a DNF, though a source sometimes prints NC for a retirement too. In qualifying, a driver with no time that counts: none set, or one outside the 107% limit."),
    ("DNS", "results", "Did not start: entered and at the event but not in the start of the race - a car withdrawn or broken before the start, a driver hurt in practice, or a car handed to another driver."),
    ("DNQ", "results", "Did not qualify: an entry that did not earn a place on the grid - too slow when more cars were entered than were allowed to start, or outside the 107% limit - or that never had the chance, through an accident, an injury or a car taken away."),
    ("DNPQ", "results", "Did not pre-qualify: eliminated in pre-qualifying, a session some events held before qualifying itself when there were too many entries - above all in the late 1980s and early 1990s. A car that failed it never reached qualifying."),
    ("DNP", "results", "Did not practise: entered for the event but took part in none of its sessions, so the entry has no time and no result - even where the car itself ran, in another driver's hands."),
    ("DSQ", "results", "Disqualified: took part and was then removed from the result, usually for a technical or sporting breach found afterwards. In a championship table, a driver or team removed from the classification - Michael Schumacher in 1997, whose points stand without a position, and Tyrrell in 1984."),
    ("EX", "results", "Excluded: removed by the stewards from an event or a session - a car found underweight or illegal, or one that missed a weight check - so it has no result. In a championship table, a team or driver excluded from the classification altogether, as McLaren was from the 2007 constructors' championship."),
    ("PL", "results", "Pit lane: in the Grid column, a driver who started the race from the pit lane rather than from a grid slot."),
    ("FL", "results", "Fastest lap: the quickest single lap of the race, marked in its own column on a classification. It has earned a championship point in two periods, 1950-1959 and 2019-2024."),
    ("Shared drive", "results", "Two or more drivers taking turns in one car in the same race, which the championship's early seasons allowed. Each is credited with the car's result, so a classification can show one position more than once."),
    ("DRS", "aerodynamics", "Drag Reduction System, 2011-2025: a driver-adjustable rear wing flap usable within one second of the car ahead in designated zones."),
    ("Degradation", "tyres", "The loss of tyre performance over a stint, distinct from wear; Pirelli's tyres are specified to degrade deliberately."),
    ("Downforce", "aerodynamics", "The downward push of the air on a moving car, which loads the tyres harder than the car's weight alone and so lets it corner faster. Drag rises with it."),
    ("ERS", "power unit", "Energy Recovery System: the electrical part of the power unit."),
    ("Flat spot", "tyres", "A locally worn patch on a tyre caused by locking a wheel under braking; produces vibration severe enough to force a pit stop."),
    ("Formation lap", "sporting", "The lap from the grid to the grid before the start, used to warm tyres and brakes."),
    ("Ground effect", "aerodynamics", "Downforce generated by accelerating airflow under the car through Venturi tunnels. Lotus pioneered it in 1977 and it shaped the field's cars until a ban after 1982; it returned as the basis of the 2022 rules, until those of 2026 brought in a much flatter floor."),
    ("Halo", "safety", "The titanium cockpit protection structure mandated in 2018, able to withstand around 12 tonnes."),
    ("HANS", "safety", "Head and Neck Support device, mandatory since 2003, tethering the helmet to the shoulders to prevent basilar skull fracture."),
    ("Homologation", "technical", "FIA certification that a car, part or circuit meets the regulations."),
    ("Lift and coast", "driving", "Lifting off the throttle before the braking point to save fuel, energy or brake temperature."),
    ("MGU-K", "power unit", "Motor Generator Unit - Kinetic, recovering energy under braking and deploying it as drive."),
    ("MGU-H", "power unit", "Motor Generator Unit - Heat, recovering energy from exhaust gases via the turbocharger. Used 2014-2025 and removed for 2026."),
    ("Marbles", "tyres", "Discarded rubber off the racing line; drivers avoid it because it destroys grip."),
    ("Overtake Mode", "sporting", "The 2026 replacement for DRS: additional energy deployment for a car within one second at the detection point."),
    ("Parc ferme", "sporting", "The state, from the start of qualifying, in which set-up changes are prohibited without a pit-lane start."),
    ("Pit window", "strategy", "When a stop is due: the laps between the earliest a stop pays off and the latest the tyres will carry the car."),
    ("Plank", "technical", "A strip along the middle of the car's underside, required since 1994 as a check on ride height: a car run too low grinds it away. The 2026 rules have it 10 mm thick when new, accept 8 mm after wear, and leave its material free within a density range; it began as wood (Jabroc). One worn past the limit disqualifies the car."),
    ("Porpoising", "aerodynamics", "Violent vertical oscillation caused by ground-effect stall and recovery; the defining problem of the 2022 season."),
    ("Power unit", "power unit", "The full hybrid assembly since 2014: internal combustion engine, turbocharger, MGU-K, energy store and control electronics (plus MGU-H until 2026)."),
    ("Pole position", "sporting", "First place on the starting grid, awarded on qualifying time."),
    ("Sprint", "format", "A short Saturday race introduced in 2021, currently run at six events, with its own qualifying session since 2024."),
    ("Stewards", "governance", "The panel of four officials, including one former driver, who rule on incidents and apply penalties at each event."),
    ("Superlicence", "governance", "The FIA licence required to race in F1, earned through a points system across junior categories. Introduced in its current form in 2016."),
    ("Slipstream", "aerodynamics", "The low-drag region behind a car, used to gain speed before an overtake."),
    ("Tow", "aerodynamics", "The British term for slipstream."),
    ("Track limits", "sporting", "The white lines defining the circuit; a lap is deleted if all four wheels go beyond them."),
    ("Undercut", "strategy", "Pitting before a rival and using fresh-tyre pace to emerge ahead when they stop."),
    ("Overcut", "strategy", "Gaining a place by pitting after the car ahead rather than before it, and using the laps it spends in and out of the pits to get in front."),
    ("Virtual Safety Car", "safety", "A field-wide delta-time speed restriction introduced in 2015, allowing yellow-flag conditions without bunching the field."),
    ("Wind tunnel restriction", "governance", "Aerodynamic testing time allocated in inverse proportion to championship position, to compress the competitive order."),
    # This database's own vocabulary (CD-47): ordinary words the site gives a
    # narrower meaning, which no racing glossary would explain. A column that
    # prints one declares it (`defines` in web/src/queries/*) and its header
    # links here; tests/test_conventions.py holds the two together, and the
    # result codes under Start to build.py's STARTED. The confidence tiers are
    # not repeated: `provenance` defines them.
    ("Entry", "database", "One driver put down for one championship race, counted once however many cars they drove in it and whether or not they took part: a driver who failed to qualify has an entry and no start. A constructor's entries are counted the same way, one for each of its drivers in each race."),
    ("Start", "database", "An entry that got as far as the race itself. Every entry counts as one unless its result is DNQ, DNPQ, DNS, DNP or EX, so starting from the pit lane counts, and so does retiring on the first lap."),
    ("Chassis", "database", "A design of car under its own name, the Ferrari 312T2 for one, rather than any single car built to it. A Chassis column names a design; beside a driver's result, it is the one they were entered in, where that is known. In a car's specification the word is used differently, for how that part of the car was made: an aluminium monocoque, say."),
    ("Car", "database", "On the Cars page, one of the designs this project has written up: what it was for, what it changed and what it won. One car can take in several chassis, as the Ferrari 312T takes in everything from the 312T to the 312T5. The word keeps its ordinary meaning elsewhere on the site."),
    ("Derived", "database", "Counted or calculated from the records this database holds, not copied from somebody else's total: a driver's derived wins are the races the results show them winning. A published figure is the other kind."),
    ("Published", "database", "Said of a total, as a source outside this database states it: a chassis's published wins are what the car's own Wikipedia article gives, which can be the total for a whole family of designs. It can differ from the derived figure, and a difference alone does not say which is wrong."),
    ("Confidence", "database", "How far a row can be trusted, given as a level on a ladder that starts at verified. It is about the evidence behind the row, not how important the row is, and each level has a definition of its own."),
    ("Discrepancy", "database", "A value on which the evidence disagrees: two sources, say, or one source and this database's own count. The value questioned is kept with whatever value it was checked against, a note on the difference, and whether it is open, resolved or explained. The site also calls it a disagreement."),
    ("Known gap", "database", "Something this database does not hold, or cannot yet vouch for, put on a list with what is missing and why. An open gap says what would close it, if anything could, a position is a deliberate absence, such as lap times, and a closed gap stays on the list."),
]

# year, event, detail, significance
GOVERNANCE = [
    (1946, "FIA constituted in its modern form", "The Federation Internationale de l'Automobile reorganised after the war and created the Commission Sportive Internationale.", "The sport's governing body."),
    (1950, "World Championship of Drivers created", "Seven races, six European Grands Prix plus the Indianapolis 500.", "The founding act."),
    (1958, "Constructors' Championship created", "First awarded to Vanwall.", "Made teams championship competitors in their own right."),
    (1970, "Bernie Ecclestone buys Brabham", "Ecclestone entered team ownership and soon led the Formula One Constructors' Association.", "The origin of the sport's centralised commercial model."),
    (1978, "FOCA vs FISA conflict begins", "A dispute between the British 'garagiste' teams and the governing body over technical rules and commercial rights.", "Nearly split the sport; several races were boycotted."),
    (1981, "First Concorde Agreement", "Settled rule-making authority with the FIA and commercial rights administration with FOCA.", "The framework that still governs the sport."),
    (1993, "Max Mosley elected FIA President", "Began a sustained programme on safety and cost control.", "Presided over the post-1994 safety transformation."),
    (1994, "FIA safety programme accelerated", "Following Imola, a permanent research and crash-testing programme was established.", "Underpins every subsequent safety rule."),
    (2000, "Commercial rights leased for 100 years", "The FIA leased the commercial rights to Ecclestone's companies from 2011 for a century.", "Separated governance from commerce definitively."),
    (2009, "FOTA breakaway threat", "Teams threatened to form a rival series over budget caps and governance.", "Resolved with Mosley's departure and a new Concorde Agreement."),
    (2009, "Jean Todt elected FIA President", "Former Ferrari team principal.", "Oversaw the hybrid formula and the cost cap's design."),
    (2017, "Liberty Media acquires Formula One", "Purchase from CVC Capital Partners completed in January 2017.", "Shifted the commercial strategy towards digital, US expansion and fan engagement; 'Drive to Survive' followed in 2019."),
    (2021, "Cost cap comes into force", "$145 m initially, tapering, with an FIA financial regulations division to audit teams.", "The most significant structural change to competition since the Concorde Agreement. Red Bull was found in minor breach for 2021 and penalised with a fine and reduced aerodynamic testing."),
    (2021, "Mohammed Ben Sulayem elected FIA President", "", ""),
    (2022, "Race control restructured", "Following the 2021 Abu Dhabi finish, the race director role was changed, a virtual race control room established and direct team-to-race-director radio removed.", "An institutional response to a refereeing failure."),
    (2023, "Andretti-Cadillac entry application", "The FIA approved the sporting application; the commercial rights holder initially declined.", "Exposed the tension between FIA approval and commercial acceptance of new entrants."),
    (2025, "Cadillac entry confirmed for 2026", "General Motors committed as a power-unit manufacturer and the entry was accepted.", "The grid expands to eleven teams for the first time since 2016."),
    (2026, "New regulations cycle begins", "Sections A-F of the F1 regulations reissued through 2025-26 for the new chassis, power unit, financial and operational rules.", "Audi and Cadillac join; Ford returns via Red Bull Powertrains."),
]
