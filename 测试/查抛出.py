# -*- coding: utf-8 -*-
"""并列抛出 / 异常括号 的回归。

`核抛出 A, B` 以前会被补成 `核抛出 (A, B)` 再译成 `raise (A, B)`：
语法过、语义错 —— 运行时给的是英文
`TypeError: exceptions must derive from BaseException`，
而 `except Exception` 又能抓到它，所以程序不崩、错得悄无声息。

现在在转译阶段就拒绝，给中文说明。

`核异常 A, B：` 不一样 —— except 本来就允许多个类型，补括号是对的，
这条测试要保证它没被误伤。

用法：python 测试/查抛出.py
"""
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

import 核  # noqa: E402

问题 = []


def 检(条件, 说明, 详情=""):
    if 条件:
        print("  ok   %s" % 说明)
    else:
        问题.append(说明)
        print("  !!   %s%s" % (说明, ("  " + 详情) if 详情 else ""))


def 译(源):
    return 核.转译(源, "<抛出测试>")


def 该拒绝(说明, 源):
    """断言这段源码在转译阶段被拒绝，而且是中文说明。"""
    try:
        译(源)
    except 核.语法错误 as e:
        文 = str(e)
        检("核抛出" in 文 or "一次只能抛一个" in 文,
          说明 + "（给了中文说明）", "实际 %r" % 文[:60])
        检("exceptions must derive" not in 文.split("\n")[0],
          说明 + "（说明没说成英文堆栈）", "实际 %r" % 文[:60])
        return
    except Exception as e:  # noqa: BLE001
        检(False, 说明, "抛了 %s 而不是 语法错误：%s" % (type(e).__name__, e))
        return
    检(False, 说明, "居然通过了")


print("--- 并列抛出：拒绝 ---")
该拒绝("英文逗号并列", "核抛出 值错误, 类型错误\n")
该拒绝("中文逗号并列", "核抛出 值错误，类型错误\n")
该拒绝("三个并列", "核抛出 值错误, 类型错误, 键错误\n")
该拒绝("显式括号并列", "核抛出 (值错误, 类型错误)\n")
该拒绝("显式中文括号并列", "核抛出（值错误，类型错误）\n")
该拒绝("带消息的并列", "核抛出 值错误(\"甲\"), 类型错误(\"乙\")\n")
该拒绝("缩进里的并列", "核定义 f():\n    核抛出 值错误, 类型错误\n")
该拒绝("英文 raise 逗号并列", "raise 值错误, 类型错误\n")
该拒绝("英文 raise 括号并列", "raise (值错误, 类型错误)\n")

print("--- 单个抛出：必须照常通过 ---")
检("raise ValueError" in 译("核抛出 值错误\n"), "单个异常")
检("raise ValueError" in 译("核抛出 值错误(\"坏了\")\n"), "带消息")
检("raise ValueError(1, 2)" in 译("核抛出 值错误(1, 2)\n"),
   "括号里是调用传参，不是并列")
检("raise ValueError(key=1)" in 译("核抛出 值错误(key=1)\n"),
   "关键字传参")
# 括号里套括号
_译 = 译("核抛出 值错误(类型错误(1, 2))\n")
检("raise ValueError(TypeError(1, 2))" in _译,
   "嵌套调用里的逗号不算并列", "实际 %r" % _译)
检("raise ValueError(1, 2)" in 译("raise 值错误(1, 2)\n"),
   "英文 raise 的调用传参不算并列")

print("--- 核异常 A, B：必须照旧补括号 ---")
_译 = 译("核试:\n    核说(1)\n核异常 值错误, 类型错误:\n    核说(2)\n")
检("except (ValueError, TypeError):" in _译,
   "核异常 A, B 补成元组", "实际 %r" % _译)
