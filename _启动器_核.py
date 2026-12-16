# -*- coding: utf-8 -*-
"""核.exe 的启动器：转发给同目录的 核.py。

为什么这么薄：zip 解压目录里**本来就有** 核.py，这个 exe 只做一件事 ——
用当前解释器、把 sys.argv 原样转交给 核.py 的 主入口()。
逻辑一份不抄，避免两处维护。

**为什么不能用 runpy.run_path**：PyInstaller --onefile 打出来的 exe
在临时目录解包后再跑，`runpy.run_path` 会把 核.py 当成顶层脚本执行；
而 核.py 顶部 `import codeop` 之类没问题，坏在 frozen 环境下
run_path 的 globals 隔离方式会让标准库模块解析走 PyInstaller 内部的
importer —— 稳妥起见，直接用 **子进程**：找到当前解释器，
`解释器 核.py 参数…`。多一次进程启动（约 100ms），换来与
「命令行直接跑 核.py」完全一致的运行环境，零特殊路径。

适用场景：命令行跑 .xht、看输出/报错（控制台版，保留黑窗）。
"""

import os
import subprocess
import sys


def _解释器命令(候选):
    """`py` 启动器要带 `-3`；python/python3 本身已是解释器，不能再塞 `-3`。"""
    if 候选 == "py":
        return ["py", "-3"]
    return [候选]


def _解释器合格(候选):
    """探测候选解释器能不能跑本项目（Python 3.12+）。

    注意不能在 python/python3 后面固定加 `-3`：Python 3.12 起已移除
    `-3` 选项，会直接报 Unknown option；只有 Windows 的 `py` 启动器
    才认 `-3`。
    """
    命令 = _解释器命令(候选) + [
        "-c",
        "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)",
    ]
    try:
        探 = subprocess.run(命令, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return 探.returncode == 0


def _找解释器():
    """优先 pythonw/pyw 的兄弟解释器；frozen 时 sys.executable 就是自身。"""
    if getattr(sys, "frozen", False):
        # PyInstaller 冻结时 sys.executable 是核.exe 自己，不是 Python。
        # 依次找：PATH 上的 py → python → python3
        for 候选 in ("py", "python", "python3"):
            if _解释器合格(候选):
                return _解释器命令(候选)
        return None
    return [sys.executable]


def 主():
    # 打包版看 exe 目录；源码直接跑看脚本目录（sys.executable 是 Python
    # 安装目录，不能拿来拼 核.py 的路径）。
    if getattr(sys, "frozen", False):
        这里 = os.path.dirname(os.path.abspath(sys.executable))
    else:
        这里 = os.path.dirname(os.path.abspath(__file__))
    目标 = os.path.join(这里, "核.py")
    if not os.path.exists(目标):
        print("找不到 %s" % 目标)
        print("核.exe 必须和 核.py 放在同一目录（解压 zip 后就是这样）。")
        return 2
    解释器 = _找解释器()
    if 解释器 is None:
        print("没找到 Python。zip 版需要 Python 3.12+，")
        print("或者改用完整打包版 HeLanguage-win64.exe（无需 Python）。")
        return 2
    命令 = 解释器 + [目标] + sys.argv[1:]
    # 不改变工作目录：用户从别处写 `核.exe 相对路径.xht` / 相对输出路径时，
    # 应当按调用者当前目录解析，和直接跑 `python 核.py` 一致。
    return subprocess.run(命令).returncode


if __name__ == "__main__":
    sys.exit(主())
