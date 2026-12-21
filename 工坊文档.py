# -*- coding: utf-8 -*-
"""工坊文档与标签页操作助手：打开、保存、另存为、导出、重命名、查找、标签切换与磁盘冲突处理。"""

import os
import subprocess

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QTabBar

import 错误记录
import 界面核心
from 工坊Qt部件 import 可打开后缀
from 工坊公共 import 还活着 as _还活着
from 编辑器 import 编辑器
from 异常边界 import 可恢复异常

记错误 = 错误记录.记录


class 文档助手:
    """工坊文档与标签页操作助手：打开、保存、另存为、导出、重命名、查找、标签切换与磁盘冲突处理。"""

    @staticmethod
    def _文件名基础错误(名):
        if not 名.strip():
            return "文件名不能为空"
        if 名 != 名.strip():
            return "开头或结尾不能有空格"
        if any(切 in 名 for 切 in ("/", "\\")):
            return "文件名里不能带路径分隔符（/ 或 \\）"
        if 名 in (".", ".."):
            return "这不是一个文件名"
        if os.path.isabs(名) or (len(名) > 1 and 名[1] == ":"):
            return "不能填绝对路径"
        if 名 != 名.rstrip(" ."):
            return "结尾不能是点或空格（Windows 会把它悄悄吃掉）"
        return None

    @staticmethod
    def _文件名保留或字符错误(名):
        主干 = 名.split(".")[0].strip().upper()
        if 主干 in ("CON", "PRN", "AUX", "NUL", "CLOCK$") or (
            len(主干) == 4 and 主干[:3] in ("COM", "LPT") and 主干[3] in "123456789"
        ):
            return "「%s」是 Windows 的设备保留名，不能当文件名" % 主干
        if any(字 in 名 for 字 in '<>:"|?*'):
            return "文件名里不能出现 < > : \" | ? * 这些字符"
        if any(ord(字) < 32 for 字 in 名):
            return "文件名里不能有换行、制表符这类控制字符"
        return None

    @staticmethod
    def _合法文件名(新名, 扩展名=".xht", 补后缀=True):
        """把用户输入的文件名清洗成一个**纯文件名**，不合法就返回 (None, 原因)。"""
        名 = (新名 or "").strip('"')
        原因 = (文档助手._文件名基础错误(名)
              or 文档助手._文件名保留或字符错误(名))
        if 原因:
            return None, 原因
        if 补后缀 and not 名.lower().endswith(扩展名.lower()):
            名 += 扩展名
        if len(名) > 255:
            return None, "文件名太长（连后缀最多 255 个字符）"
        return 名, None



    def _导出规范化目标(self, 目标):
        if os.path.isdir(目标):
            self.状态("导出失败：目标是文件夹")
            QMessageBox.warning(
                self, "导出失败",
                "「%s」是一个文件夹，不能当文件名用。\n请换一个名字。" % 目标,
            )
            return None
        if 目标.endswith((".", " ")):
            self.状态("导出失败：文件名结尾是点或空格")
            QMessageBox.warning(
                self, "导出失败",
                "文件名结尾不能是点或空格（Windows 会把它悄悄吃掉）。\n"
                "请换一个名字。",
            )
            return None
        if 目标.lower().endswith(".xht"):
            self.状态("导出失败：输出文件不能是 .xht")
            QMessageBox.warning(
                self, "导出失败",
                "导出的是 Python 源码，文件名不能以 .xht 结尾。\n\n"
                "请换一个 .py 的文件名。",
            )
            return None
        if not 目标.lower().endswith(".py"):
            目标 += ".py"
        if os.path.isdir(目标):
            self.状态("导出失败：目标是文件夹")
            QMessageBox.warning(
                self, "导出失败",
                "「%s」是一个文件夹，不能当文件名用。\n请换一个名字。" % 目标,
            )
            return None
        return 目标

    def _导出目标确认(self, 编, 目标, 源路径, 导出模块):
        if 源路径 and 导出模块.是同一文件(目标, 源路径):
            self.状态("导出失败：不能把 Python 导出到源文件上（源码会没了）")
            QMessageBox.warning(
                self, "导出失败",
                "不能导出到源文件本身 —— 那会把 %s 的源码覆盖成 Python 代码。\n\n"
                "请换一个文件名。" % os.path.basename(源路径),
            )
            return False
        if self._另一个标签占了这路径(目标, 排除=编) is not None:
            self.状态("导出失败：目标文件正被另一个标签打开")
            QMessageBox.warning(
                self, "导出失败",
                "「%s」正在另一个标签里打开着。\n"
                "请先关闭那个标签，或换一个文件名。" % os.path.basename(目标),
            )
            return False
        if os.path.exists(目标):
            答 = QMessageBox.question(
                self, "确认覆盖",
                "「%s」已经存在，要覆盖吗？" % os.path.basename(目标),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if 答 != QMessageBox.Yes:
                self.状态("已取消导出")
                return False
        return True

    def _导出源码并写出(self, 编, 导出模块, 源路径, 目标):
        源码 = 编.取文本()
        报告 = self.内核.取报告(
            self.内核.默认报告路径(源路径) if 源路径
            else os.path.join(os.getcwd(), self.内核.未定义文件名)
        )
        try:
            好, 说明, 译 = 导出模块.导出(源码, 源路径, 报告)
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("导出 Python", e)
            self.状态("导出出错：%s" % e)
            QMessageBox.warning(
                self, "导出失败",
                "导出时出错（这不是你源码的语法错误）：\n%s: %s"
                % (type(e).__name__, e),
            )
            return False, ""
        finally:
            报告.保存()
        if not 好:
            self.状态(说明)
            QMessageBox.warning(self, "导出失败", 说明)
            return False, ""
        好, 说明 = 导出模块.写出(译, 目标)
        if not 好:
            self.状态(说明)
            QMessageBox.warning(self, "导出失败", 说明)
            return False, ""
        return True, 说明

    def 导出为Python(self):
        """把当前文档导出成 .py 文件（Ctrl+Alt+E）。"""
        from PySide6.QtWidgets import QFileDialog

        编 = self.当前
        if 编 is None:
            self.状态("没有可导出的文档")
            return False
        try:
            import 导出 as 导出模块
        except ImportError as e:
            self.状态("导出不了：导出模块不在（%s）" % e)
            return False
        源路径 = 编.文件路径 or ""
        默认 = 导出模块.默认导出路径(源路径, self.内核.扩展名)
        目录 = os.path.dirname(默认) or os.getcwd()
        if not os.path.isdir(目录):
            目录 = os.getcwd()
        目标, _ = QFileDialog.getSaveFileName(
            self, "导出为 Python", 默认,
            "Python 源码 (*.py);;所有文件 (*.*)",
        )
        if not 目标:
            return False
        目标 = os.path.abspath(目标)
        目标 = self._导出规范化目标(目标)
        if 目标 is None:
            return False
        if not self._导出目标确认(编, 目标, 源路径, 导出模块):
            return False
        成功, 说明 = self._导出源码并写出(编, 导出模块, 源路径, 目标)
        if not 成功:
            return False
        self.状态(说明)
        self.导出提示 = 说明
        return True



    def _询问重命名(self, 旧名):
        from PySide6.QtWidgets import QInputDialog
        输入, 确定 = QInputDialog.getText(self, "重命名", "新文件名：", text=旧名)
        if not 确定 or not 输入:
            return None
        return 输入

    def _改名候选名(self, 输入, 旧后缀):
        新名, 原因 = self._合法文件名(输入, 补后缀=False)
        if 新名 is not None and not os.path.splitext(新名)[1]:
            新名 += 旧后缀
        if 新名 is not None and len(新名) > 255:
            return None, "文件名太长（连后缀最多 255 个字符）"
        return 新名, 原因

    def _重命名目标冲突(self, 编, 旧路径, 新路径, 新名):
        if os.path.normcase(新路径) == os.path.normcase(旧路径):
            return None
        if os.path.lexists(新路径):
            return "重命名失败：%s 已经存在" % 新名
        if self._另一个标签占了这路径(新路径, 排除=编) is not None:
            return "重命名失败：%s 已经在另一个标签里打开" % 新名
        return None

    def _执行重命名(self, 旧路径, 新路径, 仅改大小写):
        if not 仅改大小写:
            os.rename(旧路径, 新路径)
            return
        临时 = 旧路径 + ".renaming"
        序 = 1
        while os.path.lexists(临时):
            临时 = 旧路径 + ".renaming.%d" % 序
            序 += 1
        os.rename(旧路径, 临时)
        try:
            os.rename(临时, 新路径)
        except OSError:
            try:
                os.rename(临时, 旧路径)
            except OSError:
                pass
            raise

    def _重命名后同步(self, 编, 旧路径, 新路径):
        编._磁盘签名 = self._取磁盘签名(新路径)
        self.刷新标签(编)
        self._刷新标题()
        try:
            self.装载项目树(self.项目目录, 记住=False)
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("重命名后刷新项目树", e)
        旧规范 = os.path.normcase(os.path.abspath(旧路径))
        self.最近 = [
            x for x in self.最近
            if not (isinstance(x, str)
                    and os.path.normcase(os.path.abspath(x)) == 旧规范)
        ]
        self.加最近(新路径)

    def 重命名当前(self):
        """F2 重命名当前文件（改名后同步标签、项目树与最近打开）。"""
        if self.当前 is None or not self.当前.文件路径:
            self.状态("先保存文件再重命名")
            return
        旧名 = os.path.basename(self.当前.文件路径)
        输入 = self._询问重命名(旧名)
        if 输入 is None:
            return
        旧后缀 = os.path.splitext(旧名)[1] or self.内核.扩展名
        新名, 原因 = self._改名候选名(输入, 旧后缀)
        if 新名 is None:
            self.状态("重命名失败：%s" % 原因)
            return
        if 新名 == 旧名:
            return
        旧路径 = self.当前.文件路径
        新路径 = os.path.join(os.path.dirname(旧路径), 新名)
        仅改大小写 = (os.path.normcase(新路径) == os.path.normcase(旧路径))
        编 = self.当前
        冲突 = self._重命名目标冲突(编, 旧路径, 新路径, 新名)
        if 冲突:
            self.状态(冲突)
            return
        try:
            self._执行重命名(旧路径, 新路径, 仅改大小写)
        except OSError as e:
            self.状态("重命名失败：%s" % e)
            return
        编.文件路径 = 新路径
        self._重命名后同步(编, 旧路径, 新路径)
        self.状态("已重命名为 %s" % 新名)



    def 在项目中查找(self):
        """Ctrl+Shift+F：打开项目内查找面板（可点击跳转到命中行）。

        以前弹 QInputDialog 拿到词后把命中写进运行窗控制台：只能看不能点、
        不能区分大小写/正则，而且会把控制台里上一次运行的输出清掉。
        现在打开非模态面板（项目查找窗口.项目查找对话框），结果按文件
        分组、双击跳到对应标签页的那一行；面板已开着就提到前面。
        """
        try:
            import 项目查找窗口

            旧 = getattr(self, "_项目查找窗", None)
            if 旧 is not None and _还活着(旧):
                try:
                    if 旧.isVisible():
                        旧.raise_()
                        旧.activateWindow()
                        旧.输入框.setFocus()
                        旧.输入框.selectAll()
                        return 旧
                except RuntimeError:
                    pass
            框 = 项目查找窗口.项目查找对话框(self)
            self._项目查找窗 = 框
            # 顶行搜索框有词就预填进去，省得再敲一遍
            词 = ""
            try:
                词 = self.顶行.搜索.text().strip()
            except (AttributeError, RuntimeError):
                词 = ""
            if 词:
                框.输入框.setText(词)
                框.输入框.selectAll()
            框.show()
            框.raise_()
            框.activateWindow()
            框.输入框.setFocus()
            return 框
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("打开项目查找框", e)
            self.状态("打不开项目查找框：%s" % e)
            return None


    def 跳到查找命中(self, 路径, 行号):
        """跳到项目查找结果里的那一条：切到对应标签并定位到行。"""
        目标 = None
        try:
            规范 = self._规范路径(路径)
        except 可恢复异常:  # noqa: BLE001
            规范 = None
        if 规范 is not None:
            for d in self.文档集:
                if d.文件路径 and self._规范路径(d.文件路径) == 规范:
                    目标 = d
                    break
        if 目标 is None:
            try:
                目标 = self.打开(路径)
            except 可恢复异常 as e:  # noqa: BLE001
                记错误("打开文件", e)
                目标 = None
                self.状态("打不开：%s（%s）" % (路径, e))
        if 目标 is None:
            return False
        if 目标 is not self.当前:
            self._显示文档(目标)
        try:
            if 目标.跳到行(行号):
                self.状态("已定位到第 %d 行" % int(行号))
                return True
        except (TypeError, ValueError):
            pass
        return False


    def 新建(self):
        编 = 编辑器(self)
        编.已改 = False
        编.textChanged.connect(self._大纲_排队刷新)
        编.hide()
        编.未命名标题 = self._未命名标题()
        self.文档集.append(编)
        self.标签栏.addTab(编.未命名标题)
        self.标签栏.setCurrentIndex(len(self.文档集) - 1)
        self._显示文档(编)
        return 编


    def _未命名标题(self):
        """给新文档起一个不重复的名字：未命名 / 未命名 2 / 未命名 3 …

        以前固定写 "未命名"：连按三次 Ctrl+N 就有三个一模一样的标签，
        用户在标签栏里根本分不清哪个是刚写的、哪个是空的。
        （PyCharm 用的是 Untitled1/2/3，同一思路。）
        序号只在「已被占用」时递增，第一个仍是干净的「未命名」。
        """
        已用 = {self.标签栏.tabText(i) for i in range(self.标签栏.count())}
        已用 |= {self._文件名(d).lstrip("● ") for d in self.文档集 if not d.文件路径}
        if "未命名" not in 已用:
            return "未命名"
        序 = 2
        while ("未命名 %d" % 序) in 已用:
            序 += 1
        return "未命名 %d" % 序


    def _确保文档已载入(self, 编):
        """把会话恢复时延迟装载的标签真正读进编辑器。返回是否已载入。"""
        if 编 is None or not _还活着(编):
            return False
        路径 = getattr(编, "_延迟载入路径", None)
        if not 路径:
            return True
        if getattr(编, "_延迟载入中", False):
            return False
        编._延迟载入中 = True
        try:
            try:
                内容, 编码 = self.内核.读源码(路径, 返回编码=True, 严格=True)
            except (OSError, UnicodeDecodeError) as e:
                self.状态(self.内核.读失败说明(e, 路径))
                编._延迟载入路径 = None
                self._丢弃延迟失败文档(编)
                return False
            if "\x00" in 内容:
                self.状态("这不是文本文件：%s" % os.path.basename(路径))
                编._延迟载入路径 = None
                self._丢弃延迟失败文档(编)
                return False
            编.编码 = 编码
            编.行尾 = self._认行尾(内容)
            编._延迟载入路径 = None
            编._磁盘签名 = self._取磁盘签名(路径)
            编.置文本(内容.replace("\r\n", "\n").replace("\r", "\n"))
            self.刷新标签(编)
            if self.当前 is 编:
                self._刷新标题()
                self.更新状态栏()
                self._刷新大纲()
            return True
        finally:
            try:
                编._延迟载入中 = False
            except RuntimeError:
                pass


    def _丢弃延迟失败文档(self, 编):
        """延迟装载时发现文件读不了：静默移除这个占位标签，必要时补空白页。"""
        try:
            if 编 not in self.文档集:
                return
            索引 = self.文档集.index(编)
            self.文档集.remove(编)
            if 0 <= 索引 < self.标签栏.count():
                self.标签栏.removeTab(索引)
            if self.当前 is 编:
                self.当前 = None
            if 编.parent() is not None:
                编.setParent(None)
            try:
                释放 = getattr(编, "释放资源", None)
                if 释放 is not None:
                    释放()
                编.deleteLater()
            except RuntimeError:
                pass
            if not self.文档集:
                self.新建()
            elif self.当前 is None:
                新索引 = min(索引, len(self.文档集) - 1)
                self._显示文档(self.文档集[新索引])
                if 0 <= 新索引 < self.标签栏.count():
                    self.标签栏.setCurrentIndex(新索引)
        except (RuntimeError, ValueError):
            pass


    def _显示文档(self, 编):
        self.无文档提示.hide()
        if self.当前 is not None and self.当前 is not 编:
            self.当前.hide()
        if 编.parent() is None:
            self.容器.layout().addWidget(编)
        编.show()
        self.当前 = 编
        # 标签栏的选中态必须跟着一起挪。
        #
        # 这里是**唯一**该同步的地方：以前只有 新建() 自己补了一句
        # setCurrentIndex，而 打开() / 快速打开 / 双击项目树 / 拖放
        # 都只调本函数 —— 于是打开新文件后标签高亮停在旧标签、
        # 内容区已经是新文件（实测三连：打开甲、打开乙都停在「未命名」）。
        # 这个 bug 一直是历史欠账，因为 QTabBar 非空时 addTab 不会自动选中，
        # 而视觉上「内容对了」很容易让人忽略标签没跟上。
        if 编 in self.文档集:
            索引 = self.文档集.index(编)
            if self.标签栏.currentIndex() != 索引:
                # 直接 setCurrentIndex 会触发 currentChanged → _切标签，
                # 但那边只是再调一次 _显示文档，同一对象，幂等，不会再递归下去
                # （因为此时 当前 is 编，上面的 hide/显示都跳过）。
                self.标签栏.setCurrentIndex(索引)
        self._刷新标题()
        self.更新状态栏()
        编.setFocus()
        if getattr(编, "_延迟载入路径", None):
            # 会话恢复的占位标签：先完成首屏绘制，下一轮事件循环再读盘/高亮。
            try:
                self.大纲.设大纲([])
                self.大纲提示.setText("")
            except (AttributeError, RuntimeError):
                pass
            QTimer.singleShot(
                0, lambda d=编: self._确保文档已载入(d) if _还活着(d) else None
            )
        else:
            待刷 = getattr(编, "刷新待刷高亮", None)
            if 待刷 is not None:
                待刷()
            self._刷新大纲()


    def _标签按下(self, 事件):
        索引 = self.标签栏.tabAt(事件.position().toPoint())
        if 事件.button() == Qt.MiddleButton and 索引 >= 0:
            self._关标签(索引)
            return
        QTabBar.mousePressEvent(self.标签栏, 事件)


    def _标签右键(self, 位置):
        索引 = self.标签栏.tabAt(位置)
        if 索引 < 0:
            return
        菜单 = QMenu(self)
        for 名, 命令 in (
            ("关闭", lambda: self._关标签(索引)),
            ("关闭其他", lambda: self._关闭其他标签(索引)),
            ("复制文件路径", lambda: self._复制路径(索引)),
            ("在文件管理器中显示", lambda: self._在管理器显示(索引)),
        ):
            # 动作挂在**菜单**上而不是主窗上：挂主窗的话菜单销毁了
            # 动作还活着，每右键一次就永久多留 4 个 QAction。
            动作 = QAction(名, 菜单)
            动作.triggered.connect(lambda _=False, c=命令: c())
            菜单.addAction(动作)
        菜单.exec(self.标签栏.mapToGlobal(位置))
        # exec() 返回后菜单没用了，交给事件循环回收（同 弹出项目菜单）。
        菜单.deleteLater()


    def _关闭其他标签(self, 保留):
        """关掉除「保留」以外的所有标签。

        逐个走 关闭文档 的「要保存吗？」三选一，任一「取消」即中止。
        以前这里先把 已改 抹成 False 再强制关闭，批量操作比单个关闭
        还危险 —— 用户改了多个文件后右键「关闭其他」，未保存的修改
        无声无息全丢。批量不能比单个更宽松。
        """
        保留文档 = self.文档集[保留] if 0 <= 保留 < len(self.文档集) else None
        for 编 in list(self.文档集):
            if 编 is not 保留文档:
                if not self.关闭文档(编):
                    return


    def _复制路径(self, 索引):
        if 0 <= 索引 < len(self.文档集):
            路径 = self.文档集[索引].文件路径
            if 路径:
                应用 = QApplication.instance()
                应用.clipboard().setText(路径)
                self.状态("路径已复制")


    def _在管理器显示(self, 索引):
        if 0 <= 索引 < len(self.文档集):
            路径 = self.文档集[索引].文件路径
            if 路径 and os.path.exists(路径):
                try:
                    subprocess.run(["explorer", "/select,", os.path.normpath(路径)])
                except OSError:
                    self.状态("打不开文件管理器")


    def _标签移动(self, 从, 到):
        """标签被用户拖动重排后，把 文档集 的顺序同步成标签栏的新顺序。

        注意信号先后：QTabBar 在内部换位的过程中可能先发 currentChanged，
        所以这里只动 文档集 的顺序，当前文档对象（self.当前）不变 ——
        真正选中哪个文档由 _显示文档 按 当前 对象决定，不依赖索引。
        重排完成后再按 当前 把标签高亮对齐一遍（必要时由 _切标签 修正）。
        """
        if not (0 <= 从 < len(self.文档集) and 0 <= 到 < len(self.文档集)):
            return
        if 从 == 到:
            return
        self.文档集[:] = 界面核心.移动列表项(self.文档集, 从, 到)
        # 拖完标签的选中项应该还是同一个文档；若中间某一步 currentChanged
        # 把 当前 换成了错的对象，这里按标签栏当前索引纠回来。
        当前 = getattr(self, "当前", None)
        if 当前 is not None and 当前 in self.文档集:
            应 = self.文档集.index(当前)
            if self.标签栏.currentIndex() != 应:
                self.标签栏.blockSignals(True)
                self.标签栏.setCurrentIndex(应)
                self.标签栏.blockSignals(False)
        self._刷新大纲()


    def _切标签(self, 索引):
        if 0 <= 索引 < len(self.文档集):
            self._显示文档(self.文档集[索引])


    def _关标签(self, 索引):
        if 0 <= 索引 < len(self.文档集):
            self.关闭文档(self.文档集[索引])


    def 刷新标签(self, 编=None):
        for i, d in enumerate(self.文档集):
            名 = self._文件名(d)
            if d.已改:
                名 = "● " + 名
            if self.标签栏.tabText(i) != 名:
                self.标签栏.setTabText(i, 名)
            # **tooltip 给全名**（截图审查发现的问题）：
            # 标签窄的时候 Qt 会把文字截断，`视觉审查_坏.xht` 变成
            # 「视觉审查_坏」—— 中间截断比结尾截断更难认（看不出是哪个文件）。
            # tooltip 让鼠标悬停能看到完整的名字。
            全名 = getattr(d, "文件路径", None)
            提示 = 全名 or self._文件名(d)
            if self.标签栏.tabToolTip(i) != 提示:
                self.标签栏.setTabToolTip(i, 提示)
        # 标签数/宽度变了要重新决定截断方式（循环外一次即可）
        self._调标签截断()


    def _调标签截断(self):
        """按「平均每个标签能分到多宽」决定截断方式。

        窄的时候 ElideRight 只留开头几个字符，而开头往往相同
        （「未命名」「视觉审查」…）→ 全部显示「未...」，一个都认不出。
        中间截断至少保留扩展名。

        阈值取「8 个中文字符宽」—— 低于它，开头截断已经认不出文件名了。
        """
        # **构造期防御**：`resizeEvent` 在主窗还没建完时就会触发，
        # 那时 `self.标签栏` 可能还不存在 —— 直接访问会 AttributeError，
        # 属性存在但内部未就绪时更是段错误（实测退出码 -1073741819）。
        条 = getattr(self, "标签栏", None)
        if 条 is None:
            return
        数量 = max(1, 条.count())
        if 数量 <= 1:
            条.setElideMode(Qt.ElideRight)
            return
        # 滚动箭头出现时会占掉宽度，粗略留 60px
        可用 = max(0, 条.width() - 60)
        每标签 = 可用 / 数量
        # 注意：fontMetrics() 在窗口未 show 时也能调，安全
        字宽 = 7
        阈值 = 字宽 * 14          # 约 7 个中文字符
        条.setElideMode(
            Qt.ElideRight if 每标签 >= 阈值 else Qt.ElideMiddle)


    def _文件名(self, 编):
        """标签上显示的名字。

        未命名文档用建出来时分配的 **编.未命名标题**（未命名 / 未命名 2 …），
        不是硬编码的「未命名」—— 否则三个新标签在刷新标题时
        又会全部变回同一个名字（刷新标签 → _文件名 → "未命名"）。
        """
        路径 = getattr(编, "文件路径", None)
        if 路径:
            return os.path.basename(路径)
        return getattr(编, "未命名标题", None) or "未命名"


    def 关闭当前(self):
        if self.当前:
            self.关闭文档(self.当前)


    def 打开文件(self):
        # 项目目录不存在时不要把文件对话框丢到一个空路径上（同 另存为）。
        起点 = self.项目目录 if os.path.isdir(self.项目目录 or "") else os.path.expanduser("~")
        路径, _ = QFileDialog.getOpenFileName(
            self, "打开核语言文件", 起点, self.打开文件过滤器(),
        )
        if 路径:
            self.打开(路径)


    @staticmethod
    def 打开文件过滤器():
        """「打开」对话框的过滤器，必须与「能打开哪些文件」同一份口径。

        项目树双击、拖放、快速打开都按 可打开后缀（.xht/.py/.txt/.md/.json）
        放行；这里过去写死 `*.xht` —— 用户在对话框里根本看不到 说明.md、
        核.py，只能切到「所有文件」才找得到，看起来像打不开。
        """
        过滤 = ["核语言源文件 (*.xht)"]
        if 可打开后缀:
            过滤.append("可编辑的文本 (*%s)" % " *".join(可打开后缀))
        过滤.append("所有文件 (*.*)")
        return ";;".join(过滤)


    def _另一个标签占了这路径(self, 路径, 排除=None):
        """这个路径是不是已经被**另一个**标签打开？是就返回那个文档。

        **另存为覆盖另一个已打开文档**是数据脱节级的问题（P1-4）：
        甲、乙两个文件都开着，把甲「另存为」到乙的路径并确认覆盖后 ——
        磁盘上乙变成了甲的内容，可乙的标签里还显示着**旧内容**、已改=False。
        用户接着在那个标签里编辑并保存，就把甲刚写进去的内容又盖掉了。
        磁盘和标签从这一刻起各说各话。所以这里直接拒绝，不静默覆盖。
        """
        目标 = self._规范路径(路径)
        if 目标 is None:
            return None
        for d in self.文档集:
            if d is 排除:
                continue
            if d.文件路径 and self._规范路径(d.文件路径) == 目标:
                return d
        return None


    @staticmethod
    def _安全制表宽(值):
        """把任意值转成合规的制表宽（1–16），转不了就用默认 4。"""
        数 = None
        if isinstance(值, bool):
            数 = None
        elif isinstance(值, int):
            数 = 值
        elif isinstance(值, float) and 值 == 值 and abs(值) != float("inf"):
            数 = int(值)
        elif isinstance(值, str):
            try:
                数 = int(值.strip())
            except (TypeError, ValueError):
                数 = None
        if 数 is None or not (1 <= 数 <= 16):
            return 4
        return 数


    def _问覆盖外部修改(self, 编):
        """磁盘上的文件在编辑期间被别人改过了 —— 问用户怎么办（P1-5）。

        返回 "overwrite" / "saveas" / "cancel"。
        以前保存**完全不看磁盘**，直接原子写覆盖：用户在别的编辑器里
        改过同一个文件，回来一保存就把它悄悄盖掉了，没有任何提示。
        """
        框 = QMessageBox(self)
        框.setWindowTitle("磁盘上的文件已修改")
        框.setText(
            "「%s」在你编辑期间已经被别的程序改过了。\n\n"
            "  覆盖   —— 用编辑器里的内容盖掉磁盘上的\n"
            "  另存为 —— 保留磁盘上的，另存成别的文件\n"
            "  取消   —— 什么都不做" % self._文件名(编)
        )
        框.setIcon(QMessageBox.Warning)
        覆盖 = 框.addButton("覆盖", QMessageBox.AcceptRole)
        另存 = 框.addButton("另存为", QMessageBox.ActionRole)
        取消 = 框.addButton("取消", QMessageBox.RejectRole)
        框.setDefaultButton(另存)
        框.setEscapeButton(取消)
        框.exec()
        点 = 框.clickedButton()
        if 点 is 覆盖:
            return "overwrite"
        if 点 is 另存:
            return "saveas"
        return "cancel"


    def _问文件已消失(self, 编):
        """要保存的文件在磁盘上没了 —— 问用户怎么办（P1-4）。

        返回 "recreate" / "saveas" / "cancel"。

        「保存」的直觉是「写回我正在编辑的那个文件」。文件已经不在了，
        这个直觉就断了：可能是用户自己删的、可能是改名了、也可能是
        整个目录被移走。默默在原路径重建，等于把「删除」这个动作反悔掉，
        而且用户完全不知道发生过什么。
        """
        框 = QMessageBox(self)
        框.setWindowTitle("文件已不存在")
        框.setText(
            "「%s」已经不在原来的位置了（被删除、改名或移动）。\n\n"
            "  重新创建 —— 在当前路径重新写一份\n"
            "  另存为   —— 存成别的文件，原路径保持没有\n"
            "  取消     —— 什么都不做" % self._文件名(编)
        )
        框.setIcon(QMessageBox.Warning)
        重建 = 框.addButton("重新创建", QMessageBox.AcceptRole)
        另存 = 框.addButton("另存为", QMessageBox.ActionRole)
        取消 = 框.addButton("取消", QMessageBox.RejectRole)
        框.setDefaultButton(另存)
        框.setEscapeButton(取消)
        框.exec()
        点 = 框.clickedButton()
        if 点 is 重建:
            return "recreate"
        if 点 is 另存:
            return "saveas"
        return "cancel"


    def _问磁盘已变(self, 编):
        """再次打开一个**已经在标签里**的文件，但磁盘内容变了（P2-1）。

        返回 "reload" / "keep" / "cancel"。

        以前 打开() 的路径去重直接 `return 旧编辑器`：用户在外部把
        a.xht 改成「甲 = 9」，再双击 a.xht，看到的还是「甲 = 1」——
        没有提示、也不重载，用户会以为磁盘根本没变。
        """
        框 = QMessageBox(self)
        框.setWindowTitle("磁盘上的文件已修改")
        框.setText(
            "「%s」已经在编辑器里打开了，但磁盘上的内容变了。\n\n"
            "  重新加载 —— 丢掉编辑器里的改动，以磁盘为准\n"
            "  保留当前 —— 继续编辑现在的内容（保存时还会再问一次）\n"
            "  取消     —— 什么都不做" % self._文件名(编)
        )
        框.setIcon(QMessageBox.Question)
        重载 = 框.addButton("重新加载", QMessageBox.AcceptRole)
        保留 = 框.addButton("保留当前", QMessageBox.RejectRole)
        取消 = 框.addButton("取消", QMessageBox.RejectRole)
        # 默认键按「有没有可能丢内容」来定：
        # 编辑器里已经改过时，回车落在「保留当前」上 —— 重载会把这些改动
        # 一次性丢掉，不该是随手一回车的结果。没改过就默认重载（省一步）。
        框.setDefaultButton(保留 if 编.已改 else 重载)
        框.setEscapeButton(取消)
        框.exec()
        点 = 框.clickedButton()
        if 点 is 重载:
            return "reload"
        if 点 is 保留:
            return "keep"
        return "cancel"


    def _重新加载(self, 编, 路径):
        """把磁盘上的内容重新读进编辑器，并刷新磁盘签名（P2-1）。"""
        try:
            内容, 编码 = self.内核.读源码(路径, 返回编码=True, 严格=True)
        except (OSError, UnicodeDecodeError) as e:
            self.状态("重新加载失败：" + self.内核.读失败说明(e, 路径))
            return False
        if "\x00" in 内容:
            self.状态("重新加载失败：磁盘上已不是文本文件")
            return False
        编.编码 = 编码
        编.行尾 = self._认行尾(内容)
        编.置文本(内容.replace("\r\n", "\n").replace("\r", "\n"))
        编.已改 = False
        try:
            编.document().setModified(False)
        except (AttributeError, RuntimeError):
            pass
        编._磁盘签名 = self._取磁盘签名(编.文件路径)
        self.刷新标签(编)
        self.状态("已重新加载 %s" % os.path.basename(路径))
        return True


    def _查找已开标签(self, 规范):
        if 规范 is None:
            return None
        for d in self.文档集:
            if d.文件路径 and self._规范路径(d.文件路径) == 规范:
                return d
        return None

    def _核对已开标签磁盘(self, d):
        self._显示文档(d)
        记录 = getattr(d, "_磁盘签名", None)
        现在 = self._取磁盘签名(d.文件路径)
        if 记录 is not None and 现在 is not None and 现在 != 记录:
            答 = self._问磁盘已变(d)
            if 答 == "reload":
                self._重新加载(d, d.文件路径)
            elif 答 == "cancel":
                self.状态("保持原样（磁盘上的文件已修改）")
        elif 记录 is not None and 现在 is None:
            self.状态("文件已不存在：%s（标签里仍是打开时的内容）"
                    % os.path.basename(d.文件路径))
        return d

    def _挂延迟占位(self, 编):
        编._延迟载入路径 = 编.文件路径
        编.行尾 = "\n"
        编.hide()
        self.文档集.append(编)
        self.标签栏.addTab(self._文件名(编))

    def _丢弃编辑器(self, 编):
        try:
            编.deleteLater()
        except RuntimeError:
            pass

    def _读新文档内容(self, 编, 路径):
        try:
            内容, 编码 = self.内核.读源码(路径, 返回编码=True, 严格=True)
        except (OSError, UnicodeDecodeError) as e:
            self.状态(self.内核.读失败说明(e, 路径))
            self._丢弃编辑器(编)
            return None
        if "\x00" in 内容:
            self.状态("这不是文本文件：%s" % os.path.basename(路径))
            self._丢弃编辑器(编)
            return None
        return 内容, 编码

    def 打开(self, 路径, 记最近=True, 延迟=False):
        规范 = self._规范路径(路径)
        已开 = self._查找已开标签(规范)
        if 已开 is not None:
            return self._核对已开标签磁盘(已开)
        if not os.path.isfile(路径):
            self.状态("文件不存在：%s" % 路径)
            return None
        编 = 编辑器(self)
        编.文件路径 = os.path.abspath(路径)
        编.textChanged.connect(self._大纲_排队刷新)
        编._磁盘签名 = self._取磁盘签名(编.文件路径)
        if 延迟:
            self._挂延迟占位(编)
            return 编
        读 = self._读新文档内容(编, 路径)
        if 读 is None:
            return None
        内容, 编码 = 读
        编.编码 = 编码
        编.行尾 = self._认行尾(内容)
        编.置文本(内容.replace("\r\n", "\n").replace("\r", "\n"))
        编.hide()
        self.文档集.append(编)
        self.标签栏.addTab(self._文件名(编))
        self._显示文档(编)
        if 记最近:
            self.加最近(路径)
        self.状态("已打开 %s" % os.path.basename(路径))
        return 编



    def _保存前确认(self, 编, 现在签名, 磁盘记录, 弹窗):
        if not (弹窗 and 磁盘记录 is not None):
            return "ok"
        if 现在签名 is None:
            答 = self._问文件已消失(编)
            if 答 == "cancel":
                self.状态("保存已取消（原文件已不存在）")
                return "cancel"
            if 答 == "saveas":
                return "saveas"
            return "ok"
        if 现在签名 != 磁盘记录:
            答 = self._问覆盖外部修改(编)
            if 答 == "cancel":
                self.状态("保存已取消（磁盘上的文件已被外部修改）")
                return "cancel"
            if 答 == "saveas":
                return "saveas"
        return "ok"

    def _保存后收尾(self, 编, 换编码, 实编码, 弹窗):
        if 换编码:
            编.编码 = 实编码
        编.已改 = False
        try:
            编.document().setModified(False)
        except (AttributeError, RuntimeError):
            pass
        编._磁盘签名 = self._取磁盘签名(编.文件路径)
        self.刷新标签(编)
        self._刷新标题()
        if 换编码:
            self.状态(
                "已保存 %s（原编码 %s 存不下这些字符，已改写为 UTF-8）"
                % (os.path.basename(编.文件路径), 换编码)
            )
        else:
            self.状态("已保存 %s" % os.path.basename(编.文件路径))
        if 弹窗:
            self.刷新版本状态()

    def 保存(self, 编=None, 弹窗=True):
        编 = 编 or self.当前
        if 编 is None:
            return False
        if not 编.文件路径:
            return self.另存为(编)
        磁盘记录 = getattr(编, "_磁盘签名", None)
        现在签名 = self._取磁盘签名(编.文件路径)
        确认 = self._保存前确认(编, 现在签名, 磁盘记录, 弹窗)
        if 确认 == "cancel":
            return False
        if 确认 == "saveas":
            return self.另存为(编)
        路径 = 编.文件路径
        编码 = getattr(编, "编码", "utf-8") or "utf-8"
        行尾 = getattr(编, "行尾", "\n") or "\n"
        成功, 实编码, 换编码, 错误 = self.内核.写源码文件(
            路径, 编.取文本(), 编码=编码, 行尾=行尾
        )
        if not 成功:
            self.状态(错误 or "保存失败")
            if 弹窗:
                QMessageBox.warning(self, "保存失败", 错误 or "写入失败")
            return False
        self._保存后收尾(编, 换编码, 实编码, 弹窗)
        return True



    def 保存当前(self):
        return self.保存(self.当前, 弹窗=True)


    def _另存默认路径(self, 编):
        默认目录 = self.项目目录
        if not os.path.isdir(默认目录 or ""):
            原目录 = os.path.dirname(编.文件路径) if 编.文件路径 else ""
            默认目录 = (原目录 if 原目录 and os.path.isdir(原目录)
                        else os.path.expanduser("~"))
        建议 = os.path.join(默认目录, self._文件名(编))
        原后缀 = os.path.splitext(编.文件路径 or "")[1] or self.内核.扩展名
        if not os.path.splitext(建议)[1]:
            建议 += 原后缀
        return 建议, 原后缀

    def _另存校验收尾(self, 路径, 原后缀):
        if os.path.isdir(路径):
            QMessageBox.warning(
                self, "保存失败",
                "「%s」是一个文件夹，不能当文件名用。\n请换一个名字。" % 路径,
            )
            self.状态("保存失败：目标是文件夹")
            return None
        if 路径.endswith((".", " ")):
            QMessageBox.warning(
                self, "保存失败",
                "文件名结尾不能是点或空格（Windows 会把它悄悄吃掉）。\n"
                "请换一个名字。",
            )
            self.状态("保存失败：文件名结尾是点或空格")
            return None
        if not os.path.splitext(路径)[1]:
            路径 += 原后缀
        路径 = os.path.abspath(路径)
        if os.path.isdir(路径):
            QMessageBox.warning(
                self, "保存失败",
                "「%s」是一个文件夹，不能当文件名用。\n请换一个名字。" % 路径,
            )
            self.状态("保存失败：目标是文件夹")
            return None
        return 路径

    def _另存目标确认(self, 编, 路径):
        占了 = self._另一个标签占了这路径(路径, 排除=编)
        if 占了 is not None:
            QMessageBox.warning(
                self, "保存失败",
                "「%s」已经在另一个标签里打开了。\n\n"
                "同时写同一个文件会让磁盘和标签对不上 ——\n"
                "请先关掉那个标签，或换一个文件名。" % os.path.basename(路径),
            )
            self.状态("保存失败：目标文件已在另一个标签打开")
            return False, False
        规范目标 = self._规范路径(路径)
        规范原 = self._规范路径(编.文件路径) if 编.文件路径 else None
        同一文件 = (
            规范目标 is not None and 规范原 is not None
            and 规范目标 == 规范原
        )
        if os.path.exists(路径) and not 同一文件:
            答 = QMessageBox.question(
                self, "确认覆盖", "「%s」已经存在，要覆盖吗？" % os.path.basename(路径),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if 答 != QMessageBox.Yes:
                return False, 同一文件
        return True, 同一文件

    def _另存还原归属(self, 编, 旧路径, 旧签名, 旧编码, 旧已改):
        编.文件路径 = 旧路径
        编._磁盘签名 = 旧签名
        编.编码 = 旧编码
        编.已改 = 旧已改
        self.刷新标签(编)
        self._刷新标题()

    def _另存后刷新项目树(self, 路径):
        try:
            项 = self.项目目录 or ""
            规范项 = self._规范路径(项) if 项 else None
            规范路径 = self._规范路径(路径)
            if 项 and 规范项 and 规范路径 and os.path.isdir(项) and (
                os.path.commonpath([规范路径, 规范项]) == 规范项
            ):
                self.装载项目树(项, 记住=False)
        except (ValueError, OSError, AttributeError):
            pass

    def 另存为(self, 编=None):
        编 = 编 or self.当前
        if 编 is None:
            return False
        建议, 原后缀 = self._另存默认路径(编)
        路径, _ = QFileDialog.getSaveFileName(
            self, "保存核语言文件", 建议,
            "核语言源文件 (*%s);;可编辑的文本 (*.py *.md *.txt *.json);;所有文件 (*.*)"
            % self.内核.扩展名,
        )
        if not 路径:
            return False
        路径 = self._另存校验收尾(路径, 原后缀)
        if 路径 is None:
            return False
        继续, 同一文件 = self._另存目标确认(编, 路径)
        if not 继续:
            return False
        旧路径 = 编.文件路径
        旧签名 = getattr(编, "_磁盘签名", None)
        旧编码 = getattr(编, "编码", "utf-8")
        旧已改 = 编.已改
        编.文件路径 = 路径
        编._磁盘签名 = 旧签名 if 同一文件 else None
        try:
            ok = self.保存(编)
        except 可恢复异常:
            self._另存还原归属(编, 旧路径, 旧签名, 旧编码, 旧已改)
            raise
        if not ok:
            self._另存还原归属(编, 旧路径, 旧签名, 旧编码, 旧已改)
            return False
        self.刷新标签(编)
        self.加最近(路径)
        self._另存后刷新项目树(路径)
        return True



    def _关掉初始空白(self):
        """启动时用文件参数打开过东西 → 把开局那页空白「未命名」收掉。

        主窗构造时总会先 新建() 一页空白（单独启动时需要它）。
        双击 .xht 打开时，这页空白就变成了多余的第二个标签：用户看到
        「a.xht / 未命名」两页，切回去是一片空白，还得自己关掉。
        PyCharm 也是这个规矩：有文件参数就不留空白页。

        只收「没有路径、没改过」的那种 —— 用户自己在空白页里写了字
        （启动后被别的流程改过）就不动它。
        """
        收 = [
            d for d in self.文档集
            if d.文件路径 is None and not getattr(d, "已改", False)
        ]
        for d in 收:
            self.关闭文档(d, 强制=True)


    def _在管理器显示路径(self, 路径):
        if not os.path.exists(路径):
            return
        try:
            if os.path.isdir(路径):
                subprocess.run(["explorer", os.path.normpath(路径)])
            else:
                subprocess.run(["explorer", "/select,", os.path.normpath(路径)])
        except OSError:
            self.状态("打不开文件管理器")
