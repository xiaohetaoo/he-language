# -*- coding: utf-8 -*-
"""核语言编译、执行、.xht 导入器与文件级入口。"""

import os
import re
import sys

from 未定义清单 import 未定义文件名, 取报告, 默认报告路径
from 核文件 import 读失败说明, 读源码, 写源码文件
from 核诊断 import 显示语法错误, 显示运行错误
import 诊断代码
from 核绑定 import 语法错误, 转译
from 核命令行 import 准备输出, 准备输入
from 异常边界 import 可恢复异常

扩展名 = ".xht"


def 编译源码(源码, 文件名, 报告=None, 流=None):
    """返回 (code, 译源码)。失败时已打印错误，code 为 None。"""
    try:
        译 = 转译(源码, 文件名, 报告)
    except 语法错误 as e:
        # 转译阶段自己判出来的错误（并列抛出、括号没闭合……）：
        # 与下面 compile 失败走同一条「友好提示」路，不能让它变成 traceback。
        #
        # **也要给出源码那一行 + 指示符** —— 光说「第 1 行第 6 列」，
        # 用户不知道那一行写了什么，得自己数着找。Python 自己的
        # SyntaxError 是会给「原文：」的，两条路要口径一致。
        _显示核语法错误(源码, e, 文件名, 流 or sys.stderr)
        return None, ""
    try:
        代码 = compile(译, 文件名, "exec")
    except SyntaxError as e:
        显示语法错误(源码, 译, e, 文件名, 流)
        return None, 译
    except ValueError as e:
        (流 or sys.stderr).write("编译失败：%s\n" % e)
        return None, 译
    return 代码, 译


def _列宽(文本):
    """文本在等宽终端里占几列（中文 2 列，其余 1 列）。

    CJK 统一表意文字、全角标点都算 2 列；ASCII 与半角符号算 1 列。
    只用来给错误信息画指示符，不需要处理组合字符那些边角情况。
    """
    宽 = 0
    for 字 in 文本 or "":
        码 = ord(字)
        # CJK 统一表意文字 / 全角符号与标点 / 假名 / 谚文
        if (0x2E80 <= 码 <= 0x9FFF or 0xAC00 <= 码 <= 0xD7AF
                or 0xF900 <= 码 <= 0xFAFF or 0xFF00 <= 码 <= 0xFF60
                or 0xFFE0 <= 码 <= 0xFFE6):
            宽 += 2
        else:
            宽 += 1
    return 宽


def _显示核语法错误(源码, e, 文件名, 流):
    """把 `核.语法错误` 渲染成和 Python SyntaxError 一样的样子。

    输出格式（与 显示语法错误 对齐）：
        语法错误：<文件> 第 N 行
          原文：核定义 f(:
               ^        ← 指向出错的列
          原因：第 6 列：`(` 没有闭合 ……
    """
    行号 = getattr(e, "行", None) or 0
    源行们 = 源码.splitlines()
    原文 = 源行们[行号 - 1] if 0 < 行号 <= len(源行们) else ""

    if 行号 > 0:
        流.write("语法错误：%s 第 %d 行\n" % (文件名, 行号))
    else:
        # 少数语法错误没有行号（比如调用方手工构造的 语法错误）。
        # 写「第 0 行」会让人去找一个不存在的行；只报文件名更诚实。
        流.write("语法错误：%s\n" % 文件名)
    if 原文:
        流.write("  原文：%s\n" % 原文)
        # 从消息里抠出列号（「第 N 行第 M 列：」），画一个指示符。
        # 抠不到就不画 —— 宁可少画，也不要画错位置误导人。
        m = re.search(r"第\s*(\d+)\s*列", e.消息 or "")
        if m:
            列 = int(m.group(1))
            # **按屏幕列宽算，不是字符数** ——
            # `len("  原文：")` 是 5，但屏幕宽度是 8（中文占 2 列）。
            # 按字符数算会让 ^ 偏掉一半（截图审查里偏了 5 列）。
            前缀宽 = _列宽("  原文：")
            已占 = _列宽(原文[:max(0, 列 - 1)])
            流.write(" " * (前缀宽 + 已占) + "^\n")
    流.write("  原因：%s\n" % (e.消息 or "").strip())
    行号诊断 = 诊断代码.从语法异常(e, 文件名).get("代码", "")
    if 行号诊断:
        流.write("  错误码：%s\n" % 行号诊断)
    流.flush()


