# -*- coding: utf-8 -*-
"""生成 Microsoft Store（MSIX）需要的全部图标尺寸 —— **白底**。

为什么必须加白底
----------------
`素材/核图标.png` 是 530×470 的**透明底**图。直接用会有两个问题：

1. **深色主题下看不清**：图标里的立方体有白色边框和白色棱，
   透明底在深色任务栏/开始菜单上会和背景混在一起。
2. **微软的 Logo 规范要求不透明背景**：MSIX 的 Square/Wide Logo
   会平铺在各种背景上（开始菜单磁贴、商店页、任务栏），
   透明底会被系统背景色穿透，观感不可控。

所以统一补白底 —— 和桌面版 exe 在浅色环境下的观感一致。

尺寸清单
--------
MSIX 用 `Scale-xxx` 命名做资源缩放（系统按 DPI 自动挑），
`targetsize-xx` 是任务栏/开始菜单按**精确像素**挑的那几个。
两套都要给，缺的会被系统回退成默认模板（表现为一个灰块）。

    命名                     尺寸
    Square44x44Logo.scale-100    44
    Square44x44Logo.scale-200    88
    Square44x44Logo.targetsize-16 16
    ...（完整清单见 尺寸表）

设计规范
--------
- 方形 Logo：内容占 **66%**，四周留白 17%（微软的建议值，避免贴边被裁）
- 宽屏 Logo（310×150）：内容高度占 80%，水平居中
- 全部 RGB（无 alpha），白底 `#FFFFFF`

用法：python 测试/生成商店图标.py
输出：商店素材/图标/
"""
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
输出 = os.path.join(根目录, "商店素材", "图标")

sys.path.insert(0, 根目录)

from PIL import Image  # noqa: E402

源 = os.path.join(根目录, "素材", "核图标.png")

#: 白底颜色
白 = (255, 255, 255)


