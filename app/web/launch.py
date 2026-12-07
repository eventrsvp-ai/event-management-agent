"""Start the local workspace. Seed only a new database; never overwrite existing data."""
from contextlib import closing
from app.config import load_settings
from app import db, hosting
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
    host, port = hosting.bind_address()
    print(f'EventRSVP AI: http://{"127.0.0.1" if host == "0.0.0.0" else host}:{port}/')
    uvicorn.run('app.web.server:app', host=host, port=port, proxy_headers=True,
                forwarded_allow_ips='*' if host == '0.0.0.0' else '127.0.0.1')

if __name__ == '__main__': main()
