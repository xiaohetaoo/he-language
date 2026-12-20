# -*- coding: utf-8 -*-
"""内核病态输入：不能死循环、不能崩、不能悄悄改坏内容。"""
from 测试工具 import 临时目录, 计时倍率  # noqa: E402
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import 核  # noqa: E402

样本 = [
    ("大量未闭合双引号", 'x = "' * 200),
    ("大量未闭合单引号", "y = '" * 200),
    ("反复左括号", "核说(" * 100),
    ("反复核引号", '核"' * 100),
    ("含空字符", "a\x00b"),
    ("嵌套f串", '核说(核"{' * 50),
    ("十万字符", "a" * 100000),
    ("全角引号未闭合", "核说(「" * 100),
    ("一堆反斜杠", "\\\\" * 1000),
    ("三引号未闭合", '核说("""' + "内容\n" * 100),
    ("只有注释", "核核 " + "x" * 10000),
    ("全角冒号churn", "核若 核对：" * 500),
]

坏 = 0
#: 病态输入的性能门限。
#:
#: **4000 ms = 实测基准 ~850 ms 的 4.7 倍**。
#:
#: 「引号交替」（`"'" * 3000` → 6000 字符、6000 个空串区）在
#: **0.3.0 和 0.3.1 上实测都是 ~850 ms**（同一份源码，只差 4%）——
#: 不是作用域改造引入的回退。CI 第一次跑报 2484 ms，是 runner 慢 3 倍。
#:
#: 原来的 2000 ms 只有 2.4 倍余量，机器一慢就红 —— 那种红灯没有信息量。
#: 真的退化（O(n²)）时是几秒到几十秒，差一个数量级，不会被放过。
门限 = 4000 * 计时倍率()

#: 病态输入里**允许**被语法检查拒绝的那几个 —— 它们本来就不是合法程序。
#: `核.语法错误` 是预期内的受控失败，跟 TypeError / RecursionError
#: 那种「转译器自己炸了」是两回事。
被拒 = []

for 名, s in 样本:
    # 跑 3 次取**中位数** —— 单次 wall-clock 会被机器负载带偏。
    _三 = []
    译 = None
    for _ in range(3):
        _t = time.perf_counter()
        try:
            译 = 核.转译(s)
        except 核.语法错误:
            译 = None
        _三.append((time.perf_counter() - _t) * 1000)
    耗 = sorted(_三)[1]
    标 = "OK" if 耗 < 门限 else "!! 慢"
    if 耗 >= 门限:
        坏 += 1
    if 译 is None:
        被拒.append(名)
        标 = "OK（被语法检查拒绝）"
    print("%-16s 长度%-8d %7.1fms  %s" % (名, len(s), 耗, 标))

if 被拒:
    print("  其中 %d 个被语法检查拒绝（预期内）：%s"
          % (len(被拒), "、".join(被拒)))

# 再验证：字符串内容「原样保留」的承诺在这些病态输入下有没有被违反。
#
# 注意比较方式：不能拿「源码里的写法」去比译文的写法 ——
# 转义符在源码和译文里的表示本来就不同（\t 译出来还是 \t，
# \" 译出来还是 \"）。唯一有意义的标准是**运行时拿到的字符串值**：
# 把译文编出来跑一下，看它实际打印了什么。
print()
print("== 字符串内容是否被悄悄改写（比运行时值，不比写法）==")
import io
import contextlib

