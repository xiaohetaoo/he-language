# -*- coding: utf-8 -*-
"""核语言的交互模式与命令行入口（从 核.py 拆出）。

只依赖内核的转译/编译/文件接口，不导入 Qt/Tk。内核模块用 `_核()` 延迟取：
这样 `import 核` 和直接 `python 核.py` 都不会产生两份互不相通的内核模块。
"""

import codeop
import os
import sys
from 异常边界 import 可恢复异常


def _核():
    """返回持有转译器与文件接口的内核模块。"""
    模块 = sys.modules.get("核")
    if 模块 is not None:
        return 模块
    主 = sys.modules.get("__main__")
    if 主 is not None and os.path.basename(
            getattr(主, "__file__", "") or "") == "核.py":
        return 主
    import 核 as 延迟模块
    return 延迟模块


# ---------------------------------------------------------------------------
# 七、交互模式
# ---------------------------------------------------------------------------

退出词 = ("核退出", "退出", "exit", "exit()", "quit", "quit()")


def _交互编译(片段, 历史, 编译命令):
    """转译并编译一段交互源码。

    返回值与 codeop 一致：完整语句 → 代码对象；还没写完 → None；
    真有语法错误 → 抛 SyntaxError。绑定名/定义名连本会话历史一起扫，
    理由见 `交互模式` 里 `历史` 的注释。
    """
    临时 = _核().未定义报告(None)
    历史文本 = "\n".join(历史 + 片段)
    # 历史是用户原样敲的（可能带全角 ＝、（） 等），参与绑定/定义扫描
    # 与作用域分析前必须先按与当前行相同的口径规范化；否则上一句用全角
    # 等号赋的值下一句认不出来，会被当成库成员译成 sin → NameError。
    历史规范 = _核().规范化源码(历史文本)
    译 = _核().转译(
        "\n".join(片段), "<交互>", 临时,
        绑定名=_核().扫绑定名(历史规范),
        定义名=_核().扫定义名(历史规范),
        # **前置源码**：只参与作用域分析，不参与转译 ——
        # 「上一句定义的变量，这一句要用」，作用域得看到历史，
        # 但执行时只能执行当前这段。
        前置=历史规范,
    )
    # 用 "single" 而不是 "exec"：交互模式里敲一个表达式就该看到它的值。
    # exec 模式只执行不回显 —— `1 + 1`、`甲`、`核长度("abc")` 全无输出，
    # 看着像解释器卡住了。"single" 走的正是 Python 自带 REPL 那条路
    # （sys.displayhook 回显），复合语句照样支持，赋值/定义不打印。
    return 编译命令(译, "<交互>", "single"), 译, 临时


def _交互可切分(缓冲, 历史, 编译命令):
    """整段编译报语法错时，找「最长能单独编译成功的前段」的行数。

    典型场景：用户写完 `核若 …:` + 缩进体，**没空行**就接着写下一句。
    "single" 模式一次只收一条语句，整段会报 invalid syntax 且指向下一句。
    返回 0 表示切不动（真的是语法错误，不是缺空行）。
    """
    for 切 in range(len(缓冲) - 1, 0, -1):
        try:
            # 末尾补一个空行再编译：codeop 靠「行尾有没有换行」判断
            # 复合语句写完了没有 —— 不带换行时 `for …:` + 缩进体
            # 永远返回「还没写完」，切分就永远找不到前段。
            代码, _, _ = _交互编译(缓冲[:切] + [""], 历史, 编译命令)
        except SyntaxError:
            continue
        if 代码 is not None:
            return 切
    return 0


def _交互读行(缓冲):
    try:
        return input("核> " if not 缓冲 else "... ")
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def _交互运行(代码, 源, 全局, 报告):
    try:
        exec(代码, 全局)
    except SystemExit:
        报告.保存()
        return True
    except BaseException as e:  # noqa: BLE001
        _核().显示运行错误(e, 源, "<交互>")
    return False


def _交互拆前段(缓冲, 历史, 编译命令):
    切 = _交互可切分(缓冲, 历史, 编译命令)
    if not 切:
        return None, None, None
    前段, 新缓冲 = 缓冲[:切], 缓冲[切:]
    前码, _, _ = _交互编译(前段 + [""], 历史, 编译命令)
    return 前码, 前段, 新缓冲


def 交互模式():
    报告路径 = os.path.join(os.getcwd(), _核().未定义文件名)
    报告 = _核().取报告(报告路径)
    全局 = {"__name__": "__main__"}
    编译命令 = codeop.CommandCompiler()
    缓冲: list[str] = []
    历史: list[str] = []
    已计: dict[str, int] = {}
    print("%s %s" % (_核().程序名, _核().版本))
    print("交互模式：输入 核退出 结束\n")
    while True:
        行 = _交互读行(缓冲)
        if 行 is None:
            break
        if not 缓冲 and 行.strip() in 退出词:
            break
        if not 缓冲 and not 行.strip():
            continue
        缓冲.append(行)
        while 缓冲:
            源 = "\n".join(缓冲)
            译 = 源
            try:
                代码, 译, 临时 = _交互编译(缓冲, 历史, 编译命令)
            except SyntaxError as e:
                前码, 前段, 新缓冲 = _交互拆前段(缓冲, 历史, 编译命令)
                if 前码 is not None:
                    缓冲 = 新缓冲
                    if _交互运行(前码, "\n".join(前段), 全局, 报告):
                        return 0
                    历史.extend(前段)
                    continue
                _核().显示语法错误(源, 译, e, "<交互>")
                缓冲 = []
                已计 = {}
                break
            except 可恢复异常 as e:  # noqa: BLE001
                print("无法转译：%s" % e)
                缓冲 = []
                已计 = {}
                break
            if 代码 is None:
                已计 = 报告.并入快照(临时, 已计)
                break
            已计 = 报告.并入快照(临时, 已计)
            if _交互运行(代码, 源, 全局, 报告):
                return 0
            历史.extend(缓冲)
            缓冲 = []
            已计 = {}
            break
    报告.保存()
    return 0



