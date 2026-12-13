# Cross-domain constants + helpers — one of the `tools/lib/` libraries every entry point puts on its `sys.path` (see each bootstrap).
# Rule: a symbol lives here only if ≥2 scripts need it — directly, or through another exported symbol that does. Single-script helpers live in that script.


import argparse
import io
import json
import os
import pickle
import re
import sys
import zlib
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr
from functools import cache, partial
from pathlib import Path
lazy import random  # loaded at first use, as the two below — a report's draw
lazy import sqlite3  # the history base
lazy import subprocess  # one process check
lazy from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
lazy from typing import NoReturn

CHAPTER_CAP = 9000  # a sitting's read, past which a chapter says more than its world did; in no doc, as `chapter_floor`: the recap gives both, delivery holds them
COUNTED_AS = "every character but spaces, tags by their name, markdown marks left out"  # how every length a chapter is held to counts it, said beside each figure
DIAGONAL_EXTRA = 2**0.5 - 1  # WB pays every step its own length (`Actor.updateMovement` over `Toolbox.DistVec2Float`), so a diagonal costs √2 tiles

# WB `CityData.item_storage_*` — the six racks a settlement stores gear on, keyed by the tab its « Équipement » panel shows rather than the save field.
EQUIPMENT_RACKS = {
    "amulets": "item_storage_amulets",
    "armor": "item_storage_armor",
    "boots": "item_storage_boots",
    "helmets": "item_storage_helmets",
    "rings": "item_storage_rings",
    "weapons": "item_storage_weapons",
}

HISTORY_S3DB = Path(__file__).parents[2] / "history" / "map_stats.s3db"  # WB's SQLite history, copied each chapter: `history/info.py` and the recap read it
HOMES = "homes"  # the word `asset_kinds` takes for every roof with `housing_slots`, a kind list's own beside WB's families
JOBS = ("army_captain", "civilian", "king", "leader", "warrior")  # every job `resolve_profession` names, a warrior leading an army among them
MIN_PER_CAPITA_UNITS = 4  # Below four souls a per-head ratio or a share measures the divisor, not the body — a lone survivor would top every podium.
MIN_RANK_PEERS = 4  # Under this a podium says nothing: first of three is a fact about the world's emptiness, not about the one who holds the place.
MIN_SCORE_PEERS = 3  # The one exception, for a town and a crown: a world raises them by the handful, so three rivals already make a place worth naming.
NEW_BABY_NUTRITION = 50  # WB `SimGlobalAsset.nutrition_cost_new_baby`: what a body must still carry to feed one more mouth, `canBreed` refusing under it
PLACES_JSON = Path(__file__).parents[2] / "history" / "places.json"  # the chronicler's gazetteer: the lands, waters and places he named
PODIUM_PLACES = 3  # gold, silver, bronze — and the widest tie a place can hold, past which the medal marks the field, not the one who takes it.
PROFESSION_KING = 3  # WB `profession` ints — see `_PROFESSIONS` for the full map.
PROFESSION_LEADER = 4
PROFESSION_WARRIOR = 5
SAVES_DIR = Path(__file__).parents[2] / "saves"  # Single source of truth for the chapter dirs `C<n>/`; `chapter/` reaches back to `C<n-1>` through it.
SICK_TRAITS = frozenset({"infected", "mush_spores", "plague", "tumor_infection"})  # WB `calculateIsSick` traits — `infected` ⊂ `sick`.
SKILLS = ("diplomacy", "intelligence", "stewardship", "warfare")  # WB's four, every `actor … ranks` podium reads: weighed among thinking souls alone
TAG_MARK = re.compile(r"\[(?P<kind>[a-z]) (?P<id>[^\s\]]+)(?: (?P<text>[^\]]+))?\]")  # a name's marker, `[p 28 Voxzen]`: read by its text, a bare one nothing
UNITS_PER_MONTH = 5  # 5 `world_time` units = 1 month, the grain WB counts an incubation and a plot in.
UNITS_PER_YEAR = 60  # 60 `world_time` units = 1 year (12 months × 5 units).
UNWRITTEN_HEALTH = 100  # WB `BaseObjectData`: the health a body, a hull or a building is born with, which a save leaves out
ZONE_TILES = 8  # WB `TileZone` side (tiles): `zones` are in zone units — divide tile coords by this; centre = `z*ZONE_TILES + ZONE_TILES//2`.

_ASCENSION_STATS = {"diplomatic_ascension": "diplomacy", "warriors_ascension": "warfare"}  # Culture succession by that stat (else renown, coins, age).
_BIOME_ALIASES = {"pumpkin": "super_pumpkin", "singularity": "singularity_swamp"}  # One lore under two WB spellings: its tiles say one, its biome sheet the other.

# The field a body carries its tie to each kind by: what counts, of a kind gone, the bodies that outlived it.
_BODY_LINKS = {
    "cities": "cityID",
    "clans": "clan",
    "cultures": "culture",
    "families": "family",
    "kingdoms": "civ_kingdom_id",
    "languages": "language",
    "religions": "religion",
    "subspecies": "subspecies",
}

_BOOK_POINTS = 12  # what authoring one is worth in `book_reach`, before its readings — ours to set, WB scores books nowhere.
_CACHE_DIR = Path(__file__).parent.parent / ".cache"  # the save pickles and every sweep of the map, a slot per save each; gitignored via the root `.gitignore`
_CACHE_KEEP = 20  # slots for a world's chapters plus the live save, a few Mo each: chapters sharing a `map.wbox` share one, so a long game still fits
_CENTRE_SHARE = 0.25  # how near its land's centroid, in halves of that land's span, a point still reads as its centre rather than a side
_CHAPTER_FLOOR = 6000  # held at every round, before the audit: a correction and the gain it costs are read together
_CHUNK_TILES = 16  # WB `MapChunk` side: 4 to a save's 64-tile block (`MapChunkManager.prepare`)

# The seven verdicts only a settlement can answer, WB slotting them between the moods and the headcounts — a biology or a band keeps no granary to run dry.
_CITY_STORES = ("food_none", "food_plenty", "food_running_out", "wood_none", "stone_none", "gold_none", "metal_none")

_COMPRESSION = 9  # WB reads any zlib stream; the tightest level keeps a rewritten save a shade smaller than the one it replaces
_DATAS_DIR = Path(__file__).parent.parent / "datas"

_DEATH_COLUMNS = (  # the table's own order, which each row unpacks
    "id",
    "asset_id",
    "name",
    "subspecies",
    "parent_id_1",
    "parent_id_2",
    "born",
    "died",
    "cause",
    "killer",
    "x",
    "y",
    "blow",
    "job",
    "became",
    "sex",
    "overgrowth",
    "kingdom",
    "killer_kingdom",
)

_DEATH_EVENTS = ("favorite_dead", "favorite_killed", "king_dead", "king_killed")  # the log's deaths, which the register tells whole
_DEATH_SLACK = 0.001  # a death at the save's instant: the game writes its time in doubles, the save its clock in floats
_DIALOGUE_FLOOR = 750  # characters a dialogue holds at least, counted as its ✗ says — under it, a line or two, not a talk
_DIGIT_RUNS = re.compile(r"(\d+)")  # a key cut into words and numbers, sorted as the JSON lint sorts: `female_2` before `female_10`
_DOMINANT_AXIS = 0.4  # an axis under this share of the other drops out of the bearing: a heading mostly north reads N, not NE
_ELDER_AGE_RATIO = 0.7  # WB `Actor.isPrettyOld`: an actor is « old » once age / lifespan exceeds this.
_ELDER_MIN_AGE = 1  # and its other guard, which bites on a body so short-lived that its first year already spends the ratio
_EMPTY_VALUES = (None, [], {})  # module-level so `_strip_none` doesn't rebuild a list and a dict at every node it tests.
_HEAD_FIELD = {"city": "leaderID", "kingdom": "kingID"}  # WB names the office-holder apart on each tier.
_HELP_WIDTH = 78  # what argparse gives a piped run, its 80 columns less 2: the usage the chronicler has always read
_IDENTITIES = ("id", "biome")  # what names a row across two chapters, so that `--since` weighs a land, a site or a biome against itself

# WB's next id of each kind, by the save's collection (`MapStats.getNextId`): an id under it was handed out, whatever became of what bore it.
_ID_COUNTERS = {
    "actors_data": "id_unit",
    "alliances": "id_alliance",
    "armies": "id_army",
    "books": "id_book",
    "buildings": "id_building",
    "cities": "id_city",
    "clans": "id_clan",
    "cultures": "id_culture",
    "families": "id_family",
    "kingdoms": "id_kingdom",
    "languages": "id_language",
    "religions": "id_religion",
    "subspecies": "id_subspecies",
    "wars": "id_war",
}

_ID_REF = re.compile(r"(actor|building|city|kingdom|land|lake|river|sea):(\d+)")  # what a tool aims at by its id, its kind spelled out: `city:8`, `lake:4`
_INLINE_WIDTH = 165  # `emit` collapses a dict/list onto one line when it fits this width, else expands — compact yet readable, fewer tokens.
_KIN_LEADERS = {"clans": "clan", "families": "family"}  # each kin block a tier ranks, by the body field that names its kin
_LEVEL_RE = re.compile(r"(\d+)$")  # trailing enchant tier on a modifier id (`power5`) — `re` rides in free, `pathlib` already pulls it.

# Markdown's own marks, read by no one: a table's rule and a section's `---`, a heading's `#`, a quote's `>`, a list's bullet, and emphasis, columns, code.
_MARKDOWN_MARKS = re.compile(r"(?m)^\s*(?:\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?|-{3,}|\*{3,})\s*$|^\s*(?:#{1,6}|>|[-*+]|\d+\.)\s+|[*_|`]")

_MATE_BREEDINGS = frozenset({"reproduction_hermaphroditic", "reproduction_sexual"})  # the two WB asks a partner for, one of them by opposite sexes
_MAX_REIGNS_SHOWN = 3  # a succession in `full`: the first reign and the two latest, a lighter cut than a roster's since its summary still names them

_META_CONDITIONS = {  # WB `MetaTextReportLibrary`, one lambda per verdict, ported field for field — ratios are shares of the living, stocks raw amounts.
    "food_none": lambda s: not s["food"],
    "food_plenty": lambda s: s["food"] > s["people"] * 4,
    "food_running_out": lambda s: s["food"] and s["food"] < s["people"] * 2,
    "gold_none": lambda s: not s["gold"],
    "happy": lambda s: s["happy"] > 0.8,
    "many_children": lambda s: s["units"] >= _META_REPORT_MIN_UNITS and s["children"] > 0.7,
    "many_homeless": lambda s: s["units"] >= _META_REPORT_MIN_UNITS and s["homeless"] > 0.8,
    "metal_none": lambda s: not s["common_metals"],
    "stone_none": lambda s: not s["stone"],
    "unhappy": lambda s: s["unhappy"] > 0.8,
    "war_attackers_getting_captured": lambda s: s["attackers_besieged"] and not s["defenders_besieged"],
    "war_defenders_getting_captured": lambda s: s["defenders_besieged"] and not s["attackers_besieged"],
    "war_fresh": lambda s: s["age"] < 5,
    "war_full_on_battle": lambda s: s["attackers_besieged"] and s["defenders_besieged"],
    "war_high_casualties": lambda s: s["deaths"] > 100,
    "war_long": lambda s: s["age"] > 100,
    "war_quiet": lambda s: not s["attackers_besieged"] and not s["defenders_besieged"],
    "wood_none": lambda s: not s["wood"],
}

# WB `MetaTypeAsset.reports`: every body carries its own ordered list. Eight collectives share `meta` word for word; only the city weighs its stores as well.
_META_REPORTS = {
    "army": ("happy", "unhappy"),  # WB gives a host only its two moods: it holds no town, bears no young and sleeps where it marches.
    "city": ("happy", "unhappy", *_CITY_STORES, "many_children", "many_homeless"),  # its stores wedged into the moods every other body answers with
    "meta": ("happy", "unhappy", "many_children", "many_homeless"),
    "war": ("war_high_casualties", "war_long", "war_fresh", "war_defenders_getting_captured", "war_attackers_getting_captured", "war_quiet", "war_full_on_battle"),
}

_META_REPORT_MIN_UNITS = 20  # WB's own gate on `many_children` and `many_homeless` — the two that count heads rather than weigh hearts.
_MIN_SUMMARY_ENTRIES = 5  # Under this, summarising saves a few dozen characters and still forces the follow-up call — the full form travels instead.

_NEEDS_ESCAPE = re.compile(r'["\\\x00-\x1f]')  # what `json.encoder.ESCAPE` covers, its named `\b\f\n\r\t` all sitting inside the control range

# Ranked on a key of our own making — a negated birth, a share of a stomach: `_leader_refs` leaves their value to the caller, who fills in years or a share.
_ORDER_ROWS = frozenset({"hungriest", "oldest", "youngest"})

_PROFESSIONS = {2: "civilian", 3: "king", 4: "leader", 5: "warrior"}  # WB `profession` int → label; 0 none, 1 (`Baby`) unused, `unit` renamed after `is_civilian`.
_RANK_FLOORS = {"attractivity": 0, "cities": 1, "kingdoms": 1, "level": 1}  # where every body starts, or a town that bleeds: held there, a place ranks nobody
_SETTINGS_JSON = SAVES_DIR.parent / "history" / "settings.json"  # where the reader records the live save, WorldBox keeping it elsewhere on every OS
_SNOW_BORN = "cold_one"  # the one kind an age's snow makes of a child, by no blow
_SURVIVORS_NAMED = 5  # past it, a gone thing's survivors are counted and no longer named: a razed town may leave a crowd
_TALLY_PARTS = re.compile(r" \| | · ")  # the seams of a tally line, `2 flower | 1 herb` or `38 bodies · 23 sapient`, cut once at import
_THOUGHTLESS_FLOOR = 3000  # a world with no thinking soul: beasts and ground alone, little to tell that would not be padding
_UNSEEN_KINDS = ("alliances", "cities", "clans", "cultures", "families", "kingdoms", "languages", "religions", "subspecies", "wars")  # the tiers a tool reads
_VALUE_ORDERED = frozenset({"across", "drivers", "inventory", "kills", "taxonomy", "to_islands"})  # in order: chapters in turn, stores heaviest, lands nearest first

_WALK_IN_TYPES = frozenset(  # WB lets nobody in, a tale walks in: `_heart_of`
    {"type_barracks", "type_library", "type_market", "type_stockpile", "type_temple", "type_watch_tower", "type_windmill"},
)

_WATER_ARG = re.compile(r"(lake|river|sea)(?::(\d+))?")  # a water as `geography … waters` ids it, `lake:4`, or its family, `lake`: a `--filter` word, a `--to` end
_WINNER_SIDE = {1: "main_attacker", 2: "main_defender"}  # WB `War.winner`: the side that won, whose lead is the crown credited

_books_memo: list = [None, None]  # `books_held`'s one slot: (save, result). Module state rather than `@cache` — a save dict is unhashable.
_captains_memo: list = [None, None]  # `captain_ids`'s one slot: (save, captain ids). Same reason as `_books_memo`, and the same single-save lifetime.


