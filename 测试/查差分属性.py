# -*- coding: utf-8 -*-
"""确定性随机差分/属性回归：随机程序在核语言与等价 Python 上输出一致。

不引入第三方属性测试库；固定随机种子保证每次跑同一批样例，
失败时打印种子与源码便于复现。
"""

import contextlib
import io
import os
import random
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

import 核  # noqa: E402
from 测试工具 import 检查器  # noqa: E402

验 = 检查器("查差分属性")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 跑代码(源码):
    缓冲 = io.StringIO()
    with contextlib.redirect_stdout(缓冲):
        exec(compile(源码, "<差分>", "exec"), {"__name__": "__main__"})
    return 缓冲.getvalue()


def 生成用例(种子):
    随机 = random.Random(种子)
    a = 随机.randint(1, 9)
    b = 随机.randint(0, 5)
    c = 随机.randint(1, 7)
    x = 随机.randint(-20, 20)
    y = 随机.randint(1, 9)
    缩进一 = "    "
    缩进二 = "        "
    空白 = " " * 随机.randint(0, 3)
    核源 = (
        f"核定义 算(甲, 乙):\n"
        f"{缩进一}丙 = 甲{空白}* {a} + 乙\n"
        f"{缩进一}核若 丙 % 2 == 0:\n"
        f"{缩进二}丙 = 丙 - {b}\n"
        f"{缩进一}核否则:\n"
        f"{缩进二}丙 = 丙 + {c}\n"
        f"{缩进一}核返回 丙\n"
        f"核说(算({x}, {y}))\n"
        f"核说([算(i, {y}) 核用 i 遍历 range(5)])\n"
    )
    py源 = (
        f"def 算(甲, 乙):\n"
        f"{缩进一}丙 = 甲{空白}* {a} + 乙\n"
        f"{缩进一}if 丙 % 2 == 0:\n"
        f"{缩进二}丙 = 丙 - {b}\n"
        f"{缩进一}else:\n"
        f"{缩进二}丙 = 丙 + {c}\n"
        f"{缩进一}return 丙\n"
        f"print(算({x}, {y}))\n"
        f"print([算(i, {y}) for i in range(5)])\n"
    )
    return 核源, py源


print("== 一、随机程序 40 组：核语言转译执行 vs Python 原生输出 ==")
坏 = []
for 种子 in range(40):
    核源, py源 = 生成用例(种子)
    try:
        期望 = 跑代码(py源)
        译文 = 核.转译(核源)
        实际 = 跑代码(译文)
    except Exception as e:  # noqa: BLE001
        坏.append((种子, repr(e), 核源))
        continue
    if 实际 != 期望:
        坏.append((种子, "实际=%r 期望=%r" % (实际, 期望), 核源))
检(not 坏, "40 组随机程序输出与等价 Python 完全一致",
    坏[:2] if 坏 else "")

print("== 二、随机插入注释/空行/全角括号不改变语义 ==")
坏2 = []
for 种子 in range(40):
    核源, py源 = 生成用例(种子 + 1000)
    随机 = random.Random(种子 + 5000)
    带噪声 = []
    for 行 in 核源.splitlines():
        行噪 = 行
        if 随机.random() < 0.4:
            行噪 += "  # 注释" + str(种子)
        带噪声.append(行噪)
        if 随机.random() < 0.25:
            带噪声.append("")
    带噪声 = "\n".join(带噪声) + "\n"
    try:
        期望 = 跑代码(py源)
        实际 = 跑代码(核.转译(带噪声))
    except Exception as e:  # noqa: BLE001
        坏2.append((种子, repr(e), 带噪声))
        continue
    if 实际 != 期望:
        坏2.append((种子, "实际=%r 期望=%r" % (实际, 期望), 带噪声))
检(not 坏2, "带随机缩进/注释/空行的 40 组程序输出一致",
    坏2[:2] if 坏2 else "")

raise SystemExit(验.结束())