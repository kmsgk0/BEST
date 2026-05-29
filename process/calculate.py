import os
import argparse

import numpy as np
import pandas as pd
import chardet


def calc_pass_at_k(n, c, k):
    if n < k:
        raise ValueError(f"n ({n}) must be >= k ({k})")
    if n - c < k and c > 0:
        return 1.0
    if c == 0:
        return 0.0
    return 1.0 - np.prod(1.0 - k / np.arange(n - c + 1, n + 1))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DUAL_AT_K_DIR = os.path.join(BASE_DIR, "dual_at_k")
DATA_DIR = os.path.join(BASE_DIR, "..", "data")

os.makedirs(DUAL_AT_K_DIR, exist_ok=True)
coef_time = []
for i in range(3):
    row_list = []
    for j in range(3):
        if j == 0:
            row_list.append(1.2**i)
        else:
            row_list.append(0)
    coef_time.append(row_list)

coef_space = []
for i in range(3):
    row_list = []
    for j in range(3):
        if i == 0:
            row_list.append(1.2**j)
        else:
            row_list.append(0)
    coef_space.append(row_list)

coef_comb = []
for i in range(3):
    row_list = []
    for j in range(3):
        row_list.append((1.2**i) * (1.2**j))
    coef_comb.append(row_list)

std_pass = {}
problem_difficulty = {}


def _load_std_and_difficulty(lang: str = "cpp") -> None:
    global std_pass, problem_difficulty

    std_pass = {}
    problem_difficulty = {}

    std_candidates = []
    std_candidates.append(os.path.join(DUAL_AT_K_DIR, f"std_{lang}.csv"))
    std_candidates.append(os.path.join(DUAL_AT_K_DIR, "std.csv"))

    std_path = None
    for cand in std_candidates:
        if os.path.exists(cand):
            std_path = cand
            break

    if std_path is None:
        raise FileNotFoundError(f"std csv not found, please place one of: " +
                                ", ".join(std_candidates))

    std_csv = pd.read_csv(std_path)
    std_csv = std_csv.fillna('')
    std_csv = std_csv.to_dict(orient='records')

    data_filename = "data.csv" if lang == "cpp" else "data_py.csv"
    data_path = os.path.join(DATA_DIR, data_filename)
    if not os.path.exists(data_path):
        raise FileNotFoundError(f'{data_path} not exists')

    data_csv = pd.read_csv(data_path)
    data_csv = data_csv.fillna('')
    data_csv = data_csv.to_dict(orient='records')

    for row in data_csv:
        problem_id = str(row['id'])
        problem_difficulty[problem_id] = row['difficulty']

    for row in std_csv:
        problem_id = str(row['id'])
        if std_pass.get(problem_id) is None:
            std_pass[problem_id] = 0
        for i in range(1, 4):
            for j in range(1, 4):
                key = f'(time{i},space{j})'
                if row[key] == 1:
                    std_pass[problem_id] |= 1 << ((i - 1) * 3 + j - 1)


def process_row(row: dict):
    problem_id = str(row['id'])
    n = int(row['k'])  
    
    c_11 = int(row['(time1,space1)'])  
    problem_pass1 = calc_pass_at_k(n, c_11, 1)
    problem_pass10 = calc_pass_at_k(n, c_11, 10)

    pass1 = []
    for i in range(1, 4):
        row_list = []
        for j in range(1, 4):
            key = f'(time{i},space{j})'
            c = int(row[key])  
            row_list.append(calc_pass_at_k(n, c, 1))
        pass1.append(row_list)

    pass10 = []
    for i in range(1, 4):
        row_list = []
        for j in range(1, 4):
            key = f'(time{i},space{j})'
            c = int(row[key])  
            row_list.append(calc_pass_at_k(n, c, 10))
        pass10.append(row_list)

    dual1_time, dual10_time = 0, 0
    dual1_space, dual10_space = 0, 0
    dual1_comb, dual10_comb = 0, 0
    std_pass_count_time, std_pass_count_space, std_pass_count_comb = 0, 0, 0

    for i in range(3):
        for j in range(3):
            dual1_time += pass1[i][j] * coef_time[i][j]
            dual10_time += pass10[i][j] * coef_time[i][j]
            dual1_space += pass1[i][j] * coef_space[i][j]
            dual10_space += pass10[i][j] * coef_space[i][j]
            dual1_comb += pass1[i][j] * coef_comb[i][j]
            dual10_comb += pass10[i][j] * coef_comb[i][j]
            if std_pass[problem_id] & (1 << (i * 3 + j)):
                std_pass_count_time += coef_time[i][j]
                std_pass_count_space += coef_space[i][j]
                std_pass_count_comb += coef_comb[i][j]

    dual1_time = dual1_time / std_pass_count_time
    dual10_time = dual10_time / std_pass_count_time
    dual1_space = dual1_space / std_pass_count_space
    dual10_space = dual10_space / std_pass_count_space
    dual1_comb = dual1_comb / std_pass_count_comb
    dual10_comb = dual10_comb / std_pass_count_comb

    row['problem_pass10'] = problem_pass10
    row['dual1_time'] = dual1_time
    row['dual10_time'] = dual10_time
    row['dual1_space'] = dual1_space
    row['dual10_space'] = dual10_space
    row['dual1_comb'] = dual1_comb
    row['dual10_comb'] = dual10_comb

    return row


