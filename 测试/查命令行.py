# -*- coding: utf-8 -*-
"""命令行入口：路径不对时要给中文提示，不能甩英文 traceback。

实测过的问题：
  · 核 检查 不存在.xht  /  核 转译 不存在.xht
      → FileNotFoundError 的英文 traceback（运行 有中文提示，检查/转译没有）
  · 核 运行 例子（给的是目录）
      → PermissionError 的英文 traceback（三个入口都没拦目录）
  · 核 工坊 曾打开 tkinter 旧版（冻结在 0.0.6）；现在应指向 Qt 版

用法：python 测试/查命令行.py
"""

import os
import subprocess
import sys
import tempfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
内核脚本 = os.path.join(根目录, "核.py")

问题 = []


def 跑(*参数, 目录=None):
    结果 = subprocess.run(
        [sys.executable, 内核脚本, *参数],
        capture_output=True,
        cwd=目录 or 根目录,
        env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
        timeout=120,
    )
    return (
        结果.returncode,
        (结果.stdout or b"").decode("utf-8", "replace"),
        (结果.stderr or b"").decode("utf-8", "replace"),
    )


def 检(说明, 条件, 详情=""):
    if 条件:
        print("  OK  %s" % 说明)
    else:
        问题.append(说明)
        print("  !! %s" % 说明)
        if 详情:
            print("        %s" % 详情)


def 不该有英文堆栈(文本):
    return (
        "Traceback (most recent call last)" not in 文本
        and "FileNotFoundError" not in 文本
        and "PermissionError" not in 文本
        and "IsADirectoryError" not in 文本
    )


临时 = tempfile.mkdtemp(prefix="核命令行_")
缺失 = os.path.join(临时, "不存在.xht")

print("== 一、路径不存在 ==")
for 命令 in ("检查", "转译", "运行"):
    码, 出, 错 = 跑(命令, 缺失)
    检(
        "核 %s 不存在的文件：返回 2 且无英文堆栈" % 命令,
        码 == 2 and 不该有英文堆栈(出 + 错),
        "码=%r 出=%r 错=%r" % (码, 出, 错),
    )
    检(
        "核 %s 给中文提示" % 命令,
        "找不到文件" in (出 + 错),
        "出=%r 错=%r" % (出, 错),
    )

print("== 二、给的是目录 ==")
目录 = os.path.join(根目录, "例子")
for 命令 in ("检查", "转译", "运行"):
    码, 出, 错 = 跑(命令, 目录)
    检(
        "核 %s 传目录：返回 2、无英文堆栈、提示是目录" % 命令,
        码 == 2 and 不该有英文堆栈(出 + 错) and "目录" in (出 + 错),
        "码=%r 出=%r 错=%r" % (码, 出, 错),
    )

# 直接当命令写的时候也不能甩 traceback
码, 出, 错 = 跑(目录)
检(
    "核 目录：返回 2 且提示是目录",
    码 == 2 and "目录" in (出 + 错) and 不该有英文堆栈(出 + 错),
    "码=%r 出=%r 错=%r" % (码, 出, 错),
)

print("== 三、正常路径不受影响 ==")
样例 = os.path.join(根目录, "例子", "01_你好.xht")
码, 出, 错 = 跑("检查", 样例)
检("核 检查 正常文件通过", 码 == 0 and "检查通过" in 出, "码=%r 出=%r 错=%r" % (码, 出, 错))
码, 出, 错 = 跑("转译", 样例)
检("核 转译 正常文件有输出", 码 == 0 and "print" in 出, "码=%r 出=%r" % (码, 出))
码, 出, 错 = 跑("运行", 样例)
检("核 运行 正常文件返回 0", 码 == 0, "码=%r 出=%r 错=%r" % (码, 出, 错))

# Windows 上扩展名常被写成 .XHT：命令行入口要按小写比较，
# 否则一个不存在的 .XHT 会掉进「不认识的命令」而不是「找不到文件」。
大写缺失 = os.path.join(临时, "缺失.XHT")
码, 出, 错 = 跑(大写缺失)
检(
    "大写 .XHT 缺失时按源文件处理",
    码 == 2 and "找不到文件" in (出 + 错) and "不认识的命令" not in (出 + 错),
    "码=%r 出=%r 错=%r" % (码, 出, 错),
)

