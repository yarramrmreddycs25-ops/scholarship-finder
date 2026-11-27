"""Rehearse 0009 on an online backup. Optional explicit backed-up production upgrade."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.backup import backup_database
from tools.db import migrate


def snapshot(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        tables=[x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name") if x[0] not in ('alembic_version','background_jobs')]
        return {t:sorted(db.execute('SELECT * FROM "'+t.replace('"','""')+'"').fetchall(),key=repr) for t in tables}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,default=ROOT/'scholarships.sqlite3')
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args();path=args.db.resolve()
    backup=backup_database(path,ROOT/'private_backups/task14-migration')
    before=snapshot(path)
    with tempfile.TemporaryDirectory(prefix='scholarship-job-migration-') as directory:
        copy=Path(directory)/'copy.sqlite3'
        with closing(sqlite3.connect(backup)) as src,closing(sqlite3.connect(copy)) as dest:src.backup(dest)
        migrate(copy,'upgrade');assert snapshot(copy)==before
        migrate(copy,'downgrade','0008_documents');assert snapshot(copy)==before
        migrate(copy,'upgrade');assert snapshot(copy)==before
        with closing(sqlite3.connect(copy)) as db:
            assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
            assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
    if args.apply:
        migrate(path,'upgrade');assert snapshot(path)==before
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        report={'backup':str(backup),'rehearsal_upgrade_downgrade_upgrade':'passed','all_existing_table_values_preserved':snapshot(path)==before,
                'production_upgrade_applied':args.apply,'schema':db.execute('SELECT version_num FROM alembic_version').fetchone()[0],
                'integrity_check':db.execute('PRAGMA integrity_check').fetchall(),'foreign_key_issues':db.execute('PRAGMA foreign_key_check').fetchall(),
                'retained_table_counts':{key:len(value) for key,value in before.items()}}
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
