<!-- 外部符号的中文说明：每节标题是 import 路径；第一段是悬浮提示，整节是点开后显示的译文。 -->

## __future__

Python 的未来特性开关模块。

## __future__.annotations

推迟注解求值（PEP 563）：注解存成字符串，类型可以前向引用。

## aiter.jit

aiter 的 JIT 编译框架。

## aiter.jit.utils

JIT 工具子包（芯片信息、构建目标、LDS 容量）。

## aiter.jit.utils.chip_info

查询 GPU 架构、CU 数与 LDS 容量的工具模块。

## aiter.jit.utils.chip_info.get_cu_num_device

某个设备的 CU 数。

## aiter.jit.utils.chip_info.get_gfx_runtime

运行中 GPU 的实际架构名（不看 GPU_ARCHS 环境变量）。

## aiter.ops.flydsl.fmha_bwd_gfx942

gfx942 的 FlyDSL 注意力反向模块。

## aiter.ops.flydsl.fmha_bwd_gfx942.flash_attn_varlen_bwd_gfx942

gfx942 的 varlen 注意力反向：填 dq / dk / dv。

## aiter.ops.flydsl.kernels

FlyDSL kernel 构建器所在的包，本书的文件都在它下面。

## aiter.ops.flydsl.kernels.batch_prefill_gfx950

gfx950 的 batch prefill kernel 模块。

## aiter.ops.flydsl.kernels.batch_prefill_gfx950.build_batch_prefill

构建 gfx950 的 batch prefill kernel（线性或分页 KV）。

## aiter.ops.flydsl.kernels.flash_attn_func_fp8_gfx950

gfx950 的 FP8 flash attention 模块。

## aiter.ops.flydsl.kernels.flash_attn_func_fp8_gfx950._is_valid_softmax_scale

softmax_scale 是否为正的有限值。

## aiter.ops.flydsl.kernels.flash_attn_func_fp8_gfx950.flydsl_flash_attn_fp8_func

gfx950 FP8 flash attention 的入口。

## aiter.ops.flydsl.kernels.flash_attn_func_fp8_gfx950.flydsl_flash_attn_fp8_supported

gfx950 的 FP8 kernel 是否支持这组输入。

## aiter.ops.flydsl.kernels.fmha_gfx1201

gfx1201（RDNA4）的 flash attention kernel 包。

## aiter.ops.flydsl.kernels.fmha_gfx1250

gfx1250（MI455X）的 FMHA kernel 包。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a16w16_m32x8

gfx1250 的 BF16 / F16 prefill（m32x8）模块。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a16w16_m32x8.flash_attn_a16w16_m32x8_supported

gfx1250 BF16 / F16 prefill 是否支持这组输入。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a16w16_m32x8.flash_attn_batch_m32x8

gfx1250 BF16 / F16 prefill 的 batch（BSHD）入口。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a16w16_m32x8.flash_attn_paged_m32x8

gfx1250 BF16 / F16 prefill 的分页 KV 入口。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a16w16_m32x8.flash_attn_varlen_m32x8

gfx1250 BF16 / F16 prefill 的 varlen（THD）入口。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a8w8_m32x8

gfx1250 的 FP8 prefill（m32x8）模块。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a8w8_m32x8.TORCH_O_DTYPE

gfx1250 FP8 prefill 的输出 dtype。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a8w8_m32x8.flash_attn_a8w8_m32x8_supported

gfx1250 FP8 prefill 是否支持这组输入。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a8w8_m32x8.flash_attn_batch_a8w8_m32x8

gfx1250 FP8 prefill 的 batch（BSHD）入口。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a8w8_m32x8.flash_attn_paged_a8w8_m32x8

gfx1250 FP8 prefill 的分页 KV 入口。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_fwd_prefill_a8w8_m32x8.flash_attn_varlen_a8w8_m32x8

gfx1250 FP8 prefill 的 varlen（THD）入口。

## aiter.ops.flydsl.kernels.layout_utils

布局坐标的小工具（下标与坐标互换）。

## aiter.ops.flydsl.kernels.layout_utils.crd2idx

坐标 → 扁平下标；静态布局直接用整数算术。

## aiter.ops.flydsl.kernels.layout_utils.idx2crd

