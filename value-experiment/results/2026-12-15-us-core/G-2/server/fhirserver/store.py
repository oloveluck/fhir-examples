"""Resource storage.

Every version of every resource is kept in an in-memory sqlite database
(used for vread and history).  The current version of each resource is also
kept parsed in a dict for fast searching.
"""
import sqlite3
import threading

from . import util


class Entry(object):
    """The current state of one resource (possibly deleted)."""
    __slots__ = ('type', 'id', 'vid', 'ts', 'deleted', 'res', 'text', 'idx', 'seq')

    def __init__(self, type_, id_, vid, ts, deleted, res, text, seq):
        self.type = type_
        self.id = id_
        self.vid = vid
        self.ts = ts
        self.deleted = deleted
        self.res = res
        self.text = text
        self.idx = {}
        self.seq = seq


def adhoc_entry(res):
    """An Entry wrapper for a resource that is not (yet) stored."""
    return Entry(res.get('resourceType'), res.get('id'), 0, '', False, res, None, 0)


class Store(object):
    def __init__(self):
        self.db = sqlite3.connect(':memory:', check_same_thread=False, isolation_level=None)
        self.db.execute('''CREATE TABLE history (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL, id TEXT NOT NULL, vid INTEGER NOT NULL,
            ts TEXT NOT NULL, method TEXT NOT NULL, deleted INTEGER NOT NULL,
            json TEXT)''')
        self.db.execute('CREATE INDEX history_res ON history(type, id, vid)')
        self.current = {}          # type -> {id: Entry}
        self.lock = threading.RLock()
        self._journal = None
        self._seq = 0

    # ------------------------------------------------------------ reads

    def get(self, rtype, rid):
        return self.current.get(rtype, {}).get(rid)

    def live(self, rtype, rid):
        e = self.get(rtype, rid)
        if e is None or e.deleted:
            return None
        return e

    def all_live(self, rtype):
        return [e for e in self.current.get(rtype, {}).values() if not e.deleted]

    def types(self):
        return list(self.current.keys())

    def vread(self, rtype, rid, vid):
        row = self.db.execute(
            'SELECT vid, ts, deleted, json FROM history WHERE type=? AND id=? AND vid=?',
            (rtype, rid, vid)).fetchone()
        return row

    def history(self, rtype=None, rid=None, since=None, at=None):
        sql = 'SELECT type, id, vid, ts, method, deleted, json FROM history'
        cond, args = [], []
        if rtype:
            cond.append('type=?')
            args.append(rtype)
        if rid:
            cond.append('id=?')
            args.append(rid)
        if cond:
            sql += ' WHERE ' + ' AND '.join(cond)
        sql += ' ORDER BY seq DESC'
        rows = self.db.execute(sql, args).fetchall()
        if since is not None:
            rows = [r for r in rows if util.date_range(r[3])[0] >= since]
        if at is not None:
            rows = [r for r in rows if util.date_range(r[3])[0] < at]
            seen, keep = set(), []
            for r in rows:
                if (r[0], r[1]) not in seen:
                    seen.add((r[0], r[1]))
                    keep.append(r)
            rows = keep
        return rows

    # ------------------------------------------------------------ writes

    def write(self, rtype, rid, res, method):
        """Store a new version of a resource. `res` is modified in place
        (id and meta.versionId/lastUpdated are set)."""
        prev = self.get(rtype, rid)
        vid = (prev.vid + 1) if prev else 1
        ts = util.now_instant()
        res['resourceType'] = rtype
        # keep resourceType and id first in the serialized form
        body = {k: v for k, v in res.items() if k not in ('resourceType', 'id', 'meta')}
        meta = dict(res.get('meta') or {})
        meta.pop('versionId', None)
        meta.pop('lastUpdated', None)
        newmeta = {'versionId': str(vid), 'lastUpdated': ts}
        newmeta.update(meta)
        res.clear()
        res['resourceType'] = rtype
        res['id'] = rid
        res['meta'] = newmeta
        res.update(body)
        text = util.dumps(res)
        self.db.execute(
            'INSERT INTO history(type, id, vid, ts, method, deleted, json) VALUES (?,?,?,?,?,0,?)',
            (rtype, rid, vid, ts, method, text))
        if prev is None:
            self._seq += 1
            seq = self._seq
        else:
            seq = prev.seq
        e = Entry(rtype, rid, vid, ts, False, res, text, seq)
        self._remember(rtype, rid, prev)
        self.current.setdefault(rtype, {})[rid] = e
        return e

    def delete(self, rtype, rid):
        prev = self.get(rtype, rid)
        if prev is None or prev.deleted:
            return None
        vid = prev.vid + 1
        ts = util.now_instant()
        self.db.execute(
            'INSERT INTO history(type, id, vid, ts, method, deleted, json) VALUES (?,?,?,?,?,1,NULL)',
            (rtype, rid, vid, ts, 'DELETE'))
        e = Entry(rtype, rid, vid, ts, True, None, None, prev.seq)
        self._remember(rtype, rid, prev)
        self.current[rtype][rid] = e
        return e

    # ------------------------------------------------------------ transactions

    def _remember(self, rtype, rid, prev):
        if self._journal is not None:
            self._journal.append((rtype, rid, prev))

    def begin(self):
        self._journal = []
        self._seq_at_begin = self._seq
        self.db.execute('SAVEPOINT tx')

    def commit(self):
        self.db.execute('RELEASE tx')
        self._journal = None

    def rollback(self):
        self.db.execute('ROLLBACK TO tx')
        self.db.execute('RELEASE tx')
        for rtype, rid, prev in reversed(self._journal):
            if prev is None:
                self.current.get(rtype, {}).pop(rid, None)
            else:
                self.current[rtype][rid] = prev
        self._seq = self._seq_at_begin
        self._journal = None
