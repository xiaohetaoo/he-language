# -*- coding: utf-8 -*-
"""检查 PyPI 映射表：撞名、死链、说明缺失。

用法：python 测试/查PyPI映射.py
"""
import os
import subprocess
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

import 核  # noqa: E402

原输出 = sys.stdout          # 留个引用，下面查「import 有没有偷偷换掉它」

import pypi映射  # noqa: E402

核.准备输出()

问题 = []


def 检(条件, 说明文字):
    if 条件:
        print("  ok   %s" % 说明文字)
    else:
        问题.append(说明文字)
        print("  !!   %s" % 说明文字)


print("--- 与现有名字表不撞 ---")
撞名 = [k for k in pypi映射.pypi映射
        if k in 核.模块表 or k in 核.库成员表]
检(not 撞名, "没有和 模块表/库成员表 撞名（撞了会把用户变量顶掉）：%s" % (撞名 or "无"))

print("--- 说明齐全 ---")
缺 = sorted({英 for 英 in pypi映射.pypi映射.values()
             if 英 not in pypi映射.pypi说明})
检(not 缺, "每个包都有中文说明：%s" % (缺 or "无"))

print("--- 没有多个中文名指同一个包（除非有理由）---")
重 = {}
for 中, 英 in pypi映射.pypi映射.items():
    重.setdefault(英, []).append(中)
重复 = {k: v for k, v in 重.items() if len(v) > 1}
# 有意保留的别名不算问题 —— 用户的旧程序里可能写着这些名字，
# 删掉就等于把别人的程序弄坏。
别名白名单 = {
    "numpy": {"核矩阵库"},
    "pandas": {"核表格库"},
    "requests": {"核爬虫库"},
    "PIL": {"核图像处理库"},
}
真问题 = {k: v for k, v in 重复.items() if not (k in 别名白名单)}
检(not 真问题, "没有多余的别名：%s" % (真问题 or "无"))

print("--- 中文名本身合法（是合法标识符）---")
坏名 = [k for k in pypi映射.pypi映射 if not k.isidentifier()]
检(not 坏名, "中文名都是合法标识符：%s" % (坏名 or "无"))

print("--- 目标包在本机装没装（没装只提醒，不算错）---")
import importlib.util  # noqa: E402

未装 = []
for 中, 英 in sorted(pypi映射.pypi映射.items()):
    顶层 = 英.split(".")[0]
    if 顶层 in ("json", "datetime", "threading", "zipfile", "hashlib",
                "random", "logging", "argparse", "re", "tkinter",
                "urllib", "os", "sys", "math", "time"):
        continue                      # 标准库，不用装
    if importlib.util.find_spec(顶层) is None:
        未装.append((中, 英))
if 未装:
    print("  --   本机没装（不影响，仅提示）：%s"
          % "、".join("%s→%s" % x for x in 未装))
else:
    print("  ok   本机该装的都装了")

print("--- 映射表不能有副作用（尤其是别动 sys.stdout）---")
# 这张表会被 核.py 在「核导入 核XX库」时 import。以前它在模块顶层写了
#     sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
# 两个后果：
#   ① 引入一张**映射表**就改掉了全局 stdout（界面想接管输出会打架）
#   ② pythonw / PyInstaller --windowed 下 sys.stdout 是 None →
#      AttributeError → 被 import 处的 except 吞掉 → 整张表**静默失效**
检(sys.stdout is 原输出, "import 之后 sys.stdout 没被换掉")

# 模拟 pythonw：stdout / stderr 都是 None，映射仍然要能用
_代码 = (
    "import sys\n"
    "sys.stdout = None\n"
    "sys.stderr = None\n"
    "import 核\n"
    "r = 核._pypi英文('核数值库')\n"
    "sys.__stdout__.write('结果=%r\\n' % (r,))\n"
)
_p = subprocess.run([sys.executable, "-c", _代码], capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                    cwd=根目录, timeout=120)
检("结果='numpy'" in (_p.stdout or ""),
   "没有 stdout 时（pythonw）映射照样生效（%r）"
   % ((_p.stdout or "").strip()[:60]))