# ---------------------------------------------------------------------------
# 八、命令行
# ---------------------------------------------------------------------------

帮助文本 = """%(名)s %(版)s —— 一门中文编程语言（源文件后缀 .%(扩展)s）

用法：
  核                          进入交互模式
  核 文件.%(扩展)s            运行程序
  核 运行 文件.%(扩展)s       运行程序（可带命令行参数）
  核 检查 文件.%(扩展)s       只检查语法，不运行
  核 转译 文件.%(扩展)s       打印转译后的 Python 代码
  核 转译 文件.%(扩展)s -o 输出.py
  核 报告                     查看未定义清单
  核 安装 包名                装第三方 .xht 包（索引在 库目录/索引.json）
  核 安装 包名 --本地 包.zip   从本地 zip 装（离线也行）
  核 安装 包名 --版本 1.2.0    装索引里指定的版本（不写就取最新）
  核 安装 --依赖              照项目根目录的 核依赖.txt 批量装
  核 安装 numpy --pip         装 PyPI 上的 Python 库（走 pip）
  核 安装 --索引 别的索引.json 临时改用另一份索引（默认 库目录/索引.json）
  核 依赖                     看当前项目的依赖清单
  核补语言                     把未定义清单里的写法补进语言
  核查错 文件                  静态检查：未定义的名字/未用的变量/重名
  核编译 文件                  把程序编成独立 exe（目标机器不用装 Python）
  核 格式化 文件 [--检查]       格式化：行尾空白 / Tab / 运算符空格
                              （「核 检查」查语法；「核查错」查语义）
  核 卸载 包名                卸掉装过的包
  核 包列表                   看装了什么
  核 工坊                     打开图形界面（核工坊，Qt 版）
  核 工坊旧                   打开旧界面（tkinter 版，功能停在 0.0.6）
  核 版本                     查看版本
  核 帮助                     显示本帮助

说明：
  · 中英文符号视同，全角括号、冒号、逗号可以直接写；方头括号【】当方括号 [] 用。
  · 源码里出现、但对照表没有定义的英文写法，会原样交给 Python 执行，
    并记入源文件所在目录的 未定义.txt（交互模式记在当前目录），
    方便以后补进语言。
  · 完整的中英对照见仓库里的 对照表.md；界面里按 帮助 → 语法速查 也能看到。
  · 装完的包放在「库目录」（默认 %%APPDATA%%\\核语言库），`核导入 包名` 就能用。
"""


def 打印帮助():
    print(帮助文本 % {"名": _核().程序名, "版": _核().版本, "扩展": _核().扩展名.lstrip(".")})


def 准备输出():
    """重定向到文件/管道时按 UTF-8 输出，控制台里仍用系统编码。"""
    for 流 in (sys.stdout, sys.stderr):
        try:
            if 流 is None:
                continue
            重配 = getattr(流, "reconfigure", None)
            if not callable(重配):
                continue
            if 流.isatty():
                重配(errors="replace")
                continue
            编码 = (getattr(流, "encoding", "") or "").lower().replace("-", "").replace("_", "")
            if 编码 != "utf8":
                重配(encoding="utf-8", errors="replace")
            else:
                重配(errors="replace")
        except 可恢复异常:
            pass


def 准备输入():
    """把标准输入也改成 UTF-8 读取，否则中文输入会变成乱码。

    问题只在打包后的 exe 上出现：源码运行时 stdin 是 utf-8，
    而 PyInstaller 打出来的 exe 里 stdin 的编码是 **gbk**（跟随系统代码页），
    于是 `说核()` 读到的「小明」被按 GBK 解码成「灏忔槑」。
    只修输出不修输入，用户就会觉得「在核工坊里输入中文是乱码」。

    注意：控制台里（isatty）如果改编码，可能与 Windows 控制台实际代码页
    不一致反而更糟，所以只对「非控制台」（管道/重定向，也就是 GUI 运行时
    的样子）改；控制台里保持系统默认。
    """
    流 = getattr(sys, "stdin", None)
    if 流 is None:
        return
    try:
        if 流.isatty():
            return
        编码 = (getattr(流, "encoding", "") or "").lower().replace("-", "").replace("_", "")
        if 编码 != "utf8":
            流.reconfigure(encoding="utf-8", errors="replace")
    except 可恢复异常:
        pass


def _命令版本(argv):
    import 构建信息
    print(构建信息.版本行(_核().程序名, _核().版本))
    print("Python %s" % sys.version.split()[0])
    return 0


def _命令帮助(argv):
    打印帮助()
    return 0


def _命令工坊(argv):
    try:
        import 核工坊Qt
    except 可恢复异常 as e:  # noqa: BLE001 - 缺 Qt/缺 DLL 都要能退回旧界面
        return _开旧工坊(argv[1:], "Qt 界面打不开（%s）" % e)
    return 核工坊Qt.启动(argv[1:])


def _命令工坊旧(argv):
    return _开旧工坊(argv[1:], None)


def _命令运行(argv):
    if len(argv) < 2:
        print("用法：核 运行 文件.%(扩展)s [参数...]" % {"扩展": _核().扩展名.lstrip(".")}, file=sys.stderr)
        return 2
    return _核().运行文件(argv[1], argv[2:])


def _命令检查(argv):
    参数 = argv[1:]
    json输出 = False
    路径们 = []
    for 项 in 参数:
        if 项 == "--json":
            json输出 = True
        elif 项.startswith("-"):
            print("不认识的选项：「%s」。\n        用法：核 检查 文件%s [--json]"
                  % (项, _核().扩展名), file=sys.stderr)
            return 2
        else:
            路径们.append(项)
    if len(路径们) != 1:
        print("用法：核 检查 文件%s [--json]" % _核().扩展名, file=sys.stderr)
        return 2
    return _核().检查文件(路径们[0], 结构化=json输出)


