"""Offline read-only content-dataset statistics, actual report and activation status; no app import."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scholarship_finder.content_classifier.model import status
if __name__=='__main__':print(json.dumps(status(),indent=2))
