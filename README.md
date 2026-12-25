# Hiring signals

A job listing disappears from one daily scan. Was it removed, or did the source stop returning complete results? This offline Python example compares snapshots of a fictional employer, separates changes from coverage gaps, and ranks a small set of research hypotheses for human review.

The code is a new implementation of selected methods from a hiring research pilot. The pilot paired daily source reviews with a weekly brief. The public exercise starts with local, synthetic inputs. It contains no employer data, collected descriptions, source captures, original findings, online retrieval, model calls or delivery service.

## Run the example

Use Python 3.11 or later. No dependencies or network connection are required.

```sh
python review.py
python -m unittest -v
```

[example.json](example.json) supplies four daily scans and a fictional analyst proposal. The command prints a JSON report. To use another file, run `python review.py local/scans.json`. Invalid files exit with code 2. To explore changes before writing proposals, set `proposals` to an empty list.

| Example day | Observation | Decision |
| --- | --- | --- |
| 1 | Five distinct jobs, four descriptions | Establish the baseline |
| 2 | Only two of five jobs returned, both with descriptions | Report 40% list coverage and no removal events |
| 3 | One ID missing, one edited, one description filled in, one new ID | Mark the absent role missing and retain the new and revised roles for review |
| 4 | Another complete scan 24 hours later still lacks the missing ID | Record a removal and add a second new role |

The example retains proposal 1 with a score of 70. The workshop might be preparing more units, or it may just be maintaining a prototype. The analyst records a possible follow-up observation. A score quantifies priority for review and says nothing about the probability of a launch.

## Decisions from snapshot to brief

### 1. Preserve the denominator

Use one source scope per company and strictly increasing timestamps with a UTC offset. Match by company and source job ID. The timestamp records observation time. A baseline can include long-standing listings, so its date cannot establish when recruitment started.

[Board.ingest](signals.py) reports three separate proportions. Zero denominators produce `null`.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| `list_coverage` | Distinct captured IDs | Source-reported total |
| `text_per_saved` | Distinct IDs with text | Distinct captured IDs |
| `text_per_listed` | Distinct IDs with text | Source-reported total |

On day 2, all saved jobs have descriptions while only 40% of listed jobs have text. A count mismatch can also produce a ratio above one. Review the source before interpreting any flagged scan.

### 2. Infer changes conservatively

- The first complete scan establishes a baseline. Repeated IDs count once. Conflicting copies, a failed parse, a different scope, a count mismatch or a fall of **more than 20%** against the last complete scan block absence decisions.
- This implementation skips edits and new jobs on incomplete scans. A reliable positive sighting in a partial scan of the same scope can interrupt a missing streak. Repeated large drops may need a separately reviewed baseline.
- Compare whitespace-normalized title, department, location and description. Preserve earlier text during a detail-fetch gap. Filling an empty description generates `text_added` and by itself does not count as expansion.
- A new ID with a previously observed title and location is a possible repost. A returning ID after confirmed removal counts as reopened. A temporarily missing ID can reappear without becoming a new job.
- One complete absence sets `missing`. A subsequent complete absence at least 24 hours later sets `removed`. The posting may have closed for many reasons. The data cannot establish whether someone was hired.

### 3. Select a reading list

Each input file covers one review interval. In `weekly` mode, include a starting complete snapshot followed by the interval to review. Later events accumulate within this file. In `baseline` mode use one complete scan per employer. The program does not fetch data or impose calendar cutoffs.

Weekly review considers new, revised, reopened or possibly reposted roles that have text and remain visible at the latest comparable observation. Keep one example per title per company. The shortlist takes the 12 highest priorities, then up to two more in ID order from the remaining pool, offset by `rotation`. The English keyword groups are illustrative. For example, manufacturing adds six, a domain such as robotics adds four, and an internship subtracts seven. The full rules are in `priority()`.

This sampling favors unusual roles and can hide growth across cities. A reading list cannot estimate hiring shares. The reading priority does not enter the hypothesis score.

### 4. Review evidence and rank hypotheses

For up to six proposals, provide one to four selected IDs at one employer plus an observation, hypothesis, alternative explanation and next check. An analyst supplies 0–5 integer ratings for novelty, importance and evidence, along with the context and veto flags. The script checks those inputs and calculates the remaining terms.

| Term | Weight | Rule |
| --- | ---: | --- |
| Novelty | 25 | Cap at 2 without verified context |
| Importance | 25 | Analyst judgment of the potential commercial consequence |
| Evidence | 20 | Below 3 excludes the proposal |
| Distinct titles | 15 | One title earns 1, two earn 4, three or more earn 5 |
| Timing | 15 | New, revised or reopened earns 4, possible repost alone earns 1 |

Multiply the weighted sum by 20, divide by 100 and round to the nearest whole point. The initial baseline omits timing and divides by 85. For the example, `(25×2 + 25×4 + 20×4 + 15×4 + 15×4) × 20 / 100 = 70`. A veto excludes a proposal regardless of score. Keep at most five proposals scoring at least 65. The retained list can be empty. Numbers in the output refer to the one-based input order.

### 5. Revisit the inference

Record what would support or weaken the claim, compare subsequent observations with the prediction, and ask readers whether it added useful information. The public exercise stops at candidate selection. Human reviewers remain responsible for factual support, novelty, duplicate hypotheses and later validation. In-memory comparisons here provide no durable archive.

## 中文快速开始

使用 Python 3.11 或更高版本执行 `python review.py`，再运行 `python -m unittest -v`。所有岗位和推断都为虚构，程序只读取本地 JSON 文件。

第 2 天只取得 5 个岗位中的 2 个。已保存岗位的正文完整率为 100%，按来源总数计算却只有 40%。程序会保留覆盖率警告，暂停下架判断。随后两次完整扫描相隔至少 24 小时，且都未看到相同岗位时，才记为下架。岗位消失的原因仍需调查。

初次盘点和常规周报采用不同计分分母。阅读优先级只用于抽样，研究分数只用于决定哪些假设值得追踪。请在输入中分别保留观察事实、假设、其他解释和下一项可验证事件。

## Related work

[Project directory and development notes](https://github.com/ethanShen1017/engineering-projects) · [MIT license](LICENSE)
