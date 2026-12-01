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
import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

#: 中文名 → PyPI 包名。只放**常用**的，别贪多。
pypi映射 = {
    # —— 数值 / 科学计算 ——
    "核数值库": "numpy",
    "核矩阵库": "numpy",          # numpy.matrix 已经不推荐了，但老代码会用
    "核科学库": "scipy",
    "核绘图库": "matplotlib",
    "核符号库": "sympy",
    "核统计库": "scipy.stats",    # scipy 的子模块，不是独立包
    "核数据框库": "pandas",
    "核表格库": "pandas",
    # —— 网络 ——
    "核请求库": "requests",
    "核爬虫库": "requests",
    "核异步库": "aiohttp",
    "核网页库": "urllib.request",  # 标准库，已经在 模块表 里
    "核网速库": "httpx",
    # —— 文件 / 格式 ——
    "核表格文件库": "openpyxl",    # .xlsx
    "核字文档库": "python-docx",   # .docx
    "核演示库": "python-pptx",     # .pptx
    "核文档库": "pypdf",
    "核图像库": "pillow",
    "核图像处理库": "pillow",
    "核配置库": "yaml",
    "核编解码库": "json",
    # —— 工具 / 其它 ——
    "核日期库": "datetime",
    "核定时器库": "threading",
    "核压缩库": "zipfile",
    "核哈希库": "hashlib",
    "核随机数库": "random",
    "核日志库": "logging",
    "核命令行解析库": "argparse",
    "核正则库": "re",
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
    "python-docx": "读写 .docx Word 文档",
    "python-pptx": "读写 .pptx 演示文稿",
    "pypdf": "读写 PDF：合并、拆分、提取文字",
    "pillow": "图像处理：缩放、裁剪、格式转换",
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


def 说明(英文名):
    """英文包名 → 中文说明。"""
    return pypi说明.get(英文名, "")


def 是标准库(英文名):
    """这个包是 Python 自带的吗（不用装）？"""
    return 英文名 in (
        "json", "datetime", "threading", "zipfile", "hashlib",
        "random", "logging", "argparse", "re", "tkinter",
        "urllib.request", "os", "sys", "math", "time",
    )


def 全部条目():
    """[(中文名, 英文包名, 说明), …]，按中文名排序。"""
    们 = []
    for 中, 英 in sorted(pypi映射.items()):
        们.append((中, 英, 说明(英)))
    return 们
