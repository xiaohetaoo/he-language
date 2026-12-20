# -*- coding: utf-8 -*-
"""依赖声明文件：让 .xht 包能真正「传」给别人。

问题
----
包管理器能装包，但装的是「我手头这个包」。要把它交给同事，
现在只能手动把 `.xht` 文件拷过去 —— 没法声明「我这个项目需要哪几个包、
哪几个版本」。

解法
----
项目根目录放一个 `核依赖.txt`，一行一个：

    # 核依赖.txt —— 本项目需要的 .xht 包
    数学工具 1.0.0        # 版本可省，省了就是「最新版」
    几何工具              # 注释用 # 开头
    # 字符串工具 1.2.0    ← 整行注释掉的

然后：

    核 安装 --依赖        照这份清单批量装

格式刻意做得像 pip 的 `requirements.txt` —— 那个格式已经被验证过，
用户不用学新的。

为什么不用 TOML/JSON
------------------
`.xht` 用户是初学者和教师为主。JSON 要写引号和逗号，TOML 更复杂。
`一行一个包名[ 版本]` 是最不容易写错的格式，注释用 `#`
（和 Python 一样，用户已经会了）。
"""
import os
import re
import tempfile
from 异常边界 import 可恢复异常


#: 依赖文件名（放在项目根目录）
依赖文件名 = "核依赖.txt"

#: 一行的形状：包名 + 可选版本
行格式 = re.compile(
    r"^\s*(?P<包名>[^\s#]+)\s*(?P<版本>[^\s#]*)"
    r"(?:\s*#.*)?$"
)


class 依赖错误(Exception):
    """依赖文件格式不对。"""


def 依赖文件路径(目录):
    return os.path.join(目录, 依赖文件名)


def 读依赖(目录):
    """读依赖文件，返回 [(包名, 版本或"") , …]。

    文件不存在不算错 —— 返回空列表。
    """
    路径 = 依赖文件路径(目录)
    if not os.path.isfile(路径):
        return []
    try:
        with open(路径, "rb") as f:
            原始 = f.read()
    except OSError as e:
        raise 依赖错误("依赖清单读不出来：%s" % e)
    # 记事本在中文 Windows 上默认可能存成 GBK。只按 UTF-8 解码会让
    # `核 安装 --依赖` 直接甩 UnicodeDecodeError 堆栈；这里和读源码
    # 一样留 GB18030 退路，两种都不行才报可读的「读不出来」。
    文本 = None
    for 编码 in ("utf-8-sig", "gb18030"):
        try:
            文本 = 原始.decode(编码)
            break
        except UnicodeDecodeError:
            continue
    if 文本 is None:
        raise 依赖错误(
            "依赖清单不是 UTF-8 或 GB18030 文本：%s\n"
            "        请用记事本另存为 UTF-8 后再试。" % 路径)
    条目们 = []
    for 号, 行 in enumerate(文本.splitlines(), 1):
        去注释 = 行.split("#", 1)[0].strip()
        if not 去注释:
            continue
        匹 = 行格式.match(行)
        if not 匹:
            raise 依赖错误(
                "第 %d 行看不懂：%r\n"
                "        每行应该像「包名 版本」或「包名」：\n"
                "        数学工具 1.0.0\n"
                "        几何工具" % (号, 行.strip()))
        包名 = 匹.group("包名")
        版本 = (匹.group("版本") or "").strip()
        条目们.append((包名, 版本))
    return 条目们


def 写依赖(目录, 条目们, 说明=None):
    """写依赖文件。条目们是 [(包名, 版本), …] 或 [包名, …]。"""
    路径 = 依赖文件路径(目录)
    行们 = []
    if 说明:
        行们.append("# %s" % 说明)
    for 条 in 条目们:
        if isinstance(条, str):
            行们.append(条)
        else:
            包名, 版本 = 条
            行们.append("%s %s" % (包名, 版本) if 版本 else 包名)
    内容 = ("\n".join(行们) + "\n") if 行们 else ""
    目录名 = os.path.dirname(路径)
    if 目录名 and not os.path.isdir(目录名):
        os.makedirs(目录名, exist_ok=True)
    临时 = None
    try:
        # 不能用固定的 `核依赖.txt.tmp`：用户恰好有同名文件时，
        # open("w") 会先把它截断，后面的替换失败也救不回来。
        文件号, 临时 = tempfile.mkstemp(
            prefix="." + os.path.basename(路径) + ".",
            suffix=".tmp", dir=目录名 or ".",
        )
        with os.fdopen(文件号, "w", encoding="utf-8", newline="\n") as f:
            f.write(内容)
            f.flush()
            os.fsync(f.fileno())
        os.replace(临时, 路径)
        临时 = None
    except 可恢复异常:
        # 写一半失败 / 目标被占用时不要留下 .tmp：下次写依赖前
        # 看到同名临时文件会让人误以为上一次写成功了。
        if 临时 is not None:
            try:
                os.remove(临时)
            except OSError:
                pass
        raise
    return 路径


def 解析版本(版本):
    """版本串归一化：'v1.0' / '1.0' / '1.0.0' 都认。"""
    版本 = (版本 or "").strip()
    if 版本.startswith(("v", "V")):
        版本 = 版本[1:]
    return 版本


def 比较版本(甲, 乙):
    """比两个版本号。返回 -1 / 0 / 1。

    只比数字段：`1.2` 与 `1.2.0` 视为相同；`1.10` 与 `1.9` 按数字比
    （不是字符串比 —— 字符串比会把 '1.10' 排在 '1.9' 前面）。
    """
    def 段们(版):
        出 = []
        # 剥掉 'v' 前缀 —— `v2.0` 和 `2.0` 是同一个版本。
        # （以前只有 解析版本 剥，比较版本 没剥，
        #   于是 `核依赖.txt` 里写 `v1.0.0`、索引里写 `1.0.0` 会判成不同。）
        版 = str(版).strip()
        if 版.startswith("v") or 版.startswith("V"):
            版 = 版[1:]
        for 段 in 版.split("."):
            数字 = ""
            for 字 in 段:
                # 只认 ASCII 数字：'²'、'①' 的 isdigit() 也是 True，
                # 但 int() 不认，会直接把版本比较崩掉。
                if "0" <= 字 <= "9":
                    数字 += 字
                else:
                    break
            # 只取前 18 位：Python 3.11 起 int() 对超过 4300 位的十进制串
            # 会抛 ValueError（防 DoS 的 digit limit）。依赖清单是手写文件，
            # 粘进一串几千个数字完全可能 —— 那不该让整个「装依赖」崩掉。
            # 版本号里没人会关心第 19 位之后的差别。
            出.append(int(数字[:18]) if 数字 else 0)
        return 出

    a = 段们(甲)
    b = 段们(乙)
    长 = max(len(a), len(b))
    a += [0] * (长 - len(a))
    b += [0] * (长 - len(b))
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
