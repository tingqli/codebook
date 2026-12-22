"""IR dumps of the w4a8-flydsl kernels for `codebook.py access` (the book's access_layouts).

Compile-only for gfx1201 (nothing is launched): the kernel source at the book's commit and
FlyDSL 0.5.5 (the version of the report's image), with any ROCm PyTorch:

    git clone -q --depth 1 -b mxfp4-moe-report https://github.com/sammysun0711/rdna4-rocm-playbook /tmp/w4a8_src
    pip install -q --no-deps --target /tmp/flydsl055 flydsl==0.5.5
    PYTHONPATH=/tmp/flydsl055 python3 books/w4a8_moe_gfx1201/access_dumps.py /tmp/w4a8_src/scripts/w4a8-flydsl /tmp/w4a8_dumps
    python3 skills/codebook/scripts/codebook.py access --spec books/w4a8_moe_gfx1201/spec.json \
        --src-root /w4a8-flydsl/ $(for d in /tmp/w4a8_dumps/*/; do echo --dump $d; done)

The problem of the report (E 256, H 2048, I 256, top-8): W4A8MoE.__call__ runs for one M of each
kernel path (W4A8MoE.config), its run() replaced by flyc.compile(..., compile_only=True); each
kernel's dump goes to <out>/<path>_<kernel>.  The source directory is copied to /tmp/w4a8-flydsl
first, so that the dumps name it /w4a8-flydsl/ wherever it was checked out.
"""
import os
import shutil
import sys
import types

SRC, OUT = sys.argv[1], sys.argv[2]
shutil.rmtree("/tmp/w4a8-flydsl", ignore_errors=True)
shutil.copytree(SRC, "/tmp/w4a8-flydsl")
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(f"{OUT}/_new")
os.environ.update(FLYDSL_DUMP_IR="1", FLYDSL_DUMP_DIR=f"{OUT}/_new", FLYDSL_GPU_ARCH="gfx1201",
                  FLYDSL_RUNTIME_ENABLE_CACHE="0")
sys.path.insert(0, "/tmp/w4a8-flydsl")

# W4A8MoE.__call__ imports vLLM's moe_align_block_size (used only when the sort cannot run in
# the quant launch, which none of these paths takes)
for name in ("vllm", "vllm.model_executor", "vllm.model_executor.layers",
             "vllm.model_executor.layers.fused_moe",
             "vllm.model_executor.layers.fused_moe.moe_align_block_size"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["vllm.model_executor.layers.fused_moe.moe_align_block_size"].moe_align_block_size = None

import flydsl.compiler as flyc  # noqa: E402
import torch  # noqa: E402
import w4a8_moe_rdna4 as m  # noqa: E402

tag = ["?"]


def run(launcher, *args):
    flyc.compile(launcher, *args, compile_only=True)
    for d in os.listdir(f"{OUT}/_new"):
        kern = d.rsplit("_", 1)[0] if d.rsplit("_", 1)[-1].isdigit() else d
        os.replace(f"{OUT}/_new/{d}", f"{OUT}/{tag[0]}_{kern}")
        print(f"  {tag[0]}_{kern}", flush=True)


m.run = run
E, H, I, TOPK = 256, 2048, 256, 8
dev = "cuda"
w13 = torch.randint(0, 256, (E, 2 * I, H // 2), dtype=torch.uint8, device=dev)
s13 = torch.randint(119, 123, (E, 2 * I, H // 32), dtype=torch.uint8, device=dev)
w2 = torch.randint(0, 256, (E, H, I // 2), dtype=torch.uint8, device=dev)
s2 = torch.randint(119, 123, (E, H, I // 32), dtype=torch.uint8, device=dev)
PATHS = [  # (tag, M, slot_fp8, config override)
    ("fused", 1, False, None),                                     # compile_small_fused
    ("sk", 8, False, dict(small=True, KS=8, CWT=32)),              # gate_up_sk + down_tok
    ("bm16", 128, False, None),                                    # quant + gate_up + down
    ("bm16s8", 128, True, None),                                   # down SLOT8
    ("bm32", 2048, False, None),                                   # down_lds, 512 columns
    ("bm64", 4096, False, None),                                   # gate_up_lds + down_lds dbuf
    ("bm64s8", 4096, True, None),                                  # down_lds SLOT8, CW 32
]
for t, M, s8, cfg in PATHS:
    tag[0] = t
    print(f"{t}: M={M} {m.W4A8MoE.path_name(M, TOPK, s8) if cfg is None else cfg}", flush=True)
    moe = m.W4A8MoE(w13, s13, w2, s2, TOPK, slot_fp8=s8)
    if cfg is not None:
        moe.config = lambda M_, k_, s_=False, c=cfg: c
    x = torch.randn(M, H, dtype=torch.bfloat16, device=dev)
    ids = torch.rand(M, E, device=dev).topk(TOPK, -1).indices.to(torch.int32)
    tw = torch.softmax(torch.randn(M, TOPK, device=dev), -1)
    moe(x, tw, ids)
os.rmdir(f"{OUT}/_new")
