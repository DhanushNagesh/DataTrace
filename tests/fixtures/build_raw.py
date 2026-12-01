"""Builds tests/fixtures/raw: a small real sample of two ingest runs, in the layout datatrace-load reads.

    uv run python tests/fixtures/build_raw.py --src s3://<raw bucket>/raw \\
        --runs 2026-11-16/140001 2026-11-28/140001

--src is anything datatrace-load accepts: a local directory or s3://bucket/prefix. A local copy
made with `aws s3 cp --recursive` works too; its manifests still name s3:// objects, which are
mapped back under --src.

Payloads are copied untouched except for two deliberate edits to the later run (see inject):
one posting's pay range is raised and one board is recorded as failed. Which postings are kept
is deterministic (md5 of the posting id), so rerunning against the same two runs rewrites
identical files.
"""

import argparse
import gzip
import hashlib
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

from datatrace.load import LocalStore, make_store

OUT = Path("tests/fixtures/raw")
PER_SOURCE = 20
MIN_PER_BOARD = 3
FILL_BOARDS = 2
# Recorded as failed in the later run, with its postings removed: an outage, not a close
FAILED_BOARD = ("lever", "palantir")
PAY_BUMP = 5000

ID_FIELD = {"rippling": "uuid"}
# Rough stand-ins for is_us_location, only to steer which postings get picked. dbt decides
# for real, and ci/check_fixture.py fails if a pick lands on the wrong side.
US = re.compile(
    r"\bUS\b|United States|San Francisco|New York|Seattle|, (CA|NY|WA|TX|MA|IL|CO)\b"
)
NON_US = re.compile(
    r"london|dublin|india|bengaluru|bangalore|toronto|germany|berlin|paris|tokyo|singapore|sydney"
)


def pid(source: str, payload: dict) -> str:
    return str(payload[ID_FIELD.get(source, "id")])


def rank(key) -> str:
    return hashlib.md5(repr(key).encode()).hexdigest()


def read_run(store, src: str, run: str) -> tuple[dict, dict]:
    day, hhmmss = run.split("/")
    manifest_key = next(
        m for m in store.manifests() if m.endswith(f"dt={day}/run={hhmmss}.json")
    )
    manifest = json.loads(store.read(manifest_key))
    # records[(source, board)][posting_id] = raw line as dict
    records: dict = defaultdict(dict)
    for obj in manifest["objects"]:
        if isinstance(store, LocalStore) and obj.startswith("s3://"):
            obj = str(Path(src) / obj[obj.index("source=") :])
        data = store.read(obj)
        name = Path(obj).name.split(".")[0]
        source = obj[obj.index("source=") :].split("/")[0].removeprefix("source=")
        # Empty objects are real (a board with no postings that day) and stay in the fixture
        records.setdefault((source, None if source == "remoteok" else name), {})
        for line in data.decode("utf-8").rstrip("\n").split("\n") if data else []:
            rec = json.loads(line)
            records[(rec["source"], rec["board"])][
                pid(rec["source"], rec["payload"])
            ] = rec
    return manifest, records


def first(runs, source, test):
    """First posting, in stable board/hash order, for which test(by_run) is true.

    by_run maps run index to that run's record for the posting, or None if the run lacked it.
    """
    boards = sorted({b for r in runs for (s, b) in r if s == source}, key=str)
    for board in boards:
        ids = {i for r in runs for i in r.get((source, board), {})}
        for i in sorted(ids, key=lambda i: rank((source, board, i))):
            by_run = [r.get((source, board), {}).get(i) for r in runs]
            if test(by_run, board):
                return board, i
    raise SystemExit(f"no {source} posting matches a required case")


def title(rec) -> str:
    p = rec["payload"]
    return (
        p.get("title") or p.get("text") or p.get("name") or p.get("position") or ""
    ).lower()


def location(rec) -> str:
    loc = rec["payload"].get("location")
    if rec["source"] == "rippling":
        return " | ".join(
            f"{x['name']} {x.get('countryCode', '')}"
            for x in rec["payload"]["locations"]
        )
    return (loc or {}).get("name", "") if isinstance(loc, dict) else loc or ""


