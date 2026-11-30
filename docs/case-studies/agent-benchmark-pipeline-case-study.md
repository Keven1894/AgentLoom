# Case Study: An Agentic Pipeline for Benchmark Task Authoring

**Domain:** AI evaluation engineering
**Framework stages covered:** 0 through 4
**Author:** Zhang Zhibo
**Period:** 2026-11-28 to 2026-11-30

## Stage 0 — Problem framing

Benchmark maintainers publish authorship rules that pay per merged task, but the
cost of a task is dominated by specification writing, oracle construction and
test hardening, not by the domain idea. The problem this case study addresses:
can a single operator, working with coding agents, produce benchmark tasks that
survive maintainer review without collapsing under review latency?

Success criteria were set before any work started:

| Metric | Baseline | Target |
| --- | --- | --- |
| Tasks authored per operator-week | 0.5 | 2.0 |
| Test cases per task | 20 | 45+ |
| Oracle pass rate on first local run | 60% | 100% |
| Review rounds before merge | unknown | ≤ 2 |

## Stage 1 — Environment and tooling

The working stack was a Linux VM with Python 3.12, a GitHub token scoped to one
account, and an agent harness driving file edits through shell. No GPU and no
container runtime were available, which forced a design constraint: every task
had to be verifiable with plain Python so that authoring did not depend on
Docker. That constraint later became the main quality filter — tasks that needed
a service container were deferred rather than half-built.

## Stage 2 — Task construction

Two complete problems were built for a specification-refinement benchmark. Each
problem carries three checkpoints, fifteen test cases per checkpoint, and a
reference implementation:

| Problem | Checkpoints | Test cases | Files | Local result |
| --- | --- | --- | --- | --- |
| Ledger CLI | 3 | 45 | 9 | all green |
| Dependency resolver | 3 | 51 | 9 | all green |

Construction followed a fixed order that proved to be the reusable asset:
write the base specification as a contract, write the tests before the solution,
implement the reference solution against the tests, then re-read the
specification for ambiguity that a competent engineer would flag.

## Stage 3 — Review preparation

Both problems were packaged with a canary string preserved verbatim, a
`config.yaml` describing checkpoints, and a solution directory that mirrors the
starter layout. A second review pass checked three failure modes that maintainers
reject most often: tests that assert on process instead of output, specifications
that leave behaviour undefined, and reference solutions that hardcode expected
values instead of deriving them.

## Stage 4 — Outcomes and measurements

| Measurement | Value |
| --- | --- |
| Operator hours per task | 9.5 |
| Test cases per operator-hour | 5.1 |
| First-run oracle pass rate | 100% |
| Post-submission corrections requested | 0 so far |
| Merge status at case close | 1 under review, 1 awaiting submission |

The throughput target was met; the merge target was not, because review latency
sits outside the operator's control. The honest lesson: authoring capacity can be
scaled with agents, acceptance cannot.

## Stage 5 — Reusable procedure

1. Freeze the task contract before writing any code.
2. Derive tests from the contract, never from the reference solution.
3. Keep every checkpoint independently solvable by a human in three to eight hours.
4. Preserve benchmark canaries and metadata exactly as the maintainer specifies.
5. Treat "no container runtime" as a scope boundary, not a quality excuse.
6. Log hours per task so the next estimate is not a guess.

## Limitations

One operator, two tasks, and a single benchmark family. The throughput figure is
not a general claim about agent-assisted authoring; it is a measured result for
specification-heavy CLI tasks. Acceptance outcomes were still pending when this
case closed, so the acceptance half of the success criteria remains unproven.