# 转译写出到不存在的目录
码, 出, 错 = 跑("转译", 样例, "-o", os.path.join(临时, "没有这个目录", "a.py"))
检(
    "核 转译 -o 写不出去时给中文提示",
    码 == 2 and "写不出文件" in (出 + 错) and 不该有英文堆栈(出 + 错),
    "码=%r 出=%r 错=%r" % (码, 出, 错),
)
# 输出目标是已存在的文件夹：先说清楚，而不是写一个同级 .tmp 再报
# 含糊的「写不出文件」。
目录输出 = os.path.join(临时, "输出其实是目录")
os.makedirs(目录输出)
码, 出, 错 = 跑("转译", 样例, "-o", 目录输出)
检(
    "核 转译 -o 目标是文件夹时明确拒绝",
    码 == 2 and "文件夹" in (出 + 错) and 不该有英文堆栈(出 + 错),
    "码=%r 出=%r 错=%r" % (码, 出, 错),
)
# 输出名以点/空格结尾：Windows 会悄悄吃掉，实际文件名和用户写的不一致。
_尾点 = os.path.join(临时, "输出结尾有点.")
码, 出, 错 = 跑("转译", 样例, "-o", _尾点)
检(
    "核 转译 -o 拒绝尾随点",
    码 == 2 and "结尾" in (出 + 错) and 不该有英文堆栈(出 + 错),
    "码=%r 出=%r 错=%r" % (码, 出, 错),
)
检(not os.path.exists(_尾点), "没有真的写出名字对不上的文件")
# 转译产物是 Python：不能悄悄写到另一个 .xht 上，把核语言源码盖掉。
_另一个核 = os.path.join(临时, "另一个核语言文件.xht")
码, 出, 错 = 跑("转译", 样例, "-o", _另一个核)
检(
    "核 转译 -o 拒绝 .xht 输出",
    码 == 2 and ".xht" in (出 + 错) and "不能" in (出 + 错)
    and 不该有英文堆栈(出 + 错),
    "码=%r 出=%r 错=%r" % (码, 出, 错),
)
检(not os.path.exists(_另一个核), "没有把 Python 写进另一个 .xht")

print("== 四、核 工坊 指向 Qt 版 ==")
# 不能真的打开界面（测试环境没有显示器），只查入口分支指向哪个模块。
with open(内核脚本, encoding="utf-8") as f:
    源码 = f.read()
检("工坊 分支 import 核工坊Qt", "import 核工坊Qt" in 源码)
检("保留了 tkinter 旧版后门 工坊旧", "工坊旧" in 源码)
# import 核工坊Qt 失败时要退到旧版并说清楚原因
检("退到旧版时会说明原因", "改用 tkinter 旧界面" in 源码)

码, 出, 错 = 跑("帮助")
检("帮助里写的是 Qt 版工坊", "核 工坊" in 出 and "Qt 版" in 出, "出=%r" % 出[:200])
检("帮助里列出了工坊旧", "工坊旧" in 出)
# 帮助必须写全「安装」实际支持的选项：--版本 / --索引 在 0.3.2 之前
# 只存在于代码里，用户从帮助上完全看不出能指定版本或换索引。
检("帮助里写了 --版本", "--版本" in 出, "出=%r" % 出[:400])
检("帮助里写了 --索引", "--索引" in 出, "出=%r" % 出[:400])

print()
print("== 交互模式 ==")
# 回归：编译用的是 "exec"，敲表达式没有任何回显 ——
# `1 + 1`、`甲`、`核长度("abc")` 全都不打印，看着像解释器卡死。
# 改成 "single"（Python 自带 REPL 那条路）后按值回显。
def 交互(脚本, 目录):
    结果 = subprocess.run(
        [sys.executable, 内核脚本],
        input=脚本.encode("utf-8"),
        capture_output=True,
        cwd=目录,
        env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
        timeout=60,
    )
    return (
        结果.returncode,
        (结果.stdout or b"").decode("utf-8", "replace").replace("\r\n", "\n"),
        (结果.stderr or b"").decode("utf-8", "replace"),
    )


_目录 = tempfile.mkdtemp(prefix="核交互回归_")
码, 出, 错 = 交互('1 + 1\n甲 = 5\n甲\n核长度("abc")\n核退出\n', _目录)
检("表达式按值回显",
   码 == 0 and "核> 2" in 出 and "核> 5" in 出 and "核> 3" in 出,
   "出=%r" % 出[:200])
# **别数全文的 "5"** —— 版本号（如 0.3.5）里就有一个，会让断言
# 随版本号变化而假失败。只看交互提示行里的回显。
_行们 = [l for l in 出.split("\n") if l.startswith("核> ")]
_回显 = [l[3:].strip() for l in _行们 if l[3:].strip()]
# 期望：1+1 → 2 / 甲（表达式）→ 5 / 核长度 → 3
#      而 `甲 = 5` 是赋值，**不该**产生一行
检("5" in _回显 and _回显.count("5") == 1,
   "赋值不回显（只在表达式那一行出现一次 5）",
   "回显行=%r 全出=%r" % (_回显, 出[:200]))
码, 出, 错 = 交互("核定义 f():\n    核返回 7\n\n核说(f())\n核退出\n", _目录)
检("空行结束复合语句，随后能调用", 码 == 0 and "7" in 出, "出=%r" % 出[:200])
码, 出, 错 = 交互('1/0\n核说("还活着")\n核退出\n', _目录)
检("运行出错后会话继续", "还活着" in 出 and "除数不能为 0" in 错)
检("完全正常的会话不留空清单",
   not os.path.exists(os.path.join(_目录, "未定义.txt")),
   "目录=%r" % os.listdir(_目录))
