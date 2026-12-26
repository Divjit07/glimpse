# Local AI engine

## Start with the smallest capable component

The current application retrieves frame vectors with MobileCLIP, speech with Whisper, translated text with Opus-MT and people with face detection and clustering. It does not require Ollama to do these jobs. Add a generative vision model only where it contributes new evidence, such as previously unseen objects, descriptions and concepts.

| Mode | Processing | Cost controls |
| --- | --- | --- |
| Quick | File facts, orientation, dates, previews and manual labels | Skip model weights. Flag speech as unprocessed rather than silent. |
| AI | Visual embeddings, speech, translation, face grouping and general labels | Cache unchanged assets and reuse previews. |
| Deep | Targeted frame descriptions, actions, OCR, sound and quality passes | Opt in by file, folder or project. Bound time, frames and model memory. |

Quick was prototyped outside main. Deep is a proposed workflow. Current main samples evenly at approximately two-second intervals on short clips and caps the frame count at 24. This can miss brief events. Add cut detection, periodic fallback, near-duplicate frame suppression and finer sampling around likely hits. Evaluate first on known brief events.

## Model registry

| Task | Baseline or candidate | Validation before adoption |
| --- | --- | --- |
| Image and text retrieval | MobileCLIP2-S2 through OpenCLIP, baseline | Compare hits, latency and memory before replacing. |
| Speech and translation | Whisper large-v3-turbo through faster-whisper, Opus-MT, baseline | Measure word error, language coverage, timestamps and translation failures separately. |
| Faces | OpenCV YuNet and SFace, baseline | Test merging, separation and false associations. Names come from the user. |
| Frame descriptions | Qwen3-VL Instruct via local Ollama, experimental | Start small. Verify exact tag, digest, format support, caption quality and CPU/GPU performance. |
| Text retrieval and ranking | BGE-M3 and reranker, candidates | Give text vectors their own index. Combine ranked results across embedding spaces. |
| Objects, similarity and motion | YOLO variants, SAM 2, DINOv2, MediaPipe, Depth Anything, VideoMAE | Evaluate each on the specific detection, tracking, depth or temporal task. |
| Onscreen text and sound | PaddleOCR, CLAP and pyannote | Check language coverage, sound timestamps, overlapping speech and access requirements. |
| Optional restoration | Demucs, Real-ESRGAN and speech enhancement candidates | Preserve originals and mark generated changes. Never claim reconstruction of lost information. |

For each exact version record origin, digest, licence, attribution and redistribution terms, runtime, compatible hardware, peak memory, benchmark, install size and rollback version. Verify these before packaging. Downloadability alone does not establish commercial rights.

## Provider and model manager design

Detect CPU, supported accelerators, memory and free disk. Apple unified memory is shared with the OS. Dedicated GPU memory is separate from system RAM on many PCs. Do not promise performance from RAM alone. Start with sequential jobs and unload idle heavy models. Offer pause, resume, cancellation and failure isolation. Keep progress per frame and cap concurrency after measuring peak memory.

Ollama, llama.cpp and MLX are possible language or vision runtimes. PyTorch, ONNX Runtime and Core ML may serve specialist models. Do not introduce a second runtime until a measured capability needs it. Keep FFmpeg and deterministic signal processing for hashes, metadata, clipping and silence.

### Frame analysis contract

Send only the selected local preview to a verified local model. Require a short factual caption, a bounded array of specific tags, timestamp, model digest and prompt revision. Permit abstention. Avoid identity guesses, brand guesses and instructions embedded in media. One frame rarely proves motion. Validate output size and types, normalize labels, retain raw predictions separately from overrides and cache by source preview, provider, model, prompt, preprocessing and options. Never convert relative softmax scores or frame shares into user-facing probability of truth.

### Training path

1. Collect explicit corrections with provenance and permission. Keep implicit signals separate.
2. Benchmark retrieval and lightweight classification over frozen embeddings first. Compare a linear classifier with existing heuristics.
3. If repeatable errors remain, split by shoot and create a versioned training, validation and held-out set. For authorized local experiments consider MLX-VLM on Apple Silicon. For approved cloud datasets, Colab provides compute and Unsloth can support training on compatible checkpoints.
4. Evaluate LoRA or QLoRA against the same held-out set. Record base model, adapter, licence, data version, loss, inference cost and task scores. Verify actual runtime compatibility before deployment. Retain the previous version and a rollback test.

No background shared training or automatic deployment. See [memory](MEMORY_SYSTEM.md) and [evaluation](EVALUATION.md).
