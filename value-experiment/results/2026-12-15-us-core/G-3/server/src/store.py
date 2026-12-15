import copy
import json
import sqlite3
import threading

from util import FHIRError, new_id, now_instant, collect_refs


class Store:
    """All versions live in sqlite; current (non-deleted) versions are also indexed in memory.

    Writes made while a request is in progress can be undone with mark()/rollback_to(),
    which is how transaction Bundles are made atomic.
    """

    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.db.execute(
            "CREATE TABLE versions (seq INTEGER PRIMARY KEY AUTOINCREMENT, rtype TEXT NOT NULL, "
            "rid TEXT NOT NULL, vid INTEGER NOT NULL, ts TEXT NOT NULL, method TEXT NOT NULL, body TEXT)")
        self.db.execute("CREATE UNIQUE INDEX versions_key ON versions (rtype, rid, vid)")
        self.db.execute("CREATE INDEX versions_type ON versions (rtype, seq)")
        self.lock = threading.RLock()
        self.current = {}   # rtype -> {rid: resource}
        self.latest = {}    # (rtype, rid) -> (vid, deleted)
        self.undo = []
        self.refindex = {}  # rtype -> {normalised reference: set(ids)}
        self.order = {}     # (rtype, rid) -> insertion counter (search result order)
        self.counter = 0

    # ------------------------------------------------------------ reference index
    def _index(self, rtype, res, add):
        if res is None:
            return
        idx = self.refindex.setdefault(rtype, {})
        for r in collect_refs(res, set()):
            if add:
                idx.setdefault(r, set()).add(res["id"])
            else:
                s = idx.get(r)
                if s is not None:
                    s.discard(res["id"])
                    if not s:
                        del idx[r]

    def ids_referencing(self, rtype, ref):
        return self.refindex.get(rtype, {}).get(ref, set())

    # ------------------------------------------------------------ undo support
    def mark(self):
        row = self.db.execute("SELECT COALESCE(MAX(seq), 0) FROM versions").fetchone()
        return (row[0], len(self.undo))

    def rollback_to(self, mark):
        seq, n = mark
        self.db.execute("DELETE FROM versions WHERE seq > ?", (seq,))
        while len(self.undo) > n:
            rtype, rid, prev_res, prev_latest = self.undo.pop()
            bucket = self.current.setdefault(rtype, {})
            self._index(rtype, bucket.get(rid), False)
            self._index(rtype, prev_res, True)
            if prev_res is None:
                bucket.pop(rid, None)
            else:
                bucket[rid] = prev_res
            if prev_latest is None:
                self.latest.pop((rtype, rid), None)
            else:
                self.latest[(rtype, rid)] = prev_latest

    def clear_undo(self):
        self.undo = []

    # ------------------------------------------------------------ reads
    def get(self, rtype, rid):
        return self.current.get(rtype, {}).get(rid)

    def exists_any(self, rtype, rid):
        return (rtype, rid) in self.latest

    def latest_info(self, rtype, rid):
        return self.latest.get((rtype, rid))

    def all_of(self, rtype):
        return list(self.current.get(rtype, {}).values())

    def types(self):
        return [t for t, d in self.current.items() if d]

    def vread(self, rtype, rid, vid):
        row = self.db.execute(
            "SELECT method, body FROM versions WHERE rtype=? AND rid=? AND vid=?",
            (rtype, rid, vid)).fetchone()
        if row is None:
            return None, None
        return row[0], (json.loads(row[1]) if row[1] else None)

    def history(self, rtype=None, rid=None, since=None, at=None):
        q = "SELECT rtype, rid, vid, ts, method, body FROM versions"
        cond, args = [], []
        if rtype:
            cond.append("rtype=?")
            args.append(rtype)
        if rid:
            cond.append("rid=?")
            args.append(rid)
        if cond:
            q += " WHERE " + " AND ".join(cond)
        q += " ORDER BY seq DESC"
        rows = self.db.execute(q, args).fetchall()
        return rows

    # ------------------------------------------------------------ writes
    def _write(self, rtype, rid, resource, method):
        prev = self.latest.get((rtype, rid))
        vid = (prev[0] + 1) if prev else 1
        ts = now_instant()
        if resource is not None:
            resource = copy.deepcopy(resource)
            resource["resourceType"] = rtype
            resource["id"] = rid
            meta = dict(resource.get("meta") or {})
            meta["versionId"] = str(vid)
            meta["lastUpdated"] = ts
            # keep a conventional key order: resourceType, id, meta, ...
            rest = {k: v for k, v in resource.items() if k not in ("resourceType", "id", "meta")}
            resource = {"resourceType": rtype, "id": rid, "meta": meta}
            resource.update(rest)
        bucket = self.current.setdefault(rtype, {})
        self.undo.append((rtype, rid, bucket.get(rid), prev))
        if rid not in bucket and resource is not None:
            self.counter += 1
            self.order[(rtype, rid)] = self.counter
        self._index(rtype, bucket.get(rid), False)
        self._index(rtype, resource, True)
        self.db.execute(
            "INSERT INTO versions (rtype, rid, vid, ts, method, body) VALUES (?,?,?,?,?,?)",
            (rtype, rid, vid, ts, method,
             json.dumps(resource, separators=(",", ":")) if resource is not None else None))
        if resource is None:
            bucket.pop(rid, None)
            self.latest[(rtype, rid)] = (vid, True)
        else:
            bucket[rid] = resource
            self.latest[(rtype, rid)] = (vid, False)
        return resource, vid, ts

    def create(self, rtype, resource, rid=None):
        rid = rid or new_id()
        if (rtype, rid) in self.latest and not self.latest[(rtype, rid)][1]:
            raise FHIRError(409, "Resource %s/%s already exists" % (rtype, rid), "duplicate")
        res, vid, ts = self._write(rtype, rid, resource, "POST")
        return res

    def update(self, rtype, rid, resource):
        """Returns (resource, created_flag)."""
        info = self.latest.get((rtype, rid))
        created = info is None or info[1]
        res, vid, ts = self._write(rtype, rid, resource, "PUT")
        return res, created

    def delete(self, rtype, rid):
        info = self.latest.get((rtype, rid))
        if info is None or info[1]:
            return False
        self._write(rtype, rid, None, "DELETE")
        return True
