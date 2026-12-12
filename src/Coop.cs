using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Web.Script.Serialization;
using D=System.Collections.Generic.Dictionary<string,object>;
using P=System.IO.Path;
partial class Manager {
 static void CoopPane(){
    var panel=panes[17];panel.Children.Clear();
    var folder=P.Combine(root,"Co-op");
    var file=P.Combine(root,"extracted","swgame.dll.id");
    string id=File.Exists(file)?File.ReadAllText(file).Trim():"未找到";
    bool ok=id=="82b4531e3d8307d8"||id=="4b84ee9f4e2915de";
    panel.Children.Add(Note("Savage Wind Co-op  0.6.2    ·    协议 125    /    实验性支持 SW 0.7.1-beta.1"));
    var summary=new StackPanel();
    summary.Children.Add(new TextBlock{Text=(ok?"构建标识匹配   ·   ":"构建不匹配   ·   ")+id,Foreground=ColorOf(ok?"#75DFBA":"#FFBE74"),FontWeight=FontWeights.SemiBold});
    summary.Children.Add(Note("已应用   "+(current.Length==0?"原版":String.Join("  +  ",current))));
    var state=P.Combine(home,"state.json");
    if(File.Exists(state)){
      var js=new JavaScriptSerializer{MaxJsonLength=int.MaxValue};
      var ids=FieldList(js.Deserialize<D>(File.ReadAllText(state)),"difficulty").OfType<string>().ToArray();
      var names=js.Deserialize<D[]>(File.ReadAllText(P.Combine(home,"difficulty","catalog.json"))).Where(x=>ids.Contains(Field(x,"id"))).Select(x=>Field(x,"name"));
      summary.Children.Add(new TextBlock{Text="高难度   "+(ids.Length==0?"未启用":String.Join("  ·  ",names)),TextWrapping=TextWrapping.Wrap});
    }
    panel.Children.Add(new Border{Background=ColorOf("#1D292D"),Padding=new Thickness(16),CornerRadius=new CornerRadius(7),Child=summary});
    var bar=new WrapPanel();panel.Children.Add(bar);
    var msg=Note(Directory.Exists(folder)?"已检测到 Co-op 目录，启动前将检查文件。":"首次使用可在线安装，或选择原版 SavageWind-Coop.zip。");
    var progress=new ProgressBar{Height=4,Maximum=100,Visibility=Visibility.Collapsed,Foreground=ColorOf("#4EB8FF")};
    panel.Children.Add(progress);panel.Children.Add(msg);
    Action<string,string> add=(label,action)=>{
        var btn=ToolBtn(label);btn.Margin=new Thickness(0,12,8,9);btn.Padding=new Thickness(13,8,13,8);bar.Children.Add(btn);
        btn.IsEnabled=ok;
        if(action=="launch")btn.Background=ColorOf("#0976BC");
        btn.Click+=async(s,e)=>{
           if(busy)return;
           try{
             Idle();if(apply.IsEnabled||Pending()||Dirty())throw new Exception("请先应用模组并保存设置。");
             string arg=action=="launch"?"prepare":action;
             if(action=="install"&&!Confirm("下载并校验 Jaumjvrs 发布的 Co-op 0.6.2，安装到当前游戏目录？"))return;
             if(action=="local"||action=="compare"){
                var f=new Microsoft.Win32.OpenFileDialog{Filter=action=="local"?"Co-op 原版压缩包|*.zip":"联机配置|*.json"};
                if(f.ShowDialog(win)!=true)return;arg=(action=="local"?"install":"compare")+" "+Quote(f.FileName);
             }
             if(action=="export"){
                var f=new Microsoft.Win32.SaveFileDialog{Filter="联机配置|*.json",FileName="SW-Coop-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".json"};
                if(f.ShowDialog(win)!=true)return;arg+=" "+Quote(f.FileName);
             }
             busy=true;win.IsEnabled=false;progress.Visibility=Visibility.Visible;progress.IsIndeterminate=true;
             msg.Text=status.Text="正在处理联机配置…";
             var si=new ProcessStartInfo(P.Combine(home,"python","python.exe"),"-X utf8 -u "+Quote(P.Combine(home,"coop.py"))+" "+arg){
               WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
             using(var proc=Process.Start(si)){
               var errors=proc.StandardError.ReadToEndAsync();string line;
               while((line=await proc.StandardOutput.ReadLineAsync())!=null){
                  msg.Text=line;int value;
                  if(line.EndsWith("%")&&Int32.TryParse(line.TrimEnd('%').Split(' ').Last(),out value)){progress.IsIndeterminate=false;progress.Value=value;}
               }
               await Task.Run(()=>proc.WaitForExit());var err=await errors;
               if(proc.ExitCode!=0){if(err!="")msg.Text=err;return;}
             }
             if(action=="launch"){
               var start=new ProcessStartInfo(P.Combine(folder,"Savage Wind Co-op.exe")){WorkingDirectory=folder,UseShellExecute=false};
               start.EnvironmentVariables["SAVAGEWIND_COOP_MODS"]="0";
               // This adapter is pinned to a tested release. Do not update between validation and launch.
               start.EnvironmentVariables["SAVAGEWIND_COOP_UPDATE"]="0";
               start.EnvironmentVariables.Remove("SAVAGEWIND_ROMFS_OVERLAY");
               Process.Start(start);msg.Text+="   ·   已打开联机启动器";
             }else if(arg.StartsWith("install"))CoopPane();
           }catch(Exception ex){msg.Text=ex.Message;}
           finally{busy=false;win.IsEnabled=true;progress.Visibility=Visibility.Collapsed;Update();}
        };
    };
    if(Directory.Exists(folder)){add("启动联机","launch");add("检查插件","verify");add("重新生成联机资源","rebuild");}
    else{add("下载并安装","install");add("从 ZIP 安装","local");}
    add("导出配置","export");add("对比队友配置","compare");
    Section(panel,"联机前请确认");
    panel.Children.Add(Note("先在「模组」和「高难度」应用选择，再从本页启动。可比较模组顺序、组件、DLL 和资源摘要。配置不含存档，请导出到新文件。"));
    panel.Children.Add(Note("首次启动及配置变化后自动生成联机资源。建房、加入、分屏和存档管理使用作者的联机界面。右下角「开始游戏」仍启动单机。联机进度独立，建议先备份存档。"));
    var saves=P.Combine(folder,"play","save");
    if(Directory.Exists(saves))LinkRow(17,"默认联机进度 · 与单机存档分开","打开联机存档",()=>Process.Start("explorer.exe",Quote(saves)));
    LinkRow(17,"Jaumjvrs · 当前适配固定为 0.6.2","作者与下载 ↗",()=>Process.Start("https://github.com/Jaumjvrs/SavageWind-Coop/releases/tag/v0.6.2"));
 }
}
