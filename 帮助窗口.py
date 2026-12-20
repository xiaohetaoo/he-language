# -*- coding: utf-8 -*-
"""帮助相关的对话框（Qt 版）：版本历史、关于。

为什么单独一个文件：查找对话框、快速打开也都是各自一份，
主窗只负责「什么时候弹」，不塞界面细节。

样式上不写死任何颜色 —— 一律走 objectName 交给主题 QSS，
否则换到浅色主题时会变成看不见的浅灰（设置窗口踩过这个坑）。
"""

import hashlib
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
)

import 主题
import 界面核心
from 异常边界 import 可恢复异常

这里 = os.path.dirname(os.path.abspath(__file__))
版本根 = os.path.join(这里, "版本")


def 版本排序键(名):
    """把 v0.0.11 这类目录名排成有序 —— 按数字逐段比较，不是按字典序。

    字典序会把 v0.0.10 排到 v0.0.9 前面（'1' < '9'）。
    异常命名（非 v 开头、段里有非数字）一律退回字符串比较，不抛异常。
    """
    try:
        return (0, [int(x) for x in 名[1:].split(".")])
    except (ValueError, IndexError):
        return (1, 名)


def 找版本根(额外=None):
    """所有可能存在 版本/ 的目录，按优先级返回。

    为什么要找多个：打包成单文件 exe 后，源码文件都在临时解包目录
    (`sys._MEIPASS`) 里，而 `版本/` **没有**打进 exe（几十份源码快照
    会让体积翻好几倍，不值得）。所以要看：
      1. 程序自己所在目录（源码运行时就是这里）
      2. 打包解包目录（万一以后把 版本/ 打进去了）
      3. 调用方给的目录 —— 通常是主窗的「项目目录」
    这样从项目文件夹里跑 exe，版本历史照样看得到。
    """
    候选 = [版本根]
    打包目录 = getattr(sys, "_MEIPASS", "")
    if 打包目录:
        候选.append(os.path.join(打包目录, "版本"))
    if 额外:
        候选.append(os.path.join(额外, "版本"))
    出 = []
    for 路径 in 候选:
        if 路径 and 路径 not in 出:
            出.append(路径)
    return 出


def 已归档版本(额外=None, 带git=True):
    """返回 [(版本名, 归档时间, 文件数), …]，按版本号从旧到新。

    会合并多个 版本/ 目录里的内容（同名的以先找到的那份为准）。

    `带git=True` 时**再合并 git tag**（B-7）。这样：
    - 打包版 exe 里没有 `版本/`，但只要有 .git 也能列出全部版本
    - 老快照可以从仓库删掉，版本历史不会因此失去数据

    同名的以 `版本/` 里那份为准 —— 它有真实的文件数。
    """
    收集 = {}
    for 根 in 找版本根(额外):
        if not os.path.isdir(根):
            continue
        try:
            名们 = [d for d in os.listdir(根) if d.startswith("v")]
        except OSError:
            continue
        for 名 in 名们:
            路径 = os.path.join(根, 名)
            if not os.path.isdir(路径) or 名 in 收集:
                continue
            时间 = ""
            信息 = os.path.join(路径, "版本信息.txt")
            if os.path.isfile(信息):
                try:
                    # 版本信息.txt 一般是 归档版本.py 写的 UTF-8；但用户
                    # 完全可能用记事本另存成「UTF-8 带 BOM」或 ANSI(GBK)。
                    # 以前严格 utf-8 读，遇到这类文件抛 UnicodeDecodeError
                    # （外面只 catch OSError），版本历史对话框直接打不开。
                    # 走内核 读源码 的同一套探测（UTF-8-sig → UTF-8 → GBK）。
                    import 核 as 内核
                    文本 = 内核.读源码(信息)
                except (OSError, UnicodeDecodeError):
                    pass
                else:
                    for 行 in 文本.splitlines():
                        if 行.startswith("归档时间："):
                            时间 = 行.strip().split("：", 1)[1]
                            break
            文件数 = 0
            try:
                for _根, _子目录, 子文件 in os.walk(路径):
                    # 版本归档里如果有人放了目录联接，不能为了统计文件数
                    # 把项目外目录也走一遍；和快速打开/项目树同一口径。
                    _子目录[:] = [
                        d for d in _子目录
                        if not 界面核心.是链接或目录联接(
                            os.path.join(_根, d))
                    ]
                    文件数 += len(子文件)
            except OSError:
                # 某个归档目录权限异常/读不了，不能让整个版本历史打不开。
                文件数 = 0
            收集[名] = (名, 时间, 文件数)

    # **git tag**（B-7）—— 补上 `版本/` 里没有的版本。
    # 拿不到就跳过（没装 git / 不是仓库 / 打包版都走这条路）。
    if 带git:
        for 名, 时间, 文件数 in _git标签(额外):
            if 名 not in 收集:
                收集[名] = (名, 时间, 文件数)

    return sorted(收集.values(), key=lambda x: 版本排序键(x[0]))


