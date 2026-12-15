"""PortableApps-only builder; Python standard library, run from repository root."""
import argparse, configparser, hashlib, html, json, ntpath, os, re, shutil, stat, struct, subprocess, sys, tarfile, tempfile, time, urllib.request, zipfile
from pathlib import Path, PurePosixPath
C=json.loads(Path('config.json').read_text()); ID=C['app_id']; REV=C['revision']; ROOT=Path('work/stage')/ID; DIST=Path('dist'); UP=C['upstream']

def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    with open(p,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def run(*args,timeout=180):
    return subprocess.check_output(args,text=True,timeout=timeout,encoding='utf-8',errors='replace').strip()
def api(path):
    return json.loads(fetch('https://api.github.com/'+path,api=True))
def fetch(url,dest=None,api=False):
    require(url.startswith(('https://github.com/','https://api.github.com/')), 'Unexpected upstream URL')
    for attempt in range(3):
        try:
            headers={'User-Agent':'DC-VL-Builder','Accept':'application/vnd.github+json' if api else 'application/octet-stream'}
            if api and os.environ.get('GH_TOKEN'): headers['Authorization']='Bearer '+os.environ['GH_TOKEN']
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=60) as r:
                if dest:
                    with open(dest,'wb') as f: shutil.copyfileobj(r,f)
                    return
                return r.read()
        except (OSError,TimeoutError) as e:
            if attempt==2: raise
            time.sleep(2**attempt)
def version(tag):
    m=re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?',tag or '')
    return tuple(int(x or 0) for x in m.groups()) if m else None
def metadata_versions(tag):
    # Keep the true upstream version separate from the independent builder revision.
    # The v1.1.1 official generator rejects parentheses in DisplayVersion.
    nums=version(tag)
    require(nums is not None and all(n<=65535 for n in nums),'Invalid upstream version for PAF metadata: '+str(tag))
    display=tag.removeprefix('v')
    require(re.fullmatch(r'[0-9]+(?:\.[0-9]+){2,3}',display),'DISPLAY_VERSION_UNSAFE: '+display)
    return display,'.'.join(map(str,nums))

def validate_version_metadata(cfg, upstream):
    display,package=metadata_versions(upstream)
    actual=cfg.get('Version','DisplayVersion',fallback='')
    require(actual==display,'DISPLAY_VERSION_INCOMPATIBLE: expected '+display+', got '+repr(actual)+'. Rebuild the full portable ZIP with the corrected builder; do not edit an existing release ZIP.')
    require(cfg.get('Version','PackageVersion',fallback='')==package,'PACKAGE_VERSION_MISMATCH: expected '+package)

def choose(releases):
    stable=[r for r in releases if not r.get('draft') and not r.get('prerelease') and version(r.get('tag_name'))]
    require(stable,'No stable numeric release found')
    r=max(stable,key=lambda r:version(r['tag_name']))
    a=[a for a in r['assets'] if re.search(r'(x86_64|amd64|x64).*win|win.*(x86_64|amd64|x64)',a['name'],re.I) and a['name'].lower().endswith('.zip')]
    s=[a for a in r['assets'] if re.search(r'[-_.]src\.(tar\.gz|zip)$',a['name'],re.I)]
    require(len(a)==len(s)==1,'Ambiguous/missing x64 portable or corresponding source archive; review upstream')
    return r,a[0],s[0]
def releases():
    all=[]
    for page in range(1,21):
        r=api(f'repos/{UP}/releases?per_page=100&page={page}'); all+=r
        if len(r)<100: return all
    raise RuntimeError('Release pagination limit reached')
def download(a,p):
    digest=a.get('digest') or ''
    require(re.fullmatch(r'sha256:[a-f0-9]{64}',digest),'Missing upstream SHA256: '+a['name'])
    fetch(a['browser_download_url'],p); require(sha(p)==digest[7:],'Upstream SHA256 mismatch'); return digest[7:]
