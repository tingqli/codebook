<!-- 外部符号的中文说明：每节标题是 import 路径；第一段是悬浮提示，整节是点开后显示的译文。 -->

## aiter

AITER：AMD 的 AI 算子库（本书源码所在的仓库）。

## aiter.jit

aiter 的 JIT 编译与构建支持。

## aiter.jit.utils

aiter JIT 的工具模块。

## aiter.jit.utils.chip_info

查询 GPU 芯片信息（架构名、CU 数等）的工具。

## aiter.jit.utils.chip_info.get_gfx_runtime

返回当前 GPU 的架构名（如 gfx942、gfx950），用来选择 kernel 变体。

## aiter.ops.flydsl.kernels.act

FlyDSL MoE kernel 共用的激活函数（gate/up 的 SiLU 等）。

## aiter.ops.flydsl.kernels.act.silu_clamped_mul_batch

带截断的 SwiGLU：先按 neg_clamp_limit（swiglu limit）截断 gate 与 up，再逐元素算 SiLU(gate)·up（一批元素）。

## aiter.ops.flydsl.kernels.act.silu_mul_batch

逐元素计算 SiLU(gate)·up = gate·sigmoid(gate)·up（一批元素）。

## aiter.ops.flydsl.kernels.buffer_ops

AMD buffer load/store 操作（移植进 aiter 的版本）。

## aiter.ops.flydsl.kernels.buffer_ops.buffer_load

AMD buffer load：用 buffer 资源描述符 + 元素偏移读显存（1/2/4 宽向量），硬件做越界检查（越界读得 0），可带 mask 与 cache 位。

## aiter.ops.flydsl.kernels.buffer_ops.buffer_store

AMD buffer store：用 buffer 资源描述符 + 元素偏移写显存，越界或 mask 为假的写被丢弃，可设 cache 位（如跨卡写的 sc/nt 位）。

## aiter.ops.flydsl.kernels.buffer_ops.create_buffer_resource_from_addr

由 i64 设备地址（和字节数）构造 buffer 资源描述符（V#，!llvm.ptr<8>）。

## aiter.ops.flydsl.kernels.buffer_ops.get_element_ptr

LLVM GEP：基址指针 + 字节偏移得到新指针。

## aiter.ops.flydsl.kernels.communication_ops_utils

通信 kernel 用的跨卡（P2P）原语：带可见范围的原子与 load/store、wave 广播、XCC 编号等。

## aiter.ops.flydsl.kernels.communication_ops_utils._device_trap

设备端 trap（s_trap 2，即 llvm.trap）：立即中止整个 dispatch，用于不可恢复的错误。

## aiter.ops.flydsl.kernels.communication_ops_utils.atomic_add_global_at

对 i64 地址上的 i32/i64 做 monotonic 原子加并返回旧值；syncscope 选可见范围（默认 one-as 即系统/跨卡，agent-one-as 为本卡）。

## aiter.ops.flydsl.kernels.communication_ops_utils.hw_xcc_id

读取当前 wave 所在的 XCC（die）编号（s_getreg HW_REG_XCC_ID），wave 内一致。

## aiter.ops.flydsl.kernels.communication_ops_utils.load_i32_global_agent

volatile、monotonic 的 i32 load，agent-one-as 可见范围：轮询本卡其它 CU 写入的计数或标志。

## aiter.ops.flydsl.kernels.communication_ops_utils.load_i32_global_system

volatile 的 i32 load，系统（跨卡）可见范围，可选 acquire：自旋等待其它卡写入的标志。

## aiter.ops.flydsl.kernels.communication_ops_utils.load_i64_global

从 i64 地址做普通（relaxed）的全局 i64 load。

## aiter.ops.flydsl.kernels.communication_ops_utils.store_i32_global_system_monotonic

系统（跨卡）可见的 monotonic i32 store：写其它卡会轮询的标志或计数。

## aiter.ops.flydsl.kernels.communication_ops_utils.wave_uniform_i32

v_readfirstlane_b32：把第一个活跃 lane 的 i32 广播给整个 wave（结果在 SGPR，编译器知道它 wave 内一致）。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common

MXFP4 GEMM 共用的指针、buffer 视图与 LDS 读写工具。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common._global_base_ptr1

把 fly.ptr 转成 addrspace(1) 的 !llvm.ptr（全局指针）。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common._global_i32_at

读取 i64 设备地址处 i32 数组的第 idx 个元素。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common._global_i32_buffer_tiles

把 i64 地址开始的 num_bytes 字节包装成 buffer 资源支持的 i32 张量，并按 tile_elems 个元素切块（logical_divide）。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common._global_i32_buffer_view

