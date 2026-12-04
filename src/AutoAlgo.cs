using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Windows.Automation;

namespace AutoGuard
{
    // User-authorized terminal-wide permission recovery. Never submits an order.
    static class AutoAlgo
    {
        internal enum State { Unknown, Disabled, Off, On }
        internal interface Switch { State Read(); void Enable(); }
        internal static string EnsureOn(Switch control)
        {
            State state=control.Read();
            if(state==State.On) return "on";
            if(state!=State.Off) return "unavailable";
            // Re-read immediately before a toggle: do not toggle an already ON control.
            if(control.Read()!=State.Off) return "changed";
            control.Enable();
            return control.Read()==State.On ? "restored" : "pending";
        }

        sealed class ToolbarSwitch : Switch
        {
            readonly AutomationElement element;
            public ToolbarSwitch(AutomationElement value) { element=value; }
            public State Read()
            {
                if(!element.Current.IsEnabled) return State.Disabled;
                object value;
                if(element.TryGetCurrentPattern(TogglePattern.Pattern,out value)) {
                    ToggleState state=((TogglePattern)value).Current.ToggleState;
                    return state==ToggleState.On ? State.On : state==ToggleState.Off ? State.Off : State.Unknown;
                }
                return State.Unknown;
            }
            public void Enable()
            {
                object value;
                if(element.TryGetCurrentPattern(TogglePattern.Pattern,out value)) ((TogglePattern)value).Toggle();
            }
        }

        internal static Switch FindSwitch(Process process)
        {
            // MainWindowHandle can point at a tooltip or disappear while minimized.
            var windows=AutomationElement.RootElement.FindAll(TreeScope.Children,new AndCondition(
                new PropertyCondition(AutomationElement.ProcessIdProperty,process.Id),
                new PropertyCondition(AutomationElement.ClassNameProperty,"MetaQuotes::MetaTrader::5.00")));
            if(windows.Count!=1) return null;
            var root=windows[0];
            var controls=root.FindAll(TreeScope.Descendants,new AndCondition(
                new PropertyCondition(AutomationElement.NameProperty,"Algo Trading"),
                new OrCondition(new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.CheckBox),
                    new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Button))));
            if(controls.Count!=1 || controls[0].Current.ProcessId!=process.Id) return null;
            return new ToolbarSwitch(controls[0]);
        }

        static int busy;
        static DateTime lastPass=DateTime.MinValue;
        static readonly Dictionary<int,string> reported=new Dictionary<int,string>();
        internal static void Maintain(string terminalPath)
        {
            // An empty configured path must never become a wildcard over all MT5 terminals.
            if(string.IsNullOrEmpty(terminalPath) || DateTime.UtcNow-lastPass<TimeSpan.FromSeconds(3) ||
                Interlocked.CompareExchange(ref busy,1,0)!=0) return;
            lastPass=DateTime.UtcNow;
            ThreadPool.QueueUserWorkItem(delegate {
                try {
                    var live=new HashSet<int>();
                    foreach(var process in Mt5.Find(terminalPath)) using(process) {
                        live.Add(process.Id);
                        string result;
                        try {
                            var control=FindSwitch(process);
                            result=control==null ? "unavailable" : EnsureOn(control);
                        } catch(Exception ex) { result="unavailable: "+ex.Message; }
                        string previous;
                        if(!reported.TryGetValue(process.Id,out previous) || previous!=result) {
                            if(result=="restored") Log.Write("Auto Algo ON: restored MT5 Algo Trading for the configured terminal (including account changes). Manual review still required.");
                            else if(result=="on" && (previous=="pending" || (previous!=null && previous.StartsWith("unavailable")))) Log.Write("Auto Algo ON: MT5 permission confirmed enabled.");
                            else if(result!="on" && result!="changed") Log.Write("Auto Algo ON: "+result+"; retrying. Check MT5 / EA / broker permissions. No orders submitted by recovery.");
                            reported[process.Id]=result;
                        }
                    }
                    foreach(int id in new List<int>(reported.Keys)) if(!live.Contains(id)) reported.Remove(id);
                } catch(Exception ex) { Log.Write("Auto Algo ON recovery: "+ex.Message); }
                finally { Interlocked.Exchange(ref busy,0); }
            });
        }
    }
}
