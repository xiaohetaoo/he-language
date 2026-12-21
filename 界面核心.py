# -*- coding: utf-8 -*-
"""两套界面共用的纯逻辑。

这里的函数不碰 Qt/Tk 控件，只处理路径、磁盘签名和行尾。
放这里的目的：Qt 版和 Tk 版以前各写一份「规范路径 / 取磁盘签名 /
认行尾」，改一处漏一处的风险已经实际发生过。纯逻辑先收拢到一处，
界面层只负责把结果画出来；以后要改比较口径，只动这个文件。

不属于这里的东西：弹窗、状态栏文字、控件布局 —— 那些仍然留在各自
界面里，避免把两套 UI 的生命周期绑在一起。
"""

import os
from typing import Any, Protocol
from 异常边界 import 可恢复异常


class 快速打开宿主(Protocol):
    """快速打开对话框依赖的最小主窗接口。

    只声明它真正会读写的成员（项目目录、样式表、打开文件），
    不要再从主窗拿别的状态。`测试/查健壮性.py` 里有一个只实现这三项
    的最小 QWidget 宿主回归，防止以后悄悄扩大依赖。
    """

    项目目录: str

    def styleSheet(self) -> str: ...

    def 打开(self, 路径: str) -> Any: ...


class 项目查找宿主(Protocol):
    """项目内查找面板依赖的最小主窗接口。"""

    项目目录: str

    def styleSheet(self) -> str: ...

    def 状态(self, 文本: str) -> Any: ...

    def 跳到查找命中(self, 路径: str, 行号: int) -> Any: ...


class 查找对话框宿主(Protocol):
    """查找 / 替换对话框依赖的最小主窗接口。"""

    当前: Any

    def styleSheet(self) -> str: ...

    def 状态(self, 文本: str) -> Any: ...


class 跳转对话框宿主(Protocol):
    """转到行对话框依赖的最小主窗接口。"""

    def styleSheet(self) -> str: ...

    def 状态(self, 文本: str) -> Any: ...


class 版本控制窗口宿主(Protocol):
    """只读版本控制面板依赖的最小主窗接口。"""

    主题: dict

    def styleSheet(self) -> str: ...

    def 状态(self, 文本: str) -> Any: ...

    def 打开(self, 路径: str) -> Any: ...


class 版本历史宿主(Protocol):
    """版本历史窗口依赖的最小主窗接口。

    `项目目录` 与 `_找文档` 通过 getattr 可选读取，不强制宿主提供。
    """

    def styleSheet(self) -> str: ...

    def 状态(self, 文本: str) -> Any: ...

    def 打开(self, 路径: str) -> Any: ...


class 关于对话框宿主(Protocol):
    """关于窗口依赖的最小主窗接口。"""

    内核: Any

    def styleSheet(self) -> str: ...

    def 状态(self, 文本: str) -> Any: ...


#: 界面上「能当文本打开」的后缀。
#: 项目树、拖放、打开对话框、快速打开都从这里取，避免各写一份：
#: 加一个后缀时漏掉一处，就会出现「树里看得见、对话框里打不开」。
可打开后缀 = (".xht", ".py", ".txt", ".md", ".json")

#: 项目树/项目内查找/快速打开共同不显示的条目。
#: 构建目录、打包入口、界面自己的配置和 F9 生成的未定义清单都不是
#: 用户的项目源码；一套界面显示、另一套隐藏，会让人以为文件丢了。
项目隐藏项 = (
    "__pycache__", "build", "dist", "build_v001", "release",
    "_启动Qt.py", "工坊配置.json", "未定义.txt",
)


def 规范路径(路径):
    """返回用于比较「是不是同一个文件」的规范路径；非法输入返回 None。

    abspath 负责把相对路径、`..` 展开；realpath 再把符号链接/Windows
    目录联接解析到真实目标 —— 否则 `项目/链接/a.xht` 与
    `D:\\真实\\a.xht` 会被当成两个文件。最后 normcase 在 Windows 上
    抹平大小写和斜杠。三者缺一不可 —— 只 normcase 原始字符串时，
    `a.xht` 与 `D:\\项目\\a.xht` 会被当成两个文件，同一个文件能开出
    两个标签，后保存的把先保存的覆盖掉。
    """
    # NUL 是 Windows/POSIX 路径的硬边界：realpath 对不存在的路径会原样
    # 拼回去，不会报错，于是这个带 NUL 的字符串可能流到 open()/stat()，
    # 在别处以 ValueError 炸掉。比较路径本身不该接受它。
    if isinstance(路径, str) and "\x00" in 路径:
        return None
    try:
        # realpath 不是锦上添花：Windows 的目录联接（junction）和符号链接
        # 会让 `abspath` 只压平 `..`、却把「链接路径」和「真实路径」当成
        # 两个文件。用户从项目树和从真实路径各开一次，就是两个标签，
        # 后保存的覆盖先保存的。先解析到真实路径，再 normcase。
        return os.path.normcase(os.path.realpath(路径))
    except (TypeError, ValueError, OSError):
        return None