码, 出, 错 = 交互('核正弦 = 5\n核说(核正弦)\n核退出\n', _目录)
检("交互模式跨行覆盖内置名",
   码 == 0 and "5" in 出 and "NameError" not in 错,
   "出=%r 错=%r" % (出[:120], 错[:120]))

# 写完一段定义不空行、直接写下一句：Python 的 "single" 编译模式一次只收
# 一条语句，整段会报 invalid syntax 且错误行指向下一句 —— 用户看到「明明
# 写对了的代码说语法错」。现在会自动把能编译的前段先执行掉。
码, 出, 错 = 交互(
    '核用 甲 核在 核数列(2):\n    核说(甲)\n核说("结束")\n核退出\n', _目录)
检("交互模式：块写完不空行，下一句照样执行",
   码 == 0 and "0" in 出 and "1" in 出 and "结束" in 出 and "语法错误" not in 出,
   "出=%r" % 出[:200])
码, 出, 错 = 交互('核若 1 > 0:\n    核说("大")\n核说("尾")\n核退出\n', _目录)
检("交互模式：核若 块后紧接一句",
   码 == 0 and "大" in 出 and "尾" in 出 and "语法错误" not in 出,
   "出=%r" % 出[:200])
# 真语法错误仍要报，不能被「切分」机制悄悄吞掉一半
码, 出, 错 = 交互('核说((1)\n核退出\n', _目录)
检("交互模式：真语法错误仍然报出来",
   "语法错误" in 出 or "语法错误" in 错, "出=%r 错=%r" % (出[:120], 错[:120]))

# 不认识的选项会被当成包名一路传给 pip：`核 安装 --index-url=… --pip`
# 会真的让 pip 换一个索引源，而回显看起来只是「装了个包」。
码, 出, 错 = 跑("安装", "--index-url=http://example.invalid/simple", "--pip")
检("包名以 - 开头被拦下（选项注入）", 码 == 2 and "不能以 - 开头" in 错,
   "码=%d 错=%r" % (码, 错[:160]))
检("拦截提示里写了已知选项", "--pip" in 错 and "--索引" in 错, "错=%r" % 错[:200])

# 包名**后面**的未知选项也必须报错：以前 `核 安装 某包 --pipx`
# 会静默忽略 --pipx，按 .xht 包去索引里装，用户以为走的是 pip。
码, 出, 错 = 跑("安装", "某包", "--pipx")
检("包名后的未知选项被拦下", 码 == 2 and "不认识的选项" in 错,
   "码=%d 错=%r" % (码, 错[:200]))

# 卸载的未知选项同样不能静默忽略：`--pi` 打错会去卸本地包。
码, 出, 错 = 跑("卸载", "某包", "--pi")
检("卸载的未知选项被拦下", 码 == 2 and "不认识的选项" in 错,
   "码=%d 错=%r" % (码, 错[:200]))

print()
print("-- 把二进制文件当成源码时，要说「不是文本文件」 --")
# 纯 ASCII 控制字节的 exe/png 头部在 UTF-8 下能解码，以前会被当源码
# 逐字符转译，报一堆看不清的「invalid character」。
_二进制 = os.path.join(临时, "假exe.bin")
with open(_二进制, "wb") as f:
    f.write(bytes(range(256)) * 2)
for 子命令 in ("运行", "检查", "转译"):
    _码, _出, _错 = 跑(子命令, _二进制, 目录=临时)
    if _码 != 2 or "不是文本文件" not in (_出 + _错):
        问题.append("%s 二进制文件没有给「不是文本文件」：rc=%d" % (子命令, _码))

print()
print("-- 没有行号的语法错误不能写「第 0 行」 --")
from io import StringIO  # noqa: E402
sys.path.insert(0, 根目录)
import 核  # noqa: E402
_缓冲 = StringIO()
核._显示核语法错误("核说(1)\n", 核.语法错误("测试用错误"), "测试.xht", _缓冲)
_文本 = _缓冲.getvalue()
检("没有行号时不写第 0 行", "第 0 行" not in _文本, "输出=%r" % _文本[:120])
检("没有行号时仍给原因", "测试用错误" in _文本, "输出=%r" % _文本[:160])
_缓冲2 = StringIO()
核.显示语法错误("核说(1)\n", "print(1)\n", SyntaxError("测试用错误"), "测试.xht", _缓冲2)
检("普通 SyntaxError 无行号时也不写第 0 行",
   "第 0 行" not in _缓冲2.getvalue(), "输出=%r" % _缓冲2.getvalue()[:120])

print()
print("=" * 62)
if 问题:
    print("发现 %d 处命令行问题：" % len(问题))
    for 项 in 问题:
        print("  · %s" % 项)
    sys.exit(1)
print("命令行入口全部正常（中文提示、不甩堆栈）")
