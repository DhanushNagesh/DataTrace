import json

import pytest
from psycopg.rows import dict_row

from datatrace import api

# Column types and label spellings mirror what dbt actually builds (see dbt/models/marts). Fixtures
# invented by hand drifted from the real marts once already: they used display labels for models
# that emit raw enum values, and the tests passed while the API served the wrong thing.
MARTS = """
create table marts.rpt_postings (
    posting_key text, source text, company_name text, title text, role_family text,
    seniority text, work_mode text, location text, salary_annual_mid_usd numeric,
    url text, published_at timestamptz, first_seen_at timestamptz, is_open boolean,
    days_listed numeric, data_as_of timestamptz, early_career text, pay_changed_at timestamptz
);
insert into marts.rpt_postings values
    ('a', 'lever', 'Acme', 'Data Engineer', 'Data Engineering', 'Mid', 'Remote (US)',
     'Remote', 150000, 'https://a', '2026-09-16', '2026-09-17', true, 3.0, '2026-09-18',
     'New Grad'),
    ('b', 'greenhouse', 'Beta', 'Account Executive', 'Sales & Success', 'Senior',
     'On-site / hybrid', 'NYC', 90000, 'https://b', null, '2026-08-01', true, 48.0, '2026-09-18', null),
    ('c', 'greenhouse', 'Beta', 'Data Analyst', 'Data Analytics', 'Entry',
     'On-site / hybrid', 'NYC', null, 'https://c', null, '2026-08-01', false, 48.0, '2026-09-18', null);

create table marts.rpt_stats (
    open_postings bigint, new_this_week bigint, companies bigint, sources bigint,
    data_as_of timestamptz
);
insert into marts.rpt_stats values (2, 1, 2, 2, '2026-09-18');

create table marts.rpt_role_mix (
    role_family text, postings bigint, pct_of_all numeric, pct_remote numeric,
    pct_with_salary numeric
);
insert into marts.rpt_role_mix values
    ('Sales & Success', 66, 40.0, 10.0, 5.0),
    ('Data Engineering', 100, 60.0, 80.0, 40.0);

create table marts.rpt_seniority_mix (
    role_family text, seniority text, seniority_rank integer, postings bigint,
    pct_of_family numeric
);
insert into marts.rpt_seniority_mix values
    ('Data Engineering', 'Senior', 4, 60, 60.0),
    ('Data Engineering', 'Intern', 1, 40, 40.0);

create table marts.rpt_salary_by_role (
    role_family text, n bigint, sources text, p25 double precision,
    median double precision, p75 double precision
);
insert into marts.rpt_salary_by_role values
    ('Data Analytics', 25, 'lever', 90000, 110000, 130000),
    ('Data Engineering', 40, 'lever, ashby', 120000, 150000, 180000);

create table marts.rpt_time_to_close (
    role_family text, closed_postings bigint, median_days numeric, p90_days numeric
);
insert into marts.rpt_time_to_close values
    ('Sales & Success', 12, 30.0, 60.0),
    ('Data Engineering', 20, 14.0, 45.0);

create table marts.rpt_daily_flow (
    day date, role_family text, open_postings bigint, opened bigint, closed bigint,
    wow_change bigint
);
insert into marts.rpt_daily_flow values
    ('2026-09-18', 'Data Engineering', 103, 4, 1, null),
    ('2026-09-17', 'Data Engineering', 100, 5, 2, 10);

create table marts.rpt_pipeline_health (
    run_ts timestamptz, loaded_at timestamptz, boards_attempted bigint, boards_succeeded bigint,
    boards_empty bigint, boards_failed bigint, failed_boards text[], postings_loaded integer,
    status text
);
insert into marts.rpt_pipeline_health values
    ('2026-09-18 13:00', '2026-09-18 13:05', 3, 2, 0, 1, '{lever/gone}', 40, 'partial'),
    ('2026-09-17 13:00', '2026-09-17 13:05', 3, 3, 1, 0, '{}', 50, 'ok');

create table marts.rpt_board_health (
    board_name text, source text, board text, last_attempted_at timestamptz,
    last_success_at timestamptz, last_nonempty_at timestamptz, consecutive_failures bigint,
    last_error text, open_postings bigint, status text
);
insert into marts.rpt_board_health values
    ('greenhouse/acme', 'greenhouse', 'acme', '2026-09-18 13:00', '2026-09-18 13:00',
     '2026-09-18 13:00', 0, null, 20, 'ok'),
    ('lever/gone', 'lever', 'gone', '2026-09-18 13:00', '2026-09-17 13:00', '2026-09-17 13:00',
     1, 'HTTP 404', 5, 'failing'),
    ('ashby/flaky', 'ashby', 'flaky', '2026-09-18 13:00', '2026-09-14 13:00', '2026-09-14 13:00',
     3, 'timeout', 7, 'stale');

create table marts.rpt_posting_history (
    posting_key text, version integer, valid_from timestamptz, valid_to timestamptz,
    last_observed_at timestamptz, is_current boolean, title text, location text,
    salary_min numeric, salary_max numeric, salary_currency text, salary_interval text,
    pay_mid numeric, salary_annual_mid_usd numeric, title_changed boolean, pay_changed boolean,
    location_changed boolean, pay_change_pct numeric
);
insert into marts.rpt_posting_history values
    ('lever:acme:1', 2, '2026-09-18', null, '2026-09-18', true, 'Data Engineer', 'Remote',
     155000, 185000, 'USD', 'year', 170000, 170000, false, true, false, 6.25),
    ('lever:acme:1', 1, '2026-09-16', '2026-09-18', '2026-09-17', false, 'Data Engineer',
     'Remote', 145000, 175000, 'USD', 'year', 160000, 160000, false, false, false, null);
"""


