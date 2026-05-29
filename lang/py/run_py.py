import os
import json
import signal
import subprocess
import threading
import sys
from pathlib import Path
from typing import List, Optional

import concurrent.futures

from init import problem_path_py

PYTHON_BIN = sys.executable
lock = threading.Lock()
EXECUTION_TIMEOUT_SECONDS = 20


def _instrument_test_code(test_code: str, exec_dir: Path,
                          result_prefix: Path) -> str:
    exec_dir_literal = repr(str(exec_dir))
    result_literal = repr(str(result_prefix))

    injection = (
        f"import sys\nsys.path.insert(0, {exec_dir_literal})\nfrom execute import get_usage"
    )
    if "from execute import get_usage" in test_code:
        test_code = test_code.replace(
            "from execute import get_usage",
            f"from execute import get_usage\nsys.path.insert(0, {exec_dir_literal})",
            1,
        )
    elif "import sys" in test_code:
        test_code = test_code.replace(
            "import sys",
            f"import sys\nsys.path.insert(0, {exec_dir_literal})\nfrom execute import get_usage",
            1,
        )
    else:
        test_code = injection + "\n" + test_code

    pattern = r"^(?P<indent>[ \t]*)solution = Solution\(\)\s*$"

    def replace_solution_line(match):
        indent = match.group("indent")
        return f"{indent}get_usage({result_literal})\n{indent}solution = Solution()"

    import re

    new_test_code, replaced_cnt = re.subn(pattern,
                                          replace_solution_line,
                                          test_code,
                                          count=1,
                                          flags=re.MULTILINE)
    if replaced_cnt == 0:
        new_test_code = f"get_usage({result_literal})\n{test_code}"
    test_code = new_test_code

    lines = test_code.splitlines(keepends=True)
    inserted_after_call = False
    for idx, line in enumerate(lines):
        if "solution.solve" in line:
            indent_match = re.match(r"^([ \t]*)", line)
            indent = indent_match.group(1) if indent_match else ""
            lines.insert(idx + 1, f"{indent}get_usage({result_literal})\n")
            inserted_after_call = True
            break
    if not inserted_after_call:
        lines.append(f"\nget_usage({result_literal})\n")
    test_code = "".join(lines)
    return test_code


def _auto_inject_imports(solution_code: str) -> str:
    import re

    def has_module_import(code: str, module: str) -> bool:
        pattern_import = rf"^\s*import\s+{re.escape(module)}(\s|$|,|#|as)"
        pattern_from = rf"^\s*from\s+{re.escape(module)}\s+import\s+"
        return re.search(
            pattern_import, code, flags=re.MULTILINE) is not None or re.search(
                pattern_from, code, flags=re.MULTILINE) is not None

    def has_name_import(code: str, module: str, name: str) -> bool:
        for m in re.finditer(
                rf"^\s*from\s+{re.escape(module)}\s+import\s+([^\n#]+)",
                code,
                flags=re.MULTILINE,
        ):
            imported = m.group(1)
            parts = [p.strip() for p in imported.split(",")]
            for p in parts:
                if p.split()[0] == name:
                    return True
        return False

    injections: List[str] = []
    code = solution_code

    uses_heapq_attr = re.search(r"\bheapq\.", code) is not None
    uses_heap_funcs = (re.search(
        r"(?<!\.)\bheap(?:push|pop|ify|replace|pushpop)\b", code) is not None)
    if uses_heapq_attr and not has_module_import(code, "heapq"):
        injections.append("import heapq")
    if uses_heap_funcs:
        need_funcs = []
        for fname in [
                "heappush", "heappop", "heapify", "heapreplace", "heappushpop"
        ]:
            if re.search(rf"(?<!\.)\b{fname}\b",
                         code) and not has_name_import(code, "heapq", fname):
                need_funcs.append(fname)
        if need_funcs and not any(
                line.startswith("from heapq import")
                for line in code.splitlines()):
            injections.append(
                f"from heapq import {', '.join(sorted(set(need_funcs)))}")

    for sym in ["defaultdict", "Counter", "deque", "OrderedDict"]:
        if re.search(rf"\b{sym}\b",
                     code) and not has_name_import(code, "collections", sym):
            injections.append(f"from collections import {sym}")

    if re.search(r"\blru_cache\b",
                 code) and not has_name_import(code, "functools", "lru_cache"):
        injections.append("from functools import lru_cache")
    if re.search(r"\bcmp_to_key\b", code) and not has_name_import(
            code, "functools", "cmp_to_key"):
        injections.append("from functools import cmp_to_key")

    uses_bisect_attr = re.search(r"\bbisect\.", code) is not None
    if uses_bisect_attr and not has_module_import(code, "bisect"):
        injections.append("import bisect")
    for sym in [
            "bisect",
            "bisect_left",
            "bisect_right",
            "insort",
            "insort_left",
            "insort_right",
    ]:
        if re.search(rf"\b{sym}\s*\(",
                     code) and not has_name_import(code, "bisect", sym):
            injections.append(f"from bisect import {sym}")

    itertools_syms = [
        "permutations",
        "combinations",
        "accumulate",
        "product",
        "groupby",
        "pairwise",
        "combinations_with_replacement",
    ]
    for sym in itertools_syms:
        if re.search(rf"\b{sym}\s*\(",
                     code) and not has_name_import(code, "itertools", sym):
            injections.append(f"from itertools import {sym}")
    if re.search(r"\bitertools\.",
                 code) and not has_module_import(code, "itertools"):
        injections.append("import itertools")

    for module in ["sys", "math", "re", "os", "string", "random"]:
        if re.search(rf"\b{module}\.",
                     code) and not has_module_import(code, module):
            injections.append(f"import {module}")

    deduped: List[str] = []
    seen = set()
    for line in injections:
        if line not in seen:
            deduped.append(line)
            seen.add(line)
    if not deduped:
        return solution_code

    header = "\n".join(deduped) + "\n"

    lines = solution_code.splitlines(keepends=True)
    insert_at = 0
    if lines and lines[0].startswith("#!"):
        insert_at = 1
    for idx in range(insert_at, min(len(lines), insert_at + 2)):
        if re.search(r"coding[:=]\s*[-\w.]+", lines[idx], flags=re.IGNORECASE):
            insert_at = idx + 1

    new_code = "".join(lines[:insert_at]) + header + "".join(lines[insert_at:])
    return new_code


