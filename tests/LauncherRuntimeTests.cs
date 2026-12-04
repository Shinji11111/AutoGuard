using System;
using System.Diagnostics;
using System.Reflection;
using AutoGuard;

class LauncherRuntimeTests
{
    static void Main()
    {
        MethodInfo run = typeof(Tracker).GetMethod("RunPy", BindingFlags.NonPublic | BindingFlags.Static);
        object[] args = { "-c \"import time; print('started', flush=True); time.sleep(10)\"", 300, -1, "" };
        var watch = Stopwatch.StartNew();
        bool started = (bool)run.Invoke(null, args);
        if (!started || (int)args[2] != -1 || watch.ElapsedMilliseconds > 5000)
            throw new Exception("Python probe did not respect its timeout");
        Console.WriteLine("PASS Python probe timeout does not wait for stdout EOF");
        args = new object[] { "-c \"print('complete')\"", 5000, -1, "" };
        if (!(bool)run.Invoke(null, args) || (int)args[2] != 0 || !((string)args[3]).Contains("complete"))
            throw new Exception("Completed Python probe lost its output");
        Console.WriteLine("PASS completed Python probe retains output and exit code");
    }
}