def _命令转译(argv):
    if len(argv) < 2:
        print("用法：核 转译 文件%s [-o 输出.py]" % _核().扩展名, file=sys.stderr)
        return 2
    输出 = None
    if "-o" in argv:
        k = argv.index("-o")
        if k + 1 < len(argv):
            输出 = argv[k + 1]
        else:
            print("-o 后面要跟输出文件路径", file=sys.stderr)
            return 2
    elif len(argv) > 2:
        # 常见误用：把输出路径直接当第二个参数写。
        # 直接忽略会让人以为「写了文件却没生成」，这里给个明确提示。
        多余 = argv[2]
        print(
            "提示：要写出到文件请用 -o，例如 核 转译 %s -o %s"
            % (argv[1], 多余),
            file=sys.stderr,
        )
        print("（当前仍只把结果打印到屏幕）", file=sys.stderr)
    return _核().转译文件(argv[1], 输出)


def _命令报告(argv):
    return _核().查看报告(argv[1] if len(argv) > 1 else None)


def _命令安装(argv):
    return _跑安装(argv[1:])


def _命令依赖(argv):
    return _跑依赖(argv[1:])


def _命令补语言(argv):
    return _跑补语言(argv[1:])


def _命令查错(argv):
    return _跑查错(argv[1:])


def _命令编译(argv):
    return _跑编译(argv[1:])


def _命令格式化(argv):
    return _跑格式化(argv[1:])


def _命令卸载(argv):
    return _跑卸载(argv[1:])


def _命令包列表(argv):
    return _跑包列表(argv[1:])


def _命令分发表():
    return {
        "版本": _命令版本, "--版本": _命令版本, "-v": _命令版本, "--version": _命令版本,
        "帮助": _命令帮助, "--帮助": _命令帮助, "-h": _命令帮助, "--help": _命令帮助,
        "-?": _命令帮助, "/?": _命令帮助,
        "工坊": _命令工坊, "界面": _命令工坊, "gui": _命令工坊, "--gui": _命令工坊,
        "工坊旧": _命令工坊旧, "界面旧": _命令工坊旧, "gui-tk": _命令工坊旧,
        "运行": _命令运行, "run": _命令运行,
        "检查": _命令检查, "check": _命令检查,
        "转译": _命令转译, "translate": _命令转译,
        "报告": _命令报告, "report": _命令报告,
        "安装": _命令安装, "install": _命令安装, "pip": _命令安装,
        "依赖": _命令依赖, "deps": _命令依赖,
        "补语言": _命令补语言, "补全语言": _命令补语言,
        "查错": _命令查错, "静态检查": _命令查错, "lint": _命令查错,
        "编译": _命令编译, "compile": _命令编译, "编译exe": _命令编译,
        "格式化": _命令格式化, "format": _命令格式化, "fmt": _命令格式化,
        "卸载": _命令卸载, "uninstall": _命令卸载, "remove": _命令卸载,
        "包列表": _命令包列表, "列表": _命令包列表, "list": _命令包列表, "packages": _命令包列表,
    }


def 命令行(argv):
    if not argv:
        return 交互模式()
    首 = argv[0]
    处理 = _命令分发表().get(首)
    if 处理 is not None:
        return 处理(argv)
    if 首.lower().endswith(_核().扩展名) or os.path.isfile(首):
        return _核().运行文件(首, argv[1:])
    if os.path.isdir(首):
        print("「%s」是一个目录，不是 %s 源文件。" % (首, _核().扩展名), file=sys.stderr)
        print("      例如：核 运行 %s" % os.path.join(首, "某个文件" + _核().扩展名), file=sys.stderr)
        return 2
    print("不认识的命令：%s" % 首, file=sys.stderr)
    打印帮助()
    return 2


def _安装带值选项(项, 参数, i, 状态):
    if 项 not in ("--版本", "-v", "--本地", "--本地包", "--索引"):
        return i, None
    if i + 1 >= len(参数):
        例 = {
            "--版本": "1.0.0", "-v": "1.0.0",
            "--本地": "数学工具.zip", "--本地包": "数学工具.zip",
            "--索引": "索引.json",
        }.get(项, "")
        print("%s 后面要跟一个值（例如 %s %s）" % (项, 项, 例), file=sys.stderr)
        return i, 2
    值 = 参数[i + 1]
    if 项 in ("--版本", "-v"):
        状态["版本"] = 值
    elif 项 in ("--本地", "--本地包"):
        状态["本地"] = 值
    else:
        状态["索引"] = 值
    return i + 2, None


def _安装开关选项(项, 状态):
    if 项 == "--pip":
        状态["走pip"] = True
        return True
    if 项 == "--依赖":
        状态["走依赖"] = True
        return True
    if 项 == "--升级":
        状态["升级"] = True
        return True
    return False


def _安装打印用法(流):
    print("用法：核 安装 <包名> [--pip] [--升级] [--版本 版本] "
          "[--本地 包.zip] [--索引 索引.json]", file=流)


def _解析安装参数(参数):
    # 带值的选项必须真的带值。以前 `核 安装 某包 --本地` 少了路径时
    # 这个 --本地 被静默跳过，于是从**索引**装了个同名包，用户还以为
    # 自己装的是本地 zip。--版本 / --索引 同理。
    状态 = {"包名": None, "版本": None, "本地": None, "索引": None,
            "走pip": False, "走依赖": False, "升级": False}
    索引 = 0
    while 索引 < len(参数):
        项 = 参数[索引]
        新索引, 码 = _安装带值选项(项, 参数, 索引, 状态)
        if 码 is not None:
            return None, 码
        if 新索引 != 索引:
            索引 = 新索引
            continue
        if _安装开关选项(项, 状态):
            索引 += 1
            continue
        if 项 in ("--帮助", "-h"):
            _安装打印用法(sys.stdout)
            print("  --pip      装 PyPI 上的 Python 库（走 pip，如 numpy）")
            print("  不加 --pip 装 .xht 中文源码包（走索引，如 数学工具）")
            return None, 0
        if 项.startswith("-"):
            # 未知选项不能静默跳过；在包名前出现时也不能被当成包名，
            # 否则 `--pipx 包` 会被误报成「多余的参数」，或者一路传给 pip。
            # 兼容旧提示里的「包名不能以 - 开头」，同时把「不认识的选项」说清楚。
            print(
                "不认识的选项：「%s」。\n"
                "        已知选项：--pip --升级 --版本 --本地 --索引 --依赖 --帮助\n"
                "        如果这是包名，包名不能以 - 开头（会被 pip 当成选项）。"
                % 项,
                file=sys.stderr,
            )
            return None, 2
        if 状态["包名"] is None:
            状态["包名"] = 项
        else:
            # 一次只能装一个包。以前第二个位置参数被静默丢掉，
            # 用户以为两个都装了，其实只装了第一个。
            print(
                "多余的参数：「%s」。一次只能安装一个包；"
                "批量装请用「核 安装 --依赖」。" % 项,
                file=sys.stderr,
            )
            return None, 2
        索引 += 1
    if not 状态["包名"] and not 状态["走依赖"]:
        _安装打印用法(sys.stderr)
        print("      批量装项目依赖：核 安装 --依赖", file=sys.stderr)
        return None, 2
    return 状态, None


