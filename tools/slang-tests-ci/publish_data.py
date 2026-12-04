"""Copy only the public coverage artifacts into the Jekyll site."""
import argparse
import json
from pathlib import Path
import shutil

PUBLIC_FILES = (
    "dashboard.json", "summary.json", "coverage.csv", "jobs.csv", "files.csv",
    "cases.csv", "uncovered-files.csv", "history.csv", "REPORT.md",
)


def validate(data):
    summary = data["summary"]
    assert len(data["jobs"]) == summary["jobs"], "Job count mismatch"
    assert len(data["cases"]) == summary["observed_unique_cases"], "Case count mismatch"
    assert sum(row["eligible"] for row in data["files"]) == summary["active_files"], "Inventory mismatch"
    for row in summary["matrix"]:
        assert 0 <= row["executed_cases"] <= row["observed_case_universe"]
        assert 0 <= row["active_files_executed"] <= row["active_files_total"]
    for job in data["jobs"]:
        assert job["observed_cases"] == job["executed_cases"] + job["ignored_cases"]
        assert sum(row["observed"] for row in job["backend_counts"].values()) == job["observed_cases"]
    for case in data["cases"]:
        for index, state in case["jobs"]:
            assert 0 <= index < len(data["jobs"])
            assert state in {"passed", "ignored", "FAILED", "failed(expected)"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    validate(json.loads((args.source / "dashboard.json").read_text(encoding="utf-8")))
    args.destination.mkdir(parents=True, exist_ok=True)
    for name in PUBLIC_FILES:
        shutil.copyfile(args.source / name, args.destination / name)
    print(f"Validated and copied {len(PUBLIC_FILES)} public files; job logs and raw per-job results stay local.")


if __name__ == "__main__":
    main()
