#!/usr/bin/env python3
"""Send a Slack message spelled in emoji letters.

Usage: send.py [--dry-run] <target> <text...>

The target is a Slack message link (posts a thread reply on that message),
a conversation link without the /p part, or a bare conversation ID like
D0123ABCDEF (both post a top-level message in that channel or DM).

Reads SLACK_USER_TOKEN (xoxp-, chat:write user scope) from the .env file
next to this script (symlinks resolved), falling back to the env var.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

# resolve the symlink so `import spell` works when run as ~/.local/bin/send
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

from spell import ENV_FILE, PlanError, candidates_for, load_token

API_URL = "https://slack.com/api/chat.postMessage"

# real conversation IDs (C0123ABCDEF) have a digit second; words don't
BARE_ID_RE = re.compile(r"^[CDG][0-9][A-Z0-9]{6,}$")


def parse_target(arg):
    """Return (channel, thread_ts or None) from a link or bare ID, else None."""
    m = re.search(r"/archives/([A-Z0-9]+)(?:/p(\d{10,}))?", arg)
    if m:
        channel, digits = m.group(1), m.group(2)
        if digits:
            return channel, f"{digits[:-6]}.{digits[-6:]}"
        return channel, None
    if BARE_ID_RE.match(arg):
        return arg, None
    return None


def split_args(args):
    """Return ((channel, thread_ts), text); the target comes first."""
    target = parse_target(args[0])
    if target:
        return target, " ".join(args[1:])
    raise PlanError(
        "first argument must be a Slack message/conversation link or a "
        "bare ID like C0123ABCDEF (use Slack's 'Copy link')"
    )


# emoji glyphs are wide, so a single space barely reads as a word break
WORD_GAP = "   "


def compose(text):
    """Return text rendered as emoji shortcodes, with widened word gaps."""
    parts = []
    for char in text:
        if char.isspace():
            parts.append(WORD_GAP)
            continue
        options = candidates_for(char)
        if not options:
            raise PlanError(f"no emoji available for character {char!r}")
        parts.append(f":{options[0]}:")
    return "".join(parts)


def post_message(token, channel, text, thread_ts=None):
    """Call chat.postMessage; returns None on success or the Slack error string."""
    body = {"channel": channel, "text": text}
    if thread_ts:
        body["thread_ts"] = thread_ts
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode(),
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
            return post_message(token, channel, text, thread_ts)
        return f"http_{e.code}"
    return None if payload.get("ok") else payload.get("error", "unknown_error")


def main(argv):
    args = [a for a in argv if a != "--dry-run"]
    dry_run = len(args) != len(argv)
    if len(args) < 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2

    (channel, thread_ts), text = split_args(args)
    if not text.strip():
        print(__doc__.strip(), file=sys.stderr)
        return 2
    message = compose(text)

    if dry_run:
        print(message)
        return 0

    token = load_token()
    if not token.startswith("xoxp-"):
        print(
            f"no xoxp- user token found: put SLACK_USER_TOKEN=xoxp-... in {ENV_FILE}",
            file=sys.stderr,
        )
        return 2

    err = post_message(token, channel, message, thread_ts)
    if err:
        print(f"failed ({err})", file=sys.stderr)
        if err == "missing_scope":
            print(
                "the app needs the chat:write user scope: add it to the "
                "manifest and reinstall (see README)",
                file=sys.stderr,
            )
        return 1
    print(message)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except PlanError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
