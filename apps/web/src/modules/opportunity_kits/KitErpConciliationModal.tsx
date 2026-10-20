import React, { useState, useEffect, useMemo } from 'react';
import {
  X,
  Search,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  ShieldCheck,
  ChevronDown,
  ChevronRight,
  Layers,
  Users,
  Sparkles,
  Package,
  ArrowUpRight,
  Check,
  Link2,
  Building2,
  Building,
  Trash2
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { api } from '../../services/api';
import { useAuth } from '../../contexts/AuthContext';
import { ProductSearchModal } from '../../components/modals/ProductSearchModal';
import type { Product } from '../products/types';

interface AuditItem {
  item_id: string;
  tipo_item: string;
  product_id?: string | null;
  own_service_id?: string | null;
  descricao_item: string;
  quantidade_no_kit: number;
  product_codigo?: string | null;
  product_nome?: string | null;
  is_erp_correlated: boolean;
  empresa_2_saldo?: number | null;
  empresa_2_custo?: number | null;
  empresa_1_saldo?: number | null;
  empresa_1_custo?: number | null;
  suggested_product_id?: string | null;
  suggested_product_codigo?: string | null;
  suggested_product_nome?: string | null;
  suggested_product_saldo?: number | null;
  suggested_product_custo?: number | null;
  correlated_product_id?: string | null;
  correlated_product_codigo?: string | null;
  correlated_product_nome?: string | null;
}

interface AuditKit {
  id: string;
  nome_kit: string;
  tipo_contrato: string;
  tipo_precificacao: string;
  is_100_percent_erp: boolean;
  total_items: number;
  correlated_items_count: number;
  unlinked_items_count: number;
  is_linked_to_stelseg: boolean;
  sales_teams: Array<{ id: string; sales_team_id: string; nome_equipe: string }>;
  custo_total: number;
  venda_total: number;
  margem_geral: number;
  items: AuditItem[];
}

interface AuditSummary {
  total_kits: number;
  kits_100_percent_erp: number;
  kits_with_unlinked_items: number;
  stelseg_linked_kits: number;
  unlinked_products_distinct_count: number;
  kits: AuditKit[];
}

interface KitErpConciliationModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

const fmtCurrency = (val?: number | null) =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(val ?? 0);

export const KitErpConciliationModal: React.FC<KitErpConciliationModalProps> = ({
  isOpen,
  onClose,
  onSuccess
}) => {
  const { activeCompanyId } = useAuth();
  const [auditData, setAuditData] = useState<AuditSummary | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [filterTab, setFilterTab] = useState<'all' | 'pending' | 'correlated' | 'not_stelseg'>('pending');
  const [expandedKitIds, setExpandedKitIds] = useState<Set<string>>(new Set());

  // Replacement Sub-Modal State
  const [isSearchProductOpen, setIsSearchProductOpen] = useState(false);
  const [activeSearchTarget, setActiveSearchTarget] = useState<'stelseg' | 'stelmat' | null>(null);
  const [sourceProduct, setSourceProduct] = useState<{
    id: string;
    codigo?: string | null;
    nome: string;
    correlated_id?: string | null;
    correlated_codigo?: string | null;
    correlated_nome?: string | null;
  } | null>(null);
  const [targetStelsegProduct, setTargetStelsegProduct] = useState<Product | null>(null);
  const [targetStelmatProduct, setTargetStelmatProduct] = useState<Product | null>(null);
  const [linkCatalogCorrelation, setLinkCatalogCorrelation] = useState(true);
  const [replacementKitScope, setReplacementKitScope] = useState<'all' | 'single'>('all');
  const [activeKitForSingleReplace, setActiveKitForSingleReplace] = useState<string | null>(null);
  const [updateDescription, setUpdateDescription] = useState(true);
  const [linkToStelseg, setLinkToStelseg] = useState(true);
  const [isReplacing, setIsReplacing] = useState(false);
  const [isLinkingBatch, setIsLinkingBatch] = useState(false);
  const [actionSuccessMessage, setActionSuccessMessage] = useState<string | null>(null);
  const [actionErrorMessage, setActionErrorMessage] = useState<string | null>(null);

  // Stelseg Sales Team state
  const [stelsegTeamId, setStelsegTeamId] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen && activeCompanyId) {
      loadAudit();
      loadSalesTeams();
    }
  }, [isOpen, activeCompanyId]);

  const loadSalesTeams = async () => {
    try {
      const { data } = await api.get(`/companies/${activeCompanyId}/sales-teams`);
      const stelseg = data.find((t: any) => t.nome && t.nome.toLowerCase().includes('stelseg') && t.ativo);
      if (stelseg) {
        setStelsegTeamId(stelseg.id);
      }
    } catch (e) {
      console.warn('Erro ao carregar equipes de venda:', e);
    }
  };

  const loadAudit = async () => {
    if (!activeCompanyId) return;
    setIsLoading(true);
    setActionErrorMessage(null);
    try {
      const params = stelsegTeamId ? { sales_team_id: stelsegTeamId } : {};
      const { data } = await api.get(`/opportunity-kits/company/${activeCompanyId}/erp-audit`, { params });
      setAuditData(data);
      // Auto expand kits with unlinked items
      const pendingIds = new Set<string>();
      (data.kits || []).forEach((k: AuditKit) => {
        if (k.unlinked_items_count > 0) {
          pendingIds.add(k.id);
        }
      });
      setExpandedKitIds(pendingIds);
    } catch (err: any) {
      console.error('Erro na auditoria de kits:', err);
      setActionErrorMessage(err.response?.data?.detail || 'Erro ao carregar auditoria dos kits.');
    } finally {
      setIsLoading(false);
    }
  };

  const toggleKitExpand = (kitId: string) => {
    setExpandedKitIds((prev) => {
      const next = new Set(prev);
      if (next.has(kitId)) {
        next.delete(kitId);
      } else {
        next.add(kitId);
      }
      return next;
    });
  };

  const expandAll = () => {
    if (!auditData) return;
    setExpandedKitIds(new Set(auditData.kits.map((k) => k.id)));
  };

  const collapseAll = () => {
    setExpandedKitIds(new Set());
  };

  // Open replace modal for a single item
  const handleOpenItemReplace = (item: AuditItem, kitId?: string) => {
    if (!item.product_id) return;
    setSourceProduct({
      id: item.product_id,
      codigo: item.product_codigo,
      nome: item.product_nome || item.descricao_item,
      correlated_id: item.correlated_product_id,
      correlated_codigo: item.correlated_product_codigo,
      correlated_nome: item.correlated_product_nome
    });
    setTargetStelsegProduct(null);
    setTargetStelmatProduct(null);
    setLinkCatalogCorrelation(true);
    if (kitId) {
      setActiveKitForSingleReplace(kitId);
      setReplacementKitScope('single');
    } else {
      setActiveKitForSingleReplace(null);
      setReplacementKitScope('all');
    }
    setActionSuccessMessage(null);
    setActionErrorMessage(null);
  };

  // Quick apply suggested product
  const handleQuickApplySuggestion = async (item: AuditItem, kitId: string) => {
    if (!item.product_id || !item.suggested_product_id) return;
    setIsReplacing(true);
    setActionErrorMessage(null);
    try {
      await api.post('/opportunity-kits/replace-product', {
        source_product_id: item.product_id,
        target_product_id: item.suggested_product_id,
        kit_ids: [kitId],
        update_item_description: true,
        link_to_stelseg: true
      });
      setActionSuccessMessage(`Produto substituído com sucesso pelo item sugerido no kit!`);
      await loadAudit();
      onSuccess?.();
    } catch (err: any) {
      setActionErrorMessage(err.response?.data?.detail || 'Erro ao aplicar produto sugerido.');
    } finally {
      setIsReplacing(false);
    }
  };

  // Confirm manual replacement
  const handleConfirmReplacement = async () => {
    if (!sourceProduct || (!targetStelsegProduct && !targetStelmatProduct)) return;
    setIsReplacing(true);
    setActionErrorMessage(null);
    try {
      const payload: any = {
        source_product_id: sourceProduct.id,
        target_product_id: targetStelsegProduct?.id || null,
        target_stelmat_product_id: targetStelmatProduct?.id || null,
        link_catalog_correlation: linkCatalogCorrelation,
        update_item_description: updateDescription,
        link_to_stelseg: linkToStelseg
      };
      if (replacementKitScope === 'single' && activeKitForSingleReplace) {
        payload.kit_ids = [activeKitForSingleReplace];
      }
      const { data } = await api.post('/opportunity-kits/replace-product', payload);
      let msg = `Substituição concluída! ${data.total_updated_kits} kit(s) de catálogo atualizado(s) e recalculado(s).`;
      if (data.is_catalog_correlated) {
        msg += ` Vínculo De-Para entre Stelseg e Stelmat registrado com sucesso no catálogo geral!`;
      }
      setActionSuccessMessage(msg);
      setSourceProduct(null);
      setTargetStelsegProduct(null);
      setTargetStelmatProduct(null);
      await loadAudit();
      onSuccess?.();
    } catch (err: any) {
      setActionErrorMessage(err.response?.data?.detail || 'Falha ao executar substituição de produto.');
    } finally {
      setIsReplacing(false);
    }
  };

  // Batch link 100% ERP kits to Stelseg
  const handleBatchLinkStelseg = async () => {
    if (!auditData || !stelsegTeamId) return;
    const eligibleKits = auditData.kits.filter((k) => k.is_100_percent_erp && !k.is_linked_to_stelseg);
    if (eligibleKits.length === 0) {
      setActionSuccessMessage('Todos os kits 100% ERP já estão vinculados à equipe Stelseg.');
      return;
    }

    setIsLinkingBatch(true);
    setActionErrorMessage(null);
    try {
      const { data } = await api.post('/opportunity-kits/batch-link-team', {
        kit_ids: eligibleKits.map((k) => k.id),
        sales_team_id: stelsegTeamId
      });
      setActionSuccessMessage(`${data.total_linked} kit(s) 100% ERP vinculados com sucesso à equipe ${data.team_name}!`);
      await loadAudit();
      onSuccess?.();
    } catch (err: any) {
      setActionErrorMessage(err.response?.data?.detail || 'Falha ao vincular kits em lote.');
    } finally {
      setIsLinkingBatch(false);
    }
  };

  // Filtered kits list
  const filteredKits = useMemo(() => {
    if (!auditData) return [];
    let list = auditData.kits;

    if (filterTab === 'pending') {
      list = list.filter((k) => k.unlinked_items_count > 0);
    } else if (filterTab === 'correlated') {
      list = list.filter((k) => k.is_100_percent_erp);
    } else if (filterTab === 'not_stelseg') {
      list = list.filter((k) => !k.is_linked_to_stelseg);
    }

    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      list = list.filter(
        (k) =>
          k.nome_kit.toLowerCase().includes(q) ||
          k.tipo_contrato.toLowerCase().includes(q) ||
          k.items.some(
            (it) =>
              it.descricao_item.toLowerCase().includes(q) ||
              (it.product_codigo && it.product_codigo.toLowerCase().includes(q))
          )
      );
    }
    return list;
  }, [auditData, filterTab, searchTerm]);

  // Distinct unlinked products in current audit for quick select
  const distinctUnlinkedProducts = useMemo(() => {
    if (!auditData) return [];
    const map = new Map<string, { id: string; codigo?: string | null; nome: string; count: number }>();
    auditData.kits.forEach((k) => {
      k.items.forEach((it) => {
        if (!it.is_erp_correlated && it.product_id) {
          const existing = map.get(it.product_id);
          if (existing) {
            existing.count += 1;
          } else {
            map.set(it.product_id, {
              id: it.product_id,
              codigo: it.product_codigo,
              nome: it.product_nome || it.descricao_item,
              count: 1
            });
          }
        }
      });
    });
    return Array.from(map.values()).sort((a, b) => b.count - a.count);
  }, [auditData]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="bg-bg-surface border border-border-subtle rounded-2xl shadow-2xl w-full max-w-6xl max-h-[92vh] flex flex-col overflow-hidden text-text-primary">
        {/* Modal Header */}
        <div className="px-6 py-4 border-b border-border-subtle bg-bg-surface flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-600 flex items-center justify-center">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-text-primary flex items-center gap-2">
                Conferência ERP e Vínculo de Kits
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-600 border border-blue-500/20">
                  Equipes Stelseg & Stelmat
                </span>
              </h2>
              <p className="text-xs text-text-muted">
                Auditoria de correlação com Empresa 02 (Secundário) e Empresa 01 (Novos) para habilitação comercial.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 text-text-muted hover:text-text-primary hover:bg-bg-deep rounded-lg transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Regulatory & Safety Notice */}
        <div className="px-6 py-2.5 bg-blue-500/5 border-b border-blue-500/15 flex items-center justify-between text-xs text-blue-800 dark:text-blue-300">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-blue-600 shrink-0" />
            <span>
              <strong>Preservação de Memória de Cálculo:</strong> As alterações e variações de preços aplicam-se
              <strong> exclusivamente aos kits do catálogo</strong>. Propostas e orçamentos anteriores emitidos têm seu
              histórico e memória congelados.
            </span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Button
              variant="outline"
              size="sm"
              onClick={loadAudit}
              disabled={isLoading}
              className="h-7 text-xs border-blue-500/20 hover:bg-blue-500/10 text-blue-700 dark:text-blue-300"
            >
              <RefreshCw className={`w-3.5 h-3.5 mr-1 ${isLoading ? 'animate-spin' : ''}`} />
              Atualizar
            </Button>
          </div>
        </div>

        {/* Action Alerts */}
        {actionSuccessMessage && (
          <div className="mx-6 mt-3 px-4 py-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-700 dark:text-emerald-400 text-xs flex items-center justify-between animate-in fade-in">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              <span>{actionSuccessMessage}</span>
            </div>
            <button
              onClick={() => setActionSuccessMessage(null)}
              className="text-emerald-600 hover:text-emerald-800 font-bold ml-2"
            >
              ×
            </button>
          </div>
        )}

        {actionErrorMessage && (
          <div className="mx-6 mt-3 px-4 py-2.5 rounded-xl bg-red-500/10 border border-red-500/20 text-red-700 dark:text-red-400 text-xs flex items-center justify-between animate-in fade-in">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 text-red-600" />
              <span>{actionErrorMessage}</span>
            </div>
            <button
              onClick={() => setActionErrorMessage(null)}
              className="text-red-600 hover:text-red-800 font-bold ml-2"
            >
              ×
            </button>
          </div>
        )}

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Summary Metric Cards */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div className="p-3.5 rounded-xl bg-bg-surface border border-border-subtle shadow-xs">
              <div className="flex items-center justify-between text-xs text-text-muted mb-1">
                <span>Total Kits Catálogo</span>
                <Package className="w-4 h-4 text-text-muted opacity-60" />
              </div>
              <div className="text-xl font-bold text-text-primary">
                {isLoading ? '...' : auditData?.total_kits ?? 0}
              </div>
              <div className="text-[11px] text-text-muted mt-0.5">Cadastrados no catálogo</div>
            </div>

            <div className="p-3.5 rounded-xl bg-emerald-500/5 border border-emerald-500/20 shadow-xs">
              <div className="flex items-center justify-between text-xs text-emerald-700 dark:text-emerald-400 mb-1">
                <span className="font-medium">100% ERP (Aptos)</span>
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              </div>
              <div className="text-xl font-bold text-emerald-700 dark:text-emerald-300">
                {isLoading ? '...' : auditData?.kits_100_percent_erp ?? 0}
              </div>
              <div className="text-[11px] text-emerald-600/80 mt-0.5">Disponíveis p/ Stelseg</div>
            </div>

            <div className="p-3.5 rounded-xl bg-amber-500/5 border border-amber-500/20 shadow-xs">
              <div className="flex items-center justify-between text-xs text-amber-700 dark:text-amber-400 mb-1">
                <span className="font-medium">Itens Pendentes</span>
                <AlertTriangle className="w-4 h-4 text-amber-600" />
              </div>
              <div className="text-xl font-bold text-amber-700 dark:text-amber-300">
                {isLoading ? '...' : auditData?.kits_with_unlinked_items ?? 0}
              </div>
              <div className="text-[11px] text-amber-600/80 mt-0.5">Contêm itens sem ERP</div>
            </div>

            <div className="p-3.5 rounded-xl bg-blue-500/5 border border-blue-500/20 shadow-xs">
              <div className="flex items-center justify-between text-xs text-blue-700 dark:text-blue-400 mb-1">
                <span className="font-medium">Vinculados Stelseg</span>
                <Users className="w-4 h-4 text-blue-600" />
              </div>
              <div className="text-xl font-bold text-blue-700 dark:text-blue-300">
                {isLoading ? '...' : auditData?.stelseg_linked_kits ?? 0}
              </div>
              <div className="text-[11px] text-blue-600/80 mt-0.5">Com vínculo de equipe</div>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-500/5 border border-slate-500/20 shadow-xs">
              <div className="flex items-center justify-between text-xs text-text-muted mb-1">
                <span>Produtos s/ ERP</span>
                <Sparkles className="w-4 h-4 text-text-muted opacity-60" />
              </div>
              <div className="text-xl font-bold text-text-primary">
                {isLoading ? '...' : auditData?.unlinked_products_distinct_count ?? 0}
              </div>
              <div className="text-[11px] text-text-muted mt-0.5">Para substituição De → Para</div>
            </div>
          </div>

          {/* Quick Batch Replacement Bar */}
          {distinctUnlinkedProducts.length > 0 && (
            <div className="p-4 rounded-xl bg-bg-surface border border-border-subtle shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <ArrowRight className="w-4 h-4 text-blue-600" />
                  <span className="text-sm font-semibold text-text-primary">
                    Substituição de Produto em Lote (De → Para)
                  </span>
                  <span className="text-xs text-text-muted">
                    Substitua produtos legados em todos os kits de catálogo com recálculo automático.
                  </span>
                </div>
                {stelsegTeamId && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleBatchLinkStelseg}
                    disabled={isLinkingBatch || isLoading || (auditData?.kits_100_percent_erp ?? 0) === 0}
                    className="text-xs h-8 border-emerald-500/30 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/10"
                  >
                    <Check className="w-3.5 h-3.5 mr-1 text-emerald-600" />
                    Vincular Kits 100% ERP à Stelseg
                  </Button>
                )}
              </div>

              {/* Fast selector pills */}
              <div className="flex items-center gap-2 overflow-x-auto pb-1 text-xs">
                <span className="text-text-muted shrink-0">Mais frequentes:</span>
                {distinctUnlinkedProducts.slice(0, 6).map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => handleOpenItemReplace({ item_id: '', tipo_item: 'PRODUTO', product_id: p.id, descricao_item: p.nome, quantidade_no_kit: 1, is_erp_correlated: false })}
                    className="shrink-0 px-2.5 py-1 rounded-lg bg-bg-deep border border-border-subtle hover:border-blue-500/50 hover:bg-blue-500/5 text-text-primary transition-all flex items-center gap-1.5"
                  >
                    <span className="font-medium truncate max-w-[200px]">{p.nome}</span>
                    <span className="px-1.5 py-0.2 rounded bg-amber-500/10 text-amber-700 dark:text-amber-400 font-bold text-[10px]">
                      {p.count} kit(s)
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Controls: Search, Tabs, Expand/Collapse */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 pt-2">
            <div className="flex items-center gap-2">
              <div className="flex p-0.5 rounded-xl bg-bg-deep border border-border-subtle text-xs">
                <button
                  type="button"
                  onClick={() => setFilterTab('pending')}
                  className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
                    filterTab === 'pending'
                      ? 'bg-bg-surface text-amber-700 dark:text-amber-400 shadow-xs border border-amber-500/20'
                      : 'text-text-muted hover:text-text-primary'
                  }`}
                >
                  Pendentes ERP ({auditData?.kits_with_unlinked_items ?? 0})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterTab('all')}
                  className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
                    filterTab === 'all'
                      ? 'bg-bg-surface text-text-primary shadow-xs'
                      : 'text-text-muted hover:text-text-primary'
                  }`}
                >
                  Todos ({auditData?.total_kits ?? 0})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterTab('correlated')}
                  className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
                    filterTab === 'correlated'
                      ? 'bg-bg-surface text-emerald-700 dark:text-emerald-400 shadow-xs border border-emerald-500/20'
                      : 'text-text-muted hover:text-text-primary'
                  }`}
                >
                  100% ERP ({auditData?.kits_100_percent_erp ?? 0})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterTab('not_stelseg')}
                  className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
                    filterTab === 'not_stelseg'
                      ? 'bg-bg-surface text-blue-700 dark:text-blue-400 shadow-xs border border-blue-500/20'
                      : 'text-text-muted hover:text-text-primary'
                  }`}
                >
                  Sem Vínculo Stelseg
                </button>
              </div>

              <div className="flex items-center gap-1 text-xs text-text-muted ml-2">
                <button
                  type="button"
                  onClick={expandAll}
                  className="px-2 py-1 hover:text-text-primary rounded transition-colors"
                >
                  Expandir todos
                </button>
                <span>•</span>
                <button
                  type="button"
                  onClick={collapseAll}
                  className="px-2 py-1 hover:text-text-primary rounded transition-colors"
                >
                  Recolher
                </button>
              </div>
            </div>

            {/* Search Input */}
            <div className="relative w-full sm:w-72">
              <Search className="w-4 h-4 text-text-muted absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Buscar por kit ou produto..."
                className="w-full pl-9 pr-8 py-1.5 text-xs rounded-xl bg-bg-surface border border-border-subtle focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500/20"
              />
              {searchTerm && (
                <button
                  onClick={() => setSearchTerm('')}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Kits List */}
          {isLoading ? (
            <div className="p-12 text-center text-text-muted space-y-2">
              <RefreshCw className="w-6 h-6 animate-spin mx-auto text-blue-600 opacity-80" />
              <p className="text-sm">Auditando 103 kits e correlacionando posições de estoque ERP...</p>
            </div>
          ) : filteredKits.length === 0 ? (
            <div className="p-12 text-center rounded-xl border border-dashed border-border-subtle text-text-muted">
              <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2 opacity-80" />
              <p className="font-semibold text-text-primary">Nenhum kit nesta categoria!</p>
              <p className="text-xs mt-1">Todos os kits atendem aos filtros selecionados.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredKits.map((kit) => {
                const isExpanded = expandedKitIds.has(kit.id);
                return (
                  <div
                    key={kit.id}
                    className="border border-border-subtle rounded-xl bg-bg-surface overflow-hidden shadow-xs transition-all hover:border-border-strong"
                  >
                    {/* Kit Header Card */}
                    <div
                      onClick={() => toggleKitExpand(kit.id)}
                      className="p-4 flex items-center justify-between cursor-pointer select-none bg-bg-surface hover:bg-bg-deep/40 transition-colors"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <button
                          type="button"
                          className="p-1 text-text-muted hover:text-text-primary rounded-md"
                        >
                          {isExpanded ? (
                            <ChevronDown className="w-4 h-4" />
                          ) : (
                            <ChevronRight className="w-4 h-4" />
                          )}
                        </button>

                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-semibold text-sm text-text-primary truncate">
                              {kit.nome_kit}
                            </span>
                            <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-500/10 text-slate-700 dark:text-slate-300 border border-slate-500/20">
                              {kit.tipo_contrato}
                            </span>
                            {kit.is_100_percent_erp ? (
                              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20 flex items-center gap-1">
                                <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                                100% ERP Correlacionado
                              </span>
                            ) : (
                              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20 flex items-center gap-1">
                                <AlertTriangle className="w-3 h-3 text-amber-600" />
                                {kit.unlinked_items_count} item(ns) sem ERP
                              </span>
                            )}
                            {kit.is_linked_to_stelseg ? (
                              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-700 dark:text-blue-400 border border-blue-500/20">
                                Vinculado Stelseg
                              </span>
                            ) : (
                              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-500/10 text-slate-500 border border-slate-500/20">
                                Sem Vínculo Stelseg
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-text-muted mt-1 flex items-center gap-4">
                            <span>Itens: {kit.total_items} ({kit.correlated_items_count} correlacionados)</span>
                            <span>Custo: {fmtCurrency(kit.custo_total)}</span>
                            <span>Venda: {fmtCurrency(kit.venda_total)}</span>
                            <span>Margem: {Number(kit.margem_geral || 0).toFixed(1)}%</span>
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            window.open(`/cadastros/kits/${kit.id}`, '_blank');
                          }}
                          className="h-7 text-xs border-border-subtle"
                          title="Abrir Kit em nova aba"
                        >
                          <ArrowUpRight className="w-3.5 h-3.5 mr-1" />
                          Abrir Kit
                        </Button>
                      </div>
                    </div>

                    {/* Kit Items Table (Accordion Content) */}
                    {isExpanded && (
                      <div className="border-t border-border-subtle bg-bg-deep/20 p-4">
                        <table className="w-full text-xs text-left border-collapse">
                          <thead>
                            <tr className="border-b border-border-subtle text-text-muted font-medium">
                              <th className="py-2 px-3">Item / Descrição</th>
                              <th className="py-2 px-2 text-center">Qtd</th>
                              <th className="py-2 px-3">Posição Estoque ERP</th>
                              <th className="py-2 px-3">Status Correlação</th>
                              <th className="py-2 px-3 text-right">Ação</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border-subtle">
                            {kit.items.map((it) => (
                              <tr key={it.item_id} className="hover:bg-bg-surface/50">
                                <td className="py-2.5 px-3">
                                  <div className="font-medium text-text-primary">
                                    {it.descricao_item}
                                  </div>
                                  <div className="text-[11px] text-text-muted flex items-center gap-2 mt-0.5">
                                    {it.product_codigo && <span>SKU: {it.product_codigo}</span>}
                                    <span className="px-1.5 py-0.2 rounded bg-bg-deep border text-[10px]">
                                      {it.tipo_item}
                                    </span>
                                  </div>
                                </td>

                                <td className="py-2.5 px-2 text-center font-medium">
                                  {it.quantidade_no_kit}
                                </td>

                                <td className="py-2.5 px-3">
                                  {it.is_erp_correlated ? (
                                    <div className="space-y-1">
                                      {/* Empresa 02 (Secundário) */}
                                      <div className="flex items-center gap-1.5">
                                        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-700 dark:text-blue-400 border border-blue-500/20">
                                          Emp 02 (Sec)
                                        </span>
                                        <span className="text-[11px]">
                                          Saldo: <strong>{it.empresa_2_saldo ?? 0} un</strong>
                                          {it.empresa_2_custo ? ` • ${fmtCurrency(it.empresa_2_custo)}` : ''}
                                        </span>
                                      </div>

                                      {/* Empresa 01 (Novos) */}
                                      <div className="flex items-center gap-1.5">
                                        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20">
                                          Emp 01 (Novos)
                                        </span>
                                        <span className="text-[11px]">
                                          Saldo: <strong>{it.empresa_1_saldo ?? 0} un</strong>
                                          {it.empresa_1_custo ? ` • ${fmtCurrency(it.empresa_1_custo)}` : ''}
                                        </span>
                                      </div>

                                      {Number(it.empresa_2_saldo || 0) <= 0 && Number(it.empresa_1_saldo || 0) <= 0 && (
                                        <div className="text-[10px] font-semibold text-slate-600 dark:text-slate-400 mt-0.5 pt-0.5 border-t border-border-subtle flex items-center gap-1">
                                          <span>🏢 Zerado em ambas: indicado como Stelmat (Emp 01 Novos)</span>
                                        </div>
                                      )}
                                    </div>
                                  ) : (
                                    <span className="text-text-muted italic text-[11px]">
                                      Nenhuma posição de estoque no ERP
                                    </span>
                                  )}
                                </td>

                                <td className="py-2.5 px-3">
                                  {it.is_erp_correlated ? (
                                    <div className="space-y-1">
                                      <span className="text-[11px] font-semibold text-emerald-600 flex items-center gap-1">
                                        <CheckCircle2 className="w-3.5 h-3.5" />
                                        Correlacionado
                                      </span>
                                      {it.correlated_product_nome && (
                                        <div
                                          className="flex items-center gap-1 text-[10px] text-blue-700 dark:text-blue-300 bg-blue-500/10 px-1.5 py-0.5 rounded border border-blue-500/20 max-w-[220px] truncate"
                                          title={`De-Para Catálogo: ${it.correlated_product_nome}`}
                                        >
                                          <Link2 className="w-3 h-3 shrink-0" />
                                          <span className="truncate">De-Para: {it.correlated_product_nome}</span>
                                        </div>
                                      )}
                                    </div>
                                  ) : (
                                    <div className="space-y-1">
                                      <span className="text-[11px] font-semibold text-amber-600 flex items-center gap-1">
                                        <AlertTriangle className="w-3.5 h-3.5" />
                                        Sem Correlação ERP
                                      </span>
                                      {it.suggested_product_nome && (
                                        <div className="text-[11px] text-blue-600 bg-blue-500/10 p-1 rounded border border-blue-500/20">
                                          <span>Sugestão: {it.suggested_product_nome}</span>
                                          {it.suggested_product_saldo !== null && (
                                            <span className="ml-1 font-bold">
                                              ({it.suggested_product_saldo} un)
                                            </span>
                                          )}
                                        </div>
                                      )}
                                    </div>
                                  )}
                                </td>

                                <td className="py-2.5 px-3 text-right">
                                  {!it.is_erp_correlated ? (
                                    <div className="flex items-center justify-end gap-1.5">
                                      {it.suggested_product_id && (
                                        <Button
                                          size="sm"
                                          variant="outline"
                                          onClick={() => handleQuickApplySuggestion(it, kit.id)}
                                          disabled={isReplacing}
                                          className="h-7 text-xs border-emerald-500/30 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/10"
                                          title="Aplicar produto ERP sugerido neste kit"
                                        >
                                          <Sparkles className="w-3 h-3 mr-1" />
                                          Aplicar Sugestão
                                        </Button>
                                      )}
                                      <Button
                                        size="sm"
                                        variant="outline"
                                        onClick={() => handleOpenItemReplace(it, kit.id)}
                                        className="h-7 text-xs border-blue-500/30 text-blue-700 dark:text-blue-400 hover:bg-blue-500/10"
                                      >
                                        Substituir...
                                      </Button>
                                    </div>
                                  ) : (
                                    <Button
                                      size="sm"
                                      variant="ghost"
                                      onClick={() => handleOpenItemReplace(it, kit.id)}
                                      className="h-7 text-xs text-text-muted hover:text-text-primary"
                                      title="Trocar este produto por outro"
                                    >
                                      Trocar
                                    </Button>
                                  )}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="px-6 py-4 border-t border-border-subtle bg-bg-surface flex items-center justify-between">
          <div className="text-xs text-text-muted">
            {auditData ? (
              <span>
                Mostrando <strong>{filteredKits.length}</strong> de <strong>{auditData.total_kits}</strong> kits de catálogo.
              </span>
            ) : null}
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" onClick={onClose}>
              Fechar
            </Button>
          </div>
        </div>
      </div>

      {/* Product Replacement Sub-Modal / Drawer */}
      {sourceProduct && (
        <div className="fixed inset-0 z-[140] flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in">
          <div className="bg-bg-surface border border-border-subtle rounded-2xl shadow-2xl w-full max-w-2xl max-h-[94vh] flex flex-col overflow-hidden">
            {/* Header */}
            <div className="flex items-center justify-between border-b border-border-subtle px-6 py-4 bg-bg-surface shrink-0">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-blue-500/10 text-blue-600 flex items-center justify-center">
                  <ArrowRight className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="font-bold text-base text-text-primary">
                    Substituição e Vínculo Multi-Empresa
                  </h3>
                  <p className="text-[11px] text-text-muted">
                    Vincule até 1 produto por empresa (Stelseg e/ou Stelmat) para abastecimento nos kits
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSourceProduct(null);
                  setTargetStelsegProduct(null);
                  setTargetStelmatProduct(null);
                }}
                className="text-text-muted hover:text-text-primary p-1 rounded-lg hover:bg-bg-deep transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-4 overflow-y-auto">
              {/* Source product display */}
              <div className="p-3.5 rounded-xl bg-amber-500/5 border border-amber-500/20 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-amber-800 dark:text-amber-400 font-semibold flex items-center gap-1.5">
                    <Package className="w-3.5 h-3.5" />
                    Produto Atual no Kit (Origem):
                  </span>
                  {sourceProduct.codigo && (
                    <span className="text-text-muted text-[11px] font-mono bg-bg-surface px-1.5 py-0.5 rounded border border-border-subtle">
                      SKU: {sourceProduct.codigo}
                    </span>
                  )}
                </div>
                <div className="font-semibold text-text-primary text-sm mt-1">{sourceProduct.nome}</div>
                {sourceProduct.correlated_nome && (
                  <div className="mt-2 pt-2 border-t border-amber-500/20 flex items-center gap-1.5 text-[11px] text-blue-700 dark:text-blue-400">
                    <Link2 className="w-3.5 h-3.5 shrink-0" />
                    <span>Já possui correlação no catálogo com: <strong>{sourceProduct.correlated_nome}</strong></span>
                  </div>
                )}
              </div>

              {/* Target products (1 per company) */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-text-primary">
                    Produtos de Destino / Correlação por Empresa:
                  </label>
                  <span className="text-[11px] text-text-muted">
                    (Aceita 1 produto por empresa, ou apenas 1 caso não haja o par)
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {/* Card Empresa 02 - Stelseg */}
                  <div className={`p-3.5 rounded-xl border transition-all ${
                    targetStelsegProduct
                      ? 'bg-blue-500/5 border-blue-500/30'
                      : 'bg-bg-deep/40 border-border-subtle'
                  }`}>
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-1.5">
                        <Building2 className="w-4 h-4 text-blue-600" />
                        <span className="text-xs font-bold text-text-primary">Empresa 02 — Stelseg</span>
                      </div>
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-700 dark:text-blue-400 border border-blue-500/20">
                        Secundário (Prioritário)
                      </span>
                    </div>

                    {targetStelsegProduct ? (
                      <div className="space-y-2">
                        <div className="font-medium text-xs text-text-primary line-clamp-2" title={targetStelsegProduct.nome}>
                          {targetStelsegProduct.nome}
                        </div>
                        <div className="text-[11px] text-text-muted flex items-center justify-between">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span>SKU: {targetStelsegProduct.codigo || 'S/N'}</span>
                            {(() => {
                              const s2 = targetStelsegProduct.inside_stocks?.find(s => s.empresa_erp === '2') || targetStelsegProduct.inside_stocks?.[0];
                              const code = s2?.cod_produto_erp || targetStelsegProduct.codigo_service;
                              if (!code) return null;
                              return (
                                <span className="font-semibold text-blue-700 dark:text-blue-400 bg-blue-500/10 px-1.5 py-0.5 rounded border border-blue-500/20">
                                  Inside: {code}
                                </span>
                              );
                            })()}
                          </div>
                          {(() => {
                            const s2 = targetStelsegProduct.inside_stocks?.find(s => s.empresa_erp === '2');
                            const saldo = s2?.saldo != null ? s2.saldo : (targetStelsegProduct.inside_stocks?.reduce((acc, s) => acc + (s.saldo || 0), 0) ?? 0);
                            const custo = s2?.custo ?? targetStelsegProduct.inside_stocks?.[0]?.custo;
                            return (
                              <div className="text-right">
                                <span className="text-blue-700 dark:text-blue-400 font-semibold block">
                                  Saldo: {saldo} un
                                </span>
                                {custo != null && Number(custo) > 0 && (
                                  <span className="text-[10px] text-text-muted block">
                                    Custo: {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(custo))}
                                  </span>
                                )}
                              </div>
                            );
                          })()}
                        </div>
                        <div className="flex items-center justify-end gap-1.5 pt-1.5 border-t border-border-subtle">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setActiveSearchTarget('stelseg');
                              setIsSearchProductOpen(true);
                            }}
                            className="h-6 text-[11px] px-2"
                          >
                            Alterar
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setTargetStelsegProduct(null)}
                            className="h-6 text-[11px] px-2 text-rose-600 hover:text-rose-700 hover:bg-rose-500/10"
                            title="Remover produto da Stelseg"
                          >
                            <Trash2 className="w-3 h-3 mr-1" />
                            Remover
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div className="py-2">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => {
                            setActiveSearchTarget('stelseg');
                            setIsSearchProductOpen(true);
                          }}
                          className="w-full py-3 border-dashed border-blue-500/40 text-blue-700 dark:text-blue-400 hover:bg-blue-500/5 text-xs flex items-center justify-center gap-1.5"
                        >
                          <Search className="w-3.5 h-3.5" />
                          Pesquisar produto Stelseg
                        </Button>
                      </div>
                    )}
                  </div>

                  {/* Card Empresa 01 - Stelmat */}
                  <div className={`p-3.5 rounded-xl border transition-all ${
                    targetStelmatProduct
                      ? 'bg-emerald-500/5 border-emerald-500/30'
                      : 'bg-bg-deep/40 border-border-subtle'
                  }`}>
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-1.5">
                        <Building className="w-4 h-4 text-emerald-600" />
                        <span className="text-xs font-bold text-text-primary">Empresa 01 — Stelmat</span>
                      </div>
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20">
                        Novos (Primário / Fallback)
                      </span>
                    </div>

                    {targetStelmatProduct ? (
                      <div className="space-y-2">
                        <div className="font-medium text-xs text-text-primary line-clamp-2" title={targetStelmatProduct.nome}>
                          {targetStelmatProduct.nome}
                        </div>
                        <div className="text-[11px] text-text-muted flex items-center justify-between">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span>SKU: {targetStelmatProduct.codigo || 'S/N'}</span>
                            {(() => {
                              const s1 = targetStelmatProduct.inside_stocks?.find(s => s.empresa_erp === '1') || targetStelmatProduct.inside_stocks?.[0];
                              const code = s1?.cod_produto_erp || targetStelmatProduct.codigo_service;
                              if (!code) return null;
                              return (
                                <span className="font-semibold text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded border border-emerald-500/20">
                                  Inside: {code}
                                </span>
                              );
                            })()}
                          </div>
                          {(() => {
                            const s1 = targetStelmatProduct.inside_stocks?.find(s => s.empresa_erp === '1');
                            const saldo = s1?.saldo != null ? s1.saldo : (targetStelmatProduct.inside_stocks?.reduce((acc, s) => acc + (s.saldo || 0), 0) ?? 0);
                            const custo = s1?.custo ?? targetStelmatProduct.inside_stocks?.[0]?.custo ?? targetStelmatProduct.inside_cached_custo;
                            return (
                              <div className="text-right">
                                <span className="text-emerald-700 dark:text-emerald-400 font-semibold block">
                                  Saldo: {saldo} un
                                </span>
                                {custo != null && Number(custo) > 0 && (
                                  <span className="text-[10px] text-text-muted block">
                                    Custo: {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(custo))}
                                  </span>
                                )}
                              </div>
                            );
                          })()}
                        </div>
                        <div className="flex items-center justify-end gap-1.5 pt-1.5 border-t border-border-subtle">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setActiveSearchTarget('stelmat');
                              setIsSearchProductOpen(true);
                            }}
                            className="h-6 text-[11px] px-2"
                          >
                            Alterar
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setTargetStelmatProduct(null)}
                            className="h-6 text-[11px] px-2 text-rose-600 hover:text-rose-700 hover:bg-rose-500/10"
                            title="Remover produto da Stelmat"
                          >
                            <Trash2 className="w-3 h-3 mr-1" />
                            Remover
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div className="py-2">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => {
                            setActiveSearchTarget('stelmat');
                            setIsSearchProductOpen(true);
                          }}
                          className="w-full py-3 border-dashed border-emerald-500/40 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/5 text-xs flex items-center justify-center gap-1.5"
                        >
                          <Search className="w-3.5 h-3.5" />
                          Pesquisar produto Stelmat
                        </Button>
                      </div>
                    )}
                  </div>
                </div>

                {/* Info pill about multi-company correlation */}
                {targetStelsegProduct && targetStelmatProduct ? (
                  <div className="p-2.5 rounded-lg bg-blue-500/10 border border-blue-500/20 text-xs text-blue-800 dark:text-blue-300 flex items-center gap-2">
                    <Link2 className="w-4 h-4 shrink-0 text-blue-600" />
                    <span>
                      <strong>Vínculo De-Para Ativo:</strong> Ao confirmar, os produtos das Empresas 01 e 02 serão correlacionados no Catálogo Geral. Todos os kits com este produto consultarão primeiro o saldo da Stelseg (Emp 02) e depois Stelmat (Emp 01).
                    </span>
                  </div>
                ) : (
                  <div className="p-2 rounded-lg bg-bg-deep border border-border-subtle text-[11px] text-text-muted">
                    💡 <em>Dica:</em> Você pode selecionar produtos para ambas as empresas (1 por empresa) para habilitar o De-Para automático, ou apenas 1 caso não exista par no ERP.
                  </div>
                )}
              </div>

              {/* Replacement Scope & Options */}
              <div className="space-y-3 pt-3 border-t border-border-subtle text-xs">
                <div>
                  <label className="font-semibold text-text-primary block mb-1.5">
                    Escopo da Substituição no Kit:
                  </label>
                  <div className="space-y-1.5">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="scope"
                        value="all"
                        checked={replacementKitScope === 'all'}
                        onChange={() => setReplacementKitScope('all')}
                        className="text-blue-600 focus:ring-blue-500"
                      />
                      <span>
                        Substituir em <strong>TODOS os kits de catálogo</strong> que utilizam este produto
                      </span>
                    </label>
                    {activeKitForSingleReplace && (
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="radio"
                          name="scope"
                          value="single"
                          checked={replacementKitScope === 'single'}
                          onChange={() => setReplacementKitScope('single')}
                          className="text-blue-600 focus:ring-blue-500"
                        />
                        <span>Substituir <strong>apenas neste kit específico</strong></span>
                      </label>
                    )}
                  </div>
                </div>

                <div className="space-y-2 pt-2 border-t border-border-subtle">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={updateDescription}
                      onChange={(e) => setUpdateDescription(e.target.checked)}
                      className="rounded border-border-subtle text-blue-600 focus:ring-blue-500"
                    />
                    <span>Atualizar o nome/descrição do item no kit com o nome do novo produto</span>
                  </label>

                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={linkToStelseg}
                      onChange={(e) => setLinkToStelseg(e.target.checked)}
                      className="rounded border-border-subtle text-blue-600 focus:ring-blue-500"
                    />
                    <span>Vincular automaticamente os kits alterados à <strong>Equipe Stelseg</strong></span>
                  </label>

                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={linkCatalogCorrelation}
                      onChange={(e) => setLinkCatalogCorrelation(e.target.checked)}
                      className="rounded border-border-subtle text-blue-600 focus:ring-blue-500"
                    />
                    <span>Salvar correlação De-Para no <strong>Catálogo Geral</strong> para novos kits</span>
                  </label>
                </div>

                <div className="p-2.5 rounded-lg bg-blue-500/5 text-blue-800 dark:text-blue-300 text-[11px] flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 shrink-0 text-blue-600" />
                  <span>
                    O recálculo financeiro de custo, margem e venda é executado automaticamente. Propostas anteriores
                    não sofrem alterações.
                  </span>
                </div>
              </div>
            </div>

            {/* Actions */}
            <div className="flex items-center justify-end gap-2 px-6 py-4 border-t border-border-subtle bg-bg-surface shrink-0">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setSourceProduct(null);
                  setTargetStelsegProduct(null);
                  setTargetStelmatProduct(null);
                }}
                disabled={isReplacing}
              >
                Cancelar
              </Button>
              <Button
                size="sm"
                onClick={handleConfirmReplacement}
                disabled={(!targetStelsegProduct && !targetStelmatProduct) || isReplacing}
                className="bg-blue-600 hover:bg-blue-700 text-white"
              >
                {isReplacing ? (
                  <>
                    <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
                    Recalculando...
                  </>
                ) : (
                  <>
                    <Check className="w-3.5 h-3.5 mr-1.5" />
                    Confirmar e Recalcular Kits
                  </>
                )}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Product Search Selector */}
      <ProductSearchModal
        isOpen={isSearchProductOpen}
        onClose={() => {
          setIsSearchProductOpen(false);
          setActiveSearchTarget(null);
        }}
        title={
          activeSearchTarget === 'stelseg'
            ? 'Selecionar Produto do Catálogo — Empresa 02 (Stelseg)'
            : 'Selecionar Produto do Catálogo — Empresa 01 (Stelmat)'
        }
        targetEmpresaErp={activeSearchTarget === 'stelseg' ? '2' : '1'}
        onlyErpCorrelated={true}
        salesTeamId={activeSearchTarget === 'stelseg' ? stelsegTeamId || undefined : undefined}
        onSelect={(prod) => {
          if (activeSearchTarget === 'stelseg') {
            setTargetStelsegProduct(prod);
          } else if (activeSearchTarget === 'stelmat') {
            setTargetStelmatProduct(prod);
          }
          setIsSearchProductOpen(false);
          setActiveSearchTarget(null);
        }}
      />
    </div>
  );
};
