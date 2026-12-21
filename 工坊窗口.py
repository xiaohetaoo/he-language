# -*- coding: utf-8 -*-
"""工坊窗口外观与辅助操作助手：面板开关、设置、主题、字体、编辑动作、查找跳转、版本面板与拖放。"""

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLineEdit

import 主题
import 版本控制
from 工坊Qt部件 import 可打开后缀, 安装控件样式
from 编辑器 import 编辑器
import 核
import 错误记录
from 工坊公共 import 还活着 as _还活着
from 异常边界 import 可恢复异常

记错误 = 错误记录.记录
这里 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 这里)


class 窗口助手:
    """工坊窗口外观与辅助操作助手：面板开关、设置、主题、字体、编辑动作、查找跳转、版本面板与拖放。"""

    def 收起项目树(self):
        self.树.collapseAll()
        self.状态("已收起项目树")


    def 切换项目栏(self):
        self._项目可见 = not self._项目可见
        self.项目框.setVisible(self._项目可见)
        self._同步栏钮()
        self.状态("项目栏已%s" % ("显示" if self._项目可见 else "隐藏"))


    def 切换对照表(self):
        self._对照可见 = not self._对照可见
        self.对照框.setVisible(self._对照可见)
        self._同步栏钮()
        self.状态("语法对照表已%s" % ("显示" if self._对照可见 else "隐藏"))


    def 切换运行窗(self):
        self._运行可见 = not self._运行可见
        self.运行框.setVisible(self._运行可见)
        self._同步栏钮()
        self.状态("运行窗口已%s" % ("显示" if self._运行可见 else "隐藏"))


    def _露出运行窗(self):
        """要把结果写进控制台时，确保用户真能看见它。

        运行窗可以手动关掉。关掉之后按 F9，报错只进了隐藏的控制台，
        状态栏却说「详情见运行窗口」—— 用户找不到那个窗口；
        「在项目中查找」的命中列表同理，写完就没影了。
        """
        if not self._运行可见:
            self.切换运行窗()


    def _同步栏钮(self):
        """把三个开关按钮的按下态对齐真实的面板可见性。"""
        条 = getattr(self, "竖条", None)
        if 条 is None:
            return
        try:
            条.设栏开("项目", self._项目可见)
            条.设栏开("结构", self._对照可见)
            条.设栏开("运行", self._运行可见)
        except (AttributeError, RuntimeError):
            pass


    def 切换行号(self):
        self.设行号(not self.显示行号)


    def 设行号(self, 显示):
        """显示/隐藏行号栏。设置窗口的勾选框直接调它，立刻生效。"""
        self.显示行号 = bool(显示)
        for d in self.文档集:
            d.设行号(self.显示行号)
        self.状态("行号已%s" % ("显示" if self.显示行号 else "隐藏"))
        self.存配置()


    def 切换缩进线(self):
        self.设缩进线(not self.显示缩进线)


    def 设缩进线(self, 显示):
        self.显示缩进线 = bool(显示)
        for d in self.文档集:
            d.设缩进线(self.显示缩进线)
        self.状态("缩进参考线已%s" % ("显示" if self.显示缩进线 else "隐藏"))
        self.存配置()


    def 设制表宽(self, 宽):
        # 走和读配置同一套夹取：1–16、坏值回退 4。
        # 以前是 max(1, int(宽))：没有上限，配置文件/下拉框给个 200
        # 就能把缩进推到屏幕外；int("四") 还会直接抛 ValueError。
        self.制表宽 = self._安全制表宽(宽)
        for d in self.文档集:
            d.设制表宽(self.制表宽)
        self._刷新大纲()
        self.更新状态栏()
        self.存配置()


    def 设自动高亮(self, 开):
        self.自动高亮 = bool(开)
        for d in self.文档集:
            d.设自动高亮(self.自动高亮)
        self.存配置()


    def 设自动补全(self, 开):
        self.自动补全 = bool(开)
        for d in self.文档集:
            d.设自动补全(self.自动补全)
        self.存配置()


    def 设运行前清空(self, 开):
        self.运行前清空 = bool(开)
        self.存配置()


    def 设启动自检(self, 开):
        self.启动自检 = bool(开)
        self.存配置()


    def 设自动检查更新(self, 开):
        self.自动检查更新 = bool(开)
        self.存配置()
        if self.自动检查更新:
            self._启动更新轮询()
            self.检查更新(自动=True)
        else:
            self._停止更新轮询()


    def _启动更新轮询(self):
        """按需创建 6 小时轮询与启动后一次延迟检查；窗口销毁时由子对象自动回收。"""
        if getattr(self, "_更新轮询", None) is not None:
            return
        try:
            from PySide6.QtCore import QTimer
        except (ImportError, AttributeError):
            return
        定时 = QTimer(self)
        定时.setInterval(6 * 3600 * 1000)
        定时.timeout.connect(lambda: self.检查更新(自动=True))
        定时.start()
        self._更新轮询 = 定时
        首次 = QTimer(self)
        首次.setSingleShot(True)
        首次.setInterval(1500)
        首次.timeout.connect(lambda: self.检查更新(自动=True))
        首次.start()
        self._更新首次 = 首次


    def _停止更新轮询(self):
        for 属性 in ("_更新轮询", "_更新首次"):
            定时 = getattr(self, 属性, None)
            if 定时 is not None:
                try:
                    定时.stop()
                except RuntimeError:
                    pass
                setattr(self, 属性, None)


    def 手动检查更新(self):
        self.检查更新(自动=False)


    def 检查更新(self, 自动=False):
        """可选更新检查：默认手动；自动模式只在用户开启且满 6 小时后运行。"""
        try:
            import time
            import 更新检查
            from 后台任务 import 后台池
        except (ImportError, AttributeError) as e:
            记错误("更新检查初始化", e)
            return
        if getattr(self, "_更新中", False):
            if not 自动:
                self.状态("正在检查更新，请稍候…")
            return
        if 自动:
            上次 = self.配置.get("上次更新检查", 0)
            if not 更新检查.需要自动检查(
                    bool(getattr(self, "自动检查更新", False)), 上次, time.time()):
                return
        self._更新中 = True
        if not 自动:
            self.状态("正在检查更新…")
        池 = getattr(self, "_更新池", None)
        if 池 is None or not _还活着(池):
            池 = 后台池(self)
            self._更新池 = 池
        池.跑(
            lambda: (更新检查.获取发布JSON(), time.time()),
            lambda 结果: self._更新检查好了(结果, 自动),
            lambda 错误: self._更新检查失败了(错误, 自动),
        )


    def _更新检查好了(self, 结果对, 自动=False):
        if not _还活着(self):
            return
        self._更新中 = False
        try:
            import 更新检查
            发布, 时间 = 结果对
        except (ImportError, TypeError, ValueError):
            self._更新检查失败了("返回数据格式不对", 自动)
            return
        if not 发布:
            self._更新检查失败了("网络不可用或返回异常", 自动)
            return
        try:
            self.配置["上次更新检查"] = int(时间)
            if not getattr(self, "_设置预览中", False):
                self.存配置()
        except (TypeError, ValueError):
            pass
        跳过 = self.配置.get("跳过更新版本", "")
        try:
            结果 = 更新检查.整理更新信息(
                核.版本, 发布, 跳过版本=str(跳过 or ""))
        except (TypeError, ValueError) as e:
            self._更新检查失败了(e, 自动)
            return
        if 结果.get("状态") == "available":
            self._最新更新 = 结果
            self.状态("发现新版本 v%s（帮助 → 检查更新）" % 结果.get("版本", ""))
            if not 自动:
                self._显示更新提示(结果)
            return
        if not 自动:
            if 结果.get("状态") == "failed":
                原因 = 结果.get("原因") or "未知原因"
                self.状态("检查更新失败：%s" % 原因)
                记错误("检查更新", None, 说明=原因, 错误码="HL-UPD-001")
            else:
                self.状态(结果.get("原因") or "已是最新版本")


    def _显示更新提示(self, 结果):
        try:
            from PySide6.QtWidgets import QMessageBox
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
        except (ImportError, AttributeError):
            return
        框 = QMessageBox(self)
        框.setWindowTitle("检查更新")
        框.setIcon(QMessageBox.Information)
        框.setText("发现新版本 v%s" % 结果.get("版本", ""))
        摘要 = str(结果.get("说明", "") or "").strip().splitlines()
        提示 = "当前版本 v%s。\n\n%s" % (
            结果.get("当前版本", ""), "\n".join(摘要[:8]) if 摘要 else "详见发布页。")
        框.setInformativeText(提示)
        打开 = 框.addButton("打开下载页", QMessageBox.AcceptRole)
        跳过 = 框.addButton("跳过此版本", QMessageBox.DestructiveRole)
        框.addButton("稍后", QMessageBox.RejectRole)
        框.exec()
        if 框.clickedButton() is 打开:
            页面 = str(结果.get("页面", "") or "")
            if 页面:
                QDesktopServices.openUrl(QUrl(页面))
            else:
                self.状态("发布页地址为空")
        elif 框.clickedButton() is 跳过:
            self.配置["跳过更新版本"] = str(结果.get("版本", ""))
            self.存配置()
            self.状态("已跳过版本 v%s" % 结果.get("版本", ""))


    def _更新检查失败了(self, 说明, 自动=False):
        if not _还活着(self):
            return
        self._更新中 = False
        if not 自动:
            self.状态("检查更新失败：%s" % 说明)
        记错误("检查更新", None, 说明=str(说明), 错误码="HL-UPD-001")


    def 环境自检窗口(self):
        """打开环境自检结果窗口（双击状态栏徽标 / 帮助菜单入口）。"""
        try:
            import 环境自检
            import 环境自检窗口

            旧 = getattr(self, "_环境自检窗", None)
            if 旧 is not None and _还活着(旧) and 旧.isVisible():
                旧.raise_()
                旧.activateWindow()
                return
            结果们 = getattr(self, "_自检结果", None)
            上下文 = getattr(self, "_自检上下文", None)
            if not 结果们:
                上下文 = self._取自检上下文()
                self._自检上下文 = 上下文
                结果们 = 环境自检.运行自检(上下文)
                self._自检结果 = 结果们
                self._更新自检徽标(结果们)
            self._环境自检窗 = 环境自检窗口.显示(self, 结果们, 上下文)
            self._环境自检窗.setAttribute(Qt.WA_DeleteOnClose, True)
            self._环境自检窗.show()
            self._环境自检窗.raise_()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开环境自检窗口", e)
            self.状态("打不开环境自检窗口：%s" % e)


    def _取自检上下文(self):
        """采集只能在 GUI 线程拿到的信息，交给纯逻辑自检。"""
        try:
            from PySide6.QtGui import QFontDatabase
            from PySide6.QtCore import qVersion

            字体可用 = bool(QFontDatabase.families())
            qt版本 = qVersion()
        except (AttributeError, RuntimeError, ImportError):
            字体可用 = False
            qt版本 = ""
        try:
            from PySide6.QtWidgets import QApplication
            应用 = QApplication.instance()
            平台插件 = 应用.platformName() if 应用 is not None else ""
        except (AttributeError, RuntimeError, ImportError):
            平台插件 = ""
        return {
            "Qt版本": qt版本,
            "平台插件": 平台插件,
            "字体可用": 字体可用,
            "项目目录": getattr(self, "项目目录", ""),
            "版本": 核.版本,
        }


    def _更新自检徽标(self, 结果们):
        徽标 = getattr(self, "自检徽标", None)
        if 徽标 is None:
            return
        try:
            import 环境自检
            总 = 环境自检.汇总(结果们)
            徽标.setText(环境自检.徽标文本(结果们))
            徽标.setToolTip(环境自检.徽标提示(结果们))
            徽标.setAccessibleDescription(环境自检.格式化结果(结果们))
            级别 = str(总.get("级别", "ok"))
            徽标.setProperty("级别", 级别)
            徽标.setVisible(True)
            style = 徽标.style()
            if style is not None:
                style.unpolish(徽标)
                style.polish(徽标)
        except (AttributeError, RuntimeError):
            pass


    def 启动环境自检(self, 上下文=None):
        """启动后在后台跑一次环境自检；不阻塞首屏、不弹模态框。"""
        if getattr(self, "_自检中", False):
            return
        if not getattr(self, "启动自检", True):
            徽标 = getattr(self, "自检徽标", None)
            if 徽标 is not None:
                徽标.setVisible(False)
            return
        try:
            import 环境自检
            from 后台任务 import 后台池
        except (ImportError, AttributeError) as e:
            记错误("环境自检初始化", e)
            return
        上 = self._取自检上下文() if 上下文 is None else dict(上下文)
        self._自检上下文 = 上
        self._自检中 = True
        池 = getattr(self, "_自检池", None)
        if 池 is None or not _还活着(池):
            池 = 后台池(self)
            self._自检池 = 池
        self._自检池.跑(
            lambda: 环境自检.运行自检(上),
            self._环境自检好了,
            self._环境自检失败,
        )

    def _环境自检好了(self, 结果们):
        self._自检中 = False
        if not _还活着(self):
            return
        self._自检结果 = 结果们
        self._更新自检徽标(结果们)
        总 = None
        try:
            import 环境自检
            总 = 环境自检.汇总(结果们)
        except (ImportError, AttributeError):
            pass
        if 总 and (总.get("失败") or 总.get("警告")):
            记错误("环境自检", None,
                  说明="通过 %d，警告 %d，失败 %d" % (
                      总["通过"], 总["警告"], 总["失败"]),
                  详情={"结果": 结果们})
            self.状态("环境自检：%d 项警告，%d 项失败（双击状态栏查看）"
                   % (总["警告"], 总["失败"]))

    def _环境自检失败(self, 说明):
        self._自检中 = False
        if not _还活着(self):
            return
        记错误("环境自检", None, 说明=str(说明))
        self.状态("环境自检没有跑完：%s（双击状态栏重试）" % 说明)
        徽标 = getattr(self, "自检徽标", None)
        if 徽标 is not None:
            徽标.setText("环境自检：未完成")
            徽标.setToolTip("环境自检失败，双击重试")
            徽标.setVisible(True)


    def 应用设置(self, 保存=True):
        """把当前属性一次性推给所有已打开文档 + 立即重绘 + 写盘。

        设置窗口里每改一项都会调这里（保存=False 时不写盘，等按「应用」
        或「确定」再落盘）。这样所有开关都是**当场生效**，
        不需要关掉软件重开 —— 这正是用户报的「设置应用不能马上生效」。
        """
        for d in self.文档集:
            d.应用设置()
        self._刷新大纲()
        self.更新状态栏()
        if 保存:
            self.存配置()


    def 打开未定义清单(self):
        # 清单写在**运行的文件所在目录**（见 核.默认报告路径）。
        # 当前文档在别的目录时，先看那个目录 —— 否则用户明明在
        # 别的项目里跑过程序，这里却只显示项目目录下的那份。
        候选 = []
        if self.当前 and self.当前.文件路径:
            候选.append(
                os.path.join(
                    os.path.dirname(os.path.abspath(self.当前.文件路径)),
                    self.内核.未定义文件名,
                )
            )
        候选.append(os.path.join(self.项目目录, self.内核.未定义文件名))
        for 路径 in 候选:
            if os.path.isfile(路径):
                self.打开(路径)
                return
        self.状态("还没有未定义记录")


    def 打开说明文档(self):
        """打开项目自带的 说明.md。

        tkinter 版一直有「帮助 → 打开说明文档」，迁到 Qt 时漏了 ——
        用户手边明明有说明书，界面上却打不开。

        在**内置标签页**里打开，而不是丢给系统默认程序：
          · 不依赖 .md 的文件关联（没装 Markdown 程序的机器上会失败）；
          · 不会突然弹出记事本盖住界面；
          · 和「打开版本记录」行为一致。
        """
        路径 = self._找文档("说明.md")
        if 路径:
            self.打开(路径)
        else:
            self.状态("找不到 说明.md")


    def _找文档(self, 名):
        """在程序目录、打包临时目录、当前项目目录里找一份文档，找不到返回 None。

        打包成单文件 exe 后 `这里` 是 _MEIPASS（解包临时目录），
        `版本记录.md` / `说明.md` 未必被打进去；而用户的 exe 往往就放在
        项目根、文档在旁边。以前只看 这里/_MEIPASS，帮助菜单里
        明明项目树能看到 说明.md，点「打开说明文档」却说找不到。
        """
        for 基 in (这里, getattr(sys, "_MEIPASS", 这里), getattr(self, "项目目录", None)):
            if not 基:
                continue
            候选 = os.path.join(基, 名)
            if os.path.isfile(候选):
                return 候选
        return None


    def 打开版本记录(self):
        路径 = self._找文档("版本记录.md")
        if 路径:
            self.打开(路径)
        else:
            self.状态("找不到 版本记录.md")


    def 版本历史(self):
        try:
            import 帮助窗口

            旧 = getattr(self, "_版本历史", None)
            if 旧 is not None and _还活着(旧) and 旧.isVisible():
                # 已经开着就提到前面（同 查找 / 版本控制面板）：
                # 每点一次都新建一个的话，屏幕上会叠出好几个同样的窗口。
                旧.raise_()
                旧.activateWindow()
                return
            # 传项目目录：打包版的 版本/ 不在 exe 里，得去项目目录找
            self._版本历史 = 帮助窗口.版本历史对话框(
                self, 核.版本, self.项目目录
            )
            # 同上：非模态窗口必须自回收，否则版本历史每开一次漏一个。
            self._版本历史.setAttribute(Qt.WA_DeleteOnClose, True)
            self._版本历史.show()
            self._版本历史.raise_()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开版本历史", e)
            self.状态("打不开版本历史：%s" % e)


    def 关于(self):
        try:
            import 帮助窗口

            旧 = getattr(self, "_关于", None)
            if 旧 is not None and _还活着(旧) and 旧.isVisible():
                旧.raise_()
                旧.activateWindow()
                return
            self._关于 = 帮助窗口.关于对话框(self, 核.版本)
            # 同上：非模态窗口必须自回收，否则「关于」每开一次漏一个。
            self._关于.setAttribute(Qt.WA_DeleteOnClose, True)
            self._关于.show()
            self._关于.raise_()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开关于", e)
            self.状态("打不开关于：%s" % e)


    def 语法速查(self):
        """帮助菜单里的「语法速查」就是右侧的对照表面板 —— 不另造一份。

        原来是独立弹窗，但 Qt 版已经有常驻的对照表面板，
        再做一个只显示同样内容的窗口就是重复功能。
        """
        if not self._对照可见:
            self.切换对照表()
        else:
            self.状态("语法对照表已在右侧（Ctrl+2 可开关）")


    def _焦点文本控件(self):
        """当前焦点所在的文本控件（**不是**代码区时才有意义）。

        菜单里的撤销/复制/粘贴挂的是 WindowShortcut：焦点在控制台、
        搜索框、对话框中时，它们也会先于控件自身接住 Ctrl+C/Ctrl+V。
        以前这些动作一律对 当前 编辑器动手 —— 在控制台里按 Ctrl+C
        复制走的是源码里选中的那段。所以统一先问「焦点在谁身上」。
        """
        焦点 = QApplication.focusWidget()
        代码区 = getattr(self.当前, "文本", None)
        if 焦点 is None or 焦点 is 代码区:
            return None
        from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

        if isinstance(焦点, (QLineEdit, QPlainTextEdit, QTextEdit)):
            return 焦点
        return None


    def _操作目标(self):
        """撤销/复制/粘贴… 该作用在谁身上：焦点控件优先，否则当前编辑器的文本区。"""
        return self._焦点文本控件() or getattr(self.当前, "文本", None)


    def 撤销(self):
        目 = self._操作目标()
        if 目 is not None:
            目.undo()


    def 重做(self):
        目 = self._操作目标()
        if 目 is not None:
            目.redo()


    def 剪切(self):
        目 = self._操作目标()
        if 目 is not None:
            目.cut()


    def 复制(self):
        目 = self._操作目标()
        if 目 is not None:
            目.copy()


    def 粘贴(self):
        目 = self._操作目标()
        if 目 is not None:
            目.paste()


    def 全选(self):
        """Ctrl+A 的目标跟随焦点，而不是永远选代码区。

        QAction 的 WindowShortcut 会在 QLineEdit 的按键之前命中，控制台
        输入框/项目搜索框里按 Ctrl+A，选中的却是编辑器整篇代码。焦点在
        单行输入框时先全选它，其余情况才落到当前文档。
        """
        焦点 = self._焦点文本控件()
        if 焦点 is not None:
            焦点.selectAll()
            return
        if self.当前:
            self.当前.selectAll()


    def 切换注释(self):
        if self.当前:
            self.当前.切换注释()


    def 折叠当前(self):
        """折叠光标所在的块。"""
        编 = self.当前
        if 编 is None:
            return
        块 = 编.textCursor().block()
        if not 编.可折叠(块):
            self.状态("这一行不是块的开头（块以冒号结尾）")
            return
        if not 编.已折叠(块):
            编.切换折叠(块)
        self.状态("已折叠")


    def 展开当前(self):
        """展开光标所在的块；光标在块内部时展开覆盖它的那一块。"""
        编 = self.当前
        if 编 is None:
            return
        块 = 编.textCursor().block()
        if 编.已折叠(块):
            编.切换折叠(块)
            self.状态("已展开")
            return
        # 光标在块内部：找把它盖住的那个折叠
        行 = 块.blockNumber()
        上 = 编.document().firstBlock()
        while 上.isValid():
            if 编.已折叠(上):
                止 = 编.折叠区(上)
                if 止 is not None and 上.blockNumber() < 行 <= 止:
                    编.切换折叠(上)
                    self.状态("已展开")
                    return
            上 = 上.next()
        self.状态("这一行没有被折叠")


    def 全部折叠(self):
        if self.当前:
            self.当前.全部折叠()
            self.状态("已全部折叠")


    def 全部展开(self):
        if self.当前:
            self.当前.全部展开()
            self.状态("已全部展开")


    def 刷新版本状态(self):
        """请求读一次 git 状态并更新顶行按钮文字。

        只读 —— 不提交、不暂存、不推送。详见 版本控制.py 的模块说明。
        查询在后台线程跑（见 版本查询器）；git 不存在或不是仓库时
        降级成「未启用」，不报错，也不卡界面。
        """
        按钮 = getattr(self.顶行, "版本钮", None)
        查询器 = getattr(self, "_版本查询", None)
        if 按钮 is None or 查询器 is None:
            return
        按钮.setToolTip("正在读取版本控制状态…")
        查询器.查(self.项目目录)


    def _版本状态好了(self, 状态, 目录):
        """后台查询回来了（在主线程里执行）。"""
        if 目录 != self.项目目录:
            return  # 项目已经切走，这次结果过期了
        按钮 = getattr(self.顶行, "版本钮", None)
        if 按钮 is None:
            return
        self._版本状态 = 状态
        按钮.setText(版本控制.摘要(状态))
        原因 = 状态.get("原因") or ""
        提示 = "版本控制"
        if 状态.get("可用"):
            if 状态.get("改动读失败"):
                # 摘要已经带 ⚠，提示里也要说清楚，不能还写「0 个改动」。
                提示 = "分支 %s　·　改动列表读取失败：%s（点击查看）" % (
                    状态.get("分支") or "?", 原因 or "未知原因"
                )
            else:
                提示 = "分支 %s　·　%d 个文件有改动（点击查看）" % (
                    状态.get("分支") or "?", len(状态.get("改动") or [])
                )
        elif 原因:
            提示 = "版本控制未启用：%s" % 原因
        按钮.setToolTip(提示)


    def 版本控制面板(self):
        try:
            import 版本控制窗口

            旧 = getattr(self, "_版本窗", None)
            if 旧 is not None and _还活着(旧) and 旧.isVisible():
                # 已经开着一个就把它提到前面，别再叠一个新的（P2-2）。
                # 以前每点一次「版本控制」都 new 一个窗口，旧的还开着，
                # 屏幕上堆出好几个一模一样的面板，_版本窗 只记得最后一个，
                # 换主题/刷新也只作用于最后那个。
                if getattr(旧, "目录", None) == self.项目目录:
                    旧.刷新()
                    旧.raise_()
                    旧.activateWindow()
                    return
                旧.close()
            self._版本窗 = 版本控制窗口.版本控制窗口(self, self.项目目录)
            # 同上：版本控制面板每开一次也漏一个隐藏 QDialog。
            self._版本窗.setAttribute(Qt.WA_DeleteOnClose, True)
            self._版本窗.show()
            self._版本窗.raise_()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开版本控制面板", e)
            self.状态("打不开版本控制面板：%s" % e)


    def 快速打开(self):
        try:
            import 快速打开

            self._快速 = 快速打开.快速打开(self)
            # exec() 是模态的，返回后这个对象就该被回收。
            # 以前只 exec 不 deleteLater，每按一次 Ctrl+P 就漏一个 QDialog。
            框 = self._快速
            try:
                框.exec()
            finally:
                if _还活着(框):
                    框.deleteLater()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("快速打开", e)
            self.状态("快速打开失败：%s" % e)


    def 搜索回车(self):
        """顶行搜索框回车：在**当前文档**里找下一处。

        以前这个信号直接连的是 查找()（开面板），而 查找() 的注释却写着
        「想快速定位下一处，继续用搜索框回车（它自己连的是 查找下一个）」——
        说的和做的不是一回事：在搜索框里敲个词按回车，弹出来的是替换面板，
        想连着按回车跳下一处根本做不到。
        现在按注释里说的做：有词有文档就跳下一处，找不到给一句状态；
        词是空的（或没有打开的文档）才开面板，让用户有个输入的地方。
        """
        词 = ""
        try:
            词 = self.顶行.搜索.text().strip()
        except (AttributeError, RuntimeError):
            词 = ""
        if not 词 or self.当前 is None:
            self.查找()
            return
        if self.当前.查找下一个(词):
            self.状态("找到：%s" % 词)
        else:
            self.状态("找不到「%s」" % 词)


    def 查找(self):
        """Ctrl+F：打开查找/替换框；顶行搜索框有内容时直接沿用那个词。

        以前的行为是「搜索框有内容 → 只做一次 查找下一个 然后 return」，
        于是只要搜索框里还留着上次的词，Ctrl+F 就永远打不开替换面板 ——
        用户必须先手动清空搜索框，而这个前提没人知道。
        现在的取舍：**打开面板**，并把搜索框的词预填进「查找」栏；
        想快速定位下一处，继续用搜索框回车（它自己连的是 查找下一个）。
        """
        词 = ""
        try:
            词 = self.顶行.搜索.text().strip()
        except (AttributeError, RuntimeError):
            词 = ""
        try:
            import 查找对话框

            旧 = getattr(self, "_查找窗", None)
            if 旧 is not None and _还活着(旧) and 旧.isVisible():
                # 复用已经开着的查找框（P2-2）：Ctrl+F 连按三次以前会
                # 叠出三个查找框，每个都盯着同一个编辑器，用户不知道该用哪个。
                # 它内部本来就按 主窗.当前 取编辑器，切标签后照样正确。
                if 词 and hasattr(旧, "查找框"):
                    旧.查找框.setText(词)
                    旧.查找框.selectAll()
                旧.raise_()
                旧.activateWindow()
                if hasattr(旧, "查找框"):
                    旧.查找框.setFocus()
                return
            窗 = 查找对话框.查找对话框(self, self.当前)
            # 非模态窗口：关掉要能自己回收，否则每按一次 Ctrl+F
            # 就常驻一个隐藏 QDialog（实测 5 开 5 残留）。
            窗.setAttribute(Qt.WA_DeleteOnClose, True)
            if 词 and hasattr(窗, "查找框"):
                窗.查找框.setText(词)
                窗.查找框.selectAll()
            self._查找窗 = 窗
            窗.show()
            窗.raise_()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开查找框", e)
            self.状态("打不开查找框：%s" % e)


    def 跳到行(self):
        try:
            import 查找对话框

            # exec() 之后必须回收（P2-26）。`X().exec()` 这种一行写法
            # 拿不到对象，按 Esc 关掉、或者点「取消」之后，
            # 这个 QDialog 只是隐藏并留在主窗的 children 里 ——
            # 每按一次 Ctrl+G 漏一个，长会话里越积越多。
            框 = 查找对话框.跳转对话框(self, self.当前)
            # **不要**再设 WA_DeleteOnClose：它和下面这句 deleteLater 是
            # 两套回收，撞在一起会二次删除。实测按 Esc 或点窗口右上角 ×
            # 关掉之后，C++ 对象已经被 WA_DeleteOnClose 删了，
            # 再 deleteLater 抛 RuntimeError，被外层 except 抓住，
            # 状态栏就冒出一句英文「打不开跳转框：Internal C++ object
            # (跳转对话框) already deleted」—— 明明关得好好的。
            # 模态框只需要 exec 之后这一句 deleteLater。
            try:
                框.exec()
            finally:
                if _还活着(框):
                    框.deleteLater()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开跳转框", e)
            self.状态("打不开跳转框：%s" % e)


    def 改字号(self, 差):
        """按增量调字号（Ctrl+滚轮、Ctrl+=/+ 与菜单用）。"""
        self.设字号(self.字号 + 差)


    def 设字号(self, 字号):
        """直接设定字号，夹到主题.字号最小~最大之间。

        范围统一从 主题 读，别再写死 min(9)/min(22) —— 用户反馈
        「可改字号范围太小」，而且三处各写一份早晚不一致。
        """
        self.字号 = 主题.夹字号(字号)
        self._应用字号()


    def _应用字号(self):
        """把字号真正应用到界面上。

        QSS 的 `font-size` **优先级高于 setFont()**：QSS 里给
        QPlainTextEdit 写死了 13px 时，编辑器里设的 QFont 点数会被完全
        覆盖 —— 实测 QFont.pointSize() 恒为 -1、fontMetrics 高度恒为 16，
        用户调字号看不出任何变化。
        所以字号必须重生成整份样式表（生成样式里用 __字号__ 占位符），
        再让编辑器同步自己的字体对象（行号栏、制表宽度都依赖它）。
        """
        self._套样式()
        for d in self.文档集:
            d.设置字体(self.字号)
        self.状态("字号 %d" % self.字号)
        self.存配置()


    def 等宽字体名(self):
        """编辑器实际会用的等宽字体（要写进 QSS，见 _应用字号 的说明）。"""
        try:
            from 编辑器 import 挑等宽字体

            return 挑等宽字体()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("挑选等宽字体", e)
            return 主题.等宽候选[-1]


    def _套样式(self):
        """按当前主题/字号重生成整份样式表。"""
        主题.换主题(self, self.主题, self.字号, self.等宽字体名())
        self._同步对话框样式()


    def _同步对话框样式(self):
        """把新样式表推给已经打开的对话框。

        查找 / 版本控制 / 帮助 / 快速打开 都是建的时候
        setStyleSheet(主窗.styleSheet()) 复制一份**快照** —— 独立窗口
        不会自动继承父窗口样式，但也因此不会跟着变。结果是：深色主题下
        开着查找框，切到浅色，查找框还是深色。
        这里遍历顶层窗口，凡是标了 跟主题 的就重设一遍；本窗口自己由
        主题.换主题 负责，跳过。
        """
        表 = self.styleSheet()
        应用 = QApplication.instance()
        if 应用 is None:
            return
        for 部 in 应用.topLevelWidgets():
            if 部 is self or not getattr(部, "跟主题", False):
                continue
            try:
                # 有 重套样式 的（版本控制面板：它还要按新色表重染 diff
                # 的字符格式，光换样式表不够）优先走它，其余只换样式表。
                重套 = getattr(部, "重套样式", None)
                if callable(重套):
                    重套()
                else:
                    部.setStyleSheet(表)
            except RuntimeError:
                continue  # 底层对象已经销毁


    def 换主题(self, 名):
        self.主题 = 主题.取主题(名, self.主题)
        self.主题名 = self.主题["名"]
        # 自绘复选框要用当前配色，换主题后必须同步（P2-24）
        样式 = 安装控件样式()
        if 样式 is not None:
            样式.配色 = self.主题
        self._套样式()
        self._应用窗口外观()
        self._刷新图标()
        self._刷新面板图标()
        # 项目树的文件夹/文件图标都是按上一套主题色画的位图，必须重建并
        # 回填已建项，否则切到浅色后浅灰图标留在白底上，等于消失。
        self._文件图标缓存 = None
        self._文件夹图标缓存 = None
        self._刷新项目树图标()
        for d in self.文档集:
            d.换主题()
        self._填对照表()
        # 「运行中…」是行内样式写的旧主题强调色，换主题时若程序还在跑，
        # 它不会自动跟着 QSS 变，得按新主题重刷一次。
        if getattr(self, "运行状态", None) is not None:
            self._刷新运行状态样式(
                "运行" if getattr(self, "进程", None) is not None else "就绪")
        self.状态("已切换到%s主题" % self.主题["名"])
        self.存配置()


    def _刷新图标(self):
        """主题变了以后，把自绘图标按新配色重画一遍。"""
        for 部件, 名 in ((getattr(self, "顶行", None), "顶行"), (getattr(self, "竖条", None), "竖条")):
            if 部件 is None:
                continue
            try:
                部件.刷新图标(self.主题)
            except (AttributeError, RuntimeError):
                pass


    def 打开设置(self):
        try:
            import 设置窗口Qt

            # 同 跳到行：exec() 完要把对话框收掉（P2-26）。
            # 设置对话框尤其要收 —— 它带着预览状态（_设置预览中），
            # 残留对象越多，越容易在退出时互相干扰。
            框 = 设置窗口Qt.设置对话框(self)
            # 同 跳到行：只留 exec 之后这一句回收，别再叠 WA_DeleteOnClose，
            # 否则关掉设置框时状态栏会冒一句英文的「already deleted」。
            try:
                框.exec()
            finally:
                if _还活着(框):
                    框.deleteLater()
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开设置窗口", e)
            self.状态("设置窗口打不开：%s" % e)
        finally:
            # 构造函数/exec 中途抛异常时，设置对话框可能来不及走 关闭()，
            # _设置预览中 会留在 True —— 之后主窗所有 存配置 都被静默跳过，
            # 用户改的设置全不落盘。这里是最后一道兜底。
            self._设置预览中 = False


    def 状态(self, 文本):
        # 走 设全文：长文本由 省略标签 按可用宽度省略，全文进 tooltip。
        设 = getattr(self.状态左, "设全文", None)
        if 设 is not None:
            # 内容没变就不重排；否则每次保存/查找都白做一次省略计算。
            if self.状态左.全文() != 文本:
                设(文本)
        else:
            self.状态左.setText(文本)


    def 更新状态栏(self):
        编 = self.当前
        if 编 is None:
            self.状态右.setText("核语言   空格 %d   UTF-8" % self.制表宽)
            return
        游 = 编.textCursor()
        行 = 游.blockNumber() + 1
        列 = 编辑器._码点列(游.block().text(), 游.positionInBlock()) + 1
        尾 = ""
        if 游.hasSelection():
            # 用位置相减，不要 len(selectedText())：
            # selectedText() 会把整段选中内容**复制成字符串**再求长度。
            # 全选一篇几万行的文件之后，每次光标移动（甚至只是方向键）
            # 都要复制一遍全文，界面会有明显卡顿。
            尾 = "   （已选 %d 字符）" % (游.selectionEnd() - 游.selectionStart())
        # 编码显示真实值：以前固定写 "UTF-8"，打开一个 GBK 文件时
        # 状态栏在说谎。现在取编辑器记下的原编码。
        # gb18030 是 GBK 的超集（0.2.9 起读源码也认它）：不单独映射的话，
        # 状态栏会显示小写的 "gb18030"，和旁边的 UTF-8/GBK 大小写不一致。
        编码 = (
            (getattr(编, "编码", "utf-8") or "utf-8")
            .replace("utf-8-sig", "UTF-8 BOM")
            .replace("utf-8", "UTF-8")
            .replace("gb18030", "GB18030")
            .replace("gbk", "GBK")
            # 记事本存成「Unicode」/「Unicode big endian」的文件现在能正常
            # 读了，状态栏要把真实编码（含字节序）显示出来，别一律写 UTF-8。
            # 字节序要排在裸名前面替换，否则 "utf-16-le" 会被先换成
            # "UTF-16" 再留下一个 "-le" 尾巴。
            .replace("utf-16-le", "UTF-16 LE")
            .replace("utf-16-be", "UTF-16 BE")
            .replace("utf-32-le", "UTF-32 LE")
            .replace("utf-32-be", "UTF-32 BE")
            .replace("utf-16", "UTF-16")
            .replace("utf-32", "UTF-32")
        )
        self.状态右.setText(
            "核语言   空格 %d   %s   %s   行 %d, 列 %d%s"
            % (self.制表宽, 编码,
               "CRLF" if getattr(编, "行尾", "\n") == "\r\n" else "LF",
               行, 列, 尾)
        )


    def _更新状态路径可见性(self):
        """窄窗口隐藏状态栏路径，把宽度让给「提示」。

        以前这段判断误写在 `省略标签.resizeEvent` 里，而 `省略标签` 自己
        并没有 `状态路径` 属性 —— 窗口缩放时这段永远不执行，路径一直占着
        240px，760 宽时「已保存」这类提示被挤成 0 宽。
        """
        路径控件 = getattr(self, "状态路径", None)
        if 路径控件 is not None:
            路径控件.setVisible(self.width() >= 1100)


    def _刷新标题(self):
        名 = self._文件名(self.当前) if self.当前 else ""
        点 = " ●" if (self.当前 and self.当前.已改) else ""
        完整 = "核工坊 v%s — %s%s" % (核.版本, 名 or "未打开文件", 点)
        # 标题没变就别碰 setWindowTitle：Windows 上这会把 IME 正在组字的
        # 拼音取消掉，飞快打字时会丢字（用户报的「每行吞字」）。
        改标题 = getattr(self, "_标题缓存", None) != 完整
        if 改标题:
            self._标题缓存 = 完整
            self.setWindowTitle(完整)
        self.顶行.设项目名(os.path.basename(self.项目目录) or "核语言")
        if self.当前 and self.当前.文件路径:
            父 = os.path.basename(os.path.dirname(self.当前.文件路径))
            屑文 = "  %s › %s" % (父, 名)
            # 状态栏的路径给**相对项目的完整路径**（信息比顶部的面包屑多）：
            # 顶部那行只留「父目录 › 文件名」省空间，
            # 状态栏空间大，写完整的 `例子 › 03_容器与函数.xht`。
            try:
                相对 = os.path.relpath(self.当前.文件路径, self.项目目录)
            except ValueError:      # 跨盘符时 relpath 会抛
                相对 = self.当前.文件路径
            路径文 = 相对.replace(os.sep, " › ")
        else:
            屑文 = "  "
            路径文 = ""
        # 同上：每次按键都会进来，内容没变就别碰标签，省一次重排。
        # 必须比较完整文本：省略后的 text() 含「…」，长路径每次都不等于
        # 原文，会误判成变化，导致每敲一个字都重新布局一遍。
        if self.屑.全文() != 屑文:
            self.屑.setText(屑文)
        路径控件 = getattr(self, "状态路径", None)
        if 路径控件 is not None:
            # **窄窗口下让路给「提示」**（实测踩到的）：
            # 状态栏四块（项目名 140 + 提示 + 路径 240 + 右侧 260）在 760 宽的
            # 窗口里放不下，提示那块会分到 0 宽 —— 用户刚做的动作反馈
            # （「已保存」「找到 3 处」）直接看不见。
            # 路径是锦上添花（顶部面包屑已经有父目录 › 文件名），让路。
            # 阈值 1100：低于它就隐藏。760 是已知会挤爆的宽度，
            # 1500（默认）要留出余量给「已选 N 字符」那种变长的右侧信息。
            self._更新状态路径可见性()
            # 隐藏时也要更新文字：再次拉宽时不能显示上一次的旧路径。
            if 路径控件.全文() != 路径文:
                路径控件.设全文(路径文)


    def _看起来最大化(self):
        """是否处于最大化/全屏。

        用 isMaximized() 而不是比对几何：无边框窗口在 Windows 上
        geometry() 往往比 availableGeometry() 少一圈（DWM 边框被裁掉），
        两者永远不相等，导致状态永远判成「未最大化」（实测圆角偏好
        被写反：最大化时写成 DO NOT ROUND 的反面）。
        """
        return bool(self.isMaximized() or self.isFullScreen())


    def _应用窗口外观(self):
        """深色标题栏 + 圆角。最大化时要反向操作，否则屏幕四角露桌面。

        现象：用户报「全屏没占满」。实测窗口矩形已经精确等于屏幕可用区
        （误差 0 像素），缺的就是四个角 —— #rootFrame 的 border-radius 12px
        在最大化时仍然生效，加上 DWM 的圆角偏好，四角被切掉，
        露出后面的桌面/阴影，看起来就像窗口小了一圈。

        注意：changeEvent(WindowStateChange) 触发时 Qt 内部的窗口状态
        可能还没完全切换，直接读 isMaximized() 会拿到旧值
        （实测在最大化事件里读到 True，属性却仍被写成 false）。
        所以 changeEvent 里会立即调一次、再用 singleShot(0) 补调一次；
        本函数本身只按「这一刻」的真实窗态办事，不缓存上一次结果。
        """
        最大化 = self._看起来最大化()
        if getattr(self, "外框", None) is not None:
            # 最大化：圆角归零；还原：恢复 12px。交给 QSS 属性选择器，
            # 不用手写 setStyleSheet（那会把整个主题样式覆盖掉）。
            #
            # 属性名必须避开 QWidget 的内建属性：一开始用 "maximized"，
            # setProperty 被静默忽略（读回来永远是 False、
            # dynamicPropertyNames 里也没有），QSS 规则从未匹配过。
            # 换成 "窗态" 这种自造名字才存得住。
            新值 = "最大化" if 最大化 else "已还原"
            if self.外框.property("窗态") != 新值:
                self.外框.setProperty("窗态", 新值)
                self.外框.style().unpolish(self.外框)
                self.外框.style().polish(self.外框)
                self.外框.update()
        try:
            import ctypes
            from ctypes import wintypes

            dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
            # 必须显式声明 argtypes：DwmSetWindowAttribute 的第一个参数是
            # HWND（64 位指针），不声明时 ctypes 按 C int 传 32 位，
            # 句柄被截断后调用可能静默失败（圆角/深色标题栏时灵时不灵）。
            dwm.DwmSetWindowAttribute.argtypes = [
                wintypes.HWND, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint,
            ]
            dwm.DwmSetWindowAttribute.restype = ctypes.c_long
            句柄 = wintypes.HWND(int(self.winId()))
            深 = ctypes.c_int(1 if self.主题名 == "深色" else 0)
            dwm.DwmSetWindowAttribute(句柄, 20, ctypes.byref(深), ctypes.sizeof(深))
            # 33 = DWMWA_WINDOW_CORNER_PREFERENCE；2 = DWMWCP_ROUND
            # 最大化时必须给 1（DWMWCP_DONOTROUND），否则四个角依旧被切。
            圆 = ctypes.c_int(1 if 最大化 else 2)
            dwm.DwmSetWindowAttribute(句柄, 33, ctypes.byref(圆), ctypes.sizeof(圆))
        except 可恢复异常:
            pass


    def _落在边缘(self, 全局点):
        """这个全局坐标落在窗口的哪条边/角上（不在边缘返回 None）。"""
        if self.isMaximized() or self.isFullScreen():
            return None
        局 = self.mapFromGlobal(全局点)
        x, y = 局.x(), 局.y()
        宽, 高 = self.width(), self.height()
        距 = self.边缘距
        if not (-距 <= x <= 宽 + 距 and -距 <= y <= 高 + 距):
            return None
        左, 右 = x < 距, x > 宽 - 距
        上, 下 = y < 距, y > 高 - 距
        边 = Qt.Edges()
        if 左:
            边 |= Qt.LeftEdge
        elif 右:
            边 |= Qt.RightEdge
        if 上:
            边 |= Qt.TopEdge
        elif 下:
            边 |= Qt.BottomEdge
        return 边 or None


    def _恢复缩放光标(self):
        """撤掉本过滤器设置的应用级缩放光标（只撤自己设的那一层）。"""
        if getattr(self, "_缩放光标已设", False):
            QApplication.restoreOverrideCursor()
            self._缩放光标已设 = False


    def _设缩放光标(self, 光标):
        """设置/更新应用级缩放光标。

        以前每次光标形状变化都 setOverrideCursor 再压一层，离开时只
        restore 一次，旧形状会残留在 override 栈里（比如角光标未撤、
        又叠上水平光标）。已设置时用 changeOverrideCursor 原地替换，
        栈里始终只占一层。
        """
        if not getattr(self, "_缩放光标已设", False):
            QApplication.setOverrideCursor(光标)
            self._缩放光标已设 = True
        else:
            QApplication.changeOverrideCursor(光标)


    def dragEnterEvent(self, 事件):
        if 事件.mimeData().hasUrls():
            # 记下当前窗态：万一拖放过程中窗口被最小化，落下时要按原样恢复
            self._拖放前窗态 = (
                "fullscreen" if self.isFullScreen()
                else "maximized" if self.isMaximized()
                else "normal"
            )
            事件.acceptProposedAction()


    def dropEvent(self, 事件):
        """拖入文件或文件夹。

        拖入**文件夹**时只切项目树，不静默写死到配置里（0.2.7 调整）：
        以前 装载项目树() 末尾无条件 存配置()，于是「顺手拖个文件夹进来看看」
        就永久改掉了下次启动的项目目录，用户完全没被告知。
        现在拖入的目录只对本次会话生效；要永久记住，
        通过「打开文件夹…」菜单或设置里显式选择（那两条路本来就有明确意图）。
        """
        切了项目 = False
        for url in 事件.mimeData().urls():
            路径 = url.toLocalFile()
            if os.path.isdir(路径):
                self._装载项目树不存配置(路径)
                切了项目 = True
            elif 路径.lower().endswith(可打开后缀):
                # 与项目树/快速打开同一份后缀表：说明.md、核.py 这些
                # 在树里双击能开，拖进来也该能开。
                self.打开(路径)
        事件.acceptProposedAction()
        if 切了项目:
            self.状态("已临时切换项目到 %s（重启后恢复原项目）" % os.path.basename(self.项目目录))
        # **只有最小化/隐藏时才 showNormal()**。
        # 以前无条件调用：窗口本来最大化（或全屏），拖一个文件进来
        # 就被还原成普通大小，面板宽度、滚动位置全变 ——
        # 用户只是拖了个文件，不是想把窗口缩小（同 closeEvent 的 P3-3）。
        if self.isMinimized() or not self.isVisible():
            状态 = getattr(self, "_拖放前窗态", None)
            if 状态 == "fullscreen":
                self.showFullScreen()
            elif 状态 == "maximized":
                self.showMaximized()
            else:
                self.showNormal()
        self.raise_()
        self.activateWindow()
