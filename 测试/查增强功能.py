# -*- coding: utf-8 -*-
"""增强功能回归：编辑器补全 / 项目查找面板 / 运行报错定位 / 大纲 / 标签重排与会话恢复。

用法：python 测试/查增强功能.py（默认离屏，不弹窗）
"""

import json
import os
import re
import shutil
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from 测试工具 import 临时目录  # noqa: E402
_测试配置 = 临时目录(prefix="核增强配置_")
os.environ["核工坊_配置目录"] = _测试配置

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if 根 not in sys.path:
    sys.path.insert(0, 根)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from 测试工具 import 检查器, 等语法检查, 临时目录  # noqa: E402

应用 = QApplication.instance() or QApplication([])
import 主题  # noqa: E402
import 核  # noqa: E402
import 核工坊Qt  # noqa: E402
import 大纲  # noqa: E402
import 报错定位  # noqa: E402
import 补全  # noqa: E402
import 设置窗口Qt  # noqa: E402
import 配置 as 配置模块  # noqa: E402
import 项目查找窗口  # noqa: E402

验 = 检查器("查增强功能")
坏 = []
通过 = [0]


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 等去抖(编, 超时=1.0):
    """等补全的去抖定时器过去（180ms）。

    0.4.1 起自动补全改成停顿 180ms 才算候选（大文档每次按键遍历全文太慢：
    5000 行 34ms / 20000 行 140ms）。测试发完键必须等它，否则弹层还不可见。
    返回 True 表示已经等到（弹层可见或明确不该弹）。
    """
    截止 = time.time() + 超时
    while time.time() < 截止:
        QApplication.processEvents()
        定时 = getattr(编, "_补全定时器", None)
        if 定时 is None or not 定时.isActive():
            return True
        time.sleep(0.01)
    return False


def 按键(编, 键, 文本="", 修饰=Qt.NoModifier):
    """直接给编辑器发一个按键事件（QTest 对中文文本不可靠）。

    发完等去抖定时器过去再返回 —— 断言弹层状态前必须先让它有机会弹。
    """
    事件 = QKeyEvent(QEvent.KeyPress, 键, 修饰, 文本)
    编.keyPressEvent(事件)
    等去抖(编)


清理目录 = [_测试配置]


print("=== 一之二、补全性能与去抖守卫 ===")


def _造文档(行数):
    """造一份有定义/有类/有字符串的核语言源文档。"""
    行们 = []
    for i in range(行数):
        if i % 7 == 0:
            行们.append("核定义 函数%d(甲, 乙)：" % i)
            行们.append("    核返回 甲 + 乙")
        elif i % 11 == 0:
            行们.append("核类 类%d：" % i)
            行们.append("    核定义 __init__(自己)：")
            行们.append("        自己值 = %d" % i)
        elif i % 13 == 0:
            行们.append('    核说("三引号里的 核定义 不是真定义")')
        else:
            行们.append("把 变量%d = 核列表(1, 2, 3)" % i)
    return "\n".join(行们)


# —— 守卫一：候选计算的耗时 ——
# 5000 行本地实测 34ms；**CI 慢机实测 72.8ms**（2026-12-17 0.6.0 发布 CI
# 上就是因为 60ms 门限太紧红了一次）。取 3 次最小值再判，上限 300ms：
# CI 上仍有 4 倍余量；真的退化成 O(N²)（5000 行要几秒）会远超。
# 教训：性能门限别贴着本机实测值定 —— 跨机器差 2 倍很正常。
文档5千 = _造文档(5000)
补全.候选(文档5千, "核", 核, 40)          # 预热（内置词表缓存）
_候选耗时们 = []
for _ in range(3):
    起 = time.perf_counter()
    补全.候选(文档5千, "核", 核, 40)
    _候选耗时们.append((time.perf_counter() - 起) * 1000)
耗时 = min(_候选耗时们)
# 覆盖率（coverage）统计会让纯逻辑慢 5~7 倍（本地实测同一段代码
# 34ms → 215ms）。性能门限不该在覆盖率下卡，否则 CI 质量门禁 job 必红。
_在覆盖率下 = ("coverage" in sys.modules) or bool(os.environ.get("COVERAGE_PROCESS_START"))
if _在覆盖率下:
    print("  --   覆盖率统计下性能数据失真 → 跳过耗时门限（实测 %.1f ms）" % 耗时)
else:
    检(耗时 < 300, "5000 行文档算一次候选 < 300ms（实测 %.1f ms，3 次取最小）" % 耗时,
       "补全候选要遍历全文找定义；超时说明遍历退化了")

# —— 守卫二：编辑器自动弹出必须走定时器（异步），不是同步算完 ——
w2 = 核工坊Qt.主窗()
_编_去抖 = w2.新建()
_编_去抖.置文本("核定义 招呼声()：\n    核通过\n核说(招")
_游 = _编_去抖.textCursor()
_游.movePosition(_游.MoveOperation.End)
_编_去抖.setTextCursor(_游)
# 直接发事件，**不用** 按键() 里的等去抖
_事件 = QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, "呼")
_编_去抖.keyPressEvent(_事件)
_定时 = getattr(_编_去抖, "_补全定时器", None)
检(_定时 is not None and _定时.isActive(),
   "键入字符后补全走 180ms 去抖（定时器在跑）",
   "自动弹出必须是异步的，否则大文档每次按键都遍历全文")
检(not _编_去抖._补全可见(),
   "去抖期间弹层还没出来（证明不是同步算完）")
# 收尾：等它弹出来，确认功能真的没坏
等去抖(_编_去抖)
检(_编_去抖._补全可见(), "去抖结束后弹层正常出现")
_编_去抖.隐藏补全()
w2.close()
QApplication.processEvents()

print("=== 一、代码补全：纯逻辑 ===")
检(补全.取前缀("核说(招", 4) == ("招", 3), "取前缀：中文前缀")
检(补全.取前缀("abc_1", 5) == ("abc_1", 0), "取前缀：英文/数字/下划线")
检(补全.取前缀("x 1", 3) == ("1", 2), "取前缀：数字前停")
检(补全.是词字符("核") and 补全.是词字符("_") and not 补全.是词字符("-"),
   "是词字符：汉字/下划线是，减号不是")

词表 = 补全.内置词表(核)
检("核定义" in 词表 and "核说" in 词表 and "print" in 词表,
   "内置词表含对照表里的关键词/函数（中英文）")
检(len(词表) > 300, "内置词表数量够大", str(len(词表)))

# 缓存按对象身份比较并持有强引用：换一个内核对象不能沿用上一个内核的词表
class _临时内核甲:
    关键词表 = {"甲词": "甲词英"}
class _临时内核乙:
    关键词表 = {"乙词": "乙词英"}
_词甲 = 补全.内置词表(_临时内核甲)
_词乙 = 补全.内置词表(_临时内核乙)
检("甲词" in _词甲 and "乙词" in _词乙 and "甲词" not in _词乙,
   "内置词表：不同内核对象各自取词表，不串缓存")
