from __future__ import annotations
from .config import BASE
from .config import FEATURE_SCHEMA
from .config import MODEL_PATH
from pathlib import Path
from datetime import datetime
import hashlib
import json
from .config import log
import re
from datetime import timezone
from .models import ModelMetadata
from .database import Session

_MODEL_CACHE = {"mtime": None, "pipeline": None}


def model_status():
    metadata_path = BASE / "model_metadata.json"
    metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else None
    if not MODEL_PATH.exists():
        return {
            "available": False,
            "message": "No trained model. Add verified labeled student–scholarship outcomes to training.csv and run python app.py train.",
            "metadata": metadata,
        }
    return {
        "available": True,
        "message": "Trained model artifact found.",
        "metadata": metadata,
    }


def _clean_str_list(val) -> list[str]:
    if val is None:
        return []
    if isinstance(val, (list, tuple, set)):
        return [str(x).strip().lower() for x in val if str(x).strip()]
    if isinstance(val, str):
        val = val.strip()
        if val.startswith("[") and val.endswith("]"):
            try:
                parsed = json.loads(val)
                if isinstance(parsed, list):
                    return [str(x).strip().lower() for x in parsed if str(x).strip()]
            except Exception:
                pass
        return [x.strip().lower() for x in re.split(r"[,|;]", val) if x.strip()]
    return [str(val).strip().lower()]


