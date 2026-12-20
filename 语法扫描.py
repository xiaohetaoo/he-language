# -*- coding: utf-8 -*-
"""核语言源码的共享语法扫描层（纯 Python，不依赖 Qt）。

这个模块是「定义/导入/缩进/大纲/文档符号」识别的唯一来源：
转译器、静态检查、作用域、补全、大纲和编辑器高亮都从这里取同一套
正则与扫描口径，避免各写一份后悄悄漂移。

为了不反向依赖内核（``核.py`` 会导入对照表与命令行，直接 import
会有循环风险），底层逐行扫描通过 ``扫描行`` 延迟转调 ``核.扫描行``；
本模块顶层的正则和纯逻辑不依赖 核。
"""

import re

#: 块头定义关键字（作用域.py 也用这一份）。
块定义词 = ("核定义", "核类", "def", "class")
定义引导词 = ("核定义", "核类", "def", "class")

#: 行首定义（可带 async / 核异步）；大纲、补全、文档符号共用。
行首定义模式 = re.compile(
    r"^[ \t\u3000]*(?:(?:核异步|async)[ \t\u3000]+)?"
    r"(?P<种类>核定义|def|核类|class)[ \t\u3000]+(?P<名>[^\s(（:：,，]+)"
)

#: 高亮器用的定义名模式（名字前允许两个空格/Tab/全角空格）。
高亮定义名模式 = re.compile(
    r"(?<![\w\u4e00-\u9fff])(?:核定义|核类|def|class)"
    r"[ \t\u3000]+([^\s(（:：,，]+)"
)

#: 静态检查用的「任意位置定义名」模式（前面是行首/空白/左括号）。
任意定义模式 = re.compile(
    r"(?:^|[\s（(])(?:核(?:定义|类)|def|class)[ \t\u3000]+([^\s:：（(]+)"
)

#: 作用域.py 从块头取定义名的模式。
块头定义名模式 = re.compile(
    r"^\s*(?:核异步\s+|async\s+)?(?:核定义|def|核类|class)\s+([^\s(（:：]+)"
)

#: 词字符（补全前缀用）。
_词字符 = re.compile(r"[0-9A-Za-z_\u4e00-\u9fff]")

#: 导入语句模式（补全的跨行导入解析沿用）。
导入行模式 = re.compile(
    r"^[ \t\u3000]*(?:核从|from)[ \t\u3000]+\S+[ \t\u3000]+"
    r"(?:核导入|import)[ \t\u3000]+(?P<名们>.+)$"
)
导入模块行模式 = re.compile(
    r"^[ \t\u3000]*(?:核导入|import)[ \t\u3000]+(?P<体>.+)$"
)

#: 可能改变字符串/注释状态的标记：出现这些字符时不能走「简单行」快路径。
_需扫描标记 = set("\"'“”‘’「」『』#\uff03核")


def 扫描行(行, 起始引号=None):
    """延迟转调 核.扫描行，保持扫描规则只有一份实现。"""
    import 核

    return 核.扫描行(行, 起始引号)


def 是词字符(字):
    """这个字符算不算「一个词的一部分」——汉字/字母/数字/下划线。"""
    return bool(字) and _词字符.fullmatch(字) is not None


def 是标识符(词):
    return bool(词) and all(是词字符(字) for 字 in 词)


def 取前缀(行文, 列):
    """取行内光标前连续词字符组成的前缀，返回 (前缀, 起点列)。"""
    列 = max(0, min(int(列), len(行文)))
    起 = 列
    while 起 > 0 and 是词字符(行文[起 - 1]):
        起 -= 1
    return 行文[起:列], 起


def 缩进列数(空白, 制表宽=4):
    """按显示列数计算缩进；Tab 按制表位对齐，全角空格算 2 列。"""
    宽 = max(1, int(制表宽 or 4))
    列 = 0
    for 字 in 空白:
        if 字 == "\t":
            列 += 宽 - (列 % 宽)
        elif 字 == "\u3000":
            列 += 2
        else:
            列 += 1
    return 列


def 匹配行首定义(码):
    """匹配行首定义，返回 (归一后的种类, 名字) 或 None。"""
    m = 行首定义模式.match(码 or "")
    if not m:
        return None
    种类 = "核类" if m.group("种类") in ("核类", "class") else "核定义"
    return 种类, m.group("名")


def 定义名命中们(干净行):
    """返回一行里所有定义名匹配的 [(名字, 起点, 终点), …]。"""
    命中 = []
    for m in 任意定义模式.finditer(干净行 or ""):
        命中.append((m.group(1), m.start(1), m.end(1)))
    return 命中


def 块头定义名(首段):
    """从块头逻辑行首段取定义名；不是定义返回空串。"""
    m = 块头定义名模式.match(首段 or "")
    return m.group(1) if m else ""


def _简单行免扫(行, 起始引号):
    """没有任何引号/注释/核字标记时，扫描结果必然是空区间、无注释、未闭合 None。

    这是热路径优化：常见代码行（`甲 = 1`、`核返回 结果`）不需要逐字符扫描；
    只要起始状态不是三引号串内部，且本行不含引号/注释/`核` 标记，结果就确定。
    """
    if 起始引号 is not None:
        return False
    return not any(字 in _需扫描标记 for 字 in 行)


def 扫描行快(行, 起始引号=None):
    """返回 (串区, 注释起, 未闭合)；普通代码行走免扫快路径。"""
    if _简单行免扫(行, 起始引号):
        return [], -1, None
    return 扫描行(行, 起始引号)


