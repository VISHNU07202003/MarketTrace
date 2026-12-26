-- OPTIONAL Snowflake deployment in a dedicated demo database/schema.
-- Select your isolated database/schema and existing X-Small warehouse first.
-- Never run in a production schema. Task is created suspended.
CREATE FILE FORMAT IF NOT EXISTS MT3_JSON TYPE=JSON;
CREATE STAGE IF NOT EXISTS MT3_STAGE FILE_FORMAT=MT3_JSON;
CREATE TABLE IF NOT EXISTS MT3_INBOX (envelope VARIANT, source_file VARCHAR, loaded_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP());
CREATE STREAM IF NOT EXISTS MT3_INBOX_STREAM ON TABLE MT3_INBOX APPEND_ONLY=TRUE;
CREATE TABLE IF NOT EXISTS MT3_CANDIDATES (
  run_id VARCHAR NOT NULL, digest VARCHAR NOT NULL, body VARCHAR NOT NULL,
  first_seen TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
CREATE TABLE IF NOT EXISTS MT3_REJECTS (
  envelope VARIANT, source_file VARCHAR, reason VARCHAR, seen_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
-- A single task serializes accepted writes. Standard tables don't enforce uniqueness.
-- Transaction consumes stream only on successful commit; use same procedure for manual test,
-- but never call it concurrently with the task.
CREATE OR REPLACE PROCEDURE MT3_CONSUME()
RETURNS VARCHAR
LANGUAGE SQL EXECUTE AS OWNER
AS
$$
BEGIN
  BEGIN TRANSACTION;
  INSERT INTO MT3_REJECTS(envelope,source_file,reason)
  SELECT envelope,source_file,'Malformed or invalid hash / run identity'
  FROM MT3_INBOX_STREAM
  WHERE NOT COALESCE(
    TYPEOF(envelope:body)='VARCHAR' AND TYPEOF(envelope:run_id)='VARCHAR'
    AND TYPEOF(envelope:sha256)='VARCHAR'
    AND SHA2(envelope:body::VARCHAR,256)=envelope:sha256::VARCHAR
    AND GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'run_id')::VARCHAR=envelope:run_id::VARCHAR
    AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'windows'))='ARRAY'
    AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'evidence'))='ARRAY'
    AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'incidents'))='ARRAY'
    AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'incident_windows'))='ARRAY',
    FALSE);
  MERGE INTO MT3_CANDIDATES t USING (
    SELECT DISTINCT envelope:run_id::VARCHAR run_id,
      envelope:sha256::VARCHAR digest, envelope:body::VARCHAR body
    FROM MT3_INBOX_STREAM
    WHERE COALESCE(
      TYPEOF(envelope:body)='VARCHAR' AND TYPEOF(envelope:run_id)='VARCHAR'
      AND TYPEOF(envelope:sha256)='VARCHAR'
      AND SHA2(envelope:body::VARCHAR,256)=envelope:sha256::VARCHAR
      AND GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'run_id')::VARCHAR=envelope:run_id::VARCHAR
      AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'windows'))='ARRAY'
      AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'evidence'))='ARRAY'
      AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'incidents'))='ARRAY'
      AND TYPEOF(GET(TRY_PARSE_JSON(envelope:body::VARCHAR),'incident_windows'))='ARRAY',
      FALSE)
  ) s ON t.run_id=s.run_id AND t.digest=s.digest
  WHEN NOT MATCHED THEN INSERT(run_id,digest,body) VALUES(s.run_id,s.digest,s.body);
  COMMIT;
  RETURN 'Consumed';
EXCEPTION WHEN OTHER THEN
  ROLLBACK;
  RAISE;
END;
$$;
-- Replace MT3_DEMO_WH with your dedicated existing X-Small warehouse name before running.
CREATE TASK IF NOT EXISTS MT3_CONSUME_TASK WAREHOUSE=MT3_DEMO_WH
  WHEN SYSTEM$STREAM_HAS_DATA('MT3_INBOX_STREAM')
AS CALL MT3_CONSUME();

-- Multiple authenticated payloads with the same run ID cause exclusion, rather than
-- choosing a last-write-wins value. The candidates remain available for investigation.
CREATE OR REPLACE VIEW MT3_CONFLICTS AS
SELECT run_id, COUNT(DISTINCT digest) distinct_payloads
FROM MT3_CANDIDATES GROUP BY run_id HAVING COUNT(DISTINCT digest)>1;

CREATE OR REPLACE VIEW MT3_UNAMBIGUOUS AS
SELECT run_id,digest,PARSE_JSON(body) b
FROM MT3_CANDIDATES
WHERE run_id NOT IN (SELECT run_id FROM MT3_CONFLICTS);