检(getattr(补全, "_内置缓存内核", None) is _临时内核乙,
   "内置词表：缓存持有内核对象强引用（不靠 id 复用）")
补全.内置词表(核)  # 还原成真实内核，避免影响后面的性能计时

样文 = (
    "核定义 招呼(名字)：\n"
    "    核返回 名字\n"
    "核异步 核定义 异步取()：\n"
    "    核通过\n"
    "核类 盒子：\n"
    "    核定义 取(自己)：\n"
    "        核返回 自己\n"
    "核从 数学 核导入 核正弦, 核余弦 核作为 余弦, 核正切 as 正切别名\n"
    "核导入 核数学库 核作为 数\n"
    "核导入 工具\n"
    "import os as 系统库\n"
    "import os.path\n"
    "def 英文函数(甲)：\n"
    "    返回 甲\n"
    "async def 异步英文()：\n"
    "    pass\n"
    "class 英文类：\n"
    "    def 核取(self)：\n"
    "        return self\n"
    "from 工具2 import 成员甲 as 成员乙\n"
    "from 工具3 import (成员丙, 成员丁)\n"
    "核定义 带[怪]：\n"
    "    核通过\n"
    '核说("""\n'
    "核定义 假定义()：\n"
    "    核通过\n"
    '""")\n'
    "# 核定义 注释假()：\n"
)
定义名 = 补全.文档定义名(样文)
检("招呼" in 定义名 and "异步取" in 定义名 and "盒子" in 定义名 and "取" in 定义名,
   "文档定义名：核定义 / 核异步 / 核类 / 方法")
检("核正弦" in 定义名 and "余弦" in 定义名 and "正切别名" in 定义名
   and "核正切" not in 定义名,
   "文档定义名：核导入（含核作为/as 别名，别名时不列原成员名）")
检("数" in 定义名 and "工具" in 定义名 and "系统库" in 定义名,
   "文档定义名：核导入/import 的模块名与别名", str(定义名))
检("os.path" not in 定义名 and "带[怪]" not in 定义名,
   "文档定义名：过滤点号模块与含符号的非法定义名", str(定义名))
检("假定义" not in 定义名 and "注释假" not in 定义名,
   "文档定义名：跳过三引号字符串与注释里的假定义", str(定义名))
检("英文函数" in 定义名 and "异步英文" in 定义名 and "英文类" in 定义名
   and "核取" in 定义名,
   "文档定义名：英文 def / async def / class 与方法", str(定义名))
检("成员乙" in 定义名 and "成员甲" not in 定义名,
   "文档定义名：英文 from ... import 的 as 别名", str(定义名))
检("成员丙" in 定义名 and "成员丁" in 定义名,
   "文档定义名：英文 from ... import 括号成员", str(定义名))
检("os" in 定义名,
   "文档定义名：虚线 import 绑定顶层包名", str(定义名))
_多行导入 = 补全.文档定义名(
    "from 工具 import (\n"
    "    甲,\n"
    "    乙 核作为 乙二,\n"
    ")\n"
    "核从 工具2 核导入 (\n"
    "    丙,\n"
    ")\n"
    "import os; import sys\n"
    "核导入 核数学库; 核导入 核时间库\n"
)
检(all(名 in _多行导入 for 名 in ("甲", "乙二", "丙", "os", "sys",
                                "核数学库", "核时间库")),
   "文档定义名：跨行括号导入与分号多导入都进入补全", str(_多行导入))
检("乙" not in _多行导入, "文档定义名：跨行导入别名不列原名", str(_多行导入))
_收尾分号 = 补全.文档定义名(
    "核从 工具 核导入 (\n"
    "    甲,\n"
    "    乙\n"
    "); 丙 = 1\n"
)
检("甲" in _收尾分号 and "乙" in _收尾分号,
   "文档定义名：跨行括号导入收尾行的分号不吞掉成员", str(_收尾分号))
_分号导入 = 补全.文档定义名(
    "核从 工具 核导入 甲；乙 = 1\n"
    "import os; x = 1\n"
    "核导入 核数学库 核作为 数；数 = 2\n"
)
检("甲" in _分号导入 and "乙" not in _分号导入,
   "文档定义名：全角分号后的赋值不算导入成员", str(_分号导入))
检("x" not in _分号导入 and "数" in _分号导入,
   "文档定义名：import 分号后的非导入语句不产生假绑定", str(_分号导入))
_续行导入 = 补全.文档定义名(
    "核从 工具 核导入 甲, \\\n"
    "    乙 核作为 丙\n"
    "核说(甲)\n"
)
检("甲" in _续行导入 and "丙" in _续行导入 and "乙" not in _续行导入,
   "文档定义名：反斜杠续行的导入成员与别名", str(_续行导入))
_续行模块 = 补全.文档定义名(
    "核导入 工具, \\\n"
    "    核时间库 核作为 时\n"
    "核说(工具)\n"
)
检("工具" in _续行模块 and "时" in _续行模块 and "核时间库" not in _续行模块,
   "文档定义名：反斜杠续行的导入模块与别名", str(_续行模块))

检(补全.候选(样文, "招") == ["招呼"], "候选：按中文前缀匹配")
检("招呼" not in 补全.候选(样文, "招呼"), "候选：完全等于前缀的词不列出")
检("print" in [w.lower() for w in 补全.候选("", "PR")],
   "候选：ASCII 前缀不区分大小写")
检(补全.候选("", "", 上限=5) and len(补全.候选("", "", 上限=5)) == 5,
   "候选：空前缀（手动呼出）按上限截断")
检(补全.候选(样文, "", 上限=3) == ["招呼", "异步取", "盒子"],
   "候选：空前缀优先列当前文档定义，不被内置词淹没")
检(all(补全.是词字符(c) for w in 补全.候选("", "") for c in w),
   "候选：词表里没有带点/空格的非法标识符")

样式深 = 主题.生成样式(主题.取主题("深色"), 12, "Consolas")
样式浅 = 主题.生成样式(主题.取主题("浅色"), 12, "Consolas")
检("QListWidget#补全列表" in 样式深 and "QListWidget#补全列表" in 样式浅,
   "主题：深/浅色都包含补全弹层样式")
检("QListWidget#补全列表 QScrollBar:vertical" in 样式深
   and "QListWidget#补全列表 QScrollBar:vertical" in 样式浅,
   "主题：补全弹层滚动条槽色跟浮层底一致")

print("=== 二、代码补全：编辑器交互 ===")
w = 核工坊Qt.主窗()
编 = w.新建()
编.置文本(
    "核定义 招呼声()：\n    核通过\n核定义 招呼乙()：\n    核通过\n核说(招"
)
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.显示补全()
检(编._补全可见(), "输入前缀调 显示补全 后弹层可见")
检(编._补全列表 is not None and 编._补全列表.count() == 2
   and all(编._补全列表.item(i).text().startswith("招")
           for i in range(编._补全列表.count())),
   "候选列表只列出以「招」开头的定义名")