扁平下标 → 坐标；静态布局直接用整除与取模。

## aiter.ops.flydsl.kernels.tensor_shim

FlyDSL 张量 / buffer 视图与编译发射的兼容层（_run_compiled、ptr_buf_tensor 等）。

## aiter.ops.flydsl.kernels.tensor_shim._run_compiled

第一次调用 flyc.compile 编译并执行，之后走缓存的快速发射；键含 specialization_key。

## aiter.ops.flydsl.kernels.tensor_shim.buf_base_i64

取指针、张量或地址的 i64 基址，便于在其上缩窄描述符。

## aiter.ops.flydsl.kernels.tensor_shim.buf_copy_load

从 buffer 视图读一个向量单元，可带显式缓存策略。

## aiter.ops.flydsl.kernels.tensor_shim.buf_copy_store

向 buffer 视图写一个向量单元，可带显式缓存策略。

## aiter.ops.flydsl.kernels.tensor_shim.current_stream_arg

设备的当前流，包成 FlyDSL 的发射参数。

## aiter.ops.flydsl.kernels.tensor_shim.ptr_arg

把 torch 张量包成 fx.Pointer 发射参数。

## aiter.ops.flydsl.kernels.tensor_shim.ptr_buf_tensor

把指针包成 buffer 资源（V#）支撑的张量视图，可用 t[i] / fx.slice 索引。

## flydsl

FlyDSL：AMD 的 Python GPU kernel DSL（基于 MLIR，CuTe 风格的 layout 代数）。

## flydsl._mlir

FlyDSL 内置的 MLIR Python 绑定。

## flydsl._mlir._mlir_libs

MLIR 的原生扩展库。

## flydsl._mlir._mlir_libs._mlirDialectsFly

Fly 方言的原生绑定。

## flydsl._mlir._mlir_libs._mlirDialectsFly.set_llvm_option_bool

运行时设置一个 LLVM 布尔选项，返回旧值。

## flydsl._mlir.dialects

MLIR 方言的 Python 绑定集合。

## flydsl._mlir.dialects.arith

MLIR arith 方言（整数 / 浮点算术）。

## flydsl._mlir.dialects.arith.AddIOp

arith 方言的整数加法。

## flydsl._mlir.dialects.arith.ConstantOp

arith 方言的常量。

## flydsl._mlir.dialects.builtin

MLIR 的 builtin 方言。

## flydsl._mlir.dialects.builtin.UnrealizedConversionCastOp

类型转换的占位 cast：两种类型系统之间过渡时用，降级结束前要消掉。

## flydsl._mlir.dialects.fly

Fly 方言（FlyDSL 的布局与张量 op）。

## flydsl._mlir.dialects.fly.extract_aligned_pointer_as_index

取 memref 的对齐基址，类型为 index。

## flydsl._mlir.dialects.gpu

MLIR 的 gpu 方言。

## flydsl._mlir.dialects.gpu.AsyncTokenType

gpu 方言的 async token 类型（表示异步依赖）。

## flydsl._mlir.dialects.gpu.AsyncTokenType.get

取 async token 类型。

## flydsl._mlir.dialects.llvm

MLIR LLVM 方言（指针、inline asm、intrinsic 调用）。

## flydsl._mlir.dialects.llvm.GEPOp

LLVM 的 getelementptr：基址加偏移得新指针。

## flydsl._mlir.dialects.llvm.bitcast

LLVM 的按位重解释。

## flydsl._mlir.dialects.llvm.call_intrinsic

按名字调用 LLVM intrinsic（如 llvm.amdgcn.*）。

## flydsl._mlir.dialects.llvm.inline_asm

生成一条 inline asm（可声明有副作用，给出约束串）。

## flydsl._mlir.dialects.llvm.ptrtoint

LLVM 指针 → 整数。

## flydsl._mlir.dialects.rocdl

MLIR ROCDL 方言（AMD GPU 专用指令）。

## flydsl._mlir.dialects.rocdl.cvt_pk_fp8_f32

v_cvt_pk_fp8_f32：两个 f32 转成两个 FP8，写进一个 dword 的低半或高半（word_sel 选）。

## flydsl._mlir.extras

MLIR Python 绑定的扩展工具。

