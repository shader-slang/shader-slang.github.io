# Slang test coverage tracker

Run: [47256614854](https://github.com/shader-slang/slang/actions/runs/47256614854) · 2026-12-04T03:06:06Z · success
Tested merge commit: `5966d0f13333e5c3cad0a82d7d28c77a757305d6`. PR head: `6d34cfeaa91848cfe3b249b30f32fc706e124126`.

**5,474 active test files**, **10,292 active directives**, **22,463 distinct expanded cases observed** across 16 standard CI test jobs.
Another 141 files have only disabled directives or TEST_IGNORE_FILE; 529 disabled directives in the inventory.

## OS coverage

| OS | Active files executed | File coverage | Cases executed / observed universe | Case coverage |
|---|---:|---:|---:|---:|
| linux | 5,411 / 5,474 | 98.85% | 15,566 / 22,463 | 69.3% |
| windows | 5,360 / 5,474 | 97.92% | 19,505 / 22,463 | 86.83% |
| macos | 5,196 / 5,474 | 94.92% | 11,682 / 22,463 | 52.01% |
| ALL | 5,465 / 5,474 | 99.84% | 21,586 / 22,463 | 96.1% |

## Render API execution coverage

Cell = distinct executed cases / cases with that render API or path observed anywhere in this run (percentage).

| Render API / path | Observed cases | Linux | Windows | macOS | Any OS |
|---|---:|---:|---:|---:|---:|
| No render API | 7,569 | 7,045 (93.08%) | 7,136 (94.28%) | 7,111 (93.95%) | 7,278 (96.16%) |
| cpu | 1,714 | 1,611 (93.99%) | 1,611 (93.99%) | 1,612 (94.05%) | 1,612 (94.05%) |
| cuda | 2,043 | 1,964 (96.13%) | 1,777 (86.98%) | 0 (0.0%) | 1,967 (96.28%) |
| dx11 | 1,372 | 0 (0.0%) | 1,332 (97.08%) | 0 (0.0%) | 1,332 (97.08%) |
| dx12 | 1,654 | 0 (0.0%) | 1,575 (95.22%) | 0 (0.0%) | 1,575 (95.22%) |
| glsl | 1,553 | 1,540 (99.16%) | 1,542 (99.29%) | 0 (0.0%) | 1,543 (99.36%) |
| llvm | 1,486 | 1,399 (94.15%) | 1,399 (94.15%) | 1,401 (94.28%) | 1,401 (94.28%) |
| metal | 1,615 | 0 (0.0%) | 0 (0.0%) | 1,554 (96.22%) | 1,554 (96.22%) |
| mtl | 9 | 0 (0.0%) | 0 (0.0%) | 4 (44.44%) | 4 (44.44%) |
| vk | 2,094 | 2,007 (95.85%) | 1,826 (87.2%) | 0 (0.0%) | 2,013 (96.13%) |
| wgpu | 1,354 | 0 (0.0%) | 1,307 (96.53%) | 0 (0.0%) | 1,307 (96.53%) |

## Counting rules and limits

- File coverage = active source files with at least one executed result / all source files with an enabled TEST or DIAGNOSTIC_TEST directive, excluding TEST_IGNORE_FILE. This does not imply every directive or backend in the file ran.
- Case coverage uses the union of case names actually reported (executed or ignored) across these CI jobs. It is an observed universe, not proof that CI discovered every possible case. Disabled cases can appear as ignored; wholly excluded variants cannot be recovered from logs.
- Executed includes passed, FAILED and failed(expected). Ignored is not executed. This measures execution coverage, not pass rate or code coverage. Retries, GPU tiers, architectures and debug/release are deduplicated by runner case name for coverage; jobs.csv preserves job dimensions.
- The backend column preserves runner render-API / execution-path labels, including vk versus glsl and cpu versus llvm. Unlabelled cases are No render API. Many still generate compiler output such as SPIR-V, HLSL or C++; the result lines do not identify those compiler targets. Multi-API labels remain combined.
- Scope: standard ci.yml jobs ending in / test-slang, including their backend smoke probes and T4 follow-up passes. Unit tests outside tests/, RHI, examples, slangc-test and separate nightly/sanitizer workflows are excluded. A file with an enabled directive may still be filtered by its category or platform.
- Source inventory is taken from the exact GITHUB_SHA logged by every job, which can differ from the run's PR head. Inventory scanning follows the runner's extension list and comment-prefix rules; it counts directives without reimplementing target expansion or requirement detection.

## Files without recorded execution

9 active files have no executed result in the selected run. See uncovered-files.csv for the full list.

- `tests/bugs/gh-295.hlsl`
- `tests/bugs/import-overload-error.hlsl`
- `tests/bugs/matrix-mult.glsl`
- `tests/cooperative-matrix/fp8.slang`
- `tests/hlsl-intrinsic/ray-tracing/rt-cluster-intrinsics-chit.slang`
- `tests/hlsl-intrinsic/shader-execution-reordering/hit-object-array.slang`
- `tests/reflection/global-uniforms.hlsl`
- `tests/rewriter/error0.hlsl`
- `tests/rewriter/gh-160.hlsl`

## Refresh

```text
python tools/slang-tests-ci/track.py --source /path/to/slang --out /path/to/output
```

Uses the latest successful upstream ci.yml run. Pin with --run RUN_ID; override --repo, --source or --out. Cached job logs live under output/evidence/RUN_ID. Each run updates history.csv once. Requires git, authenticated gh and Python 3.10+.
