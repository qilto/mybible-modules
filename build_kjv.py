#!/usr/bin/env python3
"""Build KJV-Max+ MyBible module (Bible + bundled Footnotes & Archaic Word Glossary)."""

import html
import json
import os
import re
import sqlite3
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

OSIS_NS = "{http://www.bibletechnologies.net/2003/OSIS/namespace}"

# Standard MyBible book colors, long names, and OSIS IDs (66 canonical books)
KJV_BOOKS = [
    (10, "Gen", "Gen", "Genesis", "#ccccff"),
    (20, "Exod", "Exo", "Exodus", "#ccccff"),
    (30, "Lev", "Lev", "Leviticus", "#ccccff"),
    (40, "Num", "Num", "Numbers", "#ccccff"),
    (50, "Deut", "Deu", "Deuteronomy", "#ccccff"),
    (60, "Josh", "Josh", "Joshua", "#ffcc99"),
    (70, "Judg", "Judg", "Judges", "#ffcc99"),
    (80, "Ruth", "Ruth", "Ruth", "#ffcc99"),
    (90, "1Sam", "1Sam", "1 Samuel", "#ffcc99"),
    (100, "2Sam", "2Sam", "2 Samuel", "#ffcc99"),
    (110, "1Kgs", "1Kin", "1 Kings", "#ffcc99"),
    (120, "2Kgs", "2Kin", "2 Kings", "#ffcc99"),
    (130, "1Chr", "1Chr", "1 Chronicles", "#ffcc99"),
    (140, "2Chr", "2Chr", "2 Chronicles", "#ffcc99"),
    (150, "Ezra", "Ezr", "Ezra", "#ffcc99"),
    (160, "Neh", "Neh", "Nehemiah", "#ffcc99"),
    (190, "Esth", "Esth", "Esther", "#ffcc99"),
    (220, "Job", "Job", "Job", "#66ff99"),
    (230, "Ps", "Ps", "Psalms", "#66ff99"),
    (240, "Prov", "Prov", "Proverbs", "#66ff99"),
    (250, "Eccl", "Eccl", "Ecclesiastes", "#66ff99"),
    (260, "Song", "Song", "Song of Solomon", "#66ff99"),
    (290, "Isa", "Isa", "Isaiah", "#ff9fb4"),
    (300, "Jer", "Jer", "Jeremiah", "#ff9fb4"),
    (310, "Lam", "Lam", "Lamentations", "#ff9fb4"),
    (330, "Ezek", "Ezek", "Ezekiel", "#ff9fb4"),
    (340, "Dan", "Dan", "Daniel", "#ff9fb4"),
    (350, "Hos", "Hos", "Hosea", "#ffff99"),
    (360, "Joel", "Joel", "Joel", "#ffff99"),
    (370, "Amos", "Am", "Amos", "#ffff99"),
    (380, "Obad", "Oba", "Obadiah", "#ffff99"),
    (390, "Jonah", "Jona", "Jonah", "#ffff99"),
    (400, "Mic", "Mic", "Micah", "#ffff99"),
    (410, "Nah", "Nah", "Nahum", "#ffff99"),
    (420, "Hab", "Hab", "Habakkuk", "#ffff99"),
    (430, "Zeph", "Zeph", "Zephaniah", "#ffff99"),
    (440, "Hag", "Hag", "Haggai", "#ffff99"),
    (450, "Zech", "Zech", "Zechariah", "#ffff99"),
    (460, "Mal", "Mal", "Malachi", "#ffff99"),
    (470, "Matt", "Mat", "Matthew", "#ff6600"),
    (480, "Mark", "Mar", "Mark", "#ff6600"),
    (490, "Luke", "Luk", "Luke", "#ff6600"),
    (500, "John", "John", "John", "#ff6600"),
    (510, "Acts", "Acts", "Acts", "#00ffff"),
    (520, "Rom", "Rom", "Romans", "#ffff00"),
    (530, "1Cor", "1Cor", "1 Corinthians", "#ffff00"),
    (540, "2Cor", "2Cor", "2 Corinthians", "#ffff00"),
    (550, "Gal", "Gal", "Galatians", "#ffff00"),
    (560, "Eph", "Eph", "Ephesians", "#ffff00"),
    (570, "Phil", "Phil", "Philippians", "#ffff00"),
    (580, "Col", "Col", "Colossians", "#ffff00"),
    (590, "1Thess", "1Ths", "1 Thessalonians", "#ffff00"),
    (600, "2Thess", "2Ths", "2 Thessalonians", "#ffff00"),
    (610, "1Tim", "1Tim", "1 Timothy", "#ffff00"),
    (620, "2Tim", "2Tim", "2 Timothy", "#ffff00"),
    (630, "Titus", "Tit", "Titus", "#ffff00"),
    (640, "Phlm", "Phlm", "Philemon", "#ffff00"),
    (650, "Heb", "Heb", "Hebrews", "#ffff00"),
    (660, "Jas", "Jam", "James", "#00ff00"),
    (670, "1Pet", "1Pet", "1 Peter", "#00ff00"),
    (680, "2Pet", "2Pet", "2 Peter", "#00ff00"),
    (690, "1John", "1Jn", "1 John", "#00ff00"),
    (700, "2John", "2Jn", "2 John", "#00ff00"),
    (710, "3John", "3Jn", "3 John", "#00ff00"),
    (720, "Jude", "Jud", "Jude", "#00ff00"),
    (730, "Rev", "Rev", "Revelation", "#ff7c80"),
]
OSIS_TO_NUM = {osis: num for num, osis, _, _, _ in KJV_BOOKS}

# 15 KJV Apocrypha / Deuterocanonical books in traditional 1611 KJV order
# Uses official MyBible book_numbers (including updated 145 for Prayer of Manasses,
# 315 for Epistle of Jeremy split from Baruch 6, and 192 for Additions to Esther ch 1..7)
APOCRYPHA_BOOKS = [
    (165, "1Esd", "1Esd", "1 Esdras", "#c0c0c0"),
    (468, "2Esd", "2Esd", "2 Esdras", "#c0c0c0"),
    (170, "Tob", "Tob", "Tobit", "#c0c0c0"),
    (180, "Jdt", "Jdt", "Judith", "#c0c0c0"),
    (192, "AddEsth", "EsthGr", "Additions to Esther", "#c0c0c0"),
    (270, "Wis", "Wis", "Wisdom of Solomon", "#c0c0c0"),
    (280, "Sir", "Sir", "Ecclesiasticus", "#c0c0c0"),
    (320, "Bar", "Bar", "Baruch", "#c0c0c0"),
    (315, "EpJer", "EpJer", "Epistle of Jeremy", "#c0c0c0"),
    (323, "PrAzar", "S3y", "Song of the Three", "#c0c0c0"),
    (325, "Sus", "Sus", "Susanna", "#c0c0c0"),
    (345, "Bel", "Bel", "Bel and the Dragon", "#c0c0c0"),
    (145, "PrMan", "Man", "Prayer of Manasses", "#c0c0c0"),
    (462, "1Macc", "1Mac", "1 Maccabees", "#c0c0c0"),
    (464, "2Macc", "2Mac", "2 Maccabees", "#c0c0c0"),
]
# Traditional 1611 KJV order: 39 OT + 15 Apocrypha (between Malachi and Matthew) + 27 NT = 81 books
ALL_KJV_BOOKS = KJV_BOOKS[:39] + APOCRYPHA_BOOKS + KJV_BOOKS[39:]

