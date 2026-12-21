# -*- coding: utf-8 -*-
"""构建信息与构建清单（纯逻辑，不依赖 Qt）。

打包时把「这是哪份源码、用什么环境、生成了什么文件」记进
`构建信息.json`（随包进 exe）和 `构建清单.json` / `MANIFEST.txt`
（随发布产物走），供关于页、`--version`、发布脚本和准入检查共用。
"""

from __future__ import annotations

import datetime
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import tempfile
from typing import Any, Iterable, Mapping

构建信息名 = "构建信息.json"
清单名 = "构建清单.json"
文本清单名 = "MANIFEST.txt"
清单版本 = 1


def 算字节哈希(数据: bytes) -> str:
    """返回字节串的 sha256 十六进制摘要。"""
    return hashlib.sha256(数据).hexdigest()


def 算文件哈希(路径: str) -> str:
    """分块计算文件 sha256；文件不存在或读不了时返回空串。"""
    摘要 = hashlib.sha256()
    try:
        with open(路径, "rb") as f:
            for 块 in iter(lambda: f.read(1024 * 1024), b""):
                摘要.update(块)
    except OSError:
        return ""
    return 摘要.hexdigest()


def 短提交(提交: object) -> str:
    """把提交号规范成 7 位短号；未知或非字符串返回空串。"""
    if not isinstance(提交, str):
        return ""
    文 = 提交.strip()
    if len(文) < 7 or not all(c in "0123456789abcdefABCDEF" for c in 文):
        return ""
    return 文[:7].lower()


def 读JSON字典(路径: str) -> dict[str, Any]:
    """读 JSON 对象；任何读取/解析失败或顶层不是对象都返回空字典。"""
    try:
        with open(路径, encoding="utf-8-sig") as f:
            数据 = json.load(f)
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    return 数据 if isinstance(数据, dict) else {}


def 打包信息候选路径(额外路径: str | None = None) -> list[str]:
    """按优先级列出可能存放构建信息的路径（去重、只留非空项）。"""
    候选: list[str] = []
    覆盖 = os.environ.get("核工坊_构建信息")
    for 路径 in (覆盖, 额外路径):
        if 路径:
            候选.append(os.path.abspath(路径))
    if getattr(sys, "frozen", False):
        基 = getattr(sys, "_MEIPASS", "")
        if 基:
            候选.append(os.path.join(基, 构建信息名))
        可执行 = getattr(sys, "executable", "")
        if 可执行:
            候选.append(os.path.join(os.path.dirname(os.path.abspath(可执行)), 构建信息名))
    出: list[str] = []
    for 路径 in 候选:
        if 路径 not in 出:
            出.append(路径)
    return 出


def 读打包信息(额外路径: str | None = None) -> dict[str, Any]:
    """读取随包构建信息；没有或损坏时返回空字典。"""
    for 路径 in 打包信息候选路径(额外路径):
        if not os.path.isfile(路径):
            continue
        数据 = 读JSON字典(路径)
        if 数据:
            return 数据
    return {}


def 当前构建信息(版本: str, 额外路径: str | None = None) -> dict[str, Any]:
    """取当前运行的构建信息；源码模式返回带「源码运行」标记的默认值。"""
    数据 = 读打包信息(额外路径)
    if not 数据:
        return {
            "清单版本": 清单版本,
            "版本": 版本,
            "提交": "",
            "工作区干净": None,
            "构建时间": "",
            "模式": "源码运行",
        }
    结果 = dict(数据)
    if not isinstance(结果.get("版本"), str) or not 结果["版本"]:
        结果["版本"] = 版本
    return 结果


def 标识文本(信息: Mapping[str, Any]) -> str:
    """生成给界面/CLI 看的短标识：提交短号或「源码运行」。"""
    提交 = 短提交(信息.get("提交"))
    if not 提交:
        return "源码运行"
    标记 = "提交 %s" % 提交
    if 信息.get("工作区干净") is False:
        标记 += "，工作区有未提交改动"
    return 标记


def 版本行(程序名: str, 版本: str, 信息: Mapping[str, Any] | None = None) -> str:
    """CLI `--version` 的完整行，带短提交号或源码运行标记。"""
    当前 = 当前构建信息(版本) if 信息 is None else dict(信息)
    return "%s %s（%s）" % (程序名, 版本, 标识文本(当前))


def 关于版本文本(版本: str, 信息: Mapping[str, Any] | None = None) -> str:
    """关于页的版本文本，追加构建提交标识。"""
    当前 = 当前构建信息(版本) if 信息 is None else dict(信息)
    return "v%s（Qt 版，%s）" % (版本, 标识文本(当前))


