# -*- coding: utf-8 -*-
"""静态检查.py 重写：收窄到「宁可漏报，不可误报」。

第一版误报太多（拿 `例子/` 一试：04 报 15 个、07 报 29 个）：
- 函数参数没认（`核定义 f(名字)` → 名字 报「未定义」）
- `核异常 ... 核作为 甲`（except as）没认
- 循环变量重名被报成「重名遮蔽」（`核用 i 遍历` 两次是正常写法）
- 方法里的 `自己`（self）没认

误报比漏报更糟 —— 用户看到满屏假警报就不看了。
所以这一版：
1. **只报「未定义的名字」**（最有价值的一条）
2. 正确认：函数参数、except as、for 目标、with as、推导式变量
3. **不报「未使用」「重名」** —— 那两条误报率太高
   （未使用：函数参数/循环变量/临时变量都可能是有意的；
    重名：两个 for 循环都用 i 是完全正常的写法）

改完之后拿 `例子/` 全跑一遍，误报必须是 0。
"""
import io
import os
import re
import sys

根目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 根目录)

import 核  # noqa: E402


class 问题:
    """一条检查结果。"""

    def __init__(self, 行, 列, 种类, 文字, 级别="错误"):
        self.行 = 行
        self.列 = 列
        self.种类 = 种类
        self.文字 = 文字
        self.级别 = 级别

    def __repr__(self):
        return "%s:%d:%d  [%s] %s" % (
            self.级别, self.行, self.列, self.种类, self.文字)

    def 排序键(self):
        return (self.行, self.列)


#: Python 层面真正常量的名字 —— 内核原样保留，不该报未定义
内置常量 = set("""
True False None NotImplemented Ellipsis __debug__
__name__ __file__ __doc__ __package__ __spec__ __loader__ __builtins__
self cls
""".split())

#: 常见英文名（用户可以直接写英文的）
常用英文 = set("""
print input len range int str float list dict set tuple bool type
sum max min abs sorted reversed enumerate zip map filter open round round
any all getattr setattr hasattr delattr isinstance issubclass callable
chr ord bin hex oct repr format hash iter next slice vars globals locals
compile eval exec dir id pow divmod frozenset bytes bytearray memoryview
property staticmethod classmethod super object
breakpoint exit quit help license copyright credits
monotonic perf_counter sleep time argv executable platform version
""".split())


def _去注释与串(行):
    """去掉注释和字符串内容。处理不了就返回 None。"""
    try:
        串区, 注释起, _ = 核.扫描行(行)
    except Exception:  # noqa: BLE001
        return None
    出 = []
    i = 0
    n = len(行)
    while i < n:
        if 注释起 is not None and 注释起 >= 0 and i >= 注释起:
            break
        在串 = False
        for 起, 止 in 串区:
            if 起 <= i < 止:
                在串 = True
                break
        if 在串:
            出.append(" ")
            i += 1
            continue
        出.append(行[i])
        i += 1
    return "".join(出)


def 收集定义(源码):
    """收集源码里定义过的名字 → {名字: [行号, …]}。"""
    行集 = 源码.split("\n")
    定义 = {}

    def 记(名, 行号):
        if 名 and 名.isidentifier():
            定义.setdefault(名, []).append(行号)

    for 号, 行 in enumerate(行集, 1):
        干净 = _去注释与串(行)
        if 干净 is None:
            continue

        # 核定义 名(参数1, 参数2) / 核类 名
        for m in re.finditer(
                r"(?:^|[\s（(])核(?:定义|类)\s+([^\s:：（(]+)\s*[（(]?",
                干净):
            记(m.group(1), 号)
        # 核定义 名（无括号）
        for m in re.finditer(r"(?:^|[\s（(])核(?:定义|类)\s+([^\s:：（(]+)\s*$",
                             干净):
            记(m.group(1), 号)

        # 函数参数：`核定义 f(甲, 乙=1, *丙, **丁)`
        for m in re.finditer(r"核定义\s+[^\s（(]*\s*[（(]([^）)]*)[）)]", 干净):
            for 段 in m.group(1).split(","):
                段 = 段.strip()
                段 = 段.split("=")[0].split(":")[0].strip()
                段 = 段.lstrip("*").strip()
                if 段:
                    记(段, 号)

        # 赋值：`名 = ...`（排除 ==、!=、<=、>=）
        for m in re.finditer(
                r"(?:^|[^\w.])([^\s=!<>+\-*/%:\[\]{},()]+)\s*=(?![=])", 干净):
            名 = m.group(1).strip()
            记(名, 号)

        # **元组解包**：`a, b = 0, 1` 左边每个名字都是定义。
        # 漏了它 `a`/`b` 会被报「未定义」——
        # 第一版拿 例子/04_函数.xht 一试就误报了 4 个。
        for m in re.finditer(
                r"(?:^|[^\w.])([^=\n]+?)\s*=(?![=])", 干净):
            左边 = m.group(1).strip()
            if not 左边 or "核" in 左边:
                continue
            if "," in 左边 or "，" in 左边:
                for 段 in re.split(r"[,，]", 左边):
                    段 = 段.strip().strip("()（）").strip()
                    if 段 and re.fullmatch(r"[^\s=!<>+\-*/%:\[\]{},()]+", 段):
                        记(段, 号)

        # for 目标：`核用 X 遍历 列表`
        for m in re.finditer(r"核用\s+([^\s，,]+)\s+遍历", 干净):
            记(m.group(1), 号)

        # except as：`核异常 ... 核作为 甲` / `except X as 甲`
        for m in re.finditer(
                r"核(?:异常|捕获)[^\n：:]*?(?:核作为|as)\s+([^\s，,：:]+)", 干净):
            记(m.group(1), 号)
        for m in re.finditer(r"\bas\s+([^\s，,：:]+)", 干净):
            记(m.group(1), 号)

        # with as：`核用 ... 核作为 甲`
        for m in re.finditer(r"核用\s+[^\n]*?(?:核作为|as)\s+([^\s，,：:]+)",
                            干净):
            记(m.group(1), 号)

        # 推导式 / 列表推导里的循环变量：`核用 X 遍历 ... 核取`
        for m in re.finditer(r"核用\s+([^\s，,]+)\s+遍历", 干净):
            记(m.group(1), 号)

    return 定义


