![PhotoDetox · 在 Mac 上整理 iCloud 照片 · SYZbot-lab](media/photodetox.png)

在 Mac 上找出 iCloud 里的相似照片、连拍和截图。并排看一看，勾选想留下的。

**照片只在你的 Mac 上分析。** PhotoDetox 从 iCloud 读取预览图，不把照片上传给作者、第三方 AI 或其他云服务。登录、读取和确认删除时需要与 iCloud 通信。

[下载源码](https://github.com/SYZbot-lab/PhotoDetox/archive/refs/heads/main.zip) · [使用方法](#开始使用) · [作者 SYZbot-lab](https://github.com/SYZbot-lab)

![模拟选片动图。先手动勾选第一排右侧照片，再采纳本页推荐，手选会保留。](media/review.gif)

先手选，再点「一键采纳本页」。两组推荐都会勾上，你手选的那张也会留下。

## 开始使用

需要 macOS 15 或更新版本和 Apple 命令行工具。仅整理已同步到 iCloud 的照片，暂不支持视频、隐藏项目、共享图库或完整实况动画。

**想先试试？** 下载并解压源码，双击 `demo/index.html`。11 张示例图全部由程序绘制，无需安装、登录或联网。打开 `demo/start.html` 可以预演登录和扫描，`demo/240.html` 可以体验翻页。

**登录前请注意**　这是独立项目，未经 Apple 或云上贵州授权。通过 [pyicloud](https://github.com/timlaing/pyicloud) 自动访问非官方接口可能违反服务条款，导致账号或服务访问受限。请先阅读[中国大陆条款](https://www.apple.com/legal/internet-services/icloud/cn_si/gcbd-terms.html)或[其他地区条款](https://www.apple.com/legal/internet-services/icloud/)，并独立备份重要照片。

把下面这段话发给能在你 Mac 上运行命令的 AI 助手，或直接双击解压后的 `Start.command`。

> 请按 https://github.com/SYZbot-lab/PhotoDetox 的 README 在我的 Mac 上启动 PhotoDetox。打开本机页面后交给我操作，不要读取登录信息或查看我的照片。

1. 确认浏览器网址以 `http://127.0.0.1:` 开头。只在本机页面登录自己的 Apple 账户，别把密码、验证码或页面链接发给助手。
2. 选择日期范围。第一批结果出来就可以选片，右上角会显示扫描进度。推荐仅供参考，点图可放大并排比较。
3. 勾选想保留的照片，点「完成本页」。翻页只存草稿。**扫描和选片都不会删除照片。**

<details>
<summary>如何保存进度和继续整理？</summary>

点「保存进度」→「保存到电脑」。进度文件只记录选择和页码。保留原核对单和预览文件夹，下次打开同一份核对单，必要时点「打开上次的进度」。旧进度无法套用到新的扫描。

点页码可跳页，点进度条可找出未完成页。重新勾选已完成的页面后，需要再次确认该页。撤销采纳会保留手选。

</details>

## 清理 iCloud 照片

> [!WARNING]
> **已完成页面中，勾选的照片会保留，所有未勾选的照片会被删除。** 未完成页不受影响。删除会同步到开启 iCloud 照片的设备。永久删除无法撤销。
>
> 当前版本的两种删除流程仅通过模拟测试，尚未在真实账户上验证。请先独立备份重要照片。

扫描结束后，点「查看结果」→「开始清理」，核对数量并亲自确认。只有本次在线选片页可以提交删除，演示和离线报告都不能删除照片。

- **移到「最近删除」**　通常可在 30 天内恢复。超出 iCloud 容量上限时，照片可能立即无法找回。[Apple 说明](https://support.apple.com/zh-cn/108922)
- **永久删除**　先移入「最近删除」，再尝试永久删除这一批。不会清空整个相簿。

每批最多 50 张。中断时可能只处理了一部分。如果无法核实结果，请到 iCloud 检查，别直接清空相簿。

<details>
<summary>登录失效或清理中断怎么办？</summary>

选片和清理期间请保留浏览器页面。页面只连接这台 Mac 上的临时服务，请勿分享网址。闲置一小时、关闭程序或 Apple 登录失效后，需要重新登录并扫描。长时间离开前，请保存整理进度。重新扫描会生成新批次，旧进度只适用于原来的报告。

每次扫描只允许提交一次，提交后请重新扫描。离线打开报告只能选片。若照片有变化或缺少唯一标识，程序会停止清理或仅供选片。cleanup.log 含私人记录标识，请勿分享。

</details>

## 隐私与本机文件

照片比对、清晰度评估和截图文字识别都在 Mac 上完成，无需第三方模型密钥。本机程序会处理你的 Apple 账户、密码和验证码。请自己登录，避免把操作交给能读取屏幕的助手。

核对单保存在 `~/Library/Application Support/PhotoDetox/Reports`，其中包含预览图、文件名和拍摄时间。请勿分享或放入自动同步的云盘。

<details>
<summary>扫描范围、登录和故障排查</summary>

1. 需要 macOS 15 或更新版本和 Apple 命令行工具（含 Swift）。首次启动会在项目的 `.photodetox` 目录准备依赖。缺少 Python 3.12 时，程序会尝试用 uv 自动下载，必要时先通过系统 Python 安装项目专用的 uv。
2. 在本机浏览器页面输入 Apple 账户、密码和需要的验证码。程序会尝试自动识别账户地区。只有识别不了时，才会请你选择「中国大陆」或「其他地区」。程序不会自动换地区重试密码。
3. 默认扫描全部照片。也可选最近 1 个月、最近 3 个月、最近 6 个月、最近 1 年或自定义日期。按 Mac 所在时区的拍摄日期筛选，包含起止两天。近期范围从今天往前推相应月数，遇到没有对应日期的月份取月末。按日期从新到旧读取目录，连续遇到 200 张早于起始日的有效照片就停止。缺失或无法解析的日期不计入这 200 张。范围外或日期无法识别的照片不下载预览。如果没找到匹配照片，程序会从目录另一端再检查最多 200 张照片，找到匹配项就继续扫描。目录严重乱序仍可能漏选。没有匹配结果时，可在登录有效期内直接换范围重扫。
4. 每读完 200 张先检查有没有相似照片或截图。有结果就自动进入选片页，之后每读完 500 张更新一次。右上角显示扫描进度和新增数量，选片页会自动更新。放大、对比或确认时，更新会等到操作结束。登录时闲置 15 分钟会退出。网络中断、日期没有匹配或本机分析失败后，页面保留本次登录，最多等待 1 小时。可直接重新扫描或更换范围。限流时请等倒计时结束，程序不会自动重试。重新扫描会从头开始，需要重新选片。
5. 扫描结束后，完整结果会在当前页面自动显示。完整扫描会跨批次比较。仍在结果里的照片保留勾选，内容变化的组需要重新核对。新照片或待核对的组所在页面不会自动算作完成。扫描中无法删除。

登录或读取可能因接口变化而失败。程序退出时会尝试退出登录并清理临时会话。强制退出可能中断清理。

</details>

<details>
<summary>Agent 启动命令 · Developer notes</summary>

在用户 Mac 的项目根目录运行，看到 HANDOFF 就交还操作。不要读取登录窗口或私人核对单。详见 [AGENTS.md](AGENTS.md)。

~~~sh
/bin/zsh -f ./Start.command --agent
~~~

**Unofficial project.** Automated access may violate iCloud terms and restrict account access. Photo analysis runs on your Mac. Never share credentials with an agent. Deletions sync across devices. Both cleanup modes have only been tested with simulations. Back up important photos first.

## Run from source

Region selection is automatic when the sign-in response includes a recognized account country. If it is missing or unknown, the terminal asks once for a region. For troubleshooting, you can append `cn` or `global` to the command to set the region from the start. Auto mode starts Apple ID verification with the default global redirect address. It selects the iCloud service before account login. This experimental integration depends on the pinned pyicloud version.

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python photodetox.py icloud
~~~

PhotoDetox uses local Apple Vision feature prints and pixel comparisons, capture time, face quality, sharpness and exposure. Screenshot categories use local OCR. Similarity is approximate. Compare original details before you remove anything independently. Scanning is read-only. Only a live local review session can submit a cleanup after the user confirms in the browser.

## Tests

~~~sh
python test_launcher.py
python test_web_start.py
python test_pipeline.py
python test_streaming.py
python test_group.py
python test_region.py
python test_cleanup.py
node test_ui.cjs
python photodetox.py demo --out ./sample-run
~~~

Region tests simulate Apple responses with network calls blocked. The UI tests use a simulated DOM. The demo builder runs real Vision requests on synthetic drawings. No Apple account is required for these tests.

Dependencies include [NumPy](https://numpy.org/), [Pillow](https://python-pillow.org/), [iso3166](https://pypi.org/project/iso3166/) and [pyicloud](https://github.com/timlaing/pyicloud). They are installed separately. This project is independent of Apple.

</details>

---

[SYZbot-lab](https://github.com/SYZbot-lab) · [MIT License](LICENSE)

分享 PhotoDetox 时，欢迎注明作者 **SYZbot-lab**，并附上[原项目链接](https://github.com/SYZbot-lab/PhotoDetox)。
