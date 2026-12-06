# SavageWind自制模组管理器

**作者：冬月爱吃沙丁鱼（FuyutsukiSDY）**

面向 Savage Wind 0.6 和 0.7 的非官方 Windows 模组管理器。感谢 Savage Wind、SWMM 和存档编辑器的原作者，相关组件归各自作者所有。

## 上游项目与致谢

| 项目 | 本管理器中的用途 |
| --- | --- |
| [Savage Wind 原版](https://github.com/Revivedx/SavageWindRecomp) | 游戏移植本体与官方启动器。需要查找原版、官方设置或游戏更新时请访问这里。 |
| [SWMM](https://github.com/ustruct/SWMM) | 用于安装、合并模组。SWMM 的底层合并工具源自 [UKMM](https://github.com/NiceneNerd/ukmm)。 |
| [Botw-Savediter 汉化版](https://github.com/kailous/Botw-Savediter) | 本地存档编辑器使用的中文界面。其上游为 [Marc Robledo 的存档编辑器](https://github.com/marcrobledo/savegame-editors)。 |

## 下载及更新
从[正式发布页](https://github.com/FuyutsukiSDY/SavageWind-ModManager/releases/latest)下载 manager-setup.exe，选择游戏目录安装。启动后在后台检查本仓库的签名清单；发现新版会在窗口标题提示，可在「更新与回滚」下载。离线或服务不可用时正常使用，不会自动下载或安装。已有旧版需要手动覆盖安装一次。

## 后续发版
修改 src 下对应代码，递增 src/version.txt 中的四段数字版本。在 Windows x64 安装 Python 3.9+ 和 .NET Framework 4.x，下载同版本依赖包到本目录。运行以下命令。签名工具可用 PowerShell 7。
```powershell
python build.py
./sign.ps1
./test-signature.ps1
```
每次将 out 下新生成的安装程序、清单和签名上传至匹配版本的正式 Release，设置为 Latest。不要重新打包整套游戏。客户端使用公开的 releases/latest/download 地址检查，使用指定版本标签下载相应安装包。玩家若已安装相同或更高版本，不会降级。
## 源码范围与依赖
Launcher.cs、Manager.xaml、Online.cs 是界面与在线检查，Setup.cs 是可回滚的覆盖安装器。engine.py、bridge.py 等处理模组安装。存档编辑器的宿主源码和 deepmerge.py 附在 src，发布构建复用依赖包中已编译的组件。build.py 校验 dependencies.sha256，用 Windows 系统编译器重建管理器与安装器。依赖包包含原安装器随附的 Python、SWMM、WebView2、网页编辑器及界面资源。保留各自许可和署名；公开分发前请确认第三方资源（特别是图标、字体和图片）的分发授权。本源码包未替这些资源授予新的许可。
