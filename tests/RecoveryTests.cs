// Executed on the Windows runner against the real recovery implementation.
using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Text;
class RecoveryTests {
    static void Need(bool x,string msg) { if(!x) throw new Exception(msg); }
    static void Put(string path,string contents) { Directory.CreateDirectory(Path.GetDirectoryName(path)); File.WriteAllText(path,contents); }
    static void Baseline(string app,string manifest) {
        var rows=new List<string>();
        foreach(var d in Directory.GetDirectories(app,"*",SearchOption.AllDirectories)) rows.Add("D\t"+d.Substring(app.Length+1).Replace('\\','/'));
        foreach(var f in Directory.GetFiles(app,"*",SearchOption.AllDirectories)) rows.Add(Recovery.Hash(f)+"\t"+f.Substring(app.Length+1).Replace('\\','/'));
        File.WriteAllLines(manifest,rows.OrderBy(x=>x.Split('\t')[1],StringComparer.OrdinalIgnoreCase),new UTF8Encoding(false));
    }
    static void ReplaceTree(string app) { Directory.Delete(app,true); Directory.CreateDirectory(app); }
    static int Main() {
        string root=Path.Combine(Path.GetTempPath(),"dc-recovery-test-"+Guid.NewGuid().ToString("N")); Directory.CreateDirectory(root);
        try {
            string app=Path.Combine(root,"App"), data=Path.Combine(root,"Data"), manifest=Path.Combine(root,"manifest.tsv");
            string exe=Path.Combine(app,"doublecmd.exe"), old=Path.Combine(app,"plugins","old.dll"), setting=Path.Combine(app,"plugins","setting.ini"), user=Path.Combine(app,"plugins","user.wfx64"), empty=Path.Combine(app,"unknown","empty","nested");
            Put(exe,"exe-v1"); Put(old,"old"); Put(setting,"default"); Baseline(app,manifest);
            var r=new Recovery(app,data,manifest); Need(r.Prepare()==0,"initial checkpoint");
            Put(user,"user plugin"); Put(setting,"user setting"); Directory.CreateDirectory(empty); r.Checkpoint();
            // Interrupted generation: no commit marker, therefore ignored.
            Directory.CreateDirectory(Path.Combine(data,"Recovery","history",Guid.NewGuid().ToString("N")));
            ReplaceTree(app); Put(exe,"exe-v1"); Put(old,"old"); Put(setting,"default");
            r=new Recovery(app,data,manifest); Need(r.Prepare()==0,"same-build restore");
            Need(File.ReadAllText(user)=="user plugin"&&File.ReadAllText(setting)=="user setting"&&Directory.Exists(empty),"files and nested empty directories restored");
            // Simulate an official preserve upgrade, where an obsolete bundled plugin survives.
            string fresh=Path.Combine(root,"fresh"); Put(Path.Combine(fresh,"doublecmd.exe"),"exe-v2"); Put(Path.Combine(fresh,"plugins","setting.ini"),"new upstream"); Baseline(fresh,manifest);
            Put(exe,"exe-v2"); Put(setting,"new upstream");
            r=new Recovery(app,data,manifest); Need(r.Prepare()>0,"changed upstream conflict detected");
            Need(!File.Exists(old),"unchanged retired bundled file removed");
            Need(File.ReadAllText(setting)=="new upstream"&&File.ReadAllText(user)=="user plugin"&&Directory.Exists(empty),"new defaults and user additions survive");
            Need(Directory.GetFiles(Path.Combine(data,"Recovery","Conflicts"),"saved-file",SearchOption.AllDirectories).Any(f=>File.ReadAllText(f)=="user setting"),"conflict content retained");
            // Deliberately deleting a user resource while running is recorded on exit.
            File.Delete(user); r.Checkpoint(); r=new Recovery(app,data,manifest); r.Prepare(); Need(!File.Exists(user),"deleted user resource not resurrected");
            // A locked resource must not commit an incomplete checkpoint.
            Put(user,"new data"); int before=Directory.GetFiles(Path.Combine(data,"Recovery","history"),"*.commit").Length;
            using(var lockFile=new FileStream(user,FileMode.Open,FileAccess.ReadWrite,FileShare.None)) {
                bool failed=false; try { r.Checkpoint(); } catch(IOException) { failed=true; } Need(failed,"locked source rejected");
            }
            Need(Directory.GetFiles(Path.Combine(data,"Recovery","history"),"*.commit").Length==before,"last complete generation retained");
            r.Checkpoint(); Console.WriteLine("Recovery fixture tests passed: checkpoints, empty directories, same-build replacement, conflicts, retired binaries, deletion, interrupted generation, locked files.");
            return 0;
        } finally { Directory.Delete(root,true); }
    }
}
