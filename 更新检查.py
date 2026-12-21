# -*- coding: utf-8 -*-
"""可选更新检查纯逻辑（不依赖 Qt，也不主动联网）。

状态机：idle → available → downloading → ready → failed。
默认仅手动检查；自动检查必须显式开启且间隔不小于 6 小时。
下载后必须同时通过大小与 SHA-256 校验，校验失败不留半截文件。
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import urllib.request
from typing import Any, Callable, Mapping

状态们 = ("idle", "available", "downloading", "ready", "failed")
自动检查间隔 = 6 * 3600
发布接口 = "https://api.github.com/repos/xiaohetaoo/he-language/releases/latest"
允许转移: dict[str, set[str]] = {
    "idle": {"available", "failed"},
    "available": {"downloading", "ready", "idle", "failed"},
    "downloading": {"ready", "failed"},
    "ready": {"idle", "failed"},
    "failed": {"idle", "available"},
}


def 解析版本(文本: object) -> tuple[int, int, int] | None:
    """把 "v0.6.7" / "0.6.7" 解析成 (0, 6, 7)；非法返回 None。"""
    if not isinstance(文本, str):
        return None
    文 = 文本.strip()
    if 文[:1] in ("v", "V"):
        文 = 文[1:]
    if "-" in 文:
        文 = 文.split("-", 1)[0]
    段 = 文.split(".")
    if not (1 <= len(段) <= 3) or any(not x.isdigit() for x in 段):
        return None
    数 = [int(x) for x in 段]
    while len(数) < 3:
        数.append(0)
    return (数[0], 数[1], 数[2])


def 比较版本(甲: object, 乙: object) -> int:
    """语义化三段比较：甲新返回 1，相同 0，更旧 -1。"""
    a, b = 解析版本(甲), 解析版本(乙)
    if a is None or b is None:
        if str(甲) == str(乙):
            return 0
        return 1 if str(甲) > str(乙) else -1
    if a == b:
        return 0
    return 1 if a > b else -1


def 是更新(候选: object, 当前: object) -> bool:
    return 比较版本(候选, 当前) > 0


def 满足最低版本(当前: object, 最低: object) -> bool:
    """当前版本是否不低于最低兼容版本；未声明最低版本视为满足。"""
    if not isinstance(最低, str) or not 最低.strip():
        return True
    if 解析版本(最低) is None:
        return True
    return 比较版本(当前, 最低) >= 0


def 解析校验和文本(文本: str) -> dict[str, str]:
    """解析 SHA256SUMS 文本：每行 `<64位hex>  [*]文件名`。"""
    结果: dict[str, str] = {}
    for 行 in (文本 or "").splitlines():
        部 = 行.strip().split(None, 1)
        if len(部) != 2:
            continue
        哈希, 名 = 部[0].strip().lower(), 部[1].strip().lstrip("*")
        if len(哈希) == 64 and all(c in "0123456789abcdef" for c in 哈希) and 名:
            结果[os.path.basename(名)] = 哈希
    return 结果


def 解析发布数据(数据: Mapping[str, Any]) -> dict[str, Any]:
    """兼容 GitHub Release API 与简化发布字典，统一成内部结构。"""
    版本 = 数据.get("版本") or 数据.get("tag_name") or ""
    if isinstance(版本, str) and 版本[:1] in ("v", "V"):
        版本 = 版本[1:]
    说明 = 数据.get("说明", 数据.get("body", "")) or ""
    页面 = 数据.get("页面", 数据.get("html_url", "")) or ""
    资产们 = 数据.get("资产", 数据.get("assets", [])) or []
    最低 = 数据.get("最低版本", 数据.get("minimum_version", "")) or ""
    归一资产 = []
    for 项 in 资产们:
        if not isinstance(项, Mapping):
            continue
        归一资产.append({
            "名称": str(项.get("名称", 项.get("name", ""))),
            "地址": str(项.get("地址", 项.get("browser_download_url", ""))),
            "大小": int(项.get("大小", 项.get("size", 0)) or 0),
            "sha256": str(项.get("sha256", "") or "").lower(),
        })
    return {
        "版本": str(版本),
        "说明": str(说明),
        "页面": str(页面),
        "最低版本": str(最低),
        "资产": 归一资产,
    }


def 选资产(资产们: list[dict[str, Any]], 校验和: Mapping[str, str] | None = None) -> dict[str, Any] | None:
    """选出 Windows 安装 exe；优先 win64/setup，跳过源码包与 SBOM。"""
    候选 = []
    for 项 in 资产们:
        名 = str(项.get("名称", "")).lower()
        if not 名.endswith(".exe") or "win64" not in 名 and "setup" not in 名:
            continue
        项2 = dict(项)
        if not 项2.get("sha256") and 校验和:
            项2["sha256"] = (校验和 or {}).get(str(项.get("名称", "")), "")
        候选.append(项2)
    if not 候选:
        return None
    候选.sort(key=lambda x: ("win64" not in str(x.get("名称", "")).lower(),
                           "setup" not in str(x.get("名称", "")).lower()))
    return 候选[0]


def 整理更新信息(
    当前版本: str,
    发布数据: Mapping[str, Any],
    跳过版本: str = "",
    校验和文本: str = "",
) -> dict[str, Any]:
    """根据发布数据判断是否有可用更新；返回带状态的结果字典。"""
    发布 = 解析发布数据(发布数据)
    版本 = 发布["版本"]
    基 = {"当前版本": 当前版本, "版本": 版本, "说明": 发布["说明"],
         "页面": 发布["页面"], "资产": None, "原因": ""}
    if 解析版本(版本) is None:
        基.update({"状态": "failed", "原因": "发布数据缺少有效版本号"})
        return 基
    if not 是更新(版本, 当前版本):
        基.update({"状态": "idle", "原因": "已是最新版本"})
        return 基
    if 跳过版本 and 解析版本(跳过版本) == 解析版本(版本):
        基.update({"状态": "idle", "原因": "已跳过版本 v%s" % 版本})
        return 基
    最低 = 发布["最低版本"]
    if not 满足最低版本(当前版本, 最低):
        基.update({"状态": "failed",
                  "原因": "当前版本 v%s 低于最低兼容版本 v%s，请手动下载完整安装包"
                          % (当前版本, 最低)})
        return 基
    资产 = 选资产(发布["资产"], 解析校验和文本(校验和文本))
    if 资产 is None:
        基.update({"状态": "failed", "原因": "发布中找不到 Windows 安装包"})
        return 基
    基.update({"状态": "available", "资产": 资产})
    return 基


def 需要自动检查(开启: bool, 上次时间: object, 现在: float,
                 间隔: int = 自动检查间隔) -> bool:
    """是否该跑自动检查：必须用户显式开启，并且距上次至少 6 小时。"""
    if not 开启:
        return False
    try:
        上次 = float(上次时间)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return True
    if 上次 <= 0:
        return True
    return (float(现在) - 上次) >= max(1, int(间隔))


def 取发布文本(地址: str, 超时: float = 15.0) -> str:
    """请求 GitHub Release API 并返回 UTF-8 文本。"""
    if not isinstance(地址, str) or not 地址.lower().startswith("https://"):
        raise ValueError("更新检查只访问 https 地址")
    请求 = urllib.request.Request(
        地址, headers={"User-Agent": "HeLanguage-Updater", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(请求, timeout=超时) as 响应:  # noqa: S310
        return bytes(响应.read()).decode("utf-8", "replace")


def 获取发布JSON(地址: str = 发布接口,
                取文本: Callable[[str], str] | None = None) -> dict[str, Any]:
    """把最新 Release JSON 取成字典；网络失败或内容不是 JSON 对象返回空字典。"""
    import json

    try:
        文本 = (取文本 or 取发布文本)(地址)
        数据 = json.loads(文本)
    except (OSError, ValueError, TypeError):
        return {}
    return 数据 if isinstance(数据, dict) else {}


def _默认取数据(地址: str, 超时: float = 15.0) -> bytes:
    if not isinstance(地址, str) or not 地址.lower().startswith(("https://", "http://")):
        raise ValueError("下载地址必须是 http/https")
    with urllib.request.urlopen(地址, timeout=超时) as 响应:  # noqa: S310
        return bytes(响应.read())


def 下载并校验(
    资产: Mapping[str, Any],
    目录: str,
    取数据: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """下载资产字节并校验大小/SHA-256；成功才原子落盘，失败返回 failed。"""
    名 = os.path.basename(str(资产.get("名称", "")).replace("\\", "/"))
    期望哈希 = str(资产.get("sha256", "")).lower()
    if not 名:
        return {"状态": "failed", "原因": "资产缺少文件名"}
    if len(期望哈希) != 64 or any(c not in "0123456789abcdef" for c in 期望哈希):
        return {"状态": "failed", "原因": "发布缺少有效的 SHA-256 校验值"}
    try:
        数据 = (取数据 or _默认取数据)(str(资产.get("地址", "")))
    except (OSError, ValueError, TypeError) as e:
        return {"状态": "failed", "原因": "下载失败（可能离线）：%s" % e}
    if not isinstance(数据, (bytes, bytearray)):
        return {"状态": "failed", "原因": "下载结果不是二进制数据"}
    数据 = bytes(数据)
    期望大小 = int(资产.get("大小", 0) or 0)
    if 期望大小 > 0 and len(数据) != 期望大小:
        return {"状态": "failed",
                "原因": "文件大小不符：期望 %d，实际 %d" % (期望大小, len(数据))}
    实际哈希 = hashlib.sha256(数据).hexdigest()
    if 实际哈希 != 期望哈希:
        return {"状态": "failed", "原因": "SHA-256 校验失败，已丢弃下载内容"}
    临时 = ""
    try:
        os.makedirs(目录, exist_ok=True)
        fd, 临时 = tempfile.mkstemp(prefix=".更新_", suffix=".tmp", dir=目录)
        with os.fdopen(fd, "wb") as f:
            f.write(数据)
            f.flush()
            os.fsync(f.fileno())
        目标 = os.path.join(目录, 名)
        os.replace(临时, 目标)
        临时 = ""
    except OSError as e:
        return {"状态": "failed", "原因": "保存下载失败：%s" % e}
    finally:
        if 临时:
            try:
                os.remove(临时)
            except OSError:
                pass
    return {"状态": "ready", "路径": 目标, "大小": len(数据), "sha256": 实际哈希}


class 更新机:
    """极简状态机，保证 UI 不会从 idle 直接跳到 ready 或倒退。"""

    def __init__(self) -> None:
        self.状态 = "idle"
        self.信息: dict[str, Any] = {}
        self.历史: list[str] = ["idle"]

    def 能转(self, 新状态: str) -> bool:
        return 新状态 in 允许转移.get(self.状态, set())

    def 转(self, 新状态: str, 信息: Mapping[str, Any] | None = None) -> bool:
        if not self.能转(新状态):
            return False
        self.状态 = 新状态
        if 信息 is not None:
            self.信息 = dict(信息)
        self.历史.append(新状态)
        return True

    def 重置(self) -> None:
        self.状态 = "idle"
        self.信息 = {}
        self.历史.append("idle")