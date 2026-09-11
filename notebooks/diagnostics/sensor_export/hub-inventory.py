import json
import sqlite3
from pathlib import Path

for path in (
    Path("/srv/jupyterhub/jupyterhub.sqlite"),
    Path("/srv/jupyterhub/jupyterhub.sqlite3"),
):
    if path.exists():
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        print(
            json.dumps(
                {
                    "database": str(path),
                    "users": db.execute("select name,admin from users").fetchall(),
                    "spawners": db.execute(
                        "select user_id,name,server_id from spawners"
                    ).fetchall(),
                }
            )
        )
        break
else:
    print("No expected SQLite path found")
