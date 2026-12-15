# PreserveFirst + DualEngine: design and acceptance

## Verified upstream and shared contracts

- Double Commander: https://doublecmd.github.io/doc/en/cmds.html (portable plugin installation under program directory), https://doublecmd.github.io/doc/en/configuration.html (portable cache, pixmaps, highlighters), https://doublecmd.github.io/doc/en/variables.html (portable variables).
- PortableApps Format 3.9: https://portableapps.com/development/portableapps.com_format (selective relative preservation flags).
- Pinned shared packager: https://github.com/vhick/Portable-Package-Builder/blob/8bb85bdd4c9f6a75920d626b99a67d77539b509a/scripts/generate-official-config.py (supported `[MainDirectories]` and `[DirectoriesToPreserve]`, reads Other/Source/installer.ini).
- Custom engine: https://github.com/vhick/Portable-Package-Builder/blob/8bb85bdd4c9f6a75920d626b99a67d77539b509a/nsis/community-installer.nsi (transactional replacement, Data untouched, backup removed after success).

The full build generates one manifest, launcher, application ZIP and one staging directory; the two action calls are distinct and use different output workspaces. `both` runs both on the same stage. `installer-only` accepts only validated recovery-schema-1 PortableApps ZIPs. No shared tool update. `SpecialPaths.Plugins` is deliberately deferred: directory flags cover the same path and their combined vendor behavior needs testing. Both `installer.ini` copies are identical. Only directories actually present in the upstream payload from the allowlist plugins, pixmaps, highlighters, scripts receive flags. Unknown directories and modified files rely on common recovery, not installer flags. Cache may be captured, increasing storage. The builder does not suppress user-selected external file operations or attempt to sandbox plugins.

## Recovery implementation

`App/AppInfo/upstream-files.tsv` records original directories and SHA-256 file digests, including application-owned empty directories. Data/Recovery holds deduplicated verified content objects, sequence-ordered committed generations (baseline and overlay), and conflicts. During a run, a scoped watcher sets a dirty flag and triggers periodic snapshots; start/end snapshots are unconditional. File copies are verified, and a commit marker is written last. Uncommitted snapshots are ignored; existing Data is never replaced. Restore accepts absent user files/directories, or unchanged same-baseline resource targets. It never restores a modified bundled executable/plugin over a replacement executable. Changed upstream files must match new baseline on upgrade, or launch stops. Exact unchanged retired upstream files are removed from replaceable App only after checking the old digest; modified retired files are verified and archived before removal. Unknown data is not deleted. Conflict recovery files retain the original path in reason.txt. No automatic pruning. No arbitrary registry, host filesystem or service changes. Reparse points are rejected within inspected paths. Recovery is not a defense against malicious local users or compromised plugins.

Limitations: the old launcher is not invoked by either installer before replacement. After an abrupt kill, a locked file, a failed checkpoint or a last-second resource change, the last successful snapshot may not contain the latest data. Always perform the explicit pre-upgrade checkpoint and complete backup. Existing legacy App files must be migrated *before* installation. File replacement on FAT/exFAT and changing actual drive letters require acceptance; if an atomic replacement fails, launcher stops. Intentional deletion of original bundled resources is not recorded as a durable tombstone; upstream defaults can return. A same-build reinstall can be indistinguishable from external deletion. The app may legitimately create user files elsewhere; third-party plugin host writes and child-process behavior are not guaranteed contained. This layer is not an antivirus or a complete backup system.

## Automated Windows tests (run by build workflow; pending execution here)

- Compile Recovery.cs with RecoveryTests.cs and execute on Windows; simulate complete App replacement, same baseline restore, changed upstream conflict, unchanged retired DLL removal, nested empty directories, deletion, abandoned generation, locked file.
- Compile real launcher; actual Double Commander start/close; create synthetic plugin resource and nested empty dirs; close and remove App in disposable copy, replace with clean App, relaunch; verify content and known host profile directories.
- Independent ZIP before either installer; metadata, checksums, PE, provenance, path preflight. These checks do not exercise actual installer execution.

## Manual acceptance matrix (actual Windows installations)

Do not use your only real installation. Create a separate disposable PortableApps directory for each case. Download both installers and the ZIP from a b1r5 test artifact. Use the same version reinstall first, then repeat with a later compatible upstream build (or separately controlled test revision). Before each upgrade, run the root launcher, install an actual trusted compatible third-party plugin through Double Commander, confirm it works, customize a theme, create a distinctive `App/DoubleCommander/plugins/__vl_acceptance/user.txt` with text `resource survives`, add `App/DoubleCommander/plugins/__vl_acceptance/empty/nested` and `App/DoubleCommander/__vl_unknown/empty/nested`, change a keyboard shortcut, close normally, run Other/Source/Checkpoint-before-upgrade.cmd, and save a whole-folder backup. Do not use the synthetic sentinel alone as proof of plugin functionality. Keep an original pristine package for comparison.

| Start | Upgrade |
|---|---|
| Custom NSIS | Custom NSIS |
| Official PAF | Official PAF |
| Custom NSIS | Official PAF |
| Official PAF | Custom NSIS |
| ZIP | Custom NSIS |
| ZIP | Official PAF |
| Either PAF | ZIP (fresh extraction and copy Data) |

After installing, launch once and verify all sentinels and nested empty directories, real plugin behavior and settings. Verify recovery journal exists and conflicts are not overwritten. On a genuine new upstream version, compare retired and updated files with both pristine manifests; do not treat an arbitrary user-created sentinel as an obsolete upstream binary. Confirm old unchanged retired binaries are absent and new files match the new manifest. Test crash recovery by terminating only the disposable app/launcher, preserving full backup, relaunching and normally closing before any upgrade; deliberately test checkpoint refusal when locked. Test relocation to a different drive letter, FAT/exFAT if applicable, PortableApps Menu, updater isolation and official-package coexistence. For legacy migration, follow README with the exact original b1r3 application ZIP and compare old file hashes before upgrading a test copy. No unrelated package should be modified. Record engine, release, builder commit, filesystem, results and failures. Do not mark the acceptance-reviewed workflow input true until the relevant checks have passed.