## flydsl._mlir.extras.types

常用 MLIR 类型的简写。

## flydsl._mlir.extras.types.f32

f32 类型。

## flydsl._mlir.extras.types.i32

i32 类型。

## flydsl._mlir.extras.types.i8

i8 类型。

## flydsl._mlir.ir

MLIR 核心 IR 的 Python 绑定（Type、Attribute、Value）。

## flydsl._mlir.ir.IndexType

MLIR 的 index 类型（与目标指针同宽的整数）。

## flydsl._mlir.ir.IntegerAttr

整数属性（编译期常量）。

## flydsl._mlir.ir.IntegerAttr.get

按类型与值构造整数属性。

## flydsl._mlir.ir.IntegerType

整数类型。

## flydsl._mlir.ir.IntegerType.get_signless

不带符号语义的 iN 类型。

## flydsl._mlir.ir.MemRefType

MLIR memref 类型。

## flydsl._mlir.ir.Type

MLIR 类型。

## flydsl._mlir.ir.Type.parse

从文本形式解析 MLIR 类型，如 !llvm.ptr<8>。

## flydsl._mlir.ir.Value

MLIR 的 SSA 值。

## flydsl._mlir.ir.VectorType

向量类型。

## flydsl._mlir.ir.VectorType.get

按形状与元素类型构造向量类型。

## flydsl.compiler

FlyDSL 编译器入口：jit、kernel 装饰器与指针参数构造。

## flydsl.compiler.compile

提前编译一个 JIT 函数，返回 CompiledFunction（之后发射不再 trace）。

## flydsl.compiler.jit

主机侧 launcher 函数的 JIT 装饰器：追踪后编译，调用即发射。

## flydsl.compiler.kernel

GPU kernel 函数的装饰器（可给已知 block 大小）。

## flydsl.expr

FlyDSL 的 kernel 表达式 API（数值类型、layout、拷贝 / MMA atom、指针）。

## flydsl.expr.AddressSpace

地址空间枚举（Global = 显存，Shared = LDS）。

## flydsl.expr.AddressSpace.Generic

通用（flat）地址空间。

## flydsl.expr.AddressSpace.Global

全局地址空间（HBM）。

## flydsl.expr.AddressSpace.Shared

共享地址空间（LDS）。

## flydsl.expr.Array

struct 字段用的定长数组类型 Array[T, n, align]（描述 LDS 布局）。

## flydsl.expr.BFloat16

bfloat16 数值类型。

## flydsl.expr.Boolean

1 位布尔数值类型。

## flydsl.expr.Float16

float16 数值类型。

## flydsl.expr.Float32

float32 数值类型。

## flydsl.expr.Float8E4M3FN

OCP FP8 E4M3 数值类型。

## flydsl.expr.Float8E4M3FNUZ

FNUZ 的 E4M3 类型（MI300 的 FP8）。

## flydsl.expr.Index

MLIR index 类型的数值包装（地址与循环计数）。

## flydsl.expr.Int16

int16 数值类型。

## flydsl.expr.Int32

int32 数值类型（标量或寄存器值）。

## flydsl.expr.Int64

int64 数值类型（64 位地址常用）。

## flydsl.expr.Int8

int8 数值类型。

## flydsl.expr.PointerType

FlyDSL 指针类型（元素类型、地址空间、对齐）。

## flydsl.expr.PointerType.get

构造指针类型：元素类型、地址空间、对齐。

## flydsl.expr.SharedAllocator

LDS 分配器：静态模式下每次 allocate 得到一个固定偏移的结构。

## flydsl.expr.Stream

kernel 发射用的异步队列句柄（None 为默认流）。

## flydsl.expr.Uint64

uint64 数值类型。

## flydsl.expr.Vector

线程私有的寄存器向量（vector<N x T>），可逐元素算术、bitcast 与转换。

## flydsl.expr.Vector.from_elements

由若干标量拼出寄存器向量。

## flydsl.expr.add_offset

把指针移动若干个元素。

## flydsl.expr.atomic_add

原子加，返回旧值。

## flydsl.expr.atomic_max

原子取最大值，返回旧值。

## flydsl.expr.atomic_or

原子按位或，返回旧值。

## flydsl.expr.block_idx

