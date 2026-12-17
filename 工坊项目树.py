# -*- coding: utf-8 -*-
"""核工坊项目树的扫描、展开、图标与右键菜单（从 核工坊Qt.py 拆出）。

以组合方式使用：``项目树助手`` 显式持有 ``主窗``（实现 ``项目树宿主`` 协议），
不再继承主窗；主窗只保留薄转发方法以维持旧调用入口。
"""

import os
from typing import Any, Protocol

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QBrush, QColor, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QTreeWidgetItem

import 界面核心
from 界面核心 import 可打开后缀
from 工坊Qt部件 import 画图标


class 项目树宿主(Protocol):
    """主窗提供给 项目树助手 的最小接口（显式列依赖，避免隐式混入）。"""

    树: Any
    项目目录: str
    项目路径标签: Any
    状态项目: Any
    主题: dict
    _项目树待装: bool
    _持久项目目录: str

    def 存配置(self, 强制: bool = False) -> None: ...
    def 刷新版本状态(self) -> None: ...
    def 打开(self, 路径: str, 记最近: bool = True) -> Any: ...
    def 状态(self, 文本: str) -> None: ...
    def _在管理器显示路径(self, 路径: str) -> None: ...
    def 装载项目树(self, 目录: str, 记住: bool = True) -> None: ...
    def _填目录(self, 节点: Any, 目录: str) -> None: ...
    def _展开树(self, 项: Any) -> None: ...


