# -*- coding: utf-8 -*-
"""交互响应回归：编辑器分批高亮/缓存、延迟载入、项目树后台化、主题应用级统一。

用法：python 测试/查交互响应.py（离屏）
"""

import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 临时目录, 清理目录, 检查器  # noqa: E402

配置临时 = 临时目录(prefix="核交互配置_")
os.environ["核工坊_配置目录"] = 配置临时

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402
from 测试工具 import 等条件  # noqa: E402

应用 = QApplication.instance() or QApplication([])
import 核  # noqa: E402
import 核工坊Qt  # noqa: E402
import 工坊项目树  # noqa: E402

验 = 检查器("查交互响应")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 泵(秒=0.0):
    截止 = time.time() + 秒
    while True:
        QApplication.processEvents()
        if time.time() >= 截止:
            break
        time.sleep(0.005)


临时 = 临时目录(prefix="核交互数据_")
窗 = None
try:
    窗 = 核工坊Qt.主窗()

    # ------------------------------------------------------------------
    print("== 一、编辑器大文档分批高亮与缓存 ==")
    编 = 窗.新建()
    大文 = "\n".join("核说(%d)" % i for i in range(1200))
    编.置文本(大文)
    检(编.document().blockCount() == 1200, "大文档 1200 行已置入")
    检(编._高亮总块 == 1200 and 编._高亮块 < 1200,
       "超过批大小的文档转为分批高亮", (编._高亮块, 编._高亮总块))
    检(编._高亮定时器.isActive(), "分批高亮定时器已启动")
    检(编.高亮.挂起, "分批期间高亮器处于挂起态，避免同步全量重染")
    等条件(lambda: not 编._高亮定时器.isActive() and not 编._高亮待刷新, 超时=5)
    泵(0.02)
    检(not 编._高亮定时器.isActive() and not 编.高亮.挂起,
       "分批高亮最终完成并停表", (编._高亮块, 编._高亮定时器.isActive(), 编.高亮.挂起))
    末块格式 = 编.document().findBlockByNumber(1199).layout().formats()
    检(bool(末块格式), "最后一块已染上语法格式", len(末块格式))
    检(not 编.已改, "程序置文本/高亮刷新不把文档标脏")
    符1 = 编.符号名们()
    符2 = 编.符号名们()
    检(符1 is 符2, "文档符号缓存命中返回同一对象")
    纲1 = 编.大纲条目(4)
    纲2 = 编.大纲条目(4)
    检(纲1 is 纲2, "文档大纲缓存命中返回同一对象")
    编.置文本("核定义 甲()：\n    核返回 1\n")
    检(编.符号名们() != 符1 and any("甲" in x for x in 编.符号名们()),
       "修改内容后符号缓存随内容版本失效")
    检([x[2] for x in 编.大纲条目(4)] == ["甲"], "修改内容后大纲缓存随版本失效")
    编.释放资源()
    检(not 编._高亮定时器.isActive(), "释放资源停掉高亮定时器")

    print("== 二、延迟装载占位 ==")
    甲 = os.path.join(临时, "甲.xht")
    乙 = os.path.join(临时, "乙.xht")
    丙 = os.path.join(临时, "丙.xht")
    for 路, 文 in ((甲, "核说(1)\n"), (乙, "核说(2)\n"), (丙, "核说(3)\n")):
        with open(路, "w", encoding="utf-8") as f:
            f.write(文)
    已读 = []
    原读 = 核.读源码

    def 记读(路径, *a, **kw):
        已读.append(路径)
        return 原读(路径, *a, **kw)

    核.读源码 = 记读
    try:
        编甲 = 窗.打开(甲, 记最近=False, 延迟=True)
        编乙 = 窗.打开(乙, 记最近=False, 延迟=True)
        检(编甲 is not None and 编乙 is not None, "延迟打开返回占位编辑器")
        检(已读 == [], "延迟打开阶段完全不读盘", 已读)
        检(编甲._延迟载入路径 == 甲 and 编甲.toPlainText() == "",
           "占位编辑器只记路径、不装文本")
        窗._显示文档(编甲)
        等条件(lambda: 编甲._延迟载入路径 is None, 超时=2)
        泵(0.02)
        检(已读 == [甲], "显示当前标签时才读盘，且只读当前一份", 已读)
        检(编甲.取文本() == "核说(1)\n", "载入后文本正确")
        检(编乙._延迟载入路径 == 乙 and 编乙.toPlainText() == "",
           "未切过去的标签继续保持占位")
        窗._显示文档(编乙)
        等条件(lambda: 编乙._延迟载入路径 is None, 超时=2)
        泵(0.02)
        检(已读 == [甲, 乙] and 编乙.取文本() == "核说(2)\n",
           "切到下一个标签时按需载入", 已读)
        # 占位期间文件被删：丢弃占位并保留可用标签
        编丙 = 窗.打开(丙, 记最近=False, 延迟=True)
        os.remove(丙)
        检(窗._确保文档已载入(编丙) is False, "延迟文件丢失时返回载入失败")
        检(编丙 not in 窗.文档集, "失败占位标签被移除")
        检(len(窗.文档集) >= 2 and 窗.当前 is not None, "移除失败占位后仍有可用文档")
    finally:
        核.读源码 = 原读
    for 编 in list(窗.文档集):
        if 编.文件路径 and os.path.isfile(编.文件路径):
            os.remove(编.文件路径)

    # ------------------------------------------------------------------
    print("== 三、项目树后台化（大目录、分批、上限、取消） ==")
    助手 = 窗._项目树助手
    旧上限 = (助手.同步目录上限, 助手.显示条目上限, 助手.填充批大小)
    try:
        大目录 = os.path.join(临时, "大目录")
        os.makedirs(大目录)
        for 序 in range(335):
            with open(os.path.join(大目录, "f%03d.xht" % 序), "w", encoding="utf-8") as f:
                f.write("核说(%d)\n" % 序)
        窗.装载项目树(大目录)
        根项 = 窗.树.topLevelItem(0)
        立即标记 = 根项.child(0).data(0, Qt.UserRole + 1) \
            if 根项 and 根项.childCount() else None
        检(立即标记 in ("加载中", "占位"),
           "大目录同步阶段先给加载中占位，不阻塞界面", 立即标记)
        等条件(lambda: 根项.childCount() == 335
             and 根项.child(0).data(0, Qt.UserRole + 1) != "加载中", 超时=5)
        泵(0.02)
        名们 = [根项.child(i).text(0) for i in range(根项.childCount())]
        检(名们 == ["f%03d.xht" % 序 for 序 in range(335)],
           "大目录后台扫描后完整填满且有序", (len(名们), 名们[:2]))
        检(根项.data(0, Qt.UserRole) is not None, "根项仍记录项目路径")

        助手.同步目录上限 = 3
        助手.显示条目上限 = 5
        助手.填充批大小 = 2
        上限目录 = os.path.join(临时, "上限目录")
        os.makedirs(上限目录)
        for 序 in range(12):
            with open(os.path.join(上限目录, "a%02d.xht" % 序), "w", encoding="utf-8") as f:
                f.write("核说(0)\n")
        窗.装载项目树(上限目录)
        根项 = 窗.树.topLevelItem(0)
        等条件(lambda: 根项.childCount() == 6
             and 根项.child(5).data(0, Qt.UserRole + 1) == "占位", 超时=5)
        泵(0.02)
        名们 = [根项.child(i).text(0) for i in range(根项.childCount())]
        检(名们[:5] == ["a%02d.xht" % 序 for 序 in range(5)],
           "后台建项遵守显示条目上限", 名们)
        检(根项.childCount() == 6 and "7 项未显示" in 名们[5],
           "超出上限时给出未显示数量提示", 名们)
        检(根项.child(5).data(0, Qt.UserRole + 1) == "占位", "截断提示不可双击")

        助手.同步目录上限 = 2
        助手.显示条目上限 = 100
        助手.填充批大小 = 3
        取消目录 = os.path.join(临时, "取消目录")
        os.makedirs(取消目录)
        for 序 in range(30):
            with open(os.path.join(取消目录, "b%02d.xht" % 序), "w", encoding="utf-8") as f:
                f.write("核说(0)\n")
        新目录 = os.path.join(临时, "新目录")
        os.makedirs(新目录)
        with open(os.path.join(新目录, "只此一个.xht"), "w", encoding="utf-8") as f:
            f.write("核说(9)\n")
        窗.装载项目树(取消目录)
        窗.装载项目树(新目录)
        泵(0.15)
        根项 = 窗.树.topLevelItem(0)
        名们 = [根项.child(i).text(0) for i in range(根项.childCount())] \
            if 根项 is not None else []
        检(名们 == ["只此一个.xht"], "连续装载时旧的后台扫描结果不会写进新树", 名们)

        # 目录展开：子目录占位点击后才扫描
        嵌套 = os.path.join(取消目录, "子目录")
        os.makedirs(嵌套)
        with open(os.path.join(嵌套, "内.xht"), "w", encoding="utf-8") as f:
            f.write("核说(0)\n")
        助手.同步目录上限 = 300
        窗.装载项目树(取消目录)
        根项 = 窗.树.topLevelItem(0)
        子项 = None
        for i in range(根项.childCount()):
            if 根项.child(i).text(0) == "子目录":
                子项 = 根项.child(i)
                break
        检(子项 is not None and 子项.childCount() == 1, "子目录初始只有懒加载占位")
        if 子项 is not None:
            窗._展开树(子项)
            名 = [子项.child(i).text(0) for i in range(子项.childCount())]
            检(名 == ["内.xht"], "展开子目录后同步填入内容", 名)
    finally:
        助手.同步目录上限, 助手.显示条目上限, 助手.填充批大小 = 旧上限

    # ------------------------------------------------------------------
    print("== 四、主题应用级统一 ==")
    窗.换主题("深色")
    泵(0.02)
    检(bool(应用.styleSheet()), "应用级样式表已设置")
    检(应用.styleSheet() == 窗.styleSheet(),
       "主窗与 QApplication 共用同一份主题样式")
    新框 = QDialog()
    try:
        新框.show()
        泵(0.02)
        检(新框.styleSheet() == "" or 新框.styleSheet() == 应用.styleSheet(),
           "未显式快照的对话框可继承应用级样式")
    finally:
        新框.close()
        新框.deleteLater()

finally:
    if 窗 is not None:
        try:
            for 编 in list(窗.文档集):
                try:
                    编.释放资源()
                except Exception:
                    pass
            if hasattr(窗, "_等后台收尾"):
                窗._等后台收尾(0.5)
            if hasattr(窗, "_版本查询"):
                try:
                    窗._版本查询.停()
                except Exception:
                    pass
            窗.close()
            窗.deleteLater()
            QApplication.processEvents()
        except Exception:
            pass
    清理目录(临时)
    清理目录(配置临时)

print()
sys.exit(验.结束())