<!-- 外部符号的中文说明：每节标题是 import 路径；第一段是悬浮提示，整节是点开后显示的译文。 -->

## __future__

Python 的前向兼容开关模块。

## __future__.annotations

推迟求值所有类型注解（PEP 563）：注解只作为字符串保存，运行时不再解析。

## argparse

标准库的命令行参数解析模块。

## argparse.ArgumentParser

命令行解析器：声明参数后 parse_args() 得到结果对象。

## argparse.RawDescriptionHelpFormatter

帮助文本格式器：保留 description / epilog 里原样的换行与缩进。

## b12x

b12x：消费级 Blackwell（SM120/SM121）的 kernel 库。

## b12x._lib

b12x 的共享运行时。

## b12x._lib.compile_plan

按真实缓存键规划编译（不实际编译）。

## b12x._lib.compile_plan.attach_programs

把精确的编译键挂到主机侧 launcher 闭包或编译计划上。

## b12x._lib.compile_plan.load_programs

在热身或 graph 捕获前显式加载可执行依赖。

## b12x._lib.compile_pool

在固定设备的子进程里并行编译。

## b12x._lib.compile_pool.CompileJob

可导入的编译元数据工厂（按名字引用编译函数）。

## b12x._lib.compile_pool.CompileJob.create

由“模块:函数”名与参数创建编译任务。

## b12x._lib.compiler

b12x 的 CuTe DSL 编译封装。

## b12x._lib.compiler.KernelCompileSpec

一个 kernel 的编译规格（kernel 名、版本、键）。

## b12x._lib.compiler.KernelCompileSpec.from_key

由 kernel 名、版本与键构造编译规格。

## b12x._lib.compiler.compile

编译一个 CuTe DSL 入口函数并缓存结果。

## b12x._lib.gating

能力门控。

## b12x._lib.gating.is_b12x

目标设备是否为消费级 Blackwell（SM120/SM121）。

## b12x._lib.intrinsics

b12x 共用的内联 PTX 原语。

## b12x._lib.intrinsics.ld_global_v4_u32

一次 16 B 读（ld.global.v4.u32，弱序普通 load）；对端地址时就是一次 PCIe MRd。

## b12x._lib.intrinsics.st_global_v4_f32

一次 16 B 写 4 个 FP32（st.global.v4.f32）。

## b12x._lib.intrinsics.st_global_v4_u32

一次 16 B 写（st.global.v4.u32）；对端地址时就是一次 posted 写。

## b12x._lib.intrinsics.u32_as_f32

把 32 位整数按位重解释为 FP32（mov.b32，不做数值转换）。

## b12x._lib.program_cache

按参数记忆化的程序缓存。

## b12x._lib.program_cache.program_cache

按参数缓存编译结果的装饰器。

## b12x._lib.runtime_control

运行期控制开关。

## b12x._lib.runtime_control.raise_if_kernel_resolution_frozen

kernel 解析已冻结（如 graph 捕获期间）时还要新编译就报错。

## b12x._lib.scratch

调用方拥有的暂存缓冲规划。

## b12x._lib.scratch.ScratchBufferSpec

一块暂存缓冲的规格（名字、字节数、设备）。

## b12x._lib.scratch.scratch_buffer_spec

构造暂存缓冲规格。

## b12x._lib.scratch.scratch_tensor

从调用方给的暂存缓冲里切出张量。

## b12x._lib.scratch_layout

暂存缓冲的字节布局工具。

## b12x._lib.scratch_layout.SCRATCH_ALIGN_BYTES

暂存缓冲内各段的对齐字节数。

## b12x._lib.scratch_layout.align_up

向上对齐到 alignment 的整数倍。

## b12x._lib.scratch_layout.materialize_scratch_view

在暂存缓冲的某个偏移处取给定形状与类型的视图。

## b12x._lib.utils

b12x 工具函数。

## b12x._lib.utils.current_cuda_stream

把 torch 当前流转成 CUDA 驱动的 CUstream 句柄。

## b12x._lib.utils.make_ptr

由整数地址构造 CuTe 指针（指定元素类型、地址空间与对齐）。

## b12x.comm

b12x 的通信算子。

## b12x.comm.pcie

无 NVLink 的 SM12x 多卡机上的 PCIe 集合通信。

## b12x.comm.pcie.AllReduce

公开名 AllReduce：即本书的 PCIeAllReduce（按 world size 选 one-shot 或分层）。

## b12x.comm.pcie.DmaAllReduce

拷贝引擎驱动的环形 AllReduce（prefill 尺寸），未收入本书。

## b12x.comm.pcie.PCIeTwoShotBF16

TP4 的 BF16 two-shot AllReduce（单次舍入），镜像里关闭。

## b12x.comm.pcie._dma_preparation

DMA AllReduce 的准备期。

## b12x.comm.pcie._dma_preparation.plan

声明 DMA 通道上的一次调用（不建资源）。

## b12x.comm.pcie._dma_preparation.prepared_call

用真实输入输出构造热身调用。

## b12x.comm.pcie._dma_preparation.query_from_metadata

由形状元数据构造 DMA 调用的查询。

