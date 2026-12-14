// Independent launcher. No registry edits, host harvesting, or elevation.
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Windows.Forms;
using System.Security.Cryptography;
using System.Linq;
class Launcher {
    static string Quote(string s) {
        var b=new StringBuilder("\""); int n=0;
        foreach(char c in s) { if(c=='\\') {n++;continue;} if(c=='\"') {b.Append('\\',n*2+1).Append(c);} else {b.Append('\\',n).Append(c);} n=0; }
        return b.Append('\\',n*2).Append('"').ToString();
    }
    static void SafeDir(string p) { Directory.CreateDirectory(p); if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0) throw new IOException("Reparse point not supported: "+p); }
    static void Seed(string from,string to) {
        if(!Directory.Exists(from)) return;
        foreach(var d in Directory.GetDirectories(from)) {if((File.GetAttributes(d)&FileAttributes.ReparsePoint)!=0) throw new IOException("Unsafe default data link"); var dest=Path.Combine(to,Path.GetFileName(d)); SafeDir(dest); Seed(d,dest);}
        foreach(var f in Directory.GetFiles(from)) { var dest=Path.Combine(to,Path.GetFileName(f)); if((File.GetAttributes(f)&FileAttributes.ReparsePoint)!=0) throw new IOException("Unsafe default data link"); if(!File.Exists(dest)) File.Copy(f,dest,false); }
    }
    [STAThread] static int Main(string[] args) {
        try {
            string root=AppDomain.CurrentDomain.BaseDirectory;
            string app=Path.Combine(root,"App","DoubleCommander");
            string exe=Path.Combine(app,"doublecmd.exe");
            string data=Path.Combine(root,"Data"), profile=Path.Combine(data,"settings"), temp=Path.Combine(data,"temp");
            if(!File.Exists(exe)) throw new IOException("Missing Double Commander binary: "+exe);
            // Reject flags that could escape the profile or redirect to another instance.
            foreach(var a in args) { string s=a.ToLowerInvariant(); if(s.StartsWith("--") && s!="--no-splash" || s.StartsWith("-c")) throw new ArgumentException("This startup argument is reserved by the portable launcher: "+a); }
            SafeDir(data); SafeDir(profile); SafeDir(temp); SafeDir(Path.Combine(profile,"plugins"));
            using(var guard=new FileStream(Path.Combine(data,"launcher.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)) {
                // If a launcher was killed, refuse to start another copy using its live profile.
                // Conservatively refuse other Double Commander instances rather than interfere with them.
                foreach(var p in Process.GetProcessesByName("doublecmd")) {p.Dispose(); throw new IOException("Close all running Double Commander windows before launching this package.");}
                var seed=Path.Combine(root,"App","DefaultData","settings");
                if(!File.Exists(Path.Combine(data,".initialized"))) {Seed(seed,profile); File.WriteAllText(Path.Combine(data,".initialized"),"1");}
                string id; using(var sha=SHA256.Create()) {id=BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(root.ToUpperInvariant()))).Replace("-","").Substring(0,24);}
                var start=new ProcessStartInfo(exe); start.UseShellExecute=false; start.WorkingDirectory=app;
                start.Arguments=Quote("--config-dir="+profile)+" "+Quote("--servername=DCVL"+id)+" "+String.Join(" ",args.Select(Quote));
                start.EnvironmentVariables["TEMP"]=temp; start.EnvironmentVariables["TMP"]=temp;
                using(var child=Process.Start(start)) {if(child==null) throw new IOException("Application failed to start."); child.WaitForExit(); return child.ExitCode;}
            }
        } catch(Exception ex) { MessageBox.Show(ex.Message,"Double Commander Portable (VL)",MessageBoxButtons.OK,MessageBoxIcon.Error); return 1; }
    }
}
