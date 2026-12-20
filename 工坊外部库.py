# -*- coding: utf-8 -*-
"""打包版外部 Python 库（本机 site-packages）探测、缓存与挂载。

从 核工坊Qt.py 拆出的纯 Python 逻辑：不依赖 Qt，可独立测试与复用。
核工坊Qt.py 保留同名薄封装，兼容旧调用与测试 monkeypatch。
"""

import json
import os
import subprocess
import sys
import tempfile

import 配置
import 版本控制


def 缓存路径():
    return os.path.join(配置.配置目录(), "外部库路径.json")


def 读缓存():
    """读打包版上次找到的本机 site-packages。

    只在 frozen 模式用；源码模式本来就能 import，不需要缓存。
    缓存里记录 Python 主次版本，升级运行时自动作废；路径不存在也作废。
    读不到/坏文件一律当作没缓存，继续走现场探测，不能影响启动。
    """
    if not getattr(sys, "frozen", False):
        return []
    try:
        with open(缓存路径(), encoding="utf-8-sig") as f:
            数据 = json.load(f)
        if not isinstance(数据, dict):
            return []
        版本 = "%d.%d" % sys.version_info[:2]
        if 数据.get("Python") != 版本:
            return []
        路径们 = 数据.get("路径")
        if not isinstance(路径们, list):
            return []
        结果 = []
        for 路径 in 路径们:
            if (isinstance(路径, str) and os.path.isdir(路径)
                    and 路径 not in 结果):
                结果.append(路径)
        return 结果
    except (OSError, ValueError, TypeError):
        return []


def 写缓存(路径们):
    """原子写外部库缓存；失败只当没缓存，绝不让启动失败。"""
    if not getattr(sys, "frozen", False) or not 路径们:
        return
    临时 = None
    try:
        目录 = 配置.配置目录()
        os.makedirs(目录, exist_ok=True)
        文件号, 临时 = tempfile.mkstemp(
            prefix=".外部库路径.", suffix=".tmp", dir=目录,
        )
        with os.fdopen(文件号, "w", encoding="utf-8", newline="\n") as f:
            json.dump({
                "Python": "%d.%d" % sys.version_info[:2],
                "路径": list(路径们),
            }, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(临时, 缓存路径())
        临时 = None
    except (OSError, ValueError, TypeError):
        if 临时 is not None:
            try:
                os.remove(临时)
            except OSError:
                pass


def 找本机site包():
    """找本机 Python 的 site-packages → [路径, …]。

    打包成单文件 exe 之后，`sys.executable` 指向 exe 自己，
    拿不到真正的 Python。所以依次试：
    1. 系统 Python（`py -3` / `python`）问它要
    2. 常见安装路径

    拿不到就返回空 —— 这条是**锦上添花**，不能因为它让界面起不来。

    打包版优先读上次的缓存：现场探测要起 `py -3 -c ...` 子进程，
    在冷启动时是最容易被杀毒软件拖慢的一步。
    """
    缓存 = 读缓存()
    if 缓存:
        return 缓存
    出 = []

    def 加(路径):
        # 只判断「存在且没重复」—— **不要**过滤「已在 sys.path 里」的。
        # 源码模式下本机 site-packages 本来就在 sys.path 里，
        # 过滤掉会让这个函数永远返回空，没法验证它到底找没找到。
        # 是否已在 sys.path，交给调用方（_装外部site包）判断。
        if 路径 and os.path.isdir(路径) and 路径 not in 出:
            出.append(路径)

    # ① 问系统 Python（最准 —— 版本、位置都对）
    for 命令 in (["py", "-3", "-c", "import sysconfig;print(sysconfig.get_paths()['purelib'])"],
                 ["python", "-c", "import sysconfig;print(sysconfig.get_paths()['purelib'])"],
                 ["python3", "-c", "import sysconfig;print(sysconfig.get_paths()['purelib'])"]):
        try:
            结果 = subprocess.run(命令, capture_output=True, text=True,
                                  timeout=10, encoding="utf-8",
                                  errors="replace",
                                  # 打包版从 pythonw 启动时，控制台子进程会
                                  # 闪一下黑窗；和运行/ git 用同一份标志。
                                  creationflags=版本控制.无窗口标志())
        except (OSError, subprocess.SubprocessError):
            continue
        if 结果.returncode == 0:
            路径 = (结果.stdout or "").strip()
            if 路径 and os.path.isdir(路径):
                加(路径)
                break

    # ② 常见安装路径兜底（按当前 Python 版本拼）
    版 = "Python%d%d" % (sys.version_info[0], sys.version_info[1])
    候选们 = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""),
                     "Programs", "Python", 版, "Lib", "site-packages"),
        os.path.join(os.environ.get("PROGRAMFILES", ""), 版, "Lib", "site-packages"),
        "C:\\" + 版 + "\\Lib\\site-packages",
    ]
    # 用户级（`pip install --user` 装的位置）
    候选们.append(os.path.join(
        os.environ.get("APPDATA", ""), "Python", 版, "site-packages"))
    for 路径 in 候选们:
        加(路径)
    if 出:
        写缓存(出)
    return 出


def 挂外部路径(路径们):
    """把一批真实存在的 site-packages 路径挂到 sys.path 末尾（去重）。"""
    加进来的 = []
    for 路径 in 路径们 or []:
        if not 路径 or 路径 in sys.path or not os.path.isdir(路径):
            continue
        sys.path.append(路径)      # 用 append：让 exe 自带的优先
        加进来的.append(路径)
    return 加进来的
