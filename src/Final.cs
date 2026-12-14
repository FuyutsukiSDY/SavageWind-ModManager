using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shell;
using System.Windows.Input;
using P=System.IO.Path;

partial class Manager {
 const string Edition="v3.182879δ";
 static string Pref(string key){return P.Combine(home,key);}
 static bool Restoring(){return File.Exists(Pref("config-restore.pending"));}
 static void InitEdition(){
 var chrome=new WindowChrome{CaptionHeight=48,ResizeBorderThickness=new Thickness(6),GlassFrameThickness=new Thickness(0),CornerRadius=new CornerRadius(0),UseAeroCaptionButtons=false};
 WindowChrome.SetWindowChrome(win,chrome);
 WindowChrome.SetIsHitTestVisibleInChrome(Find<StackPanel>("TopActions"),true);
 var frame=(Grid)win.Content;
 win.StateChanged+=(a,b)=>{
 bool max=win.WindowState==WindowState.Maximized;
 frame.Margin=max?new Thickness(SystemParameters.WindowResizeBorderThickness.Left+4):new Thickness(0);
 Find<System.Windows.Shapes.Path>("MaxMark").Data=Geometry.Parse(max?"M0,3 H8 V11 H0 Z M3,3 V0 H11 V8 H8":"M0,0 H10 V10 H0 Z");};
 ButtonAction("Dismiss",()=>win.Close());
 ButtonAction("Minimize",()=>win.WindowState=WindowState.Minimized);
 ButtonAction("Maximize",()=>win.WindowState=win.WindowState==WindowState.Maximized?WindowState.Normal:WindowState.Maximized);
 ButtonAction("Help",()=>HelpPage(1));
 win.PreviewKeyDown+=(a,b)=>{
 if(Find<Grid>("Opening").IsVisible){if(b.Key==Key.Escape||b.Key==Key.Space||b.Key==Key.Enter)EndOpening();b.Handled=true;}
 else if(b.Key==Key.F1&&!busy){HelpPage(1);b.Handled=true;}};
 Find<Grid>("Opening").MouseLeftButtonDown+=(a,b)=>{b.Handled=true;EndOpening();};
 Find<Image>("Crest").Source=((System.Windows.Media.Imaging.BitmapFrame)win.Icon).Decoder.Frames.OrderByDescending(x=>x.PixelWidth).First();
 }
 static bool openingDone;
 static void EndOpening(){
 if(openingDone)return;openingDone=true;
 Find<Grid>("Opening").Visibility=Visibility.Collapsed;
 if(Restoring())HelpPage(2);
 else if(!File.Exists(Pref("intro.done")))HelpPage(0);
 }
 static async void OpenEdition(){
 if(!AnimateUI()||File.Exists(Pref("splash.off"))){EndOpening();return;}
 var layer=Find<Grid>("Opening");layer.Visibility=Visibility.Visible;
 var sky=Find<Canvas>("Starlight");var r=new Random(3182879);
 for(int i=0;i<62;i++){
 double size=1+r.NextDouble()*2.5;
 var star=new System.Windows.Shapes.Ellipse{Width=size,Height=size,Fill=ColorOf(i%5==0?"#F5D798":"#ABEBDE"),Opacity=.25+r.NextDouble()*.6};
 Canvas.SetLeft(star,r.Next(16,1180));Canvas.SetTop(star,r.Next(16,565));sky.Children.Add(star);
 var travel=new TranslateTransform();star.RenderTransform=travel;
 Glide(travel,TranslateTransform.YProperty,0,1450+r.Next(520),10+r.Next(46));
 Glide(travel,TranslateTransform.XProperty,0,1500+r.Next(500),-15-r.Next(68));}
 foreach(string id in new[]{"CurrentA","CurrentB"}){
 var path=Find<System.Windows.Shapes.Path>(id);
 path.BeginAnimation(System.Windows.Shapes.Shape.StrokeDashOffsetProperty,new DoubleAnimation(1300,0,TimeSpan.FromMilliseconds(id=="CurrentA"?1270:1590)){EasingFunction=new QuadraticEase{EasingMode=EasingMode.EaseOut}});
 }
 var ridge=new TranslateTransform();Find<FrameworkElement>("Ridge").RenderTransform=ridge;
 Glide(ridge,TranslateTransform.XProperty,0,1750,56);
 var crest=Find<Image>("Crest");var move=new TranslateTransform();crest.RenderTransform=move;
 Glide(move,TranslateTransform.YProperty,0,800,52);Glide(move,TranslateTransform.XProperty,0,810,-28);Fade(crest,1,580,0);
 var text=Find<StackPanel>("Signature");text.Opacity=0;
 await Task.Delay(310);if(openingDone||!win.IsVisible)return;
 EnterPage(text);Fade(text,1,510,0);
 await Task.Delay(1250);if(openingDone||!win.IsVisible)return;
 Fade(layer,0,270);await Task.Delay(285);if(win.IsVisible)EndOpening();
 }
 static void Tint(Button b,bool selected){
 var old=(b.Background as SolidColorBrush);
 var next=(SolidColorBrush)ColorOf(selected?"#1D3A45":"#001D3A45");
 var paint=new SolidColorBrush(next.Color);b.Background=paint;
 if(old!=null&&b.IsLoaded&&AnimateUI()&&old.Color!=next.Color)
 paint.BeginAnimation(SolidColorBrush.ColorProperty,new ColorAnimation(old.Color,next.Color,TimeSpan.FromMilliseconds(190)){FillBehavior=FillBehavior.Stop});
 var t=(StackPanel)b.Content;
 var shift=t.RenderTransform as TranslateTransform;
 if(shift==null){shift=new TranslateTransform();t.RenderTransform=shift;}
 Glide(shift,TranslateTransform.XProperty,selected?4:0,195);
 }
 static int helpTab,step;
 static TextBlock CopyText(string text,double size,string color){
 return new TextBlock{Text=text,FontSize=size,Foreground=ColorOf(color),TextWrapping=TextWrapping.Wrap,LineHeight=size+9};}
 static StackPanel Article(StackPanel where,string title,string text,bool accent=false){
 var contents=new StackPanel();var head=CopyText(title,accent?19:15,accent?"#AEF1E0":"#E8F0F2");head.FontWeight=FontWeights.SemiBold;contents.Children.Add(head);
 if(text!=""){var desc=CopyText(text,14,"#B8CDD5");desc.Margin=new Thickness(0,6,0,0);contents.Children.Add(desc);}
 where.Children.Add(new Border{Background=ColorOf(accent?"#163236":"#1D2831"),CornerRadius=new CornerRadius(10),Padding=new Thickness(18,13,18,13),Margin=new Thickness(0,0,10,10),Child=contents});
 return contents;}
 static Button CommandLink(Panel host,string text,Action run,bool accent=false){
 var btn=ToolBtn(text);btn.Margin=new Thickness(0,8,9,5);btn.Padding=new Thickness(14,7,14,7);
 if(accent){btn.Background=ColorOf("#196C70");btn.Foreground=Brushes.White;}
 btn.Click+=(a,b)=>Guard(run);host.Children.Add(btn);return btn;}
 static void HelpPage(int tab){if(busy)return;helpTab=tab;Page(20);}
 static readonly string[][] Topics={
 new[]{"导入模组与优先级","先选一个底包，再导入 BNP 或 SWMM 附加包。有底包时优先保留底包，其次是 SWMM、UKMM 和 Wii U，最后是 BNP。无底包时按合并列表从上到下优先，拖动左侧把手即可排序。查看冲突详情，选择需要保留的字段，再应用模组。", "2"},
 new[]{"黑屏、崩溃或 DLL 未识别","先退出游戏，记录底包、选项和出错位置。到模组页查看诊断，核对游戏版本及本机编译缓存。处理器型号相同也可能有不同构建，请勿复制他人的 DLL。","2"},
 new[]{"高难度和资源表","使用含失落遗迹的底包或终焉之诗。地图、试炼等按分组选择，先测试单项再叠加。切换底包前可在配置备份中创建快照。","14"},
 new[]{"背包扩容与快捷栏","具备本机容量组件时，默认近战、弓、盾各 100 格，防具 400 件。装备优先为各 200 格、防具 208 件。适配构建的两档方案同时支持材料堆叠 9999。停用后重新保存可能丢失超过 999 的部分。切换前检查所有档位的持有量。存档页的容量按钮只修改解锁数量。","4"},
 new[]{"存档、绑定与还原","绑定针对当前默认存档目录的全部档位。切换方案后，管理器会在启动前检查。单个档位写回前会保留旧档，可在该档位点击还原。配置备份不含存档。","4"},
 new[]{"地图跟随与路线","勾选实时导航，从本管理器启动并读档，切回地图即可定位。游戏会开放本机控制端口，其他本机程序也能访问。拖动地图可暂停跟随，点林克重新定位。路线显示各点间的直线距离。","18"},
 new[]{"制作与导出","先选择来源，再编辑场景、事件、模型和装备。导出到独立模组，保留原资源。模型互换后请检查骨骼、材质和物理文件是否匹配。","19"},
 new[]{"管理器和游戏更新","管理器更新与游戏更新分开进行。更新游戏前还原模组，备份存档及配置。新游戏版本可能需要重新建立本机编译缓存。","5"}
 };
 static void FinishIntro(int dest){
 File.WriteAllText(Pref("intro.done"),Edition);step=0;Page(dest);}
 static void HelpPane(){
 var p=panes[20];p.Children.Clear();
 var tabs=new WrapPanel{Margin=new Thickness(0,0,0,12)};p.Children.Add(tabs);
 foreach(var name in new[]{"新手引导","使用手册","配置备份","关于与鸣谢"}){
 int id=tabs.Children.Count;CommandLink(tabs,name,()=>{if(id==3)Page(12);else HelpPage(id);},id==helpTab);}
 if(helpTab==0){
 var titles=new[]{"先确认游戏目录","选择底包和附加模组","保护进度，准备出发"};
 var notes=new[]{"右上角可切换游戏版本。第一次使用时，请先检查游戏文件和 DLC，确认原版能够进入。当前目录\n"+root,
 "打开模组页，选择一个底包。按需添加 BNP 或 SWMM，预检冲突后再点应用。以后可以保存多套方案切换，应用期间请勿退出。",
 "建议先在存档页绑定当前方案，并在配置备份页创建快照。开启实时导航后，从底部开始游戏即可，读档后切回地图查看位置。游戏运行时暂时锁定模组和存档写入。"};
 var body=Article(p,"0"+(step+1)+"   /   03      "+titles[step],notes[step],true);
 var progress=new Grid{Height=3,Margin=new Thickness(0,18,0,10),Background=ColorOf("#325459")};
 var line=new Border{Background=ColorOf("#89E4C9"),RenderTransformOrigin=new Point(0,.5)};
 var zoom=new ScaleTransform();line.RenderTransform=zoom;Glide(zoom,ScaleTransform.ScaleXProperty,(step+1)/3.0,290,step/3.0);progress.Children.Add(line);body.Children.Add(progress);
 var bar=new WrapPanel();body.Children.Add(bar);
 if(step>0)CommandLink(bar,"上一步",()=>{step--;HelpPage(0);});
 CommandLink(bar,step==2?"完成并返回首页":"下一步",()=>{if(step==2)FinishIntro(0);else{step++;HelpPage(0);}},true);
 CommandLink(bar,step==2?"前往模组":"跳过引导",()=>FinishIntro(step==2?2:0));
 var more=Article(p,"随时回来","按 F1 或点击顶部的使用帮助，可重新查看引导、查找常见问题并管理配置快照。");
 var toggle=new CheckBox{Content="启动时显示冬月片头",IsChecked=!File.Exists(Pref("splash.off")),Margin=new Thickness(0,9,0,0),Padding=new Thickness(10,6,10,6)};
 toggle.Click+=(a,b)=>Guard(()=>{if(toggle.IsChecked==true)File.Delete(Pref("splash.off"));else File.WriteAllText(Pref("splash.off"),"off");});more.Children.Add(toggle);
 EnterPage(body);
 }else if(helpTab==1){
 var q=new TextBox{Margin=new Thickness(0,0,10,12),Padding=new Thickness(10,7,10,7),ToolTip="搜索关键词"};
 p.Children.Add(CopyText("搜索帮助　例如「崩溃」「背包」「地图」",13,"#A7C6CD"));p.Children.Add(q);
 var result=new StackPanel();p.Children.Add(result);
 Action filter=()=>{result.Children.Clear();foreach(var topic in Topics){
 var item=topic;if((item[0]+item[1]).IndexOf(q.Text.Trim(),StringComparison.OrdinalIgnoreCase)<0)continue;
 var card=Article(result,item[0],item[1]);CommandLink(card,"前往"+(item[2]=="18"?"地图导航":item[2]=="19"?"模组制作":titles[int.Parse(item[2])]),()=>Page(int.Parse(item[2]))).HorizontalAlignment=HorizontalAlignment.Left;}
 if(result.Children.Count==0)result.Children.Add(CopyText("没有匹配的条目，请换个关键词。",14,"#B9D0D8"));};
 q.TextChanged+=(a,b)=>filter();filter();
 }else BackupPane(p);
 }
 static void History(){
 var p=panes[12];
 var c=Article(p,"冬月爱吃沙丁鱼   /   旷野之息模组管理器","最终版   "+Edition+"     ·     Savage Wind "+build.Split('-')[0],true);
 var bar=new WrapPanel();c.Children.Add(bar);CommandLink(bar,"使用手册",()=>HelpPage(1));CommandLink(bar,"配置备份",()=>HelpPage(2));
 Section(p,"开发历程");
 Article(p,"起点   ·   从手动替换到模组方案","整合底包切换与原始资源还原，逐步加入 BNP、SWMM、冲突分析和在线更新。");
 Article(p,"兼容   ·   让不同构建读到对应的资源","排查复苏神庙附近的紫怪崩溃，修正资源表与事件合并，增加本机 DLL 识别和扩容校验。");
 Article(p,"最终版   ·   把制作与探索放进同一扇窗","加入三维地形、模型预览、事件与装备编辑、路线标记、方案绑定和可恢复的配置快照。感谢每一位提供存档、日志与复现路线的群友。");
 }