由全局指针张量构造 buffer 资源张量：其 load/store 走硬件越界检查。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common.global_typed_ptr

在原始 i64 设备地址上建类型化的全局 fx.Pointer；ptr[i] 按元素（不是字节）索引。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common.lds_typed_ptr

在 i32 LDS 基址上建类型化的 LDS（shared）fx.Pointer；按元素索引。

## aiter.ops.flydsl.kernels.mxfp4_gemm_common.lds_vec_load

从 LDS 基址的字节偏移处读一个向量或标量（ds_read）。

## aiter.ops.flydsl.kernels.tensor_shim

FlyDSL 与 torch 之间的适配：编译并启动 kernel、取 stream、把数值转成原始 IR 值。

## aiter.ops.flydsl.kernels.tensor_shim._run_compiled

第一次调用时用 flyc.compile 编译并执行 kernel，之后用缓存的 CompiledFunction 快速分发（绑定了 AOT 缓存时走 AOT）。

## aiter.ops.flydsl.kernels.tensor_shim._to_raw

把 ArithValue / Numeric（Int32、Boolean 等）转成原始 ir.Value，供底层 op 使用。

## aiter.ops.flydsl.kernels.tensor_shim.current_stream_arg

设备当前的 torch stream，作为 FlyDSL kernel launch 的 stream 参数。

## aiter.ops.flydsl.kernels.tensor_shim.torch_stream

把 None / torch stream / fx.Stream / 裸句柄统一转成 torch stream。

## contextlib

Python 标准库：with 语句的上下文管理工具。

## contextlib.nullcontext

什么也不做的上下文管理器（条件性地不需要 with 时的占位）。

## dataclasses

Python 标准库：数据类。

## dataclasses.KW_ONLY

dataclass 字段标记：其后的字段只能按关键字传参。

## dataclasses.dataclass

类装饰器：按字段注解自动生成 __init__、__repr__、__eq__ 等。

## dataclasses.replace

复制一个 dataclass 对象并替换指定字段。

## flydsl

FlyDSL：编写 AMD GPU kernel 的 Python DSL（layout 代数 + MLIR 后端）。

## flydsl._mlir

FlyDSL 自带的 MLIR Python 绑定。

## flydsl._mlir.dialects

MLIR 方言绑定（llvm、rocdl、gpu、arith 等）。

## flydsl._mlir.dialects.llvm

MLIR LLVM 方言的 op 构造器（load、inline_asm、inttoptr 等）。

## flydsl._mlir.dialects.llvm.LoadOp

llvm.load：从指针读内存，可标 atomic / volatile / nontemporal 与对齐。

## flydsl._mlir.dialects.llvm.call_intrinsic

按名字调用 LLVM intrinsic（如 llvm.amdgcn.*）。

## flydsl._mlir.dialects.llvm.extractvalue

从聚合值（struct / array）中取出指定位置的字段。

## flydsl._mlir.dialects.llvm.inline_asm

内联汇编（llvm.inline_asm）：直接嵌入 GPU ISA 指令。

## flydsl._mlir.dialects.llvm.inttoptr

整数 → 指针。

## flydsl._mlir.dialects.llvm.ptrtoint

指针 → 整数地址。

## flydsl._mlir.dialects.rocdl

MLIR ROCDL 方言的原始 op 构造器（AMDGPU intrinsics）。

## flydsl._mlir.dialects.rocdl.raw_ptr_buffer_store

rocdl.raw.ptr.buffer.store：以 buffer 资源 + offset / soffset 写显存，aux 为 cache 位。

## flydsl._mlir.ir

MLIR IR 核心类：Type、Value、Attribute、Context 等。

## flydsl._mlir.ir.IntegerAttr

MLIR 整数属性（编译期常量）。

## flydsl._mlir.ir.IntegerAttr.get

按类型与数值构造整数属性。

## flydsl._mlir.ir.Type

MLIR 类型。

## flydsl._mlir.ir.Type.parse

从文本形式解析 MLIR 类型，如 !llvm.ptr<8>。

## flydsl.compiler

FlyDSL 编译器入口（jit、kernel、compile 等），本书惯例 import 为 flyc。

## flydsl.compiler.from_c_void_p

由元素类型和 c_void_p / 整数地址构造指针 launch 参数（默认全局地址空间）。

## flydsl.compiler.jit

host 侧 launcher 的 JIT 装饰器：调用时 trace Python 代码、编译并启动 kernel。

## flydsl.compiler.kernel

GPU kernel 函数的装饰器（@flyc.kernel）。

## flydsl.expr

