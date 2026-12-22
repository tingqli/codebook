<!-- 外部符号的中文说明：每节标题是 import 路径；第一段是悬浮提示，整节是点开后显示的译文。 -->

## argparse

标准库：命令行参数解析。

## argparse.ArgumentParser

命令行解析器。

## argparse.RawDescriptionHelpFormatter

--help 时原样保留 description 的排版（这里用模块 docstring）。

## collections

标准库：容器类型。

## collections.Counter

计数用的 dict：统计每类 ISA 指令的条数。

## flydsl

FlyDSL：AMD 的 Python GPU kernel DSL（MLIR，CuTe 风格的 layout 代数），本书用 0.5.5。

## flydsl.compiler

FlyDSL 的编译与 launch 入口（jit / kernel / compile）。

## flydsl.compiler.compile

编译一个 @flyc.jit 函数并返回 CompiledFunction；不带 compile_only 时同时执行这一次（run() 用它做第一次 launch）。

## flydsl.compiler.jit

host 侧 launcher 的装饰器：trace 函数体（里面调用 kernel(...).launch），按参数类型与常量缓存编译结果。

## flydsl.compiler.kernel

GPU kernel 的装饰器：函数体被 trace 成 gpu.func，Python 控制流按规则变成 scf.if / scf.for。

## flydsl.expr

FlyDSL 的表达式 API（数值类型、layout、copy / mma atom、原子、屏障…），书里写作 fx。

## flydsl.expr.AddressSpace

指针的地址空间（Global、Shared…）。

## flydsl.expr.AddressSpace.Global

全局（显存）地址空间。

## flydsl.expr.Array

LDS 结构里的定长数组字段：fx.Array[类型, 长度]。

## flydsl.expr.AtomicOrdering

原子操作与 fence 的内存序（LLVM 内存模型）。

## flydsl.expr.AtomicOrdering.AcqRel

acquire + release：到达计数用它，最后到达者能看到其它 WG 的写。

## flydsl.expr.AtomicOrdering.Acquire

acquire：自旋读与读之前的 fence。

## flydsl.expr.AtomicOrdering.Monotonic

无序的原子（只保证原子性）：LDS 名次、计数复位。

## flydsl.expr.AtomicOrdering.Release

release：写完数据后的 fence、done 计数。

## flydsl.expr.BFloat16

bf16 数值类型。

## flydsl.expr.Float32

fp32 数值类型；.maximumf / .minimumf / .shuffle_xor / .to(...) 都是它的方法。

## flydsl.expr.Float32.ir_type

f32 的 MLIR 类型。

## flydsl.expr.Float8E4M3FN

OCP FP8 E4M3FN（最大 448，gfx1201 的 FP8 WMMA 与 v_cvt_pk_fp8_f32 用它）。

## flydsl.expr.Int32

i32 数值类型（有符号；>> 是算术右移）。

## flydsl.expr.Int32.ir_type

i32 的 MLIR 类型（直接调 rocdl op 时给结果类型）。

## flydsl.expr.Int64

i64：拼全局地址时防止溢出。

## flydsl.expr.PointerType

指针类型（元素类型 + 地址空间 + 对齐），原子操作用 inttoptr 造的全局 i32 指针。

## flydsl.expr.PointerType.get

构造指针类型。

## flydsl.expr.SharedAllocator

LDS 分配器：allocate(Storage).peek() 得到结构体视图，字段的 .ptr 是 LDS 指针。

## flydsl.expr.Stream

launch 的 stream 句柄（默认 None = 当前 stream）。

## flydsl.expr.Uint32

无符号 i32：decode 里做逻辑右移（rotr 4）。

## flydsl.expr.UniversalCopy

通用 copy op（指定位宽），这里用于 LDS 读写。

## flydsl.expr.Vector

寄存器里的向量（值语义）：累加器、打包的 FP8 等。

## flydsl.expr.Vector.filled

常数填充的向量（累加器清零）。

## flydsl.expr.Vector.from_elements

由标量列表建向量。

## flydsl.expr.atomic_add

原子加，返回旧值；可指定 syncscope 与 ordering（LDS 名次、到达计数、自旋读用 +0）。

## flydsl.expr.block_idx

workgroup 号（block_idx.x）。

## flydsl.expr.block_idx.x

x 维的 workgroup 号。

## flydsl.expr.const_expr

标记编译期条件：if const_expr(...) 在 trace 时就选定分支，不生成 scf.if。

## flydsl.expr.copy

用 copy atom 在两个 tensor / view 之间拷贝（生成 buffer_load / ds_load 等）。

## flydsl.expr.fma

a·b + c（单次舍入）。

## flydsl.expr.gemm

