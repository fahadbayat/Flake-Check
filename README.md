# FlakeCheck

Finds flaky pytest tests. It runs your test suite many times, once in the normal order and once shuffled, then rechecks suspicious tests alone to see why they fail.

## Install

Get the code, then install it into the environment of the project you want to test:

```
pip install path/to/flakecheck
```

## Usage

Run it from the root of the project you want to test:

```
flakecheck <tests file or folder> [runs] [alone runs]
```

Example:

```
flakecheck tests 50 200
```
- `runs`: how many normal runs and how many shuffled runs (default 10).
- `alone runs`: how many times each suspicious test is rerun by itself (default 100, use 0 to skip).
- At most 5 unstable tests are rechecked alone per run.

## What it reports

- `FLAKY`: fails in some runs and passes in others, including runs without shuffling.
- `SUSPECT`: failed only when shuffled. Might be an order dependency or a rare flake.
- `ALWAYS FAILS`: broken, not flaky.
- `alone: failed X/N`: the failure rate when the test runs by itself.
  - 100% alone, but passes in the normal order: confirmed dependency on other tests running first.
  - Fails alone sometimes: the flakiness does not depend on test order.
- `likely cause`: a guess from reading the test code (random, time, network, shared module-level state). It is not proof.

## Validation

- Demo file (`test_demo.py`): detects a random test, a timing test and an order-dependent test. The order-dependent one is confirmed by failing 100/100 alone.
- itsdangerous: 297 tests, 0 unstable. With one planted random test added, it was detected among 298.
- tenacity: 185 tests. `test_sleeps` in `tests/test_asyncio.py` was flagged as flaky. It also fails without shuffling, and failed 2/200 when run alone (roughly 1 to 2% across all our checks, a rough estimate from a small sample). The test measures elapsed time in milliseconds and requires the difference to be under 1.1, so it passes only if the retry loop finishes within a couple of milliseconds. That margin is thin, so timing noise on the machine is the likely cause. We did not investigate further.
- cachetools: 500 tests, 0 unstable after 50 normal and 50 shuffled runs. No flaky tests found.
- python-diskcache: ran `tests/test_core.py` only (87 tests), on Windows, with the project's pytest options disabled (its `addopts` need extra plugins). One test, `test_incr_update_keyerror`, was flagged. It failed 3 times in 370 runs on this machine (about 0.8%, rough estimate). In the one failure we captured, `cache.get` returned `None` right after `cache.set(..., expire=0.100)`. A separate measurement on the same machine found `set` plus `get` taking longer than 100 ms in 4 of 1000 tries (worst case 934 ms). So the test needs two disk operations to finish within 100 ms, and timing noise is the likely cause. Not confirmed on other machines.

## Limitations

- A flaky test is not the same as a bug in the project. The test itself may be fragile.
- Rare flakes can be missed. A test failing 1% of the time needs hundreds of runs to be seen reliably.
- The cause guess only reads the test function itself. It does not follow helper functions, fixtures or imports, so it can miss causes.
- It cannot tell which test sets up the state another test depends on.
- It reruns the whole suite many times, so it is slow on big projects.
- pytest only, Python only.