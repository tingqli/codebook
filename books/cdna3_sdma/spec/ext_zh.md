<!-- 外部符号的中文说明：每节标题是 import 路径；第一段是悬浮提示，整节是点开后显示的译文。 -->

## __future__

Python 的 __future__ 模块：按文件启用新语义

## __future__.annotations

注解推迟求值（存成字符串）；FlyDSL 的 kernel 文件不能用，否则 64 位指针参数被截断

## cco_example_common

cco 例子共用的主机侧工具（mori/examples/cco/python）

## cco_example_common.F32

ctypes.c_float：按 f32 读写窗口

## cco_example_common.fill

主机 → 窗口：把一串值写进设备内存

## cco_example_common.read

窗口 → 主机：读出 count 个元素

## cco_example_common.set_device

为本 rank 选 GPU

## cco_example_common.sync

等设备完成

## cco_example_common.zero

把一段设备内存清零

## collections

标准库容器模块

## collections.abc

标准库抽象基类模块

## collections.abc.Callable

可调用对象的类型（这里注解 agree 回调）

## contextlib

标准库 with 语句工具

## contextlib.suppress

忽略指定异常的上下文管理器（close 里尽力而为的 wait）

## flydsl

FlyDSL：AMD GPU 的 Python kernel DSL

## flydsl._mlir

FlyDSL 内置的 MLIR Python 绑定

## flydsl._mlir.dialects

MLIR 方言绑定

## flydsl._mlir.dialects.arith

MLIR arith 方言

## flydsl._mlir.dialects.arith.AndIOp

整数按位与（arith.andi）

## flydsl._mlir.dialects.llvm

MLIR llvm 方言

## flydsl._mlir.dialects.llvm.AtomicOrdering

LLVM 原子内存序枚举

## flydsl._mlir.dialects.llvm.AtomicOrdering.monotonic

monotonic（relaxed）内存序

## flydsl._mlir.dialects.llvm.load

llvm.load：可带原子序与 syncscope 的读

## flydsl._mlir.dialects.scf

MLIR scf（结构化控制流）方言

## flydsl._mlir.dialects.scf.ConditionOp

scf.while 的条件终结符：决定继续还是退出，并传出循环值

## flydsl._mlir.dialects.scf.WhileOp

scf.while：带 before / after 两个区域的通用 while 循环

## flydsl._mlir.dialects.scf.YieldOp

scf.yield：从区域交回值

## flydsl._mlir.ir

MLIR 的 IR 核心类

## flydsl._mlir.ir.Block

MLIR 基本块

## flydsl._mlir.ir.Block.create_at_start

在区域开头新建一个带参数的基本块

## flydsl._mlir.ir.InsertionPoint

插入点：with 块内生成的 op 放到这里

## flydsl.compiler

FlyDSL 编译器入口（kernel、jit、compile）

## flydsl.compiler.backends

FlyDSL 的编译后端注册表

## flydsl.compiler.backends.get_backend

取当前编译后端（其 target.arch 是目标架构）

## flydsl.compiler.compile

预先编译一个 @jit 启动器的特化版本，返回可直接调用的对象

## flydsl.compiler.extern_link

外部设备函数的链接元数据

## flydsl.compiler.extern_link.link_extern

给 extern 函数挂上要链接的 bitcode（及加载后初始化）

## flydsl.compiler.jit

主机启动器装饰器：首次调用时追踪、编译并缓存

## flydsl.compiler.kernel

GPU kernel 装饰器（可给名字与已知 block 大小）

## flydsl.compiler.kernel_function

kernel 追踪与编译的上下文

## flydsl.compiler.kernel_function.CompilationContext

一次 @jit 编译的状态（链接库等）

## flydsl.compiler.kernel_function.CompilationContext.get_current

正在进行的编译上下文；不在编译中为 None

## flydsl.expr

FlyDSL 的表达式 API（类型、线程号、控制流辅助）

## flydsl.expr.Constexpr

编译期常数参数的标注

## flydsl.expr.Int32

FlyDSL 的 32 位有符号整数

## flydsl.expr.Int64

FlyDSL 的 64 位有符号整数；句柄与地址都用它传

## flydsl.expr.Stream

启动用的流句柄（None 为默认流）

## flydsl.expr.Vector

线程私有的寄存器向量（值语义）

## flydsl.expr.extern

外部函数表达式 API

## flydsl.expr.extern.ffi

外部函数原型：在 kernel 里发出 llvm.call（参数与返回都是标量）

## flydsl.expr.gpu

GPU 内建：线程 / block 号、屏障等

## flydsl.expr.gpu.barrier

block 内的屏障

## flydsl.expr.range_constexpr

追踪时展开的 range（普通 range 会降成动态 scf.for）

## flydsl.expr.struct