FlyDSL 表达式 API：kernel 内的数值类型、算术、gpu / rocdl 原语、layout 代数，本书惯例 import 为 fx。

## flydsl.expr.AddressSpace

fly 指针的地址空间枚举（Global 为全局显存）。

## flydsl.expr.AddressSpace.Global

全局显存地址空间（值 1）。

## flydsl.expr.Array

定长数组类型 Array[元素类型, 长度, 对齐]，用作 fx.struct 的字段（如 LDS 的字节数组）。

## flydsl.expr.BFloat16

DSL 数值类型 bf16；BFloat16(x) 把值转换为 bf16。

## flydsl.expr.Float32

DSL 数值类型 f32；Float32(x) 把 Python 数或 IR 值转换为 f32。

## flydsl.expr.Float8E4M3FNUZ

DSL 数值类型 fp8 e4m3fnuz（gfx942 MFMA 使用的 FP8 格式）。

## flydsl.expr.Int32

DSL 数值类型 i32（有符号）；Int32(x) 把 Python 数或 IR 值转换为 i32，可直接参与 + - * // % 与比较运算。

## flydsl.expr.Int32.ir_type

Int32 对应的 MLIR 类型（i32）。

## flydsl.expr.Int64

DSL 数值类型 i64（有符号），本书多用于地址；Int64(x) 转换或扩展为 i64。

## flydsl.expr.Pointer

FlyDSL 指针值类型（fly.ptr）。

## flydsl.expr.PointerType

fly 指针类型（元素类型 + 地址空间 + 对齐）。

## flydsl.expr.PointerType.get

构造 fly 指针类型：元素类型、地址空间（int 或目标相关属性）与对齐。

## flydsl.expr.SharedAllocator

LDS 分配器：allocate(T) 在 LDS 中放置结构体；static=False 时从单个动态 LDS 基址按编译期偏移分配。

## flydsl.expr.Stream

kernel launch 用的异步队列（stream）句柄。

## flydsl.expr.Uint32

DSL 数值类型 u32（无符号 32 位整数）。

## flydsl.expr.Uint64

DSL 数值类型 u64（无符号 64 位整数）。

## flydsl.expr.Uint8

DSL 数值类型 u8（无符号 8 位整数）。

## flydsl.expr.absf

浮点绝对值（math.absf）。

## flydsl.expr.atomic_add

原子加并返回旧值；syncscope 选可见范围（默认 system），ordering 默认 monotonic。

## flydsl.expr.block_idx

workgroup 编号（.x / .y / .z），相当于 CUDA 的 blockIdx。

## flydsl.expr.const_expr

编译期条件标记：if const_expr(c) 在 trace 时由 Python 求值，只生成选中的分支，不产生运行时分支。

## flydsl.expr.copy

按 copy atom 把 src 张量拷到 dst（可带谓词 pred），生成对应的 load / store。

## flydsl.expr.exp2

以 2 为底的指数 2^x（math.exp2）。

## flydsl.expr.fastmath

with 块：块内构建的浮点 op 都带上给定的 fastmath 标志。

## flydsl.expr.fma

融合乘加 a·b + c（math.fma）。

## flydsl.expr.gemm

寄存器 tile 的矩阵乘 d = a·b + c：按 MMA atom 完全展开 M / N / K，生成 MFMA 指令。

## flydsl.expr.get_iter

取张量的迭代器（底层指针）。

## flydsl.expr.gpu

GPU 内建量与工具：thread_idx / block_idx、barrier、shuffle、LDS 地址空间。

## flydsl.expr.gpu.barrier

workgroup 内所有线程同步（s_barrier）：全部线程到达后才继续。

## flydsl.expr.gpu.shuffle_idx

跨 lane 取值：每个 lane 读取第 lane 号 lane 的 value（ds_bpermute）。

## flydsl.expr.inttoptr

把整数地址解释为指定类型的指针。

## flydsl.expr.logical_divide

layout 代数：按 divisor 把 layout 分块（结果第一维为块内坐标，第二维为块号）。

## flydsl.expr.make_copy_atom

构造 copy atom：一次拷贝用的指令类型与元素类型（如 BufferCopy128b）。

## flydsl.expr.make_layout

由 shape 与 stride 组成 layout：逻辑坐标 → 内存偏移的映射。

## flydsl.expr.make_mma_atom

构造 MMA atom：一条 MFMA 指令的形状与类型。

## flydsl.expr.make_rmem_tensor

在寄存器中创建张量（给定 shape 或 layout 与 dtype；只给 shape 时按列主序）。

## flydsl.expr.make_view

