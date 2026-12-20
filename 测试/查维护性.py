# -*- coding: utf-8 -*-
"""维护性护栏：拆分后的依赖方向、组合边界、清单登记与测试基建。

只验结构约定，不导入 Qt 界面（确保 --快 纯逻辑集合真的轻）：
  1. 核文件.py / 核对照表.py / 核诊断.py 可独立导入，不反向依赖 核.py；
  2. 核.py 重新导出旧的读写、词表、诊断、命令行入口，旧调用方不破；
  3. 未定义清单直接依赖 核文件.读源码，报告对象并发记录不丢；
  4. 工坊会话/项目树已改为显式 Protocol + 组合，主窗不再继承 mixin；
  5. 对话框窄宿主 Protocol 与构造函数标注一致（读源码校验，不 import Qt）；
  6. 文件清单、架构说明登记完整；测试工具使用面扩大、--快 集合不含 Qt；
  7. 包管理记录跨进程锁、配置 schema 版本表驱动。
"""

import ast
import importlib.util
import inspect
import os
import re
import sys
import threading

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)
sys.path.insert(0, 这里)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

验 = 检查器("维护性护栏")


def _读(相对路径):
    with open(os.path.join(根目录, 相对路径), encoding="utf-8") as f:
        return f.read()


# 先只导入底层模块：此时 核.py 不应被加载，证明没有反向依赖。
import 核文件  # noqa: E402

验.检("核" not in sys.modules, "核文件.py 可独立导入，不依赖 核.py")
验.检(all(hasattr(核文件, 名) for 名 in (
    "读编码顺序", "读失败说明", "写源码文件", "读源码")),
    "核文件.py 暴露完整的读写入口")

临时 = 临时目录("核维护性_")
try:
    样例 = os.path.join(临时, "子目录", "样例.xht")
    好, 实编码, 换编码, 错 = 核文件.写源码文件(样例, "核说（1）\r\n", "utf-8", "\n")
    验.检(好 and 实编码 == "utf-8" and 换编码 == "" and 错 == "",
        "核文件.写源码文件 可原子写入并自动建目录", repr((好, 实编码, 错)))
    文本, 读编码 = 核文件.读源码(样例, 返回编码=True)
    验.检(文本 == "核说（1）\n" and 读编码 == "utf-8",
        "核文件.读源码 返回文本与编码", repr((文本, 读编码)))
    # 编码探测：UTF-16BE 带 BOM 读写后字节序不能翻转
    BE = os.path.join(临时, "大端.xht")
    with open(BE, "wb") as f:
        f.write(b"\xfe\xff" + "核说（2）\n".encode("utf-16-be"))
    文, 编 = 核文件.读源码(BE, 返回编码=True)
    好2, 实2, _换2, _错2 = 核文件.写源码文件(BE, 文, 编, "\n")
    with open(BE, "rb") as f:
        头 = f.read(2)
    验.检(好2 and 实2 == "utf-16-be" and 头 == b"\xfe\xff",
        "UTF-16BE 往返保存仍保留大端 BOM", repr((实2, 头)))

    import 未定义清单  # noqa: E402

    报 = 未定义清单.未定义报告(os.path.join(临时, "未定义.txt"))

    def _并发记录():
        for _ in range(100):
            报.记录("写法", "关键字", "样例.xht", 1, 1)

    _线们 = [threading.Thread(target=_并发记录) for _ in range(4)]
    for _线 in _线们:
        _线.start()
    for _线 in _线们:
        _线.join(10)
    验.检(报.条目.get(("写法", "关键字"), {}).get("次数") == 400,
        "未定义报告.记录 实例锁下并发计数不丢失",
        repr(报.条目.get(("写法", "关键字"))))
finally:
    清理目录(临时)

import 核对照表  # noqa: E402
import 核诊断  # noqa: E402

验.检("核" not in sys.modules,
      "核对照表.py / 核诊断.py 可独立导入，不反向依赖 核.py")
验.检(all(hasattr(核对照表, 名) for 名 in (
    "关键词表", "函数表", "异常表", "模块表", "模块名反查", "库成员反查")),
    "核对照表.py 暴露完整的词表/模块表入口")
