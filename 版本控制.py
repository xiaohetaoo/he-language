# -*- coding: utf-8 -*-
"""git 版本控制接入（**只读**）。

范围说明 —— 这里刻意只做「看」，不做「改」：
    · 读分支名、改动文件、上游领先/落后几个提交
    · 让用户点一下就能打开某个改动过的文件
**不**实现提交、暂存、推送、拉取。

原因：这个项目对推送有硬约定（每次 push / 打 tag / 发 Release 都要先经
用户同意）。把提交按钮做进界面，等于给了一条绕过该约定的快捷路径 ——
一个手滑就可能把不该公开的东西推上去。要看改动、要提交，用真正的
git 客户端（或命令行）更稳妥。

git 不存在、目录不是仓库、git 命令超时，一律降级成「未启用」，
绝不让界面因为版本控制而报错或卡住。
"""

import os
import shutil
import subprocess
import sys
import threading

#: git 命令的超时（秒）。仓库很大时 status 也可能慢，给足但不无限等。
超时 = 6.0

#: 全局最多同时运行两个只读 git 子进程。
#: 主窗状态、版本面板状态、版本面板 diff 各有自己的后台池，
#: 单看每个池都是串行的；但三个入口叠在一起时仍可能同时起一串 git。
#: 大仓库/网络盘上这会把磁盘和杀毒软件一起压住，也让面板互相拖延。
#: 留 2 个并发：状态查询和单文件 diff 可以并行，第三路必须排队。
_并发 = threading.BoundedSemaphore(2)


def 找git():
    """找到可用的 git 可执行文件，找不到返回 None。

    找到之后记一笔：一次 状态() 要跑 4~5 条 git 命令，每条都重新
    shutil.which 扫一遍 PATH（几十个目录、每个都要 stat），
    在杀毒软件盯着的机器上这一下就是几百毫秒，而结果整个进程都不会变。
    只缓存**找到**的结果 —— 没找到时下次仍然重找，用户中途装了 git 也能认。
    """
    缓 = globals().get("_git路径")
    if 缓 and os.path.isfile(缓):
        return 缓
    路径 = shutil.which("git")
    if not 路径:
        # 打包成 exe 后 PATH 可能不含 Git；再试几个常见安装位置
        for 候选 in (
            r"C:\Program Files\Git\cmd\git.exe",
            r"C:\Program Files (x86)\Git\cmd\git.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Git", "cmd", "git.exe"),
        ):
            if 候选 and os.path.isfile(候选):
                路径 = 候选
                break
    if 路径:
        globals()["_git路径"] = 路径
    return 路径


def 无窗口标志():
    """Windows 上别弹出黑色控制台窗口。

    GUI 程序里调 subprocess 若不设这个标志，每次起子进程都会闪一下 cmd
    窗口，用户会以为程序在乱开窗口。核工坊也用这一份（跑用户程序时的
    Popen）—— 以前只在 git 调用上修过，运行用户程序那处漏了。
    """
    if sys.platform != "win32":
        return 0
    return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


#: 旧名，保留给可能还在引用的地方
_无窗口标志 = 无窗口标志


def _跑(目录, 参数):
    """跑一条只读 git 命令，返回 (返回码, 标准输出文本)。失败返回 (None, "")。"""
    git = 找git()
    if not git:
        return None, ""
    # core.quotepath=false：否则中文文件名会被转义成 \346\240\270 这种八进制
    命令 = [git, "-c", "core.quotepath=false", "-C", 目录] + list(参数)
    try:
        with _并发:
            r = subprocess.run(
                命令,
                capture_output=True,
                timeout=超时,
                creationflags=无窗口标志(),
            )
    except (OSError, subprocess.SubprocessError):
        return None, ""
    出 = (r.stdout or b"").decode("utf-8", "replace")
    return r.returncode, 出


def 是仓库(目录):
    if not 目录 or not os.path.isdir(目录):
        return False
    码, _ = _跑(目录, ["rev-parse", "--is-inside-work-tree"])
    return 码 == 0