def _安装中文到PyPI(包名):
    # 中文名也认：`核 安装 核数值库 --pip` 实际装的是 numpy。
    # 不认的话 pip 会去 PyPI 找一个叫「核数值库」的包，报
    # 「Could not find a version that satisfies the requirement 核数值库」,
    # 用户看着像是网络问题，其实是名字没对上。
    try:
        import pypi映射

        英文 = pypi映射.英文名(包名) or 包名
        # 导入名 ≠ 发行包名：yaml → PyYAML、scipy.stats → scipy。
        # 不换的话 pip 会装一个叫 yaml 的废弃占位包（装成功但 import 失败），
        # 或者对 scipy.stats 报「找不到版本」。
        装名 = pypi映射.安装名(英文)
        if 装名 != 包名:
            print("「%s」对应的 PyPI 包是 %s，装它。" % (包名, 装名))
        return 装名
    except 可恢复异常:  # noqa: BLE001
        return 包名


def _pip导入名(包名, 装名):
    导入名 = None
    中文名 = None
    try:
        import pypi映射

        中英 = pypi映射.pypi映射
        if 包名 in 中英:
            导入名 = 中英[包名]
            中文名 = 包名
        elif 包名 in set(中英.values()):
            导入名 = 包名
        else:
            for 中, 英 in 中英.items():
                if pypi映射.安装名(英) == 装名:
                    导入名 = 英
                    中文名 = 中
                    break
        if 导入名 is None:
            导入名 = 包名
        if 中文名 is None:
            for 中, 英 in 中英.items():
                if 英 == 导入名:
                    中文名 = 中
                    break
    except 可恢复异常:  # noqa: BLE001 - 映射表不在就按装名提示
        导入名 = 装名
    return 导入名, 中文名


def _打印安装成功提示(包名, 装名, 走pip):
    if not 走pip:
        print("提示：现在可以直接写「核导入 %s」用它了。" % 包名)
        return
    # 提示里的 `import` 名必须用真正的导入名（PIL / yaml），
    # 不能用 pip 发行包名（Pillow / PyYAML）—— `import Pillow`
    # 和 `import PyYAML` 都不存在。用户输入中文名时优先回显
    # 他用的那个中文写法。
    导入名, 中文名 = _pip导入名(包名, 装名)
    if 中文名:
        print("提示：写「import %s」或「核导入 %s」都能用它了。"
              % (导入名, 中文名))
    else:
        print("提示：写「import %s」就能用它了。" % 导入名)


def _跑安装(参数):
    """`核 安装 包名`：把第三方 .xht 包装到库目录里。"""
    try:
        import 包管理器
    except ImportError as e:
        print("装不了：包管理器模块不在（%s）" % e, file=sys.stderr)
        return 2

    选项, 码 = _解析安装参数(参数)
    if 选项 is None:
        return 码
    包名 = 选项["包名"]
    走pip = 选项["走pip"]
    走依赖 = 选项["走依赖"]

    if 走依赖:
        # 照项目根目录的 核依赖.txt 批量装
        if 包名:
            # `核 安装 某包 --依赖` 是自相矛盾的写法：--依赖 说的是
            # 「照 核依赖.txt 批量装」，包名会被彻底忽略。以前就这么静默
            # 忽略，用户看到一堆「已安装 xxx」，以为自己的包也进去了。
            print("提示：带了 --依赖 就按 核依赖.txt 批量装，包名「%s」被忽略。" % 包名,
                  file=sys.stderr)
        好, 说明 = 包管理器.装依赖文件(os.getcwd(), 选项["索引"])
        print(说明)
        return 0 if 好 else 1
    装名 = 包名
    if 走pip:
        装名 = _安装中文到PyPI(包名)
        好, 说明 = 包管理器.装PyPI(装名, 升级=选项["升级"])
    else:
        好, 说明 = 包管理器.装(包名, 版本=选项["版本"], 本地=选项["本地"],
                                索引文件=选项["索引"])
    if 好:
        print(说明)
        _打印安装成功提示(包名, 装名, 走pip)
        return 0
    print(说明, file=sys.stderr)
    return 1