检(编._补全列表.currentRow() == 0, "默认选中第一项")
检(编._补全列表.parent() is 编.viewport(),
   "补全列表是编辑器视口内的子控件（不抢键盘/输入法焦点）")
按键(编, Qt.Key_Down)
检(编._补全列表.currentRow() == 1, "下键把选中项移到第二项")
第二 = 编._补全列表.item(1).text()
按键(编, Qt.Key_Return)
检(not 编._补全可见() and 编.toPlainText().endswith("核说(" + 第二),
   "回车接受候选：前缀被替换成选中的词并收起弹层",
   repr(编.toPlainText().splitlines()[-1]))

# 输入字符触发 + Esc 关闭
编.置文本("核定义 招呼声()：\n    核通过\n核说(招")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
按键(编, 0, "呼")
检(编.toPlainText().splitlines()[-1] == "核说(招呼", "键入字符正常进入文档")
检(编._补全可见() and 编._补全列表.count() == 1
   and 编._补全列表.item(0).text() == "招呼声",
   "键入后按新前缀刷新出唯一候选")
按键(编, Qt.Key_Tab)
检(编.toPlainText().splitlines()[-1] == "核说(招呼声" and not 编._补全可见(),
   "Tab 接受补全（弹层开着时 Tab 不再缩进）")

编.置文本("核定义 招呼声()：\n    核通过\n核说(招")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.显示补全()
按键(编, Qt.Key_Escape)
检(not 编._补全可见() and 编.toPlainText().splitlines()[-1] == "核说(招",
   "Esc 只收起弹层、不改文本")

# 事件过滤器兜底：列表直接收到普通字符也必须转发给编辑器，不能吞字
编.置文本("核定义 招呼声()：\n    核通过\n核说(招")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.显示补全()
QApplication.sendEvent(编._补全列表,
                      QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, "呼"))
检(编.toPlainText().splitlines()[-1] == "核说(招呼" and not 编._补全可见()
   and 编._补全定时器.isActive(),
   "列表事件过滤器把普通字符转发给编辑器，旧候选先收起再等去抖")
等去抖(编)
检(编._补全可见() and 编._补全列表.count() == 1
   and 编._补全列表.item(0).text() == "招呼声",
   "去抖结束后按新前缀刷新出正确候选")
检(编._补全列表.item(0).sizeHint().height()
   == max(22, 编._补全列表.fontMetrics().height() + 8),
   "补全弹层按列表自身字体固定项高（高分屏下不会只露 4–5 项）")
编.隐藏补全()

# 光标前有 emoji（UTF-16 占两个代码单元）：Qt 的 positionInBlock 不能直接当
# Python 字符串下标，否则前缀、补全替换、关闭括号跳过、当前行列都会错位。
检(编._码点列("😀核正x", 4) == 3 and 编._UTF16宽("😀核正") == 4,
   "UTF-16 列换算成 Python 下标（emoji 占 2 单元、1 个码点）")
编.置文本("核定义 招呼声()：\n    核通过\n核说(\"😀\" + 招")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.显示补全()
检(编._补全可见() and 编._补全列表.count() == 1
   and 编._补全列表.item(0).text() == "招呼声",
   "emoji 后面的前缀仍能正确取到（不把前一个字符算进前缀）")
按键(编, Qt.Key_Return)
末行 = 编.toPlainText().splitlines()[-1]
检(末行 == '核说("😀" + 招呼声' and not 编._补全可见(),
   "emoji 后面接受补全：只替换前缀、emoji 不被删掉", repr(末行))
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
检(编.当前行列() == (3, len(末行) + 1),
   "当前行列按码点计列（emoji 不算两列）", repr(编.当前行列()))
w.更新状态栏()
检(("行 3, 列 %d" % (len(末行) + 1)) in w.状态右.text(),
   "状态栏行列也按码点计列", repr(w.状态右.text()))
编.置文本('核说("😀")')
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
游.movePosition(游.MoveOperation.Left)
编.setTextCursor(游)
编.keyPressEvent(QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, ")"))
检(编.toPlainText() == '核说("😀")',
   "emoji 后面输入右括号：跳过已有的右括号，不重复插入",
   repr(编.toPlainText()))

# 三引号续行：行尾列（== 行长）与空行也算在字符串里，不能自动配对
编.置文本('核说("""第一行\n第二行\n\n""")\n')
块二 = 编.document().findBlockByNumber(1)
游 = 编.textCursor()
游.setPosition(块二.position() + len(块二.text()))
编.setTextCursor(游)
检(编._在串或注释里(), "三引号续行的行尾仍在字符串里")
块空 = 编.document().findBlockByNumber(2)
游 = 编.textCursor()
游.setPosition(块空.position())
编.setTextCursor(游)
检(编._在串或注释里(), "三引号续行的空行仍在字符串里")
块闭 = 编.document().findBlockByNumber(3)
游 = 编.textCursor()
游.setPosition(块闭.position() + 3)
编.setTextCursor(游)
检(not 编._在串或注释里(), "三引号闭合引号之后不算在字符串里")
编.置文本('核说（“““第一行\n第二行\n”””）\n')
块二 = 编.document().findBlockByNumber(1)
游 = 编.textCursor()
游.setPosition(块二.position() + len(块二.text()))
编.setTextCursor(游)
检(编._在串或注释里(), "中文三引号续行的行尾也在字符串里")

# 弹层开着时继续输入：新字符已进编辑区、候选还没重算，旧弹层必须先收起，
# 否则这时回车会把旧候选顶到新前缀上（实测「招」弹「招呼乙」，敲「声」后
# 直接回车仍上屏「招呼乙」）。
编.置文本(
    "核定义 招呼乙()：\n    核通过\n核定义 招呼声()：\n    核通过\n核说(招"
)
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.显示补全()
检(编._补全可见() and 编._补全列表.count() == 2, "「招」前缀弹出两个候选")
旧首 = 编._补全列表.item(0).text()
编.keyPressEvent(QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, "声"))
检(not 编._补全可见() and 编._补全定时器.isActive(),
   "输入新字符后旧候选立即收起，不会拿旧候选误上屏", "旧首=" + 旧首)
等去抖(编)
检(not 编._补全可见() and 编.toPlainText().splitlines()[-1] == "核说(招声",
   "新前缀无匹配时去抖后保持收起，文本不被旧候选改写",
   repr(编.toPlainText().splitlines()[-1]))

# 程序化改文本 / 跳到行（菜单动作、报错定位等）也要收起弹层
编.置文本("核定义 招呼声()：\n    核通过\n核说(招")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.显示补全()
编.insertPlainText("呼")
检(not 编._补全可见(), "程序化改文本（菜单动作/撤销）后旧候选收起")
编.置文本("核定义 招呼声()：\n    核通过\n核说(招)\n乙 = 2\n")
游 = 编.textCursor()
块三 = 编.document().findBlockByNumber(2)
游.setPosition(块三.position() + 4)
编.setTextCursor(游)
编.显示补全()
检(编._补全可见(), "定位前弹层正常可见")
检(编.跳到行(4) is True and not 编._补全可见()
   and 编.textCursor().blockNumber() + 1 == 4,
   "跳到行搬走光标时收起旧候选，不拿旧词替换新行前缀")