-- Run-level integrity checks. Local producer verifies the full derived computation;
-- cloud checks are deliberately structural, not an independent replay oracle.
CREATE OR REPLACE VIEW MT3_VALIDATION AS
WITH e AS (
 SELECT r.run_id,COUNT(DISTINCT f.value:delivery_id::VARCHAR) unique_deliveries
 FROM MT3_UNAMBIGUOUS r,LATERAL FLATTEN(INPUT=>r.b:evidence) f GROUP BY r.run_id
), w AS (
 SELECT r.run_id,COUNT(DISTINCT f.value:window_id::VARCHAR) unique_windows
 FROM MT3_UNAMBIGUOUS r,LATERAL FLATTEN(INPUT=>r.b:windows) f GROUP BY r.run_id
)
SELECT r.run_id,r.digest,
       COALESCE(r.b:evidence_count::INT=ARRAY_SIZE(r.b:evidence),FALSE) evidence_count_pass,
       COALESCE(r.b:window_count::INT=ARRAY_SIZE(r.b:windows),FALSE) window_count_pass,
       COALESCE(r.b:calculation_version::VARCHAR='volatility-10-v1',FALSE) version_pass,
       COALESCE(COALESCE(e.unique_deliveries,0)=ARRAY_SIZE(r.b:evidence),FALSE) unique_delivery_pass,
       COALESCE(COALESCE(w.unique_windows,0)=ARRAY_SIZE(r.b:windows),FALSE) unique_window_pass
FROM MT3_UNAMBIGUOUS r LEFT JOIN e USING(run_id) LEFT JOIN w USING(run_id);
CREATE OR REPLACE VIEW MT3_RUNS AS
SELECT r.run_id,r.digest,r.b:revision::INT revision,
       IFF(IS_NULL_VALUE(r.b:parent_run_id),NULL,r.b:parent_run_id::VARCHAR) parent_run_id,
       r.b:instrument::VARCHAR instrument,r.b
FROM MT3_UNAMBIGUOUS r JOIN MT3_VALIDATION v USING(run_id,digest)
WHERE v.evidence_count_pass AND v.window_count_pass AND v.version_pass AND v.unique_delivery_pass AND v.unique_window_pass;
CREATE OR REPLACE VIEW MT3_WINDOWS AS
SELECT r.run_id,r.revision,r.parent_run_id,r.instrument,w.value:window_id::VARCHAR window_id,
       w.value:end_ns::NUMBER(38,0) end_ns,w.value:start_ns::NUMBER(38,0) start_ns,
       w.value:status::VARCHAR status,w.value:valid_returns::INT valid_returns,
       IFF(IS_NULL_VALUE(w.value:value),NULL,w.value:value::DOUBLE) numeric_value,
       w.value:delivery_ids delivery_ids
FROM MT3_RUNS r,LATERAL FLATTEN(INPUT=>r.b:windows) w;
CREATE OR REPLACE VIEW MT3_INCIDENTS AS
SELECT r.run_id,r.revision,i.value incident FROM MT3_RUNS r,LATERAL FLATTEN(INPUT=>r.b:incidents) i;
CREATE OR REPLACE VIEW MT3_AFFECTED_WINDOWS AS
SELECT r.run_id,r.revision,l.value:incident_id::VARCHAR incident_id,l.value:window_id::VARCHAR window_id
FROM MT3_RUNS r,LATERAL FLATTEN(INPUT=>r.b:incident_windows) l;
CREATE OR REPLACE VIEW MT3_WINDOW_EVIDENCE AS
SELECT w.run_id,w.revision,w.window_id,d.index evidence_position,d.value::VARCHAR delivery_id
FROM MT3_WINDOWS w,LATERAL FLATTEN(INPUT=>w.delivery_ids) d;
CREATE OR REPLACE VIEW MT3_DELIVERIES AS
SELECT r.run_id,e.value:delivery_id::VARCHAR delivery_id,e.value:event event,e.value:record replay_record
FROM MT3_RUNS r,LATERAL FLATTEN(INPUT=>r.b:evidence) e;
-- Full outer comparison scoped to consecutive, same-instrument parent-child revisions.
CREATE OR REPLACE VIEW MT3_REPAIR_PLAN AS
WITH parents AS (
 SELECT c.run_id child_run_id,p.run_id parent_run_id
 FROM MT3_RUNS c JOIN MT3_RUNS p ON c.parent_run_id=p.run_id
 AND c.revision=p.revision+1 AND c.instrument=p.instrument
), before_w AS (
 SELECT p.child_run_id,w.* FROM parents p JOIN MT3_WINDOWS w ON p.parent_run_id=w.run_id
), after_w AS (
 SELECT p.child_run_id,w.* FROM parents p JOIN MT3_WINDOWS w ON p.child_run_id=w.run_id
)
SELECT COALESCE(a.child_run_id,b.child_run_id) child_run_id,
       COALESCE(a.window_id,b.window_id) window_id,
       CASE WHEN a.window_id IS NULL THEN 'NEW_WINDOW'
       WHEN b.window_id IS NULL THEN 'WITHDRAW_WINDOW'
       WHEN a.status!='VALID' AND b.status='VALID' THEN 'RECOVERED'
       WHEN a.status='VALID' AND b.status!='VALID' THEN 'INVALIDATED'
       ELSE 'EVIDENCE_CHANGED' END action,
       a.status before_status,b.status after_status,a.numeric_value before_value,b.numeric_value after_value,
       COALESCE(b.end_ns,a.end_ns) end_ns
FROM before_w a FULL OUTER JOIN after_w b
ON a.child_run_id=b.child_run_id AND a.window_id=b.window_id
WHERE a.window_id IS NULL OR b.window_id IS NULL
OR a.status IS DISTINCT FROM b.status OR a.numeric_value IS DISTINCT FROM b.numeric_value
OR a.delivery_ids IS DISTINCT FROM b.delivery_ids OR a.valid_returns IS DISTINCT FROM b.valid_returns
OR a.end_ns IS DISTINCT FROM b.end_ns OR a.start_ns IS DISTINCT FROM b.start_ns;