_简单转义 = {
    "a": "\a", "b": "\b", "f": "\f", "n": "\n",
    "r": "\r", "t": "\t", "v": "\v",
    "\\": "\\", '"': '"',
}


def _解引号内容(内):
    """把 git 双引号里的 C 风格转义还原成真实文件名。

    `core.quotepath=false` 只关掉非 ASCII 的八进制转义；引号、反斜杠、
    制表符/换行等控制字符仍会被写成 `\"`、`\\\\`、`\\t`、`\\001`
    这类形式。以前只脱掉最外层引号，文件名里带引号/制表符时
    双击拼出的路径和磁盘上的名字对不上。
    """
    字节 = bytearray()
    下标 = 0
    长度 = len(内)
    while 下标 < 长度:
        字 = 内[下标]
        if 字 == "\\" and 下标 + 1 < 长度:
            后 = 内[下标 + 1]
            if 后 in _简单转义:
                字节.extend(_简单转义[后].encode("utf-8"))
                下标 += 2
                continue
            if 后 in "01234567":
                终 = 下标 + 1
                while 终 < 长度 and 终 < 下标 + 4 and 内[终] in "01234567":
                    终 += 1
                try:
                    字节.append(int(内[下标 + 1:终], 8) & 0xFF)
                except ValueError:
                    字节.extend(字.encode("utf-8"))
                    下标 += 1
                    continue
                下标 = 终
                continue
            # 没见过的转义：保留后一个字符，别把反斜杠原样留在路径里
            字节.extend(后.encode("utf-8"))
            下标 += 2
            continue
        字节.extend(字.encode("utf-8"))
        下标 += 1
    return 字节.decode("utf-8", "surrogateescape")


def _找闭合引号(段):
    """返回从下标 1 起第一个未转义双引号的位置；没有返回 -1。"""
    下标 = 1
    长度 = len(段)
    while 下标 < 长度:
        字 = 段[下标]
        if 字 == "\\":
            下标 += 2
            continue
        if 字 == '"':
            return 下标
        下标 += 1
    return -1


def _去引号(段):
    """去掉 git 给路径加的那对引号，并还原引号内的转义。

    `core.quotepath=false` 只关掉非 ASCII 的八进制转义，**路径里有空格、
    引号这类字符时 git 仍会加引号**：
        ?? "a b.xht"
    直接拿带引号的串去拼目录，双击必然找不到文件。
    """
    段 = 段.strip()
    if len(段) >= 2 and 段[0] == '"' and 段[-1] == '"':
        return _解引号内容(段[1:-1])
    return 段


def _改名后路径(路径):
    """从 `"旧名" -> "新名"` / `旧名 -> 新名` 里取新名、去引号并还原转义。

    以前是先把整串首尾引号剥掉、再按 `" -> "` 切：
        "a b.xht" -> "c d.xht"
        → a b.xht" -> "c d.xht
        → 新名 = `"c d.xht`（开头多一个引号）
    于是面板里显示的文件名带引号，双击拼出来的路径根本不存在。
    这里先按引号定位旧名的闭合位置（跳过 `\\"` 这种转义引号），
    箭头必须在它后面，再剥新名的引号。
    """
    if 路径.startswith('"'):
        闭合 = _找闭合引号(路径)
        # 整个路径就是一对引号括起来的单个文件名（名字里可能正好含
        # 「 -> 」），不是重命名行 —— 直接还原，不能再去切箭头。
        if 闭合 == len(路径) - 1:
            return _去引号(路径)
        if 闭合 >= 0 and 路径[闭合 + 1:].startswith(" -> "):
            return _去引号(路径[闭合 + 1 + len(" -> "):])
    _, 箭头, 新名 = 路径.partition(" -> ")
    if 箭头 and 新名:
        return _去引号(新名)
    return _去引号(路径)