用指针（迭代器）+ layout 构造张量视图。

## flydsl.expr.max

数值最大值（自动类型提升，可多个操作数）。

## flydsl.expr.maxnumf

浮点最大值，一方为 NaN 时返回另一方（libm fmax）。

## flydsl.expr.min

数值最小值（自动类型提升，可多个操作数）。

## flydsl.expr.minnumf

浮点最小值，一方为 NaN 时返回另一方（libm fmin）。

## flydsl.expr.ptrtoint

取指针底层的整数地址。

## flydsl.expr.range_constexpr

编译期展开的 range：循环在 Python trace 时展开，每次迭代生成一份 IR（循环变量是 Python int）。

## flydsl.expr.recast_iter

把指针 / 迭代器重解释为另一元素类型（类似 reinterpret_cast）。

## flydsl.expr.rocdl

ROCm / AMD GPU 专用操作：等待计数、MFMA、ballot / readlane、buffer 拷贝、调度控制等。

## flydsl.expr.rocdl.BufferCopy128b

128 位 buffer 拷贝 op（CDNA3 buffer load / store，可设 cache modifier），用于 make_copy_atom。

## flydsl.expr.rocdl.BufferCopy32b

32 位 buffer 拷贝 op（CDNA3 buffer load / store，可设 cache modifier），用于 make_copy_atom。

## flydsl.expr.rocdl.MFMA

构造 CDNA3 MFMA atom：MFMA(m, n, k, A/B 元素类型, 累加类型)，累加默认 f32。

## flydsl.expr.rocdl.ballot

ballot：把每个 lane 的谓词收集成位掩码（wave64 用 i64），结果整个 wave 一致。

## flydsl.expr.rocdl.cvt_pk_fp8_f32

v_cvt_pk_fp8_f32：两个 f32 转成 fp8，写入 old 的低或高 16 位（word_sel 选择），另一半保持不变。

## flydsl.expr.rocdl.get_buffer_rsrc

从 buffer 描述符指针中取出原始 ROCDL buffer 资源（!llvm.ptr<8>）。

## flydsl.expr.rocdl.make_buffer_ptr

由全局指针构造 buffer 资源指针：经它的访存走硬件越界检查。

## flydsl.expr.rocdl.make_buffer_tensor

由全局指针张量构造 buffer 资源张量：其 load / store 走硬件越界检查。

## flydsl.expr.rocdl.perm_b32

v_perm_b32：按选择子从两个 32 位值中挑字节拼成新值（llvm.amdgcn.perm）。

## flydsl.expr.rocdl.raw_ptr_buffer_load

raw buffer load：buffer 资源 + offset / soffset 读显存，aux 为 cache 位。

## flydsl.expr.rocdl.readlane

v_readlane：读取指定 lane 的值，结果 wave 内一致（在 SGPR）。

## flydsl.expr.rocdl.s_setprio

s_setprio：设置本 wave 的调度优先级。

## flydsl.expr.rocdl.s_sleep

s_sleep：让 wave 休眠约 64×n 个时钟，自旋等待时减少对内存系统的压力。

## flydsl.expr.rocdl.s_waitcnt

s_waitcnt：等待未完成的访存计数降到给定值；vmcnt 为显存读写，lgkmcnt 为 LDS / 标量 load / 消息。

## flydsl.expr.rocdl.sched_barrier

调度屏障：mask 指定编译器可以跨过此点调度的指令类型（0 表示都不可以）。

## flydsl.expr.slice

layout / 张量切片：coord 中为 None 的维保留，给定整数的维被固定并去掉。

## flydsl.expr.struct

结构体类型装饰器：@fx.struct 定义字段及其布局（如 LDS 中的数组），配合 SharedAllocator 使用。

## flydsl.expr.thread_idx

线程在 workgroup 内的编号（.x / .y / .z），相当于 CUDA 的 threadIdx。

## flydsl.expr.thread_idx.x

x 维编号（thread_idx.x / block_idx.x）：由 Tuple3D.__getattr__ 生成对应的 gpu id op，返回 Int32。

## flydsl.expr.typing

FlyDSL 类型：T（MLIR 类型构造器）、Vector、Tuple3D、Pointer 等。

## flydsl.expr.typing.T

MLIR 类型构造器：T.i32、T.i64、T.f32、T.bf16、T.i32x4、T.vec(n, t) 等。

## flydsl.expr.typing.T.bf16

MLIR bf16 类型。

## flydsl.expr.typing.T.f32

MLIR f32 类型。

## flydsl.expr.typing.T.i32

MLIR i32 类型。

## flydsl.expr.typing.T.i32x2

