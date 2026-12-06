using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
partial class Manager {
 static string Repo(){return OnlineRelease.DefaultRepo;}
 static bool startedCheck;
 static async void StartupCheck(){
  if(startedCheck)return;startedCheck=true;
  try{string url="https://github.com/"+Repo()+"/releases/latest/download/";
   var latest=await Task.Run(()=>VerifyOnline(Small(url+"manager-release.txt"),Small(url+"manager-release.sig")));
   if(win.IsVisible && new Version(latest[0])>new Version(OnlineRelease.Version))win.Title+="  ·  管理器有新版 "+latest[0]+"（更新与回滚）";
  }catch(Exception){ /* Offline, missing releases and invalid signatures leave the launcher unchanged. */ }
 } static void Fetch(string u,Stream dest,long max){ServicePointManager.SecurityProtocol|=SecurityProtocolType.Tls12;var req=(HttpWebRequest)WebRequest.Create(u);req.Timeout=20000;req.ReadWriteTimeout=30000;req.UserAgent="SW-ModManager";using(var r=req.GetResponse())using(var src=r.GetResponseStream()){if(r.ResponseUri.Scheme!="https"||r.ContentLength>max)throw new IOException("下载超限或连接不安全。");byte[] b=new byte[81920];long len=0;int n;while((n=src.Read(b,0,b.Length))>0){len+=n;if(len>max)throw new IOException("下载超限。");dest.Write(b,0,n);}}}
 static byte[] Small(string u){using(var s=new MemoryStream()){Fetch(u,s,8192);return s.ToArray();}}
 internal static string[] VerifyOnline(byte[] data,byte[] sig){using(var rsa=new RSACryptoServiceProvider()){rsa.PersistKeyInCsp=false;rsa.FromXmlString(OnlineRelease.PublicKey);if(!rsa.VerifyData(data,CryptoConfig.MapNameToOID("SHA256"),sig))throw new IOException("发布者签名无效。");}var f=Encoding.ASCII.GetString(data).Trim().Split('|');if(f.Length!=3||!Regex.IsMatch(f[0],@"\A\d+\.\d+\.\d+\.\d+\z")||!Regex.IsMatch(f[1],@"\A[a-fA-F0-9]{64}\z")||long.Parse(f[2])<1||long.Parse(f[2])>268435456)throw new IOException("更新清单无效。");return f;}
 static async void ManagerOnline(){if(busy)return;try{Idle();if(Dirty()||Pending()||!new System.Collections.Generic.HashSet<string>(current).SetEquals(Selected()))throw new Exception("请先保存设置并应用待处理的更改。");string repo=Repo(),baseUrl="https://github.com/"+repo+"/releases/",latest=baseUrl+"latest/download/";busy=true;win.IsEnabled=false;log.Text="正在检查管理器版本…";var f=await Task.Run(()=>VerifyOnline(Small(latest+"manager-release.txt"),Small(latest+"manager-release.sig")));if(new Version(f[0])<=new Version(OnlineRelease.Version)){log.Text="管理器已是最新版本 "+OnlineRelease.Version;return;}if(!Confirm("下载已签名的管理器 "+f[0]+"？当前版本 "+OnlineRelease.Version+"。"))return;
 string folder=Path.Combine(root,"管理器更新",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);string installer=Path.Combine(folder,"manager-setup.exe");log.Text="正在下载并校验安装包…";await Task.Run(()=>{string tmp=installer+".part";try{using(var s=new FileStream(tmp,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){Fetch(baseUrl+"download/v"+f[0]+"/manager-setup.exe",s,long.Parse(f[2]));s.Position=0;using(var sha=SHA256.Create())if(s.Length!=long.Parse(f[2])||!string.Equals(BitConverter.ToString(sha.ComputeHash(s)).Replace("-",""),f[1],StringComparison.OrdinalIgnoreCase))throw new IOException("安装程序校验失败。");}File.Move(tmp,installer);}finally{if(File.Exists(tmp))File.Delete(tmp);}});
 log.Text="下载已校验。请关闭管理器，打开已选中的安装程序，选择当前游戏目录覆盖安装。";Process.Start("explorer.exe","/select,"+Quote(installer));MessageBox.Show(win,log.Text,"管理器更新");
 }catch(Exception e){MessageBox.Show(win,e.Message,"管理器更新未完成");}finally{busy=false;win.IsEnabled=true;}}
}
