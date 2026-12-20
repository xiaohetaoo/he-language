# -*- coding: utf-8 -*-
"""从核语言的运行 / 语法检查输出里解析出错位置（纯逻辑）。

两类输出格式（见 核.py 的 显示运行错误 / 显示语法错误）：

    语法错误：<文件路径> 第 12 行
      原文：…
      原因：…

    运行出错：名字错误：名字 'x' 没有定义
      第 2 行，在 主：核说(平方(3))
      第 3 行，在 平方：核返回 x * x

语法错误直接给文件名和行号；运行错误的帧按 traceback 顺序（外层 → 内层）
列出，**最后一条**「第 N 行，在 …」才是真正抛出异常的那一行。
"""

import re

_语法 = re.compile(r"^语法错误：(?P<文件>.*?)\s+第\s*(?P<行>\d+)\s*行\s*$")
# 真实语法报错紧跟一行缩进的详情（原文/转译/原因/提示）；要求存在这一行，
# 免得程序自己打印「语法错误：xxx 第 N 行」的普通输出被误认成编译报错。
_语法续行 = re.compile(r"^\s{2,}(?:原文|转译|原因|提示)：")
_帧 = re.compile(r"^\s{2,}第\s*(?P<行>\d+)\s*行，在\s*")


def _找语法位置(行们):
    语法 = None
    for i, 行 in enumerate(行们):
        m = _语法.match(行.strip())
        if not m:
            continue
        有详情 = i + 1 < len(行们) and _语法续行.match(行们[i + 1])
        if 有详情:
            文件 = m.group("文件").strip()
            语法 = (int(m.group("行")), 文件 or None)
    return 语法


def _找运行块起点(行们):
    起 = -1
    for i, 行 in enumerate(行们):
        if 行.lstrip().startswith("运行出错："):
            起 = i
        elif "运行出错：" in 行 and not _帧.match(行):
            起 = i
    return 起


def 解析出错位置(输出文本):
    """返回 `(行号, 文件或 None)`；解析不出位置时返回 None。

    · 有语法错误时优先取**最后一条**语法错误（可能一次报多行）；
    · 否则在最后一个「运行出错：」块里取最后一条带行号的帧；
    · 只有「在 <函数>：…」而没有行号的帧忽略。
    """
    if not 输出文本:
        return None
    行们 = 输出文本.splitlines()
    语法 = _找语法位置(行们)
    if 语法 is not None:
        return 语法
    起 = _找运行块起点(行们)
    if 起 < 0:
        return None
    结果 = None
    for 行 in 行们[起 + 1:]:
        if 行.lstrip().startswith("运行出错："):
            break
        m = _帧.match(行)
        if m:
            结果 = (int(m.group("行")), None)
    return 结果