# `--help` as the tools answer it: the syntax alone, options, arguments and choices, each option's meaning living in its gloss (`gloss <tool>`).
class _Syntax(argparse.Action):
    def __call__(self, parser: argparse.ArgumentParser, *_: object) -> None:
        flagged = [action.option_strings for action in parser._actions if action.option_strings and action is not self]  # noqa: SLF001
        short = ", ".join(f"{flags[-1]} {flags[0]}" for flags in flagged if len(flags) > 1)  # the usage names an option by its first spelling alone
        taken, gloss = self.const  # what the tool takes off the call before argparse reads it, and the gloss its options answer under
        told = (f"short: {short}\n" if short else "") + (f"each option: `gloss {gloss}`\n" if flagged else "")
        # `--since` and the chapter, taken before argparse reads the call, close the usage line as the rest of it.
        sys.stdout.write(parser.format_usage().rstrip() + (f" {taken}" if taken else "") + "\n" + told)
        parser.exit()


# `full` named, alone or with sections beside it, or nothing at all: the default lot, where a list answers by its count and not one by one.
def _asks_full(requested: str | None) -> bool:
    return requested is None or "full" in requested.split(",")


# `_BOOK_POINTS` per volume plus its readings. A razed author-town would strand that reach, so the book goes to whoever shelves it — `holder_of` picks the tier.
def _book_reach(save: dict, author_field: str, living: set, holder_of: Callable[[int | None], int | None]) -> Counter:
    _, _, city_of_book = books_held(save)
    reach: Counter = Counter()
    for book in save.get("books") or []:
        owner = book.get(author_field)
        if owner not in living:
            owner = holder_of(city_of_book.get(book.get("id")))
        if owner is not None:
            reach[owner] += _BOOK_POINTS + (book.get("times_read") or 0)
    return reach


# A lineage's breeding traits: WB's `reproduction_*`, less the `reproduction_strategy_*` that say how a birth comes and not who bears it.
def _breedings(traits: Collection[str]) -> set[str]:
    return {trait for trait in traits if trait.startswith("reproduction_") and not trait.startswith("reproduction_strategy")}


# The live save: `WB_SAVE` first, else what the reader's settings panel recorded — never guessed from the platform. A `C<n>` in argv beats both, wherever it sits.
def _current_save() -> Path | None:
    if override := os.environ.get("WB_SAVE"):
        return Path(override)
    return Path(path) if (path := reader_settings().get("savePath")) else None


# Each chapter by the hour its save was taken, off `saves/index.json`: what tells the first save after an instant, read once per run.
@cache
def _chapter_hours() -> tuple[tuple[int, float], ...]:
    rows = json.loads(index.read_text()) if (index := SAVES_DIR / "index.json").exists() else []
    return tuple(sorted((row["n"], float(row["world_time"])) for row in rows))


# A chapter save's town zones, read once per run whoever asks: every body that fell before it reads its ground there.
@cache
def _chapter_zones(n: int) -> dict[tuple[int, int], dict]:
    return zone_cities(load_save(SAVES_DIR / f"C{n}" / "map.wbox"))


# When a gone city fell, as the log dates it off the name it bore in chapter `then`, up to chapter `now`: none told where two fell under that name between.
def _city_fall(entity_id: int, then: int, now: int) -> str:
    name = next((city.get("name") for city in load_save(SAVES_DIR / f"C{then}" / "map.wbox").get("cities") or [] if city.get("id") == entity_id), None)
    hours = dict(_chapter_hours())
    falls = [e["date"] for e in log_entries(hours.get(then, 0.0), hours.get(now, float("inf")), event="city_destroyed") if name in (e.get("names") or ())]
    return f" — fell {falls[0]}" if name and len(falls) == 1 else ""


# The history base that holds a save's deaths: the latest chapter's copy for any chapter, the live slot's for a world gone on since.
@cache
def _deaths_base(world_time: float) -> Path:
    last = latest_chapter()
    newer = not last or world_time > float(load_save(SAVES_DIR / f"C{last}" / "map.wbox")["mapStats"].get("world_time") or 0)
    live = _current_save() if newer else None
    return base if live and (base := live.parent / "map_stats.s3db").exists() else HISTORY_S3DB


# The mod's table read once per base and instant, each line as a body's death; a base without it, none — `new.py` refuses a save of the mod's older age.
@cache
def _deaths_until(base: Path, now: float) -> dict[int, dict]:
    try:
        with closing(sqlite3.connect(f"file:{base}?mode=ro", uri=True)) as conn:
            # `blow` came with 1.8.0, `job` 1.10.0, `became` 1.13.0, `sex` 1.15.0, `overgrowth` 1.16.0, the crowns 1.17.0: none off an older table
            kept = {column for _, column, *_ in conn.execute("PRAGMA table_info(FaithfulDeaths)")}
            picked = ", ".join(column if column in kept else f"NULL AS {column}" for column in _DEATH_COLUMNS)
            rows = conn.execute(f"SELECT {picked} FROM FaithfulDeaths WHERE died <= ? ORDER BY died, id", [now + _DEATH_SLACK]).fetchall()
    except sqlite3.Error:  # no table: a base the mod never wrote
        return {}
    deaths, causes = {}, load_data("attack-types.json")  # WB `AttackType` as its counters name it: a type a later game adds, lowercased
    for body, asset, name, lineage, mother, father, born, died, attack, killer, x, y, blow, job, became, sex, overgrowth, crown, killer_crown in rows:
        deaths[body] = {
            "asset_id": asset,
            "became": became,  # the body a metamorphosis put in its place: a metamorphosis's alone
            "blow": blow and causes.get(blow, blow.lower()),  # what struck a body down before it changed: a metamorphosis's alone
            "born": born,
            "cause": causes.get(attack, attack.lower()),
            "died": died,
            "id": body,
            "job": job,  # its post as it fell, in `resolve_profession`'s words — none off a table older than the column
            "killer": killer,
            "killer_kingdom": killer_crown,  # the civilised crown its killer struck for, as WB weighs a war's dead: -1 a beast's, `None` an older row
            "kingdom": crown,  # the civilised crown it served as it fell, likewise
            "name": name or None,
            "overgrowth": overgrowth,  # `age_overgrowth` as it fell, 1 for a body born here: `None` unknown, a row older than the column
            "parents": [parent for parent in (mother, father) if parent and parent != -1],  # WB's -1 for none, as the mod copies it
            "sex": sex and sex.lower(),  # WB `ActorSex` as the mod names it: `male`, `female`, `none` for a body without one
            "subspecies": lineage if lineage and lineage != -1 else None,  # WB's -1 for none, as for the parents
            "x": x,
            "y": y,
        }
    return deaths


# Item base stats + its modifiers' bonuses, floats trimmed to 4 decimals (ints when whole), zeros dropped.
def _equipment_stats(asset_id: str, modifiers: list[str], item_stats: dict, mod_stats: dict) -> dict:
    out = dict((item_stats.get(asset_id) or {}).get("stats") or {})
    for mod in modifiers:
        for k, v in mod_stats.get(mod, {}).items():
            out[k] = out.get(k, 0) + v
    result = {}
    for k, raw in out.items():
        v = (int(rounded) if (rounded := round(raw, 4)).is_integer() else rounded) if isinstance(raw, float) else raw
        if v:
            result[k] = v
    return dict(sorted(result.items()))


# The kin with someone on the ground, by the body's `field`: `pop`/`renown` scoped to who is present; a family's `kills`/`deaths` are WB's, a clan keeps none.
def _kin_leaders(actors: Sequence[dict], kin_by_id: dict, field: str, world_time: float) -> dict:
    members: Counter = Counter()
    renown: Counter = Counter()

    for actor in actors:
        if kin_id := actor.get(field):
            members[kin_id] += 1
            if fame := actor.get("renown"):
                renown[kin_id] += int(fame)

    present = {kid: kin for kid in members if (kin := kin_by_id.get(kid))}
    tallies = {  # measure => value per kin, the eldest founding negated so that every tally reads the same way: the highest takes the place
        "oldest": {kid: -float(k.get("created_time") or 0) for kid, k in present.items()},
        "pop": {kid: members[kid] for kid in present},
        "renown": {kid: renown[kid] for kid in present},
    }
    if field == "family":
        tallies |= {
            "deaths": {kid: int(k.get("total_deaths") or 0) for kid, k in present.items()},
            "kills": {kid: int(k.get("total_kills") or 0) for kid, k in present.items()},
        }
    refs = _leader_refs(tallies, present)
    for ref in refs.get("oldest", ()):  # the sort ran on a negated founding — what a reader wants is the years since
        ref["value"] = entity_age(present[ref["id"]], world_time)
    return refs


# WB `Subspecies.cacheTags` reads a biology's faculties off meta tags, not trait names — a mod's own answers too. `isdisjoint` spares a set built per body.
def _has_meta_tag(subspecies: dict | None, tag: str) -> bool:
    return not _tagged_traits(tag).isdisjoint((subspecies or {}).get("saved_traits") or [])


# The building WB lets nobody in that a body stands at the heart of: on its ground, off its outer ring — inside, as the tale would have it, its rim beside.
def _heart_of(actor: dict, by_tile: Mapping[tuple, dict]) -> dict | None:
    x, y = actor_xy(actor)
    if (
        not (building := by_tile.get((x, y)))
        or is_ruin(building)
        or (spec := load_data("buildings.json").get(building.get("asset_id")) or {}).get("type") not in _WALK_IN_TYPES
    ):
        return None
    bx, by = building_tile(building) or (x, y)
    left, right, top, bottom = spec["fundament"]
    return building if _within_walls(x - bx, left, right) and _within_walls(y - by, bottom, top) else None


# A chapter save's bodies by their crown, read once per run whoever asks.
@cache
def _held_crowns(path: Path) -> dict[int, int | None]:
    return {a["id"]: a.get("civ_kingdom_id") for a in load_save(path).get("actors_data") or []}


# The date Faithful Saves stamped a body joining what its `field` holds, `faithful_<kind>_of` naming which: a stamp left by one it has since left dates nothing.
def _kept_since(actor: dict, field: str, kind: str) -> str | None:
    held, since = actor.get(field), (actor.get("custom_data_float") or {}).get(f"faithful_{kind}_since")
    if held is None or since is None or (actor.get("custom_data_long") or {}).get(f"faithful_{kind}_of") != held:
        return None
    return world_date(since)


# A record's keys in `_natural` order, cached by the keys as built: a whole output repeats a few hundred shapes, sorted once each.
@cache
def _key_order(keys: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sorted(keys, key=_natural))


# The kinds a name stands for in WB, told the way a refusal ends: the one kind whole, or how many and the first, the rest left to `entity_types`.
def _kinds_by(kinds: list[str]) -> str:
    return f"`{kinds[0]}` by it" if len(kinds) == 1 else f"{len(kinds)} kinds by it (`{kinds[0]}`…)"


# Each measure's first place off its tally, as `{id, name, value}` refs — a measure nobody holds drops out, and `emit` a `name` WB never wrote.
def _leader_refs(tallies: dict, records: Mapping) -> dict:
    refs = {}
    for name, values in tallies.items():
        if held := first_place(values, MIN_RANK_PEERS):
            refs[name] = [{"id": key, "name": records[key].get("name"), "value": None if name in _ORDER_ROWS else value} for key, value in held]
    return refs


# A span asked of one tool as if `across` were its option (`world/info.py across C6-C7 metadata`): the line to type instead, `None` where no `across` is.
def _misplaced_across() -> str | None:
    if "across" not in (asked := sys.argv[1:]):
        return None
    words, tool = [word for word in asked if word != "across"], Path(sys.argv[0]).parent.name
    span = [word for word in words if re.fullmatch(r"C\d+-C\d+", word)]
    rest = [word for word in words if word not in span and word != tool]
    return f"`across` is a tool of its own, the tool asked after the span: `tools/across/info.py {' '.join([*span, tool, *rest])}`"


# A cache file's age, 0 for one another tool just swept away: the auditors run side by side, and a `stat` between their `glob` and its sort would raise.
def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return 0.0


# Whether a kind bears the name as whole segments of its id — `windmill` in `windmill_dwarf_0`, `tree` in `jungle_tree`, never `tow` in `watch_tower`.
def _named_by(word: str, kind: str) -> bool:
    return f"_{word}_" in f"_{kind}_"


# A record key as the repo's JSON lint orders it (`json/sort-keys`, natural and case-insensitive): `UFO` among the u's, `mass_2` before `mass_10`.
def _natural(key: str) -> tuple:
    return tuple(int(part) if index % 2 else part for index, part in enumerate(_DIGIT_RUNS.split(key.lower())))


# The standout souls. `hungriest` skips a body with no gut, which carries no `nutrition_max` to fall short of; the combat stats share one pass, that being the cost.
def _person_leaders(actors: Sequence[dict], children: Mapping[int, int], stat_of: Callable[[dict], dict], world_time: float) -> dict:
    by_id = {actor["id"]: actor for actor in actors}
    stats = {aid: stat_of(actor) for aid, actor in by_id.items()}
    births = {aid: counted_birth(a) for aid, a in by_id.items()}
    tallies = {  # measure => value per soul, the four stats as `compute_actor_stats` hands them out — a child's blows already halved there
        **{name: {aid: s.get(name, 0) for aid, s in stats.items()} for name in ("damage_max", "health_max", "intelligence", "speed")},
        "births": {aid: int(a.get("births") or 0) for aid, a in by_id.items()},
        "children": {aid: children.get(aid, 0) for aid in by_id},
        "kills": {aid: int(a.get("kills") or 0) for aid, a in by_id.items()},
        "level": {aid: int(a.get("level") or 0) for aid, a in by_id.items()},
        "money": {aid: int(a.get("money") or 0) for aid, a in by_id.items()},
        "oldest": {aid: -born for aid, born in births.items()},
        "renown": {aid: int(a.get("renown") or 0) for aid, a in by_id.items()},
        "youngest": births,
    }
    # By share of each body's own cap, as WB's `isHungry` reads it: a stomach `big_stomach` widened, half empty, is hungrier than a narrow one a little lower.
    if eaters := {aid: -int(by_id[aid].get("nutrition") or 0) / s["nutrition_max"] for aid, s in stats.items() if "nutrition_max" in s}:
        tallies["hungriest"] = eaters

    refs = _leader_refs(tallies, by_id)
    for row in ("oldest", "youngest"):  # both sort on a birth, the one negated: each holder shows the years its fiche would give
        for ref in refs.get(row, ()):
            ref["value"] = actor_age(by_id[ref["id"]], world_time)
    for ref in refs.get("hungriest", ()):  # the share of its own cap a belly still carries, as a fiche reads it — WB bites at half or less
        ref["value"] = round(-eaters[ref["id"]] * 100)
    return refs


# A call refused as a whole, every tool's alike: what is wrong — a misplaced `across` first —, then where its syntax and each option are told.
def _refuse(message: str, tool: str) -> NoReturn:
    print(f"✗ {_misplaced_across() or message} — `--help` for its syntax, `gloss {tool}` for each option", file=sys.stderr)
    sys.exit(2)