## b12x.comm.pcie._owner_preparation

固定资源所有者的准备期。

## b12x.comm.pcie._owner_preparation.prepared_call

构造调用已物化运行时的热身调用。

## b12x.comm.pcie._preparation

PCIe 运行时的统一声明入口。

## b12x.comm.pcie._preparation.plan

按查询的 surface 分派到 one-shot / two-shot / DMA 的 plan。

## b12x.comm.pcie._preparation.query_from_runtime

由已建好的运行时与调用参数构造查询。

## b12x.comm.pcie._tuning

PCIe 通信的查询与配置声明。

## b12x.comm.pcie._tuning.PcieConfig

PCIe 后端的可调配置。

## b12x.comm.pcie._tuning.PcieQuery

一次 PCIe 集合通信调用的不可变查询（形状、传输、几何等），也是编译缓存键。

## b12x.comm.pcie._tuning.TUNING

PCIe 通信的固定调优合同（查询编码、校验、版本）。

## b12x.comm.pcie._tuning.TUNING.encode_query

把查询编码成可序列化的键（编译任务的参数）。

## b12x.comm.pcie._twoshot_preparation

two-shot 的准备期。

## b12x.comm.pcie._twoshot_preparation.plan

声明一次 two-shot 调用。

## b12x.comm.pcie._twoshot_preparation.prepared_call

用真实缓冲构造热身调用。

## b12x.comm.pcie._twoshot_preparation.query_from_metadata

由形状元数据构造 two-shot 查询。

## b12x.comm.pcie.is_supported

SM120/SM121 且至少两张可见 GPU 时为真。

## b12x.comm.pcie.pcie_dcp_a2a

DCP 注意力的 PCIe 交换（未收入本书）。

## b12x.comm.pcie.pcie_dcp_a2a.PCIeDCPA2A

DCP 注意力集合通信的一个有序 IPC 通道。

## b12x.comm.pcie.pcie_dcp_a2a.PCIeDCPA2APool

按 CUDA 流各建一个 DCP 通道的池。

## b12x.comm.pcie.pcie_dcp_a2a.kimi_topk16

Kimi 路由的 top-16 专家选择。

## b12x.comm.pcie.pcie_dcp_a2a.lse_reduce_scatter_reference

按 LSE 加权的 reduce-scatter 参考实现。

## b12x.comm.pcie.pcie_dcp_topk

DCP 稀疏 top-k 的 PCIe 传输。

## b12x.comm.pcie.pcie_dcp_topk.PCIeDCPTopKOwnerExchange

把候选直接写进行所有者的 IPC 板。

## b12x.comm.pcie.pcie_dcp_topk.owner_stage_reference

所有者暂存平面的参考实现。

## b12x.comm.pcie.pcie_dma

拷贝引擎驱动的 PCIe 环形 AllReduce（prefill 尺寸）。

## b12x.comm.pcie.pcie_dma.PCIeDmaAllReduce

单通道的拷贝引擎环形 AllReduce。

## b12x.comm.pcie.pcie_hierarchical

TP9/10/12/16 的分层 AllReduce。

## b12x.comm.pcie.pcie_hierarchical.PCIeHierarchicalAllReduce

每卡最多映射 6 个对端的分层 BF16 AllReduce。

## b12x.comm.pcie.pcie_hierarchical.SUPPORTED_WORLD_SIZES

分层实现支持的 world size。

## b12x.comm.pcie.pcie_island_rs

TP16 的拉取式岛内 reduce-scatter AllReduce。

## b12x.comm.pcie.pcie_island_rs.CROSSOVER_ELEMENTS

自动在分层与岛式之间切换的元素数阈值。

## b12x.comm.pcie.pcie_island_rs.PCIeIslandRSAllReduce

四等分、无主节点热点的 TP16 BF16 AllReduce。

## b12x.comm.pcie.pcie_island_rs.PREFERRED_ALIGNMENT_ELEMENTS

岛式实现偏好的元素对齐。

## b12x.comm.pcie.pcie_island_rs.SUPPORTED_WORLD_SIZES

岛式实现支持的 world size。

## b12x.comm.pcie.pcie_twoshot

FP8 传输的 two-shot 序列并行集合通信。

## b12x.comm.pcie.pcie_twoshot.PCIeTwoShotSP

two-shot reduce_scatter / all_gather 运行时。

## b12x.comm.pcie.pcie_twoshot_bf16

单次舍入的 BF16 two-shot 运行时。

## b12x.comm.pcie.pcie_twoshot_bf16.PCIeTwoShotBF16

TP4 的 BF16 two-shot AllReduce 运行时。

## b12x.comm.pcie.pcie_vocab_argmax

词表并行的 argmax。

## b12x.comm.pcie.pcie_vocab_argmax.PCIeVocabParallelArgmax

跨 TP 分片融合 BF16 加法与精确贪心采样。

## b12x.loader

把 checkpoint 读进普通 CUDA 张量的加载器。

## b12x.loader._native

构建并加载 C 写的 I/O 扩展（_ple_reader.c）。

## b12x.loader._native.load

加载（必要时编译）原生 I/O 扩展模块。

