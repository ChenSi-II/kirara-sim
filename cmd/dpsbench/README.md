# Kirara Sim team dashboard

The default `dpsbench` invocation reads JSON Lines on standard input. Dashboard requests use
separate modes and accept structured builds for the fixed rotations in [manual.json](manual.json)
and [catalog.json](catalog.json).
Both modes use the same combat engine.

- `dpsbench --team` reads one JSON document from standard input, writes one reply and exits.
  This is the local development transport. It cannot submit feedback or contact a server.
- `dpsbench --serve-teams` listens on `127.0.0.1:18764` for `POST /v1/sim/board` with
  `Content-Type: application/json`. A reverse proxy can expose this route independently of the
  existing simulation job queue. Configure TLS, request limits and a timeout longer than 110 s.
  Exclude request and response bodies from logs. The handler rejects unknown JSON fields and
  limits the request body to 128 KiB. Busy workers return 503.

## Offline catalog

Run these commands from the Kirara Sim root using Go, Node.js and Python. The worker uses
one simulation process. Rebuild the dashboard binary after generating the catalog.

```powershell
go build -o .temp/board-bench.exe ./cmd/dpsbench
python -B tools/dps/campaign/board_catalog.py --bench .temp/board-bench.exe
python -B -m unittest discover -s tools/dps/campaign -p test_board_catalog.py
go test ./cmd/dpsbench ./pkg/gcs/eval
go build -o .temp/dpsbench.exe ./cmd/dpsbench
```

The [pool](../../tools/dps/campaign/board_pool.py) expands interchangeable slots and public
campaign hypotheses, then deduplicates unordered rosters including the manual presets. The
[editor adapter](../../tools/dps/scripts/board-defaults.cjs) reads the versioned `0+0` rules
at 180 artifact points. Character and weapon levels are 90, base talents are 9 and refinement
is 5. Constellations and artifact stats stay fixed. Only compatible three- and four-star
weapons and four-piece sets with five-star drops are eligible. Four-star-only defaults need
a set replacement to use the editor's five-star main stats. Fishing and event weapons have
one copy per lineup.

The [generator](../../tools/dps/campaign/board_catalog.py) uses the campaign's policy
proposals and three rounds of joint equipment and rotation edits. Each lineup has deterministic
seeds shared across candidates within each stage. Ranking weights regular and no-drop DPS
3 to 1. Screening uses 3 and 1 runs. The three leaders and the playable baseline get 10 and
5 new runs. The selected route gets two fresh batches of 12 regular runs, 12 no-drop runs
and a C0 execution check. Every regular validation run must execute at least two Skills or
Bursts per member and contain a four-member window. No-drop DPS must reach 65% of regular DPS. Burst targets use
the third-lowest count in the 24 regular runs. At most two rosters per family enter the catalog.
The finite search and sample means do not establish a global optimum.

Only the developer command runs the campaign. It accepts a worker path and uses no player
roster, inventory, saved campaign, service request or feedback. The Go binary embeds the final
rotations, burst targets and reference summaries. A player request can match or replay those
entries. Missing teams cannot launch a search.

## Rotation damage

The dashboard measures 120-second fights. In the local JSON Lines protocol the optional
`cycles` field accepts `"skill"` or `"burst"`. It identifies the action of the first member
that marks a rotation. An interval ends when the outer script finishes the pass containing
that action, including the combo following it. A polling pass or nested attack loop cannot
create a boundary. The start resets even if a support missed a visit. A simulation ending
during a pass leaves that interval out of selection.

The offline generator records the most frequent complete opening sequence of action counts
in the default build. It checks the scripted Skills and Bursts and retains repeated casts,
normal and charged attacks, aimed shots and plunges. A conditional Oz refresh accepts
either Fischl cast. The five handcrafted scripts declare their own counts. Each eligible
interval must meet all four members' minima and include an actual Skill or Burst per member.

Among eligible intervals, the one centered closest to 60 seconds wins, with later rotations
taking priority over openers. Damage has no role in the choice. `rotation` contains the
one-based sample, absolute start and end frames, actual casts and damage. Analysis replays
that sample from frame zero with the same seed, checks the boundary, actions and damage
and returns only hits in `(start, end]`. The engine resolves damage before the end-of-pass
callback. Earlier snapshots remain attached. An absent `rotation` and empty hit arrays mean
no full sequence was observed. Encounter DPS, recharge tests and paired comparisons still
include all frames of every run.

## Operations

- `match` ranks complete preset teams found in `roster`. Each hint contains the GOOD character
  key, level, highest base talent level, equipped weapon level and equipped artifact count.
- `analyze` takes a preset ID and one ordered team. It reports normal and zero-drop rotation
  checks, conditional Energy Recharge trials and the selected rotation's trace.
- `compare` accepts two to four teams with identical roster order. The first is the baseline.
  All entries share the same seeds within a request. Independent requests use fresh seeds.
  `error` is the standard error of a mean. `margin` is the approximate 95% half-width of the
  paired difference from the baseline.
- `share` records a voluntary report of preset, suggestion rank and DPS band. A report expires
  after 24 hours or on process exit. Only the HTTP handler holds these in memory. The returned
  receipt permits `withdraw`. Aggregates require 30 reports of that preset on this instance.

See [board.go](board.go) for the request schema and [board_test.go](board_test.go) for synthetic
examples. Each build uses base talent levels, current constellation, character and weapon caps,
weapon refinement, active set counts and aggregate artifact stats. Percentage values are decimal
fractions. The service constructs the encounter and actions and accepts no client rotation code.

## Verification

Run `go test ./cmd/dpsbench`. Preset tests compare observed and unobserved combat with identical
seeds. For a local Moongazer checkout, build the worker with `go build -o <output> ./cmd/dpsbench`
and use `.temp/team-dps/dpsbench.exe` under the Moongazer root as the output path.
