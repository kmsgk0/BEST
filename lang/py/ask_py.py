import os
import re
import json
import time
import concurrent.futures
from typing import List, Optional, Dict, Any

from openai import OpenAI
import pandas as pd

from init import problem_path_py, data_path, generate_n, get_model_api_name, get_model_slug

MIN_CODE_LENGTH = 20
MAX_GENERATION_ATTEMPTS = 3


def _cut_py_code(code: str) -> str:
    blocks = list(
        re.finditer(
            r"```(?:python|py|python3|py3)?\s*([\s\S]*?)```",
            code,
            flags=re.IGNORECASE,
        ))
    selected: Optional[str] = None
    if blocks:
        for m in reversed(blocks):
            content = m.group(1)
            if "class Solution" in content:
                selected = content
                break
        if selected is None:
            selected = blocks[-1].group(1)
    else:
        selected = code

    idx = selected.rfind("\nclass Solution")
    if idx == -1:
        idx = selected.find("class Solution")
    snippet = selected[idx:] if idx != -1 else selected
    snippet = snippet.strip()

    cleaned_lines = []
    for line in snippet.splitlines():
        if line.lstrip().startswith("```"):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).rstrip()


def _get_py_code(
    question: str,
    model: str,
    api_key_env: str,
    base_url: str,
    prompt: str,
) -> str:
    api_key_val = os.getenv(api_key_env)
    if api_key_val is None:
        raise ValueError("API Key not found")
    client = OpenAI(api_key=api_key_val, base_url=base_url)
    chat_params = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": prompt
            },
            {
                "role": "user",
                "content": question
            },
        ],
        "temperature": 0.8,
    }

    if 'gpt' not in model.lower():
        chat_params["top_p"] = 0.95

    chat_completion = client.chat.completions.create(**chat_params)
    code = chat_completion.choices[0].message.content
    code = "\n" + code
    code = _cut_py_code(code)
    return code


def _generate_py_code_with_retry(
    question: str,
    model_name: str,
    api_key_env: str,
    base_url: str,
    prompt: str,
) -> str:
    last_exc: Optional[Exception] = None
    last_length = 0

    for attempt in range(1, MAX_GENERATION_ATTEMPTS + 1):
        try:
            py_code = _get_py_code(
                question,
                model_name,
                api_key_env,
                base_url,
                prompt,
            )
        except Exception as exc:
            last_exc = exc
            if attempt < MAX_GENERATION_ATTEMPTS:
                time.sleep(0.5 * attempt)
            continue

        last_length = len(py_code)
        if last_length >= MIN_CODE_LENGTH:
            return py_code
        if attempt < MAX_GENERATION_ATTEMPTS:
            time.sleep(0.5 * attempt)

    message = (
        f"Failed to generate usable Python code after {MAX_GENERATION_ATTEMPTS} attempts "
        f"for model {model_name!r}; last response length={last_length}"
    )
    if last_exc is not None:
        raise RuntimeError(message) from last_exc
    raise RuntimeError(message)


def _load_python_desc_from_csv(problem_id: str) -> Optional[str]:
    csv_path = os.path.join(data_path, "data_py.csv")
    if not os.path.exists(csv_path):
        return None

    df = pd.read_csv(csv_path, encoding="utf-8")
    sub = df[df["id"].astype(str) == str(problem_id)]
    if sub.empty:
        return None
    return str(sub.iloc[0]["desc"])


def ask_py(
    id: str,
    models: List[str],
    level: Optional[str],
    models_config: Dict[str, Dict[str, Any]],
    prompt: str,
) -> None:
    os.makedirs(problem_path_py, exist_ok=True)
    path = f"{problem_path_py}/{id}"
    if not os.path.exists(path):
        raise ValueError("Problem not found")

    problem = _load_python_desc_from_csv(id)
    if problem is None:
        for desc_path in (f"{path}/desc/desc_py.md", f"{path}/desc/desc.md"):
            if os.path.exists(desc_path):
                with open(desc_path, "r", encoding="utf-8") as f:
                    problem = f.read()
                break
        if problem is None:
            raise ValueError("Problem description not found")

    with open(f"{path}/problem.json", "r", encoding="utf-8") as f:
        problem_json = json.load(f)
        data_list = problem_json["data"]
        time_limit = problem_json["time_limit"]
        memory_limit_raw = problem_json["memory_limit"]

    codes_root = f"{path}/codes"
    os.makedirs(codes_root, exist_ok=True)

    time_levels = len(data_list)

    if isinstance(memory_limit_raw, list) and memory_limit_raw:
        first_for_space = memory_limit_raw[0]
        if isinstance(first_for_space, list):
            space_levels = len(first_for_space)
        else:
            space_levels = len(memory_limit_raw)
    else:
        space_levels = 1

    def _build_desc(space_level: int, time_level: int) -> str:
        desc = problem

        if data_list:
            idx = min(time_level, len(data_list) - 1)
            desc = desc.replace("@data", str(data_list[idx]))
        desc = desc.replace("@time_limit", str(time_limit))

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

        if "@memory_limit" in desc:
            if memory_limit_cell != float("inf"):
                desc = desc.replace("@memory_limit", str(memory_limit_cell))
            else:
                desc = desc.replace("@memory_limit", "0")
        return desc

    def save_code_for_model_and_level(model: str, level_tem: int) -> None:
        model_slug = get_model_slug(model, models_config)
        os.makedirs(f"{codes_root}/{model_slug}", exist_ok=True)
        enabled = models_config[model]["enabled"]
        if not enabled:
            return
        api_model = get_model_api_name(model, models_config)
        api_key_env = models_config[model]["api_key"]
        if api_key_env is None:
            raise ValueError("API Key not found")
        base_url = models_config[model]["base_url"]

        def generate_and_save_code(i: int) -> None:
            for time_level in range(time_levels):
                desc = _build_desc(level_tem, time_level)
                py_code = _generate_py_code_with_retry(
                    desc,
                    api_model,
                    api_key_env,
                    base_url,
                    prompt,
                )
                base_dir = f"{codes_root}/{model_slug}/{level_tem}-{time_level}"
                os.makedirs(base_dir, exist_ok=True)
                file_path = f"{base_dir}/{model_slug}_{i}.py"
                with open(file_path, "w", encoding="utf-8") as f:
                    for chunk in [
                            py_code[j:j + 1024]
                            for j in range(0, len(py_code), 1024)
                    ]:
                        f.write(chunk)

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [
                executor.submit(generate_and_save_code, i)
                for i in range(1, generate_n + 1)
            ]
            for future in concurrent.futures.as_completed(futures):
                future.result()

    if level is None:
        level_t = list(range(space_levels))
    else:
        level_idx = max(0, min(int(level), space_levels - 1))
        level_t = [level_idx]

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = []
        for model in models:
            for level_tem in level_t:
                futures.append(
                    executor.submit(save_code_for_model_and_level, model,
                                    level_tem))
        for future in concurrent.futures.as_completed(futures):
            future.result()