def _当前脚本目录():
    """记住正在运行的主脚本所在目录，供 .xht 导入器兜底查找。"""
    return getattr(_当前脚本目录, "_值", "")


def _库目录们():
    """装好的包在哪些目录里。

    路径策略在轻量的 库路径 里，不在导入期把整个包管理器拉进来；
    包管理器可能不在（比如源码裁剪过的版本），所以整个包起来，
    不能让导入器因为它不在就崩。
    """
    目录们 = []
    try:
        import 库路径

        目录们.append(库路径.库目录())
    except 可恢复异常:  # noqa: BLE001 - 库路径模块不在就不装库里的包
        pass
    覆盖 = os.environ.get("核语言_库目录")
    if 覆盖:
        目录们.append(os.path.abspath(覆盖))
    # 去掉重复
    结果 = []
    for 目录 in 目录们:
        if 目录 and 目录 not in 结果:
            结果.append(目录)
    return 结果


def _装xht导入器():
    """让 `核导入 工具` 能加载同目录的 工具.xht。

    做法是注册一个 meta path finder：遇到 .xht 文件时，用同一个转译器
    把中文源码转成 Python 再执行，得到的模块和普通 Python 模块一样可用。
    只认 .xht，不影响任何正常导入。
    """
    import importlib.abc
    import importlib.util

    if getattr(_装xht导入器, "_已装", False):
        return
    setattr(_装xht导入器, "_已装", True)

    class 加载器(importlib.abc.Loader):
        def __init__(self, 全路径, 是包=False):
            self.全路径 = 全路径
            #: 这个 .xht 是不是「包入口」（`库/包名/包名.xht`）。
            #: 必须如实回答 is_package，否则 importlib 不会给模块挂
            #: `__path__`，`核导入 包.子模块` 直接报
            #: ModuleNotFoundError: '包' is not a package ——
            #: 而包目录里明明躺着 子模块.xht。
            self.是包 = 是包

        def create_module(self, spec):
            return None

        def is_package(self, 全名):
            return self.是包

        def exec_module(self, module):
            源码 = 读源码(self.全路径)
            try:
                译 = 转译(源码, self.全路径, None)
                代码 = compile(译, self.全路径, "exec")
            except 语法错误 as e:
                # 导入的包里语法不对，要报成 ImportError（处理器按导入错误
                # 展示），而不是让一段与用户代码无关的语法错误直接炸成
                # traceback —— 用户看不出到底是哪个包、哪一行。
                raise ImportError(
                    "导入 %s 时语法不对：%s" % (self.全路径, e.消息)) from e
            except SyntaxError as e:
                raise ImportError(
                    "导入 %s 时语法不对：第 %s 行 %s"
                    % (self.全路径, getattr(e, "lineno", "?"), e.msg)) from e
            exec(代码, module.__dict__)

    class 查找器(importlib.abc.MetaPathFinder):
        def _造规格(self, 全名, 候选, 加载器对象, 是包=False):
            规格 = importlib.util.spec_from_loader(
                全名, 加载器对象, origin=候选, is_package=是包
            )
            if 规格 is not None:
                # spec_from_loader 默认 has_location=False，模块里会没有
                # __file__（用户包写 open(__file__) 直接 NameError）。
                # 包还必须挂上真实的 __path__，否则 `包.子模块` 找不到
                # 包目录里的子模块。
                规格.has_location = True
                if 是包:
                    规格.submodule_search_locations = [os.path.dirname(候选)]
            return 规格

        def find_spec(self, 全名, 搜索路径, 目标=None):
            末名 = 全名.rsplit(".", 1)[-1]
            if 搜索路径:
                # 包内子模块：只认包自己的目录，不能跑去工作目录或库根目录
                # 找同名文件，否则 `包.甲` 可能错加载成顶层的 甲.xht。
                目录集 = list(搜索路径)
            else:
                # 顶层导入（或旧式空包路径）：按 sys.path、当前工作目录、
                # 当前脚本目录、库目录兜底。
                目录集 = list(sys.path) + [
                    os.getcwd(), _当前脚本目录()
                ] + _库目录们()
            for 目录 in 目录集:
                if not 目录:
                    continue
                try:
                    目录 = os.fsdecode(目录)
                except TypeError:
                    continue
                if not os.path.isdir(目录):
                    continue
                # 布局一：目录里直接放着 名字.xht（脚本同目录的 .xht）
                候选 = os.path.join(目录, 末名 + 扩展名)
                if os.path.isfile(候选):
                    return self._造规格(全名, 候选, 加载器(候选))
                # 布局二：目录/包名/包名.xht（**装好的包都在这儿**）
                # 像 Python 的 site-packages/pkg/mod.py —— 一个包一个目录。
                # 不认这一种的话，「核 安装」装完却导入不到。
                候选2 = os.path.join(目录, 末名, 末名 + 扩展名)
                if os.path.isfile(候选2):
                    # is_package=True + __path__=[目录/末名]：
                    # `核导入 包.子模块` 才能继续往包目录里找。
                    return self._造规格(
                        全名, 候选2, 加载器(候选2, 是包=True), 是包=True)
                # 布局三：包目录下的子模块（核导入 包.子模块）
                if "." in 全名:
                    段们 = 全名.split(".")
                    if len(段们) >= 2:
                        候选3 = os.path.join(
                            目录, *段们[:-1], 段们[-1] + 扩展名)
                        if os.path.isfile(候选3):
                            return self._造规格(
                                全名, 候选3, 加载器(候选3))
            return None

    sys.meta_path.insert(0, 查找器())


