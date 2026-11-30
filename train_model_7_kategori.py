"""Train Revania's seven-category product classifier.

Input: dataset_stok_istana_jaya_7kategori.xlsx, sheet dataset_klasifikasi.
The 24 synthetic Lem examples are explicitly marked in the source workbook.
They are augmentation examples, not actual store stock/transaction records.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

from preprocessing import bersihkan_teks

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "dataset_stok_istana_jaya_7kategori.xlsx"
MODEL_PATH = BASE_DIR / "model_kategori_barang.joblib"
EXPECTED_CLASSES = {"Bola Lampu", "Cat", "Kran Air", "Kuas", "Meteran", "Pipa", "Lem"}
SEED = 42


def make_pipeline(c_value: float) -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(
            preprocessor=bersihkan_teks,
            analyzer="char_wb",
            ngram_range=(2, 5),
        )),
        ("model", LogisticRegression(
            C=c_value,
            max_iter=2000,
            class_weight="balanced",
            random_state=SEED,
        )),
    ])


def main() -> None:
    if not DATA_PATH.is_file():
        raise FileNotFoundError(
            f"Dataset tidak ditemukan: {DATA_PATH.name}. "
            "Letakkan file Excel hasil pembaruan di folder yang sama dengan script ini."
        )

    df = pd.read_excel(DATA_PATH, sheet_name="dataset_klasifikasi")
    required = {"nama_barang", "kategori", "grup_barang", "sumber"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Kolom dataset belum lengkap: {sorted(missing)}")

    df = df[list(required)].dropna().copy()
    for col in ["nama_barang", "kategori", "grup_barang", "sumber"]:
        df[col] = df[col].astype(str).str.strip()
    df = df[df["nama_barang"].ne("")]

    classes = set(df["kategori"].unique())
    if classes != EXPECTED_CLASSES:
        raise ValueError(
            "Dataset harus berisi tepat tujuh kategori. "
            f"Ditemukan: {sorted(classes)}"
        )

    X = df["nama_barang"].reset_index(drop=True)
    y = df["kategori"].reset_index(drop=True)
    groups = df["grup_barang"].reset_index(drop=True)
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)

    rows = []
    for c_value in [0.1, 1.0, 10.0, 100.0]:
        for fold, (train_idx, test_idx) in enumerate(cv.split(X, y, groups), start=1):
            train_groups = set(groups.iloc[train_idx])
            test_groups = set(groups.iloc[test_idx])
            if train_groups & test_groups:
                raise RuntimeError("Group leakage ditemukan pada train/test split.")

            pipeline = make_pipeline(c_value)
            pipeline.fit(X.iloc[train_idx], y.iloc[train_idx])
            predicted = pipeline.predict(X.iloc[test_idx])
            precision, recall, f1, _ = precision_recall_fscore_support(
                y.iloc[test_idx], predicted, average="macro", zero_division=0
            )
            rows.append({
                "C": c_value,
                "fold": fold,
                "accuracy": accuracy_score(y.iloc[test_idx], predicted),
                "precision_macro": precision,
                "recall_macro": recall,
                "f1_macro": f1,
            })

    cv_df = pd.DataFrame(rows)
    summary = cv_df.groupby("C")[[
        "accuracy", "precision_macro", "recall_macro", "f1_macro"
    ]].mean()
    best_c = float(summary["f1_macro"].idxmax())

    final_model = make_pipeline(best_c)
    final_model.fit(X, y)
    joblib.dump(final_model, MODEL_PATH)

    cv_df.to_csv(BASE_DIR / "evaluasi_cv_7_kategori_per_fold.csv", index=False)
    summary.reset_index().to_csv(BASE_DIR / "evaluasi_cv_7_kategori_ringkasan.csv", index=False)

    report = {
        "training_rows": int(len(df)),
        "original_inventory_rows": int((df["sumber"] == "asli").sum()),
        "synthetic_augmentation_rows": int((df["sumber"] == "augmentasi_sintetis").sum()),
        "class_counts": df["kategori"].value_counts().to_dict(),
        "best_C": best_c,
        "group_cv_mean_metrics": summary.loc[best_c].to_dict(),
        "classes": list(map(str, final_model.classes_)),
        "warning": (
            "Lem contains one real inventory item and 24 synthetic augmentation examples. "
            "The group-CV result is not independent external validation of Lem. "
            "Collect more real, PIC-verified Lem product names before making production claims."
        ),
    }
    (BASE_DIR / "training_report_7_kategori.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("Model berhasil dilatih:", MODEL_PATH.name)
    print("Jumlah data:", len(df))
    print("Data inventaris asli:", report["original_inventory_rows"])
    print("Augmentasi sintetis:", report["synthetic_augmentation_rows"])
    print("Kelas:", ", ".join(sorted(classes)))
    print("C terbaik:", best_c)
    print("Rata-rata Group CV:")
    print(summary.loc[best_c].round(4).to_string())
    print("\nPENTING:", report["warning"])


if __name__ == "__main__":
    main()
