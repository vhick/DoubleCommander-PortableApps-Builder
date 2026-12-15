import configparser, importlib.util, re, tempfile, unittest, zipfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('builder','scripts/builder.py'); b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class Tests(unittest.TestCase):
    def test_numeric_version(self):
        self.assertGreater(b.version('v1.2.12'),b.version('v1.2.9'));self.assertIsNone(b.version('v1.3.0-beta'))
    def test_metadata_versions(self):
        for tag,expected in [('v1.2.12',('1.2.12','1.2.12.0')),('v1.2.13',('1.2.13','1.2.13.0')),('2.10.0.5',('2.10.0.5','2.10.0.5'))]:
            with self.subTest(tag=tag):
                display,package=b.metadata_versions(tag)
                self.assertEqual((display,package),expected)
                # Exact allowed character class observed in the shared official generator.
                self.assertIsNotNone(re.fullmatch(r'[0-9A-Za-z ._+\-]+',display))
    def test_metadata_rejects_bad_upstream(self):
        for tag in ('v1.2.12-beta','1.2.12 (b1r1)','1.2.65536',''):
            with self.subTest(tag=tag), self.assertRaises(RuntimeError):b.metadata_versions(tag)
    def test_metadata_preflight(self):
        cfg=configparser.ConfigParser(interpolation=None)
        cfg.read_string('[Version]\nPackageVersion=1.2.12.0\nDisplayVersion=1.2.12\n')
        b.validate_version_metadata(cfg,'1.2.12')
        cfg['Version']['DisplayVersion']='1.2.12 (b1r1)'
        with self.assertRaisesRegex(RuntimeError,'DISPLAY_VERSION_INCOMPATIBLE'):b.validate_version_metadata(cfg,'1.2.12')
        cfg['Version']['DisplayVersion']='1.2.12'
        cfg['Version']['PackageVersion']='1.2.13.0'
        with self.assertRaisesRegex(RuntimeError,'PACKAGE_VERSION_MISMATCH'):b.validate_version_metadata(cfg,'1.2.12')
    def test_asset_selection(self):
        def rel(v,pre=False):return {'tag_name':v,'prerelease':pre,'assets':[{'name':'doublecmd-'+v+'.x86_64-win64.zip'},{'name':'doublecmd-'+v+'-src.tar.gz'}]}
        r,a,s=b.choose([rel('v1.2.9'),rel('v1.2.12'),rel('v2.0.0',True)]);self.assertEqual(r['tag_name'],'v1.2.12');self.assertTrue(a['name'].endswith('win64.zip'))
    def test_fail_new_layout(self):
        with self.assertRaises(RuntimeError):b.choose([{'tag_name':'v1.2.12','assets':[]}])
    def test_zip_safety(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('../bad','bad')
            with self.assertRaises(RuntimeError):b.safe_extract(p,Path(d)/'out')
    def test_empty_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('Data/empty/nested/','')
            b.safe_extract(p,Path(d)/'out');self.assertTrue((Path(d)/'out/Data/empty/nested').is_dir())
    def test_mode(self):
        for p in Path('.github/workflows').glob('*.yml'):
            s=p.read_text();self.assertIn('options: [custom-nsis, official, both]',s);self.assertNotIn('portability-mode:',s);self.assertIn('./.shared/packager',s);self.assertIn('./.shared/publisher',s)
    def test_official_path_budget_reproduces_log(self):
        old=r'D:\a\DoubleCommander-PortableApps-Builder\DoubleCommander-PortableApps-Builder\work\installers\official'
        rel='App/DoubleCommander/pixmaps/dctheme/128x128/actions/view-sort-ascending.png'
        self.assertEqual(b.official_path_lengths(old,rel),(241,260))
        self.assertLessEqual(max(b.official_path_lengths(r'D:\a\_temp\dc-abcdefgh',rel)),b.OFFICIAL_PATH_BUDGET)
    def test_official_path_preflight_checks_all_payload(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=root/'App'/'nested'/'file.png'; p.parent.mkdir(parents=True); p.write_bytes(b'png')
            (root/'Data').mkdir(); (root/'Data'/('x'*200)).write_bytes(b'not packaged')
            report=b.official_path_report(root,r'D:\a\_temp\dc-abcdefgh')
            self.assertEqual(report['entry_count'],3)
            self.assertLessEqual(report['max_path_units'],b.OFFICIAL_PATH_BUDGET)
            q=p.parent/('x'*200); q.write_bytes(b'long')
            report=b.official_path_report(root,r'D:\a\_temp\dc-abcdefgh')
            self.assertGreater(report['max_path_units'],b.OFFICIAL_PATH_BUDGET)
    def test_both_workflows_use_short_official_workspace(self):
        for p in Path('.github/workflows').glob('*.yml'):
            s=p.read_text(); self.assertIn('python scripts/builder.py official-workspace',s)
            self.assertIn('output-dir: ${{ steps.official_workspace.outputs.output_dir }}',s)
            self.assertIn("steps.official_workspace.outcome == 'success'",s)
            self.assertIn('output-dir: work/installers/custom',s)
    def test_resource_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            app=Path(d); (app/'doublecmd.exe').write_bytes(b'EXE'); (app/'plugins/empty/nested').mkdir(parents=True)
            (app/'plugins/config.ini').write_bytes(b'config')
            manifest=b.resource_manifest(app)
            self.assertIn('D\tplugins/empty/nested\n',manifest)
            self.assertIn(b.sha(app/'plugins/config.ini')+'\tplugins/config.ini',manifest)
            self.assertEqual(manifest,b.resource_manifest(app))
    def test_preservation_config(self):
        with tempfile.TemporaryDirectory() as d:
            app=Path(d); (app/'plugins').mkdir(); (app/'pixmaps').mkdir()
            s=b.preservation_config(app); self.assertIn('RemoveAppDirectory=true',s)
            self.assertIn(r'PreserveDirectory1=App\DoubleCommander\plugins',s)
            self.assertIn(r'PreserveDirectory2=App\DoubleCommander\pixmaps',s)
            self.assertNotIn('highlighters',s)
    def test_recovery_preflight(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); app=root/'App/DoubleCommander'; app.mkdir(parents=True); (app/'doublecmd.exe').write_bytes(b'exe')
            info=root/'App/AppInfo'; other=root/'Other/Source'; info.mkdir(); other.mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError,'RECOVERY_MANIFEST_MISSING'):b.verify_recovery_staging(root)
            (info/b.MANIFEST).write_text(b.resource_manifest(app));
            for folder in (info,other):(folder/'installer.ini').write_text(b.preservation_config(app))
            b.verify_recovery_staging(root)
            (app/'doublecmd.exe').write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError,'RECOVERY_MANIFEST_MISMATCH'):b.verify_recovery_staging(root)
    def test_separate_installer_branches(self):
        for p in Path('.github/workflows').glob('*.yml'):
            s=p.read_text(); self.assertIn('engine: custom-nsis',s); self.assertIn('engine: official',s); self.assertNotIn('engine: both',s)
            self.assertIn('continue-on-error: true',s)
    def test_contract(self):
        with self.assertRaises(RuntimeError):b.source_contract(lambda n:'changed')
    def test_latest_recovery_marker_scope_regression(self):
        # Targeted static regression for the actual CS0136 failure; not a substitute for csc.
        source=Path('launcher/Recovery.cs').read_text()
        latest=source.split('string Latest() {',1)[1].split('void Commit(',1)[0]
        self.assertNotRegex(latest,r'\bstring\s+p\s*=')
        self.assertIn('string commitMarkerPath=commits[0]',latest)
        self.assertIn('File.ReadAllText(commitMarkerPath,UTF8)',latest)
    def test_early_full_launcher_compilation(self):
        preflight=Path('scripts/recovery-tests.ps1').read_text()
        production=Path('scripts/compile.ps1').read_text()
        self.assertEqual(preflight.count('/langversion:5'),2)
        self.assertIn('/langversion:5',production)
        self.assertIn('launcher\\Launcher.cs',preflight)
        self.assertIn('launcher\\Recovery.cs',preflight)
        self.assertIn('tests\\RecoveryTests.cs',preflight)
        self.assertIn('/target:winexe',preflight)
        self.assertIn('Complete launcher preflight compilation failed',preflight)
        workflow=Path('.github/workflows/build.yml').read_text()
        self.assertLess(workflow.index('run: ./scripts/recovery-tests.ps1'),workflow.index('run: python scripts/builder.py build'))
if __name__=='__main__':unittest.main()
