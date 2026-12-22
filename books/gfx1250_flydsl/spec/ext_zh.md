<!-- 外部符号的中文说明：每节标题是 import 路径；第一段是悬浮提示，整节是点开后显示的译文。 -->

## __future__

Python 的未来特性开关模块。

## __future__.annotations

推迟注解求值（PEP 563）：注解存成字符串，类型可以前向引用。

## aiter

AMD 的 AI 算子库 aiter。

## aiter.aot

aiter 的提前编译（AOT）支持包。

## aiter.aot.flydsl

FlyDSL kernel 的 AOT 缓存与发射工具。

## aiter.aot.flydsl.aot_cache

基于 export_to_c 的持久、免追踪的 FlyDSL kernel 缓存。

## aiter.aot.flydsl.aot_cache.FlyDSLAotCache

一个 launcher 家族的持久 export_to_c 缓存：按 key 存取编译好的目标文件，新进程不必重新追踪。

## aiter.aot.flydsl.aot_launch

让 _run_compiled 的发射经过 FlyDSLAotCache，调用点不变。

## aiter.aot.flydsl.aot_launch.aot_factory

装饰 launcher 工厂：它返回的 launcher 以参数为 key，经名为 name 的 AOT 缓存发射。

## aiter.aot.flydsl.aot_launch.bind_aot

在 _run_compiled 里把 exe 绑到缓存的 key 上发射；key 必须唯一决定 exe。

## aiter.jit

aiter 的 JIT 编译框架。

## aiter.jit.utils

JIT 工具子包（芯片信息、构建目标、LDS 容量）。

## aiter.jit.utils.chip_info

查询 GPU 架构、CU 数与 LDS 容量的工具模块。

## aiter.jit.utils.chip_info.get_gfx

返回编译目标的 gfx 架构名（随 GPU_ARCHS；运行时分派应改用 get_gfx_runtime）。

## aiter.jit.utils.chip_info.get_lds_capacity_bytes

一个 workgroup 可用的 LDS 字节数（gfx1250 为 320 KiB，gfx950 为 160 KiB）。

## aiter.jit.utils.lds_capacity

各架构 workgroup LDS 容量表。

## aiter.jit.utils.lds_capacity.get_lds_capacity_bytes

给定架构名返回 workgroup LDS 容量（字节）。

## aiter.ops

aiter 的算子封装包。

## aiter.ops.flydsl

用 FlyDSL 写的 GPU kernel 包。

## aiter.ops.flydsl.kernels

FlyDSL kernel 构建器所在的包，本书的文件都在它下面。

## aiter.ops.flydsl.kernels.act

MoE kernel 共用的设备侧激活函数（f32 寄存器上逐元素算 sigmoid / SiLU / SwiGLU）。

## aiter.ops.flydsl.kernels.act.sigmoid_f32

单个 f32 值的 sigmoid（可乘 alpha），用 exp2 与快速倒数实现。

## aiter.ops.flydsl.kernels.act.silu_mul_batch

对一批 gate / up 值逐个算 silu(g)·u（SwiGLU 的乘积）。

## aiter.ops.flydsl.kernels.buffer_ops

AMD buffer load / store 与资源描述符（V#）构造，从 FlyDSL 移入 aiter。

## aiter.ops.flydsl.kernels.buffer_ops.buffer_load

按 V# 描述符 + 字节偏移做 buffer_load：越界由硬件返回 0，可设向量宽度与缓存策略。

## aiter.ops.flydsl.kernels.buffer_ops.buffer_store

按 V# 描述符 + 偏移做 buffer_store：越界写被硬件丢弃，可带掩码与缓存策略。

## aiter.ops.flydsl.kernels.buffer_ops.create_buffer_resource

由 memref 构造 buffer 资源描述符（V#），可给出记录字节数作越界上限。

## aiter.ops.flydsl.kernels.buffer_ops.create_buffer_resource_from_addr

由 i64 设备地址（和字节数）构造 buffer 资源描述符（V#，!llvm.ptr<8>）。

## aiter.ops.flydsl.kernels.communication_ops_utils

跨卡（P2P）通信原语：系统作用域的原子、release 存储、栅栏与自旋等待。

## aiter.ops.flydsl.kernels.communication_ops_utils.atomic_add_lds

LDS 上 workgroup 作用域的 fetch-and-add，返回旧值。

## aiter.ops.flydsl.kernels.communication_ops_utils.atomic_add_system

系统作用域的全局 fetch-and-add（对端可见），返回旧值。

## aiter.ops.flydsl.kernels.communication_ops_utils.fence_system_release

系统作用域 release 栅栏：之前的写对其他 GPU 可见后才继续。

## aiter.ops.flydsl.kernels.communication_ops_utils.load_i32_lds

从裸 LDS 字节地址读一个 i32。

## aiter.ops.flydsl.kernels.communication_ops_utils.spin_until_eq_i32

自旋直到 i32 标志等于给定值。

## aiter.ops.flydsl.kernels.communication_ops_utils.spin_until_ge_i64

自旋直到单调递增的跨设备 i64 标志不小于给定值（可设迭代上限调试）。

## aiter.ops.flydsl.kernels.communication_ops_utils.spin_until_gt_i32

自旋直到 i32 标志大于给定值，返回读到的值。

## aiter.ops.flydsl.kernels.communication_ops_utils.store_i32_lds

向裸 LDS 字节地址写一个 i32。

## aiter.ops.flydsl.kernels.communication_ops_utils.store_i32_system

系统作用域 release 方式写 i32 到 addr + off·4。

## aiter.ops.flydsl.kernels.communication_ops_utils.store_i64_global_system

系统作用域 release 方式写 i64（如对端的到达计数）。

## aiter.ops.flydsl.kernels.communication_ops_utils.waitcnt_stores

只等待已发出的存储完成（storecnt 归零），不等加载。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers

gfx1250 MHA 的 Q / K / V 搬运管理器：各自负责 global → LDS（异步）→ VGPR（WMMA 片段）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.ENABLE_SCHED_MODE2

打开 gfx1250 的调度模式 2（DEP_MODE=2，关掉硬件发射依赖检查，由编译器保证）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.KManagerPaged

K 加载器的分页版：TDM gather 按页表行搬运。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.KManagerV1

K 的 LDS 暂存与 global→LDS→VGPR B 片段加载（异步拷贝传输）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.KManagerV2

K 加载器的 TDM 版：只换掉 global→LDS 这一步。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.ProducerCtx

谁在发 global↔LDS 拷贝、生产者 wave 怎样分一个 tile。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.QManagerV1

Q 的 LDS 占用与 global→LDS→VGPR 加载（异步拷贝版）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.QManagerV2