# Ctrl+Space：空前缀也能呼出
编.置文本("甲 = 1\n")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
按键(编, Qt.Key_Space, " ", Qt.ControlModifier)
检(编._补全可见() and 编._补全列表.count() > 0, "Ctrl+Space 空前缀手动呼出")
按键(编, Qt.Key_Escape)

# 字符串里不自动弹
编.置文本('核说("招呼")\n')
游 = 编.textCursor()
游.setPosition(5)   # 光标在字符串里，前缀为「招」
编.setTextCursor(游)
编.显示补全()
检(not 编._补全可见(), "字符串里不自动弹补全")
编.隐藏补全()

# 关掉开关后不弹
w.设自动补全(False)
编.置文本("核定义 招呼声()：\n    核通过\n核说(招")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.显示补全()
检(not 编._补全可见(), "关闭自动补全后不再自动弹层")
按键(编, Qt.Key_Space, " ", Qt.ControlModifier)
检(编._补全可见(), "关闭自动补全后 Ctrl+Space 仍可手动呼出")
编.keyPressEvent(QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, "呼"))
检(not 编._补全可见(),
   "关闭自动补全时，手动呼出的弹层在继续键入后也会收起（不残留旧候选）")
编.隐藏补全()
w.设自动补全(True)

# 去抖还没触发时立刻手动呼出：旧定时器必须被取消，不能过会儿把弹层收掉
编.置文本("")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
编.keyPressEvent(QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, "a"))
编.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Backspace, Qt.NoModifier, ""))
检(编._补全定时器.isActive(), "退格后仍有排队的自动刷新")
按键(编, Qt.Key_Space, " ", Qt.ControlModifier)
检(编._补全可见() and not 编._补全定时器.isActive(),
   "手动 Ctrl+Space 取消在途去抖（空前缀手动弹层不会被随后收掉）")
QTest.qWait(280)
检(编._补全可见(), "等过去抖时长后手动弹层仍在")
编.隐藏补全()

# 输入法组字时让路
编._组字中 = True
编.显示补全()
检(not 编._补全可见(), "输入法组字期间不弹补全")
编._组字中 = False

# 设置窗口里的勾选框
设 = 设置窗口Qt.设置对话框(w)
检(设.勾补全.isChecked() == w.自动补全, "设置窗口有「代码补全」勾选项且与当前值一致")
设.勾补全.setChecked(False)
检(w.自动补全 is False and not 编._补全开, "取消勾选立即生效到编辑器")
设.取消()
设.deleteLater()
检(w.自动补全 is True and 编._补全开, "设置窗口取消后补全开关被还原")

# 拖放临时浏览 + 设置里换目录 + 取消：不能把临时目录误写回持久目录
_设置前目录 = w.项目目录
_设置前持久 = getattr(w, "_持久项目目录", _设置前目录)
_临时根 = 临时目录(prefix="核设置临时_")
清理目录.append(_临时根)
_临时甲 = os.path.join(_临时根, "甲")
_临时乙 = os.path.join(_临时根, "乙")
os.makedirs(_临时甲); os.makedirs(_临时乙)
w.装载项目树(_临时甲, 记住=False)
_设2 = 设置窗口Qt.设置对话框(w)
w.装载项目树(_临时乙)
_设2.取消()
_设2.deleteLater()
检(w.项目目录 == _临时甲 and w._持久项目目录 == _设置前持久,
   "取消设置后从临时浏览切回来的目录不会污染持久项目目录",
   "目录=%r 持久=%r" % (w.项目目录, w._持久项目目录))
w.装载项目树(_设置前目录, 记住=False)
w._持久项目目录 = _设置前持久
编.隐藏补全()

print("=== 三、项目内查找：扫描逻辑 ===")
项目录 = 临时目录(prefix="核增强项目_")
清理目录.append(项目录)
os.makedirs(os.path.join(项目录, "build"), exist_ok=True)
with open(os.path.join(项目录, "好.xht"), "w", encoding="utf-8") as f:
    f.write("苹果 = 1\n乙 = 2\n")
with open(os.path.join(项目录, "说明.md"), "w", encoding="utf-8") as f:
    f.write("第一行\n第二行 苹果\n")
with open(os.path.join(项目录, "英.xht"), "w", encoding="utf-8") as f:
    f.write("Apple = 1\napple = 2\n")
with open(os.path.join(项目录, "坏编码.xht"), "wb") as f:
    f.write(b"\xff\xfe\x00\x01\xff\x80 not utf8 and not gbk")
with open(os.path.join(项目录, "二进制.xht"), "wb") as f:
    f.write(b"abc\x00def")
with open(os.path.join(项目录, "build", "注释.xht"), "w", encoding="utf-8") as f:
    f.write("苹果 在隐藏目录里\n")
with open(os.path.join(项目录, "_私有.xht"), "w", encoding="utf-8") as f:
    f.write("苹果 在隐藏文件里\n")

命中, 跳过, 总数, 截了 = 项目查找窗口.扫描项目(项目录, "苹果")
相对们 = [h[1] for h in 命中]
检(总数 == 2 and len(命中) == 2 and not 截了, "默认找到 2 处（好.xht、说明.md）")
检("好.xht" in 相对们 and "说明.md" in 相对们, "结果覆盖 .xht 与 .md")
检(not any("注释.xht" in r for r in 相对们), "build 目录不进项目内查找")
检(not any("_私有.xht" in r for r in 相对们),
   "下划线开头的隐藏文件与快速打开同口径，不进项目内查找")
检(len(跳过) == 2 and any("坏编码.xht" in s for s in 跳过)
   and any("二进制.xht" in s for s in 跳过),
   "读不了的坏编码与含 NUL 的二进制都列入跳过", str(跳过))

_命, _跳, 总, _截 = 项目查找窗口.扫描项目(项目录, "apple")
_命2, _跳2, 总2, _截2 = 项目查找窗口.扫描项目(项目录, "apple", 区分大小写=True)
检(总 == 2 and 总2 == 1, "区分大小写开关生效（apple 默认 2 处、区分后 1 处）")
_命3, _跳3, 总3, _截3 = 项目查找窗口.扫描项目(项目录, r"^苹果", 正则=True)
检(总3 == 1 and _命3[0][1] == "好.xht", "正则模式按行首匹配")
_命4, _跳4, 总4, 截4 = 项目查找窗口.扫描项目(项目录, "苹果", 上限=1)
检(总4 == 2 and len(_命4) == 1 and 截4, "超过上限时仍统计总数并标记截断")
正则错了 = False
try:
    项目查找窗口.扫描项目(项目录, "(", 正则=True)