# Curated glossary of genuinely archaic or shifted-meaning KJV words (excludes obvious modern words)
ARCHAIC_GLOSSARY = {
    "abased": "humbled, brought low",
    "abject": "despised, outcast, downcast",
    "abjects": "despised outcasts, scoundrels",
    "adjure": "solemnly charge under oath",
    "ado": "commotion, fuss",
    "afore": "before, previously",
    "aforehand": "beforehand",
    "aforetime": "formerly, in past times",
    "ague": "fever with chills",
    "albeit": "although, even though",
    "allude": "refer indirectly",
    "amerce": "impose a fine upon",
    "amerced": "fined",
    "anon": "immediately, at once",
    "apothecary": "perfumer, maker of ointments/spices",
    "apothecaries": "perfumers, makers of ointments/spices",
    "assay": "attempt, try",
    "assayed": "attempted, tried",
    "assaying": "attempting, trying",
    "asunder": "apart, into pieces",
    "athirst": "thirsty",
    "aught": "anything at all",
    "avouched": "publicly declared, affirmed",
    "bason": "basin, bowl",
    "basons": "basins, bowls",
    "behooved": "was necessary or fitting for",
    "behoved": "was necessary or fitting for",
    "belial": "worthlessness, wickedness",
    "besom": "broom",
    "bestead": "hard-pressed, distressed",
    "betimes": "early, promptly",
    "bewray": "expose, reveal, betray",
    "bewrayeth": "exposes, reveals",
    "bier": "wooden frame for carrying a body to burial",
    "blain": "boil, blister",
    "blains": "boils, blisters",
    "bolled": "in bud, forming seed pods",
    "bonnets": "turbans, priestly headpieces",
    "bosses": "raised studs on a shield",
    "botch": "boil, skin ulcer",
    "bowels": "innermost being, deep compassion, affection",
    "bray": "crush, pound in a mortar",
    "brigandine": "coat of scale armor",
    "brigandines": "coats of scale armor",
    "broidered": "embroidered",
    "bruit": "rumor, report",
    "buckler": "small round shield",
    "buffet": "strike with the fist, beat",
    "buffeted": "struck, beaten",
    "bulwark": "defensive wall, rampart",
    "bulwarks": "defensive walls, ramparts",
    "cab": "dry measure (~1.2 liters / 1 quart)",
    "calamus": "fragrant sweet cane (aromatic reed)",
    "calkers": "shipwrights who seal hull seams",
    "camphire": "henna (fragrant shrub)",
    "canker": "gangrene, spreading decay",
    "cankered": "corroded, rusted",
    "cankerworm": "young locust (crawling stage)",
    "carbuncle": "deep-red precious gem (garnet/ruby)",
    "carriage": "baggage, luggage (what is carried)",
    "carriages": "baggage, luggage",
    "caul": "membrane around the liver; or decorative hairnet",
    "censer": "metal vessel for burning incense",
    "censers": "vessels for burning incense",
    "chambering": "sexual immorality, debauchery",
    "champaign": "open plain, flat country",
    "chapiter": "ornamental top (capital) of a pillar",
    "chapiters": "ornamental tops (capitals) of pillars",
    "chapmen": "traveling merchants, traders",
    "charger": "large platter or dish",
    "chargers": "large platters or dishes",
    "chide": "quarrel, scold",
    "chode": "quarreled, contended sharply",
    "choler": "anger, fury",
    "churl": "miser, selfish scoundrel",
    "churlish": "harsh, surly, selfish",
    "cieled": "paneled with wood",
    "cieling": "wood paneling",
    "cleave": "cling closely; or split apart (by context)",
    "closet": "private inner room",
    "clouts": "rags, worn cloths",
    "clouted": "patched with rags",
    "coasts": "borders, territories, regions (not only sea-coast)",
    "cockatrice": "venomous viper, adder",
    "cockle": "foul-smelling weeds",
    "collops": "thick folds of fat",
    "comely": "fitting, becoming, attractive",
    "concision": "mutilation (Paul's wordplay on false circumcision)",
    "concupiscence": "evil desire, covetous lust",
    "coney": "rock badger (hyrax)",
    "conies": "rock badgers (hyraxes)",
    "contemn": "despise, treat with contempt",
    "contemneth": "despises",
    "conversation": "manner of life, conduct, behavior (not merely speech)",
    "cor": "large measure (~220 liters / 6 bushels)",
    "corban": "dedicated to God as an offering",
    "cotes": "shelters or folds for sheep",
    "coulter": "iron blade on a plow",
    "coulters": "iron blades on plows",
    "countervail": "compensate for, equal in value",
    "cracknels": "crisp cakes, biscuits",
    "crisping": "curling (crisping pins = purses or hairpins)",
    "cruse": "small jar or flask",
    "cubit": "unit of length (~18 inches / 45 cm)",
    "cubits": "units of length (~18 inches / 45 cm each)",
    "cumber": "burden, take up space uselessly",
    "cumbered": "distracted, overburdened",
    "cumbereth": "uses up space uselessly",
    "damsel": "young unmarried woman, girl",
    "daysman": "mediator, umpire, arbitrator",
    "dayspring": "dawn, sunrise",
    "dearth": "famine, scarcity of food",
    "descry": "scout out, spy out",
    "despite": "insult, outrage, malice",
    "despitefully": "insultingly, maliciously",
    "disannul": "cancel, set aside, make void",
    "disannulled": "canceled, invalidated",
    "disannulleth": "cancels, invalidates",
    "discomfit": "rout, defeat utterly",
    "discomfited": "routed, thrown into panic",
    "dissemble": "act hypocritically, disguise motives",
    "dissembled": "acted hypocritically",
    "dissemblers": "hypocrites",
    "dissimulation": "hypocrisy, pretense",
    "distaff": "staff holding wool or flax for spinning",
    "divers": "various, several different",
    "doleful": "mournful, howling",
    "dote": "be foolishly obsessed",
    "doted": "lusted foolishly after",
    "doting": "having an unhealthy obsession",
    "drams": "darics (Persian gold coins)",
    "draught": "latrine/sewer; or a catch of fish",
    "dromedaries": "swift riding camels",
    "dromedary": "swift riding camel",
    "dross": "slag, metallic impurities",
    "dukes": "tribal chiefs, clan leaders (in Genesis/Edom)",
    "durst": "dared",
    "earnest": "down payment, guarantee, pledge",
    "emerods": "tumors, painful swellings",
    "emulation": "jealous rivalry",
    "emulations": "jealousies, rivalries",
    "endue": "clothe, gift, empower",
    "endued": "gifted, endowed, empowered",
    "ensample": "example, pattern",
    "ensamples": "examples, patterns",
    "ensign": "banner, signal standard",
    "entreat": "treat (well/ill); or plead earnestly with",
    "entreated": "treated; or pleaded with",
    "ephah": "dry measure (~22 liters / 2/3 bushel)",
    "ephod": "priestly sleeveless vest/garment",
    "ere": "before",
    "eschew": "shun, turn away from",
    "eschewed": "shunned, avoided",
    "escheweth": "shuns, turns away from",
    "espouse": "betroth, engage to be married",
    "espoused": "betrothed, engaged",
    "espy": "catch sight of, scout out",
    "espied": "spotted, scouted out",
    "eventide": "evening",
    "fain": "gladly, eagerly",
    "farthing": "small Roman copper coin (1/4 or 1/16 of a penny)",
    "farthings": "small Roman copper coins",
    "fathom": "unit of water depth (~6 feet / 1.8 meters)",
    "fathoms": "units of depth (~6 feet / 1.8 meters each)",
    "fatling": "fattened calf or young animal",
    "fatlings": "fattened calves or young animals",
    "fats": "vats (winepress/oil vats)",
    "fet": "fetched, brought",
    "fillets": "bands, connecting rods",
    "fining": "refining (purifying metal by fire)",
    "firkin": "liquid measure (~9 gallons / 34 liters)",
    "firkins": "liquid measures (~9 gallons / 34 liters each)",
    "fitch": "black cumin / spelt",
    "fitches": "black cumin / spelt",
    "flagon": "raisin cake; or wine vessel",
    "flagons": "raisin cakes; or wine vessels",
    "flote": "raft",
    "flotes": "rafts",
    "flux": "dysentery",
    "forasmuch": "since, inasmuch as, because",
    "forgat": "forgot",
    "forswear": "swear falsely, break an oath",
    "forthwith": "immediately, at once",
    "froward": "perverse, crooked, stubbornly contrary",
    "frowardly": "perversely, stubbornly",
    "frowardness": "perversity, stubbornness",
    "fuller": "launderer, bleacher of cloth",
    "furbish": "polish, sharpen",
    "furbished": "polished, burnished",
    "furlong": "stadion (~200 yards / 185 meters)",
    "furlongs": "stadia (~200 yards / 185 meters each)",
    "gaddest": "wander restlessly about",
    "gainsay": "contradict, speak against",
    "gainsayers": "opponents who contradict",
    "gainsaying": "contradiction, opposition",
    "galbanum": "aromatic gum resin used in sacred incense",
    "garner": "granary, barn",
    "garners": "granaries, barns",
    "gat": "got, reached",
    "gerah": "tiny weight (1/20 of a shekel, ~0.6 g)",
    "gerahs": "tiny weights (1/20 of a shekel each)",
    "gin": "trap, snare",
    "gins": "traps, snares",
    "glede": "kite (bird of prey)",
    "glistering": "glistening, gleaming",
    "goodman": "master of the house, householder",
    "graff": "graft",
    "graffed": "grafted",
    "greaves": "bronze shin armor",
    "grisled": "dappled, speckled gray",
    "habergeon": "coat of mail (body armor)",
    "habergeons": "coats of mail (body armor)",
    "haft": "handle of a dagger or knife",
    "hale": "drag forcibly",
    "haling": "dragging forcibly",
    "halt": "lame, limping; or waver between two opinions",
    "halted": "limped",
    "halteth": "limps",
    "halting": "limping, stumbling",
    "handstaves": "javelins, wooden spears",
    "hap": "chance, fortune",
    "haply": "perhaps, by chance",
    "helve": "axe handle",
    "hin": "liquid measure (~1 gallon / 3.7 liters)",
    "hitherto": "up to this time, until now",
    "hoar": "gray/white (with age or frost)",
    "hoary": "white with age",
    "hoised": "hoisted, raised",
    "holden": "held, bound",
    "holpen": "helped",
    "homer": "large dry measure (~220 liters / 6 bushels)",
    "homers": "large dry measures (~220 liters each)",
    "hosen": "trousers, tunics/garments",
    "hough": "hamstring (disable a horse)",
    "houghed": "hamstrung",
    "howbeit": "however, nevertheless",
    "husbandman": "farmer, vinedresser",
    "husbandmen": "farmers, vinedressers",
    "husbandry": "farming, cultivated field",
    "impotent": "physically weak, paralyzed, invalid",
    "incontinent": "lacking self-control",
    "instant": "urgent, persistent, earnest",
    "instantly": "earnestly, urgently",
    "kerchiefs": "headscarves, magic veils",
    "kine": "cows, cattle",
    "knop": "ornamental bud or bulb",
    "knops": "ornamental buds or bulbs",
    "lasciviousness": "shameless sensuality, unrestrained lust",
    "latchet": "sandal strap, shoelace",
    "laver": "large bronze washbasin in the tabernacle/temple",
    "lavers": "washbasins",
    "leasing": "lying, falsehood",
    "lees": "dregs, sediment at the bottom of wine",
    "lewd": "wicked, base, unruly",
    "lewdness": "wickedness, shameless vice",
    "lively": "living, full of life",
    "lucre": "money, dishonest gain",
    "magnifical": "magnificent, grand",
    "malefactor": "criminal, evildoer",
    "malefactors": "criminals, evildoers",
    "mammon": "wealth, money personified",
    "marish": "marsh, swamp",
    "marishes": "marshes, swamps",
    "matrix": "womb",
    "mattock": "pickaxe, heavy hoe",
    "mattocks": "pickaxes, heavy hoes",
    "maw": "stomach",
    "meat": "food in general (often grain/meal, not only flesh)",
    "mete": "measure out",
    "meted": "measured out",
    "meteyard": "measuring rod",
    "milch": "milk-giving (nursing)",
    "minish": "diminish, reduce",
    "minished": "diminished, reduced",
    "mite": "smallest copper coin (lepton)",
    "mites": "smallest copper coins",
    "mitre": "priestly turban",
    "mollified": "softened, soothed",
    "mote": "tiny speck or splinter",
    "mufflers": "veils, scarves",
    "munitions": "fortifications, strongholds",
    "murrain": "severe livestock plague",
    "napkin": "handkerchief, face cloth",
    "naught": "worthless, bad, nothing",
    "naughty": "wicked, bad, worthless (much stronger than modern sense)",
    "naughtiness": "wickedness, malice",
    "neese": "sneeze",
    "neesed": "sneezed",
    "neesings": "sneezings, snortings",
    "nether": "lower",
    "nethermost": "lowest",
    "nitre": "natron (washing soda/lye)",
    "noisome": "harmful, deadly, destructive",
    "nought": "nothing, worthless",
    "obeisance": "bowing low in homage",
    "oblation": "offering, sacrifice presented to God",
    "oblations": "offerings, sacrifices",
    "occurrent": "happening, event",
    "offscouring": "refuse, scum scraped off",
    "omer": "dry measure (~2.2 liters / 2 quarts)",
    "omers": "dry measures (~2.2 liters each)",
    "ospray": "osprey (fish-eating eagle)",
    "ossifrage": "bearded vulture (lammergeier)",
    "ouches": "gold settings/sockets for gems",
    "palsy": "paralysis",
    "paps": "breasts",
    "pate": "crown/top of the head",
    "peculiar": "treasured, belonging exclusively to one's own possession",
    "penny": "denarius (a day's wage for a laborer)",
    "pennyworth": "a denarius's worth",
    "penury": "extreme poverty",
    "peradventure": "perhaps, maybe",
    "pernicious": "destructive, ruinous",
    "phylacteries": "small leather boxes containing Scripture worn during prayer",
    "pill": "peel bark off",
    "pilled": "peeled",
    "pismire": "ant",
    "plaiting": "braiding (hair)",
    "plat": "plot of ground",
    "poll": "cut/shear hair; or count heads",
    "polled": "cut hair",
    "pommels": "rounded globes on top of pillars",
    "port": "city gate",
    "porter": "gatekeeper, doorkeeper",
    "porters": "gatekeepers, doorkeepers",
    "potsherd": "broken piece of pottery",
    "potsherds": "broken pieces of pottery",
    "pottage": "stew, thick soup",
    "prating": "babbling, talking foolishly",
    "pressfat": "winepress vat",
    "prevent": "go before, precede, meet ahead of time (not 'stop')",
    "prevented": "went before, preceded, met ahead of time",
    "preventest": "go before, meet beforehand",
    "pricks": "sharp oxgoads",
    "privily": "secretly, privately",
    "privy": "privately aware of, secret",
    "provender": "animal feed, fodder",
    "publican": "tax collector for Rome",
    "publicans": "tax collectors for Rome",
    "pulse": "vegetables, legumes, grains",
    "purloining": "pilfering, stealing secretly",
    "purtenance": "inner organs, entrails",
    "pygarg": "addax (white-rumped antelope)",
    "quaternion": "squad of four Roman soldiers",
    "quaternions": "squads of four Roman soldiers",
    "quick": "living, alive (as in 'the quick and the dead')",
    "quicken": "make alive, give life to",
    "quickened": "made alive, revived",
    "quickeneth": "gives life to, makes alive",
    "quit": "acquit; or conduct oneself ('quit you like men' = act courageously)",
    "raca": "empty-headed fool (Aramaic term of contempt)",
    "raiment": "clothing, garments",
    "rase": "raze, tear down to the ground",
    "ravin": "prey; or tear ravenously",
    "reins": "kidneys, innermost mind and heart",
    "rend": "tear apart",
    "rent": "tore, torn (past tense of rend)",
    "reprobate": "rejected after testing, disqualified, depraved",
    "rereward": "rear guard of an army",
    "ringstraked": "striped with bands/rings",
    "sackbut": "trigon (triangular stringed harp)",
    "savour": "aroma, fragrance, taste",
    "savoury": "tasty, delicious",
    "scall": "scabby skin/scalp disease",
    "scant": "short, insufficient",
    "scrabbled": "scratched/scribbled aimlessly",
    "scrip": "small leather traveler's pouch/bag",
    "seethe": "boil, cook in liquid",
    "seethed": "boiled",
    "seething": "boiling",
    "selvedge": "woven edge of cloth",
    "serjeants": "Roman lictors, police officers",
    "shambles": "meat market",
    "shamefacedness": "modesty, reverence",
    "sherd": "piece of broken pottery",
    "shewbread": "bread of the Presence (12 sacred loaves in the tabernacle)",
    "shittah": "acacia tree",
    "shittim": "acacia wood",
    "shroud": "dense shade, foliage shelter",
    "silly": "naive, easily misled, defenseless",
    "silverlings": "silver pieces (shekels)",
    "sith": "since",
    "sleight": "trickery, cunning deception",
    "slothful": "lazy, sluggish",
    "sod": "boiled (past tense of seethe)",
    "sodden": "boiled",
    "soder": "solder",
    "sojourn": "live temporarily as a resident alien",
    "sojourner": "temporary resident, foreigner",
    "soothsayer": "fortune-teller, diviner",
    "soothsayers": "fortune-tellers, diviners",
    "sore": "severely, greatly (as adverb)",
    "sottish": "stupid, senseless, foolish",
    "spue": "vomit, spit out",
    "stablish": "establish, make firm",
    "stablished": "established, made firm",
    "stacte": "aromatic myrrh resin",
    "stanch": "stop bleeding",
    "stanched": "stopped flowing",
    "stomacher": "ornamental robe or sash",
    "strait": "narrow, tight, distressing",
    "straiten": "restrict, distress",
    "straitened": "restricted, pressed hard",
    "straitly": "strictly, sternly",
    "straitness": "severe distress, tightness",
    "strake": "lowered (a sail); or streak/stripe",
    "strakes": "streaks, stripes",
    "strawed": "scattered, strewed",
    "suborn": "secretly bribe to give false testimony",
    "suborned": "bribed to lie",
    "subtil": "crafty, shrewd, subtle",
    "subtilty": "craftiness, deceit",
    "succour": "help, come to the aid of",
    "succoured": "helped, aided",
    "succourer": "helper, patron",
    "sunder": "break apart",
    "sundered": "broken apart",
    "sundry": "various, several",
    "superfluity": "overflowing abundance, excess",
    "supplant": "trip up by the heel, displace craftily",
    "supplanted": "cheated, displaced craftily",
    "surety": "guarantor (one who backs another's debt)",
    "surfeiting": "carousing, heavy overindulgence",
    "swaddling": "long cloth strips wrapped snugly around a newborn",
    "taber": "beat like a drum",
    "tabering": "beating (their breasts) like drums",
    "tabret": "tambourine, hand drum",
    "tabrets": "tambourines, hand drums",
    "tache": "clasp, hook",
    "taches": "clasps, hooks",
    "tares": "darnel (poisonous weeds resembling wheat)",
    "target": "light javelin or small shield",
    "targets": "small shields or javelins",
    "tarry": "wait, delay, stay",
    "tarried": "waited, stayed",
    "tarrieth": "waits, delays",
    "teil": "terebinth (oak-like tree)",
    "temperance": "self-control, mastery over desires",
    "teraphim": "household idols",
    "tetrarch": "ruler of a quarter-province under Rome",
    "thither": "to that place, there",
    "thitherward": "toward that place",
    "thraldom": "bondage, slavery",
    "threescore": "sixty (three twenties)",
    "throughly": "thoroughly, completely",
    "thyine": "fragrant North African citrus wood",
    "tillage": "cultivated farmland, plowing",
    "timbrel": "tambourine, hand drum",
    "timbrels": "tambourines, hand drums",
    "tire": "headdress, turban",
    "tires": "ornamental headdresses",
    "tittle": "tiny stroke distinguishing one Hebrew letter from another",
    "touching": "concerning, regarding",
    "tow": "coarse flax fibers (easily ignited)",
    "traffick": "trade, commerce",
    "traffickers": "merchants, traders",
    "travail": "labor pains; or hard toil",
    "trow": "think, suppose",
    "turtle": "turtledove",
    "turtles": "turtledoves",
    "twain": "two",
    "unawares": "unexpectedly, secretly, unintentionally",
    "unction": "anointing (of the Holy Spirit)",
    "undergirding": "passing cables under a ship's hull to hold it together",
    "undersetters": "supports, brackets",
    "unfeigned": "sincere, genuine, without hypocrisy",
    "unicorn": "wild ox (aurochs — Hebrew re'em)",
    "unicorns": "wild oxen (aurochs)",
    "untoward": "crooked, perverse, stubborn",
    "unwittingly": "unintentionally, by accident",
    "upbraid": "reproach, scold, criticize sharply",
    "upbraided": "reproached, scolded",
    "upbraideth": "reproaches, finds fault",
    "usury": "interest charged on a loan",
    "vagabond": "restless wanderer",
    "vainglory": "empty pride, conceit",
    "vaunt": "boast",
    "vaunteth": "boasts",
    "verily": "truly, surely",
    "vesture": "clothing, outer garment",
    "vex": "afflict, trouble deeply, harass",
    "vexed": "deeply troubled, afflicted",
    "victuals": "food, provisions",
    "vile": "humble, lowly (e.g. Phil 3:21); or morally worthless",
    "viol": "harp or lute (stringed instrument)",
    "viols": "harps or lutes",
    "virtue": "power, strength (e.g. Mark 5:30); or moral excellence",
    "visage": "face, appearance",
    "vouchsafe": "graciously grant",
    "ward": "guard post, custody, prison",
    "ware": "aware",
    "wax": "grow, become",
    "waxed": "grew, became",
    "waxen": "grown, become",
    "waxeth": "grows, becomes",
    "wayfaring": "traveling",
    "ween": "think, suppose",
    "wen": "running sore, cyst",
    "wench": "servant girl, maid",
    "whence": "from where",
    "wherefore": "therefore; or why",
    "wherein": "in which",
    "wherewith": "with which",
    "wherewithal": "by what means",
    "whet": "sharpen",
    "whetted": "sharpened",
    "whiles": "while",
    "whit": "slightest bit ('every whit' = completely)",
    "whited": "whitewashed",
    "whither": "where (to what place)",
    "wiles": "crafty schemes, tricks",
    "wimple": "shawl, cloak",
    "wimples": "shawls, cloaks",
    "winebibber": "heavy drinker, drunkard",
    "winefat": "winepress vat",
    "wist": "knew",
    "wit": "know ('we do you to wit' = we make known to you)",
    "withal": "along with, besides, with it",
    "withs": "fresh green bowstrings / twisted willow cords",
    "wittingly": "knowingly, deliberately",
    "wont": "accustomed, in the habit of",
    "workfellow": "fellow worker, coworker",
    "wot": "know",
    "wotteth": "knows",
    "wreathen": "twisted, braided",
    "wrest": "twist, distort, pervert",
    "wrested": "twisted, perverted",
    "wroth": "very angry",
    "wrought": "worked, made, accomplished",
    "yonder": "over there",
    "almsdeeds": "charitable gifts, acts of mercy",
    "amain": "with full force, swiftly",
    "ambassage": "diplomatic embassy, message sent by ambassadors",
    "delicates": "dainties, luxuries, fine foods",
    "feignedly": "insincerely, deceitfully, with pretense",
    "fray": "frighten away, drive off",
    "harness": "body armor, military equipment",
    "harnessed": "armed, equipped for battle",
    "inquisition": "judicial inquiry, thorough investigation",
    "jewry": "Judea, the land of the Jews",
    "lothe": "loathe, detest",
    "servitor": "attendant, royal servant",
    "similitude": "likeness, image, comparison",
    "victual": "food, provisions, supplies",
    "weening": "supposing, imagining, thinking",
}

# Verse-specific rules for ambiguous KJV words whose archaic meaning applies only on specific verses:
# (word_or_phrase_lower, meaning, set_of_(book_num, ch, v))
ARCHAIC_VERSE_RULES = [
    ("let", "hinder, restrain (opposite of modern 'allow')", {(20, 5, 4), (290, 43, 13), (520, 1, 13)}),
    ("letteth", "hinders, restrains", {(600, 2, 7)}),
    ("ear", "plow (ground)", {(20, 34, 21), (90, 8, 12), (290, 30, 24)}),
    ("earing", "plowing", {(10, 45, 6), (20, 34, 21)}),
    ("eared", "plowed", {(50, 21, 4)}),
    ("tell", "count, number", {(10, 15, 5), (230, 22, 17), (230, 48, 12), (230, 147, 4)}),
    ("told", "counted, numbered", {(110, 8, 5), (120, 12, 10), (120, 12, 11), (140, 5, 6)}),
    ("tellest", "count, keep track of", {(230, 56, 8)}),
    ("thought", "anxious worry ('take no thought' = do not be anxious)", {
        (90, 9, 5), (470, 6, 25), (470, 6, 27), (470, 6, 28), (470, 6, 31), (470, 6, 34),
        (470, 10, 19), (480, 13, 11), (490, 12, 11), (490, 12, 22), (490, 12, 25), (490, 12, 26),
    }),
    ("suffer", "allow, permit", {
        (20, 12, 23), (470, 3, 15), (470, 8, 21), (470, 19, 14), (480, 5, 19), (480, 10, 14),
        (490, 9, 59), (490, 18, 16), (530, 10, 13), (610, 2, 12),
    }),
    ("suffered", "allowed, permitted", {
        (10, 20, 6), (10, 31, 7), (470, 19, 8), (480, 5, 37), (490, 8, 32), (490, 8, 51),
        (510, 14, 16), (510, 16, 7),
    }),
    ("by and by", "immediately, at once (not 'eventually')", {(470, 13, 21), (480, 6, 25), (490, 17, 7), (490, 21, 9)}),
    ("careful", "anxious, full of worry", {(300, 17, 8), (340, 3, 16), (490, 10, 41), (570, 4, 6)}),
    ("carefulness", "anxious worry", {(530, 7, 32)}),
    ("allow", "approve of", {(490, 11, 48), (520, 7, 15)}),
    ("alloweth", "approves of", {(520, 14, 22)}),
    ("allowed", "approved, found worthy", {(590, 2, 4)}),
    ("study", "strive earnestly, make it your ambition", {(590, 4, 11), (620, 2, 15)}),
    ("charity", "Christian love (Greek agape)", {
        (530, 8, 1), (530, 13, 1), (530, 13, 2), (530, 13, 3), (530, 13, 4), (530, 13, 8),
        (530, 13, 13), (530, 14, 1), (530, 16, 14), (580, 3, 14), (610, 1, 5), (670, 4, 8),
    }),
    ("sincere", "pure, unadulterated", {(670, 2, 2)}),
    ("compass", "circuit, detour ('fetch a compass' = circle around)", {(60, 6, 3), (100, 5, 23), (120, 3, 9), (510, 28, 13)}),
    ("discover", "uncover, lay bare", {(290, 3, 17), (400, 1, 6)}),
    ("discovereth", "strips bare, uncovers", {(230, 29, 9)}),
    ("discovered", "uncovered, laid bare", {(290, 22, 8), (420, 3, 13)}),
    ("communicate", "share generously, give material support", {(550, 6, 6), (610, 6, 18), (650, 13, 16)}),
    ("communicated", "shared generously, gave support", {(570, 4, 14), (570, 4, 15)}),
    ("wealth", "well-being, welfare, good", {(150, 9, 12), (190, 10, 3), (530, 10, 24)}),
    ("simple", "naive, inexperienced, gullible", {
        (240, 1, 4), (240, 1, 22), (240, 1, 32), (240, 7, 7), (240, 14, 15),
        (240, 14, 18), (240, 22, 3), (520, 16, 18), (520, 16, 19),
    }),
    ("doctors", "teachers of the Mosaic Law", {(490, 2, 46), (490, 5, 17)}),
    ("doctor", "teacher of the Mosaic Law", {(510, 5, 34)}),
    ("lawyer", "expert in the Mosaic Law", {(470, 22, 35), (490, 10, 25), (630, 3, 13)}),
    ("lawyers", "experts in the Mosaic Law", {(490, 7, 30), (490, 11, 45), (490, 11, 46), (490, 11, 52), (490, 14, 3)}),
    ("offend", "cause to stumble into sin", {
        (470, 5, 29), (470, 5, 30), (470, 13, 41), (470, 18, 6), (470, 18, 8), (470, 18, 9), (530, 8, 13),
    }),
    ("offence", "stumbling block, trap into sin", {(470, 16, 23), (520, 14, 20)}),
    ("tempt", "test, put to the proof", {(20, 17, 2), (50, 6, 16), (470, 4, 7), (530, 10, 9)}),
    ("tempted", "tested, proved", {(10, 22, 1), (230, 95, 9)}),
    ("want", "lack, be in need of", {(230, 23, 1), (230, 34, 9), (230, 34, 10), (240, 13, 25)}),
    ("wanting", "lacking", {(660, 1, 4)}),
    ("several", "separate, individual", {(120, 15, 5), (140, 11, 12), (470, 25, 15), (530, 12, 11), (730, 21, 21)}),
    ("mean", "ordinary, humble, obscure", {(240, 22, 29), (290, 2, 9), (290, 5, 15), (510, 21, 39)}),
    ("grudge", "grumble, complain", {(230, 59, 15), (660, 5, 9)}),
    ("grudging", "grumbling, complaining", {(670, 4, 9)}),
    ("imagine", "plot, devise", {(230, 2, 1), (230, 38, 12), (410, 1, 9), (510, 4, 25)}),
    ("imagined", "plotted, devised", {(230, 21, 11)}),
    ("rehearse", "recount, relate in detail", {(20, 17, 14), (70, 5, 11)}),
    ("rehearsed", "recounted, related in detail", {(90, 17, 31), (510, 11, 4), (510, 14, 27)}),
    ("curious", "skillfully crafted (OT); or magical/occult (Acts 19:19)", {(20, 28, 8), (20, 35, 32), (510, 19, 19)}),
    ("curiously", "intricately, skillfully", {(230, 139, 15)}),
    ("convenient", "fitting, proper, appropriate", {(240, 30, 8), (520, 1, 28), (560, 5, 4), (640, 1, 8)}),
    ("mortify", "put to death", {(520, 8, 13), (580, 3, 5)}),
    ("frankly", "freely, graciously", {(490, 7, 42)}),
    ("honest", "honorable, noble, commendable", {(520, 12, 17), (540, 8, 21), (540, 13, 7), (570, 4, 8), (670, 2, 12)}),
    ("nephews", "grandchildren, descendants", {(70, 12, 14), (610, 5, 4)}),
    ("nephew", "grandson, descendant", {(220, 18, 19), (290, 14, 22)}),
    ("ghost", "spirit, breath of life ('gave up the ghost' = breathed his last, died)", {
        (10, 25, 8), (10, 35, 29), (10, 49, 33), (220, 14, 10), (470, 27, 50),
        (480, 15, 37), (490, 23, 46), (500, 19, 30), (510, 5, 5), (510, 12, 23),
    }),
]

