# -*- coding: utf-8 -*-
"""核语言诊断：把 Python 的语法/运行错误翻译成能照着改的中文提示。

从 核.py 拆出，只依赖 核对照表 与标准库；核.py 重新导出全部旧名字。
"""

import re
import sys
import traceback

from 核对照表 import 函数表, 异常说明, 关键词表, 模块名反查, 库成员反查
from 异常边界 import 可恢复异常

#: 「关键词和后面的名字黏在一起」的检测表。
#:
#: 核语言的关键词是**以 `核` 开头的中文词**，而后面的名字也可以是中文 ——
#: 于是 `核若甲>1：` 会被当成一个整体标识符 `核若甲`，转译器不会报错，
#: 扭头交给 Python，得到的是
#:     illegal target for annotation   （像注解）
#:     或 invalid syntax
#: 这两句对用户毫无指向性。这里在给提示前先扫一眼原文。
#: 只认「后面紧跟汉字/字母」的形状：`核若(甲)：`、`核若 甲：` 都不算黏连。
_粘连关键词 = (
    "循环若", "又核若", "定义", "类", "用", "若", "否则", "异常", "返回",
    "导入", "从", "循环", "带", "产出", "抛出", "删除", "断言", "全局",
    "非局部", "作为", "和", "或", "否", "在", "是", "错", "对", "空",
)


def _关键词黏连(原文):
    """原文这一行里有没有「核X」关键词和名字黏在一起？有就返回提示。"""
    行 = (原文 or "").strip()
    if not 行 or not 行.startswith("核"):
        return ""
    # 长的关键词优先匹配（`循环若` 要在 `若` 之前）
    for 词 in sorted(_粘连关键词, key=len, reverse=True):
        头 = "核" + 词
        if not 行.startswith(头):
            continue
        后 = 行[len(头):len(头) + 1]
        if not 后 or not (后.isalpha() or 后 == "_" or 后.isidentifier()):
            continue
        # 后面紧跟汉字/字母 → 几乎一定是黏连。
        # 例：`核若甲>1：`、`核用甲核在列表：`、`核定义求(甲)：`
        名字 = 行[len(头):]
        for k, c in enumerate(名字):
            if not (c.isalnum() or c == "_" or c.isidentifier()):
                名字 = 名字[:k]
                break
        return (
            "「%s」看起来是关键词「%s」和名字「%s」黏在一起了。\n"
            "        核语言的关键词后面要留空格（或紧跟括号、冒号）：\n"
            "            核若 甲 > 1：        核用 甲 核在 列表：\n"
            "            核定义 求(甲)：      核异常 值错误 核作为 e："
            % (头 + 名字, 头, 名字)
        )
    return ""


def _疑似关键字(原文):
    """行首那个 `核某某` 是不是「关键字记错了一点」？猜一个最接近的。

    用户最常写错的是同一意思的近义词：`核尝试` / `核最后` / `核当`
    （正确写法是 `核试` / `核最终` / `核若`）。这类错误在 Python 那边
    报的是空泛的 invalid syntax，原来的提示只会说「有核语言还不认识的
    写法」—— 用户知道写错了，但不知道该改成哪个词。
    这里用 difflib 在关键字表里找最像的一个，只在**行首**判断，
    并且要求相似度 0.6 以上，避免把用户自己的变量名（`核心 = 1`）也认成关键字。
    """
    if not 原文:
        return ""
    import difflib
    import re as _re

    for 行 in 原文.splitlines():
        首 = 行.lstrip()
        if not 首.startswith("核"):
            continue
        匹 = _re.match(r"核[\u4e00-\u9fff]{1,6}", 首)
        if not 匹:
            continue
        词 = 匹.group(0)
        if 词 in 关键词表:
            continue
        余 = 首[len(词):].lstrip()
        # 用户自己的名字：`核心 = 1`、`核定义 核心()` 里的 核心 —— 前一个是
        # 赋值左边，后一个跟在 核定义 后面，都不该当成记错的关键字。
        if 余.startswith("=") or 余.startswith(".") or 余.startswith("["):
            continue
        近 = difflib.get_close_matches(词, list(关键词表), n=1, cutoff=0.6)
        if 近:
            return (
                "「%s」不是核语言的关键字，最接近的是「%s」。\n"
                "        完整关键字表看 对照表.md，或「帮助 → 语法速查」。"
                % (词, 近[0])
            )
    return ""


