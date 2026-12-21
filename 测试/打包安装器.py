# -*- coding: utf-8 -*-
"""Windows 安装器脚本生成与打包前守卫（Inno Setup）。

方案比较（定案：桌面版用 Inno Setup，商店版继续用 MSIX）
------------------------------------------------------
* MSIX：适合 Microsoft Store 分发，自动更新由商店管；侧载需要证书信任，
  不能直接检测并提示关闭正在运行的旧进程，也不能简单用 /S 静默覆盖安装。
* Inno Setup：支持原位升级（UsePreviousAppDir + 同一 AppId）、覆盖安装、
  Restart Manager 请求关闭正在运行的旧版本并允许用户保存后关闭、原生 /S
  静默安装；卸载默认只删安装目录，保留 `%APPDATA%\\核工坊` 用户配置。
因此桌面安装包用 Inno Setup，商店包仍由 `打包MSIX.py` 生成。

用法：
    python 测试/打包安装器.py              # 生成 dist/核工坊-<版本>-setup.iss
    python 测试/打包安装器.py --检查       # 只跑打包前守卫
    python 测试/打包安装器.py --打包       # 调用 ISCC（本机需装 Inno Setup 6）
    python 测试/打包安装器.py --签名 证书.pfx  # 生成签名安装包（私钥不入库）
"""

import importlib.metadata
import os
import re
import shutil
import subprocess
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
if 根目录 not in sys.path:
    sys.path.insert(0, 根目录)

import 构建信息  # noqa: E402
import 更新检查  # noqa: E402

dist = os.path.join(根目录, "dist")


def 读版本():
    with open(os.path.join(根目录, "核.py"), encoding="utf-8") as f:
        源码 = f.read()
    m = re.search(r'^\s*版本\s*=\s*"([^"]+)"', 源码, re.M)
    if not m:
        raise SystemExit("读不到 核.py 的版本号")
    return m.group(1)


def 方案对比():
    return ("Inno Setup：桌面安装包（原位升级、/S 静默、Restart Manager 关旧进程、"
            "卸载保留用户配置、可选 signtool 签名）；MSIX：Microsoft Store 渠道继续复用。")


def _源可执行(根目录=根目录):
    文件夹版 = os.path.join(根目录, "dist", "核工坊Qt", "核工坊Qt.exe")
    单文件版 = os.path.join(根目录, "dist", "核工坊Qt.exe")
    if os.path.isfile(文件夹版):
        return 文件夹版, os.path.dirname(文件夹版)
    if os.path.isfile(单文件版):
        return 单文件版, os.path.dirname(单文件版)
    return "", ""


def 检查前置(版本=None, 根目录=根目录, 签名文件=None):
    """打包前守卫：版本、产物、构建清单、SBOM、PyInstaller 与可选签名。"""
    版本 = 版本 or 读版本()
    问题 = []
    提示 = []
    if 更新检查.解析版本(版本) is None:
        问题.append("版本号不是有效的三段版本：%r" % (版本,))
    可执行, _ = _源可执行(根目录)
    if not 可执行:
        问题.append("找不到 dist/核工坊Qt/核工坊Qt.exe（请先运行 测试/打包Qt.py）")
    清单 = 构建信息.读清单(os.path.join(根目录, "dist"))
    if not 清单:
        问题.append("dist/构建清单.json 不存在（请先运行 测试/打包Qt.py）")
    elif 可执行:
        预期 = {os.path.basename(可执行): 构建信息.算文件哈希(可执行)}
        问题.extend(构建信息.校验清单(清单, 版本, 预期))
    sbom们 = []
    d = os.path.join(根目录, "dist")
    if os.path.isdir(d):
        sbom们 = [名 for 名 in os.listdir(d)
                 if "sbom" in 名.lower() and 名.lower().endswith(".json")]
    if not sbom们:
        问题.append("dist/ 缺少 SBOM JSON（请先运行 测试/生成SBOM.py）")
    try:
        importlib.metadata.version("pyinstaller")
    except (importlib.metadata.PackageNotFoundError, ValueError):
        问题.append("当前环境未安装 PyInstaller")
    if 签名文件:
        if not os.path.isfile(签名文件):
            问题.append("签名文件不存在：%s" % 签名文件)
        if not os.path.isfile(os.path.join(根目录, "dist", "核工坊Qt", "核工坊Qt.exe")):
            提示.append("单文件版也可签名，但 Inno 安装器默认使用文件夹版产物")
    else:
        提示.append("未指定证书，将生成未签名安装包（可在发布前用 signtool 签名）")
    return 问题, 提示