def _git标签(目录=None):
    """读 git tag → [(版本名, 归档时间, 文件数), …]。

    拿不到就返回空列表 —— 这条数据源是**锦上添花**，
    不能因为它让版本历史打不开（没装 git、不是仓库、
    打包版没有 .git 都会走到这里）。
    """
    import subprocess
    import 版本控制
    出 = []
    # 和 版本控制._跑 用同一个 Git 路径：PATH 里没有 git、但装在
    # Program Files 时，版本面板能读状态，版本历史却读不到 tag —— 两处
    # 口径必须一致。找不到 git 就直接跳过这条数据源。
    git = 版本控制.找git()
    if not git:
        return 出
    try:
        结果 = subprocess.run(
            [git, "tag", "-l", "v*", "--format=%(refname:short)|%(creatordate:iso-strict)"],
            cwd=目录 or os.getcwd(),
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=6,
            # GUI 进程里起 git 不能闪黑窗：和 版本控制._跑 用同一个标志。
            creationflags=版本控制.无窗口标志())
    except (OSError, subprocess.SubprocessError):
        return 出
    if 结果.returncode != 0:
        return 出
    import datetime
    for 行 in (结果.stdout or "").split("\n"):
        行 = 行.strip()
        if not 行 or "|" not in 行:
            continue
        名, 时间 = 行.split("|", 1)
        # `v0.3.2` → 显示名同样保留 `v`。**不要在这里去掉**：
        # 版本/ 目录里的名字带 v，`_拼文本` 也按 `v当前版本` 标「← 当前」；
        # 以前 tag 去 v、目录留 v，同一个版本会显示两遍，而且 tag 那条
        # 永远标不出「当前」。
        名 = 名.strip()
        if not 名:
            continue
        if not 名.startswith("v"):
            名 = "v" + 名
        归档时间 = ""
        try:
            # `2026-12-02T09:54:47+08:00` → 显示用日期时间。
            # 直接格式化解析出的 datetime，保留 tag 自带时区，不再转时间戳
            # （以前返回 float，版本历史里直接显示成 1764… 一串数字）。
            时 = datetime.datetime.fromisoformat(
                时间.strip().replace("Z", "+00:00"))
            归档时间 = 时.strftime("%Y-%m-%d %H:%M")
        except (ValueError, OSError):
            归档时间 = ""
        # 文件数：git tag 没有这个概念，用 0 表示「只有版本记录，没有快照」
        出.append((名, 归档时间, 0))
    return 出


def _文件数说明(文件数):
    """版本历史里「文件数」那一列的文字。

    **0 不代表「这个版本没有文件」**（深度审查 D1 发现的问题）：
    0.3.4 起版本历史也从 git tag 读，而 tag 只给版本号和日期，
    没有「归档目录里有几个文件」这个概念 —— 那个数填的是 0。
    显示「0 个文件」会让用户以为这个版本是空的。

    所以 0 改成「只有版本记录（源码在 git 里）」。
    """
    if 文件数 <= 0:
        return "只有版本记录（源码在 git 里）"
    return "%d 个文件" % 文件数


def _找更新记录(路径=None):
    """找 `版本记录.md`。给了路径就用它；没给就按源码目录 / 打包解包目录找。"""
    if 路径:
        return 路径 if os.path.isfile(路径) else None
    for 基 in (这里, getattr(sys, "_MEIPASS", 这里)):
        候选 = os.path.join(基, "版本记录.md")
        if os.path.isfile(候选):
            return 候选
    return None


def _清成纯文本(md):
    """版本列表里的要点是 Markdown：去掉 ** 粗体与 ` 反引号，空白收成单空格。

    「更新历史」是只读纯文本框，不渲染 Markdown；直接显示 `**` 和反引号
    只会让满屏都是符号。
    """
    文 = md.replace("**", "").replace("`", "")
    return " ".join(文.split())