except re.error:
    正则错了 = True
检(正则错了, "正则写错时抛 re.error 由界面层提示")
取消次数 = [0]
def _该取消():
    取消次数[0] += 1
    return 取消次数[0] >= 3
已取消 = False
try:
    项目查找窗口.扫描项目(项目录, "苹果", 取消=_该取消)
except 项目查找窗口.扫描已取消:
    已取消 = True
检(已取消 and 取消次数[0] >= 3,
   "扫描项目支持取消回调，被作废时抛 扫描已取消", str(取消次数))

print("=== 四、项目内查找：面板与跳转 ===")
原目录 = w.项目目录
w.装载项目树(项目录, 记住=False)
try:
    框 = w.在项目中查找()
    检(框 is not None and 框.isVisible(), "在项目中查找 打开非模态面板")
    结果 = 框.同步查找("苹果")
    检(结果 is not None and 框.结果树.topLevelItemCount() == 2,
       "面板按文件分组（2 个文件）")
    检("找到 2 处" in 框.状态.text() and "跳过 2 个" in 框.状态.text(),
       "面板状态写清命中数与跳过数", 框.状态.text())
    根1 = 框.结果树.topLevelItem(0)
    检(根1.childCount() >= 1 and "第 1 行" in 根1.child(0).text(0),
       "子项带行号与行内容", 根1.child(0).text(0) if 根1.childCount() else "")
    # 跳第 2 行的命中：说明.md 的第二行
    说明组 = None
    for i in range(框.结果树.topLevelItemCount()):
        if "说明.md" in 框.结果树.topLevelItem(i).text(0):
            说明组 = 框.结果树.topLevelItem(i)
    检(说明组 is not None, "找到说明.md 分组")
    if 说明组 is not None:
        条目 = 说明组.child(0)
        框._双击(条目, 0)
        检(w.当前 is not None and w.当前.文件路径
           and os.path.basename(w.当前.文件路径) == "说明.md",
           "双击结果切到对应文件标签")
        检(w.当前.textCursor().blockNumber() + 1 == 2, "光标跳到命中行（第 2 行）")
    检(w.在项目中查找() is 框, "面板开着时再按 Ctrl+Shift+F 复用同一个面板")
    # 区分大小写 + 正则选项
    框.勾区分.setChecked(True)
    框.同步查找("apple")
    检(框.结果树.topLevelItemCount() >= 1
       and "找到 1 处" in 框.状态.text(), "面板的区分大小写选项生效", 框.状态.text())
    框.勾区分.setChecked(False)
    框.勾正则.setChecked(True)
    检(框.同步查找("(") is None and "正则" in 框.状态.text(),
       "面板对写错的正则给出提示而不崩")
    检(框.结果树.topLevelItemCount() == 0,
       "同步查找正则在写错时清掉旧结果树（状态与列表一致）")
    框.勾正则.setChecked(False)
    框.同步查找("苹果")
    框.勾正则.setChecked(True)
    框.输入框.setText("(")
    框.查找()
    检(框.结果树.topLevelItemCount() == 0 and "正则" in 框.状态.text(),
       "异步查找正则写错时也清掉旧结果树")
    框.输入框.setText("")
    框.查找()
    检(框.结果树.topLevelItemCount() == 0 and "先输入" in 框.状态.text(),
       "空关键词查找同样清掉旧结果树")
    框.勾正则.setChecked(False)
    框.状态.setText("正在查找「旧」…")
    框._失败(框._代 - 1, "旧失败")
    检(框.状态.text() == "正在查找「旧」…", "过期的旧任务失败不覆盖当前状态")
    框._失败(框._代, "新失败")
    检("查找出错" in 框.状态.text(), "当前任务失败时显示错误提示")
    原跑 = 框._池.跑
    发记 = []
    def 替跑(函数, 完成=None, 失败=None, 取消=None):
        发记.append(取消)
    框._池.跑 = 替跑
    try:
        框.输入框.setText("苹果")
        框.查找()
        旧取消 = 发记[-1]
        框.查找()
        新取消 = 发记[-1]
        检(旧取消 is not None and callable(旧取消) and 旧取消() is True,
           "新查找作废旧后台任务：旧任务的取消回调返回真")
        检(新取消 is not None and 新取消() is False,
           "当前新任务的取消回调保持未取消")
    finally:
        框._池.跑 = 原跑
    框.close()
finally:
    w.装载项目树(原目录, 记住=False)

print("=== 五、运行报错定位 ===")
检(报错定位.解析出错位置("语法错误：C:\\项目\\错.xht 第 7 行\n  原文：核定义 f(：\n")
   == (7, "C:\\项目\\错.xht"), "解析语法错误：文件名 + 行号")
检(报错定位.解析出错位置("普通输出：\n语法错误：C:\\项目\\错.xht 第 7 行\n") is None,
   "程序普通输出里的「语法错误：…」不算（缺详情续行）")
运行文 = (
    "运行出错：名字错误：名字 'x' 没有定义\n"
    "  第 4 行，在 <module>：核说(平方(3))\n"
    "  第 2 行，在 平方：核返回 x * x\n"
    "  提示：检查名字\n"
)
检(报错定位.解析出错位置(运行文) == (2, None),
   "解析运行错误：取最后一条帧（真正抛异常的行）")
检(报错定位.解析出错位置(
    "运行出错：甲\n  第 9 行，在 a：x\n运行出错：乙\n  第 5 行，在 b：y\n"
) == (5, None), "多个运行出错块取最后一个")
检(报错定位.解析出错位置("普通输出\n没有错误\n") is None, "没有报错时返回 None")
检(报错定位.解析出错位置("") is None, "空文本返回 None")
检(报错定位.解析出错位置(
    "语法错误：a.xht 第 3 行\n  原因：少了冒号\n运行出错：X\n  第 8 行，在 f：x\n"
) == (3, "a.xht"), "语法错误优先于运行错误")

编.置文本("甲 = 1\n乙 = 2\n丙 = 3\n")
检(编.标出错行(2) is True and 编._错误行 == 2, "编辑器标出错行成功")
检(len(编.extraSelections()) == 2 and len(编._错误选区) == 1
   and 编._错误选区[0].cursor.blockNumber() == 1,
   "出错行高亮与当前行高亮共存（2 条选区）")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
编.setTextCursor(游)
检(编._错误行 == 2 and len(编.extraSelections()) == 2
   and 编._当前行选区.cursor.blockNumber() == 编.textCursor().blockNumber()
   and 编._当前行选区.cursor.blockNumber() != 1
   and 编._错误选区[0].cursor.blockNumber() == 1,
   "移动光标后当前行高亮不冲掉出错行高亮")
编.换主题()
检(编._错误行 == 2 and len(编.extraSelections()) == 2
   and 编._错误选区[0].cursor.blockNumber() == 1,
   "换主题后出错行高亮仍保留且与当前行高亮共存")