用例 = [
    ('核说("a\\tb")', "a\tb", "制表符转义"),
    ('核说("反斜杠 \\\\ 保留")', "反斜杠 \\ 保留", "反斜杠转义"),
    ('核说("「中文引号」")', "「中文引号」", "中文引号原样"),
    ('核说("含\\"转义引号\\"")', '含"转义引号"', "转义双引号"),
    ("核说('单引号里 \"双引号\"')", '单引号里 "双引号"', "单引号包双引号"),
    ('核说("多行\\n换行")', "多行\n换行", "换行转义"),
    ('核说("全角，。；！")', "全角，。；！", "全角标点原样"),
    # —— 0.2.4 修：raw 串里的中文引号不能转义 ——
    # 规范化源码 会把 「」 折成 ASCII 引号；对普通串要给内容里同款引号
    # 加反斜杠（否则产物非法），但 raw 串里反斜杠是**字面字符**，
    # 加了之后运行值凭空多出反斜杠。实测曾产出 r"他说\"你好\"",
    # 运行打印 他说\"你好\" —— 与「内容保持原样」的承诺相违。
    ("核说(r「他说'再见'」)", "他说'再见'", "raw 串异种引号不转义"),
    ('核说(r"第一行\\n第二行")', "第一行\\n第二行", "raw 串反斜杠是字面"),
    ('核说(rb"\\x41")', "b'\\\\x41'", "raw bytes 反斜杠是字面"),
]
for 源, 期望运行值, 名 in 用例:
    译 = 核.转译(源)
    缓冲 = io.StringIO()
    try:
        代码 = compile(译, "<测试>", "exec")
        with contextlib.redirect_stdout(缓冲):
            exec(代码, {"__name__": "__main__"})
        实际 = 缓冲.getvalue().rstrip("\n")
    except Exception as e:  # noqa: BLE001
        实际 = "<运行失败：%s>" % e
    好 = 实际 == 期望运行值
    print("  %-14s 运行值=%-16r %s" % (名, 实际, "OK" if 好 else "!! 内容变了"))
    if not 好:
        坏 += 1

print()
print("== 随机 token 汤 + 长样本（防病态正则回溯）==")
import random

池 = [
    "核若", "核否则", "核用", "遍历", "核定义", "核返回", "核类", "核试",
    "核异常", "核最终", "核抛出", "核导入", "核从", "核作为", "核带", "核产出",
    "核匿名", "核异步", "核等待", "核全局", "核非局部", "核断言", "核删",
    "核和", "核或", "核否", "核是", "核在", "核对", "核错", "核空",
    "核说", "核长度", "核数列", "核取", "核加入", "核数学库", "核正弦",
    "甲", "乙", "self", "x", "def", "class", "return", "import",
    "(", ")", "[", "]", "{", "}", ":", "：", ",", "，", ".", "。",
    '"', "'", "「", "」", "“", "”", "\\", "\n", "\t", " ", "#", "核核 ",
    "f", "r", "b", '核"', "=", "==", "+", "*", "@", "%", "->", "0x", "1_0",
    "...", ";", "!", "?", "\u3000", "\x00", "\ufeff",
]
随机 = random.Random(20261124)      # 固定种子：失败可复现
最慢 = 0.0
for _ in range(400):
    s = "".join(随机.choice(池) for _ in range(随机.randint(5, 120)))
    t = time.perf_counter()
    try:
        核.转译(s)
    except 核.语法错误:  # noqa: BLE001
        # **预期内的受控失败** —— 随机乱码不是合法程序，
        # 撞上语法检查（比如 `核抛出 A, B`）本来就该被拒绝。
        # 这条测试要保证的是「不崩溃、不卡死、不抛未预期的异常」，
        # 语法错误跟 TypeError / RecursionError 那种「转译器自己炸了」
        # 是两回事，不能一并算坏。
        continue
    except Exception as e:  # noqa: BLE001
        坏 += 1
        print("  !! 随机汤抛 %s: %s（源=%r）" % (type(e).__name__, str(e)[:60], s[:80]))
        continue
    耗 = (time.perf_counter() - t) * 1000
    最慢 = max(最慢, 耗)
    if 耗 > 2000 * 计时倍率():
        坏 += 1
        print("  !! 随机汤慢 %.0fms（源=%r）" % (耗, s[:80]))
print("  随机 400 例，最慢 %.1fms" % 最慢)

