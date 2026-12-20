# -*- coding: utf-8 -*-
"""PyPI 库的中文名映射。

核语言叫 `核导入 核数值库`，背后是 `import numpy`。
这张表把「中文名 → PyPI 包名」连起来，让核语言也能用 pip 生态。

为什么要这张表
------------
Python 库本身没有中文名，核语言要能用它们就得有个映射。
但这张表**只能覆盖常用包** —— numpy 有 200 多个函数，不可能每个都给中文名。
所以设计成**只映射模块名**：模块名映射了，模块里的成员仍然写英文
（`核数值库.array([1,2])`）。成员要给中文名得另开一张更大的表，
而那张表会永远追不上上游。

表里都是**模块**（不是类/函数），因为 `核导入` 只在模块位置有意义。

怎么加一条
----------
1. 在 `pypi映射` 里加一条 `"核数值库": "numpy"`
2. 在 `pypi说明` 里写一句中文说明（会出现在 `核 帮助` 和错误提示里）
3. 运行 `python 测试/查PyPI映射.py` —— 它会检查：
   - 有没有和 `模块表` / `库成员表` 撞名（撞了会把用户的变量名顶掉）
   - 目标包在**本机**装没装（没装只提醒，不算错 —— CI 上没装是正常的）
   - 有没有漏写说明

改名要小心
----------
这张表里的中文名是**公开契约**：用户写了 `核导入 核数值库`，
改了就等于把别人的程序弄坏。要废弃一个名字应该保留它、指向新名字。
"""
import sys
from 异常边界 import 可恢复异常


def 准备控制台():
    """把标准输出/错误切到 UTF-8。**只在作为脚本直接运行时调用。**

    以前这三行写在模块顶层：

        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

    它有两个毛病，第二个是致命的：

    ① 导入一张**映射表**顺手改掉全局 `sys.stdout` —— 调用方（比如界面
       把输出重定向到日志窗口）再想接管输出就打架。
    ② `pythonw.exe` / PyInstaller `--windowed` 下 `sys.stdout` 是 **None**，
       `sys.stdout.buffer` 直接抛 AttributeError → 被 `核.py` 的
       `_pypi英文` 的 `except` 吞掉 → **整张中文别名表静默失效**：
       同一条 `核导入 核数值库`，命令行里正常，界面上报
       ModuleNotFoundError，而两边都没有任何报错线索。

    现在用 `reconfigure`（不换对象，只改编码），并且容忍 None / 没有
    `reconfigure` 的流（被重定向到自定义对象时）。
    """
    for 流 in (sys.stdout, sys.stderr):
        try:
            if 流 is None or not hasattr(流, "reconfigure"):
                continue
            if 流.isatty():
                流.reconfigure(errors="replace")
            else:
                流.reconfigure(encoding="utf-8", errors="replace")
        except 可恢复异常:  # noqa: BLE001 - 输出编码修不好也不该影响功能
            pass

#: 中文名 → PyPI 包名。只放**常用**的，别贪多。
pypi映射 = {
    # —— 数值 / 科学计算 ——
    "核数值库": "numpy",
    "核矩阵库": "numpy",          # numpy.matrix 已经不推荐了，但老代码会用
    "核科学库": "scipy",
    "核绘图库": "matplotlib",
    "核符号库": "sympy",
    # **标准库不放这张表**：datetime / hashlib / logging / re 这些都是
    # 标准库，进 `模块表` 就够了。pypi映射 只管「要 pip 装」的第三方包。
    # 放这里会让 `核 安装 核日期库 --pip` 去 PyPI 找一个叫 datetime 的包。

    # `核统计库` / `核表格库` 让给**标准库**（statistics / csv）——
    # 那两个不用装，而且普通用户直觉上就是它们。见文件末尾的说明。
    "核统计分布库": "scipy.stats",   # scipy 的子模块，不是独立包
    "核数据框库": "pandas",
    # —— 网络 ——
    "核请求库": "requests",
    "核爬虫库": "requests",
    "核异步库": "aiohttp",
    "核网页库": "urllib.request",  # 标准库，已经在 模块表 里
    "核网速库": "httpx",
    # —— 文件 / 格式 ——
    "核表格文件库": "openpyxl",    # .xlsx
    "核字文档库": "docx",         # .docx；pip 发行名 python-docx
    "核演示库": "pptx",           # .pptx；pip 发行名 python-pptx
    "核文档库": "pypdf",
    "核图像库": "PIL",
    "核图像处理库": "PIL",
    "核配置库": "yaml",
    "核编解码库": "json",
    # —— 工具 / 其它 ——
    "核定时器库": "threading",
    "核压缩库": "zipfile",
    "核随机数库": "random",
    "核命令行解析库": "argparse",
    "核界面库": "tkinter",
    "核绘图界面库": "PySide6",
}