检(编.标出错行(0) is False and 编.标出错行(99) is False, "越界行号拒绝标记")
检(编._错误行 == 2, "非法行号不覆盖已有的出错行")
游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
游.insertText("\n丁 = 4")
检(编._错误行 is None and not 编._错误选区
   and len(编.extraSelections()) == 1,
   "用户一编辑就撤掉旧的出错行高亮（当前行高亮仍在）")

# 主窗：按运行输出定位（未命名文档走当前文档）
w._显示文档(编)
编.置文本("核定义 平方(甲)：\n    核返回 甲 + 没定义\n\n核说(平方(3))\n")
w._本轮运行路径 = None
检(w._定位报错(运行文) is True, "主窗按运行输出定位成功")
检(编._错误行 == 2 and 编.textCursor().blockNumber() + 1 == 2,
   "未命名文档被定位到第 2 行")
编.清除错误行()
检(w._定位报错("语法错误：别的文件.xht 第 3 行\n  原因：少了冒号\n") is False
   and 编._错误行 is None, "报错文件不是当前文档时不硬标")

# 本轮输出缓冲超 50 万字时保留尾部，末尾报错仍可解析
w._本轮输出 = []
w._本轮输出字 = 0
for _i in range(14):
    w._写控制台("日" * 40000)
w._写控制台(运行文)
检(w._本轮输出字 <= 500000
   and 报错定位.解析出错位置("".join(w._本轮输出)) == (2, None),
   "超长输出只保留尾部，末尾报错仍可解析", str(w._本轮输出字))
w._本轮输出 = []
w._本轮输出字 = 0
w._写控制台("核说(1)\n")
w._写控制台("语法错误：假.xht 第 1 行\n  原因：x\n", 记入本轮=False)
检("".join(w._本轮输出) == "核说(1)\n",
   "界面自己的提示（F9/回显/标记）不混入本轮报错解析缓冲",
   repr("".join(w._本轮输出)))
w._写控制台("清空前残留\n")
w.清空控制台()
检(w.控制台.toPlainText() == "" and w._本轮输出 == [] and w._本轮输出字 == 0,
   "清空控制台同时清掉报错解析用的本轮输出缓冲")
w._本轮输出 = None
w._本轮输出字 = 0

# F9 语法检查也会定位
w._显示文档(编)
编.置文本("核定义 f(：\n    核通过\n")
w.检查语法()
等语法检查(w)
检(编._错误行 == 1, "F9 语法检查失败后标出出错行", str(编._错误行))
编.置文本("核定义 f()：\n    核通过\n")
编.标出错行(1)
w.检查语法()
等语法检查(w)
检(编._错误行 is None, "F9 语法检查通过后清除旧的出错行高亮")

# F9 后台化：慢检查不阻塞调用方；检查期间改了文本，旧结果作废不误标错误。
_原编译_慢 = w.内核.编译源码


def _慢编译(*参数, **关键字):
    time.sleep(0.25)
    return _原编译_慢(*参数, **关键字)


编.置文本('核说(1)\n')
w.内核.编译源码 = _慢编译
try:
    _起 = time.time()
    w.检查语法()
    _同步耗时 = time.time() - _起
    if ("coverage" in sys.modules) or os.environ.get("COVERAGE_PROCESS_START"):
        print("  --   覆盖率下跳过 F9 耗时门限（耗时 %.3fs）" % _同步耗时)
    else:
        检(_同步耗时 < 0.2, "F9 语法检查立即返回，不阻塞界面",
           "同步耗时 %.3fs" % _同步耗时)
    检(等语法检查(w, 5), "后台 F9 检查能收尾")
    检("检查通过" in w.状态左.text(), "后台 F9 检查结果回到状态栏",
       w.状态左.text())

    编.置文本("核说(1 +\n")
    w.检查语法()
    # 检查还在后台跑时把编辑区改成正确内容；旧结果不能把文档标成语法有误。
    编.置文本('核说(1)\n')
    检(等语法检查(w, 5), "改文档后后台 F9 检查也能收尾")
    检("文档已修改" in w.状态左.text(), "F9 检查期间改动文档会丢弃旧结果",
       w.状态左.text())
    检(编._错误行 is None, "被丢弃的旧检查结果不会残留错误行高亮")

    编.置文本("核说(1 +\n")
    w.检查语法()
    编.置文本('核说(1)\n')
    w.检查语法()
    检(等语法检查(w, 5), "连续按 F9 时最新一轮能收尾")
    检("检查通过" in w.状态左.text(),
       "新 F9 请求立即顶掉旧检查，旧结果不覆盖新结果",
       w.状态左.text())
finally:
    w.内核.编译源码 = _原编译_慢
    编.清除错误行()

# 端到端：真的跑一次带运行错误的文件
运行目录 = 临时目录(prefix="核增强跑_")
清理目录.append(运行目录)
错路径 = os.path.join(运行目录, "错.xht")
with open(错路径, "w", encoding="utf-8") as f:
    f.write("x\n")
跑编 = w.打开(错路径)
跑编.置文本("核定义 平方(甲)：\n    核返回 甲 + 没定义\n\n核说(平方(3))\n")
跑编.已改 = True
w.运行()
截止 = time.time() + 15
while time.time() < 截止:
    if w.进程 is not None and w.进程.poll() is not None:
        break
    QTest.qWait(50)
# 等到轮询定时器把收尾也跑完（_检查进程 会停止轮询并写「程序结束」）
截止 = time.time() + 5
while time.time() < 截止:
    if (w._轮询 is not None and not w._轮询.isActive()
            and w.进程 is not None and w.进程.poll() is not None):
        break
    QTest.qWait(50)
检(跑编._错误行 == 2 and 跑编.textCursor().blockNumber() + 1 == 2,
   "真实运行报错后自动定位到第 2 行", str(getattr(跑编, "_错误行", None)))

# 本轮运行的文件已经不在打开的标签里 → 不把行号标到当前无关文档
w._显示文档(编)
编.清除错误行()
w._本轮运行路径 = os.path.join(运行目录, "已经关掉的.xht")
检(w._定位报错(运行文) is False and 编._错误行 is None,
   "运行文件不在标签里时不把报错行标到当前无关文档")
w._本轮运行路径 = None

print("=== 六、大纲视图 ===")
大纲文 = (
    "核定义 甲(乙)：\n"
    "    核返回 乙\n"
    "\n"
    "核类 盒子：\n"
    "    核定义 取(自己)：\n"
    "        核返回 自己\n"
    "\n"
    "核异步 核定义 异步跑()：\n"
    "    核通过\n"
    "\n"
    '核说("""\n'
    "核定义 假()：\n"
    "    核通过\n"
    '""")\n'
    "# 核定义 注释假()：\n"
)
条 = 大纲.取大纲(大纲文)
名序 = [t[2] for t in 条]
检(名序 == ["甲", "盒子", "取", "异步跑"], "取大纲：按顺序提出函数/类，跳过串与注释",
   str(名序))
