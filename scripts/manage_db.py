"""Administrative SQLite snapshot export/restore; no MCP access, no merge."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gateway.backup import snapshot

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["backup","restore"])
    parser.add_argument("source")
    parser.add_argument("destination")
    args=parser.parse_args()
    snapshot(args.source,args.destination)
    print("Snapshot written to new path; existing databases were not replaced.")

if __name__=="__main__":
    main()
