using D=System.Collections.Generic.Dictionary<string,object>;using P=System.IO.Path;using System.Text.RegularExpressions;
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
partial class Manager {
 static string root=AppDomain.CurrentDomain.BaseDirectory, home=System.IO.Path.Combine(root,"ModManager"),mods=System.IO.Path.Combine(root,"mods");
 static Window win; static StackPanel list; static TextBlock status; static Button apply,open,refresh; static bool busy,loading; static string[] current;
 static T Find<T>(string name) where T:class {return win.FindName(name) as T;}
 static string[] Selected(){return list.Children.OfType<DockPanel>().GroupBy(r=>r.Uid).SelectMany(g=>g.Key=="普通模组"?g.AsEnumerable():g.Reverse()).SelectMany(row=>row.Children.OfType<CheckBox>()).Where(c=>c.IsChecked==true).Select(c=>(string)c.Tag).ToArray();}
 static bool Pending(){return File.Exists(System.IO.Path.Combine(home,"pending.json"));}
 static void Update(){
  if(loading || busy) return;
  RefreshBadges();
  bool changed = PlanChanged();
  bool pending = Pending();
  apply.IsEnabled = changed || pending;
  if(pending || changed){
   status.Text = pending ? "上次切换中断，请应用以恢复。" : "有尚未应用的更改";
   status.ToolTip = null;
   return;
  }
  var ordinary = new List<string>();
  int bnpCount = 0;
  foreach(string name in current){
   if(name.EndsWith(".swmm",StringComparison.OrdinalIgnoreCase)||name.EndsWith(".bnp", StringComparison.OrdinalIgnoreCase) && !Directory.Exists(System.IO.Path.Combine(mods,name)))
    bnpCount++;
   else
    ordinary.Add(name);
  }
  string summary = string.Join("、",ordinary);
  if(bnpCount > 0)
   summary += (ordinary.Count > 0 ? " ＋ " : "") + bnpCount + " 个附加包";
  status.Text = "当前：" + (current.Length == 0 ? (appliedCapacity==200?"仅装备优先扩容":"原版") : summary);
 if(current.Length>0&&File.Exists(P.Combine(home,"dll-status.txt")))status.Text+="   ·   "+File.ReadAllText(P.Combine(home,"dll-status.txt"));
  status.ToolTip = current.Length == 0 ? null : new TextBlock{
   Text = string.Join("、",current), TextWrapping = TextWrapping.Wrap, MaxWidth = 400
  };
 }
 static void AddGroup(string title,IEnumerable<string> files){
 list.Children.Add(new TextBlock{Text=title=="普通模组"?"底包与普通模组":title,Margin=new Thickness(0,6,0,8),FontWeight=FontWeights.SemiBold});
 foreach(var file in files.OrderBy(f=>RankFile(f,title)).ThenBy(v=>v)){var n=System.IO.Path.GetFileName(file);var c=new CheckBox{Content=n,Tag=n,IsChecked=viewOrder.Contains(n)};if(n.EndsWith(".swmm",StringComparison.OrdinalIgnoreCase)&&Directory.Exists(file)){c.Content=n.Substring(0,n.Length-5)+"  ·  SWMM";try{var meta=new JavaScriptSerializer().Deserialize<D>(File.ReadAllText(P.Combine(file,"swmm-package.json")));if((bool)meta["wiiu"])c.Content=(string)c.Content+"  ·  Wii U → Switch";}catch{c.ToolTip="请检查 SWMM 模组清单";}};c.Checked+=(a,b)=>Update();c.Unchecked+=(a,b)=>Update();var row=new DockPanel();var del=new Button{Content="删除",Margin=new Thickness(6,2,2,2),Padding=new Thickness(10,2,10,2),IsEnabled=!current.Contains(n,StringComparer.OrdinalIgnoreCase),ToolTip="停用并应用后，可从模组库移除"};DockPanel.SetDock(del,Dock.Right);row.Children.Add(del);Extras(row,n,title);Decorate(row,n,title);row.Children.Add(c);del.Click+=(a,b)=>Guard(()=>{Idle();if(Pending()||apply.IsEnabled)throw new Exception("请先应用或刷新当前选择。");if(!Confirm("从模组库删除「"+n+"」？可在 ModManager/RemovedMods 找回。"))return;LibraryOp("remove "+Quote(n));Load();});list.Children.Add(row);}
 }
 static string ini, build;
 static System.Threading.Mutex mutex;
 static Dictionary<ComboBox,int> initial=new Dictionary<ComboBox,int>();
 static string VersionOf(string dir){
 try{if(!File.Exists(P.Combine(dir,"savagewind.exe")))return null;
 return File.ReadLines(P.Combine(dir,"sw-manifest.txt")).Take(8).First(x=>Regex.IsMatch(x,@"^version 0\.[67]\.")).Substring(8).Trim();}catch{return null;}}
 static string Local(string key){
 string[] en="window frame_rate vsync render_scale upscaler antialias anisotropy hdr button_icons perf_overlay Windowed Fullscreen Borderless Exclusive Unlimited Fast On Adaptive Off Auto Keyboard Full".Split();
 string[] cn="显示模式 帧率上限 垂直同步 渲染比例 超分辨率 抗锯齿 各向异性过滤 HDR 按键图标 性能显示 窗口 全屏 无边框全屏 独占全屏 不限 快速 开 自适应 关 自动 键盘 完整".Split();
 int i=Array.IndexOf(en,key);return i>=0?cn[i]:key=="Match display"?"跟随显示器":key=="Game's own"?"游戏默认":key;}
 static string Pattern(string key){return @"(?m)^[ \t]*"+Regex.Escape(key)+@"[ \t]*=[ \t]*([^\r\n]*)";}
 static string Config(){return File.Exists(ini)?File.ReadAllText(ini):"";}
 static void Settings(){
 var panel=new StackPanel();panel.Children.Clear();initial.Clear();var text=Config();
 var doc=new JavaScriptSerializer().Deserialize<D>(File.ReadAllText(P.Combine(root,"recomplauncher.json")));
 foreach(D item in (System.Collections.IEnumerable)doc["settings"]){
 if(!item.ContainsKey("choices"))continue;
 var row=new DockPanel{Margin=new Thickness(5,5,16,6),Background=ColorOf("#22313C")};
 var c=new ComboBox{Width=150,Padding=new Thickness(8,6,8,6),Margin=new Thickness(8),Foreground=Brushes.Black};DockPanel.SetDock(c,Dock.Right);row.Children.Add(c);
 row.Children.Add(new TextBlock{Text=Local((string)item["id"]),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(13,0,0,0)});
 panel.Children.Add(row);
 D defaults=item.ContainsKey("defaults")?(D)item["defaults"]:new D();
 Func<string,string> value=k=>{var m=Regex.Match(text,Pattern(k));return m.Success?m.Groups[1].Value.Trim():defaults.ContainsKey(k)?defaults[k].ToString():"";};
 foreach(D option in (System.Collections.IEnumerable)item["choices"]){
 var set=(D)option["set"];var choice=new ComboBoxItem{Content=Local((string)option["label"]),Tag=set};c.Items.Add(choice);
 if(set.All(v=>value(v.Key)==v.Value.ToString()))c.SelectedItem=choice;}
 if(c.SelectedIndex<0){var first=(D)((ComboBoxItem)c.Items[0]).Tag;c.SelectedIndex=c.Items.Add(new ComboBoxItem{Content="保留当前 · "+value(first.Keys.First())});}
 initial[c]=c.SelectedIndex;}MakePanes(text);}
 static bool Dirty(){return staged.Count>0||initial.Any(v=>v.Key.SelectedIndex!=v.Value);}
 static void Idle(){if(busy||Process.GetProcessesByName("Savage Wind Co-op").Length>0||Process.GetProcessesByName("savagewind").Length>0||Process.GetProcessesByName("Savage Wind Configuration").Length>0)throw new Exception("请等操作结束，并先退出游戏和原版设置。");}
 static void Save(){
 if(!Dirty())return;Idle();string text=Config();
 foreach(var v in initial.Where(x=>x.Key.SelectedIndex!=x.Value)){
 var set=(D)((ComboBoxItem)v.Key.SelectedItem).Tag;if(set==null)continue;
 foreach(var kv in set){var line=kv.Key+" = "+kv.Value;var pattern=Pattern(kv.Key);
 text=Regex.IsMatch(text,pattern)?Regex.Replace(text,pattern,m=>line):text+"\r\n"+line+"\r\n";}}
 foreach(var edit in staged){
 if(!Regex.IsMatch(text,Pattern(edit.Key)))throw new Exception("配置发生变化，请撤销后再试。");
 text=Regex.Replace(text,Pattern(edit.Key),m=>edit.Key+" = "+edit.Value);}
 string tmp=ini+".manager.tmp";File.WriteAllText(tmp,text,new System.Text.UTF8Encoding(false));
 if(File.Exists(ini))File.Replace(tmp,ini,ini+".manager.bak");else File.Move(tmp,ini);Settings();}
 static Brush ColorOf(string s){return (Brush)new BrushConverter().ConvertFromString(s);}