# The field a list of rows is matched by across two chapters, if every row carries one: an island's or a site's `id`, a biome's name. `None`: compared whole.
def _row_identity(rows: list) -> str | None:
    return next((key for key in _IDENTITIES if rows and all(isinstance(row, dict) and key in row for row in rows)), None)


# A save's cache slot, keyed on `mtime+size`: a chapter's `map.wbox` never moves, so its slot holds for the world's life. `None` where the file is gone.
def _save_cache_key(path: Path | str) -> str | None:
    try:
        stat = Path(path).stat()
    except OSError:
        return None
    return f"{int(stat.st_mtime)}_{stat.st_size}"


def _save_cache_name(path: Path) -> str:
    return f"save_v1_{_save_cache_key(path)}.pkl"


# The bodies a town drew — joined, moved in, called by its fire — less those who walked out; its founder, whom WB's `joinCity` counts as joined, no settler.
def _settlers_won(city: dict) -> int:
    joined = int(city.get("joined") or 0)
    founder = int(city.get("founder_id") is not None and joined > 0)
    return joined - founder + int(city.get("moved") or 0) + int(city.get("migrated") or 0) - int(city.get("left") or 0)


# Drop `None`, `[]` and `{}` from a nested JSON-like structure — chronicler tokens optimisation. `0`/`""`/`False` are preserved (semantically meaningful values).
def _strip_none(value: object) -> object:
    if isinstance(value, dict):
        return {k: stripped for k, v in value.items() if (stripped := _strip_none(v)) not in _EMPTY_VALUES}
    if isinstance(value, list):
        return [stripped for v in value if (stripped := _strip_none(v)) not in _EMPTY_VALUES]
    return value


# What became of the bodies a gone thing had when last seen, in `then`: gone is not dead — a family down to one dissolves under a body that lives on.
def _survivors(collection: str, entity_id: int, then: int, now: int) -> str:
    link, path = _BODY_LINKS.get(collection), SAVES_DIR / f"C{now}" / "map.wbox"
    if not link or not path.exists():
        return ""
    had = {a["id"] for a in load_save(SAVES_DIR / f"C{then}" / "map.wbox").get("actors_data") or [] if a.get(link) == entity_id and not is_boat(a)}
    if not had:
        return ""
    alive = [named_body(a) for a in load_save(path).get("actors_data") or [] if a["id"] in had]
    names = f": {', '.join(alive)}" if 0 < (left := len(alive)) <= _SURVIVORS_NAMED else ""
    return f" — {left or 'none'} of the {len(had)} {'body' if len(had) == 1 else 'bodies'} it had then still live{'s' if left < 2 else ''}{names}"


@cache
def _tagged_traits(tag: str) -> frozenset[str]:
    return frozenset(name for name, spec in load_data("subspecies-traits.json").items() if tag in (spec.get("tags") or []))


# A tally line cut into its counts, `{kind: n}` — `2 mushroom_white | 1 mushroom_green`, `7.5% · 19320 permafrost` (share: `pct`); `None` if a part is no count.
def _tally(text: str) -> dict[str, float] | None:
    parts = {}
    for part in _TALLY_PARTS.split(text) if text else ():  # no line at all: nothing counted there
        value, _, kind = part.partition(" ")
        try:
            parts[{"body": "bodies"}.get(kind, kind) or "pct"] = float(value.removesuffix("%"))  # `1 body` and `2 bodies` one count
        except ValueError:
            return None
    return {kind: int(n) if n.is_integer() else n for kind, n in parts.items()}


# Every tile an output names, one `at` where it rode as `x` and `y`: the `x,y` that `tiles` and `--to` take — a box, its two corners. `render` sorts the keys.
def _tiled(value: object) -> object:
    if isinstance(value, list):
        return [_tiled(v) for v in value]
    if not isinstance(value, dict):
        return value
    tiled = {k: _tiled(v) for k, v in value.items()}
    if isinstance(box := tiled.get("bounds"), dict) and set(box) == {"x", "y"}:  # south-west, then north-east
        (west, east), (south, north) = box["x"], box["y"]
        tiled["bounds"] = f"{tile_text(west, south)} {tile_text(east, north)}"
    if not (isinstance(x := tiled.get("x"), int) and isinstance(y := tiled.get("y"), int)):
        return tiled
    return {**{key: v for key, v in tiled.items() if key not in ("x", "y")}, "at": tile_text(x, y)}


# The wars a save holds that ended with a winner: war id => the winning crown and when it ended.
def _wars_won_in(save: dict) -> dict[int, tuple[int, float]]:
    won = {}
    for war in save.get("wars") or []:
        side = _WINNER_SIDE.get(war.get("winner"))
        if side and (crown := war.get(side)) is not None and war.get("died_time"):
            won[war["id"]] = (crown, float(war["died_time"]))
    return won


# Whether a tile, by its offset from the building's own along one axis, lies off the ring of its ground — a span under three having none, its middle instead.
def _within_walls(offset: int, low: int, high: int) -> bool:
    return -low < offset < high if low + high >= 2 else abs(offset - (high - low) / 2) <= 0.5


# Every war any chapter save held that ended with a winner: WB keeps 20 wars and drops the oldest ended ones, so a save alone forgets old victories.
@cache
def _won_wars() -> dict[int, tuple[int, float]]:
    saves = [path for n in range(1, latest_chapter() + 1) if (path := SAVES_DIR / f"C{n}" / "map.wbox").exists()]
    return pickle_cached("won_wars", saves[-1], lambda: {war: won for path in saves for war, won in _wars_won_in(load_save(path)).items()}) if saves else {}


# Orphan slots go — a chapter's save never changes, where the live one mints a fresh key at every in-game save. `_CACHE_KEEP` then caps what survives, newest first.
def _write_save_cache(cache_file: Path, save: dict) -> None:
    _CACHE_DIR.mkdir(exist_ok=True)
    with cache_file.open("wb") as f:
        pickle.dump(save, f, protocol=5)
    live = _current_save()
    claimed = {_save_cache_name(p) for p in ([live] if live else []) + list(SAVES_DIR.glob("C*/map.wbox"))}
    cached = list(_CACHE_DIR.glob("save_v1_*.pkl"))
    kept = sorted((f for f in cached if f.name in claimed), key=_mtime, reverse=True)
    for doomed in [f for f in cached if f.name not in claimed] + kept[_CACHE_KEEP:]:
        doomed.unlink(missing_ok=True)


# Why no record answers an id in this chapter, off the others: dead as the register says, gone since the last one it stood in, not born yet, or never handed out.
def absent_entity(
    tool: str, collection: str, entity_id: int, chapter: str | None, match: Callable[[dict], bool] | None = None, noun: str = "", aim: str = ""
) -> str:
    last = latest_chapter()
    here = int(chapter[1:]) if chapter else last + 1

    # Whether the id stood in chapter `n`'s save, as `match` narrows it — a body, not a hull.
    def stood(n: int) -> bool:
        path = SAVES_DIR / f"C{n}" / "map.wbox"
        return path.exists() and any(e.get("id") == entity_id and (match is None or match(e)) for e in load_save(path).get(collection) or [])

    noun = noun or tool
    deaths = kept_deaths(load_save(SAVES_DIR / chapter / "map.wbox" if chapter else live_save())) if collection == "actors_data" else {}
    if (dead := deaths.get(entity_id)) and (match is None or match(dead)):  # the register's own: its death told, its sheet one call away
        fell = f"; where it fell: `{aim} {tile_text(dead['x'], dead['y'])}`" if aim else ""  # an aim at the dead handed to its last tile, never taken there unasked
        return f"✗ {noun} {entity_id} died {world_date(dead['died'])} ({dead['cause']}) — `actor/info.py {entity_id}` tells its death{fell}"
    seen = [n for n in range(1, last + 1) if n != here and stood(n)]
    where = f"C{here}" if chapter else "the live save"
    if before := [n for n in seen if n < here]:
        gone = f"✗ {noun} {entity_id} is gone by {where} — last seen in C{before[-1]}: `{tool}/info.py {entity_id} C{before[-1]}`"
        fall = _city_fall(entity_id, before[-1], here) if collection == "cities" else ""
        return gone + fall + _survivors(collection, entity_id, before[-1], here)
    if seen:
        return f"✗ {noun} {entity_id} is not there yet in {where} — first seen in C{seen[0]}: `{tool}/info.py {entity_id} C{seen[0]}`"
    # In no save, yet an id WB did hand out: what bore it came and went between two chapters — never a body, whose death the register keeps.
    counter, saves = _ID_COUNTERS.get(collection), [(n, path) for n in range(1, last + 1) if (path := SAVES_DIR / f"C{n}" / "map.wbox").exists()]
    handed = (n for n, path in saves if 0 < entity_id < int(load_save(path)["mapStats"].get(counter or "") or 1))
    if counter and collection != "actors_data" and (by := next(handed, None)):
        span = f"between C{by - 1} and C{by}" if by > 1 else f"before C{by}"
        return f"✗ {noun} {entity_id} came and went {span} — no chapter saw it, and WB keeps nothing of what is gone"
    return f"✗ unknown {noun}: {entity_id}"


# The age a body reads in-game, and the one every threshold is judged on: WB `ActorData.getAge`, its whole years here plus its `age_overgrowth`.
def actor_age(actor: dict, world_time: float) -> int:
    return entity_age(actor, world_time) + overgrowth(actor)


# A body's tile, soul or hull. WB omits a zero at save time, one coordinate at a time: a body on the first row writes an `x` and no `y`, as a zone does.
def actor_xy(actor: dict) -> tuple[int, int]:
    return actor.get("x", 0), actor.get("y", 0)


# A body as `entity_ref` names it, a dead one by the register's name: a killer or a parent the save no longer holds still has one.
def alive_or_dead_ref(body_id: int | None, by_id: dict, deaths: dict[int, dict]) -> dict | None:
    return None if body_id is None else entity_ref(body_id, by_id) or {"id": body_id, "name": (deaths.get(body_id) or {}).get("name")}


# argparse's refusals, marked as every script's are (a bare `usage:`/`error:` reads unflagged), and no abbreviation: `--lim` would run as `--limit`.
def arg_parser(prog: str, taken: str = "", gloss: str = "") -> argparse.ArgumentParser:
    gloss = gloss or prog.partition("/")[0]  # the tool's own, unless a part of it glosses its options apart: `actor.roster`
    # A width said: left to the terminal, argparse loads `shutil` and three compressors to measure it, at the first `add_argument` of every run.
    parser = argparse.ArgumentParser(prog=prog, formatter_class=partial(argparse.HelpFormatter, width=_HELP_WIDTH), add_help=False, allow_abbrev=False)
    parser.add_argument("-h", "--help", action=_Syntax, nargs=0, const=(taken, gloss), default=argparse.SUPPRESS)
    parser.error = lambda message: _refuse(message, gloss)
    return parser


# Every kind the save holds, by the family `entity_types` files it in: bodies apart, and a building by `building_family`.
def asset_families(save: dict) -> dict[str, Counter]:
    families: defaultdict[str, Counter] = defaultdict(Counter, actors=Counter(a["asset_id"] for a in save.get("actors_data") or [] if a.get("asset_id")))
    for building in save.get("buildings") or []:
        if (asset := building.get("asset_id")) and not is_ruin(building):  # a ruin is no longer the kind it was
            families[building_family(asset)][asset] += 1
    return {family: counts for family, counts in families.items() if counts}


# The asset ids a comma list of kinds, families, resources and names stands for — all but a kind, only those this save carries. A kind here wins its own name.
def asset_kinds(families: dict[str, Counter], words: str) -> set[str]:
    here, kinds = {kind for counts in families.values() for kind in counts}, set[str]()
    for word in words.split(","):
        if word == HOMES:  # every roof a soul may sleep under (`housing_slots`), houses, tents and halls alike: no family WB names
            kinds |= {kind for kind in here if (load_data("buildings.json").get(kind) or {}).get("housing_slots")}
            continue
        if word in families:
            kinds |= families[word].keys()
        elif word in here:
            kinds.add(word)
        else:  # a resource's sources here, else every kind here that bears the name (`windmill`, `house_dwarf`), else the word itself, to be refused
            kinds |= resource_sources(word) & here or {kind for kind in here if _named_by(word, kind)} or {word}
    return kinds


# A named set of WB asset ids (`food`, `ranged`) from `datas/asset-sets.json`. A cached function, not a constant: `load_data` is defined below.
@cache
def asset_set(name: str) -> frozenset[str]:
    return frozenset(load_data("asset-sets.json").get(name) or ())


# Every record of the kinds asked, with its tile — bodies and buildings alike, WB's omitted zero read as 0, the unsited left out.
# `footprint` gives a building once per tile of its ground, for a walk to reach its nearest: a list of places keeps it to its own.
def asset_sites(save: dict, kinds: Collection[str], *, footprint: bool = False) -> list[tuple[dict, tuple[int, int]]]:
    bodies = [(record, actor_xy(record)) for record in save.get("actors_data") or [] if record.get("asset_id") in kinds]
    built = [record for record in save.get("buildings") or [] if record.get("asset_id") in kinds and not is_ruin(record)]
    if footprint:
        return bodies + [(record, tile) for record in built for tile in building_footprint(record)]
    return bodies + [(record, tile) for record in built if (tile := building_tile(record)) is not None]


# The bearing as a compass point in WB's axes, y growing north: one wind or two, never a third, and none for a body on the very tile.
def bearing(dx: int, dy: int) -> str | None:
    if not dx and not dy:
        return None
    north_south, east_west = ("N" if dy > 0 else "S"), ("E" if dx > 0 else "W")
    if abs(dy) < _DOMINANT_AXIS * abs(dx):
        return east_west
    if abs(dx) < _DOMINANT_AXIS * abs(dy):
        return north_south
    return north_south + east_west


# What `datas/biomes.json` says of a biome, whichever of WB's two spellings it is asked under — `{}` for a tile that carries none.
def biome_lore(biome_id: str | None) -> dict:
    if not biome_id:  # a tile carrying no biome, and the one lookup that would otherwise take `None` for a key
        return {}
    return load_data("biomes.json").get(_BIOME_ALIASES.get(biome_id, biome_id)) or {}


# A body's blood by id, each tie its nearest, off `parents_by_body`: what `actor … kin` lists and what a plate tied to the favourite wears in the reader.
def blood_ties(body: int, born_of: Mapping[int, frozenset[int]]) -> dict[int, str]:
    children_of: defaultdict[int, set[int]] = defaultdict(set)
    for child, parents in born_of.items():
        for parent in parents:
            children_of[parent].add(child)

    def offspring(bodies: Collection[int]) -> set[int]:
        return {child for one in bodies for child in children_of[one]}

    def siblings(one: int) -> set[int]:  # a half-sibling too: one parent shared
        return offspring(born_of.get(one, frozenset())) - {one}

    parents, children, kin = born_of.get(body, frozenset()), children_of[body], siblings(body)
    aunts = {aunt for parent in parents for aunt in siblings(parent)}
    rings = (  # nearest first, so a body tied twice — a cousin who is also a niece — keeps the closer
        ("parent", parents),
        ("child", children),
        ("sibling", {one for one in kin if born_of.get(one) == parents}),
        ("half_sibling", kin),
        ("grandparent", {grand for parent in parents for grand in born_of.get(parent, ())}),
        ("grandchild", offspring(children)),
        ("aunt_uncle", aunts),
        ("niece_nephew", offspring(kin)),
        ("cousin", offspring(aunts)),
    )
    ties: dict[int, str] = {}
    for tie, bodies in rings:
        for one in bodies - {body}:
            ties.setdefault(one, tie)
    return ties