def calculate_ai_match(profile: dict, scholarship: dict) -> dict:
    """Intelligently score compatibility between student profile and scholarship opportunity."""
    if not isinstance(profile, dict):
        profile = {}
    if not isinstance(scholarship, dict):
        scholarship = {}

    reasons: list[str] = []
    flags: list[str] = []

    # 1. Course alignment
    student_course = str(profile.get("course") or "").strip().lower()
    courses = _clean_str_list(scholarship.get("eligible_courses"))
    title_desc = (str(scholarship.get("name") or "") + " " + str(scholarship.get("description") or "")).lower()

    if not courses:
        if any(w in title_desc for w in ("technical", "engineering", "b.tech", "b.e", "polytechnic")):
            if student_course and any(w in student_course for w in ("tech", "eng", "computer", "information", "electrical", "mechanical", "civil", "it")):
                course_score = 1.0
                reasons.append("Technical/engineering program matches scholarship focus")
            elif not student_course:
                course_score = 0.70
                flags.append("Course not specified for technical scheme")
            else:
                course_score = 0.40
        else:
            course_score = 0.90
            reasons.append("Open across all fields of study")
    elif any(c in ("all", "all courses", "any", "general", "any graduation", "any degree") for c in courses):
        course_score = 0.95
        reasons.append("Applicable across all academic disciplines")
    elif student_course:
        if any(c == student_course or c in student_course or student_course in c for c in courses):
            course_score = 1.0
            reasons.append(f"Course matches eligible discipline ({profile.get('course')})")
        else:
            tokens = set(re.findall(r"\w+", student_course)) - {"and", "or", "in", "the", "of", "for", "engineering", "studies"}
            if any(any(t in c for t in tokens if len(t) >= 3) for c in courses):
                course_score = 0.85
                reasons.append("Discipline aligns with designated programs")
            else:
                course_score = 0.25
                flags.append(f"Course not among designated fields ({', '.join(courses[:2])})")
    else:
        course_score = 0.65
        flags.append("Course not entered in profile")

    # 2. Academic performance
    min_pct = scholarship.get("minimum_percentage")
    min_cgpa = scholarship.get("minimum_cgpa")
    student_pct = profile.get("percentage")
    student_cgpa = profile.get("cgpa")

    if min_pct is None and min_cgpa is None:
        academic_score = 0.90
        reasons.append("No minimum marks threshold specified")
    elif min_pct is not None:
        try:
            min_pct_val = float(min_pct)
        except (ValueError, TypeError):
            min_pct_val = None

        if min_pct_val is not None:
            if student_pct is not None:
                try:
                    s_pct_val = float(student_pct)
                    if s_pct_val >= min_pct_val:
                        margin = s_pct_val - min_pct_val
                        bonus = min(0.12, margin / 100.0)
                        academic_score = min(1.0, 0.90 + bonus)
                        reasons.append(f"Marks ({s_pct_val}%) satisfy minimum cutoff ({min_pct_val}%)")
                    else:
                        shortfall = min_pct_val - s_pct_val
                        if shortfall <= 2.5:
                            academic_score = 0.50
                            flags.append(f"Marks ({s_pct_val}%) slightly below cutoff ({min_pct_val}%)")
                        else:
                            academic_score = max(0.05, 0.30 - (shortfall / 40.0))
                            flags.append(f"Marks ({s_pct_val}%) below cutoff ({min_pct_val}%)")
                except (ValueError, TypeError):
                    academic_score = 0.65
            else:
                academic_score = 0.65
                flags.append(f"Requires {min_pct_val}% minimum; marks not in profile")
        else:
            academic_score = 0.85
    elif min_cgpa is not None:
        try:
            min_cgpa_val = float(min_cgpa)
            if student_cgpa is not None:
                s_cgpa_val = float(student_cgpa)
                if s_cgpa_val >= min_cgpa_val:
                    academic_score = 0.95
                    reasons.append(f"CGPA ({s_cgpa_val}) satisfies requirement ({min_cgpa_val})")
                else:
                    academic_score = 0.25
                    flags.append(f"CGPA ({s_cgpa_val}) below minimum ({min_cgpa_val})")
            else:
                academic_score = 0.65
                flags.append(f"Minimum CGPA {min_cgpa_val} required")
        except (ValueError, TypeError):
            academic_score = 0.85
    else:
        academic_score = 0.85

    # 3. Family income
    max_income = scholarship.get("maximum_income")
    student_income = profile.get("annual_income")

    if max_income is None:
        income_score = 0.90
        reasons.append("Open to all family income levels")
    else:
        try:
            max_inc_val = float(max_income)
            if student_income is not None:
                s_inc_val = float(student_income)
                if s_inc_val <= max_inc_val:
                    need_ratio = s_inc_val / max(1.0, max_inc_val)
                    income_score = min(1.0, 0.90 + (1.0 - need_ratio) * 0.10)
                    reasons.append(f"Income (₹{s_inc_val:,.0f}) is within ceiling (₹{max_inc_val:,.0f})")
                else:
                    income_score = 0.10
                    flags.append(f"Income exceeds limit of ₹{max_inc_val:,.0f}")
            else:
                income_score = 0.70
                flags.append(f"Income ceiling ₹{max_inc_val:,.0f}; income not in profile")
        except (ValueError, TypeError):
            income_score = 0.85

    # 4. State / domicile
    student_state = str(profile.get("state") or "").strip().lower()
    states = _clean_str_list(scholarship.get("eligible_states"))
    ex_states = _clean_str_list(scholarship.get("excluded_states"))

    if student_state and student_state in ex_states:
        state_score = 0.0
        flags.append(f"State ({profile.get('state')}) excluded")
    elif not states or any(s in ("all india", "all", "any", "national", "india") for s in states):
        state_score = 0.95
        reasons.append("Open across all Indian states and Union Territories")
    elif student_state:
        if any(s == student_state or s in student_state or student_state in s for s in states):
            state_score = 1.0
            reasons.append(f"Matches state domicile ({profile.get('state')})")
        else:
            state_score = 0.15
            flags.append(f"Designated for {', '.join(states[:2])}")
    else:
        state_score = 0.70
        flags.append("State not specified in profile")

    # 5. Social category / reservation
    student_cat = str(profile.get("category") or "").strip().lower()
    cats = _clean_str_list(scholarship.get("eligible_categories"))
    ex_cats = _clean_str_list(scholarship.get("excluded_categories"))

    if student_cat and student_cat in ex_cats:
        cat_score = 0.0
        flags.append(f"Category ({profile.get('category')}) excluded")
    elif not cats or any(c in ("all", "all categories", "any", "general", "open") for c in cats):
        cat_score = 0.95
        reasons.append("Open to all categories (General, OBC, SC, ST, EWS)")
    elif student_cat:
        if any(c == student_cat or c in student_cat or student_cat in c for c in cats):
            cat_score = 1.0
            reasons.append(f"Matches category ({profile.get('category')})")
        else:
            cat_score = 0.20
            flags.append(f"Reserved for {', '.join(cats[:2])}")
    else:
        cat_score = 0.70
        flags.append("Category not specified in profile")

    # 6. Gender match
    student_gender = str(profile.get("gender") or "").strip().lower()
    gender_req = str(scholarship.get("gender") or "").strip().lower()
    is_girl_scheme = any(w in title_desc for w in ("girl", "female", "women", "pragati")) or gender_req in ("female", "girls")

    if is_girl_scheme:
        if student_gender in ("female", "girl", "woman"):
            gender_score = 1.0
            reasons.append("Dedicated opportunity for female scholars")
        elif student_gender in ("male", "boy", "man"):
            gender_score = 0.0
            flags.append("Specifically reserved for female applicants")
        else:
            gender_score = 0.70
            flags.append("Female-only opportunity; gender not in profile")
    else:
        gender_score = 0.95

    # 7. Education level
    student_level = str(profile.get("education_level") or profile.get("class_level") or "").strip().lower()
    levels = _clean_str_list(scholarship.get("education_levels") or scholarship.get("study_levels"))

    if not levels or any(l in ("all", "any") for l in levels):
        edu_score = 0.95
    elif student_level:
        if any(l == student_level or l in student_level or student_level in l for l in levels):
            edu_score = 1.0
            reasons.append(f"Matches education level ({profile.get('education_level') or profile.get('class_level')})")
        else:
            edu_score = 0.35
            flags.append(f"Targeted at {', '.join(levels[:2])}")
    else:
        edu_score = 0.75

    # Composite AI Match calculation
    if gender_score == 0.0 or state_score == 0.0 or cat_score == 0.0 or (academic_score < 0.2 and (min_pct is not None or min_cgpa is not None)) or income_score < 0.2:
        match_score = int(round(min(course_score, academic_score, income_score, state_score, cat_score, gender_score) * 35.0))
    else:
        weighted = (
            course_score * 0.22 +
            academic_score * 0.20 +
            income_score * 0.18 +
            state_score * 0.15 +
            cat_score * 0.12 +
            gender_score * 0.08 +
            edu_score * 0.05
        )
        match_score = int(round(min(100.0, max(0.0, weighted * 100.0))))

    probability = round(match_score / 100.0, 4)

    if match_score >= 80:
        tier = "Top Match"
        prediction = "Likely eligible"
    elif match_score >= 65:
        tier = "Strong Match"
        prediction = "Likely eligible"
    elif match_score >= 50:
        tier = "Good Match"
        prediction = "Likely eligible"
    elif match_score >= 35:
        tier = "Moderate Match"
        prediction = "Needs verification"
    else:
        tier = "Low Match"
        prediction = "Unlikely eligible"

    return {
        "score": match_score,
        "match_score": match_score,
        "probability": probability,
        "match_tier": tier,
        "tier": tier,
        "prediction": prediction,
        "reasons": reasons[:4] if reasons else ["General criteria alignment"],
        "pending_verifications": flags,
    }


