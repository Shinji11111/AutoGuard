$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$ea=Get-Content (Join-Path $root 'src/ea/AutoGuard.mq5') -Raw
$begin=$ea.IndexOf('int NearestZone(')
$method=$ea.Substring($begin,$ea.IndexOf('void MergePlanZone(',$begin)-$begin)
$method=$method.Replace('int NearestZone(','static int NearestZone(').Replace('ArraySize(planZones)','planZones.Length').Replace('MathMax(','Math.Max(')
Add-Type -TypeDefinition @"
using System;
public static class BracketZonesFixture {
const double DBL_MAX=double.MaxValue;
struct PlanZone {public bool support;public double low,high;public PlanZone(double l,double h,bool s){low=l;high=h;support=s;}}
static PlanZone[] planZones;
$method
static void Check(bool ok,string name){if(!ok)throw new Exception(name);Console.WriteLine("PASS "+name);}
public static void Run(){
planZones=new[]{new PlanZone(100.01,100.05,false),new PlanZone(110,111,false),new PlanZone(98,99,true)};
Check(NearestZone(false,100,100.1)==0,"Bid resistance inside spread remains visible");
Check(NearestZone(true,100,100.1)==2,"Nearest support uses Bid chart coordinates");
planZones=new[]{new PlanZone(99.9,100.05,false),new PlanZone(110,111,false)};
Check(NearestZone(false,100,100.1)==0,"Containing Bid resistance remains visible");
planZones=new[]{new PlanZone(90,91,false),new PlanZone(110,111,true)};
Check(NearestZone(false,100,100.1)==-1&&NearestZone(true,100,100.1)==-1,"Zones entirely beyond their invalid side are excluded");
planZones=new PlanZone[0];
Check(NearestZone(false,100,100.1)==-1,"Cleared symbol or timeframe zones cannot leak into brackets");
}
}
"@
[BracketZonesFixture]::Run()
