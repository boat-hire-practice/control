"""Runs the tests of a version inside the closed room. The checker outside decides; an exit code or the word 'passed' alone doesn't count.
It reports a word that only this run knows, how many tests ran, whether the test tool is still the same as before the delivered
code was loaded, and whether three tests that must fail did fail. Limit: delivered code runs in the same process, so a very
elaborate forgery stays possible. That is why the fixed examples, compared outside, and the reviewer count beside it."""
import json, os, sys, unittest
WORD, REPORT = json.load(sys.stdin)["word"], os.dup(1)          # the report goes out past everything that delivered code can put in place of the output
WATCHED = [unittest.TestCase, unittest.TestResult, unittest.TestSuite, unittest.BaseTestSuite, unittest.TestLoader, unittest.case._Outcome, unittest.case, unittest.suite, unittest.loader, unittest.result]
def picture(): return [sorted((n, id(v)) for n, v in vars(k).items() if not n.startswith("__")) for k in WATCHED]


class MustFail(unittest.TestCase):
    def test_equal(self): self.assertEqual(1, 2)
    def test_true(self): self.assertTrue(False)
    def test_raise(self): raise ValueError("on purpose")


# the delivered code decides nothing about 'equal': a value of its own making that says so itself doesn't count
real = unittest.TestCase.assertEqual
def strict(self, first, second, msg=None):
    for x in (first, second):
        for k in type(x).__mro__:
            if "__eq__" in vars(k) and k.__module__ not in KNOWN and not hasattr(k, "__dataclass_fields__"): raise self.failureException(f"{type(x).__name__} decides by itself what it is equal to")
    real(self, first, second, msg)
KNOWN = frozenset(sys.stdlib_module_names) - {"__main__"}
unittest.TestCase.assertEqual = strict
before = picture(); sys.path.insert(0, os.getcwd())
suite = unittest.defaultTestLoader.discover("tests", top_level_dir="."); result = unittest.TestResult(); suite.run(result)
must = unittest.TestResult(); unittest.defaultTestLoader.loadTestsFromTestCase(MustFail).run(must)
bad = [*result.failures, *result.errors, *((t, "should have failed") for t in result.unexpectedSuccesses)]
os.write(REPORT, ("\n".join(str(text)[-1500:] for _, text in bad[:3]) + "\n" + json.dumps({"word": WORD, "ran": result.testsRun, "skipped": len(result.skipped), "bad": len(bad), "same": picture() == before, "must_fail": len(must.failures) + len(must.errors)}) + "\n").encode("utf-8", "replace"))
os._exit(1 if bad else 0)
