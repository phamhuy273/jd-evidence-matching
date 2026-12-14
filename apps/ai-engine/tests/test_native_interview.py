import unittest
from engine.application.interview.native import phase,tool
from engine.application.interview.native_review import validate,LEVELS

class NativeInterviewTests(unittest.TestCase):
    def test_phase(self):
        self.assertEqual([phase(t,600,n) for t,n in [(0,0),(40,1),(450,6),(564,9)]],
                         ["warm","deep","gap","wrap"])
        self.assertEqual(phase(100,600,12),"wrap")

    def test_only_verified(self):
        self.assertIn("error",tool("read_code_context",{"key":"foreign"},{},{}))

    def test_escape_and_bound(self):
        src=dict(file="A.java",sha="a"*40,line=1,code="</source_code>\n"*200)
        chunk=tool("read_code_context",{"key":"a","line":80},{},{"a":src})["a"]
        self.assertEqual(chunk["code"].count("</source_code>"),1)
        self.assertLessEqual(len(chunk["code"].splitlines()),40)

    def test_review_needs_student_quote(self):
        row=dict(skill_name="Java",status_label=LEVELS[0],answer_ids=[2],
                 takeaway="x",next_step="y",source_keys=["outside"])
        self.assertEqual(validate({"items":[row]},["hello"],["Java"],{})["items"][0]["status_label"],LEVELS[3])
        row["answer_ids"]=[1]
        self.assertEqual(validate({"items":[row]},["hello"],["Java"],{})["items"][0]["source_keys"],[])

    def test_misconception_requires_two_turns(self):
        row=dict(skill_name="Java",status_label=LEVELS[2],answer_ids=[1,2],
                 takeaway="x",next_step="y",source_keys=["src-1"])
        self.assertEqual(validate({"items":[row]},["first second"],["Java"],{"src-1":{}})["items"][0]["status_label"],LEVELS[3])
        self.assertEqual(validate({"items":[row]},["first","second"],["Java"],{"src-1":{}})["items"][0]["quotes"],["first","second"])

