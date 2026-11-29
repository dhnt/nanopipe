"""Single-process PyTorch device policy shared by future stage implementations."""
from __future__ import annotations


def resolve_device(requested: str):
    """CUDA is PyTorch's API for NVIDIA CUDA and AMD ROCm alike."""
    import torch

    if requested not in {"auto", "cpu", "cuda"}:
        raise ValueError("DEVICE must be auto, cpu or cuda")
    if requested == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA/ROCm device requested but unavailable")
    return torch.device("cuda" if requested != "cpu" and torch.cuda.is_available() else "cpu")


def compute_dtype(device):
    """Use bf16 only when the active CUDA/ROCm device reports support."""
    import torch

    return torch.bfloat16 if device.type == "cuda" and torch.cuda.is_bf16_supported() else torch.float32


def attention(query, key, value, **kwargs):
    """Portable attention path; no FlashAttention or fp8 dependency."""
    import torch.nn.functional as functional

    return functional.scaled_dot_product_attention(query, key, value, **kwargs)


def distributed_backend() -> str:
    """One-process training uses gloo when a process group is needed."""
    return "gloo"
