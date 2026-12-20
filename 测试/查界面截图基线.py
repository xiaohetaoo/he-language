# -*- coding: utf-8 -*-
"""界面截图基线与辅助窗口无障碍回归（离屏）。

首次或界面改版后用 `--更新基线` 重建 `测试/界面基线/` 下的基准 PNG；
日常回归对比当前离屏截图与基准图的低分辨率颜色差异，并检查辅助窗口的
按钮/输入框可识别名与焦点链。

注意：不同平台字体与渲染不同，像素差异阈值故意留得较宽；基线图用于
拦截「整块空白、主题错乱、布局塌陷」这类结构性回归，不追求逐像素一致。
"""

import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

配置临时 = 临时目录(prefix="核界面基线配置_")
os.environ["核工坊_配置目录"] = 配置临时

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QApplication, QComboBox, QLineEdit, QListWidget,
    QPlainTextEdit, QSlider, QTreeWidget,
)

应用 = QApplication.instance() or QApplication([])
import 核  # noqa: E402
import 核工坊Qt  # noqa: E402
import 设置窗口Qt  # noqa: E402
import 查找对话框  # noqa: E402
import 帮助窗口  # noqa: E402
import 快速打开  # noqa: E402
import 项目查找窗口  # noqa: E402
import 版本控制窗口  # noqa: E402

验 = 检查器("界面截图与无障碍")
基线目录 = os.path.join(这里, "界面基线")
更新 = "--更新基线" in sys.argv
阈值均差 = 28.0


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 泵(毫秒=120):
    截止 = time.time() + 毫秒 / 1000.0
    while time.time() < 截止:
        应用.processEvents()
        time.sleep(0.005)
    应用.processEvents()


def 抓图(部件):
    应用.processEvents()
    return 部件.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)


def 缩略(图, 宽=32, 高=32):
    return 图.scaled(宽, 高, Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)


def 均差(图甲, 图乙):
    甲 = 缩略(图甲)
    乙 = 缩略(图乙)
    if 甲.size() != 乙.size():
        return 999.0
    总计 = 0
    数 = 0
    for y in range(甲.height()):
        for x in range(甲.width()):
            色甲 = 甲.pixelColor(x, y)
            色乙 = 乙.pixelColor(x, y)
            总计 += (abs(色甲.red() - 色乙.red())
                     + abs(色甲.green() - 色乙.green())
                     + abs(色甲.blue() - 色乙.blue()))
            数 += 3
    return 总计 / max(1, 数)


