-- Run only after uploading the two exact synthetic files to MT_STAGE.
-- Do not force or truncate prior loads. Check counts; stop if unexpected.
USE WAREHOUSE MT_DEMO_WH;
COPY INTO MT_DEMO_DB.PUBLIC.RAW_EVENTS
  FROM @MT_DEMO_DB.PUBLIC.MT_STAGE
  FILES = ('incident_damaged.json')
  FILE_FORMAT = (TYPE = JSON STRIP_OUTER_ARRAY = TRUE)
  ON_ERROR = 'ABORT_STATEMENT';
COPY INTO MT_DEMO_DB.PUBLIC.ENGINE_RECORDS
  FROM @MT_DEMO_DB.PUBLIC.MT_STAGE
  FILES = ('incident_damaged_rust.json')
  FILE_FORMAT = (TYPE = JSON STRIP_OUTER_ARRAY = TRUE)
  ON_ERROR = 'ABORT_STATEMENT';
SELECT 'RAW_EVENTS' AS TABLE_NAME, COUNT(*) AS ROW_COUNT
  FROM MT_DEMO_DB.PUBLIC.RAW_EVENTS
UNION ALL SELECT 'ENGINE_RECORDS', COUNT(*)
  FROM MT_DEMO_DB.PUBLIC.ENGINE_RECORDS;
-- Expected rows: 104 each.
SELECT PAYLOAD:delivery_id::STRING AS DELIVERY_ID,
       PAYLOAD:decision:code::STRING AS DECISION,
       PAYLOAD:decision:resulting_book_state::STRING AS BOOK_STATE
FROM MT_DEMO_DB.PUBLIC.ENGINE_RECORDS
WHERE PAYLOAD:delivery_id::STRING IN ('inc_0061','inc_resync_reset','inc_resync_bid','inc_resync_ask')
ORDER BY PAYLOAD:decision:decision_time_ns::NUMBER;
-- Run analytics.sql separately, download raw CSV and verify locally.
-- When finished, suspend MT_DEMO_WH via Snowsight or a separate ALTER.
