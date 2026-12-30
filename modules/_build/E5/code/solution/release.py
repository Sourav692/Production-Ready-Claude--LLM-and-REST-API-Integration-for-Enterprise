"""Which version of the triage prompt does a shop get? The answer is in a file, so that a change needs no deployment.

python release.py                                  show it, for each shop
python release.py shadow v2                        v2 works behind the scenes, and nobody sees its answers
python release.py candidate v2 --percent 10        about 10 of 100 shops get v2
python release.py candidate v2 --shops second_shop these shops get v2, whatever the percentage says
python release.py easy v3                          easy tickets go to v3, for all shops
python release.py promote                          the candidate becomes the stable version
python release.py rollback                         back to the last stable version, at once"""
import argparse
import getpass
import hashlib
import json
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from prompts import PROMPTS, Prompt
from tenants import TENANTS

log = logging.getLogger("claude")
NAME = "triage"  # the only prompt with a rollout so far
PASSED = Path(os.getenv("PASSED_FILE", "passed.json"))  # evals.py writes here what has passed


class Release(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)  # a typing error in the file must not be ignored
    stable: str = "v1"
    candidate: str | None = None
    percent: int = Field(0, ge=0, le=100)
    shops: frozenset[str] = frozenset()  # these get the candidate, whatever percent says
    shadow: bool = False  # the candidate answers too, but only for our statistics
    easy: str | None = None  # the version for easy tickets
    previous: str | None = None  # was stable before the last promotion

    @model_validator(mode="after")
    def known(self):
        for version in filter(None, (self.stable, self.candidate, self.easy, self.previous)):
            if (NAME, version) not in PROMPTS:
                raise ValueError(f"there is no {NAME}@{version}")
        if wrong := self.shops - TENANTS.keys():
            raise ValueError(f"unknown shops: {sorted(wrong)}")
        return self


# [read]
last_good: Release | None = None


def read() -> Release:
    """Read for every ticket. A damaged file must not stop the shops, so the last good one stays."""
    global last_good
    # ponytail: one file on one machine. With several servers, put it into a database or a service for feature flags
    try:
        last_good = Release.model_validate_json(where().read_bytes())
    except FileNotFoundError:
        last_good = last_good or Release()
    except (ValidationError, OSError) as e:
        if last_good is None:
            raise  # at the start, a person is watching
        log.error("release file is damaged, going on with the last good one cause=%s", type(e).__name__)
    return last_good
# [/read]


def where() -> Path:
    return Path(os.getenv("RELEASE_FILE", "release.json"))


# [choose]
def bucket(shop: str, candidate: str) -> int:
    """A number from 0 to 99 that stays the same for this shop and this candidate, on every machine."""
    return int(hashlib.sha256(f"{NAME}:{candidate}:{shop}".encode()).hexdigest(), 16) % 100


def gets_candidate(release: Release, shop: str) -> bool:
    return bool(release.candidate) and (shop in release.shops or bucket(shop, release.candidate) < release.percent)


HINGLISH = {"hai", "hain", "nahi", "mera", "meri", "mere", "kar", "karo", "kya", "ka", "ki", "ko", "se", "aur", "abhi"}


def is_easy(text: str) -> bool:
    """Decided before any model has read the ticket. When in doubt, it is not easy."""
    return text.isascii() and len(text) <= 300 and not HINGLISH & set(text.lower().split())


def choose(shop: str, text: str = "", release: Release | None = None) -> Prompt:
    release = release or read()
    version = release.candidate if gets_candidate(release, shop) else release.stable
    if release.easy and text and is_easy(text):
        version = release.easy
    return PROMPTS[(NAME, version)]
# [/choose]


# [write]
def key(version: str, easy: str | None = None) -> str:
    """What an eval has tested. A pair of versions needs an eval of its own."""
    return "+".join(PROMPTS[(NAME, v)].fingerprint for v in (version, easy) if v)


def check_passed(release: Release) -> None:
    passed = json.loads(PASSED.read_text(encoding="utf-8")) if PASSED.exists() else {}
    for version in filter(None, (release.stable, release.candidate)):
        if version == "v1" and not release.easy:
            continue  # was here before the evals
        if key(version, release.easy) not in passed:
            easy = f" --easy {release.easy}" if release.easy else ""
            sys.exit(f"Not released. This has not passed yet: python evals.py golden.jsonl --version {version}{easy}")


def write(release: Release) -> None:
    text = release.model_dump_json(indent=2)
    new = where().with_suffix(".new")
    new.write_text(text + "\n", encoding="utf-8")
    os.replace(new, where())  # a reader sees the old file or the new one, never half of it
    with open(where().with_suffix(".log"), "a", encoding="utf-8") as history:
        history.write(json.dumps({"at": datetime.now(UTC).isoformat(timespec="seconds"), "who": getpass.getuser(),
                                  **json.loads(text)}) + "\n")


def rolled_back(release: Release) -> Release:
    """Drops the candidate and the easy version. If there is neither, the version before the last promotion is back."""
    if release.candidate or release.easy:
        return Release(stable=release.stable, previous=release.previous)
    return Release(stable=release.previous or release.stable)
# [/write]


def show(release: Release) -> None:
    print(f"stable {release.stable}, candidate {release.candidate or 'none'}"
          + (f" ({'shadow, ' if release.shadow else ''}{release.percent} percent)" if release.candidate else "")
          + f", easy tickets {release.easy or 'like the others'}")
    for shop in TENANTS:
        prompt = choose(shop, release=release)
        number = f"   bucket {bucket(shop, release.candidate)}" if release.candidate else ""
        print(f"{shop:<12} {prompt.label}  {prompt.fingerprint}  {prompt.model}{number}")


def main(args: argparse.Namespace) -> None:
    old = read()
    match args.command:
        case None:
            return show(old)
        case "rollback":
            new = rolled_back(old)  # needs no eval and no other question. It has to work at 3 in the morning
        case "promote":
            if not old.candidate:
                sys.exit("There is no candidate.")
            new = Release(stable=old.candidate, previous=old.stable, easy=old.easy)
        case "shadow":
            new = Release(stable=old.stable, candidate=args.version, shadow=True, easy=old.easy, previous=old.previous)
        case "easy":
            new = Release(**{**old.model_dump(), "easy": args.version})
        case "candidate":
            new = Release(stable=old.stable, candidate=args.version, percent=args.percent, shops=frozenset(args.shops),
                          easy=old.easy, previous=old.previous)
    if args.command != "rollback":
        check_passed(new)
    write(new)
    show(new)


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command")
    for name in ("shadow", "easy", "candidate"):
        commands.add_parser(name).add_argument("version")
    commands.choices["candidate"].add_argument("--percent", type=int, default=0)
    commands.choices["candidate"].add_argument("--shops", nargs="*", default=[])
    commands.add_parser("promote")
    commands.add_parser("rollback")
    try:
        main(parser.parse_args())
    except ValidationError as e:
        sys.exit("; ".join(x["msg"] for x in e.errors()))
