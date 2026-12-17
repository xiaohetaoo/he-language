# AI 提示词：核工坊 0.6.0 上传操作（GitHub）

> **这份文件的用途**：把「上传到 GitHub」这一步交给另一个 AI 执行。
> 你（另一个 AI）读完这份就动手，**不需要问用户**，除非撞到「铁律」里的事。
>
> 生成时间：2026-12-09（2026-12-17 按 0.6.0 更新）
> 项目路径：`D:\dsh\dsh5`
> 仓库：`xiaohetao/he-language`
>
> ⚠️ **这是 GitHub 上传提示词**；提交 **Microsoft Store** 请用
> `AI提示词_微软商店提交.md`（那份是 0.6.0 时写的，更新）。
> 文件里凡涉及 commit hash 的地方都已改成**动态检查** ——
> 实际以 `git log --oneline origin/main..HEAD` 的**当前输出**为准。

---

## 一、你是谁、要做什么

你是执行者。任务：把**已经做好的**核工坊 0.6.0 发布材料传上去。

**你不负责写代码、不负责改功能。** 只做上传 + 验证 + 汇报。

上传目标有 4 个：

| # | 目标 | 你能做吗 |
|---|---|---|
| 1 | GitHub（代码 + tag + Release） | ✅ 能 |
| 2 | GitHub Pages（隐私政策） | ✅ 能 |
| 3 | Microsoft Store（MSIX 包） | ❌ **做不了，只能指导** |
| 4 | 本地验证 | ✅ 能 |

---

## 二、铁律（违反即失败）

### 🔴 1. 任何上传前，必须先跑「阶段 0 检查」，全过才能继续

**不许跳过检查直接 push。** 检查里有版本号、产物新鲜度、身份占位状态。

### 🔴 2. 不许上传证书私钥

以下文件**绝对不许**进 git、不许传 Release：

```
*.pfx  *.p12  *.cer  *.pvk
商店素材/证书/
```

它们已被 `.gitignore` 挡住。**如果你发现 git 要传这些，立刻停下报告。**

### 🔴 3. 占位的 MSIX 不许传 Microsoft Store

`dist/核工坊-0.6.0-x64.msix` 里的 Identity 是 **占位值**
（`NuclearWorkshop.NuclearWorkshop`）。传商店会被拒，而且会浪费一次提交机会。

**也不许把它传 GitHub Release** —— 用户会以为是正式安装包。

### 🔴 4. 只传「本版本」的产物

`dist/` 里可能混着旧版本产物。**只传版本号匹配当前 `核.py` 的**。
当前版本：**0.6.0**

### 🔴 5. 每一步都要「确认真的做到了」，不能只看返回码

- `git push` 返回 0 ≠ 真的推上去了 → 要 `git log origin/main`
- `gh release create` 返回 0 ≠ 附件传完了 → 要 `gh release view`
- 开 Pages 返回 0 ≠ 网站能访问 → 要 `curl` 那个 URL

### 🔴 6. 失败最多重试 2 次

还失败就**停下，写清楚报错，报告用户**。不许反复试。

---

## 三、阶段 0：环境检查（全过才能继续）

逐条执行，**每一条都要亲眼看结果**。

### 0.1 确认工作区干净

```powershell
cd D:\dsh\dsh5
git status --porcelain
```

**期望：输出为空。**
有未提交的改动 → 停下报告（可能是上一个 AI 没做完）。

### 0.2 确认版本号

```powershell
Select-String -Path 核.py -Pattern '^版本 = '
```

**期望：`版本 = "0.6.0"`**

### 0.3 确认未推送的 commit

```powershell
git log --oneline origin/main..HEAD
```

**判据（不要死记数量，按这三条判断）**：

1. 看 `git log --oneline origin/main -1` 和 `git log --oneline HEAD -1` ——
   远程比本地旧就说明有东西要推
2. `git log --oneline origin/main..HEAD` 至少要有几个 commit
3. 数量**不是硬指标** —— 每次发版数量都不同，按当前 `git log` 输出为准

（清单以当前 `git log --oneline origin/main..HEAD` 为准）


**万一 `origin/main` 和本地对不上** → 报告 `git log --oneline origin/main -1` 和 `git log --oneline HEAD -1` 的实际值，别硬推。

### 0.4 确认全量回归通过

```powershell
$env:QT_QPA_PLATFORM="offscreen"
py -3 -u 测试\跑全部.py *> "$env:TEMP\reg.txt"
Get-Content "$env:TEMP\reg.txt" -Encoding UTF8 | Select-String "回归通过|回归失败"
Remove-Item Env:\QT_QPA_PLATFORM
```