验.检(all(hasattr(核诊断, 名) for 名 in (
    "显示语法错误", "显示运行错误", "_语法线索")),
    "核诊断.py 暴露语法/运行诊断入口")

import 核  # noqa: E402

验.检(核.读源码 is 核文件.读源码 and 核.写源码文件 is 核文件.写源码文件
      and 核.读失败说明 is 核文件.读失败说明
      and 核.读编码顺序 is 核文件.读编码顺序,
      "核.py 重新导出的旧读写名字指向同一实现")
验.检(all(getattr(核, 名) is getattr(核对照表, 名) for 名 in (
    "关键词表", "函数表", "方法表", "异常表", "模块表", "模块名反查", "库成员反查")),
    "核.py 重新导出的词表名字指向 核对照表 同一对象")
验.检(all(getattr(核, 名) is getattr(核诊断, 名) for 名 in (
    "显示语法错误", "显示运行错误", "_语法线索", "_疑似关键字")),
    "核.py 重新导出的诊断名字指向 核诊断 同一对象")
import 核命令行  # noqa: E402

验.检(all(getattr(核, 名) is getattr(核命令行, 名) for 名 in (
    "命令行", "主入口", "交互模式", "打印帮助", "准备输出", "准备输入",
    "_跑安装", "_跑补语言", "_跑格式化", "帮助文本")),
    "核.py 重新导出的命令行/交互名字指向 核命令行 同一对象")
_核正文 = _读("核.py")
_命令行正文 = _读("核命令行.py")
验.检("def 命令行(" not in _核正文 and "def 命令行(" in _命令行正文
      and "def 交互模式(" not in _核正文 and "def 交互模式(" in _命令行正文
      and "def _核(" in _命令行正文,
      "命令行与交互模式已迁到 核命令行.py，内核只保留转译与执行")
验.检("import 核\n" not in _命令行正文.split("def _核()", 1)[0],
      "核命令行.py 不在模块顶层直接 import 核（避免直跑 核.py 时重复加载）")
验.检({"核.py", "核命令行.py", "核对照表.py", "核诊断.py", "核文件.py"}
      <= set(getattr(核, "内核指纹文件", ()))
      and "内核指纹文件" in _读("帮助窗口.py"),
      "关于页内核指纹覆盖拆分后的全部内核核心文件")

import 未定义清单 as _未定义清单  # noqa: E402

验.检(_未定义清单.读源码 is 核文件.读源码,
      "未定义清单直接依赖 核文件.读源码（无循环导入）")

# ---- 工坊会话/项目树：显式 Protocol + 组合，不再继承 mixin ----
_会话源 = _读("工坊会话.py")
_树源 = _读("工坊项目树.py")
_主窗源 = _读("核工坊Qt.py")


def _顶层类名(源):
    return {
        n.name for n in ast.parse(源).body if isinstance(n, ast.ClassDef)
    }


def _顶层类(源, 名):
    for n in ast.parse(源).body:
        if isinstance(n, ast.ClassDef) and n.name == 名:
            return n
    return None


_会话类 = _顶层类名(_会话源)
_树类 = _顶层类名(_树源)
验.检(
    "会话方法" not in _会话类
    and {"会话宿主", "会话助手"} <= _会话类
    and "项目树方法" not in _树类
    and {"项目树宿主", "项目树助手"} <= _树类,
    "工坊会话/项目树改为 宿主 Protocol + 助手类，旧 mixin 已移除",
)
_会话宿主 = _顶层类(_会话源, "会话宿主")
_树宿主 = _顶层类(_树源, "项目树宿主")
_主窗类 = _顶层类(_主窗源, "主窗")
_主窗基类 = [ast.unparse(b).strip() for b in (_主窗类.bases if _主窗类 else [])]
验.检(
    _主窗基类 == ["QMainWindow"]
    and _会话宿主 is not None
    and any(ast.unparse(b).strip() == "Protocol" for b in _会话宿主.bases)
    and _树宿主 is not None
    and any(ast.unparse(b).strip() == "Protocol" for b in _树宿主.bases),
    "主窗只继承 QMainWindow，助手依赖通过显式 Protocol 声明",
    repr(_主窗基类),
)
_主窗方法 = {
    n.name for n in (_主窗类.body if _主窗类 else [])
    if isinstance(n, ast.FunctionDef)
}
_必需转发 = {
    "_会话要关机", "_写恢复文件", "_记录恢复文件", "_标记退出中", "_恢复标签页",
    "存配置", "_填最近菜单", "加最近", "_装项目树首屏", "装载项目树",
    "_记展开的项目目录", "_恢复展开的项目目录", "_取文件图标", "_取文件夹图标",
    "_刷新项目树图标", "_填目录", "_展开树", "_双击树", "_树右键",
}
验.检(
    _必需转发 <= _主窗方法
    and "self._会话助手 = 会话助手(self)" in _主窗源
    and "self._项目树助手 = 项目树助手(self)" in _主窗源,
    "主窗通过组合持有两个助手并保留全部薄转发入口",
    repr(sorted(_必需转发 - _主窗方法)),
)