def safe_extract(p,dest):
    dest.mkdir(parents=True,exist_ok=True); seen=set(); total=0
    with zipfile.ZipFile(p) as z:
        for i in z.infolist():
            n=i.filename; parts=PurePosixPath(n).parts
            require(parts and '..' not in n.split('/') and '.' not in n.split('/') and not n.startswith('/') and '\\' not in n and all(x not in ('.','..') and ':' not in x and not x.endswith((' ','.')) and not re.match(r'^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)',x,re.I) for x in parts),'Unsafe ZIP path: '+n)
            require(not stat.S_ISLNK(i.external_attr>>16),'Symlink in ZIP'); k='/'.join(parts).lower(); require(k not in seen,'Duplicate ZIP entry'); seen.add(k)
            total+=i.file_size; require(total<2*1024**3,'Archive too large')
        require(z.testzip() is None,'CRC failure'); z.extractall(dest)
def pe(p,machine=None):
    with p.open('rb') as f:
        h=f.read(64); require(len(h)==64 and h[:2]==b'MZ','Invalid MZ: '+str(p)); f.seek(struct.unpack_from('<I',h,60)[0]); v=f.read(6)
        require(v[:4]==b'PE\0\0' and len(v)==6,'Invalid PE: '+str(p)); require(machine is None or struct.unpack_from('<H',v,4)[0]==machine,'Wrong architecture')
def output(k,v):
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:f.write(f'{k}={v}\n')
def write_json(p,v): p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
def shared():
    locks={}
    for key,repo in [('packager','vhick/Portable-Package-Builder'),('publisher','vhick/portable-release-publisher')]:
        dest=Path('.shared')/key; dest.mkdir(parents=True,exist_ok=False)
        tag=C['shared_tag']; url='https://github.com/'+repo+'.git'
        refs=run('git','ls-remote',url,'refs/tags/'+tag,'refs/tags/'+tag+'^{}').splitlines()
        require(refs,'Shared tag missing: '+repo); commit=next((line.split()[0] for line in refs if line.endswith('^{}')),refs[0].split()[0]); require(re.fullmatch('[0-9a-f]{40}',commit),'Invalid commit')
        expected=C['shared_commits'].get(key); require(not expected or expected==commit,'Shared commit changed; review required')
        run('git','init',str(dest)); run('git','-C',str(dest),'fetch','--depth=1',url,commit,timeout=300); run('git','-C',str(dest),'checkout','--detach','FETCH_HEAD'); require(run('git','-C',str(dest),'rev-parse','HEAD')==commit,'Checkout mismatch')
        action=(dest/'action.yml').read_text(encoding='utf-8'); keys=['source-dir','output-dir','engine','running-exe','package-revision','custom-installer-file','official-installer-file','app-id','app-version','custom-installer-sha256','official-installer-sha256'] if key=='packager' else ['files','tag','release-title','tag-prefix','keep-releases','prune','dry-run']
        require(all(re.search(r'^  '+re.escape(k)+r':',action,re.M) for k in keys),'Shared action contract changed')
        if key=='packager':require(C['official_baseline'] in action,'Official baseline changed')
        locks[key]={'repo':repo,'tag':tag,'commit':commit,'action_sha256':sha(dest/'action.yml')}
    write_json(Path('work/shared.json'),locks)
def source_check(p):
    if p.name.endswith('.zip'):
        with zipfile.ZipFile(p) as z:
            def get(name):
                hits=[n for n in z.namelist() if n.lower().endswith('/src/'+name) or n.lower()=='src/'+name];require(len(hits)==1,'Source layout changed: '+name);return z.read(hits[0]).decode('utf-8','replace')
            source_contract(get)
    else:
        with tarfile.open(p,'r:gz') as t:
            def get(name):
                hits=[m for m in t.getmembers() if m.isfile() and (m.name.lower().endswith('/src/'+name) or m.name.lower()=='src/'+name)]; require(len(hits)==1 and hits[0].size<10_000_000,'Source layout changed: '+name);return t.extractfile(hits[0]).read().decode('utf-8','replace')
            source_contract(get)
