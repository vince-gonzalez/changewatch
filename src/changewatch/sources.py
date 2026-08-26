#!/usr/bin/env python3
"""
============================================================
sources - where a signal that someone noticed comes from
F-Keys | www.f-keys.com
------------------------------------------------------------
WHY THIS EXISTS
A change you made is not news. You made it. The only changes
worth an interruption are the ones made by somebody else:
a citation, a star, an issue, a mention.

So every source here answers one question - did anyone else
do anything - and each one is written to be quiet. A source
that cannot tell your own activity from a stranger's will
ring on your own deposits and be muted inside a week, which
is the failure mode this whole design is built against.

The self-citation case is not hypothetical. The first ORCID
this was pointed at reported six citations. All six were the
author citing himself, doubled because Zenodo mints a DOI per
version. Six is a number that would have felt like an
audience. The real figure was zero.

WHAT IS REACHABLE, MEASURED
  OpenAlex     citations, free, no key
  GitHub       stars, forks, watchers, issues, free
  Zenodo       views and downloads per record, free
  PyPI / npm   download counts, free
  Hacker News  mentions via Algolia, free, no key
               - quote the phrase: bare `gonzalgo` matches
                 "Gonzalo Guerrero" 1,254 times, `"gonzalgo"`
                 matches nothing
  Bluesky      403 without auth as of 2026-08
  Reddit       403 to unknown clients as of 2026-08
  X            paid only
============================================================
"""

import json
import urllib.error
import urllib.parse
import urllib.request

UA = ("changewatch/0.1 (+https://github.com/vince-gonzalez/changewatch; "
      "hello@f-keys.com)")


