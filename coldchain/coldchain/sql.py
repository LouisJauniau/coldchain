"""Runs a SQL query on the project database and prints the result as a table.

    python -m coldchain.sql "SELECT * FROM v_room_now"
"""
import sys

from . import db


def show(query, params=None, limit=200):
    with db.connect(autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(query, params)
        if cur.description is None:
            print(cur.statusmessage)
            return []
        cols = [d.name for d in cur.description]
        rows = cur.fetchmany(limit)
    cells = [[("" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)) for v in r] for r in rows]
    widths = [max(len(c), *(len(r[i]) for r in cells)) if cells else len(c) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(w) for c, w in zip(cols, widths)))
    print("  ".join("-" * w for w in widths))
    for r in cells:
        print("  ".join(v.ljust(w) for v, w in zip(r, widths)))
    print(f"({len(rows)} rows)")
    return rows


if __name__ == "__main__":
    show(" ".join(sys.argv[1:]))
