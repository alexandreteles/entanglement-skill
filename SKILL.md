---
name: entanglement
description: Use the installed Entanglement CLI during code changes to compare repository size, complexity, and structural dependencies against a baseline and enforce file maintainability. Applies to C, C++, C#, Razor, Rust, Python, Go, PHP 8.2–8.5, Kotlin, TypeScript/TSX, JavaScript, React, Astro, Svelte, Angular templates, HTML, and CSS.
---

# Entanglement

Keep requested code changes maintainable using the installed `entanglement` command. Python 3.14+ runs the bundled comparator. Resolve `skill_dir` to this skill's directory.

Before editing, select the executable and copy it outside the project. To use a verified project build, set `metrics_source` to its absolute path.

```sh
repo=$(pwd -P)
metrics_source=$(command -v entanglement)
metrics_dir=$(mktemp -d)
metrics_cli="$metrics_dir/entanglement"
cp "$metrics_source" "$metrics_cli"
"$metrics_cli" --version > "$metrics_dir/version.txt"
"$metrics_cli" repo --help
metrics=nloc,cc,cogc,mi,structure
```

If the help omits `structure`, try a current release or a verified project build before taking the baseline. If only the older CLI is available, set `metrics=nloc,cc,cogc,mi` and report the missing structural analysis.

For C, C++, C#, and Razor, use Entanglement 1.1.0 or later, or a verified build with support for the required language.

- For C and C++, the CLI finds `compile_commands.json` in the project or its `build` directory. For another location, pass `--compile-commands PATH` to each measurement. Use the same build settings unless the task changes them. For a shared `.h` or `.inc` file, read `language` and `language_selection` in the file report.
- For C# and Razor, run `repo` or `candidate` on the project directory when changing a `.csproj`, `Directory.Build.props`, `Directory.Build.targets`, or a component and its `.razor.cs` file. Project settings can change references in files with the same source hash. The CLI counts each physical source file once. See the [C# and Razor guide](https://github.com/alexandreteles/entanglement/blob/main/docs/csharp.md).

On large repositories or memory-constrained machines (such as 8 GB RAM):

- Request only needed metrics; avoid `--metrics all`, and pass `--halstead-tokens` only for single-file or small-scope Halstead token inspection.
- Run `entanglement` and `compare.py` one at a time, use a disk-backed `metrics_dir` rather than RAM-backed `/tmp`, and remove `$metrics_dir` when finished.
- Prefer `file` or `patch` for local iteration and fresh `repo` snapshots over `candidate` (which holds before and after repository states in memory together).
- If a full-repository run or `compare.py --structure` exceeds available memory, keep `structure` enabled and scope both baseline and after `repo` runs (and `--before-root`/`--after-root`) to the affected module or subdirectory; measure any edited files outside it with `file`, enforce the same MI gate, and report the narrowed scope as a coverage limitation.
- Drop `structure` (`metrics=nloc,cc,cogc,mi`) on both baseline and after reports only if even the scoped directory exceeds available memory, and report the omitted structural review.

Measure the working tree, including existing user changes. Check that the baseline lists the expected source files.

```sh
"$metrics_cli" repo "$repo" --metrics "$metrics" --format json > "$metrics_dir/baseline.json"
```

Keep this baseline fixed for the task. Reports contain source hashes. Store them outside the repository. Record the root, ignore scope, and existing dirty files. Use the same copied executable, root, discovery scope, and metrics for every measurement. Check that each command succeeds before comparing reports.

After each meaningful edit batch, analyze the working tree again:

```sh
"$metrics_cli" repo "$repo" --metrics "$metrics" --format json > "$metrics_dir/after.json"
python3 "$skill_dir/scripts/compare.py" "$metrics_dir/baseline.json" "$metrics_dir/after.json" \
  --before-root "$repo" --after-root "$repo" --structure
```

Structural checks are advisory. `--structure` requests structural diagnostics, including a missing-data result; `--require-structure` is an alias with the same advisory behavior. Present structural payloads are also reviewed without either flag. Missing or invalid structural data, local scope, reduced coverage, uncertain matches, and new findings never change the MI exit code. Exit 2 applies only to unreadable or incomplete required ordinary metrics.

Review cycles, reachability between matched existing units, effective declarations, and evidence coverage. A lower PC alone does not show improvement. Lost evidence or uncertain identity must not become a removed finding. Structural results use compact `status` and `reason` codes and a `review` flag.

Check paths in `coverage_uncertain` when the reports cannot match individual source regions. If a parse error changes byte offsets, inspect the source diff to see whether the edit moved the same error. New or wider error ranges can indicate lost coverage.

The comparator prints compact totals and file changes: exit **0** passes the MI gate, **1** rejects red edited files, **2** means incomplete analysis. A pass still requires reviewing growth. Compare full repository NLOC and summed function CC/CogC, affected files, and function hotspots. Reduce avoidable duplication and nesting; justify necessary growth against the requested behavior. Do not impose zero growth: extracting helpers adds baseline CC. Never hide a hotspot behind an average MI, minified lines, or reduced scan coverage.

**Hard gate:** every added or modified supported task file must have unrounded file MI **>=10**, never `red_low`. Split or rework a red file and rerun; an existing red baseline does not excuse leaving that edited file red. Aim for green (**>=20**); yellow deserves scrutiny. Function scores diagnose issues but cannot override red file MI. Report untouched baseline red debt without expanding the task. If the required rework cannot fit the authorized scope, report the gate as blocked rather than claiming completion.

For competing implementations, generate a root-relative unified diff against preserved **before-state source bytes**, then run:

```sh
"$metrics_cli" candidate "$before_root" --diff "$proposal_diff" --metrics "$metrics" --format json
```

Compare its complete `.files` after-state with the matching baseline; `.patch.files` supplies contributor diagnostics but misses untouched callers whose recursion scores change. Use explicit comparator roots when comparing copies. Never apply `git diff` to the already edited tree via `candidate`: it can silently duplicate additions. Snapshot JSON alone does not preserve source bytes. Use `file` or single-file `patch FILE --diff DIFF` for local diagnosis; repository analysis supplies cross-file context. `--diff -` accepts stdin; express renames as deletion/addition (`git diff --no-renames`).

Before finishing, rerun repository analysis and reconcile task files with the inventory, including additions, deletions, untracked and ignored files. Measure missing supported task files explicitly with `file` and enforce the same MI gate; absent metrics are incomplete, not a pass. Run normal syntax/build/tests: Entanglement accepts recovered malformed syntax and exit success does not enforce quality. Distinguish new test failures from pre-existing failures. Report metric deltas, growth rationale, gate outcome, and any coverage limitations.
