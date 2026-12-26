USE WAREHOUSE MT4_DEMO_WH;
USE DATABASE MT4_DEMO_DB;
USE SCHEMA PORTFOLIO;
ALTER SESSION SET QUERY_TAG='markettrace-v4-validation',STATEMENT_TIMEOUT_IN_SECONDS=120;
COPY INTO MT3_INBOX(envelope,source_file) FROM (SELECT $1,METADATA$FILENAME FROM @MT3_STAGE) FILES=('damaged.ndjson','repaired.ndjson') ON_ERROR='ABORT_STATEMENT' FORCE=TRUE;
CALL MT3_CONSUME();
SELECT run_id,window_id,end_ns,start_ns,status,valid_returns,numeric_value,TO_JSON(delivery_ids) delivery_ids FROM MT3_WINDOWS ORDER BY run_id,end_ns,window_id;
