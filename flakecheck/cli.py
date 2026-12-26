import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from flakecheck.analyzer import analyze_path
import tempfile

MAX_RECHECK = 5


def run_tests_once(test_file, run_number, shuffle, report_dir):
    report_file = os.path.join(report_dir, f"report_{run_number}.xml")
    if os.path.exists(report_file):
        os.remove(report_file)
    command = [sys.executable, "-m", "pytest", test_file, f"--junitxml={report_file}", "-o", "junit_family=xunit1", "-q"]
    if not shuffle:
        command += ["-p", "no:randomly"]
    subprocess.run(command, capture_output=True)
    if not os.path.exists(report_file):
        raise RuntimeError(f"pytest produced no report. Command: {' '.join(command)}")
    results = {}
    tree = ET.parse(report_file)
    for test in tree.getroot().iter("testcase"):
        test_name = f"{test.get('classname')}::{test.get('name')}"
        failed = test.find("failure") is not None or test.find("error") is not None
        results[test_name] = "FAIL" if failed else "PASS"
    return results


def collect_results(test_file, total_runs, shuffle, report_dir):
    history = {}
    for run_number in range(total_runs):
        results = run_tests_once(test_file, run_number, shuffle, report_dir)
        for test_name, outcome in results.items():
            if test_name not in history:
                history[test_name] = []
            history[test_name].append(outcome)
    return history


def get_status(normal, shuffled):
    total = len(normal) + len(shuffled)
    normal_fails = normal.count("FAIL")
    shuffled_fails = shuffled.count("FAIL")
    fails = normal_fails + shuffled_fails
    if fails == 0:
        return "STABLE"
    if fails / total >= 0.9:
        return "ALWAYS FAILS (broken, not flaky)"
    if normal_fails == 0:
        return f"SUSPECT: failed only when shuffled ({shuffled_fails}/{len(shuffled)}), maybe order, maybe a rare flake"
    return f"FLAKY (normal: {normal_fails}/{len(normal)}, shuffled: {shuffled_fails}/{len(shuffled)})"


def read_node_ids(report_file):
    node_ids = {}
    for test in ET.parse(report_file).getroot().iter("testcase"):
        file_path = test.get("file")
        if not file_path:
            continue
        classname = test.get("classname")
        name = test.get("name")
        file_path = file_path.replace("\\", "/")
        module = file_path[:-3].replace("/", ".")
        class_part = classname[len(module):] if classname.startswith(module) else ""
        class_names = [part for part in class_part.split(".") if part]
        node_ids[f"{classname}::{name}"] = "::".join([file_path] + class_names + [name])
    return node_ids


def run_alone(node_id):
    result = subprocess.run(
        [sys.executable, "-m", "pytest", node_id, "-q", "-p", "no:randomly"],
        capture_output=True,
    )
    if result.returncode == 0:
        return False
    if result.returncode == 1:
        return True
    raise RuntimeError(f"pytest could not run {node_id} (exit code {result.returncode})")


def count_alone_failures(node_id, alone_runs):
    return sum(1 for _ in range(alone_runs) if run_alone(node_id))


def describe_recheck(status, fails, total):
    line = f"alone: failed {fails}/{total}"
    if status.startswith("SUSPECT") and fails == total:
        line += " -> confirmed: depends on other tests running first"
    elif status.startswith("SUSPECT") and fails == 0:
        line += " -> passes alone: rare flake, or another test breaks it"
    elif status.startswith("SUSPECT"):
        line += " -> fails alone too: flaky, not caused by test order"
    return line


USAGE = "Usage: flakecheck <tests file or folder> [runs] [alone runs]"


def parse_args(argv):
    if len(argv) < 2 or len(argv) > 5:
        raise ValueError(USAGE)
    test_file = argv[1]
    try:
        total_runs = int(argv[2]) if len(argv) > 2 else 10
        alone_runs = int(argv[3]) if len(argv) > 3 else 100
    except ValueError:
        raise ValueError(f"runs and alone runs must be whole numbers.\n{USAGE}")
    if total_runs < 1:
        raise ValueError("runs must be at least 1")
    if alone_runs < 0:
        raise ValueError("alone runs cannot be negative")
    if not os.path.exists(test_file):
        raise ValueError(f"path not found: {test_file}")
    return test_file, total_runs, alone_runs

def main():
    try:
        test_file, total_runs, alone_runs = parse_args(sys.argv)
    except ValueError as error:
        print(error)
        sys.exit(2)
    with tempfile.TemporaryDirectory() as report_dir:
        normal = collect_results(test_file, total_runs, False, report_dir)
        shuffled = collect_results(test_file, total_runs, True, report_dir)
        node_ids = read_node_ids(os.path.join(report_dir, "report_0.xml"))
    analysis = analyze_path(test_file)
    if not node_ids and alone_runs > 0:
        print("warning: could not find test locations in the report, alone rechecks are skipped")
    unstable = 0
    rechecked = 0
    skipped = 0
    print(f"Results after {total_runs} normal runs and {total_runs} shuffled runs:")
    for test_name in normal:
        status = get_status(normal[test_name], shuffled.get(test_name, []))
        if status == "STABLE":
            continue
        unstable += 1
        print(f"{test_name}: {status}")
        causes = analysis.get(test_name.split("::")[-1], [])
        if causes:
            print(f"    likely cause: {', '.join(causes)}")
        if status.startswith("ALWAYS") or alone_runs == 0 or test_name not in node_ids:
            continue
        if rechecked >= MAX_RECHECK:
            skipped += 1
            continue
        rechecked += 1
        print(f"    rechecking alone {alone_runs} times...", flush=True)
        fails = count_alone_failures(node_ids[test_name], alone_runs)
        print(f"    {describe_recheck(status, fails, alone_runs)}")
    print(f"\n{len(normal)} tests checked, {unstable} unstable.")
    if skipped:
        print(f"{skipped} unstable tests were not rechecked (limit is {MAX_RECHECK}).")


if __name__ == "__main__":
    main()