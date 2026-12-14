using System.Windows.Media.Media3D;
using System.Windows.Input;
using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Web.Script.Serialization;
using D=System.Collections.Generic.Dictionary<string,object>;
using P=System.IO.Path;

partial class Manager {
 static Studio editor;
 static void OpenStudio(){if(editor==null){editor=new Studio();editor.Init();}}
 static bool CanCloseStudio(){return editor==null||editor.CloseOK();}
 sealed class Studio {
  public class Resource {
   public string File {get;set;}
   public string Label {get;set;}
  }
  Process worker;
  bool pending,running,changing,unsaved;
  int mode;
  string folder=root,file,part;
  string[] paths=new string[0],changes=new string[0];
  Grid host=Find<Grid>("StudioHost");
  DockPanel panel=Find<DockPanel>("StDetail");
  ListBox listBox=Find<ListBox>("StList");
  TextBox query=Find<TextBox>("StSearch");
  readonly JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=64*1024*1024};
  static string[] Strings(object data){return ((object[])data).Cast<string>().ToArray();}
  static void Show(string s){var el=Find<TextBlock>("StStatus");el.Text=s;el.ToolTip=s;}
  public bool CloseOK(){
   if(running){Show("请等待资源处理完成");return false;}
   return !(pending||unsaved)||Confirm("制作页仍有未导出的编辑，确定退出？");
  }
  static TextBlock Text(string value,int size=13,string color="#A4B6C7"){
   return new TextBlock{Text=value,Foreground=ColorOf(color),FontSize=size,TextWrapping=TextWrapping.Wrap,VerticalAlignment=VerticalAlignment.Center};
  }
  static Button Btn(string title,Action click,bool blue=false){
   var b=new Button{Content=title,Padding=new Thickness(13,7,13,7)};
   if(blue)b.Background=ColorOf("#087AC4");
   b.Click+=(s,e)=>Guard(click);return b;
  }
  static void Put(DockPanel parent,FrameworkElement child,Dock dock=Dock.Top,int gap=0){
   DockPanel.SetDock(child,dock);
   if(gap>0)child.Margin=dock==Dock.Right?new Thickness(gap,0,0,0):dock==Dock.Bottom?new Thickness(0,gap,0,0):new Thickness(0,0,0,gap);
   parent.Children.Add(child);
  }
  static Border Box(UIElement child,string color="#131B25",int pad=12){
   return new Border{Child=child,Padding=new Thickness(pad),CornerRadius=new CornerRadius(9),Background=ColorOf(color)};
  }
  bool Discard(){return !pending||Confirm("放弃当前尚未提交的修改？");}
  void Stop(){
   if(worker==null)return;
   try{worker.StandardInput.Close();}catch{}
   worker.Dispose();worker=null;
  }
  D Call(string op,object arg){
   if(worker==null){
    var si=new ProcessStartInfo(P.Combine(home,"ModStudio.exe")){WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true};
    si.EnvironmentVariables["PYTHONUTF8"]="1";
    worker=Process.Start(si);
   }
   byte[] bytes=System.Text.Encoding.UTF8.GetBytes(json.Serialize(new object[]{op,arg})+"\n");
   var stream=worker.StandardInput.BaseStream;
   stream.Write(bytes,0,bytes.Length);stream.Flush();
   string line=worker.StandardOutput.ReadLine();
   if(line==null)throw new IOException("编辑组件意外退出，请重新打开管理器。");
   var result=(D)json.DeserializeObject(line);
   if(result.ContainsKey("error"))throw new Exception((string)result["error"]);
   return result;
  }
  async void Run(Func<Task> job){
   if(running)return;
   running=true;host.IsEnabled=false;Show("正在读取资源…");
   try{await job();}
   catch(Exception e){Show(e.Message);if(worker==null||worker.HasExited)Show("编辑组件不可用，请检查安装文件并重启管理器。");}
   finally{running=false;host.IsEnabled=true;}
  }
  async Task<object> Send(string op,object arg){
   D result=await Task.Run(()=>Call(op,arg));
   changes=Strings(result["files"]);
   Find<Button>("StChanges").Content="改动  "+changes.Length;
   Find<Button>("StExport").IsEnabled=changes.Length>0;
   Find<Button>("StUndo").IsEnabled=(bool)result["undo"];
   if(op=="gearEdit"||op=="repair"||op=="pointEdit"||op=="enemyEdit"||op=="spawn"||op=="event"||op=="tile"||op=="commitLab"||op=="model"||op=="undo"){
    unsaved=changes.Length>0;pending=false;Filter();Show("工作区已更新，导出 ZIP 后可在模组页导入。");
   }
   return result["data"];
  }
  async Task ExportZip(){
   var dlg=new Microsoft.Win32.SaveFileDialog{Filter="模组 ZIP|*.zip",FileName="我的模组.zip"};
   if(dlg.ShowDialog(win)==true){await Send("export",dlg.FileName);unsaved=false;Show("导出完成  ·  "+dlg.FileName);}
   else Show("已取消导出，工作区保留。");
  }
  async Task Audit(bool staged){
   Show(staged?"正在检查待导出的资源…":"正在核对资源容量、角色表、事件入口和地图引用…");
   var report=(D)await Send("audit",new object[]{root,staged});
   var fixes=Strings(report["fixes"]);var warnings=Strings(report["warnings"]);
   if(staged&&fixes.Length+warnings.Length==0){await ExportZip();return;}
   file=null;OutfitMode(false);Filter();panel.Children.Clear();
   Put(panel,Text("模组检查   ·   "+report["count"]+" 个文件",18,"#EDF6FC"),Dock.Top,6);
   Put(panel,Text((staged?"仅检查待导出文件":(bool)report["full"]?"所选模组与工作区":"当前游戏核心表与工作区")+"   /   "+fixes.Length+" 项可修复   /   "+warnings.Length+" 项待核对",12,"#9BC8ED"),Dock.Top,12);
   var actions=new WrapPanel();Put(panel,actions,Dock.Bottom,10);
   if(fixes.Length>0){
    actions.Children.Add(Btn(staged?"修复并导出":"一键修复",()=>Run(async()=>{
     Show("正在复核并生成修复文件…");
     await Send("repair",new object[]{root,staged,report["token"]});
     actions.Children.Clear();
     actions.Children.Add(Btn("重新检查",()=>Run(()=>Audit(staged)),true));
     actions.Children.Add(Text("   已提交到工作区，可撤销。",13,"#72DFB5"));
     Show("已修复 "+fixes.Length+" 项，原文件未改动。");
     if(staged)await ExportZip();
    }),true));
   }
   if(staged)actions.Children.Add(Btn("按原样导出",()=>Run(ExportZip)));
   var rows=new StackPanel();
   rows.Children.Add(Box(Text("仅导出工作区改动。修复会补回原始表项并上调不足的容量。如有意删减，请保留原样。引用提示需手动核对。",12,"#BDD2E2")));
   if(fixes.Length+warnings.Length==0)rows.Children.Add(Box(Text("本次检查未发现异常。",14,"#82DFC3")));
   foreach(var p in Strings(report["targets"]))rows.Children.Add(Box(Text("将更新   "+p,12,"#85CDFF")));
   foreach(var line in fixes)rows.Children.Add(Box(Text(line,13,"#82DFC3"),"#10262B",8));
   foreach(var line in warnings)rows.Children.Add(Box(Text(line,13,"#F1C38D"),"#2B2421",8));
   Put(panel,new ScrollViewer{Content=rows,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
   Show("检查完成  ·  未写入游戏或来源模组");
  }


  public void Init(){
   win.Closed+=(a,b)=>Stop();
   for(int j=0;j<7;j++){int dest=j;ButtonAction("StTab"+j,()=>Switch(folder,dest));}
   ButtonAction("StGame",()=>Switch(root,fitting?3:mode));
   ButtonAction("StFolder",()=>{using(var dlg=new System.Windows.Forms.FolderBrowserDialog{SelectedPath=mods,ShowNewFolderButton=false,Description="选择包含 extracted 的模组目录"}){
     if(dlg.ShowDialog()==System.Windows.Forms.DialogResult.OK)Switch(dlg.SelectedPath,fitting?3:mode);
   }});
   ButtonAction("StRepair",()=>{if(!pending)Run(()=>Audit(false));else Show("请先提交当前编辑，再检查模组。");});
   ButtonAction("StExport",()=>{
    if(pending){Show("请先提交当前编辑，再导出工作区。");return;}
    Run(()=>Audit(true));
   });
   ButtonAction("StUndo",()=>{if(Discard())Run(async()=>{await Send("undo",null);
    if(mode>=5&&file!=null)Gear((D)await Send("open",file));
    else if(mode==4&&file!=null){await Enemy((D)await Send("open",file));}
    else{file=null;OutfitMode(false);Filter();Welcome();}
    Show("已撤销上一次提交。");});});
   ButtonAction("StChanges",()=>{if(!Discard())return;pending=false;file=null;OutfitMode(false);Filter();panel.Children.Clear();
    Put(panel,Text("待导出文件   "+changes.Length,18,"#E9F2FA"),Dock.Top,14);
    var v=new StackPanel();foreach(var path in changes) v.Children.Add(Box(Text(path)));
    if(changes.Length==0)v.Children.Add(Text("提交编辑后，文件会显示在这里。"));
    Put(panel,new ScrollViewer{Content=v,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
   });
   query.TextChanged+=(a,b)=>Filter();
   listBox.SelectionChanged+=(a,b)=>{
    var item=listBox.SelectedItem as Resource;
    if(changing||running||item==null||item.File==file)return;
    if(!Discard()){Filter();return;}
    Run(async()=>{
     pending=false;file=null;Welcome();
     if(mode>=5){var itemData=(D)await Send("open",item.File);file=item.File;Gear(itemData);return;}
     if(mode==4){
      var data=(D)await Send("open",item.File);file=item.File;await Enemy(data);return;
     }
     string[] keys=Strings(await Send("open",item.File));
     file=item.File;panel.Children.Clear();
     var title=Text(mode==0?item.Label:P.GetFileName(file),16,"#F1F6FF");title.TextWrapping=TextWrapping.NoWrap;title.TextTrimming=TextTrimming.CharacterEllipsis;title.ToolTip=file;
     if(mode!=0)Put(panel,title,Dock.Top,10);
     if(mode==2){await Model(keys);return;}
     if(mode==0)keys=keys.OrderByDescending(k=>P.GetFileNameWithoutExtension(k)==P.GetFileNameWithoutExtension(file)).ToArray();
     var combo=new ComboBox{ItemsSource=keys,SelectedIndex=0,Padding=new Thickness(9,5,9,5)};
     var detail=new DockPanel();
     Put(panel,combo,Dock.Top,10);Put(panel,detail);
     combo.SelectionChanged+=(sender,e)=>{
      if(running||changing)return;
      if(!Discard()){changing=true;combo.SelectedItem=part;changing=false;return;}
      Run(()=>Part(detail,(string)combo.SelectedItem));
     };
     await Part(detail,keys[0]);
    });
   };
   Tabs();Welcome();if(!testing)Switch(root,0);
  }
  async Task Part(DockPanel detail,string key){
   pending=false;part=key;detail.Children.Clear();
   object data=await Send("part",key);
   if(mode==0)await FlowView(detail,(object[])data);else Terrain(detail,Convert.FromBase64String((string)data));
  }
  void Tabs(){
   for(int i=0;i<7;i++){
    var b=Find<Button>("StTab"+i);
    b.Background=ColorOf(i==(fitting?3:mode)?"#244C69":"#10161D");b.Foreground=ColorOf(i==(fitting?3:mode)?"#A4DDFF":"#9CAEBF");
   }
   Find<TextBlock>("StKind").Text=new[]{"事件包","高度图包","模型文件","","怪物","武器与盾","服装"}[mode];
   var source=Find<TextBlock>("StSource");source.Text=folder==root?"当前游戏":P.GetFileName(folder);source.ToolTip=folder;
  }
  void Switch(string path,int dest){
   if(!Discard()||(path!=folder&&unsaved&&!Confirm("切换来源会清空工作区，确定继续？")))return;
   Run(async()=>{
    bool room=dest==3;if(room)dest=2;
    paths=Strings(await Send("list",new object[]{path,dest,root}));
    if(dest==0)monsterNames=(D)await Send("npcNames",null);
    if(dest>=4)monsterNames=(D)await Send("enemyNames",null);
    if(path!=folder)unsaved=false;
    folder=path;mode=dest;file=null;pending=false;OutfitMode(false);query.Clear();Filter();Welcome();
    if(room)await OutfitRoom(false);
   });
  }
  void Filter(){
   changing=true;
   string text=query.Text.Trim();
   Find<TextBlock>("StHint").Visibility=query.Text.Length==0?Visibility.Visible:Visibility.Collapsed;
   Func<string,string> label=x=>((mode==0||mode>=4)&&monsterNames.ContainsKey(x)&&!string.IsNullOrEmpty((string)monsterNames[x])?monsterNames[x]+"  ·  ":"")+(x.StartsWith("aoc1/")?"DLC   ":"")+P.GetFileNameWithoutExtension(x).Replace(".hght","");
   var rows=paths.Where(x=>x.IndexOf(text,StringComparison.OrdinalIgnoreCase)>=0||((mode==0||mode>=4)&&label(x).IndexOf(text,StringComparison.OrdinalIgnoreCase)>=0)).Select(x=>new Resource{File=x,Label=(changes.Contains(x)?"●  ":"")+label(x)}).ToList();
   listBox.ItemsSource=rows;listBox.SelectedItem=rows.FirstOrDefault(x=>x.File==file);
   Find<TextBlock>("StCount").Text=rows.Count.ToString("N0");
   changing=false;
  }
  void Welcome(){
   panel.Children.Clear();
   if(mode>=5){
    var intro=new StackPanel{VerticalAlignment=VerticalAlignment.Center,HorizontalAlignment=HorizontalAlignment.Center,MaxWidth=355};
    intro.Children.Add(Text(mode==5?"武器与盾牌":"服装属性",20,"#E4F4FF"));
    intro.Children.Add(Text(mode==5?"按中文名、类型或内部名称查找装备。可调整攻击、防御、耐久和价格。":"按中文名、部位或内部名称查找服装。各强化阶段独立编辑，支持修改防御、附加效果和价格。",14));
    Put(panel,intro);Show("优先读取所选模组，缺少的装备从游戏基础资源读取。");return;
   }
   if(mode==4){
    var help=new StackPanel{VerticalAlignment=VerticalAlignment.Center,HorizontalAlignment=HorizontalAlignment.Center,MaxWidth=368};
    help.Children.Add(Text("怪物参数与地图放置",20,"#E4F4FF"));
    var t=Text("从左侧选择怪物，可以按中文名或内部名称搜索。参数修改影响该类全部怪物。选择「地图放置」可在海拉鲁地表添加独立个体。",14);
    t.Margin=new Thickness(0,14,0,0);t.LineHeight=24;help.Children.Add(t);Put(panel,help);Show("优先使用当前来源，缺失的资源从原版补齐。修改先保留在工作区。");return;
   }
   string[] names={"浏览事件流程与编辑参数","绘制地形高度","替换模型与贴图"};
   string[] hints={"可按 NPC 中文名搜索事件包。打开「对话」查看台词和地表位置，选中台词后点「定位节点」返回流程图。","选择高度图包和图块，调整笔刷半径与强度。修改不包含碰撞、远景或相邻图块。","选择模型即可旋转、缩放或查看单个部件。拖入同名模型进行对比，确认后提交到工作区。"};
   var stack=new StackPanel{VerticalAlignment=VerticalAlignment.Center,HorizontalAlignment=HorizontalAlignment.Center,MaxWidth=394,Margin=new Thickness(8)};
   var art=new Canvas{Width=248,Height=94,HorizontalAlignment=HorizontalAlignment.Center};
   Action<string,string,bool> line=(path,color,fill)=>art.Children.Add(new System.Windows.Shapes.Path{Data=Geometry.Parse(path),Stroke=ColorOf(color),StrokeThickness=1.8,Fill=fill?ColorOf("#1B3D55"):null});
   if(mode==0){
    line("M60,47 H87 C106,47 98,20 118,20 H166 M87,47 C106,47 98,74 118,74 H166","#4387AF",false);
    foreach(var pos in new[]{new Point(6,29),new Point(165,3),new Point(165,57)}){
     var card=new Border{Width=72,Height=34,CornerRadius=new CornerRadius(7),BorderBrush=ColorOf("#59B6EA"),BorderThickness=new Thickness(1.5),Background=ColorOf("#1B3D55")};
     Canvas.SetLeft(card,pos.X);Canvas.SetTop(card,pos.Y);art.Children.Add(card);
     var mark=Text("●   ━━━",12,"#75D4FB");mark.HorizontalAlignment=HorizontalAlignment.Center;card.Child=mark;
    }
   }else if(mode==1){
    for(int i=0;i<7;i++)line("M12,"+(60+i*5)+" Q55,"+(8+i*5)+" 99,"+(42+i*5)+" T177,"+(33+i*5)+" T237,"+(45+i*5),i==2?"#87E4CA":"#448F91",false);
   }else{
    line("M124,2 L188,23 188,68 124,91 60,68 60,23 Z","#71C4EE",true);line("M60,23 L124,46 188,23 M124,46 V91 M92,12 L156,35 V80","#71C4EE",false);
   }
   stack.Children.Add(art);
   var name=Text(names[mode],20,"#E4F4FF");name.Margin=new Thickness(0,18,0,9);name.HorizontalAlignment=HorizontalAlignment.Center;stack.Children.Add(name);
   var hint=Text(hints[mode],14);hint.LineHeight=24;hint.TextAlignment=TextAlignment.Center;stack.Children.Add(hint);Put(panel,stack);
   Show(paths.Length==0?"当前来源没有此类文件，请选择其他资源目录。":"选择左侧文件开始编辑。切换页面会保留工作区。");
  }
  D monsterNames=new D();
  string region="D-6";
  bool mapMode;
  static double Num(object obj){return Convert.ToDouble(obj,System.Globalization.CultureInfo.InvariantCulture);}
  static string Fmt(double n){return n.ToString("0.###",System.Globalization.CultureInfo.InvariantCulture);}
  static TextBox Entry(string text){
   return new TextBox{Text=text,VerticalContentAlignment=VerticalAlignment.Center,Padding=new Thickness(6,4,6,4),MinWidth=52};
  }
  async Task Enemy(D data){
   panel.Children.Clear();
   var head=new DockPanel();
   var body=new DockPanel();
   var title=Text((mapMode?"新增类型  ·  ":"")+(string)data["title"],16,"#E0EEFA");title.ToolTip=data["name"];title.TextTrimming=TextTrimming.CharacterEllipsis;title.TextWrapping=TextWrapping.NoWrap;
   var toggle=Btn(mapMode?"修改参数":"地图放置",()=>{
    if(!Discard())return;
    pending=false;mapMode=!mapMode;Run(()=>Enemy(data));
   },true);
   Put(head,toggle,Dock.Right,8);Put(head,title);
   Put(panel,head,Dock.Top,9);Put(panel,body);
   if(mapMode){await EnemyMap(body,data);return;}
   var rows=(object[])data["rows"];
   if(rows.Length==0){Put(body,Text((string)data["warning"]+"  该角色没有可编辑的常规参数。"));Show("可切换到地图放置。");return;}
   var form=new StackPanel();
   var fields=new List<Tuple<int,string,TextBox>>();
   var footer=new DockPanel();
   var save=Btn("提交参数",()=>Run(async()=>{
    var edits=fields.Where(f=>f.Item3.Text.Trim()!=f.Item2).Select(f=>new object[]{f.Item1,f.Item3.Text.Trim()}).ToArray();
    D updated=(D)await Send("enemyEdit",edits);
    await Enemy(updated);Show("参数已提交到工作区  ·  影响所有使用该角色的实例");
   }),true);
   save.IsEnabled=false;
   Put(footer,save,Dock.Right,6);Put(footer,Text("修改影响同种怪物的全部实例",12,"#E8C78B"));
   Put(body,footer,Dock.Bottom,8);
   var id=Text((string)data["name"],12,"#89BDDD");Put(body,id,Dock.Top,8);
   foreach(object[] row in rows){
    var line=new DockPanel{Margin=new Thickness(0,0,0,7)};
    var input=Entry((string)row[2]);input.Width=115;input.ToolTip="当前值  "+row[2];
    fields.Add(Tuple.Create((int)row[0],(string)row[2],input));
    input.TextChanged+=(s,e)=>{pending=fields.Any(f=>f.Item3.Text.Trim()!=f.Item2);save.IsEnabled=pending;};
    Put(line,input,Dock.Right,8);Put(line,Text((string)row[1],13,"#D1E0EB"));form.Children.Add(line);
   }
   Put(body,new ScrollViewer{Content=form,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
   Show("提交后可撤销，导出 ZIP 不会覆盖游戏文件。");
  }
  sealed class FieldScene : Grid {
   readonly Viewport3D viewport=new Viewport3D();
   readonly Canvas overlay=new Canvas{Background=Brushes.Transparent};
   readonly OrthographicCamera camera=new OrthographicCamera{NearPlaneDistance=1,FarPlaneDistance=8000};
   readonly List<System.Windows.Shapes.Ellipse> markers=new List<System.Windows.Shapes.Ellipse>();
   readonly System.Windows.Shapes.Ellipse pin=new System.Windows.Shapes.Ellipse{Fill=ColorOf("#00AEF4"),Stroke=Brushes.White,StrokeThickness=5,Width=30,Height=30,IsHitTestVisible=false};
   readonly byte[] heights;
   readonly int n;
   readonly double x0,z0;
   Point3D center,origin;
   Point3D? target;
   Vector3D right,up;
   double yaw,pitch;
   Point start,last;
   bool moved;
   public Action<object[]> Select;
   public Action<double,double> Place;
   public Action<double> Scale;
   public FieldScene(D doc,Brush texture,IEnumerable<System.Windows.Shapes.Ellipse> dots){
    Width=Height=800;ClipToBounds=true;Background=ColorOf("#111923");
    x0=Num(doc["x"]);z0=Num(doc["z"]);
    heights=Convert.FromBase64String((string)doc["height"]);n=(int)Math.Sqrt(heights.Length/2);
    viewport.Camera=camera;Children.Add(viewport);Children.Add(overlay);
    var mesh=new MeshGeometry3D();
    double total=0;
    const int steps=128;
    for(int j=0;j<=steps;j++)for(int i=0;i<=steps;i++){
     double u=i/(double)steps,v=j/(double)steps,x=x0+1000*u,z=z0+1000*v,y=HeightAt(x,z);
     total+=y;mesh.Positions.Add(new Point3D(x,y,z));mesh.TextureCoordinates.Add(new Point(u,v));
     if(i==steps||j==steps)continue;
     int a=i+j*(steps+1),b=a+steps+1;
     foreach(int k in new[]{a,b,a+1,a+1,b,b+1})mesh.TriangleIndices.Add(k);
    }
    origin=new Point3D(x0+500,total/mesh.Positions.Count,z0+500);
    mesh.Freeze();
    var group=new Model3DGroup();
    group.Children.Add(new AmbientLight(Color.FromRgb(167,179,190)));
    group.Children.Add(new DirectionalLight(Colors.White,new Vector3D(.7,-.65,.45)));
    var material=new DiffuseMaterial(texture is ImageBrush?texture:ColorOf("#719D84"));
    group.Children.Add(new GeometryModel3D(mesh,material){BackMaterial=material});
    viewport.Children.Add(new ModelVisual3D{Content=group});
    foreach(var dot in dots){
     var copy=new System.Windows.Shapes.Ellipse{Fill=dot.Fill,Stroke=dot.Stroke,StrokeThickness=3,Width=dot.Width,Height=dot.Height,Tag=dot.Tag,Cursor=Cursors.Hand,ToolTip=dot.ToolTip};
     copy.SetBinding(VisibilityProperty,new System.Windows.Data.Binding("Visibility"){Source=dot});
     markers.Add(copy);overlay.Children.Add(copy);
    }
    overlay.Children.Add(pin);
    MouseWheel+=(s,e)=>{Zoom(Math.Pow(1.28,e.Delta/120.0),e.GetPosition(this));e.Handled=true;};
    MouseDown+=(s,e)=>{
     start=last=e.GetPosition(this);moved=false;CaptureMouse();e.Handled=true;
    };
    MouseMove+=(s,e)=>{
     if(!IsMouseCaptured)return;
     var at=e.GetPosition(this);if(!moved&&(at-start).Length<5)return;
     moved=true;Vector d=at-last;last=at;
     if(e.RightButton==MouseButtonState.Pressed)Pan(d);
     else{yaw-=d.X*.006;pitch=Math.Max(.14,Math.Min(1.56,pitch+d.Y*.005));}
     Draw();
    };
    MouseUp+=(s,e)=>{
     if(!IsMouseCaptured)return;
     ReleaseMouseCapture();e.Handled=true;
     var at=e.GetPosition(this);
     if(moved||e.ChangedButton!=MouseButton.Left||(at-start).Length>=5)return;
     var marker=overlay.InputHitTest(at) as System.Windows.Shapes.Ellipse;
     if(marker!=null){Select((object[])marker.Tag);return;}
     var hit=VisualTreeHelper.HitTest(viewport,at) as RayMeshGeometry3DHitTestResult;
     if(hit!=null)Place(Math.Max(x0,Math.Min(x0+999.99,hit.PointHit.X)),Math.Max(z0,Math.Min(z0+999.99,hit.PointHit.Z)));
    };
    Reset();
   }
   double Sample(int i,int j){return BitConverter.ToUInt16(heights,2*(j*n+i))*800.0/65535;}
   public double HeightAt(double x,double z){
    double a=Math.Max(0,Math.Min(n-1,(x-x0)*n/1000-.5)),b=Math.Max(0,Math.Min(n-1,(z-z0)*n/1000-.5));
    int i=Math.Min(n-2,(int)a),j=Math.Min(n-2,(int)b);a-=i;b-=j;
    return (1-b)*((1-a)*Sample(i,j)+a*Sample(i+1,j))+b*((1-a)*Sample(i,j+1)+a*Sample(i+1,j+1));
   }
   void Pan(Vector d){
    center+=(up*d.Y-right*d.X)*(camera.Width/800);
    center.X=Math.Max(x0,Math.Min(x0+1000,center.X));center.Z=Math.Max(z0,Math.Min(z0+1000,center.Z));
    center.Y=Math.Max(0,Math.Min(800,center.Y));
   }
   public void Zoom(double factor,Point at){
    double before=camera.Width;camera.Width=Math.Max(60,Math.Min(2000,before/factor));
    Pan((at-new Point(400,400))*(1-before/camera.Width));Draw();
   }
   public void Reset(){center=origin;yaw=0;pitch=.78;camera.Width=1120;Draw();}
   void Project(FrameworkElement dot,Point3D point){
    var delta=point-center;
    Canvas.SetLeft(dot,400+Vector3D.DotProduct(delta,right)*800/camera.Width-dot.Width/2);
    Canvas.SetTop(dot,400-Vector3D.DotProduct(delta,up)*800/camera.Width-dot.Height/2);
   }
   public void Mark(Point3D? p){
    target=p;pin.Visibility=p.HasValue?Visibility.Visible:Visibility.Collapsed;
    if(p.HasValue)Project(pin,p.Value);
   }
   public void Draw(){
    var back=new Vector3D(Math.Sin(yaw)*Math.Cos(pitch),Math.Sin(pitch),Math.Cos(yaw)*Math.Cos(pitch));
    right=new Vector3D(Math.Cos(yaw),0,-Math.Sin(yaw));up=Vector3D.CrossProduct(back,right);
    camera.Position=center+back*3000;camera.LookDirection=-back;camera.UpDirection=up;
    foreach(var dot in markers){
     var q=(object[])dot.Tag;Project(dot,new Point3D(Num(q[0]),Num(q[1]),Num(q[2])));
    }
    Mark(target);if(Scale!=null)Scale(1120/camera.Width);
   }
  }



  bool useScene;
  async Task EnemyMap(DockPanel body,D data){
   if(!(bool)data["place"]){Put(body,Text("剧情首领依赖专用场景和事件，暂不支持独立放置。"));Show("请在左侧选择普通怪物。");return;}
   var cells=Strings(data["cells"]);
   if(cells.Length==0){Put(body,Text("找不到海拉鲁地表分区。"));return;}
   if(!cells.Contains(region))region=cells[0];
   var rail=new StackPanel();
   var selector=new ComboBox{ItemsSource=cells,SelectedItem=region,Padding=new Thickness(7,4,7,4),MaxDropDownHeight=260};
   rail.Children.Add(selector);
   var inputs=new[]{Entry(""),Entry(""),Entry(""),Entry("0")};
   int j=0;
   foreach(string label in new[]{"X","Y 高度","Z","朝向 °"}){
    var row=new DockPanel{Margin=new Thickness(0,6,0,0)};var t=Text(label,12,"#BDD2E2");t.Width=48;
    Put(row,t,Dock.Left);Put(row,inputs[j++]);rail.Children.Add(row);
   }
   var clip=new Canvas{Width=800,Height=800,ClipToBounds=true,Background=Brushes.Transparent};
   var canvas=new Canvas{Width=800,Height=800,Background=ColorOf("#111D29"),ClipToBounds=true,Cursor=Cursors.Cross};
   clip.Children.Add(canvas);
   var pin=new System.Windows.Shapes.Ellipse{Fill=ColorOf("#00AEF4"),Stroke=Brushes.White,IsHitTestVisible=false,Visibility=Visibility.Collapsed};
   double x0=0,z0=0,zoom=1,dx=0,dy=0;
   object[][] points=new object[0][];object[] selected=null;
   var dots=new List<System.Windows.Shapes.Ellipse>();
   bool updating=false,locked=false,dragging=false;
   string revision=null;
   var note=Text("点击地图选择位置",12,"#A5CDE6");note.Margin=new Thickness(0,6,0,5);
   var add=Btn("添加到工作区",()=>{},true);
   var clear=Btn("取消选择",()=>{});
   var remove=Btn("移除",()=>{});remove.Foreground=ColorOf("#FFB4A3");
   var actions=new DockPanel{Margin=new Thickness(0,5,0,0),Visibility=Visibility.Collapsed};
   Put(actions,remove,Dock.Right,5);Put(actions,clear);
   var selectedTitle=Text("",13,"#EAF4FF");selectedTitle.Margin=new Thickness(0,6,0,0);
   selectedTitle.TextWrapping=TextWrapping.NoWrap;selectedTitle.TextTrimming=TextTrimming.CharacterEllipsis;
   selectedTitle.Visibility=Visibility.Collapsed;
   rail.Children.Insert(1,selectedTitle);
   var scaleText=Text("",12,"#B6D9F2");scaleText.MinWidth=40;scaleText.TextAlignment=TextAlignment.Center;
   FieldScene scene=null;
   var mapBox=new Viewbox{Child=clip,Stretch=Stretch.Uniform};
   Func<bool> active=()=>scene!=null&&mapBox.Child==scene;
   Action mark=()=>{
    double x,z;
    bool ok=double.TryParse(inputs[0].Text,System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out x);
    ok=double.TryParse(inputs[2].Text,System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out z)&&ok;
    ok=ok&&x>=x0&&x<x0+1000&&z>=z0&&z<z0+1000;
    pin.Visibility=ok?Visibility.Visible:Visibility.Collapsed;
    double y;
    if(scene!=null)scene.Mark(ok&&double.TryParse(inputs[1].Text,System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out y)&&y>=-10000&&y<=10000?(Point3D?)new Point3D(x,y,z):null);
    pin.Width=pin.Height=30/zoom;pin.StrokeThickness=5/zoom;
    if(ok){Canvas.SetLeft(pin,(x-x0)*.8-15/zoom);Canvas.SetTop(pin,(z-z0)*.8-15/zoom);}
    add.IsEnabled=!locked&&ok&&inputs.All(f=>!string.IsNullOrWhiteSpace(f.Text))&&(selected==null||pending);
   };
   Action view=()=>{
    dx=Math.Max(800-800*zoom,Math.Min(0,dx));dy=Math.Max(800-800*zoom,Math.Min(0,dy));
    canvas.RenderTransform=new MatrixTransform(zoom,0,0,zoom,dx,dy);
    if(!active())scaleText.Text=zoom.ToString("0.#")+"×";
    foreach(var dot in dots){
     var row=(object[])dot.Tag;
     double size=((string)row[6]==""?23:16)/zoom;
     dot.Width=dot.Height=size;dot.StrokeThickness=2.5/zoom;
     Canvas.SetLeft(dot,(Num(row[0])-x0)*.8-size/2);Canvas.SetTop(dot,(Num(row[2])-z0)*.8-size/2);
    }
    mark();
   };
   Action<double,Point> magnify=(factor,at)=>{
    if(active()){scene.Zoom(factor,at);return;}
    double before=zoom;zoom=Math.Max(1,Math.Min(12,before*factor));
    dx=at.X-(at.X-dx)*zoom/before;dy=at.Y-(at.Y-dy)*zoom/before;view();
   };
   clip.MouseWheel+=(s,e)=>{magnify(Math.Pow(1.28,e.Delta/120.0),e.GetPosition(clip));e.Handled=true;};
   Point last=new Point();
   clip.MouseRightButtonDown+=(s,e)=>{last=e.GetPosition(clip);dragging=true;clip.CaptureMouse();e.Handled=true;};
   clip.MouseMove+=(s,e)=>{
    if(!dragging||e.RightButton!=MouseButtonState.Pressed)return;
    var pos=e.GetPosition(clip);dx+=pos.X-last.X;dy+=pos.Y-last.Y;last=pos;view();
   };
   clip.MouseRightButtonUp+=(s,e)=>{dragging=false;clip.ReleaseMouseCapture();e.Handled=true;};
   clip.LostMouseCapture+=(s,e)=>dragging=false;
   Action reset=()=>{zoom=1;dx=0;dy=0;view();};
   var tools=new DockPanel();
   var plus=Btn("＋",()=>magnify(1.5,new Point(400,400)));
   var minus=Btn("－",()=>magnify(1/1.5,new Point(400,400)));
   var restore=Btn("复位",()=>{if(active())scene.Reset();else reset();});
   var toggle=Btn("3D",()=>{},true);
   Action switchView=()=>{
    mapBox.Child=useScene&&scene!=null?(UIElement)scene:clip;
    toggle.Content=active()?"2D":"3D";toggle.IsEnabled=scene!=null;
    toggle.ToolTip=scene==null?"缺少地形，使用平面地图":"切换视角，保留坐标和选中对象";
    if(active()){scene.Draw();Show("左键拖动旋转  ·  右键平移  ·  滚轮缩放  ·  单击地形选点");}
    else{view();Show("橙色可编辑  ·  灰色只读  ·  滚轮缩放，右键平移");}
   };
   toggle.Click+=(s,e)=>{useScene=!active();switchView();};
   foreach(var b in new[]{plus,minus,restore,toggle})b.Padding=new Thickness(6,3,8,3);
   var only=new CheckBox{Style=null,Foreground=ColorOf("#C0DAED"),Content="仅可编辑",VerticalAlignment=VerticalAlignment.Center};
   only.Click+=(s,e)=>{foreach(var dot in dots)dot.Visibility=only.IsChecked==true&&(string)((object[])dot.Tag)[6]!=""?Visibility.Collapsed:Visibility.Visible;};
   Put(tools,toggle,Dock.Right,4);Put(tools,restore,Dock.Right,5);Put(tools,plus,Dock.Right);Put(tools,scaleText,Dock.Right);Put(tools,minus,Dock.Right);Put(tools,only);
   foreach(var input in inputs)input.TextChanged+=(s,e)=>{if(!updating){pending=true;mark();}};
   Action<object[]> select=row=>{
    updating=true;selected=row;pending=false;
    locked=row!=null&&(string)row[6]!="";
    for(int i=0;i<4;i++){
     inputs[i].IsReadOnly=locked;
     inputs[i].Text=row==null?(i==3?"0":""):Fmt(Num(row[i==3?5:i]));
    }
    selectedTitle.Visibility=actions.Visibility=row!=null?Visibility.Visible:Visibility.Collapsed;
    remove.Visibility=locked?Visibility.Collapsed:Visibility.Visible;
    add.Content=row==null?"添加到工作区":"提交位置";
    add.Visibility=locked?Visibility.Collapsed:Visibility.Visible;
    if(row==null){note.Text="点击地图选择位置";Show("橙色可编辑  ·  灰色只读  ·  滚轮缩放，右键平移");}
    else{
     selectedTitle.Text="已选  ·  "+(string)row[7];selectedTitle.ToolTip=row[3]+"  ·  "+row[4];
     note.Text=locked?"只读 · "+row[6]:"点击空白处移动，核对高度";
     Show(row[3]+"  ·  "+row[4]+"  ·  "+(locked?"只读 · "+row[6]:"仅修改选中的个体"));
    }
    updating=false;mark();
   };
   clear.Click+=(s,e)=>{if(Discard())select(null);};
   Action<double,double> place=(x,z)=>{
    if(locked)return;
    inputs[0].Text=Fmt(x);inputs[2].Text=Fmt(z);
    if(scene!=null){
     inputs[1].Text=Fmt(scene.HeightAt(x,z));note.Text="地表估高 · 桥面请手调 Y";
     pending=true;mark();return;
    }
    var close=points.Where(q=>q!=selected).OrderBy(q=>Math.Pow(Num(q[0])-x,2)+Math.Pow(Num(q[2])-z,2)).FirstOrDefault();
    inputs[1].Text=close==null?"":Fmt(Num(close[1]));
    note.Text=close==null?"请手填高度":"邻近物体估高，请核对";
    pending=true;mark();
   };
   Action<D> display=doc=>{
    revision=(string)doc["revision"];x0=Num(doc["x"]);z0=Num(doc["z"]);
    points=((object[])doc["points"]).Cast<object[]>().ToArray();
    canvas.Children.Clear();dots.Clear();canvas.Background=ColorOf("#111D29");
    if((string)doc["png"]!=""){
     var img=new BitmapImage();
     using(var ms=new MemoryStream(Convert.FromBase64String((string)doc["png"]))){
      img.BeginInit();img.CacheOption=BitmapCacheOption.OnLoad;img.StreamSource=ms;img.EndInit();img.Freeze();
     }
     canvas.Background=new ImageBrush(img);
    }
    foreach(var row in points.Where(q=>(string)q[3]!="").OrderBy(q=>(string)q[6]=="")){
     bool movable=(string)row[6]=="";
     var dot=new System.Windows.Shapes.Ellipse{Tag=row,Fill=ColorOf(movable?"#FF974B":"#A4BAC9"),Stroke=ColorOf("#131F29"),Cursor=Cursors.Hand,ToolTip=row[7]+"  ·  "+(movable?"可编辑":row[6])+"  ·  Y "+Fmt(Num(row[1]))};
     dot.Visibility=only.IsChecked==true&&!movable?Visibility.Collapsed:Visibility.Visible;
     dot.MouseLeftButtonDown+=(sender,ev)=>{ev.Handled=true;if(!dragging&&Discard())select((object[])((FrameworkElement)sender).Tag);};
     dots.Add(dot);canvas.Children.Add(dot);
    }
    mapBox.Child=clip;scene=null;
    canvas.Children.Add(pin);view();select(null);
    if((string)doc["height"]!=""){
     scene=new FieldScene(doc,canvas.Background,dots);
     scene.Select=q=>{if(Discard())select(q);};scene.Place=place;
     scene.Scale=value=>scaleText.Text=value.ToString("0.#")+"×";
    }
    switchView();
    inputs[0].ToolTip=Fmt(x0)+" ≤ X < "+Fmt(x0+1000);inputs[2].ToolTip=Fmt(z0)+" ≤ Z < "+Fmt(z0+1000);
   };
   canvas.MouseLeftButtonDown+=(s,e)=>{
    if(locked||dragging)return;
    var pos=e.GetPosition(canvas);
    double x=x0+Math.Min(999.99,pos.X*1.25),z=z0+Math.Min(999.99,pos.Y*1.25);
    place(x,z);
   };
   selector.SelectionChanged+=(s,e)=>{
    if(updating||running)return;
    var next=(string)selector.SelectedItem;
    if(!Discard()){updating=true;selector.SelectedItem=region;updating=false;return;}
    Run(async()=>{
     updating=true;
     try{var doc=(D)await Send("region",next);region=next;reset();display(doc);}
     finally{selector.SelectedItem=region;updating=false;}
    });
   };
   Action<bool> submit=deleting=>Run(async()=>{
    var args=inputs.Select(t=>t.Text.Trim()).ToArray();
    string receipt;
    if(selected==null)receipt=(string)await Send("spawn",new[]{region}.Concat(args).ToArray());
    else{
     for(int i=0;i<4;i++){
      double val=Num(selected[i==3?5:i]);
      if(args[i]==Fmt(val))args[i]=val.ToString("R",System.Globalization.CultureInfo.InvariantCulture);
     }
     receipt=(string)await Send("pointEdit",new object[]{region,revision,selected[4],deleting?"delete":"move",args});
    }
    display((D)await Send("region",region));Show(receipt+"  ·  可撤销");
   });
   add.Click+=(s,e)=>submit(false);
   remove.Click+=(s,e)=>{if(selected!=null&&!locked&&Confirm("从 "+region+" 移除 "+selected[7]+"（"+selected[4]+"）？只改工作区，可撤销。"))submit(true);};
   rail.Children.Add(note);rail.Children.Add(add);rail.Children.Add(actions);
   var controls=new ScrollViewer{Content=rail,Width=165,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled};
   var left=new DockPanel();Put(left,tools,Dock.Bottom,6);
   Put(left,Box(mapBox,"#111923",2));
   Put(body,controls,Dock.Right,10);Put(body,left);
   display((D)await Send("region",region));
  }

  void Gear(D data){
   pending=false;panel.Children.Clear();
   var rows=((object[])data["rows"]).Cast<object[]>().ToArray();
   var header=new DockPanel();
   var title=Text((string)data["title"],17,"#EDF6FF");
   title.TextTrimming=TextTrimming.CharacterEllipsis;title.TextWrapping=TextWrapping.NoWrap;
   var links=Strings(data["links"]);
   for(int j=1;j>=0;j--){
    string path=links[j];if(path=="")continue;
    var jump=Btn(j==0?"上一阶":"下一阶",()=>{
     if(!Discard())return;
     pending=false;query.Clear();Filter();
     var dst=((IEnumerable<Resource>)listBox.ItemsSource).FirstOrDefault(x=>x.File==path);
     if(dst!=null){listBox.SelectedItem=dst;listBox.ScrollIntoView(dst);}
    });
    jump.Padding=new Thickness(9,5,9,5);Put(header,jump,Dock.Right,6);
   }
   Put(header,title);Put(panel,header,Dock.Top,5);
   Put(panel,Text((string)data["name"]+"    ·    "+(file.StartsWith("aoc1/")?"DLC":"romfs"),12,"#91B8D4"),Dock.Top,12);
   if(rows.Length==0){Put(panel,Text(data["warning"]+"  无可单独编辑的属性。"));Show("只读  ·  该条目缺少独立的装备属性。");return;}
   var edits=new Dictionary<int,string>();
   var footer=new DockPanel();var count=Text("",12);
   var save=Btn("提交属性",()=>Run(async()=>{
    var result=(D)await Send("gearEdit",edits.Select(x=>new object[]{x.Key,x.Value}).ToArray());
    Gear(result);Show("装备包和角色表已同步提交  ·  可撤销");
   }),true);
   Action status=()=>{
    pending=save.IsEnabled=edits.Count>0;
    count.Text=pending?"已调整 "+edits.Count+" 项  ·  将同步角色表":"仅修改当前条目";
   };
   Put(footer,save,Dock.Right,6);Put(footer,Btn("重置",()=>Gear(data)),Dock.Right,6);Put(footer,count);
   Put(panel,footer,Dock.Bottom,10);
   var form=new StackPanel();
   var legend=new DockPanel{Margin=new Thickness(8,0,8,6)};
   var first=Text("属性",12);first.Width=116;var second=Text("原值",12);second.Width=96;
   Put(legend,first,Dock.Left);Put(legend,second,Dock.Left);Put(legend,Text("新值",12));Put(panel,legend,Dock.Top);
   foreach(var row in rows){
    int id=Convert.ToInt32(row[0]);string original=(string)row[2];
    var line=new DockPanel();var label=Text((string)row[1],13,"#DEE9F5");label.Width=116;
    Put(line,label,Dock.Left);
    var options=((object[])row[3]).Select(Strings).ToArray();
    var before=Text(options.Length==0?original:options.First(v=>v[0]==original)[1],12,"#91ABC0");
    before.Width=96;before.TextWrapping=TextWrapping.NoWrap;before.TextTrimming=TextTrimming.CharacterEllipsis;before.ToolTip=original;
    Put(line,before,Dock.Left);
    Action<string> update=value=>{
     if(value==original)edits.Remove(id);else edits[id]=value;
     label.Foreground=ColorOf(value==original?"#DEE9F5":"#6AE1C0");status();
    };
    if(options.Length==0){
     var edit=Entry(original);edit.ToolTip="允许范围  "+row[4];
     edit.TextChanged+=(s,e)=>update(edit.Text.Trim());Put(line,edit);
    }else{
     var combo=new ComboBox{ItemsSource=options.Select(v=>v[1]).ToArray(),SelectedIndex=Array.FindIndex(options,v=>v[0]==original),Padding=new Thickness(7,4,7,4),MaxDropDownHeight=220};
     combo.SelectionChanged+=(s,e)=>{if(combo.SelectedIndex>=0)update(options[combo.SelectedIndex][0]);};Put(line,combo);
    }
    var card=Box(line,"#141E29",8);card.Margin=new Thickness(0,0,0,4);form.Children.Add(card);
   }
   Put(panel,new ScrollViewer{Content=form,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
   status();Show(mode==6?"左侧为原值  ·  强化阶段独立编辑，套装奖励依赖原有套装配置。":"左侧为原值  ·  已持有装备的剩余耐久可能仍由存档决定。");
  }
  static object[][] Places(D graph,string actor){
   var places=(D)graph["places"];
   return places.ContainsKey(actor)?((object[])places[actor]).Cast<object[]>().ToArray():new object[0][];
  }
  static string Position(object[] p){
   return p[0]+"   X "+Fmt(Num(p[1]))+"   Y "+Fmt(Num(p[2]))+"   Z "+Fmt(Num(p[3]));
  }
  void DialogueView(DockPanel body,D graph,D[] nodes,int[] talks,int current,Action<int> focus){
   body.Children.Clear();
   var candidates=talks.ToList();
   if(!candidates.Contains(current)&&(string)nodes[current]["speaker"]!="")candidates.Insert(0,current);
   if(candidates.Count==0){
    Put(body,Text("当前流程没有直接引用的对话。可切换上方流程，或沿调用节点查找。"));Show("仅显示当前流程直接引用的消息。");return;
   }
   var surface=new DockPanel{Width=152};
   Put(body,surface,Dock.Right,10);
   var title=Text("",14,"#83E2CF");title.TextTrimming=TextTrimming.CharacterEllipsis;title.TextWrapping=TextWrapping.NoWrap;
   Put(surface,title,Dock.Top,5);
   var map=new Canvas{Width=144,Height=144,Background=ColorOf("#12202C")};
   var mapBox=new Viewbox{Child=map,StretchDirection=StretchDirection.DownOnly,Stretch=Stretch.Uniform};
   var location=Text("",12,"#B4D9ED");location.TextAlignment=TextAlignment.Center;
   var cycle=new DockPanel();
   int index=0;object[][] positions=new object[0][];
   Action render=null;
   var next=Btn("›",()=>{index=(index+1)%positions.Length;render();});
   var prev=Btn("‹",()=>{index=(index+positions.Length-1)%positions.Length;render();});
   prev.Padding=next.Padding=new Thickness(7,1,7,1);Put(cycle,prev,Dock.Left);Put(cycle,next,Dock.Right);Put(cycle,location);
   Put(surface,cycle,Dock.Bottom,4);
   var coords=Text("",11,"#B4D9ED");coords.TextAlignment=TextAlignment.Center;
   Put(surface,coords,Dock.Bottom,3);Put(surface,mapBox);
   render=()=>{
    map.Children.Clear();map.Background=ColorOf("#12202C");
    prev.Visibility=next.Visibility=positions.Length>1?Visibility.Visible:Visibility.Collapsed;
    location.Text="";coords.Text="";
    if(positions.Length==0){
     var hint=Text("未找到固定地表位置",12);hint.Width=144;hint.TextAlignment=TextAlignment.Center;Canvas.SetTop(hint,60);map.Children.Add(hint);return;
    }
    var p=positions[index];string cell=(string)p[0];
    location.Text=(cell==""?"区域外":cell)+(positions.Length>1?"  "+(index+1)+"/"+positions.Length:"");
    coords.Text="X "+Fmt(Num(p[1]))+"   Z "+Fmt(Num(p[3]))+"\nY "+Fmt(Num(p[2]));
    var tiles=(D)graph["tiles"];
    string tile=(string)p[4];if(!tiles.ContainsKey(tile)){var hint=Text("暂无底图");Canvas.SetLeft(hint,44);Canvas.SetTop(hint,60);map.Children.Add(hint);return;}
    var bmp=new BitmapImage();
    using(var ms=new MemoryStream(Convert.FromBase64String((string)tiles[tile]))){
     bmp.BeginInit();bmp.CacheOption=BitmapCacheOption.OnLoad;bmp.StreamSource=ms;bmp.EndInit();bmp.Freeze();
    }
    map.Background=new ImageBrush(bmp);
    double x=72,y=72;
    var pin=new System.Windows.Shapes.Ellipse{Width=12,Height=12,Stroke=Brushes.White,StrokeThickness=2,Fill=ColorOf("#FF633B")};
    Canvas.SetLeft(pin,x-6);Canvas.SetTop(pin,y-6);map.Children.Add(pin);map.ToolTip=Position(p);
   };
   var left=new DockPanel();Put(body,left);
   var filter=new DockPanel();
   var search=Entry("");search.ToolTip="搜索人物、台词、节点或消息编号";
   var count=Text("",12,"#98CDEC");Put(filter,count,Dock.Right,6);Put(filter,search);
   var hintText=Text("搜索人物、台词或编号",12);hintText.IsHitTestVisible=false;hintText.Margin=new Thickness(9,0,0,0);
   var bar=new Grid();bar.Children.Add(filter);bar.Children.Add(hintText);Put(left,bar,Dock.Top,6);
   var items=new ListBox{Background=Brushes.Transparent,BorderThickness=new Thickness(0),FontSize=12};
   ScrollViewer.SetHorizontalScrollBarVisibility(items,ScrollBarVisibility.Disabled);
   int chosen=-1;
   var footer=new DockPanel();var jump=Btn("定位节点",()=>{if(chosen>=0)focus(chosen);},true);
   jump.Padding=new Thickness(8,4,8,4);Put(footer,jump,Dock.Right,6);
   var key=Text("",11,"#87BADD");key.TextWrapping=TextWrapping.NoWrap;key.TextTrimming=TextTrimming.CharacterEllipsis;Put(footer,key);
   Put(left,footer,Dock.Bottom,4);
   var full=Text("",14,"#ECF5FA");full.LineHeight=21;
   var scroll=new ScrollViewer{Content=full,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
   var grid=new Grid();grid.RowDefinitions.Add(new RowDefinition{Height=new GridLength(3,GridUnitType.Star)});grid.RowDefinitions.Add(new RowDefinition{Height=new GridLength(3,GridUnitType.Star)});
   grid.Children.Add(items);var box=Box(scroll,"#101C28",7);Grid.SetRow(box,1);grid.Children.Add(box);Put(left,grid);
   Func<D,string> speaker=n=>(string)n["speaker"]!=""?(string)n["speaker"]:(string)n["actor"]!=""?(string)n["actor"]:"未知角色";
   items.SelectionChanged+=(s,e)=>{
    var selected=items.SelectedItem as ListBoxItem;
    if(selected==null)return;
    chosen=(int)selected.Tag;var node=nodes[chosen];string actor=(string)node["actor"];
    title.Text=speaker(node);title.ToolTip=actor;key.Text=node["name"]+"  ·  "+node["msg"];key.ToolTip=key.Text;
    full.Text=(string)node["line"]!=""?(string)node["line"]:(string)node["msg"]!=""?"未找到简体中文文本。\n"+node["msg"]:"当前节点没有直接引用台词。";
    scroll.ScrollToTop();jump.IsEnabled=true;index=0;positions=Places(graph,actor);render();
    Show("按流程文件中的节点排列  ·  地图标记为地表放置点，移动角色的位置会变化。");
   };
   Action filterRows=()=>{
    string value=search.Text.Trim();hintText.Visibility=value==""?Visibility.Visible:Visibility.Collapsed;
    items.Items.Clear();chosen=-1;int pick=0;
    foreach(int k in candidates){
     var node=nodes[k];string line=((string)node["line"]).Replace("\n"," ").Replace("\r"," ");
     string label=speaker(node)+"  ·  "+(line==""?(string)node["msg"]:line);
     if((label+" "+node["name"]+" "+node["actor"]+" "+node["msg"]).IndexOf(value,StringComparison.OrdinalIgnoreCase)<0)continue;
     if(k==current)pick=items.Items.Count;
     var caption=Text(label,12,"#CCDFED");caption.TextWrapping=TextWrapping.NoWrap;caption.TextTrimming=TextTrimming.CharacterEllipsis;
     items.Items.Add(new ListBoxItem{Tag=k,Content=caption,Padding=new Thickness(6,3,6,3),ToolTip=node["name"]+"  ·  "+node["msg"]});
    }
    count.Text=items.Items.Count+" 条";
    if(items.Items.Count>0){items.SelectedIndex=pick;items.ScrollIntoView(items.SelectedItem);}
    else{full.Text="没有匹配的台词";key.Text=title.Text="";jump.IsEnabled=false;positions=new object[0][];render();}
   };
   search.TextChanged+=(s,e)=>filterRows();filterRows();
  }


  bool flowTable;
  async Task FlowView(DockPanel d,object[] rows,int focus=-1){
   d.Children.Clear();pending=false;
   var top=new DockPanel();Put(d,top,Dock.Top,6);
   var toggle=Btn(flowTable?"流程图":"参数列表",()=>{
    if(!Discard())return;
    flowTable=!flowTable;
    Run(async()=>await FlowView(d,(object[])await Send("part",part)));
   });
   toggle.Padding=new Thickness(8,4,8,4);Put(top,toggle,Dock.Right,6);
   var body=new DockPanel();Put(d,body);
   if(flowTable){Put(top,Text("全部参数",13,"#A7DCFF"));Events(body,rows);return;}
   Show("正在读取事件对话与地表位置…");var graph=(D)await Send("graph",null);
   var nodes=((object[])graph["nodes"]).Cast<D>().ToArray();
   var entries=((object[])graph["entries"]).Cast<object[]>().ToArray();
   if(nodes.Length==0){Put(body,Text("当前流程没有事件节点。"));return;}
   Func<object,int> idx=x=>Convert.ToInt32(x);
   Func<D,object[][]> edges=n=>((object[])n["edges"]).Cast<object[]>().ToArray();
   var incoming=nodes.Select(n=>new List<object[]>()).ToArray();
   for(int i=0;i<nodes.Length;i++)foreach(var edge in edges(nodes[i]))incoming[idx(edge[1])].Add(new object[]{edge[0],i});
   var start=new ComboBox{ItemsSource=new[]{"跳转到入口"}.Concat(entries.Select(x=>"入口 · "+x[0])).ToArray(),Width=128,MaxDropDownHeight=250,Padding=new Thickness(5,4,5,4),IsEnabled=entries.Length>0};
   var jump=new ComboBox{ItemsSource=nodes.Select(x=>x["name"]+" · "+x["kind"]).ToArray(),MaxDropDownHeight=250,Padding=new Thickness(5,4,5,4)};
   Put(top,start,Dock.Left);Put(top,jump);
   bool busy=false;int current=-1,entry=-1;
   var stack=new Stack<int>();
   Action<int> draw=null;
   var talks=Enumerable.Range(0,nodes.Length).Where(k=>(string)nodes[k]["msg"]!="").ToArray();
   bool showingTalk=false;var dialog=Btn("对话 "+talks.Length,()=>{});dialog.Padding=new Thickness(7,4,7,4);
   top.Children.Insert(1,dialog);DockPanel.SetDock(dialog,Dock.Right);
   Action<int> go=i=>{if(i==current||!Discard())return;if(current>=0)stack.Push(current);draw(i);};
   draw=i=>{
    busy=true;pending=false;current=i;showingTalk=false;body.Children.Clear();dialog.Content="对话 "+talks.Length;
    jump.IsEnabled=true;start.IsEnabled=entries.Length>0;
    jump.SelectedIndex=i;entry=Array.FindIndex(entries,x=>idx(x[1])==i);start.SelectedIndex=entry+1;
    var node=nodes[i];var args=((object[])node["params"]).Select(idx).ToArray();
    var detail=new DockPanel();
    var back=Btn("返回",()=>{if(stack.Count>0&&Discard())draw(stack.Pop());});back.IsEnabled=stack.Count>0;back.Padding=new Thickness(8,3,8,3);
    Put(detail,back,Dock.Right,6);
    string summary=(string)node["summary"];
    var text=Text(summary==""?(string)node["kind"]:summary,12,"#A7CCEC");text.ToolTip=text.Text;text.TextTrimming=TextTrimming.CharacterEllipsis;text.TextWrapping=TextWrapping.NoWrap;
    Put(detail,text);Put(body,detail,Dock.Top,6);
    string npc=(string)node["speaker"],actor=(string)node["actor"],phrase=(string)node["line"];
    if(npc!="")text.Text=npc+"  ·  "+summary;
    if((string)node["msg"]!=""||npc!=""){
     var pos=Places(graph,actor);
     var info=new DockPanel();
     var preview=Text(phrase!=""?phrase.Replace("\n"," "):(string)node["msg"]!=""?"未找到对应中文台词":actor,13,"#E9F4FC");
     preview.TextTrimming=TextTrimming.CharacterEllipsis;preview.TextWrapping=TextWrapping.NoWrap;preview.ToolTip=phrase+"  ·  点击查看对话和位置";
     Put(info,Text(pos.Length>0?Position(pos[0])+(pos.Length>1?" 等 "+pos.Length+" 处":""):"无固定地表点",11,"#70DCCA"),Dock.Right,6);Put(info,preview);
     var chip=Box(info,"#122B36",6);chip.Cursor=Cursors.Hand;chip.MouseLeftButtonUp+=(s,e)=>dialog.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
     Put(body,chip,Dock.Top,4);
    }
    if(args.Length>0){
     var form=new DockPanel();Put(body,form,Dock.Bottom,7);
     var choose=new ComboBox{ItemsSource=args.Select(k=>Strings(rows[k])[1]).ToArray(),SelectedIndex=0,Width=145,MaxDropDownHeight=200,Padding=new Thickness(5,4,5,4)};
     var input=Entry(Strings(rows[args[0]])[3]);
     var apply=Btn("提交",()=>Run(async()=>{
      var updated=(object[])await Send("event",new object[]{args[choose.SelectedIndex],input.Text});
      await FlowView(d,updated,i);
     }),true);
     apply.IsEnabled=false;apply.Padding=new Thickness(9,5,9,5);
     input.TextChanged+=(s,e)=>{pending=apply.IsEnabled=input.Text!=Strings(rows[args[choose.SelectedIndex]])[3];choose.IsEnabled=!pending;};
     choose.SelectionChanged+=(s,e)=>{if(choose.SelectedIndex>=0)input.Text=Strings(rows[args[choose.SelectedIndex]])[3];};
     Put(form,apply,Dock.Right,6);Put(form,choose,Dock.Left);Put(form,input);
    }
    var outs=edges(node);var ins=incoming[i];
    int height=Math.Max(98,Math.Max(outs.Length,ins.Count)*56+8);
    var canvas=new Canvas{Width=436,Height=height,Background=ColorOf("#111923")};
    Action<FrameworkElement,double,double> put=(el,x,y)=>{Canvas.SetLeft(el,x);Canvas.SetTop(el,y);canvas.Children.Add(el);};
    Action<int,string,double,double,bool> card=(target,caption,x,y,center)=>{
     var content=new StackPanel();
     var cap=Text(caption,11,center?"#8CDFFF":"#69DAB9");cap.TextAlignment=TextAlignment.Center;
     var name=Text((string)nodes[target]["name"],13,"#EDF5FF");name.TextAlignment=TextAlignment.Center;name.TextWrapping=TextWrapping.NoWrap;name.TextTrimming=TextTrimming.CharacterEllipsis;
     content.Children.Add(cap);content.Children.Add(name);
     var box=Box(content,center?"#224964":"#213342",4);box.Width=116;box.Height=44;box.ToolTip=nodes[target]["summary"]+"  ·  "+nodes[target]["name"];
     if(!center){box.Cursor=Cursors.Hand;box.MouseLeftButtonUp+=(s,e)=>go(target);}
     put(box,x,y-22);
    };
    for(int side=0;side<2;side++){
     var links=side==0?ins.ToArray():outs;
     for(int j=0;j<links.Length;j++){
      double y=height/2.0+(j-(links.Length-1)*.5)*56;
      double x1=side==0?124:276,x2=x1+36,y1=side==0?y:height/2.0,y2=side==0?height/2.0:y;
      var curve=new StreamGeometry();
      using(var ctx=curve.Open()){
       ctx.BeginFigure(new Point(x1,y1),false,false);
       ctx.BezierTo(new Point(x1+20,y1),new Point(x2-20,y2),new Point(x2,y2),true,false);
       ctx.BeginFigure(new Point(x2-5,y2-4),false,false);ctx.LineTo(new Point(x2,y2),true,false);ctx.LineTo(new Point(x2-5,y2+4),true,false);
      }
      canvas.Children.Add(new System.Windows.Shapes.Path{Data=curve,Stroke=ColorOf("#598BB2"),StrokeThickness=1.5});
      card(idx(links[j][1]),(side==0?"来自 · ":"")+(string)links[j][0],side==0?8:312,y,false);
     }
    }
    card(i,(string)node["kind"],160,height/2.0,true);
    var viewer=new ScrollViewer{Content=new Viewbox{Child=canvas,Stretch=Stretch.Uniform,StretchDirection=StretchDirection.DownOnly,VerticalAlignment=VerticalAlignment.Center},VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Background=canvas.Background};
    Put(body,viewer);viewer.ScrollToVerticalOffset(Math.Max(0,height/2-70));
    Show(nodes.Length+" 个节点  ·  当前 "+args.Length+" 个参数  ·  点击两侧节点跳转，连线只读。");busy=false;
   };
   start.SelectionChanged+=(s,e)=>{if(busy)return;if(start.SelectedIndex>0)go(idx(entries[start.SelectedIndex-1][1]));busy=true;start.SelectedIndex=entry+1;busy=false;};
   jump.SelectionChanged+=(s,e)=>{if(busy||jump.SelectedIndex<0)return;go(jump.SelectedIndex);busy=true;jump.SelectedIndex=current;busy=false;};
   dialog.Click+=(s,e)=>{
    if(!Discard())return;
    if(showingTalk){draw(current);return;}showingTalk=true;
    pending=false;jump.IsEnabled=start.IsEnabled=false;dialog.Content="流程图";
    DialogueView(body,graph,nodes,talks,current,k=>{if(k!=current)stack.Push(current);draw(k);});
   };
   draw(focus>=0?focus:entries.Length>0?idx(entries[0][1]):0);
  }


  void Events(DockPanel d,object[] data){
   var rows=data.Select((item,i)=>new{idx=i,v=Strings(item)}).ToArray();
   var search=new TextBox{ToolTip="节点、参数名或当前值"};
   var top=new DockPanel();Put(top,Text("筛选    "),Dock.Left);
   int page=0;Action fill=null;
   var prev=Btn("‹",()=>{if(!pending){page--;fill();}});
   var nextPage=Btn("›",()=>{if(!pending){page++;fill();}});
   var counter=Text("");
   Put(top,nextPage,Dock.Right,6);Put(top,counter,Dock.Right,6);Put(top,prev,Dock.Right,6);
   Put(top,search);Put(d,top,Dock.Top,8);
   Put(d,Box(Format(new[]{"事件节点","参数名","","当前值"}),"#263342",8),Dock.Top,3);
   var grid=new ListBox{Background=Brushes.Transparent,BorderThickness=new Thickness(0),FontSize=13};
   ScrollViewer.SetHorizontalScrollBarVisibility(grid,ScrollBarVisibility.Disabled);
   var info=Text("选择一行编辑参数");info.TextTrimming=TextTrimming.CharacterEllipsis;info.TextWrapping=TextWrapping.NoWrap;
   var field=new TextBox{IsEnabled=false};
   int currentIndex=-1;
   var save=Btn("提交参数",()=>Run(async()=>{
    object next=await Send("event",new object[]{currentIndex,field.Text});
    var target=rows[currentIndex];target.v[3]=Strings(((object[])next)[currentIndex])[3];
    field.Text=target.v[3];pending=false;
    var item=grid.SelectedItem as ListBoxItem;
    item.Content=Format(target.v);item.ToolTip=target.v[3];
   }),true);
   save.IsEnabled=false;
   var line=new DockPanel();Put(line,save,Dock.Right,8);Put(line,field);
   var foot=new DockPanel();Put(foot,info,Dock.Top,7);Put(foot,line);
   Put(d,Box(foot),Dock.Bottom,8);Put(d,grid);
   fill=()=>{
    grid.Items.Clear();currentIndex=-1;field.Clear();field.IsEnabled=save.IsEnabled=pending=false;info.Text="选择一行编辑参数";
    var hits=rows.Where(x=>string.Join(" ",x.v).IndexOf(search.Text,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
    int pages=Math.Max(1,(hits.Length+99)/100);page=Math.Min(pages-1,Math.Max(0,page));
    counter.Text=(page+1)+" / "+pages;prev.IsEnabled=page>0;nextPage.IsEnabled=page+1<pages;
    foreach(var r in hits.Skip(page*100).Take(100))
     grid.Items.Add(new ListBoxItem{Content=Format(r.v),Tag=r.idx,ToolTip=r.v[3]});
    if(grid.Items.Count>0)grid.ScrollIntoView(grid.Items[0]);
    Show("匹配 "+hits.Length+" / "+rows.Length+" 个参数  ·  可按节点、参数名或当前值筛选。");
   };
   field.TextChanged+=(a,b)=>{if(currentIndex>=0)pending=field.Text!=rows[currentIndex].v[3];search.IsEnabled=!pending;};
   grid.SelectionChanged+=(a,b)=>{
    var selected=grid.SelectedItem as ListBoxItem;
    if(selected==null||changing)return;
    if(!Discard()){changing=true;grid.SelectedItem=grid.Items.Cast<ListBoxItem>().First(x=>(int)x.Tag==currentIndex);changing=false;return;}
    currentIndex=(int)selected.Tag;var v=rows[currentIndex].v;
    info.Text=v[0]+"   /   "+v[1]+"    ·    "+(v[2]=="bool"?"True 或 False":v[2]);info.ToolTip=info.Text;
    field.IsEnabled=save.IsEnabled=true;field.Text=v[3];pending=false;search.IsEnabled=true;
   };
   search.TextChanged+=(a,b)=>{page=0;fill();};fill();
  }
  static Grid Format(string[] v){
   var grid=new Grid();
   for(int j=0;j<3;j++){
    grid.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(j==0?0.78:j==1?1.7:1,GridUnitType.Star)});
    var t=Text(v[j==2?3:j],13,j==0?"#8ACDF9":j==1?"#EBF0F6":"#89DACC");
    t.TextTrimming=TextTrimming.CharacterEllipsis;t.TextWrapping=TextWrapping.NoWrap;Grid.SetColumn(t,j);grid.Children.Add(t);
   }
   return grid;
  }
  bool fitting;
  string[] outfit={"Armor_Default_Head","Armor_001_Upper","Armor_001_Lower"};
  string[] savedOutfit;
  MeshView wardrobeView;
  static string OutfitPath { get{return P.Combine(home,"outfit-preview.json");} }
  void OutfitMode(bool value){
   fitting=value;if(!value){wardrobeView=null;Find<Grid>("FitRoom").Children.Clear();}
   Find<Grid>("FitRoom").Visibility=value?Visibility.Visible:Visibility.Collapsed;
   Find<Grid>("StudioFiles").Visibility=value?Visibility.Collapsed:Visibility.Visible;
   Tabs();
  }
  void EditPiece(string path){
   if(!paths.Contains(path))return;
   file=null;OutfitMode(false);query.Clear();Filter();
   var row=((IEnumerable<Resource>)listBox.ItemsSource).First(x=>x.File==path);
   listBox.SelectedItem=row;listBox.ScrollIntoView(row);
  }
  sealed class OutfitItem {
   public string Id,Label,Path;
   public override string ToString(){return Label;}
  }
  Button ResourceExport(Func<string[]> selection,string text){
   var menu=new ContextMenu();
   var button=Btn(text,()=>{menu.IsOpen=true;});
   button.Padding=new Thickness(8,4,8,4);
   button.ToolTip="导出当前来源或已提交的完整资源包，同一包可能包含多个部位。";
   menu.PlacementTarget=button;menu.Placement=System.Windows.Controls.Primitives.PlacementMode.Bottom;
   Action<string,string,string> add=(mode,label,hint)=>{
    var item=new MenuItem{Header=label,ToolTip=hint};
    item.Click+=(s,e)=>Guard(()=>{
     if(pending){Show("请先提交或取消替换预览，再导出工作区资源。");return;}
     using(var picker=new System.Windows.Forms.FolderBrowserDialog{Description="选择输出位置，将新建独立文件夹，不覆盖已有文件。",ShowNewFolderButton=true}){
      if(picker.ShowDialog()!=System.Windows.Forms.DialogResult.OK)return;
      string dest=picker.SelectedPath;var ids=selection();
      Run(async()=>{
       Show("正在导出完整资源包…");
       var result=(D)await Send("resourceExport",new object[]{dest,mode,ids});
       var missing=Strings(result["missing"]);int skipped=Convert.ToInt32(result["skipped"]);
       Show("已导出 "+result["count"]+" 个文件"+(missing.Length>0?"  ·  无独立贴图 "+string.Join("、",missing):"")+(skipped>0?(mode=="physics"?"  ·  "+skipped+" 项待核对，详见清单":"  ·  跳过 "+skipped+" 张"):"")+"  ·  "+result["folder"]);
      });
     }
    });
    menu.Items.Add(item);
   };
   add("both","模型 + 贴图    .sbfres","保留原有名称与完整包，可成对拖回模型替换页");
   if(text!="导出 ▾"||file==null||P.GetFileName(file).StartsWith("Armor_"))add("physics","模型 + 贴图 + 物理依赖","按服装包的实际模型引用提取，附布料、辅助骨骼和引用清单。");
   add("model","仅模型    .sbfres","包含骨骼、网格和材质配置");
   add("texture","仅贴图    .Tex.sbfres","独立贴图包，可单独拖回模型替换页");
   menu.Items.Add(new Separator());
   add("edit","解压模型 + 贴图    .bfres","供外部工具编辑，替换时自动压缩");
   add("png","贴图图片    .png","按原分辨率导出支持的贴图首层，编辑后需重新封装");
   return button;
  }


  async Task OutfitRoom(bool original){
   var data=(object[])await Send("wardrobe",new object[]{root,original});
   var options=data.Cast<object[]>().Select(slot=>slot.Cast<D>().Select(x=>new OutfitItem{Id=(string)x["id"],Label=(string)x["label"],Path=(string)x["path"]}).ToArray()).ToArray();
   var room=Find<Grid>("FitRoom");room.Children.Clear();
   var rail=new DockPanel();var right=new DockPanel();var bar=new DockPanel();
   var shelf=new StackPanel();var tabs=new WrapPanel();
   Action clear=()=>shelf.Children.Clear();
   var preview=new MeshView();
   if(fitting&&wardrobeView!=null)preview.Match(wardrobeView);
   var controls=new ComboBox[3];var links=new Button[3];
   var choices=new StackPanel();
   var paint=new CheckBox{Content="贴图",Style=null,Foreground=ColorOf("#CDDEEB"),IsChecked=true,VerticalAlignment=VerticalAlignment.Center};
   var source=Btn(original?"回到当前来源":"对比原版",()=>Run(async()=>{try{await OutfitRoom(!original);}catch{OutfitMode(false);Welcome();throw;}}));
   var description=Text(original?"原版试穿":"当前搭配",16,"#E1EEFA");
   Put(bar,ResourceExport(()=>outfit,"导出搭配 ▾"),Dock.Right,6);Put(bar,Btn("复位",preview.Reset),Dock.Right,6);Put(bar,source,Dock.Right,8);Put(bar,paint,Dock.Right,10);Put(bar,description);
   Put(right,bar,Dock.Top,8);Put(right,Box(preview.surface,"#101923",1));
   D visible=null;
   Action redraw=()=>{
    if(visible!=null)preview.Draw(visible,null,paint.IsChecked==true,original?"原版":"试穿");
   };
   paint.Click+=(s,e)=>Guard(redraw);
   bool adjusting=false;
   Func<string[],Task> change=async ids=>{
    var selected=options.Select((slot,i)=>slot.FirstOrDefault(x=>x.Id==ids[i])).ToArray();
    if(selected.Any(x=>x==null))throw new Exception("当前来源缺少这套搭配的部分模型，已保留原选择。");
    D doc=(D)await Send("outfit",ids);
    visible=doc;redraw();
    adjusting=true;
    try{
     for(int i=0;i<3;i++){
      controls[i].SelectedItem=selected[i];controls[i].ToolTip=selected[i].Id;
      links[i].IsEnabled=paths.Contains(selected[i].Path);
      links[i].ToolTip=links[i].IsEnabled?"在模型替换页打开 "+selected[i].Path:"当前来源没有独立的可编辑文件";
     }
    }finally{adjusting=false;}
    outfit=(string[])ids.Clone();
    Show("左键旋转  ·  右键平移  ·  滚轮缩放  ·  试穿不会更改文件");
   };
   if(savedOutfit==null && File.Exists(OutfitPath)){
    try{var v=json.Deserialize<string[]>(File.ReadAllText(OutfitPath));if(v!=null&&v.Length==3)savedOutfit=v;}catch(Exception){}
   }
   Button recall=null;
   var remember=Btn("记住搭配",()=>{
    var tmp=OutfitPath+".tmp";File.WriteAllText(tmp,json.Serialize(outfit));
    if(File.Exists(OutfitPath))File.Replace(tmp,OutfitPath,null);else File.Move(tmp,OutfitPath);
    savedOutfit=(string[])outfit.Clone();recall.IsEnabled=true;Show("已记住这套搭配，可在其他来源中读取。");
   },true);
   recall=Btn("读取",()=>Run(()=>change(savedOutfit)));recall.IsEnabled=savedOutfit!=null;
   var actions=new DockPanel();Put(actions,recall,Dock.Right,6);Put(actions,remember);
   Put(rail,actions,Dock.Bottom,10);
   for(int i=0;i<3;i++){
    int index=i;
    var section=new DockPanel{Margin=new Thickness(0,0,0,5)};
    var edit=Btn("编辑",()=>EditPiece(((OutfitItem)controls[index].SelectedItem).Path));
    edit.Padding=new Thickness(8,3,8,3);edit.FontSize=12;links[i]=edit;
    var extract=ResourceExport(()=>new[]{outfit[index]},"导出");
    extract.Padding=new Thickness(6,3,6,3);extract.FontSize=12;
    Put(section,extract,Dock.Right,3);Put(section,edit,Dock.Right);Put(section,Text(new[]{"头饰与发型","上衣","下装"}[i]+"   "+options[i].Length,13,"#9CCBED"));
    choices.Children.Add(section);
    var combo=new ComboBox{ItemsSource=options[i],IsTextSearchEnabled=true,Padding=new Thickness(7,6,7,6),MaxDropDownHeight=310,Margin=new Thickness(0,0,0,12)};
    controls[i]=combo;choices.Children.Add(combo);
    combo.SelectionChanged+=(s,e)=>{
     if(adjusting||running||combo.SelectedItem==null)return;
     var next=(string[])outfit.Clone();next[index]=((OutfitItem)combo.SelectedItem).Id;
     Run(async()=>{try{await change(next);}catch{adjusting=true;combo.SelectedItem=options[index].FirstOrDefault(x=>x.Id==outfit[index]);adjusting=false;throw;}});
    };
   }
   Put(rail,new ScrollViewer{Content=choices,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled});
   var a=Box(rail,"#1D242D",14);var b=Box(right,"#1D242D",12);Grid.SetColumn(b,2);
   room.Children.Add(a);room.Children.Add(b);
   var previous=outfit;
   var valid=options.Select((slot,i)=>slot.Any(x=>x.Id==outfit[i])?outfit[i]:slot[0].Id).ToArray();
   await change(valid);
   wardrobeView=preview;
   OutfitMode(true);
   if(valid.Where((id,i)=>id!=previous[i]).Any())Show("有部件缺失，已使用该来源的首个可用部件。");
  }


  sealed class MeshView {
   public readonly Grid surface=new Grid{ClipToBounds=true};
   readonly Viewport3D view=new Viewport3D();
   readonly OrthographicCamera camera=new OrthographicCamera();
   readonly Model3DGroup scene=new Model3DGroup();
   readonly TextBlock caption=Text("",12,"#A6CDDF"),message=Text("",14,"#CFDFEE");
   double yaw,pitch,scale,panX,panY,span=1,fitX=1,fitY=1; Point3D center; Point last;
   public MeshView(){
    surface.Background=new RadialGradientBrush(Color.FromRgb(50,70,90),Color.FromRgb(14,23,34)){RadiusX=.78,RadiusY=.85};
    surface.Children.Add(view);view.Camera=camera;view.Children.Add(new ModelVisual3D{Content=scene});
    caption.Margin=new Thickness(10,7,10,7);caption.VerticalAlignment=VerticalAlignment.Bottom;
    caption.IsHitTestVisible=false;surface.Children.Add(caption);
    message.HorizontalAlignment=HorizontalAlignment.Center;message.Margin=new Thickness(20);surface.Children.Add(message);
    surface.Cursor=Cursors.Hand;
    surface.MouseLeftButtonDown+=(s,e)=>{last=e.GetPosition(surface);surface.CaptureMouse();e.Handled=true;};
    surface.MouseLeftButtonUp+=(s,e)=>surface.ReleaseMouseCapture();
    surface.MouseRightButtonDown+=(s,e)=>{last=e.GetPosition(surface);surface.CaptureMouse();e.Handled=true;};
    surface.MouseRightButtonUp+=(s,e)=>surface.ReleaseMouseCapture();
    surface.MouseMove+=(s,e)=>{
     if(surface.IsMouseCaptured&&e.RightButton==MouseButtonState.Pressed){
      Point at=e.GetPosition(surface);double step=camera.Width/Math.Max(1,surface.ActualWidth)/span;
      panX-=(at.X-last.X)*step;panY+=(at.Y-last.Y)*step;last=at;Aim();return;
     }
     if(!surface.IsMouseCaptured||e.LeftButton!=MouseButtonState.Pressed)return;
     Point p=e.GetPosition(surface);yaw-=(p.X-last.X)*.011;pitch=Math.Max(-1.54,Math.Min(1.54,pitch+(p.Y-last.Y)*.011));last=p;Aim();
    };
    surface.MouseWheel+=(s,e)=>{scale=Math.Max(.25,Math.Min(12,scale*Math.Pow(1.15,e.Delta/120.0)));Aim();e.Handled=true;};
    surface.SizeChanged+=(s,e)=>Aim();Reset();
   }
   public void Match(MeshView v){yaw=v.yaw;pitch=v.pitch;scale=v.scale;panX=v.panX;panY=v.panY;Aim();}
   public void Reset(){yaw=.32;pitch=.13;scale=1;panX=panY=0;Aim();}
   void Aim(){
    var dir=new Vector3D(Math.Sin(yaw)*Math.Cos(pitch),Math.Sin(pitch),Math.Cos(yaw)*Math.Cos(pitch));
    var right=new Vector3D(Math.Cos(yaw),0,-Math.Sin(yaw));
    camera.Position=center+(dir*3+right*panX+Vector3D.CrossProduct(dir,right)*panY)*span;camera.LookDirection=-dir;camera.UpDirection=new Vector3D(0,1,0);
    camera.NearPlaneDistance=.001*span;camera.FarPlaneDistance=8*span;
    camera.Width=1.23*Math.Max(fitX,fitY*surface.ActualWidth/Math.Max(1,surface.ActualHeight))/scale;
   }
   System.Windows.Threading.DispatcherTimer playback;
   public void Play(D data){
    var raw=Convert.FromBase64String((string)data["motion"]);int frames=(int)data["frames"];
    double duration=Math.Max(.1,Convert.ToDouble(data["duration"]));
    var models=scene.Children.OfType<GeometryModel3D>().ToArray();
    int stride=models.Sum(m=>((MeshGeometry3D)m.Geometry).Positions.Count)*12;
    if(frames<2||stride*frames!=raw.Length)throw new InvalidDataException("动作与模型顶点不一致");
    for(int i=0;i<raw.Length;i+=4)if(!(Math.Abs(BitConverter.ToSingle(raw,i))<1e7))throw new InvalidDataException("动作坐标异常");
    var parts=models.Select(m=>{var copy=m.Clone();scene.Children[scene.Children.IndexOf(m)]=copy;return (MeshGeometry3D)copy.Geometry;}).ToArray();
    var clock=Stopwatch.StartNew();int last=-1;
    playback=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(33)};
    playback.Tick+=(sender,ev)=>{
     if(!surface.IsVisible){playback.Stop();return;}
     int frame=(int)(clock.Elapsed.TotalSeconds%duration/duration*frames);
     if(frame==last||frame>=frames)return;last=frame;
     using(var r=new BinaryReader(new MemoryStream(raw,frame*stride,stride))){
      foreach(var geo in parts){
       int n=geo.Positions.Count;var pts=new Point3DCollection(n);
       for(int i=0;i<n;i++)pts.Add(new Point3D(r.ReadSingle(),r.ReadSingle(),r.ReadSingle()));
       pts.Freeze();geo.Positions=pts;
      }
     }
    };playback.Start();
   }

   public void Draw(D doc,string key,bool paint,string label){
    if(playback!=null)playback.Stop();
    scene.Children.Clear();caption.Text="";message.Text="";
    if(doc.ContainsKey("warning")){message.Text=(string)doc["warning"];return;}
    scene.Children.Add(new AmbientLight(Color.FromRgb(144,149,160)));
    scene.Children.Add(new DirectionalLight(Color.FromRgb(150,148,141),new Vector3D(.4,-.8,-.8)));
    scene.Children.Add(new DirectionalLight(Color.FromRgb(65,90,120),new Vector3D(-.7,-.3,.8)));
    var brushes=new Dictionary<string,Brush>();
    if(paint)foreach(var pair in (D)doc["textures"]){
     var im=new BitmapImage();
     using(var stream=new MemoryStream(Convert.FromBase64String((string)pair.Value))){
      im.BeginInit();im.CacheOption=BitmapCacheOption.OnLoad;im.StreamSource=stream;im.EndInit();im.Freeze();
     }
     var brush=new ImageBrush(im){TileMode=TileMode.Tile,ViewportUnits=BrushMappingMode.Absolute,Viewport=new Rect(0,0,1,1)};
     brush.Freeze();brushes.Add(pair.Key,brush);
    }
    int count=0,painted=0,parts=0;
    using(var input=new BinaryReader(new MemoryStream(Convert.FromBase64String((string)doc["mesh"])))){
     foreach(D row in (object[])doc["rows"]){
      int n=(int)row["n"],v=(int)row["v"];
      if(key!=null&&key!=(string)row["model"]){input.BaseStream.Position+=v*20+n*4;continue;}
      var pos=new Point3DCollection(v);var uv=new PointCollection(v);var faces=new Int32Collection(n);
      for(int i=0;i<v;i++){
       float x=input.ReadSingle(),y=input.ReadSingle(),z=input.ReadSingle(),u=input.ReadSingle(),t=input.ReadSingle();
       if(!(Math.Abs(x)+Math.Abs(y)+Math.Abs(z)+Math.Abs(u)+Math.Abs(t)<1e8))throw new InvalidDataException("模型坐标异常");
       pos.Add(new Point3D(x,y,z));uv.Add(new Point(u,t));
      }
      for(int i=0;i<n;i++)faces.Add(input.ReadInt32());
      var geo=new MeshGeometry3D{Positions=pos,TriangleIndices=faces,TextureCoordinates=uv};geo.Freeze();
      Brush fill;
      if(brushes.TryGetValue((string)row["tex"],out fill))painted++;
      else fill=ColorOf("#ACC4D5");
      var mat=new DiffuseMaterial(fill);
      var shape=new GeometryModel3D(geo,mat){BackMaterial=mat};shape.Freeze();scene.Children.Add(shape);
      count+=n/3;parts++;
     }
    }
    if(parts==0){message.Text="所选模型没有可显示的网格";return;}
    var b=scene.Bounds;center=new Point3D(b.X+b.SizeX/2,b.Y+b.SizeY/2,b.Z+b.SizeZ/2);
    span=Math.Max(.00001,Math.Max(b.SizeY,Math.Sqrt(b.SizeX*b.SizeX+b.SizeZ*b.SizeZ)));
    caption.Text=label+"   ·   "+count.ToString("N0")+" 三角面   ·   "+(painted>0?"贴图 "+painted+"/"+parts:"灰模")+
      ((int)doc["skipped"]>0?"   ·   部分网格未显示":"");
    fitX=Math.Max(.00001,Math.Sqrt(b.SizeX*b.SizeX+b.SizeZ*b.SizeZ));
    fitY=Math.Max(.00001,b.SizeY+.13*b.SizeZ);
    Aim();
   }
  }
  async Task Model(string[] keys){
   var shelf=new StackPanel();var tabs=new WrapPanel();
   Action clear=()=>shelf.Children.Clear();
   var preview=new MeshView();
   var top=new DockPanel();var bottom=new DockPanel();
   var pick=new ComboBox{ItemsSource=new[]{"全部模型  ·  "+keys.Length}.Concat(keys).ToArray(),SelectedIndex=0,MinWidth=40,Padding=new Thickness(6,4,6,4)};
   var tex=new CheckBox{Style=null,Foreground=ColorOf("#C6D6E5"),Content="同步替换贴图",ToolTip="提交时同时替换同目录的 .Tex.sbfres",VerticalAlignment=VerticalAlignment.Center};
   var paint=new CheckBox{Style=null,Foreground=ColorOf("#C6D6E5"),Content="贴图",IsChecked=true,ToolTip="显示基础颜色贴图",VerticalAlignment=VerticalAlignment.Center};
   string candidate=null;
   D current=null,next=null;
   bool after=false;
   Button compare=null,commit=null,cancel=null;
   Action draw=()=>{
    bool textureOnly=candidate!=null&&P.GetFileNameWithoutExtension(candidate).EndsWith(".Tex",StringComparison.OrdinalIgnoreCase);
    tex.IsEnabled=!textureOnly&&(next==null||!next.ContainsKey("token"));
    tex.Content=textureOnly?"仅替换贴图":"同步替换贴图";
    compare.Content=after?"看原件":"看替换件";
    compare.Visibility=cancel.Visibility=next==null?Visibility.Collapsed:Visibility.Visible;
    compare.IsEnabled=next!=null;
    commit.IsEnabled=next!=null&&after&&!next.ContainsKey("warning");
    pick.ToolTip=pick.SelectedItem;
    preview.Draw(after?next:current,pick.SelectedIndex<=0?null:keys[pick.SelectedIndex-1],paint.IsChecked==true,after?"替换预览":"工作区");
    Show(candidate==null?"左键旋转  ·  右键平移  ·  滚轮缩放  ·  拖入模型、独立贴图包或成对文件":"待提交  ·  "+candidate);
   };
   Action<string> load=path=>Run(async()=>{
    D result=(D)await Send("preview",new object[]{path,tex.IsChecked==true});
    candidate=path;next=result;after=true;pending=true;draw();
   });
   cancel=Btn("取消",()=>{candidate=null;next=null;pending=false;after=false;draw();});
   compare=Btn("看原件",()=>{after=!after;draw();});
   commit=Btn("提交替换",()=>Run(async()=>{
    if(next.ContainsKey("check")&&!Confirm((string)next["check"]+"\n请确认物理引用和骨架适配。继续提交？"))return;
    if(next.ContainsKey("token"))await Send("commitLab",next["token"]);else await Send("model",new object[]{candidate,tex.IsChecked==true,next["fingerprint"]});
    clear();current=(D)await Send("preview",new object[]{null,false});candidate=null;next=null;after=false;draw();Show("已提交到工作区，可撤销或导出 ZIP。");
   }),true);
   var choose=Btn("选择文件…",()=>{
    var dlg=new Microsoft.Win32.OpenFileDialog{Filter="Switch 模型或贴图包|*.sbfres;*.bfres"};
    if(dlg.ShowDialog(win)==true)load(dlg.FileName);
   });
   tex.Click+=(s,e)=>{
    if(candidate==null)return;
    var path=candidate;candidate=null;after=false;next=null;pending=false;draw();load(path);
   };
   paint.Click+=(s,e)=>Guard(draw);
   pick.SelectionChanged+=(s,e)=>{preview.Reset();Guard(draw);};
   Put(top,ResourceExport(()=>null,"导出 ▾"),Dock.Right,6);Put(top,cancel,Dock.Right,6);Put(top,Btn("复位",preview.Reset),Dock.Right,6);Put(top,paint,Dock.Right,6);Put(top,pick);
   foreach(var b in new[]{commit,choose,compare})b.Padding=new Thickness(9,6,9,6);
   Put(bottom,commit,Dock.Right,6);Put(bottom,choose,Dock.Right,6);Put(bottom,compare,Dock.Right,6);Put(bottom,tex);
   var area=Box(preview.surface,"#101923",1);area.AllowDrop=true;
   area.DragOver+=(a,b)=>{b.Effects=b.Data.GetDataPresent(DataFormats.FileDrop)?DragDropEffects.Copy:DragDropEffects.None;b.Handled=true;};
   area.Drop+=(a,b)=>{
    var files=b.Data.GetData(DataFormats.FileDrop) as string[];
    if(files==null||files.Length<1||files.Length>2||files.Any(f=>!System.Text.RegularExpressions.Regex.IsMatch(f,@"(?i)\.s?bfres$"))){Show("请拖入模型或 .Tex 贴图包，PNG 请在材质与贴图中导入。");return;}
    if(files.Length==1){load(files[0]);return;}
    var model=files.FirstOrDefault(f=>!P.GetFileNameWithoutExtension(f).EndsWith(".Tex",StringComparison.OrdinalIgnoreCase));
    if(model==null||!files.Contains(P.Combine(P.GetDirectoryName(model),P.GetFileNameWithoutExtension(model)+".Tex"+P.GetExtension(model)),StringComparer.OrdinalIgnoreCase)){
     Show("请拖入同目录、同名且格式一致的模型和贴图包。");return;
    }
    candidate=null;next=null;pending=false;after=false;tex.IsChecked=true;draw();load(model);
   };

   Func<ComboBox> combo=()=>new ComboBox{MinWidth=56,Padding=new Thickness(5),VerticalContentAlignment=VerticalAlignment.Center};
   Action<string,object> stage=(op,arg)=>Run(async()=>{
    if(next!=null){Show("请先提交或取消已有预览。");return;}
    var res=(D)await Send(op,arg);
    candidate=null;next=res;pending=true;after=true;paint.IsChecked=true;pick.SelectedIndex=0;draw();
    Show(op=="colorEdit"?"色彩为底图乘色示意，游戏着色器效果可能不同。":"贴图已校验，可对比原件后提交。");
   });
   tabs.Children.Add(Btn("材质与贴图",()=>{
    clear();if(current==null||!current.ContainsKey("mats")){Show("当前资源没有可用材质。");return;}
    var mats=((object[])current["mats"]).Cast<D>().ToArray();
    var m=combo();var channel=combo();var map=combo();var first=new DockPanel();var second=new DockPanel{Margin=new Thickness(0,6,0,0)};
    var sample=new Image{Width=76,Height=76,Stretch=Stretch.Uniform};var tile=Box(sample,"#263748",3);
    var main=new DockPanel();Put(main,tile,Dock.Right,8);var stack=new StackPanel();Put(main,stack);shelf.Children.Add(main);stack.Children.Add(first);stack.Children.Add(second);
    var rgba=Enumerable.Range(0,4).Select(i=>new TextBox{Width=46,TextAlignment=TextAlignment.Center,VerticalContentAlignment=VerticalAlignment.Center,ToolTip="RGBA"[i]+"   0 – 1",Padding=new Thickness(2)}).ToArray();
    Func<double[]> values=()=>rgba.Select(t=>double.Parse(t.Text,System.Globalization.CultureInfo.InvariantCulture)).ToArray();
    var swatch=new Border{Width=20,CornerRadius=new CornerRadius(4)};
    foreach(var field in rgba)field.TextChanged+=(sender,ev)=>{try{var val=values().Select(x=>checked((byte)Math.Round(x*255))).ToArray();swatch.Background=new SolidColorBrush(Color.FromArgb(val[3],val[0],val[1],val[2]));}catch{swatch.Background=null;}};
    var tint=Btn("试色",()=>{if(channel.SelectedIndex>=0)stage("colorEdit",new object[]{m.SelectedIndex,channel.SelectedItem,values()});});
    var import=Btn("导入 PNG",()=>{
     if(map.SelectedIndex<0)return;
     var f=new Microsoft.Win32.OpenFileDialog{Filter="同尺寸贴图|*.png"};
     if(f.ShowDialog(win)==true)stage("pngEdit",new object[]{map.SelectedItem,f.FileName});
    });
    Put(first,import,Dock.Right,5);map.Width=158;Put(first,map,Dock.Right,5);Put(first,m);
    Put(second,tint,Dock.Right,5);Put(second,swatch,Dock.Right,5);foreach(var field in rgba.Reverse())Put(second,field,Dock.Right,3);Put(second,channel);
    channel.SelectionChanged+=(sender,ev)=>{
     tint.IsEnabled=channel.SelectedIndex>=0;
     var nums=tint.IsEnabled?(object[])((D)mats[m.SelectedIndex]["values"])[(string)channel.SelectedItem]:null;
     for(int i=0;i<4;i++)rgba[i].Text=nums==null?"":Convert.ToString(nums[i],System.Globalization.CultureInfo.InvariantCulture);
    };
    map.SelectionChanged+=(sender,ev)=>{
     sample.Source=null;import.IsEnabled=map.SelectedIndex>=0;object png;
     if(import.IsEnabled&&((D)current["textures"]).TryGetValue((string)map.SelectedItem,out png)){
      var image=new BitmapImage();using(var stream=new MemoryStream(Convert.FromBase64String((string)png))){
       image.BeginInit();image.CacheOption=BitmapCacheOption.OnLoad;image.StreamSource=stream;image.EndInit();sample.Source=image;}
     }
    };
    m.SelectionChanged+=(sender,ev)=>{
     if(m.SelectedIndex<0)return;var mat=mats[m.SelectedIndex];channel.ItemsSource=((D)mat["values"]).Keys.ToArray();channel.SelectedIndex=0;
     map.ItemsSource=Strings(mat["refs"]).Distinct().ToArray();map.SelectedIndex=0;
     tint.IsEnabled=channel.SelectedIndex>=0;import.IsEnabled=map.SelectedIndex>=0;
     Show("RGBA 取值 0 到 1   ·   同尺寸 BC1 / BC3 PNG   ·   提交后可撤销");
    };
    m.ItemsSource=mats.Select(x=>x["model"]+" / "+x["name"]).ToArray();m.SelectedIndex=0;
   }));
   tabs.Children.Add(Btn("骨骼与物理",()=>Run(async()=>{
    clear();var report=new TextBox{Height=115,IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
    shelf.Children.Add(report);
    report.Text=next!=null&&next.ContainsKey("check")?(string)next["check"]:current.ContainsKey("rigs")?string.Join("\n",((D)current["rigs"]).Select(x=>x.Key+"   ·   "+((object[])x.Value).Length+" 根骨骼")):"未识别骨架";
    report.Text+="\n"+(string)await Send("physicsCheck",null);Show("引用来自当前工作区，未模拟布料碰撞。");
   })));
   tabs.Children.Add(Btn("动作预览",()=>{
    clear();var bar=new DockPanel();shelf.Children.Add(bar);var clips=combo();clips.IsEditable=true;
    string source=null;
    Action<string> listClips=path=>Run(async()=>{
     var names=Strings(await Send("motion",new object[]{"",path}));source=path;clips.ItemsSource=names;clips.SelectedIndex=0;Show(names.Length+" 个动作   ·   输入名称可定位动作");
    });
    Put(bar,Btn("停止",draw),Dock.Right,4);
    Put(bar,Btn("播放",()=>Run(async()=>{
     if(next!=null||clips.SelectedIndex<0){Show("请先结束替换预览并选择动作。");return;}
     var data=(D)await Send("motion",new object[]{clips.SelectedItem,source});
     pick.SelectedIndex=0;draw();preview.Play(data);Show("匹配 "+data["matches"]+" 根骨骼   ·   "+data["frames"]+" 帧采样");
    })),Dock.Right,4);
    Put(bar,Btn("动作文件…",()=>{var f=new Microsoft.Win32.OpenFileDialog{Filter="骨骼动作|*.sbfres;*.bfres"};if(f.ShowDialog(win)==true)listClips(f.FileName);}),Dock.Right,4);
    Put(bar,clips);listClips(null);
   }));
   tabs.Children.Add(Btn("收起",()=>{clear();draw();}));
   foreach(Button b in tabs.Children){b.Margin=new Thickness(0,0,6,0);b.Padding=new Thickness(10,5,10,5);}
   Put(panel,top,Dock.Top,8);Put(panel,tabs,Dock.Top,6);Put(panel,shelf,Dock.Top,6);Put(panel,bottom,Dock.Bottom,8);Put(panel,area);

   current=(D)await Send("preview",new object[]{null,false});draw();
  }

  void Terrain(DockPanel d,byte[] bytes){
   var scene=new HeightView(bytes);
   var tools=new StackPanel{Width=134,Margin=new Thickness(12,0,0,0)};
   Put(d,new ScrollViewer{Content=tools,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled},Dock.Right);
   Put(d,scene);
   var toggle=new Button{Content="切换俯视",Padding=new Thickness(13,7,13,7)};
   toggle.Click+=(a,b)=>{scene.Top=!scene.Top;scene.Reset();toggle.Content=scene.Top?"返回三维":"切换俯视";};
   tools.Children.Add(toggle);
   var reset=Btn("复位视角",scene.Reset);
   reset.Margin=new Thickness(0,5,0,8);tools.Children.Add(reset);
   Action<string,int,int,int,Action<int>> slider=(title,min,max,initial,change)=>{
    var label=Text(title+initial);tools.Children.Add(label);
    var bar=new Slider{Minimum=min,Maximum=max,Value=initial,IsSnapToTickEnabled=true,Margin=new Thickness(0,4,0,7)};
    bar.ValueChanged+=(a,b)=>{int value=(int)bar.Value;label.Text=title+value;change(value);};
    tools.Children.Add(bar);
   };
   slider("起伏显示 %   ",10,250,100,v=>scene.Scale(v));
   slider("笔刷半径   ",1,96,10,v=>scene.Radius=v);
   slider("高度增量   ",-1024,1024,64,v=>scene.Strength=v);
   scene.Edited=()=>pending=scene.Changed();
   tools.Children.Add(Btn("撤销笔画",scene.Undo));
   var submit=Btn("提交图块",()=>{if(!pending){Show("请先在地形上绘制。");return;}Run(async()=>{
    Buffer.BlockCopy(scene.H,0,bytes,0,bytes.Length);
    await Send("tile",Convert.ToBase64String(bytes));scene.Saved();
   });},true);
   submit.Margin=new Thickness(0,6,0,0);tools.Children.Add(submit);
   Show("左键绘制  ·  右键旋转  ·  滚轮缩放  ·  中键平移  ·  起伏显示不改变导出高度");
  }

  sealed class HeightView:Grid {
   public ushort[] H=new ushort[65536];
   ushort[] saved;
   readonly List<ushort[]> history=new List<ushort[]>();
   readonly Viewport3D viewport=new Viewport3D();
   readonly OrthographicCamera camera=new OrthographicCamera();
   readonly Model3DGroup surfaces=new Model3DGroup();
   readonly WriteableBitmap texture=new WriteableBitmap(256,256,96,96,PixelFormats.Bgr32,null);
   readonly int[] colors=new int[65536],pixels=new int[65536];
   readonly TextBlock info=Text("",12,"#D2EBF8");
   readonly GeometryModel3D land=new GeometryModel3D();
   readonly GeometryModel3D skirt=new GeometryModel3D();
   readonly Int32Collection triangles=new Int32Collection(255*255*6);
   readonly PointCollection uv=new PointCollection(65536);
   readonly List<int> rim=new List<int>();
   readonly Int32Collection edges=new Int32Collection();
   readonly int low,span;
   double center;
   double angle,elevation,zoom,scale=1,dx,dy;
   Point prev;
   int drag,px=-1,py=-1;
   public bool Top;
   public int Radius=10,Strength=64;
   public Action Edited;
   public HeightView(byte[] bytes){
    Buffer.BlockCopy(bytes,0,H,0,bytes.Length);
    low=H.Min();span=Math.Max(1024,H.Max()-low);center=(H.Max()+low)/2.0;Saved();
    ClipToBounds=true;
    Background=new LinearGradientBrush(Color.FromRgb(30,48,65),Color.FromRgb(12,20,29),90);
    Children.Add(viewport);viewport.Camera=camera;
    camera.NearPlaneDistance=1;camera.FarPlaneDistance=12000;
    surfaces.Children.Add(new AmbientLight(Color.FromRgb(144,153,163)));
    surfaces.Children.Add(new DirectionalLight(Color.FromRgb(148,143,128),new Vector3D(0.65,-1,0.45)));
    var material=new DiffuseMaterial(new ImageBrush(texture){Stretch=Stretch.Fill});
    land.Material=material;land.BackMaterial=material;
    var stone=new DiffuseMaterial(ColorOf("#375066"));skirt.Material=stone;skirt.BackMaterial=stone;
    surfaces.Children.Add(land);surfaces.Children.Add(skirt);
    viewport.Children.Add(new ModelVisual3D{Content=surfaces});
    for(int k=0;k<H.Length;k++){
     int x=k%256,z=k/256;uv.Add(new Point((x+.5)/256,(z+.5)/256));
     if(x==255||z==255)continue;
     triangles.Add(k);triangles.Add(k+256);triangles.Add(k+1);
     triangles.Add(k+1);triangles.Add(k+256);triangles.Add(k+257);
    }
    triangles.Freeze();uv.Freeze();
    for(int i=0;i<255;i++)rim.Add(i);
    for(int i=0;i<255;i++)rim.Add(i*256+255);
    for(int i=255;i>0;i--)rim.Add(65280+i);
    for(int i=255;i>0;i--)rim.Add(i*256);
    rim.Add(0);
    for(int k=0;k<rim.Count*2-2;k+=2){
     edges.Add(k);edges.Add(k+2);edges.Add(k+1);
     edges.Add(k+1);edges.Add(k+2);edges.Add(k+3);
    }
    edges.Freeze();
    var badge=Box(info,"#C0111B25",6);
    badge.HorizontalAlignment=HorizontalAlignment.Left;badge.VerticalAlignment=VerticalAlignment.Bottom;
    badge.Margin=new Thickness(9);badge.IsHitTestVisible=false;Children.Add(badge);
    var surface=new Border{Background=Brushes.Transparent};Children.Add(surface);
    surface.MouseDown+=(s,e)=>{
     if(drag!=0)return;
     prev=e.GetPosition(this);
     if(e.ChangedButton==MouseButton.Left){
      Point? hit=Pick(prev);if(!hit.HasValue)return;
      drag=1;BeginStroke(hit.Value);
     }else if(e.ChangedButton==MouseButton.Right&&!Top)drag=2;
     else if(e.ChangedButton==MouseButton.Middle)drag=3;
     else return;
     surface.CaptureMouse();e.Handled=true;
    };
    surface.MouseMove+=(s,e)=>{
     Point pos=e.GetPosition(this);Vector move=pos-prev;prev=pos;
     if(drag==2){angle-=move.X*.012;elevation=Math.Max(.18,Math.Min(1.53,elevation+move.Y*.009));Camera();return;}
     if(drag==3){dx+=move.X;dy+=move.Y;Camera();return;}
     Point? hit=Pick(pos);
     if(hit.HasValue)Mark(hit.Value,drag==1);else ClearBrush();
    };
    surface.MouseUp+=(s,e)=>{if(drag!=0){drag=0;surface.ReleaseMouseCapture();}};
    surface.LostMouseCapture+=(s,e)=>drag=0;
    surface.MouseLeave+=(s,e)=>{if(drag==0)ClearBrush();};
    surface.MouseWheel+=(s,e)=>{
     double old=zoom;zoom=Math.Min(6,Math.Max(.5,zoom*Math.Pow(1.13,e.Delta/120.0)));
     var p=e.GetPosition(this);
     dx+=(p.X-ActualWidth/2-dx)*(1-zoom/old);
     dy+=(p.Y-ActualHeight/2-dy)*(1-zoom/old);
     Camera();e.Handled=true;
    };
    SizeChanged+=(s,e)=>Camera();
    Rebuild();Reset();
   }
   public void Saved(){saved=(ushort[])H.Clone();history.Clear();}
   public bool Changed(){return !H.SequenceEqual(saved);}
   public void Undo(){
    if(history.Count==0)return;
    H=history.Last();history.RemoveAt(history.Count-1);Rebuild();ClearBrush();Edited();
   }
   public void Scale(int percent){scale=percent/100.0;Rebuild();Camera();}
   public void Reset(){angle=.58;elevation=.70;zoom=1;dx=dy=0;Camera();}
   void Camera(){
    if(ActualWidth<1||ActualHeight<1)return;
    var back=Top?new Vector3D(0,1,0):new Vector3D(Math.Sin(angle)*Math.Cos(elevation),Math.Sin(elevation),Math.Cos(angle)*Math.Cos(elevation));
    var right=Top?new Vector3D(1,0,0):new Vector3D(Math.Cos(angle),0,-Math.Sin(angle));
    var up=Vector3D.CrossProduct(back,right);
    double width=Top?266:375;
    double size=Math.Max(width,(Top?266:Math.Sin(elevation)*361+Math.Cos(elevation)*(74*scale+16))*ActualWidth/ActualHeight)/zoom;
    camera.Width=size;camera.UpDirection=up;camera.LookDirection=-back;
    camera.Position=new Point3D(127.5,0,127.5)+back*5500+(up*dy-right*dx)*(size/ActualWidth);
    ClearBrush();
   }
   void ClearBrush(){
    if(px>=0)texture.WritePixels(new Int32Rect(0,0,256,256),colors,1024,0);
    px=py=-1;
    info.Text=(Top?"俯视":"三维")+"   ·   "+zoom.ToString("0.0")+"×    256 × 256";
   }
   static int Mix(int a,int b,double t){
    int result=0;
    for(int k=0;k<24;k+=8)result|=(int)(((a>>k)&255)*(1-t)+((b>>k)&255)*t)<<k;
    return result;
   }
   void Rebuild(){
    var points=new Point3DCollection(H.Length);
    var palette=new[]{0x193E5A,0x236B78,0x448F84,0x84AF80,0xB7BC87,0xD2BB90,0xF4E8CA};
    double floor=double.MaxValue;
    for(int k=0;k<H.Length;k++){
     double v=(H[k]-low)/(double)span;
     double height=(H[k]-center)*70*scale/span;
     floor=Math.Min(floor,height);
     points.Add(new Point3D(k%256,height,k/256));
     double t=Math.Max(0,Math.Min(6,v*6));int i=Math.Min(5,(int)t);
     colors[k]=Mix(palette[i],palette[i+1],t-i);
    }
    var sides=new Point3DCollection();
    foreach(int k in rim){
     var p=points[k];sides.Add(p);sides.Add(new Point3D(p.X,floor-9,p.Z));
    }
    var ground=new MeshGeometry3D{Positions=points,TriangleIndices=triangles,TextureCoordinates=uv};ground.Freeze();
    var side=new MeshGeometry3D{Positions=sides,TriangleIndices=edges};side.Freeze();
    land.Geometry=ground;skirt.Geometry=side;
    texture.WritePixels(new Int32Rect(0,0,256,256),colors,1024,0);
   }
   public Point? Pick(Point pos){
    // Use the nearest visible triangle, excluding the vertical cut faces.
    var hit=VisualTreeHelper.HitTest(viewport,pos) as RayMeshGeometry3DHitTestResult;
    if(hit==null||hit.ModelHit!=land)return null;
    var p=hit.PointHit;
    return new Point(Math.Max(0,Math.Min(255,Math.Round(p.X))),Math.Max(0,Math.Min(255,Math.Round(p.Z))));
   }
   public void BeginStroke(Point hit){
    history.Add((ushort[])H.Clone());if(history.Count>12)history.RemoveAt(0);
    px=py=-1;Mark(hit,true);
   }
   public void Mark(Point hit,bool paint){
    int x=(int)hit.X,y=(int)hit.Y,r=Radius;
    if(x==px&&y==py)return;
    px=x;py=y;
    if(paint){
     for(int j=Math.Max(0,y-r);j<=Math.Min(255,y+r);j++)
      for(int i=Math.Max(0,x-r);i<=Math.Min(255,x+r);i++){
       int k=j*256+i;double w=Math.Max(0,1-Math.Sqrt((i-x)*(i-x)+(j-y)*(j-y))/r);
       H[k]=(ushort)Math.Max(0,Math.Min(65535,H[k]+Math.Round(Strength*w)));
      }
     Rebuild();Edited();
    }
    Array.Copy(colors,pixels,colors.Length);
    for(int j=Math.Max(0,y-r-1);j<=Math.Min(255,y+r+1);j++)
     for(int i=Math.Max(0,x-r-1);i<=Math.Min(255,x+r+1);i++){
      int k=j*256+i;double dist=Math.Sqrt((i-x)*(i-x)+(j-y)*(j-y));
      if(Math.Abs(dist-r)<.85||dist<1)pixels[k]=0xffffff;
      else if(dist<r)pixels[k]=Mix(colors[k],Strength<0?0xff935b:0x79ecff,.35);
     }
    texture.WritePixels(new Int32Rect(0,0,256,256),pixels,1024,0);
    info.Text="X "+x+"    Z "+y+"    高度 "+H[y*256+x];
   }
  }
 }
}

