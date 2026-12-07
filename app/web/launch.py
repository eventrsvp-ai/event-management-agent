"""Start the local workspace. Seed only a new database; never overwrite existing data."""
from contextlib import closing
from app.config import load_settings
from app import db
from app.bootstrap import run
import uvicorn

def main():
    settings = load_settings()
    path = db.resolve_db_path(settings.database_path)
    if not path.exists():
        run(path, db.PROJECT_ROOT / 'data/demo/invitations_200.csv')
    else:
        with closing(db.connect(path)) as conn:
            version=conn.execute("PRAGMA user_version").fetchone()[0]
            if version in (1,2):
                import sqlite3
                from datetime import datetime
                backup=path.with_name(path.name+"."+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".backup")
                with closing(sqlite3.connect(backup)) as dest: conn.backup(dest)
                print(f"Schema migration backup: {backup}")
            db.init_db(conn)
    print('EventRSVP AI: http://127.0.0.1:8501/')
    uvicorn.run('app.web.server:app', host='127.0.0.1', port=8501)

if __name__ == '__main__': main()