def 状态(目录):
    """读一次仓库状态。

    返回 dict：
        可用      bool   —— git 在、目录是仓库、命令跑通了
        原因      str    —— 不可用时的原因（给人看的一句话）
        分支      str
        改动      [(状态码, 路径), …]  状态码是 'M'/'A'/'??' 这类两字符码
        领先       int    —— 本地比上游多的提交数
        落后       int    —— 上游比本地多的提交数
        有上游    bool
        改动读失败 bool  —— git status 没跑成，改动列表不可信
    """
    结果 = {
        "可用": False,
        "原因": "",
        "分支": "",
        "改动": [],
        "领先": 0,
        "落后": 0,
        "有上游": False,
        # git status 没跑成（超时/被杀/权限）时不能把「空列表」当成
        # 「工作区干净」—— 面板会显示 0 个改动，用户以为可以放心提交。
        "改动读失败": False,
    }
    if not os.path.isdir(目录 or ""):
        结果["原因"] = "目录不存在"
        return 结果
    if not 找git():
        结果["原因"] = "没找到 git"
        return 结果
    if not 是仓库(目录):
        结果["原因"] = "这里不是 git 仓库"
        return 结果

    码, 出 = _跑(目录, ["rev-parse", "--abbrev-ref", "HEAD"])
    if 码 != 0:
        # `git init` 之后还没 commit 的仓库是个「未出生分支」：
        # rev-parse HEAD 直接失败。以前这里判死「读不到当前分支」，
        # 于是刚建好的仓库在版本面板里整块不可用 —— 用户看不到
        # 新添的未跟踪文件，也没法提交第一版。
        # 换 symbolic-ref 能读到分支名（main/master），读不到就标「无提交」。
        码2, 出2 = _跑(目录, ["symbolic-ref", "--short", "HEAD"])
        结果["分支"] = (出2.strip() if 码2 == 0 and 出2.strip() else "") + (
            "" if 码2 == 0 and 出2.strip() else "(无提交)"
        )
        结果["可用"] = True
    else:
        结果["分支"] = 出.strip() or "(未知)"
        结果["可用"] = True

    # 不用 `-uall`：未跟踪目录一旦很大（node_modules / 构建产物 / 下载目录），
    # git 会把里面每个文件都展开塞进 status 输出，版本面板一刷新就卡死。
    # 默认 porcelain 把整个未跟踪目录折叠成一条 `?? 新目录/`；这里去掉末尾
    # 斜杠作为目录项展示，双击时面板能识别「这是文件夹」而不误报文件不在了。
    码, 出 = _跑(目录, ["status", "--porcelain"])
    if 码 == 0:
        行们 = [行 for 行 in 出.splitlines() if 行.strip()]
        前缀 = ""
        if 行们:
            # `git -C 子目录 status` 输出的路径是**仓库根相对**的
            # （例如项目在仓库的 `sub/` 下时是 `sub/甲.xht`），直接拼
            # 项目目录会变成 `sub/sub/甲.xht`，面板双击找不到、diff 也读错。
            # 取一次 --show-prefix（项目目录在仓库里的相对前缀）剥掉。
            码前, 出前 = _跑(目录, ["rev-parse", "--show-prefix"])
            if 码前 == 0:
                前缀 = 出前.strip()
                if 前缀 and not 前缀.endswith("/"):
                    前缀 += "/"
        改动 = []
        for 行 in 行们:
            # porcelain v1：前两列是状态码，第三列起是路径
            码位 = 行[:2]
            路径 = 行[3:] if len(行) > 3 else ""
            # 重命名/复制写成 `"旧名" -> "新名"`（v1 不带 -z 的固定格式）。
            # 旧实现先剥整串首尾引号再切箭头，遇到带空格的名字会切出
            # `"新名`（开头多一个引号），面板显示和双击打开都对不上。
            if "R" in 码位 or "C" in 码位:
                路径 = _改名后路径(路径)
            else:
                路径 = _去引号(路径)
            if 前缀 and 路径.startswith(前缀):
                路径 = 路径[len(前缀):]
                if not 路径:
                    # 整个项目目录本身在上级仓库里是未跟踪目录时，
                    # status 给的是 `sub/`；剥完前缀为空，显示成 `.`
                    路径 = "."
            if 路径.endswith("/"):
                路径 = 路径.rstrip("/") or "."
            改动.append((码位, 路径))
        结果["改动"] = 改动
    else:
        结果["改动读失败"] = True
        结果["原因"] = "读不到改动列表（git status 返回 %s）" % 码

    # 和上游的差距。没有上游（比如新建分支、没配 remote）就跳过。
    码, 出 = _跑(目录, ["rev-list", "--left-right", "--count", "@{upstream}...HEAD"])
    if 码 == 0:
        部分 = 出.split()
        if len(部分) == 2:
            try:
                结果["落后"] = int(部分[0])
                结果["领先"] = int(部分[1])
                结果["有上游"] = True
            except ValueError:
                pass
    return 结果


