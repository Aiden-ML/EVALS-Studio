import React, { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  ArrowLeft,
  Check,
  ChevronDown,
  Edit3,
  Eye,
  EyeOff,
  Link2,
  Plus,
  Search,
  Trash2,
} from 'lucide-react';
import { api } from '../../api/client';
import { useEvalsStore } from '../../store/useEvalsStore';
import { PixelSpinner, ProviderIcon, ProviderId } from '../icons/BrandAndPixelIcons';
import {
  cn,
  MemphisButton,
  MemphisModal,
  ModalCloseButton,
  PushCollapse,
  SPRING_MODAL,
  ToggleSwitch,
} from '../ui/MemphisPrimitives';

interface PresetProviderMeta {
  id: ProviderId;
  label: string;
  desc: string;
  presetModels: string[];
}

const PRESET_PROVIDERS: PresetProviderMeta[] = [
  {
    id: 'kimi',
    label: 'KIMI (月之暗面)',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['Kimi-K2', 'moonshot-v1-128k', 'kimi-thinking-preview'],
  },
  {
    id: 'deepseek',
    label: 'DeepSeek (深度求索)',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['DeepSeek-V4 Pro', 'DeepSeek-V4.1-Flash', 'deepseek-reasoner'],
  },
  {
    id: 'minimax',
    label: 'MiniMax',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['MiniMax-M1', 'MiniMax-Text-01', 'abab6.5s-chat'],
  },
  {
    id: 'zai',
    label: 'Z.AI (智谱开放平台)',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['GLM-5.3', 'GLM-4-Plus', 'GLM-Zero-Preview'],
  },
  {
    id: 'mimo',
    label: 'MIMO (小米大模型)',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['MiMo-7B-RL', 'MiMo-VL-7B', 'MiMo-Pro'],
  },
  {
    id: 'gemini',
    label: 'Gemini (Google)',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['Gemini 2.5 Pro', 'Gemini 2.5 Flash', 'gemini-2.0-pro-exp'],
  },
  {
    id: 'claude',
    label: 'Claude (Anthropic)',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['Claude 3.7 Sonnet', 'Claude 3.5 Haiku', 'Claude 3 Opus'],
  },
  {
    id: 'openai',
    label: 'OpenAI',
    desc: '预设官方端点 · 免填 URL',
    presetModels: ['GPT-4o', 'o3-mini', 'gpt-4.5-preview'],
  },
];

