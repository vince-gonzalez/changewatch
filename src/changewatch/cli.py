#!/usr/bin/env python3
"""
============================================================
changewatch - a doorbell, not a dashboard
F-Keys | www.f-keys.com
------------------------------------------------------------
WHY THIS EXISTS
You can already see what you did. What you cannot see is
whether anyone else did anything about it - the first
citation, the first star from a stranger, the first time your
name appears somewhere you did not put it.

That signal has no instrument. Everything that exists reports
totals, and a total that moves by three is indistinguishable
from noise until you have been staring at it for a month.

So this is built to stay silent. Almost every run should say
nothing happened and exit. A tool that reports every change
reports mostly noise, gets ignored in a week, and joins the
pile of dashboards nobody opens.

THE TWO RULES
  1. Only what somebody ELSE did. Your own commits, your own
     releases and your own citations are not news.
  2. Counters are not events. Downloads wander. A number is
     only worth saying when it steps, and the step is measured
     against what that number normally does - not a constant
     somebody guessed.

Run:  changewatch init          write a config to fill in
      changewatch check         say only what is new
      changewatch check --all   say everything it is watching
============================================================
"""

import argparse
import io
import json
import os
import sys
import datetime

from . import sources

__version__ = "0.1.0"

CONFIG = "changewatch.json"
STATE = ".changewatch-state.json"

TEMPLATE = {
    "_comment": [
        "What you own. Anything left empty is skipped.",
        "you: how to recognise yourself, so your own activity is never",
        "     reported as somebody noticing you.",
    ],
    "you": {
        "orcid": "",
        "names": [],
        "github_logins": [],
    },
    "github_repos": [],
    "zenodo_records": [],
    "pypi": [],
    "npm": [],
    "mention_phrases": [],
    "step": 2.0,
}


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        with io.open(path, encoding="utf-8") as f:
            return json.load(f)
    except ValueError:
        return default


def save_json(path, data):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, sort_keys=True)


def cmd_init(args):
    if os.path.exists(CONFIG) and not args.force:
        print("changewatch: %s already exists. --force to overwrite." % CONFIG)
        return 1
    save_json(CONFIG, TEMPLATE)
    print("changewatch: wrote %s" % CONFIG)
    print("             Fill in `you` first. Everything else is optional,")
    print("             but without `you` it cannot tell a stranger from you.")
    return 0


def stepped(name, now, before, factor):
    """Is this counter's move worth interrupting someone about?

    A counter is boring. It is worth saying only when it moves by more than
    it usually does - which is a multiple of the last value, not a fixed
    number, because 3 more downloads on a package with 4 is a story and 3
    more on a package with 4,000 is Tuesday.
    """
    if before is None:
        return False                      # first sighting is not a change
    if now <= before:
        return False
    gain = now - before
    if before == 0:
        return gain > 0                   # nothing to something is a story
    return gain >= max(3, before * (factor - 1.0))


