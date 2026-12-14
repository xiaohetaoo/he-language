# -*- coding: utf-8 -*-
"""链接防护：项目里的符号链接 / Windows 目录联接必须被跳过。

为什么要这条测试
----------------
项目里放一个指向 `C:\\Windows` 的目录联接，快速打开就会扫**项目外**；
指向项目自己的联接更糟 —— `os.walk` 无限递归。

`os.path.islink` 只认符号链接，Windows 的**目录联接（junction）**
在它眼里是普通目录。所以 `界面核心.是链接或目录联接()` 加了
`os.path.isjunction`（Python 3.12+）和 `st_file_attributes & 0x400`
三层兜底。

这条测试用真 `mklink /J` 建联接实测 —— 光看代码不算数：
  · 联接指向外部目录 → 外部文件不能被扫到
  · 联接指向项目自己 → 不能无限递归

用 `mklink /J` 而不是 `os.symlink`：前者不需要管理员权限，
且这正是用户机器上最可能出现的形态（开发者/构建脚本常建 junction）。

跳过条件：建不出联接（权限受限的精简环境）→ **明确跳过并说明**，
不静默当成通过。
"""
import os
import shutil
import subprocess
import sys
import tempfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
if 根目录 not in sys.path:
    sys.path.insert(0, 根目录)

import 界面核心  # noqa: E402

问题 = []
项 = []


def 检(条件, 说明, 详情=""):
    if 条件:
        项.append(("ok", 说明))
    else:
        问题.append(说明)
        项.append(("!!", 说明 + ("  " + 详情 if 详情 else "")))


def 建联接(链接, 目标):
    """用 mklink /J 建目录联接；成功返回 True。"""
    try:
        结果 = subprocess.run(["cmd", "/c", "mklink", "/J", 链接, 目标],
                             capture_output=True, text=True,
                             encoding="gbk", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return 结果.returncode == 0 and os.path.isdir(链接)


项目 = tempfile.mkdtemp(prefix="链接防护_项目_")
外部 = tempfile.mkdtemp(prefix="链接防护_外部_")

try:
    # —— 准备 ——
    for 名 in ("正常1.xht", "正常2.xht"):
        with open(os.path.join(项目, 名), "w", encoding="utf-8") as f:
            f.write("核说(1)\n")
    with open(os.path.join(外部, "外部秘密.xht"), "w", encoding="utf-8") as f:
        f.write("核说(9)\n")

    print("--- 一、判定函数 ---")
    联接 = os.path.join(项目, "伪目录")
    建好 = 建联接(联接, 外部)
    if not 建好:
        print("  --   建不出目录联接（权限受限），本测试跳过")
        print()
        print("说明：`mklink /J` 通常不需要管理员，但精简/受限环境会失败。")
        print("      跳过不等于通过 —— 请在有权限的机器上复核。")
        sys.exit(0)

    检(界面核心.是链接或目录联接(联接), "目录联接被识别为链接")
    检(not 界面核心.是链接或目录联接(项目), "普通目录不被误判为链接")
    检(not 界面核心.是链接或目录联接(
        os.path.join(项目, "正常1.xht")), "普通文件不被误判为链接")

    print("--- 二、扫描不能进入外部目录 ---")
    结果 = 界面核心.收集项目文件(项目)
    相对们 = [r for r, _ in 结果]
    检(not any("外部秘密" in r for r in 相对们),
       "没扫进联接指向的外部目录",
       "扫到了：%s" % 相对们)
    检(len(结果) == 2, "只扫到项目内的 2 个文件",
       "实际 %d 个：%s" % (len(结果), 相对们))

    print("--- 三、自引用联接不能无限递归 ---")
    环 = os.path.join(项目, "环")
    建环 = 建联接(环, 项目)
    if 建环:
        结2 = 界面核心.收集项目文件(项目)
        检(len(结2) <= 10, "自引用联接没有造成无限递归",
           "扫到 %d 个文件" % len(结2))
    else:
        项.append(("--", "建不出自引用联接，跳过递归检查"))

    print("--- 四、路径规范化会把链接解析到真实目标 ---")
    规 = 界面核心.规范路径
    检(规(联接) == 规(外部),
       "规范路径（联接）== 规范路径（真实目标）",
       "%r vs %r" % (规(联接), 规(外部)))

finally:
    shutil.rmtree(项目, ignore_errors=True)
    shutil.rmtree(外部, ignore_errors=True)

print()
for 状态, 说明 in 项:
    print("  %-3s %s" % (状态, 说明))
print()
if 问题:
    print("链接防护：%d 处问题" % len(问题))
    for x in 问题:
        print("   -", x)
    sys.exit(1)
print("链接防护全部正常")