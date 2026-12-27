"""SQLite repository. All investigation tools use point-in-time, read-only queries."""
import json
import sqlite3
from contextlib import contextmanager

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS accounts (
 id TEXT PRIMARY KEY, home_city TEXT NOT NULL, usual_amount REAL NOT NULL CHECK(usual_amount>0),
 usual_device TEXT NOT NULL, segment TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transactions (
 id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id),
 recipient_id TEXT NOT NULL, timestamp INTEGER NOT NULL,
 amount REAL NOT NULL CHECK(amount>0), city TEXT NOT NULL, device TEXT NOT NULL, channel TEXT NOT NULL,
 synthetic_label INTEGER CHECK(synthetic_label IN (0,1))
);
CREATE INDEX IF NOT EXISTS idx_tx_account_time ON transactions(account_id,timestamp,id);
CREATE INDEX IF NOT EXISTS idx_tx_recipient_time ON transactions(recipient_id,timestamp,id);
CREATE INDEX IF NOT EXISTS idx_tx_time ON transactions(timestamp,id);
CREATE TABLE IF NOT EXISTS investigations (
 id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL REFERENCES transactions(id),
 created_at TEXT NOT NULL, result_json TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'pending',
 review_note TEXT, reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_inv_tx ON investigations(transaction_id,created_at);
CREATE TABLE IF NOT EXISTS investigation_feedback (
 investigation_id TEXT PRIMARY KEY REFERENCES investigations(id),
 category TEXT NOT NULL CHECK(category IN ('helpful','needs_more_evidence','incorrect_signal')),
 requested_tool TEXT CHECK(requested_tool IN ('velocity','device_geo','recipient_network','network_patterns')),
 note TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 investigation_id TEXT UNIQUE NOT NULL REFERENCES investigations(id),
 transaction_id TEXT NOT NULL REFERENCES transactions(id),
 severity TEXT NOT NULL CHECK(severity IN ('high','inconclusive')),
 created_at TEXT NOT NULL, read_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_notifications_unread ON notifications(read_at,id);

"""
PUBLIC_COLUMNS="id,account_id,recipient_id,timestamp,amount,city,device,channel"

class Repository:
    def __init__(self,path): self.path=path
    @contextmanager
    def connect(self):
        conn=sqlite3.connect(self.path,timeout=15)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally: conn.close()
    def init(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
    def one(self,sql,args=()):
        with self.connect() as c:
            r=c.execute(sql,args).fetchone()
            return dict(r) if r else None
    def all(self,sql,args=()):
        with self.connect() as c: return [dict(r) for r in c.execute(sql,args).fetchall()]
    def transaction(self,txid):
        return self.one(f"SELECT {PUBLIC_COLUMNS} FROM transactions WHERE id=?",(txid,))
    def account(self,aid):
        return self.one("SELECT * FROM accounts WHERE id=?",(aid,))
    def list_transactions(self,limit,offset,query=""):
        if query:
            return self.all(f"""SELECT {PUBLIC_COLUMNS} FROM transactions WHERE
                instr(lower(id),lower(?))>0 OR instr(lower(account_id),lower(?))>0 OR
                instr(lower(recipient_id),lower(?))>0 OR instr(lower(city),lower(?))>0 OR
                instr(lower(channel),lower(?))>0 ORDER BY timestamp DESC,id DESC LIMIT ? OFFSET ?""",
                (query,query,query,query,query,limit,offset))
        return self.all(f"SELECT {PUBLIC_COLUMNS} FROM transactions ORDER BY timestamp DESC,id DESC LIMIT ? OFFSET ?",(limit,offset))
    def account_history(self,t,seconds):
        return self.all(f"SELECT {PUBLIC_COLUMNS} FROM transactions WHERE account_id=? AND timestamp>=? AND (timestamp<? OR (timestamp=? AND id<?)) ORDER BY timestamp,id",
                        (t["account_id"],t["timestamp"]-seconds,t["timestamp"],t["timestamp"],t["id"]))
    def recipient_history(self,t,seconds):
        return self.all(f"SELECT {PUBLIC_COLUMNS} FROM transactions WHERE recipient_id=? AND timestamp>=? AND (timestamp<? OR (timestamp=? AND id<?)) ORDER BY timestamp,id",
                        (t["recipient_id"],t["timestamp"]-seconds,t["timestamp"],t["timestamp"],t["id"]))
    def insert_transaction(self,t):
        with self.connect() as c:
            c.execute("INSERT INTO transactions(id,account_id,recipient_id,timestamp,amount,city,device,channel) VALUES (:id,:account_id,:recipient_id,:timestamp,:amount,:city,:device,:channel)",t)
    def save_investigation(self,result):
        with self.connect() as c:
            c.execute("INSERT INTO investigations(id,transaction_id,created_at,result_json) VALUES (?,?,?,?)",
                (result["id"],result["transaction_id"],result["created_at"],json.dumps(result,allow_nan=False)))
            if result["risk_level"] in ("high","inconclusive"):
                c.execute("INSERT INTO notifications(investigation_id,transaction_id,severity,created_at) VALUES (?,?,?,?)",
                          (result["id"],result["transaction_id"],result["risk_level"],result["created_at"]))
    def investigation(self,iid):
        r=self.one("SELECT * FROM investigations WHERE id=?",(iid,))
        if not r:return None
        result=json.loads(r["result_json"])
        result["review"]={k:r[k] for k in ("review_status","review_note","reviewed_at")}
        feedback=self.feedback(iid)
        if "feedback" in result or feedback:result["feedback"]=feedback
        return result
    def list_investigations(self,limit,offset):
        rows=self.all("""SELECT i.id,i.transaction_id,i.created_at,i.review_status,i.result_json,t.amount,t.account_id,t.recipient_id
            FROM investigations i JOIN transactions t ON t.id=i.transaction_id ORDER BY i.created_at DESC,i.id DESC LIMIT ? OFFSET ?""",(limit,offset))
        for row in rows:
            result=json.loads(row.pop("result_json"))
            row.update(risk_level=result["risk_level"],status=result["status"],recommendation=result["recommendation"],risk_points=result["risk_points"],verified=result["verified"],human_review_required=result["human_review_required"])
        return rows
    def dashboard(self):
        # Only persisted investigation outcomes; no inferred population-level fraud labels.
        rows=self.all("SELECT result_json,review_status FROM investigations")
        risks={k:0 for k in ("low","medium","high","inconclusive")}
        pending=0
        for row in rows:
            result=json.loads(row["result_json"]);risk=result.get("risk_level","inconclusive")
            if risk in risks:risks[risk]+=1
            if result.get("human_review_required") and row["review_status"]=="pending":pending+=1
        trend=self.all("""SELECT strftime('%Y-%m-%d',timestamp,'unixepoch') AS date,
            COUNT(*) AS count, ROUND(SUM(amount),2) AS amount FROM transactions
            GROUP BY date ORDER BY date DESC LIMIT 14""")
        return {"accounts":self.one("SELECT COUNT(*) AS count FROM accounts")["count"],
                "transactions":self.one("SELECT COUNT(*) AS count FROM transactions")["count"],
                "investigations":len(rows),"risk_counts":risks,"awaiting_review":pending,
                "trend":list(reversed(trend)),"recent":self.list_investigations(8,0)}
    def review(self,iid,status,note,now):
        with self.connect() as c:
            cur=c.execute("UPDATE investigations SET review_status=?,review_note=?,reviewed_at=? WHERE id=? AND review_status='pending'",(status,note,now,iid))
            changed=cur.rowcount
        return changed

    def feedback(self,iid):
        return self.one("SELECT * FROM investigation_feedback WHERE investigation_id=?",(iid,))
    def save_feedback(self,iid,category,tool,note,now):
        with self.connect() as c:
            return c.execute("INSERT INTO investigation_feedback(investigation_id,category,requested_tool,note,created_at) VALUES (?,?,?,?,?) ON CONFLICT(investigation_id) DO NOTHING",(iid,category,tool,note,now)).rowcount
    def related_memory(self,t,now,limit=5):
        # Historical transaction ordering and review/feedback as of the run start.
        rows=self.all("""SELECT i.id,i.transaction_id,i.result_json,i.review_status,i.reviewed_at,
            f.category,f.requested_tool,f.created_at AS feedback_at,t.account_id,t.recipient_id,t.timestamp
            FROM investigations i JOIN transactions t ON t.id=i.transaction_id
            LEFT JOIN investigation_feedback f ON f.investigation_id=i.id AND f.created_at<=?
            WHERE (t.account_id=? OR t.recipient_id=?)
            AND (t.timestamp<? OR (t.timestamp=? AND t.id<=?)) AND i.created_at<=?
            AND ((i.reviewed_at IS NOT NULL AND i.reviewed_at<=?) OR (f.created_at IS NOT NULL AND f.created_at<=?))
            ORDER BY COALESCE(f.created_at,CASE WHEN i.reviewed_at<=? THEN i.reviewed_at END) DESC,i.id DESC LIMIT 40""",
            (now,t["account_id"],t["recipient_id"],t["timestamp"],t["timestamp"],t["id"],now,now,now,now))
        result=[];seen=set()
        for row in rows:
            if row["transaction_id"] in seen:continue
            seen.add(row["transaction_id"])
            r=json.loads(row["result_json"])
            feedback_valid=bool(row["feedback_at"] and row["feedback_at"]<=now)
            review_valid=bool(row["reviewed_at"] and row["reviewed_at"]<=now)
            result.append({"case_id":row["id"],"transaction_id":row["transaction_id"],
                "relationship":"same transaction" if row["transaction_id"]==t["id"] else "same sender" if row["account_id"]==t["account_id"] else "same recipient",
                "prior_risk":r["risk_level"],"review_status":row["review_status"] if review_valid else "pending",
                "feedback":row["category"] if feedback_valid else None,"requested_tool":row["requested_tool"] if feedback_valid else None,
                "feedback_at":row["feedback_at"] if feedback_valid else None})
            if len(result)>=limit:break
        return result
    def notifications(self,limit=50,unread_only=False):
        where="WHERE read_at IS NULL" if unread_only else ""
        with self.connect() as c:
            rows=[dict(r) for r in c.execute(f"SELECT * FROM notifications {where} ORDER BY id DESC LIMIT ?",(limit,))]
            unread=c.execute("SELECT COUNT(*) FROM notifications WHERE read_at IS NULL").fetchone()[0]
        return {"items":rows,"unread":unread}
    def mark_notification(self,nid,now):
        with self.connect() as c:
            row=c.execute("SELECT id FROM notifications WHERE id=?",(nid,)).fetchone()
            if not row:return False
            c.execute("UPDATE notifications SET read_at=COALESCE(read_at,?) WHERE id=?",(now,nid));return True