def _语法线索(原因, 原文=""):
    """把 Python 的英文语法错误原文，翻译成一句「下一步该改哪儿」。

    只认最常撞上的几条。没命中就返回空串，不硬凑。
    """
    原因 = 原因 or ""
    粘 = _关键词黏连(原文)
    if 粘:
        return 粘
    疑似 = _疑似关键字(原文)
    if 疑似:
        return 疑似
    if "null bytes" in 原因:
        return (
            "文件里混进了 NUL（\\x00）字节，通常不是编码选错就是拿错了文件：\n"
            "        记事本另存为时选「UTF-8」，不要选「Unicode」；"
            "也别把 .exe / 图片这类二进制文件当源码打开。"
        )
    # `核情况` 是 3.5 新加的块引导词，最常见的两种错法：
    #   ① 没写在 核匹配 下面（Python 只报一句 invalid syntax）
    #   ② 冒号前写了表达式/比较（模式里不能这么写）
    # 两种都让人看不出「是 case 的问题」，这里直接点名。
    if 原文.lstrip().startswith("核情况") and "invalid syntax" in 原因:
        return (
            "`核情况` 这一行没能当成 case 模式解析。两种常见原因：\n"
            "        ① 它必须写在 `核匹配 值:` 的下一层，缩进比 核匹配 多 4 格；\n"
            "        ② 冒号前只能写模式：字面量、名字、序列/字典/类模式，"
            "多个模式用 | 连接；\n"
            "           不能写 甲 == 1 这种比较（要加条件请用 `核情况 甲 核若 甲 > 0:`）。"
        )
    # 未闭合引号的几种英文说法：普通串 / f 串 / 三引号串。
    # 以前只认 "unterminated string"，而 Python 对 f 串报的是
    # `unterminated f-string literal`、对三引号报的是
    # `unterminated triple-quoted string literal` —— 都漏了，
    # 用户只看到空泛的「语法错误」，不知道是自己少打了右引号。
    if (
        "EOL while scanning string" in 原因
        or (
            "unterminated" in 原因
            and ("string" in 原因 or "f-string" in 原因)
        )
    ):
        return (
            "这一行的引号没有配上对。字符串要用成对的引号包起来"
            "（\"…\"  '…'  「…」  或 核\"…\"）；\n"
            "        若本来只是想写说明，请把这一行改成用 核核 开头的注释。"
        )
    if "f-string: expecting" in 原因 or "f-string expression part" in 原因:
        return (
            "核\"…\" 是 f-string（里面 { } 会当成表达式算一遍）。\n"
            "        只想原样输出花括号，请写成 {{ 和 }}；"
            "想输出 { 或 } 之外的内容\n"
            "        也要确认每个 { 都有配对的 }。"
        )
    if "invalid character" in 原因:
        # 中文输入法下的「全角标点」大部分核语言都会自动折成半角
        # （NFKC + 括号/引号别名表），但有几个折不了：顿号「、」、
        # 省略号「…」、破折号「—」。用户看到的只是
        #   invalid character '、' (U+3001)
        # 完全不知道「顿号不是逗号」。这里把它翻译成「该换成什么」。
        m_字 = re.search(r"invalid character '(.)'", 原因)
        坏 = m_字.group(1) if m_字 else ""
        建议 = {
            "、": "顿号不是逗号 —— 想分隔就用「，」或「,」",
            "…": "省略号不是语法符号 —— 要写「...」（三个半角句点）",
            "—": "破折号不是减号 —— 要写「-」",
        }.get(坏, "把它换成对应的半角标点")
        return (
            "这一行有个 Python 不认的标点「%s」。\n"
            "        最可能的情况：%s。\n"
            "        核语言会自动把全角括号、引号、逗号、冒号等折成半角，\n"
            "        但顿号、省略号、破折号这类不在自动折算范围内 ——\n"
            "        照着报错行下面那个 ^ 指的位置改掉即可。" % (坏 or "?", 建议)
        )
    if "non-printable character" in 原因:
        # Python 的原文是英文 + 一个码位，例如
        #   invalid non-printable character U+200B
        # 用户完全不知道那是什么、在哪儿。这里把码位翻成人话：
        # **注意别拿全角空格当例子**——全角空格（U+3000）在路上就被
        # 规范化源码 折成半角了，走到这一步的多半是零宽字符
        # （复制网页/微信内容时最常见）。
        码 = ""
        m_码 = re.findall(r"U\+([0-9A-Fa-f]{4,6})", 原因)
        if m_码:
            try:
                import unicodedata as _ud

                码 = " %s（U+%s）" % (_ud.name(chr(int(m_码[0], 16))), m_码[0].upper())
            except (ValueError, KeyError, OverflowError):
                码 = " U+%s" % m_码[0].upper()
        return (
            "这一行里混进了看不见的字符%s，Python 不认。\n"
            "        常见来源是复制网页/聊天内容时带上的零宽空格、方向标记。\n"
            "        照着报错行下面那个 ^ 指的位置，把它删掉重打一遍即可。\n"
            "        （全角空格不算：核语言会自动把它折成半角。）" % 码
        )
    if "unexpected indent" in 原因 or "unindent does not match" in 原因:
        return (
            "这一行开头的缩进和上下对不上。\n"
            "        核语言按「行首 Tab = 4 个空格、全角空格 = 2 个空格」算缩进，\n"
            "        编辑器显示的列数也是这个算法 —— 对着屏幕数这一行比上一行\n"
            "        多了或少了几列；从别处粘来的代码常用 8 列的 Tab，换成空格即可。"
        )
    if "inconsistent use of tabs" in 原因:
        # 只有「粘贴进来的代码按 8 列用 Tab、本文件按空格缩进」才会撞上 ——
        # 核语言自己把行首 Tab 折成 4 个空格，编辑器也按 4 列显示，
        # 两边是一致的。这里把原因说清楚，别让人以为编辑器显示的缩进是假的。
        return (
            "同一段缩进里混用了制表符（Tab）和空格 —— Python 不允许。\n"
            "        把这一行（和相邻几行）开头的 Tab 全换成空格再试。\n"
            "        （核语言按「行首 Tab = 4 个空格」算，从别处粘来的代码\n"
            "        若按 8 列用 Tab，两边就对不上了。）"
        )
    if "unicode error" in 原因.lower():
        return "转义写法（形如 \\x41）有问题，检查反斜杠后面的字符。"
    # —— 下面几条是本轮补的高频报错 ——
    # 以前这些一律落到 异常说明["SyntaxError"] 的「语法不对」，
    # 对初学者等于没说：既不知道错在哪，也不知道要改哪个字符。
    if "was never closed" in 原因:
        # 形如：'(' was never closed / '[' was never closed / ''' was never closed
        return (
            "这一行（或它下面几行）有括号/引号没有收尾。\n"
            "        括号要成对：（ ） [ ] 【 】 大括号；"
            "跨行写的话，收尾那个括号别忘了。"
        )
    if "unmatched ')'" in 原因 or "unmatched ']'" in 原因 or "unmatched '}'" in 原因:
        return (
            "多了一个右括号 —— 右括号比左括号多。\n"
            "        从这一行往前找，看看是不是多打了一个 ） ] 或右大括号。"
        )
    if "expected ':'" in 原因:
        return (
            "少了冒号。核若 / 核用 / 核定义 / 核类 / 核异常 这些\n"
            "        带块的语句，行尾都要有「：」（半角 : 也行）。"
        )
    if "cannot assign to" in 原因:
        return (
            "等号左边必须是一个名字（或 名字.属性 / 名字[下标]），\n"
            "        这里左边是字面量、函数调用或表达式，没法赋值。\n"
            "        想比较是不是相等，请用两个等号（==）。"
        )
    if "invalid decimal literal" in 原因 or "invalid digit" in 原因:
        return (
            "数字写法不对：\"数字后面紧跟字母\"（比如 1a、2核）不是合法的数字。\n"
            "        想要相乘就写 2 * 甲；十六进制要写成 0x1F 这样。"
        )
    if "line continuation character" in 原因:
        return (
            "反斜杠续行写法不对：\\ 后面只能直接换行，\n"
            "        不能跟空格、别的字符或注释。"
        )
    if "Perhaps you forgot a comma" in 原因:
        return (
            "这一行像是漏了逗号 —— 两个值并排写时要拿逗号隔开，\n"
            "        例如 核说(甲, 乙)。"
        )
    if "multiple exception types must be parenthesized" in 原因:
        return (
            "多个异常类型要用括号包起来：\n"
            "        核异常 (值错误, 类型错误)：\n"
            "（Python 3 不再接受 `except A, B:` 这种写法；"
            "写成 `核异常 A, B：` 时转译器一般会替你补上括号，\n"
            "        若仍报到这里，多半是括号或冒号没配对上。）"
        )
    if "invalid character" in 原因 or "invalid syntax" in 原因:
        return (
            "这一行有核语言还不认识、Python 也不认识的写法。\n"
            "        对照表里没有的英文名字会被原样保留 ——"
            "看看是不是拼错，或者用了没进对照表的写法。"
        )
    return ""


