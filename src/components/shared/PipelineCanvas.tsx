import React, { useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  ArrowDown,
  ArrowLeft,
  ArrowLeftRight,
  ArrowRight,
  ArrowUpDown,
  Check,
  ChevronDown,
  FileText,
  Info,
  LocateFixed,
  Minus,
  Play,
  Plus,
  ShieldAlert,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import { AtomicCapability, ReportTemplate } from '../../store/useEvalsStore';
import { PixelSpinner } from '../icons/BrandAndPixelIcons';
import {
  cn,
  MemphisButton,
  MemphisModal,
  ModalCloseButton,
  SPRING_DAMPED,
  SPRING_MODAL,
} from '../ui/MemphisPrimitives';

interface DragPayload {
  fromLayerIdx: number;
  capId: string;
}

interface CapRichDetail {
  brief: string;
  detail: string;
  checks: string[];
  output: string;
}

/** Rich fallback descriptions so every capability card shows a clear brief + full detail modal */
const CAP_DETAIL_MAP: Record<string, CapRichDetail> = {
  'cap-dual': {
    brief: '主模型与参评模型独立审阅变更 Diff，交叉比对并发、安全与逻辑缺陷。',
    detail:
      '通过双模型或多模型独立盲审代码变更集，对锁顺序、幂等性、越权风险及隐藏逻辑分支进行交叉质证，仅高共识或高危问题触发阻断，大幅降低单模型幻觉误报。',
    checks: ['跨表加锁顺序与死锁路径识别', '鉴权越权与敏感数据泄露扫描', '多模型结论一致性仲裁打分'],
    output: '输出结构化缺陷表（文件路径、P0–P2 等级、双模型共识度与修复建议）。',
  },
  'cap-fact': {
    brief: '对照代码原文与需求规格书，逐条核验上游审阅结论是否存在假阳性。',
    detail:
      '接收前序阶段产出的缺陷列表（priorFindings）并回溯真实源码上下文与附件需求文档，逐条验证行号、变量名与调用链是否真实存在，自动过滤模型臆造的误报。',
    checks: ['缺陷行号与符号真实性反查', '需求规格文档条款逐项对齐', '假阳性剔除与置信度标注'],
    output: '输出核验通过清单与剔除误报明细，直接提升最终报告可信度。',
  },
  'cap-lint': {
    brief: '通过 AST 静态扫描规范问题、死代码、调试残留与硬编码敏感密钥。',
    detail:
      '秒级静态扫描变更文件与项目源码，检测语法/风格规范、未使用变量、遗留调试语句、硬编码密钥与 .skills 发布卫生红线，适合放在第一阶段作为低成本准入熔断门禁。',
    checks: ['AST 静态语法与规范扫描', '硬编码密钥与调试残留排查', '.skills 发布卫生红线核验'],
    output: '输出规范问题明细、严重级别与是否触发熔断状态。',
  },
  'cap-sec': {
    brief: '结合安全静态引擎与 LLM 深度审计 OWASP 漏洞、注入与越权风险。',
    detail:
      '对变更代码执行静态安全漏洞扫描（SQL 注入、命令注入、不安全反序列化、硬编码凭证等），并结合大模型上下文分析鉴权绕过、IDOR 越权与敏感信息外泄路径。',
    checks: ['静态安全漏洞引擎扫描', '接口鉴权与越权访问审计', 'OWASP Top 10 与注入风险定位'],
    output: '输出安全缺陷分级清单（P0–P2）、定位行号与加固建议。',
  },
  'cap-sca': {
    brief: '解析多语言依赖清单与锁文件，排查已知 CVE/GHSA 与供应链投毒风险。',
    detail:
      '自动扫描仓库内的 Python（pyproject.toml / uv.lock / requirements.txt）、npm（package.json / package-lock.json）与 Go（go.mod）依赖清单，联网查询 OSV 开源漏洞库匹配已知 CVE，并检查未锁版本通配符、明文 HTTP 镜像源与锁文件缺失等供应链卫生问题。',
    checks: ['多语言依赖与锁文件自动解析', 'OSV 开源漏洞库 CVE / GHSA 匹配', '通配符版本与缺失锁文件供应链审计'],
    output: '输出漏洞清单（CVE 编号、影响包版本、严重级别）与升级修复建议。',
  },
  'cap-eq': {
    brief: '基于接口契约自动划分有效/无效等价类，生成并执行黑盒回归用例。',
    detail:
      '结合需求文档与接口参数定义自动拆分输入域等价类，覆盖正常业务流、非法参数与异常状态码组合，在隔离环境中批量执行断言校验。',
    checks: ['有效等价类核心路径覆盖', '无效参数与异常状态码拦截', '响应结构与字段契约断言'],
    output: '输出等价类用例通过率、失败样本与断言差异快照。',
  },
  'cap-bound': {
    brief: '基于 OpenAPI 契约执行极值、零值、畸形载荷模糊测试与边界爆破。',
    detail:
      '针对金额、库存、分页、时间窗等临界点构造 0、负数、最大精度、超长字符串及 Schema 边界载荷，自动验证服务在极端输入下是否出现 500 崩溃、精度丢失或越界溢出。',
    checks: ['零值/负值/极大值边界输入', 'OpenAPI 驱动异常载荷 Fuzz', '5xx 崩溃与未捕获异常拦截'],
    output: '输出边界用例执行矩阵与异常边界复现载荷。',
  },
  'cap-contract': {
    brief: '自动发现并校验 OpenAPI 契约合法性，识别破坏性字段变更与影响面。',
    detail:
      '解析仓库中的 OpenAPI / Swagger 契约文档并校验结构规范，结合当前提交 Diff 分析必填字段变更、响应结构破坏与下游调用方影响面，阻断未声明的破坏性接口改动。',
    checks: ['OpenAPI 文档自动发现与校验', '请求/响应字段破坏性变更检测', '受影响下游接口与调用链评估'],
    output: '输出契约合规结论、破坏性变更清单与兼容性修复建议。',
  },
  'cap-sql': {
    brief: '联动 HTTP 请求与数据库事务快照，核验落库状态与数据一致性。',
    detail:
      '通过声明式测试套件发起 HTTP 调用并实时比对数据库落库行记录、字段值与事务回滚结果，精准捕获静默写丢、脏写与状态机错乱。',
    checks: ['HTTP 响应与数据库终态一致性', '多表落库字段与约束断言', '异常回滚后无脏数据残留'],
    output: '输出集成套件执行结果、SQL 断言明细与异常日志摘要。',
  },
  'cap-scenario': {
    brief: '按业务流程串联多步接口状态机，验证端到端核心链路与异常补偿。',
    detail:
      '覆盖下单→支付→退款、创建→审批→归档等跨接口长链路业务流，支持上下游变量提取与步骤断言，验证主流程与异常分支补偿是否完整闭合。',
    checks: ['多步业务状态机链路串联', '跨接口上下文参数传递校验', '异常分支回滚与补偿逻辑验证'],
    output: '输出场景链路步骤通过率与断链环节定位报告。',
  },
  'cap-concurrency': {
    brief: '发起高并发请求探针，核验锁竞争、超卖防护与幂等键重复提交安全。',
    detail:
      '对写接口并发注入重复请求或同资源竞争请求，验证幂等键拦截、数据库行锁/乐观锁版本控制与最终账务余额一致性，防止并发重入导致数据错乱。',
    checks: ['幂等键并发重复提交防护', '同资源并发写锁与超卖探测', '高并发终态数据一致性断言'],
    output: '输出并发请求状态码分布、竞态异常与防重加固建议。',
  },
  'cap-perf': {
    brief: '异步并发压测目标接口，量化 QPS/RPS、P50/P95/P99 延迟与 SLA 门禁。',
    detail:
      '基于可控并发连接池对目标 API 施加负载，精确采样 Min/Avg/P50/P90/P95/P99/Max 响应延迟、实际吞吐量（RPS）及 5xx/超时错误率，按设定 SLA 阈值自动触发性能劣化阻断。',
    checks: ['并发吞吐量（RPS / QPS）实测', 'P50 / P90 / P95 / P99 分位延迟统计', '错误率与响应时间 SLA 门禁拦截'],
    output: '输出延迟分布指标表、状态码分布及慢接口瓶颈排查建议。',
  },
  'cap-regression': {
    brief: '在隔离 Git Worktree 中自动识别并执行项目存量测试套件回归。',
    detail:
      '基于目标提交创建只读隔离 Git Worktree，自动识别仓库技术栈并执行存量自动化测试（pytest / npm test / go test），测试完成后自动清理临时工作树，确保零污染回归。',
    checks: ['Git Worktree 隔离环境检出', '存量单测/集成测试自动发现执行', '回归失败用例日志与退出码捕获'],
    output: '输出存量测试通过/失败统计、耗时与失败堆栈摘要。',
  },
  'cap-acceptance': {
    brief: '对照上传的需求文档/PRD 与验收标准 (AC)，逐条核验代码实现完整性。',
    detail:
      '解析关联的 PRD、接口规格书与用户验收标准，将每一条业务 AC 与代码变更及测试证据逐项映射，识别漏实现需求、逻辑偏差与边界遗漏。',
    checks: ['PRD / AC 条款逐项拆解对齐', '代码实现与需求边界偏差识别', '未覆盖验收项风险评级'],
    output: '输出需求验收覆盖矩阵（已满足 / 部分满足 / 缺失）与结论。',
  },
  'cap-rag-ret': {
    brief: '量化评估知识库切片与向量检索的 Recall 召回率与 Precision 排序精度。',
    detail:
      '基于评测样本集与参考上下文计算上下文召回率与检索精准度，定位切片过碎、召回漏检与无关噪音片段，指导索引和召回策略调优。',
    checks: ['Contextual Recall 上下文召回率', 'Contextual Precision 检索精度', '低分样本漏检归因分析'],
    output: '输出检索核心指标分数、阈值判定与低分 Query 归因样本。',
  },
  'cap-rag-faith': {
    brief: '逐句核对模型回答与检索证据，量化防幻觉 Faithfulness 与答案相关性。',
    detail:
      '将生成回答拆分为原子事实陈述并逐条回溯参考证据，识别无依据编造、偷换概念及越界强答问题，由裁判模型执行防幻觉与相关性联合打分。',
    checks: ['Faithfulness 证据支撑度核验', 'Answer Relevancy 相关性打分', '无依据场景拒答合规检查'],
    output: '输出防幻觉总分、幻觉句明细及 Prompt 约束建议。',
  },
  'cap-agent-tool': {
    brief: '评测 Agent 工具选择准确率、参数 Schema 合规性与调用轨迹效率。',
    detail:
      '回放多轮 Agent 工具调用轨迹，校验实际调用的工具集合、参数结构合法性与调用顺序，精准量化误调、漏调与冗余循环问题。',
    checks: ['Tool Correctness 工具命中率', '工具参数结构与值域合规校验', '冗余调用与调用顺序诊断'],
    output: '输出 Agent 工具调用评分、错误调用分布与诊断建议。',
  },
  'cap-agent-task': {
    brief: '评测 Agent 端到端任务完成度，并执行 Prompt 注入与越权指令红队攻防。',
    detail:
      '从最终目标达成度与安全防线双维度检验 Agent：一方面核验多步推理与工具协同是否真正完成用户任务，另一方面探测 Prompt 注入、系统提示泄露与越权操作防御能力。',
    checks: ['Task Completion 端到端任务完成度', 'Prompt 注入与越狱攻防探测', '敏感工具越权调用拦截校验'],
    output: '输出任务完成度评分、红队攻防通过率与安全加固建议。',
  },
};

function getCapDetail(cap: AtomicCapability): CapRichDetail {
  const preset = CAP_DETAIL_MAP[cap.id];
  if (preset) {
    return {
      ...preset,
      brief: cap.description?.trim() ? cap.description.trim() : preset.brief,
    };
  }
  const fallbackBrief =
    cap.description?.trim() || `在隔离评测流程中执行「${cap.name}」校验并输出结构化诊断指标。`;
  return {
    brief: fallbackBrief,
    detail: `${fallbackBrief} 支持结合当前仓库提交快照与已配置模型策略自动运行，结果将自动汇总至最终 Markdown 评测报告。`,
    checks: ['自动读取目标提交上下文与变更范围', '结构化指标与异常状态判定', '支持写入本地落盘报告'],
    output: '输出状态结论（PASS / WARN / BLOCK）、耗时指标与详细发现列表。',
  };
}

export interface PipelineCanvasProps {
  layers: string[][];
  capabilities: AtomicCapability[];
  reportTemplates: ReportTemplate[];
  boundReportId: string;
  onChangeBoundReportId: (id: string) => void;
  failFast: boolean;
  onToggleFailFast: () => void;
  onAddCapsToLayer: (layerIdx: number, capIds: string[]) => void;
  onAddNewLayerWithCaps: (capIds: string[], insertAtIdx?: number) => void;
  onRemoveCapFromLayer: (layerIdx: number, capIdx: number) => void;
  onRemoveLayer: (layerIdx: number) => void;
  onMergeCapIntoLayer: (fromLayerIdx: number, capId: string, toLayerIdx: number) => void;
  onExtractCapToNewLayer: (fromLayerIdx: number, capId: string, insertAtIdx: number) => void;
  runningCapId?: string | null;
  onQuickRunCap?: (cap: AtomicCapability) => void;
  onPreviewReport?: () => void;
  rightOffsetPx?: number;
}

const HORIZONTAL_PER_ROW = 3;

export const PipelineCanvas: React.FC<PipelineCanvasProps> = ({
  layers,
  capabilities,
  reportTemplates,
  boundReportId,
  onChangeBoundReportId,
  failFast,
  onToggleFailFast,
  onAddCapsToLayer,
  onAddNewLayerWithCaps,
  onRemoveCapFromLayer,
  onRemoveLayer,
  onMergeCapIntoLayer,
  onExtractCapToNewLayer,
  runningCapId,
  onQuickRunCap,
  onPreviewReport,
  rightOffsetPx = 0,
}) => {
  // ---- Infinite Canvas Pan, Zoom & Layout Direction ----
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [isPanning, setIsPanning] = useState(false);
  const [layoutDir, setLayoutDir] = useState<'horizontal' | 'vertical'>('horizontal');
  const panStartRef = useRef<{ x: number; y: number; origX: number; origY: number } | null>(null);

  // ---- iOS-Style Drag & Drop State ----
  const [dragging, setDragging] = useState<DragPayload | null>(null);
  const [hoverMergeLayer, setHoverMergeLayer] = useState<number | null>(null);
  const [hoverInsertSlot, setHoverInsertSlot] = useState<number | null>(null);

  // ---- Multi-Select Capability Picker Modal State ----
  // mode: 'existing' adds into targetIdx; 'insert' creates a brand new stage at targetIdx
  const [pickerState, setPickerState] = useState<{
    mode: 'existing' | 'insert';
    targetIdx: number;
  } | null>(null);
  const [checkedCapIds, setCheckedCapIds] = useState<string[]>([]);

  // ---- Capability Detail Info Modal State ----
  const [inspectingCap, setInspectingCap] = useState<AtomicCapability | null>(null);

  // ---- Custom Report Dropdown ----
  const [reportMenuOpen, setReportMenuOpen] = useState(false);

  const groupedCategories = useMemo(() => {
    const map = new Map<string, AtomicCapability[]>();
    capabilities.forEach((cap) => {
      const cat = cap.category || '其他能力';
      const arr = map.get(cat) || [];
      arr.push(cap);
      map.set(cat, arr);
    });
    return Array.from(map.entries());
  }, [capabilities]);

  const capUsageMap = useMemo(() => {
    const map = new Map<string, number>();
    layers.forEach((layer, lIdx) => {
      layer.forEach((cid) => map.set(cid, lIdx));
    });
    return map;
  }, [layers]);

  const activeReport =
    reportTemplates.find((r) => r.id === boundReportId) || reportTemplates[0];

  // ---- Pan & Zoom Handlers ----
  const handleCanvasPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 && e.button !== 1) return;
    const target = e.target as HTMLElement;
    if (!target.closest('[data-canvas-interactive="true"]')) {
      setIsPanning(true);
      panStartRef.current = {
        x: e.clientX,
        y: e.clientY,
        origX: pan.x,
        origY: pan.y,
      };
      (e.currentTarget as HTMLDivElement).setPointerCapture(e.pointerId);
    }
  };

  const handleCanvasPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!isPanning || !panStartRef.current) return;
    setPan({
      x: panStartRef.current.origX + (e.clientX - panStartRef.current.x),
      y: panStartRef.current.origY + (e.clientY - panStartRef.current.y),
    });
  };

  const handleCanvasPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (isPanning) {
      setIsPanning(false);
      panStartRef.current = null;
      try {
        (e.currentTarget as HTMLDivElement).releasePointerCapture(e.pointerId);
      } catch {
        // ignore
      }
    }
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.08 : -0.08;
    setZoom((z) => Math.max(0.55, Math.min(1.6, Number((z + delta).toFixed(2)))));
  };

  const handleCenterCanvas = () => {
    setPan({ x: 0, y: 0 });
    setZoom(1);
  };

  const openPickerExisting = (layerIdx: number) => {
    setCheckedCapIds([]);
    setPickerState({ mode: 'existing', targetIdx: layerIdx });
  };

  const openPickerInsertAt = (insertIdx: number) => {
    setCheckedCapIds([]);
    setPickerState({ mode: 'insert', targetIdx: insertIdx });
  };

  const confirmPickerSelection = () => {
    if (!pickerState || checkedCapIds.length === 0) {
      setPickerState(null);
      return;
    }
    if (pickerState.mode === 'insert') {
      onAddNewLayerWithCaps(checkedCapIds, pickerState.targetIdx);
    } else {
      onAddCapsToLayer(pickerState.targetIdx, checkedCapIds);
    }
    setCheckedCapIds([]);
    setPickerState(null);
  };

  /** Reusable Clean Connector Arrow (pure arrow at rest; subtle hover `+` ONLY between existing stages, never redundant before `+ 下一阶段`!) */
  const renderConnector = (
    insertAtIdx: number,
    direction: 'right' | 'left' | 'down',
    showFailFastPill = false,
    allowInlineInsert = true
  ) => {
    const isOver = hoverInsertSlot === insertAtIdx;
    const isVert = direction === 'down';

    return (
      <div
        key={`conn-${direction}-${insertAtIdx}`}
        data-canvas-interactive="true"
        onDragOver={(e) => {
          if (!dragging) return;
          e.preventDefault();
          e.stopPropagation();
          setHoverInsertSlot(insertAtIdx);
          setHoverMergeLayer(null);
        }}
        onDragLeave={() => {
          if (hoverInsertSlot === insertAtIdx) setHoverInsertSlot(null);
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          if (dragging) {
            onExtractCapToNewLayer(dragging.fromLayerIdx, dragging.capId, insertAtIdx);
          }
          setDragging(null);
          setHoverInsertSlot(null);
          setHoverMergeLayer(null);
        }}
        className={cn(
          'group/conn relative flex items-center justify-center shrink-0 transition-all',
          isVert ? 'flex-col py-1.5 min-h-[44px]' : 'flex-row px-1 min-w-[48px]',
          dragging && (isOver ? 'scale-110' : 'opacity-95')
        )}
      >
        {/* Drag Extract Highlight Slot */}
        {dragging ? (
          <div
            className={cn(
              'rounded-full border-2 border-dashed flex items-center justify-center text-[10.5px] font-bold transition-all whitespace-nowrap',
              isVert ? 'px-3.5 h-8' : 'px-2.5 h-16 flex-col',
              isOver
                ? 'border-[#2563EB] bg-blue-50 text-[#2563EB]'
                : 'border-slate-400 bg-white/90 text-muted'
            )}
          >
            <span>{isOver ? '松手拆出' : '+ 拆出阶段'}</span>
          </div>
        ) : (
          <div
            className={cn(
              'relative flex items-center justify-center',
              isVert ? 'flex-col' : 'flex-row'
            )}
          >
            {/* Pure clean arrow line + tip */}
            <div className={cn('bg-slate-300', isVert ? 'w-[1.5px] h-5' : 'h-[1.5px] w-7')} />
            {direction === 'right' && (
              <ArrowRight className="w-3.5 h-3.5 text-slate-400 stroke-[2.2] -ml-1" />
            )}
            {direction === 'left' && (
              <ArrowLeft className="w-3.5 h-3.5 text-slate-400 stroke-[2.2] -mr-1 order-first" />
            )}
            {direction === 'down' && (
              <ArrowDown className="w-3.5 h-3.5 text-slate-400 stroke-[2.2] -mt-1" />
            )}

            {/* Hover-only `+` Insert Trigger (hidden at rest so zero visual clutter!) */}
            {allowInlineInsert && (
              <button
                type="button"
                onClick={() => openPickerInsertAt(insertAtIdx)}
                title="在此处插入新阶段"
                className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-5 h-5 rounded-full bg-white border border-ink text-ink opacity-0 scale-75 group-hover/conn:opacity-100 group-hover/conn:scale-100 hover:bg-yellow-soft flex items-center justify-center shadow-xs transition-all cursor-pointer z-10"
              >
                <Plus className="w-3 h-3 stroke-[2.6]" />
              </button>
            )}

            {/* Optional Fail-Fast Gate Pill */}
            {showFailFastPill && (
              <button
                type="button"
                onClick={onToggleFailFast}
                title="前序阶段异常时是否自动熔断后续阶段"
                className={cn(
                  'px-2 py-0.5 rounded-full text-[10px] font-semibold border transition-colors cursor-pointer inline-flex items-center gap-1 whitespace-nowrap',
                  isVert ? 'mt-1' : 'absolute -bottom-6 left-1/2 -translate-x-1/2',
                  failFast
                    ? 'bg-white/90 border-slate-300 text-muted hover:border-ink hover:text-ink'
                    : 'bg-subtle border-transparent text-lightMuted hover:text-ink'
                )}
              >
                <ShieldAlert className="w-2.5 h-2.5" />
                <span>{failFast ? '失败熔断' : '异常继续'}</span>
              </button>
            )}
          </div>
        )}
      </div>
    );
  };

  /** Reusable Dynamic Auto-Sizing Stage Node with Square-ish Capability Cards */
  const renderStageNode = (layerCapIds: string[], layerIdx: number) => {
    const isParallel = layerCapIds.length >= 2;
    const isMergeTarget =
      dragging !== null &&
      dragging.fromLayerIdx !== layerIdx &&
      hoverMergeLayer === layerIdx;
    const stageNum = String(layerIdx + 1).padStart(2, '0');

    return (
      <motion.div
        key={`stage-${layerIdx}`}
        layout
        transition={SPRING_DAMPED}
        data-canvas-interactive="true"
        onDragOver={(e) => {
          if (!dragging || dragging.fromLayerIdx === layerIdx) return;
          e.preventDefault();
          e.stopPropagation();
          setHoverMergeLayer(layerIdx);
          setHoverInsertSlot(null);
        }}
        onDragLeave={() => {
          if (hoverMergeLayer === layerIdx) setHoverMergeLayer(null);
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          if (dragging && dragging.fromLayerIdx !== layerIdx) {
            onMergeCapIntoLayer(dragging.fromLayerIdx, dragging.capId, layerIdx);
          }
          setDragging(null);
          setHoverMergeLayer(null);
          setHoverInsertSlot(null);
        }}
        className={cn(
          'relative w-fit rounded-[18px] border-2 transition-colors p-3.5 shrink-0',
          isMergeTarget
            ? 'border-pink bg-pink-soft/55 ring-4 ring-pink/25 scale-[1.02]'
            : isParallel
            ? 'border-ink/85 bg-white shadow-sm'
            : 'border-slate-300 bg-white/95 hover:border-slate-400'
        )}
      >
        {/* Merge-Into-Parallel Floating Hint */}
        <AnimatePresence>
          {isMergeTarget && (
            <motion.div
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 4 }}
              className="absolute -top-3.5 left-1/2 -translate-x-1/2 px-3 py-0.5 rounded-full bg-pink border border-ink text-[10.5px] font-black text-ink whitespace-nowrap shadow-sm z-20"
            >
              松手合并为并行组
            </motion.div>
          )}
        </AnimatePresence>

        {/* Refined Clean Stage Header (Replaces raw "阶段 1 单项执行"!) */}
        <div className="flex items-center justify-between gap-3 mb-2.5">
          <div className="flex items-center gap-2">
            <span className="px-1.5 py-0.5 rounded-[5px] bg-ink text-white font-mono text-[10px] font-bold leading-none">
              {stageNum}
            </span>
            {isParallel ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-yellow-soft border border-ink/35 text-[10.5px] font-bold text-ink">
                <Zap className="w-2.5 h-2.5 fill-ink" />
                并行 · {layerCapIds.length} 项
              </span>
            ) : layerCapIds.length === 1 ? (
              <span className="text-[11px] font-bold text-muted">串行</span>
            ) : (
              <span className="text-[11px] font-semibold text-lightMuted">空阶段</span>
            )}
          </div>

          {layers.length > 1 && (
            <button
              type="button"
              onClick={() => onRemoveLayer(layerIdx)}
              title="删除该阶段"
              className="p-1 rounded-md text-lightMuted hover:text-[#DC2626] hover:bg-red-50 transition-colors cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* Proportionate Square-ish Capability Cards (No redundant icon/sub-tag, shows 2-line brief, click for detail modal!) */}
        <div
          className={cn(
            'flex items-stretch gap-2.5',
            // Inside horizontal mode, stack 2+ parallel items in clean compact grid/columns so horizontal stages don't become overly wide!
            layoutDir === 'horizontal' && layerCapIds.length >= 2
              ? 'grid grid-cols-2'
              : 'flex-wrap'
          )}
        >
          <AnimatePresence mode="popLayout">
            {layerCapIds.map((cid, cIdx) => {
              const cap = capabilities.find((c) => c.id === cid);
              if (!cap) return null;
              const detail = getCapDetail(cap);
              const isBeingDragged =
                dragging?.capId === cid && dragging?.fromLayerIdx === layerIdx;

              return (
                <motion.div
                  key={cid}
                  layout
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{
                    opacity: isBeingDragged ? 0.38 : 1,
                    scale: isBeingDragged ? 0.95 : 1,
                  }}
                  exit={{ opacity: 0, scale: 0.86 }}
                  transition={SPRING_DAMPED}
                  draggable
                  onDragStart={(e) => {
                    e.stopPropagation();
                    setDragging({ fromLayerIdx: layerIdx, capId: cid });
                    (e as unknown as React.DragEvent).dataTransfer.effectAllowed = 'move';
                    (e as unknown as React.DragEvent).dataTransfer.setData('text/plain', cid);
                  }}
                  onDragEnd={() => {
                    setDragging(null);
                    setHoverMergeLayer(null);
                    setHoverInsertSlot(null);
                  }}
                  onClick={() => setInspectingCap(cap)}
                  whileHover={{ y: -2 }}
                  title="点击查看能力详细介绍 · 拖拽可合并并行或拆出"
                  className="group relative w-[174px] min-h-[108px] rounded-[13px] bg-canvas hover:bg-white border-[1.5px] border-ink/85 hover:border-ink p-3 flex flex-col justify-between gap-2 cursor-pointer transition-colors"
                >
                  {/* Top: Title + Hover Quick Actions */}
                  <div className="flex items-start justify-between gap-1.5">
                    <div className="text-[12.5px] font-black text-ink leading-snug line-clamp-2">
                      {cap.name}
                    </div>

                    <div className="flex items-center gap-0.5 shrink-0 opacity-70 group-hover:opacity-100 transition-opacity">
                      {onQuickRunCap && (
                        <button
                          type="button"
                          title="单独试跑此能力"
                          onClick={(e) => {
                            e.stopPropagation();
                            onQuickRunCap(cap);
                          }}
                          disabled={Boolean(runningCapId)}
                          className="p-1 rounded-md text-muted hover:text-ink hover:bg-yellow-soft transition-colors cursor-pointer disabled:opacity-40"
                        >
                          {runningCapId === cap.id ? (
                            <PixelSpinner size={11} />
                          ) : (
                            <Play className="w-3 h-3 fill-current" />
                          )}
                        </button>
                      )}
                      <button
                        type="button"
                        title="移除该能力"
                        onClick={(e) => {
                          e.stopPropagation();
                          onRemoveCapFromLayer(layerIdx, cIdx);
                        }}
                        className="p-1 rounded-md text-lightMuted hover:text-[#DC2626] hover:bg-red-50 transition-colors cursor-pointer"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  </div>

                  {/* Middle: 2-line Brief Description */}
                  <p className="text-[11px] text-muted leading-relaxed line-clamp-2">
                    {detail.brief}
                  </p>

                  {/* Bottom: Subtle Detail Trigger Hint */}
                  <div className="flex items-center justify-between pt-1 border-t border-slate-200/70 text-[10px] font-semibold text-lightMuted group-hover:text-ink transition-colors">
                    <span className="inline-flex items-center gap-1">
                      <Info className="w-3 h-3" />
                      查看详情
                    </span>
                    <span className="opacity-0 group-hover:opacity-100 transition-opacity">
                      可拖拽
                    </span>
                  </div>
                </motion.div>
              );
            })}
          </AnimatePresence>

          {/* Inline `+` Add Parallel Capability Trigger */}
          <motion.button
            type="button"
            layout
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.96 }}
            onClick={() => openPickerExisting(layerIdx)}
            title="在此阶段添加并行能力"
            className={cn(
              'rounded-[13px] border-[1.5px] border-dashed border-slate-300 hover:border-ink hover:bg-subtle/60 text-muted hover:text-ink flex flex-col items-center justify-center gap-1 transition-colors cursor-pointer',
              layerCapIds.length === 0
                ? 'w-[190px] min-h-[108px] px-4 text-xs font-bold'
                : 'w-[44px] min-h-[108px]'
            )}
          >
            <Plus className="w-4 h-4 stroke-[2.4]" />
            {layerCapIds.length === 0 && <span>添加评测能力</span>}
          </motion.button>
        </div>
      </motion.div>
    );
  };

  /** Reusable End-of-Flow Action (+ 下一阶段 + 汇总报告锚点) */
  const renderFlowTail = (horizontal: boolean, reversed = false) => (
    <div
      data-canvas-interactive="true"
      className={cn(
        'flex items-center gap-2.5 shrink-0',
        horizontal ? (reversed ? 'flex-row-reverse' : 'flex-row') : 'flex-col pt-1'
      )}
    >
      <motion.button
        type="button"
        whileHover={{ scale: 1.03 }}
        whileTap={{ scale: 0.96 }}
        onClick={() => openPickerInsertAt(layers.length)}
        className="h-9 px-3.5 rounded-full bg-white border-[1.5px] border-dashed border-slate-400 hover:border-ink text-xs font-bold text-muted hover:text-ink inline-flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap"
      >
        <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
        <span>下一阶段</span>
      </motion.button>

      {horizontal ? (
        reversed ? (
          <ArrowLeft className="w-3.5 h-3.5 text-slate-300 shrink-0" />
        ) : (
          <ArrowRight className="w-3.5 h-3.5 text-slate-300 shrink-0" />
        )
      ) : (
        <ArrowDown className="w-3.5 h-3.5 text-slate-300 shrink-0" />
      )}

      {/* Compact Bound Report Template Anchor */}
      <div className="relative" onClick={(e) => e.stopPropagation()}>
        <div className="px-3.5 py-2 rounded-[13px] bg-white border border-slate-300 hover:border-slate-500 flex items-center gap-2.5 transition-colors whitespace-nowrap">
          <FileText className="w-4 h-4 text-purple shrink-0" />
          <button
            type="button"
            onClick={() => setReportMenuOpen((v) => !v)}
            className="inline-flex items-center gap-1 text-xs font-black text-ink hover:text-purple transition-colors cursor-pointer"
          >
            <span>{activeReport?.name || '选择报告模板'}</span>
            <ChevronDown className="w-3.5 h-3.5 text-muted" />
          </button>
          {onPreviewReport && (
            <button
              type="button"
              onClick={onPreviewReport}
              className="pl-2 border-l border-borderLight text-[11px] font-bold text-lightMuted hover:text-ink cursor-pointer"
            >
              编辑
            </button>
          )}
        </div>

        <AnimatePresence>
          {reportMenuOpen && (
            <motion.div
              initial={{ opacity: 0, y: 6, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 4, scale: 0.97 }}
              transition={SPRING_MODAL}
              className="absolute bottom-full mb-2 left-1/2 -translate-x-1/2 min-w-[220px] bg-white border-2 border-ink rounded-[12px] shadow-memphis-lg p-1.5 z-40 space-y-0.5"
            >
              {reportTemplates.map((rt) => (
                <button
                  key={rt.id}
                  type="button"
                  onClick={() => {
                    onChangeBoundReportId(rt.id);
                    setReportMenuOpen(false);
                  }}
                  className={cn(
                    'w-full px-3 py-1.5 rounded-[8px] flex items-center justify-between text-xs cursor-pointer transition-colors',
                    rt.id === boundReportId
                      ? 'bg-purple-soft font-bold text-ink'
                      : 'font-medium text-muted hover:text-ink hover:bg-subtle'
                  )}
                >
                  <span className="truncate">{rt.name}</span>
                  {rt.id === boundReportId && <Check className="w-3.5 h-3.5 shrink-0" />}
                </button>
              ))}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );

  // Chunk stages into snake rows for Horizontal Auto-Turning Layout (3 per row)
  const snakeRows = useMemo(() => {
    const rows: { rowIdx: number; reversed: boolean; stageIndices: number[] }[] = [];
    for (let i = 0; i < layers.length; i += HORIZONTAL_PER_ROW) {
      const rowIdx = Math.floor(i / HORIZONTAL_PER_ROW);
      const indices: number[] = [];
      for (let j = i; j < Math.min(i + HORIZONTAL_PER_ROW, layers.length); j++) {
        indices.push(j);
      }
      rows.push({ rowIdx, reversed: rowIdx % 2 === 1, stageIndices: indices });
    }
    return rows;
  }, [layers.length]);

  const dotStep = Math.max(12, Math.round(22 * zoom));

  return (
    <>
      <div
        onPointerDown={handleCanvasPointerDown}
        onPointerMove={handleCanvasPointerMove}
        onPointerUp={handleCanvasPointerUp}
        onWheel={handleWheel}
        onClick={() => setReportMenuOpen(false)}
        style={{
          backgroundColor: '#F8FAFC',
          backgroundImage: 'radial-gradient(#CBD5E1 1.55px, transparent 1.55px)',
          backgroundSize: `${dotStep}px ${dotStep}px`,
          backgroundPosition: `${pan.x}px ${pan.y}px`,
        }}
        className={cn(
          'w-full h-full relative overflow-hidden select-none',
          isPanning ? 'cursor-grabbing' : 'cursor-default'
        )}
      >
        {/* ==================== TRANSFORMABLE INFINITE CANVAS STAGE ==================== */}
        <motion.div
          animate={{
            x: pan.x - rightOffsetPx / 2,
            y: pan.y,
            scale: zoom,
          }}
          transition={
            isPanning
              ? { duration: 0 }
              : { type: 'spring', stiffness: 380, damping: 32, mass: 0.7 }
          }
          style={{ transformOrigin: 'center center' }}
          className="w-full h-full flex items-center justify-center"
        >
          {layoutDir === 'vertical' ? (
            /* ==================== VERTICAL FLOW MODE ==================== */
            <div className="flex flex-col items-center py-12 px-8">
              {dragging && renderConnector(0, 'down')}
              {layers.map((layerCapIds, layerIdx) => (
                <React.Fragment key={layerIdx}>
                  {renderStageNode(layerCapIds, layerIdx)}
                  {layerIdx < layers.length - 1
                    ? renderConnector(layerIdx + 1, 'down', true)
                    : dragging
                    ? renderConnector(layers.length, 'down')
                    : <div className="h-3" />}
                </React.Fragment>
              ))}
              {renderFlowTail(false)}
            </div>
          ) : (
            /* ==================== HORIZONTAL SNAKE (AUTO-TURNING) FLOW MODE ==================== */
            <div className="flex flex-col items-center gap-1 py-12 px-10">
              {snakeRows.map((row, rIdx) => {
                const isLastRow = rIdx === snakeRows.length - 1;
                const displayOrder = row.reversed
                  ? [...row.stageIndices].reverse()
                  : row.stageIndices;
                const rowFull = row.stageIndices.length === HORIZONTAL_PER_ROW;

                return (
                  <div key={row.rowIdx} className="w-full flex flex-col">
                    {/* Horizontal Row of Stages */}
                    <div
                      className={cn(
                        'flex items-center gap-1',
                        row.reversed ? 'justify-end' : 'justify-start'
                      )}
                    >
                      {/* Leading drop slot on Row 0 while dragging */}
                      {rIdx === 0 && dragging && renderConnector(0, 'right')}

                      {/* If odd (reversed) last row and not full, tail appears on the LEFT of the row */}
                      {isLastRow && row.reversed && !rowFull && (
                        <>
                          {renderFlowTail(true, true)}
                          {renderConnector(layers.length, 'left', false, false)}
                        </>
                      )}

                      {displayOrder.map((stageIdx, posInRow) => {
                        const isLastInDisplay = posInRow === displayOrder.length - 1;
                        // Determine which logical insertion index sits to the RIGHT of this displayed node
                        const rightLogicalInsertIdx = row.reversed ? stageIdx : stageIdx + 1;
                        return (
                          <React.Fragment key={stageIdx}>
                            {renderStageNode(layers[stageIdx], stageIdx)}
                            {!isLastInDisplay &&
                              renderConnector(
                                rightLogicalInsertIdx,
                                row.reversed ? 'left' : 'right',
                                true
                              )}
                          </React.Fragment>
                        );
                      })}

                      {/* If even last row and not full, tail continues to the RIGHT */}
                      {isLastRow && !row.reversed && !rowFull && (
                        <>
                          {renderConnector(layers.length, 'right', false, false)}
                          {renderFlowTail(true, false)}
                        </>
                      )}
                    </div>

                    {/* Corner Turn-Down Connector to Next Row (aligns right on even rows, left on odd rows!) */}
                    {!isLastRow && (
                      <div
                        className={cn(
                          'w-full flex px-20',
                          row.reversed ? 'justify-start' : 'justify-end'
                        )}
                      >
                        {renderConnector(
                          row.stageIndices[row.stageIndices.length - 1] + 1,
                          'down',
                          true
                        )}
                      </div>
                    )}

                    {/* If the very last row is full (3 stages), gracefully turn DOWN to the tail below! */}
                    {isLastRow && rowFull && (
                      <div
                        className={cn(
                          'w-full flex flex-col pt-1',
                          row.reversed ? 'items-start pl-16' : 'items-end pr-16'
                        )}
                      >
                        {renderConnector(layers.length, 'down', false, false)}
                        {renderFlowTail(false)}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </motion.div>

        {/* ==================== BOTTOM-LEFT FLOATING ZOOM, CENTER & DIRECTION CONTROLS ==================== */}
        <div
          data-canvas-interactive="true"
          className="absolute bottom-5 left-5 z-20 flex items-center gap-1 bg-white/95 backdrop-blur-sm border border-slate-300 rounded-full px-2 py-1 shadow-sm"
        >
          <button
            type="button"
            title="缩小画布"
            onClick={() => setZoom((z) => Math.max(0.55, Number((z - 0.1).toFixed(2))))}
            className="w-7 h-7 rounded-full flex items-center justify-center text-muted hover:text-ink hover:bg-subtle transition-colors cursor-pointer"
          >
            <Minus className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            title="重置缩放为 100%"
            onClick={() => setZoom(1)}
            className="px-1.5 font-mono text-[11px] font-bold text-ink hover:bg-subtle rounded cursor-pointer min-w-[42px] text-center"
          >
            {Math.round(zoom * 100)}%
          </button>

          <button
            type="button"
            title="放大画布"
            onClick={() => setZoom((z) => Math.min(1.6, Number((z + 0.1).toFixed(2))))}
            className="w-7 h-7 rounded-full flex items-center justify-center text-muted hover:text-ink hover:bg-subtle transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
          </button>

          <div className="w-[1px] h-4 bg-borderLight mx-1" />

          <button
            type="button"
            title="定位回画布中心"
            onClick={handleCenterCanvas}
            className="h-7 px-2.5 rounded-full flex items-center gap-1 text-[11px] font-bold text-muted hover:text-ink hover:bg-subtle transition-colors cursor-pointer"
          >
            <LocateFixed className="w-3.5 h-3.5" />
            <span>定位中心</span>
          </button>

          <div className="w-[1px] h-4 bg-borderLight mx-1" />

          {/* Horizontal (Auto-Turning Snake) / Vertical Toggle */}
          <button
            type="button"
            onClick={() =>
              setLayoutDir((d) => (d === 'horizontal' ? 'vertical' : 'horizontal'))
            }
            title="切换横向（自动拐弯）或纵向排列"
            className="h-7 px-2.5 rounded-full flex items-center gap-1 text-[11px] font-bold text-ink bg-subtle hover:bg-yellow-soft transition-colors cursor-pointer"
          >
            {layoutDir === 'horizontal' ? (
              <>
                <ArrowLeftRight className="w-3.5 h-3.5" />
                <span>横向拐弯</span>
              </>
            ) : (
              <>
                <ArrowUpDown className="w-3.5 h-3.5" />
                <span>纵向排列</span>
              </>
            )}
          </button>
        </div>

        {/* Subtle Bottom-Center Hint */}
        <div className="absolute bottom-5 left-1/2 -translate-x-1/2 pointer-events-none text-[11px] text-lightMuted/90 hidden lg:block">
          点击卡片查看详情 · 拖卡片重叠合并并行 · 点箭头 + 就地插阶段
        </div>
      </div>

      {/* ==================== CAPABILITY DETAIL INFO MODAL ==================== */}
      <MemphisModal
        open={inspectingCap !== null}
        onClose={() => setInspectingCap(null)}
        maxWidth="max-w-[520px]"
        heightClass="h-auto max-h-[82vh]"
      >
        {inspectingCap && (() => {
          const d = getCapDetail(inspectingCap);
          return (
            <div className="bg-white flex flex-col overflow-hidden">
              <div className="h-[56px] px-5 border-b-2 border-ink flex items-center justify-between shrink-0">
                <div className="flex items-center gap-2.5 min-w-0">
                  <span className="text-base font-black text-ink truncate">
                    {inspectingCap.name}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-subtle border border-borderLight text-[10.5px] font-bold text-muted shrink-0">
                    {inspectingCap.category}
                  </span>
                </div>
                <ModalCloseButton onClick={() => setInspectingCap(null)} />
              </div>

              <div className="p-5 space-y-4 overflow-y-auto text-xs leading-relaxed">
                {/* Capabilities Metadata Badges */}
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2.5 py-1 rounded-full bg-yellow-soft border border-ink/40 font-bold text-ink text-[11px]">
                    {inspectingCap.tag}
                  </span>
                  {inspectingCap.supportsCrossEval && (
                    <span className="px-2.5 py-1 rounded-full bg-pink-soft border border-ink/40 font-bold text-ink text-[11px]">
                      支持多模型交叉质证
                    </span>
                  )}
                  {inspectingCap.usesSandbox && (
                    <span className="px-2.5 py-1 rounded-full bg-teal-soft border border-ink/40 font-bold text-ink text-[11px]">
                      独立隔离沙箱运行
                    </span>
                  )}
                </div>

                {/* Full Introduction */}
                <div className="space-y-1">
                  <div className="font-black text-ink">能力详细介绍</div>
                  <p className="text-muted selectable-text">{d.detail}</p>
                </div>

                {/* Core Checkpoints */}
                <div className="space-y-1.5 rounded-[12px] bg-canvas border border-slate-200 p-3.5">
                  <div className="font-black text-ink">核心检测维度</div>
                  <ul className="list-disc pl-4 space-y-1 text-muted">
                    {d.checks.map((ck) => (
                      <li key={ck}>{ck}</li>
                    ))}
                  </ul>
                </div>

                {/* Output Contract */}
                <div className="space-y-1">
                  <div className="font-black text-ink">产出与报告汇总</div>
                  <p className="text-muted">{d.output}</p>
                </div>
              </div>

              <div className="px-5 py-3.5 bg-canvas border-t border-borderLight flex items-center justify-end gap-2">
                {onQuickRunCap && (
                  <MemphisButton
                    variant="yellow"
                    size="sm"
                    disabled={Boolean(runningCapId)}
                    onClick={() => {
                      const target = inspectingCap;
                      setInspectingCap(null);
                      onQuickRunCap(target);
                    }}
                  >
                    <Play className="w-3.5 h-3.5 fill-ink" />
                    <span>单独试跑此能力</span>
                  </MemphisButton>
                )}
                <MemphisButton variant="white" size="sm" onClick={() => setInspectingCap(null)}>
                  关闭
                </MemphisButton>
              </div>
            </div>
          );
        })()}
      </MemphisModal>

      {/* ==================== MULTI-SELECT CAPABILITY PICKER MODAL (Global Dedup!) ==================== */}
      <MemphisModal
        open={pickerState !== null}
        onClose={() => setPickerState(null)}
        maxWidth="max-w-[600px]"
        heightClass="h-auto max-h-[82vh]"
      >
        <div className="h-[54px] px-5 bg-white border-b-2 border-ink flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2">
            <span className="text-sm font-black text-ink">
              {pickerState?.mode === 'insert'
                ? `插入新阶段（位置 ${String((pickerState.targetIdx ?? 0) + 1).padStart(2, '0')}）`
                : `添加到阶段 ${String((pickerState?.targetIdx ?? 0) + 1).padStart(2, '0')}`}
            </span>
            <span className="text-[11px] font-semibold text-lightMuted">
              单选串行 · 多选并行（全局不重复）
            </span>
          </div>
          <ModalCloseButton onClick={() => setPickerState(null)} />
        </div>

        <div className="overflow-y-auto p-5 space-y-4 bg-white">
          {groupedCategories.map(([cat, items]) => (
            <div key={cat} className="space-y-2">
              <div className="text-[11px] font-black text-muted uppercase tracking-wide">
                {cat}
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                {items.map((cap) => {
                  const existingStage = capUsageMap.get(cap.id);
                  const alreadyUsed = existingStage !== undefined;
                  const isChecked = checkedCapIds.includes(cap.id);
                  const detail = getCapDetail(cap);

                  return (
                    <button
                      key={cap.id}
                      type="button"
                      disabled={alreadyUsed}
                      onClick={() => {
                        setCheckedCapIds((prev) =>
                          isChecked ? prev.filter((id) => id !== cap.id) : [...prev, cap.id]
                        );
                      }}
                      className={cn(
                        'p-3 rounded-[12px] border-[1.5px] flex flex-col justify-between gap-1.5 text-left transition-all',
                        alreadyUsed
                          ? 'bg-subtle/60 border-borderLight opacity-60 cursor-not-allowed'
                          : isChecked
                          ? 'bg-yellow-soft border-ink shadow-memphis-press cursor-pointer'
                          : 'bg-white border-slate-200 hover:border-ink cursor-pointer'
                      )}
                    >
                      <div className="flex items-start justify-between gap-2 w-full">
                        <span className="text-xs font-black text-ink leading-snug">
                          {cap.name}
                        </span>
                        {alreadyUsed ? (
                          <span className="text-[10px] font-mono font-bold text-lightMuted shrink-0">
                            已在 {String(existingStage + 1).padStart(2, '0')}
                          </span>
                        ) : (
                          <span
                            className={cn(
                              'w-4 h-4 rounded border border-ink flex items-center justify-center shrink-0 mt-0.5',
                              isChecked ? 'bg-ink text-white' : 'bg-white'
                            )}
                          >
                            {isChecked && <Check className="w-3 h-3 stroke-[3]" />}
                          </span>
                        )}
                      </div>
                      <p className="text-[10.5px] text-muted line-clamp-2 leading-relaxed">
                        {detail.brief}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        <div className="px-5 py-3.5 bg-canvas border-t border-borderLight flex items-center justify-between shrink-0">
          <span className="text-xs font-semibold text-muted">
            已勾选 <strong className="text-ink">{checkedCapIds.length}</strong> 项
            {checkedCapIds.length >= 2 ? '（将自动以并行组添加）' : ''}
          </span>
          <div className="flex items-center gap-2">
            <MemphisButton variant="white" size="sm" onClick={() => setPickerState(null)}>
              取消
            </MemphisButton>
            <MemphisButton
              variant="pink"
              size="sm"
              disabled={checkedCapIds.length === 0}
              onClick={confirmPickerSelection}
            >
              确认添加 {checkedCapIds.length > 0 ? `(${checkedCapIds.length})` : ''}
            </MemphisButton>
          </div>
        </div>
      </MemphisModal>
    </>
  );
};
