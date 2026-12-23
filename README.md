# 观势台

观势台（Skill 技术名：`ai-account-diagnosis`）是一个面向课堂演示和个人测试的 Codex Skill：在账号本人授权登录的前提下，读取单个抖音创作者中心的可见数据，自动导出近 30 天官方短视频指标，完成可追溯的诊断，并生成可离线播放的深色可视化驾驶舱。

## 主要能力

- 自动识别号主扫码登录后的创作者中心
- 自动读取账号首页与数据总览
- 自动展开“昨天 / 近7天 / 近30天”和直播等后台可见时间口径
- 自动进入近期作品明细，读取总览、流量来源、观众分析、性别年龄地域兴趣与评论热词
- 自动导出并校验《数据表现_短视频全量指标.xlsx》
- 自动导出或校验失败时，自动使用已采集数据继续生成基础报告，不等待人工上传
- 确定性计算六维分数、证据、问题优先级和 7 天动作
- 有官方同类作者百分位或明确基准时优先使用；缺少基准但已有真实数据时，使用界面明确标注的观势台启发式评分
- 可选调用 DeepSeek，对已有证据生成受约束的中文解读
- 深色驾驶舱、逐层揭示、滚动触发内容和 30 天矩形柱逐日回放
- 作品级流量与观众数据按播放量加权汇总；账号级粉丝画像仍严格尊重平台 300 粉门槛
- 缺失数据保持未提供，不按零计算，不编造行业基准
- 官方导出中的 `-`、`—`、`N/A` 等缺失标记自动转换为 `null`
- 兼容后台“万/亿”同类比较值、多种粉丝画像门槛文案，以及“粉丝净增”缺失或显示横杠的总览状态；优先改用创作者首页同期净增，两边都缺失时保留为空并继续生成基础报告
- 解析失败时保留原阶段进度、真实错误与原始数据目录
- 转化数据或目标缺失时，7 天计划自动切换为有证据的小实验，不假设咨询目标

## 环境要求

- Windows 10/11
- Microsoft Edge
- Python 3.11 或更高版本
- 支持本地 Skill 的 Codex 桌面版

## 安装

把 `ai-account-diagnosis` 文件夹放入：

```text
C:\Users\你的用户名\.codex\skills\ai-account-diagnosis
```

安装 Python 依赖：

```powershell
cd "$env:USERPROFILE\.codex\skills\ai-account-diagnosis"
python -m pip install -r requirements.txt
```

重启 Codex 后，可以使用：

```text
使用 $ai-account-diagnosis 诊断一个抖音账号
```

## Windows 桌面版（无需 Codex 或 Python）

仓库内的 `launcher/` 提供独立的 Windows 桌面启动器。它会在发布时把 Skill、Python 3.12 嵌入式运行时、DrissionPage 和 openpyxl 一起装进一个压缩包；接收者解压后只需双击 `观势台.exe`，不用安装 Codex、Python，也不用打开终端。

构建命令：

```powershell
powershell -ExecutionPolicy Bypass -File launcher\build_windows.ps1 `
  -PythonExe "C:\Path\To\python.exe"
```

构建机需要 Python 3.11 或更高版本、Windows PowerShell 5.1+ 与 .NET Framework 4 编译器；接收者只需要 Windows 10/11 和 Microsoft Edge。脚本会生成：

```text
dist\观势台-Windows\观势台.exe
dist\观势台-Windows.zip
dist\观势台-Windows.sha256.txt
```

桌面启动器会显示四个阶段、实时进度、停止按钮、最近报告、诊断记录和运行日志，并自动打开 DeepSeek 配置页、扫码页和最终报告。诊断完成后主按钮会变成“扫描新账号”：每轮都会创建全新的浏览器会话并重新扫码，不沿用上一个抖音账号的登录状态；DeepSeek Key 仍复用当前 Windows 用户已保存的配置。如果原始数据已经采集、但标准化或报告渲染失败，错误页右侧按钮会自动变成“复用原始数据”，点击后无需再次扫码，直接使用本机快照重新生成报告；命令行对应 `--reuse-raw --no-wait-export`。命令行版本切换账号时，请传入新的 `--profile` 目录或清理旧测试配置目录。发布包不包含任何用户的 API Key、浏览器配置、原始快照或诊断结果。当前 exe 未做商业代码签名，公开分发时 Windows SmartScreen 可能提示未知发布者；正式对外发布需要配置代码签名证书。

## 第一次配置 DeepSeek

第一次运行真实账号流程时，会自动打开仅限本机的配置页面。页面只要求填写自己的 DeepSeek API Key，并固定使用：

- 接口：`https://api.deepseek.com/v1`
- 模型：`deepseek-chat`