def 读更新历史(路径=None):
    """读 `版本记录.md` 的「版本列表」表 → [(版本, 日期, 要点), …]，最新在前。

    为什么解析表格而不是「发布说明」段落：版本列表是每个版本一行的
    速查表（版本 / 日期 / 一句话要点），37 个版本一屏能扫完；
    「## X.Y.Z 发布说明」是给 Release 用的长篇正文，塞进关于页太长。

    容错（文档是手写的，格式不会永远规整）：
      · 0.1.8 的要点里有一个没转义的 `|`（`函数表|方法表`），按 `|` 切
        会多出一列 —— 前两列是版本/日期，余下全部用 `|` 拼回要点；
      · 0.2.3 的要点有续行（不以 `|` 开头的「测试：…」那行），拼到
        上一个版本后面；
      · 找不到文件、没有版本列表、读不了，一律返回 []，不抛异常。
    """
    记录路径 = _找更新记录(路径)
    if not 记录路径:
        return []
    try:
        import 核 as 内核
        行们 = 内核.读源码(记录路径).splitlines()
    except (OSError, UnicodeDecodeError):
        return []

    条目 = []
    在表里 = False
    for 行 in 行们:
        纯 = 行.strip()
        if 纯 == "## 版本列表":
            在表里 = True
            continue
        if not 在表里:
            continue
        if 纯.startswith("## ") or 纯 == "---":
            break
        if 纯.startswith("|"):
            列 = 纯.strip("|").split("|")
            if len(列) < 3:
                continue
            版本 = 列[0].strip()
            日期 = 列[1].strip()
            要点 = _清成纯文本("|".join(列[2:]))
            # 表头（版本 | 日期 | 要点）和分隔行（--- | --- | ---）跳过
            if not 版本 or 版本 == "版本" or 版本.startswith("-"):
                continue
            条目.append([版本, 日期, 要点])
        elif 纯 and 条目:
            # 表格里写不下、另起一行的续写：0.2.3 的「测试：…」就是。
            # 续行可能带着表格末尾的 `|`（如「…一致 |」），一并去掉。
            续 = _清成纯文本(纯).strip("|").strip()
            if 续:
                条目[-1][2] = (条目[-1][2] + " " + 续).strip()

    # 文件里本来就是新 → 旧；排一次序，防止以后有人把表写成升序。
    条目.sort(key=lambda x: 版本排序键("v" + x[0]), reverse=True)
    return [tuple(x) for x in 条目]


def 拼更新历史文本(条目):
    """把 读更新历史() 的结果拼成给「更新历史」文本框看的纯文本。"""
    if not 条目:
        return (
            "没有找到更新记录。\n\n"
            "「更新历史」读的是程序目录里的 版本记录.md。\n"
            "打包时这份文档会随 exe 一起带上；看到这条提示，\n"
            "说明程序旁边缺了 版本记录.md，或者它里面没有「版本列表」表。"
        )
    段们 = []
    for 版本, 日期, 要点 in 条目:
        头 = "v%s" % 版本
        if 日期:
            头 += " · %s" % 日期
        段们.append("%s\n%s" % (头, 要点 or "（这一版没写要点）"))
    return "\n\n".join(段们)


