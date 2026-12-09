"""Compare generated word times with independently annotated word times."""
import argparse
import json
import math
from statistics import mean

from sync_check import read_words


def evaluate(generated, reference, tolerance_ms=150):
    if not math.isfinite(tolerance_ms) or tolerance_ms < 0:
        raise ValueError("Tolerance must be finite and nonnegative.")
    if not generated or not reference:
        raise ValueError("Both word lists must be nonempty.")
    report = {"tolerance_ms": tolerance_ms, "generated_word_count": len(generated),
              "reference_word_count": len(reference), "issues": [], "words": []}
    # Do not silently match repeated words or assign guessed boundaries.
    if [w[2] for w in generated] != [w[2] for w in reference]:
        report["status"] = "TEXT_MISMATCH"
        report["issues"].append("Normalized word sequences differ; correct the annotation or transcription before comparing timing.")
        return report
    errors = []
    for index, (actual, expected) in enumerate(zip(generated, reference), 1):
        start = round((actual[0] - expected[0]) * 1000, 3)
        end = round((actual[1] - expected[1]) * 1000, 3)
        errors.extend([abs(start), abs(end)])
        report["words"].append({"index": index, "word": actual[2],
                                "start_error_ms": start, "end_error_ms": end,
                                "pass": max(abs(start), abs(end)) <= tolerance_ms})
    failed = sum(not w["pass"] for w in report["words"])
    report.update({"status": "PASS_AGAINST_REFERENCE" if failed == 0 else "FAIL",
                   "failed_words": failed, "mean_absolute_boundary_error_ms": round(mean(errors), 3),
                   "max_absolute_boundary_error_ms": max(errors),
                   "within_tolerance_word_percent": round(100 * (len(generated) - failed) / len(generated), 3),
                   "reference_provenance_verified": False})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generated", required=True)
    parser.add_argument("--reference", required=True, help="Independently annotated word,start,end CSV")
    parser.add_argument("--tolerance-ms", type=float, default=150)
    args = parser.parse_args()
    try:
        report = evaluate(read_words(args.generated), read_words(args.reference), args.tolerance_ms)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["status"] == "PASS_AGAINST_REFERENCE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