def get(url, headers=None, timeout=25):
    """Returns (data, error). A dead source is never fatal - it reports
    itself and the rest of the run continues."""
    hdrs = {"User-Agent": UA, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    try:
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace")), None
    except urllib.error.HTTPError as e:
        return None, "HTTP %s" % e.code
    except Exception as e:
        return None, type(e).__name__


def norm(name):
    return " ".join((name or "").lower().replace(".", " ").split())


# ── citations ────────────────────────────────────────────────
def citations(orcid, own_names, errors):
    """Works citing yours, by anyone who is not you.

    Every citing work has its authors checked against your ORCID and your
    own names. A self-citation is not somebody noticing; it is you filing.
    """
    events = []
    author, err = get("https://api.openalex.org/authors/https://orcid.org/%s"
                      % orcid.strip())
    if err:
        errors.append("openalex author: %s" % err)
        return events

    works, err = get(author["works_api_url"] + "&per-page=200")
    if err:
        errors.append("openalex works: %s" % err)
        return events

    mine = set(norm(n) for n in own_names)
    orcid_url = "https://orcid.org/" + orcid.strip()

    for work in works.get("results") or []:
        if not work.get("cited_by_count"):
            continue
        wid = work["id"].rsplit("/", 1)[-1]
        citing, err = get("https://api.openalex.org/works"
                          "?filter=cites:%s&per-page=100" % wid)
        if err:
            errors.append("openalex cites %s: %s" % (wid, err))
            continue

        for c in citing.get("results") or []:
            authors, is_self = [], False
            for a in c.get("authorships") or []:
                person = a.get("author") or {}
                authors.append(person.get("display_name") or "")
                if person.get("orcid") == orcid_url:
                    is_self = True
                if norm(person.get("display_name")) in mine:
                    is_self = True
            if is_self:
                continue

            events.append({
                "kind": "citation",
                "id": "citation:%s:%s" % (wid, c["id"].rsplit("/", 1)[-1]),
                "what": (c.get("display_name") or "an untitled work")[:120],
                "who": ", ".join(a for a in authors if a)[:80] or "unknown",
                "url": c.get("doi") or c.get("id"),
                "about": (work.get("display_name") or "")[:80],
            })
    return events


# ── github ───────────────────────────────────────────────────
def github(repos, own_logins, errors, token=None):
    """Stars, forks, watchers and issues from anyone who is not you.

    GitHub answers 401 to an unauthenticated request for stargazers as of
    August 2026, so a token is required rather than optional. Saying that
    once is more use than eight identical 401s.
    """
    events = []
    if not token:
        errors.append(
            "github: needs a token; these endpoints answer 401 without one. "
            "Set GITHUB_TOKEN to a read-only classic token, or in a workflow "
            "the built-in secrets.GITHUB_TOKEN already works.")
        return events
    headers = {"Authorization": "Bearer %s" % token}
    mine = set(l.lower() for l in own_logins)

    for full in repos:
        for what, path in (("star", "stargazers"), ("fork", "forks"),
                           ("watcher", "subscribers")):
            data, err = get("https://api.github.com/repos/%s/%s?per_page=100"
                            % (full, path), headers=headers)
            if err:
                errors.append("github %s %s: %s" % (full, path, err))
                continue
            for item in data or []:
                login = ((item.get("owner") or item).get("login") or "").lower()
                if not login or login in mine:
                    continue
                events.append({
                    "kind": what,
                    "id": "%s:%s:%s" % (what, full, login),
                    "what": full,
                    "who": login,
                    "url": "https://github.com/%s" % full,
                })

        data, err = get("https://api.github.com/repos/%s/issues"
                        "?state=all&per_page=50" % full, headers=headers)
        if err:
            errors.append("github %s issues: %s" % (full, err))
            continue
        for item in data or []:
            login = ((item.get("user") or {}).get("login") or "").lower()
            if not login or login in mine:
                continue
            kind = "pull request" if item.get("pull_request") else "issue"
            events.append({
                "kind": kind,
                "id": "%s:%s:%s" % (kind.replace(" ", "_"), full, item["number"]),
                "what": "%s #%s - %s" % (full, item["number"],
                                         (item.get("title") or "")[:60]),
                "who": login,
                "url": item.get("html_url"),
            })
    return events


# ── mentions ─────────────────────────────────────────────────
def mentions(phrases, errors):
    """Hacker News, exact phrase only.

    Quoting is not optional. Bare `gonzalgo` returns 1,254 stories, almost
    all of them about a man named Gonzalo; `"gonzalgo"` returns none. An
    unquoted search here would ring every day about strangers.
    """
    events = []
    for phrase in phrases:
        quoted = '"%s"' % phrase.strip('"')
        url = ("https://hn.algolia.com/api/v1/search?query=%s"
               "&restrictSearchableAttributes=title,url,story_text,comment_text"
               % urllib.parse.quote(quoted))
        data, err = get(url)
        if err:
            errors.append("hn %s: %s" % (phrase, err))
            continue
        for hit in (data.get("hits") or [])[:20]:
            # Algolia still tokenises inside quotes. Asked for
            # "openapi-drift" it returned a story titled "How do you catch
            # OpenAPI drift before the UI breaks?" - two words, not the
            # token, and not about anybody's package. The search engine's
            # idea of a phrase is not ours, so the text is checked here.
            blob = " ".join(str(hit.get(k) or "") for k in
                            ("title", "story_text", "comment_text", "url")).lower()
            if phrase.strip('"').lower() not in blob:
                continue
            oid = hit.get("objectID")
            events.append({
                "kind": "mention",
                "id": "hn:%s" % oid,
                "what": (hit.get("title") or hit.get("comment_text")
                         or "")[:110],
                "who": hit.get("author") or "unknown",
                "url": "https://news.ycombinator.com/item?id=%s" % oid,
                "about": phrase,
                "when": hit.get("created_at") or "",
            })
    return events


# ── counters ─────────────────────────────────────────────────
# These are the noisy ones. They move every day for no reason, so they are
# never events on their own - they are numbers the caller compares against
# what it saw last time, and only a step change is worth saying.
def zenodo(record_ids, errors):
    out = {}
    for rid in record_ids:
        data, err = get("https://zenodo.org/api/records/%s" % rid)
        if err:
            errors.append("zenodo %s: %s" % (rid, err))
            continue
        stats = data.get("stats") or {}
        out["zenodo:%s" % rid] = {
            "downloads": stats.get("unique_downloads") or 0,
            "views": stats.get("unique_views") or 0,
            "title": ((data.get("metadata") or {}).get("title") or "")[:70],
        }
    return out


def packages(pypi_names, npm_names, errors):
    out = {}
    for name in pypi_names:
        data, err = get("https://pypistats.org/api/packages/%s/recent" % name)
        if err:
            errors.append("pypi %s: %s" % (name, err))
            continue
        out["pypi:%s" % name] = {
            "weekly": ((data.get("data") or {}).get("last_week")) or 0,
            "title": name,
        }
    for name in npm_names:
        data, err = get("https://api.npmjs.org/downloads/point/last-week/%s"
                        % name.replace("/", "%2f"))
        if err:
            errors.append("npm %s: %s" % (name, err))
            continue
        out["npm:%s" % name] = {"weekly": data.get("downloads") or 0,
                                "title": name}
    return out
