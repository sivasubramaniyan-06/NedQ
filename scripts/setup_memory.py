"""Download only the pinned public MiniLM graph and tokenizer. Send no incidents."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from app.memory.embedding import FILES, MODEL, REVISION, MiniLM, model_path, valid_file
from huggingface_hub import hf_hub_url


def main() -> None:
    directory = model_path()
    directory.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        target = directory / Path(name).name
        if target.is_file() and valid_file(target, digest):
            continue
        url = hf_hub_url(
            MODEL, name, revision=REVISION, endpoint="https://huggingface.co"
        )
        with TemporaryDirectory(dir=directory) as tmp:
            candidate = Path(tmp) / target.name
            with urlopen(url, timeout=120) as response, candidate.open("wb") as output:
                while block := response.read(1024 * 1024):
                    output.write(block)
                    if output.tell() > 100_000_000:
                        raise ValueError("Unexpected model file size")
            if not valid_file(candidate, digest):
                raise ValueError(f"Unexpected hash for {name}")
            candidate.replace(target)
    model = MiniLM(directory)
    vector = model.encode("Late delivery records")
    print(
        f"{MODEL} at {REVISION}: local CPU inference returned {len(vector) // 4} values."
    )


if __name__ == "__main__":
    main()