def 显示语法错误(源码, 译, e, 文件名, 流=None):
    流 = 流 or sys.stderr
    行号 = e.lineno or 0
    源行 = 源码.splitlines()
    译行 = 译.splitlines()
    原文 = 源行[行号 - 1] if 0 < 行号 <= len(源行) else ""
    译文 = 译行[行号 - 1] if 0 < 行号 <= len(译行) else ""
    if 行号 > 0:
        流.write("语法错误：%s 第 %d 行\n" % (文件名, 行号))
    else:
        # Python 的 SyntaxError 偶尔没有 lineno（手工构造/极端编译错误），
        # 和 `_显示核语法错误` 保持同一口径：不写不存在的「第 0 行」。
        流.write("语法错误：%s\n" % 文件名)
    if 原文:
        流.write("  原文：%s\n" % 原文)
    if 译文 and 译文 != 原文:
        流.write("  转译：%s\n" % 译文)
    原因 = e.msg or str(e)
    流.write("  原因：%s\n" % 原因)
    提示 = _语法线索(原因, 原文) or 异常说明.get(type(e).__name__)
    if 提示:
        流.write("  提示：%s\n" % 提示)
    流.flush()


def 显示运行错误(e, 源码, 文件名, 流=None):
    流 = 流 or sys.stderr
    类型 = type(e).__name__
    流.write("运行出错：%s：%s\n" % (类型, e))
    帧列表: list[traceback.FrameSummary]
    try:
        帧列表 = traceback.extract_tb(e.__traceback__)
    except 可恢复异常:
        帧列表 = []
    源行 = 源码.splitlines()
    相关 = [f for f in 帧列表 if f.filename == 文件名]
    显示 = 相关 if 相关 else 帧列表[-1:]
    for f in 显示[-4:]:
        行号 = f.lineno or 0
        行文 = 源行[行号 - 1].strip() if 0 < 行号 <= len(源行) else ""
        if 行号 > 0:
            流.write("  第 %d 行，在 %s：%s\n" % (行号, f.name, 行文))
        else:
            流.write("  在 %s：%s\n" % (f.name, 行文))
    说明 = 异常说明.get(类型)
    if 说明:
        流.write("  提示：%s\n" % 说明)
    # 「TypeError: 'xxx' object is not callable」多半是把内置名当变量赋值了，
    # 例如写了 `核说 = 3`，之后 `核说（...）` 就会这样。这里点明一下。
    提示 = (_覆盖内置的线索(e, 源码) or _抛出并列的线索(e)
            or _模块找不到的线索(e) or _库线索(e))
    if 提示:
        流.write("  线索：%s\n" % 提示)
    流.flush()