def 是链接或目录联接(路径):
    """这个路径本身是不是符号链接或 Windows 目录联接（junction）？

    `os.path.islink` 只认符号链接：Windows 的目录联接在它眼里是普通
    目录，`os.walk(followlinks=False)` 和项目树都会跟进去。项目里放一个
    指向 C:\\Windows 的联接，快速打开就会扫外部目录；指向项目自己的
    联接还会让遍历无限递归。这里把两种链接统一识别出来，调用方一律跳过。

    Python 3.12 的 `os.path.isjunction` 是权威判断；更老的 Python 退回
    读 `st_file_attributes` 的重解析点位（0x400）。
    """
    try:
        if os.path.islink(路径):
            return True
    except OSError:
        pass
    判 = getattr(os.path, "isjunction", None)
    if 判 is not None:
        try:
            return bool(判(路径))
        except OSError:
            return False
    try:
        return bool(getattr(os.lstat(路径), "st_file_attributes", 0) & 0x400)
    except (OSError, AttributeError):
        return False


def 取磁盘签名(路径):
    """返回 (mtime_ns, 文件大小)；文件不存在/无权限/路径非法时返回 None。

    只比 mtime 秒级精度不够：同一秒内被外部改写看不出来。mtime_ns
    加 size 是两套界面保存前判断「磁盘是否被别人改过」的共同口径。
    """
    try:
        状 = os.stat(路径)
    except (OSError, TypeError, ValueError):
        return None
    return (状.st_mtime_ns, 状.st_size)


def 认行尾(内容):
    """这份文本原本更像 CRLF 还是 LF；编辑器内部一律 LF，写盘时再还原。"""
    return "\r\n" if "\r\n" in (内容 or "") else "\n"


#: 项目里的隐藏目录**模式**（小写匹配）。
#: 以前只写死 build_v001 / release 这类具体名字，下一次构建目录叫
#: build_v002、release_2026 时，项目树和快速打开就又把生成物当源码列出来。
#: 这里按模式收口；`项目隐藏项` 保留为兼容用的精确表。
项目隐藏模式 = (
    "__pycache__",
    "build", "build_*",
    "dist", "dist_*",
    "release", "release_*",
)

#: 只对“扫描整个项目”的入口（快速打开、项目内查找）额外隐藏的历史归档。
#: 项目树仍然让用户看到 `版本/`，否则用户会以为历史版本丢了。
扫描额外隐藏 = ("版本",)

#: 后缀命中这些的永远不是可编辑文本；先排除，避免把编译产物当源码。
不可打开后缀 = (".pyc", ".pkg", ".pyz", ".toc", ".exe", ".zip")


def 是项目隐藏目录(名, 扫描=False):
    """项目树/扫描入口是否应跳过这个目录名。

    `扫描=True` 时额外跳过 `版本/`：它是历史归档，项目树要能看到，
    但快速打开和全文查找不应把归档副本当成当前源码。
    """
    import fnmatch

    名 = (名 or "").strip()
    if not 名:
        return False
    if 名.startswith("."):
        return True
    if 名 in 项目隐藏项:
        return True
    低 = 名.lower()
    if any(fnmatch.fnmatchcase(低, 模式) for 模式 in 项目隐藏模式):
        return True
    if 扫描 and 名 in 扫描额外隐藏:
        return True
    return False


def 是隐藏文件(名):
    """快速打开/扫描时是否应跳过这个文件名。"""
    名 = 名 or ""
    if not 名 or 名.startswith(".") or 名.startswith("_"):
        return True
    return 名 in 项目隐藏项


def _已取消(取消):
    if 取消 is None:
        return False
    if hasattr(取消, "is_set"):
        return bool(取消.is_set())
    try:
        return bool(取消())
    except 可恢复异常:  # noqa: BLE001 - 取消回调坏了不该让扫描崩
        return False


_拼音区域已设 = False


