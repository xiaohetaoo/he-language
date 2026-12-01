# -*- coding: utf-8 -*-
"""检查 PyPI 映射表：撞名、死链、说明缺失。

用法：python 测试/查PyPI映射.py
"""
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

import 核  # noqa: E402
import pypi映射  # noqa: E402

问题 = []


def 检(条件, 说明文字):
    if 条件:
        print("  ok   %s" % 说明文字)
    else:
        问题.append(说明文字)
        print("  !!   %s" % 说明文字)


print("--- 与现有名字表不撞 ---")
撞名 = [k for k in pypi映射.pypi映射
        if k in 核.模块表 or k in 核.库成员表]
检(not 撞名, "没有和 模块表/库成员表 撞名（撞了会把用户变量顶掉）：%s" % (撞名 or "无"))

print("--- 说明齐全 ---")
缺 = sorted({英 for 英 in pypi映射.pypi映射.values()
             if 英 not in pypi映射.pypi说明})
检(not 缺, "每个包都有中文说明：%s" % (缺 or "无"))

print("--- 没有多个中文名指同一个包（除非有理由）---")
重 = {}
for 中, 英 in pypi映射.pypi映射.items():
    重.setdefault(英, []).append(中)
重复 = {k: v for k, v in 重.items() if len(v) > 1}
# 有意保留的别名不算问题 —— 用户的旧程序里可能写着这些名字，
# 删掉就等于把别人的程序弄坏。
别名白名单 = {
    "numpy": {"核矩阵库"},
    "pandas": {"核表格库"},
    "requests": {"核爬虫库"},
    "pillow": {"核图像处理库"},
}
真问题 = {k: v for k, v in 重复.items() if not (k in 别名白名单)}
检(not 真问题, "没有多余的别名：%s" % (真问题 or "无"))

print("--- 中文名本身合法（是合法标识符）---")
坏名 = [k for k in pypi映射.pypi映射 if not k.isidentifier()]
检(not 坏名, "中文名都是合法标识符：%s" % (坏名 or "无"))

print("--- 目标包在本机装没装（没装只提醒，不算错）---")
import importlib.util  # noqa: E402

未装 = []
for 中, 英 in sorted(pypi映射.pypi映射.items()):
    顶层 = 英.split(".")[0]
    if 顶层 in ("json", "datetime", "threading", "zipfile", "hashlib",
                "random", "logging", "argparse", "re", "tkinter",
                "urllib", "os", "sys", "math", "time"):
        continue                      # 标准库，不用装
    if importlib.util.find_spec(顶层) is None:
        未装.append((中, 英))
if 未装:
    print("  --   本机没装（不影响，仅提示）：%s"
          % "、".join("%s→%s" % x for x in 未装))
else:
    print("  ok   本机该装的都装了")

print("--- 映射能真的用（转译成正确的 import）---")
for 中, 英 in sorted(pypi映射.pypi映射.items()):
    译 = 核.转译("核导入 %s" % 中, "<测>")
    if ("import %s" % 英) not in 译:
        问题.append("映射没接进翻译器：%s → %r" % (中, 译))
        print("  !!   %s → %r（应该是 import %s）" % (中, 译, 英))
    else:
        print("  ok   %s → %s" % (中, 英))

print()
if 问题:
    print("PyPI 映射：%d 处问题" % len(问题))
    sys.exit(1)
print("PyPI 映射全部正常")
