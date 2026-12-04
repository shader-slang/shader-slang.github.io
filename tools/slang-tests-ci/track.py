"""Refresh Slang source inventory and measured GitHub Actions test coverage.

Requires Python 3.10+, git and an authenticated gh CLI. No Python dependencies.
Only reads repository contents; fetching missing commit objects leaves the worktree intact.
"""

import argparse
import concurrent.futures
import csv
import datetime as dt
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
from collections import Counter, defaultdict

RESULT = re.compile(r"(passed|ignored|failed\(expected\)|FAILED) test: '(tests/[^']+)'\s*(?:[0-9.eE+-]+(?:s|ms|us|ns))?\s*")
DIRECTIVE = re.compile(r"^\s*//[/]*\s*(DISABLE_)?(DIAGNOSTIC_TEST|TEST)(?=\s*[:(])", re.M)
IGNORE = re.compile(r"^\s*//[/]*\s*TEST_IGNORE_FILE\s*:", re.M)
ANSI = re.compile(r"\x1b\[[0-9;]*m")
EXECUTED = {"passed", "failed(expected)", "FAILED"}


def command(args, cwd=None):
    return subprocess.check_output(args, cwd=cwd)


def gh_json(args):
    return json.loads(command(["gh", *args]))


def write_csv(path, rows, fields=None):
    rows = list(rows)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def inventory(repo, revision):
    archive = command(["git", "archive", revision, "tests", "tools/slang-test/slang-test-main.cpp"], repo)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        runner = tar.extractfile("tools/slang-test/slang-test-main.cpp").read().decode("utf-8")
        block = re.search(r"allowedExtensions\[\]\s*=\s*\{(.*?)\}", runner, re.S)
        if not block:
            raise RuntimeError("Cannot determine runner file extensions; source format changed")
        extensions = tuple(re.findall(r'"([^\"]+)"', block[1]))
        rows = {}
        for member in tar.getmembers():
            if not member.isfile() or not member.name.startswith("tests/") or not member.name.endswith(extensions):
                continue
            data = tar.extractfile(member).read()
            encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            content = data.decode(encoding, errors="replace")
            directives = DIRECTIVE.findall(content)
            if not directives:
                continue
            ignored = bool(IGNORE.search(content))
            active = sum(not disabled for disabled, _ in directives)
            rows[member.name] = dict(path=member.name, active_directives=active,
                                     disabled_directives=len(directives)-active,
                                     ignore_file=ignored, eligible=bool(active and not ignored))
    return rows


def parse_results(text):
    """Use anchored result messages, and canonicalize .0 to the runner's execution key."""
    results = {}
    for line in text.splitlines():
        # gh run view prefixes each line with job, step and an ISO timestamp.
        line = ANSI.sub("", line)
        line = re.sub(r"^.*?\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z\s*", "", line)
        match = RESULT.fullmatch(line.strip())
        if not match:
            continue
        status, name = match.groups()
        name = name.replace("\\", "/")
        name = re.sub(r"\.0(?= \(|$)", "", name)
        # Any execution is coverage, including an expected failure. A later ignored
        # occurrence must not erase a preceding executed result (e.g. the T4 pass).
        if status != "ignored" or name not in results:
            results[name] = status
    return results


def split_name(name, files):
    label = re.search(r" \(([^)]+)\)$", name)
    backend = label[1] if label else "No render API"
    stem = name[:label.start()] if label else name
    stem = re.sub(r"\.\d+$", "", stem)
    if stem not in files:
        raise RuntimeError(f"Logged test has no matching source inventory entry: {name}")
    return stem, backend