Q 加载器的 TDM 版：每个 wave 一次 TDM 搬完自己的全部 Q 行，行优先带 padding。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.VManagerPaged

V 加载器的分页版（TDM gather）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.VManagerV1

V 的 LDS 暂存与转置加载：PV 算 Oᵀ = Vᵀ·Pᵀ，V 作 WMMA 的 A 操作数。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers.VManagerV2

V 加载器的 TDM 版。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_buffer_managers._ir

该模块导入的 MLIR ir 模块别名。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils

两个 m32x8 FMHA prefill kernel 共用的工具：lane / wave 索引、LDS 与屏障、片段打包、环、归约树。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.BLOCK_SIZE

一个 workgroup 的线程数：32 × 8 = 256。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.DTYPE_MAP

dtype 名到 FlyDSL 元素类型的表（bf16 / fp16 / fp8）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.LDS_CHUNK_BYTES

两个 FMHA kernel 共用的 LDS 分块图里一块的大小（26 KiB）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.LDS_QO_BYTES

同一 LDS 分块图里 Q / O 区的预算（17 KiB）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.NUM_Q_TILES_CHOICES

每个 wave 的 Q tile 数可选 1 或 2（BLOCK_M = 128 或 256）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.NUM_WAVES

每个 workgroup 8 个 wave（m32x8 的 x8）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.PagedSpec

kernel 看到的分页 KV 池：页大小编译期，其余（页表指针、页数）运行期。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.TORCH_DTYPE_MAP

dtype 名到 torch dtype 的表。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.WAVE_SIZE

wave 大小 32。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.WMMA_M

一个 WMMA tile 的 Q 行数 16。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._ContiguousKVPolicy

连续 KV 的 tile 号 → K / V 描述符映射。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._PagedKVPolicy

分页 KV 池的 tile 号 → K / V 描述符映射（经页表）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._alloc_lds

一次分配整块 LDS 并返回基址（在 wave 角色分派之前调用）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._bare_barrier

不带内存栅栏的 workgroup 会合，只用于排程或计数。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._block_m

BLOCK_M = 16 × 每 wave 的 Q tile 数 × 8 个 wave。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._concat

把一个片段的若干 ds_load 结果拼成一个 WMMA 操作数（纯 shufflevector）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._copy_fence

_copy_wait 之后加屏障发布；可限制跨屏障在途的 LDS 读个数。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._copy_wait

把本 wave 的 tensorcnt / asynccnt 等到给定深度（-1 跳过该计数器）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._epi_state

把 softmax / O 的最终状态摊平成 scf.if 可 yield 的裸值。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._is_paged_layout_supported

检查页池与其元数据是否符合 gather 加载器的要求。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._keepalive

空的有副作用 inline asm：不出指令，只让操作数保持存活（VGPR 不被复用）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._keepalive_sgpr

uniform 值的 _keepalive：SMEM 结果的等待落在这里而非加载处。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._kv_drain_depths

稳态栅栏用到的计数器，但全部排空。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._lane_id

wave 内的 lane 号（wave32）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._load_seqlen_pair

以 uniform 地址读相邻的两个 i32 作 (start, end)。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._load_sink_logit

读本 lane 所属 head 的 sink logit（softmax 分母多一项 exp(sink)）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._m_tile_idx

本 WG 的 M tile 号（可倒序，让长的因果 tile 先跑）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._o_manager

O 尾声的 LDS 暂存管理器及其空间检查。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._o_pack

把各 d-tile 的 O 累加器并成一个向量值。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._o_unpack

_o_pack 的逆：拆回各 d-tile，并给出 VGPR bank 提示。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._packed_tile_indices

把本 lane 在 (seq, 组内 head) 打包 tile 中的行映射到全局索引。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._pick_num_q_tiles

选每 wave 的 Q tile 数：网格仍能一轮装下时取小的，否则取最大。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._ring_drive

驱动全展开的 LDS→VGPR 环：ds_load 提前若干步发出，喂给 WMMA 流。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._ring_num_prefetch

按环的几何算在途 ds_load 的深度。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._tree_reduce_multi

多个独立列表同步做平衡三叉树归约（行 max / sum）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._warp_id

workgroup 内的 wave 号。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._wg_kv_span

本 WG 要扫的 KV 区间：(M tile 号, 因果偏移, KV 长度, tile 数)。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils._zero_slot

把一个 K|V 的 LDS 槽清零（各拆分半区）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.exp2_fastmath

快速数学标志下的 exp2。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.fadd_fastmath

快速数学标志下的浮点加法。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.fadd_no_reassoc

禁止重结合的浮点加法（保持累加顺序）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.fmax_fastmath

快速数学标志下的浮点 max（NaN 取另一个）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.fmul_fastmath

快速数学标志下的浮点乘法。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.fsub_fastmath

快速数学标志下的浮点减法。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.s_buffer_load

uniform 地读若干元素进 SGPR（s_buffer_load）。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.schedule_bank

gfx1250 的 VGPR bank 提示：请寄存器分配把值放进指定 bank，减少 bank 冲突。

## aiter.ops.flydsl.kernels.fmha_gfx1250.fmha_utils.supports_gqa_ratio

某个 BLOCK_M 能否整除切分这个 GQA 比（路由按它判断）。

## aiter.ops.flydsl.kernels.gemm_a16w16_gfx950_utils

gfx950 BF16 GEMM 的公共工具（块调度 swizzle 等）。

## aiter.ops.flydsl.kernels.gemm_a16w16_gfx950_utils.BlockSwizzle

按 XCD 与 GROUP_M 重排 block 序号的调度器，提高 L2 复用。

## aiter.ops.flydsl.kernels.gemm_a16w16_kernel_gfx1250

gfx1250 BF16 GEMM（ft / ht 策略）的 kernel 模块。

## aiter.ops.flydsl.kernels.gemm_a16w16_kernel_gfx1250.CPOL_DEV

缓存策略位 0x10：设备作用域（SCOPE_DEV）的存储，写出直达设备一致点。

## aiter.ops.flydsl.kernels.kernels_common

kernel 模块共用的小工具：ceildiv、裸指针、kernel 名规范化。

## aiter.ops.flydsl.kernels.kernels_common.LOG2E

常数 log2(e) ≈ 1.4427：exp(x) 写成 exp2(x·log2e)。

## aiter.ops.flydsl.kernels.kernels_common.ceildiv

向上取整除法，保持 Python int 或 DSL 标量的类型。

## aiter.ops.flydsl.kernels.kernels_common.create_llvm_ptr

把地址值变成指定地址空间的 LLVM 裸指针（给原子与 intrinsic 用）。