print()
print("== 全角空格缩进：屏幕宽度 与 Python 缩进必须一致 ==")
# 编辑器把全角空格按 2 列算（`编辑器.缩进数()`），转译器以前只折成 1 个空格。
# 于是「2 个全角缩进」屏幕上深 4 列、译出来只有 2 列，和 4 个半角空格的
# 兄弟行看着一样深却对不上 → unexpected indent，用户对着屏幕找不出错。
_全角用例 = [
    ("纯全角缩进", '核若 1:\n\u3000\u3000核说("甲")\n', "甲"),
    ("全角与 4 空格混用", '核若 1:\n\u3000\u3000核说("甲")\n    核说("乙")\n', "甲\n乙"),
    ("多层全角", '核若 1:\n\u3000\u3000核若 2:\n\u3000\u3000\u3000\u3000核说("丙")\n', "丙"),
]
for _名, _源, _期望 in _全角用例:
    _译 = 核.转译(_源, _名)
    _缓 = io.StringIO()
    try:
        with contextlib.redirect_stdout(_缓):
            exec(compile(_译, "<测>", "exec"), {"__name__": "__main__"})
        _实 = _缓.getvalue().rstrip("\n")
    except Exception as e:  # noqa: BLE001
        _实 = "<失败：%s>" % e
    _好 = _实 == _期望
    print("  %-16s %s%s" % (_名, "OK" if _好 else "!! ", "" if _好 else _实))
    if not _好:
        坏 += 1

# 字符串/注释里的全角空格必须**原样**保留（承诺：字符串内容不改）
_串源 = '核说("甲\u3000乙")\n'
if 核.规范化源码(_串源) != _串源:
    坏 += 1
    print("  !! 字符串里的全角空格被改了：%r" % 核.规范化源码(_串源))
else:
    print("  %-16s OK" % "字符串里原样")

print()
print("== 语法错误的「提示」：英文原文要能翻成中文下一步 ==")
# 这几条全是初学者最常撞上的 Python 报错原文。以前它们都落到
# SyntaxError 的通用兜底「语法不对」，等于没说 —— 现在每条都必须
# 有一句指明「改哪个字符」的中文。
_线索样本 = {
    "expected ':'": "冒号",
    "'(' was never closed": "括号",
    "unmatched ')'": "右括号",
    "cannot assign to literal here.": "等号",
    "cannot assign to function call here.": "等号",
    "invalid decimal literal": "数字",
    "unexpected character after line continuation character": "反斜杠",
    "invalid syntax. Perhaps you forgot a comma?": "逗号",
    "unterminated string literal (detected at line 1)": "引号",
    "multiple exception types must be parenthesized": "括号",
    "unexpected indent": "缩进",
    "unindent does not match any outer indentation level": "缩进",
    "inconsistent use of tabs and spaces in indentation": "Tab",
    "invalid non-printable character U+200B": "看不见",
    "invalid character '、' (U+3001)": "标点",
}
for _原文, _关键字 in _线索样本.items():
    _提示 = 核._语法线索(_原文)
    _好 = bool(_提示) and _关键字 in _提示
    if not _好:
        坏 += 1
    print("  %-46s %s" % (_原文[:44], "OK" if _好 else "!! %r" % _提示[:40]))
# 不认识的原文必须返回空串（不硬凑）
if 核._语法线索("some brand new python error") != "":
    坏 += 1
    print("  !! 不认识的报错原文不该硬凑提示")

# 「关键词和名字黏在一起」：`核若甲>1：` 会被当成一个标识符 核若甲，
# 转译器不报错，Python 报 illegal target for annotation —— 原文毫无指向性。
_粘 = 核._语法线索("illegal target for annotation", "核若甲>1：核说(1)")
if "黏" not in _粘:
    坏 += 1
    print("  !! 关键词黏连没被点出来：%r" % _粘[:60])
elif "核若" not in _粘 or "甲" not in _粘:
    坏 += 1
    print("  !! 黏连提示没写清关键词和名字：%r" % _粘[:60])
