using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Reflection;
using System.Diagnostics;
using System.Windows.Forms;
using System.Drawing;
using System.Threading.Tasks;
class Setup:Form {
 const string manager="模组管理器.exe";
 static string Check(string root){
 if(!Path.IsPathRooted(root)||!File.Exists(Path.Combine(root,"savagewind.exe"))||!File.Exists(Path.Combine(root,"recomplauncher.json"))||!File.Exists(Path.Combine(root,"sw-manifest.txt")))throw new Exception("请选择包含 savagewind.exe 和版本清单的游戏目录。");
 string v=File.ReadLines(Path.Combine(root,"sw-manifest.txt")).Take(8).FirstOrDefault(x=>x.StartsWith("version 0.6.")||x.StartsWith("version 0.7."));
 if(v==null)throw new Exception("仅支持 Savage Wind 0.6 和 0.7。");
 return v.Substring(8);}
 static void Safe(string root,string n){
 string p=root;
 foreach(var seg in n.Split('/')){
 if(seg==""||seg.EndsWith(".")||seg.Contains("\\")||seg.Contains(":"))throw new Exception("路径无效");
 p=Path.Combine(p,seg);
 if((File.Exists(p)||Directory.Exists(p))&&(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new Exception("安装路径中存在链接，已停止："+p);}}
 static void RestoreVariant(string stage,List<string> names,string root,string basisName,string variant){
 RestoreBytes(stage,names,root,"ModManager/difficulty/"+basisName+".zip","ModManager/difficulty/"+variant+".zip");}
 static void RestoreBytes(string stage,List<string> names,string root,string basisPath,string name){
 Safe(root,name);
 string target=Path.Combine(stage,name), delta=target+".delta";
 using(var reader=new BinaryReader(File.OpenRead(delta)))
 using(var basis=File.OpenRead(Path.Combine(stage,basisPath)))
 using(var output=new FileStream(target,FileMode.CreateNew,FileAccess.ReadWrite)){
 if(reader.ReadUInt32()!=0x31445753)throw new InvalidDataException("组件格式无效");
 byte[] expected=reader.ReadBytes(32);int size=reader.ReadInt32();
 while(reader.BaseStream.Position<reader.BaseStream.Length){
 int offset=reader.ReadInt32(),length=reader.ReadInt32();
 if(length<=0||length>size-output.Length||offset < -1)throw new InvalidDataException("组件大小无效");
 Stream source=reader.BaseStream;if(offset>=0){basis.Position=offset;source=basis;}
 byte[] block=new byte[Math.Min(65536,length)];
 while(length>0){int read=source.Read(block,0,Math.Min(length,block.Length));if(read==0)throw new EndOfStreamException();output.Write(block,0,read);length-=read;}
 }
 output.Position=0;using(var hash=SHA256.Create())if(output.Length!=size||!expected.SequenceEqual(hash.ComputeHash(output)))throw new InvalidDataException("组件还原校验失败");
 }
 File.Delete(delta);names.Remove(name+".delta");names.Add(name);
 }
 static void Install(string root,Action<int> progress,int parentId=0,Action beforeManager=null){
 string v=Check(root);
 foreach(string name in new[]{"模组管理器","savagewind","SW Update","Savage Wind Configuration"})
 foreach(var p in Process.GetProcessesByName(name))try{
 if(p.Id!=parentId && string.Equals(Path.GetDirectoryName(p.MainModule.FileName),root,StringComparison.OrdinalIgnoreCase))throw new Exception("请先退出此目录中的 "+name);
 }catch(InvalidOperationException){}
 string mm=Path.Combine(root,"ModManager");
 if(File.Exists(Path.Combine(mm,"config-restore.pending")))throw new Exception("请先恢复中断的配置操作。");
 if(File.Exists(Path.Combine(mm,"pending.json")))throw new Exception("请先用旧管理器恢复未完成的模组切换。");
 if(!File.Exists(Path.Combine(mm,"state.json"))&&Directory.Exists(Path.Combine(mm,"original")))throw new Exception("发现旧资源备份但缺少状态记录，请先恢复 state.json。");
 string temp=Path.Combine(root,".swsetup-"+Guid.NewGuid().ToString("N"));
 string stage=Path.Combine(temp,"new"),bak=Path.Combine(temp,"old");
 var names=new List<string>();var done=new List<string>();bool keep=false;
 Directory.CreateDirectory(stage);
 try{
 using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("bundle")){
 using(var sha=SHA256.Create())if(BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","")!="@HASH@")throw new Exception("安装包校验失败。");
 stream.Position=0;
 using(var z=new ZipArchive(stream,ZipArchiveMode.Read)){
 foreach(var item in z.Entries){
 string n=item.FullName;Safe(root,n);names.Add(n);
 string dst=Path.Combine(stage,n);Directory.CreateDirectory(Path.GetDirectoryName(dst));item.ExtractToFile(dst);
 progress(65*names.Count/z.Entries.Count);}}}
 RestoreBytes(stage,names,root,"ModManager/ModStudio.exe","ModManager/pouch_resources.exe");
 RestoreBytes(stage,names,root,"ModManager/ModStudio.exe","ModManager/difficulty-fix.exe");
 RestoreBytes(stage,names,root,"ModManager/ModStudio.exe","ModManager/gameplay/makebnp.exe");
 RestoreVariant(stage,names,root,"sword09","sword12");
 RestoreVariant(stage,names,root,"sword07","sword08");
 RestoreVariant(stage,names,root,"map01","map02");
 foreach(string f in new[]{"state.json","library.txt"}){
 string n="ModManager/"+f;Safe(root,n);
 if(File.Exists(Path.Combine(root,n)))continue;
 if(f=="library.txt"&&v.StartsWith("0.7."))continue;
 names.Add(n);File.WriteAllText(Path.Combine(stage,n),f=="state.json"?"{\"names\":[],\"original\":{},\"live\":{}}":"mods");}
 names.Remove(manager);names.Add(manager);
 if(beforeManager!=null)beforeManager();
 foreach(string n in names){
 string dst=Path.Combine(root,n),src=Path.Combine(stage,n),old=Path.Combine(bak,n);
 Directory.CreateDirectory(Path.GetDirectoryName(dst));
 if(File.Exists(dst)){
 Directory.CreateDirectory(Path.GetDirectoryName(old));File.Replace(src,dst,old);
 }else File.Move(src,dst);
 done.Add(n);progress(65+35*done.Count/names.Count);}
 }catch{
 keep=true;done.Reverse();
 try{foreach(var n in done){string dst=Path.Combine(root,n),old=Path.Combine(bak,n);
 if(File.Exists(old))File.Replace(old,dst,null);else File.Delete(dst);}keep=false;}
 catch{throw new Exception("还原未完成，请保留安装备份："+bak);}throw;
 }finally{if(!keep)try{Directory.Delete(temp,true);}catch{}}
 }
 TextBox path=new TextBox();Label info=new Label();Button install=new Button();ProgressBar bar=new ProgressBar();bool busy;
 void Put(Control c,int x,int y,int w,int h,string text){c.SetBounds(x,y,w,h);c.Text=text;Controls.Add(c);}
 Setup(){
 Text="旷野之息模组管理器 · 最终版 v3.182879δ";Font=new Font("Microsoft YaHei UI",10);AutoScaleMode=AutoScaleMode.Dpi;
 ClientSize=new Size(640,345);StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
 BackColor=Color.FromArgb(23,27,33);ForeColor=Color.White;
 Put(new Label{Font=new Font("SimSun",16,FontStyle.Bold)},24,22,595,36,"旷野之息模组管理器   /   v3.182879δ");
 Put(new Label(),24,69,595,26,"选择 Savage Wind 游戏目录，自动识别 0.6 / 0.7");
 Put(path,24,105,465,30,"");var browse=new Button();Put(browse,500,101,115,34,"浏览目录…");
 Put(info,24,147,590,44,"");info.ForeColor=Color.LightSkyBlue;
 Put(new Label(),24,192,595,48,"保留存档、游戏设置、模组库和启用状态。存档编辑需要 Edge WebView2 运行库。");
 Put(bar,24,249,590,9,"");Put(install,445,277,170,43,"安装管理器");
 foreach(var b in new[]{browse,install}){b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;b.BackColor=b==install?Color.FromArgb(19,127,135):Color.FromArgb(53,65,78);}
 browse.Click+=(a,e)=>{using(var dlg=new FolderBrowserDialog{Description="选择含 savagewind.exe 的目录",ShowNewFolderButton=false,SelectedPath=path.Text})if(dlg.ShowDialog()==DialogResult.OK)path.Text=dlg.SelectedPath;};
 path.TextChanged+=(a,e)=>{try{string d=Target();info.Text="已识别 SW "+Check(d);install.Text=File.Exists(Path.Combine(d,manager))?"更新管理器":"安装管理器";install.Enabled=true;}catch(Exception ex){info.Text=ex.Message;install.Enabled=false;}};
 install.Enabled=false;string here=AppDomain.CurrentDomain.BaseDirectory;if(File.Exists(Path.Combine(here,"savagewind.exe")))path.Text=here;
else {var parent=Directory.GetParent(here.TrimEnd('\\'));if(parent!=null&&parent.Name=="管理器更新"&&parent.Parent!=null&&File.Exists(Path.Combine(parent.Parent.FullName,"savagewind.exe")))path.Text=parent.Parent.FullName;}
 FormClosing+=(a,e)=>{if(busy)e.Cancel=true;};
 install.Click+=async(a,e)=>{try{
 string d=Target();busy=true;install.Enabled=browse.Enabled=path.Enabled=false;
 int last=-1;await Task.Run(()=>Install(d,x=>{if(last!=x){last=x;BeginInvoke(new Action(()=>bar.Value=x));}}));
 busy=false;if(MessageBox.Show(this,"安装完成。现在打开管理器？","完成",MessageBoxButtons.YesNo)==DialogResult.Yes)Process.Start(new ProcessStartInfo(Path.Combine(d,manager)){WorkingDirectory=d});
 Close();
 }catch(Exception ex){busy=false;install.Enabled=browse.Enabled=path.Enabled=true;MessageBox.Show(this,ex.Message,"操作未完成");}};
 }
 string Target(){return Path.GetFullPath(path.Text.Trim().Trim('"')).TrimEnd('\\');}
 [STAThread]static int Main(string[] args){
 if(args.Length==3&&args[0]=="--online"){
 string d=Path.GetFullPath(args[1]);bool handoff=false;string result=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"update-result.txt");
 try{using(var parent=Process.GetProcessById(int.Parse(args[2]))){
 if(!string.Equals(parent.MainModule.FileName,Path.Combine(d,manager),StringComparison.OrdinalIgnoreCase))throw new Exception("更新发起程序与目录不一致。");
 int last=-1;Install(d,x=>{if(!handoff&&last!=x){Console.WriteLine("P "+x);last=x;}},parent.Id,()=>{
 Console.WriteLine("RESTART");if(!parent.WaitForExit(20000))throw new Exception("旧管理器未退出。");handoff=true;});}
 File.WriteAllText(result,"安装完成。");
 Process.Start(new ProcessStartInfo(Path.Combine(d,manager)){WorkingDirectory=d});return 0;
 }catch(Exception ex){File.WriteAllText(result,ex.Message);
 if(!handoff)Console.WriteLine("FAIL "+Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(ex.Message)));
 else try{Process.Start(new ProcessStartInfo(Path.Combine(d,manager),"--update-result "+((char)34)+result+((char)34)){WorkingDirectory=d});}catch{}
 return 1;}}
 if(args.Length==2&&args[0]=="--test"&&File.Exists(Path.Combine(args[1],".setup-test"))){
 try{Install(args[1],x=>{});return 0;}catch(Exception e){File.WriteAllText(Path.Combine(args[1],"failure.txt"),e.ToString());return 1;}}
 Application.EnableVisualStyles();Application.Run(new Setup());return 0;}
}

