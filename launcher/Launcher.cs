// Independent launcher. No registry edits, host harvesting, or elevation.
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Windows.Forms;
using System.Security.Cryptography;
using System.Linq;
using System.Threading;
class Launcher {
    static string Quote(string s) {
        var b=new StringBuilder("\""); int n=0;
        foreach(char c in s) { if(c=='\\') {n++;continue;} if(c=='\"') {b.Append('\\',n*2+1).Append(c);} else {b.Append('\\',n).Append(c);} n=0; }
        return b.Append('\\',n*2).Append('"').ToString();
    }
    static void SafeDir(string p) { Recovery.EnsureDir(p); }
    static void Seed(string from,string to) {
        Recovery.CheckPath(from); Recovery.CheckPath(to);
        if(!Directory.Exists(from)) return;
        foreach(var d in Directory.GetDirectories(from)) {if((File.GetAttributes(d)&FileAttributes.ReparsePoint)!=0) throw new IOException("Unsafe default data link"); var dest=Path.Combine(to,Path.GetFileName(d)); SafeDir(dest); Seed(d,dest);}
        foreach(var f in Directory.GetFiles(from)) { var dest=Path.Combine(to,Path.GetFileName(f)); if((File.GetAttributes(f)&FileAttributes.ReparsePoint)!=0) throw new IOException("Unsafe default data link"); if(!File.Exists(dest)) File.Copy(f,dest,false); }
    }
    static void NoRunningDC() {
        foreach(var p in Process.GetProcessesByName("doublecmd")) { p.Dispose(); throw new IOException("Close all running Double Commander windows first."); }
    }
    [STAThread] static int Main(string[] args) {
        try {
            string root=AppDomain.CurrentDomain.BaseDirectory;
            if((args.Length==1 || args.Length==3) && args[0]=="--vl-migrate") {
                NoRunningDC(); string installed, pristine;
                if(args.Length==3) { installed=args[1]; pristine=args[2]; }
                else {
                    using(var dialog=new FolderBrowserDialog()) {
                        dialog.Description="Select your existing b1r3 DoubleCommanderPortable.vl folder (back it up first)."; dialog.ShowNewFolderButton=false;
                        if(dialog.ShowDialog()!=DialogResult.OK) return 0; installed=dialog.SelectedPath;
                        dialog.Description="Select the untouched extraction of the EXACT original b1r3 ZIP."; dialog.SelectedPath="";
                        if(dialog.ShowDialog()!=DialogResult.OK) return 0; pristine=dialog.SelectedPath;
                    }
                }
                if(MessageBox.Show("Create a recovery checkpoint in the existing installation?\n"+installed+"\n\nUsing original package: "+pristine+"\nKeep a complete separate backup. No legacy App files will be deleted.","Double Commander Portable (VL)",MessageBoxButtons.OKCancel,MessageBoxIcon.Warning)!=DialogResult.OK) return 0;
                Recovery.ImportLegacy(installed,pristine);
                MessageBox.Show("Legacy resource checkpoint saved. Keep the full backup before upgrading.","Double Commander Portable (VL)"); return 0;
            }
            bool checkpointOnly=args.Length==1 && args[0]=="--vl-checkpoint";
            string app=Path.Combine(root,"App","DoubleCommander");
            string exe=Path.Combine(app,"doublecmd.exe");
            string data=Path.Combine(root,"Data"), profile=Path.Combine(data,"settings"), temp=Path.Combine(data,"temp");
            if(!File.Exists(exe)) throw new IOException("Missing Double Commander binary: "+exe);
            // Reject flags that could escape the profile or redirect to another instance.
            foreach(var a in (checkpointOnly?new string[0]:args)) { string s=a.ToLowerInvariant(); if(s.StartsWith("--") && s!="--no-splash" || s.StartsWith("-c")) throw new ArgumentException("This startup argument is reserved by the portable launcher: "+a); }
            SafeDir(data); SafeDir(profile); SafeDir(temp); SafeDir(Path.Combine(profile,"plugins"));
            Recovery.CheckPath(Path.Combine(data,"launcher.lock"));
            using(var guard=new FileStream(Path.Combine(data,"launcher.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)) {
                // If a launcher was killed, refuse to start another copy using its live profile.
                // Conservatively refuse other Double Commander instances rather than interfere with them.
                NoRunningDC();
                Recovery.CheckPath(exe);
                var recovery=new Recovery(app,data,Path.Combine(root,"App","AppInfo",Recovery.ManifestName));
                if(checkpointOnly) { recovery.CheckpointForUpgrade(); MessageBox.Show("Resource checkpoint saved in Data\\Recovery. Keep a complete backup before upgrading.","Double Commander Portable (VL)"); return 0; }
                int conflicts=recovery.Prepare();
                if(conflicts>0) MessageBox.Show(conflicts+" resource conflict(s) preserved in Data\\Recovery\\Conflicts. New bundled files were not overwritten. Review the saved files.","Double Commander Portable (VL)",MessageBoxButtons.OK,MessageBoxIcon.Warning);
                var seed=Path.Combine(root,"App","DefaultData","settings");
                Recovery.CheckPath(Path.Combine(data,".initialized")); if(!File.Exists(Path.Combine(data,".initialized"))) {Seed(seed,profile); File.WriteAllText(Path.Combine(data,".initialized"),"1");}
                string id; using(var sha=SHA256.Create()) {id=BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(root.ToUpperInvariant()))).Replace("-","").Substring(0,24);}
                var start=new ProcessStartInfo(exe); start.UseShellExecute=false; start.WorkingDirectory=app;
                start.Arguments=Quote("--config-dir="+profile)+" "+Quote("--servername=DCVL"+id)+" "+String.Join(" ",args.Select(Quote));
                start.EnvironmentVariables["TEMP"]=temp; start.EnvironmentVariables["TMP"]=temp;
                // Scope the watcher to the app's own resource tree. Dirty events only trigger
                // a checkpoint; they are not used as the authoritative data inventory.
                int dirty=0; string warning=null;
                using(var watcher=new FileSystemWatcher(app)) {
                    watcher.IncludeSubdirectories=true;
                    watcher.NotifyFilter=NotifyFilters.FileName|NotifyFilters.DirectoryName|NotifyFilters.LastWrite|NotifyFilters.Size;
                    watcher.Changed+=(o,e)=>Interlocked.Exchange(ref dirty,1);
                    watcher.Created+=(o,e)=>Interlocked.Exchange(ref dirty,1);
                    watcher.Deleted+=(o,e)=>Interlocked.Exchange(ref dirty,1);
                    watcher.Renamed+=(o,e)=>Interlocked.Exchange(ref dirty,1);
                    watcher.Error+=(o,e)=>Interlocked.Exchange(ref dirty,1);
                    watcher.EnableRaisingEvents=true;
                    using(var child=Process.Start(start)) {
                        if(child==null) throw new IOException("Application failed to start.");
                        while(!child.WaitForExit(30000)) {
                            if(Interlocked.Exchange(ref dirty,0)!=0) {
                                try { recovery.Checkpoint(); warning=null; }
                                catch(IOException ex) { warning=ex.Message; Interlocked.Exchange(ref dirty,1); }
                                catch(UnauthorizedAccessException ex) { warning=ex.Message; Interlocked.Exchange(ref dirty,1); }
                            }
                        }
                        watcher.EnableRaisingEvents=false;
                        // Always checkpoint after shutdown, even if notifications were lost.
                        // Failure leaves the old completed generation and the existing App intact.
                        try { recovery.Checkpoint(); }
                        catch(Exception ex) { throw new IOException("Resource checkpoint failed. DO NOT UPGRADE. Back up the entire portable folder and retry after closing all processes. "+(warning??"")+" "+ex.Message,ex); }
                        return child.ExitCode;
                    }
                }
            }
        } catch(Exception ex) { MessageBox.Show(ex.Message,"Double Commander Portable (VL)",MessageBoxButtons.OK,MessageBoxIcon.Error); return 1; }
    }
}
