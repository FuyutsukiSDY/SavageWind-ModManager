using System;
using System.IO;
using System.Windows;
using Microsoft.Web.WebView2.Wpf;
using Microsoft.Web.WebView2.Core;
public class InlineEditor : WebView2 {
 public async void Submit(){await ExecuteSafe();}
 Action<string> error;
 async System.Threading.Tasks.Task ExecuteSafe(){try{await CoreWebView2.ExecuteScriptAsync("saveChanges()");}catch(Exception e){error(e.Message);}}
 public async void Open(string dir,byte[] src,Action<byte[]> save,Action ready,Action<string> fail,string test){
 error=fail;
 try{
 var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"SWCustomEditor"));
 await EnsureCoreWebView2Async(env);
 var web=CoreWebView2;string url="https://sweditor.invalid/index.html";bool loaded=false;
 web.SetVirtualHostNameToFolderMapping("sweditor.invalid",Path.Combine(dir,"site"),CoreWebView2HostResourceAccessKind.DenyCors);
 web.Settings.AreDevToolsEnabled=false;web.Settings.AreBrowserAcceleratorKeysEnabled=false;web.Settings.AreDefaultContextMenusEnabled=false;
 web.NewWindowRequested+=(o,e)=>e.Handled=true;web.DownloadStarting+=(o,e)=>e.Cancel=true;
 web.NavigationStarting+=(o,e)=>{if(loaded||e.Uri!=url)e.Cancel=true;};
 web.WebMessageReceived+=(o,e)=>{try{
 if(e.Source.Split('#')[0]!=url)return;
 string m=e.TryGetWebMessageAsString();
 if(m=="ready")ready();
 else if(m.StartsWith("error:"))fail(m.Substring(6));
 else if(m.StartsWith("save:")){byte[] data=Convert.FromBase64String(m.Substring(5));Dispatcher.BeginInvoke(new Action(async ()=>{if(test!=""){await System.Threading.Tasks.Task.Delay(350);using(var f=File.Create(Path.Combine(Environment.GetCommandLineArgs()[2],"preview.png")))await web.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);}save(data);}));}
 }catch(Exception ex){fail(ex.Message);}};
 web.NavigationCompleted+=async(o,e)=>{if(loaded)return;loaded=true;
 try{if(!e.IsSuccess)throw new Exception(e.WebErrorStatus.ToString());
 string js=File.ReadAllText(Path.Combine(dir,"bridge-editor.js"));
 js=js.Replace("if(test){if(test", "send('ready');if(test){if(test");
 await web.ExecuteScriptAsync(js+"\nmanagerOpen('"+Convert.ToBase64String(src)+"','"+test+"');");
 }catch(Exception ex){fail(ex.Message);}};
 web.Navigate(url);
 }catch(Exception ex){fail(ex.Message);}}
}

