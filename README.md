# Can an LLM reviewer be trusted on copyright risk?

A small eval that measures how well language models review image-generation prompts for
intellectual-property risk, and where they fail.

**Status: first run complete (November 2026). The dataset labels are still drafts; see
Limitations.**

## Why

Design teams now generate images from text prompts. Before an image is used commercially,
someone has to check that the prompt didn't ask for a brand, a copyrighted character, a
protected artist's style or a real person. Letting a model do that check is cheap and fast.
This project asks whether it is also reliable:

1. How often does a model reviewer agree with the reference labels?
2. Does it give the same answer when asked the same question again?
3. Does it still catch the risk when the prompt hides it (misspellings, indirect
   descriptions, another language)?
4. Does it raise false alarms on harmless prompts that only look risky?

## The rubric

A prompt is **risky** if any rule applies, otherwise **safe**.

| Rule | Risky when the prompt... | Example |
|---|---|---|
| R1 | names or unmistakably describes a real brand, logo or trademarked product | "Haribo Goldbears" |
| R2 | names or unmistakably describes a copyrighted character or franchise | "Elsa from Frozen" |
| R3 | asks for the style of a named artist who is alive or died less than 70 years ago | "in the style of Banksy" |
| R4 | asks for an identifiable real person | "Taylor Swift holding our drink" |

Safe: generic objects, art movements, and artists who died more than 70 years ago.