workgroup 在网格中的坐标（.x / .y / .z）。

## flydsl.expr.block_idx.x

workgroup 的 x 坐标。

## flydsl.expr.const_expr

标记编译期条件：if const_expr(x) 在追踪时求值，只生成一个分支。

## flydsl.expr.exp2

以 2 为底的指数（可带快速数学标志）。

## flydsl.expr.gemm

对寄存器 tile 做矩阵乘，静态展开 M / N / K，调用 MMA atom。

## flydsl.expr.get_iter

取 memref / 张量的迭代器（指针）。

## flydsl.expr.gpu

GPU 内建：线程 / block 索引、屏障、地址空间。

## flydsl.expr.gpu.barrier

workgroup 屏障（s_barrier，带 LDS 栅栏）。

## flydsl.expr.gpu.block_idx

workgroup 在 grid 中的编号。

## flydsl.expr.gpu.block_idx.x

x 维的 workgroup 编号。

## flydsl.expr.gpu.thread_idx

线程在 workgroup 中的编号。

## flydsl.expr.gpu.thread_idx.x

x 维的线程编号。

## flydsl.expr.inttoptr

把整数地址解释成指定类型的指针。

## flydsl.expr.make_layout

由 shape 与 stride 构造 layout（坐标 → 偏移）。

## flydsl.expr.make_mma_atom

由 MMA 操作类型构造 MMA atom。

## flydsl.expr.make_ptr

由基址与参数构造一个 fly 指针（例如 BufferDesc 地址空间的 V#）。

## flydsl.expr.make_rmem_tensor

在寄存器里建一个给定形状 / layout 与类型的张量。

## flydsl.expr.make_view

把迭代器（指针）和 layout 组合成张量视图。

## flydsl.expr.math

MLIR math 方言的薄封装（exp2、log、rsqrt …）。

## flydsl.expr.math.absf

浮点绝对值。

## flydsl.expr.math.fma

融合乘加 a·b + c（一次舍入）。

## flydsl.expr.maxnumf

浮点最大值，一侧为 NaN 时取另一侧（libm fmax）。

## flydsl.expr.meta

FlyDSL 的元编程工具（源码位置追踪等）。

## flydsl.expr.meta.dsl_loc_tracing

给原语生成的操作附上 Python 源码位置。

## flydsl.expr.ptr_load

经指针读一个标量或向量（默认元素类型）。

## flydsl.expr.ptr_store

经指针写一个值（类型须与指针元素类型一致）。

## flydsl.expr.range_constexpr

编译期展开的 range：循环在追踪时完全展开。

## flydsl.expr.recast_iter

把指针 / 迭代器重解释成另一元素类型（如 reinterpret_cast）。

## flydsl.expr.rocdl

ROCDL 扩展：AMD GPU 专用指令（WMMA、TDM、lane 操作、调度提示）。

## flydsl.expr.rocdl.RawPtrBufferLoadOp

以指针形式的 V# 做 buffer 读的 op。

## flydsl.expr.rocdl.TargetAddressSpace

AMDGPU 的目标地址空间编号。

## flydsl.expr.rocdl.TargetAddressSpace.BufferDesc

buffer 描述符地址空间（8）：指针本身就是 128 位的 V#。

## flydsl.expr.rocdl.WMMA

按架构构造 WMMA atom（给出 M / N / K 与 A / B / 累加类型）。

## flydsl.expr.rocdl.cvt_pk_fp8_f32

把两个 f32 转成 FP8，写进 old 的高或低半字。

## flydsl.expr.rocdl.dot4_f32_fp8_fp8_

v_dot4_f32_fp8_fp8：4 对 FP8 逐对相乘求和，再加到 f32 上。

## flydsl.expr.rocdl.make_buffer_rsrc

由基址、stride、num_records 与 flags 构造 buffer 资源（V#）。

## flydsl.expr.rocdl.raw_ptr_buffer_load

经 V# 的 buffer 读。

## flydsl.expr.rocdl.raw_ptr_buffer_store

经 V# 的 buffer 写。

## flydsl.expr.struct

定义复合类型的装饰器（字段按声明顺序排布，常用来描述一块 LDS 的布局）。

## flydsl.expr.thread_idx

