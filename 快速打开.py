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
import threading
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QVBoxLayout,
)

import 后台任务
import 界面核心
import 主题
from 界面核心 import 收集项目文件

# 保留模块级属性，旧测试/调用方仍可读 快速打开.可打开后缀。
可打开后缀 = 界面核心.可打开后缀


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
    def __init__(self, 主窗: 界面核心.快速打开宿主, 同步=False):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.setWindowTitle("快速打开")
        self.setModal(True)
        self.resize(560, 420)
        self.setStyleSheet(主窗.styleSheet())
        # 主窗换主题时由 核工坊Qt.主窗._同步对话框样式 重新套一遍
        self.跟主题 = True

        # 生产路径：构造完立刻显示“正在扫描”，文件遍历放到后台线程。
        # `同步=True` 只留给需要确定性结果的测试/截图脚本，正常界面不传。
        self._同步 = 同步
        self.全部文件 = []
        self.候选 = []
        self._扫描代 = 0
        self._扫描中 = False
        self._取消 = threading.Event()
        self._池 = 后台任务.后台池(self)
        # 输入过滤防抖：项目有几万个文件时，每敲一个字符都做一遍
        # 子序列匹配会明显卡手。空输入立即刷新（首屏要马上有内容），
        # 有内容时等 80ms；回车前会强制把待处理的过滤落地。
        self._过滤定时 = QTimer(self)
        self._过滤定时.setSingleShot(True)
        self._过滤定时.setInterval(80)
        self._过滤定时.timeout.connect(self._过滤到期)

        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)

        self.输入框 = QLineEdit()
        self.输入框.setObjectName("输入框")
        self.输入框.setPlaceholderText("输入文件名过滤，回车打开，Esc 关闭")
        self.输入框.setAccessibleName("快速打开文件名过滤")
        self.输入框.setToolTip("输入文件名过滤，回车打开，Esc 关闭")
        self.输入框.textChanged.connect(self._安排过滤)
        self.输入框.returnPressed.connect(self._打开选中)
        # 上下键要能直接在输入框里选列表项（PyCharm 的 Search Everywhere
        # 就是这样）。QLineEdit 默认把 ↑↓ 吃掉，用户打完字必须松开键盘
        # 去点列表，或者按 Tab 把焦点挪过去 —— 快速打开就不快了。
        self.输入框.installEventFilter(self)
        布局.addWidget(self.输入框)

        self.列表 = QListWidget()
        self.列表.setAccessibleName("项目文件列表")
        self.列表.setToolTip("上下键选择，回车或双击打开")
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
        self.提示.setAccessibleName("快速打开提示")
        # 错误提示里可能带完整项目路径/文件名，窄窗口必须允许换行；
        # 同时按纯文本显示，避免路径里的 < > & 被 QLabel 当成富文本标签。
        self.提示.setWordWrap(True)
        self.提示.setTextFormat(Qt.PlainText)
        布局.addWidget(self.提示)

        self._过滤("")
        if self._同步:
            self._收结果(self._收集(主窗.项目目录), 0)
        else:
            self._开始扫描()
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
        """同步收集（只给 `同步=True` 和旧测试用）；目录不对返回空表。"""
        return 收集项目文件(根)

    def _开始扫描(self):
        """在后台线程遍历项目，主线程先显示“正在扫描”。"""
        根 = getattr(self.主窗, "项目目录", "")
        self._扫描代 += 1
        代 = self._扫描代
        self._取消 = threading.Event()
        if not 根 or not os.path.isdir(根):
            # **目录不存在时要把原因说出来**，不能只清空列表。
            #
            # 以前这里直接 `_收结果([], 代)`，提示被覆盖成「0 个文件」——
            # 用户只看到「共 0 个文件，匹配 0 个」，不知道是**路径失效**
            # 还是项目真的空。实测踩到：配置文件里留着一个已删除的临时
            # 目录，界面看起来像「快速打开坏了」。
            self._扫描中 = False
            self._收结果([], 代)
            if 根:
                self.提示.setText(
                    "项目目录不存在：%s\n"
                    "　请用「文件 → 打开文件夹」重新选择项目。" % 根)
            else:
                self.提示.setText(
                    "还没有打开项目。\n"
                    "　请用「文件 → 打开文件夹」选一个项目目录。")
            return
        self._扫描中 = True
        self.提示.setText("正在扫描项目…")
        取消 = self._取消
        self._池.跑(
            lambda: 收集项目文件(根, 取消),
            lambda 结果: self._收结果(结果, 代),
            lambda 错: self._扫描失败(错, 代),
            取消,
        )

    def _收结果(self, 结果, 代):
        if 代 != self._扫描代:
            return
        self._扫描中 = False
        self.全部文件 = list(结果 or [])
        self._过滤定时.stop()
        self._过滤(self.输入框.text())

    def _扫描失败(self, 说明, 代):
        if 代 != self._扫描代:
            return
        self._扫描中 = False
        self.全部文件 = []
        self._过滤定时.stop()
        self._过滤("")
        self.提示.setText("读取项目失败：%s" % (说明 or "未知错误"))

    def 等待扫描(self, 超时=5.0):
        """测试/截图脚本用：等后台扫描把结果送回主线程。

        返回 True 表示已经结束（成功或失败），False 表示超时。正常界面
        不调用它；关闭对话框时由 closeEvent 取消，不会卡住。
        """
        截止 = time.time() + max(0.0, 超时)
        while self._扫描中 and time.time() < 截止:
            QApplication.processEvents()
            time.sleep(0.005)
        QApplication.processEvents()
        return not self._扫描中

    def _停扫描(self):
        self._扫描代 += 1
        self._扫描中 = False
        self._取消.set()
        self._过滤定时.stop()

    def reject(self):
        """Esc 关掉时 QDialog 只隐藏、不触发 closeEvent。

        不补这一步的话，大项目里刚打开就按 Esc，后台线程仍会把整个项目
        扫完，对话框却已经被调用方 deleteLater，白占 CPU/磁盘。
        """
        self._停扫描()
        super().reject()

    def closeEvent(self, 事件):
        self._停扫描()
        super().closeEvent(事件)

    def _安排过滤(self, 词):
        if not 词.strip():
            self._过滤定时.stop()
            self._过滤(词)
            return
        self._过滤定时.start()

    def _过滤到期(self):
        self._过滤(self.输入框.text())

    def _过滤(self, 词):
        词 = 词.strip().lower()
        self.列表.clear()
        上限 = 200
        总命中 = len(self.全部文件)
        if not 词:
            self.候选, _截 = 界面核心.前N项(self.全部文件, 上限)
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
            self.候选, _截 = 界面核心.前N项(
                [(r, p) for _, _, r, p in 命中], 上限)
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
        if self._扫描中 and not self.全部文件:
            self.提示.setText("正在扫描项目…")
            return
        self.提示.setText(
            "共 %d 个文件，匹配 %d 个%s"
            % (len(self.全部文件), 总命中,
               ("（只列前 %d 个，继续输入可缩小范围）" % len(self.候选)) if 截 else "")
        )

    def _打开选中(self):
        # 输完立刻按回车时，80ms 防抖可能还没到；先把当前输入落地，
        # 否则会拿上一次的候选列表去打开，甚至打开错文件。
        if self._过滤定时.isActive():
            self._过滤定时.stop()
            self._过滤(self.输入框.text())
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
