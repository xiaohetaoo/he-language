# -*- coding: utf-8 -*-
"""启动环境自检（纯逻辑，不依赖 Qt）。

检查 Python、Qt 平台、编码、配置/临时目录权限、字体、项目目录、
git 与可选工具。每项在独立守护线程里执行并设超时，单项卡住不会拖死
启动；结果分成 通过 / 警告 / 失败 / 跳过 四级，由界面在状态栏展示。
"""

from __future__ import annotations

import importlib.metadata
import os
import shutil
import sys
import tempfile
import threading
from typing import Any, Callable, Mapping

from 异常边界 import 可恢复异常

单项超时 = 2.0
最低Python = (3, 12)
级别们 = ("ok", "warn", "fail", "skip")
检查函数 = Callable[[Mapping[str, Any]], tuple[str, str]]


def 项(键: str, 名称: str, 级别: str, 说明: str) -> dict[str, str]:
    """构造一条自检结果。"""
    return {"键": 键, "名称": 名称, "级别": 级别, "说明": 说明}


def _取版本(分发名: str) -> str:
    try:
        return importlib.metadata.version(分发名)
    except (importlib.metadata.PackageNotFoundError, ValueError):
        return ""


def _检查Python(_上下文: Mapping[str, Any]) -> tuple[str, str]:
    当前 = sys.version_info[:3]
    文 = "%d.%d.%d" % 当前
    if 当前 < 最低Python:
        return "fail", "Python %s 低于最低要求 %d.%d" % (
            文, 最低Python[0], 最低Python[1])
    return "ok", "Python %s" % 文


def _检查Qt(上下文: Mapping[str, Any]) -> tuple[str, str]:
    版本 = str(上下文.get("Qt版本") or "").strip()
    if not 版本:
        版本 = _取版本("PySide6-Essentials") or _取版本("PySide6")
    if not 版本:
        return "fail", "未安装 PySide6（Qt 界面无法启动）"
    平台 = 上下文.get("平台插件")
    if 平台 is None:
        return "warn", "PySide6 %s 已安装；当前不是界面进程，未检查平台插件" % 版本
    if not isinstance(平台, str) or not 平台.strip():
        return "fail", "Qt 平台插件没有加载成功"
    return "ok", "PySide6 %s，平台插件 %s" % (版本, 平台.strip())


def _检查编码(_上下文: Mapping[str, Any]) -> tuple[str, str]:
    文件系统 = (sys.getfilesystemencoding() or "").lower().replace("-", "")
    if 文件系统 != "utf8":
        return "fail", "文件系统编码不是 UTF-8（实际 %s）" % (
            sys.getfilesystemencoding() or "未知")
    流 = getattr(sys, "stdout", None)
    输出编码 = getattr(流, "encoding", None) if 流 is not None else None
    if isinstance(输出编码, str) and 输出编码:
        规范 = 输出编码.lower().replace("-", "")
        if 规范 != "utf8":
            return "warn", "控制台输出编码是 %s，中文输出可能乱码" % 输出编码
        return "ok", "文件系统与输出编码均为 UTF-8"
    return "ok", "文件系统编码 UTF-8；无控制台输出（窗口模式正常）"


def _探测可写(目录: str, 创建: bool = False) -> tuple[bool, str]:
    if 创建:
        try:
            os.makedirs(目录, exist_ok=True)
        except OSError as e:
            return False, "无法创建目录：%s" % e
    if not os.path.isdir(目录):
        return False, "不是目录或不存在"
    临时 = ""
    try:
        fd, 临时 = tempfile.mkstemp(prefix=".环境自检_", dir=目录)
        os.close(fd)
        return True, "可写"
    except OSError as e:
        return False, "不可写：%s" % e
    finally:
        if 临时:
            try:
                os.unlink(临时)
            except OSError:
                pass


def _配置目录(上下文: Mapping[str, Any]) -> str:
    指定 = 上下文.get("配置目录")
    if isinstance(指定, str) and 指定.strip():
        return 指定
    覆盖 = os.environ.get("核工坊_配置目录")
    if 覆盖:
        return os.path.abspath(覆盖)
    基 = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(基, "核工坊")


def _检查配置目录(上下文: Mapping[str, Any]) -> tuple[str, str]:
    目录 = _配置目录(上下文)
    好, 说明 = _探测可写(目录, 创建=True)
    if not 好:
        return "fail", "配置目录 %s %s" % (目录, 说明)
    return "ok", "配置目录可写：%s" % 目录


def _检查临时目录(上下文: Mapping[str, Any]) -> tuple[str, str]:
    指定 = 上下文.get("临时目录")
    目录 = 指定 if isinstance(指定, str) and 指定.strip() else tempfile.gettempdir()
    好, 说明 = _探测可写(目录)
    if not 好:
        return "fail", "临时目录 %s %s" % (目录, 说明)
    return "ok", "临时目录可写：%s" % 目录


def _检查字体(上下文: Mapping[str, Any]) -> tuple[str, str]:
    可用 = 上下文.get("字体可用")
    if 可用 is None:
        return "skip", "非界面进程，未检查字体"
    if 可用:
        return "ok", "系统字体列表可用"
    return "warn", "没有读到系统字体，界面文字可能显示异常"


def _检查项目目录(上下文: Mapping[str, Any]) -> tuple[str, str]:
    目录 = 上下文.get("项目目录")
    if not isinstance(目录, str) or not 目录.strip():
        return "skip", "尚未打开项目目录"
    if not os.path.isdir(目录):
        return "warn", "项目目录不存在：%s" % 目录
    if not os.access(目录, os.R_OK | os.W_OK):
        return "warn", "项目目录权限不足（只能读或不能读）：%s" % 目录
    return "ok", "项目目录可读写：%s" % 目录


