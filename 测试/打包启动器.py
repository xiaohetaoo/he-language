# -*- coding: utf-8 -*-
"""给源码 zip 版做两个 exe 启动器：核.exe、核工坊.exe。

解决什么问题：
  zip 版解压后要双击 核工坊.cmd 才能开界面。cmd 会**闪一下黑窗口**，
  而且「双击 .xht → 打开方式 → 核工坊」这种系统关联没法指向 .cmd
  （关联要求 exe/com，还要一个能接住文件参数的入口）。

做法（刻意保持极简）：
  PyInstaller --onefile 打 启动器.py，它只是在**无控制台**地把工作
  转交给同目录的 核.py / 核工坊Qt.py。真正的逻辑一个字都不复制 ——
  解压目录里有 核.py，启动器只负责「用同一个 Python 解释器、
  把 sys.argv 原样传过去」。

  · 核.exe    → 等价 `py -3 核.py 参数…`（控制台版，能看输出/报错）
  · 核工坊.exe → 等价 `pythonw 核工坊Qt.py 参数…`（无黑窗，双击 .xht 的关联目标）

用法：
    py -3 测试/打包启动器.py            核核 打两个 exe 到 dist/启动器/
    py -3 测试/打包启动器.py --验包     核核 打完各自跑一遍自检

产物：
    dist/启动器/核.exe          约 7 MB
    dist/启动器/核工坊.exe      约 7 MB
（zip 版本身不含它们 —— 它们是**可选**的免黑窗附件；用户没有 Python
 时仍然要用 106 MB 的完整打包版 HeLanguage-win64.exe。）
"""
from 测试工具 import 临时目录  # noqa: E402
import os
import shutil
import subprocess
import sys
import tempfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

import 核  # noqa: E402  （只为读 版本号）

输出根 = os.path.join(根目录, "dist", "启动器")
工作根 = os.path.join(tempfile.gettempdir(), "启动器打包_" + 核.版本)


def 打一个(源文件, exe名, 无控制台):
    """PyInstaller 单文件打一个启动器。"""
    os.makedirs(输出根, exist_ok=True)
    exe = os.path.join(输出根, exe名)
    命令 = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--name", exe名,
        "--distpath", 输出根,
        "--workpath", os.path.join(工作根, exe名),
        "--specpath", os.path.join(工作根, exe名),
        "--noupx",
        "--clean", "-y",
    ]
    if 无控制台:
        命令.append("--noconsole")
    命令.append(源文件)
    print("== 打包 %s ==" % exe名)
    结果 = subprocess.run(命令, cwd=根目录)
    if 结果.returncode != 0:
        print("!! PyInstaller 失败（%s）" % 结果.returncode)
        return None
    if not os.path.exists(exe) and not os.path.exists(exe + ".exe"):
        # PyInstaller 在 Windows 上给产物自动补 .exe
        print("!! 没找到产物：%s" % exe)
        return None
    if not os.path.exists(exe):
        exe = exe + ".exe"
    大小 = os.path.getsize(exe)
    print("   %s = %.1f MB" % (exe名, 大小 / 1048576))
    return exe