## b12x.norm

b12x 的归一化 / 残差算子。

## b12x.norm.hyperconnection

多路残差流的 HyperConnection（mHC）原语。

## b12x.norm.hyperconnection.Caps

HyperConnection 的 token 容量与静态几何。

## b12x.norm.hyperconnection._impl

HyperConnection 的规划、绑定与执行。

## b12x.norm.hyperconnection._impl.run_engram_mix_impl

把 Engram 投影后的结果经带符号平方根门控混进多路残差流。

## b12x.norm.hyperconnection.plan

为 HyperConnection 声明 plan。

## b12x.norm.hyperconnection.run_engram_mix

Engram 的 mHC 混合入口。

## b12x.preparation

声明式配置与准备期 plan。

## b12x.preparation.CollectiveRequirement

plan 声明的集合通信需求。

## b12x.preparation.FrozenMapping

递归不可变、可哈希的映射（准备期元数据）。

## b12x.preparation.MemoryRequirements

plan 声明的内存需求。

## b12x.preparation.PersistentMemory

一项常驻内存需求（键、字节数）。

## b12x.preparation.Plan

准备期的 plan：声明编译任务、内存需求与 materialize 回调。

## b12x.preparation.PreparedCall

一次已准备的调用：run 把工作排进当前 CUDA 流。

## b12x.preparation.require_prepared

取 plan 在某组件下的准备态，未准备则报错。

## b12x.preparation.types

准备期的不可变声明与状态类型。

## b12x.preparation.types.Plan

准备期的 plan 类型。

## b12x.preparation.types.plan_from_handle

由自定义算子携带的整数句柄找回 plan。

## b12x.preparation.types.require_prepared

取 plan 在某组件下的准备态，未准备则报错。

## b12x.sequence

按 token 序列工作的有状态 kernel。

## b12x.sequence._shared

序列算子共享的工具（非公开包）。

## b12x.sequence._shared._gds

GPUDirect Storage 后端：把磁盘行直接读进显存暂存。

## b12x.sequence._shared._gds.GdsRows

GDS 读行器（注册的设备暂存 + 批量读）。

## b12x.sequence.engram

DeepSeek V4.1 的压缩 token Engram 哈希与 FP8 查表（经 install_lazy_api 惰性导出）。

## b12x.sequence.engram.Caps

Engram 的容量（最大 token 数、请求数、设备等）。

## b12x.sequence.engram.DiskTable

disk 模式的一张表：即本书 _disk.py 的 DiskTable。

## b12x.sequence.engram.bind

把哈希所需的张量绑定到 plan。

## b12x.sequence.engram.bind_lookup

把查表所需的张量（表、标度、行号、输出）绑定到 plan。

## b12x.sequence.engram.build_compressed_token_map

由分词器生成压缩 token 映射：即本书 geometry.py 的同名函数。

## b12x.sequence.engram.build_geometry

生成 Engram 哈希几何：即本书 geometry.py 的同名函数。

## b12x.sequence.engram.plan

为 Engram 的哈希或查表声明 plan。

## b12x.sequence.engram.run

执行哈希：压缩 token → 请求号 → 24 个行号。

## b12x.sequence.engram.run_lookup

执行一次查表（disk 表先在事务里读盘）：即本书 _impl.py 的 run_lookup。

## b12x.sequence.ple_hash

素数哈希的 n-gram 嵌入行号（PLE）。

## b12x.sequence.ple_hash._contracts

PLE 哈希的容量与绑定检查。

## b12x.sequence.ple_hash._contracts._require_mutation_alias_contract

检查可写张量不与只读张量别名。

## b12x.sequence.ple_hash._contracts._require_tensor

检查张量的形状、类型与设备。

## b12x.sequence.ple_hash._kernels

PLE 哈希的 Triton kernel。

## b12x.sequence.ple_hash._kernels._request_ids_kernel

为每个 token 算出它所属的请求号。

## b12x.sequence.ple_hash._kernels._source_token

取 token t 往前 lag 个位置的 token：本块内直接取，越过块首从请求最近 3 个已提交 token 里取，再往前返回 eos_token_id（Engram 传 −1）。

## b12x.sequence.ple_hash.reference

PLE 哈希的 PyTorch 参考实现。

## b12x.sequence.ple_hash.reference.is_prime_64

64 位范围内确定性的素性判定。

## collections

标准库的容器类型模块。

## collections.Counter

计数用的 dict 子类：键 → 出现次数。

## collections.abc

容器抽象基类（用于类型注解与 isinstance 检查）。

## collections.abc.Callable

可调用对象的抽象类型。

## collections.abc.Sequence

只读序列的抽象类型（list、tuple 等）。

## concurrent

标准库的并发执行包。

## concurrent.futures

线程池 / 进程池的高层异步执行接口。

## concurrent.futures.ThreadPoolExecutor

线程池执行器：submit() 返回 Future；这里用 3 个线程并行跑多张表的读盘（C 函数读盘时释放 GIL）。

## contextlib

with 语句上下文的工具模块。

## contextlib.ExitStack

动态收集多个上下文 / 回调，退出时按相反顺序统一清理。

