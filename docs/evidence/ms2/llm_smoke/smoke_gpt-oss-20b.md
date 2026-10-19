# LLM outcome baseline smoke test: `gpt-oss-20b` (development, format only)

Serving: Ollama 0.40.4 on Windows 11, RTX 5060 Laptop 8 GB; request model `gpt-oss:20b`; serving info {"details": {"context_length": 131072, "embedding_length": 2880, "families": ["gpt-oss"], "family": "gpt-oss", "format": "gguf", "parameter_size": "20.9B", "parent_model": "dhiltgen/gpt-oss:20b-llamacpp", "quantization_level": "MXFP4", "runner": "llamacpp"}, "model_digest": "f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe", "ollama_version": "0.40.4"}; prompt hash `7b49c881e174ee99`.

- Prompts: 20; valid JSON answers: 20; invalid: 0; missing: 0
- Final-channel marker found: 20 of 20
- Unit check (level within 0.5-2x of the guidance midpoint, growth within 25 points): 20 ok, 0 not ok
- Errors: none; median output tokens: 1094

Format and unit checks only. Realized values were not read or compared; no score exists (protocol section 5).
Not investment advice. A guidance miss is not an accusation of bad faith.
