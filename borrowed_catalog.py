"""Reviewed, untargeted damage skills for borrowed attackers on the CN client.

Checked against Atlas Academy nice/CN/servant (name, battleName, ascension
overrides, skill number, priority, detail, function targets and level 1 values).
Reference: https://api.atlasacademy.io/export/CN/nice_servant.json

Entries are (slot, accepted CN titles, type, turns, guaranteed immediate NP%).
The titles omit rank and skill level. Match the *whole* normalized skill title
before confirming. Several slots have pre/post-upgrade rows with distinct
effects. Pure charge is immediate, so its turns field is 1. For identical
titles the lower bound applies. Never infer a new title from a similar one.

Match a class as well as a name. ALIASES are alternatives within that class,
not globally unique identifiers. A missing key or empty list allows no taps.
Nothing here authorizes firing a Noble Phantasm, selecting a target, changing
form, paying HP, or using defensive/critical skills as a substitute for damage.
"""

RULES = {
    ('Phantasmoon', 'pretender'): [
        # S1 is party-wide and S2 adds a separate, fixed 20% battery.
        # Blue Glass Moon asks for an ally and uses the targeted path.
        (1, ('地球心律',), 'mixed', 3, 20),
        (2, ('Red Star Vamp',), 'mixed', 3, 20),
    ],
    ('莉莉丝', 'berserker'): [
        # S3 lowers her mental debuff resistance. S1 charms the current
        # enemy for only one turn, so keep it last for the NP special attack.
        (3, ('如丑陋之恋',), 'mixed', 3, 30),
        (2, ('如舞动之翼',), 'buff', 3, 0),
        (1, ('如闪耀之夜',), 'buff', 1, 0),
    ],
    ('坂田金时', 'berserker'): [
        (1, ('怪力',), 'buff', 1, 0),
        (2, ('动物会话',), 'charge', 1, 30),
    ],
    ('梅柳齐娜', 'lancer'): [
        # 光之地平线 has the same title in both forms. It can replace the NP.
        (1, ('龙之心',), 'mixed', 3, 20),
        (2, ('佩里舞者',), 'buff', 3, 0),
    ],
    ('摩根', 'berserker'): [
        (1, ('渴望的魅力',), 'mixed', 3, 20),
    ],
    ('阿周那〔Alter〕', 'berserker'): [
        (1, ('对邪恶（特殊）',), 'buff', 3, 0),
        (2, ('千里眼（超越）',), 'charge', 1, 20),
    ],
    ('赫拉克勒斯', 'berserker'): [
        (1, ('勇猛',), 'buff', 3, 0),
    ],
    ('宫本武藏', 'saber'): [
        (2, ('天眼',), 'buff', 1, 0),
    ],
    ('宫本武藏', 'berserker'): [],  # 天魔轰眼 costs 5000 HP.
    ('尼禄·克劳狄乌斯〔新娘〕', 'saber'): [],  # All three require an ally.
    ('源赖光', 'berserker'): [
        (3, ('神秘杀手',), 'buff', 3, 0),
        (2, ('雷神之显',), 'mixed', 3, 20),
        (2, ('魔力放出（雷）',), 'buff', 1, 0),
    ],
    ('拿破仑', 'archer'): [
        (1, ('凯旋的魅力',), 'buff', 3, 0),
        (2, ('火力支援（炮）','宏伟军团'), 'buff', 1, 0),
        (3, ('可能性之光',), 'charge', 1, 20),
    ],
    ('阿拉什', 'archer'): [
        # 箭矢制作 itself has no sacrifice. The NP must be gated separately.
        (3, ('箭矢制作',), 'charge', 1, 20),
    ],
    ('伊吹童子', 'berserker'): [
        (1, ('盛夏的女神',), 'buff', 3, 0),
        (3, ('沙滩启示录',), 'charge', 1, 30),
    ],
    ('吉尔伽美什', 'archer'): [
        (1, ('领袖气质', '见证一切之人'), 'buff', 3, 0),
        (3, ('巴比伦宝库',), 'charge', 1, 20),
    ],
    ('阿尔托莉雅·潘德拉贡', 'saber'): [
        (1, ('领袖气质',), 'buff', 3, 0),
        (2, ('魔力放出', '龙之炉心'), 'buff', 1, 0),
        (3, ('闪耀之路',), 'charge', 1, 20),
    ],
    ('阿尔托莉雅·潘德拉贡〔Alter〕', 'saber'): [
        (3, ('领袖气质',), 'buff', 3, 0),
        (1, ('魔力放出（逆鳞）',), 'buff', 3, 0),
        (1, ('魔力放出',), 'buff', 1, 0),
        (2, ('黑夜之星',), 'charge', 1, 20),
    ],
    ('齐格飞', 'saber'): [
        (1, ('贪婪的黄金',), 'mixed', 3, 20),
        # Same name. The upgraded Buster bonus lasts only one turn.
        (3, ('屠龙',), 'buff', 1, 0),
    ],
    ('莫德雷德', 'saber'): [
        (1, ('赤雷的骑士',), 'buff', 3, 0),
        (1, ('魔力放出',), 'buff', 1, 0),
        (3, ('隐藏不贞的头盔',), 'charge', 1, 10),
    ],
    ('冲田总司', 'saber'): [
        (1, ('缩地',), 'buff', 1, 0),
        (2, ('绝刀',), 'charge', 1, 20),
    ],
    ('伊吹童子', 'saber'): [
        (1, ('山河的臂力',), 'mixed', 3, 30),
        (2, ('八脉怒涛',), 'buff', 3, 0),
    ],
    ('千子村正', 'saber'): [
        (1, ('试刀',), 'buff', 1, 0),
        (3, ('焰',), 'charge', 1, 30),
    ],
    ('尼古拉·特斯拉', 'archer'): [
        (3, ('星之开拓者',), 'charge', 1, 30),
    ],
    ('阿尔托莉雅·潘德拉贡', 'archer'): [
        # A+ and EX share the title. Only EX adds NP. S2 spends 10 NP.
        (1, ('夏日水花飞溅！',), 'buff', 3, 0),
        (3, ('沙滩之花',), 'buff', 3, 0),
    ],
    ('俄里翁', 'archer'): [
        (1, ('女神的宠爱',), 'buff', 3, 0),
    ],
    ('尤瑞艾莉', 'archer'): [
        (3, ('女神的反复无常',), 'buff', 3, 0),
    ],
    ('伊什塔尔', 'archer'): [
        # The third skill only buffs the following turn.
        (1, ('美之显现',), 'buff', 3, 0),
        (2, ('闪耀的大王冠',), 'charge', 1, 30),
    ],
    ('克洛伊·冯·爱因兹贝伦', 'archer'): [
        (2, ('投影魔术',), 'buff', 1, 0),
        (3, ('吻魔',), 'charge', 1, 30),
    ],
    ('贞德', 'archer'): [
        (3, ('从者鼓舞！',), 'buff', 3, 0),
        (2, ('水边圣女（海豚）',), 'mixed', 3, 20),
        (1, ('享受无尽夏日！',), 'buff', 3, 0),
    ],
    ('迦尔纳', 'lancer'): [
        (2, ('太阳神的闪光',), 'buff', 3, 0),
        (2, ('魔力放出（炎）',), 'buff', 1, 0),
        (3, ('喜舍之终',), 'charge', 1, 30),
        (3, ('无冠的武艺',), 'charge', 1, 25),
    ],
    ('恩奇都', 'lancer'): [
        (1, ('变容',), 'buff', 1, 0),
        (3, ('民之睿智',), 'charge', 1, 30),
    ],
    ('斯卡哈', 'lancer'): [
        (3, ('弑神',), 'buff', 1, 0),  # B and EX share a title.
    ],
    ('阿尔托莉雅·潘德拉贡', 'lancer'): [
        (2, ('领袖气质', '狂猎'), 'buff', 3, 0),
        (1, ('魔力放出', '光之奔流'), 'buff', 1, 0),
        (3, ('止境的加护',), 'charge', 1, 30),
    ],
    ('埃列什基伽勒', 'lancer'): [
        (2, ('魔力放出（槛）',), 'mixed', 1, 30),
    ],
    ('布拉达曼特', 'lancer'): [
        (1, ('克莱蒙之勋',), 'buff', 3, 0),
    ],
    ('伊斯坎达尔', 'rider'): [
        (1, ('奔赴彼方的人们',), 'mixed', 3, 20),
        (1, ('领袖气质',), 'buff', 3, 0),
        (2, ('压制军略',), 'buff', 3, 0),
        (2, ('军略',), 'buff', 1, 0),
        (3, ('雷之征服者',), 'buff', 1, 0),
    ],
    ('弗朗西斯·德雷克', 'rider'): [
        (2, ('驰骋的黄金律',), 'buff', 3, 0),
        (1, ('暴风雨的航海家',), 'buff', 1, 0),
        (3, ('星之开拓者',), 'charge', 1, 30),
    ],
    ('奥斯曼狄斯', 'rider'): [
        (3, ('太阳神的加护',), 'charge', 1, 20),
        (2, ('皇帝特权',), 'buff', 3, 0),
        (1, ('领袖气质', '热砂的神王'), 'buff', 3, 0),
    ],
    ('坂田金时', 'rider'): [
        (1, ('千里疾走',), 'buff', 3, 0),
        (2, ('动物会话',), 'charge', 1, 30),
    ],
    ('阿喀琉斯', 'rider'): [
        (1, ('彗星跑法',), 'buff', 3, 0),  # Third skill also taunts.
    ],
    ('莱昂纳多·达·芬奇', 'rider'): [
        (3, ('予星以梦',), 'mixed', 3, 10),
    ],
    ('太公望', 'rider'): [
        (1, ('原始兵法',), 'buff', 3, 0),
        (2, ('封神执行',), 'buff', 3, 0),
        (3, ('思想键纹',), 'charge', 1, 30),  # Self 20 + party 10.
    ],
    ('阿维斯布隆', 'caster'): [
        (1, ('数秘术',), 'buff', 3, 0),
        (2, ('高速咏唱',), 'charge', 1, 54),  # Floor of 54.5 at level one.
    ],
    ('尼禄·克劳狄乌斯', 'caster'): [
        (2, ('七冠',), 'buff', 3, 0),
        (1, ('暴走特权',), 'charge', 1, 30),
    ],
    ('齐格', 'caster'): [
        (3, ('龙告令咒',), 'mixed', 1, 20),
        (2, ('魔术',), 'buff', 1, 0),
    ],
    ('谜之女主角X', 'assassin'): [
        # Only the strengthened XEX titles give universal DEF down / ATK up.
        # Her second skill can grant invincibility. Save it for danger.
        (1, ('支援炮击XEX',), 'buff', 3, 0),
        (3, ('银河流星剑XEX',), 'buff', 3, 0),
    ],
    ('“山中老人”', 'assassin'): [
        (2, ('信仰的加护',), 'buff', 3, 0),
        (3, ('晚钟，归途',), 'mixed', 3, 20),
        (3, ('晚钟',), 'buff', 1, 0),
    ],
    ('雾都弃子', 'assassin'): [
        # Both variants buff Quick. The A version grants no immediate NP.
        (1, ('雾夜的凶杀',), 'buff', 1, 0),
    ],
    ('谜之代行者C.I.E.L', 'moonCancer'): [
        # Blood Ring changes the hand. Only the separate, explicit
        # Babylonia Avenger plan can request it, never a generic charge.
        (2, ('相位滑剑',), 'buff', 3, 0),
    ],
    ('迦摩', 'assassin'): [
        (2, ('无形者',), 'buff', 3, 0),
        (3, ('天魔波旬',), 'charge', 1, 30),
    ],
    ('弗拉德三世', 'berserker'): [
        (2, ('鲜血的传承',), 'buff', 3, 0),
    ],
    ('贞德〔Alter〕', 'berserker'): [
        (2, ('失却的魔女',), 'buff', 3, 0),
    ],
    ('伽拉忒亚', 'berserker'): [
        (1, ('皮格马利翁之爱',), 'mixed', 3, 20),
    ],
    ('阿尔托莉雅·卡斯特', 'berserker'): [
        (3, ('圣剑操控',), 'buff', 3, 0),
        (1, ('春之搏动',), 'charge', 1, 30),
    ],
    ('梅柳齐娜', 'ruler'): [
        (1, ('妖精套装',), 'buff', 3, 0),
        (3, ('蓝之地平线',), 'mixed', 3, 50),
    ],
    ('芦屋道满', 'alterEgo'): [
        (1, ('嘲笑之猫',), 'buff', 3, 0),
        (3, ('道满之咒',), 'mixed', 3, 50),
    ],
    ('贞德〔Alter〕', 'avenger'): [
        (2, ('龙之魔女',), 'buff', 3, 0),
    ],
    ('太空伊什塔尔', 'avenger'): [
        (1, ('恶魔的砂糖',), 'buff', 3, 0),
        (3, ('多重星环',), 'charge', 1, 30),  # Random buffs not assumed.
    ],
    ('迦摩', 'avenger'): [
        (1, ('摩迦罗漂浮',), 'buff', 3, 0),
        (2, ('虚无之魔',), 'buff', 3, 0),
        (3, ('盛夏之海的魔罗',), 'mixed', 3, 30),
    ],
    ('岩窟王　基督山', 'avenger'): [
        (2, ('岩窟王',), 'buff', 3, 0),
        (1, ('钢铁的决意（炎）',), 'buff', 3, 0),
        (3, ('十四之石',), 'charge', 1, 30),
    ],
    ('埃列什基伽勒', 'beastEresh'): [
        # 女神的砂糖 poisons the party.
        (2, ('兽之驱动',), 'charge', 1, 30),
    ],
}