检(条[0][0] == 0 and 条[1][0] == 0 and 条[2][0] == 4 and 条[3][0] == 0,
   "取大纲：缩进列数正确", str([t[0] for t in 条]))
检(条[2][3] == 5 and 条[3][1] == "核定义", "取大纲：行号与种类正确", str(条))
幅文 = "核类 盒：\n      核定义 父()：\n\t核定义 子()：\n"
检(大纲.取大纲(幅文, 4)[2][0] == 4 and 大纲.取大纲(幅文, 8)[2][0] == 8,
   "取大纲：制表符列数按制表宽设置计算")
_英文大纲 = (
    "def 加(甲)：\n"
    "    return 甲\n"
    "async def 异步跑()：\n"
    "    pass\n"
    "class 盒：\n"
    "    def 核取(self)：\n"
    "        return self\n"
)
_英文条 = 大纲.取大纲(_英文大纲)
检([t[2] for t in _英文条] == ["加", "异步跑", "盒", "核取"],
   "取大纲：识别英文 def / async def / class 与方法", str(_英文条))
检([t[1] for t in _英文条] == ["核定义", "核定义", "核类", "核定义"],
   "取大纲：英文定义种类归一为核定义/核类", str(_英文条))

w._显示文档(编)
编.置文本(大纲文)
w._刷新大纲()
检(w.大纲.topLevelItemCount() == 3, "大纲树：3 个顶层条目（甲、盒子、异步跑）")
盒子项 = None
for i in range(w.大纲.topLevelItemCount()):
    if w.大纲.topLevelItem(i).text(0) == "类 盒子":
        盒子项 = w.大纲.topLevelItem(i)
检(盒子项 is not None and 盒子项.childCount() == 1
   and 盒子项.child(0).text(0) == "取()",
   "大纲树：类下面的方法成为子项")
检("4 项" in w.大纲提示.text(), "大纲标题栏显示条目数", w.大纲提示.text())
if 盒子项 is not None and 盒子项.childCount():
    w.大纲._点了(盒子项.child(0))
    检(编.textCursor().blockNumber() + 1 == 5, "单击大纲条目跳到对应行（第 5 行）")

游 = 编.textCursor()
游.movePosition(游.MoveOperation.End)
游.insertText("\n核定义 新加()：\n    核通过\n")
QTest.qWait(320)
检(any(w.大纲.topLevelItem(i).text(0) == "新加()"
       for i in range(w.大纲.topLevelItemCount())),
   "编辑后大纲自动刷新（去抖定时器）")

原制表 = w.制表宽
w.设制表宽(4)
编.置文本("核类 盒：\n      核定义 父()：\n    核通过\n\t核定义 子()：\n    核通过\n")
w._刷新大纲()
顶层 = w.大纲.topLevelItem(0)
同级 = [顶层.child(i).text(0) for i in range(顶层.childCount())]
检(同级 == ["父()", "子()"], "制表宽 4 时缩进 6 列与一个 Tab(4) 同级", str(同级))
w.设制表宽(8)
顶层 = w.大纲.topLevelItem(0)
父项 = None
for i in range(顶层.childCount()):
    if 顶层.child(i).text(0) == "父()":
        父项 = 顶层.child(i)
        break
检(顶层.childCount() == 1 and 父项 is not None and 父项.childCount() == 1
   and 父项.child(0).text(0) == "子()",
   "设制表宽后大纲立即按新制表宽重排（不用等下次编辑）")
w.设制表宽(4)
w.制表宽 = 8
w.应用设置(保存=False)
顶层 = w.大纲.topLevelItem(0)
检(顶层.childCount() == 1 and 顶层.child(0).text(0) == "父()"
   and 顶层.child(0).childCount() == 1,
   "应用设置后大纲也同步按新制表宽重排")
w.设制表宽(原制表)

# 编辑会重建大纲树，但用户手动折叠的分支不能被 expandAll 重新撑开
_旧文 = 编.取文本()
编.置文本("核类 盒：\n    核定义 父()：\n        核定义 子()：\n            核通过\n")
w._刷新大纲()
_盒 = w.大纲.topLevelItem(0)
_父 = _盒.child(0) if _盒.childCount() else None
检(_盒.isExpanded() and _父 is not None and _父.isExpanded(),
   "大纲初次生成时全部展开")
if _父 is not None:
    _父.setExpanded(False)
    w._刷新大纲()
    _盒 = w.大纲.topLevelItem(0)
    _父 = _盒.child(0) if _盒.childCount() else None
    检(_盒.isExpanded() and _父 is not None and not _父.isExpanded(),
       "重建大纲保留子分支的折叠状态")
    _盒.setExpanded(False)
    w._刷新大纲()
    检(not w.大纲.topLevelItem(0).isExpanded(), "重建大纲保留顶层折叠状态")
编.置文本(_旧文)
w._刷新大纲()

print("=== 七、标签拖动重排 ===")
检(w.标签栏.isMovable(), "标签栏开启可拖动重排")
排序 = w.标签栏.count()
原当前 = w.当前
原位 = w.文档集.index(原当前)
目标位 = 0 if 原位 != 0 else 排序 - 1
w.标签栏.moveTab(原位, 目标位)
检(w.当前 is 原当前, "拖动当前标签后当前文档对象不变")
检(w.文档集.index(w.当前) == w.标签栏.currentIndex()
   and w.文档集[目标位] is 原当前,
   "文档集顺序与标签栏顺序同步")
标签对 = all(
    w.标签栏.tabText(i).lstrip("● ").strip() == w._文件名(d).lstrip("● ").strip()
    for i, d in enumerate(w.文档集)
)
检(标签对, "每个标签的文字与文档集对应项一致")

print("=== 八、会话恢复与配置清洗 ===")
原配置env = os.environ.get("核工坊_配置目录")
会话配置 = 临时目录(prefix="核增强会话_")
清理目录.append(会话配置)
会话项目 = 临时目录(prefix="核增强会话项_")
清理目录.append(会话项目)
甲 = os.path.join(会话项目, "甲.xht")
乙 = os.path.join(会话项目, "乙.xht")
旧 = os.path.join(会话项目, "旧最近.xht")
with open(甲, "w", encoding="utf-8") as f:
    f.write("甲 = 1\n")
with open(乙, "w", encoding="utf-8") as f:
    f.write("乙 = 2\n")
with open(旧, "w", encoding="utf-8") as f:
    f.write("旧 = 3\n")
