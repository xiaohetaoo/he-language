# -*- coding: utf-8 -*-
"""可选更新检查与安装器脚本生成：版本比较、发布解析、校验下载、状态机、ISS 守卫。"""

import hashlib
import json
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

import 更新检查  # noqa: E402
import 打包安装器  # noqa: E402
import 构建信息  # noqa: E402

验 = 检查器("更新检查")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


临时 = 临时目录(prefix="核更新检查_")
try:
    检(更新检查.解析版本("v0.6.7") == (0, 6, 7), "解析带 v 版本")
    检(更新检查.解析版本("1.2") == (1, 2, 0), "解析两段版本")
    检(更新检查.解析版本("0.6.7-beta") == (0, 6, 7), "解析带后缀版本")
    检(更新检查.解析版本("bad") is None and 更新检查.解析版本(None) is None
       and 更新检查.解析版本("1.2.3.4") is None, "非法版本返回 None")
    检(更新检查.比较版本("0.6.8", "0.6.7") == 1, "新版本比较")
    检(更新检查.比较版本("v0.6.7", "0.6.7") == 0, "同版本比较")
    检(更新检查.比较版本("0.6.6", "0.6.7") == -1, "旧版本比较")
    检(更新检查.比较版本("bad", "bad") == 0 and 更新检查.比较版本("a", "b") == -1,
       "非法版本回退字符串比较")
    检(更新检查.是更新("0.6.8", "0.6.7") and not 更新检查.是更新("0.6.7", "0.6.7"),
       "判断是否有更新")
    检(更新检查.满足最低版本("0.6.7", "0.6.0"), "满足最低版本")
    检(更新检查.满足最低版本("0.6.7", ""), "未声明最低版本视为满足")
    检(更新检查.满足最低版本("0.6.7", "坏"), "非法最低版本视为满足")
    检(not 更新检查.满足最低版本("0.6.7", "0.7.0"), "低于最低版本")

    校验 = 更新检查.解析校验和文本(
        "%s  HeLanguage-0.6.7-win64.exe\n%s *src.zip\n坏行\n%s  bad name.exe\n"
        % ("a" * 64, "b" * 64, "c" * 63))
    检(校验.get("HeLanguage-0.6.7-win64.exe") == "a" * 64, "解析校验和普通行")
    检(校验.get("src.zip") == "b" * 64 and len(校验) == 2, "解析校验和星号行并忽略坏行")

    数据简 = {"版本": "v0.6.7", "说明": "修复", "页面": "https://x/release",
             "最低版本": "0.6.0",
             "资产": [{"名称": "HeLanguage-0.6.7-win64.exe", "地址": "https://x/a.exe",
                     "大小": 3, "sha256": "a" * 64}]}
    发布 = 更新检查.解析发布数据(数据简)
    检(发布["版本"] == "0.6.7" and 发布["资产"][0]["大小"] == 3, "解析简化发布数据")
    数据GH = {
        "tag_name": "v0.6.7", "body": "说明", "html_url": "https://gh/release",
        "assets": [
            {"name": "src.zip", "size": 1, "browser_download_url": "u0"},
            {"name": "HeLanguage-0.6.7-win64.exe", "size": 3,
             "browser_download_url": "u1"},
            {"name": "核工坊-0.6.7-setup.exe", "size": 4,
             "browser_download_url": "u2"},
        ],
    }
    发布GH = 更新检查.解析发布数据(数据GH)
    检(发布GH["版本"] == "0.6.7" and len(发布GH["资产"]) == 3, "解析 GitHub 发布数据")
    检(更新检查.解析发布数据({"assets": "坏"})["资产"] == [], "非列表资产容错")
    资产 = 更新检查.选资产(发布GH["资产"], {"HeLanguage-0.6.7-win64.exe": "b" * 64})
    检(资产 and 资产["名称"] == "HeLanguage-0.6.7-win64.exe"
       and 资产["sha256"] == "b" * 64, "优先选 win64 exe 并补全校验和", 资产)
    检(更新检查.选资产([{"名称": "a.txt", "地址": "u"}]) is None, "无 exe 资产返回 None")

    最新 = 更新检查.整理更新信息("0.6.7", 数据简)
    检(最新["状态"] == "idle" and "最新" in 最新["原因"], "已是最新")
    坏发布 = 更新检查.整理更新信息("0.6.6", {"版本": "bad"})
    检(坏发布["状态"] == "failed", "无有效版本失败")
    跳过 = 更新检查.整理更新信息("0.6.6", 数据简, 跳过版本="0.6.7")
    检(跳过["状态"] == "idle" and "跳过" in 跳过["原因"], "跳过版本")
    不兼容 = 更新检查.整理更新信息("0.6.6", {"版本": "0.7.0", "最低版本": "0.7.0",
                                         "资产": []})
    检(不兼容["状态"] == "failed" and "最低兼容" in 不兼容["原因"], "不兼容最低版本")
    无资产 = 更新检查.整理更新信息("0.6.6", {"版本": "0.6.7", "资产": []})
    检(无资产["状态"] == "failed" and "安装包" in 无资产["原因"], "无安装包失败")
    数据无哈希 = dict(数据简, 资产=[dict(数据简["资产"][0], sha256="")])
    有更新 = 更新检查.整理更新信息("0.6.6", 数据无哈希,
                                 校验和文本="%s  HeLanguage-0.6.7-win64.exe" % ("b" * 64))
    检(有更新["状态"] == "available" and 有更新["资产"]["sha256"] == "b" * 64,
       "资产哈希缺失时用校验和文件补全", 有更新)

    检(not 更新检查.需要自动检查(False, 0, 1000), "未开启不自动检查")
    检(更新检查.需要自动检查(True, 0, 1000), "开启且从未检查")
    检(更新检查.需要自动检查(True, "坏", 1000), "开启且记录非法")
    检(not 更新检查.需要自动检查(True, 1000, 1000 + 100), "未满 6 小时不检查")
    检(更新检查.需要自动检查(True, 1000, 1000 + 6 * 3600), "满 6 小时检查")

    检(更新检查.获取发布JSON(取文本=lambda _: json.dumps({"tag_name": "v1"})).get("tag_name") == "v1",
       "获取发布 JSON 正常")
    检(更新检查.获取发布JSON(取文本=lambda _: "坏") == {}, "获取发布 JSON 解析失败")
    检(更新检查.获取发布JSON(取文本=lambda _: "[]") == {}, "获取发布 JSON 非对象")
    def 抛(_):
        raise OSError("离线")
    检(更新检查.获取发布JSON(取文本=抛) == {}, "获取发布 JSON 网络失败")
    try:
        更新检查.取发布文本("http://x")
        检(False, "非 https 应拒绝")
    except ValueError:
        检(True, "非 https 被拒")

    内容 = b"abc"
    哈希 = hashlib.sha256(内容).hexdigest()
    好资产 = {"名称": "a.exe", "地址": "https://x/a.exe", "大小": 3, "sha256": 哈希}
    下载目录 = os.path.join(临时, "下载")
    结果 = 更新检查.下载并校验(好资产, 下载目录, 取数据=lambda _: 内容)
    检(结果["状态"] == "ready" and os.path.isfile(结果["路径"]), "下载并校验成功")
    检(更新检查.下载并校验({"名称": "", "sha256": 哈希}, 下载目录,
                          取数据=lambda _: 内容)["状态"] == "failed", "缺文件名失败")
    检(更新检查.下载并校验({"名称": "a", "地址": "x", "sha256": "bad"},
                          下载目录, 取数据=lambda _: 内容)["状态"] == "failed",
       "坏哈希字段失败")
    def 下载抛(_):
        raise OSError("断网")
    检(更新检查.下载并校验(好资产, 下载目录, 取数据=下载抛)["状态"] == "failed",
       "下载异常失败")
    检(更新检查.下载并校验(好资产, 下载目录, 取数据=lambda _: "文本")["状态"] == "failed",
       "下载非二进制失败")
    检(更新检查.下载并校验(dict(好资产, 大小=99), 下载目录,
                          取数据=lambda _: 内容)["状态"] == "failed", "大小不符失败")
    检(更新检查.下载并校验(dict(好资产, sha256="0" * 64), 下载目录,
                          取数据=lambda _: 内容)["状态"] == "failed", "哈希不符失败")
    阻碍 = os.path.join(临时, "阻碍")
    with open(阻碍, "w", encoding="utf-8") as f:
        f.write("x")
    检(更新检查.下载并校验(好资产, 阻碍, 取数据=lambda _: 内容)["状态"] == "failed",
       "保存失败返回 failed")
    检(更新检查.下载并校验(dict(好资产, 名称="../逃逸.exe"), 下载目录,
                          取数据=lambda _: 内容)["状态"] == "ready",
       "资产文件名目录穿越被剥掉")
    检(not any(n.endswith(".tmp") for n in os.listdir(下载目录)), "下载目录不残留临时文件")

    机 = 更新检查.更新机()
    检(机.状态 == "idle" and 机.能转("available"), "状态机初始 idle")
    检(not 机.转("ready"), "禁止 idle 直跳 ready")
    检(机.转("available", {"版本": "1"}) and 机.信息["版本"] == "1", "转到 available")
    检(机.转("downloading") and 机.转("ready") and 机.转("idle"), "完整下载成功流转")
    机.重置()
    检(机.转("available") and 机.转("downloading") and 机.转("failed"), "下载失败流转")
    检(not 机.转("downloading"), "终态不能直接回 downloading")
    检(机.状态 == "failed" and 机.历史[-1] == "failed", "状态历史")

    脚本 = 打包安装器.生成ISS("0.6.7", r"C:\项目\dist\核工坊Qt",
                          输出目录=r"C:\项目\dist", 签名="C:\\keys\\a.pfx")
    检("UsePreviousAppDir=yes" in 脚本 and "CloseApplications=yes" in 脚本, "ISS 支持原位升级与关旧进程")
    检("PrivilegesRequired=lowest" in 脚本 and "VersionInfoVersion=0.6.7.0" in 脚本,
       "ISS 当前用户安装与版本")
    检("AppId=" in 脚本 and "UninstallDelete" in 脚本 and "userappdata" in 脚本,
       "ISS 卸载保留用户配置")
    检("SignTool=" in 脚本 and "a.pfx" in 脚本, "ISS 可选签名")
    检("核工坊-0.6.7-setup" not in 脚本, "ISS 默认输出 ASCII 文件名")
    脚2 = 打包安装器.生成ISS("0.6.7", r"C:\src")
    检("SignTool=" not in 脚2, "未指定签名不写 SignTool")
    检("/S 静默" in 脚2, "ISS 注释说明静默安装")

    假根 = os.path.join(临时, "假项目")
    dist = os.path.join(假根, "dist")
    程序目录 = os.path.join(dist, "核工坊Qt")
    os.makedirs(程序目录, exist_ok=True)
    exe = os.path.join(程序目录, "核工坊Qt.exe")
    with open(exe, "wb") as f:
        f.write(b"fake exe")
    with open(os.path.join(假根, "核.py"), "w", encoding="utf-8") as f:
        f.write('版本 = "0.6.7"\n')
    构建信息.写文件(os.path.join(dist, "sbom.json"), "{}")
    清单 = 构建信息.生成清单("0.6.7", 假根, ["核.py"], 提交="abcdef1234567890",
                            工作区干净=True, 产物路径们=[exe],
                            构建时间="2026-12-21T00:00:00+08:00")
    构建信息.写清单(dist, 清单)
    原取版本 = 打包安装器.importlib.metadata.version
    打包安装器.importlib.metadata.version = lambda 名: "6.0"
    try:
        问题, 提示 = 打包安装器.检查前置("0.6.7", 根目录=假根)
        检(not 问题, "安装器前置检查通过", 问题)
        检(any("未签名" in x for x in 提示), "无签名提示")
        问题2, _ = 打包安装器.检查前置("0.6.8", 根目录=假根)
        检(any("版本" in x or "不一致" in x for x in 问题2), "版本/清单不符被拦", 问题2)
        问题3, _ = 打包安装器.检查前置("0.6.7", 根目录=假根, 签名文件="不存在.pfx")
        检(any("签名文件不存在" in x for x in 问题3), "签名文件缺失被拦", 问题3)
    finally:
        打包安装器.importlib.metadata.version = 原取版本
    问题4, _ = 打包安装器.检查前置("bad", 根目录=os.path.join(临时, "空"))
    检(len(问题4) >= 3, "空目录与坏版本多项问题", 问题4)
    检("MSIX" in 打包安装器.方案对比(), "方案对比说明")
finally:
    清理目录(临时)

raise SystemExit(验.结束())