def _跑依赖(参数):
    """`核 依赖`：看当前目录的依赖清单。"""
    try:
        import 包管理器
        import 依赖声明
    except ImportError as e:
        print("看不了：模块不在（%s）" % e, file=sys.stderr)
        return 2
    if 参数:
        项 = 参数[0]
        if 项.startswith("-"):
            print("不认识的选项：「%s」。\n        用法：核 依赖" % 项,
                  file=sys.stderr)
        else:
            print("多余的参数：「%s」。\n        用法：核 依赖" % 项,
                  file=sys.stderr)
        return 2
    目录 = os.getcwd()
    路径 = 依赖声明.依赖文件路径(目录)
    if not os.path.isfile(路径):
        print("这里没有依赖清单：%s" % 路径)
        print("提示：项目需要第三方 .xht 包时，在项目根目录放一个 %s，"
              "一行一个包名。" % 依赖声明.依赖文件名)
        return 0
    try:
        条目们 = 依赖声明.读依赖(目录)
    except 依赖声明.依赖错误 as e:
        print("依赖清单读不出来：%s" % e, file=sys.stderr)
        return 1
    if not 条目们:
        print("%s 里没有依赖。" % 依赖声明.依赖文件名)
        return 0
    _, 缺 = 包管理器.依赖状态(目录)
    print("依赖清单：%s（%d 条）" % (路径, len(条目们)))
    记录 = 包管理器.读记录()
    在库 = set(包管理器.库目录里的包())
    for 包名, 版本 in 条目们:
        # 逐行状态要和 依赖状态() 同口径：记录丢了但目录还在算装了，
        # 记录里的版本低于要求要标出「太低」，不能都写成「已装」。
        记 = 记录.get(包名)
        已装版 = str(记.get("版本", "")) if isinstance(记, dict) else ""
        if 已装版:
            if 版本 and 依赖声明.比较版本(已装版, 版本) < 0:
                已装 = "（版本太低：%s）" % 已装版
            else:
                已装 = "（已装）"
        elif 包名 in 在库:
            已装 = "（已装，版本不明）"
        else:
            已装 = "（没装）"
        print("  %-20s %-10s %s" % (包名, 版本 or "最新版", 已装))
    if 缺:
        print()
        print("有 %d 个没装上：%s" % (len(缺), "、".join(缺)))
        print("装它们：核 安装 --依赖")
        return 1
    print()
    print("依赖都齐了。")
    return 0


def _补语言解析参数(参数):
    清单路径 = None
    全补 = False
    名字们 = []
    目录 = os.getcwd()
    # 不能再用 `[x for x in 参数 if not x.startswith("-")]` 一把捞：
    # `--清单 D:\项目\未定义.txt` 的**值**会被当成待补写法，于是
    # `核补语言 --清单 路径` 报「清单里没有 D:\项目\未定义.txt」。
    索引 = 0
    while 索引 < len(参数):
        项 = 参数[索引]
        if 项 == "--清单":
            if 索引 + 1 >= len(参数):
                print("--清单 后面要跟一个未定义清单路径", file=sys.stderr)
                return None, 2
            清单路径 = 参数[索引 + 1]
            目录 = os.path.dirname(os.path.abspath(清单路径)) or 目录
            索引 += 2
            continue
        if 项 == "--全部":
            全补 = True
            索引 += 1
            continue
        if 项.startswith("-"):
            # 不认识的选项不能静默跳过：用户以为传了某个开关，结果命令
            # 按另一套默认行为跑了。名字不以 - 开头，没有歧义。
            print(
                "不认识的选项：「%s」。\n"
                "        已知选项：--清单 <路径> --全部" % 项,
                file=sys.stderr,
            )
            return None, 2
        名字们.append(项)
        索引 += 1
    if len(名字们) > 2:
        print(
            "多余的参数：「%s」。用法：核 补语言 <英文名> [中文名]，"
            "或 核 补语言 --全部 / --清单 <路径>。" % " ".join(名字们[2:]),
            file=sys.stderr,
        )
        return None, 2
    if not 清单路径:
        清单路径 = os.path.join(目录, "未定义.txt")
    return {"清单路径": 清单路径, "全补": 全补, "名字们": 名字们}, None


def _补语言自检判定(补语言, 刷好了):
    通过, 输出 = 补语言.跑自检()
    if not 通过 and not 刷好了:
        # 对照表没刷新时，「对照表.md 没收新名字」是刷表失败的连带
        # 假失败，不算代码冲突；其他真实失败仍要照常回滚。
        失败行 = [行 for 行 in 输出.splitlines() if "FAIL" in 行]
        if 失败行 and all("对照表.md" in 行 for 行 in 失败行):
            通过 = True
    return 通过, 输出


def _补语言单条(补语言, 名字们, 待补):
    目标 = 名字们[0]
    选中 = [x for x in 待补 if x[0] == 目标]
    if not 选中:
        print("清单里没有「%s」这个写法。" % 目标, file=sys.stderr)
        print("待补的有：%s" % "、".join(x[0] for x in 待补), file=sys.stderr)
        return 1
    英文, 类别, 次数, 表名, 建议 = 选中[0][:5]
    中文 = 建议
    # 用户可以自己指定中文名：`核补语言 breakpoint 核断点`
    if len(名字们) >= 2:
        中文 = 名字们[1]
    if not 中文:
        print("「%s」我起不出中文名（自动译名表里没有它）。" % 英文)
        print("你给一个：核补语言 %s 核你的名字" % 英文)
        return 1
    好, 说明 = 补语言.补一个(英文, 中文)
    print(说明)
    if not 好:
        return 1
    # 写进 核对照表.py 之后必须**自检 + 刷新对照表** ——
    # 自检没过（跟已有的重名）就把 核对照表.py 还原，
    # 不能留一条坏映射在那儿（下次启动就带着它）。
    # **先刷新对照表，再自检** —— 自检查的就是对照表.md，
    # 顺序反了它永远看到旧表，必然说「漏掉了刚补的那条」。
    刷好了, 刷说明 = 补语言.刷新对照表()
    通过, 输出 = _补语言自检判定(补语言, 刷好了)
    if not 通过:
        print()
        还原好, 还原说明 = 补语言.还原上次()
        if 还原好:
            print("自检没过 —— 刚补的这条和已有的重名了，已把 核对照表.py 还原：")
        else:
            # 还原失败不能撒谎说「已还原」：磁盘只读/被占用时
            # 坏映射还在 核对照表.py 里，用户必须知道要手动处理。
            print("自检没过，而且还原失败：%s" % 还原说明)
        print(输出[-500:])
        # **回滚之后要再刷新一次对照表** —— 刚才那次刷新是对着
        # 「已改坏的 核对照表.py」做的，表里多了一条 核对照表.py 里已经没有的名字。
        # 不刷回去，下次自检就会说「对照表收录了核.py 里没有的东西」。
        补语言.刷新对照表()
        return 1
    if 刷好了:
        print("自检通过。%s" % 刷说明)
    else:
        print("自检通过（代码冲突检查通过），但对照表没刷新：%s" % 刷说明)
    return 0


