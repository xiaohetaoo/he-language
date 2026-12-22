# -*- coding: utf-8 -*-
"""把核工坊 Qt 版打包成 Windows exe。

与 tkinter 版打包（测试/打包.py）并存，互不影响，便于回退。

用法：
    python 测试/打包Qt.py              文件夹形式（默认，启动快）
    python 测试/打包Qt.py --单文件       单文件（兼容旧分发）
    python 测试/打包Qt.py --目录         文件夹形式（兼容旧命令）
    python 测试/打包Qt.py --控制台       保留控制台窗口（排查问题用）

产物：dist/核工坊Qt/核工坊Qt.exe（默认文件夹形式）
      dist/核工坊Qt.exe（--单文件）

注意：
  · PySide6 体积大，exe 约 65-80 MB，属正常
  · 必须带 --collect-all PySide6，否则 Qt 插件（平台/样式）缺文件
  · 打包后会自动让 exe 跑一次 --自检界面，验证资源完整
"""
from 测试工具 import 临时目录  # noqa: E402

import os
import shutil
import subprocess
import sys

# 构建信息.py 在项目根目录，而本脚本在 测试/ 下：直接
# `python 测试/打包Qt.py` 运行时 sys.path[0] 是「测试」目录，
# 不加根目录会 ModuleNotFoundError（2026-12-21 起 CI 打包冒烟因此失败）。
_根目录 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _根目录 not in sys.path:
    sys.path.insert(0, _根目录)

import 文件清单  # noqa: E402
import 构建信息  # noqa: E402


_BUILD说明 = """# build/

PyInstaller 的**中间文件** —— 可以随时删掉重建。

## 里面有什么

`核工坊Qt/` —— PyInstaller 打包时的工作目录：
- 分析出的依赖清单
- 收集的二进制资源
- 生成的启动代码

## 为什么要它

PyInstaller 打包要几分钟，其中大部分时间花在「分析依赖 + 收集资源」上。
保留 `build/` 的话下次打包能复用这部分结果，快一些。

## 什么时候该删

- **打包报错之后**：中间文件可能已损坏，删掉重打更干净
- **磁盘紧张时**：约 100 MB，删了不影响任何功能（`dist/` 里的产物不受影响）
- **发版归档前**：`测试/归档版本.py` 会指纹校验源码树，
  `build/` 里的东西不该混进去

清理命令：

```bash
Remove-Item -Recurse -Force build
```

删掉是安全的 —— 下次 `python 测试/打包Qt.py` 会自动重建。
本文件由打包脚本自动生成（目录被清掉后重新放一份）。
"""