## aiter.ops.flydsl.kernels.kernels_common.format_kernel_name

把配置拼出的 kernel 名清理成汇编器可接受的符号。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250

gfx1250 MegaMoE 包（dispatch、grouped GEMM、combine），对外一个惰性入口。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.config

gfx1250 MegaMoE 的发射几何与按 token 数分档的调度表。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.config._LANE_MASK

lane 掩码 31（wave32）。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.config._LOG2_WAVE_SIZE

log2(wave 大小) = 5。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.config._WAVE_SIZE

wave 大小 32（gfx1250 是 wave32）。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.types

gfx1250 MegaMoE 的主机侧私有类型与线格式常量。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.types.COMBINE_CHUNK

combine 线格式的一块：256 个元素。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.types.COMBINE_SCALE_BLOCK

combine 线格式里一个 E8M0 尺度管的元素数（MX 块大小 32）。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.types.COMBINE_SCALE_LINE

每块之后的尺度行：128 字节。

## aiter.ops.flydsl.kernels.mega_moe_gfx1250.types.combine_chunk_bytes

一块在线上的字节数：载荷（256·位宽/8）加 128 B 尺度行。

## aiter.ops.flydsl.kernels.mega_moe_tp

张量并行 MegaMoE 的 FlyDSL kernel 包。

## aiter.ops.flydsl.kernels.mega_moe_tp.common

MegaMoE TP 与 SpRsNorm kernel 共用的设备小工具。

## aiter.ops.flydsl.kernels.mega_moe_tp.common.bld

raw buffer load：资源 rs、VGPR 偏移 voff、SGPR 偏移 soff、结果类型 ty。

## aiter.ops.flydsl.kernels.mega_moe_tp.common.bst

raw buffer store：把 val 写到 rs + voff + soff。

## aiter.ops.flydsl.kernels.mega_moe_tp.common.lds_ld

从 LDS 基址 + 字节偏移读一个标量或向量。

## aiter.ops.flydsl.kernels.mega_moe_tp.common.lds_st

向 LDS 基址 + 字节偏移写一个标量或向量。

## aiter.ops.flydsl.kernels.mega_moe_tp.common.rsrc

由 i64 设备地址（和字节数）构造 buffer 资源描述符。

## aiter.ops.flydsl.kernels.minimax_m3_index_score

MiniMax-M3 索引器 decode 打分 kernel（gfx950 版）。

## aiter.ops.flydsl.kernels.minimax_m3_index_score.LOG2E

常数 log2(e)，打分换到 exp2 域。

## aiter.ops.flydsl.kernels.mla_gfx1250

gfx1250 MLA decode kernel 包。

## aiter.ops.flydsl.kernels.moe_fused_route_quant_scatter

融合的 MoE 路由映射 + MX 量化 + scatter 拷贝 + 尺度预洗牌（warp 处理一条 route）。

## aiter.ops.flydsl.kernels.moe_fused_route_quant_scatter._SCALE_RSRC_MAX_BYTES

存活目标描述符的名义字节上限（0x7FFFFFFF）；不存活的给 0，硬件直接丢写。

## aiter.ops.flydsl.kernels.moe_fused_route_quant_scatter._emit_quant_one_k_group

为一个 warp 发射一组 K 方向 MX 块的量化与写出。

## aiter.ops.flydsl.kernels.moe_fused_route_quant_scatter._quant_layout

按特征维、量化模式与 WMMA 复用度算出 MX 块量化和 E8M0 尺度预洗牌的几何。

## aiter.ops.flydsl.kernels.pa_decode.op_lds

PA decode 的 LDS 视图、query 暂存与分页 K / V / 尺度加载。

## aiter.ops.flydsl.kernels.pa_decode.op_lds.Gfx1250Memory

gfx1250 PA decode 的 LDS 分配器：一次分配，按偏移给出各类型指针。

## aiter.ops.flydsl.kernels.pa_decode.op_lds._gptr

把指针重解释成另一元素类型的全局指针。

## aiter.ops.flydsl.kernels.pa_decode.op_merge

gfx1250 PA decode 在 tile kernel 内合并各分区结果。

## aiter.ops.flydsl.kernels.pa_decode.op_merge.Gfx1250PartitionMerge

gfx1250 的分区合并：按 LSE 合并各分区的部分 O。

## aiter.ops.flydsl.kernels.pa_decode.traits

PA decode 的编译期特化与存储布局。

## aiter.ops.flydsl.kernels.pa_decode.traits.KV_COMPUTE_BLOCK

一个 PA 分区（计划 tile）的 token 数 256。

## aiter.ops.flydsl.kernels.pa_decode.traits.LOG2E

常数 log2(e)。

## aiter.ops.flydsl.kernels.pa_decode.traits.MFMA_ACC_ELEMS

每 lane 的 MFMA 累加器元素数（与 MFMA 的 K 无关）。

## aiter.ops.flydsl.kernels.pa_decode.traits.NVFP4_RING

NVFP4 KV 的 wave 私有环槽数 3（2/3/4 槽实测相近，4 槽多 18 KB LDS 且超 256 VGPR）。

## aiter.ops.flydsl.kernels.pa_decode.traits.NVFP4_SLOT_BYTES

NVFP4 环的一个槽 4608 B（32 token 的 K、V 载荷与尺度）。

## aiter.ops.flydsl.kernels.tensor_shim

FlyDSL 张量 / buffer 视图与编译发射的兼容层（_run_compiled、ptr_buf_tensor 等）。

## aiter.ops.flydsl.kernels.tensor_shim.AITER_FLYDSL_KERNARG_PRELOAD

是否给 kernel 加 amdgpu-kernarg-preload（参数预载进 SGPR），默认开。

## aiter.ops.flydsl.kernels.tensor_shim.AITER_FLYDSL_KERNARG_PRELOAD_COUNT

预载进 SGPR 的 kernel 参数个数（环境变量，默认 32）。

## aiter.ops.flydsl.kernels.tensor_shim.GTensor

元素访问由子类提供的张量视图基类（load / store 绑到视图上）。

## aiter.ops.flydsl.kernels.tensor_shim._preload_compiled

只编译、不发射：把 JIT 产物物化进缓存（预热用）。

## aiter.ops.flydsl.kernels.tensor_shim._run_compiled

第一次调用 flyc.compile 编译并执行，之后走缓存的快速发射；键含 specialization_key。

## aiter.ops.flydsl.kernels.tensor_shim._to_raw

把 ArithValue / 数值类型转成裸 ir.Value。

## aiter.ops.flydsl.kernels.tensor_shim.buf_base_i64

取指针、张量或地址的 i64 基址，便于在其上缩窄描述符。