class 版本历史对话框(QDialog):
    """列出 版本/ 下已归档的所有版本。"""

    def __init__(self, 主窗: 界面核心.版本历史宿主, 当前版本, 额外目录=None):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.当前版本 = 当前版本
        # 额外在哪个目录里找 版本/ —— 打包版要传主窗的项目目录，
        # 否则 exe 里看不到任何归档（版本/ 没打进 exe）
        self.额外目录 = 额外目录 or getattr(主窗, "项目目录", None)
        self.setWindowTitle("版本历史")
        self.setModal(False)
        self.resize(520, 440)
        # 独立窗口不继承父窗口样式表，必须显式套一份
        self.setStyleSheet(主窗.styleSheet())
        # 主窗换主题时由 核工坊Qt.主窗._同步对话框样式 重新套一遍
        self.跟主题 = True
        self._建界面()

    def _建界面(self):
        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)

        标 = QLabel("核语言 版本历史")
        标.setObjectName("pageTitle")
        布局.addWidget(标)

        版本们 = 已归档版本(self.额外目录)
        说明 = QLabel(
            "当前版本 v%s　·　已归档 %d 个版本" % (self.当前版本, len(版本们))
        )
        说明.setObjectName("hintText")
        布局.addWidget(说明)

        框 = QPlainTextEdit()
        框.setReadOnly(True)
        框.setLineWrapMode(QPlainTextEdit.NoWrap)
        # 必须给 objectName：主题里给「输出视图」统一规定了 13px 固定字号
        # （P2-24）。没有名字的话它会套上 QPlainTextEdit 的通用规则，
        # 字号跟着编辑器走 —— 编辑器拉到 40px 时，版本历史一屏只剩三四行。
        框.setObjectName("版本历史")
        框.setPlainText(self._拼文本(版本们))
        布局.addWidget(框, 1)

        提示 = QLabel("完整说明见 版本记录.md")
        提示.setObjectName("hintText")
        布局.addWidget(提示)

        行 = QHBoxLayout()
        行.addStretch(1)
        for 文本, 槽, 主钮 in (
            ("打开版本目录", self._打开目录, False),
            ("查看版本记录", self._打开记录, False),
            ("关闭", self.close, True),
        ):
            钮 = QPushButton(文本)
            # 不设 autoDefault：否则 Qt 会把「默认按钮」转给其中一个，
            # 回车键就去执行它，而不是用户以为的那个动作。
            钮.setAutoDefault(False)
            if 主钮:
                钮.setProperty("primary", "true")
            钮.clicked.connect(槽)
            行.addWidget(钮)
        布局.addLayout(行)

    def _拼文本(self, 版本们):
        if not 版本们:
            return (
                "没有找到已归档的版本。\n\n"
                "「版本历史」读的是项目里的 版本/ 目录。\n"
                "打包成单个 exe 分发时，几十份源码快照会让体积翻几倍，\n"
                "所以 版本/ 没有打进 exe —— 这时看不到归档是正常的。\n\n"
                "要看版本历史，请在源码目录里运行，或把当前项目目录\n"
                "设成含 版本/ 的那个文件夹。\n\n"
                "归档一个新版本：\n"
                "    把 核.py 里的 版本 改成新版本号\n"
                "    python 测试/归档版本.py"
            )
        行 = []
        # **最新版本排在最上面**。已归档版本表按版本号升序排（归档脚本与
        # 测试都依赖这个顺序），但历史对话框打开时停在第一行：原来从
        # v0.0.1 开始列，当前版本在几十项之后，得滚到底才能看到
        #「← 当前」。显示时反过来，当前版本和最新归档一眼就在顶部。
        for 名, 时间, 文件数 in reversed(版本们):
            标记 = "　← 当前" if 名 == "v%s" % self.当前版本 else ""
            行.append("%s%s" % (名, 标记))
            if 时间:
                行.append("      归档于 %s，%s" % (时间, _文件数说明(文件数)))
            else:
                行.append("      %s" % _文件数说明(文件数))
        return "\n".join(行)

    def _打开目录(self):
        实际 = None
        备用 = None
        for 根 in 找版本根(self.额外目录):
            if not os.path.isdir(根):
                continue
            备用 = 备用 or 根
            # 优先打开**真的含有版本快照**的那个 版本/：源码目录里可能
            # 留着空 版本/，而项目目录里才有归档，先遇到哪个就开哪个
            # 会让用户点进一个空文件夹。
            try:
                有快照 = any(
                    d.startswith("v") and os.path.isdir(os.path.join(根, d))
                    for d in os.listdir(根)
                )
            except OSError:
                有快照 = False
            if 有快照:
                实际 = 根
                break
        实际 = 实际 or 备用
        if 实际 is None:
            self.主窗.状态("还没有 版本 目录")
            return
        try:
            os.startfile(实际)
        except 可恢复异常 as e:  # noqa: BLE001
            self.主窗.状态("打不开目录：%s" % e)

    def _打开记录(self):
        # 开在主窗的标签页里，而不是丢给系统默认程序 ——
        # 不依赖 .md 文件关联，也不会突然弹个记事本盖住界面。
        路径 = getattr(self.主窗, "_找文档", None)
        候选 = 路径("版本记录.md") if 路径 else None
        if not 候选:
            候选 = os.path.join(这里, "版本记录.md")
        if os.path.isfile(候选):
            self.主窗.打开(候选)
        else:
            self.主窗.状态("找不到 版本记录.md")


