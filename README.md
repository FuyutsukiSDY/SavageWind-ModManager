# SavageWind自制模组管理器

**作者：冬月爱吃沙丁鱼（FuyutsukiSDY）**

面向 Savage Wind 0.6 和 0.7 的非官方 Windows 模组管理器。感谢 Savage Wind、SWMM 和存档编辑器的原作者，相关组件归各自作者所有。Q群号：142979282 验证：BOTW

## 上游项目与致谢

| 项目 | 本管理器中的用途 |
| --- | --- |
| [Savage Wind 原版](https://github.com/Revivedx/SavageWindRecomp) | 游戏移植本体与官方启动器。需要查找原版、官方设置或游戏更新时请访问这里。 |
| [SavageWind-Coop](https://github.com/Jaumjvrs/SavageWind-Coop) | Jaumjvrs 开发的联机插件，需单独安装。 |
| [SWMM](https://github.com/ustruct/SWMM) | 用于安装、合并模组。SWMM 的底层合并工具源自 [UKMM](https://github.com/GingerAvalanche/ukmm)。 |
| [Botw-Savediter 汉化版](https://github.com/kailous/Botw-Savediter) | 本地存档编辑器使用的中文界面。其上游为 [Marc Robledo 的存档编辑器](https://github.com/marcrobledo/savegame-editors)。 |
| [BotW Progress Map](https://github.com/phatnguyen-v1/botw-progress) | phatnguyen-v1 开发的本地地图与存档进度工具，基于 v0.4.1（MIT）。本版兼容缺少坐标的服装来源。 |

## 旷野之息模组管理器 v3.182879δ · 最终版

作者：冬月爱吃沙丁鱼

**玩家只需下载 [manager-setup.exe](https://github.com/FuyutsukiSDY/SavageWind-ModManager/releases/download/v3.182881/manager-setup.exe)**。关闭游戏和管理器，选择包含 `savagewind.exe` 的游戏目录，覆盖安装后重新应用模组。也可在旧版管理器的「更新与回滚」中检查更新。请提前备份存档。

### 在线修复版 3.182881

修复背包扩容后弓箭页不显示箭矢的问题，支持 100 格和 200 格方案，弓填满或箭矢跨页时按本页内容显示。保留原有容量和存档。更新后请重新应用模组。

### 在线修复版 3.182880

修复部分原版 DLL 因编译时间不同而无法识别扩容配置的问题。覆盖安装后重新应用模组。界面保留 v3.182879δ 标识，在线版本号为 3.182880。蓝色全服装修复版适配已内置，无需再运行旧版安装脚本。

### 本次更新
- 地图导航独立入口，支持实时导航、自定义标记与路线规划。
- 模组制作加入三维地形、事件对话、模型预览与替换、服装贴图导出和属性编辑等工具。
- BNP、SWMM、UKMM 与 Wii U 附加包统一排序。有底包时底包优先，其次为 SWMM 类附加包，再到 BNP。无底包时上方优先。增加冲突合并、适配分析与崩溃诊断。
- 存档编辑、事件进度、方案绑定与配置备份恢复，支持可选的原版游戏备份。
- 支持的 SW 0.7 构建提供 100 格＋400 件防具和 200 格＋208 件防具方案。扩容默认启用材料堆叠 9999。
- 延续 v2.6 CPU 适配和遗迹高难度兼容修复，内置蓝色全服装两版及 Wii U 三项联合包适配器。

### 注意事项
保留游戏自带的 Zig 和完整编译缓存。新增堆叠功能需要匹配已验证的 0.7.1-beta.1 v2/v3 构建。定制构建请以管理器校验结果为准。使用超出原版上限的存档时请保留扩容，切回原版前务必备份。

本包不含游戏本体和模组底包。`manager-dependencies.zip` 仅供源码构建，其余清单与签名供在线更新使用。

安装包 SHA-256 `56dcd8e38092e90169c5c9bd737fde1db37a1c1804cb61b854a443d0f4154912`

## 地图导航和模组制作

从主侧栏打开「地图导航」或「模组制作」。制作工具可直接读取游戏当前资源，也可选择包含 extracted 的模组目录。在主窗口中单击文件后可修改事件节点的基础参数和调用入口、绘制高度图或整体替换同名模型及配套贴图。提交后导出 ZIP，回到「模组」页导入。请使用独立包名，关闭制作窗口前先导出。

地形编辑默认显示单图块三维高度网格。左键绘制，右键拖动旋转，滚轮缩放，中键平移。可切换俯视、复位视角。起伏显示只调整预览比例，高度增量才会修改原始采样值。

首版不编辑事件连线，不重建地形碰撞和远景，不自动调整模型骨骼、资源表或内存额度。导出按整份文件覆盖，请注意同名文件冲突。

## v2.6 第二荒野系列 CPU 适配

单第二荒野、第二荒野＋失落遗迹和三合一支持按 SW 0.7 编译缓存自动匹配。保留通用 x86-64-v2 和 v3，增加 Zen 1 至 5、Haswell、Skylake 和 Alder Lake 编译目标。匹配依据是编译文件内容，同一型号也可能使用不同目标。专用目标已做本地编译对照，仍需玩家实机验证。

保留游戏自带 Zig 和完整编译缓存，关闭游戏后覆盖安装，在模组页重新应用。若看到「DLL 未启用」，请保留原缓存和 ModManager/dll-builds 下对应的 JSON 诊断文件。v2.6 包含 v2.5 的遗迹高难选项加载修复。

## v2.4 模组发现、联机与界面更新

- 保留深色布局，优化侧栏、页面切换、滚动、开关和模组排序的过渡。首页新增模组发现与联机入口。
- 移除作弊页的怪物血量开关。独立显血 BNP 和游戏原版设置不受影响。
- 修复 GameBanana 检索误报无结果，进入模组发现后按筛选条件自动加载图文列表。
- 加入 SavageWind-Coop 联机入口，支持指定的 SW 0.7.1-beta.1 构建。插件需另行获取，请先应用模组和高难度组件，再从联机页启动。本地分屏启动已验证，跨机器联机尚未验证。
- 保留特殊 CPU 兼容修复，识别已验证的 DLL 与 ID 组合，处理升级后残留的旧记录。

SW 0.6 如需清除旧版显血补丁，请先停用显血 BNP 并应用，再到「常规」中选择「还原旧版补丁」。


[下载安装包](https://github.com/FuyutsukiSDY/SavageWind-ModManager/releases/latest/download/manager-setup.exe) · [查看发布记录](https://github.com/FuyutsukiSDY/SavageWind-ModManager/releases)

- **模组发现**  参考 [SWMM 的检索界面](https://github.com/ustruct/SWMM/blob/main/app/src/ui/browser.rs)，从 [GameBanana](https://gamebanana.com/) 按 Switch 或 Wii U 检索。留空可浏览榜单。请核对作者、版本和文件说明，再下载导入。导入后仍需勾选并应用。离线可继续使用本地模组。
- **制作 BNP**  填写模组信息，选择只含改动资源的文件夹。支持 Switch 标题 ID 目录、romfs、aoc1，以及 Wii U 的 content 和 aoc/0010。请把输出保存在源目录外。工具会打包目录内的资源，不会自动对比原版或生成参数差分日志。
- **排序**  拖住左侧点阵手柄到同组目标行后松开，也可点右侧上下箭头微调。调整后点击「应用模组」。

## 模组优先级与冲突预检

同一组内**最上方优先**。拖动左侧手柄或点上下箭头调整顺序。旧方案显示顺序会反转，实际覆盖关系不变。有底包时底包优先，其次为 UKMM / SWMM / Wii U，再到 BNP。无底包时按统一列表从上到下优先。专用兼容补丁沿用各自的合并规则。

勾选模组后点「冲突预检」，结果显示在开关旁。点「查看详情」可查看路径与参数。调整选择、顺序或组件后，请重新预检。

| 标记 | 含义 |
| --- | --- |
| 🔴 冲突或需补丁 | 存在覆盖风险、缺少依赖或试合并失败 |
| 🟡 已合并 | 临时目录试合并已通过，仍需点击「应用模组」 |
| 🟢 兼容 | 预检范围内未发现冲突 |
| 🟠 同参数 | 参数取值不同，组内优先级决定覆盖关系 |

资料不足时显示灰色「待确认」。检查范围包括清单、可读取的 BNP 参数日志和部分 UKMM 参数。游戏内表现、DLL 和剧情兼容性仍需实测。

- 「组件」可查看转换记录和选配内容。方案保存勾选、顺序和组件，载入后点击「应用模组」。
- 「导出 UKMM」生成相对于所选底包的附加资源包。使用时需要同一底包，请勿重复启用原附加包。导出不包含 DLL、作弊或高难度设置。
- 首次转换和试合并需要时间，重复操作会复用已校验的分层缓存。

感谢 [BCML](https://github.com/NiceneNerd/bcml) 的 BNP 格式和合并机制、[UKMM](https://github.com/GingerAvalanche/ukmm) 的合并工具与 [Zstd 字典](https://github.com/GingerAvalanche/ukmm/blob/master/crates/uk-mod/data/zsdic)、[PyYAML](https://github.com/yaml/pyyaml) 和 kento1911 的 [Guardians of the Kingdom](https://gamebanana.com/mods/716804)。守护者助战包含守护者 amiibo 召唤和狼林克生命无限。详见 [原作者说明](src/gameplay/Guardians-Readme.txt)。

## 使用地图和模组补丁

在「存档」页点击「地图导航」。首次打开时按提示从当前游戏目录生成地图数据，之后可离线查看地图和存档进度。

SW 0.6 的旧 CPU 兼容构建 `6b368760feeef2a0` 可在「模组」中重新适配 DLL。管理器使用本机游戏文件生成并校验对应整合包的补丁。终焉之诗原包及林可儿动作版也会应用后页武器词条保存修复，近战、弓和盾各支持 60 格。

## 下载及更新
从[正式发布页](https://github.com/FuyutsukiSDY/SavageWind-ModManager/releases/latest)下载 manager-setup.exe，选择游戏目录安装。启动后在后台检查本仓库的签名清单；发现新版会在窗口标题提示，可在「更新与回滚」下载。离线或服务不可用时正常使用，不会自动下载或安装。旧日期版继续使用原有更新入口迁移到 v1.0；安装方式由旧客户端决定。

## 后续发版
修改 src 下对应代码，递增 src/version.txt 中的两段数字版本（1.0、1.1、1.2，以此类推）。在 Windows x64 安装 Python 3.12 和 .NET Framework 4.x，从 v3.182879 的 Release 下载 manager-dependencies.zip 依赖包到本目录。运行以下命令。签名工具可用 PowerShell 7。
```powershell
python -m pip install py7zr==1.1.4 pyinstaller==6.22.3 oead==1.3.0 evfl==1.3.0 rstb==1.2.2
python build.py
```
本地构建完成后运行 out/manager-setup.exe。仅维护者发布在线更新时，需另行运行 sign.ps1 和 test-signature.ps1 完成签名及验证。每次将 out 下的 manager-setup.exe、manager-version.txt、manager-version.sig 和从 compat 原样复制的 manager-release.txt、manager-release.sig 上传至对应的 v主版本.次版本 标签。后两个文件固定指向旧客户端迁移包，请保留迁移标签和附件。发布为正式 Release，设置为 Latest。不要重新打包整套游戏。客户端使用公开的 releases/latest/download 地址检查，使用指定版本标签下载相应安装包。玩家若已安装相同或更高版本，不会降级。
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

v1.4 至 v2.3 可在「作弊」中切换「始终显示怪物血量数字」。SW 0.6 在退出游戏后点击开关即应用，关闭可还原当前模组对应的 DLL。提供原生显血配置的 SW 0.7 使用游戏设置，点击「保存设置」生效。

SW 0.7 每夜版 202612070021（构建 82b4531e3d8307d8）支持单第二荒野、第二荒野＋林可儿、第二荒野＋失落遗迹和三合一的已识别 DLL。已应用模组的用户可在「模组」页点击「重新适配 DLL」。管理器使用本机编译缓存并核对输出文件，其他构建会显示各自的适配状态。