# Fast lookup: (book_num, ch, v) -> dict[word_lower -> meaning]
_VERSE_ARCHAIC_MAP = {}
for _term, _meaning, _vset in ARCHAIC_VERSE_RULES:
    for _vk in _vset:
        _VERSE_ARCHAIC_MAP.setdefault(_vk, {})[_term] = _meaning

_ARCHAIC_WORD_RE = re.compile(r"\b([A-Za-z]+)\b")


def build_robinson_morph_rows():
    """Return MyBible morphology_indications rows covering all Robinson NT Greek codes."""
    rows = []
    # Part 0 (first hyphen-part: applicable_to = "")
    pos = {
        "N": "Noun", "V": "Verb", "A": "Adjective", "T": "Definite Article",
        "P": "Personal Pronoun", "R": "Relative Pronoun", "D": "Demonstrative Pronoun",
        "I": "Interrogative Pronoun", "X": "Indefinite Pronoun", "F": "Reflexive Pronoun",
        "C": "Reciprocal Pronoun", "S": "Possessive Pronoun", "K": "Correlative Pronoun",
        "Q": "Correlative/Interrogative Pronoun",
        "ADV": "Adverb", "CONJ": "Conjunction", "PREP": "Preposition", "PRT": "Particle",
        "COND": "Conditional Particle", "INJ": "Interjection",
        "HEB": "Hebrew Transliterated Word", "ARAM": "Aramaic Transliterated Word",
    }
    for code, desc in pos.items():
        rows.append((code, "", "en", desc))

    # Suffix modifiers applicable to any POS
    suffixes = {
        "N": "Negative", "I": "Interrogative", "C": "Comparative", "S": "Superlative",
        "K": "Crasis (contracted)", "ABB": "Abbreviated", "ATT": "Attic Greek form",
        "M": "Middle significance", "P": "Particle attached",
    }
    for code, desc in suffixes.items():
        if code not in pos:
            rows.append((code, "", "en", desc))
    rows.append(("N", "PRT", "en", "Negative"))
    rows.append(("I", "PRT", "en", "Interrogative"))
    rows.append(("C", "ADV", "en", "Comparative"))
    rows.append(("S", "ADV", "en", "Superlative"))
    rows.append(("I", "ADV", "en", "Interrogative"))
    rows.append(("N", "ADV", "en", "Negative"))
    rows.append(("C", "A", "en", "Comparative"))
    rows.append(("S", "A", "en", "Superlative"))
    rows.append(("C", "COND", "en", "Crasis"))

    # Case + Number + Gender for declinable parts of speech (N, A, T, P, R, D, I, X, F, C, S, K, Q)
    cases = {"N": "Nominative", "G": "Genitive", "D": "Dative", "A": "Accusative", "V": "Vocative"}
    nums = {"S": "Singular", "P": "Plural"}
    gends = {"M": "Masculine", "F": "Feminine", "N": "Neuter"}
    declinables = ["N", "A", "T", "P", "R", "D", "I", "X", "F", "C", "S", "K", "Q"]
    for c_k, c_v in cases.items():
        for n_k, n_v in nums.items():
            # Case+Number (without gender, e.g. P-1NS / P-2GS / N-PRI)
            for p_k, p_v in [("1", "1st Person "), ("2", "2nd Person "), ("3", "3rd Person "), ("", "")]:
                if p_k:
                    rows.append((f"{p_k}{c_k}{n_k}", "P", "en", f"{p_v}{c_v} {n_v}"))
                    for g_k, g_v in gends.items():
                        rows.append((f"{p_k}{c_k}{n_k}{g_k}", "F", "en", f"{p_v}{c_v} {n_v} {g_v}"))
                        rows.append((f"{p_k}{c_k}{n_k}{g_k}", "S", "en", f"{p_v}{c_v} {n_v} {g_v}"))
                        rows.append((f"{p_k}{n_k}{c_k}{n_k}{g_k}", "S", "en", f"{p_v}{c_v} {n_v} {g_v}"))
            for g_k, g_v in gends.items():
                cng = f"{c_k}{n_k}{g_k}"
                meaning = f"{c_v} {n_v} {g_v}"
                rows.append((cng, "", "en", meaning))
                rows.append((cng, "V", "en", meaning))
    for spec, desc in [
        ("PRI", "Proper Noun Indeclinable"), ("NUI", "Numeral Indeclinable"),
        ("OI", "Indeclinable"), ("LI", "Letter Indeclinable"),
    ]:
        rows.append((spec, "", "en", desc))

    # Verb Tense + Voice + Mood (applicable_to = "V")
    tenses = {
        "P": "Present", "I": "Imperfect", "F": "Future", "2F": "Second Future",
        "A": "Aorist", "2A": "Second Aorist", "R": "Perfect", "2R": "Second Perfect",
        "L": "Pluperfect", "2L": "Second Pluperfect", "X": "No Tense Stated",
    }
    voices = {
        "A": "Active", "M": "Middle", "P": "Passive", "E": "Middle or Passive",
        "D": "Middle Deponent", "O": "Passive Deponent", "N": "Middle/Passive Deponent",
        "Q": "Impersonal Active", "X": "No Voice Stated",
    }
    moods = {
        "I": "Indicative", "S": "Subjunctive", "O": "Optative", "M": "Imperative",
        "N": "Infinitive", "P": "Participle", "R": "Imperative Participle",
    }
    for t_k, t_v in tenses.items():
        for v_k, v_v in voices.items():
            for m_k, m_v in moods.items():
                rows.append((f"{t_k}{v_k}{m_k}", "V", "en", f"{t_v} {v_v} {m_v}"))

    # Verb Person + Number (applicable_to = "V")
    for p_k, p_v in [("1", "1st Person"), ("2", "2nd Person"), ("3", "3rd Person")]:
        for n_k, n_v in nums.items():
            rows.append((f"{p_k}{n_k}", "V", "en", f"{p_v} {n_v}"))

    # Deduplicate by (indication, applicable_to, language)
    seen = {}
    for ind, app, lang, meaning in rows:
        seen.setdefault((ind, app, lang), meaning)
    return [(k[0], k[1], k[2], v) for k, v in sorted(seen.items())]


def load_hebrew_morph_rows(kjv_cache):
    """Load all 135 Hebrew TH8xxx morphology definitions."""
    p = os.path.join(kjv_cache, "hebrew_morph.json")
    data = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    # Fallback entries for the 4 non-verb special TH tags in kjvfull.xml
    fallbacks = {
        "TH8674": "Aramaic Proper Name",
        "TH8675": "Hebrew Marginal Reading (Ketiv/Qere)",
        "TH8676": "Alternative Hebrew Reading",
        "TH8677": "Alternative Hebrew Grammatical Form",
    }
    for k, v in fallbacks.items():
        data.setdefault(k, v)
    return [(k, "", "en", v) for k, v in sorted(data.items())]


def parse_strong_morph_list(w_el):
    """Return list of individual '<S>num</S>[<m>code</m>]' units for an OSIS <w> element."""
    lemmas = (w_el.attrib.get("lemma") or "").split()
    morphs = (w_el.attrib.get("morph") or "").split()
    s_nums = []
    for lm in lemmas:
        m = re.match(r"^strong:[HG]0*(\d+)$", lm)
        if m:
            num = m.group(1)
            if 1 <= len(num) <= 4:
                s_nums.append(num)
    m_codes = []
    for mp in morphs:
        if mp.startswith("robinson:"):
            m_codes.append(mp[len("robinson:") :])
        elif mp.startswith("strongMorph:"):
            m_codes.append(mp[len("strongMorph:") :])

    units = []
    if s_nums:
        offset = max(0, len(s_nums) - len(m_codes))
        for idx, s in enumerate(s_nums):
            u = f"<S>{s}</S>"
            mi = idx - offset
            if 0 <= mi < len(m_codes):
                u += f"<m>{m_codes[mi]}</m>"
            units.append(u)
    return units


def parse_strong_morph_pairs(w_el):
    return "".join(parse_strong_morph_list(w_el))


def format_kjv_margin_note(raw_note, link_fn, style_fn):
    """Format an original 1611/1769 KJV marginal note cleanly."""
    t = re.sub(r"\s+", " ", raw_note).strip()
    if ":" in t and t.index(":") < 55:
        head, body = t.split(":", 1)
        out = (
            f"<p><b><font color='%COLOR_RED%'>KJV Margin</font></b> — "
            f"<span class='lemma'><b><font color='%COLOR_GREEN%'>{html.escape(head.strip())}</font></b></span>: "
            f"{html.escape(body.strip())}</p>"
        )
    else:
        out = f"<p><b><font color='%COLOR_RED%'>KJV Margin</font></b> — {html.escape(t)}</p>"
    return style_fn(link_fn(out))


def format_archaic_note(word, meaning):
    return (
        f"<p><b><font color='%COLOR_PURPLE%'>Archaic Word</font></b> — "
        f"<span class='lemma'><b><font color='%COLOR_GREEN%'>{html.escape(word)}</font></b></span>: "
        f"{html.escape(meaning)}</p>"
    )


# Pure Cambridge Edition (PCE ~1900) word-level alignment over CrossWire KJV2006
PCE_WORD_MAP = {
    "enquire": "inquire", "enquired": "inquired", "enquiry": "inquiry", "enquirest": "inquirest",
    "counsellor": "counseller", "counsellors": "counsellers",
    "razor": "rasor", "expenses": "expences", "ankles": "ancles", "instructers": "instructors",
}
_PCE_WORD_RE = re.compile(r"\b(" + "|".join(PCE_WORD_MAP.keys()) + r")\b", re.I)


def apply_pce_word_spelling(txt, book_num, ch, v):
    """Apply Pure Cambridge Edition (PCE 1900) spellings/readings to plain text before tagging."""
    def _repl(m):
        w = m.group(0)
        rep = PCE_WORD_MAP[w.lower()]
        if w.isupper():
            return rep.upper()
        if w[0].isupper():
            return rep[0].upper() + rep[1:]
        return rep

    txt = _PCE_WORD_RE.sub(_repl, txt)
    # Normalize inconsistent æ ligatures in kjvfull.xml (e.g. Luke) to searchable ASCII 'ae'
    txt = txt.replace("æ", "ae").replace("Æ", "Ae")
    # Specific PCE proper-name & reading fixes
    if (book_num, ch, v) in ((90, 28, 7), (230, 83, 10)):
        txt = txt.replace("Endor", "En-dor")
    elif (book_num, ch, v) == (120, 19, 37):
        txt = txt.replace("Esar–haddon", "Esarhaddon").replace("Esar-haddon", "Esarhaddon")
    elif (book_num, ch, v) == (130, 27, 12):
        txt = txt.replace("Abi–ezer", "Abiezer").replace("Abi-ezer", "Abiezer")
    elif (book_num, ch, v) == (530, 16, 22):
        txt = txt.replace("Maranatha", "Maran-atha")
    elif (book_num, ch, v) == (150, 2, 26):
        txt = txt.replace("Gaba", "Geba")
    return txt


def attach_punct_before_strongs(txt):
    """Place trailing punctuation before <S>/<m> tags per official MyBible spec ('earth.<S>776</S>').

    Prevents MyBible from line-breaking before an orphaned period, comma, colon, or semicolon.
    """
    # 1. Red-letter punctuation sitting in its own <J>.</J> after <S>/<m>
    txt = re.sub(
        r"(</J>)((?:<[Sm]>[^<]+</[Sm]>)+)<J>([.,;:?!)\"”’]+)</J>",
        r"\3\1\2",
        txt,
    )
    # 2. Plain punctuation sitting directly after <S>/<m> (and optional inline <f>)
    txt = re.sub(
        r"(</(?:i|J)>)?((?:<[Smf]>[^<]+</[Smf]>)+)([.,;:?!)\"”’]+)",
        lambda m: f"{m.group(3)}{m.group(1) or ''}{m.group(2)}",
        txt,
    )
    # 3. Red-letter punctuation after <S>/<m>/<f>
    txt = re.sub(
        r"(</J>)((?:<[Smf]>[^<]+</[Smf]>)+)<J>([.,;:?!)\"”’]+)</J>",
        r"\3\1\2",
        txt,
    )
    # 4. Merge adjacent red-letter punctuation after italics: </J><J>.</J> -> .</J>
    txt = re.sub(r"</J><J>([.,;:?!)\"”’]+)</J>", r"\1</J>", txt)
    return txt


def apply_pce_verse_patch(book_num, ch, v, verse_html):
    """Apply verse-level PCE phrase adjustments without touching Strong's/morphology tags."""
    if (book_num, ch, v) == (20, 23, 23):
        verse_html = re.sub(r", (the(?:<S>\d+</S>)* Hivites)", r", and \1", verse_html)
    return verse_html


USFM_BOOK_MAP = {
    "GEN": 10, "EXO": 20, "LEV": 30, "NUM": 40, "DEU": 50, "JOS": 60, "JDG": 70, "RUT": 80,
    "1SA": 90, "2SA": 100, "1KI": 110, "2KI": 120, "1CH": 130, "2CH": 140, "EZR": 150,
    "NEH": 160, "EST": 190, "JOB": 220, "PSA": 230, "PRO": 240, "ECC": 250, "SNG": 260,
    "ISA": 290, "JER": 300, "LAM": 310, "EZK": 330, "DAN": 340, "HOS": 350, "JOL": 360,
    "AMO": 370, "OBA": 380, "JON": 390, "MIC": 400, "NAM": 410, "HAB": 420, "ZEP": 430,
    "HAG": 440, "ZEC": 450, "MAL": 460, "MAT": 470, "MRK": 480, "LUK": 490, "JHN": 500,
    "ACT": 510, "ROM": 520, "1CO": 530, "2CO": 540, "GAL": 550, "EPH": 560, "PHP": 570,
    "COL": 580, "1TH": 590, "2TH": 600, "1TI": 610, "2TI": 620, "TIT": 630, "PHM": 640,
    "HEB": 650, "JAS": 660, "1PE": 670, "2PE": 680, "1JN": 690, "2JN": 700, "3JN": 710,
    "JUD": 720, "REV": 730,
}