# ---- 对话框窄宿主 Protocol 与构造函数标注（读源码，不导入 Qt） ----
import 界面核心  # noqa: E402

_窄协议名 = (
    "快速打开宿主", "项目查找宿主", "查找对话框宿主", "跳转对话框宿主",
    "版本控制窗口宿主", "版本历史宿主", "关于对话框宿主",
)
验.检(all(hasattr(界面核心, 名) for 名 in _窄协议名),
      "界面核心暴露全部对话框窄宿主 Protocol",
      repr([名 for 名 in _窄协议名 if not hasattr(界面核心, 名)]))


def _源码主窗注(源, 类名):
    m = re.search(
        r"^class %s\b.*?^\s+def __init__\(self,\s*主窗:\s*([^,\)]+)" % re.escape(类名),
        源, re.M | re.S,
    )
    return m.group(1).strip() if m else ""


for _文件, _类名, _协议短名 in (
    ("快速打开.py", "快速打开", "快速打开宿主"),
    ("项目查找窗口.py", "项目查找对话框", "项目查找宿主"),
    ("查找对话框.py", "查找对话框", "查找对话框宿主"),
    ("查找对话框.py", "跳转对话框", "跳转对话框宿主"),
    ("版本控制窗口.py", "版本控制窗口", "版本控制窗口宿主"),
    ("帮助窗口.py", "版本历史对话框", "版本历史宿主"),
    ("帮助窗口.py", "关于对话框", "关于对话框宿主"),
):
    _注 = _源码主窗注(_读(_文件), _类名)
    _期 = "界面核心." + _协议短名
    验.检(_注 == _期,
          "%s 构造函数标注窄宿主 %s" % (_类名, _期),
          "_注=%r" % (_注,))

# ---- 测试基建：测试工具使用面、--快 无 Qt 直接导入 ----
import 文件清单  # noqa: E402

验.检(all(名 in 文件清单.核心代码 for 名 in (
    "核文件.py", "核对照表.py", "核诊断.py", "核命令行.py",
    "工坊会话.py", "工坊项目树.py")),
    "核文件/核对照表/核诊断/核命令行与主窗拆分模块已登记进核心代码清单")
验.检("架构说明.md" in 文件清单.文档, "架构说明.md 已登记进文档清单")
正文 = _读("架构说明.md")
验.检(all(词 in 正文 for 词 in (
    "核文件.py", "核对照表.py", "核诊断.py", "核命令行.py", "界面核心.py",
    "工坊会话.py", "工坊项目树.py", "会话宿主", "项目树宿主",
    "旧 Tk 版", "测试/文件清单.py", "测试\\跑全部.py", "测试工具.py")),
    "架构说明覆盖分层、组合协议、旧 Tk 冻结区、清单来源与本地检查命令")

_测试目录 = os.path.join(根目录, "测试")
_用测试工具 = []
_自带检 = []
_裸临时 = []
for _名 in sorted(os.listdir(_测试目录)):
    if not (_名.endswith(".py") and _名 != "测试工具.py"):
        continue
    _源 = _读("测试/" + _名)
    if "from 测试工具 import" in _源:
        _用测试工具.append(_名)
    if re.search(r"^def 检\(", _源, re.M) and "检查器" not in _源:
        _自带检.append(_名)
    if _名 not in ("跑全部.py", "查维护性.py") and "mkdtemp(" in _源:
        _裸临时.append(_名)