def 验一个(exe, 参数, 期望词, 要输出=True):
    """跑一下 exe，确认它真的把活转交给了同目录的 .py。"""
    import time
    环境 = dict(os.environ, PYTHONIOENCODING="utf-8")
    # 启动器要在**解压目录**的语境下工作：把 exe 复制到一个含 核.py 的目录
    试验 = 临时目录(prefix="启动器验证_")
    # 模拟 zip 解压后的样子：按唯一的文件清单拷齐核心代码，
    # 避免内核拆分后漏拷 核命令行.py / 核对照表.py 等模块。
    sys.path.insert(0, 这里)
    import 文件清单
    for 名 in 文件清单.启动器验证清单():
        if os.path.isfile(os.path.join(根目录, 名)):
            shutil.copy2(os.path.join(根目录, 名), 试验)
    for 子 in ("素材",):
        shutil.copytree(os.path.join(根目录, 子), os.path.join(试验, 子),
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    目标 = os.path.join(试验, os.path.basename(exe))
    shutil.copy2(exe, 目标)

    起 = time.time()
    try:
        结果 = subprocess.run([目标] + 参数, cwd=试验, env=环境,
                              capture_output=True, timeout=60,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        输出 = (结果.stdout or b"").decode("utf-8", "replace") + \
               (结果.stderr or b"").decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        print("  !! 超时：%s %s" % (os.path.basename(exe), 参数))
        shutil.rmtree(试验, ignore_errors=True)
        return False
    耗时 = time.time() - 起
    好 = 期望词 in 输出
    print("  %s %s → %s（%.1f 秒）"
          % (os.path.basename(exe), " ".join(参数),
             "ok" if 好 else "!!", 耗时))
    if not 好:
        print("     期望 %r，实际输出：%r" % (期望词, 输出[:200]))
    if 要输出 and not 好:
        print("     完整输出：%r" % 输出[:400])
    shutil.rmtree(试验, ignore_errors=True)
    return 好


def _zip清单里的py():
    """启动器验证该拷哪些模块 —— 从 `测试/文件清单.py` 派生。

    **为什么要有唯一来源**：以前这里手写 13 个模块名，
    这几轮新增了 9 个模块没跟上，`核工坊Qt.py` 现在 `import 静态检查`，
    缺了就在 pythonw（无控制台）里静默退出 —— 启动器返回 0 看着像成功，
    其实界面根本没起来。
    """
    try:
        from 文件清单 import 启动器验证清单
    except ImportError:
        import os as _os
        import sys as _sys
        _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
        from 文件清单 import 启动器验证清单
    return list(启动器验证清单())


def _pythonw进程表():
    """返回 [(进程号, 命令行), …] —— 当前所有 pythonw.exe。

    **用 PowerShell 的 `Get-CimInstance`，不是 `wmic`** ——
    `wmic` 在 Windows 11 已被移除（这台机器上就没有），
    用它的话这个函数永远返回空表，「确认是我们这个界面」的检查必然失败。
    实测踩过：启动器退出码 0、界面确实起来了，检查却报「没找到进程」。

    两种手段都拿不到时返回 `None`（不是空表）—— 调用方据此降级成
    「只查进程名」的弱检查并**明确说一声**，不能静默降级。
    """
    import json
    import subprocess

    ps = ("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" "
          "| Select-Object ProcessId,CommandLine "
          "| ConvertTo-Json -Compress")
    try:
        查 = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=25)
    except (OSError, subprocess.SubprocessError):
        return None
    出文本 = (查.stdout or "").strip()
    if 查.returncode != 0 or not 出文本:
        return None
    try:
        数据 = json.loads(出文本)
    except (ValueError, TypeError):
        return None
    # 单个结果时 ConvertTo-Json 给的是对象不是数组
    if isinstance(数据, dict):
        数据 = [数据]
    出 = []
    for 项 in 数据:
        if not isinstance(项, dict):
            continue
        号 = str(项.get("ProcessId", "")).strip()
        命令行 = str(项.get("CommandLine") or "")
        if 号.isdigit():
            出.append((号, 命令行))
    return 出


def _查界面进程(试验目录):
    """试验目录里那个 核工坊Qt.py 界面进程活着吗？

    判定标准（三条都要满足）：
      · 是 pythonw.exe
      · 命令行里有 `核工坊Qt.py`
      · 命令行里有**试验目录**（是这次验证拉起的，不是别处的）

    这样才叫「确认真的做到了」—— 启动器退出码 0 不代表界面起来了
    （pythonw 无控制台，出了错也是静默的）。
    """
    试验目录 = os.path.normcase(os.path.abspath(试验目录))
    表 = _pythonw进程表()
    if 表 is None:
        # **拿不到命令行 → 降级成「只查进程名」并明确说一声**。
        # 不能静默降级成弱检查（那正是我们要修的问题）。
        print("     （注意：拿不到进程命令行，只能查进程名 —— 弱检查）")
        import subprocess
        try:
            查 = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq pythonw.exe"],
                capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            return False
        return "pythonw.exe" in (查.stdout or "")
    for 号, 命令行 in 表:
        命令行 = os.path.normcase(命令行)
        if "核工坊qt.py" in 命令行 and 试验目录 in 命令行:
            return True
    return False


def _杀界面进程(试验目录):
    """只杀试验目录里那个界面进程。

    **不能** `taskkill /IM pythonw.exe /F` —— 那会把用户机器上
    **别的** pythonw 进程一起杀掉（可能是用户正在跑的别的程序）。
    """
    import subprocess
    试验目录 = os.path.normcase(os.path.abspath(试验目录))
    表 = _pythonw进程表()
    if 表 is None:
        # 拿不到命令行就没法精确杀 —— 宁可留着（用户自己关），
        # 也不能 `taskkill /IM pythonw.exe /F` 误杀别的程序。
        return
    for 号, 命令行 in 表:
        命令行 = os.path.normcase(命令行)
        if "核工坊qt.py" in 命令行 and 试验目录 in 命令行:
            try:
                subprocess.run(["taskkill", "/PID", 号, "/F"],
                               capture_output=True, timeout=15)
            except (OSError, subprocess.SubprocessError):
                pass


def 验界面(exe):
    """核工坊.exe 的验证：在**完整 zip 布局**下跑，确认界面进程活着。

    之前只拷 4 个文件验证会误报：核工坊Qt.py 启动要 import 主题/编辑器等
    一整套模块，缺任何一个都会在 pythonw（无控制台）里静默退出——
    启动器本身返回 0，看起来像成功了，其实界面根本没起来。
    所以这里的试验目录必须按 zip 的真实文件清单拷全。
    """
    import time
    环境 = dict(os.environ, PYTHONIOENCODING="utf-8")
    试验 = 临时目录(prefix="启动器验证_")
    # **从 打包Zip.py 的真实清单派生**，不手写。
    #
    # 原来这里手写了 13 个模块名，后来几轮新增了 作用域 / 静态检查 /
    # 格式化 / 补语言 / 编译exe / 依赖声明 / pypi映射 / 导出 / 包管理器
    # 九个模块，清单没跟上 —— `核工坊Qt.py` 现在 `import 静态检查`，
    # 缺了就在 pythonw（无控制台）里静默退出。
    # 实测：启动器退出码 0、界面进程没起来，而直接 `py -3 核工坊Qt.py`
    # 完全正常 —— 不是代码问题，是验证环境缺文件。
    模块 = _zip清单里的py()
    for 名 in 模块:
        shutil.copy2(os.path.join(根目录, 名), 试验)
    for 子 in ("素材", "例子"):
        shutil.copytree(os.path.join(根目录, 子), os.path.join(试验, 子),
                        dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))
    目标 = os.path.join(试验, os.path.basename(exe))
    shutil.copy2(exe, 目标)

    环境["核工坊_配置目录"] = os.path.join(试验, "_配置")
    try:
        结果 = subprocess.run([目标], cwd=试验, env=环境,
                              capture_output=True, timeout=60,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        if 结果.returncode != 0:
            print("  核工坊.exe → !!（退出码 %d）" % 结果.returncode)
            错 = ((结果.stderr or b"") + (结果.stdout or b"")).decode(
                "utf-8", "replace")
            print("     %r" % 错[:300])
            return False
        time.sleep(10)
        # **确认真的做到了**，不能只看「有 pythonw.exe 在跑」：
        #
        # ① 用户机器上可能有**别的** pythonw 进程（另一个 Python 程序），
        #    只查进程名会把「别人的进程」当成「我们的界面」，误报成功。
        # ② 所以要拿**命令行**确认：这个进程跑的是 核工坊Qt.py，
        #    而且路径在试验目录里（是这次验证拉起的，不是别处的）。
        活 = _查界面进程(试验)
        if 活:
            print("  核工坊.exe → ok（启动器退出 0，界面进程在跑且确认是我们的）")
        else:
            print("  核工坊.exe → !!（启动器退出 0，但没找到跑 核工坊Qt.py 的进程）")
            print("     可能原因：模块缺失导致 pythonw 静默退出")
            print("     排查：跑 测试/清单一致性.py 看清单有没有漏")
        return 活
    except subprocess.TimeoutExpired:
        print("  核工坊.exe → !! 超时")
        return False
    finally:
        # **只杀自己拉起的那个**，不能 `taskkill /IM pythonw.exe /F` ——
        # 那会把用户机器上**别的** pythonw 进程一起杀掉。
        _杀界面进程(试验)
        shutil.rmtree(试验, ignore_errors=True)


def 主():
    参数 = sys.argv[1:]
    只验 = "--验包" in 参数 and os.path.exists(
        os.path.join(输出根, "核.exe")) and os.path.exists(
        os.path.join(输出根, "核工坊.exe"))

    if not 只验:
        # 启动器源码就在仓库根目录（zip 里也有），打出来的 exe 只是转发器
        e1 = 打一个(os.path.join(根目录, "_启动器_核.py"), "核", 无控制台=False)
        e2 = 打一个(os.path.join(根目录, "_启动器_核工坊.py"),
                   "核工坊", 无控制台=True)
        if not e1 or not e2:
            return 1

    全好 = True
    if "--验包" in 参数 or not 只验:
        print("== 自检 ==")
        # 核.exe：控制台转发，直接比输出
        全好 &= 验一个(os.path.join(输出根, "核.exe"),
                     [os.path.join(根目录, "例子", "01_你好.xht")], "你好世界")
        # 核工坊.exe：无控制台、Popen 拉起界面后自己退出 —— stdout 是空的。
        # 验证方式：跑一次，等界面进程出现并正常存活 3 秒，再收尾。
        全好 &= 验界面(os.path.join(输出根, "核工坊.exe"))

    print()
    if 全好:
        print("启动器就绪：%s" % 输出根)
        print("放进 zip 的顶层即可：核.exe（命令行）、核工坊.exe（界面）")
        return 0
    print("!! 有失败项")
    return 1


if __name__ == "__main__":
    sys.exit(主())