def cmd_check(args):
    cfg = load_json(CONFIG)
    if cfg is None:
        print("changewatch: no %s here. Run `changewatch init` first." % CONFIG)
        return 2

    you = cfg.get("you") or {}
    if not (you.get("orcid") or you.get("names") or you.get("github_logins")):
        print("changewatch: `you` is empty, so every result would look like a")
        print("             stranger - including your own work. Fill it in.")
        print("             Six citations once looked like an audience and")
        print("             were the author citing himself.")
        return 2

    state = load_json(STATE, {}) or {}
    seen = set(state.get("seen") or [])
    counters = state.get("counters") or {}
    errors = []
    events = []

    if you.get("orcid"):
        events += sources.citations(you["orcid"], you.get("names") or [], errors)
    if cfg.get("github_repos"):
        events += sources.github(cfg["github_repos"],
                                 you.get("github_logins") or [], errors,
                                 os.environ.get("GITHUB_TOKEN"))
    if cfg.get("mention_phrases"):
        events += sources.mentions(cfg["mention_phrases"], errors)

    now_counters = {}
    if cfg.get("zenodo_records"):
        now_counters.update(sources.zenodo(cfg["zenodo_records"], errors))
    if cfg.get("pypi") or cfg.get("npm"):
        now_counters.update(sources.packages(cfg.get("pypi") or [],
                                             cfg.get("npm") or [], errors))

    # The first run has nothing to compare against, so everything looks
    # new - including a Hacker News thread from March. A doorbell that
    # announces five months of history the moment it is plugged in gets
    # unplugged. The first run learns; the second one rings.
    first_run = not state.get("last_run")
    if first_run and not args.all:
        print("changewatch: first run. Learning what is already there rather")
        print("             than reporting it - %d signal(s) recorded as the"
              % (len(events) + len(now_counters)))
        print("             baseline. From now on you will only hear about")
        print("             what happens next.")
        if errors and args.verbose:
            print()
            for e in errors:
                print("  could not reach: %s" % e)
        _remember(state, events, now_counters, args)
        return 0

    fresh = [e for e in events if e["id"] not in seen] if not args.all else events

    steps = []
    factor = float(cfg.get("step") or 2.0)
    for key, value in sorted(now_counters.items()):
        was = (counters.get(key) or {})
        for metric in ("downloads", "views", "weekly"):
            if metric not in value:
                continue
            before = was.get(metric)
            if args.all or stepped(key, value[metric], before, factor):
                steps.append({
                    "what": value.get("title") or key,
                    "metric": metric,
                    "from": before,
                    "to": value[metric],
                    "source": key.split(":")[0],
                })

    # ── say it ───────────────────────────────────────────────
    if not fresh and not steps:
        print("changewatch: nothing. %d signal(s) watched, none of them moved."
              % (len(events) + len(now_counters)))
        if errors and args.verbose:
            for e in errors:
                print("             (could not reach %s)" % e)
        _remember(state, events, now_counters, args)
        return 0

    print("changewatch: somebody did something.")
    print()

    by_kind = {}
    for e in fresh:
        by_kind.setdefault(e["kind"], []).append(e)

    for kind in sorted(by_kind):
        items = by_kind[kind]
        print("  %s (%d)" % (kind.upper(), len(items)))
        for e in items:
            print("    %s" % e["what"])
            line = "      by %s" % e["who"]
            if e.get("about"):
                line += "  -  %s" % e["about"]
            print(line)
            if e.get("url"):
                print("      %s" % e["url"])
        print()

    if steps:
        print("  MOVED (%d)" % len(steps))
        for s in steps:
            was = "-" if s["from"] is None else "{:,}".format(s["from"])
            print("    %-46s %s %s -> %s"
                  % (s["what"][:46], s["metric"], was,
                     "{:,}".format(s["to"])))
        print()

    if errors and args.verbose:
        print("  sources that did not answer:")
        for e in errors:
            print("    %s" % e)
        print()

    _remember(state, events, now_counters, args)
    return 0


def _remember(state, events, counters, args):
    """What was said is not said again. --dry-run leaves the state alone,
    so a first look does not silence the real run."""
    if args.dry_run:
        return
    state["seen"] = sorted(set(state.get("seen") or []) |
                           set(e["id"] for e in events))
    state["counters"] = counters
    state["last_run"] = datetime.datetime.now(
        datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    save_json(STATE, state)


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="changewatch",
        description="A doorbell for your published work: what somebody "
                    "else did, and nothing else.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command")

    i = sub.add_parser("init", help="write a config to fill in")
    i.add_argument("--force", action="store_true")
    i.set_defaults(func=cmd_init)

    c = sub.add_parser("check", help="say only what is new")
    c.add_argument("--all", action="store_true",
                   help="say everything, not only what changed")
    c.add_argument("--dry-run", action="store_true",
                   help="do not remember this run")
    c.add_argument("--verbose", action="store_true",
                   help="name the sources that did not answer")
    c.set_defaults(func=cmd_check)

    args = p.parse_args(argv)
    if not getattr(args, "func", None):
        p.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
