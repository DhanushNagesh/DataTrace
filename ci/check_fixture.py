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
    failed = posting(conn, "failed_board")
    versions = conn.execute(
        "select * from intermediate.int_posting_versions where posting_key = %s"
        " order by version",
        (CASES["pay_change"],),
    ).fetchall()
    changes = one("select * from marts.rpt_posting_changes where role_family = 'All'")
    runs = conn.execute(
        "select * from marts.rpt_pipeline_health order by run_ts"
    ).fetchall()
    board = one(
        "select * from marts.rpt_board_health where board_name = 'lever/palantir'"
    )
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
            "pay edit is two versions that meet at run 2",
            [
                (
                    v["salary_min"],
                    v["salary_max"],
                    str(v["valid_from"].date()),
                    v["is_current"],
                )
                for v in versions
            ]
            == [
                (133280, 180320, "2026-11-16", False),
                (138280, 185320, "2026-11-28", True),
            ]
            and versions[0]["valid_to"] == versions[1]["valid_from"],
        ),
        # Seven Greenhouse postings go null -> range between the runs (pay_transparency started);
        # only the real edit may count
        (
            "only the real pay edit counts as a pay change, as a raise",
            changes["pay_changes"] == 1 and changes["pct_pay_changes_up"] == 100,
        ),
        ("a location-only edit is not a title change", changes["title_changed"] == 0),
        (
            "only the pay edit gets pay_changed_at, dated run 2",
            [
                (r["posting_key"], str(r["pay_changed_at"].date()))
                for r in conn.execute(
                    "select posting_key, pay_changed_at from marts.rpt_postings"
                    " where pay_changed_at is not null"
                ).fetchall()
            ]
            == [(CASES["pay_change"], "2026-11-28")],
        ),
        (
            "Benchling's reposted Data Engineer counts as a repost",
            changes["reposts"] >= 1,
        ),
        (
            "run 2 is partial with exactly the failed board named",
            [(str(r["run_ts"].date()), r["status"], r["failed_boards"]) for r in runs]
            == [
                ("2026-11-16", "ok", []),
                ("2026-11-28", "partial", ["lever/palantir"]),
            ],
        ),
        (
            "failed board shows one failure since its last success in run 1",
            board is not None
            and board["status"] == "failing"
            and board["consecutive_failures"] == 1
            and str(board["last_success_at"].date()) == "2026-11-16",
        ),
        (
            "a board outage does not close its postings",
            failed is not None
            and failed["is_active"] is True
            and board["open_postings"] > 0,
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