 static string[] titles={"首页","画面","模组","游戏文件","存档","更新与回滚","游戏","操作","音频","语言","amiibo","常规","关于","作弊","高难度","模组发现","制作 BNP","联机"};
 static string[] icons={"f015","f108","f12e","f07b","f0c7","f021","f11b","f1de","f028","f0ac","f005","f013","f05a","f11b","f005","f002","f1b2","f0c0"};
 static Dictionary<int,Button> nav=new Dictionary<int,Button>();
 static bool modern,testing,openedEdition;
 static int active;
 static TextBox log;
 static WrapPanel actions;
 static string updater="SW Update.exe", sw="savagewind.exe";
 static bool AnimateUI(){return !testing && SystemParameters.ClientAreaAnimation;}
 static void Glide(Animatable target,DependencyProperty property,double end,int ms,double? start=null){
    double from=start??(double)target.GetValue(property);
    target.BeginAnimation(property,null);target.SetValue(property,end);
    if(AnimateUI()&&Math.Abs(from-end)>.001)target.BeginAnimation(property,new DoubleAnimation(from,end,TimeSpan.FromMilliseconds(ms)){EasingFunction=new CubicEase{EasingMode=EasingMode.EaseOut},FillBehavior=FillBehavior.Stop});
 }
 static void Fade(UIElement el,double end,int ms,double? start=null){
    double from=start??el.Opacity;
    el.BeginAnimation(UIElement.OpacityProperty,null);el.Opacity=end;
    if(AnimateUI())el.BeginAnimation(UIElement.OpacityProperty,new DoubleAnimation(from,end,TimeSpan.FromMilliseconds(ms)){FillBehavior=FillBehavior.Stop,EasingFunction=new QuadraticEase{EasingMode=EasingMode.EaseOut}});
 }
 static void EnterPage(FrameworkElement pane){
    if(!AnimateUI()||!win.IsVisible)return;
    var slide=pane.RenderTransform as TranslateTransform;
    if(slide==null){slide=new TranslateTransform();pane.RenderTransform=slide;}
    Glide(slide,TranslateTransform.YProperty,0,185,slide.HasAnimatedProperties?Math.Min(slide.Y,5):8);
    Fade(pane,1,165,Math.Min(.62,pane.Opacity));
 }
 static void SwitchLook(Button btn,bool enabled){
    var track=btn.Content as Border;
    if(track==null){
       btn.Width=54;btn.Padding=new Thickness(4,5,4,5);btn.Background=Brushes.Transparent;
       track=new Border{Width=42,Height=23,CornerRadius=new CornerRadius(12),Background=new SolidColorBrush(),Child=new Ellipse{Width=17,Height=17,Fill=Brushes.White,HorizontalAlignment=HorizontalAlignment.Left,Margin=new Thickness(3),RenderTransform=new TranslateTransform()}};
       btn.Content=track;
    }
    var color=(SolidColorBrush)track.Background;
    var before=color.Color;var after=((SolidColorBrush)ColorOf(enabled?"#1489D6":"#495361")).Color;
    color.Color=after;
    if(btn.IsLoaded&&AnimateUI())color.BeginAnimation(SolidColorBrush.ColorProperty,new ColorAnimation(before,after,TimeSpan.FromMilliseconds(125)){FillBehavior=FillBehavior.Stop});
    var knob=(TranslateTransform)track.Child.RenderTransform;
    if(btn.IsLoaded)Glide(knob,TranslateTransform.XProperty,enabled?19:0,145);
    else knob.X=enabled?19:0;
    System.Windows.Automation.AutomationProperties.SetItemStatus(btn,enabled?"开":"关");
 }
 static ScrollViewer scrolling;
 static double goal,origin;
 static Stopwatch wheelClock=new Stopwatch();
 static System.Windows.Threading.DispatcherTimer wheelTimer;
 static void StopScroll(){if(wheelTimer!=null)wheelTimer.Stop();scrolling=null;}
 static void Motion(){
    wheelTimer=new System.Windows.Threading.DispatcherTimer(System.Windows.Threading.DispatcherPriority.Render){Interval=TimeSpan.FromMilliseconds(15)};
    wheelTimer.Tick+=(s,e)=>{
      var view=scrolling;if(view==null||!view.IsVisible){StopScroll();return;}
      double t=Math.Min(1,wheelClock.Elapsed.TotalMilliseconds/155);
      view.ScrollToVerticalOffset(goal+(origin-goal)*Math.Pow(1-t,3));
      if(t>=1)StopScroll();
    };
    win.PreviewMouseDown+=(s,e)=>StopScroll();
    win.PreviewKeyDown+=(s,e)=>StopScroll();
    win.PreviewMouseWheel+=(s,e)=>{
      if(!AnimateUI()||e.Handled||SystemParameters.WheelScrollLines<=0||System.Windows.Input.Keyboard.Modifiers!=System.Windows.Input.ModifierKeys.None)return;
      for(DependencyObject v=e.OriginalSource as Visual;v is Visual;v=VisualTreeHelper.GetParent(v)){
        if(v is Slider||v is TextBox||v is ComboBox)return;
        var view=v as ScrollViewer;
        if(view==null||view.ScrollableHeight<=0)continue;
        if(view.CanContentScroll||view.VerticalScrollBarVisibility==ScrollBarVisibility.Disabled)return;
        origin=view.VerticalOffset;
        double delta=-e.Delta/120d*SystemParameters.WheelScrollLines*25;
        if(view!=scrolling||delta*(goal-origin)<0)goal=origin;
        goal=Math.Min(view.ScrollableHeight,Math.Max(0,goal+delta));
        scrolling=view;wheelClock.Restart();wheelTimer.Start();e.Handled=true;break;
      }
    };
    RoutedEventHandler thumb=(s,e)=>{
      var c=e.OriginalSource as CheckBox;if(c==null||!c.IsLoaded||c.Template==null||!AnimateUI())return;
      var knob=c.Template.FindName("thumb",c) as Ellipse;if(knob==null)return;
      var previous=knob.RenderTransform as TranslateTransform;
      double offset=previous==null?0:previous.X;
      var move=new TranslateTransform();knob.RenderTransform=move;
      var track=c.Template.FindName("track",c) as Border;
      if(track!=null){var glow=new ScaleTransform(1,1);track.RenderTransformOrigin=new Point(.5,.5);track.RenderTransform=glow;Glide(glow,ScaleTransform.ScaleXProperty,1,210,.94);}
      Glide(move,TranslateTransform.XProperty,0,185,offset+(c.IsChecked==true?-18:18));
    };
    win.AddHandler(CheckBox.CheckedEvent,thumb);win.AddHandler(CheckBox.UncheckedEvent,thumb);

 }


 static void Init(){
 Motion();
 Find<Image>("Brand").Source=new BitmapImage(new Uri(P.Combine(home,"wordmark.png")));modern=build.StartsWith("0.7.");log=Find<TextBox>("Output");actions=Find<WrapPanel>("Actions");
 var side=Find<StackPanel>("Sidebar");
 var glyph=new GlyphTypeface(new Uri(P.Combine(home,"icons.ttf")));
 foreach(int j in new[]{0,3,4,18,2,15,19,16,14,17,5,6,7,1,8,9,10,13,11,12}){
 int i=j;if(i==6)side.Children.Add(new TextBlock{Text="设置",Margin=new Thickness(12,18,0,6),Foreground=Brushes.Gray});
 var row=new StackPanel{Orientation=Orientation.Horizontal,Width=146};
 row.Children.Add(new Border{Width=3,CornerRadius=new CornerRadius(2),Background=ColorOf("#70DBC7"),Margin=new Thickness(0,0,13,0),Opacity=0});
 string icon=i==18?"f279":i==19?"f0ad":icons[i];
 var outline=glyph.GetGlyphOutline(glyph.CharacterToGlyphMap[glyph.CharacterToGlyphMap.ContainsKey(Convert.ToInt32(icon,16))?Convert.ToInt32(icon,16):0xf12e],16,16);
 row.Children.Add(new System.Windows.Shapes.Path{Data=outline,Stretch=Stretch.Uniform,Fill=ColorOf("#B6D8F2"),Width=16,Height=16,Margin=new Thickness(0,0,13,0),VerticalAlignment=VerticalAlignment.Center});
 row.Children.Add(new TextBlock{Text=i==18?"地图导航":i==19?"模组制作":titles[i],VerticalAlignment=VerticalAlignment.Center});var btn=new Button{Content=row,Margin=new Thickness(0,1,0,1),Padding=new Thickness(4,9,4,9)};
 btn.Click+=(a,b)=>Guard(()=>{Page(i);});side.Children.Add(btn);nav[i]=btn;}
 Find<Border>("Banner").Background=new ImageBrush(new BitmapImage(new Uri(P.Combine(home,"native-full.png")))){Viewbox=new Rect(.235,.115,.718,.255),Stretch=Stretch.Fill};
 ButtonAction("Native",()=>External(false));ButtonAction("HomePlay",()=>External(true));ButtonAction("QuickMods",()=>Page(2));ButtonAction("FindMods",()=>Page(15));ButtonAction("QuickCoop",()=>Page(17));
 }
 static void Card(string label,int dest){
 var row=new DockPanel{Margin=new Thickness(2,7,2,7)};
 var btn=new Button{Content=titles[dest]+"   ›",Width=120,Padding=new Thickness(8)};btn.Click+=(a,b)=>Guard(()=>Page(dest));DockPanel.SetDock(btn,Dock.Right);row.Children.Add(btn);
 row.Children.Add(new TextBlock{Text=label,VerticalAlignment=VerticalAlignment.Center,TextTrimming=TextTrimming.CharacterEllipsis,ToolTip=label});
 Find<StackPanel>("Cards").Children.Add(row);}
 static void Add(string title,Action click){
 var b=new Button{Content=title,Margin=new Thickness(0,0,8,8)};b.Click+=(a,e)=>Guard(click);actions.Children.Add(b);}
 static bool Confirm(string s){return Notice(win,s,"旷野之息模组管理器",true);}
 static void Clean(){
 Idle();if(GameplayFlags().Count!=0)throw new Exception("请先关闭动作作弊和守护者助战。");if(!modern&&MonsterHpActive())throw new Exception("请先停用显血 BNP 并应用。如仍有旧版补丁，请在常规中还原。");if(apply.IsEnabled||current.Length!=0||appliedCapacity==200||Pending())throw new Exception("请先在模组页关闭全部模组并应用，恢复原版后再继续。");
 if(Dirty())throw new Exception("请先保存设置。");}
 static string Quote(string s){if(s.Contains("\"")||s.Contains("\n")||s.EndsWith("\\"))throw new Exception("输入无效");return "\""+s+"\"";}
 static async void RunTool(string tool,string args,Action<string> done=null,bool visible=false){
 if(busy)return;
 try{
 Idle();if(Dirty())throw new Exception("请先保存设置。");
 busy=true;win.IsEnabled=false;log.Text="正在执行 "+tool+" "+args+"\n";status.Text="正在执行，完成前请勿关闭…";
 var si=new ProcessStartInfo(P.Combine(root,tool),args){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=!visible,RedirectStandardOutput=!visible,RedirectStandardError=!visible};
 if(!visible){si.StandardOutputEncoding=System.Text.Encoding.UTF8;si.StandardErrorEncoding=System.Text.Encoding.UTF8;}
 string output=await Task.Run(()=>{
 using(var p=Process.Start(si)){
 var result=new System.Text.StringBuilder();string err="";
 if(!visible){
 var errors=p.StandardError.ReadToEndAsync();
 string line;while((line=p.StandardOutput.ReadLine())!=null){
 string s=line;result.AppendLine(s);
 win.Dispatcher.Invoke(new Action(()=>{if(log.Text.Length>64000)log.Clear();log.AppendText(s+"\n");log.ScrollToEnd();}));}
 err=errors.Result;}
 p.WaitForExit();if(p.ExitCode!=0)throw new Exception("退出码 "+p.ExitCode+"\n"+err.Substring(Math.Max(0,err.Length-1600)));
 return result.ToString();}});
 if(done!=null)done(output);else log.AppendText("\n操作结束。");
 }catch(Exception e){log.AppendText("\n"+e.Message);MessageBox.Show(e.Message,"操作未完成");}
 finally{busy=false;win.IsEnabled=true;Update();if(VersionOf(root)!=build){MessageBox.Show("游戏版本已变化，请重新打开管理器。");win.Close();}}}
 static string offered;
 static void CheckUpdate(){
 offered=null;string p=P.Combine(home,"update-"+Guid.NewGuid()+".txt");
 RunTool(updater,"--check --out "+Quote(p),s=>{
 string r=File.ReadAllText(p);File.Delete(p);
 if(r.Contains("status=available"))offered=Regex.Match(r,@"(?m)^version=(.+)$").Groups[1].Value.Trim();
 log.Text=(r.Contains("status=available")?"发现新版本":r.Contains("status=current")?"已是当前渠道最新版本":"更新检查未完成")+"\n\n"+r;});}
 
 static void Handoff(string arg,string test=null){
 string path=P.Combine(root,updater);
 if(!File.Exists(path))throw new FileNotFoundException("找不到官方更新器",path);
 string script=@"
$ErrorActionPreference='Stop'
$d=$env:SW_HANDOFF_ROOT
$test=$env:SW_HANDOFF_TEST
try {
 $parent=Get-Process -Id ([int]$env:SW_HANDOFF_PID) -ErrorAction SilentlyContinue
 if($parent -and !$parent.WaitForExit(30000)){throw '管理器尚未退出，已停止更新。'}
 $cmd=[Diagnostics.ProcessStartInfo]::new((Join-Path $d 'SW Update.exe'),$env:SW_HANDOFF_ARG)
 $cmd.WorkingDirectory=$d
 $cmd.UseShellExecute=$false
 $p=[Diagnostics.Process]::Start($cmd)
 $p.WaitForExit()
 $rc=$p.ExitCode
 if(!$test){
   Start-Sleep -Milliseconds 800
   do {
     $running=@(Get-Process -Name 'Savage Wind Configuration','savagewind','SW Update' -ErrorAction SilentlyContinue | Where-Object { $_.Path -and [IO.Path]::GetDirectoryName($_.Path) -eq $d })
     if($running.Count){Start-Sleep -Seconds 1}
   } while($running.Count)
 }
 $manager=Join-Path $d '模组管理器.exe'
 $next=[Diagnostics.ProcessStartInfo]::new($manager)
 $next.WorkingDirectory=$d
 $next.UseShellExecute=$false
 if($test){$next.Arguments='--check '+[char]34+$test+[char]34}
 foreach($k in @('SW_HANDOFF_PID','SW_HANDOFF_TEST','SW_HANDOFF_ARG','SW_HANDOFF_ROOT')){$next.EnvironmentVariables.Remove($k)}
 if(!(Get-Process -Name '模组管理器' -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $manager})){
   $child=[Diagnostics.Process]::Start($next)
   if($test){$child.WaitForExit();[IO.File]::WriteAllText((Join-Path $test 'result.txt'),('updater='+$rc+' manager='+$child.ExitCode))}
 }
} catch {
 if($test){[IO.File]::WriteAllText((Join-Path $test 'result.txt'),$_.ToString())}
 else {Add-Type -AssemblyName PresentationFramework;[System.Windows.MessageBox]::Show($_.ToString(),'更新交接未完成')}
}";
 var psi=new ProcessStartInfo(P.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe"),"-NoProfile -NonInteractive -EncodedCommand "+Convert.ToBase64String(System.Text.Encoding.Unicode.GetBytes(script))){WorkingDirectory=Environment.SystemDirectory,UseShellExecute=false,CreateNoWindow=true};
 psi.EnvironmentVariables["SW_HANDOFF_PID"]=Process.GetCurrentProcess().Id.ToString();
 psi.EnvironmentVariables["SW_HANDOFF_ROOT"]=root;
 psi.EnvironmentVariables["SW_HANDOFF_ARG"]=arg;
 psi.EnvironmentVariables["SW_HANDOFF_TEST"]=test??"";
 Process.Start(psi);
 if(test==null)win.Close();
 }

