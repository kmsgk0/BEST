from typing import List, Optional, Literal
import os
import re
import json
import shutil
import subprocess
import threading
import concurrent.futures
from pathlib import Path

from init import problem_path_cpp

Lang = Literal["cpp", "py"]

lock = threading.Lock()
EXECUTION_TIMEOUT_SECONDS = 10


def _normalize_for_compare(b: bytes) -> bytes:
    b = b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    b = b.rstrip(b"\n")
    lines = b.split(b"\n")
    lines = [line.rstrip(b" ") for line in lines]
    return b"\n".join(lines)


def _run_cpp_single(id: str, model: str, space_level: int, time_level: int,
                    k: str) -> None:
    problem_dir = Path(problem_path_cpp) / id
    with (problem_dir / "problem.json").open("r", encoding="utf-8") as f:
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

    code = "std" if model == "std" and k == "0" else f"{model}_{k}"

    path_code = problem_dir / "codes" / model / f"{space_level}-{time_level}"
    path_exec = problem_dir / "exec"
    path_code.mkdir(parents=True, exist_ok=True)

    src_test_cpp = path_exec / "test.cpp"
    dst_test_cpp = path_code / f"test_{code}.cpp"
    if not src_test_cpp.exists():
        print(f"{src_test_cpp} not found, skip.")
        return
    shutil.copyfile(src_test_cpp, dst_test_cpp)
    with dst_test_cpp.open("r+", encoding="utf-8") as f:
        test_cpp = f.read()
        test_cpp = test_cpp.replace(
            '#include "std.h"',
            f'#include "{code}.h"\n#include "../../../exec/execute.h"',
        )
        index = test_cpp.find("Solution solution;")
        if index != -1:
            test_cpp = (test_cpp[:index] +
                        f'\nget_usage("{path_code / f"test_{code}"}");\n' +
                        test_cpp[index:])
        index = test_cpp.find("solution.solve")
        if index != -1:
            index = test_cpp[index:].find(");\n") + index + 3
            test_cpp = (test_cpp[:index] +
                        f'\nget_usage("{path_code / f"test_{code}"}");\n' +
                        test_cpp[index:])
        f.seek(0)
        f.truncate()
        f.write(test_cpp)

    binary_path = path_code / f"test_{code}"
    compile_cmd = ["g++", str(dst_test_cpp), "-o", str(binary_path)]
    sign = subprocess.run(compile_cmd, check=False).returncode
    res_data = []
    if sign != 0:
        sign = subprocess.run(compile_cmd, check=False).returncode
        if sign != 0:
            for i in range(start_case, end_case):
                res_data.append({
                    "case": f"{i}",
                    "result": "Compile Error",
                    "time_used": 0,
                    "memory_used": 0,
                })
    if sign == 0:
        for i in range(start_case, end_case):
            out_file = path_code / f"test_{code}{i}.out"
            with (problem_dir / "cases" / f"{i}.in").open("rb") as fin, out_file.open(
                    "wb") as fout:
                try:
                    shell_res = subprocess.run(
                        [str(binary_path), str(i)],
                        stdin=fin,
                        stdout=fout,
                        stderr=subprocess.PIPE,
                        text=True,
                        timeout=EXECUTION_TIMEOUT_SECONDS,
                    )
                except subprocess.TimeoutExpired:
                    res_data.append({
                        "case": f"{i}",
                        "result": "Time Limit Exceeded",
                        "time_used": time_limit,
                        "memory_used": 0,
                    })
                    continue
            stderr = shell_res.stderr
            if "CPU time limit exceeded" in stderr:
                res_data.append({
                    "case": f"{i}",
                    "result": "Time Limit Exceeded",
                    "time_used": 2000,
                    "memory_used": 0,
                })
                continue
            ans_file = problem_dir / "cases" / f"{i}.out"
            try:
                with out_file.open("rb") as _fo, ans_file.open("rb") as _fa:
                    _out_bytes = _fo.read()
                    _ans_bytes = _fa.read()
            except OSError:
                res_data.append({
                    "case": f"{i}",
                    "result": "Wrong Answer",
                    "time_used": 0,
                    "memory_used": 0,
                })
                (path_code / f"test_{code}_result.txt").unlink(missing_ok=True)
                continue

            if _normalize_for_compare(_out_bytes) != _normalize_for_compare(
                    _ans_bytes):
                res_data.append({
                    "case": f"{i}",
                    "result": "Wrong Answer",
                    "time_used": 0,
                    "memory_used": 0,
                })
                (path_code / f"test_{code}_result.txt").unlink(missing_ok=True)
            else:
                with lock:
                    with (path_code / f"test_{code}_result.txt").open(
                            "r+",
                            encoding="utf-8") as f:
                        time_before = f.readline()
                        memory_before = f.readline()
                        time_after = f.readline()
                        memory_after = f.readline()
                        if (time_before == "" or memory_before == ""
                                or time_after == "" or memory_after == ""):
                            time_before = 0
                            memory_before = 0
                            time_after = 0

                            memory_after = memory_limit_cell + 1
                        else:
                            time_before = int(time_before)
                            time_after = int(time_after)
                            memory_before = float(memory_before)
                            memory_after = float(memory_after)
                        time_used = time_after - time_before
                        memory_used = memory_after - memory_before
                        f.seek(0)
                        f.truncate()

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
    for temp_file in path_code.glob(f"test_{code}*"):
        if temp_file.is_file():
            temp_file.unlink(missing_ok=True)

    with lock:
        result_file = path_code / "result.json"
        try:
            with result_file.open("r", encoding="utf-8") as f:
                file_data = json.load(f)
        except Exception:
            file_data = {}

        file_data[code] = res_data

        with result_file.open("w", encoding="utf-8") as f:
            json.dump(file_data, f, indent=4)


