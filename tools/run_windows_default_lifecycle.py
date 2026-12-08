"""Run the fixed guardian trial inside the dedicated VM's authorized failure-audit interval."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.dev_windows_default_lifecycle_trial import run_lifecycle_trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-runner", action="store_true")
    result = run_lifecycle_trial(disposable_runner=parser.parse_args().disposable_runner)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 1 if result["criterion_status"] == "FAIL" else 0 if result["criterion_status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