# A body as a tool aims at it, `actor:42`. `None` for no body; a bare number names nothing, and says so.
def body_ref(value: str) -> int | None:
    if value.isdigit():
        raise argparse.ArgumentTypeError(f"`{value}` names nothing — a body is `actor:{value}`")
    return ref[1] if (ref := id_ref(value)) and ref[0] == "actor" else None


# Books sit in a settlement's hall (`buildings[].books.list_books`), so their holder is that city and its crown. Memoised: a `full` run asks twice, 15 k rows each.
def books_held(save: dict) -> tuple[Counter, Counter, dict[int, int]]:
    if _books_memo[0] is save:
        return _books_memo[1]
    kingdom_of_city = {c["id"]: c.get("kingdomID") for c in save.get("cities") or []}
    by_city: Counter = Counter()
    by_kingdom: Counter = Counter()
    city_of_book: dict[int, int] = {}
    for building in save.get("buildings") or []:
        shelved = ((building.get("books") or {}).get("list_books")) or []
        if not shelved or (cid := building.get("cityID")) is None:
            continue
        by_city[cid] += len(shelved)
        for book_id in shelved:
            city_of_book[book_id] = cid
        if (kid := kingdom_of_city.get(cid)) is not None:
            by_kingdom[kid] += len(shelved)
    _books_memo[0], _books_memo[1] = save, (by_city, by_kingdom, city_of_book)
    return by_city, by_kingdom, city_of_book


# How a lineage breeds: `mate`, `alone` (fission, spores…) or `None` — WB grants each breeding by its trait (`addReproduction`), so without one it never breeds.
def breeding_mode(traits: Collection[str]) -> str | None:
    modes = _breedings(traits)
    return "mate" if modes & _MATE_BREEDINGS else "alone" if modes else None


# Summarised, a trait keeps its id and the one field the caller weighs it on — a creature's carries both, sorted on its group where graded on its rarity.
def build_trait_ids(trait_ids: list[str], traits_data: dict, key: str) -> dict | list[str]:
    entries = {tid: traits_data.get(tid) or {} for tid in trait_ids or []}
    weighed = {tid: tag for tid, entry in sorted(entries.items()) if (tag := entry.get(key))}
    return weighed or sorted(entries)


# Trait entries with their stats, WB's English `name` and whichever narrative field the library carries: a group everywhere, a rarity on a creature's. Sorted by id.
def build_trait_list(trait_ids: list[str], traits_data: dict) -> list[dict]:
    out = []
    for tid in trait_ids or []:
        entry = traits_data.get(tid) or {}
        item: dict = {"id": tid, "stats": entry.get("stats") or {}}
        for key in ("description", "flavor", "group", "name", "rarity", "tags"):
            if key in entry:
                item[key] = entry[key]
        out.append(item)  # keys left as inserted: `render` sorts every record-shaped dict on the way out, so ordering them here would be sorting twice
    return sorted(out, key=lambda t: t["id"])


# The built structure a body stands at: within a tile of its ground, the nearest first, the body's own roof before another as near.
def building_at(actor: dict, by_tile: Mapping[tuple, dict]) -> dict | None:
    x, y = actor_xy(actor)
    home = actor.get("homeBuildingID")
    near = [(dx * dx + dy * dy, b["id"] != home, b["id"], b) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (b := by_tile.get((x + dx, y + dy)))]
    return min(near, key=lambda found: found[:3])[3] if near else None


# The family `entity_types` files a building in: civic `buildings`, the built kinds the manifest never declared among them, else WB's own category, strays `other`.
@cache
def building_family(asset: str) -> str:
    return "buildings" if asset in civic_building_ids() else (load_data("buildings.json").get(asset) or {}).get("category") or "other"


# The tiles a building covers, per WB `Building::fillTiles`: its own tile widened by its model's `fundament`, `[left, right, top, bottom]`.
def building_footprint(building: dict) -> list[tuple[int, int]]:
    if (tile := building_tile(building)) is None:
        return []
    x, y = tile
    left, right, top, bottom = (load_data("buildings.json").get(building.get("asset_id")) or {}).get("fundament") or (0, 0, 0, 0)
    return [(x + dx, y + dy) for dx in range(-left, right + 1) for dy in range(-bottom, top + 1)]


# A building's tile. WB omits a zero at save time, so a lone missing coordinate reads 0 — the first row writes no `mainY` — and neither written leaves it unsited.
def building_tile(building: dict) -> tuple[int, int] | None:
    x, y = building.get("mainX"), building.get("mainY")
    return None if x is None and y is None else (x or 0, y or 0)  # WB writes both as ints, so no `int()` to pay on every building of the world


# Built structures by every tile of their ground, ruins kept to stand beside, never in. Nature files under `buildings` too: nobody stands at a field as at a fire.
def built_by_tile(save: dict) -> dict[tuple, dict]:
    civic = civic_building_ids()  # hoisted out of the comprehension, where the call stood once per building of the world
    return {tile: b for b in save.get("buildings") or [] if b.get("asset_id") in civic for tile in building_footprint(b)}


# The bodies leading an army, by WB's `id_captain`: no `profession` int names them. Read once a save, a roster asking it per soul.
def captain_ids(save: dict) -> set[int]:
    if _captains_memo[0] is not save:
        _captains_memo[0], _captains_memo[1] = save, {c for army in save.get("armies") or [] if (c := army.get("id_captain"))}
    return _captains_memo[1]


# The fewest characters chapter `n` holds, off its own save: a world where no thinking soul stands, at its start or after the last, has less to tell.
def chapter_floor(n: int) -> int:
    if not (path := SAVES_DIR / f"C{n}" / "map.wbox").exists():
        return _CHAPTER_FLOOR
    return _CHAPTER_FLOOR if thinking_souls(load_save(path)) else _THOUGHTLESS_FLOOR


# A chapter's length as its bounds count it, `COUNTED_AS`: what a reader reads, its tables' frame and its blanks no more than a tag's markup.
def chapter_length(text: str) -> int:
    return sum(not c.isspace() for c in _MARKDOWN_MARKS.sub(" ", unmarked(text)))


# The world's hour as chapter `n` archived it, `None` where its save is gone: read off the save itself, the one record no script rewrites after the fact.
def chapter_world_time(n: int) -> float | None:
    path = SAVES_DIR / f"C{n}" / "map.wbox"
    return rounded_world_time(load_save(path).get("mapStats") or {}) if path.exists() else None


# Living children per parent, counted off `parent_id_1`/`parent_id_2`. World-wide on purpose — a parent's brood is theirs wherever it settled.
def children_by_id(save: dict) -> Counter:
    tally: Counter = Counter()
    for actor in save.get("actors_data") or []:  # both fields spelled out: a pair built per actor to be walked twice costs more than the second test
        if parent := actor.get("parent_id_1"):
            tally[parent] += 1
        if parent := actor.get("parent_id_2"):
            tally[parent] += 1
    return tally


# Git on the chronicle's own record, `saves/` — a repo of its own, which the code's ignores. Exit 127 where no git runs, as a shell says it: callers do without.
def chronicle_git(*args: str) -> subprocess.CompletedProcess:
    command = ["git", "-C", str(SAVES_DIR), "-c", "user.name=chronicler", "-c", "user.email=chronicler@localhost", *args]
    try:
        return subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return subprocess.CompletedProcess(command, 127, "", "")


# The tiles `chunks_apart` holds close to one, `x0, y0, x1, y1` bounds included: its chunk and the eight round it, unclipped to the map.
def chunk_window(x: int, y: int) -> tuple[int, int, int, int]:
    cx, cy = x // _CHUNK_TILES, y // _CHUNK_TILES
    return (cx - 1) * _CHUNK_TILES, (cy - 1) * _CHUNK_TILES, (cx + 2) * _CHUNK_TILES - 1, (cy + 2) * _CHUNK_TILES - 1


