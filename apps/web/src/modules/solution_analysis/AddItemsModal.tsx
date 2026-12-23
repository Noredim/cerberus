import { useState, useCallback, useEffect } from 'react';
import { api } from '../../services/api';
import { X, Search, AlertTriangle, Check, Layers } from 'lucide-react';
import { Button } from '../../components/ui/Button';

interface Product {
  id: string;
  nome: string;
  codigo?: string;
  tipo?: string;
}

interface KitOption {
  id: string;
  nome_kit: string;
  tipo_contrato: string;
  prazo_contrato_meses: number;
  valor_unitario: number;
  custo_aquisicao: number;
  margem_perc: number;
}

interface BudgetOption {
  id: string;
  numero_orcamento: string;
  supplier_name: string;
  custo_revenda: number;
  custo_uso_consumo: number;
}

interface SlotState {
  product: Product | null;
  kit: KitOption | null;
  quantidade: string;
  search: string;
  results: Product[];
  searching: boolean;
  open: boolean;
  budgets: BudgetOption[];
  selectedBudget: BudgetOption | null;
  loadingBudgets: boolean;
}

const emptySlot = (): SlotState => ({
  product: null,
  kit: null,
  quantidade: '',
  search: '',
  results: [],
  searching: false,
  open: false,
  budgets: [],
  selectedBudget: null,
  loadingBudgets: false,
});

interface Props {
  isOpen: boolean;
  onClose: () => void;
  analise: { id: string; tipo_analise: string };
  editingItem?: any | null;
  onSuccess: () => void;
}

const fmtBRL = (v: number) =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(v || 0);