def predict(profile, scholarship):
    # Try using trained ML model if available
    ml_result = None
    if MODEL_PATH.exists():
        try:
            import joblib
            import sklearn
            from sklearn.exceptions import InconsistentVersionWarning
            import warnings
            mtime = MODEL_PATH.stat().st_mtime
            if _MODEL_CACHE["mtime"] != mtime:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", InconsistentVersionWarning)
                    _MODEL_CACHE["pipeline"] = joblib.load(MODEL_PATH)
                _MODEL_CACHE["mtime"] = mtime
            model = _MODEL_CACHE["pipeline"]
            X = make_features([profile], [scholarship])
            pred = bool(model.predict(X)[0])
            ml_result = {
                "available": True,
                "prediction": "Likely eligible" if pred else "Unlikely eligible",
                "notice": "Model output is an AI prediction, not an official decision.",
            }
            if hasattr(model, "predict_proba"):
                ml_result["probability"] = round(float(model.predict_proba(X)[0][1]), 4)
            metadata = model_status().get("metadata") or {}
            ml_result["explanation"] = {
                "model": metadata.get("model", "trained classifier"),
                "top_features": metadata.get("feature_importance", [])[:5],
            }
        except Exception:
            log.exception("Model artifact failed to load")

    ai_match = calculate_ai_match(profile, scholarship)
    if ml_result and ml_result.get("available"):
        ml_result["score"] = ai_match["match_score"]
        ml_result["tier"] = ai_match["match_tier"]
        ml_result["reasons"] = ai_match["reasons"]
        return ml_result

    return {
        "available": True,
        "prediction": ai_match["prediction"],
        "probability": ai_match["probability"],
        "score": ai_match["match_score"],
        "tier": ai_match["match_tier"],
        "reasons": ai_match["reasons"],
        "notice": "AI compatibility model prediction.",
    }