FlyDSL 结构：按字段注解组成的复合值（会丢掉方法，cco_struct 再挂回去）

## flydsl.expr.thread_idx

线程在 block 内的下标

## flydsl.expr.thread_idx.x

线程的 x 下标

## flydsl.expr.typing

FlyDSL 的类型模块

## flydsl.expr.typing.T

MLIR 类型构造器集合

## flydsl.expr.typing.T.f32

MLIR f32 类型

## mori

mori 包

## mori.cco

mori 的集合通信设备 API（CCO）主机侧：Communicator、DevComm 需求等

## mori.cco.CCODevCommRequirements

建 DevComm 的需求（C++ ccoDevCommRequirements）：GDA 连接类型与资源数、sdma_queue_count 等

## mori.cco.Communicator

CCO 通信器：对称 VMM 地址空间、分配与窗口注册、建 DevComm、主机 barrier

## mori.cco.Communicator.get_unique_id

rank 0 生成的会合令牌，各 rank 用它建同一个通信器

## mori.cco.Communicator.init

集体操作：建 CCO 通信器（每个 rank 预留 per_rank_vmm 字节的 VMM）

## mori.cco.GDA_CONNECTION_NONE

GDA 连接类型：不建 RDMA QP（只用 LSA / SDMA）

## mori.cco.device

cco 的设备侧 DSL 绑定（FlyDSL、Triton）

## mori.cco.device.bitcode

定位或构建 cco 设备 bitcode（libmori_cco_device.bc）

## mori.cco.device.bitcode.find_cco_bitcode

返回 bitcode 的路径（旧接口）

## mori.cco.device.bitcode.find_cco_link_libs

kernel 要链接的库：bitcode，以及（GDA 需要的）网卡参数模块；按架构缓存

## mori.cco.device.bitcode.get_bitcode_path

find_cco_bitcode 的别名

## mori.cco.device.bitcode.needs_nic_params

这个包装符号是否读网卡参数（只有 GDA 包装读）

## mori.cco.device.flydsl.buffer

FlyDSL 的 buffer load / store 封装（各版本上缓存策略一致）

## mori.cco.device.flydsl.buffer.buffer_load

按元素偏移从 buffer 资源读 vec_width 个元素

## mori.cco.device.flydsl.buffer.buffer_store

按元素偏移把数据写进 buffer 资源

## mori.cco.device.flydsl.buffer.create_buffer_resource_from_addr

由 i64 设备地址建 buffer 描述符（V#）

## mori.cco.device.flydsl.signals

u32 信号槽的读写：对端可见的用原子（发布系统域、轮询 agent 域），本 rank 私有的用 volatile

## mori.cco.device.flydsl.signals.i32_type

MLIR 的 i32 类型

## mori.cco.device.flydsl.signals.local_load_u32

本 rank 私有槽的 volatile 读（不做原子）

## mori.cco.device.flydsl.signals.local_store_u32

本 rank 私有槽的 volatile 写

## mori.cco.device.flydsl.signals.signal_ptr

i64 设备地址 → 指向一个 u32 槽的 !llvm.ptr（全局地址空间）

## mori.cco.device.flydsl.signals.signal_store_u32

系统域 monotonic 原子写一个 u32：写对端可见的标志

## mori.jit

mori 的 JIT 编译框架

## mori.jit.config

构建配置：GPU 架构探测与编译器选项

## mori.jit.config.detect_wave_size

当前 GPU 的 wave 宽度（32 或 64）

## mori.tensor_utils

与框架无关的 GPU 张量工具

## mori.tensor_utils.from_gpu_ptr

把裸设备指针包成张量（零拷贝）

## mpi4py

MPI 的 Python 绑定

## mpi4py.MPI

mpi4py 的 MPI 模块

## mpi4py.MPI.COMM_WORLD

全体进程的 MPI 通信器：取 rank、size，广播 unique id，汇总错误数

## mpi4py.MPI.SUM

MPI 归约操作：求和

## os

标准库操作系统接口

## os.environ

进程环境变量（映射）

## os.environ.get

读环境变量，不存在时返回默认值

## os.path

标准库路径处理

## os.path.abspath

转成绝对路径

## os.path.dirname

取路径的目录部分

## sys

标准库解释器接口

## sys.exit

以给定返回码退出进程

## sys.path

模块搜索路径列表

## sys.path.insert

往模块搜索路径插入目录（例子用它导入同目录的 cco_example_common）

## torch

PyTorch

## torch.arange

生成等差序列张量

## torch.cuda

PyTorch 的 GPU（ROCm 上即 HIP）接口

## torch.cuda.current_stream

当前设备的当前流

## torch.cuda.synchronize

等当前设备上所有流的工作完成

## torch.int32

torch 的 32 位整数 dtype

## torch.uint8

torch 的 8 位无符号整数 dtype