## aiter.ops.flydsl.kernels.tensor_shim.buf_copy_load

从 buffer 视图读一个向量单元，可带显式缓存策略。

## aiter.ops.flydsl.kernels.tensor_shim.buf_copy_store

向 buffer 视图写一个向量单元，可带显式缓存策略。

## aiter.ops.flydsl.kernels.tensor_shim.buf_load_scalar

wave 统一地读若干 dword，结果直接落在 SGPR（s_buffer_load）。

## aiter.ops.flydsl.kernels.tensor_shim.ptr_buf_tensor

把指针包成 buffer 资源（V#）支撑的张量视图，可用 t[i] / fx.slice 索引。

## aiter.ops.flydsl.kernels.tensor_shim.ptr_rsrc

把 fx.Pointer 参数转成 buffer 资源描述符，记录字节数可运行时给出。

## aiter.ops.flydsl.kernels.utils

kernel 公共小工具。

## aiter.ops.flydsl.kernels.utils.rcp_f32

f32 快速倒数（v_rcp_f32，近似 1 ulp）。

## aiter.ops.triton

aiter 的 Triton kernel 包。

## aiter.ops.triton.utils

Triton kernel 的公共工具。

## aiter.ops.triton.utils.types

dtype 工具：按架构选 FP8 类型等。

## aiter.ops.triton.utils.types.get_fp8_e4m3_dtype

返回当前架构的 FP8 E4M3 dtype（gfx942 为 fnuz，gfx950 / gfx1250 为 OCP fn）。

## aiter.utility

aiter 的通用工具包。

## aiter.utility.mx_types

MX 格式的尺度舍入模式与 dtype 枚举（与 C++ 端一一对应）。

## aiter.utility.mx_types.MX_DEFAULT_ROUND_MODE

MX 量化求 E8M0 尺度时的默认舍入模式（RoundUp：尺度向上取，量化值不溢出）。

## aiter.utility.mx_types.MxDtypeInt

MX 元素类型的整数枚举（对应 C++ MxDtype）。

## aiter.utility.mx_types.MxDtypeInt.FP4_E2M1

MX 元素类型：FP4 E2M1（= 0）。

## aiter.utility.mx_types.MxDtypeInt.FP8_E4M3

MX 元素类型：OCP FP8 E4M3（= 1）。

## aiter.utility.mx_types.MxDtypeInt.FP8_E4M3_FNUZ

MX 元素类型：FP8 E4M3 FNUZ（= 2，gfx942 用）。

## aiter.utility.mx_types.MxScaleRoundModeInt

MX 尺度舍入模式的整数枚举（对应 C++ MxScaleRoundMode）。

## aiter.utility.mx_types.MxScaleRoundModeInt.Ceil

尺度舍入：取上整（= 3）。

## aiter.utility.mx_types.MxScaleRoundModeInt.Even

尺度舍入：就近取偶（= 2）。

## aiter.utility.mx_types.MxScaleRoundModeInt.RoundDown

尺度舍入：向下（= 0，OCP 规范的 floor(log2 amax) 做法）。

## aiter.utility.mx_types.MxScaleRoundModeInt.RoundUp

尺度舍入：向上（= 1，保证 amax / 尺度不超过元素类型的最大值）。

## collections

标准库容器类型模块。

## collections.abc

容器抽象基类模块。

## collections.abc.Callable

可调用对象的抽象类型，用在类型注解里。

## collections.namedtuple

生成带字段名的 tuple 子类。

## contextlib

with 语句工具模块。

## contextlib.contextmanager

把生成器函数变成上下文管理器的装饰器。

## dataclasses

数据类模块。

## dataclasses.dataclass

按类型注解自动生成 __init__ / __eq__ 等方法的类装饰器。

## enum

枚举类型模块。

## enum.IntEnum

成员同时是 int 的枚举基类。

## flydsl

FlyDSL：AMD 的 Python GPU kernel DSL（基于 MLIR，CuTe 风格的 layout 代数）。

## flydsl._mlir

FlyDSL 内置的 MLIR Python 绑定。

## flydsl._mlir.dialects

MLIR 方言的 Python 绑定集合。

## flydsl._mlir.dialects.arith

MLIR arith 方言（整数 / 浮点算术）。

## flydsl._mlir.dialects.arith.minui

无符号整数 min。

## flydsl._mlir.dialects.llvm

MLIR LLVM 方言（指针、inline asm、intrinsic 调用）。

## flydsl._mlir.dialects.llvm.InlineAsmOp

LLVM inline asm 操作：直接嵌入汇编文本。

## flydsl._mlir.dialects.llvm.IntToPtrOp

整数转指针操作。

## flydsl._mlir.dialects.llvm.PointerType

LLVM 指针类型（带地址空间，如 ptr<3> 为 LDS）。

## flydsl._mlir.dialects.llvm.PointerType.get

按地址空间构造 LLVM 指针类型。

## flydsl._mlir.dialects.llvm.call_intrinsic

按名字调用 LLVM intrinsic（如 llvm.amdgcn.*）。

## flydsl._mlir.dialects.llvm.inline_asm

生成一条 inline asm（可声明有副作用，给出约束串）。

## flydsl._mlir.dialects.llvm.mlir_undef

生成未定义值（undef），常作向量拼装的初值。

## flydsl._mlir.dialects.memref

MLIR memref 方言。

## flydsl._mlir.dialects.memref.extract_aligned_pointer_as_index

取 memref 底层对齐指针的地址（index 类型）。

## flydsl._mlir.dialects.rocdl

MLIR ROCDL 方言（AMD GPU 专用指令）。

## flydsl._mlir.dialects.rocdl.cvt_scalef32_2xpk16_fp6_f32

把 32 个 f32 乘尺度后转成打包的 FP6（两段 16 个）。

## flydsl._mlir.ir

MLIR 核心 IR 的 Python 绑定（Type、Attribute、Value）。

## flydsl._mlir.ir.Attribute

MLIR 属性。

## flydsl._mlir.ir.Attribute.parse

从文本解析 MLIR 属性。

## flydsl._mlir.ir.MemRefType

MLIR memref 类型。

## flydsl._mlir.ir.Type

MLIR 类型。

## flydsl._mlir.ir.Type.parse

从文本形式解析 MLIR 类型，如 !llvm.ptr<8>。

## flydsl.compiler

FlyDSL 编译器入口：jit、kernel 装饰器与指针参数构造。

## flydsl.compiler.from_c_void_p

把裸设备地址包成指定元素类型的 FlyDSL 指针参数。

## flydsl.compiler.jit

主机侧 launcher 函数的 JIT 装饰器：追踪后编译，调用即发射。

