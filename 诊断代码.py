# -*- coding: utf-8 -*-
"""结构化诊断与稳定错误码（纯逻辑，不依赖 Qt/Tk）。

界面、命令行 `--json` 和错误记录共用同一套字段，字段只增不改：
    代码、级别、消息、文件、行、列、提示、来源、详情
错误码 `HL-XXX-NNN` 的含义稳定登记在 `代码表`，新增错误必须先登记。
"""

from __future__ import annotations

import json
import re
import traceback
from typing import Any, Mapping

from 异常边界 import 可恢复异常

诊断版本 = 1
允许级别 = ("错误", "警告", "提示")

#: 稳定错误码目录：代码 -> {名称, 类别, 说明}
代码表: dict[str, dict[str, str]] = {
    "HL-SYN-001": {"名称": "语法错误", "类别": "语法", "说明": "Python/核语言语法解析失败，按行号与提示修改源码。"},
    "HL-SYN-002": {"名称": "词法错误", "类别": "语法", "说明": "源码中存在无法识别的字符或字符串边界。"},
    "HL-SYN-003": {"名称": "核语言转译错误", "类别": "语法", "说明": "核语言转译器提前发现的语法问题（括号、并列抛出等）。"},
    "HL-SYN-004": {"名称": "编译失败", "类别": "语法", "说明": "转译成功但编译为字节码时失败。"},
    "HL-SYN-005": {"名称": "缩进错误", "类别": "语法", "说明": "缩进层级或 Tab/空格混用不正确。"},
    "HL-SEM-001": {"名称": "未定义名字", "类别": "静态检查", "说明": "静态检查发现使用了没有定义的名字。"},
    "HL-SEM-002": {"名称": "静态检查提示", "类别": "静态检查", "说明": "静态检查的非阻断提示。"},
    "HL-SEM-003": {"名称": "静态检查错误", "类别": "静态检查", "说明": "静态检查的其他错误。"},
    "HL-RUN-001": {"名称": "运行错误", "类别": "运行", "说明": "程序运行时抛出未细分的异常。"},
    "HL-RUN-002": {"名称": "运行名字错误", "类别": "运行", "说明": "运行时引用了未定义或未绑定的名字。"},
    "HL-RUN-003": {"名称": "运行类型错误", "类别": "运行", "说明": "参数类型或操作对象类型不匹配。"},
    "HL-RUN-004": {"名称": "运行导入错误", "类别": "运行", "说明": "导入模块或成员失败。"},
    "HL-RUN-005": {"名称": "运行值错误", "类别": "运行", "说明": "参数值不合法或转换失败。"},
    "HL-RUN-006": {"名称": "运行索引/键错误", "类别": "运行", "说明": "容器下标越界或键不存在。"},
    "HL-RUN-007": {"名称": "运行算术错误", "类别": "运行", "说明": "除零、溢出等算术异常。"},
    "HL-RUN-008": {"名称": "递归过深", "类别": "运行", "说明": "递归调用超过最大深度。"},
    "HL-IO-001": {"名称": "文件读写失败", "类别": "IO", "说明": "打开、读取或写入文件失败。"},
    "HL-IO-002": {"名称": "编码错误", "类别": "IO", "说明": "文件编码无法识别或解码失败。"},
    "HL-IO-003": {"名称": "非文本文件", "类别": "IO", "说明": "文件含 NUL 字节，不是可读取的文本源码。"},
    "HL-IO-004": {"名称": "路径问题", "类别": "IO", "说明": "路径不存在、不是文件或类型不对。"},
    "HL-CFG-001": {"名称": "配置错误", "类别": "配置", "说明": "配置读取、清洗或保存失败。"},
    "HL-UPD-001": {"名称": "更新检查失败", "类别": "更新", "说明": "更新检查、下载或校验失败。"},
    "HL-PKG-001": {"名称": "包管理错误", "类别": "包管理", "说明": "安装、卸载、依赖解析或索引读写失败。"},
    "HL-GIT-001": {"名称": "版本控制错误", "类别": "版本控制", "说明": "git 只读查询或版本面板操作失败。"},
    "HL-GEN-001": {"名称": "未分类错误", "类别": "通用", "说明": "未能归入具体类别的错误。"},
}

代码_未知 = "HL-GEN-001"
代码_语法 = "HL-SYN-001"
代码_词法 = "HL-SYN-002"
代码_转译 = "HL-SYN-003"
代码_编译 = "HL-SYN-004"
代码_未定义 = "HL-SEM-001"
代码_静态提示 = "HL-SEM-002"
代码_静态错误 = "HL-SEM-003"
代码_运行 = "HL-RUN-001"
代码_IO = "HL-IO-001"
代码_编码 = "HL-IO-002"
代码_二进制 = "HL-IO-003"
代码_路径 = "HL-IO-004"