#: porcelain v1 的两列含义不同：
#:   第 1 列 = 暂存区（index）相对 HEAD 的状态
#:   第 2 列 = 工作区（worktree）相对暂存区的状态
#: 所以 'M '（已暂存）和 ' M'（已修改）不是一回事，必须分开翻译。
暂存区说明 = {
    "M": "已暂存",
    "A": "新增已暂存",
    "D": "删除已暂存",
    "R": "重命名已暂存",
    "C": "复制已暂存",
    "T": "类型已变更",
}
工作区说明 = {
    "M": "已修改",
    "A": "新增",
    "D": "已删除",
    "R": "已重命名",
    "C": "已复制",
    "T": "类型已变更",
}

#: 颜色键（对应主题表里的键名），给以后上色留的钩子
颜色键 = {
    "已暂存": "新增",
    "新增已暂存": "新增",
    "删除已暂存": "删除",
    "重命名已暂存": "改动",
    "复制已暂存": "新增",
    "类型已变更": "改动",
    "已修改": "改动",
    "新增": "新增",
    "已删除": "删除",
    "已重命名": "改动",
    "已复制": "新增",
    "未跟踪": "新增",
    "已忽略": "忽略",
    "冲突": "冲突",
    "有改动": "改动",
}


def 说明状态(码位):
    """把 porcelain 的两字符状态码翻译成 (中文说明, 颜色键)。"""
    码位 = (码位 or "  ").ljust(2)[:2]
    if 码位 == "??":
        return ("未跟踪", "新增")
    if 码位 == "!!":
        return ("已忽略", "忽略")
    # 冲突：任一列是 U，或两列都是 A/D
    if "U" in 码位 or 码位 in ("AA", "DD"):
        return ("冲突", "冲突")
    暂, 工 = 码位[0], 码位[1]
    if 暂 != " ":
        名 = 暂存区说明.get(暂, "已暂存")
        return (名, 颜色键.get(名, "改动"))
    if 工 != " ":
        名 = 工作区说明.get(工, "已修改")
        return (名, 颜色键.get(名, "改动"))
    return ("有改动", "改动")


def 摘要(状态字典):
    """按钮/状态栏上那一行短文字，例如「⎇ main  ✚3」。"""
    if not 状态字典.get("可用"):
        return "⎇ 未启用"
    分支 = 状态字典.get("分支") or "?"
    改 = len(状态字典.get("改动") or [])
    尾 = ""
    if 状态字典.get("改动读失败"):
        # 顶行按钮也得能看出「这次没读到改动」，不能只显示分支名。
        尾 += "  ⚠"
    if 改:
        尾 += "  ✚%d" % 改
    if 状态字典.get("领先"):
        尾 += "  ↑%d" % 状态字典["领先"]
    if 状态字典.get("落后"):
        尾 += "  ↓%d" % 状态字典["落后"]
    return "⎇ %s%s" % (分支, 尾)


#: 单个文件的 diff 最多取这么多行，超了就截断并注明。
#: 为什么要截：一个刚格式化过的大文件能产出几万行 diff，
#: 全塞进 QPlainTextEdit 会让界面卡住。看全量还是去 git 客户端。
diff行数上限 = 4000

#: 未跟踪文件最多读这么多字节（2 MB）。只读前面一段就够面板显示了，
#: 见 _未跟踪内容 里的说明。
_未跟踪读取上限 = 2 * 1024 * 1024