def percent(n, d):
    return round(100*n/d, 2) if d else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Existing Slang git checkout")
    parser.add_argument("--repo", default="shader-slang/slang")
    parser.add_argument("--run", help="Default: latest successful ci.yml run")
    parser.add_argument("--out", type=Path, default=Path.cwd() / "output" / "slang-tests-ci")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.run:
        run_id = args.run
    else:
        runs = gh_json(["run", "list", "-R", args.repo, "--workflow", "ci.yml", "--status", "success", "--limit", "1", "--json", "databaseId"])
        if not runs:
            raise RuntimeError("No successful CI run found")
        run_id = str(runs[0]["databaseId"])
    cache = out / "evidence" / run_id
    cache.mkdir(parents=True, exist_ok=True)
    run = gh_json(["run", "view", run_id, "-R", args.repo, "--json", "jobs,headSha,url,createdAt,status,conclusion,event,headBranch"])
    if run["status"] != "completed":
        raise RuntimeError("Choose a completed run to avoid reporting partial coverage")
    (cache / "run.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    jobs = [j for j in run["jobs"] if j["name"].endswith(" / test-slang")]
    if not jobs:
        raise RuntimeError("No standard slang-test jobs found; CI naming may have changed")

    def download(job):
        path = cache / f"{job['databaseId']}.log"
        if not path.exists():
            data = command(["gh", "run", "view", run_id, "-R", args.repo, "--job", str(job["databaseId"]), "--log"])
            path.write_bytes(data)
        return job, path.read_text(encoding="utf-8-sig", errors="replace")

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        logs = list(pool.map(download, jobs))
    # PR run.headSha is the PR head, while Actions checks out a generated merge.
    # Use GITHUB_SHA from the actual job environment, not run.headSha.
    revisions = set()
    for job, log in logs:
        found = set(re.findall(r"\bGITHUB_SHA=([0-9a-f]{40})\b", log))
        if len(found) != 1:
            raise RuntimeError(f"Cannot establish unique checkout revision for {job['name']}")
        revisions.update(found)
    if len(revisions) != 1:
        raise RuntimeError(f"CI jobs checked out different revisions: {revisions}")
    revision = revisions.pop()
    exists = subprocess.run(["git", "cat-file", "-e", revision], cwd=args.source, capture_output=True)
    if exists.returncode:
        command(["git", "fetch", "--no-tags", f"https://github.com/{args.repo}.git", revision], args.source)
    files = inventory(args.source, revision)
    eligible = {p for p, row in files.items() if row["eligible"]}
    cases = defaultdict(dict)
    job_rows, observations = [], []
    for job, log in logs:
        name = job["name"].split(" / ")[0]
        dims = re.fullmatch(r"test-(linux|windows|macos)-(debug|release)-[^-]+-(x86_64|aarch64)(?:-(.+))?", name)
        if not dims:
            raise RuntimeError(f"Unrecognized job dimensions: {name}")
        os_name, config, arch, tier = dims.groups()
        results = parse_results(log)
        if not results:
            raise RuntimeError(f"No file test results found in {name}; cannot claim zero coverage")
        for key, status in results.items():
            path, backend = split_name(key, files)
            cases[key][name] = status
            observations.append(dict(test=key, path=path, backend=backend, os=os_name,
                                     config=config, arch=arch, tier=tier or "metal", status=status,
                                     job=name, job_url=job["url"]))
        counts = Counter(results.values())
        job_rows.append(dict(job=name, os=os_name, config=config, arch=arch, tier=tier or "metal",
                             conclusion=job["conclusion"], observed_cases=len(results),
                             executed_cases=sum(v for k,v in counts.items() if k in EXECUTED),
                             ignored_cases=counts["ignored"], job_url=job["url"]))

    # Names are identities supplied by the runner. Do not synthesize hypothetical
    # API variants or multiply directive counts by the number of backends.
    all_names = set(cases)
    backends = sorted({row["backend"] for row in observations})
    backend_names = {b: {r["test"] for r in observations if r["backend"] == b} for b in backends}
    matrices = []
    for os_name in ("linux", "windows", "macos", "ALL"):
        selected = [r for r in observations if os_name == "ALL" or r["os"] == os_name]
        for backend in ["ALL", *backends]:
            group = [r for r in selected if backend == "ALL" or r["backend"] == backend]
            executed = {r["test"] for r in group if r["status"] in EXECUTED}
            paths = {r["path"] for r in group if r["status"] in EXECUTED} & eligible
            denominator = all_names if backend == "ALL" else backend_names[backend]
            matrices.append(dict(os=os_name, backend=backend, executed_cases=len(executed),
                                 observed_case_universe=len(denominator),
                                 case_coverage_pct=percent(len(executed), len(denominator)),
                                 active_files_executed=len(paths), active_files_total=len(eligible),
                                 file_coverage_pct=percent(len(paths), len(eligible))))
    executed_files = {r["path"] for r in observations if r["status"] in EXECUTED}
    file_rows = []
    observations_by_file = defaultdict(list)
    for observation in observations:
        observations_by_file[observation["path"]].append(observation)
    for path, row in sorted(files.items()):
        obs = observations_by_file[path]
        file_rows.append(dict(**row, executed_anywhere=path in executed_files,
                              executed_os=";".join(sorted({r["os"] for r in obs if r["status"] in EXECUTED})),
                              executed_backends=";".join(sorted({r["backend"] for r in obs if r["status"] in EXECUTED})),
                              observed_cases=len({r["test"] for r in obs})))
    summary = dict(repo=args.repo, run_id=run_id, run_url=run["url"], run_created=run["createdAt"],
                   conclusion=run["conclusion"], tested_revision=revision, pr_head_revision=run["headSha"],
                   inventory_files=len(files), active_files=len(eligible),
                   active_directives=sum(r["active_directives"] for r in files.values() if not r["ignore_file"]),
                   disabled_directives=sum(r["disabled_directives"] for r in files.values()),
                   disabled_or_ignored_files=len(files)-len(eligible),
                   observed_unique_cases=len(all_names), jobs=len(jobs), matrix=matrices,
                   generated_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_csv(out / "coverage.csv", matrices)
    write_csv(out / "jobs.csv", job_rows)
    write_csv(out / "files.csv", file_rows)
    write_csv(out / "results.csv", sorted(observations, key=lambda r:(r["job"],r["test"])))
    gaps = [r for r in file_rows if r["eligible"] and not r["executed_anywhere"]]
    write_csv(out / "uncovered-files.csv", gaps, list(file_rows[0]))
    history_path = out / "history.csv"
    history = list(csv.DictReader(history_path.open(encoding="utf-8-sig", newline=""))) if history_path.exists() else []
    history = [r for r in history if r["run_id"] != run_id]
    total = next(r for r in matrices if r["os"] == "ALL" and r["backend"] == "ALL")
    history.append(dict(run_id=run_id, run_created=run["createdAt"], revision=revision,
                        active_files=len(eligible), executed_files=total["active_files_executed"],
                        file_coverage_pct=total["file_coverage_pct"],
                        observed_cases=len(all_names), executed_cases=total["executed_cases"],
                        case_coverage_pct=total["case_coverage_pct"]))
    write_csv(history_path, sorted(history, key=lambda r:r["run_created"]))
    dashboard_files = []
    for row in file_rows:
        observations_for_file = observations_by_file[row["path"]]
        dashboard_files.append(dict(**row, execution=sorted({
            r["os"] + "/" + r["backend"] for r in observations_for_file if r["status"] in EXECUTED
        })))
    for row in job_rows:
        job_observations = [r for r in observations if r["job"] == row["job"]]
        row["backend_counts"] = {
            backend: {"observed": sum(r["backend"] == backend for r in job_observations),
                      "executed": sum(r["backend"] == backend and r["status"] in EXECUTED for r in job_observations)}
            for backend in backends
        }
    case_rows = []
    job_indices = {row["job"]: index for index, row in enumerate(job_rows)}
    for name in sorted(cases):
        path, backend = split_name(name, files)
        job_status = cases[name]
        row = dict(name=name, path=path, backend=backend)
        for os_name in ("linux", "windows", "macos"):
            states = [status for job, status in job_status.items() if job.startswith("test-" + os_name + "-")]
            row[os_name] = "executed" if any(s in EXECUTED for s in states) else "ignored" if states else "not reported"
        row["jobs"] = [[job_indices[job], status] for job, status in sorted(job_status.items())]
        case_rows.append(row)
    write_csv(out / "cases.csv", (dict(**{k:v for k,v in r.items() if k != "jobs"}, jobs=";".join(job_rows[i]["job"] + ":" + status for i, status in r["jobs"])) for r in case_rows))
    (out / "dashboard.json").write_text(json.dumps(dict(summary=summary, jobs=job_rows,
        files=dashboard_files, cases=case_rows, history=history), separators=(",", ":")), encoding="utf-8")
    report = ["# Slang test coverage tracker", "", f"Run: [{run_id}]({run['url']}) · {run['createdAt']} · {run['conclusion']}",
              f"Tested merge commit: `{revision}`. PR head: `{run['headSha']}`.", "",
              f"**{len(eligible):,} active test files**, **{summary['active_directives']:,} active directives**, "
              f"**{len(all_names):,} distinct expanded cases observed** across {len(jobs)} standard CI test jobs.",
              f"Another {summary['disabled_or_ignored_files']:,} files have only disabled directives or TEST_IGNORE_FILE; "
              f"{summary['disabled_directives']:,} disabled directives in the inventory.", "",
              "## OS coverage", "", "| OS | Active files executed | File coverage | Cases executed / observed universe | Case coverage |",
              "|---|---:|---:|---:|---:|"]
    for r in matrices:
        if r["backend"] == "ALL":
            report.append(f"| {r['os']} | {r['active_files_executed']:,} / {r['active_files_total']:,} | {r['file_coverage_pct']}% | {r['executed_cases']:,} / {r['observed_case_universe']:,} | {r['case_coverage_pct']}% |")
    report += ["", "## Render API execution coverage", "", "Cell = distinct executed cases / cases with that render API or path observed anywhere in this run (percentage).",
               "", "| Render API / path | Observed cases | Linux | Windows | macOS | Any OS |", "|---|---:|---:|---:|---:|---:|"]
    for backend in backends:
        row = [backend, f"{len(backend_names[backend]):,}"]
        for os_name in ("linux", "windows", "macos", "ALL"):
            r = next(r for r in matrices if r["os"] == os_name and r["backend"] == backend)
            row.append(f"{r['executed_cases']:,} ({r['case_coverage_pct']}%)")
        report.append("| " + " | ".join(row) + " |")
    report += ["", "## Counting rules and limits", "",
               "- File coverage = active source files with at least one executed result / all source files with an enabled TEST or DIAGNOSTIC_TEST directive, excluding TEST_IGNORE_FILE. This does not imply every directive or backend in the file ran.",
               "- Case coverage uses the union of case names actually reported (executed or ignored) across these CI jobs. It is an observed universe, not proof that CI discovered every possible case. Disabled cases can appear as ignored; wholly excluded variants cannot be recovered from logs.",
               "- Executed includes passed, FAILED and failed(expected). Ignored is not executed. This measures execution coverage, not pass rate or code coverage. Retries, GPU tiers, architectures and debug/release are deduplicated by runner case name for coverage; jobs.csv preserves job dimensions.",
               "- The backend column preserves runner render-API / execution-path labels, including vk versus glsl and cpu versus llvm. Unlabelled cases are No render API. Many still generate compiler output such as SPIR-V, HLSL or C++; the result lines do not identify those compiler targets. Multi-API labels remain combined.",
               "- Scope: standard ci.yml jobs ending in / test-slang, including their backend smoke probes and T4 follow-up passes. Unit tests outside tests/, RHI, examples, slangc-test and separate nightly/sanitizer workflows are excluded. A file with an enabled directive may still be filtered by its category or platform.",
               "- Source inventory is taken from the exact GITHUB_SHA logged by every job, which can differ from the run's PR head. Inventory scanning follows the runner's extension list and comment-prefix rules; it counts directives without reimplementing target expansion or requirement detection.",
               "", "## Files without recorded execution", "", f"{len(gaps):,} active files have no executed result in the selected run. See uncovered-files.csv for the full list.", ""]
    report += [f"- `{r['path']}`" for r in gaps[:40]]
    if len(gaps) > 40:
        report.append(f"- …and {len(gaps)-40:,} more in uncovered-files.csv.")
    report += ["", "## Refresh", "", "```text", "python tools/slang-tests-ci/track.py --source /path/to/slang --out /path/to/output", "```", "",
               "Uses the latest successful upstream ci.yml run. Pin with --run RUN_ID; override --repo, --source or --out. Cached job logs live under output/evidence/RUN_ID. Each run updates history.csv once. Requires git, authenticated gh and Python 3.10+.", ""]
    (out / "REPORT.md").write_text("\n".join(report), encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k != "matrix"}, indent=2))
    print(f"Report: {out / 'REPORT.md'}")


if __name__ == "__main__":
    main()
