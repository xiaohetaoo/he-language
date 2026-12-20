# -*- coding: utf-8 -*-
"""本地模拟安装/升级/卸载/回退：验证用户配置不随程序目录被覆盖或删除。

纯逻辑，不启动界面、不写注册表；用临时 APPDATA 模拟冻结版的用户配置目录，
用临时目录模拟旧版/新版程序目录与 zip 覆盖升级。真实干净 Windows 虚拟机
上的 MSIX/exe 安装验收步骤见根目录 `发布检查清单.md`。
"""

import json
import os
import shutil
import sys
import zipfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

import 配置  # noqa: E402

验 = 检查器("查升级回退")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def _写(path, 文本):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(文本)


def _打包目录(目录, zip路径):
    with zipfile.ZipFile(zip路径, "w", zipfile.ZIP_DEFLATED) as z:
        for 根, _目录们, 文件们 in os.walk(目录):
            for 名 in 文件们:
                全 = os.path.join(根, 名)
                z.write(全, os.path.relpath(全, 目录))


临时 = 临时目录(prefix="核升级模拟_")
旧环境 = {键: os.environ.get(键) for 键 in ("APPDATA", "核工坊_配置目录")}
原冻结 = getattr(配置.sys, "frozen", "缺")
try:
    程序 = os.path.join(临时, "程序")
    应用数据 = os.path.join(临时, "AppData")
    os.environ["APPDATA"] = 应用数据
    os.environ.pop("核工坊_配置目录", None)
    配置.sys.frozen = True
    用户目 = os.path.join(应用数据, "核工坊")
    检(配置.配置目录() == 用户目, "冻结版配置目录落在 APPDATA/核工坊",
       配置.配置目录())

    # 旧版安装目录 + 一份旧版（无配置版本号、带重复最近项）用户配置
    _写(os.path.join(程序, "说明.md"), "旧版 0.6.4\n")
    _写(os.path.join(程序, "旧版专用.txt"), "旧文件\n")
    旧配置 = {
        "字号": 16,
        "主题": "浅色",
        "最近": ["a.xht", "a.xht", "b.xht"],
        "未知未来字段": "旧版不认识但必须保留",
    }
    _写(os.path.join(用户目, "工坊配置.json"),
      json.dumps(旧配置, ensure_ascii=False))
    读旧 = 配置.读配置()
    检(读旧.get("字号") == 16 and 读旧.get("主题") == "浅色",
       "旧版设置可读", 读旧)
    检(读旧.get("未知未来字段") == "旧版不认识但必须保留",
       "旧版读配置保留未知字段")
    检(配置.读配置.__module__ == "配置", "读配置来自配置模块")

    # 升级：新版本 zip 覆盖解压到同一程序目录，用户配置应保持不变
    新版源 = os.path.join(临时, "新版源")
    _写(os.path.join(新版源, "说明.md"), "新版 0.6.5\n")
    _写(os.path.join(新版源, "新增模块.py"), "版本 = '0.6.5'\n")
    升级包 = os.path.join(临时, "核语言-0.6.5.zip")
    _打包目录(新版源, 升级包)
    with zipfile.ZipFile(升级包) as z:
        z.extractall(程序)
    检(open(os.path.join(程序, "说明.md"), encoding="utf-8").read() == "新版 0.6.5\n",
       "zip 升级覆盖旧程序文件")
    检(os.path.isfile(os.path.join(程序, "新增模块.py")), "升级后新增模块落盘")
    升级后配置 = 配置.读配置()
    检(升级后配置.get("字号") == 16 and 升级后配置.get("主题") == "浅色",
       "升级程序目录不覆盖用户配置", 升级后配置)

    # 升级后用户改设置
    升级后配置["字号"] = 20
    配置.存配置(升级后配置)
    检(配置.读配置().get("字号") == 20, "升级后可写入新设置")

    # 卸载：删除程序目录不应删除 APPDATA 下的用户配置
    shutil.rmtree(程序)
    检(not os.path.exists(程序), "卸载模拟删除程序目录")
    检(os.path.isfile(os.path.join(用户目, "工坊配置.json")),
       "卸载程序目录不删除用户配置")
    检(配置.读配置().get("字号") == 20, "卸载后配置仍可读")

    # 重装新版
    重装源 = os.path.join(临时, "重装源")
    _写(os.path.join(重装源, "说明.md"), "重装 0.6.5\n")
    shutil.copytree(重装源, 程序)
    检(配置.读配置().get("字号") == 20, "重装后沿用原用户设置")

    # 回退：恢复旧版程序目录，新版本写下的配置（含未来字段）仍能被旧版读
    升级后配置["未来字段2"] = [1, 2, 3]
    配置.存配置(升级后配置)
    旧壳 = os.path.join(临时, "旧版备份")
    _写(os.path.join(旧壳, "说明.md"), "旧版 0.6.4\n")
    shutil.rmtree(程序)
    shutil.copytree(旧壳, 程序)
    回退配置 = 配置.读配置()
    检(回退配置.get("字号") == 20, "回退旧版程序仍能读新版写下的设置")
    检(回退配置.get("未来字段2") == [1, 2, 3], "回退旧版保留新版未知字段")
    检(open(os.path.join(程序, "说明.md"), encoding="utf-8").read() == "旧版 0.6.4\n",
       "回退后程序目录回到旧版")
finally:
    if 原冻结 == "缺":
        if hasattr(配置.sys, "frozen"):
            try:
                delattr(配置.sys, "frozen")
            except AttributeError:
                pass
    else:
        配置.sys.frozen = 原冻结
    for 键, 值 in 旧环境.items():
        if 值 is None:
            os.environ.pop(键, None)
        else:
            os.environ[键] = 值
    清理目录(临时)

raise SystemExit(验.结束())