MLIR vector<2xi32> 类型。

## flydsl.expr.typing.T.i32x4

MLIR vector<4xi32> 类型（一次 16 字节访存）。

## flydsl.expr.typing.T.i64

MLIR i64 类型。

## flydsl.expr.typing.T.vec

构造 MLIR 向量类型 vector<n x t>。

## flydsl.expr.typing.Vector

线程私有的寄存器向量（vector<N x T>），带 shape 与 dtype，可做逐元素算术、bitcast 与 to(dtype) 转换。

## flydsl.expr.typing.Vector.filled

所有元素都为 fill_value 的向量。

## flydsl.expr.typing.Vector.from_elements

由标量列表组成向量。

## flydsl.expr.typing.Vector.make_type

给定 shape / dtype 的 MLIR vector 类型。

## functools

Python 标准库：函数工具（缓存、partial 等）。

## functools.cache

无上限的记忆化缓存装饰器（同样的参数只算一次）。

## functools.lru_cache

LRU 缓存装饰器（按参数缓存返回值）。

## importlib

Python 标准库：import 机制。

## importlib.import_module

按名字导入模块（运行时选择实现）。

## inspect

Python 标准库：运行时检查函数、类等对象。

## inspect.Parameter

函数签名中的一个参数。

## inspect.Parameter.POSITIONAL_OR_KEYWORD

参数种类：可按位置或关键字传入。

## inspect.Signature

函数签名对象（参数列表与返回注解）。

## inspect.signature

取得可调用对象的签名。

## mori

MORI：ROCm 的高性能通信库，本书用它的 shmem 对称内存。

## mori.shmem

MORI 的 OpenSHMEM 风格对称内存接口：各 rank 同址的对称堆、跨卡指针、全局 barrier。

## mori.shmem.mori_shmem_create_tensor

在 MORI 对称堆上分配 torch 张量（各 rank 同址，可被其它 rank P2P 访问）。

## mori.shmem.shmem_barrier_all

所有 PE（rank）的全局同步屏障。

## mori.shmem.shmem_ptr_p2p

本地对称内存地址 → 远端 PE 上对应位置的 P2P 可访问地址。

## os

Python 标准库：操作系统接口。

## os.environ

进程的环境变量（映射）。

## os.environ.get

读取环境变量，不存在时返回默认值。

## torch

PyTorch。

## torch.Tensor

PyTorch 张量类型。

## torch.bfloat16

torch 的 bfloat16 dtype。

## torch.cat

沿已有的维拼接一组张量。

## torch.cuda

torch 的 GPU 设备接口（ROCm 上即 HIP）。

## torch.cuda.current_device

当前选中的 GPU 编号。

## torch.cuda.get_device_properties

查询 GPU 属性（名称、CU 数、显存等）。

## torch.cuda.is_current_stream_capturing

当前 stream 是否正在捕获 CUDA graph。

## torch.cuda.stream

上下文管理器：with 块内使用给定的 stream。

## torch.cuda.synchronize

等待设备上所有 stream 的 kernel 完成。

## torch.device

torch 设备对象（如 cuda:0）。

## torch.distributed

torch 分布式通信（进程组、all_reduce 等）。

## torch.distributed.ReduceOp

集合通信的归约操作（SUM、MAX 等）。

## torch.distributed.ReduceOp.MAX

取最大值的归约。

## torch.distributed.all_reduce

对所有 rank 的张量做归约，结果写回每个 rank。

## torch.distributed.get_world_size

进程组中的进程数（rank 数）。

## torch.distributed.is_initialized

默认进程组是否已初始化。

## torch.empty

创建未初始化的张量。

## torch.float32

torch 的 float32 dtype。

## torch.float8_e4m3fnuz

torch 的 fp8 e4m3fnuz dtype（gfx942 的 FP8 格式）。

## torch.full

创建填满 fill_value 的张量。

## torch.int32

torch 的 int32 dtype。

## torch.int64

torch 的 int64 dtype。

## torch.stack

沿新的维堆叠一组张量。

## torch.tensor

由数据构造张量。

## torch.uint8

torch 的 uint8 dtype（本书用它存原始字节：fp8 / fp4 数据、对称堆）。

## torch.where

按条件逐元素在两个张量之间选择。

## torch.zeros

创建全零张量。

## types

Python 标准库：内置类型的名字。

## types.SimpleNamespace

简单的属性容器对象（obj.x = ...）。

## warnings

Python 标准库：警告。

## warnings.warn

发出一条警告。

## weakref

Python 标准库：弱引用。

## weakref.ref

创建对象的弱引用（不增加引用计数）。
