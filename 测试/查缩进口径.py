# -*- coding: utf-8 -*-
"""缩进三处口径一致的回归。

三处必须说同一件事：
① 屏幕显示几列（Qt 的 setTabStopDistance = 制表宽 × 空格宽）
② 折叠判定用几列（编辑器.缩进数 / 缩进是否不大于）
③ Python 解析器认为几列（转译后的行首空格数）

0.3.2 之前的两个洞：
- **Tab**：编辑器折叠判定按 1 列算，Python 按 8 列 → 整块折不起来
- **全角空格**：NFKC 折成 1 个 ASCII 空格，屏幕占 2 列 → 同样对不上

现在：全角折成 2 个半角、行首 Tab 折成 4 个空格，
折叠判定按制表宽算制表符 —— 三处以默认制表宽 4 对齐。

用法：python 测试/查缩进口径.py
"""
import importlib.util
import os
import random
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import 核  # noqa: E402

from 测试工具 import 检查器  # noqa: E402

验 = 检查器("查缩进口径")

问题 = []


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 载入编辑器():
    路径 = os.path.join(根目录, "编辑器.py")
    规 = importlib.util.spec_from_file_location("编辑器模", 路径)
    模 = importlib.util.module_from_spec(规)
    sys.modules["编辑器模"] = 模
    规.loader.exec_module(模)
    return 模.编辑器


E = 载入编辑器()


def py列(行文):
    """Python 眼里的缩进列数（转译后行首的空格数）。"""
    译行 = 核.规范化源码(行文 + "\n").rstrip("\n")
    return len(译行) - len(译行.lstrip(" "))


print("--- 屏幕 / 折叠 / Python 三处一致 ---")
for 说明, 行文 in (("4 个半角空格", "    甲"),
                   ("1 个 Tab", "\t甲"),
                   ("2 个 Tab", "\t\t甲"),
                   ("1 个全角空格", "　甲"),
                   ("2 个全角空格", "　　甲"),
                   ("Tab + 2 半角", "\t  甲"),
                   ("全角 + 半角", "　 甲"),
                   ("半角 + Tab", " \t甲"),
                   ("3 半角 + Tab", "   \t甲"),
                   ("全角 + Tab", "　\t甲")):
    屏 = E.缩进数(行文, 4)
    py = py列(行文)
    检(屏 == py, "%s：折叠 %d 列 = Python %d 列" % (说明, 屏, py),
       "对不上")

# 随机混排「空格 / Tab / 全角空格」：制表符必须按制表位对齐，不能一律 +4
随机混排不一致 = []
_随机2 = random.Random(20261217)
for _ in range(500):
    长 = _随机2.randint(1, 12)
    前 = "".join(_随机2.choice(" \t　") for _ in range(长))
    行文 = 前 + "甲"
    if E.缩进数(行文, 4) != py列(行文):
        随机混排不一致.append((行文, E.缩进数(行文, 4), py列(行文)))
        if len(随机混排不一致) >= 3:
            break
检(not 随机混排不一致, "随机混排缩进：屏幕/折叠宽度 = 转译后 Python 列数",
   repr(随机混排不一致))

print("--- 制表宽跟着设置走 ---")
检(E.缩进数("\t甲", 8) == 8, "制表宽 8 时 1 个 Tab = 8 列")
检(E.缩进数("\t\t甲", 8) == 16, "制表宽 8 时 2 个 Tab = 16 列")
检(E.缩进数("\t甲", 2) == 2, "制表宽 2 时 1 个 Tab = 2 列")

print("--- 三路判定互等（缩进数 / 逐字符 / 快路径）---")
随机 = random.Random(20261202)
不一致 = 0
样例 = ["    甲", "\t甲", "\t\t甲", "　甲", "　　甲", "\t  甲"]
for _ in range(1500):
    长 = 随机.randint(0, 14)
    前 = "".join(随机.choice(" \t　") for _ in range(长))
    样例.append(前 + "甲")
for 行文 in 样例:
    for 宽 in (2, 4, 8):
        for 界 in (0, 1, 2, 4, 6, 8, 12, 20):
            a = E.缩进数(行文, 宽) <= 界
            b = E.缩进是否不大于(行文, 界, 宽)
            c = E.缩进是否不大于_快(行文, 界, 宽)
            if not (a == b == c):
                不一致 += 1
检(不一致 == 0, "1500+ 样例 × 3 个制表宽 × 8 个界：判定互等",
   "有 %d 处不一致" % 不一致)

print("--- 转译产物能跑 ---")
for 说明, 源 in (("Tab 缩进", "核若 1:\n\t核说(\"好\")\n"),
                 ("全角缩进", "核若 1:\n　　核说(\"好\")\n"),
                 ("Tab 两层", "核若 1:\n\t核若 2:\n\t\t核说(\"好\")\n"),
                 ("全角两层", "核若 1:\n　　核若 2:\n　　　　核说(\"好\")\n")):
    try:
        exec(compile(核.转译(源, "<测>"), "<测>", "exec"), {})
        检(True, "%s 能跑" % 说明)
    except Exception as e:  # noqa: BLE001
        检(False, "%s 能跑" % 说明, "%s: %s" % (type(e).__name__, e))

print("--- 字符串/注释里的空白原样保留 ---")
检('　' in 核.转译('核说("　")\n', "<测>"), "字符串里的全角不动")
检('\t' in 核.转译('核说("\t")\n', "<测>"), "字符串里的 Tab 不动")
_译 = 核.转译("核核 　注释\n", "<测>")
# 规范化阶段注释内容原样保留；转成 # 之后行首空白被规整了 —— 无语义影响
检("核核 　注释" in 核.规范化源码("核核 　注释\n"),
   "规范化阶段：核核 注释里的全角原样保留", "实际 %r" % 核.规范化源码("核核 　注释\n"))
检(_译.startswith("#"), "核核 注释转成 # 注释", "实际 %r" % _译)
_译 = 核.转译("核说(\t1)\n", "<测>")
检("\t" in _译, "语句中间的 Tab 不折", "实际 %r" % _译)

print()
sys.exit(验.结束())