## flydsl.compiler.kernel

GPU kernel 函数的装饰器（可给已知 block 大小）。

## flydsl.expr

FlyDSL 的 kernel 表达式 API（数值类型、layout、拷贝 / MMA atom、指针）。

## flydsl.expr.AddressSpace

地址空间枚举（Global = 显存，Shared = LDS）。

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

## flydsl.expr.FastMathFlags

浮点快速数学标志位。

## flydsl.expr.FastMathFlags.afn

允许近似函数（如快速 exp / log）。

## flydsl.expr.FastMathFlags.arcp

允许用倒数代替除法。

## flydsl.expr.FastMathFlags.contract

允许把乘加合并为 FMA。

## flydsl.expr.FastMathFlags.nnan

假设没有 NaN。

## flydsl.expr.FastMathFlags.nsz

不区分 ±0。

## flydsl.expr.FastMathFlags.reassoc

允许重结合（改变求和顺序）。

## flydsl.expr.Float16

float16 数值类型。

## flydsl.expr.Float32

float32 数值类型。

## flydsl.expr.Float32.ir_type

Float32 对应的 MLIR 类型 f32。

## flydsl.expr.Float4E2M1FN

FP4 E2M1 数值类型（MXFP4 / NVFP4 的元素）。

## flydsl.expr.Float8E4M3FN

OCP FP8 E4M3 数值类型。

## flydsl.expr.Index

MLIR index 类型的数值包装（地址与循环计数）。

## flydsl.expr.Int16

int16 数值类型。

## flydsl.expr.Int16.ir_type

Int16 对应的 MLIR 类型 i16。

## flydsl.expr.Int32

int32 数值类型（标量或寄存器值）。

## flydsl.expr.Int32.ir_type

Int32 对应的 MLIR 类型 i32。

## flydsl.expr.Int32.width

Int32 的位宽 32。

## flydsl.expr.Int64

int64 数值类型（64 位地址常用）。

## flydsl.expr.Int64.ir_type

Int64 对应的 MLIR 类型 i64。

## flydsl.expr.Int8

int8 数值类型。

## flydsl.expr.Int8.ir_type

Int8 对应的 MLIR 类型 i8。

## flydsl.expr.Pointer

FlyDSL 指针（带元素类型与地址空间）。

## flydsl.expr.PointerType

FlyDSL 指针类型（元素类型、地址空间、对齐）。

## flydsl.expr.PointerType.get

构造指针类型：元素类型、地址空间、对齐。

## flydsl.expr.SharedAllocator

LDS 分配器：静态模式下每次 allocate 得到一个固定偏移的结构。

## flydsl.expr.Stream

kernel 发射用的异步队列句柄（None 为默认流）。

## flydsl.expr.Tensor

FlyDSL 张量（迭代器 + layout）。

## flydsl.expr.Uint32

uint32 数值类型。

## flydsl.expr.Uint64

uint64 数值类型。

## flydsl.expr.Uint8

uint8 数值类型（字节视图）。

## flydsl.expr.UniversalCopy

通用拷贝操作类型：按给定位宽逐线程 load / store，配合 make_copy_atom 用。

## flydsl.expr.Vector

线程私有的寄存器向量（vector<N x T>），可逐元素算术、bitcast 与转换。

## flydsl.expr.Vector.filled

构造一个所有元素同值的寄存器向量。

## flydsl.expr.Vector.from_elements

由若干标量拼出寄存器向量。

## flydsl.expr.Vector.make_type

按形状与 dtype 返回扁平的 MLIR 向量类型。

## flydsl.expr.add_offset

把指针移动若干个元素。

## flydsl.expr.arith

arith 方言 API：运算符重载与函数式构造。

## flydsl.expr.arith._to_raw

把 DSL 值转成裸 ir.Value。

## flydsl.expr.arith.addi

整数加法（可带溢出标志）。

## flydsl.expr.arith.bitcast

等位宽的整数 / 浮点按位重解释。

## flydsl.expr.arith.constant

创建常量值（可指定 MLIR 类型或 index）。

## flydsl.expr.arith.index_cast

index 与整数类型之间的转换。

## flydsl.expr.arith.muli

整数乘法。

## flydsl.expr.arith.select

按布尔条件在两个值间选择（逐 lane 的 v_cndmask）。

## flydsl.expr.arith.subf

浮点减法（可带快速数学标志）。

## flydsl.expr.as_ir_value

把任意 DSL 值转成裸 ir.Value 的标准转换器。

## flydsl.expr.atom_set_value

设置拷贝 / MMA atom 的一个运行时字段（如 TDM 的 workgroup_mask）。

## flydsl.expr.barrier

workgroup 屏障（gpu.barrier 的再导出）。

## flydsl.expr.block_idx

workgroup 在网格中的坐标（.x / .y / .z）。

## flydsl.expr.block_idx.x

workgroup 的 x 坐标。

## flydsl.expr.block_idx.y

workgroup 的 y 坐标。

## flydsl.expr.ceildiv

整数向上取整除法。

## flydsl.expr.const_expr

标记编译期条件：if const_expr(x) 在追踪时求值，只生成一个分支。

## flydsl.expr.constant_vector

创建所有元素相同的常量向量。

## flydsl.expr.copy

用拷贝 atom 把 src 张量拷到 dst（可带谓词）。

## flydsl.expr.copy_atom_call

对一对 src / dst 片段调用一次拷贝 atom。

## flydsl.expr.ctpop

统计整数中 1 的位数。

## flydsl.expr.cttz

统计整数末尾 0 的个数。

## flydsl.expr.exp2

以 2 为底的指数（可带快速数学标志）。

## flydsl.expr.fastmath

在 with 块内给浮点运算加快速数学标志。

## flydsl.expr.fma

融合乘加 a·b + c。

## flydsl.expr.full

创建填满同一值的寄存器向量。

## flydsl.expr.gemm

对寄存器 tile 做矩阵乘，静态展开 M / N / K，调用 MMA atom。

## flydsl.expr.generic_load

经指针读标量或向量，可指定原子序与同步作用域。

## flydsl.expr.get_iter

取 memref / 张量的迭代器（指针）。

## flydsl.expr.gpu

GPU 内建：线程 / block 索引、屏障、地址空间。

## flydsl.expr.gpu.barrier

workgroup 屏障（s_barrier，带 LDS 栅栏）。

## flydsl.expr.gpu.block_id

当前 block 在网格中沿某一维的序号。

## flydsl.expr.gpu.grid_dim

网格每一维的 block 数。

## flydsl.expr.gpu.grid_dim.y

网格 y 维的 block 数。

## flydsl.expr.gpu.grid_dim.z

