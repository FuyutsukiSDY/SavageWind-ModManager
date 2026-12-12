using System;
using System.IO;
using System.Net;
using System.Linq;
using System.Text;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Web.Script.Serialization;
using D=System.Collections.Generic.Dictionary<string,object>;
using P=System.IO.Path;
partial class Manager {
 static TextBox Entry(string text,double width){
    return new TextBox{Text=text,Width=width,Background=ColorOf("#16191E"),Foreground=Brushes.White,BorderBrush=ColorOf("#43525F"),CaretBrush=Brushes.White,Padding=new Thickness(9,6,9,6),VerticalContentAlignment=VerticalAlignment.Center};
 }
 static TextBlock Note(string value){
    return new TextBlock{Text=value,Foreground=ColorOf("#ADC4D6"),Margin=new Thickness(3,9,5,10),TextWrapping=TextWrapping.Wrap};
 }
 static void MakePane(StackPanel panel){
    panel.Children.Add(Note("将散装资源封装为 BNP，自动识别 Switch 和 Wii U。请只放入修改过的资源，目录下的文件都会打包，不生成参数差分日志。"));
    Section(panel,"模组信息");
    var name=Entry("",340);var ver=Entry("1.0.0",340);var author=Entry("",340);var desc=Entry("",340);
    desc.TextWrapping=TextWrapping.Wrap;desc.AcceptsReturn=true;desc.Height=64;desc.VerticalScrollBarVisibility=ScrollBarVisibility.Auto;
    Row(panel,"模组名称",name);Row(panel,"作者",author);Row(panel,"版本",ver);Row(panel,"简介",desc);
    Section(panel,"资源目录");
    var path=Entry("",340);var pick=ToolBtn("浏览…");Row(panel,"选择目录或粘贴路径",path);
    Row(panel,"支持标题 ID、romfs、aoc1、content、aoc/0010。请勿选择完整游戏目录。",pick);
    pick.Click+=(s,e)=>{using(var dlg=new System.Windows.Forms.FolderBrowserDialog{ShowNewFolderButton=false}){
       if(dlg.ShowDialog()==System.Windows.Forms.DialogResult.OK){path.Text=dlg.SelectedPath;if(name.Text.Trim()=="")name.Text=P.GetFileName(path.Text);}}};
    var start=ToolBtn("制作并保存 BNP");start.Background=ColorOf("#0877BE");start.Padding=new Thickness(18,9,18,9);
    start.HorizontalAlignment=HorizontalAlignment.Left;panel.Children.Add(start);var msg=Note("");panel.Children.Add(msg);
    start.Click+=async(s,e)=>{
      string job=null;
      try{
        if(!Directory.Exists(path.Text.Trim())||name.Text.Trim()==""||ver.Text.Trim()=="")throw new Exception("请填写名称、版本和有效的资源目录。");
        var dialog=new Microsoft.Win32.SaveFileDialog{Filter="BNP 模组|*.bnp",DefaultExt=".bnp",FileName=String.Join("_",name.Text.Split(P.GetInvalidFileNameChars()))+".bnp"};
        if(dialog.ShowDialog(win)!=true)return;
        start.IsEnabled=false;msg.Text="正在打包并检查压缩文件…";
        job=P.GetTempFileName();File.WriteAllText(job,new JavaScriptSerializer().Serialize(new[]{path.Text.Trim(),dialog.FileName,name.Text.Trim(),author.Text.Trim(),ver.Text.Trim(),desc.Text}));
        var si=new ProcessStartInfo(P.Combine(home,"gameplay","makebnp.exe"),Quote(job)){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8};
        using(var proc=Process.Start(si)){string result=await proc.StandardOutput.ReadToEndAsync();await Task.Run(()=>proc.WaitForExit());
        msg.Text=(proc.ExitCode==0?"制作完成 · "+dialog.FileName+"\n":"制作失败 · ")+result.Trim();}
      }catch(Exception ex){msg.Text=ex.Message;}finally{start.IsEnabled=true;if(job!=null)try{File.Delete(job);}catch(IOException){}}
    };
 }
 // GameBanana v11 endpoints and platform IDs follow ustruct/SWMM, app/src/ui/browser.rs.
 const string Banana="https://gamebanana.com/apiv11/";
 static string SearchUrl(int game,string words,int sort,int page){
    string args="_nPage="+page+"&_nPerpage=15",q=Uri.EscapeDataString(words);
    if(sort==1||sort==0&&words=="")return Banana+"Mod/Index?"+args+"&_aFilters%5BGeneric_Game%5D="+game+"&_sSort=Generic_Most"+(sort==1?"Downloaded":"Liked")+(words==""?"":"&_aFilters%5BGeneric_Name%5D=contains,"+q);
    if(words=="")return Banana+"Game/"+game+"/Subfeed?"+args+"&_sSort="+(sort==2?"new":"updated")+"&_csvModelInclusions=Mod";
    return Banana+"Util/Search/Results?_sModelName=Mod&_sOrder="+(sort==2?"date":sort==3?"udate":"best_match")+"&_idGameRow="+game+"&_sSearchString="+q+"&"+args;
 }
 static string Field(D d,string k){return d!=null&&d.ContainsKey(k)?Convert.ToString(d[k]):"";}
 static D ChildOf(D d,string k){return d.ContainsKey(k)?d[k] as D:null;}
 static System.Collections.IEnumerable FieldList(D d,string k){
    return d!=null&&d.ContainsKey(k)&&!(d[k] is string)?(d[k] as System.Collections.IEnumerable??new object[0]):new object[0];
 }
 static D[] Entries(D d,string k){return FieldList(d,k).OfType<D>().ToArray();}
 static Action reloadDiscovery;
 static readonly System.Threading.SemaphoreSlim downloads=new System.Threading.SemaphoreSlim(4);
 static BitmapImage ThumbImage(string url){
    string folder=P.Combine(home,"browser-cache");string key;
    using(var hash=System.Security.Cryptography.SHA256.Create())key=BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(url))).Replace("-","");
    var file=P.Combine(folder,key+".img");
    byte[] content=null;
    try{if(File.Exists(file)&&new FileInfo(file).Length<=1500000&&File.GetLastWriteTimeUtc(file)>DateTime.UtcNow.AddDays(-7))content=File.ReadAllBytes(file);}catch(IOException){}
    bool fresh=content==null;
    if(fresh)using(var data=new MemoryStream()){BananaFetch(url,data,1500000,null);content=data.ToArray();}
    using(var bytes=new MemoryStream(content)){
       var bi=new BitmapImage();bi.BeginInit();bi.CacheOption=BitmapCacheOption.OnLoad;bi.DecodePixelWidth=320;bi.StreamSource=bytes;bi.EndInit();bi.Freeze();
       if(fresh)try{Directory.CreateDirectory(folder);File.WriteAllBytes(file,content);
          foreach(var old in new DirectoryInfo(folder).GetFiles("*.img").Where(x=>System.Text.RegularExpressions.Regex.IsMatch(x.Name,"^[A-F0-9]{64}[.]img$")).OrderByDescending(x=>x.LastWriteTimeUtc).Skip(240))old.Delete();
       }catch(Exception){}
       return bi;
    }
 }
 static void BananaFetch(string url,Stream output,long limit,Action<long,long> progress){
    for(int redirects=0;redirects<6;redirects++){
      var uri=new Uri(url);if(uri.Scheme!="https"||!(uri.Host=="gamebanana.com"||uri.Host.EndsWith(".gamebanana.com",StringComparison.OrdinalIgnoreCase)))throw new Exception("外部地址请从详情页手动下载。");
      var req=(HttpWebRequest)WebRequest.Create(uri);req.Timeout=18000;req.ReadWriteTimeout=22000;req.AllowAutoRedirect=false;req.UserAgent="SavageWind-ModManager/"+OnlineRelease.Version;
      using(var response=(HttpWebResponse)req.GetResponse()){
       if((int)response.StatusCode>=300){url=new Uri(uri,response.Headers["Location"]).AbsoluteUri;continue;}
       long total=response.ContentLength,got=0;if(total>limit)throw new Exception("文件较大，请从详情页手动下载。");
       using(var stream=response.GetResponseStream()){
        byte[] buf=new byte[65536];int read;
        while((read=stream.Read(buf,0,buf.Length))>0){got+=read;if(got>limit)throw new Exception("超过下载大小限制。");output.Write(buf,0,read);if(progress!=null)progress(got,total);}
        if(got==0||total>=0&&got!=total)throw new Exception("下载不完整。");return;
       }
      }
    }throw new Exception("下载重定向过多。");
 }
 static D ApiJson(string url){
    using(var data=new MemoryStream()){BananaFetch(url,data,6000000,null);return new JavaScriptSerializer{MaxJsonLength=6000000}.Deserialize<D>(Encoding.UTF8.GetString(data.ToArray()));}
 }
 static async void PreviewMod(D item,Image image){
    try{
      if(Field(item,"_bHasContentRatings")!="False"||ChildOf(item,"_aPreviewMedia")==null)return;
      var first=Entries(ChildOf(item,"_aPreviewMedia"),"_aImages").FirstOrDefault();if(first==null)return;
      string img=Field(first,"_sFile220");if(img=="")img=Field(first,"_sFile530");if(img=="")img=Field(first,"_sFile");
      var url=Field(first,"_sBaseUrl")+"/"+img;
      await downloads.WaitAsync();
      try{image.Source=await Task.Run(()=>ThumbImage(url));if(image.IsVisible)Fade(image,1,160,0);}finally{downloads.Release();}
    }catch(Exception){}
 }
 static async Task GetArchive(D file,TextBlock msg,ProgressBar progress,bool wiiu){
    long id;if(!long.TryParse(Field(file,"_idRow"),out id))throw new Exception("文件编号无效。");
    var name=P.GetFileName(Field(file,"_sFile"));if(String.IsNullOrWhiteSpace(name))throw new Exception("缺少文件名。");var ext=P.GetExtension(name).ToLowerInvariant();
    if(!new[]{".zip",".bnp",".7z",".rar"}.Contains(ext)||name.IndexOfAny(P.GetInvalidFileNameChars())>=0)throw new Exception("请在详情页查看该文件。");
    Idle();if(apply.IsEnabled)throw new Exception("请先应用或刷新当前模组选择。");
    if(!Confirm("下载并导入 "+name+"？请确认你信任该作者。导入后需要自行启用。"))return;
    string dir=P.Combine(P.GetTempPath(),"sw-download-"+Guid.NewGuid().ToString("N")),dest=P.Combine(dir,name);
    Directory.CreateDirectory(dir);
    try{
      progress.Visibility=Visibility.Visible;progress.IsIndeterminate=true;
      msg.Text="正在下载…";long last=-1;
      await Task.Run(()=>{using(var fs=new FileStream(dest,FileMode.CreateNew)){
        BananaFetch("https://gamebanana.com/dl/"+id,fs,2147483648L,(done,total)=>{
          if(done/524288!=last||done==total){last=done/524288;msg.Dispatcher.BeginInvoke(new Action(()=>{
            msg.Text="正在下载 "+(done/1048576d).ToString("F1")+" MB"+(total>0?" · "+done*100/total+"%":"");
            if(total>0){progress.IsIndeterminate=false;progress.Value=done*100d/total;}
          }));}});
      }});
      msg.Text="已下载 · "+name;Idle();if(apply.IsEnabled)throw new Exception("模组选择有变，请先应用后重试。");await ImportFiles(wiiu||ext!=".bnp",new[]{dest});
    }finally{if(File.Exists(dest))File.Delete(dest);Directory.Delete(dir);}
 }
 static void BrowsePane(StackPanel pane){
    var bar=new WrapPanel();pane.Children.Add(bar);
    var platform=new ComboBox{ItemsSource=new[]{"Switch","Wii U","全部平台"},SelectedIndex=0,Width=128};
    var sort=new ComboBox{ItemsSource=new[]{"热门 / 相关","下载最多","最新发布","最近更新"},SelectedIndex=0,Width=154};
    var keyword=Entry("",215);keyword.ToolTip="按模组名搜索，留空浏览榜单";
    var go=ToolBtn("搜索");go.Background=ColorOf("#0975BB");go.Padding=new Thickness(18,7,18,7);
    foreach(var el in new FrameworkElement[]{keyword,platform,sort,go}){el.Margin=new Thickness(0,2,8,3);bar.Children.Add(el);}
    var msg=Note("来源 GameBanana · 输入关键词或留空查看热门模组，点击「检索」联网。");pane.Children.Add(msg);
    var pages=new StackPanel{Orientation=Orientation.Horizontal};var prev=ToolBtn("上一页");var next=ToolBtn("下一页");
    var num=Note("");pages.Children.Add(prev);pages.Children.Add(num);pages.Children.Add(next);pages.Visibility=Visibility.Collapsed;pane.Children.Add(pages);
    var detail=new StackPanel();pane.Children.Add(detail);
    var results=new System.Windows.Controls.Primitives.UniformGrid{Columns=3};pane.Children.Add(results);
    results.SizeChanged+=(s,e)=>results.Columns=Math.Max(1,(int)(e.NewSize.Width/213));
    int revision=0;

    int page=1;string filter="";
    Func<int,Task> search=async wanted=>{
     try{
       if(!bar.IsEnabled)return;bar.IsEnabled=pages.IsEnabled=false;detail.Children.Clear();results.Children.Clear();revision++;msg.Text="正在连接 GameBanana…";
       var words=keyword.Text.Trim();int selected=platform.SelectedIndex;int group=selected==0?6386:selected==1?5866:0;
       string currentFilter=group+"/"+sort.SelectedIndex+"/"+words;page=currentFilter==filter?wanted:1;filter=currentFilter;
       int order=sort.SelectedIndex;
       var games=group==0?new[]{6386,5866}:new[]{group};
       var responses=await Task.WhenAll(games.Select(g=>Task.Run(()=>ApiJson(SearchUrl(g,words,order,page)))));
       bool more=false;
       foreach(var data in responses){
          if(!data.ContainsKey("_aRecords"))throw new Exception("没有收到模组列表。");
          var meta=ChildOf(data,"_aMetadata");
          more|=Field(meta,"_bIsComplete")=="False"||meta==null&&Entries(data,"_aRecords").Length>=15;
       }
       num.Text="  第 "+page+" 页  ";prev.IsEnabled=page>1;next.IsEnabled=more;
       pages.Visibility=Visibility.Visible;
       var records=responses.SelectMany((d,n)=>Entries(d,"_aRecords").Select((item,idx)=>new{game=games[n],item,idx})).OrderBy(x=>x.idx);
       foreach(var record in records){
         var item=record.item;int game=record.game;
         long id;if(!long.TryParse(Field(item,"_idRow"),out id)||Field(item,"_sModelName")!="Mod")continue;
         string key=id.ToString(),title=Field(item,"_sName");var body=new StackPanel();
         var image=new Image{Stretch=Stretch.UniformToFill};var cover=new Grid{Height=118,ClipToBounds=true,Background=ColorOf("#263440")};
         cover.Children.Add(new TextBlock{Text=game==6386?"Switch":"Wii U",Foreground=ColorOf("#94B5CA"),HorizontalAlignment=HorizontalAlignment.Center,VerticalAlignment=VerticalAlignment.Center});
         cover.Children.Add(image);body.Children.Add(cover);PreviewMod(item,image);
         var label=new StackPanel{Margin=new Thickness(10,8,10,9)};
         label.Children.Add(new TextBlock{Text=title,TextTrimming=TextTrimming.CharacterEllipsis,FontWeight=FontWeights.SemiBold});
         label.Children.Add(new TextBlock{Text=Field(ChildOf(item,"_aSubmitter"),"_sName"),FontSize=12,Margin=new Thickness(0,4,0,5),TextTrimming=TextTrimming.CharacterEllipsis,Foreground=ColorOf("#ADB7C5")});
         var line=new DockPanel();
         var category=Field(ChildOf(item,"_aRootCategory"),"_sName");
         var tag=new TextBlock{Text=group==0||category==""?(game==6386?"Switch":"Wii U"):category,MaxWidth=78,TextTrimming=TextTrimming.CharacterEllipsis,FontSize=12,Foreground=ColorOf("#76CDFF")};DockPanel.SetDock(tag,Dock.Right);line.Children.Add(tag);
         line.Children.Add(new TextBlock{Text="♥ "+Field(item,"_nLikeCount")+"    浏览 "+Field(item,"_nViewCount"),FontSize=12,Foreground=ColorOf("#ADB7C5"),TextTrimming=TextTrimming.CharacterEllipsis});
         label.Children.Add(line);body.Children.Add(label);
         var card=new Border{Background=ColorOf("#20242A"),CornerRadius=new CornerRadius(7),Margin=new Thickness(0,0,10,12),Child=body,Cursor=System.Windows.Input.Cursors.Hand,ToolTip=title+"  ·  "+category};
         var lift=new TranslateTransform();card.RenderTransform=lift;
         card.MouseEnter+=(a,b)=>{card.Background=ColorOf("#293C4B");if(AnimateUI())Glide(lift,TranslateTransform.YProperty,-2,125);};
         card.MouseLeave+=(a,b)=>{card.Background=ColorOf("#20242A");Glide(lift,TranslateTransform.YProperty,0,145);};
         results.Children.Add(card);
         card.MouseLeftButtonUp+=async(a,b)=>{
           int token=++revision;detail.Children.Clear();
           var choices=new StackPanel();detail.Children.Add(choices);
           var open=ToolBtn("原页 ↗");open.Click+=(o,e)=>Guard(()=>Process.Start("https://gamebanana.com/mods/"+key));
           var close=ToolBtn("收起");close.Click+=(o,e)=>{revision++;detail.Children.Clear();};
           var commands=new StackPanel{Orientation=Orientation.Horizontal};commands.Children.Add(open);commands.Children.Add(close);
           Row(choices,title+"  ·  "+category,commands);
           var info=Note("正在读取文件列表…");choices.Children.Add(info);
           var progress=new ProgressBar{Height=5,Visibility=Visibility.Collapsed};choices.Children.Add(progress);
           Find<ScrollViewer>("SettingsView").ScrollToTop();
           try{
             var profile=await Task.Run(()=>ApiJson(Banana+"Mod/"+key+"/ProfilePage"));if(token!=revision)return;
             var intro=Field(profile,"_sDescription");if(intro!="")choices.Children.Add(Note(intro.Length>300?intro.Substring(0,300)+"…":intro));
             var archives=Entries(profile,"_aFiles");
             info.Text="暂无可直接导入的压缩包，请查看详情。";
             foreach(var f in archives){
               var filename=Field(f,"_sFile");if(!new[]{".zip",".rar",".7z",".bnp"}.Contains(P.GetExtension(filename).ToLowerInvariant()))continue;
               info.Text="选择一个适合当前游戏版本的文件";var get=ToolBtn("下载并导入");
               long size;long.TryParse(Field(f,"_nFilesize"),out size);
               Row(choices,filename+" · "+(size/1048576d).ToString("F1")+" MB",get);
               get.Click+=async(o,e)=>{try{pane.IsEnabled=false;await GetArchive(f,info,progress,game==5866);}catch(Exception err){info.Text=err.Message;}finally{pane.IsEnabled=true;progress.Visibility=Visibility.Collapsed;}};
             }
           }catch(Exception ex){info.Text=ex.Message;}
         };
       }
       msg.Text="GameBanana · "+platform.SelectedItem+" · "+(results.Children.Count==0?"没有匹配项，请尝试其他关键词":"本页 "+results.Children.Count+" 项 · 点击卡片查看详情和下载");
     }catch(Exception e){pages.Visibility=Visibility.Collapsed;msg.Text="检索失败 · "+e.Message+" 可继续使用本地模组。";}
     finally{bar.IsEnabled=pages.IsEnabled=true;}
    };
    reloadDiscovery=async()=>await search(1);
    platform.SelectionChanged+=(s,e)=>reloadDiscovery();sort.SelectionChanged+=(s,e)=>reloadDiscovery();
    go.Click+=async(s,e)=>await search(1);prev.Click+=async(s,e)=>await search(page-1);next.Click+=async(s,e)=>await search(page+1);
    keyword.KeyDown+=async(s,e)=>{if(e.Key==System.Windows.Input.Key.Enter){e.Handled=true;await search(1);}};
 }
}