def pair(runs, source, test) -> tuple[tuple, tuple]:
    """First two postings on one board, both US and in the latest run, for which test(a, b) is true."""
    new = runs[-1]
    for (s, board), recs in sorted(new.items(), key=lambda k: (k[0][0], str(k[0][1]))):
        if s != source:
            continue
        us = [
            i for i in ids(runs, s, board) if i in recs and US.search(location(recs[i]))
        ]
        for n, i in enumerate(us):
            for j in us[n + 1 :]:
                if test(recs[i], recs[j]):
                    return (s, board, i), (s, board, j)
    raise SystemExit(f"no {source} pair matches a required case")


def salary(rec) -> tuple | None:
    if rec["source"] != "ashby":
        return None
    comps = (rec["payload"].get("compensation") or {}).get("summaryComponents") or []
    pay = [c for c in comps if c.get("compensationType") == "Salary"]
    return (pay[0].get("minValue"), pay[0].get("maxValue")) if pay else None


def required(runs) -> dict[str, tuple[str, str, str]]:
    old, new = 0, len(runs) - 1

    def us_in_both(r):
        return r[old] and r[new] and US.search(location(r[new]))

    def case(source, test):
        return (source, *first(runs, source, test))

    # One req listed in two cities, and two genuinely different roles one word apart: dedup_title
    # must collapse the first and keep the second apart
    dup = pair(
        runs,
        "greenhouse",
        lambda a, b: (
            title(a).strip() == title(b).strip() and location(a) != location(b)
        ),
    )
    near = pair(
        runs,
        "greenhouse",
        lambda a, b: (
            title(b).strip() == "senior " + title(a).strip()
            or title(a).strip() == "senior " + title(b).strip()
        ),
    )

    return {
        "dup_a": dup[0],
        "dup_b": dup[1],
        "near_a": near[0],
        "near_b": near[1],
        "greenhouse_pay": case(
            "greenhouse",
            lambda r, b: (
                r[new]
                and r[new]["payload"].get("pay_input_ranges")
                and US.search(location(r[new]))
            ),
        ),
        "swe": case(
            "greenhouse",
            lambda r, b: us_in_both(r) and "software engineer" in title(r[new]),
        ),
        "pm": case(
            "ashby", lambda r, b: us_in_both(r) and "product manager" in title(r[new])
        ),
        "non_us": case(
            "greenhouse",
            lambda r, b: r[old] and r[new] and NON_US.search(location(r[new]).lower()),
        ),
        "multi_location": case(
            "rippling",
            lambda r, b: (
                r[old]
                and len(r[old]["payload"]["locations"]) > 1
                and US.search(location(r[old]))
            ),
        ),
        # Gone from a board that still returned postings in the later run: a real close, and
        # recent enough that the staleness cutoff isn't what closes it
        "closed": case(
            "greenhouse",
            lambda r, b: (
                r[old]
                and not r[new]
                and runs[new].get(("greenhouse", b))
                and US.search(location(r[old]))
                and r[old]["payload"].get("first_published", "") >= "2026-06"
            ),
        ),
        "opened": case(
            "greenhouse",
            lambda r, b: r[new] and not r[old] and US.search(location(r[new])),
        ),
        # Priced the same in both runs and otherwise unchanged; inject raises run 2's range
        "pay_change": case(
            "ashby",
            lambda r, b: (
                us_in_both(r)
                and salary(r[old]) is not None
                and None not in salary(r[old])
                and salary(r[old]) == salary(r[new])
                and title(r[old]) == title(r[new])
                and location(r[old]) == location(r[new])
            ),
        ),
        "failed_board": case(
            FAILED_BOARD[0],
            # location() can't read Lever's categories.location; check_fixture.py
            # fails if this pick isn't a US posting
            lambda r, b: b == FAILED_BOARD[1] and r[old] and r[new],
        ),
    }


def ids(runs, source, board) -> list[str]:
    seen = {i for r in runs for i in r.get((source, board), {})}
    return sorted(seen, key=lambda i: rank((source, board, i)))