网格 z 维的 block 数。

## flydsl.expr.gpu.thread_id

当前线程在 block 内沿某一维的序号。

## flydsl.expr.grid_dim

网格各维的 block 数（.x / .y / .z）。

## flydsl.expr.grid_dim.x

网格 x 维的 block 数。

## flydsl.expr.grid_dim.z

网格 z 维的 block 数。

## flydsl.expr.index_cast

index 与整数类型之间的转换。

## flydsl.expr.inttoptr

把整数地址解释成指定类型的指针。

## flydsl.expr.log2

以 2 为底的对数。

## flydsl.expr.logical_divide

按除数 layout 把 layout 切成 (块内, 块间) 两层。

## flydsl.expr.make_copy_atom

由拷贝操作类型与元素类型构造拷贝 atom。

## flydsl.expr.make_fragment_like

按给定张量的形状在寄存器里建同形片段。

## flydsl.expr.make_layout

由 shape 与 stride 构造 layout（坐标 → 偏移）。

## flydsl.expr.make_layout_tv

由线程 layout 与值 layout 的 raked 积构造 TV layout。

## flydsl.expr.make_mma_atom

由 MMA 操作类型构造 MMA atom。

## flydsl.expr.make_rmem_tensor

在寄存器里建一个给定形状 / layout 与类型的张量。

## flydsl.expr.make_tiled_copy

由拷贝 atom、TV layout 与 tile 形状构造分块拷贝。

## flydsl.expr.make_view

把迭代器（指针）和 layout 组合成张量视图。

## flydsl.expr.math

MLIR math 方言的薄封装（exp2、log、rsqrt …）。

## flydsl.expr.math.absf

浮点绝对值。

## flydsl.expr.math.log

自然对数。

## flydsl.expr.math.rsqrt

平方根倒数（RMSNorm 用）。

## flydsl.expr.max

类型提升后的最大值（浮点传播 NaN）。

## flydsl.expr.maxnumf

浮点最大值，一侧为 NaN 时取另一侧（libm fmax）。

## flydsl.expr.memref_load_vec

把 memref（寄存器张量）整体读成一个向量。

## flydsl.expr.memref_store_vec

把一个向量整体写进 memref（寄存器张量）。

## flydsl.expr.meta

FlyDSL 的元编程工具（源码位置追踪等）。

## flydsl.expr.meta.dsl_loc_tracing

给原语生成的操作附上 Python 源码位置。

## flydsl.expr.min

类型提升后的最小值。

## flydsl.expr.minnumf

浮点最小值，一侧为 NaN 时取另一侧（libm fmin）。

## flydsl.expr.num_warp_threads

编译目标的每 wave 线程数（gfx1250 为 32）。

## flydsl.expr.ptr_load

经指针读一个标量或向量（默认元素类型）。

## flydsl.expr.ptr_store

经指针写一个值（类型须与指针元素类型一致）。

## flydsl.expr.ptrtoint

取指针底层的整数地址。

## flydsl.expr.range_constexpr

编译期展开的 range：循环在追踪时完全展开。

## flydsl.expr.recast_iter

把指针 / 迭代器重解释成另一元素类型（如 reinterpret_cast）。

## flydsl.expr.rocdl

ROCDL 扩展：AMD GPU 专用指令（WMMA、TDM、lane 操作、调度提示）。

## flydsl.expr.rocdl.BufferCopy128b

128 位 buffer 拷贝的操作类型。

## flydsl.expr.rocdl.BufferCopy32b

32 位 buffer 拷贝的操作类型。

## flydsl.expr.rocdl.BufferCopy64b

64 位 buffer 拷贝的操作类型。

## flydsl.expr.rocdl.TensorLoad

CDNA5 TDM 的 Global→LDS DMA 操作（TENSOR_LOAD_TO_LDS），可设多播的 workgroup_mask。

## flydsl.expr.rocdl.TensorStore

CDNA5 TDM 的 LDS→Global DMA 操作（TENSOR_STORE_FROM_LDS）。

## flydsl.expr.rocdl.WMMA

按架构构造 WMMA atom（给出 M / N / K 与 A / B / 累加类型）。

## flydsl.expr.rocdl.WMMAScale

构造 gfx1250 带 E8M0 块缩放的 WMMA atom（f8 / f6 / f4 操作数）。

## flydsl.expr.rocdl.ballot

wave 投票：每个 lane 的谓词组成一个位掩码（wave32 为 i32）。

## flydsl.expr.rocdl.cdna5

CDNA5 / gfx1250 的 ROCDL atom 构造器（TDM 分块拷贝等）。

## flydsl.expr.rocdl.cdna5.make_tiled_tdm_atom

构造 wave 作用域的 TDM 拷贝 atom 及其坐标张量（一个 wave 一次发射搬一块 tile）。

## flydsl.expr.rocdl.cdna5.tdm_partition

按 wave 坐标把 (TDM_Tile, …) 张量切成 (shared, global) 两侧的分区。

## flydsl.expr.rocdl.cluster

gfx1250 workgroup cluster 工具：cluster 屏障、位置、多播。

## flydsl.expr.rocdl.cluster.cluster_barrier

workgroup + cluster 两级屏障（每个 WG 一个 wave 发信号）。

## flydsl.expr.rocdl.cluster.cluster_signal_once_per_wg

每个 WG 只由一个 wave 发 cluster 屏障信号。

## flydsl.expr.rocdl.cluster.cluster_wait

等待 cluster 用户屏障。

## flydsl.expr.rocdl.cluster.compute_cluster_position

计算本 WG 在 cluster 内的 (行, 列) 位置。

## flydsl.expr.rocdl.cluster_workgroup_id_z

本 WG 在 cluster 内沿 z 的位置（SGPR）。

## flydsl.expr.rocdl.cvt_pk_f32_fp8

把一个 i32 里的两个 FP8 解包成 2 个 f32（word_sel 选高低半字）。

## flydsl.expr.rocdl.cvt_pk_fp8_f32

把两个 f32 转成 FP8，写进 old 的高或低半字。

## flydsl.expr.rocdl.cvt_scale_pk8_f32_fp4

8 个 FP4 按 E8M0 尺度解码成 8 个 f32（gfx1250）。

## flydsl.expr.rocdl.cvt_scale_pk8_f32_fp8

8 个 FP8 按 E8M0 尺度解码成 8 个 f32（gfx1250）。

## flydsl.expr.rocdl.cvt_scalef32_pk8_fp4_bf16

8 个 bf16 乘尺度后转成打包的 FP4（一条指令，gfx1250）。

## flydsl.expr.rocdl.cvt_scalef32_pk8_fp8_f32

