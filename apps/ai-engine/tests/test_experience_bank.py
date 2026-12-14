import os
import unittest
from unittest.mock import patch, MagicMock
import psycopg
from engine.application.interview import experience as bank


class ExperienceTests(unittest.TestCase):
    def test_stack_is_inferred_from_the_evidence(self):
        for path,code,expected in [
            ("X.java","@GetMapping","java-spring"),
            ("auth.service.ts","import {Controller} from '@nestjs/common'","node-nest"),
            ("auth.ts","import express from 'express'","node-express"),
            ("app.py","from fastapi import FastAPI","python-fastapi"),
            ("auth.ts","function check() {}","agnostic")]:
            self.assertEqual(bank.stack_for(dict(file=path,code=code)),expected)
        self.assertFalse(bank.compatible("java","revocation"))
        self.assertIsNone(bank.tag_for("privateProjectAlpha"))

    @patch("engine.application.interview.experience.requests.post")
    def test_learner_does_not_export_names(self,post):
        post.return_value.json.return_value={"embeddings":[[0.0]*1024]}
        cur=MagicMock()
        sources={"s":dict(file="JwtProvider.java",code="@Service")}
        skill=dict(name="JWT",refs=["s"])
        proposal=dict(skill_name="JWT",pattern_id="revocation",score=4,source_key="s",question_id=1)
        rows=[dict(role="evi",text="JwtProvider.java revokeForAlice ProductFlow?"),
              dict(role="student",text="secretAnswer")]
        summary={"items":[dict(skill_name="JWT",source_keys=["s"],quotes=["secretAnswer"],status_label="Đã hiểu")]}
        for change in [dict(score=3),dict(score=6),dict(score=True),dict(source_key="unknown"),
                       dict(question_id=2),dict(pattern_id="JwtProvider.java")]:
            bank.learn(cur,{**proposal,**change},summary,[skill],sources,rows)
        post.assert_not_called()
        bank.learn(cur,proposal,summary,[skill],sources,rows)
        cur.execute.assert_called_once()
        for private in ("JwtProvider","revokeForAlice","ProductFlow","secretAnswer"):
            self.assertNotIn(private,str(cur.execute.call_args)+str(post.call_args))

    @unittest.skipUnless(os.getenv("EVI_TEST_DB"),"QA Postgres only")
    def test_vector_filter(self):
        with psycopg.connect(os.environ["DATABASE_URL"]) as db,db.cursor() as cur:
            cur.execute("CREATE TEMP TABLE evi_examples (LIKE public.evi_examples INCLUDING ALL) ON COMMIT DROP")
            cur.execute("CREATE TEMP TABLE interview_sources(session_id text, source_key text,chunk_id int,repo_id int) ON COMMIT DROP")
            cur.execute("CREATE TEMP TABLE code_chunks(id int,repo_id int,embedding vector(1024)) ON COMMIT DROP")
            def vec(score):
                return str([score,(1-score**2)**.5]+[0]*1022)
            cur.execute("INSERT INTO pg_temp.code_chunks VALUES(1,1,%s::vector)",(vec(1),))
            cur.execute("INSERT INTO pg_temp.interview_sources VALUES('session','s',1,1)")
            def add(pk,stack,pattern,score,tag="jwt",approved=True):
                cur.execute("""INSERT INTO pg_temp.evi_examples
                    (id,skill,question,skill_tag,stack,pattern_id,embedding,approved,quality_score)
                    VALUES(%s,'JWT','JwtProvider.java',%s,%s,%s,%s::vector,%s,4)""",
                    (pk,tag,stack,pattern,vec(score),approved))
            def get():
                return bank.retrieve(cur,"session",[dict(name="JWT",refs=["s"])],
                    {"s":dict(file="auth.ts",code="import express from 'express'")})
            add(1,"java-spring","retry",1)
            add(2,"node-nest","test",1)
            add(3,"agnostic","validation",1,"java")
            add(4,"node-express","failure",.69)
            add(5,"node-express","tradeoff",1,approved=False)
            self.assertEqual(get(),[])
            add(6,"agnostic","boundary",.75)
            add(7,"node-express","revocation",.98)
            add(8,"node-express","concurrency",.84)
            self.assertEqual([r["question"] for r in get()],
                             [bank.PATTERNS["revocation"],bank.PATTERNS["concurrency"]])
            with self.assertRaises(psycopg.errors.CheckViolation),db.transaction():
                cur.execute("UPDATE pg_temp.evi_examples SET quality_score=3 WHERE id=7")