def _模块找不到的线索(e):
    """`ModuleNotFoundError` 时给一句能照着改的话。

    分两种情况，用户最常踩的是第二种：

    1. 用了中文名，但 `pypi映射` 表里没有这一条
       → 告诉他可以用英文名直接写（Python 库本来就有英文名）
    2. 用了英文名，但没装
       → 告诉他用 `核 安装 <名> --pip` 装

    以前的提示是「找不到模块。.xht 模块要和主脚本放在同一目录；
    Python 库第一版不引入」—— 现在 Python 库**是**能引入的，
    这句话既过时又指错方向。
    """
    if type(e).__name__ != "ModuleNotFoundError":
        return ""
    缺 = getattr(e, "name", "") or ""
    if not 缺:
        return ""
    # 缺的是中文名？查一下映射表里有没有
    if not 缺.isascii():
        英文 = ""
        try:
            import pypi映射

            英文 = pypi映射.英文名(缺) or ""
        except 可恢复异常:  # noqa: BLE001
            pass
        if 英文:
            # 中文名在映射表里、只是对应库没装：别再说「不在 pypi映射 表里」。
            return (
                "「%s」对应的是 %s，当前环境里没找到这个 Python 库。\n"
                "        先装库：「核 安装 %s --pip」（实际装 %s，也可以直接用英文名写 import）；\n"
                "        装好后写「核导入 %s」或直接 import %s；\n"
                "        如果已经装过，检查是不是装在了别的 Python / 虚拟环境里，\n"
                "        也可能有一个同名的 .xht 包 —— 用「核 安装 %s」从库目录找。"
                % (缺, 英文, 缺, 英文, 英文, 英文, 缺))
        提示们 = [
            "「%s」既不在 pypi映射 表里，也没有作为 .xht 包装进库目录。\n"
            "        是 Python 库的话，请写它的英文名（如 numpy），"
            "或先「核 安装 英文名 --pip」；\n"
            "        是 .xht 包的话，用「核 安装 %s」装；\n"
            "        也可能是名字拼错了 —— 右侧对照表列了全部内置中文名。"
            % (缺, 缺)
        ]
        return "\n        ".join(提示们)
    return (
        "「%s」没装。Python 库用「核 安装 %s --pip」装（走 pip）；\n"
        "        .xht 包用「核 安装 %s」装（走索引）。" % (缺, 缺, 缺))