 static void Maintenance(string label,string arg){
 Clean();if(Confirm(label+"当前目录的 Savage Wind？\n"+root+"\n管理器将自动退出。官方工具结束后，若弹出原版配置窗口，请关闭它以返回管理器。更新后可能需要重新编译。"))
 Handoff(arg);}
 static void Folder(string name){string p=P.Combine(root,name);if(!Directory.Exists(p))throw new Exception("目录不存在 "+p);Process.Start("explorer.exe",Quote(p));}

 static Dictionary<string,string> staged=new Dictionary<string,string>();
 static Dictionary<int,StackPanel> panes=new Dictionary<int,StackPanel>();
 static System.Globalization.CultureInfo inv=System.Globalization.CultureInfo.InvariantCulture;
 static void Section(StackPanel p,string name){
 p.Children.Add(new TextBlock{Text=name,FontWeight=FontWeights.SemiBold,Foreground=ColorOf("#81C9FF"),Margin=new Thickness(4,14,0,8)});}
 static void Row(StackPanel p,string label,FrameworkElement control){
 var r=new DockPanel();control.VerticalAlignment=VerticalAlignment.Center;DockPanel.SetDock(control,Dock.Right);r.Children.Add(control);
 r.Children.Add(new TextBlock{Text=label,VerticalAlignment=VerticalAlignment.Center,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,12,0)});
 p.Children.Add(new Border{Background=ColorOf("#20252D"),CornerRadius=new CornerRadius(8),MinHeight=50,Padding=new Thickness(16,7,14,7),Margin=new Thickness(0,0,6,3),Child=r});}
 static void LinkRow(int i,string label,string button,Action fn){
 var b=new Button{Content=button,Width=174,Padding=new Thickness(8)};b.Click+=(a,e)=>Guard(fn);Row(panes[i],label,b);}
 static void ShowPane(int i){
 foreach(string n in new[]{"Save","Advanced","UndoSettings"})Find<Button>(n).Visibility=(i==12||i>=14||i==13)?Visibility.Collapsed:Visibility.Visible;
 if(i==14)DifficultyPane();
 if(i==15){if(panes[i].Children.Count==0)BrowsePane(panes[i]);if(!testing)reloadDiscovery();}
 if(i==17)CoopPane();
 if(i==16&&panes[i].Children.Count==0)MakePane(panes[i]);
 
 if(i==20)HelpPane();Find<TextBlock>("PaneTitle").Text=i==20?"使用帮助":titles[i];var view=Find<ScrollViewer>("SettingsView");view.Content=panes[i];view.ScrollToTop();}
 static bool MonsterHpActive(){
 var data=new JavaScriptSerializer{MaxJsonLength=int.MaxValue}.Deserialize<D>(File.ReadAllText(P.Combine(home,"state.json")));
 if(data.ContainsKey("monster_hp_effective"))return (bool)data["monster_hp_effective"];
 foreach(var name in ((System.Collections.IEnumerable)data["names"]).Cast<string>()){
 var f=new FileInfo(P.Combine(mods,name));
 if(!name.EndsWith(".bnp",StringComparison.OrdinalIgnoreCase)||!f.Exists||f.Length!=776)continue;
 using(var hash=System.Security.Cryptography.SHA256.Create())
 using(var file=f.OpenRead())
 if(BitConverter.ToString(hash.ComputeHash(file)).Replace("-","").ToLowerInvariant()=="3f23919f246a9bc17c8f229f299e61ed47d0debbbef8e136069d0a5a28c42b82")return true;
 }
 return false;}
 static HashSet<string> GameplayFlags(){
 var data=new JavaScriptSerializer{MaxJsonLength=int.MaxValue}.Deserialize<D>(File.ReadAllText(P.Combine(home,"state.json")));
 return data.ContainsKey("gameplay_cheats")?new HashSet<string>(((System.Collections.IEnumerable)data["gameplay_cheats"]).Cast<string>()):new HashSet<string>();}
 static void DifficultyPane(){
 var pane=panes[14];pane.Children.Clear();
 var serializer=new JavaScriptSerializer{MaxJsonLength=int.MaxValue};
 var state=serializer.Deserialize<D>(File.ReadAllText(P.Combine(home,"state.json")));
 var selected=state.ContainsKey("difficulty")?new HashSet<string>(((System.Collections.IEnumerable)state["difficulty"]).Cast<string>()):new HashSet<string>();
 var entries=serializer.Deserialize<D[]>(File.ReadAllText(P.Combine(home,"difficulty/catalog.json")));
 var controls=new Dictionary<string,CheckBox>();
 var save=new Button{Content="应用高难度选项",Padding=new Thickness(12,6,12,6),HorizontalAlignment=HorizontalAlignment.Left};
 pane.Children.Add(save);
 foreach(string grp in new[]{"地图魔改","剑之试炼","试炼"}){
 bool exclusive=grp!="试炼";Section(pane,grp+(exclusive?"（最多一项）":"（可多选）"));
 var group=new List<CheckBox>();
 if(!exclusive){
 var tools=new WrapPanel();
 foreach(bool value in new[]{true,false}){
 var b=new Button{Content=value?"全选试炼":"清空试炼",Margin=new Thickness(0,0,8,5),Padding=new Thickness(10,4,10,4)};
 b.Click+=(sender,e)=>{foreach(var c in group)c.IsChecked=value;};tools.Children.Add(b);}
 pane.Children.Add(tools);}
 foreach(var item in entries.Where(x=>(string)x["group"]==grp)){
 string id=(string)item["id"],name=(string)item["name"];
 var box=new CheckBox{Content=name,IsChecked=selected.Contains(id),Margin=new Thickness(8,6,4,6),Foreground=Brushes.White};
 group.Add(box);controls.Add(id,box);pane.Children.Add(box);
 if(exclusive)box.Checked+=(sender,e)=>{foreach(var other in group)if(other!=box)other.IsChecked=false;};}}
 save.Click+=(sender,e)=>Guard(()=>{Idle();if(apply.IsEnabled)throw new Exception("请先应用模组页的选择，再设置高难度。");
 var ids=controls.Where(v=>v.Value.IsChecked==true).Select(v=>v.Key).ToArray();
 RunTool(P.Combine(home,"python","python.exe"),Quote(P.Combine(home,"engine.py"))+" --difficulty "+string.Join(" ",ids),msg=>{Load();Page(14);});});}
 static void GameplayRows(){
 var pane=panes[13];var flags=GameplayFlags();pane.Children.Clear();pane.Children.Add(Note("退出游戏后切换，修改会立即应用到当前游戏。"));Section(pane,"动作");
 foreach(var item in new[]{new[]{"jump","超级跳"},new[]{"rush","简单突袭（完美闪避）"},new[]{"parry","简易盾反"},new[]{"guardians","守护者助战（王国守护者）"}}){
 string id=item[0];bool enabled=flags.Contains(id);if(id=="guardians")Section(pane,"助战");
 var button=new Button();SwitchLook(button,enabled);
 if(id=="guardians")button.ToolTip="大型守护者会攻击敌人，仍可能误伤你。守护者 amiibo 改为召唤步行守护者，狼林克生命无限。\nGuardians of the Kingdom · kento1911 · Switch 1.9.0";
 System.Windows.Automation.AutomationProperties.SetName(button,item[1]);Row(pane,item[1],button);
 button.Click+=(a,e)=>Guard(()=>{Idle();if(apply.IsEnabled)throw new Exception("请先应用或刷新模组选择。");
 RunTool(P.Combine(home,"python","python.exe"),Quote(P.Combine(home,"engine.py"))+" --gameplay "+id+(enabled?" off":" on"),msg=>{Load();Settings();Page(13);});});}}
 static void MakePanes(string text){
 staged.Clear();panes.Clear();foreach(int i in new[]{1,6,7,8,9,10,13,11,12,14,15,16,17,20})panes[i]=new StackPanel();
 History();Section(panes[12],"作者与项目");
 AboutLink("冬月爱吃沙丁鱼　·　作者主页","FuyutsukiSDY");
 AboutLink("SavageWind 自制模组管理器","FuyutsukiSDY/SavageWind-ModManager");
 Section(panes[12],"鸣谢　·　感谢以下项目的原作者与贡献者");
 AboutLink("Savage Wind　·　原版移植与启动器","Revivedx/SavageWindRecomp");
 AboutLink("phatnguyen-v1　·　BotW Progress Map 地图导航","phatnguyen-v1/botw-progress");
 AboutLink("Jaumjvrs · Savage Wind Co-op 联机","Jaumjvrs/SavageWind-Coop");
 AboutLink("Leaflet   ·   交互式地图","Leaflet/Leaflet");
 AboutLink("SWMM　·　模组安装与合并","ustruct/SWMM");
 AboutLink("BCML　·　BNP 格式与合并机制","NiceneNerd/bcml");
  AboutLink("UKMM　·　SWMM 的底层合并工具","GingerAvalanche/ukmm");
 AboutLink("Botw-Savediter　·　中文存档编辑器","kailous/Botw-Savediter");
 AboutLink("Marc Robledo　·　原版存档编辑器","marcrobledo/savegame-editors");
 Section(panes[1],"显示与画质");LinkRow(1,"原版画质预设、显存估算、光追与 HDR","完整原版画面",()=>NativePane());Section(panes[7],"按键与提示");
 LinkRow(7,"简易 / 高级映射、体感与神庙拖动","完整原版操作",()=>NativePane());
 foreach(var combo in initial.Keys){
 var row=(DockPanel)combo.Parent;string label=((TextBlock)row.Children[1]).Text;row.Children.Remove(combo);
 combo.Width=230;combo.Margin=new Thickness(0);combo.Foreground=Brushes.White;
 Row(panes[label=="按键图标"?7:1],label,combo);}
 LinkRow(10,"读取设备与标签","原版读取设置 ↗",()=>External(false));
 LinkRow(10,"本地 amiibo 文件","打开文件夹",()=>Folder("amiibo"));
 LinkRow(11,"游戏安装位置","打开游戏目录",()=>Folder(""));
 LinkRow(11,"更新与回滚","管理版本",()=>Page(5));
 if(!modern&&MonsterHpActive())LinkRow(11,"旧版显血补丁仍在使用，更新游戏前需还原","还原旧版补丁",()=>{Idle();if(apply.IsEnabled||Dirty())throw new Exception("请先应用更改并保存设置。");if(Confirm("还原旧版显血补丁并停用已识别的显血 BNP？"))RunTool(P.Combine(home,"python","python.exe"),Quote(P.Combine(home,"engine.py"))+" --set-monster-hp off",msg=>{Load();Settings();Page(11);});});
 LinkRow(11,"启动选项与高级配置","打开原版配置 ↗",()=>External(false));
 int page=0;
 foreach(string line in File.ReadAllLines(P.Combine(home,"fields.txt"))){
 if(string.IsNullOrWhiteSpace(line))continue;
 var a=line.Split(' ');int number;
 if(int.TryParse(a[0],out number)){page=number;Section(panes[page],a[1]);continue;}
 string key=a[0];if(key=="enemy_hp_numbers")continue;var match=Regex.Match(text,Pattern(key));string old=match.Groups[1].Value.Trim();
 Action<string> set=v=>{if(v==old)staged.Remove(key);else staged[key]=v;Mark();};
 FrameworkElement control;
 if(!match.Success)control=new TextBlock{Text="此版本配置未提供",Foreground=Brushes.Gray};
 else if(a.Length==2){
 var b=new Button{Width=66,Padding=new Thickness(3)};
 bool on=old!="0"&&old!="off";bool prior=on;
 Action paint=()=>SwitchLook(b,on);
 paint();b.Click+=(sender,e)=>{on=!on;paint();set(on==prior?old:on?"1":"0");};control=b;}
 else if(a.Length==3&&!a[2].Contains(":")){
 var parts=a[2].Split('/');double val;
 if(!double.TryParse(old,System.Globalization.NumberStyles.Float,inv,out val)){Row(panes[page],a[1],new TextBlock{Text="沿用游戏当前值"});continue;}
 double step=double.Parse(parts[2],inv);
 var bar=new Slider{Width=188,Minimum=Math.Min(val,double.Parse(parts[0],inv)),Maximum=Math.Max(val,double.Parse(parts[1],inv)),TickFrequency=step,SmallChange=step,LargeChange=step*5,IsSnapToTickEnabled=true,IsMoveToPointEnabled=true,Value=val,VerticalAlignment=VerticalAlignment.Center};
 var readout=new TextBlock{Width=72,TextAlignment=TextAlignment.Right,VerticalAlignment=VerticalAlignment.Center,Foreground=ColorOf("#94D4FF")};
 Func<double,string> format=x=>parts[3]=="vol"?Math.Round(x*100)+"%":x.ToString("0.##",inv)+parts[3];
 readout.Text=format(val);bar.ValueChanged+=(sender,e)=>{readout.Text=format(bar.Value);set(Math.Abs(bar.Value-val)<.00001?old:bar.Value.ToString("0.##",inv));};
 var group=new StackPanel{Orientation=Orientation.Horizontal};group.Children.Add(bar);group.Children.Add(readout);control=group;}
 else{
 var box=new ComboBox{Width=230};
 foreach(var option in a.Skip(2)){var entry=option.Split(':');var item=new ComboBoxItem{Content=entry[1],Tag=entry[0]};box.Items.Add(item);if(entry[0]==old)box.SelectedItem=item;}
 if(box.SelectedIndex<0)box.SelectedIndex=box.Items.Add(new ComboBoxItem{Content="保留当前设置",Tag=old});
 box.SelectionChanged+=(sender,e)=>set((string)((ComboBoxItem)box.SelectedItem).Tag);control=box;}
 System.Windows.Automation.AutomationProperties.SetName(control,a[1]);Row(panes[page],a[1],control);}
 GameplayRows();
 foreach(var c in initial.Keys)c.SelectionChanged+=(a,e)=>Mark();
 if(panes.ContainsKey(active))ShowPane(active);Mark();}
 static void Mark(){Find<Button>("Save").Content=Dirty()?"保存全部更改":"保存设置";Find<Button>("UndoSettings").IsEnabled=Dirty();}


 static ScrollViewer slots;
 static string BackupRoot(){return P.Combine(home,"SaveBackups");}
 static string SlotId(string file){return file.Substring(root.Length+1).Replace("\\game_data.sav","");}
 static string BackupDir(string file){return P.Combine(BackupRoot(),SlotId(file));}
 static int Validate(byte[] before,byte[] after){
 if(before.Length<896976||before.Length>1500000||before.Length!=after.Length||BitConverter.ToUInt32(before,4)!=uint.MaxValue||!before.Take(12).SequenceEqual(after.Take(12)))throw new Exception("存档大小或文件头不匹配，已停止。");
 int changed=0;
 for(int i=12;i<before.Length;i+=8){
 if(i+8>before.Length){if(!before.Skip(i).SequenceEqual(after.Skip(i)))throw new Exception("文件尾改变。");break;}
 if(BitConverter.ToUInt32(before,i)!=BitConverter.ToUInt32(after,i))throw new Exception("存档字段结构改变，已停止。");
 if(BitConverter.ToUInt32(before,i+4)!=BitConverter.ToUInt32(after,i+4))changed++;}
 return changed;}
 static string Commit(string file,byte[] before,byte[] after,string dir){
 Validate(before,after);Directory.CreateDirectory(dir);
 string id=DateTime.Now.ToString("yyyyMMdd-HHmmss-fffffff")+"-"+Guid.NewGuid().ToString("N").Substring(0,6);
 string backup=P.Combine(dir,id+".sav"),tmp=file+"."+id+".tmp";
 try{
 using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){f.Write(after,0,after.Length);f.Flush(true);}
 using(var lockFile=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete)){
 if(!File.ReadAllBytes(file).SequenceEqual(before))throw new Exception("原档已变化，请刷新后重试。");
 File.Replace(tmp,file,backup);}
 return backup;
 }finally{if(File.Exists(tmp))File.Delete(tmp);}}
 static void WriteSlot(string file,byte[] before,byte[] after){
 int n=Validate(before,after);
 if(n==0){Notice(win,"内容没有变化，原档未写入。");return;}
 if(!Confirm("写回 "+SlotId(file)+" ？\n变更 "+n+" 个数据值。将备份当前 game_data.sav，保留原缩略图与存档列表信息。"))return;
 Idle();string backup=Commit(file,before,after,BackupDir(file));
 Notice(win,"已写回，原档备份在\n"+backup);}

 static string trialPath;
 static int trialResult=3;
 static void EditSlot(string file){Guard(()=>{
 if(trialPath==null)Idle();
 byte[] before=File.ReadAllBytes(file);Validate(before,before);
 string dir=P.Combine(home,"SaveEditor");
 var type=System.Reflection.Assembly.LoadFrom(P.Combine(dir,"Inline.dll")).GetType("InlineEditor",true);
 var view=(FrameworkElement)Activator.CreateInstance(type);
 var grid=(Grid)win.Content;
 var old=grid.Children.Cast<UIElement>().Where(el=>el.Visibility==Visibility.Visible).ToList();
 var page=new DockPanel{Background=ColorOf("#0D1821")};Grid.SetRowSpan(page,3);
 var top=new DockPanel{Margin=new Thickness(16,10,16,10)};System.Windows.Shell.WindowChrome.SetIsHitTestVisibleInChrome(top,true);DockPanel.SetDock(top,Dock.Top);page.Children.Add(top);
 var back=new Button{Content="←  返回档位"};top.Children.Add(back);
 var commit=new Button{Content="提交修改",Background=ColorOf("#147D82"),IsEnabled=false};DockPanel.SetDock(commit,Dock.Right);top.Children.Add(commit);
 var title=new TextBlock{Text="存档编辑    ·    "+(trialPath==null?SlotId(file):"测试副本"),Margin=new Thickness(16,0,0,0),VerticalAlignment=VerticalAlignment.Center};top.Children.Add(title);
 top.Children.Add(new Viewbox{StretchDirection=System.Windows.Controls.StretchDirection.DownOnly,Margin=new Thickness(14,0,14,0),Child=new TextBlock{Text="仅编辑副本   /   写回前自动备份",FontFamily=new FontFamily("Microsoft YaHei UI"),FontWeight=FontWeights.Normal,FontSize=13,Foreground=Brushes.White}});
 var bottom=new DockPanel{Margin=new Thickness(16,9,16,9)};DockPanel.SetDock(bottom,Dock.Bottom);page.Children.Add(bottom);
 var yes=new Button{Visibility=Visibility.Collapsed,Background=ColorOf("#147D82")};
 var no=new Button{Content="继续编辑",Visibility=Visibility.Collapsed,Margin=new Thickness(8,0,8,0)};
 foreach(var btn in new[]{yes,no}){DockPanel.SetDock(btn,Dock.Right);bottom.Children.Add(btn);}
 var hint=new TextBlock{Text="正在读取本地存档…",VerticalAlignment=VerticalAlignment.Center,TextWrapping=TextWrapping.Wrap,Foreground=ColorOf("#BCD6ED"),MaxHeight=90};bottom.Children.Add(hint);
 page.Children.Add(view);
 bool loaded=false,closed=false;Action choice=null;
 Action leave=()=>{
 if(closed)return;
 closed=true;
 try{((IDisposable)view).Dispose();}
 finally{
 grid.Children.Remove(page);
 foreach(var el in old)el.Visibility=Visibility.Visible;
 busy=false;Update();Page(4);
 }
 if(trialPath!=null){
 grid.UpdateLayout();
 var help=Find<Button>("Help");
 var point=help.TranslatePoint(new Point(help.ActualWidth/2,help.ActualHeight/2),grid);
 var hit=grid.InputHitTest(point) as DependencyObject;
 if(busy||Find<Grid>("Opening").Visibility!=Visibility.Collapsed||!help.IsVisible||!help.IsEnabled||hit==null||!(hit==help||help.IsAncestorOf(hit)))trialResult=8;
 Application.Current.Shutdown();}};
 Action reset=()=>{choice=null;yes.Visibility=no.Visibility=Visibility.Collapsed;back.IsEnabled=view.IsEnabled=true;commit.IsEnabled=loaded;hint.Text="正在编辑本地副本。确认写回时自动备份原档。";};
 Action<string> error=msg=>{if(closed)return;reset();hint.Text=msg;hint.ToolTip=msg;if(trialPath!=null){File.WriteAllText(trialPath+".error",msg);win.Dispatcher.BeginInvoke(leave);}};
 Action<string,string,Action> ask=(message,label,fn)=>{choice=fn;hint.Text=message;yes.Content=label;yes.Visibility=no.Visibility=Visibility.Visible;view.IsEnabled=commit.IsEnabled=back.IsEnabled=false;no.Focus();};
 yes.Click+=(a,b)=>{try{choice();}catch(Exception ex){error(ex.Message);}};
 no.Click+=(a,b)=>reset();
 back.Click+=(a,b)=>{if(!loaded)leave();else ask("返回档位列表将放弃尚未写回的修改。","放弃并返回",leave);};
 commit.Click+=(a,b)=>{commit.IsEnabled=false;try{type.GetMethod("Submit").Invoke(view,null);}catch(Exception ex){error(ex.Message);}};
 Action<byte[]> save=data=>{if(closed||choice!=null)return;try{
 int changed=Validate(before,data);
 if(trialPath!=null){File.WriteAllBytes(trialPath+".output",data);trialResult=changed==1?0:4;leave();return;}
 if(changed==0){reset();hint.Text="没有检测到修改，原档未写入。";return;}
 ask("将改动 "+changed+" 个数据值，原档会自动备份。确认写回此档位？","确认写回",()=>{
 busy=false;try{Idle();Commit(file,before,data,BackupDir(file));}finally{busy=true;}
 leave();status.Text="已备份并写回 "+SlotId(file);});
 }catch(Exception ex){error(ex.Message);}};
 Action ready=async ()=>{
 if(closed)return;
 try{
 if(trialPath==null&&StackEnabled()){
 ActiveLimit();
 var execute=type.GetMethod("ExecuteScriptAsync",new[]{typeof(string)});
 await (Task<string>)execute.Invoke(view,new object[]{"enableMaterialStacks()"});
 }
 if(!closed){loaded=true;reset();}
 }catch(Exception ex){error(ex.GetBaseException().Message);}
 };
 view.Loaded+=(a,b)=>{try{type.GetMethod("Open").Invoke(view,new object[]{dir,before,save,ready,error,trialPath==null?"":"edit"});}catch(Exception ex){error(ex.ToString());}};
 busy=true;foreach(var el in old)el.Visibility=Visibility.Collapsed;grid.Children.Add(page);
 });}

 static void RestoreSlot(string file){
 Idle();string dir=BackupDir(file);
 var dlg=new Microsoft.Win32.OpenFileDialog{Title="选择此档位的编辑备份",InitialDirectory=dir,Filter="存档备份|*.sav"};
 if(dlg.ShowDialog()!=true)return;
 if(!string.Equals(P.GetDirectoryName(dlg.FileName),dir,StringComparison.OrdinalIgnoreCase))throw new Exception("请选择此档位自己的备份。");
 WriteSlot(file,File.ReadAllBytes(file),File.ReadAllBytes(dlg.FileName));Page(4);}
 static void SlotCards(){
 var parent=Find<DockPanel>("Tools");
 var content=new StackPanel();slots=new ScrollViewer{Content=content,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled};
 log.Visibility=Visibility.Collapsed;parent.Children.Add(slots);
 BindingPanel(content);
 int slotLimit=0;
 try{var state=ActiveState();if(state.ContainsKey("capacity"))slotLimit=Convert.ToInt32(state["capacity"]);}catch{}
 string baseSave=P.Combine(root,"save");
 var roots=new List<string>{baseSave};var profiles=P.Combine(root,"save-profiles");
 if(Directory.Exists(profiles))roots.AddRange(Directory.GetDirectories(profiles));
 int total=0;
 foreach(string dir in roots.Where(Directory.Exists)){
 var files=Directory.GetFiles(dir,"game_data.sav",SearchOption.AllDirectories)
 .Where(f=>Regex.IsMatch(f.Substring(dir.Length+1),@"^(save\\)?(save_\d+\\)?\d+\\game_data\.sav$",RegexOptions.IgnoreCase))
 .OrderByDescending(f=>File.GetLastWriteTimeUtc(f)).ToList();
 if(files.Count==0)continue;total+=files.Count;
 Section(content,(dir==baseSave?"默认存档":"档案 · "+P.GetFileName(dir))+"    "+files.Count+" 个档位");
 foreach(string file in files){
 var row=new DockPanel();string loc=P.GetDirectoryName(file);int index=int.Parse(P.GetFileName(loc));
 var edit=new Button{Content="编辑",Width=70,Background=ColorOf("#147D82"),VerticalAlignment=VerticalAlignment.Center};DockPanel.SetDock(edit,Dock.Right);row.Children.Add(edit);edit.Click+=(a,b)=>EditSlot(file);
 var restore=new Button{Content="还原",Width=70,Margin=new Thickness(0,0,8,0),VerticalAlignment=VerticalAlignment.Center,IsEnabled=Directory.Exists(BackupDir(file))&&Directory.GetFiles(BackupDir(file),"*.sav").Length>0};
 DockPanel.SetDock(restore,Dock.Right);row.Children.Add(restore);restore.Click+=(a,b)=>Guard(()=>RestoreSlot(file));
 var wrap=new StackPanel();wrap.Children.Add(row);
 if(dir==baseSave){
 var cap=new Button{Content="容量",Width=68,VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,8,0)};
 DockPanel.SetDock(cap,Dock.Right);row.Children.Add(cap);cap.Click+=(a,b)=>Guard(()=>StockPanel(wrap,file));}
 string jpg=P.Combine(loc,"caption.jpg");
 if(File.Exists(jpg))try{
 var img=new BitmapImage();img.BeginInit();img.CacheOption=BitmapCacheOption.OnLoad;img.DecodePixelWidth=240;img.StreamSource=new MemoryStream(File.ReadAllBytes(jpg));img.EndInit();row.Children.Add(new Image{Source=img,Width=120,Height=68,Stretch=Stretch.UniformToFill,Margin=new Thickness(0,0,15,0)});}catch{}
 var info=new StackPanel{VerticalAlignment=VerticalAlignment.Center};
 info.Children.Add(new TextBlock{Text=(index<6?"普通模式":index<8?"大师模式":"存档")+"    ·    档位 "+index,FontWeight=FontWeights.SemiBold});
 info.Children.Add(new TextBlock{Text="文件时间  "+File.GetLastWriteTime(file).ToString("yyyy-MM-dd  HH:mm:ss"),Foreground=ColorOf("#BCC7D4"),Margin=new Thickness(0,4,0,2)});
 if(dir==baseSave&&(slotLimit==100||slotLimit==200)){
 string summaryText;
 try{int[] held;var raw=File.ReadAllBytes(file);var where=Stock(raw,out held);summaryText=StockLabel(raw,where)+"   ·   上限 "+slotLimit;}
 catch{summaryText="暂时无法读取背包格数";}
 info.Children.Add(new TextBlock{Text=summaryText,ToolTip="存档保留原有格数。点击「容量」可扩至当前上限或单独设置。",FontSize=13,Foreground=ColorOf("#74D4C9"),TextTrimming=TextTrimming.CharacterEllipsis});
 }
 info.Children.Add(new TextBlock{Text=SlotId(file),TextTrimming=TextTrimming.CharacterEllipsis,Foreground=ColorOf("#8FB2CF"),FontSize=12});
 row.Children.Add(info);content.Children.Add(new Border{Child=wrap,ToolTip=file,Padding=new Thickness(10),Background=ColorOf("#212429"),CornerRadius=new CornerRadius(7),Margin=new Thickness(0,0,7,6)});}}
 if(total==0)Section(content,"未发现可编辑档位，请先在游戏内保存。");}
 static void SlotTest(string dir){
 var p=P.Combine(dir,"slot-test.sav");var src=File.ReadAllBytes(P.Combine(dir,"edtest/input.sav"));var dst=File.ReadAllBytes(P.Combine(dir,"edtest/edited.sav"));
 File.WriteAllBytes(p,src);var backup=Commit(p,src,dst,dir);
 if(!File.ReadAllBytes(backup).SequenceEqual(src)||!File.ReadAllBytes(p).SequenceEqual(dst))throw new Exception("backup");
 bool blocked=false;try{Commit(p,src,dst,dir);}catch{blocked=true;}if(!blocked)throw new Exception("stale");
 var second=Commit(p,dst,src,dir);if(!File.ReadAllBytes(p).SequenceEqual(src))throw new Exception("restore");
 File.Delete(second);File.Delete(backup);File.Delete(p);}


 [System.Runtime.InteropServices.DllImport("user32.dll",SetLastError=true)]static extern IntPtr SetParent(IntPtr child,IntPtr parent);
 [System.Runtime.InteropServices.DllImport("user32.dll")]static extern IntPtr GetParent(IntPtr hwnd);
 [System.Runtime.InteropServices.DllImport("user32.dll",EntryPoint="GetWindowLongPtrW")]static extern IntPtr Style(IntPtr hwnd,int field);
 [System.Runtime.InteropServices.DllImport("user32.dll",EntryPoint="SetWindowLongPtrW")]static extern IntPtr StyleSet(IntPtr hwnd,int field,IntPtr val);
 [System.Runtime.InteropServices.DllImport("user32.dll")]static extern bool SetWindowPos(IntPtr hwnd,IntPtr after,int x,int y,int w,int h,uint flags);
 [System.Runtime.InteropServices.DllImport("user32.dll")]static extern bool PostMessage(IntPtr wnd,uint msg,IntPtr wp,IntPtr lp);
 static async void NativePane(string test=null){
 if(busy)return;
 var grid=(Grid)win.Content;var old=grid.Children.Cast<UIElement>().Where(el=>el.Visibility==Visibility.Visible).ToList();
 var page=new DockPanel();var bar=new DockPanel{Margin=new Thickness(12,6,12,6)};DockPanel.SetDock(bar,Dock.Top);page.Children.Add(bar);
 var back=new Button{Content="完成并返回",Padding=new Thickness(16,6,16,6)};bar.Children.Add(back);
 bar.Children.Add(new TextBlock{Text="完整原版设置    ·    使用游戏自身的预设、显存估算和手柄按键识别",Margin=new Thickness(16,0,0,0),VerticalAlignment=VerticalAlignment.Center});
 var host=new System.Windows.Forms.Integration.WindowsFormsHost();
 var panel=new System.Windows.Forms.Panel();host.Child=panel;page.Children.Add(host);
 Process proc=null;IntPtr wnd=IntPtr.Zero;
 try{
 Idle();if(Dirty()||apply.IsEnabled)throw new Exception("请先保存设置并应用或撤销待处理的模组更改。");
 busy=true;Grid.SetRowSpan(page,3);foreach(var el in old)el.Visibility=Visibility.Collapsed;grid.Children.Add(page);
 var si=new ProcessStartInfo(P.Combine(root,"savagewind.exe"),"--config"){WorkingDirectory=root,UseShellExecute=false};
 si.EnvironmentVariables.Remove("SAVAGEWIND_NO_LAUNCHER");
 if(test!=null){si.EnvironmentVariables["SAVAGEWIND_SETTINGS"]=P.Combine(test,"native-test.ini");si.EnvironmentVariables["SAVAGEWIND_SAVE_DIR"]=P.Combine(test,"save");}
 proc=Process.Start(si);
 back.Click+=(a,b)=>{if(wnd!=IntPtr.Zero)PostMessage(wnd,16,IntPtr.Zero,IntPtr.Zero);else if(!proc.HasExited)proc.CloseMainWindow();};
 for(int i=0;i<200&&!proc.HasExited;i++){proc.Refresh();wnd=proc.MainWindowHandle;if(wnd!=IntPtr.Zero&&i>20)break;await Task.Delay(100);}
 if(wnd==IntPtr.Zero)throw new Exception("未找到可嵌入的原版配置窗口。");
 long style=0;IntPtr panelHandle=panel.Handle;
 for(int attempt=0;attempt<25&&!proc.HasExited;attempt++){
 proc.Refresh();var candidate=proc.MainWindowHandle;if(candidate!=IntPtr.Zero)wnd=candidate;
 style=Style(wnd,-16).ToInt64();SetParent(wnd,panelHandle);StyleSet(wnd,-16,new IntPtr((style&~0x80CF0000L)|0x40000000L));
 if(GetParent(wnd)==panelHandle)break;StyleSet(wnd,-16,new IntPtr(style));await Task.Delay(180);}
 if(GetParent(wnd)!=panelHandle){
 if(test!=null){File.WriteAllText(P.Combine(test,"native-fallback.txt"),proc.MainWindowTitle);proc.CloseMainWindow();}
 else{back.Content="关闭原版配置并返回";bar.Children.Add(new TextBlock{Text="此版本使用原版独立窗口。"});}
 await Task.Run(()=>proc.WaitForExit());return;}
 Action resize=()=>SetWindowPos(wnd,IntPtr.Zero,0,0,Math.Max(1,panel.ClientSize.Width),Math.Max(1,panel.ClientSize.Height),0x64);
 panel.Resize+=(a,b)=>resize();resize();
 if(test!=null){await Task.Delay(1500);File.WriteAllText(P.Combine(test,"native-ok.txt"),"attached "+panel.ClientSize);PostMessage(wnd,16,IntPtr.Zero,IntPtr.Zero);}
 await Task.Run(()=>proc.WaitForExit());
 }catch(Exception ex){if(test!=null)File.WriteAllText(P.Combine(test,"native-error.txt"),ex.ToString());else Notice(win,ex.Message);}
 finally{if(proc!=null){if(!proc.HasExited)proc.CloseMainWindow();proc.Dispose();}
 grid.Children.Remove(page);host.Dispose();foreach(var el in old)el.Visibility=Visibility.Visible;
 busy=false;if(test!=null)Application.Current.Shutdown();else Guard(()=>{Settings();Page(active);Update();});}}


 static void AboutLink(string label,string repo){
 string url="https://github.com/"+repo;
 LinkRow(12,label+"\n"+url,"打开 GitHub ↗",()=>Process.Start(new ProcessStartInfo(url){UseShellExecute=true}));}
 static void Page(int i){
 if(playing&&i!=18)return;
 if(Restoring()&&!testing&&i!=20){i=20;helpTab=2;}
 if(slots!=null){Find<DockPanel>("Tools").Children.Remove(slots);slots=null;log.Visibility=Visibility.Visible;}

 StopScroll();int previous=active;active=i;
 foreach(var pair in nav){
   bool selected=pair.Key==i;var b=pair.Value;
   Tint(b,selected);b.Foreground=ColorOf(selected?"#9FEBDC":"#C5D4DD");
   var panel=(StackPanel)b.Content;var marker=panel.Children[0];
   if(marker.Opacity!=(selected?1:0))Fade(marker,selected?1:0,140);
   ((System.Windows.Shapes.Path)panel.Children[1]).Fill=selected?ColorOf("#84E3D2"):ColorOf("#A5B7C9");
 }
 if(previous!=i){
    if(nav.ContainsKey(i)&&nav[i].IsLoaded)nav[i].BringIntoView();
    EnterPage(Find<FrameworkElement>(i==18?"NavHost":i==19?"StudioHost":i==0?"Hero":i==2?"Collection":i>=6?"Settings":"Tools"));
 }
 Find<Grid>("NavHost").Visibility=i==18?Visibility.Visible:Visibility.Collapsed;
 Find<Grid>("StudioHost").Visibility=i==19?Visibility.Visible:Visibility.Collapsed;
 for(int j=0;j<4;j++)Find<FrameworkElement>(new[]{"Hero","Settings","Collection","Tools"}[j]).Visibility=i!=18&&i!=19&&j==(i>=6?1:Math.Min(i,3))?Visibility.Visible:Visibility.Collapsed;
 if(i==0){
 Find<StackPanel>("Cards").Children.Clear();
 Card(File.Exists(P.Combine(root,"extracted/swgame.dll"))?"●    检测到游戏代码    ·    "+(Directory.Exists(P.Combine(root,"extracted/aoc1"))?"已检测到 DLC":"未检测到 DLC"):"○    游戏代码待编译",3);
 Card("↑    Savage Wind   "+build,5);Card("◆    "+(current.Length==0?"未启用模组":string.Join(" + ",current)),2);return;}
 if(i==18){OpenProgressMap();return;}
 if(i==19){OpenStudio();return;}
 if(panes.ContainsKey(i)){ShowPane(i);return;}if(i<3)return;
 actions.Children.Clear();log.Clear();Find<TextBlock>("Heading").Text=titles[i];
 string hint="";
 if(i==5){
 hint="更新整个 Savage Wind 程序包，包括原版启动器。检查不会安装。更新、回滚前请先恢复原版模组状态。";
 Add("管理器在线更新",ManagerOnline);Add("检查游戏更新",CheckUpdate);Add("安装更新",()=>{if(string.IsNullOrEmpty(offered))throw new Exception("请先检查更新。");Maintenance("上次检查可用版本 "+offered+"。官方工具会重新检查最新版本。\n从 "+build+" 升级", "--apply");});Add("官方更新器 ↗",()=>Maintenance("打开官方更新器，管理",""));Add("回滚上一版本",()=>Maintenance("回滚","--rollback"));Add("恢复中断的更新",()=>Maintenance("恢复","--recover"));
 log.Text="当前版本   "+build+"\n游戏目录   "+root;}
 else if(i==3){
 hint="使用此版本随附的工具，从当前 extracted 重新构建游戏代码。导入新游戏文件请打开原版配置。";
 Add("资源目录",()=>Folder("extracted"));Add("原版文件管理 ↗",()=>{Clean();External(false);});
 if(modern){Add("游戏状态",()=>RunTool(sw,"status"));Add("完整校验",()=>{Clean();RunTool(sw,"verify");});
 Add("编译游戏",()=>{Clean();if(!File.Exists(P.Combine(root,"extracted/exefs/main"))||!Directory.Exists(P.Combine(root,"extracted/romfs")))throw new Exception("缺少已解包的游戏文件，请在原版文件管理中导入。");if(Confirm("从本目录 extracted 编译游戏代码？请保持窗口打开。"))RunTool(sw,"setup --json");});
 Add("着色器状态",()=>RunTool(sw,"shaders"));Add("预编译着色器",()=>{Clean();if(Confirm("开始预编译着色器？"))RunTool(sw,"precompile-shaders");});}
 else {Add("编译游戏 ↗",()=>{Clean();External(false);});hint="编译由当前版本的原版游戏文件页执行。";}}
 else if(i==4){
 hint="选择档位编辑副本。确认写回前会自动备份，游戏运行时无法编辑。";
 Add("刷新",()=>Page(4));Add("存档目录",()=>Folder("save"));Add("原版存档管理 ↗",()=>External(false));
 if(modern){foreach(var pair in new[]{"档案列表|saves list","查看备份|saves backups","备份当前档案|saves backup"}){var parts=pair.Split('|');Add(parts[0],()=>RunTool(sw,parts[1],msg=>Notice(win,msg,parts[0])));}}
 SlotCards();}
 Find<TextBlock>("Hint").Text=hint;}


 static bool playing,connecting;
 static int livePort;
 static FrameworkElement mapView;
 static Process server;
 static string mapUrl;
 static int FreePort(){
 var s=new System.Net.Sockets.TcpListener(System.Net.IPAddress.Loopback,0);
 try{s.Start();return ((System.Net.IPEndPoint)s.LocalEndpoint).Port;}finally{s.Stop();}}
 static void DisposeMap(){
 if(mapView==null)return;
 var v=mapView;mapView=null;
 Find<Grid>("NavHost").Children.Remove(v);((IDisposable)v).Dispose();}
 static async void OpenProgressMap(){
 if(connecting)return;
 var msg=Find<TextBlock>("MapMsg");var retry=Find<Button>("RetryMap");
 connecting=true;
 try{
 if(server!=null&&server.HasExited){DisposeMap();server.Dispose();server=null;mapUrl=null;}
 if(mapView!=null)return;
 retry.Visibility=Visibility.Collapsed;msg.Text="正在连接本机地图…";
 if(livePort==0)livePort=FreePort();
 if(mapUrl==null){
 var file=P.Combine(home,"progress-map","BotWProgressMap.exe");
 if(!File.Exists(file))throw new Exception("地图组件缺失，请用完整安装包修复。");
 int port=FreePort();while(port==livePort)port=FreePort();
 var token=serverKey=Guid.NewGuid().ToString("N");
 var si=new ProcessStartInfo(file,"--no-browser --host 127.0.0.1 --port "+port){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true};
 si.EnvironmentVariables["BOTW_DIR"]=root;si.EnvironmentVariables["SAVAGEWIND_DATA_ROOT"]=root;
 si.EnvironmentVariables["SW_MANAGER_PORT"]=livePort.ToString();
 si.EnvironmentVariables["SW_MANAGER_PARENT"]=Process.GetCurrentProcess().Id.ToString();
 si.EnvironmentVariables["SW_MANAGER_TOKEN"]=token;
 server=Process.Start(si);
 var url="http://127.0.0.1:"+port+"/";
 await Task.Run(()=>{
 for(int k=0;k<150&&!server.HasExited;k++){
 try{
 var req=System.Net.WebRequest.CreateHttp(url+"api/ping");req.Proxy=null;req.Timeout=650;req.AllowAutoRedirect=false;
 using(var response=req.GetResponse())using(var sr=new StreamReader(response.GetResponseStream())){
 var data=new JavaScriptSerializer().Deserialize<D>(sr.ReadToEnd());
 if(data.ContainsKey("manager")&&(string)data["manager"]==token)return;}
 }catch(System.Net.WebException){}
 System.Threading.Thread.Sleep(180);}
 throw new Exception("地图服务未就绪，请查看 progress-map/app.log。");});
 mapUrl=url+"?manager=1";
 }
 var type=System.Reflection.Assembly.LoadFrom(P.Combine(home,"SaveEditor","MapHost.dll")).GetType("MapHost",true);
 var v=mapView=(FrameworkElement)Activator.CreateInstance(type);
 Find<Grid>("NavHost").Children.Add(v);
 Action<string> fail=err=>win.Dispatcher.BeginInvoke(new Action(()=>{if(mapView!=v)return;DisposeMap();msg.Text=err;retry.Visibility=Visibility.Visible;}));
 type.GetMethod("Open").Invoke(v,new object[]{mapUrl,fail});
 }catch(Exception ex){DisposeMap();msg.Text=ex.GetBaseException().Message;retry.Visibility=Visibility.Visible;}
 finally{connecting=false;}}
 static void GameLock(bool on){
 playing=on;
 foreach(var pair in nav)if(pair.Key!=18)pair.Value.IsEnabled=!on;
 foreach(string n in new[]{"Versions","Play","Native","Help","LiveNav","Hero","Collection","Tools","StudioHost","Settings"})Find<FrameworkElement>(n).IsEnabled=!on;
 if(on)apply.IsEnabled=false;
 Find<Button>("Play").Content=on?"游戏运行中":"▶   开始游戏";
 }

 static string BindingPath{get{return P.Combine(home,"save-binding.json");}}
 static D ActiveState(){return json2.Deserialize<D>(File.ReadAllText(P.Combine(home,"state.json")));}
 static D Snapshot(){
 var s=ActiveState();var plan=new D();
 foreach(var k in new[]{"names","options","capacity","difficulty","gameplay_cheats","monster_hp"})
 plan[k]=s.ContainsKey(k)?s[k]:k=="options"?(object)new D():k=="capacity"?(object)0:k=="monster_hp"?(object)false:new string[0];
 return plan;}
 static string DescribePlan(D plan){
 var names=Items(plan["names"]).Cast<string>().ToArray();
 return (names.Length==0?"原版":string.Join(" + ",names))+"  ·  容量 "+plan["capacity"]+"  ·  高难 "+(Items(plan["difficulty"]).Any()?string.Join("、",Items(plan["difficulty"])):"无")+"  ·  玩法 "+(Items(plan["gameplay_cheats"]).Any()?string.Join("、",Items(plan["gameplay_cheats"])):"无")+"  ·  显血 "+(Convert.ToBoolean(plan["monster_hp"])?"开":"关");}
 static D BoundPlan(){return json2.Deserialize<D>(File.ReadAllText(BindingPath));}
 static object Canonical(object value){
 var d=value as D;if(d!=null)return new SortedDictionary<string,object>(d.ToDictionary(k=>k.Key,k=>Canonical(k.Value)),StringComparer.Ordinal);
 if(!(value is string)&&value is System.Collections.IEnumerable)return Items(value).Select(Canonical).ToArray();return value;}
 static bool Matches(D plan){return json2.Serialize(Canonical(plan))==json2.Serialize(Canonical(Snapshot()));}
 static void CheckBinding(){
 if(Restoring()||Pending())throw new Exception("有未完成的模组操作，请先恢复。");
 if(!File.Exists(BindingPath))return;
 try{if(Matches(BoundPlan()))return;}catch{}
 Page(4);throw new Exception("当前方案与默认存档的绑定不符，或绑定文件已损坏。已阻止启动，请在存档管理中检查。");}
 static void BindingPanel(StackPanel panel){
 var bar=new WrapPanel();var label=new TextBlock{TextWrapping=TextWrapping.Wrap,Foreground=ColorOf("#A9DBD3"),Margin=new Thickness(4,3,8,7)};
 panel.Children.Add(label);panel.Children.Add(bar);
 Action<string,Action> action=(title,fn)=>{var btn=new Button{Content=title,Margin=new Thickness(0,0,8,8),Padding=new Thickness(10,5,10,5)};bar.Children.Add(btn);btn.Click+=(a,b)=>Guard(()=>{Idle();fn();});};
 if(!File.Exists(BindingPath)){
 label.Text="默认存档 · 全部档位未绑定，切换底包后可直接启动";
 action("绑定已应用方案",()=>{
 if(apply.IsEnabled||Pending())throw new Exception("请先应用或撤销修改。");
 var p=Snapshot();
 if(!Confirm("将默认 save 目录全部档位绑定到以下方案？\n"+DescribePlan(p)+"\n不匹配时将拦截管理器启动游戏。"))return;
 var tmp=BindingPath+"."+Guid.NewGuid()+".tmp";
 try{File.WriteAllText(tmp,json2.Serialize(p));File.Move(tmp,BindingPath);}finally{if(File.Exists(tmp))File.Delete(tmp);}
 Page(4);});return;}
 action("解除绑定",()=>{if(Confirm("解除默认存档全部档位的启动保护？存档内容不变。")){File.Delete(BindingPath);Page(4);}});
 try{
 var p=BoundPlan();bool ok=Matches(p);
 label.Text=(ok?"默认存档 · 方案匹配   ":"默认存档 · 已拦截启动   ")+DescribePlan(p);
 if(!ok){
 label.Foreground=ColorOf("#FFCA84");
 action("载入绑定的模组选择",()=>{
 var names=Items(p["names"]).Cast<string>().ToArray();
 if(names.Except(list.Children.OfType<DockPanel>().Select(x=>(string)x.Tag)).Any())throw new Exception("模组库缺少绑定的模组，请先补齐。");
 if(!Confirm("载入绑定的模组顺序、选项和容量？请手动应用，并核对高难度、显血及玩法。"))return;
 Find<CheckBox>("Gear200").IsChecked=ReadCapacity(p)==200;
 FillList(names,(D)p["options"]);Page(2);});}
 }catch{label.Text="绑定文件无法读取，已拦截启动。";}}
 static int[] Stock(byte[] data,out int[] used){
 Validate(data,data);
 var keys=new uint[]{0x8c270c56,0xe7ce4453,0x2fc0d2ab};
 var offsets=new int[3];var words=new List<byte>();
 for(int i=12;i+8<=data.Length;i+=8){
 uint id=BitConverter.ToUInt32(data,i);
 int k=Array.IndexOf(keys,id);
 if(k>=0){if(offsets[k]!=0)throw new Exception("重复格数字段");offsets[k]=i+4;}
 if(id==0x5f283289)for(int j=4;j<8;j++)words.Add(data[i+j]);}
 if(offsets.Contains(0)||words.Count==0||words.Count%64!=0)throw new Exception("无法验证背包结构。");
 used=new int[3];var raw=words.ToArray();
 for(int i=0;i<raw.Length;i+=64){
 string name=System.Text.Encoding.ASCII.GetString(raw,i,64).Split('\0')[0];
 if(Regex.IsMatch(name,"^Weapon_(Lsword|Sword|Spear)_"))used[0]++;
 if(name.StartsWith("Weapon_Bow_"))used[1]++;
 if(name.StartsWith("Weapon_Shield_"))used[2]++;}
 return offsets;}
 static bool StackSupported(){
   if(!modern||!File.Exists(Pref("trio07/stack.json")))return false;
   var id=P.Combine(root,"extracted/swgame.dll.id");
   if(!File.Exists(id))return false;
   string key=File.ReadAllText(id).Trim();
   return key=="82b4531e3d8307d8"||key=="4b84ee9f4e2915de";
 }
 static bool StackEnabled(){
   var state=ActiveState();
   return state.ContainsKey("stack9999")&&Convert.ToBoolean(state["stack9999"]);
 }
 static bool CheckStacks(){
   var dir=P.Combine(root,"save");
   if(!Directory.Exists(dir))return true;
   foreach(var file in Directory.GetFiles(dir,"game_data.sav",SearchOption.AllDirectories)){
    var b=File.ReadAllBytes(file);var raw=new List<byte>();var amounts=new List<uint>();
    for(int i=12;i+8<=b.Length;i+=8){
     var key=BitConverter.ToUInt32(b,i);
     if(key==0x5f283289)for(int j=4;j<8;j++)raw.Add(b[i+j]);
     else if(key==0x6a09fc59)amounts.Add(BitConverter.ToUInt32(b,i+4));}
    var names=raw.ToArray();
    for(int j=0;j<amounts.Count&&j*64+64<=names.Length;j++){
     if(amounts[j]<=999)continue;
     var name=System.Text.Encoding.ASCII.GetString(names,j*64,64).Split('\0')[0];
     if(name.StartsWith("Item_")||name.StartsWith("Animal_Insect_")||name.StartsWith("Animal_Fish_")||name=="BeeHome")
      return Notice(win,SlotId(file)+"   ·   "+name+" × "+amounts[j]+"\n当前有材料超过 999。停用扩容后读取并保存，超出的数量可能丢失。建议保留扩容并备份存档。仍要继续？","材料数量保护",true);
    }
   }
   return true;
 }


 static int ActiveLimit(){
 var s=ActiveState();var k=s.ContainsKey("capacity")?Convert.ToInt32(s["capacity"]):0;
 if(k!=100&&k!=200)throw new Exception("请先应用 100 或 200 格容量方案。");
 var live=(D)s["live"];foreach(string dll in new[]{"extracted/swgame.dll","extracted/romfs/Pack/Bootup.pack"}){
 using(var f=File.OpenRead(P.Combine(root,dll)))using(var hash=System.Security.Cryptography.SHA256.Create())
 if(!live.ContainsKey(dll)||!string.Equals(BitConverter.ToString(hash.ComputeHash(f)).Replace("-",""),(string)live[dll],StringComparison.OrdinalIgnoreCase))throw new Exception("容量补丁或资源表与已应用方案不一致，请重新应用模组。");}
 return k;}
 static string StockLabel(byte[] b,int[] offsets){
 return string.Join("   ",offsets.Select((pos,j)=>new[]{"近战 ","弓 ","盾 "}[j]+BitConverter.ToInt32(b,pos)));}
 static byte[] ExpandStock(byte[] before,int limit){
 if(limit!=100&&limit!=200)throw new Exception("容量方案无效。");
 int[] held;var offsets=Stock(before,out held);var after=(byte[])before.Clone();
 for(int j=0;j<3;j++){
 int value=BitConverter.ToInt32(before,offsets[j]);
 if(value<1||value>limit||held[j]>limit)throw new Exception("当前格数或持有数量超出方案范围，无法直接扩容。");
 BitConverter.GetBytes(limit).CopyTo(after,offsets[j]);}
 Validate(before,after);return after;}
 static void FillStock(string file,byte[] before,int limit){
 var after=ExpandStock(before,limit);int[] used;
 if(!Notice(win,"档位  ·  "+SlotId(file)+"\n\n"+StockLabel(before,Stock(before,out used))+"  →  每类 "+limit+" 格\n只改变此档位的格数，不增加物品。写回前会备份原档。","扩至当前上限",true))return;
 Idle();CheckBinding();if(ActiveLimit()!=limit)throw new Exception("容量方案已改变，请刷新。");
 var backup=Commit(file,before,after,BackupDir(file));Page(4);
 Notice(win,"已扩至每类 "+limit+" 格。请在游戏中读取刚才修改的档位。\n备份位置\n"+backup,"存档扩容完成");
 }




 static void StockPanel(StackPanel wrap,string file){
 if(wrap.Children.Count>1){wrap.Children.RemoveAt(1);return;}
 Idle();CheckBinding();int k=ActiveLimit();var before=File.ReadAllBytes(file);int[] used;
 var offsets=Stock(before,out used);
 var bar=new WrapPanel{VerticalAlignment=VerticalAlignment.Center};
 var fields=new List<TextBox>();var borders=new List<Border>();
 var button=new Button{Content="写回格数",Padding=new Thickness(15,8,15,8),Margin=new Thickness(0,4,8,4)};
 var group=new WrapPanel{VerticalAlignment=VerticalAlignment.Center};
 var note=new TextBlock{FontSize=12,Margin=new Thickness(0,5,0,0),TextWrapping=TextWrapping.Wrap};
 Action refresh=()=>{
  bool changed=false;var invalid=new List<string>();
  for(int i=0;i<3;i++){
   int value;var input=fields[i];int min=Math.Max(1,used[i]);
   bool ok=int.TryParse(input.Text,out value)&&value>=min&&value<=k;
   if(!ok)invalid.Add(new[]{"近战","弓","盾"}[i]+" 需填 "+min+"–"+k);
   borders[i].BorderBrush=ColorOf(!ok?"#E18B76":input.IsKeyboardFocusWithin?"#60D5CA":input.IsMouseOver?"#59808A":"#38515C");
   borders[i].Background=ColorOf(input.IsKeyboardFocusWithin?"#132E35":"#0E1B23");
   changed|=value!=BitConverter.ToInt32(before,offsets[i]);
  }
  button.IsEnabled=invalid.Count==0&&changed;
  note.Foreground=ColorOf(invalid.Count>0?"#FFB09A":"#99B6C2");
  note.Text=invalid.Count>0?string.Join("    ",invalid):"每类上限 "+k+" 格    ·    不可低于持有数量    ·    写回前自动备份";
 };
 for(int j=0;j<3;j++){
 int old=BitConverter.ToInt32(before,offsets[j]);if(old<0||old>200||used[j]>k)throw new Exception("格数或持有数量异常，已停止。");
 int minimum=Math.Max(1,used[j]);
 var cell=new StackPanel{Orientation=Orientation.Horizontal,VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,4,16,4)};
 var label=new StackPanel{VerticalAlignment=VerticalAlignment.Center,MinWidth=50};
 label.Children.Add(new TextBlock{Text=new[]{"近战","弓","盾"}[j],FontWeight=FontWeights.SemiBold,Foreground=ColorOf("#E0EDF2")});
 label.Children.Add(new TextBlock{Text="至少 "+minimum,FontSize=11,Foreground=ColorOf("#90B0BF")});
 cell.Children.Add(label);
 var field=new TextBox{Text=Math.Max(old,minimum).ToString(),Width=58,Height=34,FontSize=15,FontWeight=FontWeights.SemiBold,TextAlignment=TextAlignment.Center,
  Background=Brushes.Transparent,Foreground=ColorOf("#E0F5F3"),BorderThickness=new Thickness(0),Padding=new Thickness(1),FocusVisualStyle=null,
  CaretBrush=ColorOf("#73E1D6"),SelectionBrush=ColorOf("#247F83"),SelectionOpacity=.8,VerticalContentAlignment=VerticalAlignment.Center,ToolTip=minimum+" – "+k+" 格"};
 var border=new Border{Child=field,CornerRadius=new CornerRadius(7),BorderThickness=new Thickness(1)};
 fields.Add(field);borders.Add(border);cell.Children.Add(border);bar.Children.Add(cell);
 field.GotKeyboardFocus+=(a,b)=>{field.SelectAll();refresh();};
 field.PreviewMouseLeftButtonDown+=(a,b)=>{if(!field.IsKeyboardFocusWithin){b.Handled=true;field.Focus();}};
 field.LostKeyboardFocus+=(a,b)=>refresh();field.MouseEnter+=(a,b)=>refresh();field.MouseLeave+=(a,b)=>refresh();
 field.TextChanged+=(a,b)=>refresh();
 field.PreviewKeyDown+=(a,b)=>{
  if(b.Key!=System.Windows.Input.Key.Up&&b.Key!=System.Windows.Input.Key.Down)return;
  int value;if(int.TryParse(field.Text,out value)&&value>=minimum&&value<=k)field.Text=Math.Max(minimum,Math.Min(k,value+(b.Key==System.Windows.Input.Key.Up?1:-1))).ToString();
  b.Handled=true;
 };
 }
 refresh();

 button.Click+=(a,b)=>Guard(()=>{
 Idle();CheckBinding();if(k!=ActiveLimit())throw new Exception("方案已变更。");
 var after=(byte[])before.Clone();
 for(int j=0;j<3;j++){int value;if(!int.TryParse(fields[j].Text,out value)||value<Math.Max(1,used[j])||value>k)throw new Exception("请按各类下限及当前上限填写，不可低于持有数量。");
 BitConverter.GetBytes(value).CopyTo(after,offsets[j]);}
 WriteSlot(file,before,after);Page(4);});
 group.Children.Add(button);
 if(offsets.All(pos=>BitConverter.ToInt32(before,pos)>=1&&BitConverter.ToInt32(before,pos)<=k)&&offsets.Any(pos=>BitConverter.ToInt32(before,pos)<k)){
 var expand=new Button{Content="扩至当前上限 · "+k+" 格",Padding=new Thickness(12,6,12,6),Margin=new Thickness(0,4,0,4),Background=ColorOf("#147D82")};
 expand.Click+=(a,b)=>Guard(()=>FillStock(file,before,k));group.Children.Add(expand);}
 bar.Children.Add(group);
 var content=new StackPanel();content.Children.Add(bar);content.Children.Add(note);
 wrap.Children.Add(new Border{Background=ColorOf("#14242E"),CornerRadius=new CornerRadius(8),Padding=new Thickness(14,8,14,11),Margin=new Thickness(0,10,0,0),Child=content});}

 static void Guard(Action fn){try{fn();}catch(Exception e){Notice(win,e.Message,"操作未完成");}}
 static void ButtonAction(string key,Action fn){Find<Button>(key).Click+=(a,b)=>Guard(fn);}
 static Process Start(string n,string args){
 var info=new ProcessStartInfo(P.Combine(root,n),args){WorkingDirectory=root,UseShellExecute=false};
 if(args=="--game"){
 info.EnvironmentVariables["SAVAGEWIND_NO_LAUNCHER"]="1";
 if(playing)info.EnvironmentVariables["SAVAGEWIND_CONTROL"]=livePort.ToString();
 else info.EnvironmentVariables.Remove("SAVAGEWIND_CONTROL");}
 return Process.Start(info);}
 static async void External(bool game){
 if(busy)return;
 try{Idle();if(apply.IsEnabled){Page(2);throw new Exception("请先应用模组，或刷新以撤销选择。");}
 if(Restoring()){HelpPage(2);throw new Exception("请先恢复中断的配置操作。");}
 if(game){CheckBinding();if(!StackEnabled()&&!CheckStacks())return;}
 if(!game&&current.Length>0&&!Confirm("当前有模组启用。请仅调整设置，勿在原版窗口更新或重建游戏文件。继续？"))return;Save();busy=true;
 if(game&&Find<CheckBox>("LiveNav").IsChecked==true){
 if(livePort==0)livePort=FreePort();
 GameLock(true);
 }else win.IsEnabled=false;
 using(var p=Start("savagewind.exe",game?"--game":"--config")){
 if(!playing||active!=18)win.WindowState=WindowState.Minimized;await Task.Run(()=>p.WaitForExit());
 if(p.ExitCode!=0)throw new Exception("程序异常退出，请检查 "+P.Combine(root,"savagewind.log"));}
 Settings();}catch(Exception e){MessageBox.Show(e.Message);}finally{if(playing)GameLock(false);busy=false;win.IsEnabled=true;win.WindowState=WindowState.Normal;win.Activate();if(VersionOf(root)!=build){MessageBox.Show("版本已变化，请重新打开管理器。");win.Close();}else Guard(()=>Page(active));}}
 static void LibraryOp(string args){var si=new ProcessStartInfo(P.Combine(home,"python","python.exe"),Quote(P.Combine(home,"library_ops.py"))+" "+args){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=home};using(var proc=Process.Start(si)){proc.WaitForExit();if(proc.ExitCode!=0)throw new Exception(File.ReadAllText(P.Combine(home,"library-error.txt")));}}
 static async void Import(bool swmm,string[] dropped=null){await ImportFiles(swmm,dropped);}
 static async Task ImportFiles(bool swmm,string[] dropped){
 var incoming=new List<string>();bool acquired=false;
 try{Idle();if(apply.IsEnabled)throw new Exception("请先应用或刷新当前选择。");
 var dlg=new Microsoft.Win32.OpenFileDialog{Filter=swmm?"SWMM / Wii U 模组|*.zip;*.7z;*.rar;*.tar;*.gz;*.tgz;*.bz2;*.tbz2;*.xz;*.txz;*.zst;*.lzma;*.cab;*.iso;*.bnp;*.txt;*.json;*.pack;*.sarc;*.ssarc;*.bactorpack;*.sbactorpack;*.bfres;*.sbfres;*.blarc;*.sblarc;*.byml;*.sbyml;*.bgdata;*.bgsvdata;*.bxml;*.sbxml;*.baslist;*.bmodellist;*.bphysics;*.bgparamlist;*.bdrop;*.bshop;*.brecipe;*.bitemico;*.sbitemico;*.bntx;*.bfstm;*.bfwav;*.bars;*.bfsar;*.msbt;*.smubin;*.mubin;*.hkrb;*.hkcl;*.hksc;*.hkrg;*.bfevfl;*.sbfevfl;*.bfsha;*.sbfsha;*.bfarc;*.sbfarc;*.bflim;*.bflyt;*.bflan;*.evfl;*.bcamanim;*.beventpack;*.sbeventpack;*.bstftex;*.sstats;*.stats;*.bmscdef;*.bmscinfo;*.sbquestpack;*.bquestpack;*.sbmapopen;*.sbreviewtex;*.bfotf;*.bfttf;*.bffnt;*.mp4;*.swmmpack":"模组包|*.zip;*.bnp"};
 if(dropped==null){dlg.Multiselect=true;if(dlg.ShowDialog()!=true)return;dropped=dlg.FileNames;}
 acquired=true;busy=true;win.IsEnabled=false;status.Text="正在导入并检查…";
 int count=0;foreach(var file in dropped){if(!File.Exists(file))throw new Exception("请选择模组文件。");status.Text="正在导入 "+P.GetFileName(file);
 var si=new ProcessStartInfo(P.Combine(home,"python","python.exe"),"\""+P.Combine(home,"import_mod.py")+"\" \""+file+"\""+(swmm?" --swmm":"")){WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true};
 using(var p=Process.Start(si)){await Task.Run(()=>p.WaitForExit());if(p.ExitCode!=0)throw new Exception("本次已导入 "+count+" 个。"+P.GetFileName(file)+"："+File.ReadAllText(P.Combine(home,"import-error.txt")));}count++;if(!swmm&&P.GetExtension(file).Equals(".bnp",StringComparison.OrdinalIgnoreCase))incoming.Add(P.GetFileName(file));}
 if(incoming.Count==0)MessageBox.Show("已导入 "+count+" 个模组。勾选后点击「应用模组」。");}
 catch(Exception e){MessageBox.Show(e.Message);}finally{if(acquired){busy=false;win.IsEnabled=true;Guard(Load);}}Forecast(incoming.ToArray());}
 [STAThread]static int Main(string[] args){try{
 bool test=args.Length>0&&args[0]=="--check";root=root.TrimEnd('\\');build=VersionOf(root);
 if(build==null)throw new Exception("未识别到 SW 0.6 / 0.7，请确认游戏目录中有 sw-manifest.txt。");
 if(args.Length==2&&args[0]=="--handoff-test"){Handoff("--check --out "+Quote(P.Combine(args[1],"check.txt")),args[1]);return 0;}bool owned;mutex=new System.Threading.Mutex(true,"Local\\SWCustom"+root.ToLowerInvariant().GetHashCode(),out owned);
 if(!owned)throw new Exception("该版本的管理器已打开。");
 ini=P.Combine(root,"savagewind.ini");
 mods=P.Combine(root,"mods");LibraryOp("prepare");Environment.SetEnvironmentVariable("SW_CUSTOM_LIBRARY",mods);
 using(var f=File.OpenRead(P.Combine(home,"Manager.xaml")))win=(Window)XamlReader.Load(f);
 win.Icon=BitmapFrame.Create(new Uri(P.Combine(home,"Winter.ico")));
 Find<Image>("Logo").Source=new BitmapImage(new Uri(P.Combine(home,"wordmark_config.png")));
 Find<TextBlock>("BuildInfo").Text="Savage Wind   "+build+"    ·    "+root;
 Find<TextBlock>("Source").Text=(build.StartsWith("0.7.")?"0.7 自动迁移已验证的 DLL 补丁   ·   ":"全部关闭并应用可恢复原版   ·   ")+mods;
 list=Find<StackPanel>("List");status=Find<TextBlock>("Status");apply=Find<Button>("Apply");refresh=Find<Button>("Refresh");open=Find<Button>("Open");
 var versions=Find<ComboBox>("Versions");versions.Foreground=Brushes.White;
 foreach(var dir in Directory.GetDirectories(P.GetDirectoryName(root))){
 var v=VersionOf(dir);if(v==null||!File.Exists(P.Combine(dir,"模组管理器.exe")))continue;
 var entry=new ComboBoxItem{Content="SW "+v.Split(new[]{"-nightly"},StringSplitOptions.None)[0]+"   ·   "+P.GetFileName(dir),Tag=dir,ToolTip=dir+"   "+v};
 versions.Items.Add(entry);if(dir.Equals(root,StringComparison.OrdinalIgnoreCase))versions.SelectedItem=entry;}
 int index=versions.SelectedIndex;
 versions.SelectionChanged+=(a,b)=>{if(versions.SelectedIndex==index)return;
 string dest=(string)((ComboBoxItem)versions.SelectedItem).Tag;versions.SelectedIndex=index;
 Guard(()=>{Idle();if(Dirty()||apply.IsEnabled)throw new Exception("请先保存设置并应用或撤销模组更改。");
 Process.Start(new ProcessStartInfo(P.Combine(dest,"模组管理器.exe")){WorkingDirectory=dest});win.Close();});};
 testing=test;Init();InitEdition();ButtonAction("UndoSettings",()=>{if(Confirm("撤销所有设置页尚未保存的更改？"))Settings();});
 StartProfiles();ButtonAction("Refresh",Load);ButtonAction("Open",()=>Process.Start("explorer.exe","\""+mods+"\""));
 ButtonAction("Save",()=>{Save();Notice(win,"设置已保存。");});
 ButtonAction("Play",()=>External(true));ButtonAction("Advanced",()=>NativePane());ButtonAction("Import",()=>Import(false));ButtonAction("ImportSWMM",()=>Import(true));var collection=Find<DockPanel>("Collection");collection.AllowDrop=true;collection.Drop+=(a,e)=>{var paths=e.Data.GetData(DataFormats.FileDrop) as string[];if(paths!=null&&paths.Length>0){e.Handled=true;Import(false,paths);}};
 {Find<Button>("ReapplyDLL").Visibility=Visibility.Visible;ButtonAction("ReapplyDLL",()=>{Idle();if(Pending()||current.Length==0||PlanChanged())throw new Exception("请先应用选中的模组。");if(Confirm("重新校验并适配当前模组的 DLL？未验证的候选不会用于游戏。"))Switch(null,null);});}

 ButtonAction("Apply",()=>{Idle();Switch(null,null);});
 win.Closing+=(a,b)=>{if(onlineHandoff)return;if(!CanCloseStudio()){b.Cancel=true;return;}if(busy||((Dirty()||apply.IsEnabled)&&!Notice(win,"放弃未保存的更改？","退出",true)))b.Cancel=true;};
 ButtonAction("RetryMap",OpenProgressMap);
 win.Closed+=(a,b)=>DisposeMap();
 var opt=Find<CheckBox>("LiveNav");var off=P.Combine(home,"live-nav.off");opt.IsChecked=!File.Exists(off);
 opt.Click+=(a,b)=>Guard(()=>{if(opt.IsChecked==true)File.Delete(off);else File.WriteAllText(off,"off");});
 Load();Settings();Page(0);
 if(test){
 if(File.Exists(P.Combine(args[1],"edtest/edited.sav")))SlotTest(args[1]);if(index<0||initial.Count<8)throw new Exception("version/settings");
 foreach(int i in Enumerable.Range(0,titles.Length).Concat(new[]{19,20})){Page(i);var el=(FrameworkElement)win.Content;el.Measure(new Size(1000,640));el.Arrange(new Rect(0,0,1000,640));el.UpdateLayout();
 var bmp=new RenderTargetBitmap(1000,640,96,96,PixelFormats.Pbgra32);bmp.Render(el);var enc=new PngBitmapEncoder();enc.Frames.Add(BitmapFrame.Create(bmp));using(var fs=File.Create(P.Combine(args[1],build.Substring(0,3)+i+".png")))enc.Save(fs);}
 ini=P.Combine(args[1],build.Substring(0,3)+".ini");File.Copy(P.Combine(root,"savagewind.ini"),ini,true);var box=initial.Keys.First();box.SelectedIndex=box.SelectedIndex==0?1:0;Save();
 string copy=ini;ini=P.Combine(args[1],build.Substring(0,3)+".controls.ini");File.Copy(copy,ini,true);Settings();
 Func<int,string,FrameworkElement> control=(page,name)=>panes[page].Children.OfType<Border>().Select(b=>((DockPanel)b.Child).Children[0]).OfType<FrameworkElement>().First(el=>System.Windows.Automation.AutomationProperties.GetName(el)==name);
 Page(7);((Button)control(7,"手柄震动")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
 Page(8);var vol=(Slider)((StackPanel)control(8,"主音量")).Children[0];vol.Value=vol.Value>.5?.37:.85;
 Page(9);var lang=(ComboBox)control(9,"字幕与界面");lang.SelectedIndex=lang.SelectedIndex==1?0:1;
 Page(7);if(modern&&Regex.IsMatch(Config(),Pattern("rt"))){Page(1);((Button)control(1,"光线追踪总开关")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));Page(6);var popup=(ComboBox)control(6,"成就弹窗样式");popup.SelectedIndex=popup.SelectedIndex==1?0:1;if(staged.Count!=5)throw new Exception("RT / achievements");}else if(staged.Count!=3)throw new Exception("cross-page staging");
 Save();if(Dirty())throw new Exception("save");

return 0;}
 if(args.Length==2&&args[0]=="--native-test"){win.ShowInTaskbar=false;win.ShowActivated=false;win.Loaded+=(a,b)=>NativePane(args[1]);new Application().Run(win);return File.Exists(P.Combine(args[1],"native-ok.txt"))?0:1;}
 if(args.Length==2&&args[0]=="--inline-test"){
 trialPath=P.Combine(args[1],"input.sav");win.Opacity=0;win.ShowActivated=false;win.ShowInTaskbar=false;
 win.Loaded+=(a,b)=>EditSlot(trialPath);new Application().Run(win);return trialResult;}
 if(args.Length==2&&args[0]=="--update-result")win.Loaded+=(a,b)=>{Page(4);log.Text="更新未完成。\n"+File.ReadAllText(args[1]);};
 if(AnimateUI()&&!File.Exists(Pref("splash.off")))Find<Grid>("Opening").Visibility=Visibility.Visible;win.ContentRendered+=(sender,ev)=>{if(openedEdition)return;openedEdition=true;OpenEdition();StartupCheck();};new Application().Run(win);return 0;
 }catch(Exception e){if(args.Length>1)File.WriteAllText(P.Combine(args[1],"error.log"),e.ToString());else MessageBox.Show(e.Message,"Savage Wind");return 1;}}
}