def 按拼音排(条目们):
    """把 [(中文, 英文), …] 按第一项的拼音排序。

    用 locale.strxfrm —— Windows 默认中文区域就是拼音序，不引入
    pypinyin。设不上 locale 就退回码点序，至少不崩。

    首次成功设置后记住结果：排序会被快速打开的后台扫描线程和界面
    反复调用，每次都 setlocale 既浪费，也会在后台线程里反复改进程级
    区域设置。
    """
    global _拼音区域已设
    if not _拼音区域已设:
        try:
            import locale
            for 名 in ("Chinese", "zh_CN.UTF-8", "zh_CN"):
                try:
                    locale.setlocale(locale.LC_COLLATE, 名)
                    _拼音区域已设 = True
                    break
                except locale.Error:
                    continue
        except 可恢复异常:  # noqa: BLE001 - locale 不可用不该让界面崩
            pass
    if not _拼音区域已设:
        return sorted(条目们)
    try:
        import locale
        return sorted(条目们, key=lambda kv: locale.strxfrm(kv[0]))
    except 可恢复异常:  # noqa: BLE001 - 排序失败退到码点序
        return sorted(条目们)


def 收集项目文件(根, 取消=None):
    """在后台线程里可安全调用的项目文件扫描。

    只做纯文件系统遍历，不碰 Qt/Tk；`取消` 可以是 threading.Event
    或返回 bool 的函数。返回 [(相对路径, 绝对路径), …]，按拼音排。
    """
    结果: list[tuple[str, str]] = []
    if not 根 or not os.path.isdir(根):
        return 结果
    for 目录, 子目录, 文件 in os.walk(根):
        if _已取消(取消):
            break
        子目录[:] = [
            d for d in 子目录
            if not 是项目隐藏目录(d, 扫描=True)
            and not 是链接或目录联接(os.path.join(目录, d))
        ]
        for 名 in 文件:
            if _已取消(取消):
                break
            全 = os.path.join(目录, 名)
            # 文件符号链接同样跳过：链接指向项目外时，快速打开会把外部
            # 文件列进候选；指向项目内时又和真实路径重复。
            if 是链接或目录联接(全):
                continue
            if 是隐藏文件(名) or 名.lower().endswith(不可打开后缀):
                continue
            if not 名.lower().endswith(可打开后缀):
                continue
            结果.append((os.path.relpath(全, 根), 全))
    return 按拼音排(结果)


def 移动列表项(序列, 从, 到):
    """把列表中的一项从索引 `从` 移到 `到`；越界或原地不动时返回等长副本。"""
    新 = list(序列)
    if (isinstance(从, int) and isinstance(到, int)
            and 0 <= 从 < len(新) and 0 <= 到 < len(新) and 从 != 到):
        项 = 新.pop(从)
        新.insert(到, 项)
    return 新


def 合并最近(最近, 路径, 上限=12):
    """把路径加到最近列表最前，去重（忽略大小写/分隔符差异）并按上限截断。"""
    规范 = os.path.abspath(路径)
    键 = os.path.normcase(规范)
    项们 = [p for p in (最近 or [])
           if isinstance(p, str) and os.path.normcase(p) != 键]
    上限数 = max(0, int(上限))
    return ([规范] + 项们)[:上限数]


def 选窗口位置(位置文本, 屏幕们):
    """解析 "x,y" 并在若干屏幕矩形 (x, y, 宽, 高) 中选一个可用位置。

    与旧逻辑一致：窗口左上角右移 50、下移 30 后必须落在某块屏幕内，
    否则返回 None（交给系统默认摆放）。
    """
    if not isinstance(位置文本, str) or "," not in 位置文本:
        return None
    try:
        x, y = (int(v) for v in 位置文本.split(",", 1))
    except (ValueError, TypeError):
        return None
    for 矩形 in (屏幕们 or []):
        try:
            rx, ry, rw, rh = (int(v) for v in 矩形)
        except (TypeError, ValueError):
            continue
        if rx <= x + 50 <= rx + rw and ry <= y + 30 <= ry + rh:
            return (x, y)
    return None


def 前N项(序列, 上限):
    """返回 (前 上限 项列表, 是否发生截断)。"""
    全部 = list(序列)
    限 = max(0, int(上限))
    return 全部[:限], len(全部) > 限


def 版本行映射(改动们, 说明函数, 目录):
    """把 git 改动元组映射成树行数据（说明/路径/完整提示）。"""
    行们 = []
    for 项 in (改动们 or []):
        try:
            码位, 路径 = 项[0], 项[1]
        except (TypeError, IndexError):
            continue
        try:
            说明 = str(说明函数(码位)[0])
        except (TypeError, ValueError, IndexError):
            说明 = str(码位)
        路径文 = str(路径)
        提示 = os.path.join(目录, 路径文) if 目录 else 路径文
        行们.append({"说明": 说明, "路径": 路径文, "提示": 提示})
    return 行们
