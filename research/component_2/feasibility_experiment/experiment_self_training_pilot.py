"""Exploratory historical two-fold comparison. No test scoring or annotation writes."""
import csv, hashlib, json, re, unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support
from scipy.sparse import vstack

OUT = Path(__file__).resolve().parent / "outputs"
B = OUT / "experiment_4g_xlmr_feasibility/colab_v1/bundle"
SEED = 20261214
THRESHOLD = 0.80
REQUEST = "EXPLICIT_CONTENT_REQUEST"


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def clean(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def inputs():
    checks = read(B / "checksums.json")
    for name in ("training.json", "references.json"):
        assert hashlib.sha256((B / name).read_bytes()).hexdigest() == checks[name]
    rows = read(B / "training.json")
    assert len(rows) == 351 and {r["validation_fold"] for r in rows} == {0, 1}
    blocked = rows + [r for group in read(B / "references.json").values() for r in group]
    videos = {r["video_group"] for r in blocked}
    keys = {r["text_key"] for r in blocked}
    ids = {r["row_id"] for r in blocked}
    for file in [*OUT.glob("calibration_*/batch.json"), OUT / "main_2000_v1/batch.json"]:
        for r in read(file):
            videos.add(digest("video|" + r["video_id"]))
            keys.add(digest(clean(r["raw_comment_text"]).casefold()))
            ids.add(digest("comment|" + r["comment_id"]))
    source = OUT / "experiment_3a/expanded_comments.csv"
    allowed = {"Dream Star", "Derana Little Star", "FM Derana", "Derana 60 Plus", "TV Derana"}
    pool = {}
    with source.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["dataset_role"] != "expanded_development_pool" or r["channel_name"] not in allowed:
                continue
            if digest("video|" + r["video_id"]) in videos or digest("comment|" + r["comment_id"]) in ids:
                continue
            t = clean(r["raw_comment_text"])
            key = digest(t.casefold())
            if t and key not in keys:
                pool.setdefault(key, t)
    assert pool
    return rows, list(pool.values())


def fit(X, y, weights=None):
    return LogisticRegression(C=10, max_iter=500, random_state=SEED).fit(X, y, sample_weight=weights)


def compare(rows, pool):
    truth, before, after, logs = [], [], [], []
    for fold in (0, 1):
        train = [r for r in rows if r["validation_fold"] != fold]
        val = [r for r in rows if r["validation_fold"] == fold]
        for field in ("video_group", "text_key", "cv_group", "row_id"):
            assert not {r[field] for r in train}.intersection(r[field] for r in val)
        vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), sublinear_tf=True)
        X = vec.fit_transform([r["text"] for r in train])
        U = vec.transform(pool)
        V = vec.transform([r["text"] for r in val])
        y = [r["label"] for r in train]
        truth.extend(r["label"] for r in val)
        model = fit(X, y)
        before.extend(model.predict(V))
        counts, used, rounds = Counter(y), {}, []
        for _ in range(2):
            scores = model.predict_proba(U)
            best = scores.max(axis=1)
            predicted = model.classes_[scores.argmax(axis=1)]
            added = Counter()
            for i in np.argsort(-best, kind="stable"):
                if best[i] < THRESHOLD:
                    break
                label = str(predicted[i])
                if i not in used and added[label] < counts[label]:
                    used[i] = label
                    added[label] += 1
            rounds.append(dict(added))
            if not added:
                break
            model = fit(vstack([X, U[list(used)]]), y + list(used.values()),
                        [1.] * len(y) + [.5] * len(used))
        after.extend(model.predict(V))
        logs.append(dict(validation_fold=fold, added_by_round=rounds, total=len(used)))
    def metrics(pred):
        p, r, f, n = precision_recall_fscore_support(truth, pred, labels=[REQUEST], zero_division=0)
        return dict(accuracy=accuracy_score(truth, pred), macro_f1=f1_score(truth, pred, average="macro"),
                    request_precision=p[0], request_recall=r[0], request_f1=f[0], request_support=int(n[0]))
    return dict(historical_rows=len(rows), pool=len(pool), threshold=THRESHOLD, folds=logs,
                baseline=metrics(before), self_training=metrics(after),
                changed_predictions=sum(a != b for a, b in zip(before, after)))


if __name__ == "__main__":
    print(json.dumps(compare(*inputs()), indent=2))
