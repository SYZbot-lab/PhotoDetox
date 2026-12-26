# Run PhotoDetox on the user's Mac

When asked to launch PhotoDetox, follow this workflow regardless of agent brand. If asked only to review or explain the project, do not run it.

1. Work on the user's local Mac in a clean, trusted checkout of the requested repository. Use a private, non-synced folder. Do not use a remote runner, public site or shared folder. Keep all existing work and reports intact. If you only have chat or cloud access, tell the user to download the source ZIP, extract it on their Mac and double-click Start.command.
2. From the repository root run `/bin/zsh -f ./Start.command --agent` once. This checks the environment, prepares missing dependencies and opens the private loopback page in the default browser. The user handles Apple sign-in there. For diagnostics only, use `--check` (no install), `--prepare` (setup without sign-in) or `--demo` (offline preview).
3. On HANDOFF stop interacting with the app. Tell the user “PhotoDetox 使用非官方接口，自动访问可能违反 iCloud 条款并导致账户受限。请先阅读浏览器提示，不想登录可点退出。密码和验证码只在本次打开的本机页面输入，别发到聊天里。扫描完会自动打开选片页。若没看到窗口，请双击 Start.command。” HANDOFF only confirms a launch request. Never report that scanning finished based on it.
4. If Swift is missing, explain that Apple Command Line Tools are required. Offer the system installer via `xcode-select --install` with permission. If opening the browser is blocked, give the user the local Start.command path. Do not bypass OS protections or retry logins.
5. Never request, inspect, log or forward passwords, Apple verification codes, session files, private reports, thumbnails or Terminal screenshots. Do not send keystrokes to the sign-in window or capture its output. Do not modify or delete cloud photos. Scans are read-only. Never operate the live review page or submit cleanup requests. Only the user confirms deletion in their browser. Leave the browser to the user.

The scan needs macOS 15 or later. The first run can download uv, Python 3.12 and the project's Python dependencies. Setup uses a private directory in the checkout. Never commit the runtime, scans or personal data. Use synthetic tests only.
