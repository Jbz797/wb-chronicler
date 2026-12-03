#!/usr/bin/env python3

# Where the chronicle names something: each sentence of its chapters that carries a tag, `p46`, or a phrase as the sentence reads, `la reine` — whole,
# with its chapter and line, where a `git grep` hands back a paragraph to cut by hand. `--around` adds the sentences beside it, within its paragraph.

import re
import sys
from argparse import ArgumentTypeError
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "lib"))

from shared import SAVES_DIR, TAG_MARK, emit, hand_usage, kept_deaths, latest_chapter, limit_arg, load_save, unmarked

# A tag's letter, the save list its ids live in, its noun and whether `history entity` outlives it — a body (`p`) is also sought in the death register.
_KINDS = {
    "a": ("languages", "language", True),
    "b": ("books", "book", False),
    "c": ("cities", "city", True),
    "e": ("religions", "religion", True),
    "f": ("families", "family", True),
    "i": ("alliances", "alliance", True),
    "k": ("kingdoms", "kingdom", True),
    "l": ("clans", "clan", True),
    "o": ("actors_data", "boat", False),
    "p": ("actors_data", "body", False),
    "t": ("cultures", "culture", True),
    "u": ("subspecies", "subspecies", True),
    "w": ("wars", "war", True),
}

_LIMIT = 10  # the sentences kept unless `--limit` says otherwise: the latest, where the story stands

# A sentence of a line, its closing quote kept with it: it ends where a capital, a dash or a tag follows, never before a word going on (`demanda-t-elle`)
_SENTENCE = re.compile(r"\S.*?(?:[.!?…]+(?:\s?[»”])?(?=\s+[^a-zà-ÿ\s]|\s*$)|$)")

_TAG = re.compile(r"\[?([a-z]) ?(\d+)(?: [^\]]*)?\]?")  # `p46`, as `--to` aims at one, or the tag as the prose writes it: `[p 46 `, `[p 46 Name]`
_USAGE = "usage: chapter/cited.py <p46|phrase> [--around n] [--limit n|all] [C<n>]\neach field and option: `gloss chapter.cited`"


# Each sentence that names `sought`, chapter by chapter up to `upto`, with `around` neighbours each side: a tag by its letter and id, a phrase by its words.
def _cited(sought: str, upto: int, around: int) -> list[dict]:
    if tag := _TAG.fullmatch(sought.strip()):
        kind, tag_id = tag.groups()

        def names(sentence: str) -> bool:
            return any(mark["kind"] == kind and mark["id"] == tag_id for mark in TAG_MARK.finditer(sentence))
    else:
        phrase = sought.casefold()

        def names(sentence: str) -> bool:
            return phrase in unmarked(sentence).casefold()  # the sentence as it reads, a tag by its name: `la reine`, `Creaker` alike

    rows = []
    for n in range(1, upto + 1):
        if not (path := SAVES_DIR / f"C{n}" / "chapter.md").exists():
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            sentences = _SENTENCE.findall(line)
            rows += (
                {"chapter": f"C{n}", "line": number, "text": " ".join(sentences[max(i - around, 0) : i + around + 1])}
                for i, sentence in enumerate(sentences)
                if names(sentence)
            )
    return rows


# Why a search found nothing: a tag tells a real entity, named, from an id no save of the world knows — a typo, or a thing gone before that save.
def _uncited(sought: str, upto: int) -> str:
    none = f"✗ no sentence of the chronicle names `{sought}`"
    if not (tag := _TAG.fullmatch(sought.strip())) or tag[1] not in _KINDS or not (path := SAVES_DIR / f"C{upto}" / "map.wbox").exists():
        return none
    kind, tag_id = tag[1], int(tag[2])
    collection, noun, outlived = _KINDS[kind]
    save = load_save(path)
    found = next((entry for entry in save.get(collection) or [] if entry.get("id") == tag_id), None)
    if found is not None and collection == "actors_data" and (kind == "o") != str(found.get("asset_id")).startswith("boat_"):
        found = None  # a boat and a body share the actors' list: each letter keeps its own
    if found is None and kind == "p":
        found = kept_deaths(save).get(tag_id)
    if found is not None:
        return f"{none}, though {found.get('name') or 'a nameless one'} ({kind}{tag_id}) is real"
    gone = f": mistyped, or gone before it — `history entity {noun} {tag_id}`" if outlived else ": mistyped?"
    return f"{none}, and no {noun} of C{upto} has id {tag_id}{gone}"


# The value of `flag` taken out of the call, the rest left as they were — `None` unasked.
def _taken(argv: list[str], flag: str) -> tuple[str | None, list[str]]:
    if flag not in argv:
        return None, argv
    at = argv.index(flag)
    return (argv[at + 1] if at + 1 < len(argv) else ""), argv[:at] + argv[at + 2 :]


def main(argv: list[str]) -> int:
    around, argv = _taken(argv, "--around")
    limit, argv = _taken(argv, "--limit")
    chapter = next((arg for arg in argv if arg[:1] == "C" and arg[1:].isdigit()), None)
    words = [arg for arg in argv if arg != chapter]
    if len(words) != 1 or words[0].startswith("-"):
        return hand_usage(_USAGE, words)
    if around is not None and not around.isdigit():
        print(f"✗ `--around {around}`: a number of sentences each side", file=sys.stderr)
        return 2
    try:
        kept = _LIMIT if limit is None else limit_arg(limit)
    except ArgumentTypeError as e:
        print(f"✗ --limit: {e}", file=sys.stderr)
        return 2
    upto = int(chapter[1:]) if chapter else latest_chapter()
    if not (rows := _cited(words[0], upto, int(around or 0))):
        print(_uncited(words[0], upto), file=sys.stderr)
        return 1
    if kept and len(rows) > kept:
        print(f"⚠ sentences: {len(rows)}, the latest {kept} — `--limit all` for every one", file=sys.stderr)
        rows = rows[-kept:]
    emit(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
