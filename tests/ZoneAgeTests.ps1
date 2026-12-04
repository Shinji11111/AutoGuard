$ErrorActionPreference='Stop'
# Execute the real merge function to verify recency survives transitive unions.
$root=Split-Path -Parent $PSScriptRoot
$ea=Get-Content -LiteralPath (Join-Path $root 'src\ea\AutoGuard.mq5') -Raw
$begin=$ea.IndexOf('void MergePlanZone(')
$end=$ea.IndexOf('#include "Patterns.mqh"',$begin)
$method=$ea.Substring($begin,$end-$begin).Replace('void MergePlanZone(','static void MergePlanZone(')
$method=$method.Replace('datetime','long').Replace('ArraySize(planZones)','planZones.Length').Replace('ArrayResize(planZones,','Array.Resize(ref planZones,').Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(')
$code=@"
using System;
public static class ZoneAgeTests {
struct PlanZone { public double low,high; public bool support,shoulder; public int smc,liquidityTouches; public double liquidityVolume; public long formed; }
static PlanZone[] planZones=new PlanZone[0];
$method
static void Check(bool ok,string name) { if(!ok) throw new Exception(name); Console.WriteLine("PASS "+name); }
public static void Run() {
MergePlanZone(90,92,true,false,1,100);
MergePlanZone(94,96,true,true,2,300);
MergePlanZone(91,95,true,false,4,200);
Check(planZones.Length==1,"transitive union retains one interval");
Check(planZones[0].low==90 && planZones[0].high==96,"age metadata preserves price boundaries");
Check(planZones[0].formed==300,"merged zone uses newest contributing confirmation");
Check(planZones[0].smc==7 && planZones[0].shoulder,"source badges survive age propagation");
MergePlanZone(91,92,true,false,0,50);
Check(planZones[0].formed==300,"older contributor cannot make a fresh zone look old");
MergePlanZone(120,122,false,false,0,500);
Check(planZones.Length==2 && planZones[1].formed==500,"support and resistance ages stay separate");
MergePlanZone(80,81,true,false,0,700);
Check(planZones[2].formed==700 && planZones[0].formed==300,"farther zone can be newer than nearest zone");
MergePlanZone(90,91,true,false,0,800);
Check(planZones[planZones.Length-1].formed==800,"removal and append retain newest age");
MergePlanZone(90,93,true,false,8,900,3,40);
MergePlanZone(92,94,true,false,8,950,2,25);
Check(planZones[planZones.Length-1].liquidityTouches==5 && planZones[planZones.Length-1].liquidityVolume==65,"swing touch and volume totals survive transitive merge once");
}
}
"@
Add-Type -TypeDefinition $code
[ZoneAgeTests]::Run()
