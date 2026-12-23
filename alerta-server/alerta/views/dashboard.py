from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from flask import current_app, g, jsonify, request
from flask_cors import cross_origin

from alerta.app import db
from alerta.auth.decorators import permission
from alerta.exceptions import ApiError
from alerta.models.enums import Scope
from alerta.utils.response import jsonp

from . import api

RANGE_SPECS = {
    '1h': (timedelta(hours=1), 300, '5m'),
    '6h': (timedelta(hours=6), 900, '15m'),
    '24h': (timedelta(hours=24), 3600, '1h'),
    '7d': (timedelta(days=7), 21600, '6h'),
    '30d': (timedelta(days=30), 86400, '1d'),
}

POLLING_DELAY_LABELS = ['<15s', '15–30s', '30–60s', '1–2m', '>2m']
RESOLUTION_LABELS = ['<5m', '5–15m', '15–60m', '1–4h', '4–24h', '>24h']
PREFERRED_ENVS = ['Last Mile', 'Production', 'System']


def _parse_iso_utc(raw: str, param_name: str) -> datetime:
    if not raw:
        raise ApiError(f"Missing '{param_name}' parameter for custom range", 400)
    value = raw.strip()
    if value.endswith('Z'):
        value = value[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise ApiError(f"Invalid ISO-8601 timestamp for '{param_name}': {raw}", 400)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _choose_bucket(duration: timedelta) -> Tuple[int, str]:
    seconds = duration.total_seconds()
    if seconds <= 2 * 3600:
        return 300, '5m'
    if seconds <= 8 * 3600:
        return 900, '15m'
    if seconds <= 48 * 3600:
        return 3600, '1h'
    if seconds <= 10 * 86400:
        return 21600, '6h'
    return 86400, '1d'


def _resolve_time_window() -> Tuple[str, datetime, datetime, int, str]:
    range_key = (request.args.get('range') or '24h').strip().lower()
    now_utc = datetime.utcnow().replace(microsecond=0)

    if range_key == 'custom':
        start = _parse_iso_utc(request.args.get('from', ''), 'from')
        end = _parse_iso_utc(request.args.get('to', ''), 'to')
        if end <= start:
            raise ApiError("'to' timestamp must be after 'from' timestamp", 400)
        if (end - start) > timedelta(days=366):
            raise ApiError('Custom date range cannot exceed 366 days', 400)
        bucket_seconds, bucket_label = _choose_bucket(end - start)
        return range_key, start, end, bucket_seconds, bucket_label

    if range_key not in RANGE_SPECS:
        range_key = '24h'

    duration, bucket_seconds, bucket_label = RANGE_SPECS[range_key]
    return range_key, now_utc - duration, now_utc, bucket_seconds, bucket_label


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat(timespec='seconds') + 'Z'


def _to_float(val: Any, digits: int = 1, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        return round(float(val), digits)
    except (TypeError, ValueError):
        return default


def _to_int(val: Any, default: int = 0) -> int:
    if val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _build_alert_filter_sql(
    env: Optional[str],
    tag: Optional[str],
    customers: List[str],
    alias: str = 'a',
    include_env: bool = True,
) -> Tuple[str, Dict[str, Any]]:
    clauses: List[str] = []
    params: Dict[str, Any] = {}
    prefix = f'{alias}.' if alias else ''

    if include_env and env:
        clauses.append(f'{prefix}environment = %(env)s')
        params['env'] = env
    if tag:
        if tag == 'Untagged':
            clauses.append(f"COALESCE(array_length({prefix}tags, 1), 0) = 0")
        else:
            clauses.append(f'%(tag)s = ANY(COALESCE({prefix}tags, ARRAY[]::text[]))')
            params['tag'] = tag
    if customers:
        clauses.append(f'{prefix}customer = ANY(%(customers)s)')
        params['customers'] = customers

    sql_fragment = (' AND ' + ' AND '.join(clauses)) if clauses else ''
    return sql_fragment, params


def _delta_pct(current: float, previous: float) -> Optional[float]:
    if previous == 0:
        return None if current == 0 else 100.0
    return round(((current - previous) / abs(previous)) * 100.0, 1)


def _fetch_all(cursor, query: str, params: Dict[str, Any]):
    cursor.execute(query, params)
    return cursor.fetchall()


def _fetch_one(cursor, query: str, params: Dict[str, Any]):
    cursor.execute(query, params)
    return cursor.fetchone()


def _bucket_expr(column_sql: str) -> str:
    return (
        f"to_timestamp(floor(extract(epoch from ({column_sql})) / %(bucket_sec)s) * %(bucket_sec)s) "
        "AT TIME ZONE 'utc'"
    )


def _build_bucket_series(start: datetime, end: datetime, bucket_seconds: int) -> List[datetime]:
    start_epoch = int(start.replace(tzinfo=timezone.utc).timestamp())
    end_epoch = int(end.replace(tzinfo=timezone.utc).timestamp())
    first_bucket = (start_epoch // bucket_seconds) * bucket_seconds
    last_bucket = (end_epoch // bucket_seconds) * bucket_seconds
    buckets: List[datetime] = []
    current = first_bucket
    while current <= last_bucket:
        buckets.append(datetime.utcfromtimestamp(current))
        current += bucket_seconds
    return buckets


@api.route('/dashboard/metrics', methods=['OPTIONS', 'GET'])
@cross_origin()
@permission(Scope.read_alerts)
@jsonp
def dashboard_metrics():
    range_key, start, end, bucket_seconds, bucket_label = _resolve_time_window()
    duration = end - start
    prev_start = start - duration
    prev_end = start

    raw_env = (request.args.get('environment') or '').strip()
    env = None if raw_env.upper() in ('', 'ALL') else raw_env
    raw_tag = (request.args.get('tag') or '').strip()
    tag = None if raw_tag.upper() in ('', 'ALL', 'ALL REGIONS') else raw_tag
    customers = list(g.get('customers') or [])

    filter_sql, base_params = _build_alert_filter_sql(env, tag, customers, alias='a', include_env=True)
    filter_no_env_sql, no_env_params = _build_alert_filter_sql(env, tag, customers, alias='a', include_env=False)
    params = {
        **base_params,
        'start': start,
        'end': end,
        'start_30d': end - timedelta(days=30),
        'prev_start': prev_start,
        'prev_end': prev_end,
        'bucket_sec': bucket_seconds,
    }
    no_env_all_params = {
        **no_env_params,
        'start': start,
        'end': end,
        'bucket_sec': bucket_seconds,
    }

    buckets = _build_bucket_series(start, end, bucket_seconds)
    timestamps = [_iso_utc(b) for b in buckets]
    bucket_index = {b: i for i, b in enumerate(buckets)}
    n_buckets = len(buckets)

    conn = db.get_db()
    cursor = conn.cursor()

    # ── Filter options (environments & regional tags) ────────────────────────
    env_rows = _fetch_all(
        cursor,
        """
        SELECT DISTINCT environment
        FROM alerts
        WHERE environment IS NOT NULL AND environment <> ''
        ORDER BY environment
        """,
        {},
    )
    available_envs = list(PREFERRED_ENVS)
    for r in env_rows:
        if r.environment not in available_envs:
            available_envs.append(r.environment)

    tag_opt_rows = _fetch_all(
        cursor,
        """
        SELECT tag_name, COUNT(*) AS cnt
        FROM alerts a
        LEFT JOIN LATERAL unnest(
            CASE WHEN COALESCE(array_length(a.tags, 1), 0) > 0 THEN a.tags ELSE ARRAY[]::text[] END
        ) AS tag_name ON TRUE
        WHERE tag_name IS NOT NULL
          AND TRIM(tag_name) <> ''
          AND (
              a.status IN ('open', 'ack', 'assign')
              OR a.create_time >= %(window_floor)s
              OR a.last_receive_time >= %(window_floor)s
          )
        GROUP BY tag_name
        ORDER BY cnt DESC, tag_name ASC
        LIMIT 50
        """,
        {'window_floor': start - timedelta(days=30)},
    )
    available_tags = [r.tag_name for r in tag_opt_rows]

    # ── 1. KPI Summary ───────────────────────────────────────────────────────
    # Active outages right now + point-in-time previous window estimate
    active_row = _fetch_one(
        cursor,
        f"""
        SELECT
            COUNT(*) FILTER (WHERE a.status IN ('open', 'ack')) AS current_active,
            COUNT(*) FILTER (
                WHERE a.create_time < %(prev_end)s
                  AND (
                      a.status IN ('open', 'ack')
                      OR (
                          a.status IN ('closed', 'expired')
                          AND COALESCE(a.last_receive_time, a.update_time, a.create_time) >= %(prev_end)s
                      )
                  )
            ) AS prev_active
        FROM alerts a
        WHERE 1=1 {filter_sql}
        """,
        params,
    )
    active_outages = _to_int(active_row.current_active if active_row else 0)
    prev_active_outages = _to_int(active_row.prev_active if active_row else 0)

    # Polling delay (current & previous equal window; fallback to active+window set if none created in window)
    polling_row = _fetch_one(
        cursor,
        f"""
        SELECT
            ROUND(AVG(EXTRACT(EPOCH FROM (a.receive_time - a.create_time))) FILTER (
                WHERE a.create_time >= %(start)s AND a.create_time <= %(end)s
            )::numeric, 1) AS avg_sec,
            ROUND((PERCENTILE_CONT(0.95) WITHIN GROUP (
                ORDER BY EXTRACT(EPOCH FROM (a.receive_time - a.create_time))
            ) FILTER (
                WHERE a.create_time >= %(start)s AND a.create_time <= %(end)s
            ))::numeric, 1) AS p95_sec,
            ROUND(AVG(EXTRACT(EPOCH FROM (a.receive_time - a.create_time))) FILTER (
                WHERE a.create_time >= %(prev_start)s AND a.create_time < %(prev_end)s
            )::numeric, 1) AS prev_avg_sec,
            ROUND(AVG(EXTRACT(EPOCH FROM (a.receive_time - a.create_time))) FILTER (
                WHERE a.status IN ('open', 'ack')
                   OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
                   OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
            )::numeric, 1) AS active_avg_sec,
            ROUND((PERCENTILE_CONT(0.95) WITHIN GROUP (
                ORDER BY EXTRACT(EPOCH FROM (a.receive_time - a.create_time))
            ) FILTER (
                WHERE a.status IN ('open', 'ack')
                   OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
                   OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
            ))::numeric, 1) AS active_p95_sec
        FROM alerts a
        WHERE a.receive_time IS NOT NULL
          AND a.create_time IS NOT NULL
          AND a.receive_time >= a.create_time
          {filter_sql}
        """,
        params,
    )
    if polling_row and polling_row.avg_sec is not None:
        avg_polling_sec = _to_float(polling_row.avg_sec, 1)
        p95_polling_sec = _to_float(polling_row.p95_sec, 1)
    else:
        avg_polling_sec = _to_float(polling_row.active_avg_sec if polling_row else 0.0, 1)
        p95_polling_sec = _to_float(polling_row.active_p95_sec if polling_row else 0.0, 1)
    prev_polling_sec = _to_float(polling_row.prev_avg_sec if polling_row else 0.0, 1)

    # MTTA: create_time -> first 'ack' entry in history[] composite array
    # NOTE: alerts.history is composite type history[], NOT jsonb.
    mtta_row = _fetch_one(
        cursor,
        f"""
        WITH ack_times AS (
            SELECT
                a.id,
                a.create_time,
                MIN(h.update_time) AS first_ack_time
            FROM alerts a
            LEFT JOIN LATERAL unnest(COALESCE(a.history, ARRAY[]::history[])) AS h ON TRUE
            WHERE a.create_time IS NOT NULL
              AND (a.create_time >= %(prev_start)s AND a.create_time <= %(end)s)
              AND (h.status = 'ack' OR h.type = 'ack')
              AND h.update_time IS NOT NULL
              AND h.update_time >= a.create_time
              {filter_sql}
            GROUP BY a.id, a.create_time
        )
        SELECT
            ROUND(AVG(EXTRACT(EPOCH FROM (first_ack_time - create_time)) / 60.0) FILTER (
                WHERE create_time >= %(start)s AND create_time <= %(end)s
            )::numeric, 1) AS avg_min,
            ROUND(AVG(EXTRACT(EPOCH FROM (first_ack_time - create_time)) / 60.0) FILTER (
                WHERE create_time >= %(prev_start)s AND create_time < %(prev_end)s
            )::numeric, 1) AS prev_avg_min
        FROM ack_times
        """,
        params,
    )
    avg_mtta_min = _to_float(mtta_row.avg_min if mtta_row else 0.0, 1)
    prev_mtta_min = _to_float(mtta_row.prev_avg_min if mtta_row else 0.0, 1)

    # MTTR: create_time -> first 'closed' history timestamp (fallback last_receive_time / update_time)
    mttr_row = _fetch_one(
        cursor,
        f"""
        WITH closed_alerts AS (
            SELECT
                a.id,
                a.create_time,
                COALESCE(
                    MIN(h.update_time) FILTER (
                        WHERE (h.status = 'closed' OR h.type = 'close')
                          AND h.update_time IS NOT NULL
                          AND h.update_time >= a.create_time
                    ),
                    a.last_receive_time,
                    a.update_time
                ) AS resolved_time
            FROM alerts a
            LEFT JOIN LATERAL unnest(COALESCE(a.history, ARRAY[]::history[])) AS h ON TRUE
            WHERE a.status = 'closed'
              AND a.create_time IS NOT NULL
              {filter_sql}
            GROUP BY a.id, a.create_time, a.last_receive_time, a.update_time
        )
        SELECT
            ROUND(AVG(EXTRACT(EPOCH FROM (resolved_time - create_time)) / 60.0) FILTER (
                WHERE resolved_time >= %(start)s AND resolved_time <= %(end)s
                  AND resolved_time >= create_time
            )::numeric, 1) AS avg_min,
            ROUND(AVG(EXTRACT(EPOCH FROM (resolved_time - create_time)) / 60.0) FILTER (
                WHERE resolved_time >= %(prev_start)s AND resolved_time < %(prev_end)s
                  AND resolved_time >= create_time
            )::numeric, 1) AS prev_avg_min,
            ROUND(AVG(EXTRACT(EPOCH FROM (resolved_time - create_time)) / 60.0) FILTER (
                WHERE resolved_time >= %(start_30d)s AND resolved_time <= %(end)s
                  AND resolved_time >= create_time
            )::numeric, 1) AS avg_min_30d
        FROM closed_alerts
        """,
        params,
    )
    mttr_fallback = False
    if mttr_row and mttr_row.avg_min is not None:
        avg_mttr_min = _to_float(mttr_row.avg_min, 1)
    elif mttr_row and mttr_row.avg_min_30d is not None:
        avg_mttr_min = _to_float(mttr_row.avg_min_30d, 1)
        mttr_fallback = True
    else:
        avg_mttr_min = 0.0
    prev_mttr_min = _to_float(mttr_row.prev_avg_min if mttr_row else 0.0, 1)

    # Incidents filter clauses
    inc_clauses: List[str] = []
    inc_params: Dict[str, Any] = {
        'start': start,
        'end': end,
        'prev_end': prev_end,
        'bucket_sec': bucket_seconds,
    }
    if env:
        inc_clauses.append(
            "EXISTS (SELECT 1 FROM alerts al WHERE al.incident_id = i.id AND al.environment = %(env)s)"
        )
        inc_params['env'] = env
    if tag and tag != 'Untagged':
        inc_clauses.append(
            "(%(tag)s = ANY(COALESCE(i.tags, ARRAY[]::text[])) "
            "OR EXISTS (SELECT 1 FROM alerts al WHERE al.incident_id = i.id AND %(tag)s = ANY(COALESCE(al.tags, ARRAY[]::text[]))))"
        )
        inc_params['tag'] = tag
    inc_filter_sql = (' AND ' + ' AND '.join(inc_clauses)) if inc_clauses else ''

    inc_kpi_row = _fetch_one(
        cursor,
        f"""
        SELECT
            COUNT(*) FILTER (WHERE i.status <> 'closed') AS active_count,
            COUNT(*) FILTER (
                WHERE i.create_time < %(prev_end)s
                  AND (
                      i.status <> 'closed'
                      OR COALESCE(i.update_time, i.create_time) >= %(prev_end)s
                  )
            ) AS prev_active_count
        FROM incidents i
        WHERE 1=1 {inc_filter_sql}
        """,
        inc_params,
    )
    active_incidents = _to_int(inc_kpi_row.active_count if inc_kpi_row else 0)
    prev_active_incidents = _to_int(inc_kpi_row.prev_active_count if inc_kpi_row else 0)

    # ── 2. Volume Trend & Delay Trend (Continuous generate_series Buckets) ───
    opened_series = [0] * n_buckets
    closed_series = [0] * n_buckets
    sev_series = {
        'critical': [0] * n_buckets,
        'major': [0] * n_buckets,
        'warning': [0] * n_buckets,
        'minor': [0] * n_buckets,
        'normal': [0] * n_buckets,
    }
    polling_spark = [0.0] * n_buckets
    mtta_spark = [0.0] * n_buckets
    mttr_spark = [0.0] * n_buckets
    active_outages_spark = [0] * n_buckets
    active_incidents_spark = [0] * n_buckets

    if buckets:
        opened_bucket_expr = _bucket_expr('a.create_time')
        opened_rows = _fetch_all(
            cursor,
            f"""
            WITH series AS (
                SELECT generate_series(
                    %(first_bucket)s::timestamp,
                    %(last_bucket)s::timestamp,
                    make_interval(secs => %(bucket_sec)s)
                ) AS bucket
            ),
            agg AS (
                SELECT
                    {opened_bucket_expr} AS bucket,
                    COUNT(*) AS total,
                    COUNT(*) FILTER (WHERE a.severity = 'critical') AS critical,
                    COUNT(*) FILTER (WHERE a.severity = 'major') AS major,
                    COUNT(*) FILTER (WHERE a.severity = 'warning') AS warning,
                    COUNT(*) FILTER (WHERE a.severity = 'minor') AS minor,
                    COUNT(*) FILTER (WHERE a.severity IN ('normal', 'cleared', 'ok', 'informational')) AS normal,
                    ROUND(AVG(EXTRACT(EPOCH FROM (a.receive_time - a.create_time))) FILTER (
                        WHERE a.receive_time IS NOT NULL AND a.receive_time >= a.create_time
                    )::numeric, 1) AS avg_poll_sec
                FROM alerts a
                WHERE a.create_time >= %(start)s
                  AND a.create_time <= %(end)s
                  {filter_sql}
                GROUP BY bucket
            )
            SELECT
                s.bucket,
                COALESCE(agg.total, 0) AS total,
                COALESCE(agg.critical, 0) AS critical,
                COALESCE(agg.major, 0) AS major,
                COALESCE(agg.warning, 0) AS warning,
                COALESCE(agg.minor, 0) AS minor,
                COALESCE(agg.normal, 0) AS normal,
                COALESCE(agg.avg_poll_sec, 0) AS avg_poll_sec
            FROM series s
            LEFT JOIN agg ON agg.bucket = s.bucket
            ORDER BY s.bucket
            """,
            {**params, 'first_bucket': buckets[0], 'last_bucket': buckets[-1]},
        )
        for r in opened_rows:
            idx = bucket_index.get(r.bucket)
            if idx is not None:
                opened_series[idx] = _to_int(r.total)
                sev_series['critical'][idx] = _to_int(r.critical)
                sev_series['major'][idx] = _to_int(r.major)
                sev_series['warning'][idx] = _to_int(r.warning)
                sev_series['minor'][idx] = _to_int(r.minor)
                sev_series['normal'][idx] = _to_int(r.normal)
                polling_spark[idx] = _to_float(r.avg_poll_sec, 1)

        closed_bucket_expr = _bucket_expr('resolved_time')
        closed_rows = _fetch_all(
            cursor,
            f"""
            WITH closed_alerts AS (
                SELECT
                    a.id,
                    a.create_time,
                    COALESCE(
                        MIN(h.update_time) FILTER (
                            WHERE (h.status = 'closed' OR h.type = 'close')
                              AND h.update_time IS NOT NULL
                              AND h.update_time >= a.create_time
                        ),
                        a.last_receive_time,
                        a.update_time
                    ) AS resolved_time
                FROM alerts a
                LEFT JOIN LATERAL unnest(COALESCE(a.history, ARRAY[]::history[])) AS h ON TRUE
                WHERE a.status = 'closed'
                  AND a.create_time IS NOT NULL
                  {filter_sql}
                GROUP BY a.id, a.create_time, a.last_receive_time, a.update_time
            )
            SELECT
                {closed_bucket_expr} AS bucket,
                COUNT(*) AS closed_cnt,
                ROUND(AVG(EXTRACT(EPOCH FROM (resolved_time - create_time)) / 60.0) FILTER (
                    WHERE resolved_time >= create_time
                )::numeric, 1) AS avg_mttr_min
            FROM closed_alerts
            WHERE resolved_time >= %(start)s
              AND resolved_time <= %(end)s
            GROUP BY bucket
            ORDER BY bucket
            """,
            params,
        )
        for r in closed_rows:
            idx = bucket_index.get(r.bucket)
            if idx is not None:
                closed_series[idx] = _to_int(r.closed_cnt)
                mttr_spark[idx] = _to_float(r.avg_mttr_min, 1)

        mtta_bucket_expr = _bucket_expr('create_time')
        mtta_rows = _fetch_all(
            cursor,
            f"""
            WITH ack_times AS (
                SELECT
                    a.id,
                    a.create_time,
                    MIN(h.update_time) AS first_ack_time
                FROM alerts a
                LEFT JOIN LATERAL unnest(COALESCE(a.history, ARRAY[]::history[])) AS h ON TRUE
                WHERE a.create_time >= %(start)s
                  AND a.create_time <= %(end)s
                  AND (h.status = 'ack' OR h.type = 'ack')
                  AND h.update_time IS NOT NULL
                  AND h.update_time >= a.create_time
                  {filter_sql}
                GROUP BY a.id, a.create_time
            )
            SELECT
                {mtta_bucket_expr} AS bucket,
                ROUND(AVG(EXTRACT(EPOCH FROM (first_ack_time - create_time)) / 60.0)::numeric, 1) AS avg_mtta_min
            FROM ack_times
            GROUP BY bucket
            ORDER BY bucket
            """,
            params,
        )
        for r in mtta_rows:
            idx = bucket_index.get(r.bucket)
            if idx is not None:
                mtta_spark[idx] = _to_float(r.avg_mtta_min, 1)

        active_spark_rows = _fetch_all(
            cursor,
            f"""
            WITH series AS (
                SELECT generate_series(
                    %(first_bucket)s::timestamp,
                    %(last_bucket)s::timestamp,
                    make_interval(secs => %(bucket_sec)s)
                ) AS b_start
            ),
            alert_spans AS (
                SELECT
                    a.create_time,
                    CASE
                        WHEN a.status IN ('closed', 'expired')
                        THEN COALESCE(a.last_receive_time, a.update_time, a.create_time)
                        ELSE NULL
                    END AS end_time
                FROM alerts a
                WHERE a.create_time IS NOT NULL
                  AND (
                      a.status IN ('open', 'ack')
                      OR COALESCE(a.last_receive_time, a.update_time, a.create_time) >= %(first_bucket)s
                  )
                  {filter_sql}
            )
            SELECT
                s.b_start AS bucket,
                COUNT(al.create_time) AS active_cnt
            FROM series s
            LEFT JOIN alert_spans al
              ON al.create_time <= (s.b_start + make_interval(secs => %(bucket_sec)s))
             AND (al.end_time IS NULL OR al.end_time > (s.b_start + make_interval(secs => %(bucket_sec)s)))
            GROUP BY s.b_start
            ORDER BY s.b_start
            """,
            {**params, 'first_bucket': buckets[0], 'last_bucket': buckets[-1]},
        )
        for r in active_spark_rows:
            idx = bucket_index.get(r.bucket)
            if idx is not None:
                active_outages_spark[idx] = _to_int(r.active_cnt)

        inc_spark_rows = _fetch_all(
            cursor,
            f"""
            WITH series AS (
                SELECT generate_series(
                    %(first_bucket)s::timestamp,
                    %(last_bucket)s::timestamp,
                    make_interval(secs => %(bucket_sec)s)
                ) AS b_start
            ),
            inc_spans AS (
                SELECT
                    i.create_time,
                    CASE
                        WHEN i.status = 'closed' THEN COALESCE(i.update_time, i.create_time)
                        ELSE NULL
                    END AS end_time
                FROM incidents i
                WHERE i.create_time IS NOT NULL
                  AND (
                      i.status <> 'closed'
                      OR COALESCE(i.update_time, i.create_time) >= %(first_bucket)s
                  )
                  {inc_filter_sql}
            )
            SELECT
                s.b_start AS bucket,
                COUNT(isp.create_time) AS active_cnt
            FROM series s
            LEFT JOIN inc_spans isp
              ON isp.create_time <= (s.b_start + make_interval(secs => %(bucket_sec)s))
             AND (isp.end_time IS NULL OR isp.end_time > (s.b_start + make_interval(secs => %(bucket_sec)s)))
            GROUP BY s.b_start
            ORDER BY s.b_start
            """,
            {**inc_params, 'first_bucket': buckets[0], 'last_bucket': buckets[-1]},
        )
        for r in inc_spark_rows:
            idx = bucket_index.get(r.bucket)
            if idx is not None:
                active_incidents_spark[idx] = _to_int(r.active_cnt)

    # ── 3. Delay Analytics (Polling Lag Histogram + Resolution Buckets) ──────
    poll_hist_row = _fetch_one(
        cursor,
        f"""
        SELECT
            COUNT(*) FILTER (WHERE lag_sec < 15) AS b0,
            COUNT(*) FILTER (WHERE lag_sec >= 15 AND lag_sec < 30) AS b1,
            COUNT(*) FILTER (WHERE lag_sec >= 30 AND lag_sec < 60) AS b2,
            COUNT(*) FILTER (WHERE lag_sec >= 60 AND lag_sec < 120) AS b3,
            COUNT(*) FILTER (WHERE lag_sec >= 120) AS b4
        FROM (
            SELECT EXTRACT(EPOCH FROM (a.receive_time - a.create_time)) AS lag_sec
            FROM alerts a
            WHERE a.receive_time IS NOT NULL
              AND a.create_time IS NOT NULL
              AND a.receive_time >= a.create_time
              AND (
                  a.status IN ('open', 'ack')
                  OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
                  OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
              )
              {filter_sql}
        ) sub
        """,
        params,
    )
    polling_delay_buckets = [
        {'label': POLLING_DELAY_LABELS[i], 'count': _to_int(getattr(poll_hist_row, f'b{i}', 0) if poll_hist_row else 0)}
        for i in range(5)
    ]

    res_window_sql = """
        SELECT
            environment,
            COUNT(*) FILTER (WHERE dur_min < 5) AS b0,
            COUNT(*) FILTER (WHERE dur_min >= 5 AND dur_min < 15) AS b1,
            COUNT(*) FILTER (WHERE dur_min >= 15 AND dur_min < 60) AS b2,
            COUNT(*) FILTER (WHERE dur_min >= 60 AND dur_min < 240) AS b3,
            COUNT(*) FILTER (WHERE dur_min >= 240 AND dur_min < 1440) AS b4,
            COUNT(*) FILTER (WHERE dur_min >= 1440) AS b5
        FROM durations
        GROUP BY environment
    """
    res_cte_sql = f"""
        WITH closed_alerts AS (
            SELECT
                COALESCE(NULLIF(a.environment, ''), 'Unknown') AS environment,
                COALESCE(
                    MIN(h.update_time) FILTER (
                        WHERE (h.status = 'closed' OR h.type = 'close')
                          AND h.update_time IS NOT NULL
                          AND h.update_time >= a.create_time
                    ),
                    a.last_receive_time,
                    a.update_time
                ) AS resolved_time,
                a.create_time
            FROM alerts a
            LEFT JOIN LATERAL unnest(COALESCE(a.history, ARRAY[]::history[])) AS h ON TRUE
            WHERE a.status = 'closed'
              AND a.create_time IS NOT NULL
              {filter_sql}
            GROUP BY a.id, a.environment, a.create_time, a.last_receive_time, a.update_time
        ),
        durations AS (
            SELECT
                environment,
                EXTRACT(EPOCH FROM (resolved_time - create_time)) / 60.0 AS dur_min
            FROM closed_alerts
            WHERE resolved_time >= %(res_start)s
              AND resolved_time <= %(end)s
              AND resolved_time >= create_time
        )
        {res_window_sql}
    """
    res_rows = _fetch_all(cursor, res_cte_sql, {**params, 'res_start': start})
    resolution_fallback = False
    if not res_rows and duration < timedelta(days=30):
        res_rows = _fetch_all(cursor, res_cte_sql, {**params, 'res_start': end - timedelta(days=30)})
        if res_rows:
            resolution_fallback = True
    res_by_env: Dict[str, List[int]] = {e: [0] * 6 for e in PREFERRED_ENVS}
    for r in res_rows:
        res_by_env[r.environment] = [_to_int(getattr(r, f'b{i}', 0)) for i in range(6)]

    # ── 4. Environment & Status Breakdown (All active + in-window) ───────────
    env_breakdown_rows = _fetch_all(
        cursor,
        f"""
        SELECT
            COALESCE(NULLIF(a.environment, ''), 'Unknown') AS environment,
            COUNT(*) FILTER (WHERE a.status IN ('open', 'assign')) AS open_cnt,
            COUNT(*) FILTER (WHERE a.status = 'ack') AS ack_cnt,
            COUNT(*) FILTER (WHERE a.status = 'shelved') AS shelved_cnt,
            COUNT(*) FILTER (WHERE a.status IN ('closed', 'expired')) AS closed_cnt,
            COUNT(*) AS total
        FROM alerts a
        WHERE (
            a.status IN ('open', 'ack', 'assign', 'shelved')
            OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
            OR (a.update_time >= %(start)s AND a.update_time <= %(end)s)
            OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
        )
        {filter_no_env_sql}
        GROUP BY environment
        ORDER BY total DESC, environment ASC
        """,
        no_env_all_params,
    )
    env_map: Dict[str, Dict[str, Any]] = {}
    for r in env_breakdown_rows:
        env_map[r.environment] = {
            'environment': r.environment,
            'total': _to_int(r.total),
            'statuses': {
                'open': _to_int(r.open_cnt),
                'ack': _to_int(r.ack_cnt),
                'shelved': _to_int(r.shelved_cnt),
                'closed': _to_int(r.closed_cnt),
            },
        }
    environment_breakdown: List[Dict[str, Any]] = []
    for name in PREFERRED_ENVS:
        if name in env_map:
            environment_breakdown.append(env_map.pop(name))
    for name in sorted(env_map.keys()):
        environment_breakdown.append(env_map[name])

    # ── 5. Regional Breakdown (LEFT JOIN LATERAL unnest) ─────────────────────
    regional_rows = _fetch_all(
        cursor,
        f"""
        WITH tagged AS (
            SELECT
                COALESCE(NULLIF(TRIM(tag_val), ''), 'Untagged') AS tag_name,
                a.status,
                a.create_time,
                COALESCE(a.last_receive_time, a.update_time, a.create_time) AS resolved_time
            FROM alerts a
            LEFT JOIN LATERAL unnest(
                CASE WHEN COALESCE(array_length(a.tags, 1), 0) > 0 THEN a.tags ELSE ARRAY['Untagged']::text[] END
            ) AS tag_val ON TRUE
            WHERE (
                a.status IN ('open', 'ack', 'assign')
                OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
                OR (a.update_time >= %(start)s AND a.update_time <= %(end)s)
                OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
            )
            {filter_sql}
        )
        SELECT
            tag_name AS tag,
            COUNT(*) FILTER (WHERE status IN ('open', 'assign')) AS open_cnt,
            COUNT(*) FILTER (WHERE status = 'ack') AS ack_cnt,
            COUNT(*) FILTER (WHERE status = 'shelved') AS shelved_cnt,
            COUNT(*) FILTER (WHERE status IN ('closed', 'expired')) AS closed_cnt,
            COUNT(*) AS total,
            ROUND(AVG(EXTRACT(EPOCH FROM (resolved_time - create_time)) / 60.0) FILTER (
                WHERE status = 'closed' AND resolved_time >= create_time
            )::numeric, 1) AS avg_mttr_min
        FROM tagged
        GROUP BY tag_name
        ORDER BY total DESC, tag_name ASC
        LIMIT 12
        """,
        params,
    )
    regional_breakdown = [
        {
            'tag': r.tag,
            'open': _to_int(r.open_cnt),
            'ack': _to_int(r.ack_cnt),
            'shelved': _to_int(r.shelved_cnt),
            'closed': _to_int(r.closed_cnt),
            'total': _to_int(r.total),
            'avgMttrMin': _to_float(r.avg_mttr_min, 1),
        }
        for r in regional_rows
    ]

    # ── 6. Event & Service Breakdown (All active + in-window) ────────────────
    event_rows = _fetch_all(
        cursor,
        f"""
        SELECT
            COALESCE(NULLIF(a.event, ''), 'Unknown') AS name,
            COUNT(*) AS cnt
        FROM alerts a
        WHERE (
            a.status IN ('open', 'ack', 'assign')
            OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
            OR (a.update_time >= %(start)s AND a.update_time <= %(end)s)
            OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
        )
        {filter_sql}
        GROUP BY name
        ORDER BY cnt DESC, name ASC
        LIMIT 12
        """,
        params,
    )
    service_rows = _fetch_all(
        cursor,
        f"""
        SELECT
            COALESCE(NULLIF(TRIM(svc_val), ''), 'Unknown') AS name,
            COUNT(*) AS cnt
        FROM alerts a
        LEFT JOIN LATERAL unnest(
            CASE WHEN COALESCE(array_length(a.service, 1), 0) > 0 THEN a.service ELSE ARRAY['Unknown']::text[] END
        ) AS svc_val ON TRUE
        WHERE (
            a.status IN ('open', 'ack', 'assign')
            OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
            OR (a.update_time >= %(start)s AND a.update_time <= %(end)s)
            OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
        )
        {filter_sql}
        GROUP BY name
        ORDER BY cnt DESC, name ASC
        LIMIT 12
        """,
        params,
    )
    event_service_rows = _fetch_all(
        cursor,
        f"""
        SELECT
            COALESCE(NULLIF(a.event, ''), 'Unknown') AS event_name,
            COALESCE(NULLIF(TRIM(svc_val), ''), 'Unknown') AS service_name,
            COUNT(*) AS cnt
        FROM alerts a
        LEFT JOIN LATERAL unnest(
            CASE WHEN COALESCE(array_length(a.service, 1), 0) > 0 THEN a.service ELSE ARRAY['Unknown']::text[] END
        ) AS svc_val ON TRUE
        WHERE (
            a.status IN ('open', 'ack', 'assign')
            OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
            OR (a.update_time >= %(start)s AND a.update_time <= %(end)s)
            OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
        )
        {filter_sql}
        GROUP BY event_name, service_name
        ORDER BY cnt DESC
        LIMIT 25
        """,
        params,
    )
    event_and_service = {
        'byEvent': [{'name': r.name, 'count': _to_int(r.cnt)} for r in event_rows],
        'byService': [{'name': r.name, 'count': _to_int(r.cnt)} for r in service_rows],
        'matrix': [
            {'event': r.event_name, 'service': r.service_name, 'count': _to_int(r.cnt)}
            for r in event_service_rows
        ],
    }

    # ── 7. Top 10 Chronically Flapping Resources (LEFT JOIN LATERAL history) ─
    flapping_rows = _fetch_all(
        cursor,
        f"""
        WITH per_alert AS (
            SELECT
                a.id,
                a.resource,
                COALESCE(NULLIF(a.environment, ''), 'Unknown') AS environment,
                COALESCE(NULLIF(TRIM(a.tags[1]), ''), 'Untagged') AS region,
                a.status,
                COALESCE(a.last_receive_time, a.update_time, a.create_time) AS sort_time,
                COALESCE(a.duplicate_count, 0) AS dup_count,
                GREATEST(COALESCE(array_length(a.history, 1), 1), 1) AS state_changes
            FROM alerts a
            WHERE (
                a.status IN ('open', 'ack')
                OR (a.create_time >= %(start)s AND a.create_time <= %(end)s)
                OR (a.update_time >= %(start)s AND a.update_time <= %(end)s)
                OR (a.last_receive_time >= %(start)s AND a.last_receive_time <= %(end)s)
            )
            {filter_sql}
        ),
        resource_stats AS (
            SELECT
                resource,
                environment,
                region,
                SUM(dup_count) AS dup_count,
                SUM(state_changes) AS state_changes,
                (ARRAY_AGG(status ORDER BY sort_time DESC))[1] AS current_status
            FROM per_alert
            GROUP BY resource, environment, region
        )
        SELECT
            resource,
            environment,
            region,
            dup_count,
            state_changes,
            (dup_count + state_changes) AS flaps,
            current_status
        FROM resource_stats
        WHERE (dup_count + state_changes) > 0
        ORDER BY flaps DESC, dup_count DESC
        LIMIT 10
        """,
        params,
    )
    top_flapping = [
        {
            'resource': r.resource,
            'environment': r.environment,
            'region': r.region,
            'flaps': _to_int(r.flaps),
            'duplicateCount': _to_int(r.dup_count),
            'stateChanges': _to_int(r.state_changes),
            'currentStatus': r.current_status or 'unknown',
        }
        for r in flapping_rows
    ]

    # ── 8. Top 10 Longest-Standing Unresolved Outages ────────────────────────
    longest_rows = _fetch_all(
        cursor,
        f"""
        SELECT
            a.id,
            a.resource,
            COALESCE(NULLIF(a.environment, ''), 'Unknown') AS environment,
            COALESCE(NULLIF(a.severity, ''), 'indeterminate') AS severity,
            a.status,
            COALESCE(NULLIF(TRIM(a.tags[1]), ''), 'Untagged') AS region,
            a.create_time,
            ROUND((EXTRACT(EPOCH FROM ((NOW() AT TIME ZONE 'utc') - a.create_time)) / 60.0)::numeric, 1) AS duration_min
        FROM alerts a
        WHERE a.status IN ('open', 'ack')
          AND a.create_time IS NOT NULL
          {filter_sql}
        ORDER BY EXTRACT(EPOCH FROM ((NOW() AT TIME ZONE 'utc') - a.create_time)) DESC
        LIMIT 10
        """,
        params,
    )
    top_longest_outages = [
        {
            'id': r.id,
            'resource': r.resource,
            'environment': r.environment,
            'severity': r.severity,
            'status': r.status,
            'region': r.region,
            'durationMinutes': max(0.0, _to_float(r.duration_min, 1)),
            'createTime': _iso_utc(r.create_time),
        }
        for r in longest_rows
    ]

    # ── 9. Outage Density Heatmap (Full 7×24 Grid in IST, min 7d lookback) ───
    heatmap_start = min(start, end - timedelta(days=7))
    heatmap_rows = _fetch_all(
        cursor,
        f"""
        WITH grid AS (
            SELECT d AS dow, h AS hod
            FROM generate_series(0, 6) AS d
            CROSS JOIN generate_series(0, 23) AS h
        ),
        events AS (
            SELECT a.create_time AS ts
            FROM alerts a
            WHERE a.create_time IS NOT NULL
              AND (
                  (a.create_time >= %(hm_start)s AND a.create_time <= %(end)s)
                  OR a.status IN ('open', 'ack')
              )
              {filter_sql}
            UNION ALL
            SELECT a.last_receive_time AS ts
            FROM alerts a
            WHERE a.last_receive_time IS NOT NULL
              AND a.last_receive_time <> a.create_time
              AND a.last_receive_time >= %(hm_start)s
              AND a.last_receive_time <= %(end)s
              {filter_sql}
        ),
        counts AS (
            SELECT
                (EXTRACT(ISODOW FROM ((ts AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Kolkata'))::int - 1) AS dow,
                EXTRACT(HOUR FROM ((ts AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Kolkata'))::int AS hod,
                COUNT(*) AS cnt
            FROM events
            GROUP BY dow, hod
        )
        SELECT
            g.dow,
            g.hod,
            COALESCE(c.cnt, 0) AS cnt
        FROM grid g
        LEFT JOIN counts c ON c.dow = g.dow AND c.hod = g.hod
        ORDER BY g.dow, g.hod
        """,
        {**params, 'hm_start': heatmap_start},
    )
    outage_heatmap = [[_to_int(r.dow), _to_int(r.hod), _to_int(r.cnt)] for r in heatmap_rows]

    # ── 10. Incident Workload & Pipeline Health ──────────────────────────────
    inc_assignee_rows = _fetch_all(
        cursor,
        f"""
        SELECT
            COALESCE(NULLIF(TRIM(i.assignee), ''), 'Unassigned') AS assignee,
            COUNT(*) FILTER (WHERE i.status IN ('open', 'assign')) AS open_cnt,
            COUNT(*) FILTER (WHERE i.status = 'ack') AS ack_cnt,
            COUNT(*) FILTER (WHERE i.status = 'closed') AS closed_cnt,
            COUNT(*) AS total
        FROM incidents i
        WHERE (
            i.status <> 'closed'
            OR (i.create_time >= %(start)s AND i.create_time <= %(end)s)
            OR (i.update_time >= %(start)s AND i.update_time <= %(end)s)
        )
        {inc_filter_sql}
        GROUP BY assignee
        ORDER BY total DESC, assignee ASC
        LIMIT 10
        """,
        inc_params,
    )
    incidents_by_assignee = [
        {
            'assignee': r.assignee,
            'open': _to_int(r.open_cnt),
            'ack': _to_int(r.ack_cnt),
            'closed': _to_int(r.closed_cnt),
            'total': _to_int(r.total),
        }
        for r in inc_assignee_rows
    ]

    hb_cust_sql = ''
    hb_params: Dict[str, Any] = {}
    if customers:
        hb_cust_sql = 'WHERE customer = ANY(%(customers)s)'
        hb_params['customers'] = customers

    max_latency_ms = _to_int(current_app.config.get('HEARTBEAT_MAX_LATENCY', 2000), 2000)
    hb_rows = _fetch_all(
        cursor,
        f"""
        SELECT
            id,
            origin,
            tags,
            timeout,
            create_time,
            receive_time,
            EXTRACT(EPOCH FROM (receive_time - create_time)) * 1000.0 AS latency_ms,
            EXTRACT(EPOCH FROM ((NOW() AT TIME ZONE 'utc') - receive_time)) AS age_sec
        FROM heartbeats
        {hb_cust_sql}
        ORDER BY receive_time DESC NULLS LAST
        LIMIT 25
        """,
        hb_params,
    )
    heartbeats = []
    for r in hb_rows:
        timeout_sec = _to_int(r.timeout, 300)
        latency_ms = max(0, round(_to_float(r.latency_ms, 0)))
        age_sec = max(0.0, _to_float(r.age_sec, 1))
        if r.receive_time is None or age_sec > timeout_sec:
            hb_status = 'expired'
        elif latency_ms > max_latency_ms:
            hb_status = 'slow'
        else:
            hb_status = 'ok'
        heartbeats.append({
            'id': r.id,
            'origin': r.origin,
            'status': hb_status,
            'latencyMs': latency_ms,
            'ageSec': age_sec,
            'timeout': timeout_sec,
            'tags': list(r.tags or []),
            'receiveTime': _iso_utc(r.receive_time),
        })

    plugin_rows = _fetch_all(
        cursor,
        """
        SELECT
            name,
            display_name,
            enabled,
            last_sent_at,
            last_error
        FROM plugin_configs
        ORDER BY display_name ASC
        """,
        {},
    )
    plugins_list = [
        {
            'name': r.name,
            'displayName': r.display_name,
            'enabled': bool(r.enabled),
            'lastSentAt': _iso_utc(r.last_sent_at),
            'lastError': r.last_error or None,
        }
        for r in plugin_rows
    ]

    bo_clauses = ["start_time <= (NOW() AT TIME ZONE 'utc')", "end_time >= (NOW() AT TIME ZONE 'utc')"]
    bo_params: Dict[str, Any] = {}
    if env:
        bo_clauses.append("(environment = %(env)s OR environment IS NULL OR environment = '')")
        bo_params['env'] = env
    if customers:
        bo_clauses.append('customer = ANY(%(customers)s)')
        bo_params['customers'] = customers
    bo_row = _fetch_one(
        cursor,
        f"SELECT COUNT(*) AS cnt FROM blackouts WHERE {' AND '.join(bo_clauses)}",
        bo_params,
    )
    active_blackouts = _to_int(bo_row.cnt if bo_row else 0)

    return jsonify(
        status='ok',
        meta={
            'range': range_key,
            'from': _iso_utc(start),
            'to': _iso_utc(end),
            'bucketInterval': bucket_label,
            'bucketSeconds': bucket_seconds,
            'generatedAt': _iso_utc(datetime.utcnow()),
            'environment': env or 'ALL',
            'tag': tag or '',
            'availableEnvironments': available_envs,
            'availableTags': available_tags,
        },
        kpis={
            'activeOutages': {
                'value': active_outages,
                'previous': prev_active_outages,
                'delta': active_outages - prev_active_outages,
                'deltaPct': _delta_pct(active_outages, prev_active_outages),
                'sparkline': active_outages_spark,
            },
            'avgPollingDelaySec': {
                'value': avg_polling_sec,
                'p95': p95_polling_sec,
                'previous': prev_polling_sec,
                'delta': round(avg_polling_sec - prev_polling_sec, 1),
                'deltaPct': _delta_pct(avg_polling_sec, prev_polling_sec),
                'sparkline': polling_spark,
            },
            'avgMttaMin': {
                'value': avg_mtta_min,
                'previous': prev_mtta_min,
                'delta': round(avg_mtta_min - prev_mtta_min, 1),
                'deltaPct': _delta_pct(avg_mtta_min, prev_mtta_min),
                'sparkline': mtta_spark,
            },
            'avgMttrMin': {
                'value': avg_mttr_min,
                'previous': prev_mttr_min,
                'delta': round(avg_mttr_min - prev_mttr_min, 1),
                'deltaPct': _delta_pct(avg_mttr_min, prev_mttr_min),
                'fallback30d': mttr_fallback,
                'sparkline': mttr_spark,
            },
            'activeIncidents': {
                'value': active_incidents,
                'previous': prev_active_incidents,
                'delta': active_incidents - prev_active_incidents,
                'deltaPct': _delta_pct(active_incidents, prev_active_incidents),
                'sparkline': active_incidents_spark,
            },
        },
        volumeTrend={
            'timestamps': timestamps,
            'opened': opened_series,
            'closed': closed_series,
            'bySeverity': sev_series,
        },
        delayAnalytics={
            'pollingDelayBuckets': polling_delay_buckets,
            'resolutionBuckets': {
                'labels': RESOLUTION_LABELS,
                'byEnvironment': res_by_env,
                'fallback30d': resolution_fallback,
                'windowLabel': 'Last 30d' if resolution_fallback else range_key.upper(),
            },
            'delayTrend': {
                'timestamps': timestamps,
                'avgPollingDelaySec': polling_spark,
                'avgMttaMin': mtta_spark,
                'avgMttrMin': mttr_spark,
            },
        },
        environmentBreakdown=environment_breakdown,
        regionalBreakdown=regional_breakdown,
        eventAndServiceBreakdown=event_and_service,
        topFlapping=top_flapping,
        topLongestOutages=top_longest_outages,
        outageHeatmap=outage_heatmap,
        incidentAndPipelineHealth={
            'incidentsByAssignee': incidents_by_assignee,
            'heartbeats': heartbeats,
            'plugins': plugins_list,
            'activeBlackouts': active_blackouts,
        },
    )