ALIASES = {key: (key[0],) for key in RULES}
ALIASES.update({
    ('谜之女主角X', 'assassin'): ('谜之女主角X', '女主角X'),
    ('阿尔托莉雅·潘德拉贡', 'archer'): ('阿尔托莉雅·潘德拉贡', '阿尔托莉雅'),
    ('雾都弃子', 'assassin'): ('雾都弃子', '杰克', '开膛手杰克'),
    ('谜之代行者C.I.E.L', 'moonCancer'): ('谜之代行者C.I.E.L', 'C.I.E.L'),
    ('坂田金时', 'berserker'): ('坂田金时', '狂金时', '金时'),
    ('坂田金时', 'rider'): ('坂田金时', '骑金时'),
    ('梅柳齐娜', 'lancer'): ('梅柳齐娜', '妖精骑士兰斯洛特', '妖精骑士·兰斯洛特',
                            '妖兰', '妖精兰斯洛特', '兰斯洛特'),
    ('梅柳齐娜', 'ruler'): ('梅柳齐娜', '梅柳齐娜·翁蒂娜', '水妖兰'),
    ('阿周那〔Alter〕', 'berserker'): ('阿周那〔Alter〕', '阿周那·Alter', '阿周那', '狂阿周那'),
    ('尼禄·克劳狄乌斯〔新娘〕', 'saber'): ('尼禄·克劳狄乌斯〔新娘〕', '尼禄·新娘', '花嫁尼禄'),
    ('尼禄·克劳狄乌斯', 'caster'): ('尼禄·克劳狄乌斯', '尼禄'),
    ('伊吹童子', 'berserker'): ('伊吹童子', '水伊吹', '狂伊吹'),
    ('吉尔伽美什', 'archer'): ('吉尔伽美什', '金闪闪', '弓闪'),
    ('阿尔托莉雅·潘德拉贡', 'saber'): ('阿尔托莉雅·潘德拉贡', '阿尔托莉雅', '棉被王'),
    ('阿尔托莉雅·潘德拉贡〔Alter〕', 'saber'): ('阿尔托莉雅·潘德拉贡〔Alter〕', 'Saber·Alter'),
    ('阿尔托莉雅·潘德拉贡', 'lancer'): ('阿尔托莉雅·潘德拉贡', '阿尔托莉雅'),
    ('阿尔托莉雅·卡斯特', 'berserker'): ('阿尔托莉雅·卡斯特', '阿尔托莉雅', '狂呆'),
    ('克洛伊·冯·爱因兹贝伦', 'archer'): ('克洛伊·冯·爱因兹贝伦', '克洛伊'),
    ('弗朗西斯·德雷克', 'rider'): ('弗朗西斯·德雷克', '德雷克'),
    ('“山中老人”', 'assassin'): ('“山中老人”', '山中老人', '王哈桑'),
    ('弗拉德三世', 'berserker'): ('弗拉德三世', '狂大公', '大公'),
    ('贞德〔Alter〕', 'berserker'): ('贞德〔Alter〕', '贞德·Alter', '水黑贞'),
    ('贞德〔Alter〕', 'avenger'): ('贞德〔Alter〕', '贞德·Alter', '黑贞'),
    ('太空伊什塔尔', 'avenger'): ('太空伊什塔尔', 'S伊什塔尔', '伊什塔尔・阿斯塔蒂',
                               '阿斯塔蒂', '阿斯塔蒂・起源'),
    ('岩窟王　基督山', 'avenger'): ('岩窟王　基督山', '岩窟王基督山'),
    ('埃列什基伽勒', 'beastEresh'): ('埃列什基伽勒', '安基埃列什基伽勒', '太空埃列什基伽勒', '兽艾蕾'),
})