class 项目树助手:
    def __init__(self, 主窗):
        self.主窗 = 主窗

    def _装项目树首屏(self):
        """窗口显示后再扫项目树；关闭窗口/已被显式装载时安全退出。"""
        if not getattr(self.主窗, "_项目树待装", False):
            return
        self.主窗._项目树待装 = False
        try:
            self.主窗.装载项目树(self.主窗.项目目录)
        except RuntimeError:
            pass

    def 装载项目树(self, 目录, 记住=True):
        """装载项目树。

        `记住=True`（默认）：同时更新「持久配置里的项目目录」，下次启动还用它。
        `记住=False`：只切本次会话看得见的树 —— 拖放走的这条路（P1-14）。
        开关式菜单、设置里的「选择目录」、启动时都该用默认的 True，
        因为那几处用户是明确要「换到这个项目」。
        """
        # 重建前记下当前展开到哪几层目录：另存为、重命名、刷新都会
        # 走整树重建，不记的话用户展开的项目层级每次都被折回根节点。
        展开目录 = self.主窗._记展开的项目目录()
        self.主窗.项目目录 = 目录
        self.主窗._项目树待装 = False
        if 记住:
            self.主窗._持久项目目录 = 目录
        self.主窗.树.clear()
        根 = QTreeWidgetItem(self.主窗.树, [os.path.basename(目录) or 目录])
        根.setIcon(0, self.主窗._取文件夹图标())
        根.setExpanded(True)
        根.setData(0, Qt.UserRole, 目录)
        # 记住「这一项是目录还是文件」：项目目录被删/改名后，
        # `os.path.isdir(路径)` 会返回 False，换主题时不能把根节点
        # 误判成文件、把蓝色文件夹图标换成灰色文档图标。
        根.setData(0, Qt.UserRole + 2, "目录")
        self.主窗._填目录(根, 目录)
        self.主窗._恢复展开的项目目录(根, 展开目录)
        名 = os.path.basename(目录) or 目录
        设全 = getattr(self.主窗.项目路径标签, "设全文", None)
        if 设全 is not None:
            设全(名)
            self.主窗.项目路径标签.setToolTip(目录)
        else:
            self.主窗.项目路径标签.setText(名)
        # 省略标签 的全文要显式写进去：直接 setText 只改显示、不改 _全文，
        # 窗口一缩放就会被 _重排 用旧全文覆盖回去。
        设全文 = getattr(self.主窗.状态项目, "设全文", None)
        if 设全文 is not None:
            设全文(os.path.basename(目录) or 目录)
            self.主窗.状态项目.setToolTip(目录)
        else:
            self.主窗.状态项目.setText(os.path.basename(目录) or 目录)
        # 拖放临时浏览（记住=False）不改持久配置，也没必要为它写盘：
        # 真正打开文件/退出/应用设置时会把当前状态统一落盘。
        if 记住:
            self.主窗.存配置()
        # 换了项目目录，仓库也可能换了一个。同样延后 —— 这个方法在
        # 启动时也会被调用，同步读 git 会拖慢窗口显示。
        QTimer.singleShot(0, self.主窗.刷新版本状态)

    def _记展开的项目目录(self):
        """收集当前树里处于展开状态且已加载的目录（规范化绝对路径）。"""
        结果 = set()
        树 = getattr(self.主窗, "树", None)
        if 树 is None:
            return 结果
        栈 = [树.topLevelItem(i) for i in range(树.topLevelItemCount())]
        while 栈:
            项 = 栈.pop()
            if 项 is None:
                continue
            路径 = 项.data(0, Qt.UserRole)
            if 路径 and 项.data(0, Qt.UserRole + 2) == "目录" and 项.isExpanded():
                结果.add(os.path.normcase(os.path.abspath(路径)))
            for i in range(项.childCount()):
                栈.append(项.child(i))
        return 结果

    def _恢复展开的项目目录(self, 项, 展开目录):
        """按重建前记下的路径展开目录；没记到的分支保持默认折叠。"""
        if 项 is None:
            return
        路径 = 项.data(0, Qt.UserRole)
        if not 路径 or 项.data(0, Qt.UserRole + 2) != "目录":
            return
        键 = os.path.normcase(os.path.abspath(路径))
        if 键 not in 展开目录:
            return
        self.主窗._展开树(项)
        项.setExpanded(True)
        for i in range(项.childCount()):
            self.主窗._恢复展开的项目目录(项.child(i), 展开目录)

    def _取文件图标(self):
        """项目树里的文件图标：缓存一份，换主题时按新颜色重建。"""
        缓 = getattr(self.主窗, "_文件图标缓存", None)
        if 缓 is None:
            缓 = QIcon(画图标("文件", self.主窗.主题["次要文本"], 16))
            self.主窗._文件图标缓存 = 缓
        return 缓

    def _取文件夹图标(self):
        """项目树里的文件夹图标。

        用自绘的文件夹而不是 QFileIconProvider：系统图标在浅色主题下
        是一张带渐变的高光蓝图，和旁边自绘的灰色文件图标、面板头图标
        不是一套；深色/浅色切换时也不受我们控制。现在文件夹取主题的
        「图标项目」色，形状和面板头的文件夹图标一致，两种主题都清楚。
        """
        缓 = getattr(self.主窗, "_文件夹图标缓存", None)
        if 缓 is None:
            缓 = QIcon(画图标("文件夹", self.主窗.主题["图标项目"], 16))
            self.主窗._文件夹图标缓存 = 缓
        return 缓

    def _刷新项目树图标(self):
        """换主题后重画**已经在树里**的文件夹/文件图标。

        `_填目录` 只在建项时 setIcon；如果只改缓存不遍历，切主题后
        旧图标还带着上一套颜色。这里优先用建项时记下的类型，
        路径还在时再按磁盘兜底；读不了路径的项保持原样。
        """
        树 = getattr(self.主窗, "树", None)
        if 树 is None:
            return
        try:
            文件图标 = self.主窗._取文件图标()
            文件夹图标 = self.主窗._取文件夹图标()
        except RuntimeError:
            return
        栈 = [树.topLevelItem(i) for i in range(树.topLevelItemCount())]
        禁用色 = QColor(self.主窗.主题.get("禁用文本", "#888888"))
        while 栈:
            项 = 栈.pop()
            路径 = 项.data(0, Qt.UserRole)
            # 优先用建项时记下的类型。项目目录被删/改名后 `路径` 还在，
            # 但 `os.path.isdir(路径)` 已经是 False —— 只看磁盘会把根节点
            # 和失联的文件夹都误判成文件，换主题后图标从蓝色文件夹变成
            # 灰色文档（浅色主题下尤其像“图标丢了”）。
            类型 = 项.data(0, Qt.UserRole + 2)
            try:
                if 项.data(0, Qt.UserRole + 1) == "占位":
                    # 占位说明文字（空目录 / 读不了）用「禁用文本」色，
                    # 这个颜色也是按主题算的，换主题要一起重刷。
                    项.setForeground(0, QBrush(禁用色))
                elif 类型 == "目录":
                    项.setIcon(0, 文件夹图标)
                elif 类型 == "文件":
                    项.setIcon(0, 文件图标)
                elif 路径:
                    if os.path.isdir(路径):
                        项.setIcon(0, 文件夹图标)
                    else:
                        项.setIcon(0, 文件图标)
            except OSError:
                pass
            for i in range(项.childCount()):
                栈.append(项.child(i))

    def _填目录(self, 节点, 目录):
        def 目录项键(条):
            # 断链/权限异常的 DirEntry，is_dir() 可能抛 OSError；排序键抛异常
            # 会把整个目录都显示不出来。保守当文件处理，后面按后缀决定是否显示。
            try:
                是目录 = 条.is_dir()
            except OSError:
                是目录 = False
            return (not 是目录, 条.name.lower())

        try:
            # scandir 返回的是**要关闭的迭代器**：sorted(os.scandir(...))
            # 用完不关，Windows 上会一直握着这个目录的句柄 ——
            # 用户随后删/改名这个文件夹会报「正在被占用」，
            # Python 也会在 GC 时抛 ResourceWarning。用 with 明确关掉。
            with os.scandir(目录) as 迭代:
                项 = sorted(迭代, key=目录项键)
        except (OSError, ValueError) as e:
            # 目录不存在 / 没权限 / 网络盘掉线时 os.scandir 抛 OSError；
            # 路径带 NUL 等非法字符时抛 ValueError，也不能让启动崩掉。
            # 以前这里直接 return：项目树只剩一个光秃秃的根节点，
            # 和「这个项目真的一个文件都没有」长得一模一样 ——
            # 用户看不出是「加载失败」还是「空项目」。
            # 空项目由下面 有内容 的分支说明；这里专门说明「读不了」。
            原因 = getattr(e, "strerror", None) or str(e)
            提示 = QTreeWidgetItem(节点, ["（文件夹不存在或读不了：%s）" % 原因])
            提示.setToolTip(0, "目录：%s\n%s" % (目录, 原因))
            提示.setData(0, Qt.UserRole + 1, "占位")   # 不可双击打开
            提示.setForeground(0, QBrush(QColor(self.主窗.主题["禁用文本"])))
            return
        有内容 = False
        for 条 in 项:
            if 界面核心.是项目隐藏目录(条.name):
                continue
            # 目录联接/符号链接不列进项目树：Windows 的联结在 is_dir() 里
            # 仍返回 True，点开就会展开到项目外；指向项目自己的联接还会
            # 让树无限嵌套。文件链接同理，避免双击打开到项目外。
            if 界面核心.是链接或目录联接(条.path):
                continue
            try:
                是目录 = 条.is_dir()
            except OSError:
                是目录 = False
            if 是目录:
                子 = QTreeWidgetItem(节点, [条.name])
                子.setIcon(0, self.主窗._取文件夹图标())
                子.setData(0, Qt.UserRole, 条.path)
                子.setData(0, Qt.UserRole + 2, "目录")
                # 占位项要打标记：它是「还没加载」的意思，不是真的有个文件叫 …
                占 = QTreeWidgetItem(子, ["…"])
                占.setData(0, Qt.UserRole + 1, "占位")
                有内容 = True
            elif 条.name.lower().endswith(可打开后缀):
                # 后缀比较按小写：Windows 上 a.XHT 与 a.xht 是同一个文件，
                # 拖放那边一直是 lower，这里若区分大小写，树上就看不到它。
                子 = QTreeWidgetItem(节点, [条.name])
                # 系统文件图标在浅色主题下是白页，白底几乎看不见；
                # 统一画成随主题色的文档图标，两种主题都清楚。
                子.setIcon(0, self.主窗._取文件图标())
                子.setData(0, Qt.UserRole, 条.path)
                子.setData(0, Qt.UserRole + 2, "文件")
                有内容 = True
        # 空目录给一句说明。
        # 以前这里什么都不放：用户设了一个空文件夹当项目，
        # 面板就是**一片空白**——没有任何文字提示这是「空项目」
        # 还是「加载失败」。对照表有内容、运行窗有「就绪」，
        # 只有项目树空着不解释，看起来像坏了。
        if not 有内容:
            # **文字要短**（深度审查 D3 发现的问题）：
            # 项目树窄的时候「（这个文件夹里没有可显示的文件）」会被截成
            # 「（这个文件夹里没有可显示的...」—— 用户看不到关键信息。
            # 短的版本在 200px 宽的树里也放得下；完整说明放 tooltip。
            提示 = QTreeWidgetItem(节点, ["（空文件夹）"])
            提示.setToolTip(
                0, "这个文件夹里没有可显示的文件。\n"
                   "项目树只显示 .xht / .py / .txt / .md / .json 与子文件夹。")
            提示.setData(0, Qt.UserRole + 1, "占位")   # 标记：不可双击打开
            提示.setForeground(0, QBrush(QColor(self.主窗.主题["禁用文本"])))

    def _展开树(self, 项):
        """展开文件夹时按需加载子项（P2-19）。

        只在「还挂着占位」时才填 —— 反复收起/展开不该重复扫描磁盘，
        也不该把已经展开过的子项再插一遍（那会变成重复条目）。
        """
        if 项 is None:
            return
        路径 = 项.data(0, Qt.UserRole)
        if not 路径:
            return
        if not os.path.isdir(路径):
            # 文件夹在展开前被删/改名：不能留着「…」让用户反复双击没反应。
            # 和 Tk 版一样把占位换成「读不了」说明。
            if 项.childCount() == 1 and 项.child(0).data(0, Qt.UserRole + 1) == "占位":
                项.takeChild(0)
                self.主窗._填目录(项, 路径)
            return
        if 项.childCount() == 1 and 项.child(0).data(0, Qt.UserRole + 1) == "占位":
            项.takeChild(0)
            self.主窗._填目录(项, 路径)

    def _双击树(self, 项, _列):
        # 占位提示项（空目录说明 / 懒加载的「…」）不可双击打开。
        if 项.data(0, Qt.UserRole + 1) == "占位":
            return
        路径 = 项.data(0, Qt.UserRole)
        if not 路径:
            return
        if os.path.isdir(路径):
            self.主窗._展开树(项)
            项.setExpanded(True)
        elif os.path.isfile(路径):
            self.主窗.打开(路径)
        else:
            # 原本是文件夹/文件、现在不在了：让 _展开树 把「…」换成错误说明。
            self.主窗._展开树(项)
            self.主窗.状态("已不存在：%s" % os.path.basename(路径))

    def _树右键(self, 位置):
        项 = self.主窗.树.itemAt(位置)
        if 项 is None:
            return
        路径 = 项.data(0, Qt.UserRole)
        if not 路径:
            return
        self.主窗.树.setCurrentItem(项)
        菜单 = QMenu(self.主窗)
        if os.path.isdir(路径):
            for 名, 命令 in (
                ("设为项目文件夹", lambda: self.主窗.装载项目树(路径)),
                ("在文件管理器中打开", lambda: self.主窗._在管理器显示路径(路径)),
            ):
                动作 = QAction(名, 菜单)
                动作.triggered.connect(lambda _=False, c=命令: c())
                菜单.addAction(动作)
        else:
            for 名, 命令 in (
                ("打开", lambda: self.主窗.打开(路径)),
                ("复制路径", lambda: QApplication.instance().clipboard().setText(路径)),
                ("在文件管理器中显示", lambda: self.主窗._在管理器显示路径(路径)),
            ):
                动作 = QAction(名, 菜单)
                动作.triggered.connect(lambda _=False, c=命令: c())
                菜单.addAction(动作)
        菜单.addSeparator()
        刷新 = QAction("刷新项目树", 菜单)
        刷新.triggered.connect(lambda: self.主窗.装载项目树(self.主窗.项目目录))
        菜单.addAction(刷新)
        菜单.exec(self.主窗.树.mapToGlobal(位置))
        # 同 _标签右键：动作挂菜单、菜单用完即回收，否则每右键一次
        # 就在主窗下永久留一个 QMenu + 若干 QAction。
        菜单.deleteLater()