**期望：`全量回归通过（50 项测试集）`**
失败 → 停下报告，**不许强推**。

### 0.5 确认 gh 已登录

```powershell
gh auth status
```

**期望：`Logged in to github.com account xiaohetao`**
没登录 → 报告「需要先 `gh auth login`」。

### 0.6 检查产物新鲜度 ⚠️ 最容易踩的坑

```powershell
Get-ChildItem dist -File -Filter *.exe |
  Select-Object Name, @{n='MB';e={[math]::Round($_.Length/1MB,1)}}, LastWriteTime
```

**判断标准**：

| 产物 | 要求 |
|---|---|
| `核工坊Qt.exe` | 修改时间**必须晚于** `核.py` 的修改时间 |
| `HeLanguage-0.6.0-win64.exe` | 必须存在 |
| `HeLanguage-0.6.0-win64-source.zip` | 必须存在 |

**如果 exe 是旧的（比如 12-05 打的，而 `核.py` 是 12-08 改的）→ 走阶段 1 重新打包。**

### 0.7 确认 MSIX 只是本地测试包

```powershell
py -3 -c "import json;d=json.load(open(r'商店素材/identity.json',encoding='utf-8'));print(d['IdentityName'])"
```

**期望：`NuclearWorkshop.NuclearWorkshop`（占位）**
→ 意味着 **MSIX 不能传商店**，本任务里 MSIX 不上传。

如果这里出现了真实 Identity Name（形如 `0E3B96CF.xxxxx`），说明用户填了，
那要走「阶段 5」的商店流程。

---

## 四、阶段 1：补齐产物（仅当 0.6 检查不过）

### 1.1 重新打 exe（onefile）

```powershell
cd D:\dsh\dsh5
py -3 -u 测试\打包Qt.py *> "$env:TEMP\build_exe.txt"
Get-Content "$env:TEMP\build_exe.txt" -Encoding UTF8 | Select-String "打包完成|自检通过|EXIT="
```

**期望：`打包完成：...核工坊Qt.exe`、`自检通过`、`EXIT=0`**

> ⚠️ 时长：**约 15 分钟**。脚本会**先跑一遍全量回归**再打包，
> 而且回归有 30 分钟总闸。不要以为卡住了就 Ctrl+C。

> 默认是 **onefile**（单个 exe）。要 onedir 加 `--目录`，
> 但 Release 附件要的是 onefile，别加。

### 1.2 打源码 zip

```powershell
py -3 -u 测试\打包Zip.py --输出 dist --验包 *> "$env:TEMP\build_zip.txt"
Get-Content "$env:TEMP\build_zip.txt" -Encoding UTF8 | Select-String "验包结果|版本"
```

**期望：`验包结果：通过`**

### 1.3 改名成 ASCII（GitHub 要求）

```powershell
Copy-Item "dist\核工坊Qt.exe" "dist\HeLanguage-0.6.0-win64.exe" -Force
```

> 为什么要改名：GitHub 会把中文文件名转成 `-` 并截断，
> 用户下载到会认不出是什么。

### 1.4 重新检查

回到 **0.6** 再查一遍，这次必须全过。

---

## 五、阶段 2：git push

### 2.1 推送代码

```powershell
cd D:\dsh\dsh5
git push origin main
```

**期望：输出里有 `main -> main`（或者 `Everything up-to-date`）**

### 2.2 验证真的推上去了

```powershell
git log --oneline origin/main -1
git log --oneline HEAD -1
```

**两条必须一模一样。** 不一样 = 没推成功，停下报告。

---

## 六、阶段 3：打 tag + GitHub Release

### 3.1 打 tag

```powershell
git tag -a v0.6.0 -m "0.6.0：细节修复 + Microsoft Store 材料"
```

> ⚠️ 如果 `git tag --list v0.6.0` 已经有输出，说明 tag 存在，**跳过这步**。

### 3.2 推送 tag

```powershell
git push origin v0.6.0
```

### 3.3 验证 tag 在远程

```powershell
git ls-remote --tags origin v0.6.0
```

**期望：有输出，且 hash 和 `git rev-parse v0.6.0` 一致。**

### 3.4 准备 Release 说明

**直接复制下面这段**到 `$env:TEMP\release_039.md`（用 UTF-8 保存）：

