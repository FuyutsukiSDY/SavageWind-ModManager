using System;
using System.Diagnostics;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Threading.Tasks;
using P=System.IO.Path;
using D=System.Collections.Generic.Dictionary<string,object>;

partial class Manager {
 static JavaScriptSerializer json2=new JavaScriptSerializer{MaxJsonLength=int.MaxValue};
 static D picks=new D(), appliedPicks=new D();
 static string ProfilesFile {get{return P.Combine(home,"mod-profiles.json");}}
 static D Profiles(){return File.Exists(ProfilesFile)?json2.Deserialize<D>(File.ReadAllText(ProfilesFile)):new D();}
 static IEnumerable<object> Items(object o){return ((System.Collections.IEnumerable)o).Cast<object>();}
 static D FilterPicks(){return picks.Where(x=>Selected().Contains(x.Key)).ToDictionary(x=>x.Key,x=>x.Value);}
 static D Plan(){return new D{{"names",Selected()},{"options",FilterPicks()}};}
 static bool PlanChanged(){
   var use=FilterPicks();
   return !current.SequenceEqual(Selected())||use.Count!=appliedPicks.Count||use.Any(x=>!appliedPicks.ContainsKey(x.Key)||json2.Serialize(x.Value)!=json2.Serialize(appliedPicks[x.Key]));
 }
 static void StartProfiles(){
   var menu=Find<ComboBox>("Plans");
   menu.ItemsSource=Profiles().Keys.OrderBy(x=>x).ToArray();
   ButtonAction("SavePlan",()=>{Idle();var n=menu.Text.Trim();if(n==""||n.Length>64)throw new Exception("请输入 1 至 64 字的方案名称。");
    var data=Profiles();if(data.ContainsKey(n)&&!Confirm("覆盖方案「"+n+"」？"))return;
    data[n]=Plan();var tmp=ProfilesFile+".tmp";File.WriteAllText(tmp,json2.Serialize(data));
    if(File.Exists(ProfilesFile))File.Replace(tmp,ProfilesFile,null);else File.Move(tmp,ProfilesFile);
    menu.ItemsSource=data.Keys.OrderBy(x=>x).ToArray();menu.Text=n;status.Text="已保存模组方案「"+n+"」";});
   ButtonAction("LoadPlan",()=>{Idle();var n=menu.Text.Trim();var data=Profiles();if(!data.ContainsKey(n))throw new Exception("请先选择已保存的方案。");
    var s=(D)data[n];var seq=Items(s["names"]).Cast<string>().ToArray();
    var missing=seq.Except(list.Children.OfType<DockPanel>().Select(x=>(string)x.Tag)).ToArray();
    if(missing.Length>0)throw new Exception("模组库中缺少以下模组，已保留当前选择。\n"+string.Join("\n",missing));
    if(PlanChanged()&&!Confirm("用方案替换尚未应用的选择？"))return;
    FillList(seq,(D)s["options"]);});
   ButtonAction("AuditDetails",()=>Review("audit",null,auditReport));
   ButtonAction("Audit",()=>Workshop("audit",null));
   ButtonAction("ExportPack",()=>{Idle();var dlg=new Microsoft.Win32.SaveFileDialog{Filter="UKMM 附加包|*.zip",FileName="我的附加包.zip",Title="导出相对于当前所选底包的差异，不含底包、DLL、作弊及高难度"};
    if(dlg.ShowDialog(win)!=true)return;
    if(File.Exists(dlg.FileName))throw new Exception("请使用新文件名，避免覆盖原包。");
    if(Confirm("仅导出勾选的附加包资源差异，使用时需要相同底包。请勿与原附加包重复启用。继续？"))Workshop("export",dlg.FileName);});
 }
 static string[] viewOrder=new string[0];
 static void FillList(string[] names,D opts){
   loading=true;
   try{
    viewOrder=names;picks=new D(opts);list.Children.Clear();
    AddGroup("普通模组",Directory.GetDirectories(mods).Where(v=>Directory.Exists(P.Combine(v,"extracted"))));
    AddGroup("BNP 模组",Directory.GetFiles(mods,"*.bnp"));
    AddGroup("SWMM+WIIU",Directory.GetDirectories(mods,"*.swmm").Where(v=>File.Exists(P.Combine(v,"swmm-package.json"))));
   }finally{loading=false;} Update();
 }
 static int RankFile(string f,string group){var i=Array.IndexOf(viewOrder,P.GetFileName(f));return i<0?int.MaxValue:(group=="普通模组"?i:-i);}
 static void Load(){
    var s=json2.Deserialize<D>(File.ReadAllText(P.Combine(home,"state.json")));
    current=Items(s["names"]).Cast<string>().ToArray();
    appliedPicks=s.ContainsKey("options")?(D)s["options"]:new D();
    FillList(current,appliedPicks);
 }
 static Button ToolBtn(string label){return new Button{Content=label,Margin=new Thickness(3,2,0,6),Padding=new Thickness(8,4,8,4)};}
 static void Extras(DockPanel row,string n,string group){
    row.Tag=n;row.Uid=group;
    if(group=="普通模组")return;
    var options=ToolBtn(picks.ContainsKey(n)?"自选 ✓":"组件");
    options.ToolTip="查看组件、来源和 Wii U 转换报告";DockPanel.SetDock(options,Dock.Right);row.Children.Add(options);
    options.Click+=(a,b)=>Workshop("info",n);
    var arrows=new StackPanel{Margin=new Thickness(4,2,1,6),VerticalAlignment=VerticalAlignment.Center};
    DockPanel.SetDock(arrows,Dock.Right);row.Children.Add(arrows);
    foreach(int offset in new[]{-1,1}){
     var btn=ToolBtn("");btn.ToolTip=offset==1?"下移，降低优先级":"上移，提高优先级";
     btn.Content=new System.Windows.Shapes.Path{Data=Geometry.Parse(offset<0?"M1,6 L6,1 11,6":"M1,1 L6,6 11,1"),Stroke=ColorOf("#AED9F4"),StrokeThickness=1.7,StrokeLineJoin=PenLineJoin.Round};
     btn.Margin=new Thickness(0,1,0,1);btn.Padding=new Thickness(9,5,9,5);arrows.Children.Add(btn);
     btn.Click+=(a,b)=>{var idx=list.Children.IndexOf(row)+offset;
       if(idx>=0&&idx<list.Children.Count)MoveRow(row,list.Children[idx] as DockPanel);};
    }
    var handle=new System.Windows.Controls.Primitives.Thumb{Template=(ControlTemplate)win.FindResource("Grip"),Width=28,Margin=new Thickness(0,2,4,6),ToolTip="拖动到同组目标行 · 越靠上越优先",Cursor=System.Windows.Input.Cursors.SizeNS};
    DockPanel dst=null;
    Action<DockPanel> mark=target=>{if(dst!=null)dst.ClearValue(Panel.BackgroundProperty);dst=target;if(dst!=null)dst.Background=ColorOf("#239BE3");};
    handle.DragStarted+=(a,b)=>row.Opacity=.58;
    handle.DragDelta+=(a,b)=>{
      var view=Find<ScrollViewer>("ModScroll");double y=System.Windows.Input.Mouse.GetPosition(view).Y;
      if(y<24||y>view.ActualHeight-24)view.ScrollToVerticalOffset(view.VerticalOffset+(y<24?-16:16));
      mark(DragTarget(row,System.Windows.Input.Mouse.GetPosition(list).Y));};
    handle.DragCompleted+=(a,b)=>{var target=dst;mark(null);row.Opacity=1;if(!b.Canceled)MoveRow(row,target);};
    DockPanel.SetDock(handle,Dock.Left);row.Children.Add(handle);
 }
 static DockPanel DragTarget(DockPanel src,double y){
    return list.Children.OfType<DockPanel>().FirstOrDefault(d=>{var top=d.TranslatePoint(new Point(),list).Y;return d!=src&&src.Uid==d.Uid&&y>=top&&y<top+d.ActualHeight;});
 }
 static void MoveRow(DockPanel src,DockPanel dst){
    if(src==null||dst==null||src==dst||src.Uid!=dst.Uid||!list.Children.Contains(src)||!list.Children.Contains(dst))return;
    int idx=list.Children.IndexOf(dst);
    var rows=list.Children.OfType<DockPanel>().Where(d=>d.Uid==src.Uid&&d.IsVisible&&AnimateUI()).ToDictionary(d=>d,d=>d.TranslatePoint(new Point(),list).Y);
    list.Children.Remove(src);list.Children.Insert(idx,src);Update();
    if(rows.Count==0)return;
    list.UpdateLayout();
    foreach(var pair in rows){
       var row=pair.Key;var move=new TranslateTransform();row.RenderTransform=move;
       var shift=pair.Value-row.TranslatePoint(new Point(),list).Y;
       if(Math.Abs(shift)>.5)Glide(move,TranslateTransform.YProperty,0,165,Math.Max(-75,Math.Min(75,shift)));
    }
 }
 // Plans on disk are in execution order. Only reverse the view within each add-on group.
 static D auditReport;
 static string auditKey;
 static void RefreshBadges(){
    if(auditReport!=null&&auditKey!=json2.Serialize(Plan()))auditReport=null;
    var details=Find<Button>("AuditDetails");
    if(details!=null)details.Visibility=auditReport==null?Visibility.Collapsed:Visibility.Visible;
    var states=auditReport==null?null:(D)auditReport["badges"];
    foreach(var row in list.Children.OfType<DockPanel>()){
      var c=row.Children.OfType<CheckBox>().First();c.ApplyTemplate();
      if(c.Template==null)continue;
      var badge=c.Template.FindName("AuditBadge",c) as TextBlock;if(badge==null)continue;
      string key=(string)c.Tag;badge.Visibility=Visibility.Collapsed;
      if(states==null||!states.ContainsKey(key)||c.IsChecked!=true)continue;
      string color,label,hint;
      switch((string)states[key]){
       case "red":color="#FF8080";label="冲突或需补丁";hint="存在覆盖、缺少依赖或组合试合并失败，请查看详情。";break;
       case "orange":color="#FFAB54";label="同参数 · 按优先级";hint="相同参数取值不同，组内最上方优先。";break;
       case "yellow":color="#FFE06B";label="已合并";hint="临时目录试合并成功，点击应用模组后写入游戏。";break;
       case "green":color="#65E4A5";label="兼容";hint="已检查的资源未发现冲突。";break;
       default:color="#BDC9D5";label="待确认";hint="信息不足，或其他冲突使试合并未能完成。";break;
      }
      badge.Text="●  "+label;badge.Foreground=ColorOf(color);badge.ToolTip=hint;badge.Visibility=Visibility.Visible;
    }
 }
 static async void Workshop(string action,string arg){
    if(busy)return;
    string input=P.Combine(home,Guid.NewGuid()+".json"),output=input+".out";
    try{
     Idle();if(Pending())throw new Exception("请先恢复未完成的切换。");
     if(action=="audit")auditReport=null;
     var data=Plan();data["action"]=action;data["name"]=arg;
     bool export=action=="export";if(export)data["export"]=arg;
     File.WriteAllText(input,json2.Serialize(data));
     busy=true;win.IsEnabled=false;status.Text=export?"正在生成 UKMM 差异包…":"正在分析组件和资源清单…";
     var info=new ProcessStartInfo(P.Combine(home,"python","python.exe"),export?Quote(P.Combine(home,"engine.py"))+" --plan "+Quote(input):Quote(P.Combine(home,"workshop.py"))+" "+Quote(input)+" "+Quote(output)){WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true};
     using(var p=Process.Start(info)){
      await Task.Run(()=>p.WaitForExit());
      if(p.ExitCode!=0){var err=export?P.Combine(home,"error.txt"):output;throw new Exception(File.Exists(err)?File.ReadAllText(err):"分析进程未完成。");}}
     win.IsEnabled=true;
     if(export)MessageBox.Show(win,"已导出附加包\n"+arg);else if(action=="audit"){
       auditReport=json2.Deserialize<D>(File.ReadAllText(output));auditKey=json2.Serialize(Plan());
     }else Review(action,arg,json2.Deserialize<D>(File.ReadAllText(output)));
    }catch(Exception ex){win.IsEnabled=true;MessageBox.Show(win,ex.Message,"操作未完成");}
    finally{busy=false;win.IsEnabled=true;File.Delete(input);File.Delete(output);Update();}
 }
 static void Review(string action,string n,D data){
    var dialog=new Window{Owner=win,Title=n??"冲突预检",Width=690,Height=540,WindowStartupLocation=WindowStartupLocation.CenterOwner,Background=ColorOf("#16191E"),Foreground=Brushes.White,FontSize=15};
    var frame=new DockPanel{Margin=new Thickness(22)};dialog.Content=frame;
    var bar=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,14,0,0)};DockPanel.SetDock(bar,Dock.Bottom);frame.Children.Add(bar);
    var stack=new StackPanel();frame.Children.Add(new ScrollViewer{Content=stack,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
    var picksNow=new List<Func<string[]>>();
    if(action=="info")foreach(D g in Items(data["groups"])){
      bool multi=(bool)g["multi"],required=(bool)g["required"];string label=(string)g["name"];
      stack.Children.Add(new TextBlock{Text=label+(multi?" · 多选":" · 单选")+(required?" · 必选":""),FontWeight=FontWeights.Bold,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,6)});
      var buttons=new List<CheckBox>();
      foreach(D o in Items(g["items"])){
       string id=(string)o["id"];var c=new CheckBox{Style=null,Foreground=Brushes.White,Content=o["name"],Tag=id,ToolTip=o["hint"],Margin=new Thickness(6),IsChecked=picks.ContainsKey(n)?Items(picks[n]).Contains(id):(bool)o["checked"]};
       if(!multi)c.Checked+=(s,e)=>{foreach(var other in buttons)if(other!=c)other.IsChecked=false;};
       buttons.Add(c);stack.Children.Add(c);
      }
      picksNow.Add(()=>{var chosen=buttons.Where(c=>c.IsChecked==true).Select(c=>(string)c.Tag).ToArray();if(required&&chosen.Length==0)throw new Exception("请选择 "+label);return chosen;});
    }
    if(n!=null&&picksNow.Count==0)stack.Children.Add(new TextBlock{Text="此模组没有可选组件。",Foreground=Brushes.LightBlue});
    if(picksNow.Count>0||n!=null&&picks.ContainsKey(n)){
     var reset=ToolBtn("恢复默认");reset.Click+=(s,e)=>{picks.Remove(n);dialog.Close();FillList(Selected(),picks);};bar.Children.Add(reset);
     var ok=ToolBtn("使用所选组件");ok.Click+=(s,e)=>{try{var ids=picksNow.SelectMany(fn=>fn()).ToArray();picks[n]=ids;dialog.Close();foreach(var row in list.Children.OfType<DockPanel>())if((string)row.Tag==n)row.Children.OfType<CheckBox>().First().IsChecked=true;
     FillList(Selected(),picks);}catch(Exception ex){MessageBox.Show(dialog,ex.Message);}};bar.Children.Add(ok);
    }
    var close=ToolBtn("关闭");bar.Children.Add(close);close.Click+=(s,e)=>dialog.Close();
    stack.Children.Add(new TextBox{Text=(string)data["info"],IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,12,0,0),Background=ColorOf("#22272D"),Foreground=Brushes.White,BorderThickness=new Thickness(0),Padding=new Thickness(12)});
    dialog.ShowDialog();
 }
 static async void Switch(object sender,RoutedEventArgs args){
  string f=P.Combine(home,Guid.NewGuid()+".json");
  busy=true;win.IsEnabled=false;status.Text="正在校验并合并模组…";
  try{File.WriteAllText(f,json2.Serialize(Plan()));
    var info=new ProcessStartInfo(P.Combine(home,"python","python.exe"),Quote(P.Combine(home,"engine.py"))+" --plan "+Quote(f)){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=home};
    using(var p=Process.Start(info)){await Task.Run(()=>p.WaitForExit());if(p.ExitCode!=0)throw new Exception(File.ReadAllText(P.Combine(home,"error.txt")));}}
  catch(Exception e){MessageBox.Show(win,e.Message,"切换未完成");}
  finally{busy=false;win.IsEnabled=true;File.Delete(f);Load();}
 }
}