8 个 f32 乘尺度后转成打包的 FP8（一条指令，gfx1250）。

## flydsl.expr.rocdl.cvt_scalef32_pk_fp8_bf16

2 个 bf16 除以尺度后转成 FP8，写进目标的高或低半字。

## flydsl.expr.rocdl.disable_xdl_arb_stall

关掉 WMMA 多周期仲裁停顿（SCHED_MODE 位 2）。

## flydsl.expr.rocdl.ds_bpermute

lane 间反向置换（拉取）：每个 lane 读取指定 lane 的值，走 LDS 置换硬件。

## flydsl.expr.rocdl.ds_load_tr8_b64

从 LDS 读 8 位矩阵并在行 / 列主序间转置。

## flydsl.expr.rocdl.exp2

硬件 v_exp_f32（2 的幂，近似）。

## flydsl.expr.rocdl.fmed3

三个浮点数的中位数（一条指令完成 clamp）。

## flydsl.expr.rocdl.global_load_async_to_lds_b128

异步把 128 位从全局内存拷进 LDS（不经 VGPR，asynccnt 计数）。

## flydsl.expr.rocdl.global_load_async_to_lds_b32

异步把 32 位从全局内存拷进 LDS。

## flydsl.expr.rocdl.make_buffer_tensor

由全局指针张量构造 buffer 资源支撑的张量（硬件越界检查）。

## flydsl.expr.rocdl.mbcnt_lo

数本 lane 之前（低位）掩码中为 1 的 lane 个数，用于 wave 内压缩编号。

## flydsl.expr.rocdl.mfma_f32_16x16x16bf16_1k

MFMA 16×16×16 bf16（gfx9）。

## flydsl.expr.rocdl.mfma_f32_16x16x32_bf16

MFMA 16×16×32 bf16（gfx950）。

## flydsl.expr.rocdl.mfma_f32_16x16x32_fp8_fp8

MFMA 16×16×32 fp8（gfx942 / gfx950）。

## flydsl.expr.rocdl.mfma_scale_f32_16x16x128_f8f6f4

带块缩放的 MFMA 16×16×128 f8/f6/f4（gfx950）。

## flydsl.expr.rocdl.perm_b32

按选择码从两个 i32 的字节中拼出一个 i32（v_perm_b32）。

## flydsl.expr.rocdl.permlanex16

在两个 16-lane 半区间按选择码交换数据（wave32 的跨半区 shuffle）。

## flydsl.expr.rocdl.rcp

硬件倒数 v_rcp（近似）。

## flydsl.expr.rocdl.readfirstlane

读第一个活跃 lane 的值，结果为 wave 统一值（SGPR）。

## flydsl.expr.rocdl.readlane

读指定 lane 的值，结果为 wave 统一值。

## flydsl.expr.rocdl.s_barrier_signal

按 id 发出屏障信号（拆分屏障的前半，gfx1250）。

## flydsl.expr.rocdl.s_barrier_wait

按 id 等待屏障（拆分屏障的后半）。

## flydsl.expr.rocdl.s_nop

插入若干周期的空操作。

## flydsl.expr.rocdl.s_setprio

设置 wave 的调度优先级。

## flydsl.expr.rocdl.s_wait_asynccnt

等在途的异步 global→LDS 拷贝降到给定个数。

## flydsl.expr.rocdl.s_wait_dscnt

等在途的 LDS 操作降到给定个数。

## flydsl.expr.rocdl.s_wait_storecnt

等在途的存储降到给定个数。

## flydsl.expr.rocdl.s_wait_tensorcnt

等在途的 TDM 操作降到给定个数。

## flydsl.expr.rocdl.sched_barrier

调度屏障：限制编译器跨此点移动哪些类指令。

## flydsl.expr.rocdl.sched_dsrd

调度组提示：接下来放 cnt 条 LDS 读。

## flydsl.expr.rocdl.sched_group_barrier

调度组屏障：按掩码类与个数排出指令交织顺序。

## flydsl.expr.rocdl.sched_mfma

调度组提示：接下来放 cnt 条矩阵指令。

## flydsl.expr.rocdl.sched_vmem

调度组提示：接下来放 cnt 条访存指令。

## flydsl.expr.rocdl.tanh

硬件 tanh。

## flydsl.expr.rocdl.tdm_ops

gfx1250 TDM 操作：2D 描述符构造、加载、存储、gather 与等待。

## flydsl.expr.rocdl.tdm_ops.TDMDescriptor2D

2D TDM 描述符：GROUP0（地址、LDS 地址、谓词）与 GROUP1（形状、步长、tile、padding）。

## flydsl.expr.rocdl.tdm_ops.compute_padding_encoding

按 padding 间隔与长度算 TDM 描述符的 padding 位段（防 LDS bank 冲突）。

## flydsl.expr.rocdl.tdm_ops.compute_warp_distribution

把一块 tile 分给多个 wave 时，每个 wave 的子 tile 形状。

## flydsl.expr.rocdl.tdm_ops.make_tensor_descriptor_2d

构造 2D TDM 描述符：全局指针、LDS 目标、偏移、张量形状、步长、tile 形状。

## flydsl.expr.rocdl.tdm_ops.memref_dialect

tdm_ops 内部用的 memref 方言别名。

## flydsl.expr.rocdl.tdm_ops.tensor_load_2d

发射一次 TDM 2D 异步加载（Global→LDS）。

## flydsl.expr.rocdl.tdm_ops.tensor_load_gather

发射一次 TDM gather 加载：按行索引搬行（Global→LDS）。

## flydsl.expr.rocdl.tdm_ops.tensor_store_2d

发射一次 TDM 2D 异步存储（LDS→Global）。

## flydsl.expr.rocdl.tdm_ops.tensor_wait

等待在途 TDM 操作降到给定个数（s_wait_tensorcnt）。

## flydsl.expr.rocdl.tdm_ops.update_tensor_descriptor_2d_addr64

在描述符里把 64 位全局地址前移 delta（进位安全）。

## flydsl.expr.rocdl.tensor_store_from_lds

TDM 的 5 组描述符底层存储指令：LDS → Global。

## flydsl.expr.rocdl.wave_id

wave 在 workgroup 内的序号（SGPR，取自 TTMP8）。

## flydsl.expr.rocdl.wmma_f32_16x16x128_fp8_fp8

WMMA 16×16×128 FP8（无缩放，gfx1250）。

## flydsl.expr.rocdl.wmma_f32_16x16x32_bf16

WMMA 16×16×32 bf16（f32 累加）。

## flydsl.expr.rocdl.wmma_f32_16x16x32_f16

WMMA 16×16×32 f16（f32 累加）。

