-- Keep MT3_CONSUME_TASK suspended. Upload damaged.ndjson and repaired.ndjson to MT3_STAGE first.
COPY INTO MT3_INBOX(envelope,source_file)
FROM (SELECT $1,METADATA$FILENAME FROM @MT3_STAGE)
FILES=('damaged.ndjson','repaired.ndjson') ON_ERROR='ABORT_STATEMENT';
CALL MT3_CONSUME();
SELECT * FROM MT3_VALIDATION ORDER BY run_id;
SELECT * FROM MT3_CONFLICTS;
SELECT * FROM MT3_REJECTS;
SELECT run_id, status,COUNT(*) window_count FROM MT3_WINDOWS GROUP BY 1,2 ORDER BY 1,2;
SELECT * FROM MT3_INCIDENTS;
SELECT * FROM MT3_AFFECTED_WINDOWS ORDER BY run_id,window_id;
SELECT action,COUNT(*) FROM MT3_REPAIR_PLAN GROUP BY 1;
SELECT * FROM MT3_REPAIR_PLAN ORDER BY end_ns,window_id;
-- Re-run COPY with FORCE=TRUE only for explicit duplicate load test.
-- CALL MT3_CONSUME(); expected same run/result counts. No data updates.
