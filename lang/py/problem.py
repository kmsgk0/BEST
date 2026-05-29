import ast
import json
import os
import shutil
from typing import Optional

import chardet
import pandas as pd

from init import data_path, problem_path_py, template_path


def _detect_encoding(csv_path: str) -> str:
    with open(csv_path, "rb") as f:
        return chardet.detect(f.read())["encoding"] or "utf-8"


def _process_row_py(row: dict) -> None:
    os.makedirs(problem_path_py, exist_ok=True)

    pid = row["id"]
    desc = row["desc"]
    std = row["std"]
    data = ast.literal_eval(row["data"])
    time_limit = int(row["time_limit"])
    memory_limit = ast.literal_eval(row["memory_limit"])
    cate = row["cate"]
    difficulty = row["difficulty"]
    test_py = row["test"]

    if not all(
        [desc, std, data, time_limit, memory_limit, test_py, cate, difficulty]
    ):
        raise Exception(f"Python problem {pid} not complete")

    path = f"{problem_path_py}/{pid}"
    os.makedirs(f"{path}/exec", exist_ok=True)
    os.makedirs(f"{path}/desc", exist_ok=True)
    os.makedirs(f"{path}/codes", exist_ok=True)
    os.makedirs(f"{path}/cases", exist_ok=True)

    for desc_name in ("desc_py.md", "desc.md"):
        with open(f"{path}/desc/{desc_name}", "w", encoding="utf-8") as f:
            f.write(desc)

    with open(f"{path}/exec/test.py", "w", encoding="utf-8") as f:
        f.write(test_py)

    execute_py_path = f"{path}/exec/execute.py"
    if not os.path.exists(execute_py_path):
        shutil.copyfile(f"{template_path}/execute.py", execute_py_path)

    std_root = f"{path}/codes/std"
    os.makedirs(std_root, exist_ok=True)

    time_levels = len(data)
    if isinstance(memory_limit, list) and memory_limit:
        first = memory_limit[0]
        if isinstance(first, list):
            space_levels = len(first)
        else:
            space_levels = len(memory_limit)
    else:
        space_levels = 1

    for space_level in range(space_levels):
        for time_level in range(time_levels):
            level_dir = f"{std_root}/{space_level}-{time_level}"
            os.makedirs(level_dir, exist_ok=True)
            if "solve1" in std:
                std1 = std.replace("solve1", "solve")
                with open(f"{level_dir}/std_1.py", "w", encoding="utf-8") as f:
                    f.write(std1)
                std2 = std.replace("solve2", "solve")
                with open(f"{level_dir}/std_2.py", "w", encoding="utf-8") as f:
                    f.write(std2)
                if "solve3" in std:
                    std3 = std.replace("solve3", "solve")
                    with open(f"{level_dir}/std_3.py", "w", encoding="utf-8") as f:
                        f.write(std3)
            else:
                with open(f"{level_dir}/std.py", "w", encoding="utf-8") as f:
                    f.write(std)

    problem_json_file = {
        "time_limit": time_limit,
        "memory_limit": memory_limit,
        "data": data,
        "cate": cate,
        "difficulty": difficulty,
    }
    with open(f"{path}/problem.json", "w", encoding="utf-8") as f:
        json.dump(problem_json_file, f, ensure_ascii=False, indent=4)

    test_case_path = os.path.join(data_path, "test_cases", str(pid))
    if not os.path.exists(test_case_path):
        raise Exception(f"Test cases for python problem {pid} not found")

    shutil.rmtree(f"{path}/cases", ignore_errors=True)
    shutil.copytree(test_case_path, f"{path}/cases")


def create_problem_py(name: Optional[str] = None) -> None:
    csv_path = os.path.join(data_path, "data_py.csv")
    if not os.path.exists(csv_path):
        print("[INFO] data_py.csv not found, skip creating Python problems.")
        return
    encoding = _detect_encoding(csv_path)
    df = pd.read_csv(csv_path, encoding=encoding)
    df["id"] = df["id"].astype(str)

    if name:
        df = df[df["id"] == name]
        if df.empty:
            raise Exception(f"Python problem {name} not found")
        _process_row_py(df.to_dict(orient="records")[0])
        return

    for _, row in df.iterrows():
        _process_row_py(row)
