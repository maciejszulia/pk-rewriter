import csv
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import run_eval  # noqa: E402


class ChrF(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(run_eval.chrf("Zamknij okno O1.", "Zamknij  okno O1."), 100.0)
        self.assertEqual(run_eval.chrf("abc", "xyz"), 0.0)
        self.assertEqual(run_eval.chrf("", "abc"), 0.0)

    def test_recall_weighs_more_than_precision(self):
        ref = "Zamknij okno O1 w sali S1."
        short, long = "Zamknij okno O1.", "Zamknij okno O1 w sali S1 po zajęciach."
        self.assertGreater(run_eval.chrf(long, ref), run_eval.chrf(short, ref))


class ControlQuestions(unittest.TestCase):
    """Test item C4: 'Wszystkie zawory nie są zamknięte.' with the 2 control questions of data/items.csv."""
    BOTTLE = "Zamiast zamknąć zawory, użyj butelki z wodą."       # the real answer of pk-lora: 0 violations

    def rec(self, text, ok=True):
        return {"id": "C4", "text": text, "ok": ok}

    def verdicts(self, text, yes, no):
        return {("C4", "yes", text): yes, ("C4", "no", text): no}

    def test_clean_text_that_lost_the_meaning_does_not_count(self):
        self.assertTrue(run_eval.is_clean("Wszystkie zawory nie są zamknięte.", self.BOTTLE))
        self.assertIs(run_eval.control_passed(self.rec(self.BOTTLE), self.verdicts(self.BOTTLE, "Nie", "Nie")), False)

    def test_both_control_questions_must_agree(self):
        text = "Żaden zawór nie jest zamknięty."
        self.assertIs(run_eval.control_passed(self.rec(text), self.verdicts(text, "Tak", "Nie")), True)
        self.assertIs(run_eval.control_passed(self.rec(text), self.verdicts(text, "Tak", "Tak")), False)
        self.assertIs(run_eval.control_passed(self.rec(text), self.verdicts(text, "Tak", "")), False)

    def test_a_text_with_violations_does_not_count(self):
        text = "Żaden zawór nie jest zamknięty."
        self.assertIs(run_eval.control_passed(self.rec(text, ok=False), self.verdicts(text, "Tak", "Nie")), False)

    def test_a_missing_verdict_is_not_a_result(self):
        self.assertIsNone(run_eval.control_passed(self.rec("Tekst."), {}))

    def test_the_questions_are_an_upper_bound(self):
        """Known limit: the question of D1 asks only for the number, so a text about an extension cord passes."""
        text = "Przedłużacz prądu P1 działa z ciśnieniem C1 = 2,5 bar."
        self.assertIs(run_eval.control_passed({"id": "D1", "text": text, "ok": True}, run_eval.load_verdicts()), True)

    def test_the_reading_covers_every_clean_answer_of_pk_lora(self):
        lines = (run_eval.RESULTS / "pk-lora-0.8b.jsonl").read_text(encoding="utf-8").splitlines()
        clean = [(r["id"], r["text"]) for r in map(json.loads, lines) if r["ok"]]
        with open(run_eval.VERDICTS.parent / "reading-pk-lora-0.8b.csv", encoding="utf-8", newline="") as fh:
            read = [(r["id"], r["answer"]) for r in csv.DictReader(fh)]
        self.assertEqual(read, clean)

    def test_every_published_answer_has_a_verdict(self):
        verdicts = run_eval.load_verdicts()
        for path in run_eval.RESULTS.glob("*.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                self.assertIsNotNone(run_eval.control_passed(rec, verdicts), f"{path.name} {rec['id']}")


if __name__ == "__main__":
    unittest.main()
