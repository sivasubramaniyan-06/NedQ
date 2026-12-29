# Local Hugging Face setup

From the repository root, use the project environment with the backend already installed.

```sh
.venv-level2/bin/python -m pip install --only-binary=:all: -r backend/requirements-memory.txt
.venv-level2/bin/python scripts/setup_memory.py
.venv-level2/bin/python -m pip check
.venv-level2/bin/python -m pytest -q backend/tests/test_memory.py
```

The installer reads two public files from [the pinned MiniLM revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41). It verifies SHA-256 before replacing each file. No token or provider account is needed. The ignored directory `.data/memory-minilm` contains the 90,405,214 byte ONNX model and 466,247 byte tokenizer. Both files are checked before loading. The installer confirms CPU inference by checking the embedding dimension.

Restart the API after adding files or changing an environment setting. Check **Incident Memory** and rebuild to refresh entries that were created with another model version. An empty index is normal until an advisory receives human approval. The model loads once per process. The API does not fetch model files or send any incident data to Hugging Face.

* Set `NEDQ_MEMORY_MODEL_PATH` to an absolute directory for a different local cache. The directory must contain the same pinned files.
* Set `NEDQ_MEMORY_ENABLED=0` in the API process environment to disable retrieval and enrollment during evaluation.
* Missing optional packages, a failed hash check or an incompatible native runtime selects deterministic keyword mode. The dashboard reports this separately. Existing vectors need a rebuild for the active mode.
* An environment or container without the optional packages and model directory uses the fallback. Do not put the cache in a submission or Git history.

Verified locally on macOS arm64, Python 3.12.14, ONNX Runtime 1.22.1 CPU, NumPy 2.2.6, tokenizers 0.21.4 and huggingface-hub 0.34.4. Binary wheel installation and pip check passed. The local 384-component inference and persisted SQLite vector test passed. The inference test skips when model files or optional runtime packages are absent. The model is the Sentence Transformers ONNX export with explicit attention-mask mean pooling and L2 normalization. PyTorch and FAISS are unnecessary for this small exact scan.