#: 每个包的中文说明。会出现在「核 帮助」和错误提示里。
pypi说明 = {
    "numpy": "数值计算：数组、矩阵、向量运算（SciPy 和 pandas 都建立在它之上）",
    "scipy": "科学计算：优化、积分、插值、统计、信号处理",
    "matplotlib": "画图：折线图、柱状图、散点图，也能存成 PNG",
    "sympy": "符号数学：化简、求导、方程求解（结果是公式不是数字）",
    "scipy.stats": "统计分布：均值方差、正态检验、抽样",
    "pandas": "表格数据：读 CSV/Excel、分组聚合、时间序列",
    "requests": "发 HTTP 请求：抓网页、调 API（比标准库 urllib 好用得多）",
    "aiohttp": "异步 HTTP：asyncio 风格的请求和网页服务",
    "urllib.request": "标准库的 HTTP 客户端（不需要额外安装）",
    "httpx": "HTTP 客户端：同步异步都支持，接口比 requests 更现代",
    "openpyxl": "读写 .xlsx 表格文件",
    "docx": "读写 .docx Word 文档（pip 发行名 python-docx）",
    "pptx": "读写 .pptx 演示文稿（pip 发行名 python-pptx）",
    "pypdf": "读写 PDF：合并、拆分、提取文字",
    "PIL": "图像处理：缩放、裁剪、格式转换",
    "yaml": "读写 YAML 配置（比 JSON 更适合人写）",
    "json": "标准库的 JSON 解析（不需要额外安装）",
    "datetime": "标准库的日期时间（不需要额外安装）",
    "threading": "标准库的线程（不需要额外安装）",
    "zipfile": "标准库的 zip 压缩包读写（不需要额外安装）",
    "hashlib": "标准库的哈希（md5/sha256）（不需要额外安装）",
    "random": "标准库的随机数（不需要额外安装）",
    "logging": "标准库的日志（不需要额外安装）",
    "argparse": "标准库的命令行参数解析（不需要额外安装）",
    "re": "标准库的正则表达式（不需要额外安装）",
    "tkinter": "标准库自带的图形界面（不需要额外安装）",
    "PySide6": "Qt 图形界面（核工坊自己就是用它写的）",
}


def 英文名(中文名):
    """中文名 → 英文名。认不出来就返回 None（调用方原样保留）。"""
    return pypi映射.get(中文名)


#: 英文**导入名** → pip 要装的**发行包名**（Dist-Name）。
#:
#: 为什么需要单独一张：`pip install` 认的是发行包名，`import` 认的是导入名，
#: 两者经常不一样 —— 这张表里的三条就是实测会踩的：
#:   · `import yaml` 的发行包叫 **PyYAML**；PyPI 上确实有个叫 `yaml` 的包，
#:     但它是早已废弃的占位包，装上去 import 仍然失败。
#:   · `import PIL` 的发行包叫 **Pillow**（`pip install pillow`；
#:     Pillow 只提供 `PIL` 顶层包，没有可导入的 `pillow` 模块，
#:     所以 `核图像库` 必须映射到 `PIL` 而不是 `pillow`）。
#:   · 小写 `pillow` 仍作为导入名到发行名的兼容输入保留在 `pip包名` 里，
#:     因为拿到发行名/旧写法的调用方可能直接传给 `安装名`。
#:   · `核统计分布库` 映射到 `scipy.stats`，那是**子模块**，没有同名的发行包，
#:     要装的是 `scipy`。
#: 映射里没有的走默认：取第一段（`scipy.stats` → `scipy`）。
pip包名 = {
    "yaml": "PyYAML",
    "pillow": "Pillow",
    "PIL": "Pillow",
    "docx": "python-docx",
    "pptx": "python-pptx",
}


def 安装名(英文名):
    """英文导入名 → pip 的发行包名（装/卸都用它）。

    `核 安装 核配置库 --pip` 以前把导入名 `yaml` 直接丢给 pip，
    装的是 PyPI 上那个废弃占位包 —— 装完 `import yaml` 依旧失败，
    用户看到的是「装成功了但用不了」。现在统一换成 PyYAML。
    """
    名 = (英文名 or "").strip()
    if not 名:
        return 名
    if 名 in pip包名:
        return pip包名[名]
    顶层 = 名.split(".")[0]
    if 顶层 in pip包名:
        return pip包名[顶层]
    return 顶层


def 说明(英文名):
    """英文包名 → 中文说明。"""
    return pypi说明.get(英文名, "")


#: 3.10 以下没有 `sys.stdlib_module_names`，用这张手写表兜底
#: （只列本表里出现过的标准库包，够用就行，不求全）。
_标准库兜底 = frozenset((
    "json", "datetime", "threading", "zipfile", "hashlib",
    "random", "logging", "argparse", "re", "tkinter",
    "urllib", "os", "sys", "math", "time",
))


def 是标准库(英文名):
    """这个包是 Python 自带的吗（不用装）？

    以前是一张手写的 15 项白名单，漏掉的 `csv` / `sqlite3` / `statistics`
    这类照样被判成「第三方」，于是 `核 安装 csv --pip` 走到 pip 装一个
    PyPI 上根本不存在的包，报一句「Could not find a version…」——
    用户以为是网络问题。现在以 `sys.stdlib_module_names`（3.10+ 自带、
    Python 自己的权威列表）为准，老版本退回手写表。

    子模块按**顶层包**判：`urllib.request`、`scipy.stats` 都只取第一段 ——
    前者能判对（urllib 是标准库），后者也判对（scipy 不在标准库里）。
    """
    名 = (英文名 or "").strip().lower().replace("-", "_")
    if not 名:
        return False
    顶层 = 名.split(".")[0]
    表 = getattr(sys, "stdlib_module_names", None)
    if 表:
        return 顶层 in 表
    return 顶层 in _标准库兜底


def 全部条目():
    """[(中文名, 英文包名, 说明), …]，按中文名排序。"""
    们 = []
    for 中, 英 in sorted(pypi映射.items()):
        们.append((中, 英, 说明(英)))
    return 们


if __name__ == "__main__":
    准备控制台()
    print("PyPI 中文名映射：%d 条" % len(pypi映射))
    for 中, 英, 说 in 全部条目():
        print("  %-12s → %-16s %s" % (中, 英, 说))
