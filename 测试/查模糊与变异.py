# -*- coding: utf-8 -*-
"""确定性随机差分扩容 + 变异输入健壮性 + 格式化幂等属性。

不引入第三方属性测试库；固定种子，失败时打印种子与源码便于复现。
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
import 格式化  # noqa: E402
import 静态检查  # noqa: E402
from 测试工具 import 检查器  # noqa: E402

验 = 检查器("查模糊与变异")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 跑代码(源码):
    缓冲 = io.StringIO()
    with contextlib.redirect_stdout(缓冲):
        exec(compile(源码, "<模糊>", "exec"), {"__name__": "__main__"})
    return 缓冲.getvalue()


def 生成程序(种子):
    随机 = random.Random(种子)
    a = 随机.randint(1, 9)
    b = 随机.randint(1, 7)
    d = 随机.randint(1, 5)
    x = 随机.randint(-15, 15)
    y = 随机.randint(-9, 9)
    n = 随机.randint(2, 8)
    标记 = 随机.choice(["甲", "乙", "丙", "丁"])
    核源 = (
        "核定义 算(甲, 乙):\n"
        "    总 = 0\n"
        f"    核用 i 遍历 range({n}):\n"
        "        核若 i % 2 == 0 核和 甲 > 乙:\n"
        f"            总 = 总 + i * 甲 + {a} - {b}\n"
        "        又核若 i == 0:\n"
        f"            总 = 总 - 乙 * {d}\n"
        "        核否则:\n"
        f"            总 = 总 + i + {a}\n"
        f"    表 = {{\"和\": 总, \"差\": 总 - 乙, \"数\": [{x}, {y}, {a}]}}\n"
        "    核返回 表\n"
        f"结果 = 算({x}, {y})\n"
        f"核说(\"{标记}\", 结果[\"和\"], 结果[\"差\"], 结果[\"数\"][1])\n"
        "核说([项 * 2 for 项 in 结果[\"数\"]])\n"
    )
    py源 = (
        "def 算(甲, 乙):\n"
        "    总 = 0\n"
        f"    for i in range({n}):\n"
        "        if i % 2 == 0 and 甲 > 乙:\n"
        f"            总 = 总 + i * 甲 + {a} - {b}\n"
        "        elif i == 0:\n"
        f"            总 = 总 - 乙 * {d}\n"
        "        else:\n"
        f"            总 = 总 + i + {a}\n"
        f"    表 = {{\"和\": 总, \"差\": 总 - 乙, \"数\": [{x}, {y}, {a}]}}\n"
        "    return 表\n"
        f"结果 = 算({x}, {y})\n"
        f"print(\"{标记}\", 结果[\"和\"], 结果[\"差\"], 结果[\"数\"][1])\n"
        "print([项 * 2 for 项 in 结果[\"数\"]])\n"
    )
    return 核源, py源


print("== 一、随机程序 80 组：核语言 vs Python ==")
坏 = []
for 种子 in range(80):
    核源, py源 = 生成程序(种子 + 20000)
    try:
        期望 = 跑代码(py源)
        实际 = 跑代码(核.转译(核源))
    except Exception as e:  # noqa: BLE001
        坏.append((种子, repr(e), 核源))
        continue
    if 实际 != 期望:
        坏.append((种子, "实际=%r 期望=%r" % (实际, 期望), 核源))
检(not 坏, "80 组随机程序（循环/elif/字典/列表推导）输出一致", 坏[:2] if 坏 else "")

print("== 二、格式化属性：幂等 + 不改变译文语义 ==")
坏格式 = []
坏语义 = []
for 种子 in range(40):
    核源, py源 = 生成程序(种子 + 40000)
    随机 = random.Random(种子 + 60000)
    带噪声 = "\n".join(
        (行 + ("  # 噪声" if 随机.random() < 0.35 else ""))
        for 行 in 核源.splitlines()
    ) + "\n"
    try:
        一次 = 格式化.格式化(带噪声).新文
        二次 = 格式化.格式化(一次).新文
    except Exception as e:  # noqa: BLE001
        坏格式.append((种子, repr(e), 带噪声))
        continue
    if 一次 != 二次:
        坏格式.append((种子, "两次格式化结果不同", 带噪声))
    try:
        期望 = 跑代码(py源)
        实际 = 跑代码(核.转译(一次))
    except Exception as e:  # noqa: BLE001
        坏语义.append((种子, repr(e), 一次))
        continue
    if 实际 != 期望:
        坏语义.append((种子, "实际=%r 期望=%r" % (实际, 期望), 一次))
检(not 坏格式, "40 组程序格式化两次结果幂等", 坏格式[:2] if 坏格式 else "")
检(not 坏语义, "格式化后转译执行语义不变", 坏语义[:2] if 坏语义 else "")

print("== 三、随机变异输入：转译/格式化/静态检查不抛非预期异常 ==")
基础样本 = [生成程序(i + 80000)[0] for i in range(8)]
随机变异 = random.Random(123456)
允许异常 = (核.语法错误, SyntaxError)
意外崩溃 = []
变异总量 = 0
for 轮 in range(160):
    原文 = 基础样本[轮 % len(基础样本)]
    字符们 = list(原文)
    操作 = 随机变异.choice(("删", "插", "换", "截断", "重复行", "缩进"))
    if not 字符们:
        continue
    if 操作 == "删":
        位置 = 随机变异.randrange(len(字符们))
        del 字符们[位置]
    elif 操作 == "插":
        位置 = 随机变异.randrange(len(字符们) + 1)
        字符们.insert(位置, 随机变异.choice("核说()[]{}:：\"'#%+-/* abc123\n\t"))
        字符们.insert(位置, 随机变异.choice("核说不若否则返回，。()："))
    elif 操作 == "换":
        位置 = 随机变异.randrange(len(字符们))
        字符们[位置] = 随机变异.choice("核若否则返回()[]{}:：\"#%+- abc\t")
    elif 操作 == "截断":
        字符们 = 字符们[:随机变异.randrange(len(字符们))]
    elif 操作 == "重复行":
        行们 = 原文.splitlines()
        位置 = 随机变异.randrange(len(行们))
        行们.insert(位置, 行们[位置])
        字符们 = list("\n".join(行们) + "\n")
    else:
        行们 = 原文.splitlines()
        位置 = 随机变异.randrange(len(行们))
        行们[位置] = "    " + 行们[位置]
        字符们 = list("\n".join(行们) + "\n")
    变异 = "".join(字符们)
    变异总量 += 1
    try:
        核.转译(变异)
    except 允许异常:
        pass
    except Exception as e:  # noqa: BLE001
        意外崩溃.append(("转译", 轮, 操作, repr(e), 变异[:300]))
    try:
        格式化.格式化(变异)
    except Exception as e:  # noqa: BLE001
        意外崩溃.append(("格式化", 轮, 操作, repr(e), 变异[:300]))
    try:
        问题们 = 静态检查.检查(变异, "<变异>")
        if not isinstance(问题们, list):
            意外崩溃.append(("静态检查返回", 轮, 操作, type(问题们).__name__, 变异[:300]))
    except Exception as e:  # noqa: BLE001
        意外崩溃.append(("静态检查", 轮, 操作, repr(e), 变异[:300]))
检(变异总量 == 160, "生成了 160 个变异输入")
检(not 意外崩溃, "变异输入下转译/格式化/静态检查只抛预期语法错误",
    意外崩溃[:3] if 意外崩溃 else "")

print("== 四、随机拼接/重复核关键词缩写不崩 ==")
坏词池 = []
for 轮 in range(60):
    token们 = [随机变异.choice(
        ["核若", "核否则", "核定义", "核类", "核返回", "核说", "核用", "遍历",
         "核试", "核异常", "核最终", "甲", "乙", "(", ")", ":", "[", "]", "{", "}",
         "\"串\"", "# 注释", "\n", "    ", "核和", "核或", "核否", "核是", "核在"])
        for _ in range(随机变异.randint(5, 40))]
    源码 = " ".join(token们)
    try:
        核.转译(源码)
    except 允许异常:
        pass
    except Exception as e:  # noqa: BLE001
        坏词池.append((轮, repr(e), 源码[:300]))
检(not 坏词池, "60 组随机核关键词拼接无未预期异常", 坏词池[:2] if 坏词池 else "")

raise SystemExit(验.结束())