用 mma atom 乘寄存器 tile；这里每次一条 WMMA。

## flydsl.expr.get_iter

tensor 的迭代器（指针）。

## flydsl.expr.gpu

GPU 原语（屏障、地址空间）。

## flydsl.expr.gpu.barrier

workgroup 屏障；address_spaces 参数可只约束 LDS。

## flydsl.expr.gpu.ir

MLIR 的 Python 绑定（这里只用 ArrayAttr）。

## flydsl.expr.gpu.ir.ArrayAttr

MLIR 数组属性。

## flydsl.expr.gpu.ir.ArrayAttr.get

建数组属性（屏障的地址空间列表）。

## flydsl.expr.gpu.lds_space

LDS（workgroup 共享）地址空间属性。

## flydsl.expr.inttoptr

整数地址 → 指针（原子计数的全局指针）。

## flydsl.expr.make_copy_atom

由 copy op 与元素类型建 copy atom。

## flydsl.expr.make_layout

shape + stride 的 layout（这里都是 n 个连续元素）。

## flydsl.expr.make_mma_atom

由 mma op 建 mma atom（WMMA 16×16×16 FP8）。

## flydsl.expr.make_rmem_tensor

寄存器 tensor（fragment），FlyDSL 会把它提升成 SSA 值。

## flydsl.expr.make_view

在指针上按 layout 建 view。

## flydsl.expr.math

MLIR math 方言的包装。

## flydsl.expr.math.as_ir_value

FlyDSL 值 → 原始 MLIR ir.Value（直接调 rocdl op 时用）。

## flydsl.expr.memory_fence

内存 fence（syncscope + ordering）：写 slot 行后 release，读之前 acquire。

## flydsl.expr.min

最小值（钳 chunk 号与下标）。

## flydsl.expr.ptrtoint

指针 → 整数地址。

## flydsl.expr.range_constexpr

Python 展开的循环：循环变量是 Python int，每次迭代的代码都生成出来。

## flydsl.expr.rocdl

ROCDL 方言：AMD GPU 的指令级操作（buffer、WMMA、perm、cvt、sched_barrier…）。

## flydsl.expr.rocdl.BufferCopy

buffer_load / buffer_store 的 copy atom（位宽 + cache policy；docstring 写的是 CDNA3 的 0/2，gfx12 上低 3 位是 temporal hint、bit 3–4 是 scope）。

## flydsl.expr.rocdl.SyncScope

原子与 fence 的范围。

## flydsl.expr.rocdl.SyncScope.Agent

agent：整个 GPU（跨 workgroup 的计数与 fence）。

## flydsl.expr.rocdl.SyncScope.Workgroup

workgroup 范围（LDS 原子）。

## flydsl.expr.rocdl.WMMA

按目标架构建 WMMA atom：gfx1201 上 (16, 16, 16, FP8, f32) 是 v_wmma_f32_16x16x16_fp8_fp8。

## flydsl.expr.rocdl.cvt_f32_fp8

v_cvt_f32_fp8：取一个 dword 里第 byte_sel 个 FP8 字节转 fp32。

## flydsl.expr.rocdl.cvt_pk_fp8_f32

v_cvt_pk_fp8_f32：两个 fp32 → 两个 FP8 字节，写进 old 的低 / 高半字（word_sel）。

## flydsl.expr.rocdl.exp2

v_exp_f32：2^x（硬件近似，silu_mul 用）。

## flydsl.expr.rocdl.make_buffer_tensor

全局 tensor → buffer resource（V#）支撑的 tensor，读写走 buffer 指令。

## flydsl.expr.rocdl.perm_b32

v_perm_b32：从两个 dword 的 8 个字节里按选择子挑 4 个。

## flydsl.expr.rocdl.rcp

v_rcp_f32：近似倒数（1 ulp）。

## flydsl.expr.rocdl.s_sleep

s_sleep：wave 休眠一会儿（自旋等待时让出）。

## flydsl.expr.rocdl.sched_barrier

调度屏障：mask 0 = 任何指令都不能跨过它（钉住读的位置、隔开 K 块）。

## flydsl.expr.struct

LDS 结构的装饰器（字段是 fx.Array）。

## flydsl.expr.thread_idx

线程号（thread_idx.x）。

## flydsl.expr.thread_idx.x

x 维的线程号（workgroup 内）。

## functools

标准库：函数工具。

## functools.cache

无界缓存：每组编译参数只 trace / 编译一次。

## glob

标准库：文件名通配。

## glob.glob

按通配找文件（dump 出来的 ISA）。

## importlib

标准库：import 机制。

## importlib.metadata

已安装包的元数据。

## importlib.metadata.version

已安装包的版本（基准输出 flydsl 版本）。

## json

标准库：JSON。

