# LLM outcome baseline smoke test: `gpt-oss-20b` (development, format only)

Serving: Ollama 0.40.4 on Windows 11, RTX 5060 Laptop 8 GB; request model `gpt-oss:20b`; serving info {"details": {"context_length": 131072, "embedding_length": 2880, "families": ["gpt-oss"], "family": "gpt-oss", "format": "gguf", "parameter_size": "20.9B", "parent_model": "dhiltgen/gpt-oss:20b-llamacpp", "quantization_level": "MXFP4", "runner": "llamacpp"}, "model_digest": "f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe", "ollama_version": "0.40.4"}; prompt hash `8a4fe597b49b5c61`.

- Prompts: 3; valid JSON answers: 2; invalid: 1; missing: 0
- Final-channel marker found: 2 of 3
- Unit check (level within 0.5-2x of the guidance midpoint, growth within 25 points): 2 ok, 0 not ok
- Errors: no JSON object; median output tokens: 396

Format and unit checks only. Realized values were not read or compared; no score exists (protocol section 5).
Not investment advice. A guidance miss is not an accusation of bad faith.