验.检(len(_用测试工具) >= 40,
      "测试工具.py 已被至少 40 个测试/工具脚本复用（实际 %d 个）" % len(_用测试工具),
      repr(_用测试工具))
验.检(not _自带检, "所有自带 检() 的测试脚本都改用 测试工具.检查器",
      "仍自带：%r" % (_自带检,))
验.检(not _裸临时, "测试脚本统一用 测试工具.临时目录（不再裸调 mkdtemp）",
      "仍裸调：%r" % (_裸临时,))

规格 = importlib.util.spec_from_file_location(
    "跑全部_维护性检查", os.path.join(_测试目录, "跑全部.py"))
_跑全部 = importlib.util.module_from_spec(规格)
规格.loader.exec_module(_跑全部)
_qt前缀 = "Py" + "Side6"


def _直接导入Qt(源):
    for 节点 in ast.walk(ast.parse(源)):
        if isinstance(节点, ast.ImportFrom):
            if (节点.module or "").split(".")[0] == _qt前缀:
                return True
        elif isinstance(节点, ast.Import):
            if any(a.name.split(".")[0] == _qt前缀 for a in 节点.names):
                return True
    return False


_拉Qt = [脚本 for 脚本 in sorted(_跑全部.快测脚本)
        if os.path.isfile(os.path.join(_测试目录, 脚本))
        and _直接导入Qt(_读("测试/" + 脚本))]
验.检(not _拉Qt, "--快 纯逻辑集合的脚本自身不直接导入 Qt",
      "直接导入 Qt 的脚本=%r" % (_拉Qt,))
验.检(not (_跑全部.快测脚本 & _跑全部.快测界面脚本),
      "--快 与 --快界面 两个集合不相交")
验.检(界面核心.可打开后缀 and 界面核心.可打开后缀[0] == 核.扩展名,
      "界面可打开后缀表包含内核源文件后缀", repr(界面核心.可打开后缀))
验.检(界面核心.是项目隐藏目录("build_v001") and not 界面核心.是项目隐藏目录("源码"),
      "隐藏目录规则按同一份模式表派生")

# ---- 记录写入与配置 schema 的静态约束 ----
_包源 = _读("包管理器.py")
验.检(not re.search(r"^\s*_上次损坏记录\s*=", _包源, re.M)
      and "def 改记录(" in _包源
      and "def _记录文件锁(" in _包源,
      "包管理记录去掉模块级损坏状态，提供跨进程锁与 改记录 事务")
_配源 = _读("配置.py")
验.检("当前配置版本" in _配源 and "_字段规则" in _配源
      and "_迁移步骤" in _配源,
      "配置清洗改为表驱动 schema + 版本迁移")
验.检("--porcelain\", \"-uall" not in _读("版本控制.py")
      and '"-uall"' not in _读("版本控制.py"),
      "版本控制不再用 -uall 展开巨大未跟踪目录")

# ---- 0.6.1 依赖治理与分层护栏 ----
_需求 = []
for _行 in _读("requirements.txt").splitlines():
    _行 = _行.strip()
    if not _行 or _行.startswith("#"):
        continue
    _需求.append(_行)
验.检(bool(_需求) and all("==" in _行 for _行 in _需求),
      "requirements.txt 依赖全部锁定精确版本", repr(_需求))
验.检(all(_行.split("==")[0].strip() != "PySide6" for _行 in _需求),
      "不直接依赖 PySide6 元包（用 PySide6-Essentials 控制体积）", repr(_需求))
_dev需求 = _读("requirements-dev.txt")
验.检("-r requirements.txt" in _dev需求 and "pyflakes==4.1.0" in _dev需求
      and "mypy==" in _dev需求 and "coverage==" in _dev需求
      and "pyinstaller==" in _dev需求,
      "开发依赖声明引用主依赖并锁定 pyflakes/mypy/coverage/pyinstaller")

