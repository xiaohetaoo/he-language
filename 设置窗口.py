# -*- coding: utf-8 -*-
"""核工坊 设置弹窗。

独立窗口，左侧分类、右侧选项，底部确定/取消/应用。
只依赖标准库 tkinter，圆角与配色跟随当前主题。
"""

import os
import sys
import tkinter as tk

import 核工坊
from 圆角 import 圆角矩形

界面字体 = ("Microsoft YaHei UI", 9)


class 设置窗口(tk.Toplevel):
    """设置面板。

    用法：
        窗 = 设置窗口(主窗)
        主窗.wait_window(窗)
    主窗需提供：主题、字号、显示行号、显示缩进线、显示项目树、显示对照表、
                制表宽、项目目录、换主题()、改字号() 等。
    """

    分类集 = ("外观", "编辑器", "运行", "关于")

    def __init__(self, 主窗):
        super().__init__(主窗.根)
        self.主窗 = 主窗
        self.主题 = 主窗.主题
        self.title("设置")
        self.transient(主窗.根)
        self.resizable(False, False)
        self.configure(bg=self.主题["窗口"])
        self.结果 = False
        # 打开时的原始值，用于「取消」还原。直接走 _记基线()，别在这里
        # 只抄主题/字号：取消现在会还原行号、缩进线、制表宽、项目目录等。
        self._记基线()

        # 待提交的设置副本
        self.值 = {
            "主题": self.主题["名"],
            "字号": 主窗.字号,
            "行号": 主窗.显示行号,
            "缩进线": 主窗.显示缩进线,
            "项目树": 主窗.显示项目树,
            "对照表": 主窗.显示对照表,
            "制表宽": 主窗.制表宽,
            "自动高亮": getattr(主窗, "自动高亮", True),
            "运行前清空": getattr(主窗, "运行前清空", True),
            "项目目录": 主窗.项目目录,
        }
        self._建界面()
        self._切分类("外观")
        self._居中()
        # Esc 也必须走 取消()：换主题/改字号是当场预览的，直接 destroy()
        # 会把预览值留在主窗，而且不写回磁盘，用户看到的和下次启动的不一致。
        self.bind("<Escape>", lambda e: self.取消())
        self.协议()

    # —— 结构 ——

    def 协议(self):
        self.protocol("WM_DELETE_WINDOW", self.取消)

    def 销毁(self):
        """清理内部菜单等资源后销毁，避免留下 Tcl 命令引用。"""
        try:
            for 子 in self.winfo_children():
                try:
                    子.destroy()
                except Exception:
                    pass
        finally:
            try:
                super().destroy()
            except Exception:
                pass

    def _居中(self):
        self.update_idletasks()
        宽 = self.winfo_width()
        高 = self.winfo_height()
        根 = self.主窗.根
        x = 根.winfo_rootx() + (根.winfo_width() - 宽) // 2
        y = 根.winfo_rooty() + (根.winfo_height() - 高) // 2
        self.geometry("+%d+%d" % (max(0, x), max(0, y)))

    def _建界面(self):
        主题 = self.主题
        主体 = tk.Frame(self, bg=主题["窗口"])
        主体.pack(fill="both", expand=True)

        # 左侧分类
        左 = tk.Frame(主体, bg=主题["面板2"], width=132)
        左.pack(side="left", fill="y")
        左.pack_propagate(False)
        tk.Label(
            左,
            text="设置",
            bg=主题["面板2"],
            fg=主题["文本"],
            font=("Microsoft YaHei UI", 12, "bold"),
            anchor="w",
            padx=14,
            pady=14,
        ).pack(fill="x")

        self.分类按钮 = {}
        for 名 in self.分类集:
            钮 = tk.Label(
                左,
                text="   " + 名,
                bg=主题["面板2"],
                fg=主题["次要文本"],
                font=界面字体,
                anchor="w",
                padx=10,
                pady=8,
                cursor="hand2",
            )
            钮.pack(fill="x")
            钮.bind("<Button-1>", lambda e, n=名: self._切分类(n))
            self.分类按钮[名] = 钮

        # 右侧内容区
        右 = tk.Frame(主体, bg=主题["窗口"], width=380)
        右.pack(side="left", fill="both", expand=True)
        self.内容 = tk.Frame(右, bg=主题["窗口"])
        self.内容.pack(fill="both", expand=True, padx=20, pady=16)

        # 底部按钮
        底 = tk.Frame(self, bg=主题["面板"])
        底.pack(fill="x", side="bottom")
        tk.Frame(底, bg=主题["边框"], height=1).pack(fill="x", side="top")
        行 = tk.Frame(底, bg=主题["面板"])
        行.pack(fill="x", padx=14, pady=10)

        for 文本, 命令 in (("取消", self.取消), ("应用", self.应用), ("确定", self.确定)):
            钮 = tk.Button(
                行,
                text=文本,
                command=命令,
                bg=主题["按钮"] if 文本 != "确定" else 主题["强调"],
                fg=主题["文本"] if 文本 != "确定" else "#ffffff",
                activebackground=主题["按钮热"],
                activeforeground=主题["文本"] if 文本 != "确定" else "#ffffff",
                relief="flat",
                bd=0,
                padx=18,
                pady=5,
                font=界面字体,
                cursor="hand2",
            )
            钮.pack(side="right", padx=5)
            if 文本 == "确定":
                self.确定钮 = 钮

    def _切分类(self, 名):
        主题 = self.主题
        for 键, 钮 in self.分类按钮.items():
            选中 = 键 == 名
            钮.configure(
                bg=主题["面板"] if 选中 else 主题["面板2"],
                fg=主题["文本"] if 选中 else 主题["次要文本"],
            )
        for 子 in self.内容.winfo_children():
            子.destroy()
        # 页面重建后旧控件已销毁；取消时若还拿着它写回路径框会 TclError。
        self.路 = None
        getattr(self, "_页" + 名)()

    # —— 各分类页面 ——

    def _标题(self, 文本, 说明=""):
        主题 = self.主题
        tk.Label(
            self.内容,
            text=文本,
            bg=主题["窗口"],
            fg=主题["文本"],
            font=("Microsoft YaHei UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x")
        if 说明:
            tk.Label(
                self.内容,
                text=说明,
                bg=主题["窗口"],
                fg=主题["次要文本"],
                font=界面字体,
                anchor="w",
                justify="left",
                wraplength=340,
            ).pack(fill="x", pady=(2, 12))
        else:
            tk.Frame(self.内容, bg=主题["窗口"], height=10).pack(fill="x")

    def _分组(self, 文本):
        主题 = self.主题
        tk.Label(
            self.内容,
            text=文本,
            bg=主题["窗口"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(10, 4))

    def _勾选(self, 文本, 键, 说明=None):
        """自绘勾选框：原生 Checkbutton 在高 DPI 下太小且配色跟随系统。"""
        主题 = self.主题
        变量 = tk.BooleanVar(value=bool(self.值[键]))
        self._变量[键] = 变量
        行 = tk.Frame(self.内容, bg=主题["窗口"])
        行.pack(fill="x", pady=2)
        方 = tk.Canvas(
            行, width=16, height=16, bg=主题["窗口"], highlightthickness=0, bd=0, cursor="hand2"
        )
        方.pack(side="left")
        标 = tk.Label(
            行,
            text=文本,
            bg=主题["窗口"],
            fg=主题["文本"],
            font=界面字体,
            anchor="w",
            cursor="hand2",
        )
        标.pack(side="left", padx=(7, 0))

        def 重画():
            方.delete("all")
            圆角矩形(
                方, 1, 1, 15, 15, 4,
                fill=主题["强调"] if 变量.get() else 主题["面板2"],
                outline=主题["边框"] if not 变量.get() else 主题["强调"],
            )
            if 变量.get():
                方.create_line(4, 8, 7, 11, 12, 5, fill="#ffffff", width=2)

        def 切换(_e=None):
            变量.set(not 变量.get())
            # 每切一次分类，_切分类 会 destroy 整页控件、_页* 又把 _变量 清空。
            # 若只改 BooleanVar 不落到 self.值，用户在「外观」关了行号、
            # 切到「编辑器」再点确定，那一项就悄悄丢了（应用只收当前页变量）。
            self.值[键] = bool(变量.get())
            重画()

        方.bind("<Button-1>", 切换)
        标.bind("<Button-1>", 切换)
        重画()
        if 说明:
            tk.Label(
                self.内容,
                text="    " + 说明,
                bg=主题["窗口"],
                fg=主题["次要文本"],
                font=("Microsoft YaHei UI", 8),
                anchor="w",
            ).pack(fill="x")

    def _页外观(self):
        主题 = self.主题
        self._变量 = {}
        self._标题("外观", "主题与界面元素。改动立即在预览中生效。")

        self._分组("配色")
        行 = tk.Frame(self.内容, bg=主题["窗口"])
        行.pack(fill="x", pady=2)
        for 名, 色 in (("深色", "#1e1f22"), ("浅色", "#ffffff")):
            卡 = tk.Frame(
                行,
                bg=主题["强调"] if self.值["主题"] == 名 else 主题["边框"],
                padx=2,
                pady=2,
            )
            卡.pack(side="left", padx=(0, 8))
            内 = tk.Frame(卡, bg=色, width=84, height=52)
            内.pack()
            内.pack_propagate(False)
            tk.Label(
                内,
                text=名,
                bg=色,
                fg="#dfe1e5" if 名 == "深色" else "#1f2329",
                font=界面字体,
            ).pack(expand=True)
            内.bind("<Button-1>", lambda e, n=名: self._选主题(n))
            self.值["_主题卡_" + 名] = 卡

        self._分组("字号")
        字号行 = tk.Frame(self.内容, bg=主题["窗口"])
        字号行.pack(fill="x", pady=2)

        def 步进(差):
            n = max(核工坊.字号最小, min(核工坊.字号最大, self.值["字号"] + 差))
            if n != self.值["字号"]:
                self.值["字号"] = n
                self.字号标.configure(text="%d pt" % n)
                self.主窗.改字号(n - self.主窗.字号, 存配置=False)

        for 字, 差, 提示 in (("−", -1, "减小"), ("＋", 1, "增大")):
            钮 = tk.Label(
                字号行,
                text=字,
                bg=主题["按钮"],
                fg=主题["文本"],
                font=("Microsoft YaHei UI", 11, "bold"),
                width=3,
                pady=3,
                cursor="hand2",
            )
            钮.pack(side="left" if 差 < 0 else "right", padx=0)
            钮.bind("<Button-1>", lambda e, d=差: 步进(d))
        self.字号标 = tk.Label(
            字号行,
            text="%d pt" % self.值["字号"],
            bg=主题["窗口"],
            fg=主题["文本"],
            font=界面字体,
        )
        self.字号标.pack(side="left", expand=True)
        tk.Label(
            self.内容,
            text="    编辑器与输出窗口的等宽字号",
            bg=主题["窗口"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 8),
            anchor="w",
        ).pack(fill="x")

        self._分组("界面元素")
        self._勾选("显示行号", "行号")
        self._勾选("显示缩进参考线", "缩进线", "在缩进处画淡竖线，便于看清层级")
        self._勾选("显示项目侧栏", "项目树")
        self._勾选("显示语法对照表", "对照表", "右侧常驻的中英文对照")

    def _选主题(self, 名):
        self.值["主题"] = 名
        self.主窗.换主题(名)
        self.主题 = self.主窗.主题
        self._重建()

    def _页编辑器(self):
        主题 = self.主题
        self._变量 = {}
        self._标题("编辑器", "缩进与编辑行为。")

        self._分组("缩进")
        行 = tk.Frame(self.内容, bg=主题["窗口"])
        行.pack(fill="x", pady=2)
        tk.Label(
            行, text="每级缩进空格数", bg=主题["窗口"], fg=主题["文本"], font=界面字体
        ).pack(side="left")
        # 自绘下拉：原生 Combobox 在高 DPI 下是白底，与深色主题不搭
        self.缩进值标 = tk.Label(
            行,
            text="%d 空格" % self.值["制表宽"],
            bg=主题["面板2"],
            fg=主题["文本"],
            font=界面字体,
            padx=10,
            pady=3,
            cursor="hand2",
        )
        self.缩进值标.pack(side="right")
        菜单 = tk.Menu(self.内容, tearoff=0, bg=主题["面板"], fg=主题["文本"], font=界面字体)

        def 选(值):
            self.值["制表宽"] = int(值)
            self.缩进值标.configure(text="%s 空格" % 值)

        for 值 in ("2", "3", "4", "8"):
            菜单.add_command(label="%s 空格" % 值, command=lambda v=值: 选(v))
        # 配置里可能存着 1/5/7 这类不常见但合法的宽度（范围 1–16）。
        # 菜单里没有当前值时，用户打开下拉只能改掉它，没法再选回来。
        当前宽 = str(self.值["制表宽"])
        if 当前宽 not in ("2", "3", "4", "8"):
            菜单.insert_command(
                "end", label="%s 空格（当前）" % 当前宽,
                command=lambda v=当前宽: 选(v),
            )

        def 弹出(_e=None):
            try:
                菜单.tk_popup(
                    self.缩进值标.winfo_rootx(),
                    self.缩进值标.winfo_rooty() + self.缩进值标.winfo_height(),
                )
            finally:
                菜单.grab_release()

        self.缩进值标.bind("<Button-1>", 弹出)

        self._分组("行为")
        self._勾选("输入时自动语法高亮", "自动高亮")
        self._勾选("运行前清空输出窗口", "运行前清空")

    def _页运行(self):
        主题 = self.主题
        self._变量 = {}
        self._标题("运行", "项目位置与运行环境。")

        self._分组("项目目录")
        框 = tk.Frame(self.内容, bg=主题["窗口"])
        框.pack(fill="x")
        路 = tk.Entry(
            框,
            bg=主题["面板2"],
            fg=主题["文本"],
            insertbackground=主题["光标"],
            relief="flat",
            font=界面字体,
        )
        路.insert(0, self.值["项目目录"] or "")
        路.configure(state="readonly", readonlybackground=主题["面板2"])
        路.pack(side="left", fill="x", expand=True, ipady=4)
        self.路 = 路
        tk.Button(
            框,
            text="更改…",
            command=self._选目录,
            bg=主题["按钮"],
            fg=主题["文本"],
            relief="flat",
            bd=0,
            padx=10,
            font=界面字体,
        ).pack(side="left", padx=(6, 0))

        self._分组("解释器")
        import 核 as 内核

        tk.Label(
            self.内容,
            text="%s %s · Python %s" % (内核.程序名, 内核.版本, sys.version.split()[0]),
            bg=主题["窗口"],
            fg=主题["次要文本"],
            font=界面字体,
            anchor="w",
        ).pack(fill="x")

    def _选目录(self):
        from tkinter import filedialog

        # 项目目录被删/U 盘拔掉后，别把文件对话框的 initialdir 指向一个
        # 不存在的路径（对话框会停在那儿或直接退回进程 cwd）。
        起点 = self.值["项目目录"]
        if not os.path.isdir(起点 or ""):
            起点 = os.path.expanduser("~")
        目录 = filedialog.askdirectory(
            parent=self, title="选择项目文件夹", initialdir=起点
        )
        if 目录:
            self.值["项目目录"] = os.path.normpath(目录)
            self._切分类("运行")

    def _页关于(self):
        主题 = self.主题
        self._变量 = {}
        self._标题("关于", "")

        import 核 as 内核

        框 = tk.Frame(self.内容, bg=主题["窗口"])
        框.pack(fill="x", pady=(4, 0))
        tk.Label(
            框,
            text="核语言 %s" % 内核.版本,
            bg=主题["窗口"],
            fg=主题["文本"],
            font=("Microsoft YaHei UI", 13, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            框,
            text="用中文写程序 · 源文件后缀 %s" % 内核.扩展名,
            bg=主题["窗口"],
            fg=主题["次要文本"],
            font=界面字体,
            anchor="w",
        ).pack(fill="x", pady=(2, 12))

        for 名, 值 in (
            ("关键字", len(内核.关键词表)),
            ("内置函数", len(内核.函数表)),
            ("方法", len(内核.方法表)),
            ("关键字参数", len(内核.参数表)),
        ):
            行 = tk.Frame(self.内容, bg=主题["窗口"])
            行.pack(fill="x", pady=1)
            tk.Label(
                行, text=名, bg=主题["窗口"], fg=主题["次要文本"], font=界面字体, anchor="w", width=12
            ).pack(side="left")
            tk.Label(
                行, text=str(值), bg=主题["窗口"], fg=主题["文本"], font=界面字体, anchor="w"
            ).pack(side="left")

        # 构建信息：用来区分手上跑的是哪一份产物（源码版还是某个 exe）
        import time as 时间

        打包 = bool(getattr(sys, "frozen", False))
        目标 = sys.executable if 打包 else 核工坊.__file__
        try:
            构建 = 时间.strftime(
                "%Y-%m-%d %H:%M", 时间.localtime(os.path.getmtime(目标))
            )
        except OSError:
            构建 = "未知"
        方式 = "打包 exe" if 打包 else "源码"
        tk.Label(
            self.内容,
            text="构建信息",
            bg=主题["窗口"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(14, 2))
        for 名, 值 in (("运行方式", 方式), ("构建时间", 构建), ("界面版本", 内核.版本)):
            行 = tk.Frame(self.内容, bg=主题["窗口"])
            行.pack(fill="x", pady=1)
            tk.Label(
                行, text=名, bg=主题["窗口"], fg=主题["次要文本"], font=界面字体, anchor="w", width=12
            ).pack(side="left")
            tk.Label(
                行, text=值, bg=主题["窗口"], fg=主题["文本"], font=界面字体, anchor="w"
            ).pack(side="left")

        发布链接 = tk.Label(
            self.内容,
            text="查看最新版本与下载 → github.com/xiaohetaoo/he-language/releases",
            bg=主题["窗口"],
            fg=主题["强调"],
            font=("Microsoft YaHei UI", 9),
            anchor="w",
            cursor="hand2",
        )
        发布链接.pack(fill="x", pady=(14, 0))
        发布链接.bind("<Button-1>", lambda e: self._打开发布页())

        tk.Label(
            self.内容,
            text="\n帮助 → 版本历史 可查看每个已归档版本。",
            bg=主题["窗口"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 8),
            anchor="w",
            justify="left",
        ).pack(fill="x", pady=(8, 0))

    def _打开发布页(self):
        """打开 GitHub 发布页，方便查看有没有新版本。"""
        地址 = "https://github.com/xiaohetaoo/he-language/releases"
        try:
            if os.name == "nt":
                os.startfile(地址)
            else:
                import webbrowser

                webbrowser.open(地址)
        except Exception:  # noqa: BLE001
            try:
                self.clipboard_clear()
                self.clipboard_append(地址)
                self.主窗.状态("打不开浏览器，链接已复制到剪贴板")
            except Exception:  # noqa: BLE001
                pass

    def _重建(self):
        self.主题 = self.主窗.主题
        主题 = self.主题
        self.configure(bg=主题["窗口"])
        for 子 in self.winfo_children():
            子.destroy()
        self._建界面()
        self._切分类("外观")

    # —— 提交 ——

    def _收集(self):
        for 键, 变量 in getattr(self, "_变量", {}).items():
            self.值[键] = bool(变量.get())

    def 应用(self):
        self._收集()
        主窗 = self.主窗
        # 主题与字号在交互时已即时生效，这里同步其余项
        if self.值["行号"] != 主窗.显示行号:
            主窗.行号变量.set(self.值["行号"])
            主窗.切换行号()
        if self.值["缩进线"] != 主窗.显示缩进线:
            主窗.缩进线变量.set(self.值["缩进线"])
            主窗.切换缩进线()
        if self.值["项目树"] != 主窗.显示项目树:
            主窗.项目变量.set(self.值["项目树"])
            主窗.切换项目树()
        if self.值["对照表"] != 主窗.显示对照表:
            主窗.对照变量.set(self.值["对照表"])
            主窗.切换对照表()
        主窗.制表宽 = max(1, min(16, int(self.值["制表宽"])))
        # 只改主窗属性不够：每个编辑器的 Text 控件在创建时就把 tabs 定成了
        # 「制表宽×字宽」像素，不改它的话设置里选了 8 空格，编辑区还是按 4
        # 显示，直到重启才生效。缩进参考线也要按新宽度重画。
        for 文档 in 主窗.文档集:
            try:
                文档.文本.configure(tabs=("%d" % (主窗.制表宽 * 主窗.字宽,)))
                文档.画缩进参考线(主窗.显示缩进线, 主窗.制表宽, 主窗.主题)
            except Exception:  # noqa: BLE001
                pass
        主窗.设自动高亮(bool(self.值["自动高亮"]))
        主窗.运行前清空 = bool(self.值["运行前清空"])
        if self.值["项目目录"] and self.值["项目目录"] != 主窗.项目目录:
            主窗.项目目录 = self.值["项目目录"]
            主窗._装载项目树(主窗.项目目录)
            # _装载项目树 只改「本次会话」的目录（拖放用它就是为了不落盘）；
            # 用户在这里主动选的项目是长期选择，必须同步持久值，否则
            # 下面 存配置() 仍写旧目录，下次启动又弹回去。
            主窗._持久项目目录 = 主窗.项目目录
            # 装载项目树只负责填内容，不再强行改变显隐；这里按设置值
            # 再校正一次，覆盖「切换项目树」和换目录同时发生的情况。
            if bool(主窗.显示项目树) != bool(self.值["项目树"]):
                主窗.项目变量.set(bool(self.值["项目树"]))
                主窗.切换项目树()
        主窗.存配置()
        主窗.状态("设置已应用")
        # 「应用」不关窗口，用户可能接着改；之后按 Esc/取消 只该撤销
        # 应用之后那一小段，不能把刚提交的设置整体退回去。把基线推到当前值。
        self._记基线()
        self.结果 = True

    def _记基线(self):
        """把「此刻已提交的全部界面状态」记成撤销基线。

        只记主题/字号是不够的：用户在这里选了新的项目文件夹，
        按「应用」会立刻把项目树切过去；如果随后按「取消」，旧实现只还原
        主题/字号，项目目录（以及行号、缩进线、制表宽等）都留了下来，
        再被 存配置() 写进磁盘 —— 「取消」反而把设置改了。
        """
        self.原始 = {
            "主题": self.主窗.主题["名"],
            "字号": self.主窗.字号,
            "制表宽": self.主窗.制表宽,
            "行号": bool(self.主窗.显示行号),
            "缩进线": bool(self.主窗.显示缩进线),
            "项目树": bool(self.主窗.显示项目树),
            "对照表": bool(self.主窗.显示对照表),
            "自动高亮": bool(self.主窗.自动高亮),
            "运行前清空": bool(self.主窗.运行前清空),
            "项目目录": self.主窗.项目目录,
        }

    def 确定(self):
        self.应用()
        self.结果 = True
        # 走 销毁() 而不是直接 destroy()：它会把自绘下拉的 Tk 菜单等
        # 子控件先拆掉再销毁窗口，少留 Tcl 命令引用（见 销毁 的注释）。
        self.销毁()

    def 取消(self):
        """还原到最近一次「应用」时的主题/字号（没应用过就还原到打开时）。"""
        主窗 = self.主窗
        if self.主题["名"] != self.原始["主题"]:
            主窗.换主题(self.原始["主题"])
            self.主题 = 主窗.主题
        差 = self.原始["字号"] - 主窗.字号
        if 差:
            主窗.改字号(差, 存配置=False)
        if 主窗.制表宽 != self.原始["制表宽"]:
            主窗.制表宽 = max(1, min(16, int(self.原始["制表宽"])))
            for 文档 in 主窗.文档集:
                try:
                    文档.文本.configure(tabs=("%d" % (主窗.制表宽 * 主窗.字宽,)))
                    文档.画缩进参考线(主窗.显示缩进线, 主窗.制表宽, 主窗.主题)
                except Exception:  # noqa: BLE001
                    pass
        for 键, 变量名, 切换 in (
            ("行号", "行号变量", "切换行号"),
            ("缩进线", "缩进线变量", "切换缩进线"),
            ("项目树", "项目变量", "切换项目树"),
            ("对照表", "对照变量", "切换对照表"),
        ):
            if bool(getattr(主窗, "显示" + 键)) != self.原始[键]:
                getattr(主窗, 变量名).set(self.原始[键])
                getattr(主窗, 切换)()
        if bool(主窗.自动高亮) != self.原始["自动高亮"]:
            主窗.设自动高亮(self.原始["自动高亮"])
        主窗.运行前清空 = bool(self.原始["运行前清空"])
        if self.原始["项目目录"] and 主窗.项目目录 != self.原始["项目目录"]:
            主窗.项目目录 = self.原始["项目目录"]
            主窗._持久项目目录 = 主窗.项目目录
            主窗._装载项目树(主窗.项目目录)
            # 取消之后，设置窗口里的路径框也要回到旧值；虽然马上就关窗，
            # 但用户如果按住 Esc 前瞥一眼，看到的应该是真实当前值。
            路 = getattr(self, "路", None)
            if 路 is not None:
                路.configure(state="normal")
                路.delete(0, "end")
                路.insert(0, 主窗.项目目录)
                路.configure(state="readonly")
            # 装载只填内容、不改显隐；如果用户原来的状态是隐藏，
            # 取消时按基线再校正一次（防止别处顺带把树打开）。
            if bool(主窗.显示项目树) != self.原始["项目树"]:
                主窗.项目变量.set(self.原始["项目树"])
                主窗.切换项目树()
        # 取消也必须把还原后的状态落盘：上面 换主题() 会顺手 存配置()，
        # 如果它发生在字号还原之前，磁盘上留下的是「旧主题 + 新字号」，
        # 与用户看到的「全部还原」不一致。
        主窗.存配置()
        # 结果 不在这里置 False：用户可能先按过「应用」（已写盘），
        # 再按 Esc/取消；那部分提交过的东西不能算没保存。
        self.销毁()
