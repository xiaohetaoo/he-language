# -*- coding: utf-8 -*-
"""把一个 .xht 程序编译成独立的 exe（目标机器不用装 Python）。

原理
----
核语言本来就是「转译成 Python 再执行」，所以「编译成 exe」分三步：

1. **转译**：`.xht` → `.py`（走内核自己的转译器，产物能直接跑）
2. **包装**：把这个 `.py` 塞进一个小的启动器脚本，让 PyInstaller 把它当入口
3. **打包**：PyInstaller --onefile → 一个 exe

为什么要「包装」而不是直接打包 .py
--------------------------------
PyInstaller 会分析入口脚本的 import，把用到的东西打进去。
如果直接把用户的 `.py` 当入口，用户代码里 `import numpy` 之类的
第三方库会被自动收集（好），但**核语言自己的模块**（包管理器、映射表…）
不会 —— 那些是核语言运行时的部件，用户代码不一定用到。

包装脚本做三件事：
- 把用户代码作为**数据**（不是 import）带进 exe
- 启动时把用户代码 exec 进一个干净的 globals
- 保留 `__name__ == "__main__"` 的语义（用户代码里的 `if __name__` 要对）

为什么不做成「真编译」
----------------------
真编译（Cython / Nuitka）需要用户代码是合法 Python 且没有动态特性，
而核语言的产物里大量用中文标识符 —— Cython 不认非 ASCII 标识符。
所以走「转译 + 打包」这条路：产物仍是 Python 语义，
但**目标机器不需要 Python**。

边界（说清楚，别让人误以为能做更多）
------------------------------------
- exe 里**只有用户代码 + 核语言运行时**，不含 site-packages ——
  用户代码 `import numpy` 在没装 numpy 的机器上还是会失败
- 用户代码里的 `核导入 某某`（.xht 库）**不能**带进 exe ——
  那个库得单独打成 exe 或者改成 .py 一起收进来（见 --带库）
- 这是「编译」，不是「保护」：exe 里的 Python 源码可以被解出来。
  想保护代码得用 Cython 之类，那需要另一套工具链。
"""
import os
import shutil
import subprocess
import sys
import tempfile

# 本文件就在仓库根目录（不在 测试/ 里）—— 只退一层。
# 以前写成 dirname(dirname(...))，退成了 D:\dsh，于是 `素材/核图标.ico`
# 永远判成「不存在」→ 编出来的 exe **静默地用 PyInstaller 默认图标**。
根目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 根目录)

import 核  # noqa: E402
from 异常边界 import 可恢复异常


#: 包装脚本的模板。
#:
#: 用户代码作为**字符串**带进 exe（不是作为文件）——
#: 这样 PyInstaller 不会去分析用户代码的 import，
#: 用户代码里的第三方库就**不会被自动收集**（体积可控）。
#: 需要第三方库时用 `--带库 包名` 显式指定。
包装模板 = '''# -*- coding: utf-8 -*-
"""核语言程序的独立 exe 入口（由 测试/编译exe.py 自动生成，别手改）。

用户代码以**字符串**形式带在这个文件里。启动时：
1. 建一个干净的 globals（`__name__` 设成 "__main__"，
   用户代码里的 `if __name__ == "__main__":` 要能触发）
2. 编译并执行
3. 异常交给 Python 默认的处理（traceback 打到 stderr）
"""
import sys


def 准备输出():
    """把 stdout/stderr 改成 UTF-8（管道/重定向时）。

    为什么必须有这一段（实测踩到的）：
    源码跑 `py 核.py 程序.xht` 时，内核的 主入口() 会调 准备输出()，
    管道里的中文是 **UTF-8**；但编出来的 exe 直接 exec 用户代码，
    绕过了内核的启动流程 —— 管道里的中文变成 **GBK**。
    于是同一个程序，源码跑和 exe 跑的输出编码不一样，
    在 PowerShell 里接管道时中文乱码。

    这里内联一份最小版（不 import 内核 —— 那会把整个内核打进 exe，
    体积从 7 MB 涨到 100 MB+）。
    """
    for 流 in (sys.stdout, sys.stderr):
        if 流 is None:
            continue
        try:
            if 流.isatty():
                # 控制台里保持系统默认（改了可能与实际代码页不一致反而更糟）
                流.reconfigure(errors="replace")
                continue
            编码 = (getattr(流, "encoding", "") or "").lower()
            编码 = 编码.replace("-", "").replace("_", "")
            if 编码 != "utf8":
                流.reconfigure(encoding="utf-8", errors="replace")
            else:
                流.reconfigure(errors="replace")
        except 可恢复异常:
            pass


def 准备输入():
    """stdin 也按 UTF-8 读，否则中文输入进去是乱码。"""
    流 = getattr(sys, "stdin", None)
    if 流 is None:
        return
    try:
        if 流.isatty():
            return
        编码 = (getattr(流, "encoding", "") or "").lower()
        编码 = 编码.replace("-", "").replace("_", "")
        if 编码 != "utf8":
            流.reconfigure(encoding="utf-8", errors="replace")
    except 可恢复异常:
        pass


#: 用户代码（转译后的 Python）
用户代码 = %r


def 主():
    准备输出()
    准备输入()
    globals_ = {
        "__name__": "__main__",
        "__file__": %r,
        "__doc__": None,
        "__builtins__": __builtins__,
    }
    代码 = compile(用户代码, %r, "exec")
    exec(代码, globals_)


if __name__ == "__main__":
    sys.exit(主() or 0)
'''