_本地模块 = {名[:-3] for 名 in os.listdir(根目录) if 名.endswith(".py")}
_顶层第三方 = {}
缺声明模块 = []
for _文件 in sorted(_本地模块):
    _源 = _读(_文件 + ".py")
    try:
        _树 = ast.parse(_源)
    except SyntaxError as _e:
        缺声明模块.append((_文件, "语法错：%s" % _e))
        continue
    for _节点 in _树.body:
        if isinstance(_节点, ast.Import):
            _tops = [a.name.split(".")[0] for a in _节点.names]
        elif isinstance(_节点, ast.ImportFrom) and _节点.level == 0 and _节点.module:
            _tops = [_节点.module.split(".")[0]]
        else:
            continue
        for _顶 in _tops:
            if _顶 in _本地模块 or _顶 in sys.stdlib_module_names:
                continue
            _顶层第三方.setdefault(_顶, set()).add(_文件)
            if _顶 not in ("PySide6", "tkinter"):
                缺声明模块.append((_文件, _顶))
验.检(set(_顶层第三方) <= {"PySide6", "tkinter"},
      "生产代码顶层第三方依赖只有 PySide6 与标准库 tkinter（旧版）",
      repr(sorted(_顶层第三方)))
验.检(not 缺声明模块, "没有未治理的第三方顶层导入", repr(缺声明模块))

_纯模块 = ("语法扫描.py", "错误记录.py", "工坊运行.py", "工坊外部库.py",
          "大纲.py", "补全.py", "静态检查.py", "作用域.py",
          "异常边界.py", "工坊公共.py", "工坊关闭.py")
_拉Qt模块 = [名 for 名 in _纯模块 if _直接导入Qt(_读(名))]
验.检(not _拉Qt模块, "纯逻辑模块不导入 Qt，可被 --快 与 CLI 直接复用",
      repr(_拉Qt模块))
验.检(not _直接导入Qt(_读("设置窗口Qt.py").replace(
    "from 工坊Qt部件 import 带箭头下拉框", "")) or
      "from 核工坊Qt import" not in _读("设置窗口Qt.py"),
      "设置窗口不再反向依赖主窗模块 核工坊Qt")
验.检("import 工坊菜单" in _读("核工坊Qt.py")
      and "import 工坊外部库" in _读("核工坊Qt.py")
      and "import 工坊运行" in _读("核工坊Qt.py")
      and "import 错误记录" in _读("核工坊Qt.py"),
      "主窗组合的新模块（菜单/外部库/运行/错误记录）均已接入")
_工坊拆分模块 = ("核工坊Qt.py", "工坊公共.py", "工坊界面.py",
                 "工坊文档.py", "工坊运行控制.py", "工坊窗口.py", "工坊关闭.py")
_记错误数 = sum(_读(名).count("记错误(") for 名 in _工坊拆分模块)
验.检(_记错误数 >= 15 and "记错误 = 错误记录.记录" in _读("核工坊Qt.py"),
      "主窗及拆分助手宽泛异常出口已系统接入 错误记录",
      _记错误数)
_新模块 = ("语法扫描.py", "错误记录.py", "工坊运行.py", "工坊外部库.py",
          "工坊菜单.py", "编辑器高亮.py", "编辑器部件.py", "大纲视图.py",
          "工坊公共.py", "工坊界面.py", "工坊文档.py", "工坊运行控制.py",
          "工坊窗口.py", "工坊关闭.py", "异常边界.py",
          "编辑器补全.py", "编辑器折叠.py", "编辑器绘制.py", "编辑器编辑.py",
          "核词法.py", "核转译.py", "核绑定.py", "核运行.py")
验.检(all(名 in 文件清单.核心代码 for 名 in _新模块),
      "拆分出的新模块全部登记进核心代码清单",
      repr([名 for 名 in _新模块 if 名 not in 文件清单.核心代码]))
_架构 = _读("架构说明.md")
验.检(all(词 in _架构 for 词 in (
    "语法扫描.py", "错误记录.py", "工坊运行.py", "工坊外部库.py",
    "工坊菜单.py", "编辑器高亮.py", "编辑器部件.py", "大纲视图.py",
    "工坊关闭.py", "异常边界.py", "编辑器补全.py", "核词法.py",
    "核转译.py", "核绑定.py", "核运行.py", "质量门禁.py", "查覆盖率.py",
    "单源", "后台扫描", "错误记录", "关闭顺序")),
    "架构说明覆盖 0.6.2 拆分模块、关闭协调与质量门禁")

sys.exit(验.结束())