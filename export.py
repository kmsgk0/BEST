import os
import json
import csv
import argparse
import pandas as pd
from typing import Optional, List
from init import generate_n, get_model_slug

levels = 3
testcase = 20
model_results = {}
BASE_FIELDNAMES = ['id', 'label', 'difficulty', 'k']
BASE_STDNAMES = ['id', 'label', 'difficulty', 'k', 'solution_id']
fieldnames = BASE_FIELDNAMES.copy()
stdnames = BASE_STDNAMES.copy()


def create_zero_matrix(lim):
    return [[0.0 for _ in range(0, lim)] for _ in range(0, lim)]


def create_result_matrices(lim):
    return [[[0.0 for _ in range(lim)] for _ in range(lim)]
            for _ in range(generate_n + 1)]


def create_problem_dir(model, problem, cate, difficulty, std_sum=0):
    global model_results
    if model not in model_results:
        model_results[model] = {}
    if problem not in model_results[model]:
        model_results[model][problem] = {}
    else:
        return

    if model != "std":
        model_results[model][problem] = {
            "cate": cate,
            "difficulty": difficulty,
            "data": create_result_matrices(levels + 1),
            "ans": create_zero_matrix(levels)
        }
    else:
        if std_sum == 0:
            model_results[model][problem] = {
                "cate": cate,
                "difficulty": difficulty,
                "std": create_zero_matrix(levels)
            }
        else:
            model_results[model][problem] = {
                "cate": cate,
                "difficulty": difficulty,
            }
            for i in range(1, std_sum + 1):
                model_results[model][problem][f'std_{i}'] = create_zero_matrix(
                    levels)


def csv_init():
    global fieldnames, stdnames
    fieldnames = BASE_FIELDNAMES.copy()
    for i in range(1, levels + 1):
        for j in range(1, levels + 1):
            fieldnames.append(f"(time{i},space{j})")
    stdnames = BASE_STDNAMES.copy()
    for i in range(1, levels + 1):
        for j in range(1, levels + 1):
            stdnames.append(f"(time{i},space{j})")


def _normalize_selected_models(
    selected_models: Optional[List[str]],
) -> Optional[List[str]]:
    if selected_models is None:
        return None

    try:
        from ask import load_models_config

        models_config = load_models_config()
    except (FileNotFoundError, ValueError):
        return selected_models

    normalized = []
    for model in selected_models:
        if model == "std":
            normalized.append(model)
        elif model in models_config:
            normalized.append(get_model_slug(model, models_config))
        else:
            normalized.append(model)
    return normalized


