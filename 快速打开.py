# -*- coding: utf-8 -*-
"""快速打开文件对话框（类似 PyCharm 的 Search Everywhere）。

在项目目录里按文件名**子序列模糊匹配**，回车打开。

匹配规则（P2-18）：这是**子序列**匹配，词里的字符必须按顺序出现、
可以不连续 —— 输入 `rdm` 能命中 `README.md`，输入 `xht` 能命中
`未命名.xht`。以前文档写「模糊匹配」，实际只做了 `词 in 名` 的子串判断，
`rdm` 一条都匹配不上，与宣传不符。
排名同时奖励「连续命中的多」和「命中位置靠前」。
"""

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout,
)

import 主题
from 界面核心 import 可打开后缀, 项目隐藏项

跳过目录 = set(项目隐藏项) | {
    "版本", ".git", ".idea", ".vscode",
}
跳过后缀 = (".pyc", ".pkg", ".pyz", ".toc", ".exe", ".zip")


def _子序列得分(词, 文):
    """词是不是 文 的子序列？是则返回得分（越大越好），否则返回 None。

    得分同时奖励「连续命中」和「命中靠前」：
      每命中一个字符 +10；与前一个命中相邻再 +8；
      起始位置越靠前越好（每靠后一格 -0.2）。
    """
    if not 词:
        return 0.0
    分 = 0.0
    上 = -2
    起 = -1
    i = 0
    for 序, 字 in enumerate(文):
        if 字 != 词[i]:
            continue
        if 起 < 0:
            起 = 序
        分 += 10.0
        if 序 == 上 + 1:
            分 += 8.0
        上 = 序
        i += 1
        if i == len(词):
            return 分 - 起 * 0.2
    return None


