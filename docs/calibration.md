# 国服战斗识别和本地标定

对照 [茨木童子技能](https://fgo.wiki/w/茨木童子) 与 [孔明宝具](https://fgo.wiki/w/诸葛孔明〔埃尔梅罗Ⅱ世〕)，通用版会在识别到狂阶茨木童子的姓名、职阶和可用按钮后考虑宝具前增伤及低血量防御。多张宝具卡可用且「石兵八阵」标题清晰时，优先用孔明降防。画面识别和实战效果可能因技能强化、职阶和封印状态变化。

公开版可以直接使用 OCR 与颜色识别。它不附带游戏截图、账号数据、角色头像或按钮图像。首次使用建议先在本机用自己的静态截图检查识别结果。下列命令不会连接设备，也不会发送点击。

## 安装依赖和准备索引

使用 Windows 版 Python 3.10 或更高版本。默认安装在项目的 [独立虚拟环境](https://docs.python.org/3/library/venv.html) 中。如果设置了 `PILOT_PYTHON`，安装和启动都会优先使用该变量指定的完整解释器路径，直接将依赖安装到该环境。未指定时启动顺序是项目的 `.venv`、当前 Python，再尝试 Windows Python 启动器和 pyenv-win。

```powershell
.\bootstrap.ps1
.\check.cmd --quiet
```

默认安装会联网下载依赖和缺少的索引。只想先验证识别时用 `.\bootstrap.ps1 -SkipData`，之后用 `.\bootstrap.ps1 -Action Data` 继续。索引依次使用 [国服从者信息](https://api.atlasacademy.io/export/CN/nice_servant.json)、[国服主线标题和任务进度](https://api.atlasacademy.io/nice/CN/war/106)、[日服对应关底数据](https://api.atlasacademy.io/nice/JP/quest/1000616/2)。后者按任务编号和进度关联，版本有差异时以实际画面为准。关底生成过程中会保留 `bosses.partial.json`，网络中断后重跑即可续传。离线持有从者导出文件时，可执行 `python build_units.py --source 本机路径.json`。

## 离线检查一张图

1. 在项目根目录完成依赖安装。将一张游戏内截图保存为 `local\battle.png`。只保留整个游戏画面，去掉模拟器标题栏、边框和悬浮按键。不要裁掉游戏自己的顶栏或下方状态栏。
2. 选择稳定的战斗指令界面，或五张卡已经完全展开的选牌界面。识别模块接收至少 640×360 的横向 16∶9 画面。实际运行时还要符合主程序的设备分辨率要求。
3. 在 PowerShell 中运行下列命令。如果使用自行管理的 Python 环境，将第一行改为实际解释器路径。

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -B portable_vision.py .\local\battle.png
```

检查 `Screen` 是否为 `battle` 或 `cards`。选牌时按从左到右核对 `Cards` 列表。R、B、G 分别是红、蓝、绿卡，`critical` 是识别到的暴击百分比，漏读时按 0 处理。`owner` 是同一手牌里的头像分组号，不能跨回合识别角色。`NP slots` 从 0 开始。最后一行仅显示建议动作。

## 可选的本地模板

确认显示正确后，再用下面的命令。可分别准备一张攻击按钮图和不同暴击率的选牌图。第一轮 OCR 漏读的数字不会被自动采集。

```powershell
& $python -B portable_vision.py .\local\battle.png --save
& $python -B portable_vision.py .\local\cards.png --save
```

仅在已识别的战斗画面中提取攻击、返回或暴击数字的小块像素，保存在 `local\vision\`。已存在的同名模板会保留。发现某一数字被误读时，将对应的 `crit_数字.png` 移出该目录，在其他正确显示的图片上重新采集。重新启动脚本后生效。模板只能补充锚点识别，无法单独授权点击。请将所有截图、模板和日志留在本机。

## 识别范围

| 模块 | 可用能力 | 边界 |
| --- | --- | --- |
| `portable_vision.py` | 按 OCR 位置和颜色判断攻击、选牌、助战、队伍确认。比较暴击、克制和同角色连携。宝具需有可见标题和像素证据，或配合上层给出的充能状态。 | 不自动确认弹窗，不从宝具条单独推断可点击位置。连携分组会受遮挡、宝具立绘和重复角色影响。未提供通用技能脚本或从者名识别。 |
| `portable_map.py` | 先分辨终端、地图和任务面板，再匹配明亮、尖端向下的金色标记。选关还要满足蓝色标题、主线文字和任务信息。 | 在没有标记、多个候选、自由本、空面板或遮罩下可能返回空值。特殊配色、新地图、屏幕比例变化需要单独验证。 |
| `portable_skills.py` | 按底栏姓名、技能图标配色和充能条识别孔明与剑阶阿尔托莉雅。优先孔明三技能、二技能。剑王通过强化后的三技能充能，宝具就绪时再开一、二技能。 | 急停和支付保护仍由主循环负责。默认跳过需要选人的技能、封印中的技能、未强化的直感和无法辨认的角色。实测过静态画面，仍需首次实机监看。 |
| `tactics.py` | 通用版复用同手牌头像匹配、宝具连携和出牌评分。完整私有配置可额外使用已标定的暴击样本、目标框和血量判断。 | `local\vision` 不会生成整套私有配置。不要随意填充 `samples` 或用其他账号的队伍模板。 |

集成时，`screen(rows, im)` 接收归一化到 768×432 的 OCR 中心坐标。图像是 OpenCV 的 uint8 BGR 数组。`decide` 只建议战斗动作。助战、编队、支付保护和急停由上层流程负责。地图的 `locate(rows, im, kind)` 对 `map` 和 `terminal` 返回点击坐标，`quest` 返回供关底规划器使用的标签锚点。只有执行选关时才给该锚点加上 `(85, 22)` 的偏移。

## 三轮离线验证

1. 按 [OpenCV 颜色转换文档](https://docs.opencv.org/4.x/df/d9d/tutorial_py_colorspaces.html) 对照实机截图，分离卡色、敌方克制标记、攻击按钮和宝具标题。遮挡时增加前景文字检查，避免在技能窗口后点击攻击。
2. 对照 [FGA 指令卡优先级](https://github.com/Fate-Grand-Automata/FGA/wiki/Card-Priority) 和 [OpenCV 模板匹配](https://docs.opencv.org/4.x/d4/dc6/tutorial_py_template_matching.html)，在本机回放 40 个不同界面，修正末波前多宝具选择及技能窗口误判。另用 12 个地图和面板样本核对地图标记。观察到 OCR 曾把一张 10% 的卡读成 0%，因此评分只能作为估计。
3. 在仅复制代码的临时目录中导入 `auto_grind`，确认没有私有模板时进入通用路径。执行以下七个合成场景测试，覆盖遮罩、布局、暴击连携、宝具、模板读写和地图导航。上述回放未覆盖所有关卡，也不能替代首次实机监看。

```powershell
& $python -B -m unittest test_portable test_map
& $python -B -m unittest test_skills
```

技能计划每场战斗重置一次。只有在刚提出施放建议、确认框内技能名与原技能吻合、取消和决定按钮位置及亮度均正常时才会建议确认。重复确认、支付、复活、选择对象等画面不会产生技能动作。若识别失败，请在本机检查底栏姓名和确认框的文字是否清晰。默认不需要采集技能图标。
