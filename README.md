# Recurring reminder App

一个尽量轻量的本地提醒工具：Python + Tkinter + JSON，无额外依赖。

## 运行

优先直接双击：

```text
dist\Recurring reminder.exe
```

这是真正的 Windows 图形应用入口，不会出现命令行窗口。

如果要用源码方式运行，也可以双击 `Recurring reminder.pyw` 或 `start_reminder.bat`。

也可以右键 `dist\Recurring reminder.exe`，发送到桌面快捷方式，把它当普通小应用使用。

## 功能

- 同时设置多个 Recurring reminder
- 每个提醒可设置标题、备注、间隔分钟数、循环次数
- 支持多段流程，例如 `学习,40` + `休息,15`，每段结束都会提醒
- 到点后弹出置顶提醒，并播放系统提示音
- 可为每个提醒选择本地铃声文件，优先推荐 `.wav`
- 支持暂停、继续、重置、编辑、删除
- 配置自动保存在 `timers.json`
- 应用图标文件位于 `assets\app_icon.ico`

## 打包为 exe（可选）

如果之后想双击运行，可以再安装 PyInstaller：

```powershell
pip install pyinstaller
pyinstaller --onefile --windowed reminder_app.py
```

打包后程序仍会在 exe 同目录保存 `timers.json`。