## flydsl.expr.rocdl.wmma_f32_16x16x64_fp8_fp8

WMMA 16×16×64 FP8（f32 累加）。

## flydsl.expr.rocdl.wmma_scale16_f32_16x16x128_f8f6f4

带块缩放的 WMMA 16×16×128，每 16 个元素一个尺度（NVFP4 的 E4M3 尺度）。

## flydsl.expr.rocdl.wmma_scale_f32_16x16x128_f8f6f4

带 E8M0 块缩放的 WMMA 16×16×128 f8 / f6 / f4（每 32 元素一个尺度）。

## flydsl.expr.rocdl.wmma_scale_f32_32x16x128_f4

带 E8M0 块缩放的 WMMA 32×16×128 FP4（一条指令出 32 行）。

## flydsl.expr.slice

按坐标切片：坐标为 None 的维保留，其余维固定。

## flydsl.expr.struct

定义复合类型的装饰器（字段按声明顺序排布，常用来描述一块 LDS 的布局）。

## flydsl.expr.tdm_ops

FlyDSL 的 TDM 接口模块（flydsl.expr 再导出的 rocdl.tdm_ops）。

## flydsl.expr.tdm_ops.tensor_wait

等待在途 TDM 操作降到给定个数（s_wait_tensorcnt）。

## flydsl.expr.thread_idx

线程在 workgroup 内的坐标（.x / .y / .z）。

## flydsl.expr.thread_idx.x

线程的 x 坐标。

## flydsl.expr.typing

FlyDSL 的类型系统模块（数值类型、Vector、Constexpr、T）。

## flydsl.expr.typing.Constexpr

编译期常量参数的注解：值进入特化，不作运行时参数。

## flydsl.expr.typing.Int32

int32 数值类型（typing 模块中的定义）。

## flydsl.expr.typing.Int64

int64 数值类型（typing 模块中的定义）。

## flydsl.expr.typing.ReductionOp

归约操作枚举。

## flydsl.expr.typing.ReductionOp.ADD

加法归约。

## flydsl.expr.typing.ReductionOp.MAX

最大值归约。

## flydsl.expr.typing.T

MLIR 类型构造器集合（T.i32、T.f32、T.vec(n, t) …）。

## flydsl.expr.typing.T.bf16

MLIR bf16 类型。

## flydsl.expr.typing.T.f16

MLIR f16 类型。

## flydsl.expr.typing.T.f32

MLIR f32 类型。

## flydsl.expr.typing.T.f32x2

MLIR vector<2xf32> 类型。

## flydsl.expr.typing.T.f32x4

MLIR vector<4xf32> 类型。

## flydsl.expr.typing.T.i16

MLIR i16 类型。

## flydsl.expr.typing.T.i32

MLIR i32 类型。

## flydsl.expr.typing.T.i64

MLIR i64 类型。

## flydsl.expr.typing.T.i8

MLIR i8 类型。

## flydsl.expr.typing.T.index

MLIR index 类型。

## flydsl.expr.typing.T.vec

构造 MLIR 向量类型 vector<n x t>。

## flydsl.expr.typing.Vector

线程私有的寄存器向量（vector<N x T>），带 shape 与 dtype，可做逐元素算术、bitcast 与 to(dtype) 转换。

## flydsl.expr.typing.Vector.filled

构造一个所有元素同值的寄存器向量。

## flydsl.expr.typing.Vector.from_elements

由若干标量拼出寄存器向量。

## flydsl.expr.typing.as_ir_value

把 DSL 值转成裸 ir.Value。

## flydsl.expr.utils

FlyDSL 表达式工具子包。

## flydsl.expr.utils.arith

arith 相关的转换工具。

## flydsl.expr.utils.arith._to_raw

把 ArithValue / 数值类型转成裸 ir.Value。

## flydsl.expr.zipped_divide

按 tile 切分 layout，并把块内各维与块间各维分别打包。

## flydsl.runtime

FlyDSL 运行时：设备与 GPU 架构探测。

## flydsl.runtime.device

FlyDSL 运行时的设备工具模块。

## flydsl.runtime.device.get_rocm_arch

返回当前 ROCm GPU 架构名（小写，如 gfx1250）。

## functools

高阶函数与缓存工具模块。

## functools.cache

不限大小的记忆化缓存装饰器（编译产物、配置按参数缓存）。

## functools.lru_cache

带容量上限的 LRU 记忆化装饰器。

## math

Python 标准数学函数模块（主机侧算 tile、对齐与常数）。

## math.e

自然常数 e。

## math.lcm

最小公倍数（主机侧求对齐粒度）。

## math.log2

以 2 为底的对数（主机侧求 2 的幂次）。

## mori

AMD 的 GPU 通信库 mori。

## mori.cco

mori 的集合通信（cco）包：对称内存窗口、信号与 GDA / LSA 接口。

## mori.cco.device

cco 给 DSL kernel 用的设备侧绑定。

## mori.cco.device.flydsl

cco 的 FlyDSL 设备绑定：在 kernel 里取对端地址、发信号。

## mori.cco.device.flydsl.Window

cco 对称内存窗口的句柄：lsa_ptr(pe, off) 给出对端同一偏移处可直接读写的地址。

## numpy

NumPy 数值计算库（主机侧算常数用）。

## numpy.float32

NumPy 的 32 位浮点标量类型。

## os

操作系统接口模块（这里只读环境变量）。

## os.environ

进程环境变量映射（AITER_* 开关在这里读）。

## os.environ.get

读一个环境变量，缺省时返回默认值。

## torch

PyTorch 张量库。

## torch.bfloat16

PyTorch 的 bfloat16 dtype。

## torch.cuda

PyTorch 的 GPU 设备与流接口（ROCm 下同名）。

## torch.cuda.current_stream

返回当前设备上正在使用的流；kernel 在它上面发射。

## torch.cuda.device

切换当前 GPU 设备的上下文管理器。

## torch.cuda.get_device_properties

查询设备属性（CU 数、LDS 大小、gcnArchName 等）。

## torch.empty

分配未初始化的张量。

## torch.float16

PyTorch 的 float16 dtype。

## torch.float32

PyTorch 的 float32 dtype。

## torch.int32

PyTorch 的 int32 dtype。

## torch.is_tensor

判断对象是否为 torch.Tensor。

## torch.uint8

PyTorch 的 uint8 dtype（FP4 / FP8 / E8M0 的原始字节常用它承载）。

## types

内建类型名称模块。

## types.SimpleNamespace

按关键字参数建属性的简单对象，用来打包配置。

## typing

类型注解模块。

## typing.NamedTuple

带类型注解字段的 namedtuple 基类。
