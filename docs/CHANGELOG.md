# b1r5 — RecoveryCompileFix

- Evidence: uploaded logs_133647045113.zip; 17 Python regressions passed, then `launcher/Recovery.cs(100,16)` failed with CS0136; recovery fixtures and subsequent build stages did not execute.
- Rename local `p` to `commitMarkerPath` in `Recovery.Latest()` to avoid conflict with the lambda parameter. No recovery behavior changed.
- Compile both the recovery test executable and the complete launcher before upstream acquisition, with the same .NET Framework C# 5 compiler used for production. Preflight omits the upstream icon; production still embeds it.
- Add targeted static regressions for the reported naming conflict and preflight wiring. Local Windows C# execution unavailable; actual compiler, fixtures, application and installer tests remain pending.
- Keep b1r3 migration, b1r4 recovery schema, preservation flags, independent identity, short-path fix and shared action pins unchanged. Extract b1r5 over the existing repository, commit and push, then start a new full build with both engines and publishing off.

# b1r4 — PreserveFirst + DualEngine

- b1r3 reported workflow-successful; not an upgrade-safe baseline.
- Add SHA-256 application tree manifest with directory rows; verified preflight and provenance.
- Common C# resource recovery: scoped dirty watcher, pre/post checkpoints, immutable content objects and committed generations, conflict archives, exact-old-hash retired file cleanup.
- Explicit legacy migration against original b1r3 package, pre-upgrade checkpoint shortcut, docs and acceptance gate.
- Generate identical selective preservation metadata in standard/shared-engine locations; retain both installer branches and short-path fix.
- Collect valid outputs independently even if another requested output is missing/invalid; no partial production publishing.
- Installer-only rebuilds now reject pre-b1r4 packages.
- Python static regressions, Windows C# fixture harness and real application App-replacement smoke test. Real installer/Windows testing pending.

# b1r3 — Short official installer workspace

- b1r2 run 49423876971: 10 regression tests passed, application smoke and ZIP passed, custom NSIS validated, official NSIS failed on theme PNG. Normalized path 241; unresolved path 260. Path length is the leading diagnosis, not yet confirmed by a successful official compile.
- Both workflows now use a unique RUNNER_TEMP output directory for official only, with readable-file and path-length preflight (240 UTF-16 units). Custom output and independent ZIP unchanged.
- Lock shared v1.1.1 commits observed in the b1r2 run; refuse changed tags.
- Pending: Windows official compile and acceptance.

# b1r2 — DisplayVersion compatibility fix

Evidence: uploaded run 49422691236, selected engine official. b1r1 acquired v1.2.12, compiled the launcher, passed the Windows smoke test (including same-volume relocation), created and uploaded the independently validated ZIP. Official generator failed with `DisplayVersion contains unsupported filename characters`; subsequent output collection correctly rejected missing installer. Custom engine was not exercised.

- Generate numeric upstream-only DisplayVersion (e.g. 1.2.12); preserve PackageVersion=1.2.12.0. Keep revision in provenance, ZIP name, installer revision and release tag.
- Validate both metadata fields against upstream version before packaging or installer-only reuse. Older incompatible ZIPs are rejected without editing their provenance.
- Retain standard App/AppInfo/installer.ini and mirror it at Other/Source/installer.ini because the observed shared official generator reads the latter. Existing CloseEXE intent is unchanged. Actual running-app detection and upgrade behavior still need Windows installer tests.
- Add three regression tests for dynamic metadata and rejection of incompatible metadata. Preserve application launcher, compiler, smoke test, workflows, AppID and shared v1.1.1 integrations.
- Shared action source reviewed at packager commit 8bb85bdd4c9f6a75920d626b99a67d77539b509a (observed in the failed run). Its official generator allows letters, numbers, spaces, periods, underscores, plus and hyphen, not parentheses. Shared tag lock remains optional as in b1r1; no new shared revision was adopted. Publisher commit observed: cb64f86ac2d8c67506db5832de07f9ff58cbeaeb. Neither is a fully accepted production baseline.

References:
- https://github.com/vhick/Portable-Package-Builder/blob/8bb85bdd4c9f6a75920d626b99a67d77539b509a/scripts/generate-official-config.py
- https://portableapps.com/development/portableapps.com_format

Upgrade builder: extract over the existing repository (not .git), commit b1r2 and push. Run full build with both engines, publish disabled, acceptance unchecked. Do not rerun the old failed workflow or use the old incomplete ZIP for installer-only rebuilding.

Local validation: Python regression tests and ZIP integrity only; official NSIS compilation, installer runtime, upgrade, updater isolation and publishing require fresh Windows testing.
