using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Windows.Media.Media3D;
using BfresLibrary;
using BfresLibrary.Helpers;
using Newtonsoft.Json;

// Separate process so a malformed external mesh cannot take down the WPF editor.
class MeshRead {
 static Matrix3D[] Bind(Model m){
  var bones=m.Skeleton.Bones.Values.ToArray();
  var bind=new Matrix3D[bones.Length];
  for(int i=0;i<bones.Length;i++){
   var b=bones[i];var mat=Matrix3D.Identity;var r=b.Rotation;
   mat.Scale(new Vector3D(b.Scale.X,b.Scale.Y,b.Scale.Z));
   if(b.FlagsRotation==BoneFlagsRotation.EulerXYZ){
    mat.Rotate(new Quaternion(new Vector3D(1,0,0),r.X*180/Math.PI));
    mat.Rotate(new Quaternion(new Vector3D(0,1,0),r.Y*180/Math.PI));
    mat.Rotate(new Quaternion(new Vector3D(0,0,1),r.Z*180/Math.PI));
   }else mat.Rotate(new Quaternion(r.X,r.Y,r.Z,r.W));
   mat.Translate(new Vector3D(b.Position.X,b.Position.Y,b.Position.Z));
   if(b.ParentIndex>=0 && b.ParentIndex<i)mat.Append(bind[b.ParentIndex]);
   bind[i]=mat;
  }
  return bind;
 }
 static int Textures(bool write){
  var file=new ResFile("tex.bfres");
  var textures=file.Textures.Values.ToArray();
  if(textures.Length==0||textures.Length>1024)return 2;
  if(!write){
   if(!File.Exists("original.bfres"))return 2;
   var old=new ResFile("original.bfres");
   var names=new HashSet<string>(textures.Select(t=>t.Name));
   return old.Textures.Count>0 && old.Textures.Values.All(t=>names.Contains(t.Name))?0:2;
  }
  long size=0;var rows=new List<object>();
  foreach(var t in textures){
   string fmt=((BfresLibrary.Switch.SwitchTexture)t).Texture.Format.ToString();
   int i=rows.Count;
   rows.Add(new {name=t.Name,format=fmt,width=t.Width,height=t.Height});
   if(t.Width>8192||t.Height>8192||t.Width==0||t.Height==0)continue;
   try{
    var buf=t.GetDeswizzledData(0,0);
    size+=buf.Length;if(size>536870912)return 2;
    File.WriteAllBytes(i.ToString(),buf);
   }catch(InvalidDataException){}
  }
  File.WriteAllText("textures.json",JsonConvert.SerializeObject(rows));
  return 0;
 }


