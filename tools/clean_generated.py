"""Conservative dry-run/apply cleanup: known caches and OS metadata, never private data."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PROTECTED={'.git','.venv','private_backups','private_data','instance','dist','uploads'}


def proposed(root=ROOT):
    result=[]
    for directory,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=[name for name in dirs if name not in PROTECTED and not name.endswith('-jobs') and not (Path(directory)/name).is_symlink()]
        for name in files:
            path=Path(directory)/name
            if path.is_symlink():continue
            relative=path.relative_to(root)
            known=name=='.DS_Store' or any(part in ('.pytest_cache','.ruff_cache') for part in relative.parts) or ('__pycache__' in relative.parts and path.suffix in ('.pyc','.pyo'))
            if known:result.append({'path':relative.as_posix(),'bytes':path.stat().st_size})
    return sorted(result,key=lambda row:row['path'])


def cleanup(root=ROOT,*,apply=False):
    plan=proposed(root)
    if apply:
        for row in plan:(root/row['path']).unlink()
        for directory,dirs,files in os.walk(root,topdown=False,followlinks=False):
            path=Path(directory)
            if not any(part in PROTECTED or part.endswith('-jobs') for part in path.relative_to(root).parts) and path.name in ('__pycache__','.pytest_cache','.ruff_cache') and not path.is_symlink():
                # Only remove empty cache directories; preserve unexpected content.
                for sub in sorted(path.rglob('*'),reverse=True):
                    if sub.is_dir() and not sub.is_symlink():
                        try:sub.rmdir()
                        except OSError:pass
                try:path.rmdir()
                except OSError:pass
    return {'time':datetime.now(timezone.utc).isoformat(),'applied':apply,'removed_files':len(plan) if apply else 0,'planned_files':len(plan),'bytes':sum(row['bytes'] for row in plan),'files':plan}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');parser.add_argument('--report',type=Path);args=parser.parse_args()
    report=cleanup(apply=args.apply)
    if args.report:
        history=json.loads(args.report.read_text()) if args.report.exists() else []
        history.append(report);args.report.write_text(json.dumps(history,indent=2))
    print(json.dumps({key:value for key,value in report.items() if key!='files'},indent=2))
