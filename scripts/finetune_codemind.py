"""Optional LoRA/QLoRA fine-tuning script for CodeMind's local model.

Requires GPU + optional training packages:
    pip install transformers datasets peft trl accelerate bitsandbytes

After training, merge & convert to GGUF (via llama.cpp convert_hf_to_gguf.py)
and register in Ollama:
    ollama create codemind-engineer -f scripts/Modelfile.codemind
"""

from __future__ import annotations

import argparse
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fine-tune a CodeMind LoRA adapter on local SFT JSONL.")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-Coder-1.5B-Instruct")
    parser.add_argument("--dataset", default="training/codemind_sft_train.jsonl")
    parser.add_argument("--output-dir", default="training/codemind-lora-out")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--lr", type=float, default=2e-4)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        import torch
        from datasets import load_dataset
        from peft import LoraConfig
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from trl import SFTConfig, SFTTrainer
    except ImportError as exc:
        raise SystemExit(
            "Optional training dependencies missing. Install them on a GPU machine or Colab:\n"
            "  pip install transformers datasets peft trl accelerate\n"
            f"Missing: {exc}"
        ) from exc

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        raise SystemExit(f"Dataset not found at {dataset_path}. Run scripts/generate_training_dataset.py first.")

    ds = load_dataset("json", data_files={"train": str(dataset_path)})["train"]
    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16
    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        torch_dtype=dtype if torch.cuda.is_available() else torch.float32,
        device_map="auto" if torch.cuda.is_available() else None,
        trust_remote_code=False,
    )

    lora_cfg = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )

    def format_chat(example: dict) -> dict[str, str]:
        text = tokenizer.apply_chat_template(example["messages"], tokenize=False, add_generation_prompt=False)
        return {"text": text}

    formatted = ds.map(format_chat, remove_columns=ds.column_names)
    sft_cfg = SFTConfig(
        output_dir=args.output_dir,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        learning_rate=args.lr,
        logging_steps=1,
        save_strategy="epoch",
        dataset_text_field="text",
        max_length=2048,
    )
    trainer = SFTTrainer(
        model=model,
        train_dataset=formatted,
        peft_config=lora_cfg,
        args=sft_cfg,
        processing_class=tokenizer,
    )
    trainer.train()
    trainer.save_model(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)
    print(f"Saved fine-tuned CodeMind LoRA adapter to {args.output_dir}")


if __name__ == "__main__":
    main()
