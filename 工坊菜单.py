# -*- coding: utf-8 -*-
"""主菜单构建与菜单动作工具（从 核工坊Qt.py 拆出）。

菜单每次弹出都是新建-销毁（动作以菜单为父对象，避免 QAction 累积）；
这里只负责构建与连接，不持有主窗状态。
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMenu


def 加动作(菜单, 文本, 命令, 提示=None, 键=None):
    """往菜单里加一个动作。

    父对象必须是**菜单**而不是主窗：菜单用完就销毁，
    挂在主窗上的动作不会被回收 —— 每开一次菜单就往主窗里堆
    四十来个 QAction，反复点几次内存就 steadily 涨上去。

    `键` 只在菜单右侧显示成快捷键提示，**不参与按键分发**：

    · 不能用「拼进文字」的做法（`"运行\\tF5"`）—— 那样所有依赖
      `动作.text()` 的代码与测试都会拿到带制表符的名字，很难看。
    · 也不能用默认的 setShortcut：那会把键注册到窗口级，
      与 _绑快捷键 里的 QShortcut 撞车，同一个键触发两次
      （F5 一次起两个进程）。
    · 正确做法是 setShortcut 之后把它限定成 WidgetShortcut ——
      只有当焦点在**这个菜单**上时才可能生效，而菜单是模态弹层、
      弹出期间 QShortcut 不参与分发，两者不会同时触发。
      菜单右侧照样会把键序列画出来，用户看得到。
    """
    动作 = QAction(文本, 菜单)
    if 提示:
        动作.setToolTip(提示)
    if 键:
        动作.setShortcut(QKeySequence(键))
        动作.setShortcutContext(Qt.WidgetShortcut)
    动作.triggered.connect(lambda _=False, c=命令: c())
    return 动作


def 建主菜单(窗):
    """把主菜单建好并返回（不弹出）。

    单独抽出来是为了能测：`弹主菜单` 会 exec() 阻塞在模态循环里，
    测试拿不到菜单对象，也就没法断言「帮助菜单里到底有没有那几项」。
    拆开之后测试可以拿到菜单逐个检查条目。
    """
    菜单 = QMenu(窗)
    # 勾选态的回填清单：菜单每次弹出都**重建**（见 弹主菜单 的 deleteLater），
    # 但重建只保证「这一刻读到的状态」正确；同一份菜单若因某种原因
    # 被复用，或者菜单打开期间状态被快捷键改掉，仍需要每次 aboutToShow
    # 再按真实值重填一遍。清单和回填都留着，代价是一次几十项的比较。
    窗._勾选回填 = []
    文件 = 菜单.addMenu("文件")
    for 名, 命令, 键 in (
        ("新建", 窗.新建, "Ctrl+N"),
        ("打开…", 窗.打开文件, "Ctrl+O"),
        ("快速打开…", 窗.快速打开, "Ctrl+P"),
        ("打开文件夹…", 窗.选择项目目录, None),
        ("保存", 窗.保存当前, "Ctrl+S"),
        ("另存为…", 窗.另存为, "Ctrl+Shift+S"),
        # 导出成 Python：给「想看看核语言到底被翻译成了什么」
        # 或者「想拿去用别的 Python 工具跑」的人。
        ("导出为 Python…", 窗.导出为Python, "Ctrl+Alt+E"),
        # F2 早就绑好了，菜单里却一直找不到 —— 快捷键只有会背的人用得上。
        ("重命名…", 窗.重命名当前, "F2"),
        ("关闭标签", 窗.关闭当前, "Ctrl+W"),
        ("退出", 窗.退出, None),
    ):
        文件.addAction(加动作(文件, 名, 命令, 键=键))

    最近 = 文件.addMenu("最近打开")
    窗._最近菜单 = 最近
    # 只列**磁盘上真的还在**的路径（P2-27）。
    # 配置里那份 窗.最近 是跨会话累积的：临时文件被删、U 盘拔掉、
    # 项目改名之后，那里的条目就成了死链接 —— 点开只会弹「文件不存在」。
    # 这里顺手把失效项从内存里摘掉（下次 存配置 就落盘清理了），
    # 并在菜单底部给一个明确的清理入口，不用用户自己去翻配置文件。
    #
    # 填充逻辑抽成方法：加最近() 会延后重填一次，否则本次会话里
    # 新保存/新打开的文件要等重启才出现在「最近打开」里。
    窗._填最近菜单(说失效=True)
    菜单.addSeparator()

    编 = 菜单.addMenu("编辑")
    # 快捷键提示用 QKeySequence 的标准键取，不手写字符串：
    # 「重做」在 Windows 上是 Ctrl+Y、别的平台上是 Ctrl+Shift+Z，
    # 写死哪一个都会在另一半平台上骗人。这几项本身走的是
    # QPlainTextEdit 自带的标准键，这里只负责把键面画出来。
    for 名, 命令, 标准键 in (
        ("撤销", 窗.撤销, QKeySequence.Undo),
        ("重做", 窗.重做, QKeySequence.Redo),
    ):
        编.addAction(
            加动作(编, 名, 命令, 键=QKeySequence(标准键).toString())
        )
    编.addSeparator()
    for 名, 命令, 标准键 in (
        ("剪切", 窗.剪切, QKeySequence.Cut),
        ("复制", 窗.复制, QKeySequence.Copy),
        ("粘贴", 窗.粘贴, QKeySequence.Paste),
        ("全选", 窗.全选, QKeySequence.SelectAll),
    ):
        编.addAction(
            加动作(编, 名, 命令, 键=QKeySequence(标准键).toString())
        )
    编.addSeparator()
    for 名, 命令, 键 in (
        ("注释 / 取消注释", 窗.切换注释, "Ctrl+/"),
        ("查找 / 替换…", 窗.查找, "Ctrl+F"),
        ("在项目中查找…", 窗.在项目中查找, "Ctrl+Shift+F"),
        ("转到行…", 窗.跳到行, "Ctrl+G"),
    ):
        编.addAction(加动作(编, 名, 命令, 键=键))
    菜单.addSeparator()

    码 = 菜单.addMenu("代码")
    for 名, 命令, 键 in (
        ("折叠当前块", 窗.折叠当前, "Ctrl+Shift+["),
        ("展开当前块", 窗.展开当前, "Ctrl+Shift+]"),
        ("全部折叠", 窗.全部折叠, "Ctrl+Shift+9"),
        ("全部展开", 窗.全部展开, "Ctrl+Shift+0"),
    ):
        码.addAction(加动作(码, 名, 命令, 键=键))
    菜单.addSeparator()

    运 = 菜单.addMenu("运行")
    for 名, 命令, 键 in (
        ("运行", 窗.运行, "F5"),
        ("停止", lambda: 窗.停止(), "Shift+F5"),
        ("检查语法", 窗.检查语法, "F9"),
        ("未定义清单", 窗.打开未定义清单, None),
    ):
        运.addAction(加动作(运, 名, 命令, 键=键))
    菜单.addSeparator()

    视 = 菜单.addMenu("视图")
    # 主题两项也画成勾选态：和下面几个开关同一套观感，
    # 点开菜单一眼看得出「现在是深色还是浅色」，不用先点一下再看界面。
    for 名 in ("深色", "浅色"):
        动作 = 加动作(视, 名 + "主题", lambda n=名: 窗.换主题(n))
        动作.setCheckable(True)
        动作.setChecked(窗.主题名 == 名)
        视.addAction(动作)
        # 这两项是**互斥**的：点「浅色」时 Qt 只会勾上它，
        # 不会自动取消「深色」—— 必须每次弹出前按 主题名 重填一遍。
        窗._勾选回填.append((动作, lambda n=名: 窗.主题名 == n))
    视.addSeparator()
    # 这几项是**开关**，用可勾选动作，并在打开菜单时按真实状态回填。
    # 以前它们全是普通动作：点开菜单看不出「项目栏现在到底开没开」，
    # 只能点一下再观察界面上有没有变化 —— 而「显示行号」这种
    # 改变很细微，不盯着看根本分不出刚才那一下是开还是关。
    for 名, 命令, 状态取值 in (
        ("项目栏", 窗.切换项目栏, lambda: 窗._项目可见),
        ("语法对照表", 窗.切换对照表, lambda: 窗._对照可见),
        ("运行窗口", 窗.切换运行窗, lambda: 窗._运行可见),
        ("显示行号", 窗.切换行号, lambda: 窗.显示行号),
        ("显示缩进参考线", 窗.切换缩进线, lambda: 窗.显示缩进线),
    ):
        动作 = 加动作(视, 名, 命令)
        动作.setCheckable(True)
        try:
            动作.setChecked(bool(状态取值()))
        except (AttributeError, RuntimeError):
            pass
        视.addAction(动作)
        窗._勾选回填.append((动作, 状态取值))
    视.addSeparator()
    for 名, 命令, 键 in (
        ("增大字号", lambda: 窗.改字号(1), "Ctrl+="),
        ("减小字号", lambda: 窗.改字号(-1), "Ctrl+-"),
        ("版本控制", 窗.版本控制面板, None),
    ):
        视.addAction(加动作(视, 名, 命令, 键=键))
    菜单.addSeparator()

    助 = 菜单.addMenu("帮助")
    for 名, 命令 in (
        ("语法速查", 窗.语法速查),
        ("打开说明文档", 窗.打开说明文档),
        ("版本历史", 窗.版本历史),
        ("打开版本记录", 窗.打开版本记录),
    ):
        助.addAction(加动作(助, 名, 命令))
    助.addSeparator()
    助.addAction(加动作(助, "关于核工坊", 窗.关于))
    菜单.addSeparator()

    菜单.addAction(加动作(菜单, "设置…", 窗.打开设置, 键="Ctrl+,"))
    # 每次弹出前把各勾选项按真实状态重填（见 文件 菜单上面那段说明）
    菜单.aboutToShow.connect(窗._刷新菜单勾选)
    return 菜单
