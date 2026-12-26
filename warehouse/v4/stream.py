"""Ordered replay producer using a named-channel protocol. Mock default; live opt-in only."""
import argparse
import json
import sqlite3
from pathlib import Path
from warehouse.v3.pipeline import canon,sha,check

def rows(envelope):
    b=check(envelope)
    stream_id=sha(envelope["sha256"]+":"+b["run_id"])
    payloads=[("DELIVERY",e) for e in b["evidence"]]
    # Final manifest supplies full versioned bundle for downstream validation.
    payloads.append(("MANIFEST",envelope))
    result=[]
    for n,(kind,payload) in enumerate(payloads,1):
        body=canon(payload)
        result.append({"STREAM_ID":stream_id,"SOURCE_OFFSET":n,"RUN_ID":b["run_id"],
                       "KIND":kind,"PAYLOAD_TEXT":body,"PAYLOAD_SHA256":sha(body)})
    return stream_id,result

def produce(channel, data, batch=16):
    """Resume from remote commit. Offset is SOURCE_OFFSET, not provider sequence.
    A committed offset does not itself prove every row loaded under ON_ERROR=CONTINUE.
    """
    if batch < 1 or not data:
        raise ValueError("positive batch and non-empty data required")
    stream_id=data[0]["STREAM_ID"]
    if any(r["STREAM_ID"]!=stream_id or r["SOURCE_OFFSET"]!=i for i,r in enumerate(data,1)):
        raise ValueError("source changed or offsets not contiguous")
    token=channel.get_latest_committed_offset_token()
    start=0 if token is None else int(token)
    if start<0 or start>len(data):
        raise ValueError("unexpected channel commit; stop instead of reset")
    for i in range(start,len(data),batch):
        part=data[i:i+batch]
        for row in part:
            channel.append_row(row,str(row["SOURCE_OFFSET"]))
        end=part[-1]["SOURCE_OFFSET"]
        channel.wait_for_commit(lambda tok:tok is not None and int(tok)>=end,timeout_seconds=60)
        if int(channel.get_latest_committed_offset_token())!=end:
            raise ValueError("unexpected commit; another writer may own this channel")
    return {"initial_offset":start,"committed_offset":len(data),"appended":len(data)-start}

class MockChannel:
    """Persistent SQLite stand-in for a single server channel; can inject post-commit crash."""
    def __init__(self,path,stream_id,fail_after=None,drop_offset=None):
        self.stream_id=stream_id
        self.db=sqlite3.connect(path)
        self.db.executescript("CREATE TABLE IF NOT EXISTS commits(stream TEXT PRIMARY KEY, offset INT NOT NULL); CREATE TABLE IF NOT EXISTS rows(stream TEXT,offset INT,payload TEXT,PRIMARY KEY(stream,offset));")
        self.pending=[]
        self.fail_after=fail_after
        self.drop_offset=drop_offset
    def get_latest_committed_offset_token(self):
        row=self.db.execute("SELECT offset FROM commits WHERE stream=?",(self.stream_id,)).fetchone()
        return str(row[0]) if row else None
    def append_row(self,row,token):
        n=int(token)
        if row["STREAM_ID"]!=self.stream_id or n!=row["SOURCE_OFFSET"]:
            raise ValueError("incorrect stream")
        self.pending.append((n,row))
    def wait_for_commit(self,checker,timeout_seconds=60):
        with self.db:
            start=int(self.get_latest_committed_offset_token() or 0)
            for n,row in self.pending:
                if n!=start+1: raise ValueError("out-of-order or duplicate append")
                if n!=self.drop_offset: self.db.execute("INSERT INTO rows VALUES(?,?,?)",(self.stream_id,n,canon(row)))
                start=n
            self.db.execute("INSERT INTO commits VALUES(?,?) ON CONFLICT(stream) DO UPDATE SET offset=excluded.offset",(self.stream_id,start))
        self.pending.clear()
        if self.fail_after is not None and start>=self.fail_after:
            raise TimeoutError("simulated interrupted acknowledgement after server commit")
        if not checker(str(start)): raise TimeoutError("not committed")
    def reconcile(self,expected):
        actual=[json.loads(r[0]) for r in self.db.execute("SELECT payload FROM rows WHERE stream=? ORDER BY offset",(self.stream_id,))]
        return actual==expected
    def close(self): self.db.close()

def live(channel_name, data, database,schema,profile):
    from snowflake.ingest.streaming import StreamingIngestClient
    client=StreamingIngestClient.from_table(client_name="markettrace-v4",db_name=database,schema_name=schema,
                    table_name="MT4_STREAM_ROWS",profile_json=profile)
    try:
        # No supplied reset token; the stable remote channel determines recovery.
        channel,_=client.open_channel(channel_name)
        try:
            return produce(channel,data)
        finally:
            channel.close(drop=False,wait_for_flush=False)
    finally:
        client.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("bundle",type=Path); p.add_argument("--mock-db",type=Path)
    p.add_argument("--live",action="store_true"); p.add_argument("--database");p.add_argument("--schema");p.add_argument("--profile")
    a=p.parse_args()
    env=json.loads(a.bundle.read_text())
    sid,data=rows(env)
    if a.live:
        if not all((a.database,a.schema,a.profile)) or a.mock_db:p.error("live requires explicit database, schema and profile, without mock DB")
        print(json.dumps(live("MT4_"+sid,data,a.database,a.schema,a.profile),indent=2))
        print("Offsets acknowledged; verify actual rows using reconciliation SQL before accepting.")
    else:
        if not a.mock_db:p.error("--mock-db required unless --live")
        ch=MockChannel(a.mock_db,sid)
        try:
            result=produce(ch,data)
            result["reconciled"]=ch.reconcile(data)
            print(json.dumps(result,indent=2))
            if not result["reconciled"]: raise RuntimeError("source rows missing or inconsistent")
        finally:ch.close()
if __name__=="__main__":main()