def _检查Git(上下文: Mapping[str, Any]) -> tuple[str, str]:
    指定 = 上下文.get("git可用")
    if 指定 is None:
        路径 = shutil.which("git")
        可用 = bool(路径)
    else:
        可用 = bool(指定)
        路径 = "git" if 可用 else ""
    if 可用:
        return "ok", "已找到 git%s" % ("：%s" % 路径 if 路径 else "")
    return "warn", "未找到 git；版本控制面板不可用，其余编辑功能正常"


def _检查可选工具(上下文: Mapping[str, Any]) -> tuple[str, str]:
    工具 = 上下文.get("可选工具")
    if 工具 is None:
        工具 = {"PyInstaller": bool(shutil.which("pyinstaller") or _取版本("pyinstaller"))}
    if not isinstance(工具, Mapping) or not 工具:
        return "skip", "未声明可选工具"
    可用 = [名 for 名, 值 in 工具.items() if 值]
    缺失 = [名 for 名, 值 in 工具.items() if not 值]
    if not 缺失:
        return "ok", "可选工具齐全：%s" % "、".join(可用)
    if not 可用:
        return "skip", "可选工具未安装：%s" % "、".join(缺失)
    return "warn", "可选工具缺失：%s" % "、".join(缺失)


默认检查: tuple[tuple[str, str, 检查函数], ...] = (
    ("python", "Python 版本", _检查Python),
    ("qt", "PySide6 / Qt 平台", _检查Qt),
    ("encoding", "UTF-8 编码", _检查编码),
    ("config_dir", "配置目录权限", _检查配置目录),
    ("temp_dir", "临时目录权限", _检查临时目录),
    ("font", "系统字体", _检查字体),
    ("project_dir", "项目目录", _检查项目目录),
    ("git", "git 可用性", _检查Git),
    ("optional", "可选工具", _检查可选工具),
)


def _带超时(键: str, 名称: str, 函数: 检查函数,
            上下文: Mapping[str, Any], 超时: float) -> dict[str, str]:
    结果: list[tuple[str, str]] = []

    def 调用() -> None:
        try:
            结果.append(函数(上下文))
        except 可恢复异常 as e:
            结果.append(("fail", "%s: %s" % (type(e).__name__, e)))

    线程 = threading.Thread(target=调用, name="环境自检-" + 键, daemon=True)
    线程.start()
    线程.join(max(0.01, float(超时)))
    if 线程.is_alive():
        return 项(键, 名称, "fail", "检查超时（超过 %.1f 秒）" % 超时)
    if not 结果:
        return 项(键, 名称, "fail", "检查没有返回结果")
    值 = 结果[0]
    if not isinstance(值, tuple) or len(值) != 2:
        return 项(键, 名称, "fail", "检查返回格式不对：%r" % (值,))
    级别, 说明 = 值
    if 级别 not in 级别们:
        级别, 说明 = "fail", "检查返回了未知级别：%r" % (级别,)
    return 项(键, 名称, 级别, str(说明))


def 运行自检(上下文: Mapping[str, Any] | None = None,
             超时: float = 单项超时,
             检查们: tuple[tuple[str, str, 检查函数], ...] | None = None
             ) -> list[dict[str, str]]:
    """依次执行全部环境检查，返回结果列表（每项含键/名称/级别/说明）。"""
    上 = dict(上下文 or {})
    列表 = 默认检查 if 检查们 is None else 检查们
    return [_带超时(键, 名称, 函数, 上, 超时) for 键, 名称, 函数 in 列表]


def 汇总(结果们: list[dict[str, str]]) -> dict[str, Any]:
    """统计各级别数量并给出总体级别。"""
    计数 = {级: 0 for 级 in 级别们}
    for 项结果 in 结果们:
        级 = 项结果.get("级别")
        if 级 in 计数:
            计数[级] += 1
    if 计数["fail"]:
        总体 = "fail"
    elif 计数["warn"]:
        总体 = "warn"
    else:
        总体 = "ok"
    return {
        "通过": 计数["ok"], "警告": 计数["warn"],
        "失败": 计数["fail"], "跳过": 计数["skip"],
        "总": len(结果们), "级别": 总体,
    }


def 级别文本(级别: str) -> str:
    return {"ok": "通过", "warn": "警告", "fail": "失败", "skip": "跳过"}.get(
        级别, "未知")


def 格式化结果(结果们: list[dict[str, str]]) -> str:
    """拼成 CI 风格的逐行日志。"""
    总 = 汇总(结果们)
    头 = "环境自检：%s（通过 %d / 警告 %d / 失败 %d / 跳过 %d）" % (
        级别文本(总["级别"]), 总["通过"], 总["警告"], 总["失败"], 总["跳过"])
    行们 = [头]
    for 项结果 in 结果们:
        行们.append("[%s] %s：%s" % (
            级别文本(str(项结果.get("级别", ""))),
            项结果.get("名称", 项结果.get("键", "")),
            项结果.get("说明", "")))
    return "\n".join(行们)


def 徽标文本(结果们: list[dict[str, str]]) -> str:
    """状态栏徽标的短文本。"""
    总 = 汇总(结果们)
    if 总["级别"] == "fail":
        return "环境自检：%d 项失败" % 总["失败"]
    if 总["级别"] == "warn":
        return "环境自检：%d 项警告" % 总["警告"]
    return "环境自检：通过"


def 徽标提示(结果们: list[dict[str, str]]) -> str:
    """状态栏徽标的悬停提示（双击打开详情）。"""
    总 = 汇总(结果们)
    return ("双击查看环境自检详情（通过 %d，警告 %d，失败 %d，跳过 %d）"
            % (总["通过"], 总["警告"], 总["失败"], 总["跳过"]))