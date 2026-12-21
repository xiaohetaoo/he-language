# -*- coding: utf-8 -*-
"""核工坊项目树的扫描、展开、图标与右键菜单（从 核工坊Qt.py 拆出）。

以组合方式使用：``项目树助手`` 显式持有 ``主窗``（实现 ``项目树宿主`` 协议），
不再继承主窗；主窗只保留薄转发方法以维持旧调用入口。
"""

import os
import threading
from typing import Any, Protocol

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QBrush, QColor, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QTreeWidgetItem

import 界面核心
from 界面核心 import 可打开后缀
from 工坊Qt部件 import 画图标
from 异常边界 import 可恢复异常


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
    def 打开(self, 路径: str, 记最近: bool = True,
           延迟: bool = False) -> Any: ...
    def 状态(self, 文本: str) -> None: ...
    def _在管理器显示路径(self, 路径: str) -> None: ...
    def 装载项目树(self, 目录: str, 记住: bool = True) -> None: ...
    def _填目录(self, 节点: Any, 目录: str) -> None: ...
    def _展开树(self, 项: Any) -> None: ...


class 项目树助手:
    #: 目录项数不超过这个值就在 GUI 线程同步填完（普通项目秒开，
    #: 现有测试/调用方拿到树后立即可读）；超过则先读一小段，再转后台。
    同步目录上限 = 300
    #: 单个目录最多建多少个树项（防止十万文件的目录把 Qt 树拖垮）。
    显示条目上限 = 2000
    #: 后台扫描完成后每次事件循环最多建多少项（保持界面可响应）。
    填充批大小 = 200

    def __init__(self, 主窗):
        self.主窗 = 主窗
        self._后台任务 = {}
        self._后台代 = 0
        self._后台锁 = threading.Lock()

    def _取消后台填目录(self):
        """项目树整体重建前作废未完成的扫描任务。"""
        with self._后台锁:
            状态们 = list(self._后台任务.values())
            self._后台任务.clear()
            self._后台代 += 1
        for 状态 in 状态们:
            状态["取消"].set()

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
        self._取消后台填目录()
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
                if 项.data(0, Qt.UserRole + 1) in ("占位", "加载中"):
                    # 占位/加载中说明文字用「禁用文本」色，换主题一起重刷。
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

    def _放目录占位(self, 节点, 文字, 标记="占位", 提示=None):
        项 = QTreeWidgetItem(节点, [文字])
        if 提示:
            项.setToolTip(0, 提示)
        项.setData(0, Qt.UserRole + 1, 标记)
        项.setForeground(0, QBrush(QColor(self.主窗.主题["禁用文本"])))
        return 项

    def _填目录(self, 节点, 目录):
        def _目录项键(条):
            try:
                是目录 = 条.is_dir()
            except OSError:
                是目录 = False
            return (not 是目录, 条.name.lower())

        def 是目录项(条):
            try:
                return bool(条.is_dir())
            except OSError:
                return False

        项 = []
        超限 = False
        try:
            # scandir 返回的是**要关闭的迭代器**：用 with 明确关掉，
            # 否则 Windows 上会一直握着目录句柄（删/改名被占用 + ResourceWarning）。
            with os.scandir(目录) as 迭代:
                for 条 in 迭代:
                    项.append(条)
                    if len(项) > self.同步目录上限:
                        超限 = True
                        break
        except (OSError, ValueError) as e:
            # 目录不存在 / 没权限 / 网络盘掉线 / 路径带 NUL 等非法字符：
            # 给明确占位，不能只剩一个光秃秃的根/空节点。
            原因 = getattr(e, "strerror", None) or str(e)
            self._放目录占位(
                节点,
                "（文件夹不存在或读不了：%s）" % 原因,
                "占位",
                "目录：%s\n%s" % (目录, 原因),
            )
            return
        if 超限:
            while 节点.childCount():
                节点.takeChild(0)
            self._放目录占位(节点, "（正在加载…）", "加载中", "正在后台扫描目录：%s" % 目录)
            self._转后台填目录(节点, 目录)
            return
        项 = sorted(项, key=_目录项键)
        self._填入目录项(
            节点, [(条.name, 条.path, 是目录项(条)) for 条 in 项]
        )

    def _填入目录项(self, 节点, 条目们):
        """把小目录的 (名字, 路径, 是目录) 列表同步建成树项。"""
        有内容 = False
        for 名, 路径, 是目录 in 条目们:
            if 界面核心.是项目隐藏目录(名):
                continue
            # 目录联接/符号链接不列进项目树：Windows 的联结在 is_dir() 里
            # 仍返回 True，点开就会展开到项目外；指向项目自己的联接还会
            # 让树无限嵌套。文件链接同理，避免双击打开到项目外。
            if 界面核心.是链接或目录联接(路径):
                continue
            if 是目录:
                子 = QTreeWidgetItem(节点, [名])
                子.setIcon(0, self.主窗._取文件夹图标())
                子.setData(0, Qt.UserRole, 路径)
                子.setData(0, Qt.UserRole + 2, "目录")
                占 = QTreeWidgetItem(子, ["…"])
                占.setData(0, Qt.UserRole + 1, "占位")
                有内容 = True
            elif 名.lower().endswith(可打开后缀):
                子 = QTreeWidgetItem(节点, [名])
                子.setIcon(0, self.主窗._取文件图标())
                子.setData(0, Qt.UserRole, 路径)
                子.setData(0, Qt.UserRole + 2, "文件")
                有内容 = True
        if not 有内容:
            self._放目录占位(
                节点,
                "（空文件夹）",
                "占位",
                "这个文件夹里没有可显示的文件。\n"
                "项目树只显示 .xht / .py / .txt / .md / .json 与子文件夹。",
            )

    def _转后台填目录(self, 节点, 目录):
        """大目录后台扫描：线程只读盘/过滤/排序，回到 GUI 线程再分批建项。"""
        self._后台代 += 1
        token = self._后台代
        取消 = threading.Event()
        状态 = {
            "取消": 取消, "完成": False, "结果": None, "错误": None,
            "总数": 0, "token": token, "目录": 目录, "节点": 节点,
        }
        with self._后台锁:
            self._后台任务[token] = 状态
        try:
            节点.setData(0, Qt.UserRole + 4, token)
        except RuntimeError:
            return

        def 工作():
            try:
                收集 = []
                with os.scandir(目录) as 迭代:
                    for 条 in 迭代:
                        if 取消.is_set():
                            return
                        名 = 条.name
                        if 界面核心.是项目隐藏目录(名):
                            continue
                        路径 = 条.path
                        if 界面核心.是链接或目录联接(路径):
                            continue
                        try:
                            是目录 = 条.is_dir()
                        except OSError:
                            是目录 = False
                        if not 是目录 and not 名.lower().endswith(可打开后缀):
                            continue
                        收集.append((名, 路径, 是目录))
                if 取消.is_set():
                    return
                收集.sort(key=lambda x: (not x[2], x[0].lower()))
                状态["总数"] = len(收集)
                状态["结果"], _截了 = 界面核心.前N项(收集, self.显示条目上限)
            except (OSError, ValueError) as e:
                状态["错误"] = getattr(e, "strerror", None) or str(e)
            except 可恢复异常 as e:  # noqa: BLE001 - 后台线程异常要落到状态里
                try:
                    import 错误记录
                    错误记录.记录("项目树后台扫描", e)
                except 可恢复异常:  # noqa: BLE001
                    pass
                状态["错误"] = str(e)
            finally:
                状态["完成"] = True

        threading.Thread(target=工作, name="项目树扫描", daemon=True).start()
        self._轮询后台填目录(token)

    @staticmethod
    def _项还活着(项, 树):
        try:
            return 项.treeWidget() is 树
        except (AttributeError, RuntimeError):
            return False

    def _还活着(self):
        try:
            from shiboken6 import isValid
            return isValid(self.主窗)
        except ImportError:
            return True

    def _轮询后台填目录(self, token):
        状态 = self._后台任务.get(token)
        if 状态 is None:
            return
        if not self._还活着():
            with self._后台锁:
                self._后台任务.pop(token, None)
            return
        if not 状态["完成"]:
            QTimer.singleShot(30, lambda: self._轮询后台填目录(token))
            return
        with self._后台锁:
            self._后台任务.pop(token, None)
        if 状态["取消"].is_set():
            return
        节点 = 状态.get("节点")
        树 = getattr(self.主窗, "树", None)
        if 节点 is None or 树 is None or not self._项还活着(节点, 树):
            return
        try:
            if 节点.data(0, Qt.UserRole + 4) != token:
                return
        except RuntimeError:
            return
        try:
            while 节点.childCount():
                节点.takeChild(0)
        except RuntimeError:
            return
        错误 = 状态.get("错误")
        if 错误:
            self._放目录占位(
                节点,
                "（文件夹不存在或读不了：%s）" % 错误,
                "占位",
                "目录：%s\n%s" % (状态.get("目录", ""), 错误),
            )
            return
        结果 = 状态.get("结果") or []
        if not 结果:
            self._放目录占位(
                节点,
                "（空文件夹）",
                "占位",
                "这个文件夹里没有可显示的文件。\n"
                "项目树只显示 .xht / .py / .txt / .md / .json 与子文件夹。",
            )
            return
        self._分批建目录项(节点, 结果, 0, token, 状态.get("总数", len(结果)))

    def _分批建目录项(self, 节点, 结果, 起, token, 总数):
        树 = getattr(self.主窗, "树", None)
        if 树 is None or not self._项还活着(节点, 树):
            return
        try:
            if 节点.data(0, Qt.UserRole + 4) != token:
                return
        except RuntimeError:
            return
        止 = min(len(结果), 起 + self.填充批大小)
        有内容 = False
        try:
            for 序 in range(起, 止):
                名, 路径, 是目录 = 结果[序]
                if 界面核心.是项目隐藏目录(名):
                    continue
                if 是目录:
                    子 = QTreeWidgetItem(节点, [名])
                    子.setIcon(0, self.主窗._取文件夹图标())
                    子.setData(0, Qt.UserRole, 路径)
                    子.setData(0, Qt.UserRole + 2, "目录")
                    占 = QTreeWidgetItem(子, ["…"])
                    占.setData(0, Qt.UserRole + 1, "占位")
                    有内容 = True
                elif 名.lower().endswith(可打开后缀):
                    子 = QTreeWidgetItem(节点, [名])
                    子.setIcon(0, self.主窗._取文件图标())
                    子.setData(0, Qt.UserRole, 路径)
                    子.setData(0, Qt.UserRole + 2, "文件")
                    有内容 = True
        except RuntimeError:
            return
        if 止 < len(结果):
            QTimer.singleShot(
                0, lambda: self._分批建目录项(节点, 结果, 止, token, 总数)
            )
            return
        if 总数 > len(结果):
            self._放目录占位(
                节点,
                "（还有 %d 项未显示）" % (总数 - len(结果)),
                "占位",
                "这个目录共有 %d 个可显示条目，为保持界面流畅只显示前 %d 项。"
                % (总数, len(结果)),
            )
        elif not 有内容:
            self._放目录占位(
                节点,
                "（空文件夹）",
                "占位",
                "这个文件夹里没有可显示的文件。\n"
                "项目树只显示 .xht / .py / .txt / .md / .json 与子文件夹。",
            )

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
        if 项.childCount() == 1 and 项.child(0).data(0, Qt.UserRole + 1) == "加载中":
            return
        if 项.childCount() == 1 and 项.child(0).data(0, Qt.UserRole + 1) == "占位":
            项.takeChild(0)
            self.主窗._填目录(项, 路径)

    def _双击树(self, 项, _列):
        # 占位提示项（空目录说明 / 懒加载的「…」/ 后台加载中）不可双击打开。
        if 项.data(0, Qt.UserRole + 1) in ("占位", "加载中"):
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