# —— 关键字「记错了近义词」：核尝试 / 核最后 这类 ——
# Python 只会报 invalid syntax，用户知道写错了但不知道改成哪个词。
for _错词, _该词 in (("核尝试:\n    核略过", "核试"),
                     ("核最后:\n    核略过", "核最终")):
    _提 = 核._语法线索("invalid syntax", _错词)
    if _该词 not in _提:
        坏 += 1
        print("  !! %r 没提示到「%s」：%r" % (_错词.splitlines()[0], _该词, _提[:60]))
# 用户自己的名字不能被当成记错的关键字（误报比不提示更糟）
for _正常 in ("核定义 核心():\n    核略过", "核心 = 1", "核说(1)"):
    if 核._疑似关键字(_正常):
        坏 += 1
        print("  !! 把自己的名字误认成关键字了：%r" % _正常[:30])
# 留了空格 / 紧跟括号的合法写法不能被误判成黏连
# （用同一条 Python 报错原文去试：命中黏连时提示里一定有「黏」字）
for _行 in ("核若 甲 > 1：", "核若(甲)：", "核甲 = 1", "甲核若 = 1"):
    _提示 = 核._语法线索("illegal target for annotation", _行)
    if "黏" in _提示:
        坏 += 1
        print("  !! 合法写法被误判成关键词黏连：%r" % _行)


# 端到端：真的跑一遍，stderr 里要有「提示：」
import tempfile  # noqa: E402

_坏目录 = 临时目录(prefix="核语法提示_")
_坏文件 = os.path.join(_坏目录, "缺冒号.xht")
with open(_坏文件, "w", encoding="utf-8") as _f:
    _f.write("核若 核对\n    核说(1)\n")
_缓2 = io.StringIO()
_缓3 = io.StringIO()
try:
    with contextlib.redirect_stdout(_缓2), contextlib.redirect_stderr(_缓3):
        _码 = 核.运行文件(_坏文件, [])
except SystemExit as _e:
    _码 = _e.code
_错文 = _缓3.getvalue()
_好 = _码 == 1 and "提示：" in _错文 and "冒号" in _错文
if not _好:
    坏 += 1
print("  %-46s %s" % ("端到端 stderr 有中文提示", "OK" if _好 else "!! %r" % _错文[:80]))
import shutil as _shutil  # noqa: E402

_shutil.rmtree(_坏目录, ignore_errors=True)

print()
print("== 行首制表符：屏幕按 4 列显示，转译也必须按 4 列算 ==")
# 编辑器 setTabStopDistance 把 Tab 显示成「制表宽」（默认 4）列，
# 而 Python 解析行首 Tab 时按 **8 列** —— 混排时屏幕上对齐、Python 说不齐。
# 修法是 规范化源码 把行首 Tab 折成 4 个空格（与全角空格折成 2 同一套口径）。
_制表用例 = [
    ("纯制表符一层", "核定义 f()：\n\t核返回 1\n核说(f())\n", "1"),
    ("两层制表符", "核定义 f()：\n\t核若 核对：\n\t\t核返回 2\n核说(f())\n", "2"),
    ("制表符 + 4 空格同深", "核定义 f()：\n\t核说(1)\n    核说(2)\n    核返回 3\n核说(f())\n", "1\n2\n3"),
    ("制表符 + 全角同深", "核定义 f()：\n\t核说(1)\n\u3000\u3000核说(2)\n\u3000\u3000核返回 3\n核说(f())\n", "1\n2\n3"),
]
for _名, _源, _期望 in _制表用例:
    try:
        _译 = 核.转译(_源, "<测>")
        _缓 = io.StringIO()
        with contextlib.redirect_stdout(_缓):
            exec(compile(_译, "<测>", "exec"), {"__name__": "__main__"})
        _实 = _缓.getvalue().rstrip("\n")
    except Exception as e:  # noqa: BLE001
        _实 = "<失败：%s>" % e
    _好 = _实 == _期望
    if not _好:
        坏 += 1
    print("  %-16s %s%s" % (_名, "OK" if _好 else "!! ", "" if _好 else _实))

# 字符串里、语句中间的 Tab 必须**原样**保留
_原 = '核说("\t甲")'
if 核.规范化源码(_原) != _原:
    坏 += 1
    print("  !! 字符串里的 Tab 被改了：%r" % 核.规范化源码(_原))
