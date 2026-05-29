import os
from functools import lru_cache
from typing import List, Optional, Literal

import yaml
from dotenv import load_dotenv

from init import model_path, template_path
from lang.cpp.ask_cpp import ask_cpp
from lang.py.ask_py import ask_py

Lang = Literal["cpp", "py"]

load_dotenv()

@lru_cache(maxsize=1)
def load_models_config() -> dict:
    if not os.path.exists(model_path):
        raise FileNotFoundError(
            f"Model config not found: {model_path}. "
            "Copy init/models.yaml.example to init/models.yaml first.")

    with open(model_path, "r", encoding="utf-8") as file:
        models_config = yaml.safe_load(file) or {}

    if not isinstance(models_config, dict):
        raise ValueError("models.yaml must contain a mapping at the top level")

    for model_name, model_config in models_config.items():
        if not isinstance(model_config, dict):
            raise ValueError(
                f"Invalid configuration for model {model_name!r}: expected a mapping"
            )
    return models_config


def get_enabled_models(models_config: Optional[dict] = None) -> List[str]:
    if models_config is None:
        models_config = load_models_config()
    return [
        model for model, config in models_config.items()
        if config.get("enabled", False)
    ]


@lru_cache(maxsize=1)
def load_prompts() -> tuple[str, str]:
    with open(os.path.join(template_path, "prompt.txt"), "r",
              encoding="utf-8") as f:
        cpp_prompt = f.read()

    py_prompt_path = os.path.join(template_path, "prompt_py.txt")
    if os.path.exists(py_prompt_path):
        with open(py_prompt_path, "r", encoding="utf-8") as f:
            py_prompt = f.read()
    else:
        py_prompt = cpp_prompt
    return cpp_prompt, py_prompt


def ask(
    id: str,
    models: Optional[List[str]] = None,
    level: Optional[str] = None,
    lang: Lang = "cpp",
) -> None:
    models_config = load_models_config()
    if models is None:
        models = get_enabled_models(models_config)
    cpp_prompt, py_prompt = load_prompts()
    if lang == "cpp":
        ask_cpp(id, models, level, models_config, cpp_prompt)
    else:
        ask_py(id, models, level, models_config, py_prompt)


if __name__ == "__main__":
    try:
        print(f"Enabled models: {get_enabled_models()}")
    except FileNotFoundError as exc:
        print(exc)
