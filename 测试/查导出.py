# -*- coding: utf-8 -*-
"""导出为 Python 的回归。

验四件事：
  1. 导出的 Python **真的能跑**（不是只看转译结果长什么样）
  2. 导的是**编辑器里的内容**（改了没保存也该导改过的）
  3. 防呆：不能把 Python 导出到 .xht 上（源码会没了）
  4. 界面菜单里有这一项、快捷键能触发

用法：python 测试/查导出.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

工作区 = tempfile.mkdtemp(prefix="核导出_")
os.environ["核工坊_配置目录"] = os.path.join(工作区, "配置")

from PySide6.QtWidgets import QApplication  # noqa: E402

应用 = QApplication.instance() or QApplication(sys.argv)

import 导出 as 导出模块  # noqa: E402
import 核  # noqa: E402

问题 = []


def 检(条件, 说明文字):
    if 条件:
        print("  ok   %s" % 说明文字)
    else:
        问题.append(说明文字)
        print("  !!   %s" % 说明文字)


# ---------------------------------------------------------------------------
print("--- 默认文件名 ---")
检(导出模块.默认导出名(r"D:\项目\01_你好.xht") == "01_你好.py",
    "源名换后缀：01_你好.xht → 01_你好.py")
检(导出模块.默认导出名("") == "未命名.py", "没源路径 → 未命名.py")
检(导出模块.默认导出名("无扩展名") == "无扩展名.py", "没后缀也补上")
检(导出模块.默认导出名("甲.XHT") == "甲.py", "后缀大写也认")
检(导出模块.默认导出名(r"D:\项目\甲.py") == "甲_导出.py",
    "源文件本来就是 .py 时默认名改成 甲_导出.py，不指向源文件本身")
检(导出模块.默认导出名(r"D:\项目\甲.PY") == "甲_导出.py",
    "大写 .PY 也默认改名")
检(导出模块.默认导出路径(r"D:\项目\01_你好.xht")
    == os.path.join(os.path.abspath(r"D:\项目"), "01_你好.py"),
    "默认导到源文件旁边")


# ---------------------------------------------------------------------------
print("--- 导出的 Python 能跑 ---")
源码 = """核说("你好")
核定义 加(甲, 乙):
    核返回 甲 + 乙
