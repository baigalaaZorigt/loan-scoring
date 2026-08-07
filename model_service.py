"""loan_scoring_model.pkl багцыг ачаалж, скор/шийдвэр тооцоолох давхарга."""

import math
import sys
import warnings
from pathlib import Path

import joblib
import numpy as np

# Загварыг scikit-learn 1.6.1 дээр хадгалсан бөгөөд Cython loss объект нь
# `_loss` гэсэн дээд түвшний модуль нэрээр pickle хийгдсэн байдаг. Шинэ
# sklearn дээр ачаалахад энэ нэрийг гараар холбож өгөх шаардлагатай.
import sklearn._loss._loss  # noqa: E402

sys.modules.setdefault("_loss", sklearn._loss._loss)

MODEL_PATH = Path(__file__).resolve().parent / "loan_scoring_model.pkl"

# Скороор шийдвэр гаргах босго
APPROVE_THRESHOLD = 700
REVIEW_THRESHOLD = 450

# Гурван ангийн магадлалыг нэг тасралтгүй скор болгох жин:
#   score = 1000 * (P(approved) + W * P(manual_review))
# W = 0.4 үед P(rejected) ≈ 0 тохиолдолд score = 400 + 600 * P(approved) болох тул
# 700 босго нь яг P(approved) = 0.5, өөрөөр хэлбэл загварын өөрийн шийдвэрийн
# заагтай давхцана. Энэ жингээр босгын шийдвэр загварын ангилалтай 95.7% нийцэж,
# зөрөх тохиолдолд ихэвчлэн нэг шатаар хатуу тал руу хазайдаг.
MANUAL_REVIEW_WEIGHT = 0.4

DECISION_META = {
    "approve": {
        "code": "approve",
        "label": "Зөвшөөрөх",
        "summary": "Скор өндөр — зээлийг шууд олгох боломжтой.",
        "tone": "good",
    },
    "review": {
        "code": "review",
        "label": "Гар шалгалт",
        "summary": "Скор дунд түвшинд — зээлийн мэргэжилтэн нэмж хянана.",
        "tone": "warn",
    },
    "reject": {
        "code": "reject",
        "label": "Татгалзах",
        "summary": "Скор доогуур — эрсдэл өндөр тул татгалзахыг зөвлөж байна.",
        "tone": "bad",
    },
}


class ModelBundle:
    """Pickle доторх загвар, scaler, encoder-үүдийг нэгтгэсэн бүрхүүл."""

    def __init__(self, path: Path = MODEL_PATH):
        if not path.exists():
            raise FileNotFoundError(f"Загварын файл олдсонгүй: {path}")

        with warnings.catch_warnings():
            # Хадгалсан (1.6.1) болон ажиллаж буй sklearn хувилбарын зөрүүг үл тоомсорлоно.
            warnings.simplefilter("ignore")
            bundle = joblib.load(path)

        self.model = bundle["model"]
        self.scaler = bundle["scaler"]
        self.employment_encoder = bundle["label_encoder_employment"]
        self.decision_encoder = bundle["label_encoder_decision"]
        self.feature_cols = list(bundle["feature_cols"])
        self.name = bundle.get("model_name", "Unknown")
        self.version = bundle.get("model_version", "-")

        # predict_proba-гийн багана бүр аль шийдвэрийн ангид харгалзахыг тогтооно.
        self.proba_labels = [
            str(label)
            for label in self.decision_encoder.inverse_transform(self.model.classes_)
        ]
        self.employment_types = [str(x) for x in self.employment_encoder.classes_]

        # Фичийг numpy массиваар дамжуулдаг тул баганын дараалал сургалтын үеийнхтэй
        # яг таарч байгааг ачаалах үедээ шалгана.
        for step in (self.scaler, self.model):
            expected = [str(c) for c in getattr(step, "feature_names_in_", [])]
            if expected and expected != self.feature_cols:
                raise ValueError(
                    f"{type(step).__name__} фичийн дараалал зөрүүтэй: "
                    f"{expected} != {self.feature_cols}"
                )

    def build_features(
        self,
        monthly_income: float,
        employment_years: float,
        requested_amount: float,
        employment_type: str,
    ) -> np.ndarray:
        """Түүхий оролтоос загварын хүлээж буй 8 фичийг үүсгэнэ."""
        ratio = requested_amount / monthly_income
        encoded = float(self.employment_encoder.transform([employment_type])[0])

        values = {
            "monthly_income": float(monthly_income),
            "employment_years": float(employment_years),
            "requested_amount": float(requested_amount),
            "amount_to_income_ratio": ratio,
            "annual_dti": ratio / 12.0,
            "log_income": math.log1p(monthly_income),
            "log_amount": math.log1p(requested_amount),
            "employment_type_encoded": encoded,
        }
        return np.array([[values[col] for col in self.feature_cols]], dtype=float)

    def score(
        self,
        monthly_income: float,
        employment_years: float,
        requested_amount: float,
        employment_type: str,
    ) -> dict:
        """0–1000 скор, шийдвэр болон загварын магадлалуудыг буцаана."""
        features = self.build_features(
            monthly_income, employment_years, requested_amount, employment_type
        )
        with warnings.catch_warnings():
            # Баганын дарааллыг __init__-д шалгасан тул "no feature names" сануулга
            # илүүц. Массиваар дамжуулснаар pandas хамаарал шаардахгүй.
            warnings.filterwarnings("ignore", message=".*does not have valid feature names.*")
            scaled = self.scaler.transform(features)
            proba = self.model.predict_proba(scaled)[0]

        probabilities = {
            label: float(p) for label, p in zip(self.proba_labels, proba)
        }
        raw = probabilities.get("approved", 0.0) + MANUAL_REVIEW_WEIGHT * probabilities.get(
            "manual_review", 0.0
        )
        score_value = int(round(raw * 1000))
        score_value = max(0, min(1000, score_value))

        if score_value >= APPROVE_THRESHOLD:
            decision = DECISION_META["approve"]
        elif score_value >= REVIEW_THRESHOLD:
            decision = DECISION_META["review"]
        else:
            decision = DECISION_META["reject"]

        ratio = requested_amount / monthly_income
        model_class = max(probabilities, key=probabilities.get)

        return {
            "score": score_value,
            "decision": decision,
            "probabilities": probabilities,
            "model_class": model_class,
            "confidence": round(max(probabilities.values()) * 100, 1),
            "metrics": {
                "amount_to_income_ratio": round(ratio, 2),
                "annual_dti": round(ratio / 12.0, 3),
                "monthly_income": float(monthly_income),
                "requested_amount": float(requested_amount),
                "employment_years": float(employment_years),
                "employment_type": employment_type,
            },
        }
