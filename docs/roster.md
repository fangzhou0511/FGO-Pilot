# 从者名单和配队

所有步骤在本机执行。名单、头像和原图可能含个人游戏信息，请存放在私人目录，发布项目时排除这些文件。名单管理、配队和养成计划只用 Python 标准库。图像扫描还需 OpenCV、NumPy，文件识别还需 rapidocr-onnxruntime。

## 在控制台选人

打开「从者与编队」，在游戏的从者选择页点击控制台中的「扫描仓库」。可以按姓名或编号搜索，再按职阶、白名单、黑名单或可强化状态筛选。点击姓名可在停机时校正本机记录。

| 视图 | 用途 |
| --- | --- |
| 头像 | 对照卡面，点击「加入」或「移除」调整队员。缺少图片时用职阶首字占位。 |
| 列表 | 查看等级、COST、技能和锁定状态，设置名单、强化许可、羁绊差值和优先级。窄窗口会自动换行。 |

切换视图会保留搜索条件、当前页和未保存的修改。控制台在本机记住视图偏好。扫描页不一定能看见技能，只有本机保存了三项技能等级时才显示具体数值。记录中的 0 表示未解锁，缺少记录会显示「技能未记录」。

1. 手动加入队员会切到自定义编队，最多选择五名自有从者，第 3 位留给助战。黑名单优先于白名单，白名单留空时不限制。关闭「允许锁定从者出战」后，只能加入明确未锁定的从者。
2. 刷羁绊时，先加入两名前排，再切到列表填写距目标还差的羁绊点数，展开「羁绊周回」规划后排。剩余点数按本机记录估算，无法替代游戏中的实际进度。清空差值会移除该目标。
3. 点击「保存编队」只保存本机配置。要在游戏中「写入队伍」，先打开目标队伍的确认页，保留第 3 位助战，其余位置留空。

「可强化」仅指定候选人。保存编队后，在「资源保护」勾选「允许名单内经验强化」才会显示等级上限和「强化一批」。技能上限只用于规划。满仓设为暂停或手动处理时，自动变还张数会收起。切换选项保留有效数字，未填完的无效数字在收起时恢复为已保存值。

## 从截图建立名单

1. 在队伍编制的「从者选择」中使用六列列表，保留完整的 16∶9 游戏画面。逐页滚动，各页重叠一行，以免漏掉底部被裁剪的卡片。强化对象选择页为五列，使用 training 模式。
2. 运行下列命令。目录不存在时会自动创建。清单位于 roster.json，头像位于 portraits。所有写操作按顺序进行，同一个名单只用一个写入端。

```powershell
python roster.py --path "$HOME\FGO-private" scan page1.png page2.png
python roster.py --path "$HOME\FGO-private" scan --source training exp-page.png
python roster.py --path "$HOME\FGO-private" list
```

3. 对照头像确认信息。选择页通常不显示名字，首次遇到的头像会保留空名，确认前不会被推荐。将示例 ID 换为 list 返回的 id，消耗值只填从者本体。新灵基立绘可能需要重新命名。相同立绘的不同副本若在同一页，自动选人会跳过。

```powershell
python roster.py --path "$HOME\FGO-private" rename p0000000000000000 大公 single berserker --cost 16
python roster.py --path "$HOME\FGO-private" recommend --mode single --enemy assassin --budget 70 --slots 5
python roster.py --path "$HOME\FGO-private" training
```

## API

```python
from roster import Roster

r = Roster()  # 无 path 时只保留在内存
r.add("a", "主攻", "single", "archer", 70, 80, 12)
r.add("b", "辅助", "support", "caster", 65, 80, 12)
r.profile("a", card="arts", skills=[6, 2, 0], np_skills=[1])
r.profile("b", boost="arts", charge=50)
policy = dict(allow=["a", "b"], deny=[], locked=True, preferred=["a"],
              level_cap=80, skill_cap=6, np_cap=10, finish=["a"])
print(r.recommend("saber", "single", 24, policy, 2))
print(r.training(policy))
```

