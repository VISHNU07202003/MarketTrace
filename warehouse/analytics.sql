-- Read-only parity query for the damaged synthetic incident already loaded in
-- Snowsight. Use the existing demo warehouse; this statement creates nothing.
-- Export every result row to CSV (do not filter to selected delivery IDs).
WITH events AS (
    SELECT payload:delivery_id::STRING AS delivery_id,
           payload:receive_time_ns::NUMBER(38,0) AS ts_ns
    FROM MT_DEMO_DB.PUBLIC.RAW_EVENTS
    WHERE payload:run_id::STRING = 'run_incident_damaged_s303'
      AND payload:message_kind::STRING = 'UPDATE'
), engine AS (
    SELECT payload:delivery_id::STRING AS delivery_id,
           payload:decision:decision_time_ns::NUMBER(38,0) AS ts_ns,
           CASE WHEN payload:decision:resulting_book_state::STRING = 'VALID'
                THEN payload:metrics:midpoint_half_ticks::NUMBER(38,0)
           END AS midpoint_half_ticks,
           COUNT(*) OVER (PARTITION BY payload:delivery_id::STRING,
                                       payload:decision:decision_time_ns::NUMBER(38,0)) AS record_count
    FROM MT_DEMO_DB.PUBLIC.ENGINE_RECORDS
), samples AS (
    SELECT e.delivery_id, e.ts_ns, r.midpoint_half_ticks, r.record_count,
           LAG(e.ts_ns) OVER (ORDER BY e.ts_ns, e.delivery_id) AS prev_ts,
           LAG(r.midpoint_half_ticks) OVER (ORDER BY e.ts_ns, e.delivery_id) AS prev_mid
    FROM events e
    LEFT JOIN engine r ON r.delivery_id = e.delivery_id AND r.ts_ns = e.ts_ns
), returns AS (
    SELECT delivery_id, ts_ns, record_count,
           CASE WHEN ts_ns - prev_ts = 1000000000
                     AND midpoint_half_ticks > 0 AND prev_mid > 0
                THEN LN(midpoint_half_ticks::DOUBLE / prev_mid::DOUBLE)
           END AS log_return
    FROM samples
), windows AS (
    SELECT delivery_id, ts_ns, record_count,
           COUNT(log_return) OVER (
               ORDER BY ts_ns, delivery_id ROWS BETWEEN 9 PRECEDING AND CURRENT ROW
           ) AS valid_returns,
           STDDEV_SAMP(log_return) OVER (
               ORDER BY ts_ns, delivery_id ROWS BETWEEN 9 PRECEDING AND CURRENT ROW
           ) AS volatility
    FROM returns
)
SELECT delivery_id, ts_ns, COALESCE(record_count, 0) AS record_count, valid_returns,
       IFF(valid_returns = 10, 'VALID', 'INCOMPLETE') AS window_status,
       IFF(valid_returns = 10, volatility, NULL) AS rolling_volatility
FROM windows
ORDER BY ts_ns, delivery_id;
