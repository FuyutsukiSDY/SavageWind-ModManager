using System;
using System.IO;
using Microsoft.Web.WebView2.Wpf;
using Microsoft.Web.WebView2.Core;
public sealed class MapHost : WebView2 {
 public async void Open(string url,Action<string> fail){
 try{
 var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"SWCustomMap"));
 await EnsureCoreWebView2Async(env);
 var web=CoreWebView2;
 web.Settings.AreDevToolsEnabled=false;
 web.Settings.AreDefaultContextMenusEnabled=false;
 web.Settings.AreBrowserAcceleratorKeysEnabled=false;
 web.Settings.IsStatusBarEnabled=false;
 web.NewWindowRequested+=(o,e)=>e.Handled=true;
 web.DownloadStarting+=(o,e)=>e.Cancel=true;
 web.NavigationStarting+=(o,e)=>{if(e.Uri.Split('#')[0]!=url)e.Cancel=true;};
 web.NavigationCompleted+=(o,e)=>{if(!e.IsSuccess)fail("地图加载失败 "+e.WebErrorStatus);};
 web.ProcessFailed+=(o,e)=>fail("地图渲染进程已退出");
 ZoomFactor=.88;web.Navigate(url);
 }catch(Exception ex){fail(ex.GetBaseException().Message);}
 }
}
