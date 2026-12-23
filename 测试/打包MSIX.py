# -*- coding: utf-8 -*-
"""把 核工坊 打成 Microsoft Store 用的 MSIX 包。

为什么用 MSIX 而不是 electron-builder 的 appx
--------------------------------------------
本项目是 **Python + PySide6**，不是 Electron。`electron-builder` 那条路
（`npm run build:appx`）完全不适用 —— 没有 package.json、没有 node 工具链。
MSIX 是 Windows 原生的应用包格式，任何 exe 都能装进去，所以走
`makeappx.exe`（Windows SDK 自带，本机已确认可用：10.0.26100.9457）。

为什么用 onedir 而不是 onefile
------------------------------
早先 `dist/核工坊Qt.exe` 是 PyInstaller **onefile** 产物（112 MB）——
每次启动都要把 112 MB 解压到 `%TEMP%`，实测启动要 3~5 秒；
现在默认打包已经是 **onedir**（`dist/核工坊Qt/`，启动快），
MSIX 直接复用这份文件夹即可；单文件只在 `--单文件` 兼容路径下生成。

MSIX 会压缩，最终包大约 110~130 MB。

需要填的两个值（`商店素材/identity.json`）
------------------------------------------
  · `IdentityName` —— Partner Center「产品标识」里 Package/Identity/Name 的真实值，
    形如 `0E3B96CF.609877AA4824A`。核工坊的真实值是 `0E3B96CF.-`
    （点号后就是一个连字符，不是占位；已随 0.3.10.0 上架）。
  · `Publisher` —— 签名证书的 Subject，形如 `CN=小核桃`。
    必须和证书**完全一致**，否则安装时报 `0x800B0109`。

用法
----
    python 测试/打包MSIX.py                 # 打包（不签名）
    python 测试/打包MSIX.py --签名 证书.pfx  # 打包并签名
    python 测试/打包MSIX.py --自检           # 只检查素材齐不齐

输出
----
    dist/核工坊-<版本>-x64.msix
"""
import json
import os
import re
import shutil
import subprocess
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
dist = os.path.join(根目录, "dist")
素材 = os.path.join(根目录, "商店素材")
图标目录 = os.path.join(素材, "图标")
配置路径 = os.path.join(素材, "identity.json")
暂存 = os.path.join(dist, "_msix_暂存")

#: Windows SDK 里的 makeappx / signtool（本机实测可用）
SDK基础 = r"C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64"
MAKEAPPX = os.path.join(SDK基础, "makeappx.exe")
SIGNTOOL = os.path.join(SDK基础, "signtool.exe")

#: 应用显示信息（商店页与应用列表用）
应用名 = "核工坊"
发布者显示名 = "小核桃"
描述 = "核语言集成开发环境 —— 用中文写程序"


def 读版本():
    """从 核.py 读版本号，转成 MSIX 需要的 4 段。"""
    源码 = open(os.path.join(根目录, "核.py"), encoding="utf-8").read()
    标记 = '版本 = "'
    起 = 源码.find(标记)
    if 起 < 0:
        raise SystemExit("读不到 核.py 的版本号")
    止 = 源码.find('"', 起 + len(标记))
    版 = 源码[起 + len(标记):止]
    段 = 版.split(".")
    段 += ["0"] * (4 - len(段))
    return 版, ".".join(段[:4])


#: Identity Name 的合法字符集（微软 MSIX schema 规定）
_IDENTITY名模式 = re.compile(r"^[-.A-Za-z0-9]+$")