@pytest.fixture
def marts(conn, monkeypatch):
    conn.row_factory = dict_row
    conn.execute("drop schema if exists marts cascade")
    conn.execute("create schema marts")
    conn.execute(MARTS)
    monkeypatch.setattr(api, "get_conn", lambda: conn)
    return conn


def call(route, params=None, path=None):
    res = api.handler(
        {"routeKey": route, "queryStringParameters": params, "pathParameters": path},
        None,
    )
    return res["statusCode"], json.loads(res["body"])


def test_stats_reads_the_single_prebuilt_row(marts):
    status, body = call("GET /stats")
    assert status == 200
    assert body == {
        "open_postings": 2,
        "new_this_week": 1,
        "companies": 2,
        "sources": 2,
        "data_as_of": "2026-09-18T00:00:00+00:00",
    }


def test_postings_filters_and_excludes_closed(marts):
    _, body = call("GET /postings")
    assert [p["posting_key"] for p in body["postings"]] == ["a", "b"]

    _, body = call("GET /postings", {"q": "data"})
    assert [p["posting_key"] for p in body["postings"]] == ["a"]
    assert body["postings"][0]["salary_annual_mid_usd"] == 150000

    _, body = call("GET /postings", {"work_mode": "On-site / hybrid", "limit": "1"})
    assert [p["posting_key"] for p in body["postings"]] == ["b"]


def test_postings_filters_on_every_facet(marts):
    for params, expected in [
        ({"seniority": "Mid"}, ["a"]),
        ({"early_career": "New Grad"}, ["a"]),
        ({"early_career": "Intern"}, []),
        ({"early_career": "any"}, ["a"]),
        ({"source": "greenhouse"}, ["b"]),
        ({"company": "acm"}, ["a"]),
        ({"min_salary": "100000"}, ["a"]),
        ({"role_family": "Data Engineering", "min_salary": "200000"}, []),
    ]:
        _, body = call("GET /postings", params)
        assert [p["posting_key"] for p in body["postings"]] == expected, params


def test_postings_total_counts_the_filtered_set_not_the_page(marts):
    # Two rows match but only one is returned, and the count still describes the whole match
    _, body = call("GET /postings", {"limit": "1"})
    assert len(body["postings"]) == 1
    assert body["total"] == 2
    assert "total" not in body["postings"][0]

    _, body = call("GET /postings", {"q": "nothing matches this"})
    assert body["total"] == 0


def test_postings_sorts_only_by_a_known_key(marts):
    _, body = call("GET /postings", {"sort": "salary_high"})
    assert [p["posting_key"] for p in body["postings"]] == ["a", "b"]

    _, body = call("GET /postings", {"sort": "company"})
    assert [p["posting_key"] for p in body["postings"]] == ["a", "b"]

    status, body = call(
        "GET /postings", {"sort": "first_seen_at; drop table marts.rpt_postings"}
    )
    assert status == 400


def test_postings_pages_cleanly_when_every_row_shares_a_timestamp(marts):
    # The state the warehouse is in after a single ingest run: one first_seen_at for everything,
    # so the whole ordering rests on the tiebreaker. Paging must still cover each row once.
    marts.execute("delete from marts.rpt_postings")
    marts.execute(
        """
        insert into marts.rpt_postings
        select 'lever:acme:' || n, 'lever', 'Acme', 'Engineer ' || n, 'Engineering', 'Mid',
               'Remote (US)', 'Remote', null, 'https://x', '2026-09-17', '2026-09-17', true, 1.0,
               '2026-09-18'
        from generate_series(1, 9) as n
        """
    )

    seen = []
    for offset in range(0, 9, 3):
        _, body = call("GET /postings", {"limit": "3", "offset": str(offset)})
        seen += [p["posting_key"] for p in body["postings"]]

    assert len(seen) == len(set(seen)) == 9


