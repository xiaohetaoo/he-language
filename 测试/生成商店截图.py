# -*- coding: utf-8 -*-
"""生成 Microsoft Store 用的截图（1920×1080）。

商店要求
--------
- 尺寸：**1920×1080** 或 1366×768（16:9）
- 至少 1 张，最多 10 张
- PNG / JPG，**不能有透明通道**
- 不能有水印、边框、外部设备框

为什么用 1280×720 的逻辑尺寸
----------------------------
本机 DPI 缩放是 **1.5**：`窗口.grab()` 返回的是**设备像素**，
所以逻辑 1280×720 → 物理 1920×1080 刚好。

之前 `截图/` 里那些是 1500×940 → 2250×1410（1.60:1），
比例和尺寸都不符合商店要求，不能直接用。

用法：python 测试/生成商店截图.py
输出：商店素材/截图/
"""
import os
import shutil
import sys
import tempfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
输出 = os.path.join(根目录, "商店素材", "截图")
sys.argv = [sys.argv[0]]
sys.path.insert(0, 根目录)

#: 目标物理尺寸
目标宽, 目标高 = 1920, 1080

from PySide6.QtWidgets import QApplication  # noqa: E402

import 核工坊Qt  # noqa: E402

记 = []


def 等(应用, 次=20):
    for _ in range(次):
        应用.processEvents()


def 存(控件, 名, 应用=None):
    if 应用:
        等(应用, 14)
    图 = 控件.grab().toImage()
    路径 = os.path.join(输出, 名 + ".png")
    图.save(路径)
    记.append((名, 图.width(), 图.height()))
    print("  ok  %-28s %dx%d" % (名, 图.width(), 图.height()), flush=True)
    return 图