class 编译错误(Exception):
    """编译失败。"""


def 转译(源码, 文件名="<编译>"):
    """转译成 Python 源码。转译出错就抛 编译错误。"""
    try:
        return 核.转译(源码, 文件名)
    except 可恢复异常 as e:  # noqa: BLE001
        raise 编译错误("转译失败：%s" % e)


def 找解释器():
    """找能跑 PyInstaller 的 python。"""
    # 打包成 exe 后 sys.executable 是 核工坊.exe，不是 Python 解释器；
    # 拿它去跑 `-m PyInstaller` 会重新拉起界面进程并一直挂到超时。
    if sys.executable and not getattr(sys, "frozen", False):
        return sys.executable
    return shutil.which("python") or shutil.which("py")


def 解释器命令(解释器):
    """返回用该解释器运行模块的 argv 前缀。

    Windows 的 `py` 启动器不带 `-3` 时会按系统配置挑默认版本，
    若机器上还装着旧版 Python 2 / 旧环境，`py -m PyInstaller`
    会落空或装到别的解释器里。这里只给 `py` / `py.exe` 补 `-3`，
    真正的 `python.exe` / 路径不动。
    """
    if not 解释器:
        return []
    if os.path.basename(解释器).lower() in ("py", "py.exe"):
        return [解释器, "-3"]
    return [解释器]