def 生成ISS(版本, 源目录, 输出目录=None, 输出文件名=None, 签名=None):
    """生成 Inno Setup 脚本；不含任何私钥或密码。"""
    输出目录 = 输出目录 or os.path.join(根目录, "dist")
    输出文件名 = 输出文件名 or ("HeLanguage-%s-setup" % 版本)
    四段 = 版本.split(".")
    四段 += ["0"] * (4 - len(四段))
    版本四 = ".".join(四段[:4])
    图标 = os.path.join(根目录, "素材", "核图标.ico")
    签名行 = ""
    if 签名:
        签名行 = "\n; 可选签名：在构建机上运行 signtool 签名输出文件\nSignTool=signtool sign /fd SHA256 /f %s $f\n" % 签名
    return """\
; 由 测试/打包安装器.py 自动生成，请勿手改
; 桌面版安装器：原位升级 / 覆盖安装 / /S 静默 / 卸载保留用户配置
{签名}
[Setup]
AppId={{8E4B0E3F-5D61-4E2A-9F0B-7C1A2D3E4F50}}
AppName=核工坊
AppVersion={版本}
VersionInfoVersion={版本四}
AppPublisher=小核桃
DefaultDirName={{localappdata}}\\Programs\\核工坊
DefaultGroupName=核工坊
PrivilegesRequired=lowest
UsePreviousAppDir=yes
DirExistsWarning=no
DisableProgramGroupPage=yes
OutputDir={输出目录}
OutputBaseFilename={输出文件名}
SetupIconFile={图标}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=核工坊Qt.exe
RestartApplications=no
UninstallDisplayName=核工坊
UninstallDisplayIcon={{app}}\\核工坊Qt.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "{源目录}\\*"; DestDir: "{{app}}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{{autoprograms}}\\核工坊"; Filename: "{{app}}\\核工坊Qt.exe"
Name: "{{autodesktop}}\\核工坊"; Filename: "{{app}}\\核工坊Qt.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: unchecked

[Run]
Filename: "{{app}}\\核工坊Qt.exe"; Description: "启动核工坊"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 只删安装目录内由安装器创建的文件；不触碰 {{userappdata}}\\核工坊（用户配置与错误记录）。
Type: filesandordirs; Name: "{{app}}\\__pycache__"
""".format(
        签名=签名行, 版本=版本, 版本四=版本四, 输出目录=输出目录,
        输出文件名=输出文件名, 图标=图标, 源目录=源目录,
    )


def 找ISCC():
    环境 = os.environ.get("ISCC")
    for 路径 in (
        环境,
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
        shutil.which("ISCC"),
    ):
        if 路径 and os.path.isfile(路径):
            return 路径
    return ""


def 主():
    参数 = sys.argv[1:]
    版本 = 读版本()
    签名文件 = None
    if "--签名" in 参数:
        位置 = 参数.index("--签名")
        if 位置 + 1 >= len(参数):
            print("--签名 后面要跟 pfx 文件路径")
            return 1
        签名文件 = os.path.abspath(参数[位置 + 1])
    问题, 提示 = 检查前置(版本, 签名文件=签名文件)
    for 项 in 提示:
        print("提示：%s" % 项)
    if 问题:
        print("\n安装器打包前守卫未通过：")
        for 项 in 问题:
            print("  × %s" % 项)
        return 1
    if "--检查" in 参数:
        print("安装器前置检查通过（%s）" % 方案对比())
        return 0
    _可执行, 源目录 = _源可执行()
    脚本路径 = os.path.join(dist, "核工坊-%s-setup.iss" % 版本)
    os.makedirs(dist, exist_ok=True)
    with open(脚本路径, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(生成ISS(版本, 源目录, 签名=签名文件))
    print("已生成安装器脚本：%s" % 脚本路径)
    if "--打包" not in 参数:
        print("未指定 --打包，仅生成脚本；本机需安装 Inno Setup 6 才能编译。")
        return 0
    iscc = 找ISCC()
    if not iscc:
        print("找不到 ISCC.exe（Inno Setup 6）。安装后可重试，或直接把 .iss 交给打包机。")
        return 2
    r = subprocess.run([iscc, 脚本路径], cwd=根目录)
    return 0 if r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(主())