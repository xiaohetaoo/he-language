# -*- coding: utf-8 -*-
"""提交前核验：微软商店材料是否齐全、是否符合规范。

这条检查是为了「给证据不要给结论」（协作规则 0.3）——
用户明早看到的应该是一张能核对的表，不是「我检查过了」。

用法：python 测试/查商店素材.py
"""
import json
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
商店 = os.path.join(根目录, "商店素材")

sys.path.insert(0, 根目录)
sys.path.insert(0, 这里)

from PIL import Image  # noqa: E402

from 测试工具 import 检查器  # noqa: E402

验 = 检查器("查商店素材")

问题 = []
项 = []


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


print("--- 一、目录与文档 ---")
for 名 in ("说明.md", "商店文案.md", "隐私政策.md", "待办事项.md",
           "identity.json"):
    检(os.path.isfile(os.path.join(商店, 名)), "有 %s" % 名)

print("--- 二、图标 41 个、全白底、尺寸对 ---")
图标目录 = os.path.join(商店, "图标")
图标们 = [f for f in os.listdir(图标目录)
          if f.endswith(".png")] if os.path.isdir(图标目录) else []
检(len(图标们) == 41, "图标数 = 41（实际 %d）" % len(图标们))

# MSIX 清单引用的 6 个基础图必须有
必需 = ["StoreLogo.png", "Square44x44Logo.png", "Square150x150Logo.png",
        "Square310x310Logo.png", "Wide310x150Logo.png", "SplashScreen.png"]
缺 = [x for x in 必需 if x not in 图标们]
检(not 缺, "MSIX 清单引用的 6 张基础图都在", "缺：%s" % 缺)

透明 = []
尺寸错 = []
for 名 in 图标们:
    im = Image.open(os.path.join(图标目录, 名))
    if im.mode != "RGB":
        透明.append("%s(%s)" % (名, im.mode))
    # MSIX 要求正方形或已知宽高比；只查文件非空
    if im.width < 16 or im.height < 16:
        尺寸错.append(名)
检(not 透明, "全部图标是 RGB 无 alpha（白底不透明）",
   "带 alpha：%s" % "、".join(透明[:5]))
检(not 尺寸错, "没有过小的图标", "过小：%s" % 尺寸错)

print("--- 三、截图 6 张、1920x1080、不透明 ---")
图目录 = os.path.join(商店, "截图")
图们 = sorted(f for f in os.listdir(图目录)
              if f.endswith(".png")) if os.path.isdir(图目录) else []
检(len(图们) == 6, "截图数 = 6（实际 %d）" % len(图们))
坏 = []
for 名 in 图们:
    im = Image.open(os.path.join(图目录, 名))
    if im.size != (1920, 1080):
        坏.append("%s %dx%d" % (名, im.width, im.height))
    if im.mode in ("RGBA", "LA") or "transparency" in im.info:
        坏.append("%s 有透明" % 名)
检(not 坏, "6 张全部 1920x1080 且不透明", "；".join(坏))

print("--- 四、identity.json 格式 ---")
try:
    配置 = json.load(open(os.path.join(商店, "identity.json"),
                          encoding="utf-8"))
except (OSError, ValueError) as e:
    检(False, "identity.json 能读", str(e))
    配置 = {}
import re  # noqa: E402
名 = (配置.get("IdentityName") or "").strip()
# 「待填.待填」是模板占位（含中文）—— 不算格式错误，算「还没填」
_是待填 = ("待填" in 名) or (not 名)
检(bool(re.match(r"^[-.A-Za-z0-9]+$", 名)) or _是待填,
   "IdentityName 是 ASCII（或还是占位）", repr(名))
发 = (配置.get("Publisher") or "").strip()
检(not 发 or 发.startswith(("CN=", "O=")),
   "Publisher 是 X500 格式（或还没填）", repr(发))
检(配置.get("Languages") == ["zh-CN"],
   "Languages 只声明 zh-CN（界面只有中文）",
   repr(配置.get("Languages")))