def 编译(源路径, 产物路径=None, 控制台=True, 带库=(), 超时=1800):
    """把一个 .xht 编译成 exe。返回 (成功, 说明)。

    `带库` 是要额外收进 exe 的 Python 包名（比如 ("numpy",)）。
    不带的话，用户代码里 `import numpy` 在目标机器上会失败。
    """
    if not os.path.isfile(源路径):
        return False, "找不到源文件：%s" % 源路径

    try:
        源码 = 核.读源码(源路径)
    except (OSError, UnicodeDecodeError) as e:
        return False, "读不了 %s：%s" % (源路径, e)

    # 先转译并**编译一次** —— 语法错就别浪费几分钟打包了
    try:
        译 = 转译(源码, 源路径)
        compile(译, 源路径, "exec")
    except (编译错误, SyntaxError) as e:
        return False, "转译/语法有问题，没打包：%s" % e

    产物路径 = 产物路径 or os.path.splitext(源路径)[0] + ".exe"
    # 目标已经是文件夹时直接说清楚：继续走会在最后 os.replace 到目录上
    # 抛 IsADirectoryError，用户只看到一句「打好了但写不进目标位置」，
    # 还得自己猜是路径问题。
    if os.path.isdir(产物路径):
        return False, (
            "输出目标是文件夹，不能当 exe 文件名用：%s\n"
            "        请换一个以 .exe 结尾的文件名。" % 产物路径)
    if 产物路径.endswith((".", " ")):
        return False, (
            "输出文件名结尾不能是点或空格（Windows 会把它悄悄吃掉）：%s"
            % 产物路径)
    # **绝不能把 exe 写到源文件上**：`核编译 甲.xht -o 甲.xht` 以前会
    # 一路走到 shutil.copy2，把源码换成一堆二进制，源文件不可逆地没了。
    # 输出后缀是 .xht 也一并拦住 —— 那多半是选错了目标，不该覆盖别人的源码。
    同文件 = False
    try:
        同文件 = os.path.exists(产物路径) and os.path.samefile(源路径, 产物路径)
    except OSError:
        同文件 = (os.path.normcase(os.path.abspath(产物路径))
                  == os.path.normcase(os.path.abspath(源路径)))
    if 同文件 or 产物路径.lower().endswith(核.扩展名):
        return False, (
            "输出文件不能是 .xht 源文件（%s）。\n"
            "        请换成 .exe 结尾的名字，否则源码会被 exe 覆盖掉。"
            % 产物路径)
    产物目录 = os.path.dirname(os.path.abspath(产物路径))
    if 产物目录 and not os.path.isdir(产物目录):
        try:
            os.makedirs(产物目录, exist_ok=True)
        except OSError as e:
            # 目标目录不可写 / 路径里有同名文件 / 盘符不存在：
            # 不拦的话会从命令行甩一段英文 traceback，GUI 里又只剩
            # 「编译失败」四个字，用户不知道是目录的问题。
            return False, (
                "建不了输出目录：%s\n"
                "        目标目录：%s\n"
                "        换一个有写权限的目录，或先手动建好它。"
                % (e.strerror or e, 产物目录))

    暂存 = tempfile.mkdtemp(prefix="核编译_")
    try:
        入口 = os.path.join(暂存, "入口.py")
        with open(入口, "w", encoding="utf-8", newline="\n") as f:
            f.write(包装模板 % (译, os.path.basename(源路径),
                               os.path.basename(源路径)))

        名 = os.path.splitext(os.path.basename(产物路径))[0]
        解释器 = 找解释器()
        前缀 = 解释器命令(解释器)
        if not 前缀:
            # subprocess 收到 [None, ...] 会抛 TypeError（不是 OSError），
            # 之前的 except 抓不到，命令行就甩一段 traceback。
            return False, "找不到可用的 Python 解释器，装不了 PyInstaller。"
        命令 = 前缀 + [
            "-m", "PyInstaller",
            "--noconfirm", "--clean",
            "--onefile",
            "--console" if 控制台 else "--windowed",
            "--name", 名,
            "--distpath", os.path.join(暂存, "dist"),
            "--workpath", os.path.join(暂存, "build"),
            "--specpath", 暂存,
        ]
        if os.path.isfile(os.path.join(根目录, "素材", "核图标.ico")):
            命令 += ["--icon", os.path.join(根目录, "素材", "核图标.ico")]
        for 库 in 带库:
            命令 += ["--hidden-import", 库]

        命令.append(入口)

        try:
            结果 = subprocess.run(
                命令, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=超时,
                # GUI 里点「编译成 exe」时别闪出黑色控制台窗口
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            return False, "打包超时（>%d 秒）" % 超时
        except OSError as e:
            return False, "调 PyInstaller 失败：%s" % e

        打包出来 = os.path.join(暂存, "dist", 名 + ".exe")
        if 结果.returncode != 0 or not os.path.isfile(打包出来):
            出 = ((结果.stdout or "") + (结果.stderr or "")).strip()
            return False, "PyInstaller 失败：\n%s" % 出[-1200:]

        try:
            # 先复制到目标目录里的临时名，再原子替换：直接 copy2 到
            # 一个已存在的 exe 上，中途磁盘满/断电会把旧 exe 截成半个，
            # 旧的不能用、新的也不完整。临时文件与目标同盘，replace 原子。
            临时产物 = 产物路径 + ".新"
            序 = 1
            # 固定 `.新` 可能正好是用户自己的文件；先换成唯一名，
            # 不能让 copy2 把它覆盖掉。
            while os.path.lexists(临时产物):
                临时产物 = 产物路径 + ".新.%d" % 序
                序 += 1
            try:
                shutil.copy2(打包出来, 临时产物)
                os.replace(临时产物, 产物路径)
            finally:
                try:
                    if os.path.lexists(临时产物):
                        os.remove(临时产物)
                except OSError:
                    pass
        except OSError as e:
            # 目标 exe 正开着（Windows 不允许覆盖运行中的 exe）、
            # 或者产物目录没有写权限。以前这层异常直接冒出去 →
            # 命令行甩一段英文 traceback；GUI 里只看到「编译失败」没原因。
            return False, (
                "打好了但写不进目标位置：%s\n"
                "        目标：%s\n"
                "        如果是「另一个程序正在使用此文件」，"
                "先把那个 exe 关掉再编译。" % (e.strerror or e, 产物路径))
        大小 = os.path.getsize(产物路径)
        return True, "已生成 %s（%d 字节）" % (产物路径, 大小)
    finally:
        shutil.rmtree(暂存, ignore_errors=True)
