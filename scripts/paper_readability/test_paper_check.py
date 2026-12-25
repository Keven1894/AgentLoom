from pathlib import Path
import unittest
from paper_check import evaluate,read,digest,order_digest
ex=Path(__file__).parent/'example'
class TestWriting(unittest.TestCase):
    def setUp(self):
        self.s=read(ex/'spec.json')
        self.d=read(ex/'draft.json')
        self.r=read(ex/'review.fixture.json')
    def gate(self):
        return evaluate(self.s,self.d,self.r)['state']
    def test_no_self_approval(self):
        self.r['reviewer_id']=self.s['writer_id']
        with self.assertRaises(ValueError): self.gate()
    def test_reader_required(self):
        self.assertEqual(evaluate(self.s,self.d)['state'],'AWAIT_INDEPENDENT_REVIEW')
    def test_pass_goes_to_author(self):
        self.assertEqual(self.gate(),'READY_FOR_AUTHOR')
    def test_denominator(self):
        self.d['result']=self.d['result'].replace('18/21','18/20')
        self.assertEqual(self.gate(),'REVISE')
    def test_digits(self):
        self.d['lesson']=self.d['lesson'].replace('1/3','11/3')
        self.assertEqual(self.gate(),'REVISE')
    def test_forbidden_claim(self):
        self.d['intro']+=' We ran the repaired jobs.'
        self.assertEqual(self.gate(),'REVISE')
    def test_missing(self):
        del self.d['lesson']
        self.assertEqual(self.gate(),'REVISE')
    def test_unreviewed(self):
        del self.r['checks']['lesson']
        with self.assertRaises(ValueError): self.gate()
    def test_stale_text(self):
        self.d['intro']+=' Here is why.'
        self.assertEqual(self.gate(),'STALE_REVIEW')
    def test_stale_scope(self):
        self.s['audience']='Other'
        self.assertEqual(self.gate(),'STALE_REVIEW')
    def test_invented_quote(self):
        self.r['checks']['abstract']['quote']='a sentence not in the paper'
        with self.assertRaises(ValueError): self.gate()
    def test_human(self):
        self.r['checks']['lesson'].update(verdict='human',action='Resolve policy scope.')
        self.assertEqual(self.gate(),'NEEDS_AUTHOR')
    def test_warning_not_fatal(self):
        self.d['intro']=self.d['abstract']+' '+self.d['intro']
        result=evaluate(self.s,self.d)
        self.assertTrue(any(n['code']=='REPEATED_SPAN' for n in result['notes']))
        self.assertEqual(result['state'],'AWAIT_INDEPENDENT_REVIEW')
    def test_same_values_wrong_binding(self):
        # Deliberate counterexample. Locked tokens alone cannot verify roles.
        self.d['result']=self.d['result'].replace('21/21','TMP').replace('18/21','21/21').replace('TMP','18/21')
        self.assertEqual(evaluate(self.s,self.d)['state'],'AWAIT_INDEPENDENT_REVIEW')
        self.r['draft_hash']=self.r['blind']['draft_hash']=digest(self.d)
        self.r['checks']['result'].update(quote='passed preflight on 18/21',verdict='revise',reason='Metrics reversed',action='Restore 21/21 admission, 18/21 verified.')
        self.assertEqual(self.gate(),'REVISE')
    def test_placeholder(self):
        self.s['mode']='submission'
        self.d['lesson']+=' DOI to be inserted.'
        self.assertEqual(self.gate(),'REVISE')
    def test_reordered_blocks_need_a_new_review(self):
        self.d=dict(reversed(list(self.d.items())))
        self.assertEqual(digest(self.d),self.r['draft_hash'])
        self.assertEqual(self.gate(),'STALE_REVIEW')
    def test_blind_read_belongs_to_this_draft(self):
        self.r['blind']['draft_hash']='0'*64
        out=evaluate(self.s,self.d,self.r)
        self.assertEqual((out['state'],out['stale']),('STALE_REVIEW',['blind.draft_hash']))
    def test_review_without_blind_record_is_stale(self):
        del self.r['blind']
        self.assertEqual(self.gate(),'STALE_REVIEW')
    def test_blind_reader_is_not_the_writer(self):
        self.r['blind']['reviewer_id']=self.s['writer_id']
        with self.assertRaises(ValueError): self.gate()
    def test_empty_blind_read(self):
        for f in ('problem','consequence','decision','limit'): self.r['retelling'][f]='Not stated here.'
        with self.assertRaises(ValueError): self.gate()
    def test_reader_missed_the_decision(self):
        self.r['retelling']['decision']='not stated here'
        self.assertEqual(self.gate(),'NEEDS_AUTHOR')
    def test_limit_may_come_later(self):
        self.r['retelling']['limit']='not stated here'
        self.assertEqual(self.gate(),'READY_FOR_AUTHOR')
    def test_first_guess_is_recorded(self):
        del self.r['retelling']['first_guess']
        with self.assertRaises(ValueError): self.gate()
if __name__=='__main__': unittest.main()
