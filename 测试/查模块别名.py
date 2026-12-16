# -*- coding: utf-8 -*-
"""标准库中文别名的回归（任务 A）。

任务 A 的要求：
- 19 个标准库模块有中文名（`核正则库` → re 等）
- 别名唯一，不与 Python 关键字 / 内置名冲突（`自检对照表.py` 已有校验）
- 属性名保持英文（`正则库.findall`），不造第二套方法中文名
- 缺库时沿用现有中文提示逻辑

这条测试逐个 `核导入 X` 并**调一个真实函数** —— 只验证「译得出」
不够，还要验证「译出来的东西真能跑」。

同时断言英文名仍可用（`import re` 直接写也行），
否则等于把用户的退路堵了。

用法：python 测试/查模块别名.py
"""
import os
import subprocess
import sys
import tempfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

import 核  # noqa: E402
import 自检对照表 as 自检  # noqa: E402

问题 = []


def 检(条件, 说明, 详情=""):
    if 条件:
        print("  ok   %s" % 说明)
    else:
        问题.append(说明)
        print("  !!   %s%s" % (说明, ("  " + 详情) if 详情 else ""))


def 跑源码(源码):
    """把核语言源码转译 + 执行，返回 (输出, 错误)。"""
    缓冲 = []
    try:
        译 = 核.转译(源码, "<测>")
        代码 = compile(译, "<测>", "exec")
    except 核.语法错误 as e:
        return "", "语法错误：%s" % str(e).split("\n")[0]
    except SyntaxError as e:
        return "", "转译产物语法错：%s" % e
    import io
    from contextlib import redirect_stdout
    出 = io.StringIO()
    # **必须给 __builtins__** —— 否则 `import re` 执行了却不把 re 绑进
    # globals，后续 `re.findall` 就 NameError（这是 exec 的坑，
    # 不是核语言的问题：`核 运行` 真实程序完全正常）。
    # 和 核.执行代码 的做法保持一致。
    全局 = {"__name__": "__main__", "__builtins__": __builtins__}
    try:
        with redirect_stdout(出):
            exec(代码, 全局)
    except BaseException as e:  # noqa: BLE001
        return 出.getvalue(), "%s：%s" % (type(e).__name__, e)
    return 出.getvalue(), ""


# ===========================================================================
print("--- 一、模块表里都有哪些中文名 ---")
模块要测 = [
    # (中文名, 期望模块, 一句真能跑的话（**含 核导入**）, 期望输出)
    ("核正则库", "re",
     "核导入 核正则库\n核说(核长度(核正则库.核查找全部('a', 'banana')))", "3"),
    ("核集合库", "collections",
     "核导入 核集合库\n甲 = 核集合库.核计数器('aab')\n核说(甲['a'])", "2"),
    ("核迭代库", "itertools",
     "核导入 核迭代库\n核说(核长度(核列表(核迭代库.核排列([1, 2], 2))))", "2"),
    ("核函数库", "functools",
     "核导入 核函数库\n核定义 加(甲, 乙):\n    核返回 甲 + 乙\n"
     "加二 = 核函数库.核偏函数(加, 2)\n核说(加二(3))", "5"),
    # `date.today()` 是 **date 类**的实例方法，不是模块成员 ——
    # 模块里能直接写的是 `datetime.date`（类本身）。
    ("核日期库", "datetime",
     "核导入 核日期库\n核说(核日期库.核日期(2026, 12, 2).year)", "2026"),
    ("核小数库", "decimal",
     "核导入 核小数库\n核说(核小数库.核小数('1.1') + 核小数库.核小数('2.2'))",
     "3.3"),
    ("核统计库", "statistics",
     "核导入 核统计库\n核说(核统计库.核均值([1, 2, 3]))", "2"),
    ("核复制库", "copy",
     "核导入 核复制库\n甲 = [1, 2]\n乙 = 核复制库.核浅复制(甲)\n"
     "乙.核加入(3)\n核说(核长度(甲))", "2"),
    # 注意：`核捕获输出=True` —— 核语言没有「核真/核假」，
    # Python 的 True/False 直接能写（内置常量，转译器原样放过）。
    # 用 `.strip()` 去掉行尾换行，断言稳定（不同 shell 输出略有差异）
    ("核子进程库", "subprocess",
     "核导入 核子进程库\n"
     "结 = 核子进程库.核运行命令(['cmd','/c','echo','hi'], 核捕获输出=True)\n"
     "核说(结.stdout.decode().strip())", "hi"),
    ("核线程库", "threading",
     "核导入 核线程库\n锁 = 核线程库.核锁()\n核说(核类型(锁).__name__)", "lock"),
    ("核日志库", "logging",
     "核导入 核日志库\n核说(核长度(核日志库.核日志器('x').name))", "1"),
    ("核参数库", "argparse",
     "核导入 核参数库\n核说(核类型(核参数库.核参数解析器()).__name__)",
     "ArgumentParser"),
    ("核临时库", "tempfile",
     "核导入 核临时库\n核说(核长度(核临时库.核取临时目录()) > 0)", "True"),
    ("核通配库", "glob",
     "核导入 核通配库\n核说(核长度(核通配库.核通配匹配('不存在的*')))", "0"),
    # 模块名只在 `核导入` 那行和 `<模块>.<成员>` 的点号左边被翻译；
    # 当 `核类型(核文件库)` 的实参时它是裸名，不会被译（设计如此）。
    # 所以这里验**真能调一个模块函数**，不验「模块对象本身」。
    ("核文件库", "shutil",
     "核导入 核文件库\n核说(核长度(核文件库.核磁盘用量('.') ) > 0)", "True"),
    # `ZipFile` 是模块里的**类**，能用；但它的 write/extractall 是**实例方法**。
    ("核打包库", "zipfile",
     "核导入 核打包库\n核说(核类型(核打包库.核压缩包).__name__)", "type"),
    # `hashlib.sha256` 只收 **bytes**，不收 str —— 所以要 .encode()；
    # `hexdigest()` 是**哈希对象**的方法，不是模块成员 → 写英文。
    ("核哈希库", "hashlib",
     "核导入 核哈希库\n核说(核长度(核哈希库.核SHA256('abc'.encode()).hexdigest()))",
     "64"),
    ("核编码库", "base64",
     "核导入 核编码库\n核说(核编码库.核编码串('hi'.encode()).decode())", "aGk="),
    # `conn.cursor()` / `cur.execute()` / `cur.fetchall()` 都是**对象方法**，
    # 不是 sqlite3 模块的成员 → 走英文（这也是 Python 的常识）。
    # 模块里能直接写的是 `connect`。
    ("核数据库", "sqlite3",
     "核导入 核数据库\n连 = 核数据库.核连数据库(':memory:')\n"
     "游 = 连.cursor()\n游.execute('select 1')\n核说(游.fetchall())", "[(1,)]"),
    # `csv.reader` 是内置函数，不是 class —— 直接调它读一行。
    ("核表格库", "csv",
     "核导入 核表格库\n核说(核列表(核表格库.核读表格(['甲,乙', '1,2']))[1])",
     "['1', '2']"),
]