def make_features(profiles, scholarships):
    import pandas as pd

    rows = []
    for p, s in zip(profiles, scholarships):
        rows.append(
            {
                "course": p.get("course"),
                "state": p.get("state"),
                "category": p.get("category"),
                "cgpa": p.get("cgpa"),
                "percentage": p.get("percentage"),
                "annual_income": p.get("annual_income"),
                "gender": p.get("gender"),
                "year_of_study": p.get("year_of_study"),
                "scholarship_provider": s.get("provider"),
                "eligible_courses": "|".join(s.get("eligible_courses", []) or []),
                "eligible_states": "|".join(s.get("eligible_states", []) or []),
                "eligible_categories": "|".join(s.get("eligible_categories", []) or []),
                "minimum_cgpa": s.get("minimum_cgpa"),
                "minimum_percentage": s.get("minimum_percentage"),
                "maximum_income": s.get("maximum_income"),
            }
        )
    return pd.DataFrame(rows)


def train_model(
    csv_path, model_path=MODEL_PATH, metadata_path=BASE / "model_metadata.json"
):
    """Train only on real, consented labeled student-scholarship outcomes."""
    import joblib, pandas as pd, sklearn
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
    from sklearn.model_selection import train_test_split, GroupShuffleSplit
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
    from sklearn.calibration import CalibratedClassifierCV

    df = pd.read_csv(csv_path)
    if "label" not in df:
        raise ValueError("CSV is missing binary label column")
    sensitive = [
        c
        for c in df
        if re.search(r"(^|_)(id|name|email|phone|aadhaar|address)(_|$)", c, re.I)
    ]
    if sensitive:
        raise ValueError(
            f"Remove identifiers from training features: {', '.join(sensitive)}"
        )
    missing = set(FEATURE_SCHEMA) - set(df.columns)
    extra = set(df.columns) - set(FEATURE_SCHEMA) - {"label", "student_group"}
    if missing or extra:
        raise ValueError(
            f"Invalid schema. Missing: {sorted(missing)}; unexpected: {sorted(extra)}"
        )
    has_groups = "student_group" in df.columns
    columns = FEATURE_SCHEMA + ["label"] + (["student_group"] if has_groups else [])
    df = df[columns].copy()
    df["label"] = pd.to_numeric(df["label"], errors="coerce")
    df = df.dropna(subset=["label"])
    if not set(df["label"].unique()).issubset({0, 1}) or df["label"].nunique() < 2:
        raise ValueError("label must contain both binary outcomes 0 and 1")
    if df[FEATURE_SCHEMA].isna().all(axis=1).any():
        raise ValueError("Rows with all feature values missing are invalid")
    for column in (
        "cgpa",
        "percentage",
        "annual_income",
        "minimum_cgpa",
        "minimum_percentage",
        "maximum_income",
    ):
        original = df[column]
        numeric = pd.to_numeric(original, errors="coerce")
        if (original.notna() & numeric.isna()).any():
            raise ValueError(f"{column} contains a nonnumeric value")
        df[column] = numeric
    for column, low, high in (
        ("cgpa", 0, 10),
        ("minimum_cgpa", 0, 10),
        ("percentage", 0, 100),
        ("minimum_percentage", 0, 100),
        ("annual_income", 0, None),
        ("maximum_income", 0, None),
    ):
        values = df[column].dropna()
        if (values < low).any() or (high is not None and (values > high).any()):
            raise ValueError(f"{column} contains a value outside the valid range")
    if df.duplicated(subset=FEATURE_SCHEMA + ["label"]).any():
        raise ValueError(
            "Duplicate student–scholarship feature rows found; deduplicate before training"
        )
    y = df["label"].astype(int)
    if len(df) < 60 or y.value_counts().min() < 10:
        raise ValueError(
            "At least 60 valid rows and 10 per class are required for train/validation/test evaluation"
        )
    if has_groups:
        groups = df["student_group"].astype(str)
        for trainval_idx, test_idx in GroupShuffleSplit(
            n_splits=50, test_size=0.2, random_state=42
        ).split(df, y, groups):
            trainval, test = df.iloc[trainval_idx], df.iloc[test_idx]
            if trainval.label.nunique() == 2 and test.label.nunique() == 2:
                break
        else:
            raise ValueError(
                "Could not create group-disjoint train/test sets containing both classes"
            )
        trainval_groups = trainval["student_group"].astype(str)
        for train_idx, val_idx in GroupShuffleSplit(
            n_splits=50, test_size=0.1875, random_state=43
        ).split(trainval, trainval.label, trainval_groups):
            train, val = trainval.iloc[train_idx], trainval.iloc[val_idx]
            if train.label.nunique() == 2 and val.label.nunique() == 2:
                break
        else:
            raise ValueError(
                "Could not create group-disjoint train/validation sets containing both classes"
            )
    else:
        trainval, test = train_test_split(
            df, test_size=0.2, random_state=42, stratify=y
        )
        train, val = train_test_split(
            trainval,
            test_size=0.1875,
            random_state=43,
            stratify=trainval.label.astype(int),
        )
    Xtr, ytr = train[FEATURE_SCHEMA], train.label.astype(int)
    Xval, yval = val[FEATURE_SCHEMA], val.label.astype(int)
    Xte, yte = test[FEATURE_SCHEMA], test.label.astype(int)
    X = df[FEATURE_SCHEMA]
    cats = list(X.select_dtypes(include=["object", "category"]).columns)
    nums = [c for c in X.columns if c not in cats]
    pre = ColumnTransformer(
        [
            (
                "num",
                Pipeline(
                    [
                        ("impute", SimpleImputer(strategy="median")),
                        ("scale", StandardScaler()),
                    ]
                ),
                nums,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("impute", SimpleImputer(strategy="most_frequent")),
                        (
                            "encode",
                            OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                        ),
                    ]
                ),
                cats,
            ),
        ]
    )
    models = {
        "random_forest": RandomForestClassifier(
            n_estimators=300, class_weight="balanced", random_state=42
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(random_state=42),
    }
    outcomes = {}
    candidates = []
    for name, clf in models.items():
        pipe = Pipeline([("preprocess", pre), ("model", clf)])
        pipe.fit(Xtr, ytr)
        valpred = pipe.predict(Xval)
        validation = {
            "precision_recall_f1": classification_report(
                yval, valpred, output_dict=True, zero_division=0
            ),
            "confusion_matrix": confusion_matrix(yval, valpred).tolist(),
        }
        if hasattr(pipe, "predict_proba"):
            validation["roc_auc"] = float(
                roc_auc_score(yval, pipe.predict_proba(Xval)[:, 1])
            )
        outcomes[name] = {"validation": validation}
        candidates.append(
            (
                validation.get(
                    "roc_auc",
                    validation["precision_recall_f1"]["macro avg"]["f1-score"],
                ),
                name,
                clf,
            )
        )
    _, name, chosen = max(candidates, key=lambda z: z[0])
    base = Pipeline([("preprocess", pre), ("model", chosen)])
    final = CalibratedClassifierCV(estimator=base, method="sigmoid", cv=3)
    final.fit(pd.concat([Xtr, Xval]), pd.concat([ytr, yval]))
    pred = final.predict(Xte)
    heldout = {
        "precision_recall_f1": classification_report(
            yte, pred, output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(yte, pred).tolist(),
    }
    if hasattr(final, "predict_proba"):
        heldout["roc_auc"] = float(roc_auc_score(yte, final.predict_proba(Xte)[:, 1]))
    outcomes[name]["heldout_test"] = heldout
    fitted = final.calibrated_classifiers_[0].estimator
    model = fitted.named_steps["model"]
    feature_names = fitted.named_steps["preprocess"].get_feature_names_out().tolist()
    importances = getattr(model, "feature_importances_", None)
    top = (
        sorted(zip(feature_names, importances), key=lambda p: p[1], reverse=True)[:10]
        if importances is not None
        else []
    )
    joblib.dump(final, model_path)
    metadata = {
        "model": name,
        "model_version": 1,
        "sklearn_version": sklearn.__version__,
        "probability_calibrated": True,
        "probability_calibration": "sigmoid cross-validation on train+validation subset",
        "split_strategy": "group-disjoint by student_group"
        if has_groups
        else "stratified row split; provide student_group when students repeat",
        "dataset": "user-provided labeled CSV",
        "dataset_sha256": hashlib.sha256(Path(csv_path).read_bytes()).hexdigest(),
        "rows": len(df),
        "class_balance": {str(k): int(v) for k, v in y.value_counts().items()},
        "feature_schema": FEATURE_SCHEMA,
        "selection_metric": "validation ROC-AUC"
        if "roc_auc" in outcomes[name]["validation"]
        else "validation macro F1",
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "metrics": outcomes,
        "feature_importance": [{"feature": k, "importance": float(v)} for k, v in top],
    }
    Path(metadata_path).write_text(json.dumps(metadata, indent=2))
    if Path(metadata_path).resolve() == (BASE / "model_metadata.json").resolve():
        with Session() as db:
            db.add(ModelMetadata(metadata_json=metadata))
            db.commit()
    _MODEL_CACHE.update(mtime=None, pipeline=None)
    return {
        "selected_model": name,
        "rows": len(df),
        "metrics": outcomes,
        "dataset_sha256": metadata["dataset_sha256"],
    }
