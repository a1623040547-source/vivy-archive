import unittest
from dataclasses import replace
from practice_review import Batch, Grant, Scope, candidates


class PracticeTest(unittest.TestCase):
    def test_reference(self):
        ref='@book/cookbook/1.0.1/experiment'
        user=Scope('A','P','reading','night')
        grant=Grant(user,'r1',100)
        grants={user:grant}
        rating=dict(reference=ref,label='helpful',time=60,source='reader',state='candidate')
        trial=dict(reference=ref,scope=user,revision='r1',time=50,used=True,artifact='a'*64,accepted=False)
        def read(scope=user, current=grants.get, now=70, ratings=(rating,), trials=(trial,), enabled=(ref,), source=user):
            return candidates(scope,grant,current,now,enabled,Batch(source,'r1',tuple(ratings)),trials)
        self.assertFalse(read()[0]['outcome'])
        self.assertEqual(read()[0]['attribution'],'unconfirmed')
        self.assertEqual(read(ratings=[rating,dict(rating,time=61,label='irrelevant')])[0]['label'],'irrelevant')
        for key,value in [('account','B'),('context','day'),('recipient','matsumoto'),('project','other')]:
            self.assertFalse(read(scope=replace(user,**{key:value})))
        self.assertFalse(read(source=replace(user,account='B')))
        self.assertFalse(read(enabled=['@book/cookbook/2.0.0/experiment']))
        self.assertFalse(read(trials=[dict(trial,used=False)]))
        self.assertFalse(read(ratings=[]))
        self.assertFalse(read(now=100))
        self.assertFalse(read(ratings=[dict(rating,note='synthetic')]))
        self.assertFalse(read(current=lambda _:grants.pop(user,None)))
        self.assertFalse(read())
        grants[user]=replace(grant,revision='r2')
        self.assertFalse(read())
