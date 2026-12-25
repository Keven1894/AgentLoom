import unittest
from pathlib import Path
from paper_check import read, digest, evaluate
from reader_load import analyze, compare, score, words
EX=Path(__file__).parent/'example'
def get(name): return read(EX/(name+'.json'))
class Reader(unittest.TestCase):
    def setUp(self):
        self.d=get('draft')
        self.k=get('pearc.key')
        self.p=get('pearc.profile')
        self.run=get('pearc.run.fixture')
    def test_english(self):
        self.assertEqual(words('21/21 PM2.5 13.2% 1,000 case-control.'),['21/21','pm2.5','13.2%','1,000','case-control'])
    def test_offsets(self):
        for row in analyze(self.d,self.p)['locations']:
            self.assertEqual(row['text'],self.d[row['block']][row['char_start']:row['char_end']])
    def test_abc(self):
        a,b,c=[analyze(get('design.'+v),get('design.profile')) for v in 'abc']
        self.assertEqual([x['peak_sentence_new'] for x in (a,b,c)],[6,2,3])
        self.assertEqual([x['peak_window_new'] for x in (a,b,c)],[6,6,6])
        self.assertEqual([x['tasks']['control_selection']['min_words'] for x in (a,b,c)],[9,19,9])
    def test_repeat(self):
        p={'audience':'x','terms':{'A':['a'],'B':['b']},'tasks':{'t':['A','B']},'window':3}
        r=analyze({'s':'A x y z A B.'},p)
        self.assertEqual((r['tasks']['t']['min_words'],r['peak_window_new']),(2,1))
    def test_no_match(self):
        self.d['result']=self.d['result'].replace('18/21','118/21')
        r=analyze(self.d,self.p)
        self.assertIsNone(r['tasks']['preflight_vs_inspection']['ready_word'])
    def test_late(self):
        p={'audience':'x','terms':{'def':['it means'],'term':['ABC']},'prerequisites':[['def','term']]}
        d={'s':'ABC. It means a test.'}
        self.assertEqual(analyze(d,p)['late_or_absent'][0]['wait_words'],3)
        p['known']=['def']
        self.assertFalse(analyze(d,p)['late_or_absent'])
    def test_profile(self):
        self.p['terms']['conflict']=['LLM']
        with self.assertRaises(ValueError): analyze(self.d,self.p)
    def test_input_order(self):
        s=get('spec')
        s['reader_profile']=self.p
        self.assertIn('reader_diagnostics',evaluate(s,self.d))
        self.assertEqual(evaluate(s,self.d,get('review.fixture'))['state'],'STALE_REVIEW')
        with self.assertRaises(ValueError): evaluate(s,dict(reversed(list(self.d.items()))))
    def test_not_gate(self):
        s=get('spec')
        s['reader_profile']=self.p
        self.p['tasks']['new']=['LLM']
        self.p['terms']['LLM']=['language models']
        self.assertEqual(evaluate(s,self.d)['state'],'AWAIT_INDEPENDENT_REVIEW')
    def test_baseline_keeps_its_own_order(self):
        a='Background words fill this opening block for a while.'
        b='The decision is here.'
        p={'audience':'x','order':['b','a'],'terms':{'dec':['decision']},'tasks':{'q':['dec']}}
        base,delta=compare({'b':b,'a':a},{'a':a,'b':b},p)
        self.assertEqual(base['tasks']['q']['ready_word'],11)
        self.assertEqual(delta['tasks']['q']['ready_word'],-9)
        base,_=compare({'b':b,'a':a},{'old':a+' '+b},p)
        self.assertEqual(base['order'],['old'])
    def test_english_only(self):
        p={'audience':'x','terms':{}}
        with self.assertRaises(ValueError): analyze({'a':'我们先看结论。然后讨论方法。'},p)
        self.assertEqual(analyze({'a':'Officials in Shenzhen (深圳) agreed to the plan last week after review.'},p)['sentences'],1)
    def test_probe(self):
        r=score(self.d,self.k,self.run)
        self.assertEqual((r['accuracy'],r['unknown'],r['correct_with_located_quote']),(.5,1,2))
        self.run['answers']['preflight']['quote']='wrong'
        self.assertEqual(score(self.d,self.k,self.run)['correct_with_located_quote'],1)
    def test_human(self):
        self.run.update(kind='human',effort=7,seconds=53,backtracks=1)
        self.assertEqual(score(self.d,self.k,self.run)['effort'],7)
        self.run['effort']=10
        with self.assertRaises(ValueError): score(self.d,self.k,self.run)
    def test_probe_binding(self):
        with self.assertRaises(ValueError): score(dict(reversed(list(self.d.items()))),self.k,self.run)
        self.k['independent']['value']='19/21'
        with self.assertRaises(ValueError): score(self.d,self.k,self.run)
