import unittest
from types import SimpleNamespace
from generate_rag_cell_qa import Source, prelim, verified, generate_table, select

HTML='''<table><caption>Example province statistics</caption><thead><tr><th rowspan="2">Province</th><th colspan="2">2018</th><th colspan="2">2019</th></tr><tr><th>Rate</th><th>Status</th><th>Rate</th><th>Status</th></tr></thead><tbody><tr><th scope="row">Ontario</th><td>15.5</td><td>Active</td><td>16.2</td><td>Inactive</td></tr><tr><th scope="row">Alberta</th><td>17.2</td><td>Active</td><td>18.1</td><td>Active</td></tr></tbody></table>'''
D={'id':'test','title':'Province statistics','html':HTML,'qas':[{'question':'SECRET_OLD_Q','answer':'SECRET_OLD_A'}]}
Q={'question':'What rate was recorded for Ontario in 2018?','answer':'15.5','target':[3,2]}
R={'id':'q0','valid':True,'answer':'15.5','target':[3,2],'row_identifiers':[[3,1]],'reason':'Direct lookup'}
class FakeAPI:
    def __init__(self,review):self.review=review;self.calls=[]
    def call(self,model,system,payload):
        self.calls.append((model,system,payload))
        if len(self.calls)==1:return {'questions':[Q,{**Q,'answer':'wrong'},{**Q,'question':'Was the rate 15.5?'},{**Q,'question':'What is row 3 column 2?'}]}
        return {'reviews':self.review}
class Tests(unittest.TestCase):
    def setUp(self):self.src=Source(D)
    def test_validation(self):
        err,c=prelim(self.src,Q);self.assertIsNone(err)
        err,q=verified(self.src,c,R,'wtq','test');self.assertIsNone(err)
        self.assertEqual(q['answer'],'15.5');self.assertEqual(q['column_path'],['2018','Rate']);self.assertEqual(q['row_labels'],['Ontario']);self.assertEqual(q['question_type'],'header_disambiguation')
        self.assertEqual(verified(self.src,c,{**R,'target':[3,4]},'wtq','test')[0],'review_target_mismatch')
        self.assertEqual(verified(self.src,c,{**R,'answer':'15.6'},'wtq','test')[0],'review_answer_mismatch')
        self.assertEqual(verified(self.src,c,{**R,'row_identifiers':[[4,1]]},'wtq','test')[0],'invalid_row_evidence')
        self.assertEqual(verified(self.src,c,{**R,'valid':False},'wtq','test')[0],'review_rejected')
    def test_independent_review_and_rejections(self):
        api=FakeAPI([R]);a=SimpleNamespace(generator_model='gen',reviewer_model='rev',questions_per_table=10,oversample=2)
        qs,audit=generate_table(self.src,'wtq','test',a,api)
        self.assertEqual(len(qs),1);self.assertEqual(len(audit['rejections']),3)
        self.assertNotIn('qas',api.calls[0][2]);self.assertNotIn('SECRET_OLD_Q',str(api.calls))
        self.assertEqual(api.calls[1][2]['questions'],[{'id':'q0','question':Q['question']}])
        self.assertEqual(select(qs+qs,10,42,'wtq','test'),qs)
    def test_incomplete_review_excluded_after_retries(self):
        a=SimpleNamespace(generator_model='gen',reviewer_model='rev',questions_per_table=10,oversample=2)
        api=FakeAPI([]);qs,audit=generate_table(self.src,'wtq','test',a,api)
        self.assertEqual(qs,[])
        self.assertEqual(len(api.calls),4)
        self.assertEqual(audit['rejections'][-1]['reason'],'review_missing_after_retries')
        self.assertEqual(len(audit['review_attempts']),3)
    def test_missing_retry_recovers_without_rechecking_valid(self):
        q2={'question':'What rate was recorded for Alberta in 2018?','answer':'17.2','target':[4,2]}
        r2={**R,'id':'q1','answer':'17.2','target':[4,2],'row_identifiers':[[4,1]]}
        class PartialAPI:
            def __init__(self):self.calls=[]
            def call(self,model,system,payload):
                self.calls.append(payload)
                if len(self.calls)==1:return {'questions':[Q,q2]}
                if len(self.calls)==2:return {'reviews':[R]}
                return {'reviews':[r2]}
        api=PartialAPI();a=SimpleNamespace(generator_model='gen',reviewer_model='rev',questions_per_table=10,oversample=2)
        qs,audit=generate_table(self.src,'wtq','test',a,api)
        self.assertEqual(len(qs),2)
        self.assertEqual(api.calls[2]['questions'],[{'id':'q1','question':q2['question']}])
        self.assertEqual(api.calls[2]['review_attempt'],2)
        self.assertEqual(audit['rejections'],[])
    def test_duplicate_id_never_accepted(self):
        a=SimpleNamespace(generator_model='gen',reviewer_model='rev',questions_per_table=10,oversample=2)
        qs,audit=generate_table(self.src,'wtq','test',a,FakeAPI([R,R]))
        self.assertEqual(qs,[])
        self.assertEqual(audit['review_attempts'][0]['duplicate_ids'],['q0'])
    def test_explicit_rejection_not_retried(self):
        a=SimpleNamespace(generator_model='gen',reviewer_model='rev',questions_per_table=10,oversample=2)
        api=FakeAPI([{**R,'valid':False}]);qs,audit=generate_table(self.src,'wtq','test',a,api)
        self.assertEqual(qs,[]);self.assertEqual(len(api.calls),2)
        self.assertEqual(audit['rejections'][-1]['reason'],'review_rejected')
    def test_invalid_positions(self):
        self.assertIsNone(self.src.target([1,2]));self.assertIsNone(self.src.target([True,2]));self.assertIsNone(self.src.target([3,99]))
if __name__=='__main__':unittest.main()
