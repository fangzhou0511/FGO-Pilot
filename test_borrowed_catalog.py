"""Offline invariants for the reviewed CN skill allowlist, without game files."""
import re
import unicodedata
import unittest

from borrowed_catalog import ALIASES, RULES


def normalized(name):
    return re.sub(r'[\W_]', '', unicodedata.normalize('NFKC', name)).casefold()


def lookup(name, cls, slot, title):
    matches = [r for r in RULES.get((name, cls), ())
               if r[0] == slot and normalized(title) in set(map(normalized, r[1]))]
    return matches[0][2:] if len(matches) == 1 else None


class BorrowedCatalogTest(unittest.TestCase):
    def test_schema_and_strict_titles(self):
        self.assertGreaterEqual(sum(bool(v) for v in RULES.values()), 30)
        self.assertEqual(RULES.keys(), ALIASES.keys())
        seen = {}
        for (actor, cls), rows in RULES.items():
            self.assertIsInstance(rows, list)
            aliases = ALIASES[actor, cls]
            self.assertIsInstance(aliases, tuple)
            self.assertIn(actor, aliases)
            for name in aliases:
                self.assertTrue(normalized(name))
                key = normalized(name), cls
                self.assertEqual(seen.setdefault(key, actor), actor)
            titles = set()
            for number, allowed, kind, turns, charge in rows:
                self.assertIn(number, (1, 2, 3))
                self.assertIsInstance(allowed, tuple)
                self.assertTrue(allowed)
                self.assertIn(kind, ('buff', 'mixed', 'charge'))
                self.assertIn(turns, (1, 3))
                self.assertIs(type(charge), int)
                self.assertTrue(0 <= charge <= 100)
                self.assertEqual(bool(charge), kind in ('mixed', 'charge'))
                if kind == 'charge':
                    self.assertEqual(turns, 1)
                for name in allowed:
                    token = normalized(name)
                    self.assertTrue(token)
                    self.assertNotIn((number, token), titles)
                    titles.add((number, token))

    def test_kintoki_variants_and_unknowns(self):
        self.assertEqual(lookup('坂田金时','berserker',1,'怪力'), ('buff',1,0))
        self.assertEqual(lookup('坂田金时','berserker',2,'动物会话'), ('charge',1,30))
        self.assertEqual(lookup('坂田金时','rider',1,'千里疾走'), ('buff',3,0))
        for cls, slot, title in [('rider',1,'怪力'), ('berserker',2,'怪力'),
                                 ('berserker',1,'怪'), ('',1,'怪力'), ('berserker',1,'怪力改')]:
            self.assertIsNone(lookup('坂田金时',cls,slot,title))
        self.assertIsNone(lookup('未收录','berserker',1,'怪力'))

    def test_melusine_form_change_never_inferred(self):
        aliases = ALIASES['梅柳齐娜','lancer']
        self.assertTrue({'妖精骑士兰斯洛特','兰斯洛特','妖兰'}.issubset(aliases))
        self.assertEqual(lookup('梅柳齐娜','lancer',1,'龙之心'), ('mixed',3,20))
        self.assertNotIn(3, [r[0] for r in RULES['梅柳齐娜','lancer']])
        self.assertEqual(lookup('梅柳齐娜','ruler',3,'蓝之地平线'), ('mixed',3,50))
        self.assertIsNone(lookup('梅柳齐娜','lancer',3,'蓝之地平线'))

    def test_strengthening_changes_effect_and_charge(self):
        self.assertEqual(lookup('源赖光','berserker',2,'魔力放出(雷)'), ('buff',1,0))
        self.assertEqual(lookup('源赖光','berserker',2,'雷神之显'), ('mixed',3,20))
        self.assertIsNone(lookup('源赖光','berserker',2,'魔力放出'))
        self.assertEqual(lookup('“山中老人”','assassin',3,'晚钟'), ('buff',1,0))
        self.assertEqual(lookup('“山中老人”','assassin',3,'晚钟，归途'), ('mixed',3,20))
        self.assertIsNone(lookup('吉尔伽美什','archer',3,'收藏家'))
        self.assertEqual(lookup('吉尔伽美什','archer',3,'巴比伦宝库'), ('charge',1,20))
        for title in ('领袖气质', '见证一切之人'):
            self.assertEqual(lookup('吉尔伽美什','archer',1,title), ('buff',3,0))

    def test_multiple_sources_of_charge_and_no_np_gain_confusion(self):
        self.assertEqual(lookup('摩根','berserker',1,'渴望的魅力'), ('mixed',3,20))
        self.assertEqual(lookup('太公望','rider',3,'思想键纹'), ('charge',1,30))
        self.assertEqual(lookup('伊吹童子','berserker',1,'盛夏的女神'), ('buff',3,0))
        self.assertEqual(lookup('伊吹童子','berserker',3,'沙滩启示录'), ('charge',1,30))
        self.assertEqual(lookup('阿周那〔Alter〕','berserker',1,'对邪恶（特殊）'), ('buff',3,0))
        self.assertEqual(lookup('赫拉克勒斯','berserker',1,'勇猛'), ('buff',3,0))
        self.assertEqual(lookup('宫本武藏','saber',2,'天眼'), ('buff',1,0))
        self.assertIsNone(lookup('吉尔伽美什','archer',2,'黄金律'))
        self.assertEqual(RULES['阿拉什','archer'], [(3,('箭矢制作',),'charge',1,20)])

    def test_no_target_prompt_cost_transformation_or_delayed_damage(self):
        self.assertEqual(RULES['尼禄·克劳狄乌斯〔新娘〕','saber'], [])
        self.assertEqual(RULES['宫本武藏','berserker'], [])
        names = {title for rows in RULES.values() for _, titles, *_ in rows for title in titles}
        forbidden = {'予天以星','予地以花','予人以爱','夏日啦啦队队长','湖之加护','夏之妖精',
                     '原初之卢恩','汲取','光之地平线','金星驱动','天魔轰眼','女神的砂糖',
                     '泡影之梦','于宿命之地逝去','女神的恩惠','驰骋天际星之枪尖',
                     '魔力放出（宝石）','绝对豪运宝石圈','不屈不挠','第五势','第五盛'}
        self.assertFalse(names.intersection(forbidden))


if __name__ == '__main__':
    unittest.main()
