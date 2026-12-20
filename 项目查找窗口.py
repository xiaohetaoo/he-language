# -*- coding: utf-8 -*-
"""「在项目中查找」的面板与扫描逻辑。

以前 Ctrl+Shift+F 弹一个 QInputDialog，拿到词后把全部命中写进运行窗
控制台：最多 2000 条、只能看不能点、不能跨文件跳转、没法区分大小写或
按正则找。现在换成非模态的面板：上方输入框 + 两个开关，下方按文件分组
的结果树，双击某一条跳到对应标签页的那一行。

扫描逻辑抽成纯函数 `扫描项目`，不依赖 Qt，方便单测；真正查的时候走
后台池，避免大项目把界面卡住。后台结果回来前用户又改了词，用代号
（每次查找递增）把过期的回调结果丢掉。
"""

import os
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

import 后台任务
import 界面核心
import 核
import 主题
from 异常边界 import 可恢复异常

#: 命中上限：和以前写控制台时的口径一致，只收集前 2000 条。
默认上限 = 2000


class 扫描已取消(Exception):
    """后台扫描被新查找或面板关闭作废（内部信号，不展示给用户）。"""


def _该停(取消):
    if 取消 is None:
        return False
    try:
        return bool(取消())
    except 可恢复异常:  # noqa: BLE001
        return False


def _造匹配器(词, 区分大小写, 正则):
    if 正则:
        旗 = 0 if 区分大小写 else re.IGNORECASE
        模式 = re.compile(词, 旗)
        return lambda 行: 模式.search(行) is not None
    if 区分大小写:
        return lambda 行: 词 in 行
    低 = 词.lower()
    return lambda 行: 低 in 行.lower()


def _可进目录(目录, 名):
    if 界面核心.是项目隐藏目录(名, 扫描=True):
        return False
    return not 界面核心.是链接或目录联接(os.path.join(目录, 名))


def _可扫文件(目录, 名):
    if 界面核心.是隐藏文件(名):
        return None
    if not 名.lower().endswith(界面核心.可打开后缀):
        return None
    全 = os.path.join(目录, 名)
    if 界面核心.是链接或目录联接(全):
        return None
    return 全


def _扫文件行(全, 相对, 内容, 找, 取消, 上限, 基数):
    命中 = []
    总数 = 0
    截了 = False
    for 号, 行 in enumerate(内容.splitlines(), 1):
        if 号 % 64 == 0 and _该停(取消):
            raise 扫描已取消()
        if 找(行):
            总数 += 1
            if 基数 + 总数 <= 上限:
                命中.append((全, 相对, 号, 行.rstrip()))
            else:
                截了 = True
    return 命中, 总数, 截了


def 扫描项目(项目目录, 词, 区分大小写=False, 正则=False, 上限=默认上限,
             内核=None, 取消=None):
    """在项目目录的可编辑文本里找 `词`。"""
    词 = 词 or ""
    找 = _造匹配器(词, 区分大小写, 正则)
    内核 = 内核 if 内核 is not None else 核
    命中 = []
    跳过 = []
    总数 = 0
    截了 = False
    for 目录, 子目录, 文件 in os.walk(项目目录):
        if _该停(取消):
            raise 扫描已取消()
        子目录[:] = [d for d in 子目录 if _可进目录(目录, d)]
        for 名 in 文件:
            if _该停(取消):
                raise 扫描已取消()
            全 = _可扫文件(目录, 名)
            if 全 is None:
                continue
            try:
                内容 = 内核.读源码(全, 严格=True)
            except (OSError, UnicodeDecodeError):
                跳过.append(os.path.relpath(全, 项目目录))
                continue
            if "\x00" in 内容:
                跳过.append(os.path.relpath(全, 项目目录))
                continue
            if _该停(取消):
                raise 扫描已取消()
            相对 = os.path.relpath(全, 项目目录)
            新, 本数, 本截 = _扫文件行(全, 相对, 内容, 找, 取消, 上限, 总数)
            命中.extend(新)
            总数 += 本数
            截了 = 截了 or 本截
    return 命中, 跳过, 总数, 截了



