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
 static int appliedCapacity=100;
 static int Capacity(){return modern && Find<CheckBox>("Gear200").IsChecked==true?200:100;}
 static int ReadCapacity(D d){return d.ContainsKey("capacity")&&Convert.ToInt32(d["capacity"])==200?200:100;}
 static D Plan(){return new D{{"capacity",Capacity()},{"names",Selected()},{"options",FilterPicks()}};}
 static bool mergeDirty;
 static bool PlanChanged(){
   if(mergeDirty)return true;
   var use=FilterPicks();
   return Capacity()!=appliedCapacity||!current.SequenceEqual(Selected())||use.Count!=appliedPicks.Count||use.Any(x=>!appliedPicks.ContainsKey(x.Key)||json2.Serialize(x.Value)!=json2.Serialize(appliedPicks[x.Key]));
 }
 static bool cardMode=true;
 static string CoverPath(string name){
   using(var sha=System.Security.Cryptography.SHA256.Create()){
    var id=BitConverter.ToString(sha.ComputeHash(System.Text.Encoding.UTF8.GetBytes(P.Combine(mods,name).ToLowerInvariant()))).Replace("-","");
    return P.Combine(home,"covers",id+".png");
   }
 }
 static System.Windows.Media.Imaging.BitmapImage ReadCover(string path){
   if(new FileInfo(path).Length>16*1024*1024)throw new Exception("封面文件请控制在 16 MB 以内。");
   var image=new System.Windows.Media.Imaging.BitmapImage();
   using(var f=File.OpenRead(path)){
    image.BeginInit();image.CacheOption=System.Windows.Media.Imaging.BitmapCacheOption.OnLoad;image.DecodePixelWidth=280;
    image.StreamSource=f;image.EndInit();image.Freeze();
   }
   return image;
 }
 static Canvas LibraryArt(string name,string group){
   bool poem=name.Contains("终焉"),wild=name.Contains("第二荒野"),ruins=name.Contains("失落遗迹"),green=name.Contains("林可儿"),blue=name.Contains("蓝色");
   int hash=0;foreach(char c in name)hash=(hash*31+c)%8191;
   int theme=poem?0:wild&&ruins&&green?2:wild&&ruins?3:wild?1:ruins&&green?5:ruins?4:green?6:blue?7:hash%8;
   var colors=new[]{
    "21174B 925194 FFAD88 805184 49366E 211D42 FFEFD0",
    "176AA2 6CCFDB FFF1B8 4694A3 24697C 0A3846 FFFACC",
    "36205A E05F83 FFC570 B55270 77385F 311D40 FFF5CB",
    "20489D 709FE1 FFD5AC 516BA3 394F83 15274F FFF3C9",
    "713124 E5753E FFDF8B BC6436 77382B 3A1C26 FFF6BD",
    "633B86 CF7EAE FFD59C A76591 603962 311F4B FFF9D3",
    "19645A 6BB997 F5F1A6 509F78 247263 113D3D FFF9CF",
    "132B6D 1674BE 5CE9F0 2474AB 184D89 0E234F BDFBFF"
   }[theme].Split(' ');
   Func<int,Color> color=i=>(Color)ColorConverter.ConvertFromString("#"+colors[i]);
   var sky=new LinearGradientBrush(color(0),color(2),90);sky.GradientStops.Add(new GradientStop(color(1),.44));
   var a=new Canvas{Width=188,Height=112,Background=sky,Clip=new RectangleGeometry(new Rect(0,0,188,112),15,15),LayoutTransform=new ScaleTransform(.5,.5)};
   Action<string,int,double> shape=(data,c,opacity)=>a.Children.Add(new System.Windows.Shapes.Path{Data=Geometry.Parse(data),Fill=new SolidColorBrush(color(c)),Opacity=opacity});
   Action<double,double,double,int,double> orb=(x,y,r,c,alpha)=>{
    var o=new System.Windows.Shapes.Ellipse{Width=r*2,Height=r*2,Fill=new SolidColorBrush(color(c)),Opacity=alpha};
    Canvas.SetLeft(o,x-r);Canvas.SetTop(o,y-r);a.Children.Add(o);
   };
   int sun=poem?122:wild&&ruins?62:ruins?116:green?99:132;
   orb(sun,39,33,6,.08);orb(sun,39,25,6,.14);orb(sun,39,18,6,.97);
   if(poem||theme==7){
    shape("M14,37 L73,9 27,33 Z M60,33 L94,16 67,32 Z",6,.65);
    for(int i=0;i<28;i++)orb((37*i+hash)%182+3,(i*i*7+hash)%42+3,i%5==0?1.4:.75,6,.85);
    shape("M42,15 L43,20 48,21 43,22 42,27 41,22 36,21 41,20 Z M153,8 L154,12 158,13 154,14 153,19 152,14 148,13 152,12 Z",6,1);
   }else{
    shape("M0,32 Q12,30 14,27 Q24,21 34,28 L54,32 Z M124,19 Q134,17 140,15 Q151,10 160,16 L185,19 Z M74,38 L98,34 123,38 Z",6,.42);
    shape("M67,20 Q73,19 76,23 Q80,17 87,17 Q80,20 76,26 Z M87,28 Q91,26 94,30 Q97,26 102,27 Q97,28 94,32 Z",5,.82);
   }
   shape("M0,70 L18,48 30,53 49,29 74,58 81,52 97,65 112,51 122,59 151,34 188,68 V112 H0 Z",3,.88);
   shape("M31,52 L49,29 64,47 51,40 52,45 46,39 40,47 39,43 Z M135,48 L151,34 164,46 151,40 148,45 146,42 Z",6,.78);
   shape("M0,52 L29,62 50,55 86,74 125,68 150,57 172,60 188,47 V112 H0 Z",4,.85);
   shape("M22,78 Q77,68 164,75 L164,112 H36 Z",2,.91);
   shape("M65,77 L142,76 86,79 128,81 71,83 111,86 87,89 120,91 56,92 Z",6,.76);
   if(ruins||poem){
    shape("M8,79 L19,56 25,56 25,26 22,26 22,19 36,17 38,23 34,26 34,56 42,58 42,40 51,39 51,64 63,66 71,79 Z",5,1);
    shape("M25,26 H29 V53 L25,56 Z M42,41 H45 V56 H42 Z",2,.45);
    if(poem)shape("M80,73 V62 H85 V46 L88,41 91,46 V51 H94 V33 L98,22 102,33 V53 H106 V43 L109,39 112,43 V63 H118 V73 Z",5,.95);
    else shape("M118,80 L128,72 V45 Q128,24 148,24 L148,34 Q138,35 138,47 V74 L159,70 V45 Q159,36 152,34 L152,24 Q170,26 170,46 V72 L188,65 V89 Z",5,.98);
   }
   if(wild)shape("M72,29 L82,27 87,21 95,23 107,22 112,27 119,28 112,32 105,33 100,44 96,35 90,39 85,32 Z M122,15 L132,12 144,15 136,19 133,24 130,18 Z",4,.96);
   shape("F1 M0,63 Q27,63 49,78 L69,82 76,87 96,92 106,101 119,112 H0 Z M188,63 L169,71 164,79 147,82 125,96 102,112 H188 Z",5,1);
   Action<int,int,double> pine=(x,y,z)=>{
    var t=new System.Windows.Shapes.Path{Data=Geometry.Parse("M0,0 L-8,19 -4,17 -12,31 -6,28 -15,41 -2,38 -2,46 2,46 2,38 15,41 6,28 12,31 4,17 8,19 Z"),Fill=new SolidColorBrush(color(5)),RenderTransform=new ScaleTransform(z,z)};
    Canvas.SetLeft(t,x);Canvas.SetTop(t,y);a.Children.Add(t);
   };
   if(!ruins){pine(9,12,1.52);pine(27,30,1.13);pine(48,57,.64);}
   pine(181,29,1.24);pine(166,52,.77);pine(153,65,.48);
   if(green&&!poem){
    shape("M137,105 Q134,80 145,58 Q141,80 141,105 Z M139,92 Q118,90 116,74 Q134,74 139,92 Z M139,97 Q149,78 164,82 Q160,95 139,97 Z",1,1);
    for(int i=0;i<5;i++)orb(145+10*Math.Sin(i*1.257),57-10*Math.Cos(i*1.257),7,6,1);
    orb(145,57,6,2,1);orb(145,57,3,4,1);
   }
   for(int j=0;j<16;j++)orb((hash+j*29)%182+3,88+(j*j*19)%22,j%3==1?1.6:.95,6,.63);
   return a;
 }


 // The seven bundled packs have cover artwork. All add-ons use compact rows.
 static readonly HashSet<string> CoverPacks=new HashSet<string>(StringComparer.OrdinalIgnoreCase){
    "失落遗迹 3.1.0（SW 1.9 简体中文）",
    "失落遗迹3.1＋完整林可儿",
    "林可儿终极版（1.9 DLC修复）",
    "第二荒野（独立测试版）",
    "第二荒野＋失落遗迹3.1",
    "第二荒野＋林可儿＋失落遗迹3.1（三合一试穿版）",
    "终焉之诗 1.8.9Xe（林可儿雨伞＋原版下蹲）"
 };
 static void Decorate(DockPanel row,string n,string group){
   if(group!="普通模组"||!CoverPacks.Contains(n))return;
   var cover=new Border{Width=94,Height=56,Margin=new Thickness(0,0,7,8),CornerRadius=new CornerRadius(7),Cursor=System.Windows.Input.Cursors.Hand,ToolTip="点击设置封面  ·  右键恢复默认",Uid="cover"};
   var file=CoverPath(n);
   Action render=()=>{
    cover.Child=null;
    var paths=new List<string>{file};
    if(Directory.Exists(P.Combine(mods,n))){
     foreach(var k in new[]{"cover","thumbnail","preview","icon"})foreach(var ext in new[]{".png",".jpg",".jpeg"})paths.Add(P.Combine(mods,n,k+ext));
    }else foreach(var ext in new[]{".png",".jpg",".jpeg"})paths.Add(P.Combine(mods,n+ext));
    foreach(var path in paths)if(File.Exists(path)){
     try{cover.Background=new ImageBrush(ReadCover(path)){Stretch=Stretch.UniformToFill};return;}catch{}
    }
    cover.Background=Brushes.Transparent;cover.Child=LibraryArt(n,group);
   };
   cover.MouseLeftButtonUp+=(s,e)=>Guard(()=>{
    var picker=new Microsoft.Win32.OpenFileDialog{Filter="封面图片|*.png;*.jpg;*.jpeg",Title="设置本地封面  ·  "+n};
    if(picker.ShowDialog(win)!=true)return;
    var img=ReadCover(picker.FileName);
    Directory.CreateDirectory(P.GetDirectoryName(file));
    var encoder=new System.Windows.Media.Imaging.PngBitmapEncoder();
    encoder.Frames.Add(System.Windows.Media.Imaging.BitmapFrame.Create(img));
    using(var f=File.Create(file))encoder.Save(f);
    render();
   });
   cover.MouseRightButtonUp+=(s,e)=>Guard(()=>{if(File.Exists(file)&&Confirm("清除自选封面并恢复默认显示？")){File.Delete(file);render();}});
   render();cover.Visibility=cardMode?Visibility.Visible:Visibility.Collapsed;
   DockPanel.SetDock(cover,Dock.Left);row.Children.Insert(0,cover);
 }
 static void Forecast(string[] incoming){
   if(incoming.Length==0)return;
   var additions=incoming.Where(x=>!Selected().Contains(x)).ToArray();
   if(additions.Length>0)Workshop("forecast",json2.Serialize(additions));
 }


 static void StartProfiles(){
   var compact=P.Combine(home,"compact-view.flag");
   cardMode=!File.Exists(compact);
   var view=Find<Button>("ModView");view.Content=cardMode?"列表":"卡片";
   ButtonAction("ModView",()=>{
    if(cardMode)File.WriteAllText(compact,"1");else File.Delete(compact);
    cardMode=!cardMode;view.Content=cardMode?"列表":"卡片";
    foreach(var row in list.Children.OfType<DockPanel>())foreach(var cover in row.Children.OfType<Border>().Where(x=>x.Uid=="cover"))cover.Visibility=cardMode?Visibility.Visible:Visibility.Collapsed;
   });
   ButtonAction("CrashReport",()=>Workshop("diagnose",null));
   ButtonAction("Rebuild",()=>{Idle();if(Confirm("按当前勾选和顺序重新生成合并结果并应用？将跳过合并缓存，校验全部受管文件并保留回滚保护。"))Switch(Find<Button>("Rebuild"),null);});

   var gear=Find<CheckBox>("Gear200");
   if(StackSupported()||(modern&&File.Exists(P.Combine(home,"pouch-local","profiles.json")))){
    gear.Visibility=Visibility.Visible;
    gear.Click+=(s,e)=>Update();
   }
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
    Find<CheckBox>("Gear200").IsChecked=ReadCapacity(s)==200;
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
    AddGroup("普通模组",Directory.GetDirectories(mods).Where(v=>Directory.Exists(P.Combine(v,"extracted"))&&!File.Exists(P.Combine(v,"swmm-package.json"))));
    AddGroup("附加模组  ·  BNP / SWMM / UKMM / Wii U",Directory.GetFiles(mods,"*.bnp").Concat(Directory.GetDirectories(mods,"*.swmm").Where(v=>File.Exists(P.Combine(v,"swmm-package.json")))));
   }finally{loading=false;} Update();
 }
 static int RankFile(string f,string group){var i=Array.IndexOf(viewOrder,P.GetFileName(f));return i<0?int.MaxValue:(group=="普通模组"?i:-i);}
 static void Load(){
    auditReport=null;
    var s=json2.Deserialize<D>(File.ReadAllText(P.Combine(home,"state.json")));
    current=Items(s["names"]).Cast<string>().ToArray();
    appliedPicks=s.ContainsKey("options")?(D)s["options"]:new D();
    if(StackSupported()&&s.ContainsKey("capacity")&&Convert.ToInt32(s["capacity"])>0&&(!s.ContainsKey("stack9999")||(Convert.ToBoolean(s["stack9999"])&&!s.ContainsKey("arrowPages"))))mergeDirty=true;
    appliedCapacity=ReadCapacity(s);Find<CheckBox>("Gear200").IsChecked=appliedCapacity==200;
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
    var handle=new System.Windows.Controls.Primitives.Thumb{Template=(ControlTemplate)win.FindResource("Grip"),Width=28,Margin=new Thickness(0,2,4,6),ToolTip="拖动排序 · 有底包时 SWMM 类优先于 BNP",Cursor=System.Windows.Input.Cursors.SizeNS};
    DockPanel dst=null;
    Action<DockPanel> mark=target=>{if(dst==target)return;
     if(dst!=null){dst.ClearValue(Panel.BackgroundProperty);Fade(dst,1,125);}
     dst=target;if(dst!=null){dst.Background=ColorOf("#317B78");Fade(dst,.58,110);}};
    double anchor=0;TranslateTransform drag=null;
    handle.DragStarted+=(a,b)=>{
      anchor=System.Windows.Input.Mouse.GetPosition(list).Y;
      drag=new TranslateTransform();row.RenderTransform=drag;
      Panel.SetZIndex(row,20);Fade(row,.83,115);};

    handle.DragDelta+=(a,b)=>{
      var view=Find<ScrollViewer>("ModScroll");double y=System.Windows.Input.Mouse.GetPosition(view).Y;
      if(y<24||y>view.ActualHeight-24)view.ScrollToVerticalOffset(view.VerticalOffset+(y<24?-16:16));
      double pointer=System.Windows.Input.Mouse.GetPosition(list).Y;
      if(drag!=null)drag.Y=Math.Max(-list.ActualHeight,Math.Min(list.ActualHeight,pointer-anchor));
      mark(DragTarget(row,pointer));};
    handle.DragCompleted+=(a,b)=>{var target=dst;mark(null);Fade(row,1,140);Panel.SetZIndex(row,0);
      if(!b.Canceled&&target!=null)MoveRow(row,target);
      if(drag!=null&&row.RenderTransform==drag)Glide(drag,TranslateTransform.YProperty,0,215);drag=null;};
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
       if(Math.Abs(shift)>.5)Glide(move,TranslateTransform.YProperty,0,220,Math.Max(-150,Math.Min(150,shift)));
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
       case "orange":color="#FFAB54";label="参数值不同";hint="相同参数取值不同。有底包时优先底包、SWMM，再到 BNP；否则上方优先。";break;
       case "yellow":color="#FFE06B";label="试合并通过";hint="临时目录试合并成功，点击应用模组后写入游戏。";break;
       case "green":color="#65E4A5";label="未发现冲突";hint="已检查的资源未发现冲突。";break;
       default:color="#BDC9D5";label="待确认";hint="信息不足，或其他冲突使试合并未能完成。";break;
      }
      badge.Text="●  "+label;badge.Foreground=ColorOf(color);badge.ToolTip=hint;badge.Visibility=Visibility.Visible;
    }
 }
 static async void Workshop(string action,string arg){
    if(busy)return;
    string input=P.Combine(home,Guid.NewGuid()+".json"),output=input+".out";
    try{
     if(action!="diagnose")Idle();if(action!="diagnose"&&Pending())throw new Exception("请先恢复未完成的切换。");
     if(action=="audit")auditReport=null;
     var data=Plan();data["action"]=action;data["name"]=arg;
     if(action=="forecast")data["incoming"]=json2.Deserialize<string[]>(arg);
     bool export=action=="export";if(export)data["export"]=arg;
     File.WriteAllText(input,json2.Serialize(data));
     busy=true;win.IsEnabled=false;status.Text=action=="forecast"?"正在预测新 BNP 与当前方案的兼容性…":action=="diagnose"?"正在分析日志…":export?"正在生成 UKMM 差异包…":"正在分析组件和资源清单…";
     var info=new ProcessStartInfo(P.Combine(home,"python","python.exe"),export?Quote(P.Combine(home,"engine.py"))+" --plan "+Quote(input):Quote(P.Combine(home,"workshop.py"))+" "+Quote(input)+" "+Quote(output)){WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true};
     using(var p=Process.Start(info)){
      await Task.Run(()=>p.WaitForExit());
      if(p.ExitCode!=0){var err=export?P.Combine(home,"error.txt"):output;throw new Exception(File.Exists(err)?File.ReadAllText(err):"分析进程未完成。");}}
     win.IsEnabled=true;
     if(export)Notice(win,"已导出附加包\n"+arg);else if(action=="audit"){
       auditReport=json2.Deserialize<D>(File.ReadAllText(output));auditKey=json2.Serialize(Plan());
       if(Items(auditReport["choices"]).Cast<D>().Any(q=>Convert.ToInt32(q["selected"])<0)){
        var result=auditReport;Action show=()=>Review("audit",null,result);var queued=win.Dispatcher.BeginInvoke(show,System.Windows.Threading.DispatcherPriority.Background);
       }
     }else if(action=="forecast"||action=="diagnose"){
       var result=json2.Deserialize<D>(File.ReadAllText(output));
       if(action=="forecast")result.Remove("choices");
       Review("audit",action=="forecast"?"BNP 底包适配预测 · 已导入模组库":"崩溃诊断中心",result);
     }else Review(action,arg,json2.Deserialize<D>(File.ReadAllText(output)));
    }catch(Exception ex){win.IsEnabled=true;Notice(win,ex.Message,"操作未完成");}
    finally{busy=false;win.IsEnabled=true;File.Delete(input);File.Delete(output);Update();}
 }
 static Window Sheet(Window owner,string title,string section,double width,double height,out DockPanel body){
    var dialog=new Window{Owner=owner,Title=title,Width=width,Height=height,MinWidth=Math.Min(width,640),MinHeight=Math.Min(height,360),
      WindowStartupLocation=WindowStartupLocation.CenterOwner,WindowStyle=WindowStyle.None,ShowInTaskbar=false,Icon=win.Icon,
      Background=ColorOf("#111D25"),Foreground=ColorOf("#E1EDF2"),FontFamily=win.FontFamily,FontSize=14,UseLayoutRounding=true};
    foreach(Type t in new[]{typeof(Button),typeof(System.Windows.Controls.Primitives.ScrollBar),typeof(ComboBox),typeof(ComboBoxItem),typeof(CheckBox)}){
      var style=win.TryFindResource(t) as Style;if(style!=null)dialog.Resources[t]=style;
    }
    System.Windows.Shell.WindowChrome.SetWindowChrome(dialog,new System.Windows.Shell.WindowChrome{CaptionHeight=54,ResizeBorderThickness=new Thickness(6),GlassFrameThickness=new Thickness(0),UseAeroCaptionButtons=false});
    var layout=new DockPanel();dialog.Content=new Border{Background=dialog.Background,BorderBrush=ColorOf("#314550"),BorderThickness=new Thickness(1),Child=layout};
    var header=new DockPanel{Background=ColorOf("#0B161D"),Height=56};
    DockPanel.SetDock(header,Dock.Top);layout.Children.Add(header);
    var dismiss=new Button{Content="×",ToolTip="关闭",Width=36,Height=32,Padding=new Thickness(0),Margin=new Thickness(8,0,14,0),Background=Brushes.Transparent,FontSize=21};
    System.Windows.Shell.WindowChrome.SetIsHitTestVisibleInChrome(dismiss,true);
    DockPanel.SetDock(dismiss,Dock.Right);header.Children.Add(dismiss);
    dismiss.Click+=(sender,e)=>dialog.Close();
    var tag=new Border{CornerRadius=new CornerRadius(6),Background=ColorOf("#12373C"),Padding=new Thickness(9,4,9,4),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(20,0,12,0),
      Child=new TextBlock{Text=section,FontSize=12,Foreground=ColorOf("#73DAD0")}};
    header.Children.Add(tag);
    header.Children.Add(new TextBlock{Text=title,ToolTip=title,FontWeight=FontWeights.SemiBold,FontSize=17,TextTrimming=TextTrimming.CharacterEllipsis,VerticalAlignment=VerticalAlignment.Center});
    body=new DockPanel{Margin=new Thickness(20,16,20,16)};layout.Children.Add(body);
    dialog.PreviewKeyDown+=(sender,e)=>{if(e.Key==System.Windows.Input.Key.Escape&&!e.Handled&&!(System.Windows.Input.Keyboard.FocusedElement is ComboBox && ((ComboBox)System.Windows.Input.Keyboard.FocusedElement).IsDropDownOpen)){e.Handled=true;dialog.Close();}};
    return dialog;
 }
 static bool Notice(Window owner,string message,string title="提示",bool confirm=false){
    if(owner==null||!owner.IsVisible||!owner.Dispatcher.CheckAccess())
      return MessageBox.Show(message,title,confirm?MessageBoxButton.YesNo:MessageBoxButton.OK,MessageBoxImage.None,confirm?MessageBoxResult.No:MessageBoxResult.OK)==MessageBoxResult.Yes;
    DockPanel frame;var d=Sheet(owner,title,confirm?"确认操作":"管理器",540,300,out frame);
    var bar=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,14,0,0)};
    DockPanel.SetDock(bar,Dock.Bottom);frame.Children.Add(bar);
    var ok=ToolBtn(confirm?"确认":"知道了");ok.Background=ColorOf("#11787D");ok.MinWidth=86;ok.Padding=new Thickness(14,8,14,8);
    bool accepted=false;ok.Click+=(s,e)=>{accepted=true;d.Close();};
    if(confirm){var cancel=ToolBtn("取消");cancel.MinWidth=82;cancel.Padding=ok.Padding;cancel.Click+=(s,e)=>d.Close();bar.Children.Add(cancel);d.Loaded+=(s,e)=>cancel.Focus();}
    else ok.IsDefault=true;
    ok.Margin=new Thickness(10,2,0,6);bar.Children.Add(ok);
    frame.Children.Add(new TextBox{Text=message,IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,
       Background=Brushes.Transparent,Foreground=ColorOf("#D8E7EE"),BorderThickness=new Thickness(0),Padding=new Thickness(2,6,2,6),FontSize=15});
    d.ShowDialog();return accepted;
 }



 static void Review(string action,string n,D data){
    DockPanel frame;
    var dialog=Sheet(win,n??"冲突预检",action=="info"?"组件选择":n=="崩溃诊断中心"?"只读分析":"模组管理",720,560,out frame);
    var bar=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,14,0,0)};DockPanel.SetDock(bar,Dock.Bottom);frame.Children.Add(bar);
    var stack=new StackPanel();frame.Children.Add(new ScrollViewer{Content=stack,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
    var picksNow=new List<Func<string[]>>();
    if(action=="info")foreach(D g in Items(data["groups"])){
      bool multi=(bool)g["multi"],required=(bool)g["required"];string label=(string)g["name"];
      stack.Children.Add(new TextBlock{Text=label+(multi?" · 多选":" · 单选")+(required?" · 必选":""),FontWeight=FontWeights.Bold,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,6)});
      var buttons=new List<CheckBox>();
      foreach(D o in Items(g["items"])){
       string id=(string)o["id"];var c=new CheckBox{Padding=new Thickness(12,9,12,9),Foreground=Brushes.White,Content=o["name"],Tag=id,ToolTip=o["hint"],Margin=new Thickness(6),IsChecked=picks.ContainsKey(n)?Items(picks[n]).Contains(id):(bool)o["checked"]};
       if(!multi)c.Checked+=(s,e)=>{foreach(var other in buttons)if(other!=c)other.IsChecked=false;};
       buttons.Add(c);stack.Children.Add(c);
      }
      picksNow.Add(()=>{var chosen=buttons.Where(c=>c.IsChecked==true).Select(c=>(string)c.Tag).ToArray();if(required&&chosen.Length==0)throw new Exception("请选择 "+label);return chosen;});
    }
    if(action=="info"&&n!=null&&picksNow.Count==0)stack.Children.Add(new TextBlock{Text="此模组没有可选组件。",Foreground=Brushes.LightBlue});
    if(picksNow.Count>0||n!=null&&picks.ContainsKey(n)){
     var reset=ToolBtn("恢复默认");reset.Click+=(s,e)=>{picks.Remove(n);dialog.Close();FillList(Selected(),picks);};bar.Children.Add(reset);
     var ok=ToolBtn("使用所选组件");ok.Click+=(s,e)=>{try{var ids=picksNow.SelectMany(fn=>fn()).ToArray();picks[n]=ids;dialog.Close();foreach(var row in list.Children.OfType<DockPanel>())if((string)row.Tag==n)row.Children.OfType<CheckBox>().First().IsChecked=true;
     FillList(Selected(),picks);}catch(Exception ex){Notice(dialog,ex.Message);}};bar.Children.Add(ok);
    }
    var close=ToolBtn("关闭");close.Background=ColorOf("#137B7F");bar.Children.Add(close);close.Click+=(s,e)=>dialog.Close();
    var report=new TextBox{Text=(string)data["info"],IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,12,0,0),Background=ColorOf("#22272D"),Foreground=Brushes.White,BorderThickness=new Thickness(0),Padding=new Thickness(12)};
    if(action=="audit"){
     dialog.Width=840;dialog.Height=620;
     var text=report.Text;
     var filter=new TextBox{Background=ColorOf("#242E39"),Foreground=Brushes.White,CaretBrush=Brushes.White,Padding=new Thickness(9),ToolTip="按模组、路径、字段或错误信息搜索"};
     var search=new DockPanel{LastChildFill=true};
     search.Children.Add(new TextBlock{Text="筛选报告    ",Foreground=ColorOf("#9DB7C5"),VerticalAlignment=VerticalAlignment.Center});
     var resetSearch=ToolBtn("清空");resetSearch.Margin=new Thickness(10,0,0,0);resetSearch.IsEnabled=false;
     DockPanel.SetDock(resetSearch,Dock.Right);search.Children.Add(resetSearch);
     filter.Background=Brushes.Transparent;filter.BorderThickness=new Thickness(0);filter.Padding=new Thickness(2,7,2,7);
     var field=new Border{Child=filter,CornerRadius=new CornerRadius(7),BorderThickness=new Thickness(1),Background=ColorOf("#0D1921"),BorderBrush=ColorOf("#344D5B"),Padding=new Thickness(8,0,8,0)};
     filter.GotKeyboardFocus+=(s,e)=>field.BorderBrush=ColorOf("#4FC1BA");
     filter.LostKeyboardFocus+=(s,e)=>field.BorderBrush=ColorOf("#344D5B");
     resetSearch.Click+=(s,e)=>{filter.Clear();filter.Focus();};
     filter.TextChanged+=(s,e)=>resetSearch.IsEnabled=filter.Text.Length>0;
     search.Children.Add(field);
     var scroll=(ScrollViewer)frame.Children[1];
     frame.Children.Remove(scroll);DockPanel.SetDock(search,Dock.Top);frame.Children.Add(search);frame.Children.Add(scroll);
     if(data.ContainsKey("choices")&&Items(data["choices"]).Any()){
      var editors=new List<Action<D>>();
      var picksByName=new Dictionary<string,List<Action>>();
      var batch=new DockPanel();stack.Children.Add(batch);
      var prefer=ToolBtn("批量保留");
      DockPanel.SetDock(prefer,Dock.Right);batch.Children.Add(prefer);
      var preferNames=new ComboBox{Padding=new Thickness(6),ToolTip="仅设置当前筛选范围内、包含该来源的字段"};batch.Children.Add(preferNames);
      stack.Children.Add(new TextBlock{Text="同一位置有不同取值，请选择保留项。保存后重新预检，应用模组时才写入游戏。",TextWrapping=TextWrapping.Wrap,Foreground=Brushes.LightSkyBlue,Margin=new Thickness(0,14,0,7)});
      foreach(D q in Items(data["choices"])){
       string group=(string)q["group"],key=(string)q["id"];
       var labels=new[]{"暂不选择"}.Concat(Items(q["labels"]).Cast<string>()).ToArray();
       var picker=new ComboBox{ItemsSource=labels,SelectedIndex=Convert.ToInt32(q["selected"])+1,MinWidth=240,MaxWidth=700,HorizontalAlignment=HorizontalAlignment.Stretch,Padding=new Thickness(8)};
       var entry=new StackPanel();stack.Children.Add(entry);
       entry.Children.Add(new TextBlock{Text=q["path"]+"  ·  "+q["field"],TextWrapping=TextWrapping.Wrap,Foreground=Brushes.White,Margin=new Thickness(0,9,0,4)});
       entry.Children.Add(picker);
       var all=q["path"]+" "+q["field"]+" "+string.Join(" ",labels);
       filter.TextChanged+=(sender,e)=>entry.Visibility=all.IndexOf(filter.Text.Trim(),StringComparison.OrdinalIgnoreCase)>=0?Visibility.Visible:Visibility.Collapsed;
       for(int j=1;j<labels.Length;j++){
        int which=j;string source=labels[j].Split(new[]{"   ·   "},StringSplitOptions.None)[0];
        if(!picksByName.ContainsKey(source))picksByName[source]=new List<Action>();
        picksByName[source].Add(()=>{if(entry.Visibility==Visibility.Visible)picker.SelectedIndex=which;});
       }
       editors.Add(store=>{
        if(!store.ContainsKey(group))store[group]=new D();
        var vals=(D)store[group];
        if(picker.SelectedIndex<=0)vals.Remove(key);else vals[key]=picker.SelectedIndex-1;
       });
      }
      preferNames.ItemsSource=picksByName.Keys.OrderBy(x=>x).ToArray();preferNames.SelectedIndex=0;
      prefer.Click+=(a,b)=>{if(preferNames.SelectedItem!=null)foreach(var fn in picksByName[(string)preferNames.SelectedItem])fn();};
      var resolve=ToolBtn("保存并重新预检");
      resolve.Click+=(a,b)=>Guard(()=>{
       var path=P.Combine(home,"merge-choices.json");
       var store=File.Exists(path)?json2.Deserialize<D>(File.ReadAllText(path)):new D();
       foreach(var saveChoice in editors)saveChoice(store);
       string tmp=path+"."+Guid.NewGuid().ToString("N");
       File.WriteAllText(tmp,json2.Serialize(store));
       if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
       mergeDirty=true;auditReport=null;dialog.Close();win.Dispatcher.BeginInvoke(new Action(()=>{if(!busy)Workshop("audit",null);}));
      });
      bar.Children.Insert(0,resolve);
     }
     var groups=new List<string>();
     foreach(string line in text.Split('\n')){
      if(line.StartsWith("    ")&&groups.Count>0)groups[groups.Count-1]+="\n"+line;
      else groups.Add(line);
     }
     filter.TextChanged+=(a,b)=>{
      string key=filter.Text.Trim();
      report.Text=key==""?text:string.Join("\n",groups.Where(x=>x.IndexOf(key,StringComparison.OrdinalIgnoreCase)>=0));
      if(report.Text=="")report.Text="没有匹配项";
      scroll.ScrollToTop();
     };
     var copy=ToolBtn("复制当前结果");copy.Click+=(a,b)=>Guard(()=>Clipboard.SetText(report.Text));bar.Children.Insert(0,copy);
     var save=ToolBtn("保存报告");save.Click+=(a,b)=>Guard(()=>{
      var dlg=new Microsoft.Win32.SaveFileDialog{FileName=(n??"模组冲突预检")+".txt",Filter="文本文件|*.txt"};
      if(dlg.ShowDialog(dialog)==true)File.WriteAllText(dlg.FileName,text,System.Text.Encoding.UTF8);
     });bar.Children.Insert(1,save);
    }
    foreach(var btn in bar.Children.OfType<Button>()){btn.Margin=new Thickness(8,0,0,0);btn.Padding=new Thickness(13,8,13,8);}
    report.Margin=new Thickness(0);report.Background=Brushes.Transparent;report.Foreground=ColorOf("#D4E3EB");
    report.Padding=new Thickness(15,12,15,12);TextBlock.SetLineHeight(report,23);
    stack.Children.Add(new Border{Child=report,Background=ColorOf("#1A2B36"),CornerRadius=new CornerRadius(9),Margin=new Thickness(0,14,4,0)});
    dialog.ShowDialog();
 }
 static async void Switch(object sender,RoutedEventArgs args){
  try{if(Selected().Length==0&&Capacity()==100&&StackEnabled()&&!CheckStacks())return;}
  catch(Exception ex){Notice(win,ex.Message,"无法核对材料数量");return;}
  string f=P.Combine(home,Guid.NewGuid()+".json");
  busy=true;win.IsEnabled=false;status.Text="正在校验并合并模组…";
  try{var request=Plan();request["rebuild"]=sender==Find<Button>("Rebuild");File.WriteAllText(f,json2.Serialize(request));
    var info=new ProcessStartInfo(P.Combine(home,"python","python.exe"),Quote(P.Combine(home,"engine.py"))+" --plan "+Quote(f)){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=home};
    using(var p=Process.Start(info)){await Task.Run(()=>p.WaitForExit());if(p.ExitCode!=0)throw new Exception(File.ReadAllText(P.Combine(home,"error.txt")));}mergeDirty=false;}
  catch(Exception e){Notice(win,e.Message,"切换未完成");}
  finally{busy=false;win.IsEnabled=true;File.Delete(f);Load();}
 }
}