def test_date_sorts_read_published_at_not_ingest_time(marts):
    # b was published first but ingested last, so a sort on first_seen_at would invert these.
    # published_at is the board's own date and is the only one that means "posted".
    marts.execute("delete from marts.rpt_postings")
    marts.execute(
        """
        insert into marts.rpt_postings values
            ('a', 'lever', 'Acme', 'A', 'Engineering', 'Mid', 'Remote (US)', 'Remote', null,
             'https://a', '2026-09-20', '2026-08-01', true, 1.0, '2026-09-22'),
            ('b', 'lever', 'Acme', 'B', 'Engineering', 'Mid', 'Remote (US)', 'Remote', null,
             'https://b', '2026-09-01', '2026-09-21', true, 1.0, '2026-09-22'),
            ('c', 'lever', 'Acme', 'C', 'Engineering', 'Mid', 'Remote (US)', 'Remote', null,
             'https://c', null, '2026-09-21', true, 1.0, '2026-09-22')
        """
    )

    _, body = call("GET /postings", {"sort": "newest"})
    assert [p["posting_key"] for p in body["postings"]] == ["a", "b", "c"]

    # A posting with no date is never the oldest either; it sorts last both ways
    _, body = call("GET /postings", {"sort": "oldest"})
    assert [p["posting_key"] for p in body["postings"]] == ["b", "a", "c"]


def test_postings_treats_input_as_data(marts):
    status, body = call("GET /postings", {"q": "' or 1=1 --"})
    assert status == 200
    assert body["postings"] == []


@pytest.mark.parametrize("params", [{"limit": "500"}, {"limit": "x"}, {"q": "a" * 101}])
def test_postings_rejects_bad_params(marts, params):
    status, body = call("GET /postings", params)
    assert status == 400
    assert "error" in body


MART_ROUTES = [r for r, fn in api.ROUTES.items() if hasattr(fn, "table")]


@pytest.mark.parametrize("route", MART_ROUTES)
def test_every_mart_route_serves_its_mart(marts, route):
    # Fails loudly if a route is added without a matching fixture table, rather than 500ing in prod
    status, body = call(route)
    assert status == 200
    (rows,) = body.values()
    assert rows, f"{route} returned no rows"


def test_mart_routes_are_ordered_for_display(marts):
    _, body = call("GET /role-mix")
    assert [r["postings"] for r in body["role_mix"]] == [100, 66]

    # Seniority sorts by level, not by how common the level is: Intern (40) before Senior (60)
    _, body = call("GET /seniority-mix")
    assert [r["seniority"] for r in body["seniority_mix"]] == ["Intern", "Senior"]

    _, body = call("GET /salary-by-role")
    assert [r["median"] for r in body["salary_by_role"]] == [150000, 110000]

    _, body = call("GET /time-to-close")
    assert [r["median_days"] for r in body["time_to_close"]] == [14.0, 30.0]

    _, body = call("GET /daily-flow")
    assert [r["day"] for r in body["daily_flow"]] == ["2026-09-17", "2026-09-18"]


def test_status_lists_every_run_but_only_boards_needing_attention(marts):
    status, body = call("GET /status")
    assert status == 200
    assert [r["run_ts"][:10] for r in body["runs"]] == ["2026-09-17", "2026-09-18"]
    assert body["latest_run"]["status"] == "partial"
    assert body["latest_run"]["failed_boards"] == ["lever/gone"]
    # Longest outage first; the ok board is only in the counts
    assert [b["board_name"] for b in body["boards"]] == ["ashby/flaky", "lever/gone"]
    assert body["board_counts"] == {"ok": 1, "failing": 1, "stale": 1}


def test_status_caches_for_less_time_than_the_marts():
    res = api.response(200, {}, api.CACHE_SECONDS["GET /status"])
    assert res["headers"]["cache-control"] == "public, max-age=60"
    assert api.CACHE_SECONDS["GET /status"] < api.DEFAULT_CACHE_SECONDS


def test_history_returns_versions_in_order(marts):
    status, body = call(
        "GET /postings/{posting_key}/history", path={"posting_key": "lever:acme:1"}
    )
    assert status == 200
    assert [v["version"] for v in body["versions"]] == [1, 2]
    assert body["versions"][1]["pay_changed"] is True
    assert body["versions"][1]["pay_change_pct"] == 6.3
    assert "pay_mid" not in body["versions"][0]


def test_history_path_key_beats_query_string(marts):
    status, _ = call(
        "GET /postings/{posting_key}/history",
        params={"posting_key": "lever:acme:1"},
        path={"posting_key": "lever:acme:missing"},
    )
    assert status == 404


@pytest.mark.parametrize(
    "key, expected", [("lever:acme:missing", 404), ("x" * 201, 400), ("", 400)]
)
def test_history_rejects_unknown_or_bad_keys(marts, key, expected):
    status, body = call(
        "GET /postings/{posting_key}/history", path={"posting_key": key}
    )
    assert status == expected
    assert "error" in body


def test_postings_carry_pay_changed_at(marts):
    marts.execute(
        "update marts.rpt_postings set pay_changed_at = '2026-09-18' where posting_key = 'a'"
    )
    _, body = call("GET /postings")
    by_key = {p["posting_key"]: p["pay_changed_at"] for p in body["postings"]}
    assert by_key == {"a": "2026-09-18T00:00:00+00:00", "b": None}


def test_unknown_route_is_404():
    status, _ = call("GET /admin")
    assert status == 404