# How many chunks lie between two tiles, 0 in the same one: WB's rules look « nearby » by chunk, a body's own and those round it (`Finder.getUnitsFromChunk`).
def chunks_apart(ax: int, ay: int, bx: int, by: int) -> int:
    return max(abs(ax // _CHUNK_TILES - bx // _CHUNK_TILES), abs(ay // _CHUNK_TILES - by // _CHUNK_TILES))


# WB's own anchor for a town (`updateCityCenter`), so what sites one and what distances aim at: the zone centre closest to their average, nudged 2 tiles north.
def city_centre(city: dict) -> tuple[int, int] | None:
    zones = [(zx * ZONE_TILES + ZONE_TILES // 2, zy * ZONE_TILES + ZONE_TILES // 2) for zx, zy in map(zone_xy, city.get("zones") or [])]
    if not zones:
        return None
    mean_x, mean_y = (sum(c) / len(zones) for c in zip(*zones, strict=True))
    closest = min(zones, key=lambda z: (z[0] - mean_x) ** 2 + (z[1] - mean_y) ** 2)
    return closest[0], closest[1] + 2


# `{name: {city id: value}}` — most transposed from the kingdom, the rest village-only. Exported: `city/info.py` surfaces the ones nothing else covers.
def city_score_dimensions(save: dict) -> dict[str, dict]:
    cities = save.get("cities") or []
    civic = civic_building_ids()
    elite: Counter = Counter()  # the four per-inhabitant tallies, gathered in one pass rather than by re-walking per-city actor lists
    money: Counter = Counter()
    population: Counter = Counter()
    warriors: Counter = Counter()

    # Guarded rather than summed blind: three of these four are zero on most actors, and a `+= 0` still costs a hash and a store. Absent reads back as 0 anyway.
    for actor in save.get("actors_data") or []:
        if (cid := actor.get("cityID")) is None or is_boat(actor):
            continue
        population[cid] += 1
        if renown := actor.get("renown"):
            elite[cid] += renown
        if coins := actor.get("money"):
            money[cid] += coins
        if actor.get("profession") == PROFESSION_WARRIOR:
            warriors[cid] += 1

    buildings: Counter = Counter()  # civic only — `save.buildings` is mostly flora and ore, which would drown the tally
    gold: Counter = Counter()

    for building in save.get("buildings") or []:
        if (cid := building.get("cityID")) is None or is_ruin(building):  # a ruin keeps its town's id, which lists it no more
            continue
        if building.get("asset_id") in civic:
            buildings[cid] += 1
        if stock := building.get("resources"):  # a handful of buildings hold one, so gating the walk beats spending an `or {}` on every wall and tree
            for resource in stock.get("saved_resources") or []:
                if resource.get("id") == "gold":
                    gold[cid] += resource.get("amount", 0)

    return {
        # Net settlers won over: `joined` had no city, `moved` came from another, `left` walked out. `migrated` is out — a world law spawns those outright.
        "attractivity": {c["id"]: _settlers_won(c) for c in cities},
        "book_reach": _book_reach(save, "author_city_id", {c["id"] for c in cities}, lambda cid: cid),  # a city shelves its own, so the holder is the owner
        "buildings": buildings,
        "elite": elite,  # the renown of its inhabitants — who lives there, where `renown` below is what the city itself achieved
        # Racked gear, counted apart from `wealth`: nearly orthogonal to the other nine (−0.21 with `warriors`, 0.16 with `wealth`), so it earns its own rank.
        "equipment": {c["id"]: sum(len((c.get("equipment") or {}).get(f) or []) for f in EQUIPMENT_RACKS.values()) for c in cities},
        "kills": {c["id"]: c.get("total_kills", 0) for c in cities},
        "pop": population,
        "renown": {c["id"]: c.get("renown", 0) for c in cities},
        "territory": {c["id"]: len(c.get("zones") or []) for c in cities},
        "warriors": warriors,
        "wealth": {c["id"]: money[c["id"]] + gold[c["id"]] for c in cities},
    }


# Built structures (a `civ_*` category in `datas/buildings.json`), nature excluded — plus the `fishing_docks_*` that manifest omits, derived from `docks_*`.
@cache
def civic_building_ids() -> frozenset[str]:
    listed = {asset for asset, spec in load_data("buildings.json").items() if spec["category"].startswith("civ_")}
    return frozenset(listed | {f"fishing_{asset}" for asset in listed if asset.startswith("docks_")})


# Standard competition rank (1,2,2,4) among `peers`, the entity among them: top 3 only, a metric at 0 or at its floor skipped, the key order left to `render`.
def competition_ranks(entity: dict, peers: list, getters: dict) -> dict:
    if len(peers) < MIN_RANK_PEERS:  # one guard for all eleven ranked blocks: each of them reaches its podium through here
        return {}
    ranks = {}
    for stat, getter in getters.items():
        own = getter(entity)
        if own == 0 or (stat in _RANK_FLOORS and own <= _RANK_FLOORS[stat]):
            continue
        # Stopped at the body that puts the entity off the podium: past there the place is never printed, so weighing the rest of the field buys nothing.
        ahead = tied = 0
        for peer in peers:
            if (value := getter(peer)) > own:
                ahead += 1
                if ahead == PODIUM_PLACES:
                    break
            elif value == own:
                tied += 1
        # A place held by more than half the field marks the field, not the entity — the rule `first_place` holds the podiums of `leaders` to.
        if ahead < PODIUM_PLACES and tied * 2 <= len(peers):
            ranks[stat] = ahead + 1
    return ranks


# The birth WB counts a body's age from: a migrant comes with years already told (`age_overgrowth`), the elder of one who set foot here long before.
def counted_birth(actor: dict) -> float:
    return float(actor.get("created_time") or 0) - (overgrowth(actor) - 1) * UNITS_PER_YEAR


# Each body's work: the world's items by their maker (`creator_id`), those still standing — what `actor … ranks` and `actor --roster` count alike.
def crafted_counts(items_by_id: dict) -> Counter:
    return Counter(maker for item in items_by_id.values() if (maker := item.get("creator_id")))


# The crowns a dead body and its killer fought for as it fell, -1 for none: the registry's own, else as `crowns_served` last saw them.
def crowns_at_death(dead: dict, crowns: Callable[[int | None], int | None]) -> tuple[int | None, int | None]:
    own, theirs = dead["kingdom"], dead["killer_kingdom"]
    return crowns(dead["id"]) if own is None else own, crowns(dead["killer"]) if theirs is None else theirs


# The crowns by id as the save and WB's own fallen-crown table name them: the dead kept, whom no save carries any more.
def crowns_named(save: dict) -> dict[int, dict]:
    try:
        with closing(sqlite3.connect(f"file:{HISTORY_S3DB}?mode=ro", uri=True)) as conn:
            fallen = {crown: {"name": name} for crown, name in conn.execute("SELECT id, name FROM KingdomData WHERE died_time IS NOT NULL")}
    except sqlite3.Error:  # no copy yet: the save's own crowns alone
        fallen = {}
    return fallen | index_by_id(save.get("kingdoms") or [])


# Whose crown a body served, alive or dead: its own field, a king's or a town head's succession, else the last chapter save that held it alive — `None` unknown.
def crowns_served(save: dict, upto: int) -> Callable[[int | None], int | None]:
    alive = {a["id"]: a.get("civ_kingdom_id") for a in save.get("actors_data") or []}
    served = {ruler["id"]: k["id"] for k in save.get("kingdoms") or [] for ruler in k.get("past_rulers") or []}
    served |= {ruler["id"]: c.get("kingdomID") for c in save.get("cities") or [] if c.get("kingdomID") for ruler in c.get("past_rulers") or []}

    @cache
    def crown(body: int | None) -> int | None:
        if body is None:
            return None
        if (kid := alive.get(body) or served.get(body)) is not None:
            return kid
        for n in range(upto, 0, -1):  # the dead before, as the latest save to hold them alive knew them
            if (path := SAVES_DIR / f"C{n}" / "map.wbox").exists() and (held := _held_crowns(path).get(body)) is not None:
                return held
        return None

    return crown


# A date's span of world time, a year `y2` or a month `"y2 m12"` as every output dates one, with its words in that form.
def date_span(value: str) -> tuple[str, float, float]:
    found = re.fullmatch(r"y(\d+)(?: ?m(\d+))?", value.strip())  # `y2m12` as well: the space is the date's form, never the asker's burden
    if not found or (year := int(found[1])) < 1 or not 1 <= (month := int(found[2] or 1)) <= 12:
        raise argparse.ArgumentTypeError(f'`{value}` is no date — a year `y2`, a month `"y2 m12"`')
    start = (year - 1) * UNITS_PER_YEAR + (month - 1) * UNITS_PER_MONTH
    return f"y{year} m{month}" if found[2] else f"y{year}", start, start + (UNITS_PER_MONTH if found[2] else UNITS_PER_YEAR)


# Deaths by cause as WB keeps them, a `deaths_<cause>` field each, none at nought — WB's `natural` told `old_age`, as `world` and `history` tell it.
def death_causes(record: dict) -> dict[str, int]:
    return {"old_age" if (cause := k.removeprefix("deaths_")) == "natural" else cause: v for k, v in record.items() if k.startswith("deaths_") and v}


# A volcano or geyser asleep: WB `BuildingEffectSpawnDrop.update` spawns nothing under `stop_spawn_drops` — set by cold, flipped by lightning (`gloss`).
def dormant(site: dict) -> bool | None:
    return "stop_spawn_drops" in (site.get("custom_data_flags") or ()) or None


# One block the command named (a section, `--to`, a tile) comes bare, its key only repeating the question; several named stay keyed, even one left empty.
def emit(out: dict | list) -> None:
    asked = {token.lstrip("-") for arg in sys.argv[1:] for token in (arg, *arg.split(","))}
    asked |= {"islets"} if "islet" in asked else set()  # `land_arg`'s singular names the block its plural keys
    asked |= {str(ref[1]) for token in asked if (ref := id_ref(token)) and ref[0] == "land"}  # `--filter land:23` names the land its block keys `23`
    raw, value = out, _tiled(_strip_none(out))
    if isinstance(value, dict):  # a shelf, a rack or a fleet counted at nought says nothing in a sheet: only the section asked by its name still answers 0
        value = {key: block for key, block in value.items() if block != {"total": 0} or key in asked}
    # Weighed level by level on what was asked, not on what is left: under a tile, a section gone empty must not strip its neighbour of its name.
    shown = None  # the block a bare answer is: its order, `taxonomy` from the kingdom down, survives the unwrapping
    while isinstance(value, dict) and len(value) == 1 and (key := next(iter(value))) in asked and sum(name in asked for name in raw) == 1:
        raw, value, shown = raw[key], value[key], key
    print(render(value, key=shown))


# Years a record has behind it — a city, a crown, a clan, a family, a roof. Only a body counts the year it is in, and `actor_age` adds that one.
def entity_age(record: dict, world_time: float) -> int:
    return years_since(record.get("created_time") or 0, world_time)


# The month WB set a record on the map, as `born` dates a body: `age` counts whole years, and two of one year need telling apart.
def entity_born(record: dict) -> str:
    return world_date(float(record.get("created_time") or 0))


# `{id, name}` ref or `None` — the name feeds the narration, the id a follow-up query; an unnamed entity keeps the id and loses the key, having nothing to quote.
def entity_ref(entity_id: int | None, by_id: dict) -> dict | None:
    entity = by_id.get(entity_id) if entity_id is not None else None
    return None if entity is None else {"id": entity_id, "name": entity.get("name")}


# One equipped-or-racked item as both tiers report it: provenance (`by`/`from`/`made`), wear, kills, and its stats already folded with the modifiers' bonuses.
def equipment_entry(item: dict, item_stats: dict, mod_stats: dict, described: bool = False) -> dict:
    mods = sorted(item.get("modifiers") or [])
    asset_id = item["asset_id"]
    return {
        "asset_id": asset_id,
        "by": item.get("by"),
        "durability": item.get("durability"),
        "from": item.get("from"),
        "id": item["id"],
        "kills": item.get("kills") or None,  # a nought goes with the blanks around it: `_strip_none` drops `None`, never 0
        "made": entity_born(item) if item.get("created_time") is not None else None,  # its month, where WB says « created N years ago »: a birth to set it against
        "modifiers": mods,
        "name": item.get("name"),
        "rarity": equipment_rarity(mods),
        "stats": _equipment_stats(asset_id, mods, item_stats, mod_stats),
        # chronicler-only, and only where the piece is the subject: a rack repeats one model four times, where a carried weapon characterises its bearer.
        **({"description": (item_stats.get(asset_id) or {}).get("description")} if described else {}),
    }


# Rarity = the highest numbered suffix among an item's modifiers (`…_5` ⇒ Legendary) — mirrors WB's enchant tiers.
def equipment_rarity(modifiers: list[str]) -> str:
    max_level = max((int(m.group(1)) for m in (_LEVEL_RE.search(x) for x in modifiers) if m), default=0)
    if max_level >= 5:
        return "Legendary"
    if max_level >= 4:
        return "Epic"
    if max_level >= 3:
        return "Rare"
    return "Normal"


# Whether a lineage can ever bear: a breeding trait first, WB granting none without, and for spores the meal they wait on.
def fertile(subspecies: dict | None) -> bool:
    return breeding_mode((subspecies or {}).get("saved_traits") or ()) is not None and not spores_unfed(subspecies)


# A tally's first place, ex æquo ordered by key — nobody past `PODIUM_PLACES` sharing it, nor under `min_peers` rivals: the best of a handful is a draw of lots.
def first_place(values: Mapping, min_peers: int) -> list[tuple]:
    if len(values) < min_peers:
        return []
    best = max(values.values())
    tied = sorted(key for key, value in values.items() if value == best)
    if len(tied) > PODIUM_PLACES:
        return []
    # Three of four hold a place as tellingly as three of a hundred do not: past half the field it is the field that is even, towns and crowns included.
    return [] if len(tied) * 2 > len(values) else [(key, best) for key in tied]


# `places.json` as the chronicler left it, read once a run: what the tools that name a place read — `new.py`, which writes it, reads it afresh.
@cache
def gazetteer() -> dict:
    return json.loads(PLACES_JSON.read_text()) if PLACES_JSON.exists() else {}


# A hand-read tool's syntax: on `--help`, the line alone, as argparse's tools give theirs; else the refusal of a call that names nothing.
def hand_usage(line: str, argv: list[str]) -> int:
    asked = argv[:1] in (["-h"], ["--help"])
    print(line if asked else f"✗ {line}", file=sys.stdout if asked else sys.stderr)
    return 0 if asked else 2


# WB `Actor.hasEmotions`, which reads its biology's `has_emotions` meta tag — a single trait grants it, and without it a soul is never happy nor unhappy.
def has_emotions(actor: dict, subspecies_by_id: dict) -> bool:
    return _has_meta_tag(subspecies_by_id.get(actor.get("subspecies")), "has_emotions")


# The office-holder's own purse — a mayor's or a king's. Netted out of `subjects_money` on both tiers, and reported on its own as `ruler_money`.
def head_money(entity: dict, ctx: dict, tier: str) -> int:
    return int((ctx["actors_by_id"].get(entity.get(_HEAD_FIELD[tier])) or {}).get("money") or 0)


@cache
def house_building_ids() -> frozenset[str]:
    return frozenset(asset for asset, spec in load_data("buildings.json").items() if spec.get("type") == "type_house")


# A file of `i18n/<lang>/`, in the chronicle's language as the settings name it — `{}` where that language has none: a name falls back, a check runs chattier.
@cache
def i18n(name: str) -> dict:
    path = SAVES_DIR.parent / "i18n" / (reader_settings().get("lang") or "fr") / name
    return json.loads(path.read_text()) if path.exists() else {}


def id_ref(value: str) -> tuple[str, int] | None:
    return (found[1], int(found[2])) if (found := _ID_REF.fullmatch(value)) else None


def index_by_id(records: list[dict]) -> dict:
    return {record["id"]: record for record in records}


# Where a body is inside: the roof the Faithful Saves mod kept it under, else the heart of a building WB lets nobody in, temple or market, which the tale enters.
def indoors(actor: dict, buildings_by_id: Mapping[int, dict], by_tile: Mapping[tuple, dict]) -> dict | None:
    roof = kept_roof(actor)
    return buildings_by_id.get(roof) if roof is not None else _heart_of(actor, by_tile)


# WB `Actor.isInsideSomething`, the half a save records: `transportID` names the boat a soul boarded, and `disembarkTo` clears it. Indoors, WB never writes.
def is_aboard(actor: dict) -> bool:
    return bool(actor.get("transportID"))


# WB models boats as actors: they sit in `actors_data` and even carry a `civ_kingdom_id`, so every actor tally must decide whether to skip them.
def is_boat(actor: dict) -> bool:
    return (actor.get("asset_id") or "").startswith("boat_")


# A noble, as a town and a crown count them: a king, a town's head, an army's captain (`captain_ids`) — the posts a war mourns apart.
def is_noble(actor: dict, captains: Collection[int]) -> bool:
    return actor.get("profession") in (PROFESSION_KING, PROFESSION_LEADER) or actor.get("id") in captains


# WB `Building.isRuin`: state 4, what a building struck down, abandoned or burnt leaves — no town lists it (`isUsable`), no one lives or stores in it.
def is_ruin(building: dict) -> bool:
    return building.get("state") == 4


# WB `Subspecies.isSapient`: the faculty rides on the biology, so a soul without one — as `Actor.isSapient` has it — never thinks.
def is_sapient(subspecies: dict | None) -> bool:
    return _has_meta_tag(subspecies, "has_sapience")


# WB names a ferry `boat_transport_<species>`, and only that kind boards souls — a fishing or trading hull sails its errand alone.
def is_transport(actor: dict) -> bool:
    return (actor.get("asset_id") or "").startswith("boat_transport")


# The date a body joined the army it serves in, as the Faithful Saves mod stamped it.
def kept_army_since(actor: dict) -> str | None:
    return _kept_since(actor, "army", "army")


# The date a body settled in the town it holds, as the Faithful Saves mod stamped it.
def kept_city_since(actor: dict) -> str | None:
    return _kept_since(actor, "cityID", "city")


# The clouds of the sky at the save, as the Faithful Saves mod kept them: kind, tile, heading by its speed's sign, and the tiles its drops fall over, `"14x6"`.
def kept_clouds(save: dict) -> list[dict]:
    kept = ((((save.get("mapStats") or {}).get("custom_data") or {}).get("custom_data_string") or {}).get("faithful_clouds")) or ""
    clouds = []
    for entry in filter(None, kept.split(";")):
        kind, x, y, speed, _, _, _, reach_x, reach_y = entry.split(" ")  # life left, sprite and mirroring between: the reload's, never the chronicle's
        size = f"{round(2 * float(reach_x))}x{round(2 * float(reach_y))}"  # the reach a drop falls within, either side of the cloud
        clouds.append({"asset_id": kind, "dir": "W" if float(speed) < 0 else "E", "size": size, "x": int(float(x)), "y": int(float(y))})
    return clouds


# The world's deaths as the Faithful Saves mod keeps them in WB's history base, by body id, oldest first, up to the save's instant: WB keeps nothing of the dead.
def kept_deaths(save: dict) -> dict[int, dict]:
    now = float((save.get("mapStats") or {}).get("world_time") or 0)
    deaths = _deaths_until(_deaths_base(now), now)
    # A Cold One is made of a child its age's snow touches, never of a blow (`DropsLibrary.checkColdOneBabies`): a mod before 1.18.0 still kept the child's last hit
    stale = [dead for dead in deaths.values() if dead["became"] and (dead["blow"] or dead["killer"])]
    if stale:
        alive = {actor["id"]: actor.get("asset_id") for actor in save.get("actors_data") or []}
        for dead in stale:
            if (alive.get(dead["became"]) or (deaths.get(dead["became"]) or {}).get("asset_id")) == _SNOW_BORN:
                dead["blow"] = dead["killer"] = dead["killer_kingdom"] = None
    return deaths


def kept_lover_since(actor: dict) -> str | None:
    return _kept_since(actor, "lover", "lover")


# The building the Faithful Saves mod found a body inside, by its id. WB keeps `is_inside_building` on the runtime actor alone: no save without the mod says it.
def kept_roof(actor: dict) -> int | None:
    return (actor.get("custom_data_long") or {}).get("faithful_inside")


# `{name: {kingdom id: value}}` — size, might, wealth, prestige, reach. Exported: `kingdom/info.py` surfaces the ones nothing else covers.
def kingdom_score_dimensions(save: dict) -> dict[str, dict]:
    kingdoms = save.get("kingdoms") or []
    ids = [k["id"] for k in kingdoms]
    money: Counter = Counter()  # the per-member tallies the dimensions need, gathered in one pass rather than by re-walking per-kingdom actor lists
    population: Counter = Counter()
    warriors_by_city: Counter = Counter()  # per city, because a kingdom's warriors are reached through its cities — see `warriors` below

    for actor in save.get("actors_data") or []:
        if is_boat(actor):
            continue
        if kid := actor.get("civ_kingdom_id"):
            population[kid] += 1
            if coins := actor.get("money"):  # a third of the world carries none — see `city_score_dimensions`
                money[kid] += coins
        if (cid := actor.get("cityID")) and actor.get("profession") == PROFESSION_WARRIOR:
            warriors_by_city[cid] += 1

    cities = save.get("cities") or []
    cities_by_id = index_by_id(cities)

    equipment: Counter = Counter()  # a crown racks nothing itself: its armoury is the sum of its towns'
    territory: Counter = Counter()
    warriors: Counter = Counter()  # WB `Kingdom.countTotalWarriors` sums its cities, so a fighter between two homes counts for nobody

    for city in cities:
        if (kid := city.get("kingdomID")) is not None:
            equipment[kid] += sum(len((city.get("equipment") or {}).get(f) or []) for f in EQUIPMENT_RACKS.values())
            territory[kid] += len(city.get("zones") or [])
            warriors[kid] += warriors_by_city[city["id"]]

    gold: Counter = Counter()  # gold ore stockpiled in a kingdom's buildings; each building carries its `cityID`, so no spatial lookup

    for building in save.get("buildings") or []:  # `resources` first: by far the rarest of the three tests, so it spares the city lookup on nearly every building
        if (stock := building.get("resources")) and not is_ruin(building) and (city := cities_by_id.get(building.get("cityID"))) and (kid := city.get("kingdomID")):
            for resource in stock.get("saved_resources") or []:
                if resource.get("id") == "gold":
                    gold[kid] += resource.get("amount", 0)

    now = float(save["mapStats"].get("world_time") or 0)  # the chapters' wars as this save would have known them: none ended after it
    wars_won = Counter(crown for crown, ended in (_won_wars() | _wars_won_in(save)).values() if ended <= now)

    kingdom_of_city = {c["id"]: c.get("kingdomID") for c in cities}  # a crown shelves nothing itself: a book reaches it through the town that holds it
    traits = {coll: {x["id"]: len(x.get("saved_traits") or []) for x in save.get(coll) or []} for coll in ("cultures", "languages", "religions")}
    return {
        "book_reach": _book_reach(save, "author_kingdom_id", set(ids), kingdom_of_city.get),
        "culture_traits": {
            k["id"]: traits["cultures"].get(k.get("id_culture"), 0)
            + traits["languages"].get(k.get("id_language"), 0)
            + traits["religions"].get(k.get("id_religion"), 0)
            for k in kingdoms
        },
        "equipment": equipment,  # its towns' racks summed — see the city dimension: a martial capital none of the other nine sees
        "foundings": Counter(item.get("creator_kingdom_id") for coll in ("cultures", "languages", "religions") for item in save.get(coll) or []),
        "kills": {k["id"]: k.get("total_kills", 0) for k in kingdoms},
        "pop": population,
        "renown": {k["id"]: k.get("renown", 0) for k in kingdoms},
        "territory": territory,
        "warriors": warriors,
        "wars_won": wars_won,
        "wealth": {kid: gold[kid] + money[kid] for kid in ids},
    }


# A land's id as `--filter` takes it, or `islets` or `water`: what lies off every counted land, which `geography` buckets and `roster` stands a body on.
def land_arg(value: str) -> int | str:
    if value == "islet":  # the singular, as outputs spell a body's footing, taken for the plural
        return "islets"
    if value in ("islets", "water"):
        return value
    if (ref := id_ref(value)) is None or ref[0] != "land":
        raise argparse.ArgumentTypeError(f"{value!r} is no land — `land:<id>`, `islets` or `water`")
    return ref[1]


# Where a point lies on a land (« the desert covers its north-east »): its heading from the land's centroid, `centre` within a quarter of each half-span.
def land_side(x: int, y: int, land: dict) -> str | None:
    (west, east), (south, north), (mx, my) = land["bounds"]["x"], land["bounds"]["y"], point_xy(land["centroid"])
    dx, dy = x - mx, y - my
    if (dx / max((east - west) / 2, 1)) ** 2 + (dy / max((north - south) / 2, 1)) ** 2 < _CENTRE_SHARE**2:
        return "centre"
    return bearing(dx, dy)


# The last chapter standing, 0 where none does yet. Three callers glob these dirs, and a chapter is `C<n>` on disk and nowhere else.
def latest_chapter() -> int:
    return max((int(p.name[1:]) for p in SAVES_DIR.glob("C*") if p.is_dir() and p.name[1:].isdigit()), default=0)


# Narrative tiers: egg/baby/child/teen split `age_adult` (÷8, ÷2, ·1) and sum to WB's `isBaby`, `elder` is `isPrettyOld`, `adult` the rest — its line never moves.
def life_stage(age: int, age_adult: float, lifespan: float, egg: bool) -> str:
    if egg:
        return "egg"
    if age < age_adult / 8:
        return "baby"
    if age < age_adult / 2:
        return "child"
    if age < age_adult:
        return "teen"
    # The `lifespan` test is ours and departs from WB on purpose: it divides, so a body the game gives no span reads an infinite ratio and turns old at once.
    if age > _ELDER_MIN_AGE and lifespan and age > lifespan * _ELDER_AGE_RATIO:
        return "elder"
    return "adult"


# Stamps a summarised section with its way out, so no doc lists what shrinks under `full`: bare when empty unless `withheld`, which may name the field left out.
def light(payload: dict, *, withheld: bool | str = False) -> dict:
    if not withheld and not any(payload.values()):
        return payload
    return {**payload, "info": f"call this section for its `{withheld}`" if isinstance(withheld, str) else "call this section for the full detail"}


# `--limit`'s count: the lines a list keeps, `all` read as 0 for every one.
def limit_arg(value: str) -> int:
    if value == "all":
        return 0
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError(f"`{value}` is no count — a number of lines, or `all`")
    return int(value)


# The file itself, for the two scripts that must have it: one archives it into the chapter, the other writes the favorite's flag into it.
def live_save() -> Path:
    if (live := _current_save()) is None:
        raise SystemExit("✗ no WorldBox save on record — ask the player to point the reader at it, from the Settings button below the map")
    return live


# A `datas/` table, parsed once per run. A missing file reads as empty rather than raising — a tier whose library WB never shipped still answers, trait-less.
@cache
def load_data(name: str) -> dict:
    path = _DATAS_DIR / name
    return json.loads(path.read_text()) if path.exists() else {}


# Path required on purpose — a default would silently read the live save — and taken as text too. Disk-cached on `mtime+size`: unpickling beats parsing 3×.
def load_save(path: Path | str) -> dict:
    path = Path(path)
    if not path.exists():
        # A bare `C<n>` is a hand scripting past the tools, sent back to them.
        tools = f" — a chapter is read through the tools (`<tool>/info.py … {path}`): the raw save holds fields no output has converted"
        print(f"✗ no save found at {path}" + (tools if re.fullmatch(r"C\d+", str(path)) else ""), file=sys.stderr)
        sys.exit(2)
    cache_file = _CACHE_DIR / _save_cache_name(path)
    if cache_file.exists():
        try:
            with cache_file.open("rb") as f:
                return pickle.load(f)
        except Exception:  # a corrupt cache, whatever broke it: fall through and reparse  # noqa: BLE001
            cache_file.unlink(missing_ok=True)
    with path.open("rb") as f:
        save = json.loads(zlib.decompress(f.read()))
    _write_save_cache(cache_file, save)
    return save


# WB's log, `start` to `end`: entries dated, names by role, body and crown by id; deaths only under `deaths` (the register tells them), for a fallen crown's reigns.
def log_entries(
    start: float, end: float = float("inf"), actor: int | None = None, event: str | None = None, *, crown: int | None = None, deaths: bool = False
) -> list[dict]:
    sql = "SELECT timestamp, asset_id, special1, special2, special3, unit_id, kingdom_id, x, y FROM WorldLogMessage WHERE asset_id != 'auto_tester'"
    sql += "" if deaths else f" AND asset_id NOT IN ({', '.join(repr(kind) for kind in _DEATH_EVENTS)})"
    asked = [(column, value) for column, value in (("unit_id", actor), ("asset_id", event), ("kingdom_id", crown)) if value is not None]
    sql += " AND timestamp >= ? AND timestamp <= ?" + "".join(f" AND {column} = ?" for column, _ in asked)
    try:
        with closing(sqlite3.connect(f"file:{HISTORY_S3DB}?mode=ro", uri=True)) as conn:  # WB stamps a whole unit, hence `>=`
            rows = conn.execute(sql + " ORDER BY timestamp, rowid", [start, end, *(value for _, value in asked)]).fetchall()
    except sqlite3.Error:  # no copy yet, the live save having come without one
        return []
    # Read off each `WorldLog.log…`: `roles` names `special1..3` where they shift meaning, a crown's skipped as `kingdom_id` names it; `point`, whose place it is.
    kinds = load_data("world-log.json")
    return [
        {
            "actor_id": unit if unit is not None and unit >= 0 else None,  # WB's -1: no one
            "date": world_date(ts),
            "event": asset,
            **({role: n for role, n in zip(roles, names, strict=False) if role} if (roles := kind.get("roles")) else {"names": [n for n in names if n] or None}),
            "kingdom_id": crown if crown is not None and crown >= 0 else None,
            # A murder's is the slain one's, where `actor_id` names the killer; a crown's is its founder's the day it is made, its capital's centre after.
            "point": point,
            "x": x if point else None,  # a war ended or a pact made or broken, sited nowhere: WB leaves its zero
            "y": y if point else None,
        }
        for ts, asset, *names, unit, crown, x, y in rows
        for kind in (kinds.get(asset, {}),)
        for point in (kind.get("point"),)
    ]


# WB `City.getMainSubspecies` / `Kingdom.getMainSubspecies` — the office-holder's biology, or its first member's while the seat is empty; `None` with neither.
def main_subspecies(entity: dict, ctx: dict, tier: str) -> int | None:
    head = ctx["actors_by_id"].get(entity.get(_HEAD_FIELD[tier]))
    if head:
        return head.get("subspecies")
    members = ctx[f"actors_by_{tier}"].get(entity["id"]) or []
    return members[0].get("subspecies") if members else None


# WB `MetaTextReportHelper.getText`: what a body says of itself — every verdict of its own list that holds, keyed by its id, `None` where none does.
def meta_report(kind: str, state: dict, who: tuple) -> dict[str, str] | None:
    phrases = load_data("meta-reports.json")  # one of five phrasings per verdict, drawn as WB draws it
    # Drawn off `who` speaks — the chapter's clock, the tier, the id — and what it says: two auditors quote the same words, a clan and its crown each their own.
    draw = random.Random(repr((kind, who, sorted(state.items()))))
    said = {report: draw.choice(wordings) for report in _META_REPORTS[kind] if _META_CONDITIONS[report](state) and (wordings := phrases.get(report))}
    return said or None


# What moved between two readings, `[then, now]` at each leaf that differs — rows matched by `_IDENTITIES`, `new` or `gone` said whole; `None` if nothing did.
def moved_between(then: object, now: object) -> dict | list | None:
    # A tally said as text, `38 bodies · 23 sapient`, weighed part by part — only the count that moved comes out, and a count not there is 0, not a row gone
    if isinstance(then, str | None) and isinstance(now, str | None):
        before, after = _tally(then or ""), _tally(now or "")
        if before is not None and after is not None:
            then, now = ({kind: tally.get(kind, 0) for kind in {**before, **after}} for tally in (before, after))
    if isinstance(then, list) and isinstance(now, list) and (key := _row_identity([*then, *now])):
        then, now = ({str(row[key]): {k: v for k, v in row.items() if k != key} for row in rows} for rows in (then, now))  # the key says it once
    if isinstance(then, dict) and isinstance(now, dict):
        keys = [k for k in [*now, *(k for k in then if k not in now)] if k != "info"]  # `info` hints at a flag, it is no reading of the world
        moved = {k: d for k in keys if (d := moved_between(then.get(k), now.get(k))) is not None}
        return moved or None
    if then == now:
        return None
    if isinstance(then, list) and isinstance(now, list):  # a set of words, a body's `roles`: what came and what went, never what held
        came, went = [item for item in now if item not in then], [item for item in then if item not in now]
        return {**({"new": came} if came else {}), **({"gone": went} if went else {})} or None
    if (isinstance(then, int | float) and now is None) or (isinstance(now, int | float) and then is None):
        return [then or 0, now or 0] if then or now else None  # a counter WB dropped at 0 or not yet kept: a count, no row come or gone; a lone 0 moved nothing
    return {"new": now} if then is None else {"gone": then} if now is None else [then, now]  # a bare `None` would drop out of a pair, and hide which it was


# How a body is named in a refusal: its name, or its kind where it has none, and its id either way.
def named_body(body: dict) -> str:
    return f"{body.get('name') or body.get('asset_id')} ({body['id']})"


# The others among `records` whose name a letter at most sets apart from this one's (`Brah`, `Braah`), as refs: a crown or a town named, the id checked.
def namesakes(record: dict, records: Iterable[dict]) -> list[dict] | None:
    if not (name := (record.get("name") or "").casefold()):
        return None

    def near(other: str) -> bool:
        if abs(len(other) - len(name)) > 1:
            return False
        if len(other) == len(name):
            return sum(a != b for a, b in zip(other, name, strict=True)) <= 1
        short, long = sorted((other, name), key=len)
        return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))

    found = [{"id": o["id"], "name": o.get("name")} for o in records if o is not record and near((o.get("name") or "").casefold())]
    return found or None


# WB `Subspecies.needs_food`, cached off the `needs_food` meta-tag in `cacheTags` — carried by the one `stomach` trait, so a body without a gut never hungers.
def needs_food(subspecies: dict | None) -> bool:
    return _has_meta_tag(subspecies, "needs_food")


# WB `ActorData.age_overgrowth`: 1 from its constructor, the year a body born here is in, and a save leaves that default out; a migrant or a clone carries more.
def overgrowth(body: dict) -> int:
    return int(body.get("age_overgrowth", 1))


# Each body's parents by id, the living's as WB writes them and the dead's off the register — a missing one left out: what `blood_ties` reckons from.
def parents_by_body(actors: Iterable[dict], deaths: Mapping[int, dict]) -> dict[int, frozenset[int]]:
    born_of = {actor["id"]: frozenset(parent for parent in (actor.get("parent_id_1"), actor.get("parent_id_2")) if parent) for actor in actors}
    return born_of | {body: frozenset(dead["parents"]) for body, dead in deaths.items()}


# Parses a comma-separated section list — `None` and `full` expand to the default lot (`full`, else every section), and what is named beside `full` adds to it.
def parse_sections(arg: str | None, all_sections: tuple[str, ...], allow_full: bool = True, full: tuple[str, ...] | None = None) -> tuple[str, ...]:
    lot = all_sections if full is None else full
    if allow_full and not arg:
        return lot
    requested = tuple(s.strip() for s in (arg or "").split(",") if s.strip())
    named = tuple(s for s in requested if not (allow_full and s == "full"))  # a caller with no `full` to offer (`geography`) reads the word as unknown
    if unknown := [s for s in named if s not in all_sections]:
        if across := _misplaced_across():
            raise ValueError(f"✗ {across}")
        raise ValueError(f"✗ unknown section(s): {','.join(unknown)} — valid: {','.join((*(('full',) if allow_full else ()), *all_sections))}")
    return (*lot, *(s for s in named if s not in lot)) if len(named) < len(requested) else named


# What WB made after a save and none since holds, `saves` being every chapter's from the next one on: born and gone unseen, a tier by its ids.
def passed_unseen(then: dict, saves: list[dict]) -> dict:
    def ids(collection: str) -> list[int]:
        counter, held = _ID_COUNTERS[collection], {entity["id"] for save in saves for entity in save.get(collection) or []}
        return [i for i in range(int(then["mapStats"].get(counter) or 1), int(saves[-1]["mapStats"].get(counter) or 1)) if i not in held]

    return {kind: found for kind in _UNSEEN_KINDS if (found := ids(kind))}


def place_point(spot: dict) -> tuple[int, int]:
    return point_xy(spot.get("heart") or "0,0")


# A section's answer kept on disk under the save it was read from: the map never moves, so neither does what a sweep of it says. Stale slots go on the way past.
def pickle_cached[T](name: str, save_path: Path, compute: Callable[[], T]) -> T:
    key = _save_cache_key(save_path)
    cache_file = _CACHE_DIR / f"{name}_{key}.pkl" if key else None
    if cache_file and cache_file.exists():
        try:
            with cache_file.open("rb") as f:
                return pickle.load(f)
        except Exception:  # a corrupt cache, whatever broke it: fall through and recompute  # noqa: BLE001
            cache_file.unlink(missing_ok=True)
    out = compute()
    if cache_file:
        _CACHE_DIR.mkdir(exist_ok=True)
        with cache_file.open("wb") as f:
            pickle.dump(out, f)
        # One slot per save, capped like the saves themselves: a reading that weighs C<n-1> against C<n> would otherwise sweep the map again at every switch.
        current = sorted(_CACHE_DIR.glob(f"{name}_*.pkl"), key=_mtime, reverse=True)
        outdated = [f for f in _CACHE_DIR.glob(f"{name.rsplit('_', 1)[0]}_*.pkl") if not f.name.startswith(f"{name}_")]  # an older version of the sweep
        for doomed in outdated + current[_CACHE_KEEP:]:
            doomed.unlink(missing_ok=True)
    return out


# A tile written `x,y`, as `tile_text` writes it: a dict left by a hand used to the old `{x, y}` still read, till `new.py` tidies it.
def point_xy(point: str | dict) -> tuple[int, int]:
    if isinstance(point, dict):
        return int(point.get("x") or 0), int(point.get("y") or 0)
    x, y = point.split(",", 1)
    return int(x), int(y)


# Top-3 shares per dimension over civ `actors` (% of the group); `species` also carries its `asset_id`. Needs the five `*_by_id` indexes in `ctx`.
def population_breakdown(actors: list[dict], ctx: dict) -> dict:
    if (pop := len(actors)) < MIN_PER_CAPITA_UNITS:  # one soul weighs a quarter or more: the shares would measure the divisor
        return {"info": f"{pop} soul{'s' * (pop > 1)}, under {MIN_PER_CAPITA_UNITS}: no shares — `pop` counts them"} if pop else {}
    species, cultures, kingdoms, languages, religions, subspecies = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()

    # Hoisted out of the loop below: written inline, this literal would rebuild five tuples for every actor.
    optional = ((cultures, "culture"), (kingdoms, "civ_kingdom_id"), (languages, "language"), (religions, "religion"), (subspecies, "subspecies"))
    for a in actors:
        species[a.get("asset_id")] += 1
        for counter, field in optional:
            if (v := a.get(field)) is not None:
                counter[v] += 1

    # The id rides along on every dimension here: each has a tag to resolve and a script to query. The species has neither, and builds its own rows below.
    def top3(counter: Counter, names: dict) -> list[dict]:
        return [{"id": k, "name": (names.get(k) or {}).get("name"), "pct": pct} for k, n in counter.most_common(3) if (pct := round(n / pop * 100)) > 0]

    return {
        "cultures": top3(cultures, ctx["cultures_by_id"]),
        "kingdoms": top3(kingdoms, ctx["kingdoms_by_id"]),
        "languages": top3(languages, ctx["languages_by_id"]),
        "religions": top3(religions, ctx["religions_by_id"]),
        "species": [  # the `asset_id` alone, which the UI translates; the others carry a world-generated name no table could hold.
            {"asset_id": k, "pct": pct} for k, n in species.most_common(3) if (pct := round(n / pop * 100)) > 0
        ],
        "subspecies": top3(subspecies, ctx["subspecies_by_id"]),
    }


# A count at nought and a flag down go unsaid, absent reading as 0 — bar the keys where an absence would say something else: an age unknown, a point on the map.
def quiet_zeros(block: dict, said: Collection[str] = ()) -> dict:
    return {key: value for key, value in block.items() if key in said or value != 0}


# The reader's settings: the live save's path, the chronicle's language, the player's workshop switch. A missing or broken file reads as a panel never opened.
def reader_settings() -> dict:
    try:
        return json.loads(_SETTINGS_JSON.read_text())
    except OSError, ValueError:
        return {}


# A crown's or a town's succession off WB's `past_rulers`, oldest first, dated as the game shows — the sitting reign open-ended, its purse `pop.ruler_money`.
def reigns(record: dict, actors_by_id: dict, requested: str | None) -> list[dict] | dict:
    out = []
    for past in record.get("past_rulers") or []:
        live = actors_by_id.get(past.get("id"))
        reign = {"from": world_date(past.get("timestamp_ago") or 0), "id": past.get("id"), "name": (live or {}).get("name") or past.get("name")}
        if (end := past.get("timestamp_end")) is not None:
            reign["to"] = world_date(end)
        out.append(reign)
    if not _asks_full(requested) or len(out) <= _MAX_REIGNS_SHOWN:
        return out
    return light({"first": out[0], "latest": out[-2:], "total": len(out)})


# `json.dumps(indent=2)` that inlines whatever fits `_INLINE_WIDTH`. `used` = what the caller already spent (key + comma), so the test measures the real line.
def render(value: object, indent: int = 0, used: int = 0, key: str | None = None) -> str:
    if not isinstance(value, (dict, list)) or not value:
        if type(value) is int:  # a third of a roster's leaves, and `json.dumps` walks its whole encoder to print one — `bool` has a type of its own, so it misses
            return str(value)
        # Same reasoning for a plain string, and they outnumber the ints: only a quote, a backslash or a control character needs the encoder's attention.
        if type(value) is str and not _NEEDS_ESCAPE.search(value):
            return f'"{value}"'
        # A ratio that lands whole prints whole: `5.0` is noise the chronicler would have to read past, and no consumer distinguishes it from `5`.
        return json.dumps(int(value) if isinstance(value, float) and value.is_integer() else value, ensure_ascii=False)

    if isinstance(value, dict):
        parts = []
        ordered = key in _VALUE_ORDERED  # the block was built in the order it means to be read, and any sort below would undo it without a word
        record = all(isinstance(k, str) and k.isidentifier() for k in value)  # Records sort; late keys move nothing. Data-keyed maps and ordered ones apart.
        # ids as keys sort on their value: `2` before `10`. Second, and skipped on a record: a key all digits is no identifier, so the two never both hold.
        numbered = not record and not ordered and all(isinstance(k, str) and k.lstrip("-").isdigit() for k in value)
        if numbered:
            items = sorted(value.items(), key=lambda kv: int(kv[0]))
        elif record and not ordered:
            items = [(k, value[k]) for k in _key_order(tuple(value))]
        else:
            items = value.items()
        if record and "year" in value:  # a yearly row heads with its year: sorted last, it sat above the next row's counts, and a grep read them as its own
            items = [("year", value["year"]), *(kv for kv in items if kv[0] != "year")]
        for k, v in items:
            dumped = f'"{k}"' if record else json.dumps(k, ensure_ascii=False)  # `record` proved every key an identifier; the rest keep their accents
            parts.append(f"{dumped}: {render(v, indent + 1, len(dumped) + 3, k)}")
        one, ends = "{ " + ", ".join(parts) + " }", "{}"
    else:
        parts = [render(v, indent + 1, 1) for v in value]
        one, ends = "[" + ", ".join(parts) + "]", "[]"

    # A child that had to expand leaves a newline in `one` — that rules the parent out of the single-line form. Most nodes fit, hence the late split.
    if "\n" not in one and indent * 2 + used + len(one) <= _INLINE_WIDTH:
        return one
    pad = "  " * indent

    # A list of numbers too long to inline packs across filled lines — an id roster reads as a block, where one value per row spends more padding than data.
    if isinstance(value, list) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value):
        rows = [""]
        for piece in [f"{p}," for p in parts[:-1]] + parts[-1:]:
            if rows[-1] and len(pad) + len(rows[-1]) + len(piece) + 3 > _INLINE_WIDTH:
                rows.append(piece)
            else:
                rows[-1] = f"{rows[-1]} {piece}".lstrip()
        return "[\n" + "\n".join(f"{pad}  {r}" for r in rows) + f"\n{pad}]"

    return f"{ends[0]}\n" + ",\n".join(f"{pad}  {p}" for p in parts) + f"\n{pad}{ends[1]}"


# `army_captain` isn't a `profession` int — a warrior (5) leading an army, as `captain_ids` reads the armies once a save.
def resolve_profession(actor: dict, save: dict) -> str | None:
    if actor.get("id") in captain_ids(save):
        return "army_captain"
    profession = actor.get("profession") or 0  # `0`/absent is WB's `nothing` — no profession, not an unknown one; anything else off the map surfaces as `#<int>`.
    return _PROFESSIONS.get(profession) or (f"#{profession}" if profession else None)


# The kinds a resource comes of when harvested, off WB's `BuildingAsset.resources_given` — a clone keeps its model's list: every tree gives wood, every lode stone.
@cache
def resource_sources(resource: str) -> frozenset[str]:
    return frozenset(kind for kind, spec in load_data("buildings.json").items() if resource in spec.get("resources", ()))


# The save's hour to the hundredth, as the nav's index keeps it and as `new.py`/`favorite.py` hold the live save against a chapter's: one rounding, one digit.
def rounded_world_time(map_stats: dict) -> float:
    return round(float(map_stats.get("world_time", 0)), 2)


# A tool's `main` run: a `✗` told while the call still answers (code 0) is a part left out, said `⚠` after the answer; a refusal, an exit, a crash keep theirs.
def run(main: Callable[[list[str]], int]) -> int:
    notes, code = io.StringIO(), 2
    try:
        with redirect_stderr(notes):
            code = main(sys.argv[1:])
    finally:
        told = notes.getvalue()
        sys.stderr.write(re.sub(r"^✗", "⚠", told, flags=re.MULTILINE) if code == 0 else told)
    return code


# The subspecies WB hangs `has_sapience` on, as a set of ids — an allegiance is not a mind, and a world can think long before it crowns anyone.
def sapient_subspecies(save: dict) -> frozenset:
    return frozenset(sid for sid, sub in index_by_id(save.get("subspecies") or []).items() if is_sapient(sub))


# `score_totals` as competition places `{id: place}` (1, 2, 2, 4), 1 = strongest — none below `MIN_SCORE_PEERS`: a town's and a crown's `score_rank`.
def score_ranks(ids: list[int], dimensions: dict[str, dict]) -> dict[int, int]:
    if len(ids) < MIN_SCORE_PEERS:
        return {}
    totals = score_totals(ids, dimensions)
    ordered = sorted(totals[eid] for eid in ids)
    return {eid: 1 + len(ids) - bisect_right(ordered, totals[eid]) for eid in ids}  # 1 + those strictly ahead


# Borda shared by both composites: each dimension awards `N − those strictly ahead`, a 0 none — so thousands can't drown tens. Ties are left standing here.
def score_totals(ids: list[int], dimensions: dict[str, dict]) -> Counter:
    totals: Counter = Counter()
    for values in dimensions.values():
        owns = [values.get(eid, 0) for eid in ids]  # read once, then sorted: those at or below `own` are exactly `N − those ahead`, one sort per dimension.
        ordered = sorted(owns)
        for eid, own in zip(ids, owns, strict=True):
            if own > 0:
                totals[eid] += bisect_right(ordered, own)
    return totals


# The sections a hand-read call names, its word after the id: a word past it, or an option where it stands, refused as `arg_parser` refuses one unknown.
def sections_arg(argv: list[str]) -> str | None:
    if stray := [arg for arg in argv[1:2] if arg.startswith("-")] + argv[2:]:
        _refuse(f"unrecognized arguments: {' '.join(stray)}", Path(sys.argv[0]).parent.name)
    return argv[1] if len(argv) > 1 else None


# A body's leading kin and singular souls, each measure's first place, for every tier that rosters people. `kin` drops a block whose winner goes without saying.
def settlement_leaders(actors: Sequence[dict], ctx: dict, children: Mapping[int, int], stat_of: Callable[[dict], dict], kin: Collection[str] = _KIN_LEADERS) -> dict:
    peers = {"persons": len(actors)} | {block: len({actor.get(_KIN_LEADERS[block]) for actor in actors} & ctx[f"{block}_by_id"].keys()) for block in kin}
    out: dict = {}
    # The bar a rank clears too: under four, a first place tells the body's size and not who holds it — nor is a block weighed that could name no one
    if peers["persons"] >= MIN_RANK_PEERS:
        out["persons"] = _person_leaders(actors, children, stat_of, ctx["world_time"])
    for block in kin:
        if peers[block] >= MIN_RANK_PEERS:
            out[block] = _kin_leaders(actors, ctx[f"{block}_by_id"], _KIN_LEADERS[block], ctx["world_time"])
    if short := unranked({block: (count, MIN_RANK_PEERS) for block, count in peers.items()}):
        out["unranked"] = short
    return out


# The rank getters both `ranks` sections share — `tier` picks the ctx tallies (`*_by_city` / `*_by_kingdom`); kingdom stacks its extras on top.
def settlement_rank_getters(ctx: dict, tier: str) -> dict:
    def tally(name: str) -> Callable[[dict], int]:
        counter = ctx[f"{name}_by_{tier}"]
        return lambda r: counter.get(r.get("id"), 0)

    eaters, food, gold = tally("eaters"), tally("food"), tally("gold")
    homeless, money, populations = tally("homeless"), tally("money"), tally("populations")
    nobles_money = tally("nobles_money")

    def wealth(r: dict) -> int:
        return money(r) + gold(r)

    return {
        "age": lambda r: entity_age(r, ctx["world_time"]),
        "buildings": tally("buildings"),
        "deaths": lambda r: r.get("total_deaths", 0),
        # No `fed_pct` on any tier: hunger is where a people stood when the save was written, and it ties most of the field in peace — `pop` says the share.
        "food": food,
        "food_per_capita": lambda r: food(r) / n if (n := eaters(r)) >= MIN_PER_CAPITA_UNITS else 0.0,  # per mouth: a body with no gut takes no share
        "gold": gold,
        "goods": tally("goods"),
        "housed_pct": lambda r: (n - homeless(r)) / n if (n := populations(r)) >= MIN_PER_CAPITA_UNITS else 0.0,
        "houses": tally("houses"),
        "immortals": tally("immortals"),
        "infected": tally("infected"),
        "kills": lambda r: r.get("total_kills", 0),
        # Per-head, so a small town can out-rank a capital — floored at `MIN_PER_CAPITA_UNITS`, under which the divisor speaks louder than the body.
        "kills_per_capita": lambda r: r.get("total_kills", 0) / n if (n := populations(r)) >= MIN_PER_CAPITA_UNITS else 0.0,
        "money": money,
        "nobles": tally("nobles"),
        "nobles_money": nobles_money,  # the head's own purse excluded — it is reported on its own as `ruler_money`
        "pop": populations,
        "renown": lambda r: r.get("renown", 0),
        "renown_per_capita": lambda r: r.get("renown", 0) / n if (n := populations(r)) >= MIN_PER_CAPITA_UNITS else 0.0,
        "renown_total": tally("renown"),
        "ruler_money": lambda r: head_money(r, ctx, tier),
        "sick": tally("sick"),
        "subjects_money": lambda r: money(r) - head_money(r, ctx, tier) - nobles_money(r),  # commoners' coins: `money` minus the head and the nobility
        "territory": lambda r: len(r.get("zones") or []),
        "warriors": tally("warriors"),
        "wealth": wealth,
        "wealth_per_capita": lambda r: wealth(r) / n if (n := populations(r)) >= MIN_PER_CAPITA_UNITS else 0.0,
    }


# WB omits default values at save time: an absent `sex` IS male (0) — every species has sexed members, living swords included.
def sex_label(actor: dict) -> str:
    return "female" if actor.get("sex") == 1 else "male"


# Each dialogue under its floor, told by its first line: two lines or more opening on a dash, parted by blank lines alone, counted as the reader reads it.
def short_dialogues(prose: str) -> list[str]:
    lines, last = prose.splitlines(), 0
    runs: list[tuple[int, list[str]]] = []
    for at, line in enumerate(lines, 1):
        if line.startswith("—"):
            if runs and not "".join(lines[last : at - 1]).strip():
                runs[-1][1].append(line)
            else:
                runs.append((at, [line]))
            last = at
    said = [(at, chapter_length(" ".join(replies).replace("—", " "))) for at, replies in runs if len(replies) > 1]
    told = f"characters of {_DIALOGUE_FLOOR} at least — asides kept, dashes aside, {COUNTED_AS}"
    return [f"✗ dialogue l.{at}, {length} {told}" for at, length in said if length < _DIALOGUE_FLOOR]


# The saves after `since` up to this one: a body a chapter in between held was seen, and is gone rather than passed unseen.
def since_saves(since: str, chapter: str | None, save: dict) -> list[dict]:
    later = [SAVES_DIR / f"C{n}" / "map.wbox" for n in range(int(since[1:]) + 1, int(chapter[1:]) if chapter else latest_chapter() + 1)]
    return [*(load_save(path) for path in later if path.exists()), save]


# Spores alone and no stomach: WB lets them go off a body that `just_ate` only, a status a meal gives and sunlit skin never does — such a lineage bears no one.
def spores_unfed(subspecies: dict | None) -> bool:
    return _breedings((subspecies or {}).get("saved_traits") or ()) == {"reproduction_spores"} and not needs_food(subspecies)


# WB `ListSorters.sortUnitsSortedByAgeAndTraits`: age, then a trait re-sorts on renown/stat/coins, then sex — sorted last, so it wins. Callers pick the pool.
def succession_heir(candidates: Sequence[dict], traits: set[str], world_time: float, stat_of: Callable[[dict], dict]) -> dict | None:
    if not candidates:
        return None
    stat = next((s for t, s in _ASCENSION_STATS.items() if t in traits), None)

    def score(actor: dict) -> float:
        if stat is not None:
            return stat_of(actor).get(stat, 0)
        if "fames_crown" in traits:  # WB tests renown before coins, so a culture holding both crowns the famous, not the rich
            return int(actor.get("renown") or 0)
        if "golden_rule" in traits:
            return int(actor.get("money") or 0)
        age = world_time - float(actor.get("created_time") or 0)
        return -age if "ultimogeniture" in traits else age  # `ultimogeniture` = youngest inherits, else eldest

    def preferred_sex(actor: dict) -> int:
        if "patriarchy" in traits:
            return 0 if actor.get("sex") == 1 else 1
        if "matriarchy" in traits:
            return 1 if actor.get("sex") == 1 else 0
        return 0

    # Twins share a `created_time` to the digit, so ties fall to the pool's order — `max` keeps the first, like WB's stable sort; callers must pass it save-ordered.
    return max(candidates, key=lambda a: (preferred_sex(a), score(a)))


# Pop a `C<n>` token from argv → (that chapter's `map.wbox`, argv without it, its label). No token → the chapter standing, whose copy cannot move under a player.
def take_chapter(argv: list[str]) -> tuple[Path, list[str], str | None]:
    for i, arg in enumerate(argv):
        if len(arg) > 1 and arg[0] == "C" and arg[1:].isdigit():
            if i and argv[i - 1] == "--since":  # a tool that takes no `--since` would read that chapter for the one asked, and say nothing
                print(f"✗ --since: this tool reads one chapter — read {arg} by its suffix and compare, or ask actor, world, geography, history", file=sys.stderr)
                sys.exit(2)
            return SAVES_DIR / arg / "map.wbox", argv[:i] + argv[i + 1 :], arg
    if n := latest_chapter():
        return SAVES_DIR / f"C{n}" / "map.wbox", argv, f"C{n}"
    # No chapter yet — the baptism's world tour, no archive yet to be stale against. Said out loud, but in hand: no save on record must answer that alone.
    live = live_save()
    print("⚠ no chapter yet — reading the live save itself, which moves under a player still at play", file=sys.stderr)
    return live, argv, None


# `--since C<n>`, pulled before the chapter to read is: `take_chapter` would take the first `C<n>` on the line for the save to open.
def take_since(argv: list[str]) -> tuple[str | None, list[str]]:
    if "--since" not in argv:
        return None, argv
    at = argv.index("--since")
    value = argv[at + 1] if at + 1 < len(argv) else ""
    if not (value[:1] == "C" and value[1:].isdigit()):
        raise ValueError("`--since` takes a chapter, e.g. `--since C2`")
    return value, argv[:at] + argv[at + 2 :]


# The bodies whose lineage thinks, hulls aside: what a favorite is picked among, and what lifts a chapter's floor.
def thinking_souls(save: dict) -> int:
    lineages = index_by_id(save.get("subspecies") or [])
    return sum(is_sapient(lineages.get(a.get("subspecies"))) for a in save.get("actors_data") or [] if not is_boat(a))


def tile_text(x: int, y: int) -> str:
    return f"{x},{y}"


# A town is its fabric, not its centre, as a land is met at its nearest tile: at the edge of a sprawling town a body stands at the gate, not a centre away.
def town_edge(x: int, y: int, quarters: list[tuple[int, int]]) -> int:
    return round(min(walk_tiles(max(qx - x, x - qx - ZONE_TILES + 1, 0), max(qy - y, y - qy - ZONE_TILES + 1, 0)) for qx, qy in quarters))


# A town's quarters, each by its corner tile: the ground `town_edge` meets it on.
def town_quarters(city: dict) -> list[tuple[int, int]]:
    return [(zx * ZONE_TILES, zy * ZONE_TILES) for zx, zy in map(zone_xy, city.get("zones") or [])]


# A site still rising: WB flags a town's building the day it is laid — the day its `created_time` and `housesBuilt` count it — and lifts the flag at its completion.
def under_construction(building: dict) -> bool:
    return "under_construction" in (building.get("custom_data_flags") or ())


# The node a union-find set is known by, each one passed pointed a step nearer it so a map's unions stay shallow: `islands` and `waters` join their runs by it.
def union_root(parent: list[int], node: int) -> int:
    while (up := parent[node]) != node:
        parent[node] = node = parent[up]
    return node


# A marked text as the reader sees it: a tag shows its name alone, never its markup — what every length a chapter is held to counts.
def unmarked(text: str) -> str:
    return TAG_MARK.sub(lambda m: m["text"] or "", text)


# Blocks too thin to rank, with their field and missed floor — unlike `{}`, a first place nobody holds; an empty block stays out, having nothing to rank
def unranked(pools: Mapping[str, tuple[int, int]]) -> dict:
    return {block: {"needs": needs, "peers": peers} for block, (peers, needs) in pools.items() if 0 < peers < needs}


# Why a comma list sites nothing, past a kind merely absent: a resource none here yields, a word a kind here holds, a name WB's kinds bear, else a word unknown.
def unsited_reason(families: dict[str, Counter], words: str) -> str | None:
    here = {kind for counts in families.values() for kind in counts}  # a kind a body is the last of is one all the same: no likeness to offer
    asked = [word for word in words.split(",") if word and word not in here]
    if barren := {word: sorted(sources) for word in asked if (sources := resource_sources(word))}:
        return "; ".join(f"nothing here yields `{word}` — it comes of {', '.join(sources)}" for word, sources in barren.items())
    if near := sorted({kind for kind in here for word in asked if word in kind}):
        return f"`{words}` names no kind here — like it: {', '.join(near)}"
    buildings = load_data("buildings.json")
    known = load_data("species.json").keys() | buildings.keys() | civic_building_ids()  # every kind WB has, hulls aside
    # And every family, present or not, ours among them: on a bare world `trees` or `homes` is no typo, only none.
    known |= {"actors", "buildings", "other", HOMES} | {(entry or {}).get("category") for entry in buildings.values()}
    # A name WB gives a kind per species (`watch_tower` => `watch_tower_civ_…`), none standing here: an absence proven, never a typo.
    named = {word: kinds for word in asked if word not in known and (kinds := sorted(kind for kind in known if kind and _named_by(word, kind)))}
    told = [f"no `{word}` stands here — WB names {_kinds_by(kinds)}" for word, kinds in named.items()]
    if strange := [word for word in asked if not (word in known or word in named or word.startswith("boat_"))]:
        told.append(f"`{', '.join(strange)}` is no kind of the game nor a resource")
    return "; ".join(told) or None


# What a body actually walks between two points: WB paths in eight directions but spends its speed on each step's length, which is the octile distance.
def walk_tiles(dx: int, dy: int) -> float:
    far, near = abs(dx), abs(dy)
    if far < near:
        far, near = near, far
    return far + DIAGONAL_EXTRA * near


# Spelled out because the section was named, or too small for a summary to earn the call it forces — only where that summary is a pure signpost, never traits.
def wants_detail(requested: str | None, count: int) -> bool:
    return not _asks_full(requested) or count < _MIN_SUMMARY_ENTRIES


# A war's two camps, each the crowns WB fields on its side: the main one and those that joined it.
def war_camps(war: dict) -> tuple[set[int], set[int]]:
    attackers, defenders = ({kid for kid in (war.get(f"main_{side}"), *(war.get(f"list_{side}s") or [])) if kid is not None} for side in ("attacker", "defender"))
    return attackers, defenders


# A water word as its kind and id, `lake:4` → `("lake", 4)`, or its family alone, `lake` → `("lake", None)`, for a tool that takes one.
def water_arg(value: str) -> tuple[str, int | None]:
    if not (found := _WATER_ARG.fullmatch(value)):
        raise argparse.ArgumentTypeError(f"{value!r} is no water — `lake:<id>`, `river:<id>` or `sea:<id>` as `geography … waters` lists them, or a family: `lake`")
    return found[1], int(found[2]) if found[2] else None


# A water by its id as `geography … waters` numbers it, `lake:4` → `("lake", 4)` — `None` for any other word, a family `lake` among them.
def water_ref(value: str) -> tuple[str, int] | None:
    return ref if (ref := id_ref(value)) and ref[0] in ("lake", "river", "sea") else None


# Wieldable item asset_ids — `damage` is what tells a weapon from armor in `equipment.json`; the eight boat projectiles that share it never sit in an inventory.
@cache
def weapon_assets() -> frozenset[str]:
    return frozenset(asset for asset, entry in load_data("equipment.json")["items"].items() if "damage" in entry["stats"])


# Where a body stands as to the built: the building `indoors` puts it in, and the structure it stands beside, unsaid where it is that one.
def whereabouts(actor: dict, buildings_by_id: Mapping[int, dict], by_tile: Mapping[tuple, dict]) -> dict:
    inside = indoors(actor, buildings_by_id, by_tile)
    beside = building_at(actor, by_tile)
    return {
        "beside_building": {"asset_id": beside.get("asset_id"), "id": beside["id"], "ruin": is_ruin(beside) or None} if beside and beside is not inside else None,
        "in_building": {"asset_id": inside.get("asset_id"), "id": inside["id"]} if inside else None,
    }


# A `world_time` as the chronicle dates it, both counts 1-based as WB displays them: `t = 1181` is `y20 m9`. A string, not a pair: a roll's line stays on one line.
def world_date(world_time: float) -> str:
    return f"y{world_year(world_time)} m{int(world_time % UNITS_PER_YEAR // UNITS_PER_MONTH) + 1}"


# The world's laws by name, on or off — WB writes a law left untouched as a bare `{"name": …}`, so an absent `boolVal` reads as on.
def world_laws(save: dict) -> dict[str, bool]:
    return {law["name"]: law.get("boolVal", True) for law in (save.get("worldLaws") or {}).get("list") or []}


# The year a `world_time` falls in, 1-based as WB `Date.getYear` shows it (`getYear0` lags one behind): `world_date`'s own, bare.
def world_year(world_time: float) -> int:
    return int(world_time // UNITS_PER_YEAR) + 1


def worldbox_running() -> bool:
    return subprocess.run(["/usr/bin/pgrep", "-i", "worldbox"], capture_output=True, check=False).returncode == 0


# Written aside then swapped in: a crash mid-write leaves the old save whole rather than half a new one. Both scripts that touch the live file go through here.
def write_save(wbox: Path, save: dict) -> None:
    staged = wbox.with_suffix(".wbox.tmp")
    staged.write_bytes(zlib.compress(json.dumps(save, separators=(",", ":"), ensure_ascii=False).encode(), _COMPRESSION))
    staged.replace(wbox)


# An `x,y` tile off the command line, as WB's UI reads them — raising `ArgumentTypeError` is what makes argparse print the usage line rather than a traceback.
def xy_arg(value: str) -> tuple[int, int]:
    try:
        x_str, y_str = value.split(",", 1)
        return int(x_str), int(y_str)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"expected `x,y` (e.g. `415,117`), got {value!r}") from e


# Whole years from a `world_time` stamp to the save's, as WB counts a tenure, a record's age or an item's.
def years_since(timestamp: float, world_time: float) -> int:
    return int((world_time - float(timestamp)) / UNITS_PER_YEAR)


# The town whose zone held the tile a body fell on, as the first chapter save after its death draws them — `None` in the wild, or with no save past it yet.
def zone_at_death(dead: dict) -> dict | None:
    after = next((n for n, hour in _chapter_hours() if hour >= dead["died"]), None)
    return zone_of(dead["x"], dead["y"], _chapter_zones(after)) if after is not None else None


# The town each zone belongs to, by its `(x, y)` in zone units, as a ref: what `zone_of` reads a tile against.
def zone_cities(save: dict) -> dict[tuple[int, int], dict]:
    return {zone_xy(zone): {"id": city["id"], "name": city.get("name")} for city in save.get("cities") or [] for zone in city.get("zones") or []}


# The town whose zone holds a tile, as a ref, `None` in the wild — `tiles … owner`'s own answer, off `zone_cities`.
def zone_of(x: int, y: int, by_zone: Mapping[tuple[int, int], dict]) -> dict | None:
    return by_zone.get((x // ZONE_TILES, y // ZONE_TILES))


# A city zone's `(x, y)`, in zone units. WB omits a zero at save time, so the first row writes no `y` and the first column no `x` — both read 0.
def zone_xy(zone: dict) -> tuple[int, int]:
    return zone.get("x", 0), zone.get("y", 0)