def process_csv(model: str):

    path = os.path.join(DUAL_AT_K_DIR, f'{model}.csv')
    if not os.path.exists(path):
        raise FileNotFoundError(f'{path} not exists')
    data = pd.read_csv(path)
    data = data.fillna('')
    data = data.to_dict(orient='records')

    processed_data = []
    for row in data:
        res = process_row(row)
        processed_data.append(res)

    processed_df = pd.DataFrame(processed_data)

    output_path = path.replace('.csv', '_processed.csv')
    processed_df.to_csv(output_path, index=False)


def result_csv(model: str, target: str = 'dual_at_k_result.csv'):

    target_path = target
    if not os.path.isabs(target_path):
        target_path = os.path.join(BASE_DIR, target_path)

    processed_path = os.path.join(DUAL_AT_K_DIR, f'{model}_processed.csv')
    if not os.path.exists(processed_path):
        raise FileNotFoundError('The processed file does not exist.')

    data = pd.read_csv(processed_path)
    data = data.fillna('')
    data = data.to_dict(orient='records')

    dual1_time, dual10_time = 0, 0
    dual1_space, dual10_space = 0, 0
    dual1_comb, dual10_comb = 0, 0
    dual1_comb_easy, dual10_comb_easy = 0, 0
    dual1_comb_medium, dual10_comb_medium = 0, 0
    dual1_comb_hard, dual10_comb_hard = 0, 0
    easy_count, medium_count, hard_count = 0, 0, 0
    pass10 = 0
    for row in data:
        pass10 += row['problem_pass10']
        dual1_time += row['dual1_time']
        dual10_time += row['dual10_time']
        dual1_space += row['dual1_space']
        dual10_space += row['dual10_space']
        dual1_comb += row['dual1_comb']
        dual10_comb += row['dual10_comb']
        if problem_difficulty[str(row['id'])] == 'easy':
            dual1_comb_easy += row['dual1_comb']
            dual10_comb_easy += row['dual10_comb']
            easy_count += 1
        elif problem_difficulty[str(row['id'])] == 'medium':
            dual1_comb_medium += row['dual1_comb']
            dual10_comb_medium += row['dual10_comb']
            medium_count += 1
        elif problem_difficulty[str(row['id'])] == 'hard':
            dual1_comb_hard += row['dual1_comb']
            dual10_comb_hard += row['dual10_comb']
            hard_count += 1

    dual1_time = dual1_time / len(data)
    dual10_time = dual10_time / len(data)
    dual1_space = dual1_space / len(data)
    dual10_space = dual10_space / len(data)
    dual1_comb = dual1_comb / len(data)
    dual10_comb = dual10_comb / len(data)
    if easy_count != 0:
        dual1_comb_easy = dual1_comb_easy / easy_count
        dual10_comb_easy = dual10_comb_easy / easy_count
    if medium_count != 0:
        dual1_comb_medium = dual1_comb_medium / medium_count
        dual10_comb_medium = dual10_comb_medium / medium_count
    if hard_count != 0:
        dual1_comb_hard = dual1_comb_hard / hard_count
        dual10_comb_hard = dual10_comb_hard / hard_count
    pass10 = pass10 / len(data)

    dual1_time = f"{dual1_time:.3f}"
    dual10_time = f"{dual10_time:.3f}"
    dual1_space = f"{dual1_space:.3f}"
    dual10_space = f"{dual10_space:.3f}"
    dual1_comb = f"{dual1_comb:.3f}"
    dual10_comb = f"{dual10_comb:.3f}"
    dual1_comb_easy = f"{dual1_comb_easy:.3f}"
    dual10_comb_easy = f"{dual10_comb_easy:.3f}"
    dual1_comb_medium = f"{dual1_comb_medium:.3f}"
    dual10_comb_medium = f"{dual10_comb_medium:.3f}"
    dual1_comb_hard = f"{dual1_comb_hard:.3f}"
    dual10_comb_hard = f"{dual10_comb_hard:.3f}"
    pass10 = f"{pass10:.3f}"

    if not os.path.exists(target_path):
        with open(target_path, 'w') as f:
            f.write(
                'model,dual1_time,dual10_time,dual1_space,dual10_space,dual1_comb_easy,dual10_comb_easy,dual1_comb_medium,dual10_comb_medium,dual1_comb_hard,dual10_comb_hard,dual1_comb,dual10_comb,pass10\n'
            )
    with open(target_path, 'r+') as f:
        lines = f.readlines()
        found = False
        for i, line in enumerate(lines[1:], start=1):
            if line.rstrip('\n').split(',', 1)[0] == model:
                lines[
                    i] = f'{model},{dual1_time},{dual10_time},{dual1_space},{dual10_space},{dual1_comb_easy},{dual10_comb_easy},{dual1_comb_medium},{dual10_comb_medium},{dual1_comb_hard},{dual10_comb_hard},{dual1_comb},{dual10_comb},{pass10}\n'
                found = True
                break
        if not found:
            lines.append(
                f'{model},{dual1_time},{dual10_time},{dual1_space},{dual10_space},{dual1_comb_easy},{dual10_comb_easy},{dual1_comb_medium},{dual10_comb_medium},{dual1_comb_hard},{dual10_comb_hard},{dual1_comb},{dual10_comb},{pass10}\n'
            )
        f.seek(0)
        f.writelines(lines)
        f.truncate()
        res = f'{model}&{dual1_time}&{dual10_time}&{dual1_space}&{dual10_space}&{dual1_comb_easy}&{dual10_comb_easy}&{dual1_comb_medium}&{dual10_comb_medium}&{dual1_comb_hard}&{dual10_comb_hard}&{dual1_comb}&{dual10_comb}&{pass10}\\\\'
        print(res)


