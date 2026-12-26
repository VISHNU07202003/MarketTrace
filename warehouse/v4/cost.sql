-- Optional account-usage access required. Tag the workload before running actual validation.
ALTER SESSION SET QUERY_TAG='markettrace_v4_validation';
-- Execute relevant queries in this session before reading their cost.
SELECT query_id,query_type,total_elapsed_time,bytes_scanned,rows_produced,execution_status
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time>=DATEADD(day,-1,CURRENT_TIMESTAMP()) AND query_tag='markettrace_v4_validation'
AND query_type!='ALTER_SESSION' ORDER BY start_time DESC LIMIT 100;
-- Query compute only; latency up to 8 hours and <=~100ms queries may be omitted.
SELECT q.query_id,q.total_elapsed_time,q.bytes_scanned,a.credits_attributed_compute
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY q
LEFT JOIN SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY a
ON q.query_id=a.query_id AND a.start_time>=DATEADD(day,-1,CURRENT_TIMESTAMP())
WHERE q.start_time>=DATEADD(day,-1,CURRENT_TIMESTAMP())
AND q.query_tag='markettrace_v4_validation' AND q.query_type!='ALTER_SESSION'
ORDER BY q.start_time DESC LIMIT 100;
ALTER SESSION UNSET QUERY_TAG;
