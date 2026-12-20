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

import ast  # noqa: E402
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器  # noqa: E402

验 = 检查器("测试安静")


def 检(条件, 说明):
    return 验.检(条件, 说明)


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

def 直接拉Qt(源):
    """按 AST 找真正的 Qt 导入（避免文档/字符串里提到 PySide6 就误判成 GUI 测试）。"""
    try:
        树 = ast.parse(源)
    except SyntaxError:
        return False
    for 节点 in ast.walk(树):
        if isinstance(节点, ast.Import):
            if any(a.name.split(".")[0] == "PySide6" for a in 节点.names):
                return True
        elif isinstance(节点, ast.ImportFrom):
            if (节点.module or "").split(".")[0] == "PySide6":
                return True
    return False


漏设 = []
for 名称, 脚本 in 模.测试集:
    if not 脚本.endswith(".py"):
        continue
    路径 = os.path.join(根目录, "测试", 脚本)
    if not os.path.isfile(路径):
        continue
    源 = 读(路径)
    # 只盯真的会建 Qt 窗口的脚本；纯逻辑测试不需要平台设置。
    if not 直接拉Qt(源) and "QApplication(" not in 源:
        continue
    if "QT_QPA_PLATFORM" not in 源:
        漏设.append(脚本)
检(not 漏设,
   "所有 GUI 测试脚本都设了 QT_QPA_PLATFORM（漏设：%s）"
   % ("、".join(漏设) if 漏设 else "无"))

print()
sys.exit(验.结束())