```markdown
# 核语言 0.6.0

**细节修复 + Microsoft Store 发布材料准备**

## 一、细节修复（2026-12-07）

- **窄窗口布局**：顶行项目名/版本钮可伸缩，欢迎页快捷键提示允许换行，
  Tk 状态栏长文本不再把右侧行列/编码挤出窗口
- **文件名口径**：Qt/Tk 另存为、重命名保留原后缀；导出/编译/另存为的
  已有文件夹和结尾点/空格在补后缀前拦截；`核 转译 -o` 拒绝 `.xht` 输出
- **数据安全**：`写源码文件`、配置、包索引/记录、依赖清单、未定义报告、
  编译临时产物改用**唯一临时名**（不再可能截断用户同名的 `.tmp`）；
  另存为和恢复文件在保存异常时还原/走原子写
- **回归**：补 Qt 另存为目录、命令行未知选项、包管理器单文件卸载用例

## 二、Microsoft Store 材料（新增，未上传商店）

- `测试/生成商店图标.py` —— 41 个 MSIX 图标尺寸，全白底不透明
- `测试/生成商店截图.py` —— 6 张 1920×1080 商店截图
- `测试/打包MSIX.py` —— PyInstaller onedir + makeappx 打 MSIX
- `商店素材/` —— 文案、隐私政策、待办事项、图标、截图
- `docs/` —— GitHub Pages 隐私政策托管

**注意**：当前 MSIX 的 Identity 是**占位值**，只能本地测试，
不能上传 Microsoft Store。正式的商店提交另说。

## 三、验证

- 全量回归 **50 项测试集**全绿（离屏）
- `pyflakes` 29 个生产模块无告警
- MSIX 包 113.2 MB，解包 2703 文件，解包后 `--自检界面` 退出码 0

## 四、下载

| 文件 | 说明 |
|---|---|
| `HeLanguage-0.6.0-win64.exe` | 单文件图形界面，不用装 Python（约 108 MB） |
| `HeLanguage-0.6.0-win64-source.zip` | 源码包（约 16 MB） |

> 附件名是英文的：GitHub 会把非 ASCII 文件名转成 `-` 并截断。
```

### 3.5 创建 Release

```powershell
cd D:\dsh\dsh5
gh release create v0.6.0 `
  --repo xiaohetao/he-language `
  --title "核语言 0.6.0" `
  --notes-file "$env:TEMP\release_039.md" `
  "dist\HeLanguage-0.6.0-win64.exe" `
  "dist\HeLanguage-0.6.0-win64-source.zip"
```

> ⚠️ **不许**把 `核工坊-0.6.0-x64.msix` 加进附件列表（见铁律 3）。

### 3.6 验证 Release

```powershell
gh release view v0.6.0 --repo xiaohetao/he-language `
  --json tagName,isDraft,assets |
  py -3 -c "import json,sys;d=json.load(sys.stdin);print('tag:',d['tagName'],'| 草稿:',d['isDraft']);[print(' ',a['name'],a['size'],a['state']) for a in d['assets']]"
```

**期望**：
- `草稿: False`
- 两个附件都是 `uploaded`
- exe 约 112,000,000 字节，zip 约 15,000,000 字节

---

## 七、阶段 4：开启 GitHub Pages

### 4.1 检查是否已开启

```powershell
gh api repos/xiaohetao/he-language/pages 2>&1
```

- 返回 JSON → 已开启，跳到 4.3 验证
- 返回 `Not Found` → 继续 4.2

### 4.2 开启（`docs/` 目录）

**注意**：GitHub Pages 的 API 要的是**嵌套 JSON**：

```json
{"source": {"branch": "main", "path": "/docs"}}
```

`gh api -f "source[branch]=main"` 会生成扁平的 `{"source[branch]": "main"}` ——
**这是错的，会被拒**。所以用 `--input` 传 JSON 文件：

```powershell
'{"source":{"branch":"main","path":"/docs"}}' |
  Out-File -Encoding utf8 "$env:TEMP\pages.json"

gh api repos/xiaohetao/he-language/pages -X POST --input "$env:TEMP\pages.json"
```

**期望：返回 JSON，含 `"status": "building"` 或 `"built"`**

如果报 `409 Conflict` → 说明已经开过（或者正在开），跳到 4.3 查状态。

### 4.3 等构建完成

```powershell
Start-Sleep -Seconds 90
gh api repos/xiaohetao/he-language/pages |
  py -3 -c "import json,sys;d=json.load(sys.stdin);print('status:',d.get('status'),'| url:',d.get('html_url'))"
```

### 4.4 验证隐私政策 URL 能访问

```powershell
curl.exe -s -o NUL -w "%{http_code}" https://xiaohetaoo.github.io/he-language/privacy.html
```

**期望：`200`**

不是 200 → 等 2 分钟再试一次；还不 200 → 报告实际状态码和 `gh api .../pages` 的输出。

---

## 八、阶段 5：Microsoft Store（你做不了，只准备报告）

MSIX 不能由你上传，因为有 4 个前置条件只有用户能提供：