class 快速打开(QDialog):
    def __init__(self, 主窗):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.setWindowTitle("快速打开")
        self.setModal(True)
        self.resize(560, 420)
        self.setStyleSheet(主窗.styleSheet())
        # 主窗换主题时由 核工坊Qt.主窗._同步对话框样式 重新套一遍
        self.跟主题 = True

        self.全部文件 = self._收集(主窗.项目目录)
        self.候选 = list(self.全部文件)

        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)

        self.输入框 = QLineEdit()
        self.输入框.setObjectName("输入框")
        self.输入框.setPlaceholderText("输入文件名过滤，回车打开，Esc 关闭")
        self.输入框.textChanged.connect(self._过滤)
        self.输入框.returnPressed.connect(self._打开选中)
        # 上下键要能直接在输入框里选列表项（PyCharm 的 Search Everywhere
        # 就是这样）。QLineEdit 默认把 ↑↓ 吃掉，用户打完字必须松开键盘
        # 去点列表，或者按 Tab 把焦点挪过去 —— 快速打开就不快了。
        self.输入框.installEventFilter(self)
        布局.addWidget(self.输入框)

        self.列表 = QListWidget()
        # 行高按当前字体量出来，不能写死 22px（P2-18）：
        # 默认字体下行高约 18px，22px 足够紧凑；但把界面字号调到 24/40 时，
        # 固定 22px 会把文件名裁掉一半，列表和其他对话框的字号表现不一致。
        # 仍保留 22px 下限，避免小字号下行距过密。
        _行高 = max(22, self.列表.fontMetrics().height() + 4)
        self.列表.setStyleSheet(
            "QListWidget::item { min-height: %dpx; padding: 0px 6px; }" % _行高)
        self.列表.itemActivated.connect(lambda _: self._打开选中())
        布局.addWidget(self.列表, 1)

        # 底部说明用 QLabel（P2-18）。以前是 setReadOnly(True) 的 QLineEdit：
        # 长得像输入框、能点进去选中文字，用户会以为「这里也能打字过滤」，
        # 敲了半天没反应才发现上面那个才是输入框。
        self.提示 = QLabel("")
        # 用 hintText 而不是 crumb：crumb 是顶栏面包屑的 12px，
        # 其余对话框（版本控制、帮助、设置）的说明行统一是 hintText 的 11px。
        # 同一个角色用两套样式，切主题/调字号时这两处就会差一档（UI 一致性）。
        self.提示.setObjectName("hintText")
        # 错误提示里可能带完整项目路径/文件名，窄窗口必须允许换行；
        # 同时按纯文本显示，避免路径里的 < > & 被 QLabel 当成富文本标签。
        self.提示.setWordWrap(True)
        self.提示.setTextFormat(Qt.PlainText)
        布局.addWidget(self.提示)

        self._过滤("")
        self.输入框.setFocus()

    def eventFilter(self, 对象, 事件):
        from PySide6.QtCore import QEvent, Qt

        if 对象 is self.输入框 and 事件.type() == QEvent.KeyPress:
            键 = 事件.key()
            步 = {Qt.Key_Down: 1, Qt.Key_Up: -1,
                  Qt.Key_PageDown: 8, Qt.Key_PageUp: -8}.get(键)
            if 步 is not None and self.列表.count():
                行 = self.列表.currentRow()
                if 行 < 0:
                    # 没有选中项时，↓ 应该落到第 0 行、↑ 落到最后一行 ——
                    # 以前一律从 0 加步长，按一下 ↓ 直接跳过了第一项。
                    新 = 0 if 步 > 0 else max(0, self.列表.count() - 1)
                else:
                    新 = max(0, min(self.列表.count() - 1, 行 + 步))
                self.列表.setCurrentRow(新)
                return True
        return super().eventFilter(对象, 事件)

    def _收集(self, 根):
        """项目目录下可打开的文件列表；目录不存在（含 None）时返回空表。

        os.walk(None) 直接抛 TypeError —— 配置里项目目录被清空、U 盘拔掉
        后点「快速打开」，对话框还没显示就崩了。这里先兜住。
        """
        结果 = []
        if not 根 or not os.path.isdir(根):
            return 结果
        # 与项目树共用同一份隐藏清单：`工坊配置.json`、`未定义.txt`
        # 在树里不显示，快速打开里却列出来，用户会以为树漏了文件。
        # 直接读 界面核心 的常量，不再反向依赖 核工坊Qt。
        for 目录, 子目录, 文件 in os.walk(根):
            子目录[:] = [d for d in 子目录 if d not in 跳过目录 and not d.startswith(".")]
            for 名 in 文件:
                # 后缀比较按小写：Windows 上 A.PYC 与 a.pyc 是同一个文件，
                # 只按小写模式匹配会让大写后缀的编译产物混进可打开列表。
                if 名 in 项目隐藏项 or 名.startswith(".") or 名.lower().endswith(跳过后缀):
                    continue
                # 下划线开头的是内部文件（_启动Qt.py、_忽略.py 之类），
                # 不是给用户打开的入口，列出来只会干扰（P2-18）。
                if 名.startswith("_"):
                    continue
                if not 名.lower().endswith(可打开后缀):
                    continue
                全 = os.path.join(目录, 名)
                结果.append((os.path.relpath(全, 根), 全))
        # 按**拼音**排，不是按码点（深度审查 D1 发现的问题）：
        # 原来 `key=lambda x: x[0].lower()` 会把所有中文文件名甩到最后
        # （中文字符的码点远大于 ASCII），而中文之间又是按码点排的
        # —— 用户眼里就是乱序。对照表上一轮已经为同一个毛病改过，这里统一口径。
        try:
            from 核工坊Qt import _按拼音排
        except Exception:  # noqa: BLE001 - 核工坊Qt 不可用时退回旧排序
            return sorted(结果, key=lambda x: x[0].lower())
        return list(_按拼音排(结果))

    def _过滤(self, 词):
        词 = 词.strip().lower()
        self.列表.clear()
        上限 = 200
        总命中 = len(self.全部文件)
        if not 词:
            self.候选 = self.全部文件[:上限]
        else:
            # 真·子序列模糊匹配：文件名里命中排前面，路径里命中排后面。
            命中 = []
            for 相对, 全 in self.全部文件:
                名 = os.path.basename(相对).lower()
                分 = _子序列得分(词, 名)
                if 分 is not None:
                    命中.append((-分, 0, 相对, 全))
                    continue
                # 反斜杠/斜杠都认：用户可能敲 `src/main`，也可能敲
                # Windows 习惯的 `src\main`，两种都归一到斜杠再比。
                分 = _子序列得分(词.replace("\\", "/"), 相对.lower().replace("\\", "/"))
                if 分 is not None:
                    命中.append((-分, 1, 相对, 全))
            命中.sort()
            总命中 = len(命中)
            self.候选 = [(r, p) for _, _, r, p in 命中[:上限]]
        for 相对, _全 in self.候选:
            QListWidgetItem(相对, self.列表)
        if self.列表.count():
            self.列表.setCurrentRow(0)
        # 「匹配 N 个」要说**真实命中数**。以前直接用 len(候选)，
        # 而候选被截到 200 —— 500 个命中也显示「匹配 200 个」，
        # 用户以为剩下的文件不存在，不会再往下缩关键词。
        截 = 总命中 > len(self.候选)
        根 = getattr(self.主窗, "项目目录", "")
        if not 根 or not os.path.isdir(根):
            # 项目目录被删掉 / U 盘拔了 / 配置里指了个不存在的路径时，
            # 以前只显示「共 0 个文件，匹配 0 个」，用户以为是搜索坏了。
            self.提示.setText("项目目录不存在：%s" % (根 or "（未设置）"))
            return
        self.提示.setText(
            "共 %d 个文件，匹配 %d 个%s"
            % (len(self.全部文件), 总命中,
               ("（只列前 %d 个，继续输入可缩小范围）" % len(self.候选)) if 截 else "")
        )

    def _打开选中(self):
        项 = self.列表.currentItem()
        if 项 is None:
            return
        相对 = 项.text()
        for 相对路径, 全 in self.候选:
            if 相对路径 == 相对:
                # 对话框开着的时候文件可能已被删除/改名（外部工具、同步盘）。
                # 以前直接 close()，用户只看到主窗状态栏一句「文件不存在」，
                # 对话框已经没了、还得重新按 Ctrl+P。留在原地并说明原因。
                if not os.path.isfile(全):
                    self.提示.setText("文件不存在：%s（可能已被删除或改名）" % 相对)
                    return
                编 = self.主窗.打开(全)
                if 编 is None:
                    # 二进制、被独占锁定、编码读不出来 —— 打开() 已在状态栏
                    # 说了原因，这里保留对话框，别顺手关掉。
                    self.提示.setText("打不开：%s（不是文本文件或读不了）" % 相对)
                    return
                # close() 让模态的 exec() 正常返回。
                # **不要**在这里再 deleteLater：调用方（主窗.快速打开）
                # 在 exec() 返回之后有一句 deleteLater，两处都写等于
                # 给同一个对象排两次删除 —— 第一次已把它销毁，
                # 第二次拿到的 Python 包装对象底下已经没有 C++ 对象了。
                self.close()
                return