## contextlib.contextmanager

把生成器函数变成上下文管理器的装饰器（yield 之前是进入，之后是退出）。

## contextlib.nullcontext

什么也不做的上下文管理器，用来让“可选的 with”写法一致。

## contextlib.suppress

在 with 块里吞掉指定类型的异常。

## ctypes

标准库的 C 外部函数接口：加载共享库、声明 C 类型、直接调用 C 函数。

## ctypes.CDLL

已加载的共享库对象；属性访问得到其中的 C 函数（这里是进程里已加载的 libcudart）。

## ctypes.POINTER

构造“指向某 C 类型的指针”类型。

## ctypes.Structure

C 结构体的基类：用 _fields_ 声明字段（这里声明 CUDA IPC 句柄）。

## ctypes.byref

取一个 ctypes 对象的轻量引用，当作指针参数传给 C 函数（比 pointer() 便宜）。

## ctypes.c_byte

C 的 signed char（1 字节）。

## ctypes.c_char_p

C 的 char*（以 0 结尾的字节串）。

## ctypes.c_int

C 的 int。

## ctypes.c_size_t

C 的 size_t。

## ctypes.c_uint

C 的 unsigned int。

## ctypes.c_void_p

C 的 void*：这里用来承载设备指针。

## ctypes.sizeof

一个 ctypes 类型或对象的字节数。

## cuda

NVIDIA cuda-python 的顶层包。

## cuda.bindings

CUDA 驱动 / 运行时 API 的 Python 绑定（Cython 扩展，无 Python 源码）。

## cuda.bindings.driver

CUDA 驱动 API（cu* 函数与 CUstream 等类型）的绑定。

## cuda.bindings.runtime

CUDA 运行时 API（cuda* 函数）的绑定；每个函数返回 (错误码, 结果...) 元组。

## cuda.bindings.runtime.cudaError_t

CUDA 运行时错误码枚举。

## cuda.bindings.runtime.cudaError_t.cudaSuccess

错误码 0：调用成功。

## cuda.bindings.runtime.cudaFreeHost

释放 cudaHostAlloc 分配的锁页主机内存。

## cuda.bindings.runtime.cudaHostAlloc

分配锁页主机内存；带 Mapped 标志时还能映射进 GPU 地址空间。

## cuda.bindings.runtime.cudaHostAllocMapped

cudaHostAlloc 标志：把这段锁页内存映射进设备地址空间（零拷贝）。

## cuda.bindings.runtime.cudaHostAllocWriteCombined

cudaHostAlloc 标志：写合并内存，CPU 顺序写快、CPU 读很慢，GPU 经 PCIe 读不经 CPU 缓存窥探。

## cuda.bindings.runtime.cudaHostGetDevicePointer

取一段映射的锁页主机内存在设备侧的地址（kernel 用它读主机内存）。

## cutlass

NVIDIA CUTLASS Python DSL（CuTe DSL）的顶层包。

## cutlass.Float32

DSL 里的 32 位浮点标量类型（kernel 中对应一个 f32 寄存器值）。

## cutlass.Int32

DSL 里的 32 位有符号整数类型。

## cutlass.Int64

DSL 里的 64 位有符号整数类型（这里常用来承载设备地址）。

## cutlass.Uint32

DSL 里的 32 位无符号整数类型。

## cutlass.Uint64

DSL 里的 64 位无符号整数类型。

## cutlass._mlir

DSL 内置的 MLIR Python 绑定。

## cutlass._mlir.dialects

MLIR 方言的 Python 接口。

## cutlass._mlir.dialects.llvm

MLIR LLVM 方言：内联汇编、结构体取值等底层操作。

## cutlass._mlir.dialects.llvm.AsmDialect

内联汇编语法：AT&T（0）或 Intel（1）。

## cutlass._mlir.dialects.llvm.AsmDialect.AD_ATT

AT&T 语法（PTX 内联汇编用它）。

## cutlass._mlir.dialects.llvm.StructType

LLVM 结构体类型（多返回值内联汇编的结果类型）。

## cutlass._mlir.dialects.llvm.StructType.get_literal

构造一个字面量（无名）LLVM 结构体类型，如 {i32, i32, i32, i32}。

## cutlass._mlir.dialects.llvm.extractvalue

从 LLVM 结构体值里取出第 i 个字段。

## cutlass._mlir.dialects.llvm.inline_asm

插入一段内联汇编（这里是 PTX）：给出汇编串、约束串、是否有副作用。

## cutlass.const_expr

标记编译期常量表达式：if 的条件在 Python 里求值，只保留一个分支。

## cutlass.cute

CuTe DSL 的主命名空间：布局、张量、kernel 装饰器。

## cutlass.cute.AddressSpace

指针所在地址空间的枚举（generic / gmem / smem / rmem）。

## cutlass.cute.AddressSpace.gmem

全局内存（显存，或映射到 BAR1 / 主机的地址）。

## cutlass.cute.arch

与硬件对应的底层原语：线程 / CTA 编号、同步、shuffle。

## cutlass.cute.arch.block_idx