def _抛出并列的线索(e):
    """`核抛出 值错误, 类型错误` 这种写法运行时必炸，给一句能照着改的话。

    转译器会给它补上括号变成 `raise (ValueError, TypeError)` —— 语法过得去，
    但 Python 只接受**一个**异常，运行时抛
    `TypeError: exceptions must derive from BaseException`。
    这句英文既没说是哪一行写错、也没说该怎么改，用户完全无从下手。
    """
    if type(e).__name__ != "TypeError":
        return ""
    if "exceptions must derive from BaseException" not in str(e):
        return ""
    return (
        "一次只能抛出一个异常。`核抛出 值错误, 类型错误` 会被当成一个元组，"
        "Python 不接受。\n"
        "        想按情况抛不同的异常，用 核若 / 核否则 分开写；"
        "只抛一个就写 `核抛出 值错误(\"说明\")`。"
    )


def _覆盖内置的线索(e, 源码):
    """出错像是「内置名被当变量赋值后又被当函数用」时，给一句明确提示。

    只看异常文本不够（`'int' object is not callable` 里的 int 是类型名），
    所以改为扫源码：找出「对照表里的名字出现在赋值左边」的行，
    再看出错行有没有把这个名字当函数调用。
    """
    if "not callable" not in str(e) and not isinstance(e, NameError):
        return ""
    引用行 = ""
    类型 = getattr(e, "name", None)
    # 从 traceback 里取最后一行的源码位置。NameError（含 UnboundLocalError）
    # 也有 traceback，不能跳过 —— 例如局部变量盖住内置名、在赋值前调用时，
    # 要拿到出错行才能确认它确实是在当函数调用。
    try:
        帧 = traceback.extract_tb(e.__traceback__)[-1]
        行号 = 帧.lineno or 0
        行集 = 源码.splitlines()
        引用行 = 行集[行号 - 1] if 0 < 行号 <= len(行集) else ""
    except 可恢复异常:  # noqa: BLE001 - 没有 traceback 时退回不提示
        引用行 = ""

    for 中, 英 in 函数表.items():
        # 源码里确实把这个名字赋过值
        if not re.search(r"^\s*%s\s*=" % re.escape(中), 源码, re.M):
            continue
        # 出错行里把它当函数调用（或直接引用）
        if 引用行 and (中 in 引用行 or (类型 and 类型 in 引用行)):
            return (
                "变量「%s」覆盖了内置函数 %s：源码里有 `%s = …` 这样的赋值。\n"
                "        换个变量名即可。" % (中, 英, 中)
            )
    return ""