try:
    os.environ["核工坊_配置目录"] = 会话配置
    with open(os.path.join(会话配置, "工坊配置.json"), "w", encoding="utf-8") as f:
        json.dump({
            "项目目录": 会话项目,
            "最近": [os.path.abspath(旧)],
            "上次标签": [甲, 乙, os.path.join(会话项目, "不存在.xht")],
            "上次当前标签": 乙,
        }, f, ensure_ascii=False)
    w会 = 核工坊Qt.主窗()
    检(w会.最近 == [os.path.abspath(旧)],
       "启动恢复标签不污染「最近打开」列表",
       str([os.path.basename(x) for x in w会.最近]))
    检(w会.标签栏.count() == 2,
       "启动恢复上次打开的文件标签（跳过不存在的）",
       str([w会.标签栏.tabText(i) for i in range(w会.标签栏.count())]))
    检(w会.当前 is not None and w会.当前.文件路径
       and os.path.basename(w会.当前.文件路径) == "乙.xht",
       "恢复后停在「上次当前标签」那个文件")
    w会.存配置()
    with open(os.path.join(会话配置, "工坊配置.json"), encoding="utf-8") as f:
        存后 = json.load(f)
    检(存后.get("上次标签") == [os.path.abspath(甲), os.path.abspath(乙)]
       and os.path.basename(存后.get("上次当前标签", "")) == "乙.xht",
       "存配置写回上次标签列表与当前标签", str(存后.get("上次标签")))
    多文件 = []
    for _i in range(19):
        多路径 = os.path.join(会话项目, "批%02d.xht" % _i)
        with open(多路径, "w", encoding="utf-8") as f:
            f.write("甲 = %d\n" % _i)
        多文件.append(多路径)
    for 多路径 in 多文件:
        w会.打开(多路径)
    w会.存配置()
    with open(os.path.join(会话配置, "工坊配置.json"), encoding="utf-8") as f:
        存多 = json.load(f)
    存当前 = 存多.get("上次当前标签", "")
    检(len(存多.get("上次标签", [])) == 20
       and 存当前 == os.path.abspath(多文件[-1])
       and 存当前 in 存多.get("上次标签", []),
       "超过 20 个标签时仍保证当前标签在保存列表里",
       str(存多.get("上次标签", []))[-80:])
    w会.close()

    # 全新配置：没有「上次标签」，照旧给一页未命名
    新配置 = 临时目录(prefix="核增强新_")
    清理目录.append(新配置)
    os.environ["核工坊_配置目录"] = 新配置
    w新 = 核工坊Qt.主窗()
    检(w新.标签栏.count() == 1 and w新.标签栏.tabText(0).startswith("未命名"),
       "没有会话记录时仍打开一页未命名")
    for _i in range(7):
        w新.新建()
    w新.标签栏.setFixedWidth(650)
    w新._调标签截断()
    检(w新.标签栏.count() == 8 and w新.标签栏.elideMode() == Qt.ElideMiddle,
       "8 个标签在 650px 宽度下用中间截断")
    for _i in range(4):
        背景 = w新.文档集[0] if w新.文档集[0] is not w新.当前 else w新.文档集[-1]
        w新.关闭文档(背景)
    QApplication.processEvents()
    检(w新.标签栏.count() == 4 and w新.标签栏.elideMode() == Qt.ElideRight,
       "关闭后台标签后重新计算标签截断方式")
    w新.show()
    QApplication.processEvents()
    找窗 = w新.在项目中查找()
    w新.查找()
    查窗 = w新._查找窗
    w新.版本历史()
    历史窗 = w新._版本历史
    w新.关于()
    关窗 = w新._关于
    浮窗们 = [找窗, 查窗, 历史窗, 关窗]
    检(all(窗 is not None and 窗.isVisible() for 窗 in 浮窗们),
       "主窗的四个非模态浮窗都能同时打开")
    w新.close()
    QApplication.processEvents()
    剩 = 0
    for 窗 in 浮窗们:
        try:
            if 窗.isVisible():
                剩 += 1
        except RuntimeError:
            pass
    检(剩 == 0, "关闭主窗时一并关闭非模态辅助窗口，不留孤儿窗")
finally:
    if 原配置env is None:
        os.environ.pop("核工坊_配置目录", None)
    else:
        os.environ["核工坊_配置目录"] = 原配置env

净, 问 = 配置模块._清洗配置({
    "上次标签": "不是列表",
    "上次当前标签": 123,
    "自动补全": True,
})
检("上次标签" not in 净 and "上次当前标签" not in 净
   and any(k == "上次标签" for k, _ in 问),
   "配置清洗：上次标签类型不对时丢弃并记问题")
检(净.get("自动补全") is True, "配置清洗：自动补全布尔字段保留")
净2, 问2 = 配置模块._清洗配置({"上次标签": ["a.xht", 3, "b.xht"]})
检(净2.get("上次标签") == ["a.xht", "b.xht"], "配置清洗：上次标签过滤非字符串项")
净3, 问3 = 配置模块._清洗配置({"字号": 999, "制表宽": 4})
检("字号" not in 净3 and any(k == "字号" for k, _ in 问3) and 净3.get("制表宽") == 4,
   "配置清洗：字号超出 8–40 时丢弃并记问题，好字段保留")
净4, 问4 = 配置模块._清洗配置({"字号": "20"})
检(净4.get("字号") == 20 and not 问4, "配置清洗：字号数字字符串仍转成整数")

print()
print("--- 启动器透传相对路径参数 ---")
import subprocess  # noqa: E402
import _启动器_核  # noqa: E402
import _启动器_核工坊 as _启坊  # noqa: E402

_rel基准 = 临时目录(prefix="核启动器_")
清理目录.append(_rel基准)
_rel文件 = os.path.join(_rel基准, "相对.xht")
with open(_rel文件, "w", encoding="utf-8") as _f:
    _f.write('核说("相对启动")\n')
_p = subprocess.run(
    [sys.executable, os.path.join(根, "_启动器_核.py"), "相对.xht"],
    cwd=_rel基准, capture_output=True, timeout=60,
    env=dict(os.environ, PYTHONIOENCODING="utf-8"),
)
_rel输出 = ((_p.stdout or b"") + (_p.stderr or b"")).decode("utf-8", "replace")
检(_p.returncode == 0 and "相对启动" in _rel输出,
   "核启动器保留调用者工作目录，相对 .xht 路径能打开",
   (_rel输出 or "")[:160])
_预绝对 = os.path.abspath("绝对.xht")
_转后 = _启坊._转绝对参数(["子/相对.xht", _预绝对, "--选项"], 基准=_rel基准)
检(_转后 == [os.path.join(_rel基准, "子", "相对.xht"), _预绝对, "--选项"],
   "核工坊启动器把相对路径参数按原目录转绝对，绝对路径与开关原样保留",
   str(_转后))
检(_启动器_核._解释器命令("python") == ["python"]
   and _启动器_核._解释器命令("python3") == ["python3"]
   and _启动器_核._解释器命令("py") == ["py", "-3"],
   "核启动器只给 py 启动器加 -3，python/python3 不再塞 -3")
检(_启动器_核._解释器合格(sys.executable),
   "核启动器探测到当前 Python 3.12+ 合格")
检(_启坊._解释器合格(sys.executable),
   "核工坊启动器探测要求 Python 3.12+ 且能 import PySide6")

print()
try:
    w.close()
except Exception:  # noqa: BLE001
    pass
for d in 清理目录:
    shutil.rmtree(d, ignore_errors=True)
sys.exit(验.结束())