当前 CTA 在网格里的编号 (x, y, z)，对应 blockIdx。

## cutlass.cute.arch.grid_dim

网格每维的 CTA 数 (x, y, z)，对应 gridDim。

## cutlass.cute.arch.griddepcontrol_launch_dependents

PDL：提示依赖的下一个 kernel 可以提前启动（griddepcontrol.launch_dependents）。

## cutlass.cute.arch.shuffle_sync_down

warp 内 shuffle：从 lane + offset 取值（shfl.sync.down）。

## cutlass.cute.arch.sync_threads

CTA 内全体线程同步（bar.sync / __syncthreads）。

## cutlass.cute.arch.thread_idx

当前线程在 CTA 里的编号 (x, y, z)，对应 threadIdx。

## cutlass.cute.jit

把主机侧函数交给 DSL JIT 编译的装饰器（里面可以发射 kernel）。

## cutlass.cute.kernel

把函数编译成 GPU kernel 的装饰器。

## cutlass.cute.make_layout

由 shape（与可选 stride）构造 CuTe Layout。

## cutlass.cute.make_rmem_tensor

在寄存器里分配一个给定形状与类型的张量（每线程私有）。

## cutlass.cutlass_dsl

DSL 的实现层：MLIR 类型快捷方式与 op 装饰器。

## cutlass.cutlass_dsl.T

MLIR 类型构造的快捷命名空间。

## cutlass.cutlass_dsl.T.f32

MLIR 的 f32 类型。

## cutlass.cutlass_dsl.T.i32

MLIR 的 i32 类型。

## cutlass.cutlass_dsl.T.i64

MLIR 的 i64 类型。

## cutlass.cutlass_dsl.dsl_user_op

把一个发 MLIR op 的 Python 函数注册成 DSL 用户 op（自动传入源码位置 loc / 插入点 ip）。

## cutlass.range_constexpr

编译期展开的 range：循环在 Python 里展开成直线代码。

## cutlass.utils

DSL 的工具集合。

## cutlass.utils.SmemAllocator

共享内存分配器：在 kernel 的动态共享内存里按对齐切出张量。

## dataclasses

标准库的数据类模块。

## dataclasses.dataclass

数据类装饰器：按字段自动生成 __init__、__repr__、__eq__ 等（frozen=True 时不可变）。

## dataclasses.field

定制单个数据类字段（默认值工厂、是否进 __init__ / repr 等）。

## functools

高阶函数与可调用对象的工具模块。

## functools.cache

无上限的记忆化装饰器：同样参数只算一次。

## functools.lru_cache

带容量上限的最近最少使用缓存装饰器。

## itertools

标准库的迭代器工具模块（C 实现）。

## itertools.count

从 start 起按 step 无限递增的计数迭代器（C 实现）。

## logging

标准库的日志模块。

## logging.getLogger

按名字取（必要时创建）一个 logger。

## math

标准库的数学函数模块（C 实现）。

## math.prod

可迭代对象各元素的乘积（这里用来算元素个数）。

## numpy

NumPy 数组库。

## numpy.int64

NumPy 的 64 位有符号整数类型。

## numpy.random

NumPy 随机数子包。

## numpy.random.Generator

NumPy 的随机数生成器：包装一个位生成器，integers() 生成整数。

## numpy.random.PCG64

PCG64 位生成器：给定种子时序列完全确定（Engram 每层乘子的来源）。

## operator

运算符对应的函数接口模块。

## operator.index

把对象转成真正的整数（调用 __index__），拒绝 float 等非整数。

## os

操作系统接口模块。

## os.environ

当前进程的环境变量映射。

## os.environ.get

读环境变量，缺省时返回默认值。

## os.fspath

把路径类对象（str / bytes / PathLike）转成字符串路径。

## os.fstat

对已打开的文件描述符取 stat（大小、设备等）。

## os.getenv

读环境变量，缺省时返回默认值。

## os.geteuid

当前进程的有效用户 ID；0 表示 root（setpci 写配置空间需要 root）。

## os.path

路径名操作模块。

## os.path.basename

路径的最后一段。

## os.path.dirname

路径去掉最后一段后的目录部分。

## os.path.join

拼接路径。

## os.path.realpath

解析掉符号链接后的绝对路径（这里用来从 sysfs 设备链接找到上游端口）。

## pydantic

数据校验库（vLLM 的配置类基于它）。

## pydantic.Field

声明配置字段的默认值、默认值工厂与约束。

## pydantic.model_validator

整模型校验器装饰器：mode='after' 时在全部字段校验后运行。

## re

标准库的正则表达式模块。

## re.match

从字符串开头匹配正则，成功返回 Match，否则 None。

## regex

第三方正则库（与 re 兼容并有扩展）。

## regex.fullmatch

整串匹配正则，成功返回 Match，否则 None。

## subprocess

启动并与子进程通信的模块。

## subprocess.SubprocessError

subprocess 模块异常的基类。

## subprocess.run

运行一条命令并等待结束，返回 CompletedProcess（可捕获输出、检查返回码）。

## sys

解释器相关的变量与函数（C 实现）。

## sys.exit

