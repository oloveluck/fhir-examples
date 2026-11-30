# Makes db, q, find and `con` (the last patient opened in this task) available in every python call,
# so a call that forgets `from fhirdb import ...` / `con = db(...)` still works.
import builtins as _b


def _lazy(name):
    def f(*a, **k):
        import fhirdb
        return getattr(fhirdb, name)(*a, **k)
    f.__name__ = name
    return f


class _LastCon:
    def __getattr__(self, n):
        import fhirdb
        return getattr(fhirdb._last(), n)


for _n in ("db", "q", "find"):
    if not hasattr(_b, _n):
        setattr(_b, _n, _lazy(_n))
if not hasattr(_b, "con"):
    _b.con = _LastCon()