# 占位值是**预期的等待状态**，不是错误 —— 只有用户能在 Partner Center
# 拿到真实 Identity，这里不该把它算成「素材有问题」。
# 但要醒目提示，免得以为可以直接上传。
#
# 注意：占位值不是「待填」两个字（那个会被 makeappx 拒），
# 所以模板里用的是合法的 ASCII 占位 `NuclearWorkshop.NuclearWorkshop`。
# 判断要按**这个具体值**来，不能搜「待填」。
_占位名 = "NuclearWorkshop.NuclearWorkshop"
_占位发 = "CN=NuclearWorkshop"
_待填 = (名 == _占位名) or (发 == _占位发) or _是待填
if _待填:
    项.append(("待办", "identity.json 仍是**占位值**（%s / %s）——"
                     " 需要填真实值，见 待办事项.md 第 1、2 节"
                     % (名 or "空", 发 or "空")))

print("--- 五、MSIX 产物 ---")
dist = os.path.join(根目录, "dist")
msix们 = [f for f in os.listdir(dist)
          if f.endswith(".msix")] if os.path.isdir(dist) else []
if not msix们:
    项.append(("待办", "dist/ 里还没有 .msix 包 —— 跑 python 测试/打包MSIX.py 生成"))
else:
    检(True, "dist/ 里有 .msix 包", "、".join(msix们))
for f in msix们:
    大小 = os.path.getsize(os.path.join(dist, f)) / 1024 / 1024
    检(大小 > 50, "%s 大小合理（%.1f MB）" % (f, 大小))

print("--- 六、打包/生成脚本 ---")
for 名 in ("生成商店图标.py", "生成商店截图.py", "打包MSIX.py"):
    检(os.path.isfile(os.path.join(这里, 名)), "有 测试/%s" % 名)

print("--- 七、docs/（GitHub Pages 隐私政策托管）---")
文档 = os.path.join(根目录, "docs")
for 名 in ("privacy.md", "index.md", "说明.md"):
    检(os.path.isfile(os.path.join(文档, 名)), "有 docs/%s" % 名)
if os.path.isfile(os.path.join(文档, "privacy.md")):
    正文 = open(os.path.join(文档, "privacy.md"), encoding="utf-8").read()
    检("不收集" in 正文 and "不联网" in 正文,
       "隐私政策有实质内容（讲清不收集/默认不联网）",
       "长度 %d 字符" % len(正文))

print("--- 八、证书与签名 ---")
import subprocess  # noqa: E402
import shutil  # noqa: E402

# 证书在不在：**用 certutil，不用 PowerShell**
# `Cert:` 是 PowerShell 的提供程序驱动器，在 `-NoProfile -Command` 的
# 独立进程里不注册（本机实测报 Cannot find drive）。
# certutil 是 Windows 自带命令，不依赖会话状态，可靠。
指纹 = ""
try:
    查 = subprocess.run(["certutil", "-user", "-store", "My"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=30)
    输出 = 查.stdout or ""
    if "NuclearWorkshop" in 输出:
        # certutil 的指纹行形如「证书哈希(sha1): abc123...」
        for 行 in 输出.split("\n"):
            if "sha1" in 行.lower():
                段 = 行.split(":")
                if len(段) >= 2:
                    候选 = 段[-1].strip().replace(" ", "")
                    if len(候选) >= 40:
                        指纹 = 候选
                        break
except (OSError, subprocess.SubprocessError):
    输出 = ""
检("NuclearWorkshop" in 输出, "证书存储里有 NuclearWorkshop 证书",
   ("指纹 %s" % 指纹[:16]) if 指纹 else "certutil 没查到")

# 包里有签名文件
签名文件 = []
MK = os.path.join("C:\\Program Files (x86)\\Windows Kits\\10\\bin",
                  "10.0.26100.0", "x64", "makeappx.exe")
for f in msix们:
    d = os.path.join(dist, "_查签名")
    shutil.rmtree(d, ignore_errors=True)
    try:
        subprocess.run([MK, "unpack", "/p", os.path.join(dist, f),
                        "/d", d, "/o"],
                       capture_output=True, timeout=300)
        if os.path.isfile(os.path.join(d, "AppxSignature.p7x")):
            签名文件.append(f)
    except (OSError, subprocess.SubprocessError):
        pass
    finally:
        shutil.rmtree(d, ignore_errors=True)
if not msix们:
    项.append(("待办", "还没有 MSIX 包，签名检查跳过"))
else:
    检(bool(签名文件), "MSIX 包已签名（有 AppxSignature.p7x）",
       ("已签：%s" % "、".join(签名文件)) if 签名文件 else "没有签名文件")

print()
for 状态, 说明 in 项:
    print("  %-3s %s" % (状态, 说明))
print()
sys.exit(验.结束())
