import importlib.util, tempfile, unittest, zipfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('builder','scripts/builder.py'); b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class Tests(unittest.TestCase):
    def test_numeric_version(self):
        self.assertGreater(b.version('v1.2.12'),b.version('v1.2.9'));self.assertIsNone(b.version('v1.3.0-beta'))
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
    def test_contract(self):
        with self.assertRaises(RuntimeError):b.source_contract(lambda n:'changed')
if __name__=='__main__':unittest.main()
