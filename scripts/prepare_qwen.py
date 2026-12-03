"""Convert the full PEFT state dict from Project into a local Transformers snapshot."""

import json
from pathlib import Path

from safetensors import safe_open
from safetensors.torch import save_file


def merge_checkpoint(source: Path, destination: Path, adapter_config: Path) -> None:
    config = json.loads(adapter_config.read_text(encoding="utf-8"))
    rank = config["r"]
    if (
        config["peft_type"] != "LORA"
        or config.get("use_dora")
        or config.get("fan_in_fan_out")
        or config.get("rank_pattern")
        or config.get("alpha_pattern")
    ):
        raise ValueError("Unsupported LoRA configuration for this checkpoint")
    scale = config["lora_alpha"] / (rank**0.5 if config.get("use_rslora") else rank)
    merged = {}
    with safe_open(source, framework="pt", device="cpu") as weights:
        keys = set(weights.keys())
        consumed = set()
        for key in sorted(keys):
            if ".lora_" in key:
                continue
            output_key = key.removeprefix("base_model.model.").replace(".base_layer.", ".")
            tensor = weights.get_tensor(key)
            consumed.add(key)
            if key.endswith(".base_layer.weight"):
                prefix = key.removesuffix(".base_layer.weight")
                a_key = prefix + ".lora_A.default.weight"
                b_key = prefix + ".lora_B.default.weight"
                a, b = weights.get_tensor(a_key), weights.get_tensor(b_key)
                if a.shape[0] != rank or b.shape[1] != rank:
                    raise ValueError(f"Unexpected adapter rank: {prefix}")
                tensor = (tensor.float() + (b.float() @ a.float()) * scale).to(tensor.dtype)
                consumed.update((a_key, b_key))
            if output_key in merged:
                raise ValueError(f"Duplicate output tensor: {output_key}")
            merged[output_key] = tensor
        if consumed != keys:
            raise ValueError(f"Unused checkpoint tensors: {sorted(keys - consumed)}")
        save_file(merged, destination, metadata={"format": "pt"})


if __name__ == "__main__":
    import sys

    merge_checkpoint(*(Path(arg) for arg in sys.argv[1:]))