def 校验配置(配置):
    """检查 Identity 字段格式，返回问题列表（空 = 通过）。

    **在打包之前就报**，不要等 makeappx 吐英文错误 ——
    实测 `待填.核工坊` 会被拒：
        error C00CE169: Reason: '??.???' 与 '[-.A-Za-z0-9]+' 的模式不匹配
    中文在控制台里还显示成 `?`，很难看出是哪个字段的问题。
    """
    问题 = []

    名 = (配置.get("IdentityName") or "").strip()
    if not 名:
        问题.append("IdentityName 是空的")
    elif not _IDENTITY名模式.match(名):
        问题.append(
            "IdentityName 只能含 ASCII 字母/数字/点/连字符：%r\n"
            "      （中文会被 makeappx 拒：C00CE169。"
            "Partner Center 给的是形如 0E3B96CF.609877AA4824A）" % 名)
    elif 名.startswith(".") or 名.endswith("."):
        问题.append("IdentityName 不能以点开头或结尾：%r" % 名)
    else:
        # 只查格式，不猜真假：IdentityName 是 Partner Center 分配的真实值，
        # 本地无法从长相判断它是不是"占位"。
        # 实测核工坊的真实值就是 `0E3B96CF.-`（点号后一个连字符）：
        # 2026-12-09 用它打的 0.3.10.0 包在商店验证通过并已上架
        # （PFN 0E3B96CF.-_7hd8jtxp6zvpr），所以不要按"13 位十六进制"
        # 之类的长相去拦。占位值「待填.待填」在读配置时就已拦下。
        if "." not in 名:
            问题.append("IdentityName 缺少点号（形如 0E3B96CF.-）：%r" % 名)
        elif not 名.split(".", 1)[1]:
            问题.append("IdentityName 的点号后是空的：%r" % 名)

    发 = (配置.get("Publisher") or "").strip()
    if not 发:
        问题.append("Publisher 是空的")
    elif not 发.startswith(("CN=", "O=", "OU=", "L=", "S=", "C=")):
        问题.append(
            "Publisher 必须是 X500 专有名称（CN= / O= 开头）：%r\n"
            "      （要和签名证书的 Subject 完全一致）" % 发)
    elif any(ord(c) > 127 for c in 发):
        问题.append("Publisher 里有非 ASCII 字符（证书 Subject 不会带中文）：%r"
                    % 发)

    版 = (配置.get("DisplayName") or "")
    if len(版) > 256:
        问题.append("DisplayName 超过 256 字符")

    return 问题