def _补语言全补(补语言, 待补):
    补了 = 0
    失败们 = []
    # 整批的还原点只取一次：`补一个` 每成功一次都会覆盖 `_上次原文`，
    # 不先存一份的话，最后一条把还原点改成「只差最后一条」，
    # 自检失败只能回退一条，前面补进去的坏映射还在。
    try:
        批原文 = 补语言.原文快照()
    except OSError as e:
        print("读不了 核对照表.py：%s" % e, file=sys.stderr)
        return 2
    for 英文, 类别, 次数, 表名, 建议, 模块 in 待补:
        if not 建议:
            失败们.append("%s（起不出中文名）" % 英文)
            continue
        好, 说明 = 补语言.补一个(英文, 建议, 原文=批原文)
        if 好:
            补了 += 1
        else:
            失败们.append("%s（%s）" % (英文, 说明))
    刷好了, 刷说明 = 补语言.刷新对照表()
    通过, 输出 = _补语言自检判定(补语言, 刷好了)
    if not 通过:
        还原好, 还原说明 = 补语言.还原上次()
        if 还原好:
            print("补了 %d 条，但自检没过 —— 已把 核对照表.py 整批还原：" % 补了)
        else:
            print("补了 %d 条，自检没过，而且整批还原失败：%s"
                  % (补了, 还原说明))
        print(输出[-500:])
        补语言.刷新对照表()
        return 1
    if 刷好了:
        print("补了 %d 条。%s" % (补了, 刷说明))
    else:
        print("补了 %d 条，代码冲突检查通过；但对照表没刷新：%s" % (补了, 刷说明))
    if 失败们:
        print("没补成的：%s" % "、".join(失败们))
    return 0


def _补语言列出待补(清单路径, 待补):
    print("未定义清单：%s" % 清单路径)
    print("待补 %d 条：" % len(待补))
    print()
    print("  %-22s %-8s %-8s %-12s %-8s %s"
          % ("英文", "类别", "次数", "进哪张表", "属于", "建议中文名"))
    for 英文, 类别, 次数, 表名, 建议, 模块 in 待补:
        print("  %-22s %-8s %-8s %-12s %-8s %s"
              % (英文, 类别, 次数, 表名, 模块 or "-",
                 建议 or "（起不出来，请自己起）"))
    print()
    print("补一条：核补语言 英文 [中文名]")
    print("全补：  核补语言 --全部")


def _跑补语言(参数):
    """`核补语言`：把未定义清单里的英文写法补进语言。

    `核补语言`              列出待补的写法 + 建议的中文名
    `核补语言 断点`          把 breakpoint 补成「核断点」
    `核补语言 --全部`        全补（不建议，会一股脑加一堆）
    """
    try:
        import 补语言
    except ImportError as e:
        print("补不了：模块不在（%s）" % e, file=sys.stderr)
        return 2

    选项, 码 = _补语言解析参数(参数)
    if 选项 is None:
        return 码
    清单路径 = 选项["清单路径"]
    名字们 = 选项["名字们"]

    try:
        待补 = 补语言.待补清单(清单路径)
    except (OSError, UnicodeDecodeError) as e:
        print("读取未定义清单失败：%s" % e, file=sys.stderr)
        return 2
    if not 待补:
        if os.path.isfile(清单路径):
            print("清单里的写法都已经有中文名了（%s）" % 清单路径)
        else:
            print("没有未定义清单：%s" % 清单路径)
            print("提示：跑一次程序，内核会把不认识的英文写法记到那里。")
        return 0

    # 明确要补哪一个？
    if 名字们:
        return _补语言单条(补语言, 名字们, 待补)

    # 全补？
    if 选项["全补"]:
        return _补语言全补(补语言, 待补)

    # 默认：只列出来，让人确认
    _补语言列出待补(清单路径, 待补)
    return 0


def _查错解析参数(参数):
    路径们 = []
    json输出 = False
    for 项 in 参数:
        if 项 in ("--帮助", "-h"):
            print("用法：核查错 <文件%s> [...] [--json]" % _核().扩展名)
            print("  静态检查：未定义的名字 / 未使用的变量 / 重名")
            return None, False, 0
        if 项 == "--json":
            json输出 = True
            continue
        if 项.startswith("-"):
            print(
                "不认识的选项：「%s」。\n"
                "        用法：核查错 <文件%s> [...] [--json]" % (项, _核().扩展名),
                file=sys.stderr,
            )
            return None, False, 2
        路径们.append(项)
    if not 路径们:
        print("用法：核查错 <文件%s> [...] [--json]" % _核().扩展名, file=sys.stderr)
        return None, False, 2
    return 路径们, json输出, None


def _查错单个文件(路径, 静态检查, 诊断列表=None):
    import 诊断代码
    if not os.path.isfile(路径):
        if 诊断列表 is not None:
            诊断列表.append(诊断代码.组装诊断(
                诊断代码.代码_IO, "找不到文件：%s" % 路径, "错误", 路径,
                来源="静态检查"))
        else:
            print("找不到文件：%s" % 路径, file=sys.stderr)
        return 0, 0, 1
    try:
        源码 = _核().读源码(路径)
    except (OSError, UnicodeDecodeError) as e:
        if 诊断列表 is not None:
            码 = (诊断代码.代码_编码 if isinstance(e, UnicodeDecodeError)
                  else 诊断代码.代码_IO)
            诊断列表.append(诊断代码.组装诊断(
                码, "读不了 %s：%s" % (路径, e), "错误", 路径, 来源="静态检查"))
        else:
            print("读不了 %s：%s" % (路径, e), file=sys.stderr)
        return 0, 0, 1
    问题们 = 静态检查.检查(源码, os.path.basename(路径))
    if 诊断列表 is not None:
        诊断列表.extend(诊断代码.从静态问题(p, 路径) for p in 问题们)
    else:
        print(静态检查.报告(问题们, os.path.basename(路径)))
        print()
    错误数 = sum(1 for p in 问题们 if p.级别 == "错误")
    return len(问题们), 错误数, 0


