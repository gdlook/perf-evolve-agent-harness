# Implementation status

**English** · [简体中文](STATUS.zh-CN.md) · [Project home](../README.md)

**Phase 1: the local decision loop is implemented.** The offline suite exercises the orchestration and plugin contracts. It does not certify the quality of a live model or deployment readiness.

## What is covered

- [Decision loop](../tests/test_decision_loop.py): five role calls, constrained actions, probe results, independent verification and review, measured feedback, budget exhaustion and rejection of inconsistent plans.
- [Workflow](../tests/test_orchestrator.py) and [loader](../tests/test_loader.py): ten-step mock, manifest loading, pause and resume, and separation of module commands from the framework.
- [Memory and roles](../tests/test_phase2.py) and [plugin integration](../tests/test_phase456.py): retrieval modes, runtime selection, digest writes, gate decisions and human intervention.
- [Tool tests](../tests/test_retry_tools_jobs.py): transient retries, unknown write results, output spill and background job events.
- [Quant backtest module](../tests/test_quant_backtest.py): grid indicator cache/batch candidates, parity checks, replan on a low-value candidate, dataset drift blocking, paused resume, replay retrieval and digest idempotence.
- [Quant real snapshot module](../tests/test_quant_real.py): real daily-bar snapshot ingestion, snapshot contract validation, full parity run, replan on a low-value candidate, tampered slice and manifest drift blocking.

## Delivery checklist

| Area | Implemented | Boundary |
|---|---|---|
| Module contract | Manifest and command schemas, ordered steps, optional loop | Scripts and business thresholds come from the module. |
| Workflow | Checkpoint validation, restart and feedback budgets | Single writer; no distributed lease. |
| Roles | Five independent role invocations with structured decisions | Offline responses are fixtures, not live model evaluations. |
| Retrieval | Module filtering, keyword scoring, evidence references | No external vector store or reranker. |
| Tools | Subprocess calls, spill files and long-job events | In-process job state does not survive a restart. |
| Review and recovery | Explicit decisions, blocked states and write protection | No external identity verification or automatic rollback. |
| Local workload | Two strategies, parity checks and measured fetch counts | No production QPS or GPU latency measurements. |

## Reading the acceptance evidence

Begin with `state.json`: verify the final status and the set of committed steps. Then compare `plan.json` and `implement.json` against `bench.json`. Finally read `verdict.json` and `review.json`. A low operation count without positive correctness checks is not a successful experiment.

The detailed [design and acceptance plan](plan.md), [architecture](architecture.md), [integration contract](plugin-contract.md), [recovery guide](retry.md) and [adoption checklist](harness-adoption.md) describe different aspects of the same implementation.

## Recheck locally

From the repository root, after installing [dependencies](../requirements.txt):

```shell
python -m unittest discover -s tests -v
python -m framework --module modules/demo-service --run-dir runs/demo-service/status --dry-run
```

The phase-one baseline is 58 passing tests, including 16 decision-loop cases, 7 cases for the [quant backtest module](../modules/quant-backtest/README.md) and 4 cases for the [quant real snapshot module](../modules/quant-real/README.md). A successful [demo run](../modules/demo-service/README.md) commits twelve steps. The demo measures a local Python workload. Deployment, production traffic replay, external rollback and automatic repository merges are not exercised.

## Historical snapshots

[dry-run-demo](../runs/snapshots/dry-run-demo/) and [dry-run-mock](../runs/snapshots/dry-run-mock/) predate verified checkpoints. They illustrate the older ten-step format. Their P99 and QPS values are fixtures, not measurements. Do not resume from those directories; use a fresh path.
