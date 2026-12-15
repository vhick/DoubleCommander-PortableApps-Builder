# Double Commander PortableApps Builder b1r3

**Status: b1r3 short-path fix, not yet a Windows-validated production baseline.** b1r2 passed the Windows application smoke test, ZIP and custom NSIS validation. Official NSIS failed opening a theme PNG at a 260-character unresolved path. b1r3 uses a fresh short runner temporary output directory and preflights payload path lengths. See docs/CHANGELOG.md. Windows x64 only. No upstream fork, Pascal compiler, or native standalone packaging branch. Official upstream ZIP and source archive are acquired at build time and checked against GitHub release SHA-256 digests. The root launcher is built with the runner's .NET Framework C# compiler. No prebuilt executables in this repository.

## First setup (GitHub Desktop)

1. Extract this builder ZIP into a new empty folder. Ensure `.github`, `scripts`, `launcher`, `tests`, `docs`, and `config.json` are present directly in that folder.
2. Open GitHub Desktop, File > New repository. Name it `DoubleCommander-PortableApps-Builder`. Choose a local path such that the repository contains the extracted files; alternatively create the repository first and copy the kit's contents into it. Do not nest the kit folder inside the repository. You do not need to fork Double Commander.
3. Commit all files with summary `Initial b1r3 builder`. Select Publish repository. Keep **private** initially while validating; choose public only if you want publicly accessible releases and have satisfied licensing. Actions releases follow repository privacy.
4. Open the repository on GitHub > Actions. Select **Build Double Commander PortableApps** > Run workflow. Choose your default branch.
5. For the first integration run select `both` to test both engines; for routine use choose `custom-nsis` (default). Leave `publish` and `acceptance-reviewed` unchecked. Click Run workflow.
6. Expand the job and inspect all steps. On completion, open the run's Artifacts section. Download `validated-packages-...`. A failed run may offer `INCOMPLETE-packages-...`; do not treat it as a production output. Artifacts expire after seven days.
7. Extract the outer Actions artifact, then extract the application ZIP into your PortableApps folder so the directory is exactly `PortableApps\DoubleCommanderPortable.vl`. Refresh the menu; launch `DoubleCommanderPortable.exe`, not `App\DoubleCommander\doublecmd.exe`.
8. Follow `docs/ACCEPTANCE.md` for both installers, storage, menu and updater tests. Keep a private test copy and a backup of all Data before doing any real upgrade. Check the shared commit IDs in `work/shared.json` included in the artifact, review their exact source, and compare them with the b1r2 run-observed pins in `config.json`. A subsequent run must match these commits; review changes explicitly. Check license obligations before distribution.
9. Once the exact candidate is accepted, run the workflow again with the selected engine, `publish` and `acceptance-reviewed` checked. These inputs attest that you completed the documented acceptance, not that the workflow itself ran Platform and interactive installer tests. A new builder commit or upstream update requires renewed acceptance. Production files are on the repository Releases page, not Actions artifacts. If the publisher refuses a conflicting existing release, preserve it and review the changed build identity; don't delete it just to force publishing.

## Installer engines

| Selection | Full build outputs |
|---|---|
| custom-nsis | PortableApps ZIP and independent NSIS PAF |
| official | PortableApps ZIP and genuine-source-based 3.9.26 PAF (compiled through shared action) |
| both | PortableApps ZIP and two separately named PAFs |

Both engines use the same validated staging payload, but are called separately so a successful output survives another engine's failure. The shared action owns NSIS setup and installer compilation. No installer source is duplicated here.

## Rebuild only installers

Open Actions > **Rebuild installers**. Enter the exact `portable-...` release tag from this same repository containing the validated ZIP and publisher-generated SHA256SUMS.txt. Select your engine. This workflow downloads and checks the original ZIP, verifies its identity and embedded source/build metadata, and runs only installer generation; output excludes an application ZIP. Do not use arbitrary third-party ZIPs or a tag from an installer-only release. b1r1 ZIPs with the incompatible DisplayVersion are rejected before installer compilation; run a new full build instead of editing their checksummed contents. A previously published release is required; for unpublished test artifacts use a full build instead. Original application build identity is retained; packager revision/commit is separately recorded in the current workflow artifact. Installer-only publishing uses a separate `-installers` tag.

## Data and upgrades

`Data/settings` is the configuration profile; `Data/temp` is portable temporary space. First launch copies missing defaults once; existing settings are not overwritten. Keep third-party plugins and custom highlighters under Data, using `%DC_CONFIG_PATH%` for paths where supported. Do not enable optional shell integration or install plugins into App; use explicit Data paths. User file operations and external tools can legitimately write to selected host locations: this file manager is not a sandbox. Direct inner executable launch is not the supported portable entry point.

For ZIP upgrades, close all Double Commander windows. Back up the complete old directory; extract the new package into a separate folder. Copy the entire old Data tree (including empty folders) into the new directory using Explorer or `robocopy OLD\Data NEW\Data /E /COPY:DAT /R:1 /W:1` (exit codes 0–7 are success). Check the copied settings and launch from the new directory. Once verified, rename the old directory away and the new one to exactly `DoubleCommanderPortable.vl`. Do not merge old App binaries into new App; this avoids obsolete DLLs and plugins. Do not overwrite unrelated packages. For installer updates, select the existing independent directory, never a different app or an official package; test Data preservation before real use. Keep a backup before switching versions. Downgrade only with the matching pre-upgrade Data backup; newer configurations might not work with older versions.

The `.vl` AppID is intended to isolate official update matching. Use this repository's Releases for updates. If an earlier independent copy uses another AppID, first verify ownership by metadata and release origin, back it up, and copy only its known portable configuration into the new Data/settings folder. Do not rename or modify unrelated official packages. Review absolute paths in the GUI. If ownership is uncertain, leave the old installation alone.

## What is not automatic yet

The builder adapts to stable numeric versions and archive layouts containing exactly one matching x64 ZIP and one release source asset, with one `doublecmd.exe`. Missing hashes, changed source contract, ambiguous files, launcher errors, failed smoke test, and incomplete installers stop production. New asset naming schemes outside these patterns require review. There is no automatic compiler/packager version upgrade or automatic pruning. No full build cache or pre-build duplicate skip; no bit-for-bit reproducibility guarantee for Windows compiler/installer output. The publisher can identify already identical releases; a differing package under the same tag is a conflict to review, not overwrite. Keep prior releases; use the recorded revisions to reproduce the source inputs. No host harvesting is performed because supported config redirection is used; third-party plugin behavior and optional shell integration are not guaranteed portable. See the audit and acceptance guide.

## b1r3 official path diagnostics

The official engine uses a fresh folder under RUNNER_TEMP rather than the nested repository output path. `work/official-paths.json` records the longest projected payload paths, counting both normalized and unresolved paths against a conservative 240 UTF-16-unit budget. If preflight fails, the official engine is skipped and the complete-output check fails; any validated ZIP/custom installer is preserved. No upstream files are removed and no shared installer code is patched. The actual official compile still needs a Windows run. A short build path does not remove long-path limitations on the destination PC; choose a short PortableApps installation directory.
