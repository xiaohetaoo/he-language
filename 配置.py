# -*- coding: utf-8 -*-
"""核工坊 Qt 版的配置持久化。

打包成单文件后 sys._MEIPASS 是每次启动新建、退出即删的临时目录，
配置写进去下次就读不到。所以打包版存到用户配置目录。
"""

import json
import os
import sys
import tempfile
from 异常边界 import 可恢复异常

这里 = os.path.dirname(os.path.abspath(__file__))


def 配置目录():
    # 测试可以设 核工坊_配置目录 指到临时目录 —— 否则跑一轮测试就把
    # 用户真实的界面设置写坏了（曾经把制表宽写成 2，导致后续自测失败）。
    # 统一转成绝对路径：环境变量里写相对路径时，库目录解析（库路径.py）
    # 与配置文件读写必须落在同一个位置，不能一个跟 cwd、一个跟文件。
    覆盖 = os.environ.get("核工坊_配置目录")
    if 覆盖:
        return os.path.abspath(覆盖)
    if getattr(sys, "frozen", False):
        基 = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(基, "核工坊")
    return 这里


def 配置路径():
    return os.path.join(配置目录(), "工坊配置.json")


#: 上一次 读配置() 清洗掉的坏字段：[(字段名, 原因), …]。
#: 界面启动后读一次，把「有设置被重置成默认」这件事告诉用户 ——
#: 静默回退默认会让人以为设置莫名其妙丢了，却查不出原因。
上次问题: list[tuple[str, str]] = []


def _可转整数(值):
    """能不能安全地当整数用（bool 不算 —— True 会变成 1，容易被误当制表宽）。"""
    if isinstance(值, bool):
        return None
    if isinstance(值, int):
        return 值
    if isinstance(值, float):
        # 有限性也要看：inf / nan 转 int 会抛 OverflowError / ValueError
        if 值 != 值 or 值 in (float("inf"), float("-inf")):
            return None
        return int(值)
    if isinstance(值, str):
        try:
            return int(值.strip())
        except (TypeError, ValueError):
            return None
    return None


#: 配置文件结构版本：写盘时带在顶层，读盘时先迁移再清洗。
#: v1（无版本号）→ v2：最近/上次标签去重（非字符串项交给校验器摘除并留痕）。
当前配置版本 = 2
配置版本键 = "配置版本"


def _校验整数(下限, 上限):
    def 校验(值):
        数 = _可转整数(值)
        if 数 is None or not (下限 <= 数 <= 上限):
            return None, "不是 %d–%d 的整数" % (下限, 上限)
        return 数, None

    return 校验


def _校验布尔(值):
    if not isinstance(值, bool):
        return None, "不是 true/false"
    return 值, None


def _校验字符串(值, 非空=False):
    if not isinstance(值, str):
        return None, "不是字符串"
    if "\x00" in 值:
        # JSON 里可以写出 "\u0000"；带 NUL 的路径/尺寸字符串交给
        # os.stat、os.scandir 会抛 ValueError，启动时直接把界面弄崩。
        return None, "含非法控制字符 NUL"
    if 非空 and not 值.strip():
        return None, "不是非空字符串"
    return 值, None


def _校验选项(允许们):
    def 校验(值):
        if 值 not in 允许们:
            return None, "不是已知选项（只有 %s）" % "、".join(
                "「%s」" % 项 for 项 in 允许们
            )
        return 值, None

    return 校验


def _校验字符串列表(上限=None, 去重=False, 报非串=False):
    def 校验(值):
        if not isinstance(值, list):
            return None, "不是列表"
        含非串 = any(not isinstance(项, str) for 项 in 值)
        结果 = []
        见过 = set()
        for 项 in 值:
            if not isinstance(项, str):
                continue
            if 去重 and 项 in 见过:
                continue
            见过.add(项)
            结果.append(项)
            if 上限 is not None and len(结果) >= 上限:
                break
        原因 = "列表里有非字符串项（已丢弃那些项）" if (报非串 and 含非串) else None
        return 结果, 原因

    return 校验


