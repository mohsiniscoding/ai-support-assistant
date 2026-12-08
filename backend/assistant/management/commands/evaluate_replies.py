"""Run the evaluation cases through the real prompt, model and citation check.

Calls the configured AI provider, so with Gemini it costs money (a few cents
per run with a Flash model).

    uv run python manage.py evaluate_replies --repeats 2 --model gemini-3.8-flash
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.test.utils import override_settings

from assistant.evaluation.scoring import score
from assistant.llm import LLMError, get_provider
from assistant.services import checked_suggestion

CASES = Path(__file__).resolve().parents[2] / "evaluation" / "cases.json"
GUIDELINES = settings.BASE_DIR.parent / "example_guidelines"


class Command(BaseCommand):
    help = "Measure reply accuracy, speed and token use on the evaluation cases."

    def add_arguments(self, parser):
        parser.add_argument("--model", help="Override LLM_MODEL for this run.")
        parser.add_argument("--repeats", type=int, default=1)
        parser.add_argument("--workers", type=int, default=8)

    def handle(self, *args, model, repeats, workers, **options):
        overrides = {"LLM_MODEL": model} if model else {}
        with override_settings(**overrides):
            provider = get_provider()
            cases = json.loads(CASES.read_text()) * repeats
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results = list(
                    pool.map(lambda case: self.run_case(provider, case), cases)
                )

        self.stdout.write(
            f"Model: {getattr(provider, 'model', '?')}, {len(results)} runs"
        )
        totals: dict[str, list[int]] = {}
        for case, (checks, _result, error) in zip(cases, results, strict=True):
            for name, ok in checks.items():
                totals.setdefault(name, [0, 0])
                totals[name][0] += ok
                totals[name][1] += 1
            if not all(checks.values()):
                failed = [name for name, ok in checks.items() if not ok]
                self.stdout.write(
                    f"  FAIL {case['company']}: {case['message'][:55]!r} -> {error or ', '.join(failed)}"
                )
        passed = sum(all(checks.values()) for checks, _, _ in results)
        done = [result for _, result, _ in results if result]
        self.stdout.write(
            f"Fully correct: {passed}/{len(results)} ({passed * 100 // len(results)}%)"
        )
        for name, (ok, total) in totals.items():
            self.stdout.write(f"  {name}: {ok}/{total}")
        if done:
            fallback = sum(
                1 for r in done if r.model != getattr(provider, "model", r.model)
            )
            unverified = sum(1 for r in done if not r.verified)
            self.stdout.write(
                f"Answered by the fallback model: {fallback}; saved as unverified: {unverified}"
            )
            latencies = sorted(r.latency_ms for r in done)
            self.stdout.write(
                f"Median latency: {latencies[len(latencies) // 2]} ms; average tokens per reply: "
                f"{sum(r.input_tokens for r in done) // len(done)} in "
                f"({sum(r.cached_tokens for r in done) // len(done)} cached), "
                f"{sum(r.output_tokens for r in done) // len(done)} out"
            )

    def run_case(self, provider, case):
        # Test-only files (like policy_guidelines.txt) live next to the cases.
        local = CASES.parent / case["guidelines"]
        guidelines = (
            local if local.exists() else GUIDELINES / case["guidelines"]
        ).read_text()
        try:
            result, problems, totals = checked_suggestion(
                provider,
                case["company"],
                guidelines,
                [tuple(turn) for turn in case.get("history", [])],
                case["message"],
            )
        except LLMError as exc:
            return {"valid_response": False}, None, str(exc)
        for field, value in totals.items():  # count every attempt
            setattr(result, field, value)
        result.verified = not problems
        return score(case, result.suggestion, guidelines), result, None