_译 = 译("核试:\n    核说(1)\n核异常 值错误:\n    核说(2)\n")
检("except ValueError:" in _译, "核异常 A 不补括号", "实际 %r" % _译)
_译 = 译("核试:\n    核说(1)\n核异常 (值错误, 类型错误):\n    核说(2)\n")
检("except (ValueError, TypeError):" in _译,
   "已写括号的不重复补", "实际 %r" % _译)
# 核作为
_译 = 译("核试:\n    核说(1)\n核异常 值错误, 类型错误 核作为 错:\n    核说(2)\n")
检("except (ValueError, TypeError)" in _译 and "as" in _译,
   "核异常 A, B 核作为 错 的括号不把 核作为 包进去", "实际 %r" % _译)
_译 = 译("核试:\n    核说(1)\n核异常 零除错误 as 值错误:\n    核说(值错误)\n")
检("except ZeroDivisionError as 值错误:" in _译,
   "核异常 … as 别名：英文 as 后的别名不译成异常类型", "实际 %r" % _译)
_译 = 译("核试:\n    核说(1)\n核异常 (零除错误, 值错误) as 值错误:\n    核说(值错误)\n")
检("except (ZeroDivisionError, ValueError) as 值错误:" in _译,
   "核异常元组 … as 别名：英文 as 后的别名不译成异常类型", "实际 %r" % _译)
_译 = 译("核试:\n    核说(1)\n核异常 值错误, 类型错误 as 错:\n    核说(错)\n")
检("except (ValueError, TypeError) as 错:" in _译,
   "核异常 A, B as 错：补括号不把英文 as 包进去", "实际 %r" % _译)
_译 = 译("try:\n    1 / 0\nexcept 零除错误 as 值错误:\n    print(值错误)\n")
检("except ZeroDivisionError as 值错误:" in _译,
   "英文 except 后的中文异常名照译、as 别名保留中文", "实际 %r" % _译)
_译 = 译("try:\n    1 / 0\nexcept 零除错误, 类型错误:\n    pass\n")
检("except (ZeroDivisionError, TypeError):" in _译,
   "英文 except 的无括号并列同样自动补括号", "实际 %r" % _译)
_译 = 译("raise 值错误('坏了')\n")
检("raise ValueError('坏了')" in _译,
   "英文 raise 后的中文异常名照译", "实际 %r" % _译)
_译 = 译("核试:\n    核说(1)\n核异常 (\n    零除错误,\n    值错误,\n) 核作为 错误:\n    核说(错误)\n")
检("except (\n    ZeroDivisionError,\n    ValueError,\n) as 错误:" in _译,
   "跨行异常元组里的中文异常名照译", "实际 %r" % _译)
_译 = 译("try:\n    1 / 0\nexcept (\n    零除错误,\n    值错误,\n) as 错误:\n    print(错误)\n")
检("except (\n    ZeroDivisionError,\n    ValueError,\n) as 错误:" in _译,
   "英文 except 跨行异常元组里的中文异常名照译", "实际 %r" % _译)

print("--- 不该误伤的地方 ---")
检("核抛出" in 译("核说(\"核抛出 甲, 乙\")\n"), "字符串里的不算")
检("# 核抛出" in 译("核核 核抛出 甲, 乙\n"), "注释里的不算")
# 变量名里含「核抛出」不算引导词
检("核抛出甲" in 译("核抛出甲 = 1\n核说(核抛出甲)\n"),
   "标识符 核抛出甲 不是引导词")

print("--- 报错信息带行号 ---")
try:
    译("核说(1)\n核说(2)\n核抛出 值错误, 类型错误\n")
    检(False, "多行文件里的并列抛出现在该被拒")
except 核.语法错误 as e:
    检("第 3 行" in str(e), "报的是第 3 行", "实际 %r" % str(e)[:50])

print()
if 问题:
    print("抛出：%d 处问题" % len(问题))
    for 一 in 问题:
        print("   -", 一)
    sys.exit(1)
print("抛出全部正常")