export const ModelsModal: React.FC<{ onToast: (msg: string) => void }> = ({ onToast }) => {
  const activeModal = useEvalsStore((s) => s.activeModal);
  const closeModal = useEvalsStore((s) => s.closeModal);
  const models = useEvalsStore((s) => s.models);
  const toggleModel = useEvalsStore((s) => s.toggleModel);
  const deleteModel = useEvalsStore((s) => s.deleteModel);
  const addModelsBatch = useEvalsStore((s) => s.addModelsBatch);

  const open = activeModal === 'models';

  const [view, setView] = useState<'list' | 'add'>('list');

  useEffect(() => {
    if (open) {
      setView('list');
      setProviderDropdownOpen(false);
    }
  }, [open]);
  const [testingModelId, setTestingModelId] = useState<string | null>(null);
  const [latencyMap, setLatencyMap] = useState<Record<string, string>>({});

  // Add Model Form State
  const [providerDropdownOpen, setProviderDropdownOpen] = useState(false);
  const [providerSearch, setProviderSearch] = useState('');
  const [selectedProvider, setSelectedProvider] = useState<ProviderId>('deepseek');
  const [baseUrl, setBaseUrl] = useState('https://api.example.com/v1/chat/completions');
  const [apiKey, setApiKey] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [manualModelName, setManualModelName] = useState('');

  // Auto-fetched checkable model list state
  const [fetchingModels, setFetchingModels] = useState(false);
  const [fetchedModels, setFetchedModels] = useState<string[]>([]);
  const [checkedModels, setCheckedModels] = useState<string[]>([]);

  // Custom Advanced Config
  const [advTools, setAdvTools] = useState(true);
  const [advVision, setAdvVision] = useState(false);
  const [advThinking, setAdvThinking] = useState(true);
  const [advCustomProto, setAdvCustomProto] = useState(false);
  const [inputCtx, setInputCtx] = useState('128K');
  const [outputCtx, setOutputCtx] = useState('16K');

  const currentPreset = PRESET_PROVIDERS.find((p) => p.id === selectedProvider);

  const filteredPresets = useMemo(
    () =>
      PRESET_PROVIDERS.filter((p) =>
        p.label.toLowerCase().includes(providerSearch.toLowerCase())
      ),
    [providerSearch]
  );

  const handleTestSingleRow = async (id: string, name: string) => {
    setTestingModelId(id);
    try {
      const res = await api.testModel(id);
      if (res.ok) {
        setLatencyMap((prev) => ({ ...prev, [id]: `${res.latencyMs}ms ✓` }));
        onToast(`模型「${name}」连通性校验通过 (${res.latencyMs}ms)`);
      } else {
        setLatencyMap((prev) => ({ ...prev, [id]: 'ERR ✕' }));
        onToast(`模型「${name}」校验失败：${res.error || '连接异常'}`);
      }
    } catch (err) {
      setLatencyMap((prev) => ({ ...prev, [id]: 'OFFLINE' }));
      onToast(`测试失败：${err instanceof Error ? err.message : '后端未连接'}`);
    } finally {
      setTestingModelId(null);
    }
  };

  const handleFetchModelsList = async () => {
    setFetchingModels(true);
    try {
      const res = await api.fetchRemoteModels({
        provider: selectedProvider,
        apiKey,
        baseUrl: selectedProvider === 'custom' ? baseUrl : undefined,
      });
      setFetchedModels(res.models);
      setCheckedModels(res.models.slice(0, 2));
      if (res.source === 'remote') {
        onToast(`已从服务端真实拉取 ${res.models.length} 个可用模型`);
      } else {
        onToast(`${res.message}（已加载 ${res.models.length} 个备选模型）`);
      }
    } catch (err) {
      const fallback = currentPreset?.presetModels || ['model-v1'];
      setFetchedModels(fallback);
      setCheckedModels([fallback[0]]);
      onToast(`拉取失败，已回退预设模型：${err instanceof Error ? err.message : ''}`);
    } finally {
      setFetchingModels(false);
    }
  };

  const handleSaveModels = async () => {
    const providerLabel =
      selectedProvider === 'custom'
        ? '自定义 OpenAI 兼容'
        : currentPreset?.label.split(' ')[0] || selectedProvider.toUpperCase();

    const namesToAdd = new Set<string>(checkedModels);
    if (manualModelName.trim()) namesToAdd.add(manualModelName.trim());

    if (namesToAdd.size === 0) {
      onToast('请先获取并勾选模型，或手动输入模型名称');
      return;
    }

    await addModelsBatch(
      Array.from(namesToAdd).map((name) => ({
        name,
        provider: selectedProvider,
        providerLabel,
        enabled: true,
        baseUrl: selectedProvider === 'custom' ? baseUrl : undefined,
        apiKey: apiKey.trim() || undefined,
        extraConfig: {
          tools: advTools,
          vision: advVision,
          thinking: advThinking,
          customProto: advCustomProto,
          inputCtx,
          outputCtx,
        },
      }))
    );

    onToast(`成功保存 ${namesToAdd.size} 个模型至本地 SQLite 配置`);
    setFetchedModels([]);
    setCheckedModels([]);
    setManualModelName('');
    setApiKey('');
    setView('list');
  };

  return (
    <MemphisModal
      open={open}
      onClose={closeModal}
      maxWidth={view === 'list' ? 'max-w-[820px]' : 'max-w-[660px]'}
      heightClass="h-[680px] max-h-[88vh]"
    >
      {/* Header */}
      <div className="h-[58px] px-5 bg-white border-b-2 border-ink flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2.5">
          {view === 'add' && (
            <button
              type="button"
              onClick={() => setView('list')}
              className="p-1.5 rounded-[8px] hover:bg-subtle text-ink cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
          )}
          <span className="text-base font-black text-ink">
            {view === 'list' ? '模型配置管理' : '添加模型'}
          </span>
          {view === 'list' && (
            <code className="px-2 py-0.5 rounded bg-subtle border border-borderLight font-mono text-[11px] text-muted">
              ~/.evals/models.json
            </code>
          )}
        </div>

        <div className="flex items-center gap-2.5">
          {view === 'list' && (
            <MemphisButton
              variant="pink"
              size="sm"
              onClick={() => {
                setFetchedModels([]);
                setCheckedModels([]);
                setView('add');
              }}
            >
              <Plus className="w-3.5 h-3.5" />
              <span>添加模型</span>
            </MemphisButton>
          )}
          <ModalCloseButton onClick={closeModal} />
        </div>
      </div>

      {/* ==================== VIEW 1: MODEL LIST ==================== */}
      {view === 'list' ? (
        <div className="flex-1 overflow-y-auto p-5 bg-pixel-grid">
          <div className="bg-white border-2 border-ink rounded-[14px] shadow-memphis overflow-hidden divide-y divide-borderLight">
            {models.map((m) => (
              <div
                key={m.id}
                className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-subtle/50 transition-colors"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div className="w-8 h-8 rounded-[8px] bg-canvas border border-borderLight flex items-center justify-center shrink-0">
                    <ProviderIcon provider={m.provider} size={18} />
                  </div>
                  <div className="min-w-0 flex items-center gap-2">
                    <span className="text-sm font-black text-ink truncate">{m.name}</span>
                    <span className="text-xs font-semibold text-lightMuted">
                      {m.providerLabel}
                    </span>
                    {m.apiKeyMasked && (
                      <span className="px-1.5 py-0.5 rounded bg-subtle border border-borderLight text-[10px] font-mono text-muted">
                        {m.apiKeyMasked}
                      </span>
                    )}
                    {latencyMap[m.id] && (
                      <span className="px-2 py-0.5 rounded-full bg-[#DCFCE7] border border-[#16A34A] text-[10px] font-mono font-bold text-[#15803D]">
                        {latencyMap[m.id]}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    title="编辑模型参数"
                    onClick={() => {
                      setSelectedProvider(m.provider);
                      setManualModelName(m.name);
                      setView('add');
                    }}
                    className="p-1.5 rounded-[7px] text-muted hover:text-ink hover:bg-subtle transition-colors cursor-pointer"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                  </button>

                  <button
                    type="button"
                    title="测试连通性"
                    onClick={() => handleTestSingleRow(m.id, m.name)}
                    className="p-1.5 rounded-[7px] text-muted hover:text-ink hover:bg-subtle transition-colors cursor-pointer"
                  >
                    {testingModelId === m.id ? (
                      <PixelSpinner size={14} />
                    ) : (
                      <Link2 className="w-3.5 h-3.5" />
                    )}
                  </button>

                  <button
                    type="button"
                    title="删除模型"
                    onClick={() => {
                      deleteModel(m.id);
                      onToast(`已移除模型「${m.name}」`);
                    }}
                    className="p-1.5 rounded-[7px] text-muted hover:text-[#DC2626] hover:bg-red-50 transition-colors cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>

                  <div className="pl-1">
                    <ToggleSwitch
                      size="sm"
                      checked={m.enabled}
                      onChange={() => toggleModel(m.id)}
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        /* ==================== VIEW 2: ADD MODEL (8 PRESETS + CUSTOM) ==================== */
        <div className="flex-1 overflow-y-auto p-6 bg-white space-y-4">
          {/* 1. Searchable Provider Selector */}
          <div className="space-y-1.5 relative">
            <label className="text-xs font-black text-ink">
              供应商 <span className="text-lightMuted font-semibold">（支持 8 大预设厂商免 URL 直连及 OpenAI 兼容自定义）</span>
            </label>

            <button
              type="button"
              onClick={() => setProviderDropdownOpen((v) => !v)}
              className="w-full h-10 px-3.5 rounded-[10px] bg-canvas border-2 border-ink flex items-center justify-between text-xs font-bold text-ink cursor-pointer"
            >
              <span className="flex items-center gap-2.5">
                <ProviderIcon provider={selectedProvider} size={18} />
                <span>
                  {selectedProvider === 'custom'
                    ? '自定义 (OpenAI 兼容协议 API)'
                    : currentPreset?.label}
                </span>
              </span>
              <ChevronDown className="w-4 h-4 text-muted" />
            </button>

            <AnimatePresence>
              {providerDropdownOpen && (
                <motion.div
                  initial={{ opacity: 0, y: 6, scale: 0.98 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: 4, scale: 0.98 }}
                  transition={SPRING_MODAL}
                  className="absolute top-full mt-1.5 inset-x-0 bg-white border-2 border-ink rounded-[12px] shadow-memphis-lg p-2 z-30 space-y-1.5"
                >
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 text-lightMuted absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      value={providerSearch}
                      onChange={(e) => setProviderSearch(e.target.value)}
                      placeholder="搜索预设厂商..."
                      className="selectable-text w-full h-8 pl-8 pr-3 rounded-[8px] bg-subtle border border-borderLight text-xs text-ink outline-none"
                    />
                  </div>

                  <div className="max-h-[210px] overflow-y-auto space-y-0.5">
                    {filteredPresets.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => {
                          setSelectedProvider(p.id);
                          setFetchedModels([]);
                          setCheckedModels([]);
                          setProviderDropdownOpen(false);
                        }}
                        className={cn(
                          'w-full px-3 py-2 rounded-[8px] flex items-center justify-between text-xs font-bold cursor-pointer transition-colors',
                          selectedProvider === p.id
                            ? 'bg-yellow-soft border border-ink text-ink'
                            : 'hover:bg-subtle text-ink'
                        )}
                      >
                        <span className="flex items-center gap-2.5">
                          <ProviderIcon provider={p.id} size={17} />
                          <span>{p.label}</span>
                        </span>
                        <span className="text-[10.5px] text-lightMuted">{p.desc}</span>
                      </button>
                    ))}

                    <div className="pt-1 mt-1 border-t border-borderLight">
                      <div className="px-2 py-0.5 text-[10px] font-bold text-lightMuted">其他</div>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedProvider('custom');
                          setFetchedModels([]);
                          setCheckedModels([]);
                          setProviderDropdownOpen(false);
                        }}
                        className={cn(
                          'w-full px-3 py-2 rounded-[8px] flex items-center justify-between text-xs font-bold cursor-pointer',
                          selectedProvider === 'custom'
                            ? 'bg-pink-soft border border-ink text-ink'
                            : 'hover:bg-subtle text-ink'
                        )}
                      >
                        <span className="flex items-center gap-2.5">
                          <ProviderIcon provider="custom" size={17} />
                          <span>自定义</span>
                        </span>
                        <span className="text-[10.5px] text-lightMuted">
                          自定义 Base URL 与上下文参数
                        </span>
                      </button>
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {/* 2. Custom Base URL (Shown ONLY for Custom Provider — Preset Providers need NO URL!) */}
          <PushCollapse open={selectedProvider === 'custom'}>
            <div className="space-y-1.5 pt-1">
              <label className="text-xs font-black text-ink">接口地址 (Base URL)</label>
              <input
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="https://api.example.com/v1/chat/completions"
                className="selectable-text w-full h-10 px-3.5 rounded-[10px] bg-canvas border-2 border-ink font-mono text-xs text-ink outline-none focus:bg-white"
              />
            </div>
          </PushCollapse>

          {/* 3. API Key + Auto Fetch Models Button */}
          <div className="space-y-1.5">
            <label className="text-xs font-black text-ink">API Key</label>
            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <input
                  type={showKey ? 'text' : 'password'}
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="输入你的 API Key (sk-...)"
                  className="selectable-text w-full h-10 pl-3.5 pr-9 rounded-[10px] bg-canvas border-2 border-ink font-mono text-xs text-ink outline-none focus:bg-white"
                />
                <button
                  type="button"
                  onClick={() => setShowKey((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted hover:text-ink cursor-pointer"
                >
                  {showKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              <MemphisButton
                variant="yellow"
                size="md"
                pill={false}
                onClick={handleFetchModelsList}
                className="h-10 px-4"
              >
                {fetchingModels ? <PixelSpinner size={13} /> : <Link2 className="w-3.5 h-3.5" />}
                <span>{selectedProvider === 'custom' ? '测试并获取列表' : '测试并获取模型'}</span>
              </MemphisButton>
            </div>
          </div>

          {/* 4. Checkable Auto-Fetched Models Tray */}
          <PushCollapse open={fetchedModels.length > 0}>
            <div className="rounded-[12px] bg-teal-soft/45 border-2 border-ink p-3.5 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-black text-ink">
                  已获取可用模型列表（勾选即可批量添加）
                </span>
                <span className="font-mono text-[11px] font-bold text-muted">
                  已选 {checkedModels.length} / {fetchedModels.length}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {fetchedModels.map((mId) => {
                  const checked = checkedModels.includes(mId);
                  return (
                    <button
                      key={mId}
                      type="button"
                      onClick={() =>
                        setCheckedModels((prev) =>
                          checked ? prev.filter((x) => x !== mId) : [...prev, mId]
                        )
                      }
                      className={cn(
                        'px-3 py-2 rounded-[8px] border-[1.5px] flex items-center justify-between text-xs font-bold cursor-pointer transition-colors',
                        checked
                          ? 'bg-white border-ink text-ink shadow-memphis-press'
                          : 'bg-white/60 border-borderLight text-muted'
                      )}
                    >
                      <span className="truncate font-mono text-[11.5px]">{mId}</span>
                      <span
                        className={cn(
                          'w-4 h-4 rounded border border-ink flex items-center justify-center shrink-0',
                          checked ? 'bg-teal text-ink' : 'bg-white'
                        )}
                      >
                        {checked && <Check className="w-3 h-3 stroke-[3]" />}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </PushCollapse>

          {/* 5. Optional Manual Model Name */}
          <div className="space-y-1.5">
            <label className="text-xs font-black text-ink">手动补充模型参数名（可选）</label>
            <input
              value={manualModelName}
              onChange={(e) => setManualModelName(e.target.value)}
              placeholder="输入模型参数值，例如 gpt-4o 或 deepseek-chat"
              className="selectable-text w-full h-10 px-3.5 rounded-[10px] bg-canvas border-2 border-ink font-mono text-xs text-ink outline-none focus:bg-white"
            />
          </div>

          {/* 6. Custom Provider Advanced Config (Capabilities + Context Window Quick Pills) */}
          <PushCollapse open={selectedProvider === 'custom'}>
            <div className="rounded-[12px] bg-canvas border-[1.5px] border-ink p-4 space-y-3">
              <div className="text-xs font-black text-ink">高级配置</div>
              <div className="flex flex-wrap items-center gap-4 text-xs font-bold text-ink">
                {[
                  { label: '工具调用', val: advTools, set: setAdvTools },
                  { label: '图片输入', val: advVision, set: setAdvVision },
                  { label: '思考模式', val: advThinking, set: setAdvThinking },
                  { label: '自定义协议', val: advCustomProto, set: setAdvCustomProto },
                ].map((opt) => (
                  <label
                    key={opt.label}
                    className="inline-flex items-center gap-1.5 cursor-pointer select-none"
                  >
                    <input
                      type="checkbox"
                      checked={opt.val}
                      onChange={(e) => opt.set(e.target.checked)}
                      className="w-4 h-4 accent-[#0F172A] rounded cursor-pointer"
                    />
                    <span>{opt.label}</span>
                  </label>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-3 pt-1">
                <div className="space-y-1.5">
                  <span className="text-[11px] font-bold text-muted">输入上下文窗口</span>
                  <input
                    value={inputCtx}
                    onChange={(e) => setInputCtx(e.target.value)}
                    placeholder="使用提供商默认值"
                    className="selectable-text w-full h-8 px-2.5 rounded-[7px] bg-white border border-ink font-mono text-xs font-bold text-ink outline-none"
                  />
                  <div className="flex gap-1.5">
                    {['32K', '64K', '128K', '256K'].map((k) => (
                      <button
                        key={k}
                        type="button"
                        onClick={() => setInputCtx(k)}
                        className={cn(
                          'px-2 py-0.5 rounded text-[10.5px] font-mono font-bold border cursor-pointer',
                          inputCtx === k
                            ? 'bg-yellow border-ink text-ink'
                            : 'bg-white border-borderLight text-muted hover:text-ink'
                        )}
                      >
                        {k}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <span className="text-[11px] font-bold text-muted">最大输出长度</span>
                  <input
                    value={outputCtx}
                    onChange={(e) => setOutputCtx(e.target.value)}
                    placeholder="使用提供商默认值"
                    className="selectable-text w-full h-8 px-2.5 rounded-[7px] bg-white border border-ink font-mono text-xs font-bold text-ink outline-none"
                  />
                  <div className="flex gap-1.5">
                    {['8K', '16K', '32K', '64K'].map((k) => (
                      <button
                        key={k}
                        type="button"
                        onClick={() => setOutputCtx(k)}
                        className={cn(
                          'px-2 py-0.5 rounded text-[10.5px] font-mono font-bold border cursor-pointer',
                          outputCtx === k
                            ? 'bg-yellow border-ink text-ink'
                            : 'bg-white border-borderLight text-muted hover:text-ink'
                        )}
                      >
                        {k}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </PushCollapse>

          {/* Footer Save / Cancel */}
          <div className="pt-3 border-t border-borderLight flex justify-end gap-2.5">
            <MemphisButton variant="white" size="md" onClick={() => setView('list')}>
              取消
            </MemphisButton>
            <MemphisButton variant="pink" size="md" onClick={handleSaveModels}>
              保存模型
            </MemphisButton>
          </div>
        </div>
      )}
    </MemphisModal>
  );
};
