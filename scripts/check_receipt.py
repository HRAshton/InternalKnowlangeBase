"""Optional trusted host gate for an exported receipt JSON; never trusts agent prose."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gateway.policy import validate_receipt

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt", type=Path, help="Receipt JSON read back from persisted note by trusted host")
    parser.add_argument("--run-id", required=True)
    target=parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--ticket")
    target.add_argument("--target")
    args = parser.parse_args()
    try:
        validate_receipt(json.loads(args.receipt.read_text()), args.run_id, args.ticket or args.target, target_key="ticket" if args.ticket is not None else "target")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print("Receipt validation failed:", exc, file=sys.stderr)
        return 1
    print("Receipt shape and identity valid; host must independently verify referenced notes.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