def source_contract(get):
    a=get('ucmdlineparams.pas').lower(); b=get('uglobs.pas').lower(); require(all(s in a for s in ("'config-dir'","'servername'",'gpcmdlinecfgdir')) and all(s in b for s in ('gpcfgdir','history.xml','session.ini','doublecmd.xml')),'Portable source contract changed; audit required')
PRESERVE_DIRS=('plugins','pixmaps','highlighters','scripts')
MANIFEST='upstream-files.tsv'

def resource_manifest(app):
    rows=[]; seen=set()
    for item in sorted(app.rglob('*'),key=lambda p:p.relative_to(app).as_posix().lower()):
        rel=item.relative_to(app).as_posix()
        require(not item.is_symlink() and not any(c in rel for c in '\t\r\n\\:'),'Unsafe resource manifest path: '+rel)
        require(rel.lower() not in seen,'Duplicate resource manifest path: '+rel);seen.add(rel.lower())
        rows.append(('D' if item.is_dir() else sha(item))+'\t'+rel)
    require(any(row.endswith('\tdoublecmd.exe') for row in rows),'Missing main executable in resource manifest')
    return '\n'.join(rows)+'\n'

def preservation_config(app):
    present=[n for n in PRESERVE_DIRS if (app/n).is_dir()]
    base='[CheckRunning]\nCloseEXE=doublecmd.exe\n[MainDirectories]\nRemoveAppDirectory=true\nRemoveOtherDirectory=true\n'
    # Both engines receive identical metadata. Only official interprets the preserve flags.
    if present:
        base+='[DirectoriesToPreserve]\n'+''.join(f'PreserveDirectory{i}=App\\DoubleCommander\\{n}\n' for i,n in enumerate(present,1))
    return base

def verify_recovery_staging(root):
    app=root/'App/DoubleCommander'; info=root/'App/AppInfo'; other=root/'Other/Source'
    require((info/MANIFEST).is_file(),'RECOVERY_MANIFEST_MISSING: rebuild a b1r4+ ZIP; older ZIPs are unsafe for installer-only rebuilds')
    require((info/MANIFEST).read_text(encoding='utf-8')==resource_manifest(app),'RECOVERY_MANIFEST_MISMATCH')
    expected=preservation_config(app)
    require(all((p/'installer.ini').read_text(encoding='ascii')==expected for p in (info,other)),'PRESERVATION_CONFIG_MISMATCH')

