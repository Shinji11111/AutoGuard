using System;
using System.Diagnostics;
using AutoGuard;

namespace AutoGuard {
    static class Mt5 { public static System.Collections.Generic.List<Process> Find(string path) { return new System.Collections.Generic.List<Process>(); } }
    static class Log { public static void Write(string text) { Console.WriteLine(text); } }
}
class AutoAlgoTests {
    sealed class Fake : AutoAlgo.Switch {
        public AutoAlgo.State Value; public int Changes,Reads; public bool Race,Reject;
        public AutoAlgo.State Read() { Reads++; if(Race && Reads==2) Value=AutoAlgo.State.On; return Value; }
        public void Enable() { Changes++; if(!Reject) Value=AutoAlgo.State.On; }
    }
    static void Check(bool ok,string name) { if(!ok) throw new Exception(name); Console.WriteLine("PASS "+name); }
    static void Main(string[] args) {
        if(args.Length>0 && args[0]=="--inspect") {
            foreach(var p in Process.GetProcessesByName("terminal64")) {
                if(!string.Equals(p.MainModule.FileName,@"C:\Program Files\MetaTrader 5\terminal64.exe",StringComparison.OrdinalIgnoreCase)) continue;
                var control=AutoAlgo.FindSwitch(p);
                var windows=System.Windows.Automation.AutomationElement.RootElement.FindAll(System.Windows.Automation.TreeScope.Children,new System.Windows.Automation.PropertyCondition(System.Windows.Automation.AutomationElement.ProcessIdProperty,p.Id));
                foreach(System.Windows.Automation.AutomationElement w in windows) {
                    Console.WriteLine("Window: "+w.Current.ClassName+" | "+w.Current.Name);
                    var elements=w.FindAll(System.Windows.Automation.TreeScope.Descendants,new System.Windows.Automation.PropertyCondition(System.Windows.Automation.AutomationElement.NameProperty,"Algo Trading"));
                    foreach(System.Windows.Automation.AutomationElement e in elements) Console.WriteLine("Control: "+e.Current.ControlType.ProgrammaticName+" | "+string.Join(",",Array.ConvertAll(e.GetSupportedPatterns(),x=>x.ProgrammaticName)));
                }
                Console.WriteLine("LIVE toolbar state: "+(control==null ? "missing" : control.Read().ToString()));
                if(control==null || control.Read()==AutoAlgo.State.Unknown) Environment.Exit(1);
            }
            return;
        }
        var f=new Fake {Value=AutoAlgo.State.On}; Check(AutoAlgo.EnsureOn(f)=="on" && f.Changes==0,"ON remains ON without toggling");
        f=new Fake {Value=AutoAlgo.State.Off}; Check(AutoAlgo.EnsureOn(f)=="restored" && f.Changes==1,"OFF restored once and confirmed");
        Check(AutoAlgo.EnsureOn(f)=="on" && f.Changes==1,"Repeated poll does not turn ON back OFF");
        f.Value=AutoAlgo.State.Off; Check(AutoAlgo.EnsureOn(f)=="restored" && f.Changes==2,"Account-change disable recovers again");
        foreach(var state in new[]{AutoAlgo.State.Unknown,AutoAlgo.State.Disabled}) {
            f=new Fake {Value=state}; Check(AutoAlgo.EnsureOn(f)=="unavailable" && f.Changes==0,"No blind toggle for "+state);
        }
        f=new Fake {Value=AutoAlgo.State.Off,Race=true}; Check(AutoAlgo.EnsureOn(f)=="changed" && f.Changes==0,"Concurrent enable detected before toggle");
        f=new Fake {Value=AutoAlgo.State.Off,Reject=true}; Check(AutoAlgo.EnsureOn(f)=="pending" && f.Value==AutoAlgo.State.Off,"Rejected change is not reported restored");
        f.Reject=false; Check(AutoAlgo.EnsureOn(f)=="restored" && f.Changes==2,"Rejected change retries and confirms");
    }
}
