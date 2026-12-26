# PhotoDetox

**Your camera roll needs a detox.**  
An iCloud Photos review tool for Mac with optional experimental cleanup. Compare similar shots, spot screenshots and choose your keepers. Offline copies are read-only. The current interface is in Chinese.

> [!WARNING]
> **登录前请先了解风险**
>
> PhotoDetox 是独立实验项目，未获 Apple 或云上贵州授权。它通过 [pyicloud](https://github.com/timlaing/pyicloud) 自动访问 iCloud 的非官方接口。这种访问可能违反适用的服务条款，账户或服务访问可能受到限制。免费使用和开源许可不会免除这些风险。请查看[中国大陆条款](https://www.apple.com/legal/internet-services/icloud/cn_si/gcbd-terms.html)或[其他地区适用条款](https://www.apple.com/legal/internet-services/icloud/)。
>
> 请仅使用自己的账户。本机程序会处理你的 Apple 账户、密码和验证码。不要把它们发给 AI 助手或项目作者。**扫描不会删除照片。确认清理后，删除会同步到其他设备，永久删除无法撤销。** 请先独立备份重要照片。
>
> 不想登录？可以直接打开[离线演示](demo/index.html)。
>
> **Unofficial project.** Automated iCloud access via pyicloud may violate applicable terms and lead to account restrictions. The local client handles your credentials. Never share them with an agent. Deletions sync across devices. Back up important photos first.

## 把这个仓库链接发给你的 AI 助手

> 请按 README 在我的 Mac 上启动 PhotoDetox。登录时交给我操作。

助手需要能在这台 Mac 上下载项目、执行命令和打开浏览器。请在自动打开的 PhotoDetox 本机页面阅读风险提示，确认地址以 `http://127.0.0.1:` 开头，再自行登录。请勿把密码、验证码或私密链接发给助手。

**给 Agent 的启动指令** · 获取可信源码后，在用户本机的项目根目录执行以下命令。看到 HANDOFF 就把操作交还给用户，不要读取登录窗口或私人核对单。详见 [AGENTS.md](AGENTS.md)。

~~~sh
/bin/zsh -f ./Start.command --agent
~~~

如果助手只能聊天，下载并解压源码，在 Mac 上双击 **Start.command**，会短暂打开终端准备环境，之后在浏览器内操作。

## 先试一下

解压项目，打开 [启动预演](demo/start.html)，点「自动播放」。可以在「浏览器预演」和「旧版终端」之间切换。两种预演都使用模拟数据，不会接收密码或连接 iCloud。真实扫描请使用上面的启动方式。

只想试选片，直接打开 [模拟相册](demo/index.html)。这份演示使用代码绘制的 11 张模拟图，无需登录或安装依赖。请把 HTML 和旁边的 previews 文件夹放在一起。

想体验大量照片时的跳转，打开 [240 页演示](demo/240.html)。它复用 11 张模拟图，生成 5,520 个模拟条目。首次从第 213 页开始，前面有 6 页尚未完成。点进度条打开总览，切换「只看未完成」即可查漏。

- 点击图片放大，用左右键切换，按 K 勾选保留。开启并排对比可以固定一张作参照。
- 每组相似照片或连拍至少推荐一张可选照片。难分高下时标「推荐 · 请复核」，一键采纳也会勾选它。请留意不同表情、实况动作和文字。收藏、已编辑或组内不同画面可能有多张推荐。截图按用途单独判断。
- 绿色勾选表示手选，紫色表示「一键采纳本页」。撤销采纳会保留手选。演示图上的推荐为预设示例。
- 用右上角的左右箭头翻页，或点当前页码，输入目标页码后按回车。翻页只保存草稿。
- 点击「完成本页」后，整页需要核对的照片都计入已整理张数。如有确认弹窗，确认后才计入。修改已完成页的勾选时，该页回到草稿。选片不会删除照片。
- 想先休息，点「保存进度」→「保存到电脑」。进度文件包含勾选和页码，不含照片。请同时保留原来的核对页面和预览文件夹。
- 下次打开同一份核对单。如果没自动接上，点「保存进度」→「打开上次的进度」，核对后再恢复。
- 完成一页就能点进度条旁的「查看结果」。只统计已完成的页面，点「返回整理」会回到原处。最后一页确认后，结果会自动打开。
- 演示里如果有未勾选的照片，点「开始清理」可以体验选择删除方式和确认的过程。演示不会删除照片或释放空间。新扫描的个人图库支持下方的实验性清理流程。旧报告和演示不能提交删除。
- 据 [Apple 说明](https://support.apple.com/zh-cn/108922)，「最近删除」中的照片不计入 iCloud 储存空间。超出 iCloud 储存上限时，删除的照片可能立即无法恢复。


## 清理 iCloud 照片（实验功能）

**只删除已完成页面里未勾选的照片。删除会同步到其他设备，永久删除无法撤销。** 两种方式只通过了模拟测试，未在真实账户验证。请先独立备份重要照片。不要用珍贵照片试验。

1. 在「查看结果」里点「开始清理」，选择「移到最近删除」或「永久删除」。永久删除会先移入「最近删除」，再尝试永久删除这一批。不会清空整个相簿。
2. 核对保留和删除数量，在页面上确认删除。清理会沿用扫描时的登录，直接显示核实结果。请勿让助手代为确认。
3. 每批最多 50 张。中断时可能只完成一部分。永久删除请求可能被拒绝或无法核实，照片可能仍在「最近删除」。请在 iCloud 检查，切勿直接清空相簿。

选片和清理期间请保留浏览器页面。页面只连接这台 Mac 上的临时服务，请勿分享网址。闲置一小时、关闭程序或 Apple 登录失效后，需要重新登录并扫描。长时间离开前，请保存整理进度。重新扫描会生成新批次，旧进度只适用于原来的报告。

每次扫描只允许提交一次，提交后请重新扫描。离线打开报告只能选片。若照片有变化或缺少唯一标识，程序会停止清理或仅供选片。cleanup.log 含私人记录标识，请勿分享。

## 整理 iCloud 照片

1. 需要 macOS 15 或更新版本和 Apple 命令行工具（含 Swift）。首次启动会在项目的 `.photodetox` 目录准备依赖。缺少 Python 3.12 时，程序会尝试用 uv 自动下载，必要时先通过系统 Python 安装项目专用的 uv。
2. 在本机浏览器页面输入 Apple 账户、密码和需要的验证码。程序会尝试自动识别账户地区。只有识别不了时，才会请你选择「中国大陆」或「其他地区」。程序不会自动换地区重试密码。
3. 默认扫描全部照片。也可选最近 1 个月、最近 3 个月、最近 6 个月、最近 1 年或自定义日期。按 Mac 所在时区的拍摄日期筛选，包含起止两天。近期范围从今天往前推相应月数，遇到没有对应日期的月份取月末。按日期从新到旧读取目录，连续遇到 200 张早于起始日的有效照片就停止。缺失或无法解析的日期不计入这 200 张。范围外或日期无法识别的照片不下载预览。如果没找到匹配照片，程序会从目录另一端再检查最多 200 张照片，找到匹配项就继续扫描。目录严重乱序仍可能漏选。没有匹配结果时，可在登录有效期内直接换范围重扫。
4. 每读完 200 张先检查有没有相似照片或截图。有结果就自动进入选片页，之后每读完 500 张更新一次。右上角显示扫描进度和新增数量，选片页会自动更新。放大、对比或确认时，更新会等到操作结束。登录时闲置 15 分钟会退出。网络中断、日期没有匹配或本机分析失败后，页面保留本次登录，最多等待 1 小时。可直接重新扫描或更换范围。限流时请等倒计时结束，程序不会自动重试。重新扫描会从头开始，需要重新选片。
5. 扫描结束后，完整结果会在当前页面自动显示。完整扫描会跨批次比较。仍在结果里的照片保留勾选，内容变化的组需要重新核对。新照片或待核对的组所在页面不会自动算作完成。扫描中无法删除。

**仅整理已同步到 iCloud 的照片。** 程序在 Mac 上分析预览图。扫描张数只统计成功读取的照片。当前不支持视频、隐藏项目、共享图库和完整实况动画。

登录或读取可能因接口变化而失败。程序会在结束时尝试退出登录并清理临时会话。强制退出可能中断清理。

真实核对单默认保存在访达的 `~/Library/Application Support/PhotoDetox/Reports` 中，与项目源码分开。核对单和预览文件夹含私人图片、文件名和拍摄时间。请避开共享目录和自动同步的云盘，勿将真实报告公开。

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