 static float Sample(AnimCurve c,float time){
  int i=0;var f=c.Frames;while(i+1<f.Length&&f[i+1]<=time)i++;
  float u=i+1<f.Length&&f[i+1]>f[i]?Math.Max(0,(time-f[i])/(f[i+1]-f[i])):0;
  float value=c.Keys[i,0];
  if(i+1<f.Length)for(int k=1;k<c.Keys.GetLength(1);k++)value+=c.Keys[i,k]*(float)Math.Pow(u,k);
  return c.Offset.Single+value*c.Scale;
 }
 static Matrix3D[] Pose(Model m,SkeletalAnim clip,float time){
  var bones=m.Skeleton.Bones.Values.ToArray();var output=new Matrix3D[bones.Length];var lookup=clip.BoneAnims.ToDictionary(x=>x.Name);
  for(int i=0;i<bones.Length;i++){
   var b=bones[i];var s=b.Scale;var r=b.Rotation;var t=b.Position;
   bool euler=b.FlagsRotation==BoneFlagsRotation.EulerXYZ;
   BoneAnim a;
   if(lookup.TryGetValue(b.Name,out a)){
    var baseData=a.BaseData;
    if(a.FlagsBase.ToString().Contains("Scale"))s=baseData.Scale;
    if(a.FlagsBase.ToString().Contains("Translate"))t=baseData.Translate;
    if(a.FlagsBase.ToString().Contains("Rotate")){r=baseData.Rotate;euler=clip.FlagsRotate.ToString()=="EulerXYZ";}
    foreach(var c in a.Curves){
     if(c.Frames.Length==0)continue;
     float v=Sample(c,time);
     switch(c.AnimDataOffset){
      case 4:s.X=v;break;case 8:s.Y=v;break;case 12:s.Z=v;break;
      case 32:r.X=v;break;case 36:r.Y=v;break;case 40:r.Z=v;break;case 44:r.W=v;break;
      case 16:t.X=v;break;case 20:t.Y=v;break;case 24:t.Z=v;break;
     }
     if(c.AnimDataOffset>=32&&c.AnimDataOffset<=44)euler=clip.FlagsRotate.ToString()=="EulerXYZ";
    }
   }
   var mat=Matrix3D.Identity;mat.Scale(new Vector3D(s.X,s.Y,s.Z));
   if(euler){
    mat.Rotate(new Quaternion(new Vector3D(1,0,0),r.X*180/Math.PI));
    mat.Rotate(new Quaternion(new Vector3D(0,1,0),r.Y*180/Math.PI));
    mat.Rotate(new Quaternion(new Vector3D(0,0,1),r.Z*180/Math.PI));
   }else{var q=new Quaternion(r.X,r.Y,r.Z,r.W);q.Normalize();mat.Rotate(q);}
   mat.Translate(new Vector3D(t.X,t.Y,t.Z));if(b.ParentIndex>=0&&b.ParentIndex<i)mat.Append(output[b.ParentIndex]);output[i]=mat;
  }
  return output;
 }
 static int Motion(ResFile file,string name){
  var bank=new ResFile("anim.bfres");
  if(name==""){File.WriteAllText("clips.json",JsonConvert.SerializeObject(bank.SkeletalAnims.Values.Where(a=>a.FrameCount>0).Select(a=>a.Name)));return 0;}
  var clip=bank.SkeletalAnims.Values.First(a=>a.Name==name);var tracks=new HashSet<string>(clip.BoneAnims.Select(a=>a.Name));int matches=0;
  int count=0;
  foreach(var m in file.Models.Values)foreach(var shape in m.Shapes.Values)if(shape.Meshes.Count>0)count+=checked((int)m.VertexBuffers[shape.VertexBufferIndex].VertexCount);
  int frames=Math.Min(Math.Min(60,(int)clip.FrameCount+1),18000000/Math.Max(12,count*12));
  if(frames<2)throw new Exception("模型过大，无法播放动作");
  var output=new MemoryStream[frames];for(int f=0;f<frames;f++)output[f]=new MemoryStream();
  foreach(var m in file.Models.Values){
   var bones=m.Skeleton.Bones.Values.ToArray();matches+=bones.Count(b=>tracks.Contains(b.Name));
   var inv=Bind(m);for(int j=0;j<inv.Length;j++)if(inv[j].HasInverse)inv[j].Invert();
   var poses=Enumerable.Range(0,frames).Select(f=>Pose(m,clip,clip.FrameCount*f/(float)(frames-1))).ToArray();
   foreach(var shape in m.Shapes.Values){
    if(shape.Meshes.Count==0||shape.Meshes[0].PrimitiveType.ToString()!="Triangles")continue;
    var a=new VertexBufferHelper(m.VertexBuffers[shape.VertexBufferIndex]).Attributes.ToDictionary(x=>x.Name,x=>x.Data);
    if(!a.ContainsKey("_p0"))continue;
    var points=a["_p0"];var mesh=shape.Meshes[0];var ix=mesh.GetIndices().ToArray();
    if(ix.Length==0||ix.Length%3!=0||ix.Any(k=>k+mesh.FirstVertex>=points.Length))continue;
    var map=m.Skeleton.MatrixToBoneList;
    var matrices=new Matrix3D[frames][];
    for(int f=0;f<frames;f++){
     var arr=matrices[f]=(Matrix3D[])poses[f].Clone();
     if(shape.VertexSkinCount>1)for(int j=0;j<arr.Length;j++)arr[j].Prepend(inv[j]);
    }
    for(int f=0;f<frames;f++){
     var bw=new BinaryWriter(output[f]);
     for(int j=0;j<points.Length;j++){
      var v=points[j];var p=new Point3D(v.X,v.Y,v.Z);double x=0,y=0,z=0,sum=0;
      for(int k=0;k<Math.Max(1,(int)shape.VertexSkinCount)&&k<4;k++){
       int bone=shape.BoneIndex;double weight=1;
       if(shape.VertexSkinCount>0&&a.ContainsKey("_i0")){
        var id=a["_i0"][j];int index=(int)(k==0?id.X:k==1?id.Y:k==2?id.Z:id.W);
        if(index<0||index>=map.Count)continue;bone=map[index];
       }
       if(shape.VertexSkinCount>1&&a.ContainsKey("_w0")){
        var wt=a["_w0"][j];weight=k==0?wt.X:k==1?wt.Y:k==2?wt.Z:wt.W;
       }
       if(weight<=0||bone>=bones.Length)continue;
       var q=matrices[f][bone].Transform(p);x+=q.X*weight;y+=q.Y*weight;z+=q.Z*weight;sum+=weight;
      }
      if(sum>0)p=new Point3D(x/sum,y/sum,z/sum);
      if(!(Math.Abs(p.X)+Math.Abs(p.Y)+Math.Abs(p.Z)<1e6))throw new Exception("动作数据超出范围");
      bw.Write((float)p.X);bw.Write((float)p.Y);bw.Write((float)p.Z);
     }
    }
   }
  }
  if(matches==0)throw new Exception("没有相同名称的骨骼");
  using(var f=File.Create("motion.bin"))foreach(var o in output)o.WriteTo(f);
  File.WriteAllText("motion.json",JsonConvert.SerializeObject(new {frames=frames,duration=clip.FrameCount/30.0,matches=matches}));return 0;
 }
 static int Info(){
  var tex=new ResFile("tex.bfres");
  foreach(var t in tex.Textures.Values){
   if(t.Name!=File.ReadAllText("pick.txt"))continue;
   var a=((BfresLibrary.Switch.SwitchTexture)t).Texture;
   File.WriteAllBytes("pixels",a.TextureData[0][0]);
   for(int k=0;k<t.MipCount;k++)File.WriteAllBytes("raw"+k,t.GetDeswizzledData(0,k));
   File.WriteAllText("info.json",JsonConvert.SerializeObject(new{format=a.Format.ToString(),width=t.Width,height=t.Height,offsets=a.MipOffsets,block=a.BlockHeightLog2,count=a.ArrayLength,mode=a.TileMode.ToString()}));return 0;
  }return 2;
 }