线程在 workgroup 内的坐标（.x / .y / .z）。

## flydsl.expr.thread_idx.x

线程的 x 坐标。

## flydsl.expr.to_llvm_ptr

把 fly 指针变成 LLVM 指针（地址空间按目标映射）。

## flydsl.expr.typing

FlyDSL 的类型系统模块（数值类型、Vector、Constexpr、T）。

## flydsl.expr.typing.Stream

发射流的类型（JIT 参数）。

## flydsl.expr.typing.T

MLIR 类型构造器集合（T.i32、T.f32、T.vec(n, t) …）。

## flydsl.expr.typing.T.bf16

MLIR bf16 类型。

## flydsl.expr.typing.T.f16

MLIR f16 类型。

## flydsl.expr.typing.T.f32

MLIR f32 类型。

## flydsl.expr.typing.T.i32

MLIR i32 类型。

## flydsl.expr.typing.Vector

线程私有的寄存器向量（vector<N x T>），带 shape 与 dtype，可做逐元素算术、bitcast 与 to(dtype) 转换。

## flydsl.expr.typing.Vector.filled

构造一个所有元素同值的寄存器向量。

## flydsl.expr.typing.Vector.from_elements

由若干标量拼出寄存器向量。

## flydsl.expr.utils

FlyDSL 表达式工具子包。

## flydsl.expr.utils.arith

arith 相关的转换工具。

## flydsl.expr.utils.arith._to_raw

把 ArithValue / 数值类型转成裸 ir.Value。

## flydsl.runtime

FlyDSL 运行时：设备与 GPU 架构探测。

## flydsl.runtime.device

FlyDSL 运行时的设备工具模块。

## flydsl.runtime.device.get_rocm_arch

返回当前 ROCm GPU 架构名（小写，如 gfx1250）。

## flydsl.runtime.device.is_rdna_arch

是否 RDNA 架构（gfx10、gfx11、gfx120x）；gfx1250 虽是 wave32 但不算。

## functools

高阶函数与缓存工具模块。

## functools.cache

不限大小的记忆化缓存装饰器（编译产物、配置按参数缓存）。

## functools.lru_cache

带容量上限的 LRU 记忆化装饰器。

## functools.wraps

把被包装函数的名字与文档复制到包装器上。

## inspect

Python 运行时自省模块。

## inspect.Parameter

函数签名里的一个参数。

## inspect.Parameter.KEYWORD_ONLY

只能按关键字传的参数种类。

## inspect.signature

取一个可调用对象的签名。

## os

操作系统接口模块（这里只读环境变量）。

## os.environ

进程环境变量映射（AITER_* 开关在这里读）。

## os.getenv

读环境变量（不存在时返回默认值）。

## torch

PyTorch 张量库。

## torch.bfloat16

PyTorch 的 bfloat16 dtype。

## torch.cuda

PyTorch 的 GPU 设备与流接口（ROCm 下同名）。

## torch.cuda.Stream

CUDA / HIP 流。

## torch.cuda.current_device

当前设备号。

## torch.cuda.current_stream

返回当前设备上正在使用的流；kernel 在它上面发射。

## torch.cuda.device

切换当前 GPU 设备的上下文管理器。

## torch.cuda.get_device_properties

查询设备属性（CU 数、LDS 大小、gcnArchName 等）。

## torch.cuda.stream

把给定流设为当前流的上下文管理器。

## torch.empty

分配未初始化的张量。

## torch.empty_like

与给定张量同形的未初始化张量。

## torch.float16

PyTorch 的 float16 dtype。

## torch.float32

PyTorch 的 float32 dtype。

## torch.float8_e4m3fn

OCP 的 E4M3FN（最大 448）。

## torch.float8_e5m2

E5M2 格式的 FP8。

## torch.int32

PyTorch 的 int32 dtype。

## torch.is_tensor

判断对象是否为 torch.Tensor。

## torch.nn

PyTorch 的神经网络模块。

## torch.nn.functional

PyTorch 的函数式接口。

## torch.nn.functional.pad

按给定宽度补齐张量（默认补 0）。

## torch.uint8

PyTorch 的 uint8 dtype（FP4 / FP8 / E8M0 的原始字节常用它承载）。

## warnings

Python 的警告模块。