else:
    print("  %-16s OK" % "字符串里原样")
_原 = "核甲 =\t1"
if 核.规范化源码(_原) != _原:
    坏 += 1
    print("  !! 语句中间的 Tab 被改了：%r" % 核.规范化源码(_原))
else:
    print("  %-16s OK" % "语句中间原样")
if 核.规范化源码("\t核说(1)") != "    核说(1)":
    坏 += 1
    print("  !! 行首 Tab 没折成 4 空格：%r" % 核.规范化源码("\t核说(1)"))
else:
    print("  %-16s OK" % "行首折 4 空格")

print()
print("=" * 60)
print("-- 转译阶段判出的语法错要走「友好提示」，不能漏成 traceback --")
# `核抛出 A, B` 是在**转译时**就判出来的（不是 compile），以前 语法错误
# 继承 Exception 而不是 SyntaxError，于是 运行/检查/转译 全都直接崩出
# 「Traceback (most recent call last): File 核.py …」。
_错 = 核.语法错误("第 2 行：测试", 2)
if isinstance(_错, SyntaxError) and str(_错) == "第 2 行：测试" and _错.lineno == 2:
    print("  %-16s OK" % "继承 SyntaxError")
else:
    坏 += 1
    print("  !! 语法错误 类不对：%r" % (_错,))

_源 = '核抛出 值错误("a"), 类型错误("b")\n'
_流 = io.StringIO()
_码, _ = 核.编译源码(_源, "<测>", None, _流)
_文 = _流.getvalue()
if _码 is None and "一次只能抛一个异常" in _文 and "Traceback" not in _文:
    print("  %-16s OK" % "编译源码友好报错")
else:
    坏 += 1
    print("  !! 转译错误没走友好通道：%r" % _文[:80])

print()
print("-- 中文库名找不到时，提示不能让人「import 同一个中文名」 --")
_缺 = ModuleNotFoundError("No module named '冒牌库'", name="冒牌库")
_线 = 核._模块找不到的线索(_缺)
if "拼错" in _线 and "import 冒牌库" not in _线:
    print("  %-16s OK" % "缺库提示")
else:
    坏 += 1
    print("  !! 缺库提示仍然指错方向：%r" % _线[:100])
# 已映射的中文名没装时，不能一边说「对应 numpy」一边说「不在 pypi映射 表里」
_缺已映射 = ModuleNotFoundError("No module named 'numpy'", name="核数值库")
_线已映射 = 核._模块找不到的线索(_缺已映射)
if ("对应的是 numpy" in _线已映射
        and "既不在 pypi映射 表里" not in _线已映射
        and "核 安装 核数值库 --pip" in _线已映射):
    print("  %-16s OK" % "已映射缺库提示")
else:
    坏 += 1
    print("  !! 已映射中文名的缺库提示自相矛盾：%r" % _线已映射[:160])

# NameError/UnboundLocalError 也有 traceback；不能因为 isinstance(NameError)
# 就跳过取出错行，否则「局部变量盖住内置函数」这条线索永远命中不了。
_内置源 = "核定义 f()：\n    核说(核整数())\n    核整数 = 1\nf()\n"
_内置异常 = None
try:
    exec(compile(核.转译(_内置源, "<测内置>"), "<测内置>", "exec"),
         {"__name__": "__main__"})
except Exception as _内置错:  # noqa: BLE001
    _内置异常 = _内置错
_内置线 = (核._覆盖内置的线索(_内置异常, _内置源)
           if _内置异常 is not None else "")
if "核整数" in _内置线 and "覆盖" in _内置线:
    print("  %-16s OK" % "覆盖内置线索")
else:
    坏 += 1
    print("  !! 局部变量覆盖内置名时没给出线索：%r" % _内置线[:120])

print()
print("=" * 60)
if 坏:
    print("发现 %d 处问题" % 坏)
    sys.exit(1)
print("内核病态输入全部正常")