 static string serverKey;
 static void BackupPane(StackPanel p){
 string dir=Pref("ConfigBackups");
 var card=Article(p,"配置快照","保存单机和联机设置、自选封面、已应用的底包和模组顺序、组件选择、容量、高难度、玩法、冲突选择、存档绑定、外观偏好、地图设置和路线。默认只保存配置。勾选下方选项后另存同版本游戏程序和原版解包资源。请将同名的 .zip、.game、.proof 保存在一起。两种备份都不含存档、模组库和制作工程。",true);
 var include=new CheckBox{Content="同时备份原版游戏（需要更多磁盘空间）",Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,9,0,0)};
 include.Foreground=ColorOf("#BFE6F0");if(!Restoring())card.Children.Add(include);
 var buttons=new WrapPanel();card.Children.Add(buttons);
 if(Restoring())CommandLink(buttons,"恢复中断操作",()=>BackupAction("recover",""),true);
 else CommandLink(buttons,"创建配置备份",()=>BackupAction(include.IsChecked==true?"full":"save",""),true);
 CommandLink(buttons,"打开备份目录",()=>{Directory.CreateDirectory(dir);Folder("ModManager/ConfigBackups");});
 CommandLink(buttons,"刷新",()=>HelpPage(2));
 Section(p,"本机备份   /   恢复前会再次备份当前配置");
 var archives=Directory.Exists(dir)?Directory.GetFiles(dir,"*.zip").OrderByDescending(x=>File.GetLastWriteTimeUtc(x)).ToArray():new string[0];
 if(archives.Length==0)p.Children.Add(CopyText("暂无备份。建议在切换底包或更新游戏前创建。",14,"#AEC6D0"));
 foreach(string path in archives){
 string n=P.GetFileName(path);
 var line=new DockPanel{Margin=new Thickness(0,0,10,5)};
 var full=P.ChangeExtension(path,".game");
 if(File.Exists(full)){
 var restore=CommandLink(line,"完整备份恢复",()=>BackupAction("fullpreview",n),true);DockPanel.SetDock(restore,Dock.Right);}
 var btn=CommandLink(line,File.Exists(full)?"恢复配置":"检查并恢复",()=>BackupAction("preview",n));DockPanel.SetDock(btn,Dock.Right);
 var text=CopyText(P.GetFileNameWithoutExtension(n)+"    ·    "+(File.Exists(full)?(new FileInfo(full).Length/1073741824.0).ToString("F2")+" GiB":Math.Max(1,(new FileInfo(path).Length+1023)/1024)+" KB"),14,"#DFEFF3");text.VerticalAlignment=VerticalAlignment.Center;line.Children.Add(text);p.Children.Add(line);}
 }
 static Task<string> BackupTool(string args){
 return Task.Run(()=>{
 var si=new ProcessStartInfo(Pref("python/python.exe"),"-B -X utf8 "+Quote(Pref("settings_backup.py"))+" "+args){WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=System.Text.Encoding.UTF8,StandardErrorEncoding=System.Text.Encoding.UTF8};
 using(var p=Process.Start(si)){
 var err=p.StandardError.ReadToEndAsync();string result=p.StandardOutput.ReadToEnd().Trim();p.WaitForExit();
 if(p.ExitCode!=0)throw new Exception(result+"\n"+err.Result);return result;}
 });}
 static async Task StopMapForRestore(){
 if(connecting)throw new Exception("请等地图初始化完成。");
 if(server!=null&&!server.HasExited){
 var url=mapUrl;if(url==null)throw new Exception("请重新启动管理器后再恢复。");
 DisposeMap();
 await Task.Run(()=>{
 var req=System.Net.WebRequest.CreateHttp(new Uri(new Uri(url),"api/quit"));
 req.Method="POST";req.Proxy=null;req.AllowAutoRedirect=false;req.Timeout=5000;req.Headers["X-BotW-Progress"]="1";req.Headers["X-Manager-Key"]=serverKey;req.ContentLength=0;
 using(var resp=req.GetResponse()){}
 if(!server.WaitForExit(8000))throw new Exception("地图仍在退出，请稍后重试。");});
 }
 if(server!=null)server.Dispose();server=null;mapUrl=null;
 }
 static async void BackupAction(string mode,string name){
 if(busy)return;
 try{
 Idle();if(mode!="recover"&&(Pending()||Dirty()||apply.IsEnabled))throw new Exception("请先保存设置并应用或撤销模组更改。");
 busy=true;win.IsEnabled=false;status.Text="正在检查配置文件…";
 string result;
 if(mode=="full"){
 var estimate=await BackupTool("size");
 if(!Confirm("完整备份会占用更多磁盘空间。"+estimate+"。\n将保存游戏程序及原版解包资源，另存配置。存档和模组库不在范围内。请保持窗口打开。"))return;
 status.Text="正在复制并回读校验原版游戏，请勿关闭…";result=await BackupTool("full");
 }else if(mode=="save")result=await BackupTool("save");
 else{
 if(mode=="preview"||mode=="fullpreview"){
 var lines=(await BackupTool(mode+" "+Quote(name))).Split(new[]{'\n'},2);
 if(mode=="fullpreview"&&StackEnabled()&&!CheckStacks())return;
 if(!Confirm("确认恢复「"+name+"」？\n"+lines[1]+"\n将先创建恢复前快照。请勿中断。"))return;
 mode=(mode=="fullpreview"?"fullrestore ":"restore ")+Quote(name)+" "+lines[0].Trim();}
 status.Text="正在恢复配置和模组方案，请保持管理器打开…";
 await StopMapForRestore();result=await BackupTool(mode);
 cardMode=!File.Exists(Pref("compact-view.flag"));Find<Button>("ModView").Content=cardMode?"列表":"卡片";
 Find<CheckBox>("LiveNav").IsChecked=!File.Exists(Pref("live-nav.off"));
 Find<ComboBox>("Plans").ItemsSource=Profiles().Keys.OrderBy(x=>x).ToArray();
 Load();Settings();}
 Notice(win,result,"配置备份");
 }catch(Exception ex){Notice(win,ex.GetBaseException().Message,"配置备份");}
 finally{busy=false;win.IsEnabled=true;Guard(()=>{Update();HelpPage(2);});}
 }
}