 static int Main(string[] args){
  try{
   if(args.Length>0&&args[0]=="--motion")return Motion(new ResFile("mesh.bfres"),File.ReadAllText("clip.txt"));
   if(args.Length>0&&args[0]=="--info")return Info();
   if(args.Length==1)return Textures(args[0]=="--textures");
   var file=new ResFile("mesh.bfres");
   var defaults=new Dictionary<string,string>();var rows=new List<object>();var wanted=new HashSet<string>();
   long total=0;int skipped=0;
   using(var w=new BinaryWriter(File.Create("mesh.bin"))){
    foreach(var model in file.Models.Values){
     var bind=Bind(model);
     foreach(var shape in model.Shapes.Values){
      if(shape.Meshes.Count==0){skipped++;continue;}
      var mesh=shape.Meshes[0];
      if(mesh.PrimitiveType.ToString()!="Triangles"){skipped++;continue;}
      var a=new VertexBufferHelper(model.VertexBuffers[shape.VertexBufferIndex]).Attributes.ToDictionary(x=>x.Name,x=>x.Data);
      if(!a.ContainsKey("_p0")){skipped++;continue;}
      var points=a["_p0"];
      var indices=mesh.GetIndices().Select(n=>checked((int)(n+mesh.FirstVertex))).ToArray();
      if(indices.Length==0||indices.Length%3!=0||indices.Any(i=>i<0||i>=points.Length)){skipped++;continue;}
      total+=20L*points.Length+4L*indices.Length;
      if(total>12582912||rows.Count>=1200)throw new InvalidDataException("preview limit");
      string tex="";
      if(shape.MaterialIndex<model.Materials.Count&&a.ContainsKey("_u0")){
       var material=model.Materials.Values.ElementAt(shape.MaterialIndex);
       var refs=material.TextureRefs;
       int slot=material.Samplers.Keys.ToList().IndexOf("_a0");
       tex=slot>=0&&slot<refs.Count?refs[slot].Name:refs.Select(t=>t.Name).FirstOrDefault(n=>n.IndexOf("_Alb",StringComparison.OrdinalIgnoreCase)>=0)??"";
       if(tex!=""){
        wanted.Add(tex);
        if(model.Name.StartsWith("Armor_")&&tex.IndexOf("alb",StringComparison.OrdinalIgnoreCase)<0)defaults[tex]=model.Name+"_Alb.0";
       }
      }
      var mat=model.Materials.Values.ElementAtOrDefault(shape.MaterialIndex);
      rows.Add(new {model=model.Name,part=shape.Name,material=mat==null?"":mat.Name,tex=tex,v=points.Length,n=indices.Length});
      for(int i=0;i<points.Length;i++){
       var v=points[i];var p=new Point3D(v.X,v.Y,v.Z);
       if(shape.VertexSkinCount<=1&&bind.Length>0){
        int bone=shape.BoneIndex;
        if(shape.VertexSkinCount==1&&a.ContainsKey("_i0")){
         int j=(int)a["_i0"][i].X;
         if(j>=0&&j<model.Skeleton.MatrixToBoneList.Count)bone=model.Skeleton.MatrixToBoneList[j];
        }
        if(bone<bind.Length)p=bind[bone].Transform(p);
       }
       w.Write((float)p.X);w.Write((float)p.Y);w.Write((float)p.Z);
       w.Write(a.ContainsKey("_u0")?a["_u0"][i].X:0f);w.Write(a.ContainsKey("_u0")?a["_u0"][i].Y:0f);
      }
      foreach(var index in indices)w.Write(index);
     }
    }
   }
   var maps=new List<object>();var aliases=new Dictionary<string,string>();
   try{
    foreach(string bank in new[]{"tex.bfres","shared.bfres"}){
    if(bank=="shared.bfres"&&(!File.Exists(bank)||wanted.Count==0))continue;
    var textures=File.Exists(bank)?new ResFile(bank):file;
    if(bank=="tex.bfres")foreach(var pair in defaults){
     if(textures.Textures.ContainsKey(pair.Key)||!textures.Textures.ContainsKey(pair.Value))continue;
     aliases[pair.Key]=pair.Value;wanted.Add(pair.Value);
    }
    foreach(var t in textures.Textures.Values){
     if(!wanted.Contains(t.Name)||t.Width>4096||t.Height>4096||maps.Count>=64)continue;
     try{
      string fmt=((BfresLibrary.Switch.SwitchTexture)t).Texture.Format.ToString();
      string path="map"+maps.Count;
      File.WriteAllBytes(path,t.GetDeswizzledData(0,0));
      wanted.Remove(t.Name);maps.Add(new {name=t.Name,path=path,format=fmt,width=t.Width,height=t.Height});
     }catch(Exception){}
    }
   }}catch(Exception){}
   File.WriteAllText("preview.json",JsonConvert.SerializeObject(new {rows=rows,maps=maps,skipped=skipped,aliases=aliases,
   rigs=file.Models.Values.ToDictionary(m=>m.Name,m=>m.Skeleton.Bones.Values.Select(b=>new object[]{b.Name,(int)b.ParentIndex}).ToList()),
   mats=file.Models.Values.SelectMany(m=>m.Materials.Values.Select(a=>new{model=m.Name,name=a.Name,refs=a.TextureRefs.Select(t=>t.Name),data=Convert.ToBase64String(a.ShaderParamData??new byte[0]),colors=a.ShaderParams.Values.Where(v=>v.Type.ToString()=="Float4"&&v.Name.Contains("color")).ToDictionary(v=>v.Name,v=>(int)v.DataOffset)}))}));
   return 0;
  }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
 }
}
