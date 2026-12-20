# -*- coding: utf-8 -*-
"""核工坊.exe 的启动器：无黑窗地拉起同目录的 核工坊Qt.py。

为什么要单独一个文件而不是共用：两个 exe 的差别是控制台属性 ——
`核.exe` 要保留控制台（跑 .xht 看输出），`核工坊.exe` 必须无控制台
（双击开界面，不能闪黑窗）。PyInstaller 的 --noconsole 是**打包期**
属性，一个 exe 只能选一种，所以源码分两个文件。

**为什么用子进程而不是 runpy**：见 _启动器_核.py 的说明 ——
frozen 环境里 run_path 跑 核工坊Qt.py 会在标准库导入上出问题。
子进程方案让 exe 的行为与 `pythonw 核工坊Qt.py` 完全一致。

适用场景：双击开界面、被系统「打开方式」关联（能接住 .xht 路径参数）。
"""

import os
import subprocess
import sys
from 异常边界 import 可恢复异常


def _解释器合格(候选):
    """探测候选解释器：Python 3.12+ 且能 import PySide6。

    以前只跑 `--version` 看返回码：`python`/`python3` 指向 Python 2 时
    也可能返回 0，或者选到没装 PySide6 的解释器，界面进程启动后静默
    失败（无控制台，用户什么都看不到）。
    """
    码 = (
        "import sys; raise SystemExit("
        "0 if sys.version_info >= (3, 12) else 1)"
    )
    try:
        探 = subprocess.run(
            [候选, "-c", 码],
            capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if 探.returncode != 0:
            return False
        探2 = subprocess.run(
            [候选, "-c", "import PySide6"],
            capture_output=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return 探2.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _找解释器():
    """无控制台版优先 pythonw / pyw；找不到再退普通解释器。

    注意 pyw 不是「py -w」：pyw.exe 是 Windows py 启动器自带的
    无控制台版本（py launcher 的 GUI twin），直接整名调用。
    """
    if getattr(sys, "frozen", False):
        for 候选 in ("pythonw", "pyw", "python", "py"):
            if _解释器合格(候选):
                return [候选]
        return None
    # 源码/zip 目录跑时优先同目录 pythonw.exe；有些精简/嵌入式
    # Python 发行版没有 pythonw.exe，直接 Popen 会抛 FileNotFoundError，
    # 退到当前解释器（最坏只是多一个控制台窗，总比起不来强）。
    同目录 = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if os.path.isfile(同目录):
        return [同目录]
    return [sys.executable]


def _报错对话框(标题, 内容):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, 内容, 标题, 0x00000010)
    except 可恢复异常:
        pass


def _转绝对参数(参数, 基准=None):
    """把相对路径参数按启动器当前目录转成绝对路径（子进程 cwd 要切到 exe 目录）。"""
    基 = os.path.abspath(基准 or os.getcwd())
    出 = []
    for 项 in 参数:
        if not 项 or 项.startswith("-") or os.path.isabs(项):
            出.append(项)
        else:
            出.append(os.path.abspath(os.path.join(基, 项)))
    return 出


def 主():
    # 打包版：exe 与 核工坊Qt.py 同目录（sys.executable 所在处）。
    # 源码直接跑：__file__ 所在处才是脚本目录，sys.executable 是 Python
    # 安装目录，拿它拼路径永远找不到目标。
    if getattr(sys, "frozen", False):
        这里 = os.path.dirname(os.path.abspath(sys.executable))
    else:
        这里 = os.path.dirname(os.path.abspath(__file__))
    目标 = os.path.join(这里, "核工坊Qt.py")
    if not os.path.exists(目标):
        _报错对话框("核工坊",
                    "找不到 %s\n\n核工坊.exe 必须和 核工坊Qt.py 放在同一目录"
                    "（解压 zip 后就是这样）。" % 目标)
        return 2
    解释器 = _找解释器()
    if 解释器 is None:
        _报错对话框("核工坊",
                    "没找到 Python。\n\nzip 版需要 Python 3.12+；"
                    "不装 Python 请用完整打包版 HeLanguage-win64.exe。")
        return 2
    命令 = 解释器 + [目标] + _转绝对参数(sys.argv[1:])
    # 界面进程：detached，关闭启动器也不影响窗口
    subprocess.Popen(命令, cwd=这里,
                     creationflags=subprocess.CREATE_NO_WINDOW)
    return 0


if __name__ == "__main__":
    sys.exit(主())
