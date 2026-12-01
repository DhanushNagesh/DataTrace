-- Role dedup measurement against prod, before the role-grain marts are deployed. Read-only: the
-- dedup_title macro is defined as a pg_temp function, which disappears with the session.
--   infra/db_admin.sh '{"scripts":["check_role_dedup.sql"]}'
-- The function body is the compiled macro; regenerate it after changing dbt/macros/dedup_title.sql:
--   cd dbt && uv run dbt compile -q --inline "select {{ dedup_title('t') }}"
create function pg_temp.dedup_title(t text) returns text language sql immutable as $fn$
select coalesce(nullif(trim(regexp_replace(regexp_replace(regexp_replace(
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(
        lower(t),
        '[(\[]?\s*(?:\y(?:r|jr|req(?:uisition)?|job\s*id|id)\s*[-#:]?\s*\d{3,}|#\s*\d{3,}|\y\d{5,})\y\s*[)\]]?', ' ', 'g'),
        '\s*[(\[]\s*\y(?:(?:hybrid\s+)?based\s+in\s+)?(?:remote|hybrid|on-?site|in-?office|anywhere|nationwide|united states(?: of america)?|u\.?s\.?a?\.?|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|nyc|san francisco|bay area|seattle|boston|chicago|austin|los angeles|denver|atlanta|palo alto|mountain view|san jose|san mateo|menlo park|redwood city|sunnyvale|oakland|san diego|miami|dallas|houston|philadelphia|pittsburgh|minneapolis|salt lake city|phoenix|nashville|raleigh|orlando|wichita|new york city|washington,? d\.?c\.?|sf|ny|dc|fort worth|brooklyn)(?:,?\s*(?:al|ak|az|ar|ca|co|ct|de|dc|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\y)?(?:\s*(?:/|&|\+|,|-|–|—|\yor\y|\yand\y)\s*(?:remote|hybrid|on-?site|in-?office|anywhere|nationwide|united states(?: of america)?|u\.?s\.?a?\.?|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|nyc|san francisco|bay area|seattle|boston|chicago|austin|los angeles|denver|atlanta|palo alto|mountain view|san jose|san mateo|menlo park|redwood city|sunnyvale|oakland|san diego|miami|dallas|houston|philadelphia|pittsburgh|minneapolis|salt lake city|phoenix|nashville|raleigh|orlando|wichita|new york city|washington,? d\.?c\.?|sf|ny|dc|fort worth|brooklyn)(?:,?\s*(?:al|ak|az|ar|ca|co|ct|de|dc|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\y)?)*(?:\s+(?:area|based|metro))?\s*[)\]]', ' ', 'g'),
        '\s*[-–—,|:/]\s*\y(?:(?:hybrid\s+)?based\s+in\s+)?(?:remote|hybrid|on-?site|in-?office|anywhere|nationwide|united states(?: of america)?|u\.?s\.?a?\.?|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|nyc|san francisco|bay area|seattle|boston|chicago|austin|los angeles|denver|atlanta|palo alto|mountain view|san jose|san mateo|menlo park|redwood city|sunnyvale|oakland|san diego|miami|dallas|houston|philadelphia|pittsburgh|minneapolis|salt lake city|phoenix|nashville|raleigh|orlando|wichita|new york city|washington,? d\.?c\.?|sf|ny|dc|fort worth|brooklyn)(?:,?\s*(?:al|ak|az|ar|ca|co|ct|de|dc|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\y)?(?:\s*(?:/|&|\+|,|-|–|—|\yor\y|\yand\y)\s*(?:remote|hybrid|on-?site|in-?office|anywhere|nationwide|united states(?: of america)?|u\.?s\.?a?\.?|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|nyc|san francisco|bay area|seattle|boston|chicago|austin|los angeles|denver|atlanta|palo alto|mountain view|san jose|san mateo|menlo park|redwood city|sunnyvale|oakland|san diego|miami|dallas|houston|philadelphia|pittsburgh|minneapolis|salt lake city|phoenix|nashville|raleigh|orlando|wichita|new york city|washington,? d\.?c\.?|sf|ny|dc|fort worth|brooklyn)(?:,?\s*(?:al|ak|az|ar|ca|co|ct|de|dc|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\y)?)*(?:\s+(?:area|based|metro))?\s*(?=[-–—,|:/(\[]|$)', ' ', 'g'),
        '^\s*\y(?:(?:hybrid\s+)?based\s+in\s+)?(?:remote|hybrid|on-?site|in-?office|anywhere|nationwide|united states(?: of america)?|u\.?s\.?a?\.?|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|nyc|san francisco|bay area|seattle|boston|chicago|austin|los angeles|denver|atlanta|palo alto|mountain view|san jose|san mateo|menlo park|redwood city|sunnyvale|oakland|san diego|miami|dallas|houston|philadelphia|pittsburgh|minneapolis|salt lake city|phoenix|nashville|raleigh|orlando|wichita|new york city|washington,? d\.?c\.?|sf|ny|dc|fort worth|brooklyn)(?:,?\s*(?:al|ak|az|ar|ca|co|ct|de|dc|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\y)?(?:\s*(?:/|&|\+|,|-|–|—|\yor\y|\yand\y)\s*(?:remote|hybrid|on-?site|in-?office|anywhere|nationwide|united states(?: of america)?|u\.?s\.?a?\.?|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|nyc|san francisco|bay area|seattle|boston|chicago|austin|los angeles|denver|atlanta|palo alto|mountain view|san jose|san mateo|menlo park|redwood city|sunnyvale|oakland|san diego|miami|dallas|houston|philadelphia|pittsburgh|minneapolis|salt lake city|phoenix|nashville|raleigh|orlando|wichita|new york city|washington,? d\.?c\.?|sf|ny|dc|fort worth|brooklyn)(?:,?\s*(?:al|ak|az|ar|ca|co|ct|de|dc|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\y)?)*(?:\s+(?:area|based|metro))?\s*[-–—,|:/]\s*', ' '),
    '\s*&\s*', ' and ', 'g'),
    '[-–—,|:/()\[\]._!*"]+', ' ', 'g'),
    '\s+', ' ', 'g')), ''), lower(trim(t)))