print("--- 标准库判定（决定「要不要 pip 装」）---")
# 判错的后果很具体：`核 安装 csv --pip` 会真的去 PyPI 找一个叫 csv 的包，
# 报「Could not find a version…」，用户以为是网络问题。
for 名, 应是 in (
    ("re", True), ("json", True), ("csv", True), ("sqlite3", True),
    ("statistics", True), ("urllib.request", True), ("os.path", True),
    ("tkinter", True), ("numpy", False), ("requests", False),
    ("scipy.stats", False), ("", False), ("PYTHON-DOCX", False),
):
    检(pypi映射.是标准库(名) is 应是,
       "是标准库(%r) = %r" % (名, 应是))
检(pypi映射.是标准库("yaml") is False, "是标准库('yaml') = False（PyYAML 要装）")

print("--- 安装名：导入名 → pip 的发行包名 ---")
# pip 认的是发行包名。照导入名装会装到废弃占位包（yaml），
# 或对子模块（scipy.stats）报「找不到版本」。
for 导入名, 应装 in (
    ("yaml", "PyYAML"), ("scipy.stats", "scipy"), ("pillow", "Pillow"),
    ("PIL", "Pillow"), ("PIL.Image", "Pillow"), ("yaml.safe", "PyYAML"),
    ("pillow.foo", "Pillow"), ("docx", "python-docx"),
    ("docx.table", "python-docx"), ("pptx", "python-pptx"),
    ("numpy", "numpy"), ("urllib.request", "urllib"),
    ("", ""),
):
    检(pypi映射.安装名(导入名) == 应装,
       "安装名(%r) = %r" % (导入名, 应装))
# 映射值是 Python 导入路径：带连字符的发行名（python-docx）不能直接 import
_坏路径 = [英 for 英 in set(pypi映射.pypi映射.values())
           if not all(部件.isidentifier() for 部件 in 英.split("."))]
检(not _坏路径, "所有映射值都是合法 Python 导入路径：%s" % (_坏路径 or "无"))
# 映射表里每个「要装」的条目都必须给出一个非空且不含 / 的发行名
for 中, 英 in sorted(pypi映射.pypi映射.items()):
    装 = pypi映射.安装名(英)
    检(bool(装) and "/" not in 装,
       "「%s」的 pip 发行名可用：%r" % (中, 装))


print("--- 映射能真的用（转译成正确的 import）---")
for 中, 英 in sorted(pypi映射.pypi映射.items()):
    译 = 核.转译("核导入 %s" % 中, "<测>")
    if ("import %s" % 英) not in 译:
        问题.append("映射没接进翻译器：%s → %r" % (中, 译))
        print("  !!   %s → %r（应该是 import %s）" % (中, 译, 英))
    else:
        print("  ok   %s → %s" % (中, 英))

检("import PIL" in 核.转译("核导入 核图像库\n", "<测>")
   and "import pillow" not in 核.转译("核导入 核图像库\n", "<测>"),
   "核图像库 翻译成真实可导入的 import PIL，而不是不存在的 import pillow")
# 安装成功后的提示必须给真实导入名（PIL/yaml），不能给发行名（Pillow/PyYAML）
import contextlib  # noqa: E402
import io  # noqa: E402
import 包管理器  # noqa: E402

_原装PyPI = 包管理器.装PyPI
try:
    包管理器.装PyPI = lambda *a, **k: (True, "已装好")
    for _中文, _应导入, _不应导入 in (
        ("核配置库", "yaml", "PyYAML"),
        ("核图像库", "PIL", "Pillow"),
        ("核字文档库", "docx", "python-docx"),
        ("核演示库", "pptx", "python-pptx"),
    ):
        _缓冲 = io.StringIO()
        with contextlib.redirect_stdout(_缓冲):
            _码 = 核.命令行(["安装", _中文, "--pip"])
        _输出 = _缓冲.getvalue()
        检(_码 == 0
           and ("import %s" % _应导入) in _输出
           and ("核导入 %s" % _中文) in _输出
           and ("import %s" % _不应导入) not in _输出,
           "安装 %s 后提示用 import %s 而不是发行名 %s" % (_中文, _应导入, _不应导入))
finally:
    包管理器.装PyPI = _原装PyPI

print()
if 问题:
    print("PyPI 映射：%d 处问题" % len(问题))
    sys.exit(1)
print("PyPI 映射全部正常")
