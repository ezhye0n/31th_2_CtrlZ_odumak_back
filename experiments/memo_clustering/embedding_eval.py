"""임베딩 모델 평가 (TF-IDF baseline과 같은 기준으로 비교).

서비스에 바로 넣을 수 있도록 출력 차원이 768(`EMBEDDING_DIM`)인
sentence-transformers 모델만 비교한다.
임베딩은 L2 정규화해서 내적 = 코사인 유사도로 쓴다 (서비스의 pgvector cosine_distance와 동일).

실행 (repo 루트에서, requirements-ml.txt + torch 설치 필요):
    python experiments/memo_clustering/embedding_eval.py
    python experiments/memo_clustering/embedding_eval.py --models ko-sroberta --orders 1 \
        --data experiments/memo_clustering/data/memos_v0.csv
"""

import argparse
import json
from pathlib import Path

import numpy as np
from evaluate import (
    DEFAULT_DATA,
    _group_pairs,
    hardest_pairs,
    load_memos,
    pairwise_metrics,
    sweep_online,
    trivial_baselines,
)
from sklearn.metrics import roc_auc_score

RESULTS_DIR = Path(__file__).parent / "results"

# 이름: (모델 ID, 입력 접두사)
MODELS = {
    # 현재 서비스 기본값 (app/core/config.py EMBEDDING_MODEL_PATH)
    "ko-sroberta": ("jhgan/ko-sroberta-multitask", ""),
    "kr-sbert": ("snunlp/KR-SBERT-V40K-klueNLI-augSTS", ""),
    # e5 계열은 대칭 비교(문장 대 문장)에도 "query: " 접두사를 붙인다
    "e5-base": ("intfloat/multilingual-e5-base", "query: "),
}


def build_text(memo, with_quote: bool) -> str:
    text = f"{memo.quote} {memo.content}" if with_quote and memo.quote else memo.content
    return " ".join(text.split())


def author_split_auc(memos, X: np.ndarray) -> dict:
    """같은 작성자 쌍과 다른 작성자 쌍에서 따로 잰 AUC. 주제가 아니라 문체로 묶는지 확인용."""
    sim = X @ X.T
    out = {}
    for name, same in (("same_author", True), ("diff_author", False)):
        y, s = [], []
        for i, j in _group_pairs(memos):
            if (memos[i].author == memos[j].author) != same:
                continue
            y.append(int(memos[i].label == memos[j].label))
            s.append(sim[i, j])
        out[name] = round(float(roc_auc_score(y, s)), 4) if 0 < sum(y) < len(y) else None
    return out


def similarity_gap(memos, X: np.ndarray) -> dict:
    """같은 주제 쌍 / 다른 주제 쌍의 평균 유사도."""
    sim = X @ X.T
    pos, neg = [], []
    for i, j in _group_pairs(memos):
        (pos if memos[i].label == memos[j].label else neg).append(sim[i, j])
    return {
        "same_topic": round(float(np.mean(pos)), 4),
        "diff_topic": round(float(np.mean(neg)), 4),
    }


def run(data_path: Path, model_names: list[str], n_orders: int) -> dict:
    from sentence_transformers import SentenceTransformer

    memos = load_memos(data_path)
    results = {
        "data": data_path.name,
        "n_memos": len(memos),
        "n_orders": n_orders,
        "trivial": trivial_baselines(memos),
        "runs": {},
    }
    for name in model_names:
        model_id, prefix = MODELS[name]
        model = SentenceTransformer(model_id)
        for with_quote in (False, True):
            texts = [prefix + build_text(m, with_quote) for m in memos]
            X = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            best_online, sweep = sweep_online(memos, X, n_orders=n_orders)
            results["runs"][f"{name}{'+quote' if with_quote else ''}"] = {
                "model": model_id,
                "dim": int(X.shape[1]),
                "pairwise": pairwise_metrics(memos, X),
                "similarity_gap": similarity_gap(memos, X),
                "author_split_auc": author_split_auc(memos, X),
                "online_best": best_online,
                "online_sweep": sweep,
                "hardest_pairs": hardest_pairs(memos, X),
            }
    return results


def print_table(results: dict) -> None:
    print(f"\n데이터: {results['data']} ({results['n_memos']}개)\n")
    header = (
        f"{'config':<20}{'AUC':>7}{'AP':>7}{'F1':>7}{'F1 thr':>8}"
        f"{'ARI':>7}{'NMI':>7}{'thr':>7}{'#clu':>9}{'same':>7}{'diff':>7}"
    )
    print(header)
    print("-" * len(header))
    for name, r in results["runs"].items():
        p, o, g = r["pairwise"], r["online_best"], r["similarity_gap"]
        print(
            f"{name:<20}{p['roc_auc']:>7.3f}{p['avg_precision']:>7.3f}{p['best_f1']:>7.3f}"
            f"{p['best_f1_threshold']:>8.3f}{o['ari']:>7.3f}{o['nmi']:>7.3f}"
            f"{o['threshold']:>7.3f}{o['n_pred_clusters']:>6.1f}/{o['n_gold_clusters']}"
            f"{g['same_topic']:>7.3f}{g['diff_topic']:>7.3f}"
        )
    for name, t in results["trivial"].items():
        print(f"(참고) {name:<20}ARI {t['ari']:.3f}  NMI {t['nmi']:.3f}")
    print("\nsame/diff: 같은 주제 쌍 / 다른 주제 쌍의 평균 코사인 유사도")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--models", nargs="+", choices=list(MODELS), default=list(MODELS))
    parser.add_argument(
        "--orders", type=int, default=20, help="온라인 할당 무작위 순서 수 (1=파일 순서)"
    )
    parser.add_argument("--out", type=Path, help="기본: results/embedding_<데이터파일명>.json")
    args = parser.parse_args()

    out = args.out or RESULTS_DIR / f"embedding_{args.data.stem}.json"
    results = run(args.data, args.models, args.orders)
    print_table(results)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {out}")


if __name__ == "__main__":
    main()
