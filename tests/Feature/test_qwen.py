
import json
import re
import time
from pathlib import Path

from llama_cpp import Llama


ROOT = Path(__file__).resolve().parent.parent

MODEL_PATH = (
    ROOT
    / "models"
    / "qwen"
    / "Qwen3-4B-Q4_K_M.gguf"
)


def ask_qwen(model, name, prompt):
    print("\n" + "=" * 60)
    print(name)
    print("=" * 60, flush=True)

    started = time.perf_counter()

    response = model.create_chat_completion(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are CLIPTORA's multilingual "
                    "video-processing assistant. "
                    "Follow instructions precisely. "
                    "Do not invent movie events or timestamps. "
                    "Return only the requested answer."
                ),
            },
            {
                "role": "user",
                "content": prompt + "\n/no_think",
            },
        ],
        temperature=0.1,
        max_tokens=500,
    )

    answer = (
        response["choices"][0]["message"]["content"]
        or ""
    )

    answer = re.sub(
        r"<think>.*?</think>",
        "",
        answer,
        flags=re.DOTALL,
    ).strip()

    elapsed = time.perf_counter() - started

    print(answer, flush=True)
    print(f"\nExecution time: {elapsed:.2f}s")

    return answer


def main():
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"Model not found: {MODEL_PATH}"
        )

    print("Loading Qwen3 4B...", flush=True)

    model = Llama(
        model_path=str(MODEL_PATH),
        n_ctx=4096,
        n_threads=4,
        n_batch=128,
        n_gpu_layers=0,
        verbose=False,
    )

    print("Model loaded successfully!")

    ask_qwen(
        model,
        "TEST 1 - ENGLISH TO ARABIC",
        (
            "Translate this movie dialogue into "
            "Modern Standard Arabic. "
            "Return only the translation:\n\n"
            "The detective discovered that his "
            "closest friend had betrayed him."
        ),
    )

    ask_qwen(
        model,
        "TEST 2 - ARABIC TASHKEEL",
        (
            "Add full Arabic diacritics without "
            "changing the words or their order. "
            "Return only the diacritized sentence:\n\n"
            "خرج الرجل من المنزل وذهب إلى المدينة "
            "بحثا عن أخيه"
        ),
    )

    highlights = ask_qwen(
        model,
        "TEST 3 - MOVIE HIGHLIGHTS JSON",
        (
            "Analyze the following movie dialogue. "
            "Identify the most important dramatic moment. "
            "Return only valid JSON with 'summary' "
            "and 'highlights'. Each highlight must "
            "contain 'start', 'end', and 'reason'. "
            "Do not invent timestamps.\n\n"
            "[12.0 - 17.0] I trusted you all my life.\n"
            "[17.0 - 21.0] I had no choice.\n"
            "[21.0 - 28.0] You gave them my location!\n"
            "[28.0 - 34.0] They threatened my family."
        ),
    )

    print("\nJSON VALIDATION")

    try:
        parsed = json.loads(highlights)
        print("VALID JSON")
        print(
            json.dumps(
                parsed,
                ensure_ascii=False,
                indent=2,
            )
        )
    except json.JSONDecodeError as exc:
        print(f"INVALID JSON: {exc}")

    print("\nALL TESTS FINISHED")


if __name__ == "__main__":
    main()
