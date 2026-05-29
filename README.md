<p align="center">
<img src="assets/banner.png">
</p>

## BEST: Benchmarking Efficiency in Space and Time for LLM-Generated Code

### Abstract

Large language models (LLMs) have revolutionized research in software engineering, and among various tasks, LLM-based code synthesis is promising.
A very recent line of benchmarks aims to evaluate LLM-generated codes in time efficiency, beyond their correctness.
However, **space**, another vital aspect of code efficiency, is rarely evaluated in prior benchmarks.

To fill in the gap, this paper introduces **BEST**, the first benchmark for evaluating the efficiency of LLM-generated codes in **both time and space**.
It comprises $440$ coding tasks that are rigorously constructed by experts.
In addition, we propose a fine-grained **subtask-based** evaluation scheme by dividing each task into multiple subtasks, with different input scales and difficulties.
Each subtask is then accompanied by an expert-crafted standard implementation as the efficiency baseline, which achieves the **Pareto optimum**.

Building on BEST, we introduce a unified and novel dual-indicator (time and space) metric, named $dual@k$, generalizing the notion of the standard $pass@k$ metric and building on a careful and novel construction of a **weight matrix** of subtasks.
Through extensive experiments with $dual@k$ across $50$ LLMs on BEST, our evaluation demonstrates that while LLMs exhibit weak capabilities in generating time-efficient code, their capabilities in space-efficient code generation are even worse.

### Repository Overview

- **`data/`**: local benchmark data directory.
- **`init/`**: model configuration (`models.yaml`) and prompt/executor templates in `template/`.
- **`lang/`**: language-specific helpers for C++ and Python problems.
- **Core scripts**: `ask.py` (query models), `run.py` (execute code), `export.py` (export metrics), `process/calculate.py` (compute dual@k), `main.py` (pipeline wrapper).

### Repository Structure

```text
.
├── assets/                 # figures and repository assets
├── data/                   # local benchmark data downloaded from Hugging Face
├── export_result/          # exported evaluation results
├── init/                   # model configs and prompt/executor templates
├── lang/                   # C++ and Python benchmark helpers
│   ├── cpp/
│   └── py/
├── process/                # dual@k calculation utilities
├── ask.py                  # query configured models
├── export.py               # export pass@k-style result CSVs
├── main.py                 # generation + execution pipeline wrapper
├── run.py                  # execute generated and standard solutions
└── requirements.txt
```

### Installation

```bash
cd BEST
pip install -r requirements.txt
```

- Copy `init/models.yaml.example` to `init/models.yaml` and fill in your model settings.
- Put API keys in environment variables or a `.env` file as referenced by `models.yaml`.
- Download the benchmark data separately from Hugging Face before running BEST.

### Data Setup

Download the benchmark data from Hugging Face:

https://huggingface.co/datasets/kmsgk/BEST

Place the files under `data/`:

```text
data/data.csv
data/data_py.csv
data/test_cases/<problem_id>/<case_id>.in
data/test_cases/<problem_id>/<case_id>.out
```

### Basic Usage

- **Generate and run solutions** (C++ or Python):

```bash
python main.py --lang cpp   # or --lang py
```

You can optionally add `--id <problem_id>` or `--models <model1 model2 ...>`.

- **Export pass@k-style CSVs**:

```bash
python export.py --lang cpp
```

The outputs are written to `export_result/{model}_{lang}.csv`.

- **Compute dual@k metrics**:

1. Place the exported CSVs (and `std_{lang}.csv`) into `process/dual_at_k/`.
2. Run:

```bash
cd process
python calculate.py --lang cpp
```

### Citation

If you find BEST useful for your work, please cite:

```bibtex
@inproceedings{shen2026best,
  title = {BEST: Benchmarking Efficiency in Space and Time for LLM-Generated Code},
  author = {Shen, Aocheng and Zhang, Boyu and Li, Jiaze and Ma, Ruixuan and Zhang, Qiankun and Wang, Jing and Yuan, Bin and Liu, Shenghao and Deng, Xianjun},
  booktitle = {Proceedings of the 43rd International Conference on Machine Learning},
  year = {2026}
}
```
