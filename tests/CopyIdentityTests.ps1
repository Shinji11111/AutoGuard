$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/AccountCopy.mqh') -Raw
$start=$source.IndexOf('bool CopyIdentity(');$end=$source.IndexOf('string CopySelection(',$start)
$code=$source.Substring($start,$end-$start).Replace('bool CopyIdentity(', 'static bool CopyIdentity(').Replace('ArrayResize(copyLinks,0)','copyLinks=new string[0]')
$fixture=@"
using System;
public static class CopyIdentityFixture {
const int FILE_READ=1,FILE_TXT=2,FILE_ANSI=4,FILE_SHARE_READ=8,FILE_SHARE_WRITE=16,CP_UTF8=65001,INVALID_HANDLE=-1,ACCOUNT_LOGIN=1,ACCOUNT_SERVER=2;
static string copyId="",copyLogin="",copyServer="",copyGroup="",copyMembers="",copyReviewBase="",copyMessage="";
static string[] copyLinks=new string[0],binding; static int cursor;
static long login=123456; static string server="Demo";
static int FileOpen(string n,int flags,int delimiter,int encoding){cursor=0;return 1;}
static string FileReadString(int f){return binding[cursor++];} static void FileClose(int f){}
static string IntegerToString(long n){return n.ToString();} static int StringLen(string s){return s.Length;}
static long AccountInfoInteger(int k){return login;} static string AccountInfoString(int k){return server;}
$code
static void Check(bool ok,string name){if(!ok)throw new Exception(name);Console.WriteLine("PASS "+name);}
public static void Run(){
 binding=new[]{new string('a',24),"123456","Demo"}; Check(CopyIdentity(),"Exact broker identity binds");
 copyLinks=new[]{"original"};copyGroup="review";copyMembers="members";copyReviewBase="warning";
 Check(CopyIdentity()&&copyLinks.Length==1&&copyGroup=="review","Same identity retains pending review and links");
 binding=new[]{new string('b',24),"654321","Demo-2"};login=654321;server="Demo-2";
 Check(CopyIdentity()&&copyLinks.Length==0&&copyGroup==""&&copyMembers==""&&copyReviewBase==""&&copyMessage=="","Account change discards foreign links and acknowledgement context");
 binding[1]="999999";Check(!CopyIdentity(),"Broker login mismatch rejects copy identity");
}
}
"@
Add-Type -TypeDefinition $fixture
[CopyIdentityFixture]::Run()
