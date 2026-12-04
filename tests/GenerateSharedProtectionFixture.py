from pathlib import Path
s=Path('src/ea/StopLock.mqh').read_text()
names=['StopLockFile','ReadStopPriceFrom','ReadStopPrice','OriginalLockedStop','ProfitStopPath','AcceptedProfitPath','LockedStop','SaveStopPrice','ServerHash16','ProtectionFile','ProtectionPath','LegacyProtectionPath','StopExists','AcquireProtectionLease','ReleaseProtectionLease']
import re
code=''
for name in names:
 m=re.search(r'^(?:string|double|bool|void) '+name+r'\(',s,re.M);a=m.start();b=s.index('{',a);depth=1;end=b+1
 while depth:
  depth+=(s[end]=='{')-(s[end]=='}');end+=1
 code+=s[a:end]+'\n'
code=re.sub(r'^(string|double|bool|void) ',r'static \1 ',code,flags=re.M)
code=code.replace('double &lease','ref double lease')
fixture=r'''using System;using System.IO;using System.Text;using System.Collections.Generic;
class SharedProtectionFixture {
const int INVALID_HANDLE=-1,FILE_READ=1,FILE_WRITE=2,FILE_BIN=4,FILE_CSV=8,FILE_ANSI=16,FILE_COMMON=32,FILE_SHARE_READ=64,FILE_REWRITE=128,FILE_SHARE_WRITE=256,SEEK_SET=0,ACCOUNT_SERVER=1,ACCOUNT_LOGIN=2;
static int protectionHandle=-1,protectionDepth=0;static long protectionFence=0;static string root;
static Dictionary<int,FileStream> handles=new Dictionary<int,FileStream>();static Dictionary<int,Queue<string>> columns=new Dictionary<int,Queue<string>>();static int serial;
static string Resolve(string path){return Path.Combine(root,path);}static string AccountInfoString(int key){return "Broker-A";}static long AccountInfoInteger(int key){return 123456;}
static string StateKey(long id,string field){return "position-"+id+"-"+field;}static void SaveState(long id,string field,double value){}
static int StringLen(string text){return text.Length;}static int StringGetCharacter(string text,int index){return text[index];}static string StringFormat(string format,int value){return value.ToString("x4");}static string StringFormat(string format,uint a,uint b){return a.ToString("x8")+b.ToString("x8");}
static string StringSubstr(string text,int start){return text.Substring(start);}static int StringFind(string text,string part){return text.IndexOf(part,StringComparison.Ordinal);}
static string IntegerToString(long value){return value.ToString();}static long StringToInteger(string value){long result;return long.TryParse(value,out result)?result:0;}
static double StringToDouble(string value){double result;return double.TryParse(value,System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out result)?result:0;}
static string DoubleToString(double value,int digits){return value.ToString("R",System.Globalization.CultureInfo.InvariantCulture);}static bool MathIsValidNumber(double value){return !double.IsNaN(value)&&!double.IsInfinity(value);}
static bool FileIsExist(string path,int flags){return File.Exists(Resolve(path));}
static int FileOpen(string path,int flags,char delimiter=','){
 try{string resolved=Resolve(path);Directory.CreateDirectory(Path.GetDirectoryName(resolved));bool read=(flags&FILE_READ)!=0,write=(flags&FILE_WRITE)!=0;
 var f=new FileStream(resolved,write?(read?FileMode.OpenOrCreate:FileMode.Create):FileMode.Open,write?(read?FileAccess.ReadWrite:FileAccess.Write):FileAccess.Read,(flags&FILE_SHARE_WRITE)!=0?FileShare.ReadWrite:((flags&FILE_SHARE_READ)!=0?FileShare.Read:FileShare.None));
 handles[++serial]=f;return serial;}catch(IOException){return -1;}}
static void FileClose(int f){handles[f].Dispose();handles.Remove(f);columns.Remove(f);}static long FileSize(int f){return handles[f].Length;}
static void FileSeek(int f,long at,int origin){handles[f].Position=at;}static long FileReadLong(int f){return new BinaryReader(handles[f],Encoding.UTF8,true).ReadInt64();}
static void FileWriteLong(int f,long value){var w=new BinaryWriter(handles[f],Encoding.UTF8,true);w.Write(value);w.Flush();}static void FileFlush(int f){handles[f].Flush(true);}
static string FileReadString(int f){if(!columns.ContainsKey(f)){var r=new StreamReader(handles[f],Encoding.UTF8,true,1024,true);columns[f]=new Queue<string>((r.ReadLine()??"").Split(','));}return columns[f].Count>0?columns[f].Dequeue():"";}
static uint FileWrite(int f,params string[] values){byte[] bytes=Encoding.UTF8.GetBytes(string.Join(",",values)+"\r\n");handles[f].Write(bytes,0,bytes.Length);return (uint)bytes.Length;}
static bool FileMove(string source,int flags,string destination,int rewrite){try{source=Resolve(source);destination=Resolve(destination);if(File.Exists(destination))File.Replace(source,destination,null);else File.Move(source,destination);return true;}catch(IOException){return false;}}
static bool FileCopy(string source,int sflags,string destination,int dflags){try{source=Resolve(source);destination=Resolve(destination);Directory.CreateDirectory(Path.GetDirectoryName(destination));File.Copy(source,destination,true);return true;}catch(IOException){return false;}}
__SOURCE__
static int Main(string[] args){try{root=args[1];string mode=args[0];Directory.CreateDirectory(root);double lease=0;
 if(mode=="hold") {string marker=Resolve(ProtectionPath("migration.complete"));Directory.CreateDirectory(Path.GetDirectoryName(marker));File.WriteAllText(marker,"1");if(!AcquireProtectionLease(ref lease))throw new Exception("owner not acquired");if(!SaveStopPrice(StopLockFile(42),96)||!SaveStopPrice(ProfitStopPath(42,0,false),100.4))throw new Exception("state not saved");File.WriteAllText(Path.Combine(root,"ready"),"ready");var deadline=DateTime.UtcNow.AddSeconds(30);while(!File.Exists(Path.Combine(root,"release"))&&DateTime.UtcNow<deadline)System.Threading.Thread.Sleep(20);ReleaseProtectionLease(lease);return 0;}
 if(mode=="probe") {if(AcquireProtectionLease(ref lease))throw new Exception("second process acquired active owner");Console.WriteLine("PASS independent process cannot acquire active account owner");return 0;}
 if(mode=="read") {if(!AcquireProtectionLease(ref lease)||lease<2)throw new Exception("restart fence failed");if(LockedStop(42)!=100.4||OriginalLockedStop(42)!=96)throw new Exception("accepted authority regressed");ReleaseProtectionLease(lease);Console.WriteLine("PASS independent process recovers shared profit lock and advances fence after owner exit");return 0;}
 throw new Exception("Unknown fixture mode");}catch(Exception e){Console.Error.WriteLine(e);return 1;}}
}'''.replace('__SOURCE__',code)
Path('build-output/SharedProtectionFixture.cs').write_text(fixture)
