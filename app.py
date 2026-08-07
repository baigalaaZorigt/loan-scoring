"""Зээлийн скоринг Flask веб апп."""

import os

from flask import Flask, jsonify, render_template, request

from model_service import APPROVE_THRESHOLD, REVIEW_THRESHOLD, ModelBundle

app = Flask(__name__)
bundle = ModelBundle()

# Оролтын хүлээн зөвшөөрөх хязгаарууд
LIMITS = {
    "monthly_income": (100_000, 500_000_000),
    "employment_years": (0, 60),
    "requested_amount": (100_000, 5_000_000_000),
}


def parse_form(data) -> tuple[dict, dict]:
    """Формын өгөгдлийг шалгаж, (утгууд, алдаанууд) хосыг буцаана."""
    values, errors = {}, {}

    for field, label in (
        ("monthly_income", "Сарын цалин"),
        ("employment_years", "Ажилласан жил"),
        ("requested_amount", "Хүссэн дүн"),
    ):
        # JSON-оор тоо, формоор мөр ирж болох тул аль алиныг нь мөр болгож боловсруулна.
        value = data.get(field)
        raw = "" if value is None else str(value).replace(",", "").replace(" ", "").strip()
        if not raw:
            errors[field] = f"{label} оруулна уу."
            continue
        try:
            number = float(raw)
        except ValueError:
            errors[field] = f"{label} тоон утга байх ёстой."
            continue

        low, high = LIMITS[field]
        if number < low or number > high:
            errors[field] = f"{label} нь {low:,.0f} – {high:,.0f} хооронд байна."
            continue
        values[field] = number

    employment_type = str(data.get("employment_type") or "").strip()
    if not employment_type:
        errors["employment_type"] = "Ажил эрхлэлтийн төрлөө сонгоно уу."
    elif employment_type not in bundle.employment_types:
        errors["employment_type"] = "Танигдаагүй ажил эрхлэлтийн төрөл."
    else:
        values["employment_type"] = employment_type

    return values, errors


def page_context(**extra) -> dict:
    context = {
        "employment_types": bundle.employment_types,
        "model_name": bundle.name,
        "model_version": bundle.version,
        "approve_threshold": APPROVE_THRESHOLD,
        "review_threshold": REVIEW_THRESHOLD,
        "form": {},
        "errors": {},
        "result": None,
    }
    context.update(extra)
    return context


@app.route("/", methods=["GET", "POST"])
def index():
    """Форм харуулах, POST үед скорыг тооцоод буцааж рендерлэх."""
    # Flask нь GET route дээр HEAD-ийг автоматаар нэмдэг тул POST-оос бусдыг
    # хоосон формын хуудас гэж үзнэ.
    if request.method != "POST":
        return render_template("index.html", **page_context())

    values, errors = parse_form(request.form)
    if errors:
        return (
            render_template(
                "index.html",
                **page_context(form=request.form.to_dict(), errors=errors),
            ),
            400,
        )

    result = bundle.score(**values)
    return render_template(
        "index.html", **page_context(form=request.form.to_dict(), result=result)
    )


@app.post("/api/score")
def api_score():
    """JSON API — вэб хуудсын fetch болон гадаад интеграцид зориулсан."""
    payload = request.get_json(silent=True) or request.form
    values, errors = parse_form(payload)
    if errors:
        return jsonify({"ok": False, "errors": errors}), 400

    result = bundle.score(**values)
    return jsonify({"ok": True, **result})


@app.get("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "model": bundle.name,
            "version": bundle.version,
            "features": bundle.feature_cols,
        }
    )


if __name__ == "__main__":
    # Deploy хийх орчинд платформ нь PORT-оо өгдөг ба 0.0.0.0 дээр сонсож байж
    # гаднаас холбогдоно. Локал дээр анхдагчаар 5000 порт дээр ажиллана.
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "0.0.0.0")
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host=host, port=port, debug=debug)