class 项目查找对话框(QDialog):
    """非模态的项目内查找面板：输入、选项、可点击的结果树。"""

    def __init__(self, 主窗: 界面核心.项目查找宿主):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.跟主题 = True
        self._代 = 0
        # 取消回调只捕获这个可变的列表，不持有窗口引用：窗口被销毁后
        # 排队中的旧任务再读它也安全，不会触发 RuntimeError。
        self._令牌 = [0]
        self._池 = 后台任务.后台池(self)
        self.setWindowTitle("在项目中查找")
        self.setModal(False)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, False)
        self.resize(620, 440)
        self.setStyleSheet(主窗.styleSheet())
        self._建界面()

    def _建界面(self):
        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)

        顶 = QHBoxLayout()
        顶.setSpacing(主题.间距)
        self.输入框 = QLineEdit()
        self.输入框.setObjectName("输入框")
        self.输入框.setPlaceholderText("在项目中查找…")
        self.输入框.setAccessibleName("项目查找关键词")
        self.输入框.setToolTip("输入关键词，回车在项目中查找")
        self.输入框.setClearButtonEnabled(True)
        self.输入框.returnPressed.connect(self.查找)
        顶.addWidget(self.输入框, 1)
        查 = QPushButton("查找")
        查.setAutoDefault(False)
        查.setProperty("primary", "true")
        查.clicked.connect(self.查找)
        顶.addWidget(查)
        布局.addLayout(顶)

        选行 = QHBoxLayout()
        self.勾区分 = QCheckBox("区分大小写")
        self.勾正则 = QCheckBox("正则表达式")
        选行.addWidget(self.勾区分)
        选行.addWidget(self.勾正则)
        选行.addStretch(1)
        关 = QPushButton("关闭")
        关.setAutoDefault(False)
        关.clicked.connect(self.close)
        选行.addWidget(关)
        布局.addLayout(选行)

        self.状态 = QLabel("输入要查找的文字，回车开始查找")
        self.状态.setObjectName("hintText")
        self.状态.setWordWrap(True)
        self.状态.setAccessibleName("项目查找状态")
        布局.addWidget(self.状态)

        self.结果树 = QTreeWidget()
        self.结果树.setHeaderHidden(True)
        self.结果树.setUniformRowHeights(True)
        self.结果树.setAccessibleName("项目查找结果")
        self.结果树.setToolTip("上下键选择结果，回车或双击跳到对应行")
        self.结果树.itemActivated.connect(self._双击)
        布局.addWidget(self.结果树, 1)

        self.输入框.setFocus()

    # —— 查找入口 ——

    def _作废旧(self):
        """新查找 / 同步查找 / 关闭面板时作废所有更早的后台任务。"""
        self._代 += 1
        self._令牌[0] = self._代

    def 查找(self):
        """按当前输入启动后台扫描（按钮 / 回车都走这里）。"""
        # 只要按了查找（哪怕这次输入不合法），在途的旧后台结果就作废，
        # 否则旧结果回来会把「先输入／正则写错了」状态和结果树冲掉。
        self._作废旧()
        # 结果树只属于上一次查询：这次输入为空、目录失效或正则写错时也要清掉，
        # 否则状态栏已提示错误，下面还留着旧关键词的命中，双击会跳到无关位置。
        self.结果树.clear()
        代 = self._代
        令牌 = self._令牌
        已取消 = lambda: 令牌[0] != 代
        词 = self.输入框.text()
        if not 词:
            self.状态.setText("先输入要查找的文字")
            return
        目录 = self.主窗.项目目录 or ""
        if not os.path.isdir(目录):
            self.状态.setText("项目目录不存在：%s" % 目录)
            self.主窗.状态("项目目录不存在，先在左侧选一个项目")
            return
        区分 = self.勾区分.isChecked()
        正则 = self.勾正则.isChecked()
        if 正则:
            try:
                re.compile(词, 0 if 区分 else re.IGNORECASE)
            except re.error as e:
                self.状态.setText("正则写错了：%s" % e)
                return
        self.状态.setText("正在查找「%s」…" % 词)
        self._池.跑(
            lambda: 扫描项目(目录, 词, 区分, 正则, 取消=已取消),
            完成=lambda 结果, 代=代, 词=词: self._完成(代, 词, 结果),
            失败=lambda 说明, 代=代: self._失败(代, 说明),
            取消=已取消,
        )

    def 同步查找(self, 词=None):
        """同步扫描并显示结果（测试 / 脚本用），返回 扫描项目 的四元组。

        词 给了就写进输入框。正则错误、目录不存在时返回 None。
        """
        self._作废旧()  # 一开始就作废在途旧结果，包括后面提前返回的失败分支
        self.结果树.clear()
        if 词 is not None:
            self.输入框.setText(词)
        词 = self.输入框.text()
        目录 = self.主窗.项目目录 or ""
        if not 词 or not os.path.isdir(目录):
            self.状态.setText(
                "先输入要查找的文字" if not 词 else "项目目录不存在：%s" % 目录
            )
            return None
        区分 = self.勾区分.isChecked()
        正则 = self.勾正则.isChecked()
        try:
            结果 = 扫描项目(目录, 词, 区分, 正则)
        except re.error as e:
            self.状态.setText("正则写错了：%s" % e)
            return None
        self._显示结果(词, 结果)
        return 结果

    def _完成(self, 代, 词, 结果):
        if 代 != self._代:
            return
        self._显示结果(词, 结果)

    def _失败(self, 代, 说明):
        if 代 != self._代:
            return
        if not self.isVisible():
            return
        self.状态.setText("查找出错：%s" % 说明)

    # —— 显示与跳转 ——

    def _显示结果(self, 词, 结果):
        命中, 跳过, 总数, 截了 = 结果
        self.结果树.clear()
        分组 = {}
        顺序 = []
        for 全, 相对, 行号, 行文 in 命中:
            if 相对 not in 分组:
                分组[相对] = []
                顺序.append(相对)
            分组[相对].append((全, 行号, 行文))
        for 相对 in 顺序:
            子们 = 分组[相对]
            根 = QTreeWidgetItem(self.结果树, ["%s（%d 处）" % (相对, len(子们))])
            根.setToolTip(0, 相对)
            for 全, 行号, 行文 in 子们:
                摘 = 行文.strip()
                if len(摘) > 120:
                    摘 = 摘[:120] + "…"
                项 = QTreeWidgetItem(根, ["第 %d 行  %s" % (行号, 摘)])
                项.setData(0, Qt.UserRole, (全, 行号))
                项.setToolTip(0, 行文.strip())
        if len(顺序) <= 40:
            self.结果树.expandAll()
        说明 = "找到 %d 处" % 总数
        if 截了:
            说明 += "（只列出前 %d 处）" % len(命中)
        if 跳过:
            说明 += "，跳过 %d 个读不了的文件：%s" % (
                len(跳过), "、".join(跳过[:5])
            )
        elif 总数 == 0:
            说明 = "没有找到「%s」" % 词
        self.状态.setText(说明)
        self.主窗.状态(
            "项目内找到 %d 处%s" % (
                总数, ("，跳过 %d 个读不了的文件" % len(跳过)) if 跳过 else ""
            )
        )

    def _双击(self, 项, _列):
        if 项 is None:
            return
        数据 = 项.data(0, Qt.UserRole)
        if not 数据:
            return
        路径, 行号 = 数据
        跳 = getattr(self.主窗, "跳到查找命中", None)
        if callable(跳):
            跳(路径, 行号)

    def reject(self):
        # Esc 关掉面板即可；WA_DeleteOnClose 负责回收
        self._作废旧()
        super().reject()

    def closeEvent(self, 事件):
        self._作废旧()
        super().closeEvent(事件)