* Roster(path, catalog=None) 可传本机名单目录。catalog 可传按名称索引的字典、包含 name、class_name、role 的对象列表，或四列的游戏从者名、宝具名、职阶、类型列表。也可传对应的 JSON 文件路径。rename 可根据唯一匹配的目录项补齐职阶和类型。同名多职阶的从者需手填。
* scan(rows, im, source='selection') 的 rows 为 (文字, 中心横坐标, 中心纵坐标) 列表，im 为 768×432 BGR 帧。重复扫描自动建立头像索引，返回的 confidence 代表与已有头像的匹配度，新头像为 0。inventory 只支持相同六列坐标的名单页，仅供建档。每页扫描后写入磁盘。entries() 返回可独立使用的条目副本。
* select(rows, im, target, policy=None, source='selection') 的 target 是已建立索引的 ID。只在匹配唯一且位置有效时返回点击建议。training 模式只支持强化对象选择页，允许已编队角色，已选、未命名、达到等级目标、素材选择页均跳过。调用方执行前要复核当前画面，避免使用旧坐标。
* 类型为 single、aoe 或 support。预算先扣除预留礼装，队员数先扣助战。未知成本不参选。配队衡量职阶、等级、输出类型、辅助充能及色卡配合，评分用于筛选，不代表实际伤害。
* allow 非空时只用指定 ID，deny 优先。locked 默认允许锁定角色出战，设为 false 时只有明确未锁定的角色可用，状态未知也排除。preferred 提高优先度。上述设置均不授权将任何从者作为素材。
* training 返回 level、ascend 或 skills 建议。finish 列表外保留最后 10 级。技能按 1 到 3 编号，0 级视为未解锁。普通技能最多 6，明确标注的充能技能最多 10。不会自动用圣杯。切换职阶、等级或技能后应重新扫描或更新资料。

## 三轮离线验证

1. 参考 [RapidOCR](https://github.com/RapidAI/RapidOCR) 和 [FGA 本机图像建档](https://github.com/Fate-Grand-Automata/FGA/wiki/Support-Image-Maker)，对比两张真实六列选择页。初版只能读取首张 12 个成本中的 8 个。采用额外裁剪和独立数字识别后，该页 12 个均与画面吻合。第二张识别出两个已编队标记，未新增重复条目。
2. 根据 [OpenCV 模板匹配](https://docs.opencv.org/4.x/d4/dc6/tutorial_py_template_matching.html) 对照五列强化和六列选人界面，避开等级、礼装和编队标签。实测五列页 10 个可见完整头像中 7 个与六列页已有立绘一致，另 3 个独立建档。立绘变化会影响匹配。以上只代表所测页面。
3. 参考 [背包问题](https://developers.google.com/optimization/pack/knapsack) 实现带预算、角色和队员数约束的配队，依据 [Python 文件替换文档](https://docs.python.org/3/library/os.html#os.replace) 使用同目录临时文件更新本地索引。运行 `python -B test_roster.py` 检查预算、同名排重、锁定与名单、训练边界、跨页和图像选择。测试使用生成的随机纹理，不分发游戏截图。

## 仅经验卡强化

在本机选定一名可升级从者，清空素材，关闭自动配置。推荐素材仅勾选五星经验卡。先核实 20 张都是同款经验卡，保存预览页为 samples/frame310.png。点击「强化」后核实确认框仍为同样的 20 张卡，保存为 samples/frame311.png，再点取消。使用无窗口边框的 16∶9 截图。只使用自己核实的标定图，其他人的截图可能误导识别。公开包中不附截图，缺少标定会拒绝执行。

调用端先使用训练选择页匹配已命名的目标，确认实际等级后创建 `TrainingSession(level, target_level, max_level)`。可用 samples 关键字指定本机标定目录。每个新画面调用一次 `step(rows, im)`，同一批使用同一实例。空动作表示无需点击；blocked 时查看 reason，done 时读取 level 重新规划。任何中断、手动操作或切换对象均需重新核验。模块不发出游戏操作。

只处理空素材槽、推荐经验卡、预览、确认和结果页。预览和确认需匹配头像局部、量子余额、费用及全部材料。大成功可能超过预览，实机观测从 70 级预览至 77 级，最终达到 80 级。因此当目标低于当前灵基的等级上限时拒绝消费。没有升满或立绘发生变化时应重新扫描。运行 `python -B test_training.py` 检查边界。额外私有回放需要本机 309 至 314 号测试帧，缺失时会跳过；回放初始空槽由预览和结果图合成，未执行真实消费。
