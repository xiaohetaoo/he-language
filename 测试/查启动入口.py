# -*- coding: utf-8 -*-
"""打包 Qt 入口 `_启动Qt.py` 的分支与自检报告回归（假窗口，不弹真实主窗）。"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

验 = 检查器("查启动入口")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


配置临时 = 临时目录(prefix="核启动入口_")
os.environ["核工坊_配置目录"] = 配置临时
import _启动Qt  # noqa: E402
import 核  # noqa: E402

try:
    print("== 一、_不覆盖的名字 ==")
    输出 = 临时目录(prefix="核启动入口输出_")
    try:
        首 = _启动Qt._不覆盖的名字(输出, "自检报告.json")
        检(os.path.basename(首) == "自检报告.json", "目录为空时用原名")
        for 名 in ("自检报告.json", "自检报告_2.json", "自检_深色.png"):
            with open(os.path.join(输出, 名), "w", encoding="utf-8") as f:
                f.write("x")
        with open(os.path.join(输出, "自检报告_2.json"), "w", encoding="utf-8") as f:
            f.write("x")
        二 = _启动Qt._不覆盖的名字(输出, "自检报告.json")
        检(os.path.basename(二) == "自检报告_3.json", "重名时顺延到下一个可用序号", 二)
        图 = _启动Qt._不覆盖的名字(输出, "自检_深色.png")
        检(os.path.basename(图) == "自检_深色_2.png", "带后缀的重名文件保留后缀", 图)
    finally:
        清理目录(输出)

    print("== 二、主() 三条启动分支 ==")
    原参数 = list(sys.argv)
    假包 = type(sys)("核工坊Qt")
    假包.启动 = lambda 参数: ("启动", tuple(参数))
    sys.modules["核工坊Qt"] = 假包
    try:
        sys.argv = ["_启动Qt.py", "a.xht"]
        检(_启动Qt.主() == ("启动", ("a.xht",)), "无特殊参数走 核工坊Qt.启动(参数)")

        原入口 = 核.主入口
        核.主入口 = lambda: ("内核", tuple(sys.argv))
        try:
            sys.argv = ["_启动Qt.py", "--内核", "程序.xht"]
            检(_启动Qt.主() == ("内核", ("核", "程序.xht")),
               "--内核 交给 核.主入口 并透传参数")
            检(sys.argv[0] == "核", "--内核 分支把 argv[0] 替换成 核")
        finally:
            核.主入口 = 原入口

        原自检 = _启动Qt._自检
        收到 = []
        _启动Qt._自检 = lambda 目录: 收到.append(目录) or 0
        try:
            sys.argv = ["_启动Qt.py", "--自检界面", "某目录"]
            检(_启动Qt.主() == 0 and 收到 == ["某目录"],
               "--自检界面 分支把输出目录交给 _自检")
        finally:
            _启动Qt._自检 = 原自检
    finally:
        sys.argv = 原参数

    print("== 三、_自检 生成报告并覆盖关键字段 ==")
    from PySide6.QtWidgets import QApplication  # noqa: E402
    import 主题  # noqa: E402

    应用 = QApplication.instance() or QApplication([])

    class 假度量:
        def __init__(self, 高):
            self._高 = 高

        def height(self):
            return self._高

    class 假块:
        def __init__(self, 号):
            self.号 = 号

        def isVisible(self):
            return self.号 != 1

    class 假文档:
        def findBlockByNumber(self, 号):
            return 假块(号)

    class 假编辑器:
        def __init__(self):
            self.行号 = type("假行号", (), {"fontMetrics": lambda s: 假度量(_自检窗.行高)})()
            self._文 = ""

        def fontMetrics(self):
            return 假度量(_自检窗.行高)

        def 置文本(self, 文):
            self._文 = 文

        def document(self):
            return 假文档()

        def 可折叠(self, 块):
            return True

        def 切换折叠(self, 块):
            pass

        def 全部展开(self):
            pass

    class 假按钮:
        def icon(self):
            return type("假图标", (), {"isNull": lambda s: False})()

    class 假标签项:
        def __init__(self):
            self.项目名 = type("假名", (), {"text": lambda s: "核工坊"})()

    class 假对照:
        def toPlainText(self):
            return "\n".join("行%d" % i for i in range(20))

    class 假抓图:
        def save(self, 路径):
            with open(路径, "wb") as f:
                f.write(b"png")
            return True

    class 假标签栏:
        def __init__(self):
            self.n = 1

        def count(self):
            return self.n

    class 假顶行:
        def __init__(self):
            self.项目名 = 假标签项().项目名

        def findChildren(self, *_):
            return []

    class 假竖条:
        def __init__(self):
            self.钮们 = {"运行": 假按钮(), "设置": 假按钮()}

    class 假自检窗:
        def __init__(self):
            self.行高 = 16
            self.字号 = 12
            self.主题 = 主题.主题集["深色"]
            self.顶行 = 假顶行()
            self.竖条 = 假竖条()
            self.标签栏 = 假标签栏()
            self.对照 = 假对照()
            self.当前 = 假编辑器()
            self.项目目录 = 根目录

        def show(self):
            pass

        def 设字号(self, 号):
            self.字号 = 号
            self.行高 = 12 if 号 <= 10 else 24

        def 打开说明文档(self):
            self.标签栏.n += 1

        def grab(self):
            return 假抓图()

    _自检窗 = 假自检窗()
    假包.主窗 = lambda: _自检窗
    报告目录 = 临时目录(prefix="核启动入口报告_")
    try:
        码 = _启动Qt._自检(报告目录)
        检(码 == 0, "_自检 返回 0")
        报告路径 = os.path.join(报告目录, "自检报告.json")
        检(os.path.isfile(报告路径), "自检报告已写出", 报告路径)
        import json
        with open(报告路径, encoding="utf-8") as f:
            报告 = json.load(f)
        检(报告.get("界面版本") == 核.版本, "报告含版本号", 报告.get("界面版本"))
        检(报告.get("字号真的生效") is True and 报告.get("行号跟随字号") is True,
           "字号与行号检查生效", 报告)
        检(报告.get("打开说明文档") is True, "说明文档打开检查生效", 报告)
        检(报告.get("折叠可用") is True and 报告.get("折叠真的生效") is True,
           "折叠检查生效", 报告)
        检(os.path.isfile(os.path.join(报告目录, "自检_Qt.png")), "截图已写出")
    finally:
        清理目录(报告目录)

    print("== 四、工坊公共.取静态检查 延迟加载 ==")
    import 工坊公共  # noqa: E402
    工坊公共._静态检查模块 = None
    模块 = 工坊公共.取静态检查()
    检(模块 is not None and hasattr(模块, "检查"), "取静态检查 返回静态检查模块")
    检(工坊公共.取静态检查() is 模块, "重复调用返回同一缓存")
finally:
    应用 = getattr(sys.modules.get("PySide6.QtWidgets"), "QApplication", None)
    if 应用 is not None and 应用.instance() is not None:
        应用.instance().quit()
    清理目录(配置临时)

raise SystemExit(验.结束())