## json.dumps

对象 → JSON 字符串（基准的一行结果）。

## json.loads

JSON 字符串 → 对象。

## math

标准库：数学函数。

## math.ceil

向上取整。

## os

标准库：操作系统接口。

## os.environ

环境变量（FLYDSL_* 开关）。

## os.environ.get

读一个环境变量（CFGS）。

## os.makedirs

建目录。

## os.path

路径操作。

## os.path.abspath

绝对路径。

## os.path.basename

路径的最后一段。

## os.path.dirname

路径的目录部分。

## os.path.join

拼路径。

## re

标准库：正则表达式。

## re.findall

全部匹配（ISA 元数据）。

## re.match

从开头匹配（基本块标签）。

## shutil

标准库：文件操作。

## shutil.copy

拷文件。

## shutil.rmtree

删目录树。

## statistics

标准库：统计。

## statistics.mean

平均值（平均专家数）。

## statistics.median

中位数（计时结果）。

## subprocess

标准库：子进程。

## subprocess.run

跑一个子进程并收集输出（每个配置一个）。

## sys

标准库：解释器相关。

## sys.argv

命令行参数。

## sys.executable

当前 Python 解释器的路径。

## sys.path

模块搜索路径。

## sys.path.insert

把脚本目录放到搜索路径最前，import 同目录的 w4a8_moe_rdna4。

## time

标准库：时间。

## time.perf_counter

高精度计时（估一次 replay 的时间）。

## time.time

墙钟时间（第一次调用含编译的耗时）。

## torch

PyTorch（报告的镜像是 2.14 + ROCm 10.1；这里的提示取自 2.9.1 的源码）。

## torch.Generator

随机数生成器（固定种子）。

## torch.__version__

PyTorch 版本字符串。

## torch.arange

等差序列。

## torch.bfloat16

bf16 dtype。

## torch.bucketize

按边界分桶（E2M1 按中点取整）。

## torch.cuda

GPU（ROCm 上同名）接口。

## torch.cuda.CUDAGraph

CUDA / HIP graph 对象。

## torch.cuda.Event

GPU 事件（计时）。

## torch.cuda.Stream

GPU stream（dbuf 的 side2）。

## torch.cuda.current_stream

当前 stream。

## torch.cuda.empty_cache

释放 caching allocator 的空闲显存。

## torch.cuda.get_device_name

设备名。

## torch.cuda.graph

录制 graph 的上下文。

## torch.cuda.stream

临时切换当前 stream 的上下文。

## torch.cuda.synchronize

等设备上的全部工作完成。

## torch.empty

未初始化的张量。

## torch.empty_like

同形状的未初始化张量。

## torch.equal

两个张量完全相等。

## torch.exp2

2^x。

## torch.float32

fp32 dtype。

## torch.float64

fp64 dtype（算 2 的幂的行因子）。

## torch.float8_e4m3fn

OCP FP8 E4M3FN dtype。

## torch.floor

向下取整。

## torch.full_like

同形状的常数张量。

## torch.int16

int16 dtype。

## torch.int32

int32 dtype。

## torch.int64

int64 dtype。

## torch.isfinite

是否有限。

## torch.ldexp

x · 2^e（精确的 2 的幂）。

## torch.log2

以 2 为底的对数。

## torch.nn

神经网络模块。

## torch.nn.functional

函数式接口。

## torch.nn.functional.silu

SiLU：x · sigmoid(x)。

## torch.no_grad

关闭自动求导。

## torch.ones_like

同形状的全 1 张量。

## torch.rand

[0, 1) 均匀随机（top-k 路由）。

## torch.randint

随机整数。

## torch.randn

标准正态随机。

## torch.roll

循环移位（错开符号位）。

## torch.softmax

softmax（router 权重）。

## torch.stack

沿新维度堆叠（码拆成两个 nibble）。

## torch.tensor

由数据建张量。

## torch.uint8

uint8 dtype（MXFP4 的码与 E8M0）。

## torch.where

按条件取值。

## torch.zeros

全 0 张量。

## vllm

vLLM（报告镜像里 PR 72625 head 74269ba 的源码）。

## vllm.model_executor

vLLM 的模型执行部分。

## vllm.model_executor.layers

vLLM 的层实现。

## vllm.model_executor.layers.fused_moe

vLLM 的 fused MoE。

## vllm.model_executor.layers.fused_moe.moe_align_block_size

按 block_size 对齐路由的模块。

## vllm.model_executor.layers.fused_moe.moe_align_block_size.moe_align_block_size

vLLM 的路由对齐（两个 kernel）：sorted_ids / expert_ids / num_post。本书的排序产出同样的布局；排序放不进 quant 时才调用它，测试拿它对拍。
