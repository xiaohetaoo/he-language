# -*- coding: utf-8 -*-
"""125% / 150% 缩放下离屏几何检查（主窗、设置各页、环境自检窗口）。

Qt 的缩放比例在 QApplication 创建时固定，所以每个比例用子进程跑。
"""

import os
import subprocess
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
if 这里 not in sys.path:
    sys.path.insert(0, 这里)

from 测试工具 import 临时目录, 清理目录  # noqa: E402


def _子进程():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if 根目录 not in sys.path:
        sys.path.insert(0, 根目录)
    from PySide6.QtWidgets import QApplication

    import 核工坊Qt
    import 设置窗口Qt

    应用 = QApplication.instance() or QApplication(sys.argv)
    窗 = 核工坊Qt.主窗()
    窗.show()
    窗.resize(1100, 720)
    for _ in range(8):
        应用.processEvents()
    问题 = []
    if 窗.width() < 900 or 窗.height() < 600:
        问题.append("主窗实际尺寸过小：%dx%d" % (窗.width(), 窗.height()))
    for 名 in ("状态左", "状态右", "状态项目"):
        部 = getattr(窗, 名, None)
        if 部 is None or 部.width() <= 0 or 部.height() <= 0:
            问题.append("%s 没有可见宽高" % 名)
    if 窗.自检徽标.isVisible():
        问题.append("未启动自检时徽标不应显示")
    if 窗.minimumSizeHint().width() > 窗.width():
        问题.append("主窗最小宽度大于当前宽度：%d > %d"
                  % (窗.minimumSizeHint().width(), 窗.width()))

    设置 = 设置窗口Qt.设置对话框(窗)
    设置.show()
    应用.processEvents()
    if 设置.minimumSizeHint().width() > 设置.width():
        问题.append("设置窗口最小宽度溢出：%d > %d"
                  % (设置.minimumSizeHint().width(), 设置.width()))
    for 号 in range(len(设置.分类)):
        设置._切页(号)
        应用.processEvents()
        页 = 设置.栈.currentWidget()
        if 页.minimumSizeHint().width() > 设置.栈.width() + 1:
            问题.append("设置页 %s 宽度溢出：%d > %d"
                      % (设置.分类[号], 页.minimumSizeHint().width(), 设置.栈.width()))
    if not 设置.勾启动自检.isVisible():
        设置._切页(2)
        应用.processEvents()
    if not 设置.勾启动自检.isVisible():
        问题.append("运行页启动自检勾选框不可见")
    设置.关闭()

    窗.启动环境自检({"Qt版本": "6", "平台插件": "offscreen",
                   "字体可用": True, "项目目录": 根目录, "版本": "测试"})
    应用.processEvents()
    for _ in range(60):
        if not 窗._自检中:
            break
        应用.processEvents()
    窗.环境自检窗口()
    应用.processEvents()
    if 窗._环境自检窗 is None or not 窗._环境自检窗.isVisible():
        问题.append("环境自检窗口没有打开")
    elif 窗._环境自检窗.minimumSizeHint().width() > 窗._环境自检窗.width():
        问题.append("环境自检窗口最小宽度溢出")
    if 窗._环境自检窗 is not None:
        窗._环境自检窗.close()
    窗.close()
    应用.processEvents()
    for 项 in 问题:
        print("  × %s" % 项)
    if not 问题:
        print("  缩放 %s 通过" % os.environ.get("QT_SCALE_FACTOR", "1"))
    return 1 if 问题 else 0


def 主():
    if "--子进程" in sys.argv[1:]:
        return _子进程()
    失败 = []
    for 比例 in ("1.25", "1.5"):
        环境 = dict(os.environ)
        环境.update({
            "QT_QPA_PLATFORM": "offscreen",
            "QT_SCALE_FACTOR": 比例,
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "核工坊_配置目录": 临时目录(prefix="核高分屏_%s_" % 比例),
        })
        r = subprocess.run(
            [sys.executable, "-u", os.path.abspath(__file__), "--子进程"],
            env=环境, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=90,
        )
        print(r.stdout.strip())
        if r.returncode != 0:
            失败.append(比例)
            if r.stderr.strip():
                print(r.stderr.strip())
        清理目录(环境["核工坊_配置目录"])
    print("高分屏布局：%s" % ("全部通过" if not 失败 else "失败 %s" % 失败))
    return 1 if 失败 else 0


if __name__ == "__main__":
    sys.exit(主())