#: 配置 schema：字段名 → (校验函数, 校验出问题时是否保留修复后的部分结果)。
#: 新增字段只改这张表；未知字段原样保留，留给更高版本读写，不在旧版被抹掉。
_字段规则 = {
    "制表宽": (_校验整数(1, 16), False),
    "字号": (_校验整数(8, 40), False),
    "缩进线": (_校验布尔, False),
    "行号": (_校验布尔, False),
    "自动高亮": (_校验布尔, False),
    "自动补全": (_校验布尔, False),
    "窗口最大化": (_校验布尔, False),
    "项目树": (_校验布尔, False),
    "对照表": (_校验布尔, False),
    "运行前清空": (_校验布尔, False),
    "启动自检": (_校验布尔, False),
    "自动检查更新": (_校验布尔, False),
    "上次更新检查": (_校验整数(0, 1000000000000), False),
    "跳过更新版本": (_校验字符串, False),
    "隐藏菜单栏": (_校验布尔, False),
    "最近": (_校验字符串列表(去重=True, 报非串=True), True),
    "上次标签": (_校验字符串列表(上限=20, 去重=True, 报非串=True), True),
    "上次当前标签": (_校验字符串, False),
    "窗口尺寸": (_校验字符串, False),
    "窗口位置": (_校验字符串, False),
    "主题": (_校验选项(("深色", "浅色")), False),
    "项目目录": (lambda 值: _校验字符串(值, 非空=True), False),
}


def _迁移_1到2(数据):
    """v1 → v2：最近/上次标签里的字符串项去重。

    非字符串项在这里原样留着，交给后面的 schema 校验摘掉并写入 上次问题；
    若在迁移里就悄悄过滤，用户永远不知道配置里混进过坏条目。
    上次标签的 20 条上限也由校验器在摘掉坏项后再截，避免坏项挤掉有效路径。
    """
    结果 = dict(数据)
    for 键 in ("最近", "上次标签"):
        值 = 结果.get(键)
        if not isinstance(值, list):
            continue
        去重 = []
        见过 = set()
        for 项 in 值:
            if isinstance(项, str):
                if 项 in 见过:
                    continue
                见过.add(项)
            去重.append(项)
        结果[键] = 去重
    return 结果


_迁移步骤 = {1: _迁移_1到2}


def _迁移配置(原):
    """按顶层版本号把配置迁移到当前 schema 版本，返回 (数据, 问题列表)。

    没有版本号的旧文件按 v1 处理；版本号高于当前程序时不做猜测迁移，
    保留原有字段按当前规则尽力读，未知字段也原样保留。
    """
    问题 = []
    原版本 = 原.get(配置版本键, 1)
    if isinstance(原版本, bool) or not isinstance(原版本, int) or 原版本 < 1:
        问题.append((配置版本键, "版本号不合法（%r），按 v1 读取" % (原版本,)))
        原版本 = 1
    数据 = dict(原)
    if 原版本 > 当前配置版本:
        return 数据, 问题
    版本 = 原版本
    while 版本 < 当前配置版本:
        步骤 = _迁移步骤.get(版本)
        if 步骤 is None:
            版本 = 当前配置版本
            break
        数据 = 步骤(数据)
        版本 += 1
    数据[配置版本键] = 当前配置版本
    return 数据, 问题


