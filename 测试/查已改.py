# -*- coding: utf-8 -*-
"""「已修改」标记的双向同步：撤销回存盘状态时必须自己变干净。

老行为只处理「变脏」不处理「变干净」：
  · 打开文件 → 打一个字 → Ctrl+Z 撤销回原样；
  · QTextDocument 的 modified 位被 Qt 复位成 False；
  · 可 编辑器.已改 还是 True：标签上留着 ●，关标签/关窗口照样问「要保存吗」，
    用户只能选「不保存」才关得掉，像是在跟程序吵架。

同时守住另一头（这条是 0.0.12 的老回归）：
  · 保存之后 rehighlight（切自动高亮、改制表宽、换主题都会触发）不许把
    文档重新标脏 —— 那是「重新排版」不是「内容变了」。

用法：python 测试/查已改.py
"""

import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
目录 = tempfile.mkdtemp(prefix="核已改_")
os.environ["核工坊_配置目录"] = 目录
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

应用 = QApplication.instance() or QApplication([])
import 核工坊Qt  # noqa: E402

窗 = 核工坊Qt.主窗()
坏 = []


def 检(条件, 说明, 详情=""):
    print(("  ok   " if 条件 else "  !!   ") + 说明)
    if not 条件:
        坏.append(说明)
        if 详情:
            print("       " + 详情)


def 标签文本(编):
    索引 = 窗.文档集.index(编)
    return 窗.标签栏.tabText(索引)


def 等一轮():
    for _ in range(3):
        应用.processEvents()


p = os.path.join(目录, "甲.xht")
with open(p, "w", encoding="utf-8") as f:
    f.write('核说("甲")\n核说("乙")\n')
编 = 窗.打开(p)
检(编.已改 is False, "刚打开不算已改")

print("== 一、打字 → 变脏 ==")
编.setFocus()
游 = 编.textCursor()
游.movePosition(QTextCursor.End)
编.setTextCursor(游)
编.insertPlainText("核说(\"丙\")\n")
等一轮()
检(编.已改 is True, "打一个字后 已改=True")
检(标签文本(编).startswith("●"), "标签上出现 ●（实际 %r）" % 标签文本(编))

print("== 二、撤销回存盘状态 → 自己变干净 ==")
编.undo()
等一轮()
检(编.document().isModified() is False, "撤销回原样后 document 不脏")
检(编.已改 is False, "撤销回原样后 已改=False（老代码这里是 True）")
检(not 标签文本(编).startswith("●"), "标签上的 ● 消失（实际 %r）" % 标签文本(编))

print("== 三、保存之后再 rehighlight，不许重新变脏 ==")
编.insertPlainText("核说(\"丁\")\n")
等一轮()
检(窗.保存(编, 弹窗=False), "保存成功")
检(编.已改 is False, "保存后 已改=False")
编.高亮.rehighlight()
等一轮()
检(编.已改 is False, "rehighlight 不把文档标脏")
编.设自动高亮(False)
等一轮()
检(编.已改 is False, "切自动高亮不把文档标脏")
编.设自动高亮(True)
等一轮()
检(编.已改 is False, "再切回来也不标脏")
窗.设制表宽(8)
等一轮()
检(编.已改 is False, "改制表宽不标脏")
窗.设制表宽(4)

print("== 四、撤销已保存的改动 → 跟磁盘不一样了，要重新算脏 ==")
编.undo()
等一轮()
检(编.已改 is True, "撤销已存盘的一笔后 已改=True（磁盘上是另一份内容）")
编.redo()
等一轮()
检(编.已改 is False, "重做回存盘状态后又变干净")

print()
print("已修改记：%d 处问题" % len(坏))
sys.exit(1 if 坏 else 0)