def 白底正方(图, 目标边, 内容占比=0.66):
    """把一张图补成正方形、白底，内容居中且占 `内容占比`。"""
    内容边 = max(1, int(目标边 * 内容占比))
    # 等比缩放到内容区（保持宽高比）
    比 = min(内容边 / 图.width, 内容边 / 图.height)
    新尺寸 = (max(1, int(图.width * 比)), max(1, int(图.height * 比)))
    缩好 = 图.resize(新尺寸, Image.LANCZOS)
    # 白底画布
    画布 = Image.new("RGB", (目标边, 目标边), 白)
    # 居中粘贴（用自身当 mask 处理透明像素）
    位置 = ((目标边 - 新尺寸[0]) // 2, (目标边 - 新尺寸[1]) // 2)
    画布.paste(缩好, 位置, 缩好 if 缩好.mode == "RGBA" else None)
    return 画布


def 白底宽屏(图, 宽, 高, 内容占比=0.80):
    """宽屏 Logo：内容按高度占 `内容占比`，水平垂直都居中。"""
    内容高 = max(1, int(高 * 内容占比))
    比 = 内容高 / 图.height
    新尺寸 = (max(1, int(图.width * 比)), 内容高)
    缩好 = 图.resize(新尺寸, Image.LANCZOS)
    画布 = Image.new("RGB", (宽, 高), 白)
    位置 = ((宽 - 新尺寸[0]) // 2, (高 - 新尺寸[1]) // 2)
    画布.paste(缩好, 位置, 缩好 if 缩好.mode == "RGBA" else None)
    return 画布


#: (文件名, 宽, 高, 类型) —— 类型：方 / 宽
尺寸表 = [
    # —— Square44x44Logo：开始菜单列表、任务栏 ——
    ("Square44x44Logo.png", 44, 44, "方"),
    ("Square44x44Logo.scale-100.png", 44, 44, "方"),
    ("Square44x44Logo.scale-125.png", 55, 55, "方"),
    ("Square44x44Logo.scale-150.png", 66, 66, "方"),
    ("Square44x44Logo.scale-200.png", 88, 88, "方"),
    ("Square44x44Logo.scale-400.png", 176, 176, "方"),
    ("Square44x44Logo.targetsize-16.png", 16, 16, "方"),
    ("Square44x44Logo.targetsize-24.png", 24, 24, "方"),
    ("Square44x44Logo.targetsize-32.png", 32, 32, "方"),
    ("Square44x44Logo.targetsize-48.png", 48, 48, "方"),
    ("Square44x44Logo.targetsize-256.png", 256, 256, "方"),

    # —— Square150x150Logo：开始菜单中等磁贴 ——
    ("Square150x150Logo.png", 150, 150, "方"),
    ("Square150x150Logo.scale-100.png", 150, 150, "方"),
    ("Square150x150Logo.scale-125.png", 188, 188, "方"),
    ("Square150x150Logo.scale-150.png", 225, 225, "方"),
    ("Square150x150Logo.scale-200.png", 300, 300, "方"),
    ("Square150x150Logo.scale-400.png", 600, 600, "方"),

    # —— Square310x310Logo：开始菜单大磁贴 ——
    ("Square310x310Logo.png", 310, 310, "方"),
    ("Square310x310Logo.scale-100.png", 310, 310, "方"),
    ("Square310x310Logo.scale-125.png", 388, 388, "方"),
    ("Square310x310Logo.scale-150.png", 465, 465, "方"),
    ("Square310x310Logo.scale-200.png", 620, 620, "方"),

    # —— Wide310x150Logo：开始菜单宽磁贴 ——
    ("Wide310x150Logo.png", 310, 150, "宽"),
    ("Wide310x150Logo.scale-100.png", 310, 150, "宽"),
    ("Wide310x150Logo.scale-125.png", 388, 188, "宽"),
    ("Wide310x150Logo.scale-150.png", 465, 225, "宽"),
    ("Wide310x150Logo.scale-200.png", 620, 300, "宽"),

    # —— StoreLogo：商店页与应用列表 ——
    ("StoreLogo.png", 50, 50, "方"),
    ("StoreLogo.scale-100.png", 50, 50, "方"),
    ("StoreLogo.scale-125.png", 63, 63, "方"),
    ("StoreLogo.scale-150.png", 75, 75, "方"),
    ("StoreLogo.scale-200.png", 100, 100, "方"),

    # —— SplashScreen：启动画面 ——
    ("SplashScreen.png", 620, 300, "宽"),
    ("SplashScreen.scale-100.png", 620, 300, "宽"),
    ("SplashScreen.scale-125.png", 775, 375, "宽"),
    ("SplashScreen.scale-150.png", 930, 450, "宽"),
    ("SplashScreen.scale-200.png", 1240, 600, "宽"),

    # —— LockScreenLogo：锁屏 ——
    ("LockScreenLogo.scale-100.png", 24, 24, "方"),
    ("LockScreenLogo.scale-125.png", 30, 30, "方"),
    ("LockScreenLogo.scale-150.png", 36, 36, "方"),
    ("LockScreenLogo.scale-200.png", 48, 48, "方"),
]


def 主():
    if not os.path.isfile(源):
        print("找不到源图标：%s" % 源)
        return 1
    os.makedirs(输出, exist_ok=True)

    原 = Image.open(源).convert("RGBA")
    print("源：%s（%dx%d）" % (源, 原.width, 原.height))
    print()

    做了 = 0
    for 名, 宽, 高, 类 in 尺寸表:
        if 类 == "方":
            图 = 白底正方(原, 宽)
        else:
            图 = 白底宽屏(原, 宽, 高)
        图.save(os.path.join(输出, 名), "PNG", optimize=True)
        做了 += 1
        print("  %-38s %dx%d" % (名, 宽, 高))

    print()
    print("共 %d 个文件，输出到 %s" % (做了, 输出))

    # ---- 自检：全部白底不透明、尺寸正确 ----
    print()
    print("== 自检 ==")
    坏 = []
    for 名, 宽, 高, _类 in 尺寸表:
        路径 = os.path.join(输出, 名)
        im = Image.open(路径)
        if im.size != (宽, 高):
            坏.append("%s 尺寸 %r != (%d,%d)" % (名, im.size, 宽, 高))
        if im.mode != "RGB":
            坏.append("%s 模式 %s（应为 RGB，不带 alpha）" % (名, im.mode))
        # 四角必须白
        for 点 in ((0, 0), (宽 - 1, 0), (0, 高 - 1), (宽 - 1, 高 - 1)):
            r, g, b = im.getpixel(点)
            if (r, g, b) != 白:
                坏.append("%s 角 %r 不是白色：%r" % (名, 点, (r, g, b)))
                break
    if 坏:
        print("  !! %d 处问题" % len(坏))
        for x in 坏[:10]:
            print("     " + x)
        return 1
    print("  ok  %d 个文件全部：尺寸正确 / RGB 无 alpha / 四角白底" % len(尺寸表))
    return 0


sys.exit(主())