def 居中画布(控件, 名, 应用, 底色="#1E1F22"):
    """把控件截图居中放到 1920×1080 画布上。

    对话框内容少，硬拉成全屏会散架（控件挤左上角、中间大片空白）。
    商店要求 1920×1080，所以用「自然尺寸 + 居中画布」：
    看着像一张应用窗口截图，而不是被拉变形的全屏图。
    """
    from PIL import Image
    等(应用, 14)
    图 = 控件.grab().toImage()
    临时 = os.path.join(输出, "_临时_" + 名 + ".png")
    图.save(临时)

    控件图 = Image.open(临时).convert("RGB")
    r, g, b = (int(底色[1:3], 16), int(底色[3:5], 16), int(底色[5:7], 16))
    画布 = Image.new("RGB", (目标宽, 目标高), (r, g, b))
    # 超出画布就等比缩小
    比 = min(1.0, (目标宽 - 80) / 控件图.width,
             (目标高 - 80) / 控件图.height)
    if 比 < 1.0:
        控件图 = 控件图.resize(
            (int(控件图.width * 比), int(控件图.height * 比)),
            Image.LANCZOS)
    位置 = ((目标宽 - 控件图.width) // 2, (目标高 - 控件图.height) // 2)
    画布.paste(控件图, 位置)
    画布.save(os.path.join(输出, 名 + ".png"))
    os.remove(临时)

    记.append((名, 目标宽, 目标高))
    print("  ok  %-28s %dx%d（控件 %dx%d 居中）"
          % (名, 目标宽, 目标高, 控件图.width, 控件图.height), flush=True)


def 主():
    if os.path.isdir(输出):
        shutil.rmtree(输出, ignore_errors=True)
    os.makedirs(输出, exist_ok=True)

    应用 = QApplication.instance() or QApplication(sys.argv)

    # **先备一个干净的项目目录**，用它当项目根截图。
    # 直接用仓库根会把「软著 / 测试 / 版本 / 截图审查」这些开发目录
    # 暴露在商店页上 —— 既不专业也泄露内部信息。
    # 用户装完第一次用，看到的就是这种「一个项目 + 几个例子」的结构。
    # 目录名要像**真实用户的项目名** —— 这个字符串会出现在
    # 顶行、项目树根、状态栏三处，写成「商店截图项目」等于告诉用户这是摆拍
    干净项目 = os.path.join(tempfile.gettempdir(), "核语言示例")
    if os.path.isdir(干净项目):
        shutil.rmtree(干净项目, ignore_errors=True)
    os.makedirs(干净项目)
    shutil.copytree(os.path.join(根目录, "例子"),
                    os.path.join(干净项目, "例子"))

    窗 = 核工坊Qt.主窗()
    # 逻辑 1280x720 → 物理 1920x1080（DPI 1.5）
    窗.resize(1280, 720)
    窗.show()
    等(应用, 26)

    # **关掉启动时自动建的那个「未命名」空白标签** ——
    # 截图里有它显得多余（标签栏一半是空的），
    # 而且真实用户打开文件后一般也会把它关掉。
    待关 = list(getattr(窗, "文档集", []) or [])
    for 编 in 待关:
        if not getattr(编, "文件路径", None) and not getattr(编, "已改", False):
            try:
                窗.关闭文档(编, 强制=True)
            except Exception:  # noqa: BLE001 - 关不掉就留着，不影响截图
                pass
    等(应用, 12)

    窗.装载项目树(干净项目, 记住=False)
    等(应用, 20)

    # —— 1. 深色主界面（打开一个有代表性的例子）——
    窗.换主题("深色")
    窗.打开(os.path.join(干净项目, "例子", "03_容器与函数.xht"))
    等(应用, 24)
    存(窗, "01_主界面_深色", 应用)

    # —— 2. 浅色主界面 ——
    窗.换主题("浅色")
    等(应用, 18)
    存(窗, "02_主界面_浅色", 应用)

    # —— 3. 运行结果（**真跑一次**，输出全部来自真实执行）——
    #
    # 以前这里是硬编码的假输出（「核> 3」「运行完成 0.12 秒」），
    # 但打开的那个 `01_你好.xht` 只会打「你好世界」—— 商店截图里
    # 放程序不会产生的输出是虚假宣传。现在真跑，等真实结果。
    窗.换主题("深色")
    窗.打开(os.path.join(干净项目, "例子", "03_容器与函数.xht"))
    等(应用, 18)
    窗.清空控制台()
    等(应用, 6)
    窗.运行()
    # 轮询等「运行完成」出现（最多 30 秒）
    import time as _时间
    截止 = _时间.time() + 30
    while _时间.time() < 截止:
        应用.processEvents()
        _时间.sleep(0.05)
        文本 = 窗.控制台.toPlainText() if hasattr(窗, "控制台") else ""
        if "运行完成" in 文本 or "错误" in 文本:
            break
    等(应用, 10)
    _实际 = 窗.控制台.toPlainText()[:120].replace("\n", " / ")
    print("     控制台实际内容：%s" % _实际, flush=True)
    存(窗, "03_运行结果", 应用)

    # —— 4. 语法对照表（**功能特写**，不是主界面重复）——
    #
    # 整窗截图里对照表只占右侧 420px（1920 里的一条），
    # 商店缩略图看不清内容 —— 而这是本应用最有辨识度的特色。
    # 所以单独截面板、放大到接近画布高度、居中展示。
    窗.打开(os.path.join(干净项目, "例子", "07_类与对象.xht"))
    等(应用, 18)
    窗.清空控制台()
    等(应用, 6)
    if hasattr(窗, "对照框"):
        等(应用, 14)
        面板图 = 窗.对照框.grab().toImage()
        临时 = os.path.join(输出, "_临时_对照表.png")
        面板图.save(临时)

        from PIL import Image
        图 = Image.open(临时).convert("RGB")
        # 放大到高度约占画布 92%，宽度按比例（但不超过画布 62%）
        _希望高 = int(1080 * 0.92)
        比 = _希望高 / 图.height
        if 图.width * 比 > 1920 * 0.62:
            比 = (1920 * 0.62) / 图.width
        图 = 图.resize((int(图.width * 比), int(图.height * 比)),
                      Image.LANCZOS)
        画布 = Image.new("RGB", (1920, 1080), (0x1E, 0x1F, 0x22))
        画布.paste(图, ((1920 - 图.width) // 2, (1080 - 图.height) // 2))
        画布.save(os.path.join(输出, "04_语法对照表.png"))
        os.remove(临时)
        记.append(("04_语法对照表", 1920, 1080))
        print("  ok  %-28s 1920x1080（面板放大 %dx%d 居中）"
              % ("04_语法对照表", 图.width, 图.height), flush=True)

    # —— 5. 空状态（欢迎页）——
    # `窗.新建()` 是**新建文档**，不是欢迎页。
    # 欢迎页是「一个文档都没有」时才显示 —— 所以要关闭全部文档。
    窗.清空控制台()
    for 编 in list(getattr(窗, "文档集", []) or []):
        try:
            窗.关闭文档(编, 强制=True)
        except Exception:  # noqa: BLE001 - 关不掉就跳过
            pass
    等(应用, 20)
    if getattr(窗, "当前", None) is not None:
        print("  !!  还有文档没关掉，欢迎页可能不显示", flush=True)
    存(窗, "05_欢迎页", 应用)

    # —— 6. 设置窗口 ——
    try:
        import 设置窗口Qt
        框 = 设置窗口Qt.设置对话框(窗)
        # **用对话框自己的自然尺寸**，不硬拉 —— 硬拉到全屏会散架
        # （内容少、控件挤左上角、中间大片空白）
        提示 = 框.sizeHint()
        框.resize(max(760, 提示.width()), max(580, 提示.height()))
        框.show()
        居中画布(框, "06_设置", 应用)
        框.close()
    except Exception as e:  # noqa: BLE001
        print("  !!  设置窗口截图失败：%s" % e)

    # =====================================================================
    print()
    print("== 校验 ==")
    坏 = []
    from PIL import Image
    for 名, 宽, 高 in 记:
        路径 = os.path.join(输出, 名 + ".png")
        im = Image.open(路径)
        if im.size != (目标宽, 目标高):
            坏.append("%s 尺寸 %dx%d（应为 %dx%d）"
                      % (名, im.width, im.height, 目标宽, 目标高))
        if im.mode in ("RGBA", "LA") or "transparency" in im.info:
            坏.append("%s 有透明通道（商店要求不透明）" % 名)
    if 坏:
        print("  !! %d 处不符合商店要求：" % len(坏))
        for x in 坏:
            print("     " + x)
        print()
        print("  说明：如果尺寸不对，是 DPI 缩放不是 1.5。")
        print("  实际抓到的尺寸见上面每行的输出；调 目标宽/目标高 或 窗.resize 的值。")
        return 1
    print("  ok  %d 张全部 1920x1080、不透明" % len(记))

    # 清理临时项目
    shutil.rmtree(干净项目, ignore_errors=True)
    return 0


sys.exit(主())
