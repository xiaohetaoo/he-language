# -*- coding: utf-8 -*-
"""回归默认必须「安静」：界面测试在后台离屏跑，不把窗口弹到前台。

这条是用户直接提的：跑测试时窗口一个个弹出来抢焦点，人在做别的事
非常烦。修法有两层：

1. `跑全部.py` 给所有子测试显式设 `QT_QPA_PLATFORM`，默认 `offscreen`；
   只有 `--前台` 才用真实窗口。
2. 单独跑某个 GUI 测试脚本时，脚本自己也 `setdefault` 到 offscreen；
   要看真实窗口就显式设 `QT_QPA_PLATFORM=windows`。

这里不跑窗口，只做静态守卫：以后谁新增 GUI 测试却忘了设平台，
或者把 `跑全部.py` 的默认改回真实窗口，回归会立刻红。
"""

import os
import sys

根目录 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if 根目录 not in sys.path:
    sys.path.insert(0, 根目录)

问题 = []


def 检(条件, 说明):
    if 条件:
        print("  ok   %s" % 说明)
    else:
        print("  FAIL %s" % 说明)
        问题.append(说明)


def 读(路径):
    with open(路径, encoding="utf-8") as f:
        return f.read()


print("== 一、跑全部.py 默认离屏 ==")
跑全部源 = 读(os.path.join(根目录, "测试", "跑全部.py"))
检('环境["QT_QPA_PLATFORM"] = 平台' in 跑全部源,
   "跑全部.py 把子测试统一指到同一个 Qt 平台")
检('平台 = "offscreen"' in 跑全部源,
   "默认平台是 offscreen（不是真实窗口）")
检('"--前台"' in 跑全部源,
   "保留 --前台 开关，需要肉眼确认真实窗口时能用")
检("后台离屏" in 跑全部源,
   "运行开始时明确告诉用户界面测试在后台跑")

print("== 二、测试集里的 GUI 脚本都自己兜底离屏 ==")
# 直接读 跑全部.py 的 测试集 定义，避免这里再抄一份名单。
import importlib.util  # noqa: E402

规格 = importlib.util.spec_from_file_location(
    "跑全部_安静检查", os.path.join(根目录, "测试", "跑全部.py"))
模 = importlib.util.module_from_spec(规格)
规格.loader.exec_module(模)

漏设 = []
for 名称, 脚本 in 模.测试集:
    if not 脚本.endswith(".py"):
        continue
    路径 = os.path.join(根目录, "测试", 脚本)
    if not os.path.isfile(路径):
        continue
    源 = 读(路径)
    # 只盯真的会建 Qt 窗口的脚本；纯逻辑测试不需要平台设置。
    if "PySide6" not in 源 and "QApplication" not in 源:
        continue
    if "QT_QPA_PLATFORM" not in 源:
        漏设.append(脚本)
检(not 漏设,
   "所有 GUI 测试脚本都设了 QT_QPA_PLATFORM（漏设：%s）"
   % ("、".join(漏设) if 漏设 else "无"))

print()
if 问题:
    print("测试安静性检查未通过：%d 项" % len(问题))
    sys.exit(1)
print("测试安静性检查通过：回归默认后台离屏，不弹窗")
