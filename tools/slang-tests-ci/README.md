# Slang tests in CI

The Jekyll page at `/slang-tests-ci/` reads generated data from
`assets/data/slang-tests-ci/`. The daily workflow selects the latest successful
`shader-slang/slang` `ci.yml` run, reads its standard `test-slang` job logs and
refreshes the public data. It also supports manual dispatch. The workflow retains
one history entry per run and skips unchanged runs.

At implementation time (December 4, 2026), GitHub Actions was disabled for the
website repository. The refresh workflow and PR checks need Actions enabled
before they can run. Enabling it is a repository-wide setting and is not changed
by this pull request. Publishing this page uses the website's existing Pages
configuration; no hosting or access settings are changed.

For a local refresh, use an existing Slang git checkout, Python 3.10+, git, and an
authenticated GitHub CLI:

```text
python tools/slang-tests-ci/track.py --source ../slang --out output/slang-tests-ci
python tools/slang-tests-ci/publish_data.py output/slang-tests-ci assets/data/slang-tests-ci
python -m unittest discover -s tools/slang-tests-ci -v
node --check assets/js/slang-tests-ci.js
```

Use `--run ID` to reproduce a snapshot. The collector fetches a missing tested
commit into the source repository without modifying its branch or worktree. Job
logs are cached under the output's `evidence/RUN_ID/` directory. Only the explicit
allowlist in `publish_data.py` is copied into the website; raw logs and per-job
result CSVs are not published.

## Counting

- Execution evidence comes exclusively from `passed`, `FAILED`, and
  `failed(expected)` per-test result records. `ignored` is not executed. Retries
  and repeated invocations are deduplicated by runner case name.
- OS, build, architecture and tier come from the corresponding CI job name.
  The collector fails if job naming or source-inventory matching changes.
- Render-API / execution-path labels come from the result's trailing label,
  such as `(vk)` or `(llvm)`. No label is shown as **No render API**. This follows
  the runner's naming logic in `runFileTest`: it prints a target label or
  `requirements.usedRenderApiFlags`, not the complete set of compiler targets.
  Many unlabelled SIMPLE tests generate SPIR-V, HLSL, C++ or other compiler
  output. Others are frontend diagnostics, reflection or language-server tests.
  The collector does not infer a compiler target from the source filename or
  the TEST command's arguments. Complete compiler-backend attribution would
  require additional per-test metadata in Slang's CI logs.
- For a case and OS, any execution wins over ignored results in another job.
  If all matching results are ignored, the case is ignored on that OS. A missing
  result means not reported, which is different from ignored.
- Case percentages divide executed cases by the union of case names reported
  anywhere in the selected run, including ignored cases. This denominator cannot
  reveal variants excluded from every job. Backend percentages restrict the
  denominator to that backend's observed cases.
- File percentages divide files with execution by the active source-file
  inventory. That inventory is scanned at the actual merge commit recorded in
  every job's `GITHUB_SHA`, rather than the run metadata's PR head. UTF-16 BOMs,
  enabled/disabled TEST and DIAGNOSTIC_TEST directives, TEST_IGNORE_FILE, and the
  runner's allowed file extensions are recognized. Directive counts describe
  the source inventory; they are not expanded case counts.
- Source inventory includes the exact tested commit; uncommitted local changes
  and tests outside `tests/` are excluded. The page also excludes separate RHI,
  examples, slangc, sanitizer and nightly workflows.

The page provides per-case job links so the underlying evidence is inspectable.
Log retention on GitHub can expire, so retain the local evidence cache when an
audit trail is required.