class 关于对话框(QDialog):
    """关于核工坊。

    和设置窗口的「关于」页分工不同：那边讲**语言规模**（各类写法条数），
    这边讲**运行环境**（内核、Python、后缀、仓库地址），内容不重复。
    """

    def __init__(self, 主窗: 界面核心.关于对话框宿主, 内核版本):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.内核版本 = 内核版本
        self.setWindowTitle("关于核工坊")
        self.setModal(False)
        self.resize(460, 240)
        self.setStyleSheet(主窗.styleSheet())
        self.跟主题 = True
        self._建界面()
        # 内容实际约 222px 高；写死 320 会在链接下面留一大块空白。
        # 取「至少 240、内容要多少给多少」，大字号时不裁切。
        self.resize(460, max(240, self.sizeHint().height()))

    def _内核信息(self):
        """返回 `(实际读到的文件数, 指纹后缀)`；读不到时数量为 0、后缀为空串。"""
        核模块 = getattr(self.主窗, "内核", None)
        文件们 = tuple(getattr(核模块, "内核指纹文件", ("核.py",)) or ("核.py",))
        try:
            摘要器 = hashlib.sha256()
            找到 = 0
            for 名 in 文件们:
                路径 = os.path.join(这里, 名)
                try:
                    with open(路径, "rb") as f:
                        数据 = f.read()
                except OSError:
                    continue
                摘要器.update(名.encode("utf-8"))
                摘要器.update(b"\0")
                摘要器.update(数据)
                找到 += 1
            if not 找到:
                return 0, ""
            摘要 = 摘要器.hexdigest()[:8]
            # **写明「指纹」二字** —— 光写 `核.py · 6317f402`，
            # 用户会以为那是文件编号（约定 6：不要默认用户什么都懂）。
            return 找到, "（指纹 %s）" % 摘要
        except OSError:
            return 0, ""

    def _内核指纹(self):
        """返回内核组成文件的一小段 sha256（前面带分隔），拿不到就返回空串。

        为什么要它：界面上只显示 `核.版本` 这一个版本号，而改了几个内核
        文件却没升版本号是很常见的（修 bug 时尤其如此）。此时「关于页
        显示 v0.5.0」和「实际跑的是哪份代码」就对不上了。
        给个 8 位指纹（按 核.内核指纹文件 顺序拼接摘要），至少能对比两次
        运行是不是同一份内核。
        """
        return self._内核信息()[1]

    def _建界面(self):
        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)


        标 = QLabel("核工坊")
        标.setObjectName("aboutTitle")
        布局.addWidget(标)

        副 = QLabel("用中文写程序 · 源文件后缀 %s" % self.主窗.内核.扩展名)
        副.setObjectName("hintText")
        布局.addWidget(副)

        布局.addSpacing(10)
        内核数, 指纹 = self._内核信息()
        内核文件 = ("核内核（%d 个文件）" % 内核数) if 内核数 else "核内核"
        # 注意别重复：上面的 副标题 已经写了「源文件后缀 .xht」，
        # 这里以前又列一条「源文件后缀」，关于页上同一件事出现两次（P2-26）。
        #
        # 「界面版本 / 内核版本」同理（P3-1）：两个值都取自 核.版本，
        # 永远一模一样 —— 关于页上连着两行 v0.2.7，用户只会以为界面写错了。
        # 现在只留**一行**版本，把原来重复的那行换成真正有区分度的东西：
        # 内核文件的指纹。改了 核.py 却没升版本号时，这里一眼就能看出来。
        条目 = [
            ("版本", "v%s（Qt 版）" % self.内核版本),
            ("Python", sys.version.split()[0]),
            ("内核文件", 内核文件 + 指纹),
        ]
        for 名, 值 in 条目:
            行 = QHBoxLayout()
            左 = QLabel(名)
            左.setMinimumWidth(84)  # 只保底：大字号下“内核文件”会超过 84px
            行.addWidget(左)
            值标 = QLabel(str(值))
            值标.setTextInteractionFlags(Qt.TextSelectableByMouse)
            行.addWidget(值标)
            行.addStretch(1)
            布局.addLayout(行)

        布局.addSpacing(8)
        链 = QLabel("github.com/xiaohetaoo/he-language")
        链.setObjectName("linkLabel")
        链.setCursor(Qt.PointingHandCursor)
        链.setToolTip("打开项目主页")
        链.mousePressEvent = lambda e: e.button() == Qt.LeftButton and self._打开(
            "https://github.com/xiaohetaoo/he-language"
        )
        布局.addWidget(链)

        链2 = QLabel("查看最新版本与下载 →")
        链2.setObjectName("linkLabel")
        链2.setCursor(Qt.PointingHandCursor)
        链2.mousePressEvent = lambda e: e.button() == Qt.LeftButton and self._打开(
            "https://github.com/xiaohetaoo/he-language/releases"
        )
        布局.addWidget(链2)

        布局.addStretch(1)

        行2 = QHBoxLayout()
        行2.addStretch(1)
        钮 = QPushButton("关闭")
        钮.setAutoDefault(False)
        钮.setProperty("primary", "true")
        钮.clicked.connect(self.close)
        行2.addWidget(钮)
        布局.addLayout(行2)

    def _打开(self, 地址):
        try:
            os.startfile(地址)
        except 可恢复异常 as e:  # noqa: BLE001
            self.主窗.状态("打不开浏览器：%s" % e)
