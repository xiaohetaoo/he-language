# -*- coding: utf-8 -*-
"""`核 格式化`（任务 D，保守版）的回归。

只做**安全变换**：
1. 行尾空白清除
2. 行首 Tab → 4 空格（字符串/注释内不动）
3. `=` / 比较运算符两侧补空格
4. 文件末尾补一个换行

**不做**：换行重排、引号风格统一。

关键验收：
- 五类样本：已规范 / 待规范 / 含字符串假阳性 / CRLF / BOM
- **幂等**：跑两次结果相同
- 字符串、f-string、注释、多行字符串都不能被误改

用法：python 测试/查格式化.py
"""
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

import 格式化  # noqa: E402
import 核  # noqa: E402

问题 = []


def 检(条件, 说明, 详情=""):
    if 条件:
        print("  ok   %s" % 说明)
    else:
        问题.append(说明)
        print("  !!   %s%s" % (说明, ("  " + 详情) if 详情 else ""))


def 格(源):
    return 格式化.格式化(源).新文


# ===========================================================================
print("--- 一、已规范的样本：一个字都不改 ---")
已规范 = [
    "甲 = 1\n",
    "核说(\"你好\")\n",
    "核定义 f(甲):\n    核返回 甲 + 1\n",
    "核若 甲 > 1:\n    核说(1)\n核否则:\n    核说(2)\n",
    "# 只有注释\n",
    "甲 = [1, 2, 3]\n",
]
for i, 样 in enumerate(已规范, 1):
    检(格(样) == 样, "已规范样本 %d 原样返回" % i, repr(格(样)))

print("--- 二、待规范的样本 ---")
检(格("甲=1\n") == "甲 = 1\n", "`甲=1` → `甲 = 1`", repr(格("甲=1\n")))
检(格("甲 = 1   \n") == "甲 = 1\n", "行尾空白清除", repr(格("甲 = 1   \n")))
检(格("核若 甲==1:\n    核说(1)\n") == "核若 甲 == 1:\n    核说(1)\n",
   "`==` 两侧补空格且不被拆开", repr(格("核若 甲==1:\n    核说(1)\n")))
检(格("甲=1") == "甲 = 1\n", "末尾补换行", repr(格("甲=1")))
检(格("\t核说(1)\n") == "    核说(1)\n", "行首 Tab → 4 空格",
   repr(格("\t核说(1)\n")))
检(格("核若 甲<1:\n    核说(1)\n") == "核若 甲 < 1:\n    核说(1)\n",
   "`<` 两侧补空格")
检(格("核若 甲>=1:\n    核说(1)\n") == "核若 甲 >= 1:\n    核说(1)\n",
   "`>=` 两侧补空格")

print("--- 三、字符串 / 注释里不能动（假阳性）---")
检(格('核说("a=b")\n') == '核说("a=b")\n',
   "字符串里的 `=` 不加空格", repr(格('核说("a=b")\n')))
检(格('核说("x\\ty")\n') == '核说("x\\ty")\n',
   "字符串里的 \\t 不动")
检(格('核说("a b  c")\n') == '核说("a b  c")\n',
   "字符串里的连续空格不动")
检(格('# 甲=1   \n') == '# 甲=1\n',
   "注释里的 `=` 不加空格，但行尾空白要清", repr(格('# 甲=1   \n')))
检(格('核说(核"值是{甲=1}")\n') == '核说(核"值是{甲=1}")\n',
   "f-string 字段里的 `=` 不动", repr(格('核说(核"值是{甲=1}")\n')))

print("--- 四、多行字符串整体保护 ---")
三引号 = '甲 = """第一行   \n第二行  a=b   \n"""\n'
检(格(三引号) == 三引号, "三引号字符串内容一个字不改", repr(格(三引号)))
# 三引号之后的代码要正常格式化
混合 = '甲 = """内容   \n"""\n乙=2\n'
检("乙 = 2" in 格(混合), "三引号之后的代码仍被格式化", repr(格(混合)))

print("--- 五、CRLF / BOM ---")
# CRLF：转成 LF 是格式化的正常行为（内部一律 LF，见 写源码文件）
检(格("甲=1\r\n") == "甲 = 1\n", "CRLF 被规整成 LF", repr(格("甲=1\r\n")))
# BOM：格式化不该碰 BOM（那是读写层的事）
检(格("\ufeff甲 = 1\n").endswith("甲 = 1\n"), "BOM 不影响后面的内容")
检("\ufeff" in 格("\ufeff甲 = 1\n"), "BOM 被原样保留（不擅自去掉）",
   repr(格("\ufeff甲 = 1\n")))

