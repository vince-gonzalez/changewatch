```
╔══════════════════════════════════════════════════════════════════════════════════════════════════╗
║                                                                                                  ║
║   ██████╗██╗  ██╗ █████╗ ███╗   ██╗ ██████╗ ███████╗██╗    ██╗ █████╗ ████████╗ ██████╗██╗  ██╗  ║
║  ██╔════╝██║  ██║██╔══██╗████╗  ██║██╔════╝ ██╔════╝██║    ██║██╔══██╗╚══██╔══╝██╔════╝██║  ██║  ║
║  ██║     ███████║███████║██╔██╗ ██║██║  ███╗█████╗  ██║ █╗ ██║███████║   ██║   ██║     ███████║  ║
║  ██║     ██╔══██║██╔══██║██║╚██╗██║██║   ██║██╔══╝  ██║███╗██║██╔══██║   ██║   ██║     ██╔══██║  ║
║  ╚██████╗██║  ██║██║  ██║██║ ╚████║╚██████╔╝███████╗╚███╔███╔╝██║  ██║   ██║   ╚██████╗██║  ██║  ║
║   ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝ ╚═════╝ ╚══════╝ ╚══╝╚══╝ ╚═╝  ╚═╝   ╚═╝    ╚═════╝╚═╝  ╚═╝  ║
║                                                                                                  ║
║                                a doorbell for your published work                                ║
║                                                                                                  ║
╚══════════════════════════════════════════════════════════════════════════════════════════════════╝
```
You can already see what you did. What you cannot see is whether anyone else
did anything about it.

The first citation. The first star from a stranger. The first time your name
appears somewhere you did not put it. That signal has no instrument -
everything that exists reports totals, and a total that moves by three is
indistinguishable from noise until you have watched it for a month.

**This is a doorbell, not a dashboard.** Almost every run says nothing
happened and exits.

```
pip install changewatch
changewatch init          # writes a config to fill in
changewatch check         # says only what is new
```

## The two rules

**1. Only what somebody else did.** Your own commits, releases and citations
are not news. You made them.

**2. A counter is not an event.** Downloads wander. A number is worth saying
only when it steps, and the step is measured against what that number normally
does - three more downloads on a package with four is a story, three more on a
package with four thousand is Tuesday.

## Why the first rule is the whole design

The first ORCID this was pointed at reported **six citations**.

All six were the author citing himself, doubled because Zenodo mints a DOI per
version. Six is a number that feels like an audience. The real figure was
zero.

A tool that cannot tell your own activity from a stranger's will ring on your
own deposits, get muted inside a week, and then be silent on the day something
real happens. So every source checks: your ORCID, your names, your logins.

## What it watches

| Source | What rings | Key |
|---|---|---|
| **OpenAlex** | a work cites yours, by anyone who is not you | none |
| **GitHub** | a star, fork, watcher, issue or PR from a stranger | `GITHUB_TOKEN` |
| **Hacker News** | your exact phrase appears | none |
| **Zenodo** | views or downloads step | none |
| **PyPI / npm** | weekly downloads step | none |

`GITHUB_TOKEN` is required, not optional - those endpoints answer `401`
without one. In a workflow the built-in `secrets.GITHUB_TOKEN` already works.

**Not reachable:** Bluesky and Reddit both answer `403` to unknown clients as
of August 2026, and X is paid-only. Measured, not assumed.

## It does not trust the search engine

Algolia tokenises inside quotes. Asked for `"openapi-drift"` it returns a
thread titled *"How do you catch OpenAPI drift before the UI breaks?"* - two
words, five months old, about nobody's package.

So every hit is checked against the text locally before it counts. Search
engines have their own idea of a phrase and it is not yours.

## The first run is silent

It has nothing to compare against, so everything looks new - including that
five-month-old thread. A doorbell that announces months of history the moment
it is plugged in gets unplugged. The first run learns; the second one rings.

## In CI

There is an Action, and a doorbell wants a schedule rather than a push.

```yaml
name: doorbell
on:
  schedule:
    - cron: '0 9 * * 1'      # Monday morning
  workflow_dispatch:

jobs:
  listen:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      issues: write
    steps:
      - uses: actions/checkout@v4
      - uses: vince-gonzalez/changewatch@v1
        with:
          github-token: ${{ secrets.GITHUB_TOKEN }}
          create-issue: "true"
```

Commit a `changewatch.json` next to it. Almost every run will do nothing
and say so, which is the design - you will hear from it on the week
somebody else acts.

`create-issue` is how the doorbell reaches you. Without somewhere to
ring, a scheduled run that succeeds silently is indistinguishable from
one that never ran.

It also sets outputs, if you would rather route it yourself:

| output | |
|---|---|
| `rang` | `true` when somebody else did something |
| `report` | what it said |

The Action carries state in `actions/cache` between runs. State is the
whole tool: without the previous run's state every run is a first run,
and a first run is deliberately silent, so a doorbell with no memory
never rings at all.

### Without the Action

```yaml
- run: pip install changewatch
- run: changewatch check
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

Commit `.changewatch-state.json` so the schedule remembers between runs.

## Licence

MIT.
