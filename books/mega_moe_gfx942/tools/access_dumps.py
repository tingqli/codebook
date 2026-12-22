"""IR dumps of mega_moe_gfx942's kernels for `codebook.py access` (the book's access_layouts).

Compile-only, no GPU: aiter's kernel sources at the book's commit, and FlyDSL 0.5.5 (the
version that commit pins), in the image the kernels run in:

    W=/tmp/cb-acc; mkdir -p $W/src && cp books/mega_moe_gfx942/access_dumps.py $W/
    git -C <aiter checkout> archive 4bd2c361e aiter/ops/flydsl/kernels | tar -x -C $W/src
    for d in aiter aiter/ops aiter/ops/flydsl; do touch $W/src/$d/__init__.py; done
    docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v $W:/w -w /w \
        rocm/sgl-dev:v0.5.22-rocm724-mi30x-20261021 \
        sh -c 'pip install -q --target /w/site055 --no-deps flydsl==0.5.5 && python3 access_dumps.py'
    python3 skills/codebook/scripts/codebook.py access --spec books/mega_moe_gfx942/spec.json \
        $(for k in small_m quant prep prep_hybrid plan plan_hybrid finish main hybrid; do echo --dump $W/dumps/$k; done)

One configuration: DeepSeek-V4.1-Flash EP4 on MI308X (H 5120, I 2304, top-6, 96 experts per
rank, at most 8192 tokens per rank; small_M for 512 tokens). The kernels' pointer arguments
are dummy integers.
"""
import inspect
import os
import sys
import time

sys.path[:0] = ["/w/site055", "/w/src"]
os.environ.update(FLYDSL_DUMP_IR="1", FLYDSL_DUMP_DIR="/w/dumps/_new", FLYDSL_GPU_ARCH="gfx942")

import flydsl.compiler as flyc  # noqa: E402
import flydsl.expr as fx  # noqa: E402
from aiter.ops.flydsl.kernels.mega_moe_gfx942 import comm, host, hybrid, main, small_m  # noqa: E402

H, I, TOPK, E_LOCAL, NPES, XCDS, CUS, MTPR = 5120, 2304, 6, 96, 4, 4, 80, 8192
BM = host.ExtendRuntime.block_m("main")
KEY = dict(H=H, I=I, topk=TOPK, e_local=E_LOCAL, token_shift=max((MTPR - 1).bit_length(), 1),
           producers=host.PRODUCERS, lag=host.LAG, xcds=XCDS, npes=NPES, swiglu_limit=0.0, wide=False,
           a1_token=False)
BUILDS = {
    "small_m": lambda: small_m.ep_mega_small_kernel(
        H=H, I=I, TOPK=TOPK, E_LOCAL=E_LOCAL, TMAX=512, NUM_CU=CUS, XCDS=XCDS, NPES=NPES,
        LIMIT=0.0, A1_TOKEN=False, **small_m.SMALL_KEY_CU80),
    "quant": lambda: comm.mega_quant_kernel(H=H, per_token=False),
    "prep": lambda: comm.compile_ep_prep(E_LOCAL, NPES, block_m=BM),
    "prep_hybrid": lambda: comm.compile_ep_prep(E_LOCAL, NPES, block_m=BM, tail_min=host.HYBRID_TAIL_MIN[CUS]),
    "plan": lambda: comm.compile_ep_plan(E_LOCAL, NPES, block_m=BM, wide=False),
    "plan_hybrid": lambda: comm.compile_ep_plan(E_LOCAL, NPES, block_m=BM, wide=False, tasks=True),
    "finish": lambda: comm.mega_finish_kernel(E_LOCAL=E_LOCAL, NPES=NPES),
    "main": lambda: main.build_kernel(**KEY),
    "hybrid": lambda: hybrid.build_kernel(**KEY),
}


def dummy(ann, i):
    if ann is fx.Stream:
        return fx.Stream(0)
    if ann is fx.Float32:
        return 1.0
    if ann is fx.Int32:
        return 1
    if ann is fx.Int64:
        return 0x10_0000_0000 * (i + 1)
    return flyc.from_c_void_p(fx.Uint8, 0x10_0000_0000 * (i + 1))  # fx.Pointer


for name in sys.argv[1:] or BUILDS:
    t0 = time.time()
    fn = BUILDS[name]()
    params = list(inspect.signature(fn.func).parameters.values())
    flyc.compile(fn, *[dummy(p.annotation, i) for i, p in enumerate(params)], compile_only=True)
    # each build's dump in dumps/<name>: FlyDSL names it by kernel, which the prep / plan variants share
    for d in os.listdir("/w/dumps/_new"):
        os.replace(os.path.join("/w/dumps/_new", d), f"/w/dumps/{name}")
    print(f"{name}: compiled in {time.time() - t0:.1f} s", flush=True)
