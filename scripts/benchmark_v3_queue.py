"""Bounded, offline V3 model scaling benchmark.

Run python scripts/benchmark_v3_queue.py --repeats 5 --assumed-mutation-ms 25.
No broker, GitHub, filesystem state store, real leases, concurrency or network
requests. Each worker is an independent synthetic run ID, serialized exactly
as model transitions. Timings exclude fixture construction and verification.
The optional network estimate is arithmetic only, not observed latency.
"""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import platform
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from wii_ai_golf.orchestration import state as model, cutover

SIZES = (1, 6, 12, 24)
HOLD_COUNT = 22
STAGES = ("manager_acquire", "manager_pass", "dispatch", "acquire",
          "renew", "finish", "compact")
MUTATIONS = ("manager_acquire", "manager_pass", "acquire", "renew", "finish")
GOAL = "a" * 40


def progress(label="synthetic checkpoint"):
    return {"head": None, "summary": label, "next": "offline benchmark",
            "evidence": []}


def make_task(index, *, historical=False):
    prefix = "historical" if historical else "worker"
    return model.new_task("S001", index + 1,
                          [f"synthetic/{prefix}/{index}.py"],
                          [f"{prefix}-{index}"], [], 1,
                          "Synthetic queue benchmark", "Verify model invariants",
                          progress())


def fixture():
    """Construct a disposable managed hot snapshot using actual cutover policy."""
    tasks = {model.MANAGER: model.new_task(
        "S000", 0, [], [model.MANAGER_RESOURCE], [], 1,
        "Synthetic manager", "Review synthetic backlog", progress())}
    holds = {}
    for i in range(HOLD_COUNT):
        key = f"historical-{i}"
        row = make_task(i, historical=True)
        row["status"] = "BLOCKED"
        tasks[key] = row
        holds["V2-" + key] = {"paths": row["paths"], "resources": row["resources"]}
    state, archive = model.hot_projection(model.initial(tasks, holds, goal_sha=GOAL))
    if archive:
        raise RuntimeError("unexpected fixture archive")
    plan = {"evidence_sha256": "b" * 64, "holds": {k: "RETAIN" for k in holds},
            "open": {}}
    for target in (cutover.V2_DRAINING, cutover.BOTH_FROZEN, cutover.V3_ACTIVE):
        phase = model.dispatch_phase(state) or cutover.PhaseRecord()
        manifest = (model.activation_plan_digest(plan) if target == cutover.V3_ACTIVE
                    else "b" * 64)
        obs = cutover.Observation("c" * 40, GOAL, manifest, 0, 0, 0, 0,
                                  True, True, True, True)
        approval = cutover.Approval(phase.phase, target, phase.epoch,
                                    obs.head, obs.goal, obs.manifest)
        state = model.propose_cutover(state, target, approval, obs, 0,
                                      plan=plan if target == cutover.V3_ACTIVE else None)
    return state


def run_workload(workers):
    if type(workers) is not int or workers not in SIZES:
        raise ValueError("unsupported worker count")
    state = fixture()
    holds = state["holds"]
    archive = {}
    samples = {stage: [] for stage in STAGES}
    now = 1

    def timed(stage, fn, *args, **kwargs):
        wall = time.perf_counter_ns()
        cpu = time.process_time_ns()
        result = fn(*args, **kwargs)
        cpu_elapsed = time.process_time_ns() - cpu
        wall_elapsed = time.perf_counter_ns() - wall
        samples[stage].append((cpu_elapsed, wall_elapsed))
        return result

    def compact(state):
        hot, delta = timed("compact", model.compact_hot, state)
        if set(delta) & set(archive):
            raise RuntimeError("duplicate archival run")
        archive.update(delta)
        return hot

    def cold_exists(run_id):
        return run_id in archive

    state, manager_fence = timed("manager_acquire", model.acquire, state,
        model.MANAGER, "manager-0", "S000", now, cold_run_exists=cold_exists)
    now += 1
    additions = {f"worker-{i}": make_task(i) for i in range(workers)}
    state = timed("manager_pass", model.manager_pass, state, "manager-0",
                  manager_fence, now, state["revision"], progress(),
                  additions=additions)
    state = compact(state)
    leases = []
    for i in range(workers):
        now += 1
        choices = timed("dispatch", model.dispatch_candidates, state, ["S001"], now)
        key = f"worker-{i}"
        if not choices or choices[0] != key:
            raise RuntimeError("unexpected dispatch order")
        run_id = f"run-{i}"
        state, fence = timed("acquire", model.acquire, state, key, run_id,
                              "S001", now, cold_run_exists=cold_exists)
        leases.append((key, run_id, fence))
    peak = len(state["runs"])
    if peak != workers:
        raise RuntimeError("unexpected active count")
    for key, run_id, fence in leases:
        now += 1
        state = timed("renew", model.renew, state, key, run_id, fence, now,
                      progress("renewed synthetic checkpoint"))
    for key, run_id, fence in leases:
        now += 1
        state = timed("finish", model.finish, state, key, run_id, fence, now,
                      "CLOSED", progress("finished synthetic checkpoint"))
        state = compact(state)
    model.validate(state)
    if (state["holds"] != holds or state["runs"] or len(archive) != workers + 1
            or any(state["tasks"][k]["status"] != "CLOSED" for k in additions)):
        raise RuntimeError("workload violated queue invariants")
    return {"workers": workers, "peak_active": peak, "holds": len(holds),
            "archived_runs": len(archive), "final_revision": state["revision"],
            "counts": {stage: len(samples[stage]) for stage in STAGES},
            "cpu_ms": {stage: sum(x[0] for x in samples[stage]) / 1e6 for stage in STAGES},
            "wall_ms": {stage: sum(x[1] for x in samples[stage]) / 1e6 for stage in STAGES}}


def summarize(samples, assumed_mutation_ms):
    if not samples:
        raise ValueError("no samples")
    first = samples[0]
    identity = ("workers", "peak_active", "holds", "archived_runs", "final_revision", "counts")
    if any(any(row[k] != first[k] for k in identity) for row in samples):
        raise ValueError("nondeterministic workload")
    result = {k: first[k] for k in identity}
    result["repetitions"] = len(samples)
    for metric in ("cpu_ms", "wall_ms"):
        result[metric] = {}
        for stage in (*STAGES, "total"):
            values = [sum(row[metric].values()) if stage == "total"
                      else row[metric][stage] for row in samples]
            result[metric][stage] = {"median": statistics.median(values),
                                     "min": min(values), "max": max(values)}
    mutation_count = sum(first["counts"][stage] for stage in MUTATIONS)
    result["hypothetical_serial_network_ms"] = {
        "assumed_ms_per_mutation": assumed_mutation_ms,
        "mutations": mutation_count,
        "additional_ms": mutation_count * assumed_mutation_ms}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, choices=range(3, 11), default=5)
    parser.add_argument("--assumed-mutation-ms", type=int, choices=range(0, 1001),
                        default=0, metavar="0..1000")
    args = parser.parse_args(argv)
    report = {"schema": "v3-model-scaling-v1", "scope": "synthetic offline model only",
              "environment": {"python": platform.python_version(),
                              "system": platform.system(), "machine": platform.machine()},
              "timing": "process CPU and wall duration; fixture setup excluded",
              "network": "hypothetical additive delay only; no network observed",
              "results": []}
    for n in SIZES:
        run_workload(n)  # unreported warmup
        report["results"].append(summarize(
            [run_workload(n) for _ in range(args.repeats)], args.assumed_mutation_ms))
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
