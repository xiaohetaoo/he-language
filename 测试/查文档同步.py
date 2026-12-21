# -*- coding: utf-8 -*-
"""文档与快捷键单一数据源校验（纯逻辑，不依赖 Qt）。

检查：相对链接与锚点、版本落点一致、生成文档同步、快捷键表与菜单/绑定
不各写一份、测试脚本登记、目录说明完整。
"""

import ast
import os
import re
import sys
from urllib.parse import unquote

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

import 快捷键表  # noqa: E402
import 生成文档  # noqa: E402


def _读(路径):
    try:
        with open(路径, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _麻点(标题):
    """近似 GitHub 锚点：小写、空格转连字符、去掉常见标点。"""
    文 = 标题.strip().lower()
    文 = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", 文)
    return re.sub(r"\s+", "-", 文)


def _标题锚点(文本):
    锚点 = set()
    for 行 in 文本.splitlines():
        m = re.match(r"^#{1,6}\s+(.+?)\s*$", 行)
        if m:
            锚点.add(_麻点(m.group(1)))
    return 锚点


def 查链接():
    问题 = []
    文档们 = ["README.md", "说明.md", "架构说明.md", "对照表.md",
              "发布检查清单.md", "项目状态.md"]
    if os.path.isdir(生成文档.文档目录):
        文档们 += ["docs/" + 名 for 名 in sorted(os.listdir(生成文档.文档目录))
                  if 名.endswith(".md")]
    缓存 = {}
    for 相对 in 文档们:
        路径 = os.path.join(根目录, 相对)
        if not os.path.isfile(路径):
            continue
        文本 = _读(路径)
        文本 = re.sub(r"```.*?```", "", 文本, flags=re.S)
        缓存[相对] = _标题锚点(文本)
    链接式 = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
    for 相对 in 文档们:
        路径 = os.path.join(根目录, 相对)
        if not os.path.isfile(路径):
            continue
        文本 = re.sub(r"```.*?```", "", _读(路径), flags=re.S)
        for m in 链接式.finditer(文本):
            目标 = m.group(1).strip()
            if 目标.startswith(("http://", "https://", "mailto:", "#")):
                if 目标.startswith("#"):
                    锚 = unquote(目标[1:])
                    if 锚.lower() not in 缓存.get(相对, set()):
                        问题.append("%s 锚点不存在：#%s" % (相对, 锚))
                continue
            路径部, _, 锚部 = 目标.partition("#")
            路径部 = unquote(路径部)
            if not 路径部:
                continue
            目标路径 = os.path.normpath(os.path.join(os.path.dirname(路径), 路径部))
            if not os.path.exists(目标路径):
                问题.append("%s 相对链接指向不存在：%s" % (相对, 目标))
                continue
            if 锚部 and 目标路径.endswith(".md"):
                键 = os.path.relpath(目标路径, 根目录).replace(os.sep, "/")
                if 键 not in 缓存:
                    缓存[键] = _标题锚点(_读(目标路径))
                if unquote(锚部).lower() not in 缓存[键]:
                    问题.append("%s 锚点在目标文档不存在：%s" % (相对, 目标))
    return 问题


def _当前版本():
    m = re.search(r'^\s*版本\s*=\s*"([^"]+)"', _读(os.path.join(根目录, "核.py")), re.M)
    return m.group(1) if m else ""


def 查版本():
    问题 = []
    版本 = _当前版本()
    if not 版本:
        return ["核.py 中找不到版本号"]
    检查项 = [
        ("项目状态.md", "当前版本：%s" % 版本, "项目状态.md 标注当前版本"),
        ("版本记录.md", "| %s |" % 版本, "版本记录.md 版本列表"),
        ("版本记录.md", "## %s 发布说明" % 版本, "版本记录.md 发布说明"),
        ("README.md", "**%s**" % 版本, "README.md 更新历史"),
        ("版本/说明.md", "v%s" % 版本, "版本/说明.md 当前快照"),
    ]
    for 文件, 片段, 说明 in 检查项:
        文本 = _读(os.path.join(根目录, 文件))
        if 片段 not in 文本:
            问题.append("%s 缺少当前版本落点：%s" % (说明, 文件))
    更新 = _读(os.path.join(根目录, "更新历史.md"))
    if 更新 and not re.search(r"^## \d{4}-\d{2}-\d{2}（%s：" % re.escape(版本),
                            更新, re.M):
        问题.append("更新历史.md 顶部没有当前版本 %s 的记录" % 版本)
    return 问题


def _函数内常量(路径, 函数名):
    树 = ast.parse(_读(路径))
    常量集 = set()
    for 节点 in ast.walk(树):
        if isinstance(节点, ast.FunctionDef) and 节点.name == 函数名:
            for 子 in ast.walk(节点):
                if isinstance(子, ast.Constant) and isinstance(子.value, str):
                    常量集.add(子.value)
    return 常量集


def 查快捷键():
    问题 = []
    键们 = [项.键 for 项 in 快捷键表.全部]
    if len(键们) != len(set(键们)):
        问题.append("快捷键表.py 存在重复按键")
    菜单源 = _读(os.path.join(根目录, "工坊菜单.py"))
    if "快捷键表.取键" not in 菜单源 or "快捷键表.全部" in 菜单源:
        问题.append("工坊菜单.py 未通过 快捷键表.取键 取快捷键")
    所有菜单函数常量 = set()
    for 名 in ("_建文件菜单", "_建编辑菜单", "_建代码菜单", "_建运行菜单",
              "_建视图菜单", "_建帮助菜单", "建主菜单"):
        所有菜单函数常量 |= _函数内常量(os.path.join(根目录, "工坊菜单.py"), 名)
    for 键 in 键们:
        if 键 in 所有菜单函数常量:
            问题.append("工坊菜单.py 仍硬编码快捷键：%s" % 键)
    界面常量 = _函数内常量(os.path.join(根目录, "工坊界面.py"), "_绑快捷键")
    for 键 in 键们:
        if 键 in 界面常量:
            问题.append("工坊界面.py _绑快捷键 仍硬编码：%s" % 键)
    界面源 = _读(os.path.join(根目录, "工坊界面.py"))
    if "快捷键表.全部" not in 界面源:
        问题.append("工坊界面.py 未从 快捷键表.全部 派生绑定")
    return 问题


def _跑全部登记():
    路径 = os.path.join(这里, "跑全部.py")
    树 = ast.parse(_读(路径))
    结果 = {}
    for 节点 in 树.body:
        if isinstance(节点, ast.Assign) and len(节点.targets) == 1:
            目标 = 节点.targets[0]
            if isinstance(目标, ast.Name) and 目标.id in (
                    "测试集", "非回归脚本", "快测脚本", "快测界面脚本"):
                try:
                    结果[目标.id] = ast.literal_eval(节点.value)
                except (ValueError, SyntaxError):
                    结果[目标.id] = None
    return 结果


def 查测试登记():
    问题 = []
    登记 = _跑全部登记()
    测试集 = 登记.get("测试集")
    非回归 = 登记.get("非回归脚本")
    if not 测试集 or not 非回归:
        return ["跑全部.py 的测试集/非回归脚本登记无法解析"]
    集脚本 = {项[1] for 项 in 测试集 if isinstance(项, (tuple, list)) and len(项) >= 2}
    非集合 = set(非回归)
    重复 = 集脚本 & 非集合
    for 名 in sorted(重复):
        问题.append("测试脚本同时登记在测试集和非回归脚本：%s" % 名)
    磁盘 = {名 for 名 in os.listdir(这里)
           if 名.endswith(".py") and not 名.startswith("__")}
    漏登 = 磁盘 - 集脚本 - 非集合
    for 名 in sorted(漏登):
        问题.append("测试脚本未登记进 跑全部.py：%s" % 名)
    说明 = _读(os.path.join(这里, "说明.md"))
    for 名 in ("生成文档.py", "查文档同步.py", "查构建清单.py", "查环境自检.py"):
        if 名 not in 说明:
            问题.append("关键脚本未写入 测试/说明.md：%s" % 名)
    for 名 in 集脚本 | 非集合:
        if not os.path.isfile(os.path.join(这里, 名)):
            问题.append("登记了不存在的测试脚本：%s" % 名)
    return 问题


def 查目录说明():
    问题 = []
    跳过 = {".git", ".github", "版本", "build", "dist", "__pycache__"}
    for 名 in sorted(os.listdir(根目录)):
        路径 = os.path.join(根目录, 名)
        if not os.path.isdir(路径) or 名 in 跳过 or 名.startswith("."):
            continue
        if not os.path.isfile(os.path.join(路径, "说明.md")):
            问题.append("目录缺少 说明.md：%s/" % 名)
    return 问题


def 查生成文档():
    return 生成文档.检查()


def 运行检查():
    问题 = []
    for 函数 in (查链接, 查版本, 查快捷键, 查生成文档, 查测试登记, 查目录说明):
        问题.extend(函数())
    return 问题


def 主():
    问题 = 运行检查()
    for 项 in 问题:
        打印 = "  × %s" % 项
        print(打印)
    if not 问题:
        print("文档同步检查通过：链接/锚点、版本落点、快捷键单一来源、生成文档、测试登记、目录说明")
    return 1 if 问题 else 0


if __name__ == "__main__":
    sys.exit(主())