export function AddItemsModal({ isOpen, onClose, analise, editingItem, onSuccess }: Props) {
  const [slotA, setSlotA] = useState<SlotState>(emptySlot());
  const [slotB, setSlotB] = useState<SlotState>(emptySlot());
  const [slotC, setSlotC] = useState<SlotState>(emptySlot());
  const [availableKits, setAvailableKits] = useState<KitOption[]>([]);
  const [loadingKits, setLoadingKits] = useState(false);
  const [kitTypeFilter, setKitTypeFilter] = useState<'ALL' | 'VENDA_EQUIPAMENTOS' | 'LOCACAO_COMODATO' | 'INSTALACAO'>('ALL');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const isKitsMode = ['KITS', 'KITS_VENDA', 'KITS_LOCACAO', 'KITS_INSTALACAO'].includes(analise.tipo_analise);
  const isEditing = Boolean(editingItem);

  const getDefaultKitFilter = (tipo: string) => {
    if (tipo === 'KITS_VENDA') return 'VENDA_EQUIPAMENTOS';
    if (tipo === 'KITS_LOCACAO') return 'LOCACAO_COMODATO';
    if (tipo === 'KITS_INSTALACAO') return 'INSTALACAO';
    return 'ALL';
  };

  const filteredKits = availableKits.filter((k) => {
    if (kitTypeFilter === 'VENDA_EQUIPAMENTOS') return k.tipo_contrato === 'VENDA_EQUIPAMENTOS';
    if (kitTypeFilter === 'LOCACAO_COMODATO') return k.tipo_contrato === 'LOCACAO' || k.tipo_contrato === 'COMODATO';
    if (kitTypeFilter === 'INSTALACAO') return k.tipo_contrato === 'INSTALACAO';
    return true;
  });

  const slots: [SlotState, React.Dispatch<React.SetStateAction<SlotState>>][] = [
    [slotA, setSlotA],
    [slotB, setSlotB],
    [slotC, setSlotC],
  ];
  const slotLabels = ['A', 'B', 'C'];

  useEffect(() => {
    if (!isOpen) {
      setSlotA(emptySlot());
      setSlotB(emptySlot());
      setSlotC(emptySlot());
      setError('');
      return;
    }

    setKitTypeFilter(getDefaultKitFilter(analise.tipo_analise));
    const initModal = async () => {
      let kitsList: KitOption[] = [];
      if (isKitsMode) {
        setLoadingKits(true);
        try {
          const { data } = await api.get('/solution-analysis/available-kits');
          kitsList = data || [];
          setAvailableKits(kitsList);
        } catch {
          setAvailableKits([]);
        } finally {
          setLoadingKits(false);
        }
      }

      if (!editingItem) return;

      const hydrateSlot = async (
        prefix: 'a' | 'b' | 'c',
        setter: React.Dispatch<React.SetStateAction<SlotState>>
      ) => {
        const qtd = editingItem[`qtd_${prefix}`];
        if (isKitsMode) {
          const kitId = editingItem[`kit_${prefix}_id`];
          if (!kitId) {
            setter(emptySlot());
            return;
          }
          const foundKit = kitsList.find((k) => k.id === kitId) || {
            id: kitId,
            nome_kit: editingItem[`item_${prefix}_nome`] || 'Kit',
            tipo_contrato: '',
            prazo_contrato_meses: 0,
            valor_unitario: Number(editingItem[`vlr_unit_${prefix}`] || 0),
            custo_aquisicao: 0,
            margem_perc: 0,
          };
          setter({
            ...emptySlot(),
            kit: foundKit,
            quantidade: qtd != null ? String(Number(qtd)) : '1',
            search: foundKit.nome_kit,
          });
        } else {
          const itemId = editingItem[`item_${prefix}_id`];
          const itemNome = editingItem[`item_${prefix}_nome`] || '';
          const budgetId = editingItem[`budget_${prefix}_id`] || null;
          if (!itemId) {
            setter(emptySlot());
            return;
          }
          const prod: Product = { id: itemId, nome: itemNome };
          setter({
            ...emptySlot(),
            product: prod,
            search: itemNome,
            quantidade: qtd != null ? String(Number(qtd)) : '1',
            loadingBudgets: true,
          });
          try {
            const { data } = await api.get(`/solution-analysis/budgets-by-product/${itemId}`);
            const selectedB = (data || []).find((b: BudgetOption) => b.id === budgetId) || null;
            setter((p) => ({
              ...p,
              budgets: data || [],
              selectedBudget: selectedB,
              loadingBudgets: false,
            }));
          } catch {
            setter((p) => ({ ...p, loadingBudgets: false }));
          }
        }
      };

      await Promise.all([
        hydrateSlot('a', setSlotA),
        hydrateSlot('b', setSlotB),
        hydrateSlot('c', setSlotC),
      ]);
    };

    initModal();
  }, [isOpen, editingItem, isKitsMode]);

  const doSearch = useCallback(
    async (query: string, setter: React.Dispatch<React.SetStateAction<SlotState>>) => {
      if (!query || query.length < 2) {
        setter((p) => ({ ...p, results: [], open: false }));
        return;
      }
      setter((p) => ({ ...p, searching: true }));
      try {
        const { data } = await api.get('/cadastro/produtos', { params: { q: query, limit: 12 } });
        setter((p) => ({ ...p, results: data.items || data, open: true, searching: false }));
      } catch {
        setter((p) => ({ ...p, results: [], searching: false }));
      }
    },
    []
  );

  const handleSelect = async (
    product: Product,
    setter: React.Dispatch<React.SetStateAction<SlotState>>
  ) => {
    setter((p) => ({
      ...p,
      product,
      search: product.nome,
      quantidade: p.quantidade || '1',
      open: false,
      results: [],
      loadingBudgets: true,
      budgets: [],
      selectedBudget: null,
    }));
    try {
      const { data } = await api.get(`/solution-analysis/budgets-by-product/${product.id}`);
      setter((p) => ({ ...p, budgets: data, loadingBudgets: false }));
    } catch {
      setter((p) => ({ ...p, loadingBudgets: false }));
    }
  };

  const handleSave = async () => {
    setError('');
    const [a, b, c] = [slotA, slotB, slotC];
    const hasAny = isKitsMode ? Boolean(a.kit || b.kit || c.kit) : Boolean(a.product || b.product || c.product);
    if (!hasAny) {
      setError('Preencha ao menos uma solução');
      return;
    }

    for (const [slot, label] of [[a, 'A'], [b, 'B'], [c, 'C']] as const) {
      const selected = isKitsMode ? slot.kit : slot.product;
      if (selected && (!slot.quantidade || Number(slot.quantidade) <= 0)) {
        setError(`Solução ${label}: informe uma quantidade válida > 0`);
        return;
      }
      if (!selected && slot.quantidade) {
        setError(`Solução ${label}: selecione um ${isKitsMode ? 'kit' : 'item'} ou limpe a quantidade`);
        return;
      }
    }

    const toSlotPayload = (slot: SlotState) => {
      if (isKitsMode) {
        return slot.kit
          ? { kit_id: slot.kit.id, quantidade: parseFloat(slot.quantidade) }
          : null;
      }
      return slot.product
        ? {
            item_id: slot.product.id,
            quantidade: parseFloat(slot.quantidade),
            budget_id: slot.selectedBudget?.id || null,
          }
        : null;
    };

    const body = {
      solucao_a: toSlotPayload(slotA),
      solucao_b: toSlotPayload(slotB),
      solucao_c: toSlotPayload(slotC),
    };

    setSaving(true);
    try {
      if (isEditing && editingItem?.id) {
        await api.put(`/solution-analysis/${analise.id}/items/${editingItem.id}`, body);
      } else {
        await api.post(`/solution-analysis/${analise.id}/items`, body);
      }
      onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Erro ao salvar linha');
    } finally {
      setSaving(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
      <div className="bg-bg-surface border border-border-subtle rounded-2xl shadow-2xl w-full max-w-2xl overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-border-subtle">
          <h2 className="text-base font-bold text-text-primary flex items-center gap-2">
            {isKitsMode && <Layers className="w-4 h-4 text-brand-primary" />}
            {isEditing
              ? isKitsMode
                ? 'Editar Kits Comparados'
                : 'Editar Linha de Itens'
              : isKitsMode
              ? 'Selecionar Kits para Comparação'
              : 'Adicionar Linha de Itens'}
          </h2>
          <button
            onClick={onClose}
            className="p-1.5 rounded-md text-text-muted hover:text-text-primary hover:bg-bg-deep transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="px-6 py-3 bg-bg-deep/60 border-b border-border-subtle text-xs text-text-muted">
          {isKitsMode
            ? 'Escolha os Kits que você tem acesso para comparar valores (mensalidade em Locação/Comodato ou total em Venda).'
            : analise.tipo_analise === 'REVENDA'
            ? 'Preços usados: VLR Referência Revenda — Preencha ao menos uma solução por linha.'
            : 'Preços usados: VLR Uso/Consumo (produtos), VLR Revenda (licenças) — Preencha ao menos uma solução por linha.'}
        </div>

        <div className="px-6 py-5 space-y-5 max-h-[75vh] overflow-y-auto">
          {isKitsMode && (
            <div className="flex flex-wrap items-center gap-1.5 pb-1">
              <span className="text-xs font-medium text-text-muted mr-1">Tipo de Kit:</span>
              {(
                [
                  { id: 'VENDA_EQUIPAMENTOS', label: 'Venda' },
                  { id: 'LOCACAO_COMODATO', label: 'Locação / Comodato' },
                  { id: 'INSTALACAO', label: 'Instalação' },
                  { id: 'ALL', label: 'Todos' },
                ] as const
              )
                .filter((opt) => analise.tipo_analise === 'KITS' || opt.id === getDefaultKitFilter(analise.tipo_analise))
                .map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setKitTypeFilter(opt.id)}
                    className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors ${
                      kitTypeFilter === opt.id
                        ? 'bg-brand-primary text-white'
                        : 'bg-bg-deep text-text-secondary hover:bg-bg-deep/80 border border-border-subtle'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 text-rose-600 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2 text-sm">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              {error}
            </div>
          )}

          {slots.map(([slot, setSlot], idx) => (
            <div key={idx} className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-brand-primary uppercase bg-brand-primary/10 px-2 py-0.5 rounded">
                  Solução {slotLabels[idx]}
                </span>
                {(isKitsMode ? slot.kit : slot.product) && (
                  <span className="text-xs text-emerald-600 flex items-center gap-1">
                    <Check className="w-3 h-3" /> selecionado
                  </span>
                )}
              </div>

              {isKitsMode ? (
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 min-w-0">
                    <select
                      disabled={loadingKits}
                      value={slot.kit?.id || ''}
                      onChange={(e) => {
                        const k = availableKits.find((x) => x.id === e.target.value) || null;
                        setSlot((p) => ({
                          ...p,
                          kit: k,
                          quantidade: k ? p.quantidade || '1' : '',
                        }));
                      }}
                      className="flex-1 min-w-0 w-full truncate px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-text-primary text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30"
                    >
                      <option value="">
                        {loadingKits
                          ? 'Carregando kits acessíveis...'
                          : filteredKits.length === 0
                          ? 'Nenhum kit encontrado para este tipo...'
                          : 'Selecione um Kit lançado...'}
                      </option>
                      {filteredKits.map((k) => (
                        <option key={k.id} value={k.id}>
                          [{k.tipo_contrato}] {k.nome_kit} — {fmtBRL(k.valor_unitario)}
                          {k.prazo_contrato_meses > 0 ? ` (${k.prazo_contrato_meses}m)` : ''}
                        </option>
                      ))}
                    </select>
                    <div className="w-24 shrink-0">
                      <input
                        type="number"
                        min="0.0001"
                        step="1"
                        disabled={!slot.kit}
                        placeholder="Qtd"
                        value={slot.quantidade}
                        onChange={(e) => setSlot((p) => ({ ...p, quantidade: e.target.value }))}
                        className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-text-primary text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30 disabled:opacity-40"
                      />
                    </div>
                    {slot.kit && (
                      <button
                        type="button"
                        onClick={() => setSlot(emptySlot())}
                        className="shrink-0 p-2 text-text-muted hover:text-rose-500 hover:bg-rose-50 rounded-lg transition-colors"
                        title="Limpar"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                  {slot.kit && (
                    <div className="text-xs text-text-muted bg-bg-deep/60 border border-border-subtle rounded-md px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-text-primary break-words">{slot.kit.nome_kit}</span>
                      <span className="shrink-0 text-emerald-700 font-semibold">
                        {fmtBRL(slot.kit.valor_unitario)}
                        {slot.kit.prazo_contrato_meses > 0 ? ` / ${slot.kit.prazo_contrato_meses}m` : ''}
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <>
                  <div className="flex gap-2">
                    <div className="flex-1 relative">
                      <div className="relative">
                        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-text-muted" />
                        <input
                          type="text"
                          placeholder="Buscar produto ou licença..."
                          value={slot.search}
                          onChange={(e) => {
                            setSlot((p) => ({ ...p, search: e.target.value, product: e.target.value === '' ? null : p.product }));
                            doSearch(e.target.value, setSlot);
                          }}
                          onFocus={() => slot.results.length > 0 && setSlot((p) => ({ ...p, open: true }))}
                          className="w-full pl-8 pr-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-text-primary text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30"
                        />
                        {slot.searching && (
                          <div className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 border-2 border-brand-primary/40 border-t-brand-primary rounded-full animate-spin" />
                        )}
                      </div>

                      {slot.open && slot.results.length > 0 && (
                        <div className="absolute z-50 left-0 right-0 top-full mt-1 bg-bg-surface border border-border-subtle rounded-lg shadow-lg max-h-44 overflow-auto">
                          {slot.results.map((p) => (
                            <button
                              key={p.id}
                              onClick={() => handleSelect(p, setSlot)}
                              className="w-full text-left px-3 py-2 hover:bg-bg-deep transition-colors text-sm border-b border-border-subtle last:border-0"
                            >
                              <span className="font-medium text-text-primary truncate block">{p.nome}</span>
                              {p.codigo && (
                                <span className="text-xs text-text-muted">#{p.codigo} {p.tipo && `· ${p.tipo}`}</span>
                              )}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="w-24">
                      <input
                        type="number"
                        min="0.0001"
                        step="1"
                        disabled={!slot.product}
                        placeholder="Qtd"
                        value={slot.quantidade}
                        onChange={(e) => setSlot((p) => ({ ...p, quantidade: e.target.value }))}
                        className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-text-primary text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30 disabled:opacity-40"
                      />
                    </div>

                    {slot.product && (
                      <button
                        onClick={() => setSlot(emptySlot())}
                        className="p-2 text-text-muted hover:text-rose-500 hover:bg-rose-50 rounded-lg transition-colors"
                        title="Limpar"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    )}
                  </div>

                  {slot.product && (
                    <div className="mt-1.5 flex items-center gap-2 text-xs">
                      <span className="text-text-muted shrink-0">Buscar preço em:</span>
                      {slot.loadingBudgets ? (
                        <span className="text-text-muted animate-pulse">Carregando orçamentos...</span>
                      ) : slot.budgets.length === 0 ? (
                        <span className="text-text-muted italic">Nenhum orçamento de compra com este produto (usa preço de referência)</span>
                      ) : (
                        <select
                          value={slot.selectedBudget?.id || ''}
                          onChange={(e) => {
                            const opt = slot.budgets.find((b) => b.id === e.target.value) || null;
                            setSlot((p) => ({ ...p, selectedBudget: opt }));
                          }}
                          className="px-2 py-1 border border-border-subtle rounded bg-bg-deep text-text-primary focus:outline-none focus:ring-1 focus:ring-brand-primary"
                        >
                          <option value="">Preço de Referência ({analise.tipo_analise === 'REVENDA' ? 'Revenda' : 'Uso/Consumo'})</option>
                          {slot.budgets.map((b) => {
                            const price = analise.tipo_analise === 'REVENDA' ? b.custo_revenda : b.custo_uso_consumo;
                            return (
                              <option key={b.id} value={b.id}>
                                OC: {b.numero_orcamento} — {b.supplier_name} ({fmtBRL(price)})
                              </option>
                            );
                          })}
                        </select>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          ))}
        </div>

        <div className="flex justify-end gap-3 px-6 py-4 border-t border-border-subtle">
          <Button variant="outline" onClick={onClose} disabled={saving}>Cancelar</Button>
          <Button onClick={handleSave} disabled={saving} className="gap-2">
            {saving ? 'Salvando...' : isEditing ? 'Salvar Alterações' : 'Confirmar Linha'}
          </Button>
        </div>
      </div>
    </div>
  );
}