抛出 SystemExit 结束程序。

## sys.is_finalizing

解释器是否正在退出；退出时不宜再调用 CUDA 等外部库释放资源。

## threading

标准库的线程模块。

## threading.RLock

可重入锁：同一线程可多次获取。

## threading.get_ident

当前线程的标识号（这里用来确认事务在同一线程里使用）。

## time

时间相关函数模块（C 实现）。

## time.perf_counter

高精度单调计时器（秒，浮点），用于测量时间间隔。

## time.sleep

让当前线程睡眠若干秒。

## time.time

当前墙钟时间（自 Unix 纪元起的秒数）。

## tokenizers

Hugging Face 的 Rust 分词库。

## tokenizers.Regex

在 normalizer / pre-tokenizer 里使用的正则模式对象。

## tokenizers.normalizers

文本归一化组件集合。

## tokenizers.normalizers.Lowercase

归一化：转小写。

## tokenizers.normalizers.NFD

归一化：Unicode NFD 分解（为去重音做准备）。

## tokenizers.normalizers.NFKC

归一化：Unicode NFKC 兼容组合（全角转半角等）。

## tokenizers.normalizers.Replace

归一化：把匹配的模式替换成给定字符串。

## tokenizers.normalizers.Sequence

按顺序串起多个 normalizer。

## tokenizers.normalizers.Strip

归一化：去掉首尾空白。

## tokenizers.normalizers.StripAccents

归一化：去掉组合重音符（需先 NFD）。

## torch

PyTorch。

## torch.Tensor

PyTorch 张量。

## torch._C

PyTorch 的 C++ 扩展模块（无 Python 源码）。

## torch.accelerator

设备无关的加速器接口（CUDA / XPU 等的统一入口）。

## torch.accelerator.current_device_index

当前加速器设备号。

## torch.bfloat16

BF16 数据类型（2 B）。

## torch.bfloat16.itemsize

dtype 的每元素字节数（BF16 为 2）。

## torch.bool

布尔数据类型。

## torch.compiler

torch.compile 相关接口。

## torch.compiler.is_compiling

当前是否处于 torch.compile / export 的追踪中（这时不能做主机侧 I/O）。

## torch.cuda

PyTorch 的 CUDA 接口。

## torch.cuda.Event

CUDA 事件：record 到流上，用于跨流等待或主机同步。

## torch.cuda.Stream

CUDA 流。

## torch.cuda.current_device

当前 CUDA 设备号。

## torch.cuda.current_stream

某设备上的当前流。

## torch.cuda.device

临时切换当前 CUDA 设备的上下文管理器。

## torch.cuda.device_count

可见 GPU 数。

## torch.cuda.get_device_properties

设备属性（名称、SM 数 multi_processor_count、计算能力等）。

## torch.cuda.is_available

CUDA 是否可用。

## torch.cuda.is_current_stream_capturing

当前流是否正在做 CUDA graph 捕获。

## torch.cuda.set_device

设置当前 CUDA 设备。

## torch.cuda.stream

临时切换当前流的上下文管理器。

## torch.cuda.synchronize

主机等待某设备上所有流的工作完成。

## torch.device

设备对象（cuda:0、cpu 等）。

## torch.distributed

PyTorch 分布式通信包。

## torch.distributed.ProcessGroup

进程组：一组 rank 与其通信后端。

## torch.distributed.ReduceOp

归约运算枚举（SUM、MAX 等）。

## torch.distributed.ReduceOp.MAX

取最大值的归约：这里用来让“任何一卡失败”传遍所有卡。

## torch.distributed.all_reduce

对组内所有 rank 的张量做归约，结果写回每个 rank。

## torch.distributed.barrier

组内所有进程同步。

## torch.distributed.broadcast_object_list

从源 rank 广播可 pickle 的 Python 对象列表（这里用来交换 IPC 句柄）。

## torch.distributed.get_backend

进程组的后端名（nccl / gloo 等）。

## torch.distributed.get_global_rank

把组内 rank 换算成全局 rank。

## torch.distributed.get_process_group_ranks

进程组包含的全局 rank 列表。

## torch.distributed.get_rank

本进程在组内的 rank。

## torch.distributed.get_world_size

组内进程数。

## torch.dtype

PyTorch 数据类型对象。

## torch.empty

分配未初始化的张量。

## torch.empty_like

按另一张量的形状 / 类型 / 设备分配未初始化张量。

## torch.empty_strided

按给定形状与步长分配未初始化张量。

## torch.float16

FP16 数据类型。

## torch.float32

FP32 数据类型。

## torch.float8_e4m3fn

FP8 E4M3 数据类型（Engram 表的权重字节）。

## torch.float8_e8m0fnu

FP8 E8M0 数据类型：只有 8 位指数，表示 2 的幂（Engram 的标度字节）。

## torch.full

分配并用同一个值填满的张量。

## torch.int32

32 位整数类型。

## torch.int64

64 位整数类型。

## torch.library

注册自定义算子的接口。

## torch.library.custom_op

把 Python 函数注册成 torch 自定义算子（声明会被修改的参数），可被 torch.compile / CUDA graph 正确处理。