def build():
    r,a,s=choose(releases()); v,pv=metadata_versions(r['tag_name'])
    commit=api(f'repos/{UP}/commits/{r["tag_name"]}')['sha']; require(re.fullmatch('[a-f0-9]{40}',commit),'Invalid upstream revision')
    work=Path('work'); work.mkdir(exist_ok=True); DIST.mkdir(exist_ok=True)
    binary=work/'upstream.zip'; src=work/s['name']; bh=download(a,binary); sh=download(s,src); source_check(src)
    unpack=work/'unpack'; safe_extract(binary,unpack); exes=[p for p in unpack.rglob('*') if p.is_file() and p.name.lower()=='doublecmd.exe']; require(len(exes)==1,'Expected one doublecmd.exe'); pe(exes[0],0x8664)
    app=ROOT/'App/DoubleCommander'; shutil.copytree(exes[0].parent,app); info=ROOT/'App/AppInfo'; info.mkdir(parents=True); defaults=ROOT/'App/DefaultData/settings'; defaults.mkdir(parents=True); (ROOT/'Data').mkdir(); other=ROOT/'Other/Source'; other.mkdir(parents=True)
    # No application-owned global settings in replaceable App payload. Preserve upstream defaults as first-run seed.
    settings=app/'settings'
    if settings.exists():
        require(settings.is_dir(),'Unexpected settings layout'); shutil.copytree(settings,defaults,dirs_exist_ok=True); shutil.rmtree(settings)
    for n in ('doublecmd.inf','doublecmd.xml'):
        p=app/n
        if p.exists():
            require(p.is_file(),'Unexpected config layout')
            if n.endswith('.xml'): shutil.copy2(p,defaults/n)
            p.unlink()
    marker=defaults/'doublecmd.inf'
    if marker.exists(): marker.unlink()
    shutil.copy2(src,other/src.name); shutil.copy2('launcher/Launcher.cs',other/'Launcher.cs'); shutil.copy2('launcher/Recovery.cs',other/'Recovery.cs'); shutil.copy2('scripts/compile.ps1',other/'compile.ps1'); shutil.copy2('docs/LICENSE-NOTICE.md',other/'LICENSE-NOTICE.md')
    (info/'Launcher').mkdir(); (info/'Launcher/DoubleCommanderPortable.ini').write_text('[Launch]\nProgramExecutable=DoubleCommander\\doublecmd.exe\nWaitForProgram=true\nDirectoryMoveOK=yes\nSupportsUNC=no\n',encoding='ascii')
    (info/'appinfo.ini').write_text(f'''[Format]\nType=PortableApps.comFormat\nVersion=3.9\n[Details]\nName=Double Commander Portable (VL)\nAppID={ID}\nPublisher=Double Commander Team and independent VL packaging\nHomepage=https://github.com/{UP}\nCategory=Utilities\nDescription=Dual-panel file manager\nLanguage=Multilingual\n[License]\nShareable=true\nOpenSource=true\nFreeware=true\nCommercialUse=true\n[Version]\nPackageVersion={pv}\nDisplayVersion={v}\n[Control]\nIcons=1\nStart={C['launcher']}\n''',encoding='utf-8')
    (info/MANIFEST).write_text(resource_manifest(app),encoding='utf-8')
    installer_config=preservation_config(app)
    (info/'installer.ini').write_text(installer_config,encoding='ascii')
    (other/'installer.ini').write_text(installer_config,encoding='ascii')
    # Maintenance-only shortcuts; the actual application still launches through the compiled EXE.
    for name,arg in [('Checkpoint-before-upgrade.cmd','--vl-checkpoint'),('Migrate-b1r3.cmd','--vl-migrate')]:
        (other/name).write_bytes(('@echo off\r\n"%~dp0..\\..\\DoubleCommanderPortable.exe" '+arg+'\r\n').encode('ascii'))
    helpfile=ROOT/'help.html'; repo=html.escape(os.getenv('GITHUB_REPOSITORY',''))
    if not helpfile.exists():helpfile.write_text(f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>Double Commander Portable (VL)</title></head><body><h1>Double Commander Portable (VL)</h1><p>Start DoubleCommanderPortable.exe. Close all Double Commander windows before upgrading. Back up the entire portable folder before updating. Use the root launcher, which checkpoints modified application resources under Data/Recovery. Run Other/Source/Checkpoint-before-upgrade.cmd after closing the application. For migration use Other/Source/Migrate-b1r3.cmd from a fresh b1r4 extraction. See the builder README for b1r3 migration. Prefer explicit Data paths where supported. Avoid optional Windows shell integration.</p><p><a href="https://github.com/{UP}">Upstream support</a> | <a href="https://github.com/{repo}/releases">Independent updates</a></p><p>Independent package; not certified by PortableApps.com.</p></body></html>',encoding='utf-8')
    compiler=run('powershell.exe','-NoProfile','-NonInteractive','-File','scripts/compile.ps1','-Root',str(ROOT)); pe(ROOT/C['launcher']);
    record={'app_id':ID,'upstream_version':v,'upstream_commit':commit,'builder_commit':os.getenv('GITHUB_SHA','local'),'revision':REV,'binary_asset':a['name'],'binary_sha256':bh,'source_asset':s['name'],'source_sha256':sh,'shared':json.loads((work/'shared.json').read_text()),'compiler':compiler,'runner':os.getenv('ImageVersion','unknown'),'python':sys.version,'mode':'PORTABLEAPPS','recovery_schema':1,'resource_manifest_sha256':sha(info/MANIFEST),'validation':'source-contract and PE checks; runtime smoke required'}
    write_json(other/'build.json',record); validate(ROOT); output('version',v)
def validate(root):
    require(root.name==ID,'Wrong root identity'); cfg=configparser.ConfigParser(interpolation=None);cfg.read(root/'App/AppInfo/appinfo.ini',encoding='utf-8'); require(cfg['Details']['AppID']==ID and cfg['Control']['Start']==C['launcher'],'Wrong metadata identity'); require(re.fullmatch(r'\d+\.\d+\.\d+\.\d+',cfg['Version']['PackageVersion']),'Invalid package version'); pe(root/C['launcher']); pe(root/'App/DoubleCommander/doublecmd.exe',0x8664); require((root/'help.html').is_file(),'OFFICIAL_HELP_MISSING'); h=(root/'help.html').read_text();require('<body' in h.lower(),'OFFICIAL_HELP_INVALID'); require((root/'App/AppInfo/appicon.ico').is_file(),'Missing icon'); require((root/'Data').is_dir() and not any((root/'Data').iterdir()),'Nonempty packaged Data prohibited')
    verify_recovery_staging(root); record=json.loads((root/'Other/Source/build.json').read_text()); require(record.get('recovery_schema')==1 and record.get('resource_manifest_sha256')==sha(root/'App/AppInfo'/MANIFEST),'Recovery provenance mismatch');require(record['app_id']==ID and record['mode']=='PORTABLEAPPS' and version(record['upstream_version']) and re.fullmatch('[a-f0-9]{40}',record['upstream_commit']),'Invalid build provenance'); validate_version_metadata(cfg,record['upstream_version']); require(re.fullmatch(r'[A-Za-z0-9_.-]+',record['source_asset']) and record['source_asset'] not in ('.','..'),'Unsafe source asset name'); require(sha(root/'Other/Source'/record['source_asset'])==record['source_sha256'],'Source integrity mismatch'); return record

def package():
    r=validate(ROOT); require(r.get('runtime_smoke')=='passed','Runtime smoke must pass before packaging'); v=r['upstream_version']; p=DIST/f"{ID}_{v}_{REV}_{r['builder_commit'][:12]}_x64.zip"; require(not p.exists(),'ZIP exists');
    with zipfile.ZipFile(p,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for item in sorted(ROOT.rglob('*')):
            arc=item.relative_to(ROOT.parent).as_posix(); z.write(item,arc)
    with zipfile.ZipFile(p) as z:require(z.testzip() is None,'ZIP integrity failure')
    output('version',v); output('build_revision',REV); output('identity',r['builder_commit'][:12]); print(p,sha(p))
def reuse(tag):
    require(re.fullmatch(r'portable-[A-Za-z0-9._-]+',tag),'Invalid release tag'); inbox=Path('work/inbox');inbox.mkdir(parents=True);DIST.mkdir(exist_ok=True)
    run('gh','release','download',tag,'--pattern',f'{ID}_*.zip','--pattern','SHA256SUMS.txt','--dir',str(inbox),timeout=300)
    zips=list(inbox.glob('*.zip'));require(len(zips)==1,'Expected exactly one validated PortableApps ZIP');p=zips[0]; lines=(inbox/'SHA256SUMS.txt').read_text().splitlines();require(f'{sha(p)}  {p.name}' in lines,'Release ZIP checksum mismatch');safe_extract(p,ROOT.parent);r=validate(ROOT); require(r.get('runtime_smoke')=='passed','Input ZIP lacks successful runtime smoke evidence');require(re.fullmatch(r'b\d+r\d+',r['revision']) and re.fullmatch(r'[a-f0-9]{40}',r['builder_commit']),'Invalid original build identity'); require(p.name==f"{ID}_{r['upstream_version']}_{r['revision']}_{r['builder_commit'][:12]}_x64.zip",'Original ZIP filename does not match provenance');output('version',r['upstream_version']);output('build_revision',r['revision']);output('identity',r['builder_commit'][:12]);

# The pinned shared packager adds these directories to output-dir. Its bundled
# NSIS may open File entries using unnormalized ..\.. paths. Count both forms,
# in UTF-16 code units, and leave margin below legacy MAX_PATH (260 incl. NUL).
OFFICIAL_PATH_BUDGET=240

def official_path_lengths(output_dir, relative):
    base=ntpath.join(str(output_dir),'_upb_work','official','isolated-source',ID)
    raw=ntpath.join(base,'Other','Source','..','..',str(relative).replace('/','\\'))
    units=lambda p:len(p.encode('utf-16-le'))//2
    return units(ntpath.normpath(raw)),units(raw)

def official_path_report(root, output_dir):
    entries=[]
    for item in root.rglob('*'):
        rel=item.relative_to(root)
        if rel.parts[0].lower()=='data': continue
        if item.is_file():
            # Prove the original staging file can be opened before invoking NSIS.
            with item.open('rb') as f: f.read(1)
        lengths=official_path_lengths(output_dir,rel.as_posix())
        entries.append((max(lengths),rel.as_posix(),lengths[0],lengths[1]))
    require(entries,'No payload entries for official path preflight')
    entries.sort(reverse=True)
    return {'output_dir':str(output_dir),'budget':OFFICIAL_PATH_BUDGET,
            'entry_count':len(entries),'max_path_units':entries[0][0],
            'longest':[{'path':e[1],'normalized':e[2],'unresolved':e[3]} for e in entries[:10]]}

def official_workspace():
    require(os.name=='nt','Official workspace requires a Windows runner')
    validate(ROOT)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    require(temp.is_dir(),'RUNNER_TEMP unavailable')
    # Each run receives a fresh directory; no existing user files are moved,
    # deleted, or overwritten. GitHub cleans RUNNER_TEMP on hosted runners.
    out=Path(tempfile.mkdtemp(prefix='dc-',dir=temp))
    report=official_path_report(ROOT,out)
    write_json(Path('work/official-paths.json'),report)
    print(json.dumps(report,indent=2))
    require(report['max_path_units']<=OFFICIAL_PATH_BUDGET,
            'OFFICIAL_PATH_TOO_LONG: use a shorter runner temporary directory or review upstream payload paths; see work/official-paths.json')
    output('output_dir',str(out))

def collect(engine,paths):
    DIST.mkdir(exist_ok=True); failures=[]; passed=[]
    for name,p,digest in paths:
        if engine not in (name,'both'): continue
        try:
            require(p and digest,'Missing requested installer output'); f=Path(p)
            require(f.is_file() and f.name.endswith('.paf.exe') and sha(f)==digest,'Installer hash mismatch');pe(f)
            meta=json.loads(Path(str(f)+'.json').read_text(encoding='utf-8-sig'))
            require(meta['app_id']==ID and meta['folder']==ID and meta['engine']==name and meta['sha256']==digest and meta['provenance']==('independent-nsis' if name=='custom-nsis' else 'official-3.9.26-source-compiled-bundled-nsis'),'Installer provenance mismatch')
            require(not (DIST/f.name).exists(),'Installer collision');shutil.copy2(f,DIST/f.name)
            for suffix in ('.json','.sha256'):
                side=Path(str(f)+suffix)
                if side.exists():shutil.copy2(side,DIST/side.name)
            passed.append(name)
        except Exception as ex:
            failures.append(f'{name}: {ex}')
    print('Validated installers:',passed,'; failures:',failures)
    require(not failures and len(passed)==(2 if engine=='both' else 1),'Incomplete installer output set: '+ '; '.join(failures))

def main():
    cmd=sys.argv[1]
    if cmd=='shared':Path('work').mkdir(exist_ok=True);shared()
    elif cmd=='build':build()
    elif cmd=='zip':package()
    elif cmd=='reuse':reuse(sys.argv[2])
    elif cmd=='official-workspace':official_workspace()
    elif cmd=='collect':collect(sys.argv[2],[('custom-nsis',os.getenv('CUSTOM_FILE',''),os.getenv('CUSTOM_SHA','')),('official',os.getenv('OFFICIAL_FILE',''),os.getenv('OFFICIAL_SHA',''))])
    else:raise RuntimeError('Unknown command')
if __name__=='__main__':main()
