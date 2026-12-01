"""Asserts what tests/fixtures/raw makes known after ci/pipeline.sh has built it.

check_fixture.py snapshot          content hash of every table dbt builds (staging incrementals included), as JSON
check_fixture.py check BEFORE      the fixture assertions, plus "a rerun of dbt build changed nothing"
"""

import json
import sys
from pathlib import Path

from psycopg.rows import dict_row

from datatrace.db import connect

CASES = json.loads(Path("tests/fixtures/raw/cases.json").read_text())


def snapshot(conn) -> dict:
    tables = conn.execute(
        """
        select table_schema || '.' || table_name as name from information_schema.tables
        where table_schema in ('staging', 'intermediate', 'marts') and table_type = 'BASE TABLE'
        order by 1
        """
    ).fetchall()
    # Hash of the sorted rows, not just a count: a rerun that rewrote values in place would keep
    # the count and still be a non-idempotent build
    return {
        t["name"]: conn.execute(
            f"select count(*) as n, md5(coalesce(string_agg(t::text, '|' order by t::text), ''))"
            f" as hash from {t['name']} t"
        ).fetchone()
        for t in tables
    }


def posting(conn, case: str) -> dict | None:
    return conn.execute(
        "select * from marts.fct_job_postings where posting_key = %s", (CASES[case],)
    ).fetchone()


def checks(conn) -> list[tuple[str, bool]]:
    one = lambda sql: conn.execute(sql).fetchone()
    closed, pay, swe, pm = (
        posting(conn, c) for c in ("closed", "greenhouse_pay", "swe", "pm")
    )
    opened, multi = posting(conn, "opened"), posting(conn, "multi_location")
    dup_a, dup_b, near_a, near_b = (
        posting(conn, c) for c in ("dup_a", "dup_b", "near_a", "near_b")
    )
    stats = conn.execute("select * from marts.rpt_stats").fetchall()
    raw_vs_staging = one(
        """
        select (select count(distinct (source, board, payload->>'id')) from raw.job_postings
                where source = 'greenhouse') as raw,
               (select count(distinct posting_key) from staging.stg_job_postings
                where source = 'greenhouse') as kept
        """
    )
    return [
        (
            "closed posting is inactive",
            closed is not None and closed["is_active"] is False,
        ),
        (
            "closed posting was last seen in run 1",
            closed is not None and str(closed["last_seen_at"].date()) == "2026-11-16",
        ),
        ("non-US posting is filtered out in staging", posting(conn, "non_us") is None),
        (
            "US filter drops some greenhouse rows and keeps some",
            0 < raw_vs_staging["kept"] < raw_vs_staging["raw"],
        ),
        # Run 1 predates pay_transparency, so this only passes if run 2's attributes replaced run 1's
        (
            "greenhouse pay parsed from the later run",
            pay is not None and pay["salary_min"] is not None,
        ),
        (
            "SWE posting is engineering, seen in both runs",
            swe is not None
            and swe["role_family"] == "engineering"
            and swe["times_seen"] == 2,
        ),
        ("PM posting is product", pm is not None and pm["role_family"] == "product"),
        (
            "new posting first seen in run 2",
            opened is not None and str(opened["first_seen_at"].date()) == "2026-11-28",
        ),
        (
            "multi-location Rippling job joins its locations",
            multi is not None and " | " in multi["location"],
        ),
        # Rippling returned nothing in run 2; an empty board must not close its postings
        (
            "empty board run does not close Rippling postings",
            multi is not None and multi["is_active"] is True,
        ),
        (
            "RemoteOK postings have null is_active",
            one(
                "select bool_and(is_active is null) as ok, count(*) as n from marts.fct_job_postings"
                " where source = 'remoteok'"
            )["ok"]
            is True,
        ),
        (
            "rpt_stats has one row covering all six sources",
            len(stats) == 1 and stats[0]["sources"] == 6,
        ),
        (
            "same title in two cities collapses to one role",
            dup_a is not None
            and dup_b is not None
            and dup_a["role_key"] == dup_b["role_key"]
            and one(
                f"select n_postings from marts.fct_roles where role_key = '{dup_a['role_key']}'"
            )["n_postings"]
            >= 2,
        ),
        (
            "titles one level apart stay separate roles",
            near_a is not None
            and near_b is not None
            and near_a["role_key"] != near_b["role_key"],
        ),
        (
            "fewer open roles than open postings",
            len(stats) == 1 and 0 < stats[0]["open_roles"] < stats[0]["open_postings"],
        ),
        (
            "daily flow records the close",
            one("select coalesce(sum(closed), 0) as n from marts.rpt_daily_flow")["n"]
            >= 1,
        ),
    ]


def main() -> int:
    with connect(row_factory=dict_row) as conn:
        if sys.argv[1] == "snapshot":
            print(json.dumps(snapshot(conn), indent=2))
            return 0
        before = json.loads(Path(sys.argv[2]).read_text())
        after = snapshot(conn)
        results = checks(conn)
        changed = sorted(
            n for n in before.keys() | after.keys() if before.get(n) != after.get(n)
        )
        results.append(
            (
                "rerunning dbt build changes no table"
                + (f" ({', '.join(changed)})" if changed else ""),
                not changed,
            )
        )
    for name, ok in results:
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
