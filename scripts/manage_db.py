"""Administrative SQLite snapshot export/restore; no MCP access, no merge."""
import argparse
from pathlib import Path
import os
import sqlite3
import tempfile
from contextlib import closing

def snapshot(source, destination):
    source = Path(source).resolve(strict=True)
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Destination exists; refusing to overwrite")
    if any(Path(str(destination)+suffix).exists() for suffix in ("-wal","-shm","-journal")):
        raise FileExistsError("Destination has SQLite sidecars; use a fresh path")
    fd, temporary = tempfile.mkstemp(prefix=".kb-snapshot-",dir=destination.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=10)) as src:
            with closing(sqlite3.connect(temporary)) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:
                    raise ValueError("Snapshot failed SQLite integrity check")
        with open(temporary,"rb") as f:
            os.fsync(f.fileno())
        # Atomic no-clobber publication on the same filesystem.
        os.link(temporary,destination)
        dir_fd=os.open(destination.parent,os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        os.unlink(temporary)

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