def 取模块版本(模块名: str) -> str:
    """读取已安装分发版本；未安装或版本元数据损坏时返回空串。"""
    try:
        return importlib.metadata.version(模块名)
    except (importlib.metadata.PackageNotFoundError, ValueError):
        return ""


def 读git信息(根目录: str) -> tuple[str, bool | None]:
    """读取 git 提交号与工作区干净状态；取不到时返回 ("", None)。"""
    try:
        提交 = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=根目录,
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=15,
        )
        if 提交.returncode != 0:
            return "", None
        脏 = subprocess.run(
            ["git", "status", "--porcelain"], cwd=根目录,
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=15,
        )
        if 脏.returncode != 0:
            return 提交.stdout.strip(), None
        return 提交.stdout.strip(), not bool(脏.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return "", None


def 收集核心源码哈希(根目录: str, 文件们: Iterable[str]) -> dict[str, str]:
    """按文件名顺序计算核心源码哈希。"""
    结果: dict[str, str] = {}
    for 名 in sorted(set(文件们)):
        结果[名] = 算文件哈希(os.path.join(根目录, 名))
    return 结果


def 取工具版本() -> dict[str, str]:
    """收集构建环境的关键版本。"""
    return {
        "Python": platform.python_version(),
        "PySide6": 取模块版本("PySide6-Essentials") or 取模块版本("PySide6"),
        "PyInstaller": 取模块版本("pyinstaller"),
        "系统": platform.platform(),
    }


def 归纳产物(路径们: Iterable[str]) -> dict[str, dict[str, Any]]:
    """把产物文件归纳成 {文件名: {大小, sha256}}。"""
    结果: dict[str, dict[str, Any]] = {}
    for 路径 in 路径们:
        名 = os.path.basename(路径)
        try:
            大小 = os.path.getsize(路径)
        except OSError:
            continue
        结果[名] = {"大小": 大小, "sha256": 算文件哈希(路径)}
    return 结果


def 生成清单(
    版本: str,
    根目录: str,
    源码文件: Iterable[str],
    工具版本: Mapping[str, str] | None = None,
    提交: str | None = None,
    工作区干净: bool | None = None,
    产物路径们: Iterable[str] = (),
    构建时间: str | None = None,
    模式: str = "正式构建",
) -> dict[str, Any]:
    """生成完整构建清单字典。"""
    实际提交, 实际干净 = 读git信息(根目录)
    if 提交 is not None:
        实际提交 = 提交
    if 工作区干净 is not None:
        实际干净 = 工作区干净
    时间 = 构建时间 or datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    工具 = dict(取工具版本() if 工具版本 is None else 工具版本)
    产物 = 归纳产物(产物路径们)
    清单: dict[str, Any] = {
        "schema": 清单版本,
        "名称": "核语言",
        "版本": 版本,
        "构建时间": 时间,
        "提交": 实际提交,
        "工作区干净": 实际干净,
        "模式": 模式,
        "工具": 工具,
        "核心源码": 收集核心源码哈希(根目录, 源码文件),
        "产物": 产物,
    }
    return 清单


def 源码指纹(清单: Mapping[str, Any]) -> str:
    """按核心源码哈希汇总成一段整体指纹。"""
    核心 = 清单.get("核心源码")
    if not isinstance(核心, dict) or not 核心:
        return ""
    摘要 = hashlib.sha256()
    for 名 in sorted(核心):
        摘要.update(("%s=%s\n" % (名, 核心[名])).encode("utf-8"))
    return 摘要.hexdigest()


def 清单文本(清单: Mapping[str, Any]) -> str:
    """把清单拼成便于人读的 MANIFEST.txt。"""
    工具原始 = 清单.get("工具")
    核心原始 = 清单.get("核心源码")
    产物原始 = 清单.get("产物")
    工具: dict[str, Any] = 工具原始 if isinstance(工具原始, dict) else {}
    核心: dict[str, Any] = 核心原始 if isinstance(核心原始, dict) else {}
    产物: dict[str, Any] = 产物原始 if isinstance(产物原始, dict) else {}
    干净 = 清单.get("工作区干净")
    干净文 = "未知" if 干净 is None else ("是" if 干净 else "否")
    行们 = [
        "%s 构建清单 v%s" % (清单.get("名称", "核语言"), 清单.get("版本", "")),
        "构建时间：%s" % 清单.get("构建时间", ""),
        "提交：%s" % (清单.get("提交") or "未知"),
        "工作区干净：%s" % 干净文,
        "模式：%s" % 清单.get("模式", ""),
        "Python：%s" % 工具.get("Python", ""),
        "PySide6：%s" % (工具.get("PySide6") or "未记录"),
        "PyInstaller：%s" % (工具.get("PyInstaller") or "未记录"),
        "源码指纹：%s" % (源码指纹(清单) or "无"),
        "",
        "产物：",
    ]
    for 名 in sorted(产物):
        项 = 产物[名] if isinstance(产物[名], dict) else {}
        行们.append("  %s  %s 字节  sha256:%s"
                   % (名, 项.get("大小", "?"), 项.get("sha256", "")))
    行们 += ["", "核心源码（%d 个）：" % len(核心)]
    for 名 in sorted(核心):
        行们.append("  %s  sha256:%s" % (名, 核心[名]))
    return "\n".join(行们) + "\n"


def 写文件(路径: str, 内容: str) -> None:
    """原子写文本文件（同目录临时文件 + os.replace）。"""
    目录 = os.path.dirname(os.path.abspath(路径))
    os.makedirs(目录, exist_ok=True)
    号, 临时 = tempfile.mkstemp(prefix=".构建_", suffix=".tmp", dir=目录)
    try:
        with os.fdopen(号, "w", encoding="utf-8", newline="\n") as f:
            内容文 = 内容
            f.write(内容文)
            f.flush()
            os.fsync(f.fileno())
        os.replace(临时, 路径)
    except OSError:
        try:
            os.remove(临时)
        except OSError:
            pass
        raise


def 写清单(输出目录: str, 清单: Mapping[str, Any]) -> tuple[str, str]:
    """把 `构建清单.json` 与 `MANIFEST.txt` 写进输出目录。"""
    json路径 = os.path.join(输出目录, 清单名)
    文本路径 = os.path.join(输出目录, 文本清单名)
    写文件(json路径, json.dumps(清单, ensure_ascii=False, indent=2) + "\n")
    写文件(文本路径, 清单文本(清单))
    return json路径, 文本路径


def 读清单(目录: str) -> dict[str, Any]:
    """从目录读取 `构建清单.json`；没有或损坏返回空字典。"""
    路径 = 目录 if 目录.endswith(".json") else os.path.join(目录, 清单名)
    return 读JSON字典(路径)


def _校验基本字段(清单: Mapping[str, Any], 版本: str) -> list[str]:
    问题: list[str] = []
    if 清单.get("schema") != 清单版本:
        问题.append("清单 schema 不是 %d" % 清单版本)
    if 清单.get("版本") != 版本:
        问题.append("清单版本 %r 与程序版本 %r 不一致" % (清单.get("版本"), 版本))
    if not isinstance(清单.get("构建时间"), str) or not 清单["构建时间"]:
        问题.append("清单缺少构建时间")
    if not isinstance(清单.get("提交"), str) or not 清单["提交"]:
        问题.append("清单缺少 git 提交号")
    if not isinstance(清单.get("工作区干净"), bool):
        问题.append("清单未记录工作区干净状态")
    return 问题


def _校验产物(清单: Mapping[str, Any],
             预期产物: Mapping[str, str] | None) -> list[str]:
    问题: list[str] = []
    核心 = 清单.get("核心源码")
    if not isinstance(核心, dict) or not 核心:
        问题.append("清单缺少核心源码哈希")
    elif any(not isinstance(v, str) or len(v) != 64 for v in 核心.values()):
        问题.append("核心源码哈希格式不对")
    产物原始 = 清单.get("产物")
    产物: dict[str, Any] = 产物原始 if isinstance(产物原始, dict) else {}
    if 预期产物:
        for 名, 哈希 in 预期产物.items():
            项 = 产物.get(名)
            if not isinstance(项, dict) or 项.get("sha256") != 哈希:
                问题.append("产物 %s 的哈希与清单不一致" % 名)
    return 问题


def 校验清单(清单: Mapping[str, Any], 版本: str,
             预期产物: Mapping[str, str] | None = None) -> list[str]:
    """校验清单关键字段；返回问题列表（空列表表示通过）。"""
    if not 清单:
        return ["构建清单为空或无法读取"]
    return _校验基本字段(清单, 版本) + _校验产物(清单, 预期产物)


def 提交一致(清单: Mapping[str, Any], 实际提交: str) -> bool:
    """清单记录的提交号是否指向实际提交（允许任一方写完整号）。"""
    记录 = 清单.get("提交")
    if not isinstance(记录, str) or not 记录.strip():
        return False
    左 = 记录.strip().lower()
    右 = 实际提交.strip().lower()
    return bool(右) and (左.startswith(右) or 右.startswith(左))