def _写build说明():
    """build/ 被清掉后重新放一份 说明.md（约定 2：每个目录都要有）。"""
    目录 = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "build")
    if not os.path.isdir(目录):
        return          # 还没打包过，目录不存在是正常的
    try:
        with open(os.path.join(目录, "说明.md"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(_BUILD说明)
    except OSError:
        pass            # 写不了不该让打包失败

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
产物名 = "核工坊Qt"


def 打包排除模块():
    """入口脚本由 PyInstaller 直接分析，旧 Tk 启动器不参与 Qt 打包。"""
    return {"_启动Qt.py", "启动器.py"}


def 打包模块清单():
    """隐藏导入清单：从 `文件清单.核心代码` 派生，新增模块不会漏打。

    运行时动态导入的模块（函数内 import、按名字 import）PyInstaller
    静态分析看不到，必须逐个显式声明；以前这里手写列表已经漏过新拆分的
    工坊/编辑器/内核模块，改为单一来源派生。
    """
    排除 = 打包排除模块()
    return [名[:-3] for 名 in 文件清单.核心代码
            if 名.endswith(".py") and 名 not in 排除]


def 打包资源代码清单():
    """随包分发的源码文件：从 `文件清单.核心代码` 派生，保证解释模式可读。

    旧 Tk 的 `启动器.py` 也一并带上作为完整核心源码，不影响启动导入。
    `_启动Qt.py` 是入口，不重复作为数据文件塞进包根。
    """
    return [名 for 名 in 文件清单.核心代码
            if 名.endswith(".py") and 名 != "_启动Qt.py"]


def 找解释器():
    return sys.executable or "python"


def 清理残留进程(名="核工坊Qt"):
    """打包前先杀掉还在跑的旧 exe。

    PyInstaller 要覆盖 dist 里那个 exe，若上一次打出来的程序还开着
    （或者运行用户程序时留下的孤儿进程还活着），文件就被锁住，
    构建会在链接/替换那一步失败，报一句很难懂的
    「Permission denied」。与其让用户去猜，不如打包前主动清掉。
    只杀同名进程，不会牵连其他程序。
    """
    if sys.platform != "win32":
        return
    try:
        r = subprocess.run(
            ["taskkill", "/F", "/IM", 名 + ".exe"],
            capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
    except (OSError, subprocess.SubprocessError):
        return
    # 返回码 128（找不到进程）是正常情况：本来就没在跑。
    if r.returncode == 0:
        print("已结束残留的 %s.exe" % 名)


def 确保图标():
    素材 = os.path.join(根目录, "素材")
    需要 = ["核图标_%d.png" % n for n in (16, 24, 32, 48, 64, 128, 256)]
    缺 = [n for n in 需要 if not os.path.exists(os.path.join(素材, n))]
    if not 缺:
        return True
    生成 = os.path.join(根目录, "测试", "生成图标.py")
    if not os.path.exists(生成):
        print("缺少图标：%s" % "、".join(缺))
        return False
    print("图标不全，正在生成…")
    # 生成图标正常 1~2 秒；卡住说明资源脚本有问题，别让它拖死打包。
    return subprocess.run([找解释器(), 生成], cwd=根目录,
                          timeout=120).returncode == 0


def 确保界面素材():
    """打包前确认 QSS 引用的本地图片都在。

    标签栏关闭按钮以前用 data:image/svg+xml，Qt 根本不加载，按钮是透明的；
    改成 素材/关闭_*.svg 后才可见。这几个文件不是图标生成脚本能补的，
    缺了就会打出一个「标签没法关」的包，所以这里必须硬失败。
    """
    素材 = os.path.join(根目录, "素材")
    需要 = ["关闭_深.svg", "关闭_深_悬停.svg",
            "关闭_浅.svg", "关闭_浅_悬停.svg"]
    缺 = [n for n in 需要 if not os.path.exists(os.path.join(素材, n))]
    if 缺:
        print("缺少界面素材：%s" % "、".join(缺))
        return False
    return True


def 跑回归():
    """打包前把全部测试跑一遍，不过就别打包。"""
    脚本 = os.path.join(根目录, "测试", "跑全部.py")
    if not os.path.exists(脚本):
        print("找不到回归测试脚本，跳过")
        return True
    print("\n先跑一遍全部回归测试…")
    环境 = dict(os.environ)
    环境["PYTHONIOENCODING"] = "utf-8"
    # 这一步会**再跑一遍全量回归**（30 套）。回归本身有 10 分钟/套的
    # 超时，这里再兜一层 30 分钟总闸，防止某个子进程脱离监管。
    结果 = subprocess.run([找解释器(), 脚本], cwd=根目录, env=环境,
                          timeout=1800)
    return 结果.returncode == 0


def 准备构建信息(开发构建=False):
    """生成进包的 构建信息.json；工作区不干净且非开发构建时返回 (None, 1)。"""
    import 核
    信息 = 构建信息.生成清单(
        核.版本, 根目录, 文件清单.核心代码,
        模式="开发构建" if 开发构建 else "正式构建",
    )
    问题 = []
    if not 信息.get("提交"):
        问题.append("读不到 git 提交号")
    elif 信息.get("工作区干净") is False and not 开发构建:
        问题.append("git 工作区有未提交改动（正式构建请先提交，或显式加 --开发构建）")
    if 问题:
        for 项 in 问题:
            print("构建清单校验失败：%s" % 项)
        return None, 1
    路径 = os.path.join(根目录, "build", 构建信息.构建信息名)
    try:
        构建信息.写文件(
            路径, __import__("json").dumps(信息, ensure_ascii=False, indent=2) + "\n")
    except OSError as e:
        print("写构建信息失败：%s" % e)
        return None, 1
    return 路径, 0


def 写产物构建清单(产物, 单文件, 信息):
    """打包结束后把 exe/SBOM/源码包哈希写进 MANIFEST.txt 与 构建清单.json。"""
    目录们 = [os.path.join(根目录, "dist")]
    输出目录 = os.path.dirname(os.path.abspath(产物))
    if 输出目录 not in 目录们:
        目录们.append(输出目录)
    产物们 = [产物]
    for 基 in 目录们:
        if not os.path.isdir(基):
            continue
        for 名 in os.listdir(基):
            低 = 名.lower()
            if 低.endswith((".json", ".zip")) and ("sbom" in 低 or "src" in 低):
                候选 = os.path.join(基, 名)
                if 候选 not in 产物们 and os.path.isfile(候选):
                    产物们.append(候选)
    最终 = dict(信息)
    最终["产物"] = 构建信息.归纳产物(产物们)
    最终["打包方式"] = "单文件" if 单文件 else "文件夹"
    try:
        for 基 in 目录们:
            if os.path.isdir(基):
                构建信息.写清单(基, 最终)
                构建信息.写文件(
                    os.path.join(基, 构建信息.构建信息名),
                    __import__("json").dumps(最终, ensure_ascii=False, indent=2) + "\n")
    except OSError as e:
        print("写构建清单失败（发布前必须补写）：%s" % e)
        return False
    return True


def 主():
    参数 = sys.argv[1:]
    单文件 = "--单文件" in 参数 and "--目录" not in 参数
    控制台 = "--控制台" in 参数
    开发构建 = "--开发构建" in 参数

    if not 确保图标():
        return 1
    if not 确保界面素材():
        return 1

    if "--跳过测试" not in 参数 and not 跑回归():
        print("\n回归测试没过，已停止打包。")
        return 1

    构建路径, 码 = 准备构建信息(开发构建)
    if 码 != 0:
        return 码

    # 先清掉还在跑的旧 exe：它锁着 dist 里的文件，覆盖会失败。
    清理残留进程()

    # Qt 版入口：_启动Qt.py 是仓库里**实际存在、被 git 跟踪**的文件，
    # 打包时不再用内嵌字符串模板重新生成它 —— 那是双事实源：
    # 模板和文件各自演化，改一边必漏另一边，而打包只认模板，
    # 于是「我明明改了入口，打出来的 exe 却没变」这类问题极难查。
    # 现在只用文件本身；缺了就直接报错，不偷偷生成一份。
    入口 = os.path.join(根目录, "_启动Qt.py")
    if not os.path.isfile(入口):
        print("缺少打包入口文件：%s" % 入口)
        return 1

    # DPI 感知清单：WACK 的 DPIAwarenessValidation 要求主 exe 声明
    # PerMonitorV2，否则高分屏下界面会模糊。
    清单 = os.path.join(根目录, "核工坊Qt.manifest")
    if not os.path.isfile(清单):
        print("缺少 DPI 清单：%s" % 清单)
        return 1

    命令 = [
        找解释器(),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile" if 单文件 else "--onedir",
        "--windowed" if not 控制台 else "--console",
        "--name",
        产物名,
        "--icon",
        os.path.join(根目录, "素材", "核图标.ico"),
        # 让主 exe 自带 PerMonitorV2 DPI 清单
        "--manifest",
        清单,
        # PySide6 必须整包收集，否则缺 Qt 平台插件，运行时报 "could not find platform"
        "--collect-all",
        "PySide6",
        "--exclude-module",
        "tkinter",
    ]

    for 模块 in 打包模块清单():
        命令 += ["--hidden-import", 模块]

    资源们 = [
        ("素材", "素材"),
        ("例子", "例子"),
        ("版本记录.md", "."),
        ("对照表.md", "."),
        ("说明.md", "."),
        ("LICENSE", "."),
    ]
    资源们 += [(名, ".") for 名 in 打包资源代码清单()]
    for 资源, 目标 in 资源们:
        源 = os.path.join(根目录, 资源)
        if not os.path.exists(源):
            print("缺少资源：%s" % 源)
            return 1
        命令 += ["--add-data", "%s;%s" % (源, 目标)]
    命令 += ["--add-data", "%s;." % 构建路径]

    命令.append(入口)

    print("执行：\n  " + " \\\n  ".join(命令))
    # PyInstaller 冷构建实测 2~4 分钟；首次还要下载/解压，给足 30 分钟。
    # 不给的话，一旦它卡在某个 hidden import 上，打包流程会永远停住。
    结果 = subprocess.run(命令, cwd=根目录, timeout=1800)
    if 结果.returncode != 0:
        print("打包失败，返回码 %s" % 结果.returncode)
        return 结果.returncode

    # **产物路径按打包模式分开**（P3-30）。
    # PyInstaller 的 --onefile 把 exe 放在 dist/名字.exe，
    # 而 --onedir 放在 dist/名字/名字.exe。以前这里固定查前者，
    # 于是 `--目录` 构建明明成功了，脚本还是打印「没找到 …」并返回 1，
    # 让人以为打包挂了。
    if 单文件:
        产物 = os.path.join(根目录, "dist", 产物名 + ".exe")
    else:
        产物 = os.path.join(根目录, "dist", 产物名, 产物名 + ".exe")
    if not os.path.exists(产物):
        print("没找到 %s" % 产物)
        候选 = os.path.join(根目录, "dist", 产物名 + ".exe")
        if not 单文件 and os.path.exists(候选):
            print("（发现了 %s —— 这是 --单文件 的产物，与文件夹模式不匹配）" % 候选)
        return 1

    大小 = os.path.getsize(产物) / 1024.0 / 1024.0
    print("\n打包完成：%s（%.1f MB）" % (产物, 大小))
    码 = 校验产物(产物, 根目录)
    if 码 == 0:
        import json as _json
        with open(构建路径, encoding="utf-8") as _f:
            _信息 = _json.load(_f)
        if not 写产物构建清单(产物, 单文件, _信息):
            return 1
    return 码


def _打印自检诊断(输出目录, 标准输出, 标准错误):
    """自检失败/超时时输出诊断：进度文件（最可靠）+ 报告是否已写 + 输出尾部。"""
    进度路径 = os.path.join(输出目录, "自检进度.txt")
    if os.path.exists(进度路径):
        try:
            with open(进度路径, encoding="utf-8") as f:
                print("  自检进度（最后一步）：%s" % f.read().strip())
        except OSError as e:
            print("  读进度文件失败：%s" % e)
    else:
        print("  自检进度文件不存在（说明 exe 在写第一步前就卡住/没启动起来）")
    报告路径 = os.path.join(输出目录, "自检报告.json")
    print("  自检报告是否已生成：%s" % ("是" if os.path.exists(报告路径) else "否"))
    出 = (标准输出 or b"").decode("utf-8", "replace") if isinstance(标准输出, bytes) else str(标准输出 or "")
    错 = (标准错误 or b"").decode("utf-8", "replace") if isinstance(标准错误, bytes) else str(标准错误 or "")
    if 出.strip():
        print("  stdout 尾部：\n" + 出[-1500:])
    if 错.strip():
        print("  stderr 尾部：\n" + 错[-1500:])


def 校验产物(产物, 根目录):
    """让 exe 自己跑一次界面自检，确认 Qt 插件与资源都在。

    **自检必须隔离用户配置**（P3-30）：_启动Qt.py 的 --自检界面 会调
    `窗.设字号(10/20/12)`，而 设字号 会走 存配置 —— 跑一次打包自检
    就把**用户真实的字号**重置成 12，用户下次打开发现字体变了却不知道
    是谁改的。这里给子进程指一个临时配置目录，跑完删掉。
    """
    输出目录 = os.path.join(根目录, "dist", "打包自检")
    shutil.rmtree(输出目录, ignore_errors=True)
    print("\n正在让 exe 自检…")
    临时配置 = None
    try:
        临时配置 = 临时目录(prefix="打包自检配置_")
        环境 = dict(os.environ)
        环境["核工坊_配置目录"] = 临时配置
        结果 = subprocess.run(
            [产物, "--自检界面", 输出目录],
            cwd=os.path.dirname(产物),
            env=环境,
            capture_output=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired as e:
        # 超时时把「卡在哪一步」打出来（自检进度.txt 是 exe 每步落盘的），
        # 别只丢一句 timed out —— 否则只能瞎猜。
        print("自检没能运行：超时（180 秒）")
        _打印自检诊断(输出目录, e.stdout, e.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print("自检没能运行：%s" % e)
        return 1
    finally:
        # 约定 10：临时文件每轮清掉。docstring 一直说「跑完删掉」，
        # 但以前只在成功路径想过，实际每个失败分支都会留下一个
        # %TEMP%\打包自检配置_* 目录。
        if 临时配置:
            shutil.rmtree(临时配置, ignore_errors=True)

    if 结果.returncode != 0:
        print("自检进程退出码非 0：%s" % 结果.returncode)
        _打印自检诊断(输出目录, 结果.stdout, 结果.stderr)
        return 1
    if 结果.returncode != 0:
        print("自检进程退出码非 0：%s" % 结果.returncode)
        _打印自检诊断(输出目录, 结果.stdout, 结果.stderr)
        return 1
    报告路径 = os.path.join(输出目录, "自检报告.json")
    if not os.path.exists(报告路径):
        print("自检失败：没生成报告")
        print((结果.stdout or b"").decode("utf-8", "replace")[-800:])
        print((结果.stderr or b"").decode("utf-8", "replace")[-800:])
        return 1

    import json

    with open(报告路径, encoding="utf-8") as f:
        报告 = json.load(f)

    问题 = []
    if not 报告.get("图标存在"):
        报告 and 问题.append("素材/核图标.ico 没打进 exe")
    # 标签栏关闭按钮用的 SVG 必须打进去：缺了不报错，只是 X 画不出来。
    if not 报告.get("界面素材齐全"):
        问题.append("素材/关闭_*.svg 没打进 exe（标签关闭 X 会空白）")
    # QSS 里应当有 2 处 .svg url()（**单个主题**：正常态 + 悬停态）。
    # 少于 2 说明 SVG 路径没拼进 QSS（关闭 X 会空白）。
    # 注意不是 4：`生成样式()` 一次只产出一个主题，深/浅是分别调的。
    if 报告.get("主题引用关闭图标", 0) < 2:
        问题.append("QSS 里只找到 %s 处 .svg（单主题应为 2）"
                   % 报告.get("主题引用关闭图标"))
    if 报告.get("标签数", 0) < 1:
        问题.append("标签页建不起来")
    if 报告.get("对照表行数", 0) < 10:
        问题.append("对照表没填充")
    if not 报告.get("竖条按钮"):
        问题.append("左侧竖条按钮缺失")
    if not 报告.get("竖条图标齐全"):
        问题.append("竖条图标没画出来（icon 为空）")
    # 0.2.7 起设置入口只在左侧竖条底部，顶行不再重复。
    if not 报告.get("竖条有设置"):
        问题.append("左侧竖条没有设置入口")
    if 报告.get("顶行有设置"):
        问题.append("顶行重复出现了设置入口")
    # 字号必须真的生效：QSS 里 font-size 的优先级高于 setFont()，
    # 打包后若占位符没被替换成具体数值，改字号看不出任何变化。
    if "字号真的生效" in 报告 and not 报告["字号真的生效"]:
        问题.append(
            "字号不生效（10pt 行高 %s，20pt 行高 %s）"
            % (报告.get("字号行高_10pt"), 报告.get("字号行高_20pt"))
        )
    if "行号跟随字号" in 报告 and not 报告["行号跟随字号"]:
        问题.append("行号栏字号没跟随正文")
    # 0.0.12：帮助与版本控制是运行时 import 的，静态分析扫不到。
    # 打包时漏了 --hidden-import 的话，exe 里点帮助就会 ModuleNotFoundError。
    for 名 in ("帮助窗口", "版本控制", "版本控制窗口"):
        if 报告.get("模块_" + 名) is not True:
            问题.append("模块 %s 没能导入（%s）" % (名, 报告.get("模块_" + 名)))
    if 报告.get("打开说明文档") is not True:
        问题.append("打不开说明.md（%s）" % 报告.get("打开说明文档"))
    if 报告.get("折叠可用") is not True:
        问题.append("代码折叠不可用（%s）" % 报告.get("折叠可用"))
    elif 报告.get("折叠真的生效") is not True:
        问题.append("折叠没真的隐藏行")
    # 从 dist 里跑 exe 时项目目录会上移一级到仓库根，那里有 核.py 和 .git。
    # 归档快照（版本/v*）是本地/带 tag 的完整仓库才有的可选项，CI 浅克隆里
    # 读到 0 个是正常的；真正要守住的是「版本控制可用」以及「读归档失败要暴露」。
    if isinstance(报告.get("读到归档版本数"), str):
        问题.append("读归档版本失败（%s）" % 报告.get("读到归档版本数"))
    elif not 报告.get("版本控制可用"):
        问题.append("版本控制不可用（项目目录 %s）" % 报告.get("版本控制_探测目录"))

    print("自检结果：")
    for 键 in (
        "运行方式",
        "界面版本",
        "顶行",
        "竖条按钮",
        "竖条图标齐全",
        "竖条有设置",
        "顶行有设置",
        "标签数",
        "对照表行数",
        "图标存在",
        "启动字号",
        "字号真的生效",
        "行号跟随字号",
        "恢复后字号",
        "模块_帮助窗口",
        "模块_版本控制",
        "模块_版本控制窗口",
        "打开说明文档",
        "折叠可用",
        "折叠真的生效",
        "版本控制可用",
        "版本控制_探测目录",
        "读到归档版本数",
    ):
        print("  %-18s %s" % (键, 报告.get(键)))

    if 问题:
        print("\n自检不通过：")
        for 项 in 问题:
            print("  × %s" % 项)
        return 1
    print("\n自检通过，资源完整。")
    # 打包**完成后**才写 build/说明.md —— 主() 开头调的话 build/ 还不存在
    # （PyInstaller 跑到一半才建），函数会直接 return。
    _写build说明()
    return 0


if __name__ == "__main__":
    sys.exit(主())
