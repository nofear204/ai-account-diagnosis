# 观势台

观势台（Skill 技术名：`ai-account-diagnosis`）是一个面向课堂演示和个人测试的 Codex Skill：在账号本人授权登录的前提下，读取单个抖音创作者中心的可见数据，自动导出近 30 天官方短视频指标，完成可追溯的诊断，并生成可离线播放的深色可视化驾驶舱。

## 主要能力

- 自动识别号主扫码登录后的创作者中心
- 自动读取账号首页与数据总览
- 自动导出并校验《数据表现_短视频全量指标.xlsx》
- 自动导出失败时，在扫描页上传官方 Excel 或继续基础报告
- 确定性计算六维分数、证据、问题优先级和 7 天动作
- 可选调用 DeepSeek，对已有证据生成受约束的中文解读
- 深色驾驶舱、逐层揭示、滚动触发内容和 30 天液态海浪
- 缺失数据保持未提供，不按零计算，不编造行业基准
- 官方导出中的 `-`、`—`、`N/A` 等缺失标记自动转换为 `null`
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

**号主扫码 → 自动采集 → 自动导出 30 天数据 → 计算诊断 → 生成 AI 解读 → 校验 → 生成并展示报告。**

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
- DrissionPage 不随本项目打包，而是由 `requirements.txt` 安装。DrissionPage 当前许可允许个人、学习及合法非盈利使用，未经版权持有人授权不得用于商业用途。使用前请自行阅读其许可和平台条款。

本项目是独立的个人测试工具，不代表抖音、DeepSeek 或任何平台的官方产品，也未获得这些平台的官方认可。
