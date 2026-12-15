// Application-directory-only recovery. C# 5 / .NET Framework 4.x compatible.
// No host harvesting, registry writes, junctions, or background service.
using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;

internal sealed class Recovery {
    internal const string ManifestName = "upstream-files.tsv";
    internal const string Dir = "D";
    readonly string app, store, blobs, history;
    readonly SortedDictionary<string,string> baseline;
    readonly string baselineId;
    static readonly StringComparer CI = StringComparer.OrdinalIgnoreCase;
    static readonly UTF8Encoding UTF8 = new UTF8Encoding(false, true);
    internal sealed class Entry { public string Path, Base, Value; }
    internal Recovery(string appPath, string dataPath, string manifest) {
        app = Path.GetFullPath(appPath); store = Path.Combine(dataPath,"Recovery");
        EnsureDir(app); EnsureDir(dataPath); EnsureDir(store);
        blobs=Path.Combine(store,"objects"); history=Path.Combine(store,"history");
        EnsureDir(blobs); EnsureDir(history);
        CheckPath(manifest); baseline=ReadTree(manifest); baselineId=Hash(manifest);
        if(!baseline.ContainsKey("doublecmd.exe") || Hash(Under(app,"doublecmd.exe"))!=baseline["doublecmd.exe"])
            throw new IOException("Main executable does not match the upstream manifest. Restore the verified application payload before launching.");
    }
    internal static void CheckPath(string p) {
        string q=Path.GetFullPath(p);
        while(!String.IsNullOrEmpty(q)) {
            if(File.Exists(q)||Directory.Exists(q)) {
                if((File.GetAttributes(q)&FileAttributes.ReparsePoint)!=0) throw new IOException("Reparse point not supported: "+q);
            }
            string parent=Path.GetDirectoryName(q); if(parent==q) break; q=parent;
        }
    }
    internal static void EnsureDir(string p) { CheckPath(p); Directory.CreateDirectory(p); CheckPath(p); }
    static string Relative(string s) {
        if(String.IsNullOrEmpty(s)||s.IndexOf('\\')>=0||s.IndexOf(':')>=0||s.IndexOf('\t')>=0||s.IndexOf('\n')>=0||s.IndexOf('\r')>=0||Path.IsPathRooted(s)) throw new IOException("Unsafe recovery path: "+s);
        foreach(var n in s.Split('/')) {
            if(n.Length==0||n=="."||n==".."||n.EndsWith(".")||n.EndsWith(" ")||n.IndexOfAny(Path.GetInvalidFileNameChars())>=0) throw new IOException("Unsafe recovery component: "+s);
            string device=n.Split('.')[0].ToUpperInvariant();
            if(device=="CON"||device=="PRN"||device=="AUX"||device=="NUL"||(device.Length==4 && (device.StartsWith("COM")||device.StartsWith("LPT")) && device[3]>='1'&&device[3]<='9')) throw new IOException("Reserved recovery path: "+s);
        } return s;
    }
    static string Under(string root,string rel) {
        string dest=Path.Combine(root,Relative(rel).Replace('/',Path.DirectorySeparatorChar)); CheckPath(dest); return dest;
    }
    internal static string Hash(string p) { CheckPath(p); using(var f=new FileStream(p,FileMode.Open,FileAccess.Read,FileShare.Read)) using(var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(f)).Replace("-","").ToLowerInvariant(); }
    static bool ValidHash(string s) { return s.Length==64 && s.All(c=>(c>='0'&&c<='9')||(c>='a'&&c<='f')); }
    static void CheckValue(string s,bool absent) { if(s!=Dir && !(absent&&s=="") && !ValidHash(s)) throw new IOException("Invalid recovery manifest value"); }
    static SortedDictionary<string,string> ReadTree(string p) {
        var result=new SortedDictionary<string,string>(CI); CheckPath(p);
        foreach(var line in File.ReadAllLines(p,UTF8)) {
            var a=line.Split('\t'); if(a.Length!=2) throw new IOException("Invalid upstream manifest row"); CheckValue(a[0],false); result.Add(Relative(a[1]),a[0]);
        } return result;
    }
    static string Get(IDictionary<string,string> map,string k) { string v; return map.TryGetValue(k,out v)?v:""; }
    static SortedDictionary<string,string> Scan(string root) {
        var result=new SortedDictionary<string,string>(CI); Walk(root,root,result); return result;
    }
    static void Walk(string root,string path,SortedDictionary<string,string> result) {
        CheckPath(path);
        foreach(var p in Directory.GetFileSystemEntries(path)) {
            CheckPath(p); string rel=Relative(p.Substring(root.TrimEnd(Path.DirectorySeparatorChar).Length+1).Replace(Path.DirectorySeparatorChar,'/'));
            if(Directory.Exists(p)) { result.Add(rel,Dir); Walk(root,p,result); }
            else result.Add(rel,Hash(p));
        }
    }
    string ObjectPath(string digest) { if(!ValidHash(digest)) throw new IOException("Invalid object hash"); return Under(blobs,digest); }
    void SaveObject(string source,string digest) {
        if(digest==Dir) return;
        string dest=ObjectPath(digest);
        if(File.Exists(dest)) { if(Hash(dest)!=digest) throw new IOException("Recovery object is corrupt: "+dest); return; }
        string tmp=dest+"."+Guid.NewGuid().ToString("N")+".tmp";
        try {
            File.Copy(source,tmp,false); if(Hash(tmp)!=digest) throw new IOException("File changed during recovery checkpoint: "+source);
            File.Move(tmp,dest);
        } finally { if(File.Exists(tmp)) File.Delete(tmp); }
    }
    static string Line(Entry e) { return e.Base+"\t"+e.Value+"\t"+e.Path; }
    static List<Entry> ReadEntries(string p) {
        CheckPath(p); var result=new List<Entry>(); var seen=new HashSet<string>(CI);
        if(!File.Exists(p)) return result;
        foreach(var line in File.ReadAllLines(p,UTF8)) {
            var a=line.Split('\t'); if(a.Length!=3) throw new IOException("Invalid recovery row"); CheckValue(a[0],true); CheckValue(a[1],false);
            string rel=Relative(a[2]); if(!seen.Add(rel)) throw new IOException("Duplicate recovery row: "+rel); result.Add(new Entry {Path=rel,Base=a[0],Value=a[1]});
        } return result;
    }
    static void WriteNew(string p,IEnumerable<string> rows) {
        CheckPath(p); using(var f=new FileStream(p,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
            using(var w=new StreamWriter(f,UTF8,4096,true)) { foreach(var row in rows) w.WriteLine(row); w.Flush(); } f.Flush(true);
        }
    }
    // An immutable commit marker is renamed into place last. No ReplaceFile requirement
    // for the journal pointer (portable drives may use FAT/exFAT).
    string Latest() {
        var commits=Directory.GetFiles(history,"*.commit").OrderByDescending(p=>Path.GetFileName(p),StringComparer.Ordinal).ToArray();
        if(commits.Length==0) return null;
        string commitMarkerPath=commits[0]; CheckPath(commitMarkerPath); string id=File.ReadAllText(commitMarkerPath,UTF8).Trim();
        Guid g; if(!Guid.TryParseExact(id,"N",out g)) throw new IOException("Invalid recovery pointer");
        string gen=Under(history,id); if(!Directory.Exists(gen)) throw new IOException("Recovery generation missing: "+gen); return gen;
    }
    void Commit(List<Entry> entries) {
        string prior=Latest();
        if(prior!=null && File.ReadAllText(Under(prior,"baseline-id.txt"),UTF8).Trim()==baselineId && ReadEntries(Under(prior,"overlay.tsv")).Select(Line).SequenceEqual(entries.Select(Line))) return;
        string id=Guid.NewGuid().ToString("N"), gen=Under(history,id); EnsureDir(gen);
        WriteNew(Under(gen,"overlay.tsv"),entries.Select(Line));
        WriteNew(Under(gen,"baseline.tsv"),baseline.Select(kv=>kv.Value+"\t"+kv.Key));
        WriteNew(Under(gen,"baseline-id.txt"),new[]{baselineId});
        long seq=0;
        foreach(var marker in Directory.GetFiles(history,"*.commit")) {
            long n; if(!Int64.TryParse(Path.GetFileNameWithoutExtension(marker),out n)||n<1) throw new IOException("Invalid recovery sequence"); seq=Math.Max(seq,n);
        }
        string ptr=Under(history,checked(seq+1).ToString("D20")+".commit"), tmp=ptr+"."+id+".tmp";
        WriteNew(tmp,new[]{id}); File.Move(tmp,ptr);
    }
    internal void CheckpointForUpgrade() {
        string prior=Latest();
        if(prior!=null && File.ReadAllText(Under(prior,"baseline-id.txt"),UTF8).Trim()!=baselineId)
            throw new IOException("First launch the new package to restore previous recovery data, then close it normally before checkpointing.");
        Checkpoint();
    }
    static bool Executable(string p) {
        string e=Path.GetExtension(p).ToLowerInvariant(); return new[]{".exe",".dll",".sys",".ocx",".com",".scr",".cpl",".wfx",".wfx64",".wcx",".wcx64",".wlx",".wlx64",".wdx",".wdx64"}.Contains(e);
    }
    void Archive(Entry e,string reason) {
        // Content objects are immutable and deduplicated. Record conflicts separately, never overwrite a file with them.
        string dir=Path.Combine(store,"Conflicts"); EnsureDir(dir);
        string id=Guid.NewGuid().ToString("N"), dst=Under(dir,id); EnsureDir(dst);
        WriteNew(Under(dst,"reason.txt"),new[]{reason,e.Path,"Original upstream: "+e.Base,"Saved value: "+e.Value});
        if(e.Value==Dir) EnsureDir(Under(dst,"empty-directory"));
        else { string obj=ObjectPath(e.Value); if(Hash(obj)!=e.Value) throw new IOException("Corrupt conflict object"); File.Copy(obj,Under(dst,"saved-file"),false); if(Hash(Under(dst,"saved-file"))!=e.Value) throw new IOException("Conflict copy verification failed"); }
    }
    internal void Checkpoint() {
        var current=Scan(app); var entries=new List<Entry>();
        foreach(var kv in current) {
            string original=Get(baseline,kv.Key); if(original==kv.Value) continue;
            var e=new Entry {Path=kv.Key,Base=original,Value=kv.Value}; SaveObject(Under(app,e.Path),e.Value); entries.Add(e);
        }
        Commit(entries);
    }
    internal int Prepare() {
        string prior=Latest(); if(prior==null) { Checkpoint(); return 0; }
        var saved=ReadEntries(Under(prior,"overlay.tsv")); var old=ReadTree(Under(prior,"baseline.tsv")); var current=Scan(app); int conflicts=0;
        bool upgraded=File.ReadAllText(Under(prior,"baseline-id.txt"),UTF8).Trim()!=baselineId;
        // Remove only exact, unchanged retired upstream files left by official preservation or a ZIP merge.
        // Never remove unknown or modified files. Empty retired upstream directories are removed only if empty.
        if(upgraded) {
            // A changed upstream file must actually be present before we restore user data.
            // If a preserve rule prevented it being installed, fail closed; don't run stale code.
            foreach(var kv in baseline.Where(kv=>kv.Value!=Dir && (Executable(kv.Key)||Get(old,kv.Key)!=kv.Value))) {
                if(Get(current,kv.Key)!=kv.Value) throw new IOException("New upstream file differs from its manifest: "+kv.Key+". Back up the whole installation, deploy a clean new App payload, then launch again.");
            }
            foreach(var kv in old.Where(kv=>kv.Value!=Dir && Get(baseline,kv.Key)=="" && Get(current,kv.Key)==kv.Value)) {
                string p=Under(app,kv.Key); if(Hash(p)==kv.Value) { File.Delete(p); current.Remove(kv.Key); }
            }
            foreach(var kv in old.Where(kv=>kv.Value!=Dir && Get(baseline,kv.Key)=="" && Get(current,kv.Key)!="" && Get(current,kv.Key)!=Dir).ToArray()) {
                string value=Get(current,kv.Key), p=Under(app,kv.Key);
                var e=new Entry {Path=kv.Key,Base=kv.Value,Value=value};
                SaveObject(p,value); Archive(e,"Modified retired upstream file; preserved before removal from replaceable App.");
                if(Hash(p)!=value) throw new IOException("Retired resource changed during recovery");
                File.Delete(p); current.Remove(kv.Key); conflicts++;
            }
            foreach(var kv in old.Where(kv=>kv.Value==Dir && Get(baseline,kv.Key)=="" && Get(current,kv.Key)==Dir).OrderByDescending(kv=>kv.Key.Length)) {
                string p=Under(app,kv.Key); if(!Directory.EnumerateFileSystemEntries(p).Any()) { Directory.Delete(p,false); current.Remove(kv.Key); }
            }
        }
        foreach(var e in saved.OrderBy(e=>e.Path.Count(c=>c=='/')).ThenBy(e=>e.Value==Dir?0:1)) {
            if(e.Value!=Dir && Hash(ObjectPath(e.Value))!=e.Value) throw new IOException("Recovery object missing or corrupt: "+e.Path);
            string now=Get(current,e.Path), next=Get(baseline,e.Path);
            if(now==e.Value && (!upgraded||next==e.Base||e.Base==""&&next=="")) continue;
            // Never overwrite modified current content, new upstream content or modified bundled executables.
            if(next!=e.Base || (e.Base!="" && Executable(e.Path)) || (now!="" && now!=next)) {
                Archive(e,"Upgrade/restore conflict. Current application content was not overwritten."); conflicts++; continue;
            }
            string dest=Under(app,e.Path);
            string parent=Path.GetDirectoryName(dest); bool blocked=false;
            while(!CI.Equals(parent,app)) { if(File.Exists(parent)) { blocked=true; break; } parent=Path.GetDirectoryName(parent); }
            if(blocked) { Archive(e,"Parent path occupied by a file"); conflicts++; continue; }
            if(e.Value==Dir) {
                if(File.Exists(dest)) { Archive(e,"File occupies directory path"); conflicts++; continue; }
                EnsureDir(dest); current[e.Path]=Dir; continue;
            }
            if(Directory.Exists(dest)) { Archive(e,"Directory occupies file path"); conflicts++; continue; }
            EnsureDir(Path.GetDirectoryName(dest));
            string tmp=dest+".vl-"+Guid.NewGuid().ToString("N")+".tmp";
            try {
                File.Copy(ObjectPath(e.Value),tmp,false); if(Hash(tmp)!=e.Value) throw new IOException("Restore verification failed");
                if(File.Exists(dest)) { if(Hash(dest)!=next) throw new IOException("Restore destination changed"); File.Replace(tmp,dest,null); }
                else File.Move(tmp,dest);
                current[e.Path]=e.Value;
            } finally { if(File.Exists(tmp)) File.Delete(tmp); }
        }
        Checkpoint(); return conflicts;
    }
    // Legacy migration: exact old pristine application tree is required. No changes to legacy App.
    internal static void ImportLegacy(string installed,string pristine) {
        installed=Path.GetFullPath(installed); pristine=Path.GetFullPath(pristine);
        if(CI.Equals(installed.TrimEnd('\\'),pristine.TrimEnd('\\'))) throw new IOException("Select distinct installed and pristine folders");
        foreach(var root in new[]{installed,pristine}) {
            string info=Path.Combine(root,"App","AppInfo","appinfo.ini"); CheckPath(info);
            if(!File.ReadAllLines(info).Any(s=>s.Trim().Equals("AppID=DoubleCommanderPortable.vl",StringComparison.OrdinalIgnoreCase))) throw new IOException("Not an independent VL package: "+root);
        }
        string oldRecord=Path.Combine(installed,"Other","Source","build.json"), pristineRecord=Path.Combine(pristine,"Other","Source","build.json");
        if(Hash(oldRecord)!=Hash(pristineRecord)) throw new IOException("Pristine ZIP must be the exact original b1r3 build (build.json differs)");
        string data=Path.Combine(installed,"Data"), app=Path.Combine(installed,"App","DoubleCommander"), clean=Path.Combine(pristine,"App","DoubleCommander");
        EnsureDir(data); string lockPath=Path.Combine(data,"launcher.lock"); CheckPath(lockPath);
        using(var guard=new FileStream(lockPath,FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)) {
            string store=Path.Combine(data,"Recovery"); EnsureDir(store);
            if(Directory.Exists(Path.Combine(store,"history")) && Directory.GetFiles(Path.Combine(store,"history"),"*.commit").Length>0) throw new IOException("Recovery already initialized. Do not overwrite an existing checkpoint.");
            string manifest=Path.Combine(store,"legacy-baseline-"+Guid.NewGuid().ToString("N")+".tsv");
            WriteNew(manifest,Scan(clean).Select(kv=>kv.Value+"\t"+kv.Key));
            var r=new Recovery(app,data,manifest); r.Checkpoint();
        }
    }
}