def get_model_results(selected_models: Optional[List[str]] = None,
                      lang: str = "cpp"):

    global model_results
    selected_models = _normalize_selected_models(selected_models)

    data_dir = "data"
    root_dir = os.path.join(data_dir, f"problem_{lang}")
    result_dir = "export_result"

    if not os.path.exists(root_dir):
        print(f"Error: Directory {root_dir} does not exist.")
        return

    os.makedirs(result_dir, exist_ok=True)
    for problem_id in os.listdir(root_dir):
        problem_dir = os.path.join(root_dir, problem_id)

        if not os.path.isdir(problem_dir):
            continue

        code_dir = os.path.join(problem_dir, 'codes')
        problem_json = os.path.join(problem_dir, 'problem.json')

        if not os.path.exists(problem_json):
            continue

        with open(problem_json, 'r', encoding='utf-8') as p:
            problem_json_data = json.load(p)
        cate = problem_json_data.get('cate', 'Unknown')
        difficulty = problem_json_data.get('difficulty', 'Unknown')

        if not os.path.exists(code_dir):
            continue

        for model in os.listdir(code_dir):
            if selected_models and model not in selected_models:
                continue
            model_dir = os.path.join(code_dir, model)

            with open(problem_json, 'r', encoding='utf-8') as p:
                problem_json_data = json.load(p)
            data_list = problem_json_data.get('data', [])
            time_levels = len(data_list) if data_list else levels
            memory_limit = problem_json_data.get('memory_limit', [])
            if isinstance(memory_limit, list) and memory_limit:
                first = memory_limit[0]
                if isinstance(first, list):
                    space_levels = len(first)
                else:
                    space_levels = len(memory_limit)
            else:
                space_levels = levels

            time_levels = min(time_levels, levels)
            space_levels = min(space_levels, levels)

            if model == 'std':
                std_keys = None

                for space_id in range(space_levels):
                    for time_id in range(time_levels):
                        level_dir = os.path.join(model_dir,
                                                 f'{space_id}-{time_id}')
                        result_pat = os.path.join(level_dir, 'result.json')
                        try:
                            with open(result_pat, 'r', encoding='utf-8') as p:
                                result_json = json.load(p)
                        except FileNotFoundError:
                            continue

                        if std_keys is None:
                            std_keys = [
                                key for key in result_json.keys()
                                if key.startswith('std_')
                            ]
                            create_problem_dir(model, problem_id, cate,
                                               difficulty, len(std_keys))
                            for std_key in std_keys:
                                if std_key not in model_results[model][
                                        problem_id]:
                                    model_results[model][problem_id][
                                        std_key] = create_zero_matrix(levels)

                        for std_id in std_keys:
                            now_std = result_json.get(std_id, [])

                            cell_ok = 1
                            for case in now_std:
                                if case.get('result') != "Accepted":
                                    cell_ok = 0
                                    break
                            model_results[model][problem_id][std_id][time_id][
                                space_id] += cell_ok
                        if "std" in result_json:
                            if "std" not in model_results[model][problem_id]:
                                model_results[model][problem_id]["std"] = (
                                    create_zero_matrix(levels))
                            now_std = result_json.get("std", [])
                            cell_ok = 1
                            for case in now_std:
                                if case.get("result") != "Accepted":
                                    cell_ok = 0
                                    break
                            model_results[model][problem_id]["std"][time_id][
                                space_id] += cell_ok
                continue

            create_problem_dir(model, problem_id, cate, difficulty)
            for space_id in range(space_levels):
                for time_id in range(time_levels):
                    level_dir = os.path.join(model_dir,
                                             f'{space_id}-{time_id}')
                    result_pat = os.path.join(level_dir, 'result.json')
                    try:
                        with open(result_pat, 'r', encoding='utf-8') as p:
                            result_json = json.load(p)
                    except FileNotFoundError:
                        continue

                    for pass_id in range(1, generate_n + 1):
                        now_res = result_json.get(f'{model}_{pass_id}', [])
                        if not now_res:
                            continue
                        cell_ok = 1
                        for case in now_res:
                            if case.get('result') != "Accepted":
                                cell_ok = 0
                                break
                        i = time_id + 1
                        j = space_id + 1
                        model_results[model][problem_id]['data'][pass_id][i][
                            j] = cell_ok

    for model in model_results:
        if model == 'std':
            continue
        for problem in model_results[model]:
            for k in range(1, generate_n + 1):
                for i in range(1, levels + 1):
                    for j in range(1, levels + 1):
                        if i != 1:
                            model_results[model][problem]['data'][k][i][
                                j] = min(
                                    model_results[model][problem]['data'][k][i]
                                    [j], model_results[model][problem]['data']
                                    [k][i - 1][j])
                        if j != 1:
                            model_results[model][problem]['data'][k][i][
                                j] = min(
                                    model_results[model][problem]['data'][k][i]
                                    [j], model_results[model][problem]['data']
                                    [k][i][j - 1])
                        model_results[model][problem]['ans'][i - 1][j - 1] +=\
                            model_results[model][problem]['data'][k][i][j]


def insert_data(rows, problem, cate, difficulty, data):
    row = {}
    row['id'] = problem
    row['label'] = cate
    row['difficulty'] = difficulty
    row['k'] = generate_n
    for i in range(len(data)):
        row[fieldnames[i + 4]] = data[i]
    rows.append(row)


def insert_std_data(rows, problem, cate, difficulty, data, solution_id):
    row = {}
    row['id'] = problem
    row['label'] = cate
    row['difficulty'] = difficulty
    row['k'] = 1
    row['solution_id'] = solution_id
    for i in range(len(data)):
        row[stdnames[i + 5]] = data[i]
    rows.append(row)


def flatten(nested_list):
    flat_list = []
    for item in nested_list:
        if isinstance(item, list):
            flat_list.extend(flatten(item))
        else:
            flat_list.append(item)
    return flat_list


def csv_output(lang="cpp"):
    global model_results
    result_dir = "export_result"
    for model in model_results:
        rows = []
        for problem in model_results[model]:
            cate = model_results[model][problem]['cate']
            difficulty = model_results[model][problem]['difficulty']
            if model == 'std':
                data = model_results[model][problem]
                for sol_id in data:
                    if not sol_id.startswith("std"):
                        continue
                    mat = data[sol_id]
                    insert_std_data(rows, problem, cate, difficulty,
                                    flatten(mat), sol_id)
            else:
                data = model_results[model][problem]['ans']
                insert_data(rows, problem, cate, difficulty, flatten(data))

        csv_pat = os.path.join(result_dir, f'{model}_{lang}.csv')
        cloumn = fieldnames
        if model == 'std':
            cloumn = stdnames
        with open(csv_pat, 'w', newline='', encoding='utf-8-sig') as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=cloumn)
            writer.writeheader()
            writer.writerows(rows)


def evaluate_models(selected_models=None, lang="cpp"):
    global model_results
    model_results = {}
    csv_init()
    get_model_results(selected_models, lang=lang)
    csv_output(lang=lang)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate models")
    parser.add_argument("--lang",
                        type=str,
                        default="cpp",
                        choices=["cpp", "py"],
                        help="Language to evaluate")
    parser.add_argument("--models",
                        nargs="+",
                        default=None,
                        help="List of models to evaluate")

    args = parser.parse_args()

    evaluate_models(selected_models=args.models, lang=args.lang)
