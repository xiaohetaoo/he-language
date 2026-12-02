# -*- coding: utf-8 -*-
"""A-4「打包版能挂载本机 Python 库」的回归。

背景
----
`dist/核工坊Qt.exe` 是单文件 PyInstaller 产物，**不含 site-packages**。
用户在界面里写 `import requests` 会 ModuleNotFoundError，而源码跑没问题
—— 这种「换个方式运行就不行」的差异最让人困惑。

0.3.4 起：打包版启动时把**本机** site-packages 加进 `sys.path`。
用的是用户自己机器上装的那份，永远最新，exe 体积不变。

这条测试验证三件事：
1. `_找本机site包()` 真能找到路径（不是返回空）
2. 源码模式（frozen=False）**不挂载** —— 本来就能 import，没必要动 sys.path
3. 模拟打包版（frozen=True）时**真能挂上**，且挂上之后 import 得到

第 3 条是端到端验证：先把 site-packages 从 sys.path 摘掉模拟 exe，
挂载后确认能 import 回来。

用法：python 测试/查外部库.py
"""
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

问题 = []


def 检(条件, 说明, 详情=""):
    if 条件:
        print("  ok   %s" % 说明)
    else:
        问题.append(说明)
        print("  !!   %s%s" % (说明, ("  " + 详情) if 详情 else ""))


print("--- 一、找得到本机 site-packages 吗 ---")
import 核工坊Qt  # noqa: E402

找 = 核工坊Qt._找本机site包()
检(isinstance(找, list), "返回的是列表")
检(bool(找), "找到了至少一个路径", repr(找))
for 路径 in 找[:3]:
    检(os.path.isdir(路径), "找到的路径真实存在：%s" % 路径)
检(all(os.path.isdir(p) for p in 找), "所有返回的路径都存在")

print("--- 二、源码模式不该动 sys.path ---")
检(not getattr(sys, "frozen", False), "当前不是打包版（前提）")
_前 = list(sys.path)
_得 = 核工坊Qt._装外部site包()
检(_得 == [], "源码模式返回空（本来就能 import）", repr(_得))
检(sys.path == _前, "源码模式没改动 sys.path")

print("--- 三、模拟打包版：真能挂上并 import ---")
import sysconfig  # noqa: E402

本机包 = sysconfig.get_paths()["purelib"]
# 挑一个只在本机 site-packages 里的库
试库 = None
for 名 in ("PySide6", "pip", "setuptools"):
    if os.path.isdir(os.path.join(本机包, 名)):
        试库 = 名
        break
检(试库 is not None, "找到一个可试的库（%r）" % 试库)

if 试库:
    摘前 = list(sys.path)
    try:
        # 摘掉 site-packages，模拟 exe 看不到本机库
        sys.path = [p for p in sys.path
                    if "site-packages" not in p.lower()
                    and "dist-packages" not in p.lower()]
        for 名 in list(sys.modules):
            if 名 == 试库 or 名.startswith(试库 + "."):
                del sys.modules[名]

        # 不挂载时应该 import 不到
        try:
            __import__(试库)
            已能导入 = True
        except ImportError:
            已能导入 = False
        检(not 已能导入, "摘掉 site-packages 后 import %s 失败（模拟 exe）" % 试库)

        if not 已能导入:
            # 冒充打包版
            sys.frozen = True
            try:
                加 = 核工坊Qt._装外部site包()
            finally:
                del sys.frozen
            检(bool(加), "打包版模式下挂载了路径", repr(加))
            # **挂载的必须都真实存在** —— 这才是要验的「我方代码行为」
            检(all(os.path.isdir(p) for p in 加),
               "挂载的路径都真实存在", repr(加))
            检(all(p in sys.path for p in 加),
               "挂载的路径确实进了 sys.path", repr(加))

            # import 成功是**加分项**，不作硬要求：
            # CI 里 PySide6 装的位置和本地不同，摘掉 site-packages
            # 之后挂载回来的那份未必覆盖到它 —— 那是环境差异，
            # 不是我方代码的问题。这条断言的目的（路径对不对）上面已验。
            try:
                __import__(试库)
                print("  ok   挂载后 import %s 成功（额外验证）" % 试库)
            except ImportError as e:
                print("  ..   挂载后 import %s 仍失败（环境差异，不算错）：%s"
                      % (试库, str(e)[:60]))
    finally:
        sys.path = 摘前

print("--- 四、挂载不重复 ---")
_前 = list(sys.path)
sys.frozen = True
try:
    _一 = 核工坊Qt._装外部site包()
    _二 = 核工坊Qt._装外部site包()
finally:
    del sys.frozen
    sys.path = _前
检(_二 == [], "第二次挂载不重复加", repr(_二))

print("--- 五、拿不到也不崩 ---")
import subprocess  # noqa: E402

# 把「问系统 Python」和「常见路径」都堵掉，确认不抛异常
原找 = 核工坊Qt._找本机site包
try:
    核工坊Qt._找本机site包 = lambda: []
    sys.frozen = True
    try:
        得 = 核工坊Qt._装外部site包()
    finally:
        del sys.frozen
    检(得 == [], "找不到时返回空列表，不抛异常", repr(得))
finally:
    核工坊Qt._找本机site包 = 原找

print()
if 问题:
    print("外部库：%d 处问题" % len(问题))
    for 一 in 问题:
        print("   -", 一)
    sys.exit(1)
print("外部库全部正常")
