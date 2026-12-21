# -*- coding: utf-8 -*-
"""环境自检结果窗口：CI 风格日志，只读；由状态栏徽标双击或帮助菜单打开。"""

import sys
import time

from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QVBoxLayout,
)

import 主题
import 构建信息
import 环境自检


def 拼日志(结果们, 上下文=None):
    """把自检结果与环境摘要拼成窗口显示的文本。"""
    上 = dict(上下文 or {})
    行们 = [
        "时间：%s" % time.strftime("%Y-%m-%d %H:%M:%S"),
        "系统：%s" % 上.get("系统", "未知"),
        "Python：%s" % sys.version.split()[0],
        "程序：%s" % 构建信息.版本行("核语言", 上.get("版本", "")),
        "项目目录：%s" % (上.get("项目目录") or "（未打开）"),
        "",
        环境自检.格式化结果(结果们),
    ]
    return "\n".join(行们)


class 环境自检窗口(QDialog):
    """展示一次或多次环境自检结果。"""

    def __init__(self, 主窗, 结果们=None, 上下文=None):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.上下文 = dict(上下文 or {})
        self.结果们 = list(结果们 or 环境自检.运行自检(self.上下文))
        self.setWindowTitle("环境自检")
        self.setModal(False)
        self.resize(620, 420)
        self.setStyleSheet(主窗.styleSheet())
        self.跟主题 = True
        self._建界面()
        self.setMinimumSize(460, 300)

    def _建界面(self):
        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)

        标 = QLabel("运行环境自检")
        标.setObjectName("pageTitle")
        布局.addWidget(标)

        self.摘要 = QLabel()
        self.摘要.setObjectName("hintText")
        布局.addWidget(self.摘要)

        self.日志 = QPlainTextEdit()
        self.日志.setObjectName("环境自检")
        self.日志.setReadOnly(True)
        self.日志.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.日志.setAccessibleName("环境自检日志")
        self.日志.setToolTip("启动环境各项检查结果（只读）")
        布局.addWidget(self.日志, 1)
        self.刷新(self.结果们)

        行 = QHBoxLayout()
        行.addStretch(1)
        复制 = QPushButton("复制日志")
        复制.setAutoDefault(False)
        复制.setToolTip("把自检日志复制到剪贴板")
        复制.clicked.connect(self._复制)
        行.addWidget(复制)
        关 = QPushButton("关闭")
        关.setAutoDefault(False)
        关.setProperty("primary", "true")
        关.clicked.connect(self.close)
        行.addWidget(关)
        布局.addLayout(行)

    def 刷新(self, 结果们):
        """更新结果并刷新摘要与日志。"""
        self.结果们 = list(结果们)
        self.摘要.setText(环境自检.徽标文本(self.结果们))
        self.摘要.setToolTip(环境自检.徽标提示(self.结果们))
        self.日志.setPlainText(拼日志(self.结果们, self.上下文))

    def _复制(self):
        try:
            应用 = QApplication.instance()
            if 应用 is not None:
                应用.clipboard().setText(self.日志.toPlainText())
                self.摘要.setText("已复制日志到剪贴板")
        except (AttributeError, RuntimeError):
            pass


def 显示(主窗, 结果们, 上下文=None):
    """创建并显示非模态窗口；调用方负责保存引用与 WA_DeleteOnClose。"""
    return 环境自检窗口(主窗, 结果们, 上下文)