def _跑查错(参数):
    """`核查错`：静态检查（不用运行就能发现写错的地方）。"""
    try:
        import 静态检查
        import 诊断代码
    except ImportError as e:
        print("查不了：模块不在（%s）" % e, file=sys.stderr)
        return 2
    路径们, json输出, 码 = _查错解析参数(参数)
    if 路径们 is None:
        return 码
    总数 = 0
    错误数 = 0
    读不到 = 0
    诊断列表: list | None = [] if json输出 else None
    for 路径 in 路径们:
        本数, 本错, 本读 = _查错单个文件(路径, 静态检查, 诊断列表)
        总数 += 本数
        错误数 += 本错
        读不到 += 本读
    if json输出:
        sys.stdout.write(诊断代码.序列化(诊断列表 or []))
        if 错误数:
            return 1
        return 2 if 读不到 else 0
    if 总数:
        print("共 %d 个问题（其中 %d 个错误）" % (总数, 错误数))
        if 读不到:
            print("另有 %d 个文件读不到（见上面的提示）" % 读不到, file=sys.stderr)
        if 错误数:
            return 1
        return 2 if 读不到 else 0
    if 读不到:
        return 2
    return 0



def _跑编译(参数):
    """`核编译`：把 .xht 程序编成独立的 exe（目标机器不用装 Python）。"""
    try:
        import 编译exe
    except ImportError as e:
        print("编不了：模块不在（%s）" % e, file=sys.stderr)
        return 2

    源 = None
    输出 = None
    带库 = []
    控制台 = True
    i = 0
    while i < len(参数):
        项 = 参数[i]
        if 项 in ("-o", "--输出"):
            if i + 1 >= len(参数):
                print("%s 后面要跟一个输出 .exe 路径" % 项, file=sys.stderr)
                return 2
            输出 = 参数[i + 1]
            i += 2
            continue
        if 项 == "--带库":
            if i + 1 >= len(参数):
                print("--带库 后面要跟一个 Python 包名", file=sys.stderr)
                return 2
            带库.append(参数[i + 1])
            i += 2
            continue
        if 项 == "--无窗":
            控制台 = False
            i += 1
            continue
        if 项 in ("--帮助", "-h"):
            print("用法：核编译 <文件%s> [-o 输出.exe] [--带库 包名] [--无窗]"
                  % _核().扩展名)
            print("  --带库   把第三方库也收进 exe（如 --带库 numpy）")
            print("  --无窗   不带控制台窗口（GUI 程序用）")
            return 0
        if 项.startswith("-"):
            print(
                "不认识的选项：「%s」。\n"
                "        已知选项：-o/--输出 <路径> --带库 <包名> --无窗 --帮助"
                % 项,
                file=sys.stderr,
            )
            return 2
        if 源 is None:
            源 = 项
        else:
            print(
                "多余的参数：「%s」。一次只能编译一个文件。" % 项,
                file=sys.stderr,
            )
            return 2
        i += 1

    if not 源:
        print("用法：核编译 <文件%s> [-o 输出.exe] [--带库 包名] [--无窗]"
              % _核().扩展名, file=sys.stderr)
        return 2

    print("正在编译 %s …（要几分钟，PyInstaller 在打包）" % 源)
    # 编出来的 exe 被占用（用户正开着它 / 杀毒软件在扫）、目标目录没写权限，
    # 都会在 copy2 / makedirs 处抛 OSError。这里是命令行入口，
    # 一条 traceback 对用户毫无用处，换成一句话说清楚。
    try:
        好, 说明 = 编译exe.编译(源, 输出, 控制台=控制台, 带库=带库)
    except 可恢复异常 as e:  # noqa: BLE001 - 命令行兜底，别甩 traceback
        print("编译失败：%s" % e, file=sys.stderr)
        print("      目标 exe 是不是正开着？先关掉它再试。", file=sys.stderr)
        return 1
    print(说明)
    if not 好:
        return 1
    print("提示：目标机器不用装 Python，双击这个 exe 就能跑。")
    return 0


def _格式化解析参数(参数):
    只检查 = False
    路径们 = []
    for 项 in 参数:
        if 项 in ("--检查", "--check"):
            只检查 = True
        elif 项.startswith("-"):
            print(
                "不认识的选项：「%s」。\n"
                "        用法：核 格式化 <文件> [--检查]" % 项,
                file=sys.stderr,
            )
            return None, None, 2
        else:
            路径们.append(项)
    if not 路径们:
        print("用法：核 格式化 <文件%s> [--检查]" % _核().扩展名)
        print("  --检查   只报告不改写（有差异时退出码 1）")
        print()
        print("只做安全变换：行尾空白、行首 Tab→4 空格、")
        print("运算符两侧空格、文件末尾补换行、行尾统一成 LF。")
        print("不动：字符串、注释、多行字符串的内容。")
        return None, None, 0
    return 只检查, 路径们, None


def _格式化单文件(路径, 只检查, 格式化):
    if not os.path.isfile(路径):
        print("找不到文件：%s" % 路径, file=sys.stderr)
        return 0, 1
    if not 路径.lower().endswith(_核().扩展名):
        print("跳过（不是 %s 文件）：%s" % (_核().扩展名, 路径), file=sys.stderr)
        return 0, 0
    try:
        源, 编码 = _核().读源码(路径, 返回编码=True, 严格=True)
    except (OSError, UnicodeDecodeError) as e:
        print("读不了 %s：%s" % (路径, _核().读失败说明(e, 路径)), file=sys.stderr)
        return 0, 1
    if _核()._像二进制(源):
        print("%s：不是文本文件（含 NUL 字节），不格式化" % 路径,
              file=sys.stderr)
        return 0, 1
    得 = 格式化.格式化(源)
    if not 得.有改动:
        if not 只检查:
            print("%s：已经是格式化过的样子。" % 路径)
        return 0, 0
    if 只检查:
        print("%s：%d 处需要格式化" % (路径, len(得.改动们)))
        for 行号, 说明 in 得.改动们[:10]:
            print("  第 %d 行：%s" % (行号, 说明))
        if len(得.改动们) > 10:
            print("  …（还有 %d 处）" % (len(得.改动们) - 10))
        return 1, 0
    好, 实编码, 换编码, 错误 = _核().写源码文件(
        路径, 得.新文, 编码=编码, 行尾="\n")
    if 好:
        print("%s：改了 %d 处。" % (路径, len(得.改动们)))
        return 1, 0
    print("写不进去 %s：%s" % (路径, 错误), file=sys.stderr)
    return 0, 1