for 中, 英, 源, 期望 in 模块要测:
    检(核.模块表.get(中) == 英, "%s → %s（模块表登记）" % (中, 英),
       repr(核.模块表.get(中)))
    # 自检：用例源里必须有 核导入 —— 漏了就测不出真正的问题
    检("核导入" in 源, "%s 的用例含 核导入" % 中)
    出, 错 = 跑源码(源)
    检(not 错 and 出.strip() == 期望,
       "%s 能真跑（期望 %r）" % (中, 期望),
       "实际 %r 错误 %r" % (出.strip(), 错))

print("--- 二、省写（不带「核」前缀）也认 ---")
for 中, 省 in (("正则库", "核正则库"), ("集合库", "核集合库"),
                ("日期库", "核日期库"), ("哈希库", "核哈希库"),
                ("数据库", "核数据库")):
    检(核.模块表.get(中) == 核.模块表.get(省),
       "省写 %s 与 %s 同一个模块" % (中, 省),
       "%r vs %r" % (核.模块表.get(中), 核.模块表.get(省)))

print("--- 三、英文名仍可用 ---")
出, 错 = 跑源码("核导入 正则库\n核说(核长度(正则库.findall('a', 'banana')))")
检(not 错 and 出.strip() == "3", "英文属性名照用（正则库.findall）",
   "实际 %r 错误 %r" % (出.strip(), 错))
出, 错 = 跑源码("import re\n核说(核长度(re.findall('a', 'banana')))")
检(not 错 and 出.strip() == "3", "直接 import re 也行（用户退路）",
   "实际 %r 错误 %r" % (出.strip(), 错))
出, 错 = 跑源码("import 核数学库\n核说(核数学库.核正弦(0))")
检(not 错 and 出.strip() == "0.0", "英文 import 混写中文模块名与成员名",
   "实际 %r 错误 %r" % (出.strip(), 错))
出, 错 = 跑源码("from 核数学库 import 核余弦\n核说(核余弦(0))")
检(not 错 and 出.strip() == "1.0", "英文 from/import 混写中文模块名与成员名",
   "实际 %r 错误 %r" % (出.strip(), 错))

print("--- 四、别名唯一，不撞关键字 / 内置名 ---")
中文名们 = list(核.模块表.keys())
检(len(中文名们) == len(set(中文名们)), "中文名不重复")
撞内置 = [k for k in 中文名们 if k in 核.英文内置]
检(not 撞内置, "不撞 Python 内置名", repr(撞内置))
撞关键 = [k for k in 中文名们 if k in 核.英文关键词]
检(not 撞关键, "不撞 Python 关键字", repr(撞关键))
# 英文值：同一模块允许两种写法，不同模块不许撞
按英 = {}
for 中, 英 in 核.模块表.items():
    按英.setdefault(英, set()).add(中)
坏 = {k: v for k, v in 按英.items() if len(v) > 2}
检(not 坏, "同一个英文名最多两种写法（全称+省写）", repr(坏))

print("--- 五、自检对照表 仍通过 ---")
r = subprocess.run([sys.executable, os.path.join(根目录, "测试", "自检对照表.py")],
                   capture_output=True, text=True, encoding="utf-8",
                   errors="replace", cwd=根目录, timeout=300)
检(r.returncode == 0, "自检对照表 通过", (r.stderr or "")[-200:])

print("--- 六、模块分组覆盖完整 ---")
分组 = getattr(核, "模块分组", {})
未分组 = [k for k in 中文名们 if k not in 分组]
检(not 未分组, "每个模块都有分组", repr(未分组[:6]))
鬼 = [k for k in 分组 if k not in 核.模块表]
检(not 鬼, "分组里没有不存在的名字", repr(鬼[:6]))
组名们 = set(分组.values())
允许 = set(getattr(核, "模块分组顺序", ()))
检(组名们 <= 允许, "分组名都在顺序表里", repr(组名们 - 允许))

print("--- 七、缺库时给中文提示 ---")
出, 错 = 跑源码("核导入 不存在的库xyz")
检("找不到" in 错 or "没装" in 错 or "ModuleNotFound" in 错,
   "缺库时错误信息可读", repr(错[:80]))

print()
if 问题:
    print("模块别名：%d 处问题" % len(问题))
    for 一 in 问题:
        print("   -", 一)
    sys.exit(1)
print("模块别名全部正常")
