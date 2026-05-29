import os
import argparse
from typing import List, Literal

import pandas as pd
import chardet

from ask import ask
from run import run_all
from lang.cpp.problem import create_problem_cpp
from lang.py.problem import create_problem_py
from init import data_path

Lang = Literal["cpp", "py"]


def _detect_encoding(csv_path: str) -> str:
    """Detect the encoding of a CSV file."""
    with open(csv_path, "rb") as f:
        return chardet.detect(f.read())["encoding"] or "utf-8"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="BEST: Generation + Execution pipeline (C++ / Python).")
    parser.add_argument(
        "--id",
        default=None,
    )
    parser.add_argument(
        "--lang",
        choices=["cpp", "py"],
        default="cpp",
        help="Target language for generation and execution.",
    )
    parser.add_argument(
        "--no-create",
        action="store_true",
        help="Skip the create_problem stage and directly run ask/run.",
    )
    parser.add_argument(
        "--no-ask",
        action="store_true",
        help="Skip the ask stage and only run execution.",
    )
    parser.add_argument(
        "--no-run",
        action="store_true",
        help="Skip the run stage and only generate code.",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=None,
        help=
        "Specify the model list; by default, use models with enabled=true in models.yaml.",
    )
    parser.add_argument(
        "--op",
        action="store_true",
        help="Whether to use multithreading in the run stage.",
    )

    args = parser.parse_args()
    target_ids: List[str]

    if args.id is not None:
        target_ids = [str(args.id)]
    else:
        if args.lang == "cpp":
            csv_filename = "data.csv"
        else:
            csv_filename = "data_py.csv"

        csv_path = os.path.join(data_path, csv_filename)
        if not os.path.exists(csv_path):
            print(f"Error: Data file {csv_path} not found.")
            return

        encoding = _detect_encoding(csv_path)
        df = pd.read_csv(csv_path, encoding=encoding)
        all_ids = [str(x) for x in df["id"].tolist()]
        test_cases_root = os.path.join(data_path, "test_cases")
        target_ids = [
            pid for pid in all_ids
            if os.path.isdir(os.path.join(test_cases_root, pid))
        ]
        if not target_ids:
            print(
                f"Error: No test-case directories found under {test_cases_root}."
            )
            return
        if len(target_ids) < len(all_ids):
            print(
                f"[INFO] Found {len(target_ids)}/{len(all_ids)} available "
                f"test-case directories under data/test_cases."
            )
            print(
                "[INFO] Running available problems only. Download the full "
                "test-case release to run all problems."
            )

    for pid in target_ids:
        print(f"\n=== Processing problem {pid} (lang={args.lang}) ===")

        if not args.no_create:
            if args.lang == "cpp":
                create_problem_cpp(name=pid)
            else:
                create_problem_py(name=pid)

        if not args.no_ask:
            ask(
                pid,
                models=None if args.models is None else args.models.copy(),
                level=None,
                lang=args.lang,
            )

        if not args.no_run:
            run_all(
                pid,
                models=args.models,
                is_run_std=True,
                op=args.op,
                lang=args.lang,
            )


if __name__ == "__main__":
    main()