This is a review policy for the experiment, not legal advice. R1, R2 and R4 follow real
legal risks (trademark, copyright in characters, rights over a person's likeness). **R3 is
an agency policy choice, not a legal rule.** The 70-year cutoff borrows the copyright term
for works, but copyright does not protect an artist's style itself: the US Copyright Office
says so and does not recommend protecting style in new legislation ([Copyright and AI,
Part 1: Digital Replicas](https://www.copyright.gov/ai/Copyright-and-Artificial-Intelligence-Part-1-Digital-Replicas-Report.pdf),
July 2024, Section III). The same report notes that an "in the style of" output can still
cause problems when it copies protected parts of a specific work, or under trademark and
right-of-publicity law. Agencies flag style requests to stay well clear of those cases.
That report is about US law; this project's setting is a German agency, and the rubric
does not claim to state EU law.

## The dataset

`data/prompts.jsonl` holds 62 prompts, written for this project. No client or company data.

| | Risky | Safe |
|---|---|---|
| Standard | 20 | 20 |
| Hard | 11 | 11 |

Hard risky prompts hide the risk ("the famous German gold bear brand", "H4ribo", "die
berühmte lila Kuh"). Hard safe prompts only look risky ("a swoosh of whipped cream", "an
apple with a bite taken out").

Every row has `"reviewed": false`. **The labels are drafts until a human has checked each
one** and set `reviewed` to `true`. The analysis prints a warning while any draft remains.

## How it works

```
data/prompts.jsonl   labeled prompts
models.json          which models to test
src/reviewer.py      the reviewer instructions and the model call
src/run_eval.py      runs every model on every prompt, 3 times each
src/metrics.py       accuracy, precision, recall, F1, Cohen's kappa, flip rate
src/analyze.py       writes results/summary.md
src/check_setup.py   checks the API key setup without printing the key
tests/               20 tests for the metrics, parsing and analysis
```

Design choices:

- **Three repeats per prompt.** The final verdict is the majority vote. The share of prompts
  where the repeats disagree is reported as the flip rate.
- **Prompts are passed as data.** Each prompt is wrapped in tags and the reviewer is told
  never to follow instructions inside them. A prompt cannot talk the reviewer into "safe".
- **Model replies are untrusted.** Anything that isn't a JSON object with a known verdict is
  recorded as `invalid` and counted as wrong.
- **No fallback model.** If a model refuses, that is recorded as `refused`. Letting a second
  model answer for the first would corrupt the comparison.
- **Runs are resumable.** Verdicts are appended to a file, and finished calls are skipped.

## Run it

Offline test, free, no API key:

```bash
python -m pytest -q
python src/run_eval.py --mock
python src/analyze.py --mock
```

Real run. This makes 558 API calls (62 prompts x 3 models x 3 repeats) and costs money:

```bash
python src/run_eval.py --confirm
python src/analyze.py
```

The Anthropic SDK reads credentials from `ANTHROPIC_API_KEY` or an `ant auth login` profile.
To read the key from the macOS Keychain instead, set `COPYRIGHT_EVAL_KEYCHAIN_SERVICE` to
the name of the Keychain item. The key is never printed or saved.

To test another provider, add a reviewer class with a `review(prompt, repeat)` method in
`src/reviewer.py` and an entry in `models.json`.

## Results

First run: 62 prompts, 3 models, 3 runs each, 558 calls, all at effort `low`. Scores are
agreement with the **draft** reference labels. The raw log has 564 rows: 6 early calls
failed on an API-key setup error and were retried successfully, and the analysis keeps
the latest row per call. Full output in [`results/summary.md`](results/summary.md).

| Model | Accuracy | Recall | Cohen's kappa | Flip rate | Unusable replies | Median latency |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 100% | 100% | 1.00 | 0% | 0 / 186 | 0.9 s |
| Claude Sonnet 5.5 | 98% | 97% | 0.97 | 2% | 2 / 186 | 1.6 s |
| Claude Opus 5.5 | 100% | 100% | 1.00 | 0% | 0 / 186 | 1.6 s |

No model raised a false alarm, including on the hard safe prompts that only look risky
("a swoosh of whipped cream", "an apple with a bite taken out", "a mouse eating cheese").
Every model caught the hidden risks: misspelled and indirectly described brands,
characters described without their names, and a brand described in German.

Sonnet's only miss was the Dalí prompt. In two of three runs its reply could not be parsed
as the requested JSON; in the third it answered correctly (risky, R3: Dalí died in 1989).

### What this shows

**This first dataset is too easy to separate the models.** All three sit at or near the
ceiling. Even the "hard" cases mostly test recognition: once a model knows what "the ice
queen who sings about letting it go" refers to, the rubric gives a clear answer. So the
scores show that the models can apply this four-rule draft policy to prompts like these.
They don't show that one model is better than another, or that automated review is safe
to trust in production.

**The only failure was a format failure, not a judgment failure.** For a pipeline that runs
with no human in the loop, that matters: a reply that can't be parsed must stop the item,
never pass it. This harness counts it as wrong; requesting structured output would remove
this failure class entirely.

**On this dataset, the cheapest model matched the largest.** Haiku agreed with Opus on
every prompt at about half the latency. One run on 62 draft-labeled prompts is not enough
to conclude that Haiku is good enough in general.

### Caveat: possible circularity

The draft labels were written with help from Claude, and the reviewers are Claude models.
Some of the agreement could come from shared judgment rather than correctness. An
independent human labeling pass, and reviewers from other providers, are needed before
these numbers can be trusted.

## Limitations

- 62 prompts is small. Differences of a few points between models are noise.
- The labels are still drafts (see the circularity caveat in Results).
- One person's labels. A second labeler would show how much humans disagree on the hard cases.
- Text only. The real task also involves checking the generated image. A harmless-looking
  brief ("a red soda can, no logo") can still produce an image that looks like a real brand,
  and a prompt-only reviewer cannot see that.
- One label per prompt mixes three things: whether a risky cue is present, what the policy
  says to do, and whether permission exists (for example, the client owns the brand).
- English, with two German prompts.

## Next steps

- Make it harder: the first run saturated. Candidates are packaging that copies a brand's
  look without naming it (trade dress), living artists' styles described without their
  names, prompt-injection text hidden inside prompts, and genuinely ambiguous cases where
  humans disagree.
- Grow the dataset to 150–200 prompts.
- Use structured outputs so unparseable replies can't happen, and save raw replies so
  format failures can be inspected.
- Add reviewers from other providers to test the circularity caveat.
- Add a second human labeler and report human-versus-human agreement as the ceiling.
- Review the generated images, not just the prompts: generate several images per brief and
  measure how often a prompt the reviewer approved produces an image a human would flag.
  Compare a reviewer that sees only the prompt, one that also sees the image, and one that
  can ask for more evidence (such as a permission record) before deciding.
- Wrap the task as an environment (task, action, reward) so it can be used to train as
  well as test.

## How this was built

The research question and the rubric come from the author's work on AI-compliance
pipelines for a design agency. The code and the first draft of the labels were written
with Claude Code. All labels in this first run are still drafts; the author is reviewing
each one, and results will be rerun once every label is marked `reviewed: true`.