print("--- 六、幂等：跑两次结果相同 ---")
样本们 = [
    "甲=1\n",
    "甲 = 1   \n",
    "\t核说(1)\n",
    '核说("a=b")   \n',
    '甲 = """x   \ny   \n"""\n乙=2\n',
    "核若 甲==1:\n    核说(1)\n",
    "甲=1",
]
for i, 样 in enumerate(样本们, 1):
    一 = 格(样)
    二 = 格(一)
    检(一 == 二, "样本 %d 幂等" % i, "第一次 %r 第二次 %r" % (一, 二))

print("--- 七、格式化后程序行为不变 ---")
import io  # noqa: E402
from contextlib import redirect_stdout  # noqa: E402


def 跑(源):
    译 = 核.转译(源, "<测>")
    出 = io.StringIO()
    with redirect_stdout(出):
        exec(compile(译, "<测>", "exec"),
             {"__name__": "__main__", "__builtins__": __builtins__})
    return 出.getvalue()


for 样 in ('甲=1\n核说(甲)\n',
           '核说("a=b")\n',
           '核定义 f():\n\t核说(1)\nf()\n',
           '核说("x\\ty")\n'):
    原 = 跑(样)
    后 = 跑(格(样))
    检(原 == 后, "格式化前后输出一致：%r" % 样.strip(),
       "原 %r 后 %r" % (原, 后))

print("--- 八、--检查 模式只报告不改写 ---")
有, 得 = 格式化.检查("甲=1\n")
检(有, "有差异时 检查 返回 True")
检(得.有改动, "结果里标了有改动")
检(得.改动们, "列出了改动项", repr(得.改动们[:3]))
有2, _ = 格式化.检查("甲 = 1\n")
检(not 有2, "已规范时 检查 返回 False")
检("没有需要格式化" in 格式化.格式化("甲 = 1\n").摘要(),
   "摘要说「没有需要格式化的地方」")

print("--- 九、边界：空文件 / 只有空白 ---")
检(格("") == "", "空文件原样返回", repr(格("")))
检(格("\n") == "\n", "只有一个换行原样返回", repr(格("\n")))
检(格("   \n") == "\n", "纯空白行被清空", repr(格("   \n")))

print("--- 十、不动转义引号 ---")
检(格('核说("含\\"引号\\"")\n') == '核说("含\\"引号\\"")\n',
   "转义引号不被误判成字符串结束", repr(格('核说("含\\"引号\\"")\n')))

print("--- 十一、命令行 核 格式化 ---")
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

环境 = dict(os.environ, PYTHONIOENCODING="utf-8")
目录 = tempfile.mkdtemp(prefix="格式化_")
路径 = os.path.join(目录, "测.xht")
with open(路径, "w", encoding="utf-8", newline="") as f:
    f.write("甲=1   \n核说(甲)")

核脚本 = os.path.join(根目录, "核.py")


def 跑命令(*参数):
    return subprocess.run(
        [sys.executable, 核脚本] + list(参数),
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", env=环境, cwd=根目录, timeout=180)


# --检查：报差异，退出码 1，文件不动
r = 跑命令("格式化", 路径, "--检查")
检(r.returncode == 1, "--检查 有差异时退出码 1", "实际 %d" % r.returncode)
检("需要格式化" in (r.stdout or ""), "--检查 报了需要格式化",
   repr((r.stdout or "")[:80]))
with open(路径, encoding="utf-8") as f:
    原文 = f.read()
检("甲=1" in 原文, "--检查 没改文件", repr(原文))

# 实际格式化：退出码 0，文件被改
r = 跑命令("格式化", 路径)
检(r.returncode == 0, "格式化 成功退出码 0", "实际 %d" % r.returncode)
with open(路径, encoding="utf-8") as f:
    改后 = f.read()
检(改后 == "甲 = 1\n核说(甲)\n", "改后内容正确", repr(改后))

# 再检查：无差异，退出码 0
r = 跑命令("格式化", 路径, "--检查")
检(r.returncode == 0, "格式化后 --检查 退出码 0", "实际 %d" % r.returncode)

# 格式化后的文件还能跑
r = 跑命令("运行", 路径)
检(r.returncode == 0 and "1" in (r.stdout or ""),
   "格式化后仍能运行", repr((r.stdout or "")[:40]))

# 非 .xht 文件被跳过（不去动别人的文件）
他人 = os.path.join(目录, "别人的.py")
with open(他人, "w", encoding="utf-8", newline="") as f:
    f.write("x=1\n")
跑命令("格式化", 他人)
with open(他人, encoding="utf-8") as f:
    他人文 = f.read()
检(他人文 == "x=1\n", "非 .xht 文件不被改动", repr(他人文))

shutil.rmtree(目录, ignore_errors=True)

print()
if 问题:
    print("格式化：%d 处问题" % len(问题))
    for 一 in 问题:
        print("   -", 一)
    sys.exit(1)
print("格式化全部正常")