def sample(runs) -> tuple[set, dict]:
    cases = required(runs)
    picked = {(s, b, i) for s, b, i in cases.values()}
    sources = sorted({s for r in runs for (s, _) in r})
    for source in sources:
        boards = {b for s, b, _ in picked if s == source}
        candidates = sorted(
            {b for r in runs for (s, b), recs in r.items() if s == source and recs},
            key=str,
        )
        boards |= set(candidates[: max(0, FILL_BOARDS - len(boards))])

        # Every board gets a few postings from its latest non-empty run, so a closed posting's
        # board is still visibly alive and the close is real rather than an outage
        for board in sorted(boards, key=str):
            latest = next(
                (r[(source, board)] for r in reversed(runs) if r.get((source, board))),
                {},
            )
            for i in [i for i in ids(runs, source, board) if i in latest][
                :MIN_PER_BOARD
            ]:
                picked.add((source, board, i))
        for board in sorted(boards, key=str):
            for i in ids(runs, source, board):
                if sum(1 for p in picked if p[0] == source) >= PER_SOURCE:
                    break
                picked.add((source, board, i))
    return picked, cases


def inject(runs, manifests, cases) -> None:
    """The two changes real runs rarely provide on cue: a posting whose pay is edited between
    runs, and a board that fails in the later run. Every Salary component is bumped, so the
    payload stays self-consistent apart from its prose summary."""
    new = len(runs) - 1
    source, board, i = cases["pay_change"]
    rec = runs[new][(source, board)][i] = json.loads(
        json.dumps(runs[new][(source, board)][i])
    )

    def bump(node):
        if isinstance(node, dict):
            if node.get("compensationType") == "Salary":
                for k in ("minValue", "maxValue"):
                    if node.get(k) is not None:
                        node[k] += PAY_BUMP
            for v in node.values():
                bump(v)
        elif isinstance(node, list):
            for v in node:
                bump(v)

    bump(rec["payload"])
    runs[new].pop(FAILED_BOARD, None)
    for m in manifests:
        m["failed"] = {}
    manifests[new]["failed"] = {
        "/".join(FAILED_BOARD): "HTTPError: 503 Server Error (injected by build_raw.py)"
    }


def write(runs, manifests, picked, cases) -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    for manifest, recs in zip(manifests, runs):
        ts = manifest["run_ts"]
        day, hhmmss = ts[:10], ts[11:19].replace(":", "")
        objects, ok = [], {}
        for source, board in sorted(recs, key=lambda k: (k[0], str(k[1]))):
            keep = sorted(
                (
                    i
                    for s, b, i in picked
                    if (s, b) == (source, board) and i in recs[(source, board)]
                ),
                key=lambda i: rank((source, board, i)),
            )
            # Skip boards the sample doesn't touch, but keep a board's empty object if it was empty
            if not keep and recs[(source, board)]:
                continue
            path = (
                OUT
                / f"source={source}/dt={day}/run={hhmmss}/{board or source}.jsonl.gz"
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            lines = "".join(
                json.dumps(recs[(source, board)][i], ensure_ascii=False) + "\n"
                for i in keep
            )
            # An empty board is an empty object, exactly as the S3 sink writes it
            path.write_bytes(gzip.compress(lines.encode(), mtime=0) if lines else b"")
            objects.append(str(path))
            ok[f"{source}/{board}" if board else source] = len(keep)
        mpath = OUT / f"_manifests/dt={day}/run={hhmmss}.json"
        mpath.parent.mkdir(parents=True, exist_ok=True)
        mpath.write_text(
            json.dumps(
                {
                    "run_ts": ts,
                    "ok": ok,
                    "failed": manifest["failed"],
                    "objects": objects,
                },
                indent=2,
            )
            + "\n"
        )
    # The keys the CI assertions look up, so they don't hardcode ids that change on regeneration
    keys = {name: f"{s}:{b}:{i}" for name, (s, b, i) in cases.items()}
    (OUT / "cases.json").write_text(json.dumps(keys, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--src", required=True)
    parser.add_argument("--runs", nargs=2, required=True, metavar="DAY/HHMMSS")
    args = parser.parse_args()
    if args.runs[0][:10] == args.runs[1][:10]:
        raise SystemExit("the two runs must be on different days")

    store = make_store(args.src)
    loaded = [read_run(store, args.src, run) for run in args.runs]
    manifests, runs = [m for m, _ in loaded], [r for _, r in loaded]
    picked, cases = sample(runs)
    inject(runs, manifests, cases)
    write(runs, manifests, picked, cases)

    by_source = defaultdict(int)
    for s, _, _ in picked:
        by_source[s] += 1
    print(
        dict(sorted(by_source.items())), json.dumps({k: v[2] for k, v in cases.items()})
    )


if __name__ == "__main__":
    main()