def _跑格式化(参数):
    """`核 格式化 文件 [--检查]`：只做安全变换的格式化（任务 D）。"""
    try:
        import 格式化
    except ImportError as e:
        print("格式化模块不在（%s）" % e, file=sys.stderr)
        return 2
    只检查, 路径们, 码 = _格式化解析参数(参数)
    if 码 is not None:
        return 码
    有差异 = 0
    出错 = 0
    for 路径 in 路径们:
        本差, 本错 = _格式化单文件(路径, 只检查, 格式化)
        有差异 += 本差
        出错 += 本错
    if 出错:
        return 2
    if 只检查 and 有差异:
        return 1
    return 0



def _跑卸载(参数):
    """`核 卸载 包名`（`--pip` 卸 PyPI 库）。"""
    try:
        import 包管理器
    except ImportError as e:
        print("卸不了：包管理器模块不在（%s）" % e, file=sys.stderr)
        return 2
    走pip = "--pip" in 参数
    for 项 in 参数:
        if 项 in ("--帮助", "-h"):
            print("用法：核 卸载 <包名> [--pip]")
            return 0
        if 项 == "--pip":
            continue
        if 项.startswith("-"):
            # 与安装同一条原则：把 `--pi` 之类的拼写错误静默忽略，
            # 会让用户以为在卸 PyPI 包，实际卸的是本地同名 .xht 包。
            print(
                "不认识的选项：「%s」。\n"
                "        用法：核 卸载 <包名> [--pip]" % 项,
                file=sys.stderr,
            )
            return 2
    名字们 = [x for x in 参数 if not x.startswith("-")]
    if not 名字们:
        print("用法：核 卸载 <包名> [--pip]", file=sys.stderr)
        return 2
    全部成功 = True
    for 名 in 名字们:
        if 走pip:
            装名 = 名
            try:
                import pypi映射

                # 与 安装 同一个口径：中文名 → 英文导入名 → pip 发行包名。
                # 否则 `核 卸载 核配置库 --pip` 会去卸一个叫「核配置库」的包。
                装名 = pypi映射.安装名(pypi映射.英文名(名) or 名)
            except 可恢复异常:  # noqa: BLE001
                pass
            好, 说明 = 包管理器.卸PyPI(装名)
        else:
            好, 说明 = 包管理器.卸(名)
        print(说明)
        if not 好:
            全部成功 = False
    return 0 if 全部成功 else 1


def _包列表解析索引(参数):
    索引 = None
    下标 = 0
    while 下标 < len(参数):
        项 = 参数[下标]
        if 项 == "--索引":
            if 下标 + 1 >= len(参数):
                print("--索引 后面要跟一个索引路径", file=sys.stderr)
                return None, 2
            索引 = 参数[下标 + 1]
            下标 += 2
            continue
        print("不认识的参数：「%s」。用法：核 包列表 [--索引 路径]" % 项,
              file=sys.stderr)
        return None, 2
    return 索引, None


def _包列表打印已装(装了的, 包管理器):
    if not 装了的:
        print("还没装任何包。")
        print("提示：核 安装 <包名>（索引在 %s）" % 包管理器.默认索引路径())
        return
    for 名, 版本, 简介 in 装了的:
        print("  %-20s %-10s %s" % (名, 版本, 简介))


def _包列表打印索引(索引, 记录里, 包管理器):
    try:
        索引包们 = 包管理器.读索引(索引)
    except 可恢复异常 as e:
        索引包们 = {}
        print("（索引读不出来：%s）" % e)
    if not 索引包们:
        return
    print()
    print("索引里有 %d 个包（%s）：" % (len(索引包们), 包管理器.索引路径(索引)))
    for 名, 条目 in sorted(索引包们.items()):
        if not isinstance(条目, dict):
            continue
        标记 = "（已装）" if 名 in 记录里 else ""
        print("  %-20s %-10s %s%s"
              % (名, str(条目.get("版本", "")), 条目.get("简介", ""), 标记))


def _跑包列表(参数):
    """`核 包列表`：看装了什么。"""
    try:
        import 包管理器
    except ImportError as e:
        print("列不了：包管理器模块不在（%s）" % e, file=sys.stderr)
        return 2
    索引, 码 = _包列表解析索引(参数)
    if 索引 is None and 码 is not None:
        return 码
    目录 = 包管理器.库目录()
    装了的 = 包管理器.列()
    print("库目录：%s" % 目录)
    _包列表打印已装(装了的, 包管理器)
    记录里 = {x[0] for x in 装了的}
    孤儿 = [x for x in 包管理器.库目录里的包() if x not in 记录里]
    if 孤儿:
        print("（目录里有但没记录：%s —— 可能被手工拷进去的）" % "、".join(孤儿))
    _包列表打印索引(索引, 记录里, 包管理器)
    return 0



def _开旧工坊(参数, 原因):
    """打开 tkinter 版（保留的后门，不推荐）。"""
    if 原因:
        print("提示：%s" % 原因, file=sys.stderr)
        print("      改用 tkinter 旧界面（功能停在 0.0.6）。", file=sys.stderr)
        print("      想让 Qt 界面能用，请安装 PySide6：", file=sys.stderr)
        print("        py -3 -m pip install PySide6-Essentials", file=sys.stderr)
    try:
        import 核工坊
    except 可恢复异常 as e:  # noqa: BLE001 - 缺 tkinter/DLL 也要给中文提示
        print("打不开图形界面：%s" % e, file=sys.stderr)
        print(
            "请确认 核工坊Qt.py / 核工坊.py 与 核.py、核命令行.py 等内核文件在同一个文件夹。",
            file=sys.stderr,
        )
        return 1
    return 核工坊.启动(参数)


def 主入口():
    准备输出()
    准备输入()
    return 命令行(sys.argv[1:])