def 执行代码(代码, 源码, 文件名, 参数=None, 流=None):
    全局 = {"__name__": "__main__", "__file__": 文件名, "__doc__": None}
    旧参数 = sys.argv
    旧脚本目录 = getattr(_当前脚本目录, "_值", "")
    sys.argv = [文件名] + list(参数 or [])
    # 让脚本所在目录可被导入，并按需把同目录的 .xht 当成模块
    脚本目录 = os.path.dirname(os.path.abspath(文件名)) if 文件名 else ""
    setattr(_当前脚本目录, "_值", 脚本目录)
    _旧路径 = list(sys.path)
    if 脚本目录 and os.path.isdir(脚本目录) and 脚本目录 not in sys.path:
        sys.path.insert(0, 脚本目录)
    try:
        _装xht导入器()
        exec(代码, 全局)
    except SystemExit as e:
        码 = e.code
        if 码 is None:
            return 0
        if isinstance(码, int):
            return 码
        print(码, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已中断", file=sys.stderr)
        return 130
    except BaseException as e:  # noqa: BLE001 - 用户程序的异常都要接住
        显示运行错误(e, 源码, 文件名, 流)
        return 1
    finally:
        sys.argv = 旧参数
        setattr(_当前脚本目录, "_值", 旧脚本目录)
        sys.path[:] = _旧路径
    return 0


def 路径问题(路径):
    """路径不能用时返回一句中文说明；能用时返回空串。

    三个入口（运行/检查/转译）都要先过这一关。以前只有 运行 查了
    os.path.exists，检查与转译直接 读源码(路径) —— 路径写错就甩一段
    FileNotFoundError 的英文 traceback 给用户；而三个入口都没拦目录，
    「核 运行 例子」会得到 PermissionError。项目一直要求错误提示中文化，
    这里补齐。
    """
    if not 路径:
        return "没有给出文件路径。"
    if os.path.isdir(路径):
        return "「%s」是一个目录，不是 %s 源文件。" % (路径, 扩展名)
    if not os.path.exists(路径):
        return "找不到文件：%s" % 路径
    if not os.path.isfile(路径):
        return "「%s」不是普通文件，打不开。" % 路径
    return ""


def _像二进制(文本):
    """文本里出现 NUL 就当二进制 —— 和界面「打开」的判定同一口径。

    纯 ASCII 控制字节的二进制（.exe/.png 的头部）在 UTF-8 下是**能解码**的，
    以前 `核 运行 图.png` 会把整张图当源码去转译，报出一堆
    「第 1 行：invalid character …」；`核 检查` 也一样。
    用户明显是拿错了文件，应该直接说清楚，而不是让他去改一张 PNG。
    """
    return "\x00" in 文本


def 运行文件(路径, 参数=None, 报告路径=None):
    问题 = 路径问题(路径)
    if 问题:
        print(问题, file=sys.stderr)
        return 2
    准备输出()
    准备输入()
    try:
        源码 = 读源码(路径)
    except (OSError, UnicodeDecodeError) as e:
        print(读失败说明(e, 路径), file=sys.stderr)
        return 2
    if _像二进制(源码):
        print("不是文本文件（含 NUL 字节）：%s" % 路径, file=sys.stderr)
        return 2
    报告 = 取报告(报告路径 or 默认报告路径(路径))
    try:
        代码, _ = 编译源码(源码, 路径, 报告)
        if 代码 is None:
            return 1
        return 执行代码(代码, 源码, 路径, 参数)
    finally:
        报告.保存()


def 检查诊断(路径):
    """执行语法检查并返回 (退出码, 结构化诊断列表)，供 `--json` 与编辑器复用。"""
    问题 = 路径问题(路径)
    if 问题:
        return 2, [诊断代码.组装诊断(
            诊断代码.代码_路径, 问题, "错误", 路径, 来源="检查")]
    try:
        源码 = 读源码(路径)
    except UnicodeDecodeError as e:
        return 2, [诊断代码.组装诊断(
            诊断代码.代码_编码, 读失败说明(e, 路径), "错误", 路径, 来源="检查")]
    except OSError as e:
        return 2, [诊断代码.组装诊断(
            诊断代码.代码_IO, 读失败说明(e, 路径), "错误", 路径, 来源="检查")]
    if _像二进制(源码):
        return 2, [诊断代码.组装诊断(
            诊断代码.代码_二进制, "不是文本文件（含 NUL 字节）：%s" % 路径,
            "错误", 路径, 来源="检查")]
    报告 = 取报告(默认报告路径(路径))
    try:
        try:
            译 = 转译(源码, 路径, 报告)
        except 语法错误 as e:
            return 1, [诊断代码.组装诊断(
                诊断代码.代码_转译, e.消息 or str(e), "错误", 路径,
                getattr(e, "行", 0) or 0, 0, 来源="检查")]
        try:
            compile(译, 路径, "exec")
        except SyntaxError as e:
            from 核诊断 import 语法诊断
            return 1, [语法诊断(源码, 译, e, 路径)]
        except ValueError as e:
            return 1, [诊断代码.组装诊断(
                诊断代码.代码_编译, e, "错误", 路径, 来源="检查")]
    finally:
        报告.保存()
    return 0, []


def 检查文件(路径, 结构化=False):
    if 结构化:
        码, 诊断们 = 检查诊断(路径)
        sys.stdout.write(诊断代码.序列化(诊断们))
        return 码
    问题 = 路径问题(路径)
    if 问题:
        print(问题, file=sys.stderr)
        return 2
    try:
        源码 = 读源码(路径)
    except (OSError, UnicodeDecodeError) as e:
        print(读失败说明(e, 路径), file=sys.stderr)
        return 2
    if _像二进制(源码):
        print("不是文本文件（含 NUL 字节）：%s" % 路径, file=sys.stderr)
        return 2
    报告 = 取报告(默认报告路径(路径))
    try:
        代码, _ = 编译源码(源码, 路径, 报告)
    finally:
        报告.保存()
    if 代码 is None:
        return 1
    print("检查通过：%s" % 路径)
    return 0


def _同文件路径(路径, 输出路径):
    try:
        return os.path.exists(输出路径) and os.path.samefile(路径, 输出路径)
    except OSError:
        return os.path.normcase(os.path.abspath(路径)) == os.path.normcase(
            os.path.abspath(输出路径)
        )


def _检查输出路径(路径, 输出路径):
    if os.path.isdir(输出路径):
        print(
            "输出路径是文件夹，不能当文件名用：%s\n"
            "        请换一个以 .py 结尾的文件名。" % 输出路径,
            file=sys.stderr,
        )
        return 2
    if 输出路径.endswith((".", " ")):
        print(
            "输出文件名结尾不能是点或空格（Windows 会把它悄悄吃掉）：%s"
            % 输出路径,
            file=sys.stderr,
        )
        return 2
    if _同文件路径(路径, 输出路径) and "--覆盖" not in (sys.argv[1:] or []):
        print(
            "输出路径就是源文件本身：这会把 %s 的源码覆盖成转译后的 Python。\n"
            "        确实要这么做，请加 --覆盖。" % 路径,
            file=sys.stderr,
        )
        return 2
    输出目录 = os.path.dirname(os.path.abspath(输出路径))
    if 输出目录 and not os.path.isdir(输出目录):
        print("写不出文件：输出目录不存在：%s" % 输出目录, file=sys.stderr)
        return 2
    if 输出路径.lower().endswith(".xht") and "--覆盖" not in (sys.argv[1:] or []):
        print(
            "输出文件不能以 .xht 结尾：那会把核语言源码变成 Python。\n"
            "        请换一个 .py 文件名；确实要这么写请加 --覆盖。",
            file=sys.stderr,
        )
        return 2
    return None


def 转译文件(路径, 输出路径=None):
    问题 = 路径问题(路径)
    if 问题:
        print(问题, file=sys.stderr)
        return 2
    try:
        源码 = 读源码(路径)
    except (OSError, UnicodeDecodeError) as e:
        print(读失败说明(e, 路径), file=sys.stderr)
        return 2
    if _像二进制(源码):
        print("不是文本文件（含 NUL 字节）：%s" % 路径, file=sys.stderr)
        return 2
    报告 = 取报告(默认报告路径(路径))
    try:
        try:
            译 = 转译(源码, 路径, 报告)
        except 语法错误 as e:
            print(str(e.消息).rstrip(), file=sys.stderr)
            return 1
    finally:
        报告.保存()
    if not 输出路径:
        准备输出()
        sys.stdout.write(译)
        if not 译.endswith("\n"):
            sys.stdout.write("\n")
        return 0
    错误码 = _检查输出路径(路径, 输出路径)
    if 错误码 is not None:
        return 错误码
    成功, _实, _换, 错 = 写源码文件(输出路径, 译, "utf-8", "\n")
    if not 成功:
        print("写不出文件：%s（%s）" % (输出路径, 错), file=sys.stderr)
        return 2
    print("已写出：%s" % 输出路径)
    return 0



def 查看报告(路径=None):
    """查看未定义清单。

    带路径时看的是**那个文件所在目录**的清单（和运行时写出的位置一致）；
    不带路径时看当前目录的，并提示别的目录里可能也有。
    """
    报告路径 = 默认报告路径(路径) if 路径 else os.path.join(os.getcwd(), 未定义文件名)
    if not os.path.exists(报告路径):
        print("还没有未定义记录：%s" % 报告路径)
        if not 路径:
            print("提示：清单写在**运行的文件所在目录**下。", file=sys.stderr)
            print("      例如「核 报告 D:\\项目\\a.xht」会去看 D:\\项目\\未定义.txt。",
                  file=sys.stderr)
        return 0
    print("未定义清单：%s\n" % 报告路径)
    # 这份清单是给用户手工编辑的：记事本可能存成带 BOM 的 UTF-8 或 ANSI(GBK)。
    # 以前写死 utf-8 直接 open，读这种文件抛 UnicodeDecodeError，
    # 「核 报告」在终端里甩一段英文 traceback。走读源码的同一套编码探测。
    try:
        内容 = 读源码(报告路径)
    except (OSError, UnicodeDecodeError) as e:
        print("读不了未定义清单：%s（%s）" % (报告路径, e), file=sys.stderr)
        return 2
    sys.stdout.write(内容)
    return 0