def 图不空白(图):
    缩 = 缩略(图, 16, 16)
    亮度们 = []
    for y in range(缩.height()):
        for x in range(缩.width()):
            色 = 缩.pixelColor(x, y)
            亮度们.append((色.red() * 299 + 色.green() * 587
                         + 色.blue() * 114) // 1000)
    平均 = sum(亮度们) / len(亮度们)
    方差 = sum((v - 平均) ** 2 for v in 亮度们) / len(亮度们)
    # 小对话框大片纯色背景很正常，方差门槛只用来拦截「整块单色空白」；
    # 尺寸下限兼容 440×150 的查找框。
    return 方差 > 2.0 and 图.width() > 200 and 图.height() >= 120


def 对比或更新(名, 图):
    路径 = os.path.join(基线目录, 名 + ".png")
    检(图不空白(图), "%s 截图非空白且尺寸正常" % 名,
      (图.width(), 图.height()))
    if 更新:
        os.makedirs(基线目录, exist_ok=True)
        检(图.save(路径), "%s 基准图已写入" % 名, 路径)
        return
    检(os.path.isfile(路径), "%s 基准图存在" % 名, 路径)
    if not os.path.isfile(路径):
        return
    基准 = QImage(路径)
    检(not 基准.isNull(), "%s 基准图可读" % 名)
    if 基准.isNull():
        return
    差异 = 均差(图, 基准)
    检(差异 <= 阈值均差, "%s 与基准图结构相近（均差 %.1f ≤ %.1f）"
       % (名, 差异, 阈值均差), (图.width(), 图.height(),
                             基准.width(), 基准.height()))


def 检辅助窗口无障碍(名, 窗口):
    问题 = []
    for 按钮 in 窗口.findChildren(QAbstractButton):
        if not 按钮.isVisible() or not 按钮.isEnabled():
            continue
        if (按钮.text().strip() or 按钮.toolTip().strip()
                or 按钮.accessibleName().strip()):
            continue
        问题.append("按钮:" + (按钮.objectName() or type(按钮).__name__))
    for 控件 in 窗口.findChildren(QLineEdit):
        if not 控件.isVisible() or not 控件.isEnabled():
            continue
        if not (控件.placeholderText().strip() or 控件.toolTip().strip()
                or 控件.accessibleName().strip()):
            问题.append("输入:" + (控件.objectName() or type(控件).__name__))
    for 控件 in 窗口.findChildren(QComboBox):
        if not 控件.isVisible() or not 控件.isEnabled():
            continue
        if not (控件.toolTip().strip() or 控件.accessibleName().strip()):
            问题.append("下拉:" + (控件.objectName() or type(控件).__name__))
    for 控件 in 窗口.findChildren(QSlider):
        if not 控件.isVisible() or not 控件.isEnabled():
            continue
        if not (控件.toolTip().strip() or 控件.accessibleName().strip()):
            问题.append("滑块:" + (控件.objectName() or type(控件).__name__))
    for 控件 in 窗口.findChildren(QPlainTextEdit):
        if not 控件.isVisible():
            continue
        if not (控件.placeholderText().strip() or 控件.toolTip().strip()
                or 控件.accessibleName().strip()):
            问题.append("多行文本:" + (控件.objectName() or type(控件).__name__))
    for 类, 类名 in ((QListWidget, "列表"), (QTreeWidget, "树")):
        for 控件 in 窗口.findChildren(类):
            if not 控件.isVisible():
                continue
            if not (控件.toolTip().strip() or 控件.accessibleName().strip()):
                问题.append(类名 + ":" + (控件.objectName() or type(控件).__name__))
    检(not 问题, "%s 可见控件都有可识别名称" % 名, 问题[:8])
    检(bool((窗口.windowTitle() or "").strip() or 窗口.accessibleName().strip()),
      "%s 窗口有标题或无障碍名称" % 名)
    可聚焦 = [w for w in 窗口.findChildren(QLineEdit) + 窗口.findChildren(QAbstractButton)
            if w.isVisible() and w.isEnabled()
            and int(w.focusPolicy()) != int(Qt.FocusPolicy.NoFocus)]
    检(bool(可聚焦), "%s 至少有一个可键盘聚焦控件" % 名)
    if 可聚焦:
        起点 = 可聚焦[0]
        见到 = set()
        当前 = 起点
        for _ in range(200):
            见到.add(id(当前))
            当前 = 当前.nextInFocusChain()
            if 当前 is 起点:
                break
        检(当前 is 起点 and len(见到) >= min(2, len(可聚焦)),
          "%s 焦点链可循环遍历" % 名, len(见到))


窗 = None
try:
    窗 = 核工坊Qt.主窗()
    窗.resize(1180, 760)
    窗.show()
    泵(200)
    窗.打开(os.path.join(根目录, "例子", "01_你好.xht"))
    泵(150)
    窗.装载项目树(根目录)
    泵(150)
    for 主题名 in ("深色", "浅色"):
        窗.换主题(主题名)
        泵(150)
        对比或更新("主窗_" + 主题名, 抓图(窗))

    窗.换主题("深色")
    泵(120)
    设置 = 设置窗口Qt.设置对话框(窗)
    设置.show()
    泵(180)
    检辅助窗口无障碍("设置窗口", 设置)
    对比或更新("设置_深色", 抓图(设置))
    for 行 in range(设置.左栏.count()):
        设置.左栏.setCurrentRow(行)
        泵(40)
        页名 = 设置.左栏.item(行).text()
        检辅助窗口无障碍("设置窗口/" + 页名, 设置)
    设置.左栏.setCurrentRow(0)
    泵(40)
    设置.取消()
    泵(80)

    查找 = 查找对话框.查找对话框(窗, 窗.当前)
    查找.show()
    泵(150)
    检辅助窗口无障碍("查找窗口", 查找)
    对比或更新("查找_深色", 抓图(查找))
    查找.close()
    泵(80)

    关于 = 帮助窗口.关于对话框(窗, 核.版本)
    关于.show()
    泵(120)
    检辅助窗口无障碍("关于窗口", 关于)
    关于.close()
    泵(60)

    历史 = 帮助窗口.版本历史对话框(窗, 核.版本, 根目录)
    历史.show()
    泵(120)
    检辅助窗口无障碍("版本历史窗口", 历史)
    历史.close()
    泵(60)

    跳 = 查找对话框.跳转对话框(窗, 窗.当前)
    跳.show()
    泵(100)
    检辅助窗口无障碍("跳转窗口", 跳)
    跳.close()
    泵(40)
    跳.deleteLater()
    泵(40)

    原项目 = 窗.项目目录
    窗.项目目录 = os.path.join(根目录, "例子")
    try:
        快速 = 快速打开.快速打开(窗, 同步=True)
        快速.show()
        泵(100)
        检辅助窗口无障碍("快速打开窗口", 快速)
        快速.close()
        泵(40)
        快速.deleteLater()
        泵(40)

        项目查 = 项目查找窗口.项目查找对话框(窗)
        项目查.show()
        泵(100)
        检辅助窗口无障碍("项目查找窗口", 项目查)
        项目查.close()
        泵(60)
    finally:
        窗.项目目录 = 原项目

    版本 = 版本控制窗口.版本控制窗口(窗, 配置临时)
    版本.show()
    版本.等待刷新()
    泵(60)
    检辅助窗口无障碍("版本控制窗口", 版本)
    版本.close()
    泵(60)
    版本.deleteLater()
    泵(40)
finally:
    if 窗 is not None:
        窗._收尾退出(真退出=True)
        窗.close()
        应用.processEvents()
    清理目录(配置临时)

raise SystemExit(验.结束())