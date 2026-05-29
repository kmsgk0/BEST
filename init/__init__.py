import os
import re
from typing import Any, Dict, Optional

current_file_path = os.path.abspath(os.path.dirname(__file__))
parent_path = os.path.abspath(os.path.dirname(current_file_path))

model_path = current_file_path + '/models.yaml'

data_path = parent_path + '/data'

template_path = current_file_path + '/template'

generate_n = 20

problem_path_cpp = os.path.join(parent_path, 'data', 'problem_cpp')
problem_path_py = os.path.join(parent_path, 'data', 'problem_py')


def sanitize_model_slug(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(name)).strip("._-")
    if not slug:
        raise ValueError(f"Invalid model slug derived from {name!r}")
    return slug


def get_model_slug(
    model_name: str,
    models_config: Optional[Dict[str, Dict[str, Any]]] = None,
) -> str:
    if model_name == "std":
        return "std"

    config = {}
    if models_config is not None:
        config = models_config.get(model_name, {})
        if not isinstance(config, dict):
            raise ValueError(f"Invalid configuration for model {model_name!r}")

    raw_slug = config.get("slug") if config else None
    if raw_slug is not None:
        return sanitize_model_slug(raw_slug)
    return sanitize_model_slug(model_name)


def get_model_api_name(
    model_name: str,
    models_config: Dict[str, Dict[str, Any]],
) -> str:
    config = models_config.get(model_name)
    if config is None:
        raise KeyError(f"Model {model_name!r} not found in models.yaml")
    if not isinstance(config, dict):
        raise ValueError(f"Invalid configuration for model {model_name!r}")

    api_model = config.get("api_model") or model_name
    if not isinstance(api_model, str) or not api_model.strip():
        raise ValueError(f"Invalid api_model for model {model_name!r}")
    return api_model
