# SavageWind自制模组管理器

**作者：冬月爱吃沙丁鱼（FuyutsukiSDY）**

面向 Savage Wind 0.6 和 0.7 的非官方 Windows 模组管理器。感谢 Savage Wind、SWMM 和存档编辑器的原作者，相关组件归各自作者所有。Q群号：142979282 验证：BOTW

## 上游项目与致谢

| 项目 | 本管理器中的用途 |
| --- | --- |
| [Savage Wind 原版](https://github.com/Revivedx/SavageWindRecomp) | 游戏移植本体与官方启动器。需要查找原版、官方设置或游戏更新时请访问这里。 |
| [SWMM](https://github.com/ustruct/SWMM) | 用于安装、合并模组。SWMM 的底层合并工具源自 [UKMM](https://github.com/NiceneNerd/ukmm)。 |
| [Botw-Savediter 汉化版](https://github.com/kailous/Botw-Savediter) | 本地存档编辑器使用的中文界面。其上游为 [Marc Robledo 的存档编辑器](https://github.com/marcrobledo/savegame-editors)。 |

| [BotW Progress Map](https://github.com/phatnguyen-v1/botw-progress) | phatnguyen-v1 开发的本地地图与存档进度工具，基于 v0.4.1（MIT）。本版兼容缺少坐标的服装来源。 |

## 使用地图和模组补丁

在「存档」页点击「地图导航」。首次打开时按提示从当前游戏目录生成地图数据，之后可离线查看地图和存档进度。

SW 0.6 的旧 CPU 兼容构建 `6b368760feeef2a0` 可在「模组」中重新适配 DLL。管理器使用本机游戏文件生成并校验对应整合包的补丁。终焉之诗原包及林可儿动作版也会应用后页武器词条保存修复，近战、弓和盾各支持 60 格。

## 下载及更新
从[正式发布页](https://github.com/FuyutsukiSDY/SavageWind-ModManager/releases/latest)下载 manager-setup.exe，选择游戏目录安装。启动后在后台检查本仓库的签名清单；发现新版会在窗口标题提示，可在「更新与回滚」下载。离线或服务不可用时正常使用，不会自动下载或安装。旧日期版继续使用原有更新入口迁移到 v1.0；安装方式由旧客户端决定。

## 后续发版
修改 src 下对应代码，递增 src/version.txt 中的两段数字版本（1.0、1.1、1.2，以此类推）。在 Windows x64 安装 Python 3.12 和 .NET Framework 4.x，从 v1.10 的 Release 下载 manager-dependencies.zip 依赖包到本目录。运行以下命令。签名工具可用 PowerShell 7。
```powershell
python build.py
./sign.ps1
./test-signature.ps1
```
每次将 out 下的 manager-setup.exe、manager-version.txt、manager-version.sig 和从 compat 原样复制的 manager-release.txt、manager-release.sig 上传至对应的 v主版本.次版本 标签。后两个文件固定指向旧客户端迁移包，请保留迁移标签和附件。发布为正式 Release，设置为 Latest。不要重新打包整套游戏。客户端使用公开的 releases/latest/download 地址检查，使用指定版本标签下载相应安装包。玩家若已安装相同或更高版本，不会降级。
## 源码范围与依赖
Launcher.cs、Manager.xaml、Online.cs 是界面与在线检查，Setup.cs 是可回滚的覆盖安装器。engine.py、bridge.py 等处理模组安装。存档编辑器的宿主源码和 deepmerge.py 附在 src，发布构建复用依赖包中已编译的组件。build.py 校验 dependencies.sha256，用 Windows 系统编译器重建管理器与安装器。依赖包包含原安装器随附的 Python、SWMM、WebView2、网页编辑器及界面资源。保留各自许可和署名；公开分发前请确认第三方资源（特别是图标、字体和图片）的分发授权。本源码包未替这些资源授予新的许可。

### 模组目录和删除

v1.1 起，ZIP 和 BNP 都从游戏根目录的 `mods` 导入与读取。首次启动会迁移旧版管理器 `ModManager/Library` 中可识别的模组。显式配置的外部共享库会保留原件。同名冲突会停止迁移，不覆盖文件。模组页中已停用的项目可点击「删除」，确认后移入 `ModManager/RemovedMods`；如需恢复，把其中对应的模组目录或 BNP 文件移回 `mods` 即可。已启用的模组请先取消勾选并应用。

### v1.2 · SWMM+WIIU

「导入 SWMM / Wii U」支持多选。SWMM 会识别输入，将可转换的 Wii U 资源转换为 Switch 包并放入独立的「SWMM+WIIU」栏；勾选并应用后生效。也可把文件拖入模组页。普通 ZIP 中的 extracted 及已有 BNP 继续使用原有流程，Wii U BNP 请使用 SWMM 按钮。支持 SWMM 导入器列出的压缩包和单资源格式，例如 ZIP、7z、RAR、tar、BFRES、SARC、BYML 和 MSBT。资源能否使用取决于内容和 SWMM 的转换能力。Wii U 专用着色器不能保证兼容；SWMM 整合包仅导入启用项，遇到不能保持的选项会停止。停用并应用可还原。

在线安装器现在先校验和解包，通知旧管理器正常退出后才替换文件。旧窗口关闭后安装继续在后台进行，完成后打开新版。v1.0 / v1.1 用户可直接在线更新到 v1.2。

### v1.3 · 三合一 DLL

第二荒野＋林可儿＋失落遗迹 3.1（三合一试穿版）在已验证的 SW 0.7 构建 16d293ca8d3d5256 上支持本机重编。升级管理器后到「模组」点击「重新适配 DLL」。需要保留游戏自带的 Zig、编译缓存和链接所需文件。管理器在临时目录重建并校验最终 SHA-256，通过后才安装，停用可还原。此适配未覆盖其他构建、CPU 兼容版或单第二荒野。

### v1.4 · 作弊菜单和第二荒野系列 DLL

在「作弊」中切换「始终显示怪物血量数字」。SW 0.6 在退出游戏后点击开关即应用，关闭可还原当前模组对应的 DLL。提供原生显血配置的 SW 0.7 使用游戏设置，点击「保存设置」生效。

SW 0.7 每夜版 202612070021（构建 82b4531e3d8307d8）支持单第二荒野、第二荒野＋林可儿、第二荒野＋失落遗迹和三合一的已识别 DLL。已应用模组的用户可在「模组」页点击「重新适配 DLL」。管理器使用本机编译缓存并核对输出文件，其他构建会显示各自的适配状态。
