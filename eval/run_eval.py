import json
from collections import defaultdict
from pathlib import Path

from app.agents.router import route_conversation

LABELS = ["billing", "technical", "sales", "human"]


def run_evaluation():
    cases_path = Path(__file__).parent / "eval_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))

    total = len(cases)
    correct = 0
    confusion = defaultdict(lambda: defaultdict(int))
    failures = []

    for case in cases:
        decision = route_conversation(
            message=case["message"],
            conversation_history=case.get("history", [])
        )
        predicted = decision.target_agent
        expected = case["expected_agent"]

        confusion[expected][predicted] += 1
        if predicted == expected:
            correct += 1
        else:
            failures.append({
                "id": case["id"],
                "category": case["category"],
                "expected": expected,
                "predicted": predicted,
                "reason": decision.reason,
                "message": case["message"]
            })

    accuracy = (correct / total) * 100 if total else 0.0
    print(f"\n=== 20-Case Routing Evaluation ===")
    print(f"Overall Accuracy: {correct}/{total} ({accuracy:.1f}%)\n")

    print("Per-Class Precision & Recall:")
    for label in LABELS:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in LABELS if other != label)
        fn = sum(confusion[label][other] for other in LABELS if other != label)
        precision = (tp / (tp + fp)) * 100 if (tp + fp) else 0.0
        recall = (tp / (tp + fn)) * 100 if (tp + fn) else 0.0
        print(f"  {label:<10} Precision: {precision:5.1f}%  Recall: {recall:5.1f}%")

    print("\nConfusion Matrix (rows=expected, cols=predicted):")
    header = "            " + " ".join(f"{l:>9}" for l in LABELS)
    print(header)
    for exp in LABELS:
        row = f"  {exp:<10}" + " ".join(f"{confusion[exp][pred]:>9}" for pred in LABELS)
        print(row)

    if failures:
        print(f"\nFailures ({len(failures)}):")
        for f in failures:
            print(f"  - [{f['id']}] ({f['category']}): expected={f['expected']}, predicted={f['predicted']} | {f['message']}")
    else:
        print("\nAll 20 cases passed!")


if __name__ == "__main__":
    run_evaluation()