_类型映射 = (
    ("ModuleNotFoundError", "HL-RUN-004"),
    ("ImportError", "HL-RUN-004"),
    ("UnboundLocalError", "HL-RUN-002"),
    ("NameError", "HL-RUN-002"),
    ("RecursionError", "HL-RUN-008"),
    ("ZeroDivisionError", "HL-RUN-007"),
    ("OverflowError", "HL-RUN-007"),
    ("IndexError", "HL-RUN-006"),
    ("KeyError", "HL-RUN-006"),
    ("TypeError", "HL-RUN-003"),
    ("ValueError", "HL-RUN-005"),
    ("OSError", "HL-IO-001"),
    ("UnicodeError", "HL-IO-002"),
)


def 是有效代码(代码: object) -> bool:
    return isinstance(代码, str) and 代码 in 代码表


def 规范级别(级别: object) -> str:
    """把常见英文/大小写写法统一成 错误/警告/提示。"""
    文 = str(级别 or "").strip().lower()
    if 文 in ("错误", "error", "err", "fatal", "严重"):
        return "错误"
    if 文 in ("警告", "warn", "warning"):
        return "警告"
    return "提示"


def _整数(值: object, 最小: int = 0) -> int:
    try:
        if isinstance(值, (int, float)):
            数 = int(值)
        else:
            数 = int(str(值).strip())
    except (TypeError, ValueError, OverflowError):
        return 最小
    return 数 if 数 >= 最小 else 最小


def _文本(值: object, 最大: int) -> str:
    if 值 is None:
        return ""
    return str(值)[:最大]