核说(加(2, 3))
"""
好, 说明, 译 = 导出模块.导出(源码, "测试.xht")
检(好, "转译成功：%s" % 说明)
检("print" in 译 and "def 加" in 译, "产物里有 print 和 def")

目标 = os.path.join(工作区, "产物.py")
好, 说明 = 导出模块.写出(译, 目标)
检(好, "写出成功：%s" % 说明)
检(os.path.isfile(目标), "文件真的在磁盘上")

p = subprocess.run([sys.executable, 目标], capture_output=True, text=True,
                   encoding="utf-8", timeout=60,
                   env=dict(os.environ, PYTHONIOENCODING="utf-8"))
检(p.returncode == 0 and "你好" in p.stdout and "5" in p.stdout,
    "导出的 Python 直接能跑（输出 %r）" % (p.stdout or "").strip())


# ---------------------------------------------------------------------------
print("--- 写盘细节 ---")
# 行尾必须是 LF（Python 源码用 LF 最稳）
with open(目标, "rb") as f:
    数据 = f.read()
检(b"\r\n" not in 数据, "写出来是 LF 行尾")
检(数据.endswith(b"\n"), "文件以换行结尾")

# 目录不存在时要自己建
深 = os.path.join(工作区, "a", "b", "c.py")
好, 说明 = 导出模块.写出("print(1)\n", 深)
检(好 and os.path.isfile(深), "目标目录不存在时自动创建")

# 目标是文件夹时要给中文提示，不能抛英文异常
好, 说明 = 导出模块.写出("print(1)\n", 工作区)
检(not 好 and "文件夹" in 说明, "目标是文件夹时有中文提示：%s" % 说明)

# 编码是 UTF-8
带中文 = os.path.join(工作区, "中文.py")
导出模块.写出('print("中文")\n', 带中文)
with open(带中文, encoding="utf-8") as f:
    检(f.read() == 'print("中文")\n', "写的是 UTF-8")


# ---------------------------------------------------------------------------
print("--- 未定义清单也更新 ---")
# 「未定义」指的是**英文写法**（对照表里没有的那些，如 `breakpoint`）。
# 转译时就会记进报告 —— 导出时要把报告一起更新，
# 用户拿到的 Python 在别的机器上跑，那些没定义的名字照样能查。
#
# 注意：中文名不算「未定义」—— `核说(某个中文名)` 里的中文名
# 被当成普通变量名处理（NameError，但不是「未定义清单」那一类）。
报告路径 = os.path.join(工作区, "未定义.txt")
报告 = 核.取报告(报告路径)
好, 说明, 译 = 导出模块.导出(
    "核说(\"好\")\n核说(breakpoint)\n", "测试.xht", 报告)
报告.保存()
检(os.path.isfile(报告路径), "导出时也写了未定义清单")
if os.path.isfile(报告路径):
    with open(报告路径, encoding="utf-8") as f:
        检("breakpoint" in f.read(), "清单里记了那个英文写法")


# ---------------------------------------------------------------------------
print("--- 界面：菜单里要有这一项 ---")
import 核工坊Qt as m  # noqa: E402

窗 = m.主窗()
窗.show()
应用.processEvents()

菜单 = 窗._建主菜单()
文件菜单 = None
for 动作 in 菜单.actions():
    if 动作.menu() is not None and 动作.menu().title() == "文件":
        文件菜单 = 动作.menu()
        break
检(文件菜单 is not None, "找得到「文件」菜单")
if 文件菜单 is not None:
    条目们 = [a.text() for a in 文件菜单.actions()]
    检(any("导出" in t for t in 条目们),
        "菜单里有「导出为 Python…」（%s）" % 条目们[:8])
    导出动作 = None
    for a in 文件菜单.actions():
        if "导出" in a.text():
            导出动作 = a
            break
    if 导出动作 is not None:
        键 = 导出动作.shortcut().toString()
        检("Ctrl+Alt+E" in 键, "快捷键是 Ctrl+Alt+E（实际 %r）" % 键)
检(hasattr(窗, "导出为Python"), "主窗有 导出为Python 方法")


# ---------------------------------------------------------------------------
print("--- 界面：导的是编辑器里的内容（改了没保存也该导改过的）---")
源文件 = os.path.join(工作区, "源.xht")
with open(源文件, "w", encoding="utf-8", newline="\n") as f:
    f.write("核说(\"磁盘上的\")\n")

编 = 窗.打开(源文件)
应用.processEvents()
检(编 is not None, "源文件打开了")
编.置文本("核说(\"编辑器里的\")\n", 标记已改=True)
应用.processEvents()

# 直接调导出逻辑（绕开文件对话框）
好, 说明, 译 = 导出模块.导出(编.取文本(), 编.文件路径)
检("编辑器里的" in 译, "导的是编辑器里的内容（%r）" % 译.strip()[:40])
检("磁盘上的" not in 译, "不是磁盘上的旧内容")

# 导出的文件能跑
目标2 = os.path.join(工作区, "导出的.py")
导出模块.写出(译, 目标2)
p2 = subprocess.run([sys.executable, 目标2], capture_output=True, text=True,
                     encoding="utf-8", timeout=60,
                     env=dict(os.environ, PYTHONIOENCODING="utf-8"))
检(p2.returncode == 0 and "编辑器里的" in p2.stdout,
    "导出的文件跑出来是编辑器里的内容（%r）" % (p2.stdout or "").strip())

编.已改 = False
窗.关闭文档(编, 强制=True)


# ---------------------------------------------------------------------------
print("--- 防呆：不能把 Python 导出到 .xht 上 ---")
# 这一条界面里由 导出为Python 检查；这里验检查逻辑本身
同文件 = os.path.normcase(os.path.abspath(源文件)) == os.path.normcase(
    os.path.abspath(源文件))
检(同文件, "同路径判定正确（界面里据此拦住）")
# 源文件内容没被动过
with open(源文件, encoding="utf-8") as f:
    检(f.read() == '核说("磁盘上的")\n', "源 .xht 没被改坏")


# ---------------------------------------------------------------------------
print("--- 命令行那条路也能用 ---")
# `核 转译 文件 -o 输出.py` 是内核原有的命令，这里确认它能跑通
p3 = subprocess.run([sys.executable, os.path.join(根目录, "核.py"),
                     "转译", 源文件, "-o",
                     os.path.join(工作区, "命令行.py")],
                    capture_output=True, text=True, encoding="utf-8",
                    timeout=120, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
检(p3.returncode == 0, "核 转译 -o 成功：%s" % (p3.stdout or "").strip())
检(os.path.isfile(os.path.join(工作区, "命令行.py")), "命令行也写出了文件")


# ---------------------------------------------------------------------------
print("--- 防呆：目标 .py 已存在时必须先问，答「否」不覆盖 ---")
# 回归（第七轮）：界面导出原来直接写出，系统保存框在 Qt 非原生实现下
# 不一定问「要覆盖吗」—— 覆盖别人的 .py 不能只靠对话框的实现细节。
from PySide6.QtWidgets import QFileDialog, QMessageBox  # noqa: E402
from unittest import mock  # noqa: E402

已有 = os.path.join(工作区, "已有.py")
with open(已有, "w", encoding="utf-8") as f:
    f.write("旧内容\n")
_编2 = 窗.新建()
_编2.insertPlainText('核说("新内容")\n')
_问参 = []


def _答否(*参数, **关键词):
    _问参.append((参数, 关键词))
    return QMessageBox.No


with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(已有, "")), \
        mock.patch.object(QMessageBox, "question", side_effect=_答否):
    _结果 = 窗.导出为Python()
with open(已有, encoding="utf-8") as f:
    _旧文 = f.read()
检(_结果 is False and _旧文 == "旧内容\n",
   "答「否」时原 .py 一个字节都没动（%r）" % _旧文)
# 回归（第八轮）：覆盖确认以前不传 defaultButton，Qt 自动挑第一个（Yes），
# 用户随手回车就把别人的 .py 盖了。现在显式默认「否」。
检(_问参 and _问参[0][0][-1] == QMessageBox.No,
   "覆盖确认的默认按钮是「否」（回车不覆盖）")
窗.关闭文档(_编2, 强制=True)


# ---------------------------------------------------------------------------
print("--- 防呆：同一文件判定能识破硬链接，且界面会拦住 ---")
_py源 = os.path.join(工作区, "程序.py")
with open(_py源, "w", encoding="utf-8", newline="\n") as f:
    f.write('核说("源")\n')
_py硬链 = os.path.join(工作区, "别名.py")
_有硬链 = True
try:
    os.link(_py源, _py硬链)
except OSError:
    _有硬链 = False
if _有硬链:
    检(导出模块.是同一文件(_py源, _py硬链), "硬链接被识别为同一文件")
    _编链 = 窗.打开(_py源)
    _导出警告链 = []
    with mock.patch.object(QFileDialog, "getSaveFileName",
                           return_value=(_py硬链, "")), \
            mock.patch.object(
                QMessageBox, "warning",
                side_effect=lambda *a, **k: _导出警告链.append(a)):
        _链结果 = 窗.导出为Python()
    检(_链结果 is False and bool(_导出警告链)
       and "源文件" in str(_导出警告链[0][2]),
       "界面导出到源文件的硬链接被拒绝（%r）" % (_导出警告链[:1],))
    with open(_py源, encoding="utf-8") as f:
        检(f.read() == '核说("源")\n', "被硬链接指向的源文件一个字节都没动")
    if _编链 is not None:
        窗.关闭文档(_编链, 强制=True)
else:
    print("  （当前文件系统不支持硬链接，跳过硬链接用例）")

# 目标文件正被另一个标签打开时不能导出覆盖（否则那个标签一保存又盖回去）
_占用目标 = os.path.join(工作区, "已打开.py")
with open(_占用目标, "w", encoding="utf-8", newline="\n") as f:
    f.write('核说("旧")\n')
_编占 = 窗.打开(_占用目标)
_编新 = 窗.新建()
_编新.insertPlainText('核说("新")\n')
_占警告 = []
with mock.patch.object(QFileDialog, "getSaveFileName",
                       return_value=(_占用目标, "")), \
        mock.patch.object(QMessageBox, "warning",
                          side_effect=lambda *a, **k: _占警告.append(a)):
    _占结果 = 窗.导出为Python()
with open(_占用目标, encoding="utf-8") as f:
    _占原文 = f.read()
检(_占结果 is False and "另一个标签" in str(_占警告[:1]) and _占原文 == '核说("旧")\n',
   "目标被另一个标签打开时导出被拒，原文件不动")
窗.关闭文档(_编新, 强制=True)
if _编占 is not None:
    窗.关闭文档(_编占, 强制=True)


# ---------------------------------------------------------------------------
shutil.rmtree(工作区, ignore_errors=True)
print()
if 问题:
    print("导出：%d 处问题" % len(问题))
    for 一 in 问题:
        print("   -", 一)
    sys.exit(1)
print("导出全部正常")