$fn$;

create temp table o on commit drop as
select f.posting_key, f.company_key, c.company_name, f.source, f.role_family, f.title,
       lower(trim(f.title)) as exact_title, pg_temp.dedup_title(f.title) as dedup_title
from marts.fct_job_postings f join marts.dim_companies c using (company_key)
where f.is_active is not false and not f.is_stale;

create temp table pay on commit drop as
select md5(o.company_key || o.dedup_title) as role_key, o.role_family, p.salary_annual_mid_usd as s
from o join marts.rpt_postings p using (posting_key)
where p.salary_annual_mid_usd is not null;

select json_build_object(
    'summary', (select json_build_object(
        'open_postings', count(*),
        'exact_groups', count(distinct (company_key, exact_title)),
        'roles', count(distinct (company_key, dedup_title)),
        'exact_groups_with_dupes', (select count(*) from (select 1 from o group by company_key, exact_title having count(*) > 1) x),
        'roles_with_dupes', (select count(*) from (select 1 from o group by company_key, dedup_title having count(*) > 1) x)
    ) from o),
    'by_family', (select json_agg(x order by postings desc) from (
        select role_family, count(*) as postings, count(distinct (company_key, exact_title)) as exact_groups,
               count(distinct (company_key, dedup_title)) as roles
        from o group by 1) x),
    'by_source', (select json_agg(x order by postings desc) from (
        select source, count(*) as postings, count(distinct (company_key, exact_title)) as exact_groups,
               count(distinct (company_key, dedup_title)) as roles
        from o group by 1) x),
    'top_groups', (select json_agg(x) from (
        select company_name, string_agg(distinct source, ',') as sources, min(role_family) as role_family,
               dedup_title, count(*) as n, count(distinct exact_title) as raw_titles
        from o group by company_key, company_name, dedup_title order by count(*) desc limit 20) x),
    'top_groups_eng_product', (select json_agg(x) from (
        select company_name, role_family, dedup_title, count(*) as n, count(distinct exact_title) as raw_titles
        from o where role_family in ('engineering', 'product')
        group by company_key, company_name, role_family, dedup_title order by count(*) desc limit 10) x),
    'cross_source', (select json_build_object(
        'companies', (select json_agg(x) from (select company_name, array_agg(distinct source) as sources, count(*) as n
                      from o group by company_name having count(distinct source) > 1) x),
        'roles_spanning_sources', (select count(*) from (select 1 from o group by company_key, dedup_title
                                   having count(distinct source) > 1) x))),
    'salary', (select json_agg(x order by postings desc) from (
        select role_family, count(*) as postings,
               round(percentile_cont(0.5) within group (order by s)) as posting_median,
               (select json_build_object(
                    'roles', count(*),
                    'max_tier', round(percentile_cont(0.5) within group (order by mx)),
                    'median_tier', round(percentile_cont(0.5) within group (order by md)),
                    'min_tier', round(percentile_cont(0.5) within group (order by mn)))
                from (select max(s) mx, min(s) mn, percentile_cont(0.5) within group (order by s) md
                      from pay q where q.role_family = pay.role_family group by role_key) r) as role_grain
        from pay group by role_family having count(*) >= 20) x),
    'salary_roles_with_differing_pay', (select count(*) from (select 1 from pay group by role_key
                                        having count(*) > 1 and max(s) <> min(s)) x)
) as report
