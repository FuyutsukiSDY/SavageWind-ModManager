using System;
using System.IO;
using System.Windows;
using Microsoft.Web.WebView2.Wpf;
using Microsoft.Web.WebView2.Core;
class Editor{
 [STAThread]static int Main(string[] args){
 string folder=args[0],baseDir=AppDomain.CurrentDomain.BaseDirectory;
 bool test=args.Length>2;
 int result=0;
 try{
 var win=new Window{Title="旷野之息  ·  "+args[1]+"  ·  编辑副本",Width=1180,Height=780,WindowStartupLocation=WindowStartupLocation.CenterScreen};
 if(test){win.Opacity=0;win.ShowInTaskbar=false;win.ShowActivated=false;}
 var view=new WebView2();win.Content=view;
 Action<string> fail=msg=>{File.WriteAllText(Path.Combine(folder,"error.txt"),msg);result=2;win.Close();};
 bool submitted=false,loaded=false;
 win.Closing+=(a,e)=>{if(result==0&&!submitted&&!test&&MessageBox.Show(win,"退出编辑器并放弃尚未提交的修改？","关闭编辑器",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)e.Cancel=true;};
 win.Loaded+=async(a,b)=>{try{
 var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"SWCustomEditor"));
 await view.EnsureCoreWebView2Async(env);var web=view.CoreWebView2;string url="https://sweditor.invalid/index.html";
 web.SetVirtualHostNameToFolderMapping("sweditor.invalid",Path.Combine(baseDir,"site"),CoreWebView2HostResourceAccessKind.DenyCors);
 web.Settings.AreDevToolsEnabled=false;web.Settings.AreBrowserAcceleratorKeysEnabled=false;web.Settings.AreDefaultContextMenusEnabled=false;
 web.NewWindowRequested+=(o,e)=>e.Handled=true;web.DownloadStarting+=(o,e)=>e.Cancel=true;
 web.NavigationStarting+=(o,e)=>{if(loaded||e.Uri!=url)e.Cancel=true;};
 web.WebMessageReceived+=(o,e)=>{try{
 if(submitted||e.Source.Split('#')[0]!=url)return;
 var m=e.TryGetWebMessageAsString();
 if(m.StartsWith("error:")){fail(m);return;}
 if(m.StartsWith("save:")){
 if(!test&&MessageBox.Show(win,"结束编辑并提交到管理器？管理器会检查存档并让你确认写回。","提交修改",MessageBoxButton.YesNo)!=MessageBoxResult.Yes)return;
 File.WriteAllBytes(Path.Combine(folder,"edited.sav"),Convert.FromBase64String(m.Substring(5)));submitted=true;win.Close();}
 }catch(Exception ex){fail(ex.Message);}};
 web.NavigationCompleted+=async(o,e)=>{if(loaded)return;loaded=true;
 try{if(!e.IsSuccess)throw new Exception(e.WebErrorStatus.ToString());
 string data=Convert.ToBase64String(File.ReadAllBytes(Path.Combine(folder,"input.sav")));
 string js=File.ReadAllText(Path.Combine(baseDir,"bridge-editor.js"));
 await web.ExecuteScriptAsync(js+"\nmanagerOpen('"+data+"','"+(test?(args[2]=="edit"?"edit":"noop"):"")+"');");
 }catch(Exception ex){fail(ex.Message);}};
 web.Navigate(url);
 }catch(Exception ex){fail(ex.Message);}};
 new Application().Run(win);view.Dispose();return result;
 }catch(Exception ex){File.WriteAllText(Path.Combine(folder,"error.txt"),ex.ToString());return 2;}
 }}

