"""Read-only metadata for one delegated Antigravity conversation; never dump bodies."""
import argparse
import json
import sqlite3
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("conversation")
args = parser.parse_args()
root = Path.home() / ".gemini/antigravity-cli/conversations"
path = (root / (args.conversation + ".db")).resolve()
if path.parent != root.resolve():
    raise SystemExit("Conversation must be a single ID")
with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as connection:
    tables = []
    for (name,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        quoted = '"' + name.replace('"', '""') + '"'
        columns = [row[1:3] for row in connection.execute("PRAGMA table_info(" + quoted + ")")]
        count = connection.execute("SELECT COUNT(*) FROM " + quoted).fetchone()[0]
        tables.append({"table": name, "rows": count, "columns": columns})
print(json.dumps({"conversation": args.conversation, "bytes": path.stat().st_size, "tables": tables}, indent=2))