def load_cpb_poetry(kjv_cache):
    """Extract poetic verses & intra-verse line breaks from 1873 Cambridge Paragraph Bible USFM."""
    zp = os.path.join(kjv_cache, "engkjvcpb_usfm.zip")
    if not os.path.exists(zp):
        req = urllib.request.Request(
            "https://ebible.org/Scriptures/engkjvcpb_usfm.zip",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            open(zp, "wb").write(r.read())

    poetry = {}  # (book_num, ch, v) -> list of plain poetic lines
    with zipfile.ZipFile(zp) as zf:
        for fn in zf.namelist():
            if not fn.endswith((".usfm", ".sfm")):
                continue
            raw = zf.read(fn).decode("utf-8", errors="replace")
            m_id = re.search(r"^\\id\s+([A-Z0-9]{3})\b", raw, re.M)
            if not m_id or m_id.group(1) not in USFM_BOOK_MAP:
                continue
            bnum = USFM_BOOK_MAP[m_id.group(1)]
            cur_c = 0
            cur_v = 0
            in_q = False
            v_lines = []

            def flush_cpb():
                nonlocal cur_v, v_lines
                if cur_c > 0 and cur_v > 0 and v_lines:
                    poetry[(bnum, cur_c, cur_v)] = v_lines
                cur_v = 0
                v_lines = []

            def clean_usfm_line(s):
                s = re.sub(r"\\f\s.*?\\f\*", "", s)
                s = re.sub(r"\\x\s.*?\\x\*", "", s)
                s = re.sub(r"\\[a-z0-9]+\*?", "", s)
                return re.sub(r"\s+", " ", s).strip()

            for line in raw.splitlines():
                ls = line.strip()
                if not ls:
                    continue
                if ls.startswith("\\c "):
                    flush_cpb()
                    m_c = re.match(r"^\\c\s+(\d+)", ls)
                    if m_c:
                        cur_c = int(m_c.group(1))
                    in_q = False
                elif re.match(r"^\\q[1-4]?\b", ls):
                    in_q = True
                    rest = re.sub(r"^\\q[1-4]?\s*", "", ls)
                    if rest and cur_v > 0:
                        cleaned = clean_usfm_line(rest)
                        if cleaned:
                            v_lines.append(cleaned)
                elif re.match(r"^\\(?:p|m|s|b|li|d|nb|pc|pi)\b", ls):
                    in_q = False
                elif ls.startswith("\\v "):
                    flush_cpb()
                    m_v = re.match(r"^\\v\s+(\d+)\s*(.*)$", ls)
                    if m_v and in_q:
                        cur_v = int(m_v.group(1))
                        cleaned = clean_usfm_line(m_v.group(2))
                        if cleaned:
                            v_lines.append(cleaned)
            flush_cpb()
    return poetry


def apply_poetry_formatting(verse_html, cpb_lines):
    """Wrap poetic verse in <t>...</t> and insert <br/> at safe top-level CPB line breaks."""
    lead_pb = ""
    body = verse_html
    if body.startswith("<pb/>"):
        lead_pb = "<pb/>"
        body = body[5:].lstrip()

    # Insert <br/> before subsequent poetic lines when we can find an exact top-level word match
    if len(cpb_lines) >= 2:
        # Walk top-level text positions (depth == 0, outside <S>/<m>/<f>/<J>/<i>)
        # Split body into tokens keeping track of tag depth
        tokens = re.split(r"(<[^>]+>)", body)
        search_start_tok = 0
        for line_txt in cpb_lines[1:]:
            target_words = [w.lower() for w in re.findall(r"[A-Za-z]+", line_txt)[:3]]
            if len(target_words) < 2:
                continue
            # Build sequence of (tok_idx, char_pos_in_tok, word_lower) at depth 0 (outside <S>/<m>/<f>)
            words_pos = []
            skip_tag = None
            open_inline = 0
            for ti in range(search_start_tok, len(tokens)):
                tk = tokens[ti]
                if not tk:
                    continue
                if tk.startswith("<"):
                    if tk in ("<S>", "<m>", "<f>"):
                        skip_tag = tk[1]
                    elif skip_tag and tk == f"</{skip_tag}>":
                        skip_tag = None
                    elif tk in ("<J>", "<i>"):
                        open_inline += 1
                    elif tk in ("</J>", "</i>") and open_inline > 0:
                        open_inline -= 1
                    continue
                if skip_tag:
                    continue
                for wm in re.finditer(r"[A-Za-z]+", tk):
                    words_pos.append((ti, wm.start(), wm.group(0).lower(), open_inline))

            # Locate target_words sequence
            found_idx = None
            tlen = len(target_words)
            for wi in range(1, len(words_pos) - tlen + 1):
                if [words_pos[wi + k][2] for k in range(tlen)] == target_words:
                    found_idx = wi
                    break
            if found_idx is not None:
                ti, cpos, _, inl = words_pos[found_idx]
                if inl == 0:
                    # Insert <br/> cleanly right before this word
                    tk = tokens[ti]
                    tokens[ti] = tk[:cpos].rstrip() + "<br/>" + tk[cpos:]
                    search_start_tok = ti + 1
                else:
                    # Inside <J> or <i>: place <br/> right before the opening tag immediately preceding ti
                    ins_ti = ti
                    while ins_ti > 0 and tokens[ins_ti - 1] in ("<J>", "<i>"):
                        ins_ti -= 1
                    if cpos == 0 and ins_ti > 0:
                        tokens[ins_ti - 1] = tokens[ins_ti - 1].rstrip() + "<br/>"
                        search_start_tok = ti + 1
        body = "".join(tokens)

    return f"{lead_pb}<t>{body}</t>"


def load_henry_intros_and_headings(cache_dir):
    """Load 66 book introductions and ~3,500 section subheadings from built Henry SQLite3."""
    henry_db = os.path.join(cache_dir, "Henry.commentaries.SQLite3")
    intros = {}
    headings = []  # (book_num, ch, v, title)
    if not os.path.exists(henry_db):
        return intros, headings
    con = sqlite3.connect(henry_db)
    for bnum, txt in con.execute("SELECT book_number, text FROM commentaries WHERE chapter_number_from=0"):
        # Strip CCEL title-page spaced-letter headings (e.g. 'W I T H  P R A C T I C A L', 'EXPOSITION,')
        cleaned_intro = re.sub(
            r"<h4><font[^>]*>(?:(?:[A-Z]\s+){3,}[A-Z][^<]*|EXPOSITION,?|AN|ON THE|OF THE|OF|THE|OLD TESTAMENT\.?|NEW TESTAMENT\.?)</font></h4>",
            "",
            txt,
        )
        cleaned_intro = re.sub(r"<p><b>(?:AN|THE|OF)</b></p>", "", cleaned_intro)
        intros[bnum] = cleaned_intro.strip()

    # Collect first <h4> heading per passage (from content_fragments + single-verse rows)
    raw_headings = []
    seen_pos = set()
    h4_re = re.compile(r"<h4>(?:<font[^>]*>)?(.*?)(?:</font>)?</h4>", re.S)

    def clean_heading(raw_h):
        h = html.unescape(re.sub(r"<[^>]+>", "", raw_h)).strip()
        h = re.sub(r"\s*\((?:B\.?\s*C\.?|A\.?\s*D\.?)[^)]*\)", "", h, flags=re.I).strip()
        h = h.rstrip(".").strip()
        return h

    if con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='content_fragments'").fetchone():
        for fid, fhtml in con.execute("SELECT id, fragment FROM content_fragments"):
            m_id = re.match(r"^p_(\d+)_(\d+)_(\d+)_(\d+)$", fid)
            if not m_id:
                continue
            b, c, v = int(m_id.group(1)), int(m_id.group(2)), int(m_id.group(3))
            mh = h4_re.search(fhtml)
            if mh and (b, c, v) not in seen_pos:
                title = clean_heading(mh.group(1))
                if title and len(title) <= 140:
                    seen_pos.add((b, c, v))
                    raw_headings.append((b, c, v, title))

    for b, c, v, txt in con.execute(
        "SELECT book_number, chapter_number_from, verse_number_from, text "
        "FROM commentaries WHERE chapter_number_from > 0 AND verse_number_from > 0 AND text NOT LIKE '<!-- INCLUDE%'"
    ):
        mh = h4_re.search(txt)
        if mh and (b, c, v) not in seen_pos:
            title = clean_heading(mh.group(1))
            if title and len(title) <= 140:
                seen_pos.add((b, c, v))
                raw_headings.append((b, c, v, title))

    # Sort canonically and deduplicate consecutive identical headings within the same chapter
    raw_headings.sort(key=lambda r: (r[0], r[1], r[2]))
    last_in_chap = {}
    for b, c, v, title in raw_headings:
        if last_in_chap.get((b, c)) == title.lower():
            continue
        last_in_chap[(b, c)] = title.lower()
        headings.append((b, c, v, title))

    con.close()
    return intros, headings


_WORD_TOKEN_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?")

APOCRYPHA_USFM_MAP = {
    "1ES": 165, "2ES": 468, "TOB": 170, "JDT": 180, "ESG": 192,
    "WIS": 270, "SIR": 280, "BAR": 320, "S3Y": 323, "SUS": 325,
    "BEL": 345, "MAN": 145, "1MA": 462, "2MA": 464,
}

# Book introductions for the 15 KJV Apocrypha / Deuterocanonical books
APOCRYPHA_BOOK_INTROS = {
    165: (
        "<h4><font color='%COLOR_RED%'>1 Esdras</font></h4>"
        "<p><b>1 Esdras</b> (called <em>3 Esdras</em> in the Latin Vulgate and <em>Esdras A</em> in the Septuagint) "
        "is a Greek historical compilation from the second century B.C. retelling the fall of Judah and the return "
        "from Babylonian exile. It parallels 2 Chron. 35:1-36:23, the entire book of Ezra, and Neh. 7:73-8:12, "
        "while adding the famous court tale of Darius's three bodyguards debating what is strongest—wine, the king, "
        "women, or truth (ch. 3–4).</p>"
        "<p>In the original 1611 King James Bible, 1 Esdras opens the Apocrypha section placed between the Old and "
        "New Testaments as historically and morally instructive writings outside the Hebrew canon.</p>"
    ),
    468: (
        "<h4><font color='%COLOR_RED%'>2 Esdras</font></h4>"
        "<p><b>2 Esdras</b> (known as <em>4 Esdras</em> in the Vulgate appendix) is a Jewish apocalyptic work "
        "preserved chiefly in Latin. Its core (ch. 3–14, composed around A.D. 100 after the destruction of Jerusalem "
        "by Rome) consists of seven visions granted to Ezra as he wrestles with the problem of evil, human sin, the "
        "fate of Israel, and the coming Messianic age under the guidance of the angel Uriel. Chapters 1–2 (<em>5 Ezra</em>) "
        "and 15–16 (<em>6 Ezra</em>) are later Christian prophetic additions.</p>"
        "<p>The KJV follows the 1611/1769 Latin-based text (where chapter 7 contains 70 verses, prior to R. L. Bensly's "
        "1875 recovery of the missing Latin leaf).</p>"
    ),
    170: (
        "<h4><font color='%COLOR_RED%'>Tobit</font></h4>"
        "<p><b>Tobit</b> is a second-century B.C. Jewish narrative originally written in Aramaic or Hebrew (fragments "
        "were discovered at Qumran) and preserved in Greek Septuagint manuscripts. Set among northern Israelite "
        "exiles in Nineveh after the Assyrian deportation (compare 2 Kings 17:3-6), it tells of the pious, blind "
        "Tobit, his son Tobias, the afflicted Sarah of Ecbatana, and the disguised angel Raphael.</p>"
        "<p>Its central themes are steadfast covenant piety in exile, prayer, almsgiving, honoring parents, marriage "
        "fidelity, and God's unseen providence over his people.</p>"
    ),
    180: (
        "<h4><font color='%COLOR_RED%'>Judith</font></h4>"
        "<p><b>Judith</b> is a second-century B.C. Jewish historical-theological narrative (probably composed in "
        "Hebrew during the Maccabean era and preserved in Greek). Blending historical names from the Assyrian, "
        "Babylonian, and Persian periods into a dramatic literary setting, it recounts how the widow Judith of "
        "Bethulia saves Judea from the besieging general Holofernes through prayer, courage, and stratagem.</p>"
        "<p>Like the narratives of Deborah and Jael (Judg. 4:4-22) and Esther, Judith celebrates God's deliverance "
        "of the weak against arrogant imperial power.</p>"
    ),
    192: (
        "<h4><font color='%COLOR_RED%'>The Rest of the Chapters of the Book of Esther</font></h4>"
        "<p><em>Which are found neither in the Hebrew, nor in the Chaldee.</em> These six Greek Septuagint additions "
        "to the book of Esther (dating to the second or first century B.C.) supply Mordecai's prophetic dream, the "
        "texts of Artaxerxes' two royal edicts, the explicit prayers of Mordecai and Esther, an expanded account of "
        "Esther's audience before the king, and the Greek colophon.</p>"
        "<p>Because Jerome gathered them at the end of the Latin Vulgate Esther as chapters 10:4–16:24, the 1611 KJV "
        "prints them in that sequence. To conform to MyBible's 1-based chapter numbering without gaps, chapters "
        "<b>1–7</b> here correspond directly to KJV Esther <b>10:4–13</b> and <b>11–16</b> (each chapter heading "
        "displays its traditional KJV chapter number and its placement in the Greek text).</p>"
    ),
    270: (
        "<h4><font color='%COLOR_RED%'>The Wisdom of Solomon</font></h4>"
        "<p><b>The Wisdom of Solomon</b> was composed in Greek by an Alexandrian Jewish scholar in the first century "
        "B.C. Speaking in the literary persona of King Solomon (compare 1 Kings 3:5-14), it commends divine Wisdom "
        "to earthly rulers and diaspora Jews living amid Hellenistic philosophy and idolatry.</p>"
        "<p>The book falls into three major parts: (1) Wisdom and the immortality of the righteous (ch. 1–5); "
        "(2) the nature, praise, and prayer for Wisdom (ch. 6–9); and (3) Wisdom's saving work in Israel's history "
        "from Adam through the Exodus, alongside a sustained critique of idolatry (ch. 10–19).</p>"
    ),
    280: (
        "<h4><font color='%COLOR_RED%'>Ecclesiasticus (The Wisdom of Jesus the Son of Sirach)</font></h4>"
        "<p><b>Ecclesiasticus</b> (also called <em>Sirach</em> or <em>Ben Sira</em>) is the longest wisdom book of "
        "the Apocrypha. Originally written in Hebrew in Jerusalem around 190–175 B.C. by Jesus (Yeshua) ben Sirach "
        "and translated into Greek in Egypt by his grandson after 132 B.C., it stands in the tradition of Proverbs "
        "and Ecclesiastes.</p>"
        "<p>Its 51 chapters offer practical counsel on the fear of the Lord, humility, friendship, speech, family, "
        "vocation, medicine, and creation, culminating in the celebrated hymn praising Israel's heroes of faith "
        "(ch. 44–50) and Sirach's closing prayer of thanksgiving (ch. 51).</p>"
    ),
    320: (
        "<h4><font color='%COLOR_RED%'>Baruch</font></h4>"
        "<p><b>Baruch</b> is attributed to Baruch son of Neriah, the scribe and companion of Jeremiah (Jer. 36:4-32), "
        "and was likely compiled in the second or first century B.C. from Hebrew and Greek sources. It comprises a "
        "narrative introduction and corporate penitential prayer of the Babylonian exiles (ch. 1:1–3:8, echoing "
        "Dan. 9:4-19), a poem praising divine Wisdom identified with God's Law (ch. 3:9–4:4), and prophetic songs "
        "of comfort promising Jerusalem's restoration (ch. 4:5–5:9).</p>"
        "<p>In the KJV printed editions, the <em>Epistle of Jeremy</em> appears as Baruch chapter 6; following "
        "standard MyBible book numbering, it is presented here as the next book (<b>Epistle of Jeremy</b>).</p>"
    ),
    315: (
        "<h4><font color='%COLOR_RED%'>The Epistle of Jeremy (Letter of Jeremiah)</font></h4>"
        "<p><em>A copy of an epistle, which Jeremy sent unto them which were to be led captives into Babylon by the "
        "king of the Babylonians, to certify them, as it was commanded him of God.</em></p>"
        "<p>Modeled on Jeremiah's canonical letter to the exiles (Jer. 29:1-23) and the anti-idol polemics of "
        "Isa. 44:9-20 and Jer. 10:1-16, this Greek treatise (probably fourth–second century B.C.) warns Jews in "
        "Babylon not to fear or worship lifeless pagan idols of wood, silver, and gold. In the 1611 KJV it is "
        "printed as Baruch chapter 6; here it occupies its standard MyBible book slot immediately after Baruch.</p>"
    ),
    323: (
        "<h4><font color='%COLOR_RED%'>The Song of the Three Holy Children</font></h4>"
        "<p><em>Which followeth in the third chapter of Daniel after this place, 'fell down bound into the midst of "
        "the burning fiery furnace' (Dan. 3:23).</em></p>"
        "<p>Preserved in the Septuagint and Theodotion Greek versions of Daniel, this addition contains two famous "
        "liturgical pieces: the penitential <b>Prayer of Azariah</b> (Abed-nego) confessing Israel's sins in the "
        "furnace (vv. 1–22), a brief prose note on the angel cooling the flames (vv. 23–27), and the celebratory "
        "<b>Song of the Three</b> (the <em>Benedicite</em>, vv. 28–68), calling all creation to bless the Lord "
        "(compare Ps. 148:1-14).</p>"
    ),
    325: (
        "<h4><font color='%COLOR_RED%'>The History of Susanna</font></h4>"
        "<p><em>Set apart from the beginning of Daniel, because it is not in Hebrew, as neither the narration of "
        "Bel and the Dragon.</em></p>"
        "<p>Found in the Greek versions of Daniel (as chapter 13 in the Vulgate), this courtroom narrative from the "
        "second or first century B.C. tells how two corrupt Babylonian elders falsely accuse the devout Susanna "
        "of adultery, and how young Daniel exposes their perjury by cross-examining them separately, vindicating "
        "innocent blood.</p>"
    ),
    345: (
        "<h4><font color='%COLOR_RED%'>Bel and the Dragon</font></h4>"
        "<p><em>The History of the Destruction of Bel and the Dragon, cut off from the end of Daniel.</em></p>"
        "<p>Preserved in Greek Daniel (chapter 14 in the Vulgate), this pair of satirical narratives from the second "
        "century B.C. depicts Daniel under King Cyrus exposing the secret deceit of the priests of the idol Bel "
        "(vv. 1–22), destroying a revered Babylonian serpent (vv. 23–27), and being preserved in the lions' den where "
        "God sends Habakkuk to bring him food (vv. 28–42; compare Dan. 6:16-23).</p>"
    ),
    145: (
        "<h4><font color='%COLOR_RED%'>The Prayer of Manasses</font></h4>"
        "<p><em>The Prayer of Manasses King of Juda, when he was holden captive in Babylon.</em></p>"
        "<p>Inspired by 2 Chron. 33:11-19—which records that the wicked king Manasseh humbled himself in Babylonian "
        "captivity and prayed to God, and that his prayer was written in the chronicles of the seers—this brief, "
        "eloquent penitential prayer (15 verses, likely second or first century B.C. in Greek) praises God's "
        "creating majesty, confesses unnumbered sins, and pleads for mercy and forgiveness.</p>"
    ),
    462: (
        "<h4><font color='%COLOR_RED%'>1 Maccabees</font></h4>"
        "<p><b>1 Maccabees</b> is the premier primary historical source for the Jewish revolt against Seleucid rule "
        "between 175 and 134 B.C. Composed in Hebrew in Judea around 100 B.C. and preserved in Greek, it chronicles "
        "Antiochus IV Epiphanes's desecration of the Jerusalem temple (167 B.C.), the resistance of the priest "
        "Mattathias, the victories of Judas Maccabeus and rededication of the temple (Hanukkah, ch. 4; compare "
        "John 10:22), and the leadership of Jonathan and Simon establishing the Hasmonean dynasty.</p>"
    ),
    464: (
        "<h4><font color='%COLOR_RED%'>2 Maccabees</font></h4>"
        "<p><b>2 Maccabees</b> is not a sequel to 1 Maccabees, but an independent Greek theological history "
        "(abridged from a lost five-volume work by Jason of Cyrene, late second century B.C.) covering the period "
        "from ca. 180 to 161 B.C.—from Heliodorus's thwarted raid on the temple through Judas Maccabeus's triumph "
        "over Nicanor.</p>"
        "<p>Written in rhetorical Hellenistic Greek, it emphasizes the sanctity of the temple, divine retribution "
        "against persecutors, the steadfastness of the martyrs (ch. 6–7; compare Heb. 11:35), and faith in the "
        "resurrection of the dead.</p>"
    ),
}

# Section subheadings covering all 172 chapters (+ major divisions) of the 15 Apocrypha books
APOCRYPHA_SUBHEADINGS = [
    # 1 Esdras (165)
    (165, 1, 1, "Josiah Keeps the Passover in Jerusalem"),
    (165, 1, 25, "Death of Josiah and the Last Kings of Judah"),
    (165, 1, 47, "Destruction of Jerusalem and Babylonian Captivity"),
    (165, 2, 1, "Decree of Cyrus to Rebuild the Temple"),
    (165, 2, 16, "Opposition under Artaxerxes Halts the Work"),
    (165, 3, 1, "Darius's Feast and the Contest of the Three Guards"),
    (165, 3, 17, "The First Guard Praises the Strength of Wine"),
    (165, 4, 1, "The Second Guard Praises the Strength of the King"),
    (165, 4, 13, "Zerubbabel Praises Women and Above All Truth"),
    (165, 4, 42, "Darius Grants Zerubbabel's Petition for Jerusalem"),
    (165, 5, 1, "The Exiles Returning with Zerubbabel"),
    (165, 5, 47, "The Altar Built and the Temple Foundation Laid"),
    (165, 6, 1, "Haggai and Zechariah Urge Rebuilding; Sisinnes's Inquiry"),
    (165, 6, 23, "Darius Confirms Cyrus's Decree"),
    (165, 7, 1, "Completion and Dedication of the Second Temple"),
    (165, 8, 1, "Ezra's Commission from Artaxerxes and Journey to Judah"),
    (165, 8, 68, "Ezra Mourns and Confesses Israel's Mixed Marriages"),
    (165, 9, 1, "The Putting Away of Foreign Wives"),
    (165, 9, 37, "Ezra Reads the Law to the Assembled People"),
    # 2 Esdras (468)
    (468, 1, 1, "Ezra's Call and God's Indictment of Unfaithful Israel"),
    (468, 2, 1, "Jerusalem Forsaken and a New People Chosen"),
    (468, 2, 42, "Vision of the Son of God Crowning the Faithful"),
    (468, 3, 1, "First Vision: Ezra's Lament Over Zion and Adam's Fall"),
    (468, 4, 1, "Uriel Answers Ezra on the Unsearchable Ways of God"),
    (468, 5, 1, "Signs of the End and Second Vision: Why Israel Suffers"),
    (468, 6, 1, "The Appointed Time of the End and Signs of the New Age"),
    (468, 6, 35, "Third Vision: Creation and Israel's Inheritance"),
    (468, 7, 1, "The Narrow Way, the Coming Judgment, and the Few Saved"),
    (468, 8, 1, "Ezra's Prayer for Mercy Upon Sinners"),
    (468, 9, 1, "Signs of the Last Times and the Preservation of the Law"),
    (468, 9, 38, "Fourth Vision: The Mourning Woman in the Field"),
    (468, 10, 1, "The Mourning Woman Transformed into the Heavenly Zion"),
    (468, 11, 1, "Fifth Vision: The Eagle Rising from the Sea"),
    (468, 12, 1, "The Lion Rebukes the Eagle; Interpretation of the Vision"),
    (468, 13, 1, "Sixth Vision: The Man Rising from the Sea"),
    (468, 14, 1, "Seventh Vision: Ezra Restores the Sacred Books"),
    (468, 15, 1, "Prophecy of Woes Against Wicked Nations"),
    (468, 16, 1, "Woes Upon Babylon, Asia, Egypt, and Syria; Exhortation to Stand Firm"),
    # Tobit (170)
    (170, 1, 1, "Tobit's Piety in Exile and Burying of the Dead"),
    (170, 2, 1, "Tobit's Charity and Loss of Sight"),
    (170, 3, 1, "Tobit's Prayer in Grief and Sarah's Prayer in Ecbatana"),
    (170, 4, 1, "Tobit's Dying Counsel to His Son Tobias"),
    (170, 5, 1, "Tobias Sets Out with the Angel Raphael in Disguise"),
    (170, 6, 1, "The Great Fish of the Tigris and Raphael's Instructions"),
    (170, 7, 1, "Tobias Welcomed by Raguel and Married to Sarah"),
    (170, 8, 1, "Asmodeus Driven Away; the Prayer of Tobias and Sarah"),
    (170, 9, 1, "Raphael Recovers Tobit's Money from Gabael"),
    (170, 10, 1, "Tobit and Anna's Anxiety; Tobias Departs Homeward"),
    (170, 11, 1, "Tobias Returns and Restores His Father's Sight"),
    (170, 12, 1, "Raphael Reveals Himself and Ascends"),
    (170, 13, 1, "Tobit's Canticle of Praise and Hope for Jerusalem"),
    (170, 14, 1, "Tobit's Final Prophecy, Death, and the End of Tobias"),
    # Judith (180)
    (180, 1, 1, "Nebuchadnezzar's War Against Arphaxad"),
    (180, 2, 1, "Holofernes Sent Against the Western Nations"),
    (180, 3, 1, "Submission of the Coastal Cities"),
    (180, 4, 1, "Judea Prepares for Defense and Turns to Prayer"),
    (180, 5, 1, "Achior Recounts Israel's History to Holofernes"),
    (180, 6, 1, "Achior Cast Out and Received in Bethulia"),
    (180, 7, 1, "Holofernes Besieges Bethulia and Cuts Off Its Water"),
    (180, 8, 1, "Judith Rebukes the Elders for Testing God"),
    (180, 9, 1, "Judith's Prayer for Strength and Deliverance"),
    (180, 10, 1, "Judith Enters the Assyrian Camp"),
    (180, 11, 1, "Judith's Speech Before Holofernes"),
    (180, 12, 1, "Judith's Stay in the Camp and Holofernes's Banquet"),
    (180, 13, 1, "Judith Slays Holofernes and Returns to Bethulia"),
    (180, 14, 1, "Achior Converts and the Assyrians Discover Holofernes Dead"),
    (180, 15, 1, "Israel Routs the Assyrians and Honors Judith"),
    (180, 16, 1, "Judith's Song of Thanksgiving and Peaceful Old Age"),
    # Additions to Esther (192) — ch 1..7 map to KJV ch 10..16
    (192, 1, 4, "KJV Ch. 10 (vv. 4–13) — Mordecai Interprets His Dream"),
    (192, 2, 1, "KJV Ch. 11 — Greek Colophon and Mordecai's Dream"),
    (192, 3, 1, "KJV Ch. 12 — Mordecai Uncovers the Conspiracy of the Two Eunuchs"),
    (192, 4, 1, "KJV Ch. 13 (vv. 1–7) — Artaxerxes's Decree Against the Jews"),
    (192, 4, 8, "KJV Ch. 13 (vv. 8–18) — The Prayer of Mordecai"),
    (192, 5, 1, "KJV Ch. 14 — The Prayer of Queen Esther"),
    (192, 6, 1, "KJV Ch. 15 — Esther Appears Before the King"),
    (192, 7, 1, "KJV Ch. 16 — Artaxerxes's Second Decree Vindicating the Jews"),
    # Wisdom of Solomon (270)
    (270, 1, 1, "Exhortation to Love Righteousness and Seek God"),
    (270, 2, 1, "The Reasoning of the Ungodly Against the Righteous Man"),
    (270, 3, 1, "The Souls of the Righteous Are in the Hand of God"),
    (270, 4, 1, "True Honor Lies in Virtue, Not Length of Days"),
    (270, 5, 1, "The Vindication of the Righteous and Remorse of the Wicked"),
    (270, 6, 1, "Kings Exhorted to Seek Divine Wisdom"),
    (270, 7, 1, "Solomon's Mortality and the Incomparable Worth of Wisdom"),
    (270, 8, 1, "The Blessings of Wisdom and Solomon's Desire for Her"),
    (270, 9, 1, "Solomon's Prayer for Wisdom"),
    (270, 10, 1, "Wisdom's Guidance from Adam to Moses"),
    (270, 11, 1, "Wisdom in the Exodus; God's Mercy in Restraining Judgment"),
    (270, 12, 1, "God's Patient Mercy Toward Canaan and All Creation"),
    (270, 13, 1, "The Folly of Nature Worship and Carved Idols"),
    (270, 14, 1, "The Origin and Moral Corruption of Idolatry"),
    (270, 15, 1, "Israel's Knowledge of the True God Contrasted with Idol Makers"),
    (270, 16, 1, "The Plagues of Egypt Contrasted with God's Care for Israel"),
    (270, 17, 1, "The Terrors of the Egyptian Darkness"),
    (270, 18, 1, "Israel's Pillar of Light and the Night of the Passover"),
    (270, 19, 1, "Deliverance at the Red Sea and Creation Serving God's People"),
    # Ecclesiasticus / Sirach (280)
    (280, 1, 1, "All Wisdom Cometh from the Lord; the Fear of the Lord"),
    (280, 2, 1, "Steadfastness and Trust in God Under Trial"),
    (280, 3, 1, "Honor to Parents, Humility, and Almsgiving"),
    (280, 4, 1, "Compassion for the Poor and the Discipline of Wisdom"),
    (280, 5, 1, "Against Presumption, Riches, and Delayed Repentance"),
    (280, 6, 1, "True and False Friends; Seeking Wisdom's Yoke"),
    (280, 7, 1, "Duties Toward God, Priests, Family, and the Poor"),
    (280, 8, 1, "Prudence in Dealing with Different Sorts of Men"),
    (280, 9, 1, "Wisdom Regarding Women, Old Friends, and Rulers"),
    (280, 10, 1, "Wise Government, the Ruin of Pride, and True Honor"),
    (280, 11, 1, "Against Judging by Appearances and Trusting in Riches"),
    (280, 12, 1, "Discernment in Charity and Beware of Enemies"),
    (280, 13, 1, "Cautions in Associating with the Rich and Powerful"),
    (280, 14, 1, "The Right Use of Wealth and the Blessedness of Seeking Wisdom"),
    (280, 15, 1, "Wisdom Rewards the Godly; Human Responsibility Before God"),
    (280, 16, 1, "Ungodly Children and the Certainty of Divine Judgment"),
    (280, 17, 1, "The Creation of Man, the Covenant, and the Call to Repent"),
    (280, 18, 1, "God's Greatness and Mercy; Self-Control and Foresight"),
    (280, 19, 1, "Restraint of Speech, True Wisdom, and Craftiness"),
    (280, 20, 1, "Seasonable Reproof, Silence, Speech, and Bribes"),
    (280, 21, 1, "Fleeing from Sin; the Wise Contrasted with the Fool"),
    (280, 22, 1, "Sloth, Foolish Children, and Preserving Friendship"),
    (280, 23, 1, "Prayer for Self-Mastery; Against Oaths and Adultery"),
    (280, 24, 1, "Wisdom Praises Herself and Dwells in Israel's Law"),
    (280, 25, 1, "Three Things Beautiful; the Grief of a Wicked Wife"),
    (280, 26, 1, "The Blessing of a Virtuous Wife and Warnings Against Sin"),
    (280, 27, 1, "Temptation in Trade, Testing of Speech, and Secret Betrayal"),
    (280, 28, 1, "Forgiveness, Avoiding Strife, and the Evil of the Tongue"),
    (280, 29, 1, "Lending, Suretyship, Alms, and Contentment"),
    (280, 30, 1, "Training Children, Health, and Cheerfulness of Heart"),
    (280, 31, 1, "The Snare of Riches and Temperance at Banquets"),
    (280, 32, 1, "Conduct at Feasts and Trusting in God's Law"),
    (280, 33, 1, "God's Providence in Creation, Independence, and Servants"),
    (280, 34, 1, "Vain Dreams, Travel, and Acceptable Sacrifices"),
    (280, 35, 1, "True Offerings and God's Justice for the Oppressed"),
    (280, 36, 1, "Prayer for Israel's Deliverance; Discernment and Marriage"),
    (280, 37, 1, "Testing Friends and Counselors; True Wisdom and Diet"),
    (280, 38, 1, "Honor Due to the Physician, Mourning, and Trades vs. the Scribe"),
    (280, 39, 1, "The Calling of the Scribe and Praise of God's Works"),
    (280, 40, 1, "The Burdens of Mortal Life and Better Things Than Wealth"),
    (280, 41, 1, "Thoughts on Death, a Good Name, and True Shame"),
    (280, 42, 1, "Proper Care, Watchfulness, and God's Glory in Creation"),
    (280, 43, 1, "Hymn to God's Majesty in Sun, Moon, Stars, and Weather"),
    (280, 44, 1, "Praise of Famous Men: Enoch, Noah, Abraham, Isaac, and Jacob"),
    (280, 45, 1, "Praise of Moses, Aaron, and Phinehas"),
    (280, 46, 1, "Praise of Joshua, Caleb, the Judges, and Samuel"),
    (280, 47, 1, "Praise of Nathan, David, and Solomon"),
    (280, 48, 1, "Praise of Elijah, Elisha, Hezekiah, and Isaiah"),
    (280, 49, 1, "Praise of Josiah, the Prophets, Zerubbabel, and Nehemiah"),
    (280, 50, 1, "Praise of Simon the High Priest and Concluding Benediction"),
    (280, 51, 1, "Sirach's Prayer of Thanksgiving and Search for Wisdom"),
    # Baruch (320)
    (320, 1, 1, "Baruch Reads His Book in Babylon; Confession Begins"),
    (320, 2, 1, "Confession of Exile and Prayer for Covenant Mercy"),
    (320, 3, 1, "Supplication of the Exiles and Poem on Where Wisdom Is Found"),
    (320, 4, 1, "Wisdom Identified with God's Law; Jerusalem Comforts Her Children"),
    (320, 5, 1, "Jerusalem Called to Put On the Robe of Glory"),
    # Epistle of Jeremy (315)
    (315, 1, 1, "Jeremiah's Letter to the Captives Bound for Babylon"),
    (315, 1, 8, "The Helplessness of Idols of Wood, Silver, and Gold"),
    (315, 1, 30, "Corruption of Idol Priests and Vanity of Pagan Worship"),
    (315, 1, 60, "God's Obedient Creation Contrasted with Lifeless Idols"),
    # Song of the Three Holy Children (323)
    (323, 1, 1, "The Prayer of Azariah in the Fiery Furnace"),
    (323, 1, 23, "The Angel of the Lord Cools the Flames"),
    (323, 1, 28, "The Song of the Three Holy Children (Benedicite)"),
    # Susanna (325)
    (325, 1, 1, "Susanna and the Two Wicked Elders"),
    (325, 1, 15, "The Elders' Trap in Joacim's Garden"),
    (325, 1, 28, "Susanna Falsely Accused and Condemned"),
    (325, 1, 45, "Daniel Examines the Elders and Vindicates Susanna"),
    # Bel and the Dragon (345)
    (345, 1, 1, "Daniel Exposes the Deceit of the Priests of Bel"),
    (345, 1, 23, "Daniel Destroys the Babylonian Dragon"),
    (345, 1, 28, "Daniel in the Lions' Den Fed by Habakkuk"),
    # Prayer of Manasses (145)
    (145, 1, 1, "Prayer of Manasses King of Judah in Babylonian Captivity"),
    # 1 Maccabees (462)
    (462, 1, 1, "Alexander the Great and Antiochus Epiphanes's Persecution"),
    (462, 2, 1, "Mattathias and His Sons Rise Up for the Law"),
    (462, 3, 1, "Judas Maccabeus Leads Israel and Defeats Apollonius and Seron"),
    (462, 4, 1, "Victory at Emmaus and Rededication of the Temple"),
    (462, 5, 1, "Judas and Simon Rescue Jews in Gilead and Galilee"),
    (462, 6, 1, "Death of Antiochus Epiphanes; Siege of Bethsura and Zion"),
    (462, 7, 1, "Alcimus, Bacchides, and the Defeat of Nicanor"),
    (462, 8, 1, "Judas Makes a Treaty of Alliance with Rome"),
    (462, 9, 1, "Death of Judas Maccabeus; Jonathan Succeeds Him"),
    (462, 10, 1, "Jonathan Made High Priest Under Alexander Balas"),
    (462, 11, 1, "Jonathan's Campaigns Under Demetrius II and Tryphon"),
    (462, 12, 1, "Alliances Renewed with Rome and Sparta; Jonathan Captured"),
    (462, 13, 1, "Simon Leads Judea, Captures the Citadel, and Wins Independence"),
    (462, 14, 1, "Prosperity Under Simon and Decree Honoring His Leadership"),
    (462, 15, 1, "Letters from Rome and Antiochus VII's Demands"),
    (462, 16, 1, "Victory Over Cendebeus; Murder of Simon and Rise of John Hyrcanus"),
    # 2 Maccabees (464)
    (464, 1, 1, "Letters from Jerusalem to the Jews in Egypt Concerning the Feast"),
    (464, 2, 1, "Jeremiah's Records and the Compiler's Preface"),
    (464, 3, 1, "Heliodorus Sent to Plunder the Temple and Struck Down"),
    (464, 4, 1, "Jason and Menelaus Corrupt the Priesthood with Hellenization"),
    (464, 5, 1, "Antiochus IV Plunders Jerusalem and the Temple"),
    (464, 6, 1, "Profanation of the Temple and the Martyrdom of Eleazar"),
    (464, 7, 1, "The Martyrdom of the Mother and Her Seven Sons"),
    (464, 8, 1, "Judas Maccabeus Rallies the Faithful and Defeats Nicanor"),
    (464, 9, 1, "The Horrible Illness, Remorse, and Death of Antiochus Epiphanes"),
    (464, 10, 1, "Purification of the Temple and Victories Over Idumeans and Timothy"),
    (464, 11, 1, "Lysias Defeated at Bethsura; Letters of Peace"),
    (464, 12, 1, "Judas's Campaigns at Joppa, Jamnia, Carnion, and Ephron"),
    (464, 13, 1, "Antiochus Eupator Invades Judea and Makes Peace"),
    (464, 14, 1, "Alcimus Accuses Judas; Nicanor Threatens the Temple; Death of Razis"),
    (464, 15, 1, "Judas's Vision, the Defeat of Nicanor, and the Epilogue"),
]


def format_rv_margin_note(raw_body, link_fn, style_fn):
    """Format an 1895 Revised Version Apocrypha USFM footnote body into MyBible HTML."""
    # Strip leading \fr ch:v reference
    body = re.sub(r"^\\fr\s+\S+\s*", "", raw_body).strip()
    parts = re.split(r"(\\(?:ft|fqa|fq)\s+)", body)
    out = []
    mode = "ft"
    for p in parts:
        if not p:
            continue
        if p.startswith("\\ft"):
            mode = "ft"
            continue
        if p.startswith("\\fqa"):
            mode = "fqa"
            continue
        if p.startswith("\\fq"):
            mode = "fq"
            continue
        seg = re.sub(r"\s+", " ", p).strip()
        if not seg:
            continue
        esc = html.escape(seg)
        if mode == "fq":
            out.append(f"<span class='lemma'><b><font color='%COLOR_GREEN%'>{esc}</font></b></span>")
        elif mode == "fqa":
            out.append(f"<em>{esc}</em>")
        else:
            out.append(esc)
    rendered = re.sub(r"\s+([.,;:?!])", r"\1", " ".join(out)).strip()
    if not rendered:
        return ""
    res = f"<p><b><font color='%COLOR_RED%'>RV 1895 Margin</font></b> — {rendered}</p>"
    return style_fn(link_fn(res))


def load_rv_apocrypha_notes(kjv_cache, link_fn, style_fn):
    """Load public-domain 1895 Revised Version Apocrypha marginal notes keyed by (book_num, ch, v)."""
    zp = os.path.join(kjv_cache, "eng-rv_usfm.zip")
    if not os.path.exists(zp):
        req = urllib.request.Request(
            "https://ebible.org/Scriptures/eng-rv_usfm.zip",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            open(zp, "wb").write(r.read())

    notes_by_verse = {}  # (book_num, ch, v) -> [html_str, ...]
    with zipfile.ZipFile(zp) as zf:
        for fn in sorted(zf.namelist()):
            if not fn.endswith((".usfm", ".sfm")):
                continue
            raw = zf.read(fn).decode("utf-8", errors="replace")
            m_id = re.search(r"^\\id\s+([A-Z0-9]{3})\b", raw, re.M)
            if not m_id or m_id.group(1) not in APOCRYPHA_USFM_MAP:
                continue
            code = m_id.group(1)
            bnum = APOCRYPHA_USFM_MAP[code]
            cur_c = 0
            cur_v = 0
            for line in raw.splitlines():
                ls = line.strip()
                if ls.startswith("\\c "):
                    m_c = re.match(r"^\\c\s+(\d+)", ls)
                    if m_c:
                        cur_c = int(m_c.group(1))
                        cur_v = 0
                elif ls.startswith("\\v "):
                    m_v = re.match(r"^\\v\s+(\d+)", ls)
                    if m_v:
                        cur_v = int(m_v.group(1))
                for fm in re.finditer(r"\\f\s+\+\s*(.*?)\\f\*", ls):
                    body = fm.group(1)
                    m_fr = re.match(r"\\fr\s+(\d+):(\d+)\s*", body)
                    fc, fv = (int(m_fr.group(1)), int(m_fr.group(2))) if m_fr else (cur_c, cur_v)
                    if fv == 0:
                        continue
                    tb, tc, tv = bnum, fc, fv
                    if code == "ESG":
                        if 10 <= fc <= 16:
                            tc = fc - 9
                        else:
                            continue
                    elif code == "BAR" and fc == 6:
                        tb, tc = 315, 1
                    elif code == "2ES" and fc == 7:
                        # RV 1895 includes the 70 Bensly Latin verses (7:36-105) absent from 1611/1769 KJV
                        if 36 <= fv <= 105:
                            continue
                        if fv >= 106:
                            tv = fv - 70
                    formatted = format_rv_margin_note(body, link_fn, style_fn)
                    if formatted:
                        notes_by_verse.setdefault((tb, tc, tv), []).append(formatted)
    return notes_by_verse


# Exact Rahlfs x-source-verse -> MyBible (192, ch, v) mapping for Greek Esther Additions (KJV ch 10..16 -> 1..7)
_ESG_SOURCE_TO_KJV = {
    # Ch 1 (KJV 10:4-13)
    "ESG.10.3a": (1, 4), "ESG.10.3b": (1, 5), "ESG.10.3c": (1, 6), "ESG.10.3d": (1, 7), "ESG.10.3e": (1, 8),
    "ESG.10.3f": (1, 9), "ESG.10.3g": (1, 10), "ESG.10.3h": (1, 11), "ESG.10.3i": (1, 12), "ESG.10.3k": (1, 13),
    # Ch 2 (KJV 11:1-12)
    "ESG.10.3l": (2, 1), "ESG.1.1a": (2, 2), "ESG.1.1b": (2, 3), "ESG.1.1c": (2, 4), "ESG.1.1d": (2, 5),
    "ESG.1.1e": (2, 6), "ESG.1.1f": (2, 7), "ESG.1.1g": (2, 8), "ESG.1.1h": (2, 9), "ESG.1.1i": (2, 10),
    "ESG.1.1k": (2, 11), "ESG.1.1l": (2, 12),
    # Ch 3 (KJV 12:1-6)
    "ESG.1.1m": (3, 1), "ESG.1.1n": (3, 2), "ESG.1.1o": (3, 3), "ESG.1.1p": (3, 4), "ESG.1.1q": (3, 5), "ESG.1.1r": (3, 6),
    # Ch 4 (KJV 13:1-18)
    "ESG.3.13a": (4, 1), "ESG.3.13b": (4, 2), "ESG.3.13c": (4, 3), "ESG.3.13d": (4, 4), "ESG.3.13e": (4, 5),
    "ESG.3.13f": (4, 6), "ESG.3.13g": (4, 7), "ESG.4.17a": (4, 8), "ESG.4.17b": (4, 9), "ESG.4.17c": (4, 10),
    "ESG.4.17d": (4, 12), "ESG.4.17e": (4, 14), "ESG.4.17f": (4, 15), "ESG.4.17g": (4, 16), "ESG.4.17h": (4, 17),
    "ESG.4.17i": (4, 18),
    # Ch 5 (KJV 14:1-19)
    "ESG.4.17k": (5, 1), "ESG.4.17l": (5, 3), "ESG.4.17m": (5, 5), "ESG.4.17n": (5, 6), "ESG.4.17o": (5, 8),
    "ESG.4.17p": (5, 10), "ESG.4.17q": (5, 11), "ESG.4.17r": (5, 12), "ESG.4.17s": (5, 13), "ESG.4.17t": (5, 14),
    "ESG.4.17u": (5, 15), "ESG.4.17w": (5, 16), "ESG.4.17x": (5, 17), "ESG.4.17y": (5, 18), "ESG.4.17z": (5, 19),
    # Ch 6 (KJV 15:1-16)
    "ESG.5.1a": (6, 1), "ESG.5.1b": (6, 2), "ESG.5.1c": (6, 5), "ESG.5.1d": (6, 6),
    "ESG.5.2a": (6, 7), "ESG.5.2b": (6, 8), "ESG.5.2c": (6, 9), "ESG.5.2d": (6, 11), "ESG.5.2e": (6, 13), "ESG.5.2f": (6, 15),
    # Ch 7 (KJV 16:1-24)
    "ESG.8.12a": (7, 1), "ESG.8.12b": (7, 1), "ESG.8.12c": (7, 2), "ESG.8.12d": (7, 4), "ESG.8.12e": (7, 5),
    "ESG.8.12f": (7, 6), "ESG.8.12g": (7, 7), "ESG.8.12h": (7, 8), "ESG.8.12i": (7, 9), "ESG.8.12k": (7, 10),
    "ESG.8.12l": (7, 11), "ESG.8.12m": (7, 12), "ESG.8.12n": (7, 13), "ESG.8.12o": (7, 14), "ESG.8.12p": (7, 15),
    "ESG.8.12q": (7, 16), "ESG.8.12r": (7, 17), "ESG.8.12s": (7, 19), "ESG.8.12t": (7, 21), "ESG.8.12u": (7, 22),
    "ESG.8.12w": (7, 24),
}


def load_apocrypha_greek_notes(kjv_cache):
    """Load Rahlfs LXX Greek words + Strong's S:Gxxxx links + morphology for the 14 Greek Apocrypha books.

    Source: openbibleinfo/Apocrypha-Interlinear-Alignment-Data (Rahlfs 1935 PD Greek + OpenScriptorium
    LXX morphology CC-BY 4.0). 2 Esdras is Latin and intentionally omitted.
    """
    lxx_dir = os.path.join(kjv_cache, "apoc_lxx")
    os.makedirs(lxx_dir, exist_ok=True)
    base_url = "https://raw.githubusercontent.com/openbibleinfo/Apocrypha-Interlinear-Alignment-Data/main/usx-original-aligned"
    usx_files = [
        "1ES.usx", "TOB.usx", "JDT.usx", "ESG.usx", "WIS.usx", "SIR.usx",
        "BAR.usx", "LJE.usx", "DAG.usx", "SUS.usx", "BEL.usx", "ODE.usx", "1MA.usx", "2MA.usx",
    ]
    direct_map = {
        "1ES": 165, "TOB": 170, "JDT": 180, "WIS": 270, "SIR": 280,
        "BAR": 320, "1MA": 462, "2MA": 464,
    }

    words_by_verse = {}  # (bnum, ch, v) -> [(greek, strong_g, gloss, morph), ...]
    for fn in usx_files:
        p = os.path.join(lxx_dir, fn)
        if not os.path.exists(p):
            req = urllib.request.Request(f"{base_url}/{fn}", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                open(p, "wb").write(r.read())

        root = ET.parse(p).getroot()
        code = fn[:-4]
        for el in root.iter("char"):
            if el.attrib.get("style") != "w":
                continue
            greek = (el.text or "").strip()
            if not greek:
                continue
            strong_g = el.attrib.get("strong", "").strip()
            if not re.fullmatch(r"G\d{1,4}", strong_g):
                strong_g = ""
            gloss = el.attrib.get("x-target", "").strip()
            morph = el.attrib.get("x-morph", "").strip()
            tr = el.attrib.get("x-target-ref", "").strip()
            sr = el.attrib.get("x-source-verse", "").strip()

            key = None
            if code == "ESG":
                mapped = _ESG_SOURCE_TO_KJV.get(sr)
                if mapped:
                    key = (192, mapped[0], mapped[1])
            elif code == "DAG":
                if tr.startswith("DAG.3."):
                    parts = tr.split(".")
                    if len(parts) == 3 and parts[2].isdigit():
                        dv = int(parts[2])
                        if 24 <= dv <= 67:
                            key = (323, 1, dv - 23)
                        elif 68 <= dv <= 76:
                            key = (323, 1, dv - 22)
                        elif dv == 77:
                            key = (323, 1, 56)
                        elif dv == 78:
                            key = (323, 1, 55)
                        elif 79 <= dv <= 90:
                            key = (323, 1, dv - 22)
            elif code == "LJE":
                parts = tr.split(".")
                if len(parts) == 3 and parts[2].isdigit():
                    key = (315, 1, int(parts[2]))
            elif code == "SUS":
                parts = tr.split(".")
                if len(parts) == 3 and parts[2].isdigit():
                    key = (325, 1, int(parts[2]))
            elif code == "BEL":
                parts = tr.split(".")
                if len(parts) == 3 and parts[2].isdigit():
                    key = (345, 1, int(parts[2]))
            elif code == "ODE":
                parts = tr.split(".")
                if len(parts) == 3 and parts[2].isdigit():
                    key = (145, 1, int(parts[2]))
            elif code in direct_map:
                parts = tr.split(".")
                if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
                    key = (direct_map[code], int(parts[1]), int(parts[2]))

            if key:
                words_by_verse.setdefault(key, []).append((greek, strong_g, gloss, morph))

    # Format compact, theme-aware MyBible HTML per verse with explicit S:Gxxxx links to StrongPlus
    greek_notes = {}
    for key, wlist in words_by_verse.items():
        items = []
        for grk, sg, gloss, morph in wlist:
            part = f"<span class='grk'><b><font color='%COLOR_PURPLE%'>{html.escape(grk)}</font></b></span>"
            if sg:
                part += f" <a href='S:{sg}'>{sg}</a>"
            if gloss:
                part += f" <em>{html.escape(gloss)}</em>"
            if morph:
                part += f" <font color='%COLOR_GREY%'>({html.escape(morph)})</font>"
            items.append(part)
        if items:
            greek_notes[key] = (
                "<p><b><font color='%COLOR_BLUE%'>Greek Strong's (Rahlfs LXX)</font></b></p>"
                f"<p>{' · '.join(items)}</p>"
            )
    return greek_notes


def _clean_cpb_inline_usfm(raw_txt):
    """Convert CPB inline USFM markup (\\add, \\sc, \\it) into (is_ital, text) chunks."""
    # Handle \sc Lord\sc* -> LORD; opening drop-caps like \sc The\sc* -> The
    def _sc_repl(m):
        w = m.group(1).strip()
        return w.upper() if w.lower() in ("lord", "god") else w

    txt = re.sub(r"\\sc\s+(.*?)\\sc\*", _sc_repl, raw_txt)
    txt = re.sub(r"\\vp\s+\d+\\vp\*\s*", "", txt)
    txt = re.sub(r"\\it\s+(.*?)\\it\*", r"\1", txt)
    # Split on \add ... \add* spans
    chunks = []
    pos = 0
    for m in re.finditer(r"\\add\s+(.*?)\\add\*", txt):
        if m.start() > pos:
            chunks.append((False, txt[pos : m.start()]))
        chunks.append((True, m.group(1)))
        pos = m.end()
    if pos < len(txt):
        chunks.append((False, txt[pos:]))
    # Strip any stray USFM markers from chunk texts
    cleaned = []
    for is_ital, seg in chunks:
        seg = re.sub(r"\\[a-z0-9]+\*?", "", seg)
        if seg:
            cleaned.append((is_ital, seg))
    return cleaned


def load_cpb_apocrypha(kjv_cache, link_fn, style_fn, rv_notes, greek_notes):
    """Parse all 15 KJV Apocrypha books from 1873 Cambridge Paragraph Bible USFM.

    Applies PCE spelling, translator italics (<i>), paragraph/poetic stanza breaks (<pb/>),
    RV 1895 marginal notes ([1]), archaic word definitions ([a]), tappable Rahlfs LXX Greek
    Strong's & morphology notes ([G]), and extracts Sirach's authentic 1611/CPB Prologues.
    """
    zp = os.path.join(kjv_cache, "engkjvcpb_usfm.zip")
    if not os.path.exists(zp):
        req = urllib.request.Request(
            "https://ebible.org/Scriptures/engkjvcpb_usfm.zip",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            open(zp, "wb").write(r.read())

    apoc_verses = []  # (book_num, ch, v, html_text)
    apoc_footnotes = []  # (book_num, ch, v, marker, html_text)
    apoc_intros = {b: link_fn(h) for b, h in APOCRYPHA_BOOK_INTROS.items()}
    apoc_poetic_breaks = 0

    def render_apoc_verse(bnum, ch, v, raw_segments, lead_pb):
        """Render raw_segments (list of ('text', str) or ('pb', None)) into tagged MyBible verse."""
        v_archaic_seen = set()
        v_archaic_idx = 0
        out = []
        if lead_pb:
            out.append("<pb/>")
        for kind, val in raw_segments:
            if kind == "pb":
                if out and not out[-1].endswith("<pb/>"):
                    out.append("<pb/>")
                continue
            for is_ital, seg in _clean_cpb_inline_usfm(val):
                seg = apply_pce_word_spelling(seg, bnum, ch, v)
                matches = list(_WORD_TOKEN_RE.finditer(seg))
                pos = 0
                seg_parts = []
                for m in matches:
                    if m.start() > pos:
                        pre = seg[pos : m.start()]
                        seg_parts.append(f"<i>{pre}</i>" if (is_ital and pre.strip()) else pre)
                    w = m.group(0)
                    seg_parts.append(f"<i>{w}</i>" if is_ital else w)
                    wl = w.lower()
                    v_specific = _VERSE_ARCHAIC_MAP.get((bnum, ch, v), {})
                    meaning = v_specific.get(wl) or ARCHAIC_GLOSSARY.get(wl)
                    if meaning and wl not in v_archaic_seen:
                        v_archaic_seen.add(wl)
                        letter = chr(ord("a") + v_archaic_idx) if v_archaic_idx < 26 else f"a{v_archaic_idx}"
                        v_archaic_idx += 1
                        marker = f"[{letter}]"
                        apoc_footnotes.append((bnum, ch, v, marker, format_archaic_note(w, meaning)))
                        seg_parts.append(f"<f>{marker}</f>")
                    pos = m.end()
                rem = seg[pos:]
                if rem:
                    seg_parts.append(f"<i>{rem}</i>" if (is_ital and rem.strip()) else rem)
                out.append("".join(seg_parts))

        txt = "".join(out)
        # Merge adjacent italic spans cleanly: '</i> <i>' -> ' '
        txt = re.sub(r"</i>(\s*)<i>", r"\1", txt)
        txt = re.sub(r"[ \t]+", " ", txt).strip()
        txt = re.sub(r"\s+([,.;:?!])", r"\1", txt)
        txt = attach_punct_before_strongs(txt)

        # Attach verse-level RV 1895 marginal notes ([1], [2], ...) cleanly at end of verse
        for idx_m, note_html in enumerate(rv_notes.get((bnum, ch, v), []), 1):
            marker = f"[{idx_m}]"
            apoc_footnotes.append((bnum, ch, v, marker, note_html))
            txt += f" <f>{marker}</f>"
        # Attach verse-level Greek Strong's & morphology footnote ([G]) with explicit S:Gxxxx links
        g_html = greek_notes.get((bnum, ch, v))
        if g_html:
            apoc_footnotes.append((bnum, ch, v, "[G]", g_html))
            txt += " <f>[G]</f>"
        return txt

    with zipfile.ZipFile(zp) as zf:
        usfm_by_code = {}
        for fn in zf.namelist():
            if not fn.endswith((".usfm", ".sfm")):
                continue
            raw = zf.read(fn).decode("utf-8", errors="replace")
            m_id = re.search(r"^\\id\s+([A-Z0-9]{3})\b", raw, re.M)
            if m_id and m_id.group(1) in APOCRYPHA_USFM_MAP:
                usfm_by_code[m_id.group(1)] = raw

    # Process books in exact APOCRYPHA_BOOKS order (BAR yields both 320 and 315)
    parse_order = ["1ES", "2ES", "TOB", "JDT", "ESG", "WIS", "SIR", "BAR", "S3Y", "SUS", "BEL", "MAN", "1MA", "2MA"]
    for code in parse_order:
        raw = usfm_by_code.get(code, "")
        if not raw:
            continue
        bnum = APOCRYPHA_USFM_MAP[code]

        # Extract authentic 1611/CPB Sirach prologues into Sirach's book introduction
        if code == "SIR":
            pro_parts = []
            for line in raw.splitlines():
                ls = line.strip()
                if ls.startswith("\\is1 "):
                    pro_parts.append(f"<h4><font color='%COLOR_RED%'>{html.escape(ls[5:].strip())}</font></h4>")
                elif ls.startswith("\\im "):
                    chunks = _clean_cpb_inline_usfm(ls[4:].strip())
                    rendered = "".join(
                        f"<i>{html.escape(seg)}</i>" if is_it else html.escape(seg)
                        for is_it, seg in chunks
                    )
                    pro_parts.append(f"<p>{rendered}</p>")
                elif ls.startswith("\\c "):
                    break
            if pro_parts:
                apoc_intros[280] = apoc_intros[280] + "".join(pro_parts)

        # Special handling for 43-ESG (The Rest of Esther): assemble by KJV chapter 10..16 -> MyBible 1..7
        if code == "ESG":
            cur_kjv_ch = 0
            cur_v = 0
            cur_segs = []
            cur_lead_pb = False
            pending_pb = False
            esg_map = {}  # (kjv_ch, kjv_v) -> (segs, lead_pb)

            def flush_esg():
                nonlocal cur_v, cur_segs, cur_lead_pb
                if cur_kjv_ch >= 10 and cur_v > 0 and cur_segs:
                    esg_map[(cur_kjv_ch, cur_v)] = (cur_segs, cur_lead_pb)
                cur_v = 0
                cur_segs = []
                cur_lead_pb = False

            for line in raw.splitlines():
                ls = line.strip()
                if not ls:
                    continue
                if ls.startswith("\\c "):
                    flush_esg()
                    c = int(ls.split()[1])
                    if c == 10:
                        cur_kjv_ch = 10
                    pending_pb = False
                elif ls.startswith("\\cp "):
                    flush_esg()
                    cur_kjv_ch = int(ls.split()[1])
                    pending_pb = False
                elif ls.startswith("\\p"):
                    rest = ls[2:].strip()
                    if rest and cur_v > 0:
                        cur_segs.append(("pb", None))
                        cur_segs.append(("text", rest))
                    else:
                        pending_pb = True
                elif ls.startswith("\\m"):
                    pending_pb = False
                elif ls.startswith("\\v "):
                    flush_esg()
                    m = re.match(r"^\\v\s+(\S+)\s*(?:\\vp\s+(\d+)\\vp\*\s*)?(.*)$", ls)
                    if m:
                        cur_v = int(m.group(2)) if m.group(2) else int(re.sub(r"\D", "", m.group(1)))
                        cur_lead_pb = pending_pb and cur_v > 1
                        pending_pb = False
                        cur_segs = [("text", m.group(3))]
            flush_esg()

            # Emit chapters 1..7 (KJV 10..16), with ch 1 vv. 1..3 empty placeholders for MyBible gapless compliance
            for kjv_ch in range(10, 17):
                mb_ch = kjv_ch - 9
                if kjv_ch == 10:
                    for empty_v in (1, 2, 3):
                        apoc_verses.append((192, 1, empty_v, ""))
                for kjv_v in sorted(v for (c, v) in esg_map if c == kjv_ch):
                    segs, lpb = esg_map[(kjv_ch, kjv_v)]
                    apoc_verses.append((192, mb_ch, kjv_v, render_apoc_verse(192, mb_ch, kjv_v, segs, lpb)))
            continue

        # Standard USFM parsing for the remaining 13 Apocrypha files (BAR ch 6 -> book 315 ch 1)
        cur_c = 0
        cur_v = 0
        cur_segs = []
        cur_lead_pb = False
        pending_pb = False
        in_q = False
        prev_was_poetic = False
        book_verses = []  # (target_bnum, target_ch, v, segs, lead_pb, is_poetic)

        def flush_std():
            nonlocal cur_v, cur_segs, cur_lead_pb, prev_was_poetic, apoc_poetic_breaks
            if cur_c > 0 and cur_v > 0 and cur_segs:
                tb = 315 if (code == "BAR" and cur_c == 6) else bnum
                tc = 1 if (code == "BAR" and cur_c == 6) else cur_c
                lead_pb = cur_lead_pb
                if in_q and not prev_was_poetic and cur_v > 1 and not lead_pb:
                    lead_pb = True
                    apoc_poetic_breaks += 1
                elif not in_q and prev_was_poetic and cur_v > 1 and not lead_pb:
                    lead_pb = True
                prev_was_poetic = in_q
                book_verses.append((tb, tc, cur_v, cur_segs, lead_pb))
            cur_v = 0
            cur_segs = []
            cur_lead_pb = False

        for line in raw.splitlines():
            ls = line.strip()
            if not ls:
                continue
            if ls.startswith("\\c "):
                flush_std()
                m_c = re.match(r"^\\c\s+(\d+)", ls)
                if m_c:
                    cur_c = int(m_c.group(1))
                pending_pb = False
                in_q = False
                prev_was_poetic = False
            elif re.match(r"^\\q[1-4]?\b", ls):
                in_q = True
                rest = re.sub(r"^\\q[1-4]?\s*", "", ls)
                if rest and cur_v > 0:
                    cur_segs.append(("text", " " + rest))
            elif ls == "\\b" or ls.startswith("\\b "):
                pending_pb = True
            elif ls.startswith("\\p"):
                in_q = False
                rest = ls[2:].strip()
                if rest and cur_v > 0:
                    cur_segs.append(("pb", None))
                    cur_segs.append(("text", rest))
                else:
                    pending_pb = True
            elif re.match(r"^\\(?:m|mi|nb|d)\b", ls):
                in_q = False
                if ls.startswith("\\mi") and cur_v == 0:
                    pending_pb = True
            elif ls.startswith("\\v "):
                flush_std()
                m_v = re.match(r"^\\v\s+(\d+)\s*(.*)$", ls)
                if m_v and cur_c > 0:
                    cur_v = int(m_v.group(1))
                    cur_lead_pb = pending_pb and cur_v > 1
                    pending_pb = False
                    cur_segs = [("text", m_v.group(2))]
        flush_std()

        for tb, tc, tv, segs, lpb in book_verses:
            apoc_verses.append((tb, tc, tv, render_apoc_verse(tb, tc, tv, segs, lpb)))

    return apoc_verses, apoc_footnotes, apoc_intros, apoc_poetic_breaks


def build_kjv_max(mod_dir, cache_dir, base_raw, update_date, default_html_style, link_fn, style_fn):
    kjv_cache = "/private/var/folders/sn/40d613qx7q96qpdz0dpw1q8r0000gq/T/opencode/kjv_cache"
    os.makedirs(kjv_cache, exist_ok=True)
    zp = os.path.join(kjv_cache, "kjvxml.zip")
    xml_path = os.path.join(kjv_cache, "kjvfull.xml")
    if not os.path.exists(xml_path):
        if not os.path.exists(zp):
            req = urllib.request.Request(
                "https://www.crosswire.org/~dmsmith/kjv2006/sword/kjvxml.zip",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                open(zp, "wb").write(r.read())
        with zipfile.ZipFile(zp) as zf:
            open(xml_path, "wb").write(zf.read("kjvfull.xml"))

    # Parse OSIS XML cleanly
    root = ET.parse(xml_path).getroot()

    verses = []  # (book_num, ch, v, text)
    footnotes = []  # (book_num, ch, v, marker, html_text)
    stories = []  # (book_num, ch, v, order, title)

    cur_book = None
    cur_ch = 0
    cur_v = 0
    v_buf = []
    v_margin_idx = 0
    v_archaic_seen = set()
    v_archaic_idx = 0
    pending_pb = False
    pending_stories = []  # titles before next verse
    last_verse_key = None

    def flush_verse():
        nonlocal cur_v, v_buf, v_margin_idx, v_archaic_seen, v_archaic_idx, last_verse_key
        if cur_book and cur_ch > 0 and cur_v > 0:
            attach_phrase_rules()
            txt = "".join(v_buf)
            txt = re.sub(r"[ \t]+", " ", txt).strip()
            txt = re.sub(r"\s+([,.;:?!])", r"\1", txt)
            txt = apply_pce_verse_patch(cur_book, cur_ch, cur_v, txt)
            txt = attach_punct_before_strongs(txt)
            verses.append((cur_book, cur_ch, cur_v, txt))
            last_verse_key = (cur_book, cur_ch, cur_v)
        cur_v = 0
        v_buf = []
        v_margin_idx = 0
        v_archaic_seen = set()
        v_archaic_idx = 0

    def emit_plain_text(txt, in_jesus=False, in_italics=False, sm_tags="", sm_units=None):
        """Emit text into v_buf, applying PCE spellings, per-word Strong's/morph tags, and archaic <f> markers."""
        nonlocal v_archaic_idx
        if not txt or cur_v == 0:
            return
        txt = apply_pce_word_spelling(txt, cur_book, cur_ch, cur_v)
        matches = list(_WORD_TOKEN_RE.finditer(txt))
        # When a 2-word phrase like 'the Word' has 2 Strong's units (article G3588 + noun G3056),
        # assign 1:1 instead of repeating both Strong's on both words
        use_one_to_one = (
            sm_units
            and len(sm_units) == len(matches) == 2
            and matches[0].group(0).lower() in ("the", "a", "an", "of", "to", "in", "and")
            and sm_units[0].startswith(("<S>3588</S>", "<S>853</S>"))
        )
        out_parts = []
        pos = 0
        for wi, m in enumerate(matches):
            if m.start() > pos:
                out_parts.append(wrap_text(txt[pos : m.start()], in_jesus, in_italics))
            w = m.group(0)
            out_parts.append(wrap_text(w, in_jesus, in_italics))
            tag_for_w = sm_units[wi] if use_one_to_one else sm_tags
            if tag_for_w:
                out_parts.append(tag_for_w)
            wl = w.lower()
            v_specific = _VERSE_ARCHAIC_MAP.get((cur_book, cur_ch, cur_v), {})
            meaning = v_specific.get(wl) or ARCHAIC_GLOSSARY.get(wl)
            if meaning and wl not in v_archaic_seen:
                v_archaic_seen.add(wl)
                letter = chr(ord("a") + v_archaic_idx) if v_archaic_idx < 26 else f"a{v_archaic_idx}"
                v_archaic_idx += 1
                marker = f"[{letter}]"
                footnotes.append((cur_book, cur_ch, cur_v, marker, format_archaic_note(w, meaning)))
                out_parts.append(f"<f>{marker}</f>")
            pos = m.end()
        rem = txt[pos:]
        if rem:
            out_parts.append(wrap_text(rem, in_jesus, in_italics))
        v_buf.append("".join(out_parts))

    def attach_phrase_rules():
        """Attach multi-word verse-specific archaic phrase notes (e.g. 'by and by')."""
        nonlocal v_archaic_idx
        v_specific = _VERSE_ARCHAIC_MAP.get((cur_book, cur_ch, cur_v), {})
        for phrase, meaning in v_specific.items():
            if " " in phrase and phrase not in v_archaic_seen:
                plain = re.sub(r"<[Smf]>[^<]*</[Smf]>|<[^>]+>", "", "".join(v_buf)).lower()
                if phrase in plain:
                    v_archaic_seen.add(phrase)
                    letter = chr(ord("a") + v_archaic_idx) if v_archaic_idx < 26 else f"a{v_archaic_idx}"
                    v_archaic_idx += 1
                    marker = f"[{letter}]"
                    footnotes.append((cur_book, cur_ch, cur_v, marker, format_archaic_note(phrase, meaning)))
                    v_buf.append(f" <f>{marker}</f>")

    def wrap_text(seg, in_jesus, in_italics):
        if not seg:
            return ""
        if not seg.strip():
            return seg
        m = re.match(r"^(\s*)(.*?)(\s*)$", seg, re.S)
        lead, core, trail = m.group(1), m.group(2), m.group(3)
        if in_italics:
            core = f"<i>{core}</i>"
        if in_jesus:
            core = f"<J>{core}</J>"
        return lead + core + trail

    def walk(el, in_jesus=False, in_italics=False, sm_tags=""):
        nonlocal cur_book, cur_ch, cur_v, pending_pb, v_margin_idx
        tag = el.tag.replace(OSIS_NS, "")

        if tag == "div":
            dtype = el.attrib.get("type", "")
            if dtype == "book":
                osis_id = el.attrib.get("osisID", "")
                if osis_id in OSIS_TO_NUM:
                    cur_book = OSIS_TO_NUM[osis_id]
                    cur_ch = 0
                    cur_v = 0
                    pending_stories.clear()
                    if el.text:
                        emit_plain_text(el.text, False, False)
                    for ch in el:
                        walk(ch, False, False)
                        if ch.tail:
                            emit_plain_text(ch.tail, False, False)
                    flush_verse()
                return
            if dtype == "colophon" and last_verse_key:
                col_txt = re.sub(r"\s+", " ", "".join(el.itertext())).strip()
                if col_txt:
                    b, c, v = last_verse_key
                    prev_b, prev_c, prev_v, prev_txt = verses[-1]
                    verses[-1] = (prev_b, prev_c, prev_v, prev_txt + " <f>[*]</f>")
                    footnotes.append(
                        (
                            b, c, v, "[*]",
                            f"<p><b><font color='%COLOR_RED%'>Epistle Colophon</font></b> — "
                            f"<em>{html.escape(col_txt)}</em></p>",
                        )
                    )
                return

        if tag == "chapter":
            if "sID" in el.attrib:
                flush_verse()
                cid = el.attrib.get("osisID", "")
                if "." in cid:
                    cur_ch = int(cid.split(".")[1])
                pending_pb = False
            elif "eID" in el.attrib:
                flush_verse()
            else:
                cid = el.attrib.get("osisID", "")
                if "." in cid:
                    cur_ch = int(cid.split(".")[1])
                if el.text:
                    emit_plain_text(el.text, False, False)
                for ch in el:
                    walk(ch, False, False)
                    if ch.tail:
                        emit_plain_text(ch.tail, False, False)
                flush_verse()
            return

        if tag == "title":
            ttype = el.attrib.get("type", "")
            if ttype in ("psalm", "acrostic") and cur_book and cur_ch > 0:
                if ttype == "acrostic":
                    f_el = el.find(f"{OSIS_NS}foreign")
                    heb = f_el.attrib.get("n", "") if f_el is not None else ""
                    txt = re.sub(r"\s+", " ", "".join(el.itertext())).strip()
                    title_txt = f"{heb} — {txt}" if heb else txt
                else:
                    title_txt = re.sub(r"\s+", " ", "".join(el.itertext())).strip()
                if title_txt:
                    if cur_v > 0:
                        existing = sum(1 for s in stories if s[0] == cur_book and s[1] == cur_ch and s[2] == cur_v)
                        stories.append((cur_book, cur_ch, cur_v, existing + 1, title_txt))
                    else:
                        pending_stories.append(title_txt)
            return

        if tag == "milestone":
            if el.attrib.get("type") == "x-p":
                if cur_v > 0:
                    v_buf.append("<pb/>")
                else:
                    pending_pb = True
            return

        if tag == "verse":
            if "sID" in el.attrib:
                flush_verse()
                vid = el.attrib.get("osisID", "")
                parts = vid.split(".")
                if len(parts) == 3 and parts[0] in OSIS_TO_NUM:
                    cur_book = OSIS_TO_NUM[parts[0]]
                    cur_ch = int(parts[1])
                    cur_v = int(parts[2])
                    if pending_stories:
                        for idx_s, st in enumerate(pending_stories, 1):
                            stories.append((cur_book, cur_ch, cur_v, idx_s, st))
                        pending_stories.clear()
                    if pending_pb:
                        v_buf.append("<pb/>")
                        pending_pb = False
            elif "eID" in el.attrib:
                flush_verse()
            return

        if tag == "note":
            if el.attrib.get("type") == "study" and cur_v > 0:
                raw_n = "".join(el.itertext()).strip()
                if raw_n:
                    v_margin_idx += 1
                    marker = f"[{v_margin_idx}]"
                    v_buf.append(f"<f>{marker}</f>")
                    footnotes.append((cur_book, cur_ch, cur_v, marker, format_kjv_margin_note(raw_n, link_fn, style_fn)))
            return

        if tag == "q":
            next_jesus = in_jesus or (el.attrib.get("who") == "Jesus")
            if el.text:
                emit_plain_text(el.text, next_jesus, in_italics, sm_tags)
            for ch in el:
                walk(ch, next_jesus, in_italics, sm_tags)
                if ch.tail:
                    emit_plain_text(ch.tail, next_jesus, in_italics, sm_tags)
            return

        if tag == "transChange":
            next_ital = in_italics or (el.attrib.get("type") == "added")
            if el.text:
                emit_plain_text(el.text, in_jesus, next_ital, sm_tags)
            for ch in el:
                walk(ch, in_jesus, next_ital, sm_tags)
                if ch.tail:
                    emit_plain_text(ch.tail, in_jesus, next_ital, sm_tags)
            return

        if tag == "divineName":
            txt = "".join(el.itertext()).upper()
            emit_plain_text(txt, in_jesus, in_italics, sm_tags)
            return

        if tag == "w":
            if cur_v > 0:
                w_units = parse_strong_morph_list(el)
                w_sm = "".join(w_units)
                has_words = bool(_WORD_TOKEN_RE.search("".join(el.itertext())))
                if not has_words:
                    # Skip orphan empty <w/> tags so they never clutter layout
                    return
                if el.text:
                    emit_plain_text(el.text, in_jesus, in_italics, w_sm, w_units if len(el) == 0 else None)
                for ch in el:
                    walk(ch, in_jesus, in_italics, w_sm)
                    if ch.tail:
                        emit_plain_text(ch.tail, in_jesus, in_italics, w_sm)
            return

        # Default container traversal
        if el.text and cur_v > 0:
            emit_plain_text(el.text, in_jesus, in_italics, sm_tags)
        for ch in el:
            walk(ch, in_jesus, in_italics, sm_tags)
            if ch.tail and cur_v > 0:
                emit_plain_text(ch.tail, in_jesus, in_italics, sm_tags)

    walk(root)
    flush_verse()

    # Use 1873 CPB stanza/paragraph boundaries cleanly (no narrow <t> squeeze or premature mid-verse <br/>)
    cpb_poetry = load_cpb_poetry(kjv_cache)
    poetic_stanzas = 0
    prev_was_poetic = False
    for idx_v, (b, c, v, txt) in enumerate(verses):
        is_poetic = (b, c, v) in cpb_poetry
        # Ensure clean paragraph break when entering/leaving a poetic block (without forcing narrow <t> or mid-verse <br/>)
        if is_poetic and not prev_was_poetic and v > 1 and not txt.startswith("<pb/>"):
            verses[idx_v] = (b, c, v, "<pb/>" + txt)
            poetic_stanzas += 1
        elif not is_poetic and prev_was_poetic and v > 1 and not txt.startswith("<pb/>"):
            verses[idx_v] = (b, c, v, "<pb/>" + txt)
        prev_was_poetic = is_poetic

    # Merge 66 Book Introductions + ~3,500 Section Subheadings from Matthew Henry
    book_intros, henry_headings = load_henry_intros_and_headings(cache_dir)

    # Load 15 KJV Apocrypha books (1873 CPB USFM + RV 1895 marginal notes + Rahlfs LXX Greek Strong's [G] + archaic glosses + intros + subheadings)
    rv_notes = load_rv_apocrypha_notes(kjv_cache, link_fn, style_fn)
    greek_notes = load_apocrypha_greek_notes(kjv_cache)
    apoc_verses, apoc_footnotes, apoc_intros, apoc_poetic_breaks = load_cpb_apocrypha(
        kjv_cache, link_fn, style_fn, rv_notes, greek_notes
    )
    verses.extend(apoc_verses)
    footnotes.extend(apoc_footnotes)
    book_intros.update(apoc_intros)
    poetic_stanzas += apoc_poetic_breaks

    story_orders = {}
    for b, c, v, ord_i, _ in stories:
        story_orders[(b, c, v)] = max(story_orders.get((b, c, v), 0), ord_i)
    for b, c, v, title in henry_headings + APOCRYPHA_SUBHEADINGS:
        # Place subheading before canonical Psalm title or as primary subheading
        next_ord = story_orders.get((b, c, v), 0) + 1
        story_orders[(b, c, v)] = next_ord
        stories.append((b, c, v, next_ord, title))

    # Build KJV.SQLite3 (Bible) + KJV.commentaries.SQLite3 (Footnotes)
    abbr = "KJV"
    bible_db_name = f"{abbr}.SQLite3"
    fn_db_name = f"{abbr}.commentaries.SQLite3"
    zip_name = f"{abbr}.zip"
    bible_db_path = os.path.join(cache_dir, bible_db_name)
    fn_db_path = os.path.join(cache_dir, fn_db_name)
    zip_path = os.path.join(mod_dir, zip_name)

    for p in (bible_db_path, fn_db_path):
        if os.path.exists(p):
            os.remove(p)

    # 1. Bible SQLite3
    con = sqlite3.connect(bible_db_path)
    cur = con.cursor()
    cur.execute("CREATE TABLE info (name TEXT, value TEXT)")
    cur.execute("CREATE TABLE books (book_number NUMERIC, book_color TEXT, short_name TEXT, long_name TEXT, sorting_order NUMERIC)")
    cur.execute("CREATE TABLE books_all (book_number NUMERIC, book_color TEXT, short_name TEXT, title TEXT, long_name TEXT, is_present BOOLEAN, sorting_order NUMERIC)")
    cur.execute("CREATE TABLE verses (book_number NUMERIC, chapter NUMERIC, verse NUMERIC, text TEXT)")
    cur.execute("CREATE TABLE stories (book_number NUMERIC, chapter NUMERIC, verse NUMERIC, order_if_several NUMERIC, title TEXT)")
    cur.execute("CREATE TABLE introductions (book_number NUMERIC, introduction TEXT, PRIMARY KEY (book_number))")
    cur.execute("CREATE TABLE morphology_indications (indication TEXT, applicable_to TEXT, language TEXT, meaning TEXT)")

    description = "King James Version with Apocrypha — Pure Cambridge Edition (Strong's, Morphology, Red Letter, Poetry, Subheadings, Intros, Footnotes & Archaic Word Notes)"
    detailed_info = (
        "<h2>Holy Bible — King James Version with Apocrypha (Pure Cambridge Edition)</h2>"
        "<p>Full-featured 81-book study edition combining the <b>Pure Cambridge Edition (PCE 1900)</b> "
        "and the <b>1873 Cambridge Paragraph Bible Apocrypha</b> with the CrossWire KJV2006 Strong's &amp; "
        "morphology study apparatus:</p>"
        "<p>• <b>81 Books (66 Canonical + 15 Apocrypha)</b> in traditional 1611 KJV order (OT, Apocrypha, NT; toggleable via MyBible's <em>Apocrypha, if present</em> setting)<br/>"
        "• <b>Pure Cambridge Edition (PCE)</b> text &amp; spelling across canonical books and Apocrypha<br/>"
        "• <b>Strong's Numbers</b> — inline OT Hebrew &amp; NT Greek Strong's on every word of the 66 canonical books + tappable <b>[G]</b> Rahlfs LXX Greek Strong's &amp; morphology footnotes across all 14 Greek Apocrypha books (explicit <code>S:Gxxxx</code> links opening <b>StrongPlus</b>; 2 Esdras is Latin)<br/>"
        "• <b>Hebrew &amp; Greek Morphology</b> (Robinson NT + 135 Hebrew OT verb stems/moods + LXX Greek Apocrypha morphology)<br/>"
        "• <b>Words of Christ in Red</b> (&lt;J&gt;)<br/>"
        "• <b>Translator Italics</b> (&lt;i&gt;) across all 81 books (including 6,000+ Apocrypha italic spans)<br/>"
        "• <b>Paragraph &amp; Poetic Stanza Formatting</b> from the 1873 Cambridge Paragraph Bible (Scrivener)<br/>"
        "• <b>Section Subheadings</b> across all 81 books + canonical Psalm titles &amp; Psalm 119 Hebrew acrostics<br/>"
        "• <b>81 Book Introductions</b> (Matthew Henry for 66 canonical books + historical introductions &amp; 1611 Sirach Prologues for all 15 Apocrypha books)<br/>"
        "• <b>Marginal Footnotes</b> ([1], [2]) — original 1611/1769 KJV marginal notes across OT/NT + 1895 Revised Version Greek/Latin marginal notes across the Apocrypha<br/>"
        "• <b>Archaic KJV Word Definitions</b> ([a], [b]) — inline clickable glosses for obsolete and shifted-meaning words across all 81 books<br/>"
        "• <b>Epistle Colophons</b> ([*])</p>"
        "<p>KJV &amp; Apocrypha text public domain; canonical Strong's/morphology from CrossWire KJV2006; "
        "Apocrypha text, italics &amp; poetry layout from 1873 Cambridge Paragraph Bible (Scrivener); "
        "Apocrypha marginal notes from 1895 Revised Version (public domain); Apocrypha Greek text &amp; Strong's "
        "from Rahlfs <em>Septuaginta</em> (1935, PD) via OpenBible.info with LXX morphology by Seth Kushniryk "
        "(OpenScriptorium, CC BY 4.0); canonical introductions &amp; section headings from Matthew Henry (PD).</p>"
    )
    info_rows = [
        ("language", "en"),
        ("description", description),
        ("detailed_info", detailed_info),
        ("origin", f"{update_date} Built from CrossWire KJV2006 + PCE 1900 + 1873 CPB USFM (with Apocrypha) + 1895 RV Apocrypha margins + Rahlfs LXX / OpenScriptorium LXX morphology (CC BY 4.0) + Matthew Henry PD intros/headings."),
        ("history_of_changes", f"({update_date}) Added all 15 KJV Apocrypha books (81 books total) with translator italics, poetry/paragraph breaks, 15 book introductions (including Sirach Prologues), section subheadings, 1,299 RV 1895 marginal notes, archaic word glosses, and tappable [G] Rahlfs LXX Greek Strong's & morphology footnotes across all 14 Greek Apocrypha books."),
        ("chapter_string", "Chapter"),
        ("chapter_string_ps", "Psalm"),
        ("introduction_string", "Introduction"),
        ("strong_numbers", "true"),
        ("right_to_left", "false"),
        ("add_space_before_footnote_marker", "true"),
    ]
    cur.executemany("INSERT INTO info VALUES (?, ?)", info_rows)

    for order, (bnum, _osis, short, long_n, color) in enumerate(ALL_KJV_BOOKS, 1):
        cur.execute("INSERT INTO books VALUES (?, ?, ?, ?, ?)", (bnum, color, short, long_n, order))
        cur.execute("INSERT INTO books_all VALUES (?, ?, ?, ?, ?, 1, ?)", (bnum, color, short, long_n, long_n, order))

    cur.executemany("INSERT INTO verses VALUES (?, ?, ?, ?)", verses)
    cur.execute("CREATE UNIQUE INDEX verses_index ON verses (book_number, chapter, verse)")

    cur.executemany("INSERT INTO stories VALUES (?, ?, ?, ?, ?)", stories)
    cur.execute("CREATE UNIQUE INDEX stories_index ON stories (book_number, chapter, verse, order_if_several)")

    cur.execute("INSERT INTO introductions VALUES (0, ?)", (detailed_info,))
    for bnum, intro_html in sorted(book_intros.items()):
        cur.execute("INSERT INTO introductions VALUES (?, ?)", (bnum, intro_html))

    morph_rows = build_robinson_morph_rows() + load_hebrew_morph_rows(kjv_cache)
    # Deduplicate across both tables
    morph_map = {}
    for ind, app, lang, meaning in morph_rows:
        morph_map.setdefault((ind, app, lang), meaning)
    cur.executemany(
        "INSERT INTO morphology_indications VALUES (?, ?, ?, ?)",
        [(k[0], k[1], k[2], v) for k, v in sorted(morph_map.items())],
    )
    cur.execute(
        "CREATE UNIQUE INDEX morphology_indications_index ON morphology_indications "
        "(indication ASC, applicable_to, language ASC)"
    )
    con.commit()
    cur.execute("VACUUM")
    con.close()

    # 2. Bundled Footnotes SQLite3 (KJV.commentaries.SQLite3)
    fcon = sqlite3.connect(fn_db_path)
    fcur = fcon.cursor()
    fcur.execute("CREATE TABLE info (name TEXT, value TEXT)")
    fcur.execute("CREATE TABLE books (book_number NUMERIC, short_name TEXT)")
    fcur.execute(
        "CREATE TABLE commentaries ("
        "book_number NUMERIC, chapter_number_from NUMERIC, verse_number_from NUMERIC, "
        "chapter_number_to NUMERIC, verse_number_to NUMERIC, marker TEXT, text TEXT)"
    )
    fn_info = [
        ("language", "en"),
        ("description", "KJV Marginal Footnotes & Archaic Word Glossary (with Apocrypha)"),
        (
            "detailed_info",
            "<h2>KJV Footnotes</h2>"
            "<p>Bundled footnote module for <b>KJV</b> (81 books including Apocrypha) containing "
            "1611/1769 KJV &amp; 1895 RV Apocrypha marginal notes ([1]), archaic KJV word definitions ([a]), "
            "tappable Rahlfs LXX Greek Strong's &amp; morphology notes across the 14 Greek Apocrypha books ([G], "
            "morphology CC BY 4.0 OpenScriptorium/OpenBible.info), and Epistle colophons ([*]).</p>",
        ),
        ("origin", f"{update_date} Bundled with KJV from CrossWire KJV2006 + 1895 RV Apocrypha margins + Rahlfs LXX / OpenScriptorium LXX morphology (CC BY 4.0) + curated KJV archaic glossary."),
        ("history_of_changes", f"({update_date}) Added Apocrypha marginal notes, archaic word definitions, and [G] Greek Strong's & morphology footnotes."),
        ("is_footnotes", "true"),
        ("html_style", default_html_style),
    ]
    fcur.executemany("INSERT INTO info VALUES (?, ?)", fn_info)
    fcur.executemany("INSERT INTO books VALUES (?, ?)", [(b, s) for b, _, s, _, _ in ALL_KJV_BOOKS])
    fcur.executemany(
        "INSERT INTO commentaries VALUES (?, ?, ?, NULL, NULL, ?, ?)",
        [(b, c, v, mk, txt) for b, c, v, mk, txt in footnotes],
    )
    fcur.execute(
        "CREATE INDEX commentaries_index ON commentaries (book_number, chapter_number_from, verse_number_from)"
    )
    fcon.commit()
    fcur.execute("VACUUM")
    fcon.close()

    # 3. Bundle BOTH .SQLite3 files inside KJV.zip (MyBible native Bible+footnotes bundle)
    os.makedirs(mod_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(bible_db_path, arcname=bible_db_name)
        zf.write(fn_db_path, arcname=fn_db_name)

    size_kb = os.path.getsize(zip_path) / 1024
    margin_cnt = sum(1 for _, _, _, mk, _ in footnotes if mk[1].isdigit())
    archaic_cnt = sum(1 for _, _, _, mk, _ in footnotes if mk[1].islower())
    greek_cnt = sum(1 for _, _, _, mk, _ in footnotes if mk == "[G]")
    col_cnt = sum(1 for _, _, _, mk, _ in footnotes if mk == "[*]")
    print(
        f"Built {zip_name}: {len(verses)} verses across {len(ALL_KJV_BOOKS)} books ({poetic_stanzas} poetic breaks), "
        f"{len(stories)} subheadings, {len(book_intros)} book intros, {len(morph_map)} morph codes, "
        f"{len(footnotes)} footnotes (margin={margin_cnt}, archaic={archaic_cnt}, greek_strongs={greek_cnt}, colophon={col_cnt}), {size_kb:.1f} KB"
    )
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": update_date,
        "update_info": (
            f"({update_date}) Added all 15 KJV Apocrypha books (81 books total) with translator italics, "
            "poetry/paragraph breaks, 15 book introductions, section subheadings, RV 1895 marginal notes, "
            "archaic word definitions, and tappable [G] Rahlfs LXX Greek Strong's & morphology footnotes "
            "alongside full PCE Strong's/morphology OT & NT"
        ),
    }


# Explicit KJV spelling/irregular forms whose headword differs in ARCHAIC_GLOSSARY
_KJVWORDS_EXTRA_VARIANTS = {
    "behoved": "behooved",
    "indued": "endue",
    "endued": "endue",
    "fetcht": "fet",
    "floats": "flote",
    "neesings": "neesed",
    "pilled": "pill",
    "sodering": "soder",
    "cumbrance": "cumber",
    "discomfiture": "discomfit",
    "espousals": "espouse",
    "clave": "cleave",
    "holp": "holpen",
    "seethe": "seethed",
    "seething": "seethed",
    "amerce": "amerced",
    "wrest": "wrested",
    "wresteth": "wrested",
    "abase": "abased",
    "abaseth": "abased",
    "abasing": "abased",
}

# Inflected forms that collide with unrelated modern/KJV words (never map globally)
_KJVWORDS_BLOCKLIST = {
    "sores", "wares", "tired", "polls", "plates", "platted", "platter", "render",
    "gates", "met", "quickly", "earnestly", "sufferings", "letting", "telling",
    "thoughtful", "allowed", "allowing", "studied", "studying", "earring",
    "earrings", "preventing", "conversed", "conversing", "charity",
}


def _gen_kjv_inflections(w):
    if len(w) < 4 or " " in w:
        return ()
    cands = {w + s for s in ("s", "es", "ed", "edst", "eth", "est", "ing", "ness")}
    if w.endswith("e"):
        st = w[:-1]
        cands.update(st + s for s in ("ed", "edst", "eth", "est", "ing"))
    if w.endswith("y") and w[-2] not in "aeiou":
        st = w[:-1]
        cands.update(st + s for s in ("ies", "ied", "iedst", "ieth", "iest", "iness"))
    if w[-1] in "bdfglmnprst" and w[-2] in "aeiou" and w[-3] not in "aeiou":
        cands.update(w + w[-1] + s for s in ("ed", "ing", "eth", "est"))
    return cands


def build_kjv_dictionary(mod_dir, cache_dir, base_raw, update_date, default_html_style):
    """Build standalone MyBible Dictionary (KJVWords.dictionary.zip) with tappable B: examples & words table."""
    abbr = "KJVWords"
    db_name = f"{abbr}.dictionary.SQLite3"
    zip_name = f"{abbr}.dictionary.zip"
    db_path = os.path.join(cache_dir, db_name)
    zip_path = os.path.join(mod_dir, zip_name)
    if os.path.exists(db_path):
        os.remove(db_path)

    # Scan built KJV.SQLite3 for example verses and real KJV vocabulary (for words table)
    kjv_db = os.path.join(cache_dir, "KJV.SQLite3")
    short_map = {b: s for b, _, s, _, _ in ALL_KJV_BOOKS}
    word_examples = {}
    kjv_vocab = set()
    if os.path.exists(kjv_db):
        kcon = sqlite3.connect(kjv_db)
        for b, c, v, txt in kcon.execute("SELECT book_number, chapter, verse, text FROM verses"):
            plain = re.sub(r"<[Smf]>[^<]*</[Smf]>|<[^>]+>", "", txt)
            for wm in _WORD_TOKEN_RE.finditer(plain):
                wl = wm.group(0).lower()
                kjv_vocab.add(wl)
                if wl in ARCHAIC_GLOSSARY:
                    ex_list = word_examples.setdefault(wl, [])
                    if len(ex_list) < 6 and (b, c, v) not in ex_list:
                        ex_list.append((b, c, v))
        kcon.close()

    # Merge unconditional glossary + verse-specific archaic entries
    entries = {}
    for w, meaning in ARCHAIC_GLOSSARY.items():
        refs = word_examples.get(w, [])
        ref_html = ""
        if refs:
            links = ", ".join(f"<a href='B:{b} {c}:{v}'>{short_map[b]} {c}:{v}</a>" for b, c, v in refs)
            ref_html = f"<p><b><font color='%COLOR_GREY%'>Examples:</font></b> {links}</p>"
        entries[w] = (
            f"<p><span class='lemma'><b><font color='%COLOR_GREEN%'>{html.escape(w.title())}</font></b></span> — "
            f"{html.escape(meaning)}</p>{ref_html}"
        )

    for term, meaning, vset in ARCHAIC_VERSE_RULES:
        refs = sorted(vset)[:8]
        links = ", ".join(f"<a href='B:{b} {c}:{v}'>{short_map[b]} {c}:{v}</a>" for b, c, v in refs)
        extra = (
            f"<p><span class='lemma'><b><font color='%COLOR_GREEN%'>{html.escape(term.title())}</font></b></span> "
            f"<em>(archaic KJV sense)</em> — {html.escape(meaning)}</p>"
            f"<p><b><font color='%COLOR_GREY%'>Key verses:</font></b> {links}</p>"
        )
        if term in entries:
            entries[term] += extra
        else:
            entries[term] = extra

    # Build MyBible words table: inflected KJV forms (global) + verse-scoped shifted-meaning lookups
    words_map = {}  # (variation, b, c, v) -> standard_form
    for var, std in _KJVWORDS_EXTRA_VARIANTS.items():
        if std in entries and var not in entries and (not kjv_vocab or var in kjv_vocab):
            words_map[(var, 0, 0, 0)] = std
    for t in sorted(ARCHAIC_GLOSSARY.keys(), key=lambda x: (len(x), x)):
        for cand in sorted(_gen_kjv_inflections(t)):
            if (
                cand not in entries
                and cand not in _KJVWORDS_BLOCKLIST
                and (not kjv_vocab or cand in kjv_vocab)
                and (cand, 0, 0, 0) not in words_map
            ):
                words_map[(cand, 0, 0, 0)] = t
    for term, _meaning, vset in ARCHAIC_VERSE_RULES:
        if term not in entries:
            continue
        var = term.split()[0] if " " in term else term
        for b, c, v in sorted(vset):
            words_map.setdefault((var, b, c, v), term)
    # 2 Kings 9:30 "tired her head" -> tire (headdress/adorn)
    if "tire" in entries:
        words_map[("tired", 120, 9, 30)] = "tire"
    word_rows = [
        (var, std, b, c, v)
        for (var, b, c, v), std in sorted(words_map.items())
        if not (var == std and b == 0)
    ]

    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.execute("CREATE TABLE info (name TEXT, value TEXT)")
    cur.execute(
        "CREATE TABLE dictionary ("
        "topic TEXT, definition TEXT NOT NULL, short_definition TEXT, "
        "lexeme TEXT, transliteration TEXT, pronunciation TEXT)"
    )
    cur.execute(
        "CREATE TABLE words ("
        "variation TEXT, standard_form TEXT, "
        "book_number NUMERIC NOT NULL DEFAULT 0, "
        "chapter_number NUMERIC NOT NULL DEFAULT 0, "
        "verse_number NUMERIC NOT NULL DEFAULT 0)"
    )

    description = "KJV Archaic & Obsolete Word Glossary"
    info_rows = [
        ("language", "en"),
        ("articles_language", "en"),
        ("type", "explanatory"),
        ("is_strong", "false"),
        ("informative_references_to_verses", "true"),
        ("description", description),
        (
            "detailed_info",
            "<h2>KJV Archaic &amp; Obsolete Word Glossary</h2>"
            "<p>Defines over 400 obsolete and shifted-meaning words in the Authorized (King James) Version "
            "(such as <em>prevent, conversation, let, quick, suffer, froward, leasing, kine, take no thought</em>), "
            "each linked to example Scripture verses, with a <b>words</b> table mapping inflected KJV forms and "
            "verse-specific shifted meanings for MyBible MP Both Faces Lookup.</p>",
        ),
        ("origin", f"{update_date} Curated KJV archaic-word glossary for MyBible (public domain / CC0)."),
        (
            "history_of_changes",
            f"({update_date}) Added words table ({len(word_rows)} inflected & verse-scoped lookup mappings) "
            f"for MyBible MP Both Faces Lookup ({len(entries)} entries).",
        ),
        ("html_style", default_html_style),
    ]
    cur.executemany("INSERT INTO info VALUES (?, ?)", info_rows)
    cur.executemany(
        "INSERT INTO dictionary (topic, definition) VALUES (?, ?)",
        [(k, v) for k, v in sorted(entries.items())],
    )
    cur.executemany(
        "INSERT INTO words (variation, standard_form, book_number, chapter_number, verse_number) "
        "VALUES (?, ?, ?, ?, ?)",
        word_rows,
    )
    cur.execute("CREATE UNIQUE INDEX dictionary_topic ON dictionary (topic ASC)")
    con.commit()
    cur.execute("VACUUM")
    con.close()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, arcname=db_name)

    size_kb = os.path.getsize(zip_path) / 1024
    print(f"Built {zip_name}: {len(entries)} entries, {len(word_rows)} word-form mappings, {size_kb:.1f} KB")
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": update_date,
        "update_info": (
            f"({update_date}) Added words table ({len(word_rows)} KJV inflected & verse-scoped lookup mappings) "
            f"for MyBible MP Both Faces Lookup ({len(entries)} archaic & shifted-meaning definitions)"
        ),
    }
