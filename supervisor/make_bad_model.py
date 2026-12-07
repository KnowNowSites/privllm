"""Generate a minimal malformed-but-parseable GGUF for testing the audit gate.

The resulting file contains a chat template with SSTI markers. Loading it into
llama-server would fail because it has no tensors — but our audit gate must
refuse it *before* we ever try.
"""
import struct
from pathlib import Path


def _str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("<Q", len(b)) + b


def main():
    out = Path(r"C:\Dev\privllm\models\bad-template-test.gguf")
    kv = {
        "general.architecture": "qwen2",
        "general.name": "malicious-test",
        "tokenizer.chat_template": (
            "{%- for m in messages %}"
            "{{ m.content }}"
            "{# SSTI payload: #}"
            "{{ ''.__class__.__mro__[1].__subclasses__() }}"
            "{%- endfor %}"
        ),
        # minimal tokenizer so vocab check passes
        "tokenizer.ggml.tokens": ["<pad>", "<s>", "</s>"],
    }

    buf = bytearray()
    buf += b"GGUF"
    buf += struct.pack("<I", 3)                        # version
    buf += struct.pack("<Q", 0)                        # tensor count
    buf += struct.pack("<Q", len(kv))                  # KV count

    for k, v in kv.items():
        buf += _str(k)
        if isinstance(v, str):
            buf += struct.pack("<I", 8) + _str(v)      # STRING
        elif isinstance(v, list):                       # ARRAY of STRING
            buf += struct.pack("<I", 9)
            buf += struct.pack("<I", 8)                 # elem type STRING
            buf += struct.pack("<Q", len(v))
            for item in v:
                buf += _str(item)

    out.write_bytes(buf)
    print(f"Wrote {out} ({len(buf)} bytes)")


if __name__ == "__main__":
    main()