## torch.nn

神经网络模块包。

## torch.nn.Module

所有网络层的基类。

## torch.nn.Parameter

模块参数张量（会被 state_dict 与加载器看到）。

## torch.ones

全 1 张量。

## torch.randn

标准正态随机张量。

## torch.tensor

由 Python 数据构造张量。

## torch.uint8

8 位无符号整数类型。

## torch.zeros

全 0 张量。

## transformers

Hugging Face Transformers 库。

## transformers.AutoTokenizer

按模型目录自动选择分词器类的工厂。

## transformers.AutoTokenizer.from_pretrained

从模型目录或 Hub 名加载分词器。

## triton

Triton：用 Python 写 GPU kernel 的编译器。

## triton.jit

把函数编译成 Triton kernel 的装饰器；kernel[grid](...) 发射。

## triton.language

Triton kernel 内可用的语言原语（通常 import 为 tl）。

## triton.language.arange

kernel 内的 [start, end) 整数向量（长度须为 2 的幂）。

## triton.language.bfloat16

Triton 的 BF16 类型。

## triton.language.float32

Triton 的 FP32 类型。

## triton.language.full

给定形状、全填一个标量值的块。

## triton.language.int1

Triton 的布尔（1 位）类型。

## triton.language.int64

Triton 的 64 位整数类型。

## triton.language.load

按指针块读内存；mask 为假的元素不访存，取 other。

## triton.language.program_id

当前程序实例在给定网格轴上的编号。

## triton.language.static_range

编译期展开的 range。

## triton.language.store

按指针块写内存；mask 为假的元素不写。

## triton.language.uint32

Triton 的 32 位无符号整数类型。

## triton.language.where

按条件逐元素选 x 或 y。

## types

内置类型名的模块。

## types.MappingProxyType

字典的只读视图：防止调用方修改内部映射。

## typing

类型注解支持模块。

## typing.Any

任意类型。

## typing.Callable

可调用对象类型。

## typing.Dict

字典类型（旧式写法）。

## typing.Iterable

可迭代类型。

## typing.Iterator

迭代器类型。

## typing.Literal

字面量类型：值只能是列出的几个常量之一。

## typing.Mapping

只读映射类型。

## typing.Optional

Optional[X] 即 X | None。

## typing.Sequence

序列类型。

## typing.TYPE_CHECKING

只在类型检查器里为 True，运行时为 False：用来放只为注解服务的导入。

## typing.Tuple

元组类型（旧式写法）。

## typing.TypeVar

泛型的类型变量。

## typing_extensions

新版 typing 特性的向后移植包。

## typing_extensions.Self

表示“本类实例”的返回类型注解。

## vllm

vLLM 推理引擎。

## vllm.config

vLLM 的配置类集合。

## vllm.config.CUDAGraphMode

CUDA graph 模式枚举（NONE / PIECEWISE / FULL 等）。

## vllm.config.CUDAGraphMode.PIECEWISE

分段捕获：注意力等不可捕获的算子之间分段做 graph。

## vllm.config.get_current_vllm_config

取当前上下文里的 VllmConfig。

## vllm.config.get_current_vllm_config_or_none

取当前上下文里的 VllmConfig，没有则 None。

## vllm.config.load

模型加载配置模块。

## vllm.config.load.LoadConfig

模型权重加载配置（格式、路径等）。

## vllm.config.model

模型配置模块。

## vllm.config.model.ModelConfig

模型配置（架构、hf_config、dtype 等）。

## vllm.config.parallel

并行配置模块。

## vllm.config.parallel.ParallelConfig

并行配置（TP / DP / PP 规模与模式）。

## vllm.config.utils

配置类的工具函数。

## vllm.config.utils.config

把类变成带默认设置的 pydantic 数据类的装饰器（vLLM 配置类都用它）。

## vllm.config.utils.get_hash_factors

取一个配置类参与哈希（编译缓存键）的字段。

## vllm.config.utils.hash_factors

对这些字段算 SHA-256。

## vllm.distributed

vLLM 分布式通信。

## vllm.distributed.get_tensor_model_parallel_rank

本卡在 TP 组里的 rank。

## vllm.distributed.get_tensor_model_parallel_world_size

TP 组大小。

## vllm.distributed.parallel_state

vLLM 的并行组状态。

## vllm.distributed.parallel_state.get_tp_group

TP 组的 GroupCoordinator（其 device_communicator 选择 AllReduce 后端）。

## vllm.distributed.parallel_state.in_the_same_node_as

集体操作：返回每个 rank 是否与源 rank 在同一台机器上。

## vllm.distributed.tensor_model_parallel_all_reduce

TP 组上的 AllReduce：经 CudaCommunicator 依次询问各后端（B12X 第一个）。

## vllm.distributed.utils

分布式工具函数。

## vllm.distributed.utils.is_weak_contiguous

张量是否占据一段连续内存（允许非标准步长）。

## vllm.envs

vLLM 读取的环境变量。

## vllm.envs.VLLM_PCIE_DMA_FP8

DMA AllReduce 是否用 FP8 传输。

## vllm.envs.VLLM_PCIE_DMA_MIN_BYTES

