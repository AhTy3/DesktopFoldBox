# DesktopFoldBox · 桌面折叠收纳盒

把散在 Windows 桌面上的文件按项目、用途或处理状态放进独立的盒子。常用文件留在手边，暂时用不到的盒子可以折叠。忘了文件在哪个盒子里时，用拼音或文件名就能跨盒查找。

**[下载 Windows x64 绿色版](https://github.com/AhTy3/DesktopFoldBox/releases/latest)** · [更新日志](CHANGELOG.md) · [反馈问题](https://github.com/AhTy3/DesktopFoldBox/issues)

## 效果预览

### 桌面收纳盒

![三个独立盒子分别显示项目资料、学习笔记和临时收件箱](docs/images/desktop-boxes.png)

拖入文件即可整理，按住 `Ctrl` 拖入可复制。每个盒子都能独立移动、缩放、折叠，也可以设成贴边抽屉或映射到已有文件夹。

### 跨盒搜索与悬停预览

![输入拼音 zhoubao 后显示来自两个盒子的周报，右侧是项目周报的文本悬停预览](docs/images/search-and-preview.png)

跨盒搜索有两个入口：按 `Ctrl+Alt+F`，或右键单击 **Windows 任务栏右下角的 DesktopFoldBox 托盘图标**，选「跨盒搜索」。两种方式都会打开独立窗口；盒子里的「搜索…」输入框只筛选当前盒子。

在跨盒搜索窗口中，可以用文件名、拼音或首字母查找。方向键选中后按回车打开，也可以右键定位到盒子，或把搜索结果直接拖到其他应用。盒内支持悬停预览、空格快览和 `F2` 重命名。

*预览图使用应用界面和示例文件。*

## 日常怎么用

| 场景 | 操作 |
| --- | --- |
| 临时收好桌面 | 建一个收件箱，把待处理文件先拖进去；盒子内按 `Ctrl+V` 可存入文件、截图、网址和文本。 |
| 一键显示或收起盒子 | 按 `Ctrl+Alt+D`。快捷键被占用时，也可以通过系统托盘操作。 |
| 找回收走的文件 | 按 `Ctrl+Alt+F` 跨盒搜索；只搜当前盒子时，直接用盒内搜索框。 |
| 自动整理桌面 | 在设置的「归纳」页配置规则。先用「试运行预览」查看文件预计去哪，再启用自动归纳。 |
| 固定一个常用目录 | 在盒子右键菜单选择「映射已有文件夹」，比如下载目录或当前项目目录。 |

应用还支持多屏布局记忆、配置备份与恢复，以及四套主题。配置备份包含设置、盒子布局和自定义主题，盒子里的文件需要另外备份。

## 下载与启动

支持 Windows 10 及以上的 x64 系统。在 [发布页](https://github.com/AhTy3/DesktopFoldBox/releases/latest) 下载 Windows x64 Portable ZIP，**完整解压**后运行 `DesktopFoldBox.exe`。发布页提供 `checksum.txt` 供校验。首次启动按向导选择存储位置，再创建需要的盒子。

## 从源码运行

在 Windows 上安装项目依赖后运行：

```powershell
python -m pip install -r requirements.txt
python main.py
```

用 `python scripts/build_release.py --portable-only` 构建绿色版。完成首次配置后，可运行 `python scripts/run_verify.py` 执行完整检查；单独跑测试可用 `python -m pytest`。实机验证步骤见 [Windows 验收清单](docs/windows-acceptance.md)。

本项目采用 [MIT 许可证](LICENSE)。
