# -*- coding: utf-8 -*-
"""质量门禁共享口径：哪些算纯逻辑模块、阈值是多少。

只放常量与纯函数，不导入 Qt，也不会在导入时扫描文件系统。
"""

from 文件清单 import 核心代码, 启动器模板

#: 纯逻辑模块：沿用 `查维护性` 的口径（不含 Qt/Tk 依赖，可在 CLI 与 --快 测试里直接复用），
#: 并并入 0.6.2 新增的异常边界/关闭协调/工坊公共三个纯函数层模块。
纯逻辑模块 = (
    "作用域.py",
    "大纲.py",
    "工坊公共.py",
    "工坊关闭.py",
    "工坊外部库.py",
    "工坊运行.py",
    "异常边界.py",
    "补全.py",
    "语法扫描.py",
    "错误记录.py",
    "诊断代码.py",
    "静态检查.py",
    "构建信息.py",
    "快捷键表.py",
    "环境自检.py",
    "更新检查.py",
)

#: 冻结的 tkinter 旧版（只做应急兜底，不纳入有效代码口径）。
冻结旧版 = ("核工坊.py", "设置窗口.py", "拖放.py", "圆角.py")

#: mypy 检查目标：全部非冻结核心模块（含 _启动Qt.py）+ 两个启动器模板。
#: 从 文件清单 派生，避免新增模块时在质量配置里漏登记。
类型检查模块 = tuple(
    名 for 名 in (核心代码 + 启动器模板)
    if 名 not in 冻结旧版
)

#: Qt 界面模块的按错误码豁免（mypy.ini 必须与这张表逐项一致，由质量门禁核对）。
#: 原因只有两类：
#:   1. 组合助手通过 _挂载方法 动态挂到主窗，mypy 看不到动态属性（attr-defined/has-type 等）；
#:   2. PySide6 的桩把 Qt 枚举常量与部分动态属性标成缺失（attr-defined 等）。
#: 纯逻辑模块不在此表，必须保持完全严格检查。
界面类型豁免 = {
    "大纲视图.py": ("var-annotated", "attr-defined"),
    "工坊Qt部件.py": ("var-annotated", "attr-defined", "method-assign"),
    "工坊会话.py": ("arg-type",),
    "工坊文档.py": ("attr-defined", "has-type", "arg-type"),
    "工坊界面.py": ("attr-defined", "method-assign"),
    "工坊窗口.py": ("attr-defined", "has-type", "arg-type"),
    "工坊菜单.py": ("attr-defined",),
    "工坊运行控制.py": ("attr-defined", "var-annotated", "assignment",
                    "has-type", "union-attr"),
    "工坊项目树.py": ("attr-defined", "var-annotated"),
    "帮助窗口.py": ("var-annotated", "attr-defined", "method-assign"),
    "快速打开.py": ("var-annotated", "attr-defined"),
    "查找对话框.py": ("attr-defined",),
    "核工坊Qt.py": ("var-annotated", "attr-defined", "arg-type"),
    "版本控制窗口.py": ("attr-defined", "assignment"),
    "编辑器.py": ("attr-defined",),
    "编辑器折叠.py": ("attr-defined", "index", "arg-type"),
    "编辑器绘制.py": ("attr-defined", "has-type", "arg-type", "assignment"),
    "编辑器编辑.py": ("attr-defined",),
    "编辑器补全.py": ("has-type", "attr-defined"),
    "编辑器部件.py": ("attr-defined",),
    "编辑器高亮.py": ("attr-defined", "var-annotated"),
    "设置窗口Qt.py": ("attr-defined", "method-assign", "assignment"),
    "项目查找窗口.py": ("attr-defined", "var-annotated"),
}

#: 结构规模阈值。
文件行数上限 = 1500
函数行数上限 = 120
圈复杂度上限 = 15

#: 覆盖率硬门槛（百分比）。按 0.6.5 实测基线留安全余量逐步抬高，
#: 实测读数见 `测试/说明.md` 与 `架构说明.md`。
纯逻辑语句覆盖率下限 = 98.0
纯逻辑分支覆盖率下限 = 93.0
整体语句覆盖率下限 = 81.0