def work(lang: str = "cpp", models=None):
    _load_std_and_difficulty(lang=lang)

    result_filename = f'dual_at_k_result_{lang}.csv'

    if models is None:
        csv_files = os.listdir(DUAL_AT_K_DIR)
        for fname in sorted(csv_files):
            if 'process' in fname:
                continue
            if not fname.endswith('.csv'):
                continue

            stem = fname[:-4]

            if stem.startswith('std'):
                continue

            if stem.endswith(f'_{lang}') or '_' not in stem:
                model_name = stem
            else:
                continue

            process_csv(model_name)
            result_csv(model_name, target=result_filename)
    else:
        for m in models:
            candidates = [
                os.path.join(DUAL_AT_K_DIR, f'{m}_{lang}.csv'),
                os.path.join(DUAL_AT_K_DIR, f'{m}.csv'),
            ]
            chosen_stem = None
            for cand in candidates:
                if os.path.exists(cand):
                    chosen_stem = os.path.splitext(os.path.basename(cand))[0]
                    break

            if chosen_stem is None:
                print(
                    f'Warning: no dual_at_k csv found for model "{m}" (lang={lang})'
                )
                continue

            process_csv(chosen_stem)
            result_csv(chosen_stem, target=result_filename)


def main():
    parser = argparse.ArgumentParser(
        description=
        "Calculate dual@k metrics from pass@k matrices (multi-language).")
    parser.add_argument(
        "--lang",
        type=str,
        choices=["cpp", "py"],
        default="cpp",
        help=
        "Select the problem language (determines which std_<lang>.csv and data(.py).csv are used).",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=None,
        help=
        "Optional: list of model names (without language suffix, e.g., gpt-5-nano); "
        "if not specified, automatically process all models for the current language in the dual_at_k directory.",
    )
    args = parser.parse_args()

    work(lang=args.lang, models=args.models)


if __name__ == '__main__':
    main()