def _run_cpp_model(
    id: str,
    model: str,
    op: bool = True,
    max_workers: int = 3,
) -> None:

    problem_dir = f"{problem_path_cpp}/{id}"
    with open(f"{problem_dir}/problem.json", "r", encoding="utf-8") as f:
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
                path = f"{problem_dir}/codes/{model}/{space_level}-{time_level}"
                if not os.path.exists(path):
                    continue
                for file in os.listdir(path):
                    if file == "std.h":
                        tasks.append((space_level, time_level, "0"))
                    else:
                        match = re.search(r".+_(\d+)\.h", file)
                        if match:
                            k = match.group(1)
                            tasks.append((space_level, time_level, k))
        return tasks

    tasks = iter_tasks()
    if not tasks:
        print(f"{id} {model} no tasks to run")
        return

    if op:
        with concurrent.futures.ThreadPoolExecutor(
                max_workers=max_workers) as executor:
            futures = []
            for space_level, time_level, k in tasks:
                if k == "0":
                    print(f"Running {id} std S{space_level} T{time_level}")
                else:
                    print(
                        f"Running {id} {model} S{space_level} T{time_level} {k}"
                    )
                futures.append(
                    executor.submit(_run_cpp_single, id, model, space_level,
                                    time_level, k))
            for future in concurrent.futures.as_completed(futures):
                future.result()
    else:
        for space_level, time_level, k in tasks:
            if k == "0":
                print(f"Running {id} std S{space_level} T{time_level}")
            else:
                print(f"Running {id} {model} S{space_level} T{time_level} {k}")
            _run_cpp_single(id, model, space_level, time_level, k)


def run_cpp_all(
    id: str,
    models: Optional[List[str]] = None,
    is_run_std: bool = True,
    op: bool = False,
) -> None:
    if models is None:
        codes_root = Path(problem_path_cpp) / id / "codes"
        if not codes_root.exists():
            print(f"{codes_root} not found, no tasks to run")
            return
        models = sorted(
            name for name in os.listdir(codes_root)
            if (codes_root / name).is_dir())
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
                futures.append(executor.submit(_run_cpp_model, id, model, op))
            concurrent.futures.wait(futures)
    else:
        for model in models:
            print(f"Running {id} {model}")
            _run_cpp_model(id, model, op)