#: 未跟踪文本最多交给面板的字符数。防止 2 MB 全是单行（没有换行）时
#: 按行数截不住、整段塞给文本框导致界面卡顿。
_未跟踪显示字符上限 = 200_000


def 取差异(目录, 相对路径):
    """取单个文件相对 HEAD 的 diff（只读），返回 (文本, 说明)。

    返回的 文本 一律是统一 diff 格式；说明 是给用户看的一句话
    （成功时为空串，失败时说明为什么没有 diff）。
    """
    if not 目录 or not os.path.isdir(目录):
        return "", "目录不存在"
    相对路径 = (相对路径 or "").strip()
    if not 相对路径:
        return "", "没有指定文件"

    # 一次 `git diff HEAD` 就能看全「暂存 + 未暂存」两部分。
    #
    # 以前先跑 `git diff`（只看工作区相对暂存区），**只有当它为空**
    # 才回看 `--cached`。于是「已 git add 之后又改了一笔」的文件
    # 只显示后面那一笔，暂存部分完全看不到 —— 用户以为就改了这么多。
    # `git diff HEAD` 是工作区相对 HEAD，两笔都在里面。
    码, 出 = _跑(
        目录,
        ["diff", "HEAD", "--no-color", "--", 相对路径],
    )
    if 码 != 0:
        # HEAD 不存在（新仓库、还没第一次提交）时 diff HEAD 会失败。
        # 不能只退回工作区 diff：新仓库里刚 `git add` 的文件在工作区
        # 相对暂存区没有改动，会被当成「无可显示差异」而丢掉暂存内容。
        # 暂存区（相对空树）与工作区（相对暂存区）两段都取，有哪段拼哪段。
        码暂, 出暂 = _跑(
            目录,
            ["diff", "--no-color", "--cached", "--", 相对路径],
        )
        码工, 出工 = _跑(
            目录,
            ["diff", "--no-color", "--", 相对路径],
        )
        if 码暂 != 0 and 码工 != 0:
            return "", "读不到 diff（git 返回 %s）" % (码暂 or 码工)
        出 = "\n".join(段 for 段 in (出暂, 出工) if 段.strip())
    文本 = 出

    if not 文本.strip():
        # 未跟踪文件（git diff 完全不管它们）。
        # 未跟踪时直接把文件内容按「新增」格式摆出来 ——
        # 用户点开一个刚建的文件，看到空白一片毫无意义。
        新 = _未跟踪内容(目录, 相对路径)
        if 新 is not None:
            return 新, "（未跟踪的新文件，下面是它的全部内容）"
        return "", "这个文件没有可显示的差异（可能是未跟踪，或内容已提交）"
    else:
        说明 = ""

    行集 = 文本.splitlines()
    if len(行集) > diff行数上限:
        文本 = "\n".join(行集[:diff行数上限])
        文本 += "\n… 已截断（共 %d 行，只显示前 %d 行）" % (len(行集), diff行数上限)
        说明 = (说明 + " " if 说明 else "") + "内容过长已截断"
    return 文本, 说明

