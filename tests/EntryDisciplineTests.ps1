$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content (Join-Path $root 'src/ea/EntryDiscipline.mqh') -Raw
$source=$source.Substring(0,$source.IndexOf('void OnTradeTransaction'))
$source=[regex]::Replace($source,'(?m)^(datetime|bool|int|double) (guard[^;]+);','static $1 $2;')
$source=$source.Replace('datetime','long')
$source=[regex]::Replace($source,'(?<=\{ |; )(long|double|bool|ulong) (id|net|correction|balanceVolume|hasEntry|priorInOut|closed|lastDeal|open|opened|firstDeal|entryVolume|entryPrice|entryTP|side|exitPrice|exitVolume|exitTP|hasNonSLExit);','public $1 $2;')
$source=$source.Replace('double money[4];','double[] money=new double[4];').Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(')
$source=[regex]::Replace($source,'(?m)^(bool|double) (\w+)\(','static $1 $2(')
$source=$source.Replace('string &reason','ref string reason').Replace('GuardLife lives[];','GuardLife[] lives=new GuardLife[0];').Replace('ArrayResize(lives,found+1)','Array.Resize(ref lives,found+1)').Replace('ArraySize(lives)','lives.Length')
$source=$source.Replace('AccountOccupied(reason)','AccountOccupied(ref reason)').Replace('DailyEntryAllowed(reason)','DailyEntryAllowed(ref reason)')
Add-Type -TypeDefinition @"
using System; using System.Collections.Generic;
public static class DisciplineFixture {
const int MQL_TESTER=1,DEAL_TYPE=2,DEAL_ENTRY=3,DEAL_TIME=4,DEAL_POSITION_ID=5,DEAL_PROFIT=6,DEAL_COMMISSION=7,DEAL_SWAP=8,DEAL_FEE=9,POSITION_IDENTIFIER=10,POSITION_SYMBOL=11,ORDER_SYMBOL=12;
const int DEAL_TYPE_BUY=0,DEAL_TYPE_SELL=1,DEAL_ENTRY_IN=0,DEAL_ENTRY_OUT=1,DEAL_ENTRY_OUT_BY=2,DEAL_ENTRY_INOUT=3;
const int DEAL_VOLUME=13,ACCOUNT_CURRENCY_DIGITS=14,DEAL_PRICE=16,DEAL_TP=17,DEAL_REASON=18,DEAL_REASON_SL=4;
const int ORDER_TYPE_BUY=0,ORDER_TYPE_SELL=1,ORDER_TYPE_BUY_LIMIT=2,ORDER_TYPE_SELL_LIMIT=3,ORDER_TYPE_BUY_STOP=4,ORDER_TYPE_SELL_STOP=5,ORDER_TYPE_BUY_STOP_LIMIT=6,ORDER_TYPE_SELL_STOP_LIMIT=7;
const int DEAL_ORDER=19,ORDER_POSITION_ID=20,ORDER_TYPE=21,ORDER_TP=22;
static long openingOrderType=-1;static double openingOrderTP=0; static bool badOpeningOrder=false,wrongOpeningOrder=false;
static long HistoryOrderGetInteger(ulong ticket,int key){if(badOpeningOrder)lastError=1;var d=Find(ticket);return key==ORDER_POSITION_ID?(wrongOpeningOrder?-1:d.id):(openingOrderType>=0?openingOrderType:d.type);}
static double HistoryOrderGetDouble(ulong ticket,int key){if(badOpeningOrder)lastError=1;return openingOrderTP;}
const int ACCOUNT_MARGIN_MODE=15,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2; static long marginMode=2;
static long AccountInfoInteger(int key){return key==ACCOUNT_MARGIN_MODE?marginMode:2;}static double NormalizeDouble(double value,int digits){return Math.Round(value,digits);}
static bool MathIsValidNumber(double value){return !double.IsNaN(value)&&!double.IsInfinity(value);}
public static string lockName="Account1";
static int InpTesterServerUTCOffsetHours=2;
static long now=86400*100+3600,offset=7200;
static bool historyOK=true,tester=false;
const int TERMINAL_CONNECTED=99;
static bool connected=true; static int historyReads=0;
static bool TerminalInfoInteger(int field){return connected;}
static bool badPosition=false,badOrder=false,badDeal=false,badProperty=false;
static int lastError=0;
static void ResetLastError(){lastError=0;} static int GetLastError(){return lastError;}
struct Deal { public ulong ticket; public long id,type,entry,time,reason; public double profit,commission,swap,fee,volume,price,tp; }
struct Position { public long id; public string symbol; }
static List<Deal> deals=new List<Deal>(); static List<Position> positions=new List<Position>(); static List<string> orders=new List<string>();
static Dictionary<string,double> globals=new Dictionary<string,double>(); static int selectedPosition,selectedOrder;
static long TimeTradeServer(){return now+offset;} static long TimeGMT(){return now;} static long QuoteClock(){return TimeTradeServer();}
static bool MQLInfoInteger(int key){return tester;}
static bool HistorySelect(long start,long end){historyReads++;return historyOK;}
static int HistoryDealsTotal(){return deals.Count;}
static ulong HistoryDealGetTicket(int i){return badDeal?0:deals[i].ticket;}
static Deal Find(ulong ticket){return deals.Find(d=>d.ticket==ticket);}
static long HistoryDealGetInteger(ulong ticket,int key){Deal d=Find(ticket);return key==DEAL_ORDER?(long)ticket:key==DEAL_TYPE?d.type:key==DEAL_ENTRY?d.entry:key==DEAL_TIME?d.time:key==DEAL_REASON?d.reason:d.id;}
static double HistoryDealGetDouble(ulong ticket,int key){if(badProperty){lastError=1;return 0;}Deal d=Find(ticket);return key==DEAL_PRICE?d.price:key==DEAL_TP?d.tp:key==DEAL_VOLUME?d.volume:key==DEAL_PROFIT?d.profit:key==DEAL_COMMISSION?d.commission:key==DEAL_SWAP?d.swap:d.fee;}
static int PositionsTotal(){return positions.Count;} static ulong PositionGetTicket(int i){selectedPosition=i;return badPosition?0:(ulong)(i+1);}
static long PositionGetInteger(int key){return positions[selectedPosition].id;} static string PositionGetString(int key){return positions[selectedPosition].symbol;}
static int OrdersTotal(){return orders.Count;}static ulong OrderGetTicket(int i){selectedOrder=i;return badOrder?0:(ulong)(i+1);}static string OrderGetString(int key){return orders[selectedOrder];}
static bool GlobalVariableCheck(string key){return globals.ContainsKey(key);}static double GlobalVariableGet(string key){return globals[key];}static void GlobalVariableSet(string key,double value){globals[key]=value;}static void GlobalVariablesFlush(){}
static string IntegerToString(int x){return x.ToString();}
$source
static void Check(bool ok,string label){if(!ok)throw new Exception(label);Console.WriteLine("PASS "+label);}
static string reason="";
static bool Allowed(){guardChecked=0;return DailyEntryAllowed(ref reason);}
static void Reset(){deals.Clear();positions.Clear();orders.Clear();globals.Clear();guardDay=0;guardChecked=0;guardHistoryOK=false;now=86400*100+3600;historyOK=true;tester=false;lockName="Account1";openingOrderTP=0;badOpeningOrder=false;wrongOpeningOrder=false;}
static void Add(long id,long time,double profit,int entry=DEAL_ENTRY_OUT,double commission=0,double swap=0,double fee=0){
if(entry!=DEAL_ENTRY_IN){double balance=0;foreach(var d in deals)if(d.id==id)balance+=d.type==DEAL_TYPE_BUY?d.volume:-d.volume;
if(balance<1)deals.Add(new Deal{ticket=(ulong)(deals.Count+1),id=id,time=time+offset-1,entry=DEAL_ENTRY_IN,type=DEAL_TYPE_BUY,price=100,tp=120,volume=1-balance});}
deals.Add(new Deal{ticket=(ulong)(deals.Count+1),id=id,time=time+offset,profit=profit,entry=entry,type=entry==DEAL_ENTRY_IN?DEAL_TYPE_BUY:DEAL_TYPE_SELL,commission=commission,swap=swap,fee=fee,price=entry==DEAL_ENTRY_IN?100:120,tp=120,volume=1});}
public static void Run(){
connected=false;Check(!Allowed() && historyReads==0,"Offline sidebar readiness does not request history or permit entry");
connected=true;Check(Allowed() && historyReads>0,"Reconnection reconstructs daily discipline from history");
int reads=historyReads;connected=false;
Check(!DailyEntryAllowed(ref reason) && historyReads==reads,"Disconnect cannot reuse cached entry allowance");connected=true;
Reset();now=1792501829;offset=10800;
deals.Add(new Deal{ticket=132536346,id=307306422,time=1792495022,entry=DEAL_ENTRY_IN,type=DEAL_TYPE_SELL,price=4122.34,tp=4102.92,volume=.05,commission=-.25});
deals.Add(new Deal{ticket=132682245,id=307306422,time=1792503208,entry=DEAL_ENTRY_OUT,type=DEAL_TYPE_BUY,price=4119.15,tp=0,volume=.05,profit=15.95});
Check(Allowed()&&guardTrades==1&&Math.Abs(DailyRiskBudget(50.157)-7.85)<1e-9,"20 October broker replay: 15.70 net win caps second risk at 7.85");
Check(Math.Abs(DailyRiskBudget(50.157,12.76)-12.76)<1e-9,"Minimum lot may exceed half but stay below full first net win");
Check(Math.Abs(DailyRiskBudget(50.157,15.70)-15.70)<1e-9,"Minimum lot equal to first net win is allowed");
Check(Math.Abs(DailyRiskBudget(50.157,15.700001)-7.85)<1e-9,"Minimum lot above full first net win cannot expand budget");
Check(Math.Abs(DailyRiskBudget(10,12.76)-7.85)<1e-9,"Minimum-lot exception never exceeds chosen ceiling");
Check(Math.Abs(DailyRiskBudget(50.157,5)-7.85)<1e-9,"Affordable minimum keeps half-win target rather than full-win sizing");
guardDay=0;guardChecked=0;guardHistoryOK=false;Check(Allowed()&&Math.Abs(DailyRiskBudget(50.157)-7.85)<1e-9,"Exact broker replay retains cap after restart");
var first=deals[0];first.tp=0;deals[0]=first;openingOrderTP=4102.92;
Check(Allowed()&&Math.Abs(DailyRiskBudget(50.157)-7.85)<1e-9,"Opening order recovers missing deal TP and retains 7.85 cap");
foreach(long orderType in new long[]{ORDER_TYPE_SELL_LIMIT,ORDER_TYPE_SELL_STOP,ORDER_TYPE_SELL_STOP_LIMIT}){openingOrderType=orderType;Check(Allowed()&&Math.Abs(DailyRiskBudget(50.157)-7.85)<1e-9,"Pending SELL opening order retains verified target and win cap: "+orderType);}openingOrderType=-1;
badOpeningOrder=true;Check(!Allowed()&&DailyRiskBudget(50.157)==0,"Unreadable opening order blocks instead of using full risk");badOpeningOrder=false;
wrongOpeningOrder=true;Check(!Allowed(),"Different position's order cannot supply target evidence");wrongOpeningOrder=false;
openingOrderTP=0;Check(Allowed()&&guardWinBudget==0,"No deal or order target never invents a qualifying win");
offset=7200;
Reset();Check(!AccountOccupied(ref reason),"Vacant account permits review");
positions.Add(new Position{id=1,symbol="EURUSD"});Check(AccountOccupied(ref reason),"Any open position blocks entry on another symbol");
marginMode=0;Check(AccountOccupied(ref reason),"Netting account also allows only one open position");marginMode=2;
positions.Clear();orders.Add("USDJPY");Check(AccountOccupied(ref reason),"Pending order on another symbol reserves account");
Reset();Check(Allowed()&&guardTrades==0,"Empty day permits entry with no daily cap");
Add(1,now-30,100);Check(Allowed()&&guardTrades==1&&DailyRiskBudget(100)==50,"First net win caps second risk at half profit");
Check(DailyRiskBudget(20)==20,"Chosen risk remains a lower ceiling");Check(DailyRiskBudget(1000)==50,"Larger chosen budget cannot bypass win cap");
Add(2,now-20,40);Check(Allowed()&&guardTrades==2&&DailyRiskBudget(100)==20,"Second winner does not block third trade and sets next cap to 50% of its $40 win");
Check(Math.Abs(DailyRiskBudget(100,35)-35)<1e-9,"Third trade min-lot exception fits full second win ($40)");
Check(Math.Abs(DailyRiskBudget(100,40.01)-20)<1e-9,"Third trade min-lot above full second win cannot expand budget");
Add(3,now-10,-10);Check(Allowed()&&guardTrades==3&&guardWinBudget==0&&DailyRiskBudget(100)==100,"Subsequent loss does not trigger cooldown and resets risk to normal");
guardDay=0;globals.Clear();Check(Allowed()&&guardTrades==3&&guardWinBudget==0&&DailyRiskBudget(100)==100,"Broker history reconstructs unlimited trades and reset win budget after restart");
Reset();Add(1,now-30,0);Check(Allowed()&&guardTrades==1&&guardWinBudget==0,"Break-even consumes a trade count without funding win cap");Add(2,now-10,0);Check(Allowed()&&guardTrades==2&&guardWinBudget==0,"Two break-evens still allow third trade at normal risk");
Reset();Add(1,now-30,5);var d=deals[deals.Count-1];d.price=101;deals[deals.Count-1]=d;
Check(Allowed()&&guardWinBudget==0,"Entry plus 5 percent TP distance is not a qualifying win");
d.price=101.1;d.reason=DEAL_REASON_SL;deals[deals.Count-1]=d;Check(Allowed()&&guardWinBudget==0,"Tick-rounded positive stop exit remains break-even");
Reset();Add(1,now-30,-10);Check(!Allowed()&&DailyRiskBudget(100)==0&&reason.Contains("60 min remaining"),"First net loss blocks second entry and risk budget for one hour");now+=3569;Check(!Allowed(),"Cooldown blocks at 59 minutes 59 seconds");now++;Check(Allowed()&&DailyRiskBudget(100)==100,"Exact one-hour expiry releases second trade at normal risk");Add(2,now-10,80);Check(Allowed()&&guardTrades==2&&DailyRiskBudget(100)==40,"Second trade win after cooldown caps third trade at 50% of its win");
Add(3,now-5,0);Check(Allowed()&&guardTrades==3&&guardWinBudget==0&&DailyRiskBudget(100)==100,"Break-even after winning trade resets cap back to normal risk");
Reset();Add(1,now-30,100,DEAL_ENTRY_OUT,-4,-3,-3);Check(Allowed()&&guardWinBudget==45,"Commission swap and fees reduce net-win budget");
Reset();Add(1,now-30,1,DEAL_ENTRY_OUT,-2);Check(!Allowed()&&guardWinBudget==0,"Fees turning gross win into net loss trigger cooldown");
Reset();Add(1,now-30,0,DEAL_ENTRY_IN);positions.Add(new Position{id=1,symbol="XAUUSD"});Check(Allowed()&&guardTrades==1&&guardWinBudget==0,"Opening immediately consumes one slot, without treating unrealized profit as win");Check(AccountOccupied(ref reason),"Second trade waits for first full close");
Reset();Add(1,now-30,100);positions.Add(new Position{id=1,symbol="XAUUSD"});Check(Allowed()&&guardWinBudget==0,"Partial close never qualifies while position exists");
Reset();Add(1,now-30,-4);Add(1,now-20,104);Check(Allowed()&&guardTrades==1&&guardWinBudget==50,"Multiple fills and exits aggregate once with total net profit");
Reset();Add(1,now-30,100);badDeal=true;Check(!Allowed(),"Unreadable deal fails closed");badDeal=false;badProperty=true;Check(!Allowed(),"Unreadable costs fail closed");badProperty=false;Check(Allowed(),"History recovery restores daily state");
Reset();historyOK=false;Check(!Allowed(),"Unavailable history blocks entries");historyOK=true;Check(Allowed(),"History recovers");
Reset();Add(1,now-30,100);Add(2,now-20,60);Check(Allowed()&&guardWinBudget==30,"Unlimited trades retain latest win budget");now=86400*101-1;Check(Allowed()&&guardWinBudget==30,"Win budget persists until 07:59:59 PH");now++;Check(Allowed()&&guardTrades==0&&guardWinBudget==0,"08:00 PH resets trade count and win budget");
Reset();Add(1,86400*100-10,100);Check(Allowed()&&guardTrades==0&&guardWinBudget==0,"Prior-day trade does not fund today's first entry");
Reset();Add(1,now-30,-10);Check(!Allowed(),"Loss cooldown starts");guardDay=0;guardChecked=0;guardHistoryOK=false;guardCooldownUntil=0;Check(!Allowed(),"Restart reconstructs cooldown from broker history");
now+=60;Check(!DailyEntryAllowed(ref reason)&&reason.Contains("59 min remaining"),"Cached state displays decreasing remaining time");
Reset();Add(1,now-50,-20);Add(1,now-10,5);Check(!Allowed(),"Net loss aggregates partial exits");now+=3589;Check(!Allowed(),"Cooldown counts from last partial exit");now++;Check(Allowed(),"Full hour after final exit releases entry");
Reset();Add(1,now-30,-10);positions.Add(new Position{id=1,symbol="XAUUSD"});Check(Allowed()&&guardCooldownUntil==0,"Partial loss with live position does not start cooldown");Check(AccountOccupied(ref reason),"Live position still blocks second entry");
Reset();now=86400*101-10;Add(1,now-1,-10);Check(!Allowed(),"Late daily first loss starts cooldown");now+=10;Check(Allowed()&&guardCooldownUntil==0&&guardTrades==0,"UTC reset clears prior-day cooldown");
Reset();Add(1,now-30,-10);Check(!Allowed(),"First account cooling down");lockName="Account2";deals.Clear();guardDay=0;Check(Allowed()&&guardCooldownUntil==0,"Another account has independent cooldown");
Reset();tester=true;Add(1,now-30,-10);Check(!Allowed(),"Tester reconstructs first-loss cooldown with server offset");
Reset();tester=true;Add(1,now-30,1);Add(2,now-20,50);Check(Allowed()&&guardTrades==2&&guardWinBudget==25,"Tester UTC offset preserves unlimited trades and previous-win cap");
Reset();Add(1,now-30,100);Add(2,now-20,40);Check(Allowed()&&guardWinBudget==20,"First account tracks its own previous win");lockName="Account2";deals.Clear();guardDay=0;Check(Allowed()&&guardTrades==0&&guardWinBudget==0,"Account limits remain independent");
Reset();Add(1,now-30,100);d=deals[deals.Count-1];d.tp=0;deals[deals.Count-1]=d;d=deals[0];d.tp=0;deals[0]=d;Check(Allowed()&&guardWinBudget==0,"Missing target evidence cannot classify a qualifying win");
Reset();Add(1,now-30,100);for(int i=0;i<deals.Count;i++){d=deals[i];d.type=d.type==DEAL_TYPE_BUY?DEAL_TYPE_SELL:DEAL_TYPE_BUY;d.price=200-d.price;d.tp=80;deals[i]=d;}Check(Allowed()&&guardWinBudget==50,"SELL win has symmetric risk cap");
for(int i=0;i<deals.Count;i++){d=deals[i];d.tp=0;deals[i]=d;}Check(Allowed()&&guardWinBudget==0,"SELL without deal or order TP cannot qualify even after a large price move");
openingOrderTP=80;Check(Allowed()&&guardWinBudget==50,"SELL still qualifies with verified opening-order TP");
openingOrderTP=0;d=deals[0];d.tp=-1;deals[0]=d;Check(Allowed()&&guardWinBudget==0,"Negative SELL target is not qualifying evidence");
Reset();Add(1,now-30,100);d=deals[deals.Count-1];d.entry=DEAL_ENTRY_INOUT;deals[deals.Count-1]=d;
Check(!Allowed()&&reason.Contains("netting reversal"),"Netting reversal blocks ambiguous lifecycle allocation");
guardDay=0;guardChecked=0;guardHistoryOK=false;Check(!Allowed(),"Restart cannot bypass same-day reversal block");
now=86400*101;Check(Allowed()&&guardTrades==0,"New UTC day releases prior-day reversal restriction");
Reset();Add(1,now-30,90);d=deals[deals.Count-1];d.volume=.9;d.price=118;d.reason=0;deals[deals.Count-1]=d;
deals.Add(new Deal{ticket=(ulong)(deals.Count+1),id=1,time=now+offset-20,profit=5,entry=DEAL_ENTRY_OUT,type=DEAL_TYPE_SELL,price=101,tp=120,volume=.1,reason=DEAL_REASON_SL});
Check(Allowed()&&guardTrades==1&&Math.Abs(guardWinBudget-47.5)<1e-9,"90% TP + 10% SL exit still qualifies for 50% first-win cap via weighted exit");
Reset();
deals.Add(new Deal{ticket=1,id=50,time=86400*100-60+offset,entry=DEAL_ENTRY_INOUT,type=DEAL_TYPE_SELL,price=100,tp=80,volume=3});
deals.Add(new Deal{ticket=2,id=50,time=now+offset-30,entry=DEAL_ENTRY_OUT,type=DEAL_TYPE_BUY,price=90,tp=80,volume=2,profit=20});
Check(Allowed()&&guardTrades==0&&guardWinBudget==0&&guardCooldownUntil==0,"Prior-day netting INOUT closed today does not block or consume today's slots");
}
}
"@
[DisciplineFixture]::Run()



