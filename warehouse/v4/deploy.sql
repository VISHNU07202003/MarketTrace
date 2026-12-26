-- Cloud candidate only; no live testing. Use a new dedicated schema and X-Small warehouse.
-- The SDK from_table uses the default streaming pipe. No scheduled task is enabled.
CREATE TABLE IF NOT EXISTS MT4_STREAM_ROWS (
  STREAM_ID VARCHAR NOT NULL, SOURCE_OFFSET NUMBER(38,0) NOT NULL,
  RUN_ID VARCHAR NOT NULL, KIND VARCHAR NOT NULL, PAYLOAD_TEXT VARCHAR NOT NULL,
  PAYLOAD_SHA256 VARCHAR NOT NULL
);
CREATE OR REPLACE VIEW MT4_STREAM_AUDIT AS
SELECT STREAM_ID,RUN_ID,
 COUNT(*) row_count, COUNT(DISTINCT SOURCE_OFFSET) distinct_offsets,
 MIN(SOURCE_OFFSET) first_offset,MAX(SOURCE_OFFSET) last_offset,
 COUNT_IF(KIND='MANIFEST') manifest_count,
 COUNT_IF(COALESCE(SHA2(PAYLOAD_TEXT,256)=PAYLOAD_SHA256,FALSE)=FALSE) hash_failures
FROM MT4_STREAM_ROWS GROUP BY STREAM_ID,RUN_ID;
-- Canonical producer manifest and individually verified delivery payloads must agree.
CREATE OR REPLACE VIEW MT4_MANIFESTS AS
WITH m AS (
 SELECT STREAM_ID,RUN_ID,SOURCE_OFFSET,TRY_PARSE_JSON(PAYLOAD_TEXT) envelope
 FROM MT4_STREAM_ROWS WHERE KIND='MANIFEST'
)
SELECT m.*,TRY_PARSE_JSON(envelope:body::VARCHAR) bundle
FROM m JOIN MT4_STREAM_AUDIT a USING(STREAM_ID,RUN_ID)
WHERE a.manifest_count=1 AND a.row_count=a.distinct_offsets AND a.hash_failures=0
AND a.first_offset=1 AND a.row_count=a.last_offset AND a.last_offset=m.SOURCE_OFFSET
AND SHA2(m.envelope:body::VARCHAR,256)=m.envelope:sha256::VARCHAR
AND m.envelope:run_id::VARCHAR=m.RUN_ID
AND SHA2(m.envelope:sha256::VARCHAR||':'||m.RUN_ID,256)=m.STREAM_ID;
CREATE OR REPLACE VIEW MT4_RECONCILIATION AS
WITH expected AS (
 SELECT m.STREAM_ID,m.RUN_ID,e.index+1 expected_offset,e.value expected_payload
 FROM MT4_MANIFESTS m,LATERAL FLATTEN(INPUT=>m.bundle:evidence) e
), actual AS (
 SELECT STREAM_ID,RUN_ID,SOURCE_OFFSET,TRY_PARSE_JSON(PAYLOAD_TEXT) payload
 FROM MT4_STREAM_ROWS WHERE KIND='DELIVERY'
)
SELECT COALESCE(e.stream_id,a.stream_id) stream_id,COALESCE(e.run_id,a.run_id) run_id,
COALESCE(e.expected_offset,a.source_offset) source_offset,
CASE WHEN e.expected_offset IS NULL THEN 'UNEXPECTED'
     WHEN a.source_offset IS NULL THEN 'MISSING'
     WHEN e.expected_payload IS DISTINCT FROM a.payload THEN 'MISMATCH'
     ELSE 'MATCH' END outcome
FROM expected e FULL OUTER JOIN actual a
ON e.stream_id=a.stream_id AND e.run_id=a.run_id AND e.expected_offset=a.source_offset;
CREATE OR REPLACE VIEW MT4_VERIFIED AS
SELECT m.STREAM_ID,m.RUN_ID,m.envelope,m.bundle
FROM MT4_MANIFESTS m
WHERE m.source_offset=ARRAY_SIZE(m.bundle:evidence)+1
AND m.bundle:run_id::VARCHAR=m.RUN_ID
AND NOT EXISTS (SELECT 1 FROM MT4_RECONCILIATION x
 WHERE x.stream_id=m.stream_id AND x.run_id=m.run_id AND x.outcome!='MATCH');
-- Read-only summary. Do not automatically publish into v3 ledger.
SELECT * FROM MT4_STREAM_AUDIT;
SELECT * FROM MT4_RECONCILIATION WHERE OUTCOME!='MATCH';
SELECT RUN_ID,STREAM_ID,ARRAY_SIZE(bundle:evidence) verified_deliveries FROM MT4_VERIFIED;
