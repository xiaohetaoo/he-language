# -*- coding: utf-8 -*-
"""依赖与类型边界回归：分层导入方向、纯逻辑隔离、mypy 覆盖清单。

不导入 Qt，可在 `--快` 纯逻辑集合里直接跑；所有判断基于 AST 与配置文件。
"""

import ast
import configparser
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

import 文件清单  # noqa: E402
import 质量配置  # noqa: E402
from 测试工具 import 检查器  # noqa: E402

验 = 检查器("依赖与类型边界")
旧版名 = {名[:-3] for 名 in 文件清单.tkinter旧版}
界面图形库 = {"PySide6", "PyQt5", "PyQt6", "tkinter", "_tkinter"}
Tk界面旧版 = {"核工坊", "设置窗口", "拖放", "圆角"}


def _读(名):
    with open(os.path.join(根目录, 名), encoding="utf-8") as f:
        return f.read()


def _导入模块(源码, 仅顶层=False):
    树 = ast.parse(源码)
    节点们 = 树.body if 仅顶层 else list(ast.walk(树))
    结果 = set()
    for 节点 in 节点们:
        if isinstance(节点, ast.Import):
            for 别名 in 节点.names:
                结果.add(别名.name.split(".")[0])
        elif isinstance(节点, ast.ImportFrom):
            if 节点.level == 0 and 节点.module:
                结果.add(节点.module.split(".")[0])
    return 结果


核心 = list(文件清单.核心代码)
全部生产 = 核心 + list(文件清单.启动器模板)
导入表 = {名: _导入模块(_读(名)) for 名 in 全部生产}
顶层导入表 = {名: _导入模块(_读(名), 仅顶层=True) for 名 in 全部生产}

# 计算传递依赖界面图形库的本地模块集合（只沿顶层导入；函数内延迟导入
# 例如 核命令行 的 Qt/旧版兜底与 大纲 的兼容树视图不算启动依赖）
界面闭包 = {名 for 名, 依赖 in 顶层导入表.items() if 依赖 & 界面图形库}
变了 = True
while 变了:
    变了 = False
    for 名, 依赖 in 顶层导入表.items():
        if 名 in 界面闭包:
            continue
        直接 = {x + ".py" for x in 依赖 if os.path.isfile(os.path.join(根目录, x + ".py"))}
        if 直接 & 界面闭包:
            界面闭包.add(名)
            变了 = True

验.检(not (set(质量配置.纯逻辑模块) & 界面闭包),
      "纯逻辑模块（含顶层传递依赖）不导入 PySide6/PyQt/tkinter",
      sorted(set(质量配置.纯逻辑模块) & 界面闭包))
验.检("界面核心.py" not in 界面闭包, "界面核心.py 保持无 Qt/Tk 依赖")
验.检("工坊关闭.py" not in 界面闭包, "工坊关闭.py 只依赖协议不导入 Qt/Tk")
验.检("核文件.py" not in 界面闭包,
      "核文件.py 保持纯标准库实现")

# 顶层导入方向：除 核命令行 的旧版兜底外，生产模块不得在顶层加载 Tk 旧版
顶层违规 = []
懒加载旧版 = []
for 名 in 全部生产:
    顶层 = 顶层导入表[名]
    顶层命中 = sorted(顶层 & Tk界面旧版)
    if 顶层命中:
        顶层违规.append((名, 顶层命中))
    全部命中 = sorted(导入表[名] & Tk界面旧版)
    if 全部命中 and 名 not in ("核命令行.py", "启动器.py"):
        懒加载旧版.append((名, 全部命中))
验.检(not 顶层违规, "生产模块顶层不导入冻结的 Tk 旧版模块", 顶层违规)
验.检(not 懒加载旧版, "只有 核命令行/启动器 保留旧界面延迟导入入口", 懒加载旧版)
核命令行源码 = _读("核命令行.py")
旧入口 = [n for n in ast.walk(ast.parse(核命令行源码))
         if isinstance(n, ast.FunctionDef) and n.name == "_开旧工坊"]
验.检(bool(旧入口) and "核工坊" in (_导入模块(ast.get_source_segment(
    核命令行源码, 旧入口[0]) or "")), "核命令行.py 的旧版入口是函数内延迟导入")
验.检(all(名 not in 界面闭包 for 名 in (
    "核.py", "核词法.py", "核转译.py", "核绑定.py", "核运行.py",
    "核对照表.py", "核诊断.py", "静态检查.py", "语法扫描.py")),
    "内核与静态检查/语法扫描层不依赖界面图形库")

# 底层模块不能反向依赖 核.py
for 名 in ("核文件.py", "核对照表.py", "核诊断.py", "未定义清单.py"):
    验.检("核" not in _导入模块(_读(名)),
          "%s 不反向导入 核.py" % 名)
验.检("核工坊Qt" not in _导入模块(_读("设置窗口Qt.py")),
      "设置窗口Qt.py 不反向导入主窗 核工坊Qt.py")

# mypy 覆盖清单与豁免表
解析 = configparser.ConfigParser()
解析.read(os.path.join(根目录, "mypy.ini"), encoding="utf-8")
配置清单 = [
    项.strip() for 项 in 解析.get("mypy", "files", fallback="").replace(",", "\n").splitlines()
    if 项.strip()
]
期望清单 = list(质量配置.类型检查模块)
验.检(set(配置清单) == set(期望清单) and len(配置清单) == len(期望清单),
      "mypy.ini 的 files 与 质量配置.类型检查模块 完全一致",
      (len(配置清单), len(期望清单)))
验.检(set(全部生产) <= set(配置清单),
      "所有非冻结生产模块都纳入 mypy 检查", sorted(set(全部生产) - set(配置清单)))
验.检(not (set(配置清单) & set(文件清单.tkinter旧版)),
      "冻结的 Tk 旧版模块不混入 mypy 检查清单")
验.检(not (set(质量配置.纯逻辑模块) & set(质量配置.界面类型豁免)),
      "纯逻辑模块不享受任何 mypy 错误码豁免")
验.检(set(质量配置.界面类型豁免) <= set(全部生产),
      "mypy 豁免表只包含真实生产模块")

实际豁免 = {}
for 节名 in 解析.sections():
    if not 节名.startswith("mypy-"):
        continue
    错误码 = tuple(
        x.strip() for x in 解析[节名].get("disable_error_code", "").split(",")
        if x.strip()
    )
    if 错误码:
        实际豁免[节名[len("mypy-"):] + ".py"] = 错误码
期望豁免 = {k: tuple(v) for k, v in 质量配置.界面类型豁免.items()}
验.检(实际豁免 == 期望豁免,
      "mypy.ini 的按模块错误码豁免与质量配置逐项一致",
      (sorted(实际豁免), sorted(期望豁免)))

# 纯标准库底座：这些模块不应引用第三方库（mypy 配置开启 ignore_missing_imports）
第三方 = {"PySide6", "PyQt5", "PyQt6", "numpy", "PIL", "requests", "yaml"}
for 名 in ("核文件.py", "核词法.py", "核转译.py", "核对照表.py", "异常边界.py",
          "错误记录.py", "语法扫描.py"):
    验.检(not (_导入模块(_读(名)) & 第三方),
          "%s 只依赖标准库与本地模块" % 名)

raise SystemExit(验.结束())