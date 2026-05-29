from typing import List, Optional, Literal

from ask import get_enabled_models, load_models_config
from init import get_model_slug
from lang.cpp.run_cpp import run_cpp_all
from lang.py.run_py import run_py_all

Lang = Literal["cpp", "py"]


def _normalize_run_models(models: Optional[List[str]]) -> Optional[List[str]]:
    if models is None:
        try:
            models_config = load_models_config()
        except (FileNotFoundError, ValueError):
            return []
        models = get_enabled_models(models_config)
    else:
        models = models.copy()

    try:
        models_config = load_models_config()
    except (FileNotFoundError, ValueError):
        return models

    normalized = []
    for model in models:
        if model == "std":
            normalized.append(model)
        elif model in models_config:
            normalized.append(get_model_slug(model, models_config))
        else:
            normalized.append(model)
    return normalized


def run(
    id: str,
    model: str,
    lang: Lang = "cpp",
) -> None:
    normalized_model = _normalize_run_models([model])[0]
    if lang == "cpp":
        run_cpp_all(id, [normalized_model], is_run_std=(normalized_model == "std"))
    else:
        run_py_all(id, [normalized_model], is_run_std=(normalized_model == "std"))


def run_model(
    id: str,
    model: str,
    op: bool = True,
    lang: Lang = "cpp",
) -> None:
    normalized_model = _normalize_run_models([model])[0]
    if lang == "cpp":
        run_cpp_all(
            id,
            [normalized_model],
            is_run_std=(normalized_model == "std"),
            op=op,
        )
    else:
        run_py_all(
            id,
            [normalized_model],
            is_run_std=(normalized_model == "std"),
            op=op,
        )


def run_all(
    id: str,
    models: Optional[List[str]] = None,
    is_run_std: bool = True,
    op: bool = False,
    lang: Lang = "cpp",
) -> None:
    models = _normalize_run_models(models)
    if lang == "cpp":
        run_cpp_all(id, models, is_run_std=is_run_std, op=op)
    else:
        run_py_all(id, models, is_run_std=is_run_std, op=op)


if __name__ == "__main__":
    print("Use run_all(id, lang='cpp'/'py') from other scripts.")