Key 测试成功后使用当前 Windows 用户的 DPAPI 加密，保存在：

```text
C:\Users\你的用户名\.ai-account-diagnosis\config.json
```

不需要 AI 解读时可以直接跳过配置，系统会继续使用规则文案。

## 直接运行

```powershell
python scripts\run_douyin_flow.py `
  --profile .state\browser-profile\douyin `
  --output-dir out\auto-flow `
  --port 8765
```

流程为：

**号主扫码 → 自动采集 → 自动导出 30 天数据 → 计算诊断 → 生成 AI 解读 → 校验 → 3D 粒子诊断页 → 六维行星全景页 → 完整报告。**

`--max-work-details` 控制自动展开多少条作品明细，默认 6 条，并默认按播放量挑选“数据最多的 6 条”；加 `--work-selection recent` 可改为最近发布的 6 条，传 `0` 可以只读取账号总览。

粒子诊断页默认进入六维行星页；行星页顶部保留“完整报告”入口，需要查看明细表、30 天矩形柱和七天计划时可继续进入原来的长报告。

完整报告页右上角提供“返回星系”，星系页顶部可返回“三维页”。“重播开场”会回到三维粒子页，重新播放粒子开场、六维星系导览和结论卡，但不会重新读取抖音账号；真正扫描新账号请回到桌面启动器点击“扫描新账号”。

`--browser` 可以填浏览器可执行文件路径，也可以直接使用别名 `edge` 或 `chrome`。完成后本地报告默认继续服务 45 秒，足够播放完整揭示与自动导览；需要一直保留时使用 `--serve-after-complete 0`。

## 运行测试

```powershell
python -m unittest discover -s tests -v
```

## 数据与隐私边界

- 一次只处理一个账号，不做批量采集或同行账号抓取。
- 不索取密码、验证码，不导出 Cookie，不调用未公开的内部接口。
- 只读取号主本人登录后正常可见的页面和本人有权使用的官方导出。
- 遇到验证码、访问限制或页面变化时停止，不绕过访问控制。
- 不把缺失值写成零，不把演示数据称为真实数据。
- 不把真实账号报告、原始页面快照、Excel 导出或本地模型配置提交到公开仓库。
- 外部模型只接收最小化诊断证据包，不接收账号 handle、Cookie 或原始页面。

## 第三方组件与许可

- 本项目原创代码采用 [MIT License](LICENSE)。
- Apache ECharts 5.6.0：Apache-2.0，许可文件位于 `assets/dashboard/vendor/LICENSE.echarts.txt`。
- echarts-liquidfill 3.1.0：BSD-3-Clause，许可文件位于 `assets/dashboard/vendor/LICENSE.echarts-liquidfill.txt`。
- Barlow Condensed：SIL Open Font License 1.1，许可文件位于 `assets/dashboard/fonts/OFL.txt`。
- 源码仓库通过 `requirements.txt` 安装 DrissionPage；生成的 Windows 桌面包会把 DrissionPage 及其依赖装入 `runtime`，供接收者离线启动。DrissionPage 当前许可允许个人、学习及合法非盈利使用，未经版权持有人授权不得用于商业用途。使用前请自行阅读其许可和平台条款。
- Windows 桌面包中的 Python 运行时来自 Python Software Foundation 的官方嵌入式发行版，许可文本随 `runtime/LICENSE.txt` 保留；其余依赖的许可文本保留在 `runtime/Lib/site-packages` 各包目录中。

本项目是独立的个人测试工具，不代表抖音、DeepSeek 或任何平台的官方产品，也未获得这些平台的官方认可。