DMA 环的最小消息（镜像设 6MB）。

## vllm.envs.VLLM_PCIE_DMA_MIN_BYTES.strip

str.strip：去掉首尾空白后再解析。

## vllm.envs.VLLM_PCIE_ONESHOT_ALLREDUCE_MAX_SIZE

one-shot AllReduce 的上限（镜像设 96KB = 98,304 B）。

## vllm.envs.VLLM_PCIE_ONESHOT_FUSED_ADD_RMS_NORM_MAX_SIZE

融合 AllReduce + 残差 + RMSNorm 的上限（镜像 96KB）。

## vllm.envs.VLLM_PCIE_TWOSHOT_ALLREDUCE_MAX_SIZE

two-shot AllReduce 的上限（镜像设 off）。

## vllm.envs.VLLM_PCIE_TWOSHOT_ALLREDUCE_MAX_SIZE.strip

str.strip：去掉首尾空白后再解析。

## vllm.envs.VLLM_PLE_CPU_OFFLOAD

旧的 PLE / Engram CPU 卸载开关（EngramConfig.cpu_offload 的默认值）。

## vllm.forward_context

前向上下文（本步的注意力元数据等）。

## vllm.forward_context.get_forward_context

取当前前向上下文。

## vllm.forward_context.is_forward_context_available

当前是否有前向上下文。

## vllm.logger

vLLM 日志配置。

## vllm.logger.init_logger

创建模块 logger。

## vllm.model_executor

模型执行层。

## vllm.model_executor.layers

模型层实现。

## vllm.model_executor.layers.linear

线性层（含 TP 切分版本）。

## vllm.model_executor.layers.linear.ColumnParallelLinear

按输出列切分到 TP 各卡的线性层。

## vllm.model_executor.layers.linear.ReplicatedLinear

每卡完整复制的线性层。

## vllm.model_executor.model_loader

模型加载器。

## vllm.model_executor.model_loader.weight_utils

权重下载与初始化工具。

## vllm.model_executor.model_loader.weight_utils._get_available_ram_bytes

可用内存字节数（遵守 cgroup 限制）。

## vllm.model_executor.utils

模型执行工具函数。

## vllm.model_executor.utils.set_weight_attrs

给参数张量挂属性（如 weight_loader、load_view）。

## vllm.model_executor.weight_transfer

checkpoint 到参数视图的拷贝通道。

## vllm.model_executor.weight_transfer.copy_weight

把内存里的 checkpoint 张量拷进参数视图。

## vllm.model_executor.weight_transfer.get_file_tensor_source

取一个 checkpoint 张量背后的文件、偏移与形状（可直接按偏移读文件）。

## vllm.platforms

平台抽象（CUDA / ROCm / CPU）。

## vllm.platforms.current_platform

当前平台对象。

## vllm.platforms.current_platform.is_cuda

当前平台是否为 NVIDIA CUDA。

## vllm.triton_utils

vLLM 对 triton 的可选导入（没装 triton 时给占位对象）。

## vllm.triton_utils.tl

triton.language（经 vLLM 的可选导入）。

## vllm.triton_utils.tl.arange

kernel 内的 [start, end) 整数向量。

## vllm.triton_utils.tl.int32

Triton 的 32 位整数类型。

## vllm.triton_utils.tl.int64

Triton 的 64 位整数类型。

## vllm.triton_utils.tl.load

按指针块读内存；mask 为假的元素不访存。

## vllm.triton_utils.tl.program_id

当前程序实例在网格轴上的编号。

## vllm.triton_utils.tl.store

按指针块写内存；mask 为假的元素不写。

## vllm.triton_utils.triton

triton 包（经 vLLM 的可选导入）。

## vllm.triton_utils.triton.cdiv

向上取整的整数除法。

## vllm.triton_utils.triton.jit

Triton kernel 装饰器。

## vllm.utils

vLLM 工具包。

## vllm.utils.b12x

vLLM 对可选 b12x 包的访问器与准备期类型。

## vllm.utils.b12x.B12xPreparationUnit

一层在一个阶段里的 b12x 准备请求。

## vllm.utils.b12x.B12xWorkload

一次准备要覆盖的服务形状（最大 token 数、批大小等）。

## vllm.utils.b12x.PreparationResourceUnavailableError

某个 b12x 资源所有者无法描述或执行它的准备工作。

## vllm.utils.b12x.register_b12x_unit_provider

登记一个非模块的准备提供者（如通信器）。

## vllm.utils.b12x.set_b12x_preparation_provider

给层挂上准备提供者，驱动在准备期发现它。

## vllm.v1

vLLM V1 引擎。

## vllm.v1.worker

V1 worker。

## vllm.v1.worker.workspace

worker 的工作区与 graph 资源管理。

## vllm.v1.worker.workspace.retain_cuda_graph_capture_resource

让一个被 CUDA graph 引用存储的对象活得和 graph 一样久。

## weakref

弱引用模块。

## weakref.ReferenceType

弱引用对象的类型。

## weakref.ref

创建弱引用：不阻止对象被回收，回收后调用返回 None。
