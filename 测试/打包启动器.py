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
    试验 = tempfile.mkdtemp(prefix="启动器验证_")
    # 模拟 zip 解压后的样子：只放最少的东西
    for 名 in ("核.py", "核工坊Qt.py", "启动器.py", "配置.py"):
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
    """从 `测试/打包Zip.py` 的 `文件清单` 里读出源码包会装哪些 .py。

    **直接 import 那个元组**，不用正则去猜 ——
    正则版漏了 `查找对话框.py` / `_启动Qt.py`（下划线开头被过滤规则误伤），
    而清单里明明有。

    为什么要跟 zip 清单走：
    这个函数给 `验界面` 拷试验目录用，清单漏一个模块，界面就在 pythonw
    （无控制台）里静默退出 —— 启动器返回 0 看着像成功，其实界面没起来。
    实测漏了 `静态检查.py` 就这样（`核工坊Qt.py` 现在 import 它）。

    读不到就退回一份兜底清单（核心模块必须有）。
    """
    import importlib.util
    路径 = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "测试", "打包Zip.py")
    名们 = []
    try:
        spec = importlib.util.spec_from_file_location("_打包Zip清单", 路径)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        清单 = getattr(m, "文件清单", ())
        名们 = [x for x in 清单
                if isinstance(x, str) and x.endswith(".py")]
    except Exception:  # noqa: BLE001 - 读不到就用兜底
        名们 = []
    # 保底：核心模块一定要有（读不到清单时至少不误报）
    for 必须 in ("核.py", "核工坊Qt.py", "编辑器.py", "主题.py", "配置.py",
                 "设置窗口Qt.py", "查找对话框.py", "快速打开.py",
                 "帮助窗口.py", "版本控制.py", "版本控制窗口.py",
                 "启动器.py", "_启动Qt.py", "静态检查.py", "作用域.py"):
        if 必须 not in 名们:
            名们.append(必须)
    return 名们


def 验界面(exe):
    """核工坊.exe 的验证：在**完整 zip 布局**下跑，确认界面进程活着。

    之前只拷 4 个文件验证会误报：核工坊Qt.py 启动要 import 主题/编辑器等
    一整套模块，缺任何一个都会在 pythonw（无控制台）里静默退出——
    启动器本身返回 0，看起来像成功了，其实界面根本没起来。
    所以这里的试验目录必须按 zip 的真实文件清单拷全。
    """
    import time
    环境 = dict(os.environ, PYTHONIOENCODING="utf-8")
    试验 = tempfile.mkdtemp(prefix="启动器验证_")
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
        查 = subprocess.run(["tasklist", "/FI", "IMAGENAME eq pythonw.exe"],
                            capture_output=True, text=True, timeout=15)
        活 = "pythonw.exe" in (查.stdout or "")
        print("  核工坊.exe → %s（启动器退出 0，界面进程%s）"
              % ("ok" if 活 else "!!",
                 "在跑" if 活 else "没起来（pythonw 静默退出）"))
        return 活
    except subprocess.TimeoutExpired:
        print("  核工坊.exe → !! 超时")
        return False
    finally:
        try:
            subprocess.run(["taskkill", "/IM", "pythonw.exe", "/F"],
                           capture_output=True, timeout=15)
        except Exception:
            pass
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