def 去串与注释(行, 起始引号=None):
    """把字符串内容与注释抹成等长空格，返回 (干净文本, 下一引号状态)。

    与 静态检查._去注释与串 / 作用域._去串 同口径；扫描失败时抛给调用方
    时保持原样（调用方负责兜底）。
    """
    串区, 注释起, 未闭合 = 扫描行快(行, 起始引号)
    出 = list(行)
    for 起, 止 in 串区:
        for k in range(起, min(止, len(出))):
            if 出[k] != "\n":
                出[k] = " "
    if 注释起 is not None and 注释起 >= 0:
        for k in range(注释起, len(出)):
            出[k] = " "
    return "".join(出), 未闭合


def 取大纲(文本, 制表宽=4):
    """扫出文本里全部 核定义 / 核类，返回 [(缩进列数, 种类, 名字, 行号), …]。"""
    结果 = []
    起始引号 = None
    宽 = max(1, int(制表宽 or 4))
    for 号, 行 in enumerate((文本 or "").splitlines(), 1):
        _, 注释起, 未闭合 = 扫描行快(行, 起始引号)
        在串里 = 起始引号 is not None
        起始引号 = 未闭合
        if 在串里:
            continue
        码 = 行[:注释起] if 注释起 is not None and 注释起 >= 0 else 行
        命中 = 匹配行首定义(码)
        if not 命中:
            continue
        种类, 名 = 命中
        缩进文本 = 码[:len(码) - len(码.lstrip(" \t\u3000"))]
        结果.append((缩进列数(缩进文本, 宽), 种类, 名, 号))
    return 结果


def _导入成员名(文本):
    """从 `甲, 乙 核作为 丙` / `(甲,\n乙)` 里拆出绑定名。"""
    名们 = []
    for 段 in re.split(r"[,，]", 文本 or ""):
        片段 = 段.strip().strip("()（）").strip().split()
        if not 片段:
            continue
        if len(片段) >= 3 and 片段[1] in ("核作为", "as"):
            名 = 片段[2]
        else:
            名 = 片段[0].lstrip("*")
        if 名 and 名 != "*" and 是标识符(名):
            名们.append(名)
    return 名们


def _括号未闭合(文本):
    return (文本.count("(") + 文本.count("（")
            > 文本.count(")") + 文本.count("）"))


def 文档定义名(文本):
    """当前文档里定义的函数/类名，以及从别处导入的名字。"""
    名们 = []
    见 = set()

    def 加(名):
        if 是标识符(名) and 名 not in 见:
            见.add(名)
            名们.append(名)

    起始引号 = None
    待续导入 = None
    续导入 = False
    续模块 = False
    for 行 in (文本 or "").splitlines():
        _, 注释起, 未闭合 = 扫描行快(行, 起始引号)
        在串里 = 起始引号 is not None
        起始引号 = 未闭合
        if 在串里:
            continue
        码 = 行[:注释起] if 注释起 is not None and 注释起 >= 0 else 行
        if 续导入:
            去 = 码.rstrip()
            有续 = 去.endswith("\\")
            if 有续:
                去 = 去[:-1]
            for 名 in _导入成员名(re.split(r"[;；]", 去, 1)[0]):
                加(名)
            续导入 = 有续
            continue
        if 续模块:
            去 = 码.rstrip()
            有续 = 去.endswith("\\")
            if 有续:
                去 = 去[:-1]
            for 段 in re.split(r"[,，]", re.split(r"[;；]", 去, 1)[0]):
                片段 = 段.strip().strip("()（）").strip().split()
                if not 片段:
                    continue
                if len(片段) >= 3 and 片段[1] in ("核作为", "as"):
                    名 = 片段[2]
                else:
                    名 = 片段[0].split(".")[0]
                加(名)
            续模块 = 有续
            continue
        if 待续导入 is not None:
            待续导入 += "\n" + 码
            if ")" in 码 or "）" in 码 or not _括号未闭合(待续导入):
                for 名 in _导入成员名(re.split(r"[;；]", 待续导入, 1)[0]):
                    加(名)
                待续导入 = None
            continue
        命中 = 匹配行首定义(码)
        if 命中:
            加(命中[1])
            continue
        m = 导入行模式.match(码)
        if m:
            体 = m.group("名们")
            去 = 体.rstrip()
            if _括号未闭合(体):
                待续导入 = 体
            elif 去.endswith("\\"):
                for 名 in _导入成员名(re.split(r"[;；]", 去[:-1], 1)[0]):
                    加(名)
                续导入 = True
            else:
                for 名 in _导入成员名(re.split(r"[;；]", 体, 1)[0]):
                    加(名)
            continue
        m = 导入模块行模式.match(码)
        if m:
            体 = m.group("体")
            去尾 = 体.rstrip()
            有续 = 去尾.endswith("\\")
            首体 = 去尾[:-1] if 有续 else 体
            for 序, 语句 in enumerate(re.split(r"[;；]", 首体)):
                语句 = 语句.strip()
                if 序 > 0 and not re.match(r"^(?:核导入|import)\s+", 语句):
                    continue
                语句 = re.sub(r"^\s*(?:核导入|import)\s+", "", 语句).strip()
                for 段 in re.split(r"[,，]", 语句):
                    片段 = 段.strip().strip("()（）").strip().split()
                    if not 片段:
                        continue
                    if len(片段) >= 3 and 片段[1] in ("核作为", "as"):
                        名 = 片段[2]
                    else:
                        名 = 片段[0].split(".")[0]
                    加(名)
            if 有续:
                续模块 = True
            continue
    if 待续导入 is not None:
        for 名 in _导入成员名(待续导入):
            加(名)
    return 名们


# 兼容旧调用名（补全.py 的私有名保留）
_定义行 = 行首定义模式
_导入行 = 导入行模式
_导入模块行 = 导入模块行模式