def _库线索(e):
    """标准库相关的线索：漏写导入（模块名 / 成员名两档）、点号前对象写错。

    库成员表 让 `核正弦` 在裸名位置直接译成 `sin`。用户没写
    `核导入 核数学库` 就写 `核说(核正弦(1))`，产物是 `print(sin(1))`，
    报 `NameError: name 'sin' is not defined` —— 中文源码里凭空冒出一个
    sin，原来的提示只有「检查名字是否写错」，没有任何线索指向该补哪句导入。

    两种名字要分开说，因为**有效的补法不一样**：

        sin  是成员名：`核从 核数学库 核导入 核正弦` 之后裸名 `核正弦` 才成立；
             只写 `核导入 核数学库` 是不够的（import math 不绑定 sin）——
             0.2.0 的提示正是只说这一句，照着做仍然 NameError，是条死胡同。
        math 是模块名：`核导入 核数学库` 之后用 `核数学库.成员` 的写法。
    """
    名字 = getattr(e, "name", None)
    if isinstance(e, NameError):
        # ① 名字是模块名（英文 math / random，或中文 核数学库 / 数学库）
        if 名字 in 模块名反查:
            模块中 = 模块名反查[名字]
            return (
                "`%s` 是标准库模块名。先写 `核导入 %s`，\n"
                "        之后用 `%s.成员名` 的写法（例如 `%s.核平方根(4)`）。"
                % (名字, 模块中, 模块中, 模块中)
            )
        # ② 名字是某个模块的成员（英文名 sin / randint …）
        if 名字 in 库成员反查:
            模块中, 成员中 = 库成员反查[名字]
            return (
                "`%s` 是「%s」的成员。写 `核从 %s 核导入 %s` 之后"
                "就能直接用 `%s`；\n"
                "        或写 `核导入 %s` 并全程用 `%s.%s` 带前缀。"
                % (名字, 模块中, 模块中, 成员中, 成员中, 模块中, 模块中, 成员中)
            )
    if isinstance(e, AttributeError):
        m = re.search("has no attribute '([^']+)'", str(e))
        属性 = m.group(1) if m else ""
        if 属性 in 库成员反查:
            模块中, 成员中 = 库成员反查[属性]
            # 不再说「被同名变量顶掉」：0.2.1 起用户变量根本顶不掉模块
            # （写 `核数学库 = 5` 是普通变量，`核数学库.核正弦` 仍走 math），
            # 这条归因在现在这个语义下已经不成立了。
            return (
                "`%s` 是「%s」的成员。这里点号前面的对象不是%s ——\n"
                "        检查是不是忘了 `核导入 %s`，或者点号前写错了对象。"
                % (属性, 模块中, 模块中, 模块中)
            )
    return ""
