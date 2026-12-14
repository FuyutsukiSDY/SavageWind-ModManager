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
 static bool startedCheck,onlineHandoff;
 static async void StartupCheck(){
  if(startedCheck)return;startedCheck=true;
  try{string url="https://github.com/"+Repo()+"/releases/latest/download/";
   var latest=await Task.Run(()=>VerifyOnline(Small(url+"manager-version.txt"),Small(url+"manager-version.sig")));
   if(win.IsVisible && new Version(latest[0])>new Version(OnlineRelease.Version))win.Title+="  ·  管理器有新版 "+latest[0]+"（更新与回滚）";
  }catch(Exception){ /* Offline, missing releases and invalid signatures leave the launcher unchanged. */ }
 } static void Fetch(string u,Stream dest,long max,Action<long> report=null){ServicePointManager.SecurityProtocol|=SecurityProtocolType.Tls12;var req=(HttpWebRequest)WebRequest.Create(u);req.Timeout=20000;req.ReadWriteTimeout=30000;req.UserAgent="SW-ModManager";using(var r=req.GetResponse())using(var src=r.GetResponseStream()){if(r.ResponseUri.Scheme!="https"||r.ContentLength>max)throw new IOException("下载超限或连接不安全。");byte[] b=new byte[81920];var timer=Stopwatch.StartNew();long len=0;int n;while((n=src.Read(b,0,b.Length))>0){len+=n;if(len>max)throw new IOException("下载超限。");dest.Write(b,0,n);if(report!=null&&(timer.ElapsedMilliseconds>=100||len==max)){report(len);timer.Restart();}}}}
 static byte[] Small(string u){using(var s=new MemoryStream()){Fetch(u,s,8192);return s.ToArray();}}
 internal static string[] VerifyOnline(byte[] data,byte[] sig){using(var rsa=new RSACryptoServiceProvider()){rsa.PersistKeyInCsp=false;rsa.FromXmlString(OnlineRelease.PublicKey);if(!rsa.VerifyData(data,CryptoConfig.MapNameToOID("SHA256"),sig))throw new IOException("发布者签名无效。");}var f=Encoding.ASCII.GetString(data).Trim().Split('|');if(f.Length!=3||!Regex.IsMatch(f[0],@"\A(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\z")||!Regex.IsMatch(f[1],@"\A[a-fA-F0-9]{64}\z")||long.Parse(f[2])<1||long.Parse(f[2])>268435456)throw new IOException("更新清单无效。");return f;}
 static async void ManagerOnline(){if(busy||!CanCloseStudio())return;var panel=Find<StackPanel>("ManagerDownload");try{Idle();if(Dirty()||Pending()||!new System.Collections.Generic.HashSet<string>(current).SetEquals(Selected()))throw new Exception("请先保存设置并应用待处理的更改。");string repo=Repo(),baseUrl="https://github.com/"+repo+"/releases/",latest=baseUrl+"latest/download/";busy=true;win.IsEnabled=false;log.Text="正在连接 GitHub · "+repo+"…";
 var manifest=await Task.Run(()=>Small(latest+"manager-version.txt"));
 log.Text="GitHub 已连接 · "+repo+"\n正在验证发布签名…";
 var f=await Task.Run(()=>VerifyOnline(manifest,Small(latest+"manager-version.sig")));
 log.Text="GitHub 已连接 · "+repo+"\n本机管理器　"+OnlineRelease.Version+"\n线上版本　　"+f[0]+"　·　签名已验证\n\n";if(new Version(f[0])<=new Version(OnlineRelease.Version)){log.Text+="无需更新。";return;}if(!Confirm("下载并自动安装管理器 "+f[0]+" 并重启？当前版本 "+OnlineRelease.Version+"。"))return;
 string folder=Path.Combine(root,"管理器更新",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);string installer=Path.Combine(folder,"manager-setup.exe");log.Text+="正在下载管理器…";
 long total=long.Parse(f[2]);
 var bar=Find<ProgressBar>("DownloadBar");var label=Find<TextBlock>("DownloadSize");
 panel.Visibility=Visibility.Visible;bar.Maximum=total;
 Action<long> report=bytes=>win.Dispatcher.Invoke(new Action(()=>{
 bar.Value=bytes;
 label.Text=string.Format("{0}　{1:F1}%　 ·　{2:F2} / {3:F2} MiB",bytes==total?"正在校验安装包":"下载进度",100.0*bytes/total,bytes/1048576.0,total/1048576.0);
 }));
 report(0);await Task.Run(()=>{string tmp=installer+".part";try{using(var s=new FileStream(tmp,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){Fetch(baseUrl+"download/v"+f[0]+"/manager-setup.exe",s,total,report);s.Position=0;using(var sha=SHA256.Create())if(s.Length!=long.Parse(f[2])||!string.Equals(BitConverter.ToString(sha.ComputeHash(s)).Replace("-",""),f[1],StringComparison.OrdinalIgnoreCase))throw new IOException("安装程序校验失败。");}File.Move(tmp,installer);}finally{if(File.Exists(tmp))File.Delete(tmp);}});
 label.Text="下载完成　100%　·　安装包校验通过";log.Text+="\n正在覆盖安装管理器，完成后将自动重启。";bar.Maximum=100;bar.Value=0;label.Text="正在准备安装…";
 var psi=new ProcessStartInfo(installer,"--online "+Quote(root)+" "+Process.GetCurrentProcess().Id){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,WorkingDirectory=folder};
 using(var worker=Process.Start(psi)){string line;while((line=await worker.StandardOutput.ReadLineAsync())!=null){
 if(line.StartsWith("P ")){int n=int.Parse(line.Substring(2));bar.Value=n;label.Text=(n<=65?"正在校验并解包":"正在准备替换文件")+"　"+n+"%";}
 else if(line=="RESTART"){label.Text="即将退出，安装完成后会自动重启…";await Task.Delay(250);onlineHandoff=true;win.Close();return;}
 else if(line.StartsWith("FAIL "))throw new IOException(Encoding.UTF8.GetString(Convert.FromBase64String(line.Substring(5))));
 }throw new IOException("安装进程意外结束。");}
 }catch(Exception e){log.Text+="\n"+(e is WebException?"GitHub 连接或传输失败。":"管理器更新未完成。")+" "+e.Message;}finally{panel.Visibility=Visibility.Collapsed;busy=false;win.IsEnabled=true;}}
}