def 读配置():
    """读 identity.json；没有或没填就返回 None。"""
    if not os.path.isfile(配置路径):
        return None
    try:
        配置 = json.load(open(配置路径, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("identity.json 读不了：%s" % e)
        return None
    名 = (配置.get("IdentityName") or "").strip()
    发 = (配置.get("Publisher") or "").strip()
    if not 名 or not 发 or "待填" in 名 or "待填" in 发:
        return None
    问题 = 校验配置(配置)
    if 问题:
        print("identity.json 格式有问题：")
        for x in 问题:
            print("  " + x)
        return None
    return 配置


def 写配置模板():
    """生成一份待填的 identity.json。"""
    if os.path.isfile(配置路径):
        return
    os.makedirs(素材, exist_ok=True)
    模板 = {
        "_说明": [
            "把 IdentityName 和 Publisher 填上再打包。",
            "IdentityName：Partner Center → 应用 → 产品标识 里的「包/Identity 名称」，",
            "              形如 0E3B96CF.609877AA4824A。新应用要先「预留名称」。",
            "Publisher：签名证书的 Subject，形如 CN=小核桃。必须和证书完全一致。",
            "两者都没有时，可以先用占位值打一个包**做本地测试**",
            "（能装、能跑），但不接受商店上传。",
        ],
        # **Identity Name 只能是 ASCII**：字母/数字/点/连字符。
        # 写中文会被 makeappx 拒（C00CE169）。Partner Center 给的
        # 形如 0E3B96CF.609877AA4824A，一定是 ASCII。
        "IdentityName": "NuclearWorkshop.NuclearWorkshop",
        # Publisher 必须是 X500 专有名称（CN= / O= 开头），也基本是 ASCII
        "Publisher": "CN=NuclearWorkshop",
        "DisplayName": 应用名,
        "PublisherDisplayName": 发布者显示名,
        "Description": 描述,
        # 能力：桌面应用必须 runFullTrust
        "Capabilities": ["runFullTrust"],
        # 语言：**必须和界面实际语言一致**。
        # 界面目前只有中文，所以只声明 zh-CN。
        # 声明了 en-US 但界面没英文，认证时会被问「为什么英文用户看到中文」。
        "Languages": ["zh-CN"],
    }
    with open(配置路径, "w", encoding="utf-8", newline="\n") as f:
        json.dump(模板, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("已生成配置模板：%s" % 配置路径)


def _读exe版本(exe路径):
    """跑 `<exe> --内核 --版本` 读出打包产物里内核的版本号；读不到返回 ""。

    为什么用 exe 自己报版本、而不是读文件时间或 dist 里的 json：
    时间戳不可靠（复制/解压都会变），json 可能压根没被旧版打进去；
    让 exe 自己说「我是哪一版」是唯一可靠的内容指纹。
    """
    try:
        结果 = subprocess.run(
            [exe路径, "--内核", "--版本"],
            capture_output=True, timeout=60,
            env=dict(os.environ, PYTHONIOENCODING="utf-8",
                     **({"QT_QPA_PLATFORM": "offscreen"} if False else {})),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    出 = (结果.stdout or b"") + (结果.stderr or b"")
    文 = 出.decode("utf-8", "replace")
    # 输出形如「核语言 0.6.7（提交 b197b66）」，也可能带 Python 版本行。
    # **必须整段都是「数字.数字.数字」**：按空格切出来的 `0.6.7（提交`
    # 也有 2 个点、第一段也是数字，只校验第一段就会把它当成版本号
    # （2026-12-23 实测踩到：护栏报"exe 是 0.6.7（提交，与当前版本不一致"）。
    # **用 search 而不是 split/match**：输出是「核语言 0.6.7（提交 b197b66）」，
    # 全角括号不算空白字符，split() 切出来是 `0.6.7（提交`，整段正则匹配不上。
    模式 = re.compile(r"(?<![\d.])(\d+\.\d+\.\d+)(?![\d.])")

    def _找(行):
        匹 = 模式.search(行)
        return 匹.group(1) if 匹 else ""

    # **先只认「核语言」那一行**：输出里还有一行「Python 3.12.10」，
    # 单纯找第一个 x.y.z 会先命中 Python 版本（2026-12-23 实测）。
    for 行 in 文.splitlines():
        if "核语言" in 行:
            v = _找(行)
            if v:
                return v
    # 兜底：任意行里第一个版本号（老格式输出没有前缀时）
    for 行 in 文.splitlines():
        v = _找(行)
        if v:
            return v
    return ""


def 生成清单(配置, 版本四段):
    """生成 AppxManifest.xml 文本。

    字段对照（微软 MSIX 规范）：
      · Identity/Version 必须 **4 段**（0.3.7 → 0.3.7.0）
      · Identity/Publisher 必须和签名证书 Subject 一致
      · Application/EntryPoint 对桌面应用固定是 Windows.FullTrustApplication
      · 必须在 Capabilities 里声明 rescap:runFullTrust，否则起不来
    """
    语言们 = 配置.get("Languages") or ["zh-CN"]
    资源 = "\n".join(
        '    <Resource Language="%s" />' % x for x in 语言们)
    能力们 = 配置.get("Capabilities") or ["runFullTrust"]
    能力 = "\n".join(
        '    <rescap:Capability Name="%s" />' % x for x in 能力们)

    return f'''<?xml version="1.0" encoding="utf-8"?>
<!--
  核工坊 MSIX 清单 —— 由 测试/打包MSIX.py 生成，别手改。

  Identity 的三个值必须和 Partner Center 完全一致：
    Name       = 产品标识里的「包/Identity 名称」
    Publisher  = 签名证书的 Subject
    Version    = 4 段（应用版本 + 修订号 .0）
-->
<Package
    xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
    xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
    xmlns:uap10="http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
    xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
    IgnorableNamespaces="uap uap10 rescap">

  <Identity
      Name="{配置["IdentityName"]}"
      Publisher="{配置["Publisher"]}"
      Version="{版本四段}"
      ProcessorArchitecture="x64" />

  <Properties>
    <DisplayName>{配置.get("DisplayName", 应用名)}</DisplayName>
    <PublisherDisplayName>{配置.get("PublisherDisplayName", 发布者显示名)}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
    <Description>{配置.get("Description", 描述)}</Description>
  </Properties>

  <Dependencies>
    <!-- Windows 10 1809 起支持 MSIX；本项目用 PySide6 6.12，实测 1809+ 可用 -->
    <TargetDeviceFamily Name="Windows.Desktop"
                        MinVersion="10.0.17763.0"
                        MaxVersionTested="10.0.22621.0" />
  </Dependencies>

  <Resources>
{资源}
  </Resources>

  <Applications>
    <Application Id="App"
                 Executable="核工坊Qt.exe"
                 EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements
          DisplayName="{配置.get("DisplayName", 应用名)}"
          Description="{配置.get("Description", 描述)}"
          BackgroundColor="transparent"
          Square150x150Logo="Assets\\Square150x150Logo.png"
          Square44x44Logo="Assets\\Square44x44Logo.png">
        <uap:DefaultTile
            Wide310x150Logo="Assets\\Wide310x150Logo.png"
            Square310x310Logo="Assets\\Square310x310Logo.png" />
        <uap:SplashScreen Image="Assets\\SplashScreen.png" />
      </uap:VisualElements>
    </Application>
  </Applications>

  <Capabilities>
{能力}
  </Capabilities>
</Package>
'''


def 自检素材():
    """检查打包需要的素材齐不齐 —— **在打包之前**就报出来。"""
    问题 = []
    当前版本, _ = 读版本()   # 用于核对 onedir 里的 exe 是不是这一版

    # 1. 应用本体
    应用目录 = os.path.join(dist, "核工坊Qt")
    exe = os.path.join(应用目录, "核工坊Qt.exe")
    if not os.path.isdir(应用目录):
        问题.append("缺少 onedir 产物：%s" % 应用目录)
        问题.append("  先跑：python 测试/打包Qt.py --目录 --跳过测试")
    elif not os.path.isfile(exe):
        问题.append("onedir 目录里没有 核工坊Qt.exe")
    else:
        # **内容版本必须与本次要打的版本一致**：
        # 打包Qt.py 可能因为「工作区不干净」直接失败退出（EXIT=1）而没重建
        # onedir，dist/核工坊Qt/ 里还留着上一版的旧产物；只查 exe 是否存在会
        # 把旧内容打进新版本号的包（2026-12-23 实测：0.6.6 内容被装进 0.6.7 包）。
        实际版本 = _读exe版本(exe)
        if 实际版本 and 实际版本 != 当前版本:
            问题.append(
                "onedir 里的 exe 是 %s，与当前版本 %s 不一致 —— 那是旧产物。"
                % (实际版本, 当前版本))
            问题.append("  先重建：python 测试/打包Qt.py --目录 --跳过测试")
        elif not 实际版本:
            问题.append(
                "读不到 onedir 里 exe 的版本号（可能已损坏），拒绝打包。")

    # 2. 图标：清单要求的每个文件都要在
    必需 = [
        "StoreLogo.png", "Square44x44Logo.png", "Square150x150Logo.png",
        "Square310x310Logo.png", "Wide310x150Logo.png", "SplashScreen.png",
        # 缩放的也要（否则某些 DPI 下回退成默认灰块）
        "Square44x44Logo.scale-200.png", "Square150x150Logo.scale-200.png",
        "Square310x310Logo.scale-200.png", "Wide310x150Logo.scale-200.png",
        "Square44x44Logo.targetsize-16.png",
        "Square44x44Logo.targetsize-32.png",
        "Square44x44Logo.targetsize-48.png",
        "Square44x44Logo.targetsize-256.png",
        "LockScreenLogo.scale-100.png",
    ]
    缺图标 = [x for x in 必需
              if not os.path.isfile(os.path.join(图标目录, x))]
    if 缺图标:
        问题.append("缺图标 %d 个：%s" % (len(缺图标), "、".join(缺图标[:5])))
        问题.append("  先跑：python 测试/生成商店图标.py")

    # 3. 图标不能是透明底（用户明确要求白底）
    透明 = []
    if os.path.isdir(图标目录):
        from PIL import Image
        for 名 in os.listdir(图标目录):
            if not 名.endswith(".png"):
                continue
            im = Image.open(os.path.join(图标目录, 名))
            if im.mode in ("RGBA", "LA") or "transparency" in im.info:
                透明.append(名)
    if 透明:
        问题.append("图标带透明通道 %d 个（要求白底不透明）：%s"
                    % (len(透明), "、".join(透明[:3])))

    return 问题


def 组装(配置, 版本四段):
    """把 manifest + 图标 + 应用文件拼成 MSIX 源目录。"""
    if os.path.isdir(暂存):
        shutil.rmtree(暂存)
    os.makedirs(暂存)

    # 清单
    with open(os.path.join(暂存, "AppxManifest.xml"), "w",
              encoding="utf-8", newline="\n") as f:
        f.write(生成清单(配置, 版本四段))

    # 图标
    目标图标 = os.path.join(暂存, "Assets")
    os.makedirs(目标图标)
    for 名 in os.listdir(图标目录):
        if 名.endswith(".png"):
            shutil.copy2(os.path.join(图标目录, 名),
                         os.path.join(目标图标, 名))

    # 应用本体（onedir 整个目录平铺进包根）
    应用目录 = os.path.join(dist, "核工坊Qt")
    文件数 = 0
    for 根, 子目录, 文件 in os.walk(应用目录):
        # 不打包 __pycache__（没用到，纯占体积）
        子目录[:] = [d for d in 子目录 if d != "__pycache__"]
        相对 = os.path.relpath(根, 应用目录)
        目标目录 = 暂存 if 相对 == "." else os.path.join(暂存, 相对)
        os.makedirs(目标目录, exist_ok=True)
        for f in 文件:
            shutil.copy2(os.path.join(根, f), os.path.join(目标目录, f))
            文件数 += 1

    return 文件数


def 打包(配置, 版本四段, 版本原):
    文件数 = 组装(配置, 版本四段)
    print("组装完成：%d 个应用文件" % 文件数)

    产物 = os.path.join(dist, "核工坊-%s-x64.msix" % 版本原)
    if os.path.exists(产物):
        os.remove(产物)

    命令 = [MAKEAPPX, "pack", "/d", 暂存, "/p", 产物, "/o"]
    print("打包中（283 MB 要几分钟）…")
    结果 = subprocess.run(命令, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=1800)
    if 结果.returncode != 0:
        print("!! makeappx 失败")
        print((结果.stdout or "")[-1500:])
        print((结果.stderr or "")[-1500:])
        return None

    if not os.path.isfile(产物):
        print("!! makeappx 返回 0 但没生成文件")
        return None

    大小 = os.path.getsize(产物) / 1024 / 1024
    print("已生成：%s（%.1f MB）" % (产物, 大小))
    return 产物


def 签名按指纹(产物, 指纹):
    r"""用**证书存储里**的证书签名（不需要 pfx 文件）。

    `signtool sign /sha1 <指纹>` 会从 `Cert:\CurrentUser\My` 里找证书。
    比 `/f 证书.pfx` 省事，也不用担心 pfx 文件泄露。
    """
    if not os.path.isfile(SIGNTOOL):
        print("!! 找不到 signtool：%s" % SIGNTOOL)
        return False
    命令 = [SIGNTOOL, "sign", "/sha1", 指纹, "/fd", "SHA256", "/a", 产物]
    结果 = subprocess.run(命令, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600)
    if 结果.returncode != 0:
        print("!! 签名失败")
        print((结果.stdout or "")[-800:])
        print((结果.stderr or "")[-800:])
        return False
    print("签名完成（证书指纹 %s）" % 指纹[:16])
    return True


def 签名(产物, pfx, 密码=None):
    """用 signtool 签名（本地测试必需；商店会重新签）。"""
    if not os.path.isfile(SIGNTOOL):
        print("!! 找不到 signtool：%s" % SIGNTOOL)
        return False
    命令 = [SIGNTOOL, "sign", "/fd", "SHA256", "/a",
           "/f", pfx]
    if 密码:
        命令 += ["/p", 密码]
    命令.append(产物)
    结果 = subprocess.run(命令, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600)
    if 结果.returncode != 0:
        print("!! 签名失败")
        print((结果.stdout or "")[-800:])
        print((结果.stderr or "")[-800:])
        return False
    print("签名完成")
    return True


def 主():
    参数 = sys.argv[1:]

    if not os.path.isfile(MAKEAPPX):
        print("!! 找不到 makeappx：%s" % MAKEAPPX)
        print("   装 Windows SDK：https://developer.microsoft.com/windows/downloads/windows-sdk/")
        return 2

    版本原, 版本四段 = 读版本()
    包版本原 = 版本原
    if "--包版本" in 参数:
        i = 参数.index("--包版本")
        if i + 1 >= len(参数):
            print("--包版本 后面要跟版本号，例如 0.3.9.1")
            return 2
        包版本原 = 参数[i + 1].strip()
        if not re.match(r"^\d+(\.\d+){1,3}$", 包版本原):
            print("包版本格式不对：%s" % 包版本原)
            return 2
        段 = 包版本原.split(".")
        段 += ["0"] * (4 - len(段))
        版本四段 = ".".join(段[:4])
        print("包版本覆盖：%s → MSIX 版本 %s" % (包版本原, 版本四段))
    print("应用版本：%s → MSIX 版本 %s" % (版本原, 版本四段))

    # **自检要在 identity 检查之前** —— 它是「素材齐不齐」的检查，
    # 不需要商店 ID/证书。放后面会被 identity 挡住，没法单独跑。
    if "--自检" in 参数:
        # 顺手把配置模板生成出来（第一次跑时用户还没见过它）
        写配置模板()
        问题 = 自检素材()
        if 问题:
            print("素材自检：%d 处问题" % len(问题))
            for x in 问题:
                print("  " + x)
            return 1
        print("素材自检：全部齐全 ✅")
        return 0

    配置 = 读配置()
    if 配置 is None:
        写配置模板()
        print()
        print("!! 还没有可用的 identity.json。")
        print("   模板已生成：%s" % 配置路径)
        print("   填好 IdentityName 和 Publisher 再跑。")
        print()
        print("   想先打个包做本地测试？加 --占位：")
        print("     占位包能装能跑，但**不能上传商店**（Identity 不匹配会被拒）。")
        if "--占位" in 参数:
            配置 = json.load(open(配置路径, encoding="utf-8"))
            # **换成合法 ASCII 占位值** —— 模板里的 `待填.待填` 含中文，
            # makeappx 会拒（C00CE169）。占位包只用来验证打包流程。
            配置["IdentityName"] = "NuclearWorkshop.NuclearWorkshop"
            配置["Publisher"] = "CN=NuclearWorkshop"
            print("   （--占位 已指定：用 ASCII 占位 Identity，"
                  "**此包不能提交商店**）")
        else:
            return 1

    问题 = 自检素材()
    if 问题:
        print("素材不全，停止：")
        for x in 问题:
            print("  " + x)
        return 1

    产物 = 打包(配置, 版本四段, 包版本原)
    if 产物 is None:
        return 1

    # 可选签名：两种方式
    # ① --签名指纹 <SHA1>  → 从证书存储找（推荐，不用 pfx 文件）
    # ② --签名 <pfx>       → 从文件读（需要 /p 密码）
    if "--签名指纹" in 参数:
        i = 参数.index("--签名指纹")
        if i + 1 < len(参数):
            if not 签名按指纹(产物, 参数[i + 1].strip()):
                return 1

    if "--签名" in 参数:
        i = 参数.index("--签名")
        if i + 1 < len(参数):
            pfx = 参数[i + 1]
            密码 = None
            if "--密码" in 参数:
                j = 参数.index("--密码")
                if j + 1 < len(参数):
                    密码 = 参数[j + 1]
            if not 签名(产物, pfx, 密码):
                return 1

    print()
    print("下一步：")
    print("  1. 本地安装测试（需先信任证书）：")
    print("     Add-AppxPackage -Path \"%s\"" % 产物)
    print("  2. 上传到 Partner Center → 开始更新 → 程序包")
    print("  3. 填商店列表（文案见 商店素材/商店文案.md）")
    print()
    print("签名方式：")
    print("  python 测试/打包MSIX.py --签名指纹 <SHA1指纹>   # 用证书存储里的")
    print("  python 测试/打包MSIX.py --签名 证书.pfx         # 用 pfx 文件")
    return 0


if __name__ == "__main__":
    sys.exit(主())
