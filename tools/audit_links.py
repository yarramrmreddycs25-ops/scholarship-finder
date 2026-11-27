"""Official destination report. --apply returns stale/broken proof to review; never approves."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scholarship_finder.link_check import audit_links

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,default=ROOT/'scholarships.sqlite3')
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--check-live',action='store_true',help='Recheck already verified links only where source permission permits; no automatic approval')
    args=parser.parse_args()
    print(json.dumps(audit_links(args.db,apply=args.apply,check_live=args.check_live),indent=2))
