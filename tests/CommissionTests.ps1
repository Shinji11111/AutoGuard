$ErrorActionPreference='Stop'
$source=Get-Content (Join-Path $PSScriptRoot '..\src\ea\Commission.mqh') -Raw
$source=[regex]::Replace($source,'(?<=\{ |; )(long|double|bool|string) ([^;{}]+);','public $1 $2;')
$source=$source.Replace('CommissionLife commissionLives[];','static CommissionLife[] commissionLives=new CommissionLife[0];').Replace('long commissionQueue[];','static long[] commissionQueue=new long[0];')
$source=[regex]::Replace($source,'(?m)^(int|bool|string|ulong) (commission[^;]+);','static $1 $2;')
$source=[regex]::Replace($source,'(?m)^(string|void|bool|double) (\w+)\(','static $1 $2(')
$source=$source.Replace('string &basis','out string basis').Replace('CommissionLife &life','ref CommissionLife life').Replace('CommissionLife life;','CommissionLife life=new CommissionLife();').Replace('ReadCommissionLife(id,life)','ReadCommissionLife(id,ref life)')
$source=$source.Replace('long ids[];','long[] ids=new long[0];').Replace('ArraySort(ids)','Array.Sort(ids)')
foreach($array in @('ids','commissionLives','commissionQueue')){$source=$source.Replace('ArraySize('+$array+')',$array+'.Length').Replace('ArrayResize('+$array+',','Array.Resize(ref '+$array+',')}
$source=$source.Replace('count+1,1024)','count+1)').Replace('ulong deal=HistoryDealGetTicket(i);','int deal=HistoryDealGetTicket(i);').Replace('(datetime)','(long)').Replace('MathAbs(','Math.Abs(').Replace('MathMax(','Math.Max(')
$code=@"
using System;
public static class CommissionTests {
const int DEAL_SYMBOL=1,DEAL_TYPE=2,DEAL_POSITION_ID=3,DEAL_ENTRY=4,DEAL_VOLUME=5,DEAL_COMMISSION=6,DEAL_FEE=7,DEAL_TIME=8,DEAL_PROFIT=9;
const int DEAL_TYPE_BUY=0,DEAL_TYPE_SELL=1,DEAL_ENTRY_IN=0,DEAL_ENTRY_OUT=1,DEAL_ENTRY_INOUT=2,ACCOUNT_TRADE_MODE=1,ACCOUNT_TRADE_MODE_DEMO=0,ACCOUNT_CURRENCY=2,ACCOUNT_SERVER=3,ACCOUNT_LOGIN=4,DEAL_ENTRY_OUT_BY=3;
public static double InpCommissionPerLot=-1; public static bool Demo=true;
public class Deal { public string Symbol="XAUUSD"; public long Id=1,Entry,Time=10000000; public double Volume,Cost,Fee,Profit;public long Type=0; }
public static Deal[] Deals=new Deal[0];
static int historyCalls=0;static long selected=0;
const int TERMINAL_CONNECTED=1;
static bool connected=true;
static bool TerminalInfoInteger(int field){return connected;}
static bool HistorySelect(long a,long b) { historyCalls++;selected=0;return true; }
static bool HistorySelectByPosition(long id){historyCalls++;selected=id;return true;}
static Deal[] Selected(){return Array.FindAll(Deals,d=>selected==0||d.Id==selected);}
static string IntegerToString(long value){return value.ToString();}
static double Detect(string symbol,out string basis){InvalidateCommission();for(int i=0;i<Deals.Length+3&&!commissionReady;i++)RefreshCommissionIndex();return CommissionPerLot(symbol,out basis);}
static long TimeTradeServer() { return 10000000; }
static long QuoteClock() { return TimeTradeServer(); }
static ulong GetTickCount64() { return 1000; }
static void Print(params object[] s) {}
static int HistoryDealsTotal() { return Selected().Length; }
static int HistoryDealGetTicket(int i) { return i+1; }
static string HistoryDealGetString(int i,int field) { return Selected()[i-1].Symbol; }
static long HistoryDealGetInteger(int i,int field) { i--;return field==DEAL_TIME?Selected()[i].Time:field==DEAL_TYPE?Selected()[i].Type:field==DEAL_POSITION_ID?Selected()[i].Id:Selected()[i].Entry; }
static double HistoryDealGetDouble(int i,int field) { i--;return field==DEAL_VOLUME?Selected()[i].Volume:field==DEAL_COMMISSION?Selected()[i].Cost:field==DEAL_PROFIT?Selected()[i].Profit:Selected()[i].Fee; }
static void ResetLastError(){} static int GetLastError(){return 0;}
static bool MathIsValidNumber(double x){return !double.IsNaN(x)&&!double.IsInfinity(x);}
static long AccountInfoInteger(int field) { return Demo?0:2; }
static string AccountInfoString(int field) { return "USD"; }
static string DoubleToString(double v,int places) { return v.ToString(); }
$source
static void Check(bool ok,string message) { if(!ok) throw new Exception(message); Console.WriteLine("PASS "+message); }
public static void Run() {
string basis;
connected=false; RefreshCommissionIndex();
Check(historyCalls==0 && !commissionReady,"disconnected startup does not request broker history");
connected=true;
Check(Detect("XAUUSD",out basis)==-1,"empty demo history cannot invent zero fees");
Demo=false; Check(Detect("XAUUSD",out basis)==-1,"empty real history stays unknown");
Deals=new[]{new Deal{Entry=0,Volume=2,Cost=-6},new Deal{Entry=1,Volume=1,Cost=-3},new Deal{Entry=1,Volume=1,Cost=-3,Fee=-2}};
Check(Detect("XAUUSD",out basis)==7,"partial exits include both commissions and fees per opened lot");
foreach(var deal in Deals)deal.Time=10000000-30*86400-1;
Check(Detect("XAUUSD",out basis)==-1,"stale samples cannot authorize cost-aware entry");
foreach(var deal in Deals)deal.Time=10000000-30*86400;
Check(Detect("XAUUSD",out basis)==7,"exact freshness boundary is included");
Check(Detect("EURUSD",out basis)==-1,"different symbols cannot supply commission");
Deals=new[]{new Deal{Entry=0,Volume=2,Cost=-6},new Deal{Entry=1,Volume=1,Cost=-3}};
Check(Detect("XAUUSD",out basis)==-1,"open lifecycle is not a round-trip sample");
Deals=new[]{new Deal{Entry=0,Volume=1},new Deal{Entry=2,Volume=2},new Deal{Entry=1,Volume=1}};
Check(Detect("XAUUSD",out basis)==-1,"reversed lifecycle is excluded");
int queries=historyCalls;for(int i=0;i<1000;i++)CommissionPerLot("XAUUSD",out basis);Check(historyCalls==queries,"Repeated review/status cost lookups perform no broker-history scans");
Deals=new[]{new Deal{Entry=0,Volume=1},new Deal{Entry=1,Volume=1},new Deal{Type=7,Profit=-5}};
Check(Detect("XAUUSD",out basis)==5,"Separate position-linked charge contributes to indexed round-turn cost");
InpCommissionPerLot=4;Check(Detect("XAUUSD",out basis)==4,"explicit manual override wins");
}
}
"@
Add-Type -TypeDefinition $code
[CommissionTests]::Run()
