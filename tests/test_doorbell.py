#!/usr/bin/env python3
"""
============================================================
test_doorbell - it stays quiet, and it rings
F-Keys | www.f-keys.com
------------------------------------------------------------
WHY THIS EXISTS
Two failures kill this tool and neither shows up as an error.

If it rings too often it gets ignored, and then a real
citation arrives and nobody looks. If it never rings it is
indistinguishable from broken, and you find out months late.

So the suite proves both directions on every filter: the
thing that must be silenced is silenced, and the thing that
must ring rings. No network - every source is a fixture,
because a test that needs the internet is a test that fails
for reasons that are nobody's fault.

Run:  python tests/test_doorbell.py
============================================================
"""

import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from changewatch import sources          # noqa: E402
from changewatch.cli import stepped, cmd_check, TEMPLATE   # noqa: E402

failures = []


def check(name, got, want):
    if got != want:
        failures.append("%s\n      got:      %r\n      expected: %r"
                        % (name, got, want))


# ── the counter threshold ────────────────────────────────────
# A number that wanders is not news. These are the judgements that
# decide whether someone gets interrupted.
check("a first sighting is not a change", stepped("x", 100, None, 2.0), False)
check("a number going down is not news", stepped("x", 90, 100, 2.0), False)
check("no movement is not news", stepped("x", 100, 100, 2.0), False)
check("daily wobble on a big number stays quiet",
      stepped("x", 4003, 4000, 2.0), False)
check("a big number doubling rings", stepped("x", 8000, 4000, 2.0), True)
check("nothing to something always rings", stepped("x", 1, 0, 2.0), True)
check("small absolute moves stay quiet", stepped("x", 6, 4, 2.0), False)
check("a small number doubling clears the floor of 3",
      stepped("x", 12, 4, 2.0), True)


# ── the mention filter ───────────────────────────────────────
# Algolia tokenises inside quotes. Asked for "openapi-drift" it returned a
# thread titled "How do you catch OpenAPI drift before the UI breaks?" -
# two words, five months old, about nobody's package.
REAL_HIT = {"objectID": "1", "title": "I have been using openapi-drift in CI",
            "author": "someone", "created_at": "2026-08-26T00:00:00Z"}
FAKE_HIT = {"objectID": "2",
            "title": "Ask HN: How do you catch OpenAPI drift before the UI breaks?",
            "author": "losalah", "created_at": "2026-03-04T09:29:22Z"}


def fake_get(payload):
    def _get(url, headers=None, timeout=25):
        return payload, None
    return _get


original_get = sources.get
try:
    sources.get = fake_get({"hits": [REAL_HIT, FAKE_HIT]})
    errors = []
    found = sources.mentions(["openapi-drift"], errors)
    check("the real mention is kept", len(found), 1)
    check("and it is the right one", found[0]["id"], "hn:1")
finally:
    sources.get = original_get


# ── self-citation ────────────────────────────────────────────
ORCID = "0009-0005-3640-014X"
AUTHOR = {"works_api_url": "https://example.invalid/works"}
MY_WORK = {"id": "https://openalex.org/W1", "display_name": "My paper",
           "cited_by_count": 2}


def citing_payload(authorships):
    return {"results": [{"id": "https://openalex.org/W9",
                         "display_name": "The citing work",
                         "doi": "https://doi.org/10.0/x",
                         "authorships": authorships}]}


def run_citations(authorships):
    calls = {"n": 0}

    def _get(url, headers=None, timeout=25):
        calls["n"] += 1
        if "authors/" in url:
            return AUTHOR, None
        if "cites:" in url:
            return citing_payload(authorships), None
        return {"results": [MY_WORK]}, None

    original = sources.get
    sources.get = _get
    try:
        return sources.citations(ORCID, ["Vincent Gonzalez"], [])
    finally:
        sources.get = original


me_by_orcid = [{"author": {"display_name": "V Gonzalez",
                           "orcid": "https://orcid.org/" + ORCID}}]
me_by_name = [{"author": {"display_name": "Vincent  Gonzalez", "orcid": None}}]
a_stranger = [{"author": {"display_name": "Someone Else", "orcid": None}}]

check("citing yourself, matched by ORCID, is silenced",
      run_citations(me_by_orcid), [])
check("citing yourself, matched by name, is silenced",
      run_citations(me_by_name), [])
check("a stranger citing you rings", len(run_citations(a_stranger)), 1)
check("and it says who", run_citations(a_stranger)[0]["who"], "Someone Else")


# ── the whole command ────────────────────────────────────────
class Args(object):
    def __init__(self, **kw):
        self.all = kw.get("all", False)
        self.dry_run = kw.get("dry_run", False)
        self.verbose = kw.get("verbose", False)


def in_dir(fn):
    d = tempfile.mkdtemp(prefix="cw-")
    cwd = os.getcwd()
    os.chdir(d)
    try:
        return fn()
    finally:
        os.chdir(cwd)
        shutil.rmtree(d, ignore_errors=True)


def write_config(**over):
    cfg = json.loads(json.dumps(TEMPLATE))
    cfg["you"] = {"orcid": "", "names": ["Vincent Gonzalez"],
                  "github_logins": ["vince-gonzalez"]}
    cfg.update(over)
    with io.open("changewatch.json", "w", encoding="utf-8") as f:
        json.dump(cfg, f)


def test_no_config():
    return cmd_check(Args())


check("no config is an error, not a pass", in_dir(test_no_config), 2)


def test_empty_you():
    with io.open("changewatch.json", "w", encoding="utf-8") as f:
        json.dump(TEMPLATE, f)
    return cmd_check(Args())


check("an empty identity refuses to run", in_dir(test_empty_you), 2)


def test_first_then_ring():
    write_config(mention_phrases=["openapi-drift"])
    original = sources.get
    sources.get = fake_get({"hits": [REAL_HIT]})
    try:
        first = cmd_check(Args())
        state = json.load(io.open(".changewatch-state.json", encoding="utf-8"))
        learned = "hn:1" in (state.get("seen") or [])

        # a second, genuinely new mention arrives
        sources.get = fake_get({"hits": [REAL_HIT, dict(
            REAL_HIT, objectID="3", title="openapi-drift found a bug for us")]})
        second = cmd_check(Args())
        state2 = json.load(io.open(".changewatch-state.json", encoding="utf-8"))
        return first, learned, second, "hn:3" in (state2.get("seen") or [])
    finally:
        sources.get = original


first, learned, second, remembered = in_dir(test_first_then_ring)
check("the first run exits quietly", first, 0)
check("and records what was already there", learned, True)
check("a later run still exits 0", second, 0)
check("and remembers the new one so it is not repeated", remembered, True)


if failures:
    print("test_doorbell: %d FAILED\n" % len(failures))
    for f in failures:
        print("  - " + f + "\n")
    sys.exit(1)

print("test_doorbell: 20 cases ok")