def _清洗配置(原):
    """按 schema 表校验配置，返回 (干净配置, 问题列表)。

    为什么必须有这一层（P1-7）：`读配置()` 以前只挡住了「JSON 解析失败」，
    一经成功就原样返回。而配置文件是可以被手改、被别的版本写、被同步工具
    截断的。实测这几种「合法 JSON、错误类型」全都会让程序**启动即崩**：

        []            → AttributeError: 'list' object has no attribute 'get'
        "文本"        → 同上
        123 / null    → 同上
        制表宽="abc"  → ValueError: invalid literal for int()
        项目目录=123  → TypeError: expected str, bytes or os.PathLike … not int
        窗口尺寸=123  → TypeError: argument of type 'int' is not iterable

    处理原则：**坏字段丢掉（由调用方的默认值兜底），好字段一个不动**。
    丢掉而不是「修成一个猜的值」—— 猜错了用户更难查。
    """
    if not isinstance(原, dict):
        return {}, [("(整个文件)", "顶层不是对象（实际是 %s）" % type(原).__name__)]

    数据, 问题 = _迁移配置(原)
    净 = {}
    for 键, 值 in 数据.items():
        if 键 == 配置版本键:
            continue
        规则 = _字段规则.get(键)
        if 规则 is None:
            # 更高版本写入的新字段不拦，降级运行时也能原样写回去。
            净[键] = 值
            continue
        校验, 保留部分 = 规则
        新值, 坏 = 校验(值)
        if 坏:
            问题.append((键, 坏))
            if 保留部分 and 新值 is not None:
                净[键] = 新值
            continue
        净[键] = 新值
    return 净, 问题


def 读配置():
    """读配置。坏 JSON 或坏类型都回退默认，并通过 `上次问题` 留痕。

    **文件不存在不算「坏」**：第一次运行本来就没有配置文件。
    以前 FileNotFoundError 也走同一条 except，于是全新安装第一次打开
    就弹一句「有设置被重置成默认」—— 用户什么都没改过，纯属吓人。
    """
    global 上次问题
    上次问题 = []
    try:
        # 用 utf-8-sig 读：记事本/某些同步工具会把 JSON 存成「UTF-8 带 BOM」。
        # 用纯 utf-8 读时 json 会把 BOM 当成正文，直接报 Unexpected UTF-8 BOM，
        # 整份配置被当成坏文件重置 —— 用户只是用记事本看了一眼设置。
        # utf-8-sig 对没有 BOM 的普通 UTF-8 也完全兼容。
        with open(配置路径(), encoding="utf-8-sig") as f:
            原 = json.load(f)
    except FileNotFoundError:
        return {}
    except 可恢复异常:
        上次问题 = [("(整个文件)", "读不出来或不是合法 JSON")]
        return {}
    净, 问题 = _清洗配置(原)
    上次问题 = 问题
    return 净


def 存配置(配置):
    """写配置。**先写临时文件再原子替换**。

    以前直接 open(路径, "w")：写到一半崩溃、断电、或者杀进程，
    磁盘上就留下半截 JSON。而 读配置() 解析失败时是「静默返回 {}」，
    用户下次打开软件会发现主题、字号、行号、项目目录全被重置，
    而且完全没有提示 —— 半截文件比没有文件更糟。
    os.replace 在同一分区上是原子的：要么是旧内容，要么是新内容。
    """
    路径 = 配置路径()
    临时 = None
    try:
        目录 = 配置目录()
        if not os.path.isdir(目录):
            os.makedirs(目录, exist_ok=True)
        # 临时名不能固定成 `配置.json.tmp`：用户如果恰好有同名文件，
        # open("w") 会先把它截断，之后就算替换失败也已经毁了用户文件。
        # mkstemp 每次给唯一名字，失败时只清理这一次自己的临时文件。
        文件号, 临时 = tempfile.mkstemp(
            prefix="." + os.path.basename(路径) + ".",
            suffix=".tmp", dir=目录,
        )
        落盘 = 配置
        if isinstance(配置, dict):
            落盘 = dict(配置)
            落盘[配置版本键] = 当前配置版本
        with os.fdopen(文件号, "w", encoding="utf-8", newline="\n") as f:
            json.dump(落盘, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(临时, 路径)
        临时 = None
    except 可恢复异常:
        # 写不进去也不能让界面崩掉；只清掉这次自己生成的临时文件。
        if 临时 is not None:
            try:
                os.remove(临时)
            except OSError:
                pass