def 组装诊断(
    代码: str,
    消息: object,
    级别: object = "错误",
    文件: object = "",
    行: object = 0,
    列: object = 0,
    提示: object = "",
    来源: object = "",
    详情: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """构造一条字段完整的诊断；未知代码回退到 HL-GEN-001。"""
    码 = 代码 if 是有效代码(代码) else 代码_未知
    return {
        "代码": 码,
        "级别": 规范级别(级别),
        "消息": _文本(消息, 500),
        "文件": _文本(文件, 400),
        "行": _整数(行),
        "列": _整数(列),
        "提示": _文本(提示, 1000),
        "来源": _文本(来源, 80),
        "详情": dict(详情) if isinstance(详情, Mapping) else {},
    }


def 错误码(异常: object) -> str:
    """从异常对象映射稳定错误码；None 或非异常返回未分类。"""
    if 异常 is None:
        return 代码_未知
    名称 = type(异常).__name__
    for 类型名, 码 in _类型映射:
        if 名称 == 类型名:
            return 码
    try:
        for 类型类, 码 in _类型类表:
            if isinstance(异常, 类型类):
                return 码
    except TypeError:
        pass
    return 代码_未知


_类型类表 = (
    (ModuleNotFoundError, "HL-RUN-004"),
    (ImportError, "HL-RUN-004"),
    (UnboundLocalError, "HL-RUN-002"),
    (NameError, "HL-RUN-002"),
    (RecursionError, "HL-RUN-008"),
    (ZeroDivisionError, "HL-RUN-007"),
    (OverflowError, "HL-RUN-007"),
    (IndexError, "HL-RUN-006"),
    (KeyError, "HL-RUN-006"),
    (TypeError, "HL-RUN-003"),
    (UnicodeError, "HL-IO-002"),
    (ValueError, "HL-RUN-005"),
    (OSError, "HL-IO-001"),
)


def 从语法异常(
    异常: object,
    文件: object = "",
    提示: object = "",
    来源: object = "语法",
) -> dict[str, Any]:
    """把 SyntaxError / 核语言 语法错误 转成统一诊断。"""
    名称 = type(异常).__name__
    if 名称 == "语法错误" or (hasattr(异常, "消息") and not isinstance(异常, SyntaxError)):
        消息 = getattr(异常, "消息", str(异常))
        行 = getattr(异常, "行", 0) or 0
        列 = 0
        m = re.search(r"第\s*(\d+)\s*列", str(消息))
        if m:
            列 = int(m.group(1))
        return 组装诊断(代码_转译, 消息, "错误", 文件, 行, 列, 提示, 来源)
    消息 = getattr(异常, "msg", None) or str(异常)
    行 = getattr(异常, "lineno", 0) or 0
    列 = getattr(异常, "offset", 0) or 0
    if isinstance(异常, (IndentationError, TabError)):
        码 = "HL-SYN-005"
    else:
        码 = 代码_语法
    return 组装诊断(码, 消息, "错误", 文件, 行, 列, 提示, 来源)


def _栈行号(异常: object, 文件: str = "") -> int:
    try:
        帧们 = traceback.extract_tb(getattr(异常, "__traceback__", None))
    except 可恢复异常:  # 坏 traceback 对象不能拖垮诊断
        return 0
    if not 帧们:
        return 0
    if 文件:
        for 帧 in reversed(帧们):
            if 帧.filename == 文件:
                return int(帧.lineno or 0)
    return int(帧们[-1].lineno or 0)


def 从运行异常(
    异常: object,
    文件: object = "",
    提示: object = "",
    行: object = 0,
    列: object = 0,
    来源: object = "运行",
) -> dict[str, Any]:
    """把运行时异常转成统一诊断；行号优先取异常栈里属于当前文件的帧。"""
    文件文 = _文本(文件, 400)
    行号 = _整数(行) or _栈行号(异常, 文件文)
    消息 = str(异常) if 异常 is not None else ""
    if 异常 is not None and not 消息:
        消息 = type(异常).__name__
    return 组装诊断(错误码(异常), 消息, "错误", 文件文, 行号, 列, 提示, 来源)


def 从静态问题(问题: object, 文件: object = "") -> dict[str, Any]:
    """静态检查 问题 对象 / 字典 -> 统一诊断。"""
    if isinstance(问题, Mapping):
        取 = 问题.get
    else:
        取 = lambda 键, 默认=None: getattr(问题, 键, 默认)
    种类 = str(取("种类", "") or "")
    级别 = 规范级别(取("级别", "错误"))
    if 种类 == "未定义":
        码 = 代码_未定义
    elif 级别 == "提示":
        码 = 代码_静态提示
    else:
        码 = 代码_静态错误
    return 组装诊断(
        码, 取("文字", 取("消息", "")), 级别, 文件,
        取("行", 0), 取("列", 0), 提示="", 来源="静态检查",
        详情={"种类": 种类} if 种类 else None,
    )


def 从记录条目(条目: Mapping[str, Any]) -> dict[str, Any]:
    """错误记录.jsonl 的一行 -> 统一诊断（兼容没有错误码的旧记录）。"""
    码 = 条目.get("错误码", "")
    if not 是有效代码(码):
        类型 = str(条目.get("异常类型", "") or "")
        码 = 代码_未知
        for 类型名, 候选 in _类型映射:
            if 类型 == 类型名:
                码 = 候选
                break
        if 类型 == "SyntaxError":
            码 = 代码_语法
    位置 = str(条目.get("位置", "") or "")
    文件, 行 = "", 0
    if 位置:
        部 = 位置.rsplit(":", 2)
        if len(部) == 3 and 部[1].isdigit():
            文件, 行 = 部[0], int(部[1])
        else:
            文件 = 位置
    return 组装诊断(
        码, 条目.get("消息", ""), "错误", 文件, 行, 0, "", 条目.get("来源", "记录"),
        详情={"异常类型": 条目.get("异常类型", ""), "位置": 位置,
             "时间": 条目.get("时间", ""), "详情": 条目.get("详情", "")},
    )


def 序列化(诊断们: list[Mapping[str, Any]]) -> str:
    """序列化为稳定 JSON：schema + 诊断数组。"""
    return json.dumps({"schema": 诊断版本, "诊断": list(诊断们)},
                      ensure_ascii=False, indent=2) + "\n"


def 转文本(诊断: Mapping[str, Any]) -> str:
    """一行可读文本：`[代码] 文件:行:列 级别 消息`。"""
    码 = str(诊断.get("代码", 代码_未知))
    位置 = str(诊断.get("文件", "") or "")
    行 = _整数(诊断.get("行", 0))
    列 = _整数(诊断.get("列", 0))
    if 位置 and 行:
        位置 += ":%d:%d" % (行, 列)
    elif 位置:
        位置 += ":1:1"
    消息 = str(诊断.get("消息", "") or "")
    行文 = "[%s] %s %s %s" % (码, 位置, 诊断.get("级别", "错误"), 消息)
    提示 = str(诊断.get("提示", "") or "").strip()
    if 提示:
        行文 += "｜提示：%s" % 提示
    return 行文.strip()


def 汇总(诊断们: list[Mapping[str, Any]]) -> dict[str, Any]:
    """按级别和错误码计数，方便 CLI/UI 显示摘要。"""
    按级别 = {"错误": 0, "警告": 0, "提示": 0}
    按代码: dict[str, int] = {}
    for 项 in 诊断们:
        级别 = 规范级别(项.get("级别", "错误"))
        按级别[级别] = 按级别.get(级别, 0) + 1
        码 = str(项.get("代码", 代码_未知))
        按代码[码] = 按代码.get(码, 0) + 1
    return {"总数": len(诊断们), "按级别": 按级别, "按代码": 按代码}