| # | 缺什么 | 在哪拿 |
|---|---|---|
| 1 | **Identity Name** | Partner Center → 应用 → 产品标识 |
| 2 | **代码签名证书** | 商业证书（本地自签的不能上传商店） |
| 3 | **隐私政策 URL** | 阶段 4 做完就有了 |
| 4 | **支持邮箱** | 用户提供 |

**你要做的**：把阶段 4 得到的 URL 和下面这份「用户待办」一起汇报。

```markdown
## 还需要你（用户）做的

1. Partner Center 预留产品名称「核工坊」→ 复制 Identity Name
2. 填 `商店素材/identity.json` 的 `IdentityName`（换成真实值）
3. 拿商业代码签名证书，把 `Publisher` 改成证书 Subject
4. 重新打包：
   py -3 测试\打包MSIX.py --签名 证书.pfx
5. 上传 `dist\核工坊-0.6.0-x64.msix` 到 Partner Center
   ⚠️ 第 4 步之前打的包是占位 Identity，传了会被拒
```

---

## 九、最终汇报格式

做完后，**按这个格式**给用户：

```markdown
# 上传完成报告

## ✅ 做成的

| 项 | 结果 | 证据 |
|---|---|---|
| git push | 3 个 commit 已推 | `git log origin/main -1` = <hash> |
| tag v0.6.0 | 已推 | `git ls-remote --tags` = <hash> |
| GitHub Release | 已建，2 个附件 | <release URL> |
| GitHub Pages | 已开启 | https://xiaohetaoo.github.io/he-language/privacy.html = 200 |

## ❌ 没做成的（有就写，没有就删这段）

| 项 | 报错 | 尝试次数 |
|---|---|---|

## ⚠️ 需要用户做的

（贴阶段 5 那份清单）

## 📋 环境快照

- 当前版本：0.6.0
- 回归：50/50
- 工作区：干净
```

---

## 十、命令速查（复制用）

```powershell
cd D:\dsh\dsh5

# 检查
git status --porcelain
Select-String -Path 核.py -Pattern '^版本 = '
git log --oneline origin/main..HEAD
gh auth status
Get-ChildItem dist -File -Filter *.exe | Select-Object Name, Length, LastWriteTime

# 回归
$env:QT_QPA_PLATFORM="offscreen"
py -3 -u 测试\跑全部.py *> "$env:TEMP\reg.txt"
Get-Content "$env:TEMP\reg.txt" -Encoding UTF8 | Select-String "回归通过|回归失败"
Remove-Item Env:\QT_QPA_PLATFORM

# 打包（需要时）
py -3 -u 测试\打包Qt.py
py -3 -u 测试\打包Zip.py --输出 dist --验包
Copy-Item "dist\核工坊Qt.exe" "dist\HeLanguage-0.6.0-win64.exe" -Force

# 上传
git push origin main
git tag -a v0.6.0 -m "0.6.0：细节修复 + Microsoft Store 材料"
git push origin v0.6.0
gh release create v0.6.0 --repo xiaohetao/he-language --title "核语言 0.6.0" --notes-file "$env:TEMP\release_039.md" "dist\HeLanguage-0.6.0-win64.exe" "dist\HeLanguage-0.6.0-win64-source.zip"

# Pages
gh api repos/xiaohetao/he-language/pages -X POST -f "source[branch]=main" -f "source[path]=/docs"
curl.exe -s -o NUL -w "%{http_code}" https://xiaohetaoo.github.io/he-language/privacy.html
```

---

## 十一、遇到这些情况，立刻停

| 情况 | 怎么办 |
|---|---|
| `git status` 有未提交改动 | 停，报告「工作区不干净，可能是上一个 AI 没做完」 |
| 回归失败 | 停，贴失败项。**不许强推** |
| `gh auth status` 未登录 | 停，让用户 `gh auth login` |
| 产物版本对不上（exe 不是 0.6.0） | 走阶段 1 重打；打不出来就停 |
| `git push` 被拒（non-fast-forward） | **不许 `--force`**，停，报告 |
| tag v0.6.0 已存在且指向别的 commit | 停，报告冲突 |
| Release v0.6.0 已存在 | 停，问用户是「覆盖」还是「跳过」 |
| 发现要上传 `.pfx` | 立刻停，报告「证书私钥泄露风险」 |
| 任何命令报错 2 次以上 | 停，贴完整报错 |

---

## 十二、最后一句

**慢一点没关系，传错东西很麻烦。**
每一步做完都亲眼看一眼结果，别信返回码。

传完记得**清掉 `$env:TEMP` 里的临时文件**（`reg.txt`、`release_039.md` 等）。