def 收集使用(源码):
    """收集源码里用到的名字 → [(名字, 行, 列), …]。"""
    行集 = 源码.split("\n")
    用到 = []
    for 号, 行 in enumerate(行集, 1):
        串区, 注释起, _ = 核.扫描行(行)
        i = 0
        n = len(行)
        while i < n:
            if 注释起 is not None and 注释起 >= 0 and i >= 注释起:
                break
            跳过 = False
            for 起, 止 in 串区:
                if 起 <= i < 止:
                    跳过 = True
                    break
            if 跳过:
                i += 1
                continue
            字 = 行[i]
            if 核.是标识符字符(字):
                j = i
                while j < n and 核.是标识符字符(行[j]):
                    j += 1
                名 = 行[i:j]
                if not 名.isdigit():
                    用到.append((名, 号, i + 1))
                i = j
                continue
            i += 1
    return 用到


def 已知名字():
    """语言层面已知的名字（不算「未定义」）。"""
    已知 = set(常用英文) | set(内置常量)
    for 表 in (核.关键词表, 核.函数表, 核.方法表, 核.参数表,
               核.模块表, 核.库成员表, 核.异常表):
        已知 |= set(表.keys())
        已知 |= set(表.values())
    try:
        import pypi映射

        已知 |= set(pypi映射.pypi映射.keys())
    except Exception:  # noqa: BLE001
        pass
    return 已知


def 检查(源码, 文件名="<检查>"):
    """检查一段核语言源码，返回 [问题, …]。

    现在只报「未定义的名字」—— 误报率必须低，宁可漏报。
    """
    结果 = []
    定义 = 收集定义(源码)
    用到 = 收集使用(源码)
    已知 = 已知名字()
    行集 = 源码.split("\n")

    for 名, 行, 列 in 用到:
        if 名 in 已知 or 名 in 定义:
            continue
        # 属性段（`.` 后面）跳过 —— 那是对象的方法，不是变量
        if _前面是点(行集, 行, 列):
            continue
        # 赋值左边不算「使用」
        if _是赋值左边(行集, 行, 列):
            continue
        # 定义关键字后面（核定义 名）不算
        if _在定义位置(行集, 行, 列):
            continue
        # 关键字本身（核说、核若…）不算
        if 名.startswith("核") and 名 in 已知:
            continue
        结果.append(问题(行, 列, "未定义",
                          "「%s」没有定义过 —— 是不是拼错了？" % 名))

    结果.sort(key=lambda x: x.排序键())
    return 结果


def _前面是点(行集, 行, 列):
    """这个位置前面是不是点（属性段）。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1]
    k = 列 - 2
    while k >= 0 and 文[k] in " \t　":
        k -= 1
    return k >= 0 and 文[k] == "."


def _是赋值左边(行集, 行, 列):
    """这个位置是不是在赋值左边。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1]
    j = 列 - 1
    while j < len(文) and 核.是标识符字符(文[j]):
        j += 1
    k = j
    while k < len(文) and 文[k] in " \t　":
        k += 1
    return k < len(文) and 文[k] == "=" and (
        k + 1 >= len(文) or 文[k + 1] != "=")


def _在定义位置(行集, 行, 列):
    """这个位置是不是在 `核定义 名` / `核类 名` 后面。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1][:列 - 1]
    for 引导 in ("核定义", "核类"):
        位 = 文.rfind(引导)
        if 位 >= 0 and not 文[位 + len(引导):].strip():
            return True
    return False


def 报告(问题们, 文件名="<检查>"):
    """把问题们格式化成给人看的文字。"""
    if not 问题们:
        return "%s：没发现问题。" % 文件名
    错误数 = sum(1 for p in 问题们 if p.级别 == "错误")
    提示数 = len(问题们) - 错误数
    行们 = ["%s：%d 个问题（%d 个错误，%d 个提示）"
            % (文件名, len(问题们), 错误数, 提示数)]
    for p in 问题们:
        行们.append("%s:%d:%d  %s  %s"
                    % (文件名, p.行, p.列, p.级别, p.文字))
    return "\n".join(行们)