def _未跟踪内容(目录, 相对路径, 上限=None):
    """未跟踪文件的「新增」式 diff；不是未跟踪则返回 None。

    只在文件能读、且确实是未跟踪时才返回内容。目录、二进制、
    读不到一律返回 None，交给调用方给普通提示。

    上限 默认取 diff行数上限，运行时读模块变量 —— 不写作默认参数，
    因为默认参数在函数定义时就求值，会把值焊死在那个时刻。
    """
    if 上限 is None:
        上限 = diff行数上限
    全 = os.path.join(目录, 相对路径)
    if os.path.islink(全):
        return None
    # 状态列表理论上只来自 git，但 取差异() 是公开函数，调用方也可能把
    # 手写的相对路径传进来。先确认最终文件仍在仓库内，并且不是符号链接：
    # 否则一个 `../密钥.txt` 或仓库内指向仓库外的 link 就会被当成未跟踪
    # 文件读进 diff，泄露仓库以外的内容。
    #
    # 用 realpath 而不是 abspath：abspath 只压平 `..`，不会解析路径中间
    # 的符号链接/目录联接。仓库里放一个 `链接 -> C:\Windows` 目录时，
    # `链接/win.ini` 的 abspath 仍在仓库前缀下，打开却读到仓库外。
    #
    # islink 必须在 realpath **之前**查：realpath 已经解析掉最后一节
    # 符号链接，查 realpath 的结果永远是 False（以前这里是一条死检查）。
    根 = os.path.realpath(目录)
    全绝对 = os.path.realpath(全)
    try:
        if os.path.commonpath(
                [os.path.normcase(根), os.path.normcase(全绝对)]
        ) != os.path.normcase(根):
            return None
    except ValueError:
        return None
    全 = 全绝对
    if not os.path.isfile(全):
        return None
    码, _出 = _跑(目录, ["ls-files", "--error-unmatch", "--", 相对路径])
    if 码 == 0:
        return None  # 已被 git 跟踪，不是未跟踪文件
    try:
        with open(全, "rb") as f:
            # **不能整份 read()**：未跟踪文件里躺着几百 MB 的日志/数据文件
            # 是很常见的（.gitignore 还没写），全读进内存再 splitlines，
            # 界面会直接卡死甚至 MemoryError。面板本来只显示前几千行，
            # 读够这些就行。
            原 = f.read(_未跟踪读取上限 + 1)
    except OSError:
        return None
    # 二进制文件不往文本框里塞
    if b"\x00" in 原[:1024]:
        return None
    # 编码：先 UTF-8，再试 GB18030（兼容 GBK/GB2312）。
    # 以前只认 UTF-8，GBK 编码的文件直接判「读不到」→ 面板显示
    # 「没有可显示的差异」，用户以为文件真的没改动（实测）。
    # GB18030 是超集，能覆盖绝大多数中文 Windows 下保存的文本。
    #
    # 用**增量解码器**：只读了前 2MB 时，末尾很可能切在半个汉字上，
    # 直接 decode() 会抛 UnicodeDecodeError，两种编码都失败 →
    # 大文件反而显示「没有差异」。增量解码在 final=False 时把不完整的
    # 尾字节留在缓冲里，不报错，也不影响前面已经解出来的内容。
    import codecs

    截了字节 = len(原) > _未跟踪读取上限
    喂 = 原[:_未跟踪读取上限] if 截了字节 else 原
    文本 = None
    for 编码 in ("utf-8", "gb18030"):
        try:
            解 = codecs.getincrementaldecoder(编码)()
            文本 = 解.decode(喂, final=not 截了字节)
            break
        except UnicodeDecodeError:
            continue
    if 文本 is None:
        return None
    # 单行超长（几 MB 没有换行）时只按行数截根本截不住：splitlines 只有 1 行，
    # 会把整段 2 MB 文本塞进 QPlainTextEdit 导致面板长时间卡住。
    # 再按字符数封顶（正常 4000 行远达不到这个量级）。
    单行截断 = len(文本) > _未跟踪显示字符上限
    if 单行截断:
        文本 = 文本[:_未跟踪显示字符上限]
    if 截了字节 and "\n" in 文本:
        # 丢掉最后那半行，别把截断处显示成一句完整的话
        文本 = 文本[:文本.rfind("\n") + 1]
    行集 = 文本.splitlines()
    头 = ["--- /dev/null", "+++ b/%s" % 相对路径, "@@ 新文件 @@"]
    体 = ["+%s" % 行 for 行 in 行集]
    if len(行集) > 上限:
        体 = 体[:上限]
        体.append("… 已截断（共 %d 行，只显示前 %d 行）" % (len(行集), 上限))
    elif 截了字节:
        体.append("… 文件太大，只读了前 %d MB" % (_未跟踪读取上限 // 1024 // 1024))
    elif 单行截断:
        体.append("… 单行太长，只显示前 %d 个字符" % _未跟踪显示字符上限)
    return "\n".join(头 + 体)