def _build_python_runner(
    solution_path: Path,
    test_template: Path,
    exec_dir: Path,
    dest_path: Path,
    result_prefix: Path,
) -> None:
    solution_code = solution_path.read_text(encoding="utf-8")
    solution_code = _auto_inject_imports(solution_code)
    test_code = test_template.read_text(encoding="utf-8")
    test_code = _instrument_test_code(test_code, exec_dir, result_prefix)
    dest_path.write_text(f"{solution_code}\n\n{test_code}\n", encoding="utf-8")


def _run_py_single(id: str, model: str, space_level: int, time_level: int,
                   code_name: str) -> None:
    """
    Run a single Python solution for one space-level and time-level subtask.

    - space_level: index of the memory constraint level
    - time_level: index of the time subtask
    """
    problem_dir = Path(problem_path_py) / id
    problem_json = problem_dir / "problem.json"
    with problem_json.open("r", encoding="utf-8") as f:
        tem_problem_json = json.load(f)
    time_limit = int(tem_problem_json["time_limit"])
    memory_limit_raw = tem_problem_json["memory_limit"]
    data_list = tem_problem_json.get("data", [])

    time_levels = len(data_list) if data_list else 3
    if isinstance(memory_limit_raw, list) and memory_limit_raw:
        first_for_space = memory_limit_raw[0]
        if isinstance(first_for_space, list):
            space_levels = len(first_for_space)
        else:
            space_levels = len(memory_limit_raw)
    else:
        space_levels = 1

    total_cases = 180
    cases_per_space = total_cases // max(space_levels, 1)
    cases_per_time = cases_per_space // max(time_levels, 1)

    start_case = space_level * cases_per_space + time_level * cases_per_time + 1
    end_case = start_case + cases_per_time

    if isinstance(memory_limit_raw, list) and memory_limit_raw:
        first = memory_limit_raw[0]
        if isinstance(first, list):
            if len(memory_limit_raw) == 1:
                tem_limit = first[min(space_level, len(first) - 1)]
                base_list = [
                    max(64, tem_limit // 8**_) for _ in range(2, -1, -1)
                ]
                if time_levels <= len(base_list):
                    memory_per_time = base_list[-time_levels:]
                else:
                    memory_per_time = base_list + [base_list[-1]] * (
                        time_levels - len(base_list))
                memory_limit_cell = memory_per_time[time_level]
            else:
                row_idx = min(time_level, len(memory_limit_raw) - 1)
                row = memory_limit_raw[row_idx]
                col_idx = min(space_level, len(row) - 1)
                memory_limit_cell = row[col_idx]
        else:
            idx = min(space_level, len(memory_limit_raw) - 1)
            memory_limit_cell = memory_limit_raw[idx]
    else:
        memory_limit_cell = float("inf")

    path_code = problem_dir / "codes" / model / f"{space_level}-{time_level}"
    path_exec = problem_dir / "exec"
    solution_path = path_code / f"{code_name}.py"
    if not solution_path.exists():
        print(f"{solution_path} does not exist, skip.")
        return
    test_template = path_exec / "test.py"
    if not test_template.exists():
        print(f"{test_template} does not exist, skip.")
        return

    runner_path = path_code / f"test_{code_name}.py"
    result_prefix = path_code / f"test_{code_name}"
    _build_python_runner(solution_path, test_template, path_exec, runner_path,
                         result_prefix)

    res_data = []
    for i in range(start_case, end_case):
        input_file = problem_dir / "cases" / f"{i}.in"
        answer_file = problem_dir / "cases" / f"{i}.out"
        output_file = path_code / f"test_{code_name}{i}.out"

        cmd = [PYTHON_BIN, str(runner_path)]
        with input_file.open("rb") as fin, output_file.open("wb") as fout:
            try:
                proc = subprocess.run(cmd,
                                      stdin=fin,
                                      stdout=fout,
                                      stderr=subprocess.PIPE,
                                      timeout=EXECUTION_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                res_data.append({
                    "case": f"{i}",
                    "result": "Time Limit Exceeded",
                    "time_used": time_limit,
                    "memory_used": 0,
                })
                continue
        stderr_text = (proc.stderr.decode("utf-8", errors="ignore")
                       if proc.stderr else "")
        if "CPU time limit exceeded" in stderr_text:
            res_data.append({
                "case": f"{i}",
                "result": "Time Limit Exceeded",
                "time_used": 8000,
                "memory_used": 0,
            })
            continue
        if proc.returncode != 0:
            if proc.returncode < 0:
                sig = -proc.returncode
                if sig == signal.SIGXCPU or sig == signal.SIGKILL:
                    res_data.append({
                        "case": f"{i}",
                        "result": "Time Limit Exceeded",
                        "time_used": 8000,
                        "memory_used": 0,
                    })
                    continue
            err_preview = (stderr_text.strip().splitlines()[-1]
                           if stderr_text.strip() else "")
            if err_preview:
                print(
                    f"[Runtime Error] {id} {model} S{space_level} T{time_level} {code_name} "
                    f"case{i}: {err_preview}")
            res_data.append({
                "case": f"{i}",
                "result": "Runtime Error",
                "time_used": 0,
                "memory_used": 0,
                "stderr": err_preview,
            })
            continue

        with output_file.open("rb") as _fo, answer_file.open("rb") as _fa:
            _out_bytes = _fo.read()
            _ans_bytes = _fa.read()

        def _normalize_for_compare(b: bytes) -> bytes:
            b = b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            b = b.rstrip(b"\n")
            lines = b.split(b"\n")
            lines = [line.rstrip(b" ") for line in lines]
            return b"\n".join(lines)

        if _normalize_for_compare(_out_bytes) != _normalize_for_compare(
                _ans_bytes):
            res_data.append({
                "case": f"{i}",
                "result": "Wrong Answer",
                "time_used": 0,
                "memory_used": 0,
            })
            result_file = path_code / f"test_{code_name}_result.txt"
            if result_file.exists():
                result_file.unlink()
            continue

        result_file = path_code / f"test_{code_name}_result.txt"
        with lock:
            if not result_file.exists():
                time_before = time_after = 0
                memory_before = memory_after = 0
            else:
                with result_file.open("r+") as f:
                    time_before = f.readline()
                    memory_before = f.readline()
                    time_after = f.readline()
                    memory_after = f.readline()
                    f.seek(0)
                    f.truncate()
                if (not time_before or not time_after or not memory_before
                        or not memory_after):
                    time_before = time_after = 0

                    memory_before = memory_after = memory_limit_cell + 1
                else:
                    time_before = int(time_before)
                    time_after = int(time_after)
                    memory_before = float(memory_before)
                    memory_after = float(memory_after)
        time_used = time_after - time_before
        memory_used = memory_after - memory_before

        tem_result = "Accepted"
        if time_used > time_limit:
            tem_result = "Time Limit Exceeded"
        if memory_used > memory_limit_cell:
            if tem_result == "Accepted":
                tem_result = "Memory Limit Exceeded"
            else:
                tem_result = "Time Limit Exceeded / Memory Limit Exceeded"
        res_data.append({
            "case": f"{i}",
            "result": tem_result,
            "time_used": time_used,
            "memory_used": memory_used,
        })

    try:
        runner_path.unlink()
    except FileNotFoundError:
        pass
    result_file = path_code / f"test_{code_name}_result.txt"
    if result_file.exists():
        result_file.unlink()
    for extra in path_code.glob(f"test_{code_name}*.out"):
        try:
            extra.unlink()
        except FileNotFoundError:
            pass

    with lock:
        result_file = path_code / "result.json"
        try:
            with result_file.open("r", encoding="utf-8") as f:
                file_data = json.load(f)
        except Exception:
            file_data = {}

        file_data[code_name] = res_data

        with result_file.open("w", encoding="utf-8") as f:
            json.dump(file_data, f, indent=4)


def _run_py_model(
    id: str,
    model: str,
    op: bool = True,
    max_workers: int = 10,
) -> None:

    problem_dir = Path(problem_path_py) / id
    problem_json = problem_dir / "problem.json"
    with problem_json.open("r", encoding="utf-8") as f:
        tem_problem_json = json.load(f)
    data_list = tem_problem_json.get("data", [])
    time_levels = len(data_list) if data_list else 3
    memory_limit_raw = tem_problem_json.get("memory_limit", [])
    if isinstance(memory_limit_raw, list) and memory_limit_raw:
        first = memory_limit_raw[0]
        if isinstance(first, list):
            space_levels = len(first)
        else:
            space_levels = len(memory_limit_raw)
    else:
        space_levels = 1

    def iter_tasks() -> List[tuple]:
        tasks = []
        for space_level in range(space_levels):
            for time_level in range(time_levels):
                path = Path(
                    problem_path_py
                ) / id / "codes" / model / f"{space_level}-{time_level}"
                if not path.exists():
                    continue
                for file in os.listdir(path):
                    if not file.endswith(".py"):
                        continue
                    code_name, _ = os.path.splitext(file)
                    tasks.append((space_level, time_level, code_name))
        return tasks

    tasks = iter_tasks()
    if not tasks:
        print(f"{id} {model} no tasks to run")
        return

    if op:
        with concurrent.futures.ThreadPoolExecutor(
                max_workers=max_workers) as executor:
            futures = []
            for space_level, time_level, code_name in tasks:
                print(
                    f"Running {id} {model} S{space_level} T{time_level} {code_name}"
                )
                futures.append(
                    executor.submit(_run_py_single, id, model, space_level,
                                    time_level, code_name))
            for future in concurrent.futures.as_completed(futures):
                future.result()
    else:
        for space_level, time_level, code_name in tasks:
            print(
                f"Running {id} {model} S{space_level} T{time_level} {code_name}"
            )
            _run_py_single(id, model, space_level, time_level, code_name)


def run_py_all(
    id: str,
    models: Optional[List[str]] = None,
    is_run_std: bool = False,
    op: bool = False,
) -> None:
    """
    Run Python solutions for all given models.
    """
    if models is None:
        codes_root = Path(problem_path_py) / id / "codes"
        if not codes_root.exists():
            print(f"{codes_root} not found, no tasks to run")
            return
        models = sorted(
            name for name in os.listdir(codes_root) if (codes_root / name).is_dir())
    else:
        models = models.copy()

    if not is_run_std:
        models = [m for m in models if m != "std"]
    elif "std" not in models:
        models.insert(0, "std")
    if op:
        with concurrent.futures.ThreadPoolExecutor() as executor:
            futures = []
            for model in models:
                print(f"Running {id} {model}")
                futures.append(executor.submit(_run_py_model, id, model, op))
            concurrent.futures.wait(futures)
    else:
        for model in models:
            print(f"Running {id} {model}")
            _run_py_model(id, model, op)
