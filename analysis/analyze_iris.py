"""Анализ связи длины и ширины лепестка в датасете Iris."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DIRECTORY = Path(__file__).resolve().parent
DATA = DIRECTORY / "data" / "bezdekIris.data"
MEASUREMENTS = ["sepal_length", "sepal_width", "petal_length", "petal_width"]
LABELS = ["Iris-setosa", "Iris-versicolor", "Iris-virginica"]
ALPHA = 0.05
RESAMPLES = 9_999
SEED = 2026


def load_data(path: Path = DATA) -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(path, header=None, names=[*MEASUREMENTS, "species"])
    data = raw.copy()
    data[MEASUREMENTS] = data[MEASUREMENTS].apply(pd.to_numeric, errors="coerce")
    data["species"] = data["species"].astype("string").str.strip()
    valid = (data[MEASUREMENTS].notna().all(axis=1)
             & np.isfinite(data[MEASUREMENTS]).all(axis=1)
             & data[MEASUREMENTS].gt(0).all(axis=1)
             & data["species"].isin(LABELS))
    clean = data.loc[valid].reset_index(drop=True)
    audit = {"rows_raw": len(raw), "rows_clean": len(clean),
             "rows_removed": int((~valid).sum()), "repeated_measurement_rows": int(clean.duplicated().sum())}
    return clean, audit


def analyze(data: pd.DataFrame) -> dict:
    x = data["petal_length"]
    y = data["petal_width"]
    observed = float(x.corr(y, method="pearson"))
    centered_x = x.to_numpy() - x.mean()
    centered_y = y.to_numpy() - y.mean()
    scale = np.linalg.norm(centered_x) * np.linalg.norm(centered_y)
    if scale == 0 or not np.isfinite(observed):
        raise ValueError("Для корреляции нужны две непостоянные переменные.")
    rng = np.random.default_rng(SEED)
    extreme = sum(
        abs(np.dot(centered_x, rng.permutation(centered_y)) / scale) >= abs(observed) - 1e-12
        for _ in range(RESAMPLES)
    )
    return {
        "pearson_r": observed, "permutation_p": (extreme + 1) / (RESAMPLES + 1),
        "resamples": RESAMPLES, "seed": SEED, "alpha": ALPHA,
        "group_sizes": {name: int(len(group)) for name, group in data.groupby("species")},
        "by_species_r": {
            name: float(group["petal_length"].corr(group["petal_width"]))
            for name, group in data.groupby("species")
        },
    }


def plot(data: pd.DataFrame):
    palette = dict(zip(LABELS, ("#383C9E", "#148477", "#B85337")))
    figure, (scatter, histogram) = plt.subplots(1, 2, figsize=(10, 4.2), layout="constrained")
    bins = np.arange(0.5, 7.5, 0.5)
    for name, group in data.groupby("species"):
        label = name.removeprefix("Iris-")
        scatter.scatter(group["petal_length"], group["petal_width"], label=label,
                        color=palette[name], alpha=0.77, s=28)
        histogram.hist(group["petal_length"], bins=bins, label=label,
                       color=palette[name], histtype="step", linewidth=2)
    scatter.set(xlabel="Длина лепестка, см", ylabel="Ширина лепестка, см", title="Размеры лепестков")
    histogram.set(xlabel="Длина лепестка, см", ylabel="Число растений", title="Распределение длины")
    for axis in (scatter, histogram):
        axis.grid(alpha=0.20)
        axis.legend(frameon=False)
    return figure


def main():
    data, audit = load_data()
    metrics = {**audit, **analyze(data)}
    output = DIRECTORY / "results"
    output.mkdir(exist_ok=True)
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    figure = plot(data)
    figure.savefig(output / "iris.png", dpi=185)
    plt.close(figure)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
