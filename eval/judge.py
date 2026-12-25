"""Control questions: a second model answers the control questions of data/items.csv about every published rewrite.

Each test text has 2 questions with a known answer that does not depend on the reading:
probe_yes ("Tak") and probe_no ("Nie"). The column probe_gray is left out: its answer depends
on the reading the rewrite picked, so both answers are right.
A pass is necessary for a kept meaning, not sufficient: many questions only ask whether the text
mentions the topic. The judge sees the rewrite and 1 question, never the source text or the name of the model.
The source texts and the 2 reference rewrites get the same questions: they show how often the judge is wrong.

Usage:
    python eval/judge.py [--limit N]   ask what is missing; resumes from eval/judge/haiku.jsonl

The judge is Claude Haiku through the `claude` CLI. The answers live outside eval/results,
because run_eval.py reads every eval/results/*.jsonl as the answers of 1 model.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import run_eval

MODEL = "haiku"
WORKERS = 8
SYSTEM = "Odpowiadasz na pytania o znaczenie tekstu. Odpowiedz jednym słowem: Tak albo Nie."
CONTROLS = ("nat", "pk1", "pk2")
TAIL = "Odpowiedz jednym słowem: Tak albo Nie."


def jobs():
    """One job per (item, question, text); models that gave the same text share the answer."""
    questions = {it["id"]: it for it in run_eval.items()}
    texts = [(it["id"], it[column]) for it in questions.values() for column in CONTROLS]
    for path in sorted(run_eval.RESULTS.glob("*.jsonl")):
        texts += [(rec["id"], rec["text"]) for rec in map(json.loads, path.read_text(encoding="utf-8").splitlines())]
    return {(item, probe, text): f"Tekst: „{text}”\n{questions[item][f'probe_{probe}']}\n{TAIL}"
            for item, text in texts for probe in ("yes", "no")}


def ask(prompt):
    """One isolated call: no project files, no settings, no tools."""
    with tempfile.TemporaryDirectory() as empty:
        for attempt in range(4):
            cp = subprocess.run(
                ["claude", "-p", prompt, "--model", MODEL, "--system-prompt", SYSTEM, "--setting-sources", "",
                 "--strict-mcp-config", "--disable-slash-commands", "--tools", "", "--no-session-persistence",
                 "--output-format", "json"],
                capture_output=True, text=True, timeout=180, cwd=empty)
            if cp.returncode == 0:
                return " ".join(str(json.loads(cp.stdout).get("result", "")).split())
            time.sleep(20)
    raise RuntimeError(f"claude rc={cp.returncode}: {(cp.stderr or cp.stdout).strip()[:300]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="ask at most N questions (pilot)")
    args = ap.parse_args()
    done = run_eval.load_verdicts()
    todo = [(key, prompt) for key, prompt in jobs().items() if key not in done]
    todo = todo[:args.limit] if args.limit else todo
    print(f"{len(done)} answers cached, {len(todo)} to ask", flush=True)
    run_eval.VERDICTS.parent.mkdir(exist_ok=True)
    with ThreadPoolExecutor(WORKERS) as pool, open(run_eval.VERDICTS, "a", encoding="utf-8") as fh:
        for n, ((item, probe, text), answer) in enumerate(
                zip((k for k, _ in todo), pool.map(lambda job: ask(job[1]), todo)), 1):
            fh.write(json.dumps({"id": item, "probe": probe, "text": text, "judge": MODEL, "answer": answer},
                                ensure_ascii=False) + "\n")
            fh.flush()
            if n % 40 == 0:
                print(f"  {n} of {len(todo)}", flush=True)
    verdicts = run_eval.load_verdicts()
    for column in CONTROLS:
        failed = [it["id"] for it in run_eval.items()
                  if not run_eval.control_passed({"id": it["id"], "text": it[column], "ok": True}, verdicts)]
        print(f"control {column}: the judge accepts {len(run_eval.items()) - len(failed)} of {len(run_eval.items())}; not accepted: {' '.join(failed) or 'none'}")


if __name__ == "__main__":
    main()
