import os
import json
import shutil
import ast
from typing import Optional

import chardet
import pandas as pd

from init import problem_path_cpp, template_path, data_path


def _detect_encoding(csv_path: str) -> str:
    with open(csv_path, "rb") as f:
        return chardet.detect(f.read())["encoding"] or "utf-8"


def _process_row_cpp(row: dict) -> None:
    os.makedirs(problem_path_cpp, exist_ok=True)

    pid = row["id"]
    desc = row["desc"]
    data = ast.literal_eval(row["data"])
    time_limit = int(row["time_limit"])
    memory_limit = ast.literal_eval(row["memory_limit"])
    std = row["std"]
    test_cpp = row["test"]
    cate = row["cate"]
    difficulty = row["difficulty"]
    if not all([
            desc, data, time_limit, memory_limit, std, test_cpp, cate,
            difficulty
    ]):
        raise Exception(f"Problem {pid} not complete")

    if "#ifndef STD_H" not in std and "#define STD_H" not in std:
        std = (
            "#ifndef STD_H\n#define STD_H\n#include <bits/stdc++.h>\nusing namespace std;\n\n"
            + std + "\n\n#endif")

    flag = False
    flag1 = False

    path = f"{problem_path_cpp}/{pid}"
    if not os.path.exists(path):
        flag = True
        os.makedirs(f"{path}/exec", exist_ok=True)
        os.makedirs(f"{path}/desc", exist_ok=True)
        os.makedirs(f"{path}/codes", exist_ok=True)
        os.makedirs(f"{path}/cases", exist_ok=True)
        shutil.copyfile(f"{template_path}/execute.h", f"{path}/exec/execute.h")

    def operate_file(file_path: str, cur_content: str) -> None:
        full_path = f"{path}/{file_path}"
        nonlocal flag, flag1
        try:
            with open(full_path, "r+", encoding="utf-8") as f:
                pre_content = f.read()
                if pre_content != cur_content:
                    f.seek(0)
                    f.write(cur_content)
                    f.truncate()
                    if file_path != "desc/desc.txt":
                        flag1 = True
                    else:
                        flag = True
        except FileNotFoundError:
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(cur_content)
            flag = True

    os.makedirs(f"{path}/codes/std", exist_ok=True)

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
            base_dir = f"codes/std/{space_level}-{time_level}"
            os.makedirs(f"{path}/{base_dir}", exist_ok=True)
            if "solve1" in std:
                std1 = std.replace("solve1", "solve")
                std2 = std.replace("solve2", "solve")
                operate_file(f"{base_dir}/std_1.h", std1)
                operate_file(f"{base_dir}/std_2.h", std2)
                if "solve3" in std:
                    std3 = std.replace("solve3", "solve")
                    operate_file(f"{base_dir}/std_3.h", std3)
            else:
                operate_file(f"{base_dir}/std.h", std)

    operate_file("exec/test.cpp", test_cpp)
    operate_file("desc/desc.md", desc)

    def operate_json(file_path: str, new_content: dict) -> None:
        full_path = f"{path}/{file_path}"
        nonlocal flag
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                pre_content = json.load(f)
            if pre_content != new_content:
                flag = True
                with open(full_path, "w", encoding="utf-8") as f:
                    json.dump(new_content, f, ensure_ascii=False, indent=4)
        except Exception:
            with open(full_path, "w", encoding="utf-8") as f:
                json.dump(new_content, f, ensure_ascii=False, indent=4)
            flag = True

    problem_json_file = {
        "time_limit": time_limit,
        "memory_limit": memory_limit,
        "data": data,
        "cate": cate,
        "difficulty": difficulty,
    }
    operate_json("problem.json", problem_json_file)

    test_case_path = os.path.join(data_path, "test_cases", str(pid))
    if not os.path.exists(test_case_path):
        raise Exception(f"Test cases for problem {pid} not found")

    def compare_dir(dir1: str, dir2: str) -> None:
        nonlocal flag1
        if len(os.listdir(dir1)) != len(os.listdir(dir2)):
            flag1 = True
            return
        for file in os.listdir(dir1):
            file1 = f"{dir1}/{file}"
            file2 = f"{dir2}/{file}"
            try:
                with open(file1, "rb") as f1, open(file2, "rb") as f2:
                    if f1.read() != f2.read():
                        flag1 = True
                        return
            except FileNotFoundError:
                flag1 = True
                return

    compare_dir(test_case_path, f"{path}/cases")
    if flag:
        print(f"{pid} changed")
        shutil.rmtree(f"{path}/cases")
        shutil.copytree(test_case_path, f"{path}/cases")
    elif flag1:
        print(f"{pid} test changed")
        shutil.rmtree(f"{path}/cases")
        shutil.copytree(test_case_path, f"{path}/cases")


def create_problem_cpp(name: Optional[str] = None) -> None:
    csv_path = os.path.join(data_path, "data.csv")
    encoding = _detect_encoding(csv_path)
    df = pd.read_csv(csv_path, encoding=encoding)
    df["id"] = df["id"].astype(str)

    if name:
        df = df[df["id"] == name]
        if df.empty:
            raise Exception(f"Problem {name} not found")
        _process_row_cpp(df.to_dict(orient="records")[0])
        return

    for _, row in df.iterrows():
        _process_row_cpp(row)
