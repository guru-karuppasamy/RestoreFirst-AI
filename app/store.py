"""SQLite inventory, latest inspections, and exercise completion ledger."""
import sqlite3,json,os
from datetime import datetime,timezone
from pathlib import Path
from contextlib import contextmanager
from uuid import uuid4
from .catalog import ASSETS,DEMO
from .engine import NetworkModel,AVAILABLE
DEFAULT_DB=Path(__file__).resolve().parents[1]/"data"/"restorefirst_v4.db"
MAX_ASSETS=20
class Conflict(ValueError):pass
@contextmanager
def db():
    path=Path(os.environ.get("RESTOREFIRST_DB",str(DEFAULT_DB)));path.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path,timeout=15);c.row_factory=sqlite3.Row
    try:yield c;c.commit()
    except:c.rollback();raise
    finally:c.close()
def stamp():return datetime.now(timezone.utc).isoformat(timespec="microseconds")
def empty(a):return dict(asset_id=a["id"],condition="unknown",observed="unknown",outage_cause="unknown",backup_hours=0,notes="",cost=a["cost"],hours=a["hours"],crews=a["crews"],updated=None)
def _insert_asset(c,a):
    c.execute("INSERT INTO assets VALUES(?,?)",(a["id"],json.dumps(a)))
    c.execute("INSERT INTO reports VALUES(?,?)",(a["id"],json.dumps(empty(a))))
def initialize():
    with db() as c:
        c.executescript("""CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT,asset_id TEXT,payload TEXT,recorded TEXT);
        CREATE TABLE IF NOT EXISTS completions(id INTEGER PRIMARY KEY AUTOINCREMENT,asset_id TEXT,name TEXT,cost INTEGER,recorded TEXT);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value INTEGER);""")
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM meta WHERE key='revision'").fetchone():
            c.execute("INSERT INTO meta VALUES('revision',0)")
            for a in ASSETS:_insert_asset(c,a)
def _bump(c):c.execute("UPDATE meta SET value=value+1 WHERE key='revision'")
def _revision(c):return c.execute("SELECT value FROM meta WHERE key='revision'").fetchone()[0]
def _assets(c):return [json.loads(x["payload"]) for x in c.execute("SELECT payload FROM assets ORDER BY rowid")]
def _reports(c):return {x["id"]:json.loads(x["payload"]) for x in c.execute("SELECT * FROM reports")}
def _completions(c):return [dict(x) for x in c.execute("SELECT * FROM completions ORDER BY id DESC")]
def _save_report(c,r):
    r=dict(r,updated=stamp())
    c.execute("UPDATE reports SET payload=? WHERE id=?",(json.dumps(r),r["asset_id"]))
    c.execute("INSERT INTO history(asset_id,payload,recorded) VALUES(?,?,?)",(r["asset_id"],json.dumps(r),r["updated"]))
    return r
def get_state():
    initialize()
    with db() as c:
        c.execute("BEGIN")
        return dict(assets=_assets(c),reports=_reports(c),revision=_revision(c),completions=_completions(c),
                    history=[dict(asset_id=x["asset_id"],recorded=x["recorded"],report=json.loads(x["payload"])) for x in c.execute("SELECT * FROM history ORDER BY id DESC LIMIT 50")])
def load_reports():return get_state()["reports"]
def register(data):
    initialize()
    with db() as c:
        c.execute("BEGIN IMMEDIATE");assets=_assets(c);ids={a["id"] for a in assets}
        if len(assets)>=MAX_ASSETS:raise ValueError("Exercise supports up to 20 assets.")
        if any(p not in ids for p in data["deps"]+data["access"]):raise ValueError("Select existing provider and access assets.")
        if len(set(data["deps"]))!=len(data["deps"]) or len(set(data["access"]))!=len(data["access"]):raise ValueError("Duplicate dependency")
        a=dict(data,id="A-"+uuid4().hex[:10].upper(),icon="asset")
        NetworkModel(assets+[a]);_insert_asset(c,a);_bump(c);return a
def replace_report(report):
    initialize()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if report["asset_id"] not in _reports(c):raise KeyError("Unknown asset")
        a=next(a for a in _assets(c) if a["id"]==report["asset_id"])
        if report.get("outage_cause")=="dependency" and not a["deps"]:raise ValueError("This asset has no registered service dependency.")
        r=_save_report(c,report);_bump(c);return r
def complete(asset_id,revision,budget):
    initialize()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if revision!=_revision(c):raise Conflict("Reports or inventory changed. Refresh and generate a fresh plan.")
        assets=_assets(c);reports=_reports(c);m=NetworkModel(assets)
        if asset_id not in reports:raise KeyError("Unknown asset")
        r=reports[asset_id]
        if r["condition"] not in ("damaged","blocked"):raise Conflict("Only confirmed damaged or blocked assets can be marked repaired.")
        ss=m.snapshot(m.prepare(reports),{},0)["statuses"]
        if any(ss[p]["status"] not in AVAILABLE for p in m.by_id[asset_id]["access"]):raise Conflict("Repair access is still unavailable. Complete prerequisite tasks first.")
        spent=sum(x["cost"] for x in _completions(c))
        if spent+r["cost"]>budget:raise Conflict("Completion would exceed the exercise budget.")
        # Completion confirms physical repair, not independent downstream availability.
        old=r["condition"];r.update(condition="intact",observed="online",outage_cause="unknown",backup_hours=0,
            notes=("Exercise completion: obstruction cleared." if old=="blocked" else "Exercise completion: physical repair confirmed.") )
        _save_report(c,r)
        c.execute("INSERT INTO completions(asset_id,name,cost,recorded) VALUES(?,?,?,?)",(asset_id,m.by_id[asset_id]["name"],r["cost"],stamp()))
        _bump(c)
def reset(demo=False):
    initialize()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        for tab in ("history","reports","completions","assets"):c.execute("DELETE FROM "+tab)
        if demo:
            for a in ASSETS:
                _insert_asset(c,a);r=empty(a);condition,observed,backup,notes=DEMO[a["id"]]
                r.update(condition=condition,observed=observed,backup_hours=backup,notes=notes,outage_cause="dependency" if condition=="intact" and observed=="offline" else "unknown")
                _save_report(c,r)
        _bump(c)
