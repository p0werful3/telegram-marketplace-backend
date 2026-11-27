"""Explicit database initialization/upgrade; API startup never writes schema or data."""
import argparse
from pathlib import Path
from database import Base, engine
import models

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action', choices=['init-empty','upgrade'])
    parser.add_argument('--backup',type=Path)
    args=parser.parse_args()
    if args.action == 'init-empty':
        from sqlalchemy import inspect
        if inspect(engine).get_table_names():
            raise SystemExit('Database is not empty; initialization refused')
        Base.metadata.create_all(engine)
    else:
        if not args.backup or not args.backup.is_file() or args.backup.stat().st_size == 0:
            raise SystemExit('Provide a verified backup archive with --backup before upgrading')
        from migrations import run_safe_migrations
        Base.metadata.create_all(engine)
        run_safe_migrations()
    print('Database operation completed')
