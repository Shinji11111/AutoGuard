using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
namespace AutoGuard {
public static class NativeMembershipFixture {
 class Tree : Mt5AccountInventory.CompleteTree {
  public Dictionary<int,string> names=new Dictionary<int,string>{{1,"MetaTrader 5"},{2,"Accounts"},{3,"Broker-A"},{4,"123456: Name"},{5,"654321"},{6,"Broker-B"},{7,"123456"}};
  public Dictionary<int,int> child=new Dictionary<int,int>{{1,2},{2,3},{3,4},{6,7}};
  public Dictionary<int,int> next=new Dictionary<int,int>{{3,6},{4,5}};
  public bool ready=true;public bool Complete(IntPtr item){return ready;}public string Session{get{return "fixture-session";}}
  public string Name(IntPtr item){return names[item.ToInt32()];}
  public IntPtr Child(IntPtr item){int value;return new IntPtr(child.TryGetValue(item.ToInt32(),out value)?value:0);}
  public IntPtr Next(IntPtr item){int value;return new IntPtr(next.TryGetValue(item.ToInt32(),out value)?value:0);}
  public IntPtr Root(){return new IntPtr(1);}
 }
 static void Check(bool condition,string name){if(!condition)throw new Exception(name);Console.WriteLine("PASS "+name);}
 public static void Run(){
  var tree=new Tree();var rows=Mt5AccountInventory.ReadTree(tree);
  Check(rows.Count==3&&rows[0].Login=="123456"&&rows[0].Server=="Broker-A","Navigator includes collapsed branches and login labels");
  Check(rows[2].Login=="123456"&&rows[2].Server=="Broker-B","Same login on another server is a separate identity");
  tree.names[2]="Cuentas";Check(Mt5AccountInventory.ReadTree(tree).Count==3,"Localized account root uses validated tree structure");
  tree.ready=false;Check(Mt5AccountInventory.ReadTree(tree)==null,"Indeterminate/loading native state cannot authorize removal");
  tree=new Tree();tree.child.Remove(6);Check(Mt5AccountInventory.ReadTree(tree)==null,"Empty server subtree is indeterminate even after repeated reads");
  tree=new Tree();tree.names[4]="Loading...";Check(Mt5AccountInventory.ReadTree(tree)==null,"Incomplete account identity cannot authorize removals");
  tree=new Tree();tree.names[5]="123456";Check(Mt5AccountInventory.ReadTree(tree)==null,"Duplicate identities invalidate a transient tree");
  tree=new Tree();tree.child.Remove(2);Check(Mt5AccountInventory.ReadTree(tree).Count==0,"Confirmed empty Accounts branch is represented exactly");
  DateTime now=new DateTime(2026,10,21,0,0,0,DateTimeKind.Utc);string terminal=Path.Combine(Paths.Dir,"native-primary","terminal64.exe"),other=Path.Combine(Paths.Dir,"native-other","terminal64.exe");
  Check(!Mt5AccountInventory.Observe(terminal,rows,now),"One observation cannot remove registrations");
  Check(!Mt5AccountInventory.Observe(terminal,rows,now.AddMilliseconds(500)),"Back-to-back observations do not confirm deletion");
  Check(Mt5AccountInventory.Observe(terminal,rows,now.AddSeconds(2)),"Matching observations across polls confirm membership");
  Check(!Mt5AccountInventory.Observe(terminal,null,now.AddSeconds(3)),"Unavailable read clears pending deletion evidence");
  Check(!Mt5AccountInventory.Observe(terminal,rows,now.AddSeconds(4)),"Read recovery requires stable membership again");
  Func<string,string,string> identity=(login,server)=>(string)typeof(MultiAccount).GetMethod("Identity",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{login,server});
  string a=identity("123456","Broker-A"),b=identity("654321","Broker-A"),c=identity("123456","Broker-B");
  foreach(string suffix in new[]{"",".bak"}) {string old=Path.Combine(Paths.Dir,"removed-accounts.ini"+suffix);if(File.Exists(old))File.Delete(old);}
  string config=Path.Combine(Paths.Dir,"copy-accounts.ini");
  string original=a+"=123456|Broker-A|"+terminal+"|0\n"+b+"=654321|Broker-A|"+terminal+"|1\n"+c+"=123456|Broker-B|"+other+"|1\n";
  File.WriteAllText(config,original);MultiAccount.Load();
  // Fixture paths must use the broker executable filename accepted by production Load.
  Check(MultiAccount.Snapshot().Count==3,"Fixture loads three registered account identities");
  var keep=new List<Acct>{new Acct {Login="123456",Server="Broker-A"}};
  MultiAccount.ReconcileTerminal(terminal,keep);
  Check(MultiAccount.Snapshot().Count==3,"Never-observed pending registration cannot be tombstoned");
  MultiAccount.ReconcileTerminal(terminal,rows);
  MultiAccount.ReconcileTerminal(terminal,keep);var saved=MultiAccount.Snapshot();
  Check(saved.Count==2&&!saved.Exists(x=>x.Id==b),"MT5 deletion removes copy registration without a manual dashboard action");
  Check(saved.Find(x=>x.Id==a).Enabled==false&&saved.Find(x=>x.Id==c).Enabled,"Surviving OFF/ON preferences and other independent sessions are preserved");
  Check(MultiAccount.IsRemoved("654321","Broker-A"),"MT5 deletion persists an exact identity removal record");
  Check(!File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv")).Contains(b),"Deleted account immediately leaves new copy membership");
  MultiAccount.ReconcileTerminal(terminal,null);Check(MultiAccount.Snapshot().Count==2,"Unavailable MT5 read never deletes saved sessions");
  File.WriteAllText(config,original);MultiAccount.Load();Check(!MultiAccount.Snapshot().Exists(x=>x.Id==b),"Stale saved configuration cannot resurrect deletion after restart");
  MultiAccount.ReconcileTerminal(terminal,new List<Acct>());saved=MultiAccount.Snapshot();
  Check(saved.Count==1&&saved[0].Id==c,"Deleting the final account clears that terminal only");
  Check(Mt5AccountInventory.Current(terminal).Count==0,"Empty authoritative inventory does not fall back to stale login or archives");
  var unregistered=new List<Acct>{new Acct {Login="999999",Server="Broker-A"}};
  MultiAccount.ReconcileTerminal(terminal,unregistered);
  Check(!MultiAccount.IsRemoved("999999","Broker-A"),"Observed non-registered primary account is not tombstoned while present");
  MultiAccount.ReconcileTerminal(terminal,new List<Acct>());
  Check(MultiAccount.IsRemoved("999999","Broker-A"),"Deleted non-registered primary account is tombstoned so it cannot resurrect");
 }
}
}

