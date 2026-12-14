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
    story_orders = {}
    for b, c, v, ord_i, _ in stories:
        story_orders[(b, c, v)] = max(story_orders.get((b, c, v), 0), ord_i)
    for b, c, v, title in henry_headings:
        # Place Matthew Henry subheading before canonical Psalm title or as primary subheading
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

    description = "King James Version — Pure Cambridge Edition (Strong's, Morphology, Red Letter, Poetry, Subheadings, Intros, Footnotes & Archaic Word Notes)"
    detailed_info = (
        "<h2>Holy Bible — King James Version (Pure Cambridge Edition)</h2>"
        "<p>Full-featured study edition combining the <b>Pure Cambridge Edition (PCE 1900)</b> "
        "text with the CrossWire KJV2006 Strong's &amp; morphology study apparatus:</p>"
        "<p>• <b>Pure Cambridge Edition (PCE)</b> text &amp; spelling<br/>"
        "• <b>Strong's Numbers</b> (OT Hebrew &amp; NT Greek) on every word<br/>"
        "• <b>Hebrew &amp; Greek Morphology</b> (Robinson NT + 135 Hebrew OT verb stems/moods decoded in English)<br/>"
        "• <b>Words of Christ in Red</b> (&lt;J&gt;)<br/>"
        "• <b>Translator Italics</b> (&lt;i&gt;)<br/>"
        "• <b>Poetic Stanza Formatting</b> (&lt;t&gt; indents from the 1873 Cambridge Paragraph Bible)<br/>"
        "• <b>Section Subheadings</b> across all 66 books + canonical Psalm titles &amp; Psalm 119 Hebrew acrostics<br/>"
        "• <b>66 Book Introductions</b> (Matthew Henry)<br/>"
        "• <b>Original 1611/1769 KJV Marginal Footnotes</b> ([1], [2])<br/>"
        "• <b>Archaic KJV Word Definitions</b> ([a], [b]) — inline clickable glosses for obsolete and shifted-meaning words<br/>"
        "• <b>Paragraph Breaks</b> and <b>Epistle Colophons</b> ([*])</p>"
        "<p>KJV text public domain; Strong's/morphology tagging from CrossWire KJV2006; "
        "poetry layout from 1873 Cambridge Paragraph Bible (Scrivener); book introductions and "
        "section headings from Matthew Henry (public domain).</p>"
    )
    info_rows = [
        ("language", "en"),
        ("description", description),
        ("detailed_info", detailed_info),
        ("origin", f"{update_date} Built from CrossWire KJV2006 OSIS XML + PCE 1900 + 1873 CPB USFM + Matthew Henry PD intros/headings."),
        ("history_of_changes", f"({update_date}) Renamed to KJV; added 66 book introductions, 3,500+ section subheadings, and 1873 CPB poetry formatting."),
        ("chapter_string", "Chapter"),
        ("chapter_string_ps", "Psalm"),
        ("introduction_string", "Introduction"),
        ("strong_numbers", "true"),
        ("right_to_left", "false"),
        ("add_space_before_footnote_marker", "true"),
    ]
    cur.executemany("INSERT INTO info VALUES (?, ?)", info_rows)

    for order, (bnum, _osis, short, long_n, color) in enumerate(KJV_BOOKS, 1):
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
        ("description", "KJV Marginal Footnotes & Archaic Word Glossary"),
        (
            "detailed_info",
            "<h2>KJV Footnotes</h2>"
            "<p>Bundled footnote module for <b>KJV</b> containing 1611/1769 KJV marginal notes ([1]), "
            "archaic KJV word definitions ([a]), and Epistle colophons ([*]).</p>",
        ),
        ("origin", f"{update_date} Bundled with KJV from CrossWire KJV2006 + curated KJV archaic glossary."),
        ("history_of_changes", f"({update_date}) Initial release."),
        ("is_footnotes", "true"),
        ("html_style", default_html_style),
    ]
    fcur.executemany("INSERT INTO info VALUES (?, ?)", fn_info)
    fcur.executemany("INSERT INTO books VALUES (?, ?)", [(b, s) for b, _, s, _, _ in KJV_BOOKS])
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
    archaic_cnt = sum(1 for _, _, _, mk, _ in footnotes if mk[1].isalpha())
    col_cnt = sum(1 for _, _, _, mk, _ in footnotes if mk == "[*]")
    print(
        f"Built {zip_name}: {len(verses)} verses ({poetic_stanzas} poetic breaks), {len(stories)} subheadings, "
        f"{len(book_intros)} book intros, {len(morph_map)} morph codes, {len(footnotes)} footnotes "
        f"(margin={margin_cnt}, archaic={archaic_cnt}, colophon={col_cnt}), {size_kb:.1f} KB"
    )
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": update_date,
        "update_info": (
            f"({update_date}) Pure Cambridge Edition KJV with Strong's, OT/NT morphology, red letter, "
            "66 book introductions, 3,365 section subheadings, KJV marginal footnotes, and verse-specific archaic word glosses"
        ),
    }


def build_kjv_dictionary(mod_dir, cache_dir, base_raw, update_date, default_html_style):
    """Build standalone MyBible Dictionary (KJVWords.dictionary.zip) with tappable B: example verses."""
    abbr = "KJVWords"
    db_name = f"{abbr}.dictionary.SQLite3"
    zip_name = f"{abbr}.dictionary.zip"
    db_path = os.path.join(cache_dir, db_name)
    zip_path = os.path.join(mod_dir, zip_name)
    if os.path.exists(db_path):
        os.remove(db_path)

    # Scan built KJV.SQLite3 to collect up to 6 real example verse references per word
    kjv_db = os.path.join(cache_dir, "KJV.SQLite3")
    short_map = {b: s for b, _, s, _, _ in KJV_BOOKS}
    word_examples = {}
    if os.path.exists(kjv_db):
        kcon = sqlite3.connect(kjv_db)
        for b, c, v, txt in kcon.execute("SELECT book_number, chapter, verse, text FROM verses"):
            plain = re.sub(r"<[Smf]>[^<]*</[Smf]>|<[^>]+>", "", txt)
            for wm in _WORD_TOKEN_RE.finditer(plain):
                wl = wm.group(0).lower()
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

    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.execute("CREATE TABLE info (name TEXT, value TEXT)")
    cur.execute(
        "CREATE TABLE dictionary ("
        "topic TEXT, definition TEXT NOT NULL, short_definition TEXT, "
        "lexeme TEXT, transliteration TEXT, pronunciation TEXT)"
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
            "each linked to example Scripture verses. Double-tap any word in MyBible to look up its KJV sense.</p>",
        ),
        ("origin", f"{update_date} Curated KJV archaic-word glossary for MyBible (public domain / CC0)."),
        ("history_of_changes", f"({update_date}) Initial release ({len(entries)} entries)."),
        ("html_style", default_html_style),
    ]
    cur.executemany("INSERT INTO info VALUES (?, ?)", info_rows)
    cur.executemany(
        "INSERT INTO dictionary (topic, definition) VALUES (?, ?)",
        [(k, v) for k, v in sorted(entries.items())],
    )
    cur.execute("CREATE UNIQUE INDEX dictionary_topic ON dictionary (topic ASC)")
    con.commit()
    cur.execute("VACUUM")
    con.close()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, arcname=db_name)

    size_kb = os.path.getsize(zip_path) / 1024
    print(f"Built {zip_name}: {len(entries)} entries, {size_kb:.1f} KB")
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": update_date,
        "update_info": f"({update_date}) Initial release ({len(entries)} KJV archaic & shifted-meaning word definitions with tappable verse links)",
    }
