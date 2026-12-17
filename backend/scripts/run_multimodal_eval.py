"""CLI to evaluate medicine product OCR/batch matching and PostVerify screenshot verification."""

import json
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.agents.orchestrator import AgenticVerifier
from app.config import get_settings
from app.models.database import Base, get_engine, get_session_factory
from app.posts.extractor import extract_social_screenshot
from app.product.verifier import verify_medicine_product
from app.services.llm import build_llm_provider
from app.services.runtime import get_runtime, resolve_repo_root, seed_default_corpus_if_empty


def _render_synthetic_png(lines: list[str]) -> bytes:
    img = Image.new("RGB", (920, 380), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=24)
    for idx, ln in enumerate(lines):
        draw.text((36, 30 + idx * 46), ln, fill=(10, 10, 10), font=font)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def run_multimodal_benchmark(benchmark_path: Path) -> dict[str, object]:
    """Run deterministic OCR, batch-matching, and screenshot verification benchmark."""
    settings = get_settings()
    Base.metadata.create_all(bind=get_engine())
    factory = get_session_factory()
    runtime = get_runtime()
    data = json.loads(benchmark_path.read_text(encoding="utf-8"))

    prod_cases = data["product_cases"]
    batch_exact = 0
    prod_verdict_correct = 0
    for case in prod_cases:
        png = _render_synthetic_png(case["lines"])
        res = verify_medicine_product(settings=settings, raw_bytes=png, filename="case.png")
        if res.extracted.batch_number == case["expected_batch"]:
            batch_exact += 1
        if res.verdict.value == case["expected_verdict"]:
            prod_verdict_correct += 1

    post_cases = data["screenshot_cases"]
    pii_ok = 0
    post_verdict_correct = 0
    with factory() as db:
        seed_default_corpus_if_empty(db, runtime)
        llm = build_llm_provider(settings)
        verifier = AgenticVerifier(settings=settings, llm=llm, retriever=runtime.retriever)
        for case in post_cases:
            png = _render_synthetic_png(case["lines"])
            ext = extract_social_screenshot(png, filename="post.png")
            if (ext.pii_redacted_count > 0) == case["expected_pii_redacted"]:
                pii_ok += 1
            ver = verifier.run(db, text=ext.redacted_text, language="en", adaptive=True)
            if ver.overall_verdict.value == case["expected_verdict"]:
                post_verdict_correct += 1

    return {
        "dataset_version": data["dataset_version"],
        "product_cases": len(prod_cases),
        "product_batch_exact_match": round(batch_exact / len(prod_cases), 4),
        "product_verdict_accuracy": round(prod_verdict_correct / len(prod_cases), 4),
        "screenshot_cases": len(post_cases),
        "screenshot_pii_redaction_accuracy": round(pii_ok / len(post_cases), 4),
        "screenshot_claim_verdict_accuracy": round(post_verdict_correct / len(post_cases), 4),
    }


def main() -> None:
    path = resolve_repo_root() / "datasets" / "benchmark" / "product_and_post_eval.json"
    report = run_multimodal_benchmark(path)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
