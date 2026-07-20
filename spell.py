#!/usr/bin/env python3
"""React to a Slack message with letter emojis that spell a word.

Usage: spell.py [--dry-run] <message-link> <text...>

Reads SLACK_USER_TOKEN (xoxp-, reactions:write user scope) from the .env
file next to this script (symlinks resolved), falling back to the env var.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API_URL = "https://slack.com/api/reactions.add"
# .env lives next to this script; realpath keeps it working via PATH symlinks
ENV_FILE = os.path.join(os.path.dirname(os.path.realpath(__file__)), ".env")

# Slack shows ~23 reactions max from a single user on one message.
MAX_REACTIONS_PER_USER = 23

BUILTIN_EXTRAS = {
    "a": ["a"],
    "b": ["b"],
    "i": ["information_source"],
    "m": ["m"],
    "o": ["o2"],
    "p": ["parking"],
    "x": ["x"],
}

DIGITS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}

PUNCTUATION = {
    "!": ["alphabet-white-exclamation", "alphabet-yellow-exclamation",
          "exclamation", "grey_exclamation"],
    "?": ["alphabet-white-question", "alphabet-yellow-question",
          "question", "grey_question"],
    "#": ["alphabet-white-hash", "alphabet-yellow-hash", "hash"],
    "@": ["alphabet-white-at", "alphabet-yellow-at"],
}


class PlanError(Exception):
    pass


def parse_env(text):
    """Parse KEY=VALUE lines (optional 'export ' prefix, quotes, # comments)."""
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def load_token():
    try:
        with open(ENV_FILE) as f:
            token = parse_env(f.read()).get("SLACK_USER_TOKEN", "")
    except OSError:
        token = ""
    return token or os.environ.get("SLACK_USER_TOKEN", "")


def candidates_for(char):
    if char.isascii() and char.isalpha():
        c = char.lower()
        return [f"alphabet-white-{c}", f"alphabet-yellow-{c}"] + BUILTIN_EXTRAS.get(c, [])
    if char in DIGITS:
        return [DIGITS[char]]
    if char in PUNCTUATION:
        return list(PUNCTUATION[char])
    return []


def split_args(args):
    """Return (link, text); the message link comes first."""
    if "/archives/" in args[0]:
        return args[0], " ".join(args[1:])
    raise PlanError(
        "first argument must be a Slack message link (use Slack's 'Copy link')"
    )


def parse_message_link(link):
    m = re.search(r"/archives/([A-Z0-9]+)/p(\d{10,})", link)
    if not m:
        raise PlanError(
            f"not a Slack message link: {link}\n"
            "expected .../archives/<CHANNEL>/p<digits> (use Slack's 'Copy link')"
        )
    channel, digits = m.group(1), m.group(2)
    return channel, f"{digits[:-6]}.{digits[-6:]}"


def plan_reactions(text, dead=frozenset(), used=frozenset()):
    """Return [(char, emoji_name)] spelling text, every emoji distinct."""
    used = set(used)
    plan = []
    for char in text:
        if char.isspace():
            continue
        options = candidates_for(char)
        if not options:
            raise PlanError(f"no emoji available for character {char!r}")
        pick = next((o for o in options if o not in used and o not in dead), None)
        if pick is None:
            raise PlanError(
                f"ran out of variants for {char!r}: "
                f"it can appear at most {len(options)} times"
            )
        used.add(pick)
        plan.append((char, pick))
    return plan


def add_reaction(token, channel, ts, name):
    """Call reactions.add; returns None on success or the Slack error string."""
    body = json.dumps({"channel": channel, "timestamp": ts, "name": name})
    req = urllib.request.Request(
        API_URL,
        data=body.encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8",
        },
    )
    try:
        with urllib.request.urlopen(req) as resp:
            payload = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            time.sleep(int(e.headers.get("Retry-After", "3")))
            return add_reaction(token, channel, ts, name)
        return f"http_{e.code}"
    return None if payload.get("ok") else payload.get("error", "unknown_error")


def main(argv):
    args = [a for a in argv if a != "--dry-run"]
    dry_run = len(args) != len(argv)
    if len(args) < 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2

    link, text = split_args(args)
    channel, ts = parse_message_link(link)
    plan = plan_reactions(text)

    if len(plan) > MAX_REACTIONS_PER_USER:
        print(
            f"warning: {len(plan)} reactions planned; Slack caps around "
            f"{MAX_REACTIONS_PER_USER} per user per message",
            file=sys.stderr,
        )

    if dry_run:
        for char, name in plan:
            print(f"{char} -> :{name}:")
        return 0

    token = load_token()
    if not token.startswith("xoxp-"):
        print(
            f"no xoxp- user token found: put SLACK_USER_TOKEN=xoxp-... in {ENV_FILE}",
            file=sys.stderr,
        )
        return 2

    dead, used, failed = set(), set(), []
    for i, (char, name) in enumerate(plan):
        if i:
            # Slack keeps reaction order at whole-second precision and shows
            # same-second reactions alphabetically; space them out so display
            # order survives a client re-fetch.
            time.sleep(1)
        # replan this character if an earlier failure consumed its variant
        if name in dead or name in used:
            try:
                name = plan_reactions(char, dead=dead, used=used)[0][1]
            except PlanError:
                failed.append(char)
                continue
        while True:
            err = add_reaction(token, channel, ts, name)
            if err is None:
                used.add(name)
                print(f"{char} -> :{name}:")
                break
            if err == "invalid_name":
                dead.add(name)  # variant missing from workspace, never retry it
            elif err == "already_reacted":
                used.add(name)
            else:
                print(f"{char} -> :{name}: failed ({err})", file=sys.stderr)
                failed.append(char)
                break
            try:
                name = plan_reactions(char, dead=dead, used=used)[0][1]
            except PlanError:
                failed.append(char)
                break

    if failed:
        print(f"could not place: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except PlanError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
