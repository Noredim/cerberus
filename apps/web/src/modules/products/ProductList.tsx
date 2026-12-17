import React, { useEffect, useState, useCallback, useMemo, useRef } from 'react';
import {
    Package,
    Search,
    Filter,
    MoreVertical,
    Plus,
    CheckCircle2,
    XCircle,
    Loader2,
    Edit2,
    Trash2,
    Activity,
    ArrowRight,
    ArrowUpDown,
    ArrowUp,
    ArrowDown,
    Key,
    ChevronLeft,
    ChevronRight,
    Boxes,
    RefreshCw,
    Clock,
    X
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import { productApi } from './api/productApi';
import { insideIntegrationApi } from '../../services/insideIntegrationApi';
import { useAuth } from '../../contexts/AuthContext';
import type { Product } from './types';
import { Tooltip } from '../../components/ui/Tooltip';
import { ProductInsideCorrelationModal } from './components/ProductInsideCorrelationModal';

const formatCurrency = (value: number | undefined | null) => {
    if (value === undefined || value === null) return '-';
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(value);
};

type SortField = 'nome' | 'codigo' | 'cod_erp' | 'saldo' | 'custo' | 'vlr_revenda' | 'vlr_uso' | 'ncm' | 'status';

function HighlightText({ text, query }: { text: string; query: string }) {
    const clean = query.trim();
    if (!clean || !text) return <>{text}</>;
    const tokens = Array.from(
        new Set(
            clean
                .split(/[\s,;]+/)
                .map((t) => t.replace(/^#/, '').trim())
                .filter((t) => t.length >= 2)
        )
    );
    if (tokens.length === 0) return <>{text}</>;
    const escaped = tokens.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    const regex = new RegExp(`(${escaped.join('|')})`, 'gi');
    const parts = text.split(regex);
    return (
        <>
            {parts.map((part, i) =>
                tokens.some((t) => part.toLowerCase() === t.toLowerCase()) ? (
                    <mark key={i} className="bg-amber-200/70 dark:bg-amber-500/30 text-inherit rounded px-0.5 font-bold">
                        {part}
                    </mark>
                ) : (
                    <span key={i}>{part}</span>
                )
            )}
        </>
    );
}

const ProductList: React.FC = () => {
    const navigate = useNavigate();
    const { user, activeCompanyId } = useAuth();
    const isAdmin = user?.roles?.includes('Administrador');

    const [products, setProducts] = useState<Product[]>([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState('');
    const [typeFilter, setTypeFilter] = useState<string>('');
    const [originFilter, setOriginFilter] = useState<'ALL' | 'ERP_ONLY' | 'MANUAL_ONLY'>('ERP_ONLY');
    const [sortField, setSortField] = useState<SortField | null>(null);
    const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
    const fetchAbortRef = useRef<AbortController | null>(null);
    const [openDropdown, setOpenDropdown] = useState<string | null>(null);
    const [showCorrelationModal, setShowCorrelationModal] = useState(false);
    const [syncingErp, setSyncingErp] = useState(false);
    const [lastSyncAt, setLastSyncAt] = useState<string | null>(null);
    const [erpSummary, setErpSummary] = useState<{ total_itens: number; com_saldo_positivo: number; saldo_total: number } | null>(null);

    const ITEMS_PER_PAGE = 20;
    const [currentPage, setCurrentPage] = useState(1);

    const fetchErpSummary = useCallback(async () => {
        if (!activeCompanyId) return;
        try {
            const summary = await insideIntegrationApi.getMultiStockSummary(activeCompanyId);
            setLastSyncAt(summary.last_sync_at || null);
            const stelmatStock = summary.stocks?.empresa_1_novos || Object.values(summary.stocks || {}).find(s => String(s.empresa_erp) === '1');
            if (stelmatStock) {
                setErpSummary({
                    total_itens: stelmatStock.total_itens,
                    com_saldo_positivo: stelmatStock.com_saldo_positivo,
                    saldo_total: stelmatStock.saldo_total,
                });
            }
        } catch (err) {
            console.error('Error fetching ERP stock summary:', err);
        }
    }, [activeCompanyId]);

    const handleSyncErpNow = async () => {
        if (!activeCompanyId || syncingErp) return;
        setSyncingErp(true);
        try {
            const res = await insideIntegrationApi.syncMultiStock(activeCompanyId);
            await Promise.all([fetchProducts(), fetchErpSummary()]);
            const st = res.stelmat_novos;
            alert(
                `Sincronização com Inside ERP (Empresa 01 — Catálogo + Estoque Novos) concluída!\n\n` +
                `• Total Ativo na Empresa 01 (Inside ERP): ${st?.total_erp ?? 0}\n` +
                `• Produtos Vinculados/Atualizados: ${st?.vinculados ?? 0}\n` +
                `• Novos Produtos Importados: ${st?.criados ?? 0}\n` +
                `• Itens c/ Saldo em Estoque Novos: ${st?.com_saldo_positivo ?? 0}\n` +
                `• Tempo: ${res.execution_time_seconds}s`
            );
        } catch (err: any) {
            console.error('Error syncing ERP stock:', err);
            const msg = err.response?.data?.detail || err.message || 'Falha ao sincronizar com o Inside ERP.';
            alert(`Erro na sincronização com Inside ERP:\n${msg}`);
        } finally {
            setSyncingErp(false);
        }
    };

    const [reclassifyingIbsCbs, setReclassifyingIbsCbs] = useState(false);
    const [ibsCbsBatchResult, setIbsCbsBatchResult] = useState<any>(null);

    const handleReclassifyIbsCbs = async () => {
        if (!activeCompanyId || reclassifyingIbsCbs) return;
        setReclassifyingIbsCbs(true);
        try {
            const res = await productApi.reclassifyIbsCbsBatch();
            setIbsCbsBatchResult(res);
            await fetchProducts();
        } catch (err: any) {
            const msg = err.response?.data?.detail || err.message || 'Falha ao atualizar classificação CBS/IBS.';
            alert(`Erro ao atualizar classificação CBS/IBS:\n${msg}`);
        } finally {
            setReclassifyingIbsCbs(false);
        }
    };

    useEffect(() => {
        fetchErpSummary();
    }, [fetchErpSummary]);
    
    // Refs para sincronizar scroll horizontal se necessário, ou usar max-height

    const fetchProducts = useCallback(async () => {
        if (fetchAbortRef.current) {
            fetchAbortRef.current.abort();
        }
        const controller = new AbortController();
        fetchAbortRef.current = controller;

        setLoading(true);
        try {
            const data = await productApi.list(
                {
                    q: search.trim() || undefined,
                    tipo: typeFilter || undefined,
                    only_erp_correlated: originFilter === 'ERP_ONLY' ? true : originFilter === 'MANUAL_ONLY' ? false : undefined,
                    limit: 5000,
                },
                { signal: controller.signal }
            );
            setProducts(data);
        } catch (error: any) {
            if (error?.name === 'CanceledError' || error?.code === 'ERR_CANCELED') return;
            console.error('Error fetching products:', error);
            setProducts([]);
        } finally {
            if (!controller.signal.aborted) {
                setLoading(false);
            }
        }
    }, [search, typeFilter, originFilter]);

    const handleSort = (field: SortField) => {
        setCurrentPage(1);
        if (sortField === field) {
            if (sortDir === 'asc') {
                setSortDir('desc');
            } else {
                setSortField(null);
                setSortDir('asc');
            }
        } else {
            setSortField(field);
            setSortDir('asc');
        }
    };

    const sortedProducts = useMemo(() => {
        if (!sortField) return products;
        const copy = [...products];
        const mult = sortDir === 'asc' ? 1 : -1;
        const getErpCode = (p: Product) => {
            const st1 = p.inside_stocks?.find(s => String(s.empresa_erp) === '1');
            const raw = p.codigo_service ?? st1?.cod_produto_erp ?? '';
            return String(raw);
        };
        const getSaldo = (p: Product) => {
            const st1 = p.inside_stocks?.find(s => String(s.empresa_erp) === '1');
            return st1 ? Number(st1.saldo || 0) : Number(p.inside_cached_saldo || 0);
        };
        const getCusto = (p: Product) => {
            const st1 = p.inside_stocks?.find(s => String(s.empresa_erp) === '1');
            return Number(st1?.custo || p.inside_cached_custo || p.ultimo_preco_compra || 0);
        };

        copy.sort((a, b) => {
            switch (sortField) {
                case 'nome':
                    return mult * String(a.nome || '').localeCompare(String(b.nome || ''), 'pt-BR', { sensitivity: 'base' });
                case 'codigo':
                    return mult * String(a.codigo || '').localeCompare(String(b.codigo || ''), 'pt-BR', { numeric: true, sensitivity: 'base' });
                case 'cod_erp': {
                    const ea = getErpCode(a);
                    const eb = getErpCode(b);
                    if (!ea && !eb) return 0;
                    if (!ea) return 1;
                    if (!eb) return -1;
                    return mult * ea.localeCompare(eb, 'pt-BR', { numeric: true, sensitivity: 'base' });
                }
                case 'saldo':
                    return mult * (getSaldo(a) - getSaldo(b));
                case 'custo':
                    return mult * (getCusto(a) - getCusto(b));
                case 'vlr_revenda':
                    return mult * (Number(a.vlr_referencia_revenda || 0) - Number(b.vlr_referencia_revenda || 0));
                case 'vlr_uso':
                    return mult * (Number(a.vlr_referencia_uso_consumo || 0) - Number(b.vlr_referencia_uso_consumo || 0));
                case 'ncm':
                    return mult * String(a.ncm_codigo || '').localeCompare(String(b.ncm_codigo || ''), 'pt-BR', { numeric: true });
                case 'status':
                    return mult * (Number(Boolean(a.ativo)) - Number(Boolean(b.ativo)));
                default:
                    return 0;
            }
        });
        return copy;
    }, [products, sortField, sortDir]);

    const renderSortIcon = (field: SortField) => {
        if (sortField !== field) return <ArrowUpDown className="w-3.5 h-3.5 opacity-40 group-hover/th:opacity-90" />;
        return sortDir === 'asc'
            ? <ArrowUp className="w-3.5 h-3.5 text-brand-primary" />
            : <ArrowDown className="w-3.5 h-3.5 text-brand-primary" />;
    };

    useEffect(() => {
        const timer = setTimeout(() => {
            setCurrentPage(1);
            fetchProducts();
        }, 300);
        return () => clearTimeout(timer);
    }, [fetchProducts]);

    const handleDelete = async (id: string, name: string) => {
        if (!window.confirm(`Certeza que deseja excluir o produto "${name}"? Esta ação não pode ser desfeita.`)) return;
        try {
            await productApi.delete(id);
            fetchProducts();
        } catch (error) {
            console.error('Delete error:', error);
            const msg = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail || 'Erro ao excluir produto.';
            alert(msg);
        }
    };

    return (
        <div className="space-y-6 w-full">
            <header className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div>
                    <h1 className="text-3xl font-display font-bold text-text-primary tracking-tight">
                        Gestão de <span className="text-brand-primary">Produtos</span>
                    </h1>
                    <p className="text-text-muted mt-1">Cadastre e gerencie equipamentos, serviços e posição de estoque Inside ERP (Stelmat - Novos).</p>
                    <div className="flex flex-wrap items-center gap-3 mt-2 text-xs text-text-muted">
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-bg-deep border border-border-subtle font-medium">
                            <Clock className="w-3.5 h-3.5 text-cyan-500" />
                            Última atualização ERP:{' '}
                            <strong className="text-text-primary">
                                {lastSyncAt
                                    ? new Date(lastSyncAt).toLocaleString('pt-BR', {
                                          day: '2-digit',
                                          month: '2-digit',
                                          year: 'numeric',
                                          hour: '2-digit',
                                          minute: '2-digit',
                                      })
                                    : 'Ainda não sincronizado'}
                            </strong>
                            <span className="text-[10px] text-text-muted opacity-80">(Auto: 00:00 e 12:00)</span>
                        </span>
                        {erpSummary && (
                            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-500/10 border border-emerald-500/20 text-emerald-700 dark:text-emerald-300 font-semibold">
                                Estoque Stelmat (Novos): {erpSummary.com_saldo_positivo} itens c/ saldo ({erpSummary.total_itens} vinculados)
                            </span>
                        )}
                    </div>
                </div>

                <div className="flex flex-wrap gap-3">
                    <button
                        type="button"
                        onClick={handleSyncErpNow}
                        disabled={syncingErp || !activeCompanyId}
                        className="flex items-center gap-2 bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 px-4 py-2 rounded-md font-semibold transition-colors min-h-[40px] cursor-pointer shadow-xs text-sm"
                        title="Sincronizar imediatamente estoque Novos, último custo e data da última compra da Stelmat no Inside ERP"
                    >
                        <RefreshCw className={`w-4 h-4 ${syncingErp ? 'animate-spin' : ''}`} />
                        {syncingErp ? 'Sincronizando ERP...' : 'Sincronizar Estoque ERP (Stelmat)'}
                    </button>
                    <button
                        type="button"
                        onClick={handleReclassifyIbsCbs}
                        disabled={reclassifyingIbsCbs || !activeCompanyId}
                        className="flex items-center gap-2 bg-teal-600/10 border border-teal-500/30 text-teal-700 dark:text-teal-300 hover:bg-teal-600/20 disabled:opacity-50 px-4 py-2 rounded-md font-semibold transition-colors min-h-[40px] cursor-pointer shadow-xs text-sm"
                        title="Atualiza NCM do Inside ERP e aplica classificação CBS/IBS pela Matriz Fiscal"
                    >
                        <RefreshCw className={`w-4 h-4 ${reclassifyingIbsCbs ? 'animate-spin' : ''}`} />
                        {reclassifyingIbsCbs ? 'Classificando CBS/IBS...' : 'Atualizar CBS/IBS (NCM Inside)'}
                    </button>
                    <button
                        type="button"
                        onClick={() => setShowCorrelationModal(true)}
                        className="flex items-center gap-2 bg-cyan-600/10 border border-cyan-500/30 text-cyan-600 dark:text-cyan-400 hover:bg-cyan-600/20 px-4 py-2 rounded-md font-semibold transition-colors min-h-[40px] cursor-pointer shadow-xs text-sm"
                    >
                        <Boxes className="w-4 h-4" />
                        Conciliação Inside ERP
                    </button>
                    <button
                        onClick={() => navigate('/cadastro/produtos/novo')}
                        className="flex items-center gap-2 bg-brand-primary text-white px-4 py-2 rounded-md font-medium hover:bg-brand-primary/90 transition-colors min-h-[40px] cursor-pointer shadow-sm shadow-brand-primary/20"
                    >
                        <Plus className="w-5 h-5" />
                        Novo Produto
                    </button>
                </div>
            </header>

            {ibsCbsBatchResult && (
                <div className="mb-4 p-4 rounded-lg border border-teal-500/30 bg-teal-500/5 space-y-2">
                    <div className="flex items-center justify-between">
                        <span className="text-sm font-bold text-teal-700 dark:text-teal-300">
                            Resumo da Classificação CBS / IBS (via NCM Inside + Matriz Fiscal)
                        </span>
                        <button
                            type="button"
                            onClick={() => setIbsCbsBatchResult(null)}
                            className="text-xs text-text-muted hover:text-text-primary cursor-pointer"
                        >
                            Fechar
                        </button>
                    </div>
                    <div className="grid grid-cols-2 md:grid-cols-6 gap-2 text-xs">
                        <div className="bg-surface p-2 rounded border border-border-subtle">
                            <span className="block text-text-muted">Analisados</span>
                            <strong>{ibsCbsBatchResult.total_analisados}</strong>
                        </div>
                        <div className="bg-surface p-2 rounded border border-border-subtle">
                            <span className="block text-text-muted">Validados (Base RFB)</span>
                            <strong className="text-emerald-600">{ibsCbsBatchResult.validados_rfb ?? 0}</strong>
                        </div>
                        <div className="bg-surface p-2 rounded border border-border-subtle">
                            <span className="block text-text-muted">Já Validados</span>
                            <strong>{ibsCbsBatchResult.ja_validados ?? 0}</strong>
                        </div>
                        <div className="bg-surface p-2 rounded border border-border-subtle">
                            <span className="block text-text-muted">NCM Inválido (RFB)</span>
                            <strong className="text-rose-600">{ibsCbsBatchResult.ncm_invalidos_rfb ?? 0}</strong>
                        </div>
                        <div className="bg-surface p-2 rounded border border-border-subtle">
                            <span className="block text-text-muted">Sem NCM/NBS</span>
                            <strong className="text-amber-600">{ibsCbsBatchResult.sem_ncm_nbs}</strong>
                        </div>
                        <div className="bg-surface p-2 rounded border border-border-subtle">
                            <span className="block text-text-muted">Com Saldo e Sem NCM</span>
                            <strong className="text-orange-600">{ibsCbsBatchResult.com_saldo_sem_ncm ?? 0}</strong>
                        </div>
                    </div>
                    {(ibsCbsBatchResult.pendencias?.length > 0 || ibsCbsBatchResult.pendencias_saldo_sem_ncm?.length > 0) && (
                        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 pt-2 text-xs">
                            {ibsCbsBatchResult.pendencias?.length > 0 && (
                                <div className="bg-surface p-2.5 rounded border border-rose-500/30 max-h-44 overflow-y-auto">
                                    <div className="font-bold text-rose-600 mb-1.5">
                                        NCMs não encontrados na Base RFB ({ibsCbsBatchResult.ncm_invalidos_rfb})
                                    </div>
                                    <ul className="space-y-1">
                                        {ibsCbsBatchResult.pendencias.map((p: any) => (
                                            <li key={p.product_id} className="flex justify-between gap-2 border-b border-border-subtle/50 pb-1">
                                                <span className="truncate"><strong>{p.codigo}</strong> — {p.nome}</span>
                                                <span className="font-mono text-rose-600 shrink-0">{p.ncm_codigo}</span>
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}
                            {ibsCbsBatchResult.pendencias_saldo_sem_ncm?.length > 0 && (
                                <div className="bg-surface p-2.5 rounded border border-amber-500/30 max-h-44 overflow-y-auto">
                                    <div className="font-bold text-amber-600 mb-1.5">
                                        Prioridade: Com Saldo em Estoque e Sem NCM ({ibsCbsBatchResult.com_saldo_sem_ncm})
                                    </div>
                                    <ul className="space-y-1">
                                        {ibsCbsBatchResult.pendencias_saldo_sem_ncm.map((p: any) => (
                                            <li key={p.product_id} className="flex justify-between gap-2 border-b border-border-subtle/50 pb-1">
                                                <span className="truncate"><strong>{p.codigo}</strong> (ERP {p.codigo_service || '-'}) — {p.nome}</span>
                                                <span className="font-mono text-amber-600 shrink-0">Saldo: {p.saldo}</span>
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}
                        </div>
                    )}
                </div>
            )}

            <div className="bg-surface rounded-lg border border-border-subtle shadow-sm flex flex-col">
                <div className="p-5 border-b border-border-subtle flex flex-col md:flex-row md:items-center justify-between bg-surface gap-4">
                    <div className="relative flex-1 max-w-md">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-text-muted w-4 h-4" />
                        <input
                            type="text"
                            placeholder="Buscar por nome, Cód. ERP (ex: 6627), SKU, marca ou NCM..."
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            className="w-full bg-bg-deep border border-border-subtle rounded-md py-1.5 pl-9 pr-8 text-sm text-text-primary placeholder:text-text-muted focus:border-brand-primary outline-none transition-colors"
                        />
                        {search && (
                            <button
                                type="button"
                                onClick={() => setSearch('')}
                                title="Limpar busca"
                                className="absolute right-2 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary bg-surface rounded-full p-0.5 cursor-pointer"
                            >
                                <X className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                        <div className="inline-flex rounded-md border border-border-subtle bg-bg-deep p-0.5 text-xs font-semibold">
                            <button
                                type="button"
                                onClick={() => setOriginFilter('ERP_ONLY')}
                                className={`px-3 py-1.5 rounded transition-colors cursor-pointer ${
                                    originFilter === 'ERP_ONLY'
                                        ? 'bg-emerald-600 text-white shadow-xs'
                                        : 'text-text-muted hover:text-text-primary'
                                }`}
                            >
                                Produtos ERP (Stelmat)
                            </button>
                            <button
                                type="button"
                                onClick={() => setOriginFilter('MANUAL_ONLY')}
                                className={`px-3 py-1.5 rounded transition-colors cursor-pointer ${
                                    originFilter === 'MANUAL_ONLY'
                                        ? 'bg-brand-primary text-white shadow-xs'
                                        : 'text-text-muted hover:text-text-primary'
                                }`}
                            >
                                Cadastro Manual (Cerberus)
                            </button>
                            <button
                                type="button"
                                onClick={() => setOriginFilter('ALL')}
                                className={`px-3 py-1.5 rounded transition-colors cursor-pointer ${
                                    originFilter === 'ALL'
                                        ? 'bg-slate-700 text-white shadow-xs'
                                        : 'text-text-muted hover:text-text-primary'
                                }`}
                            >
                                Todos
                            </button>
                        </div>
                        <select
                            value={typeFilter}
                            onChange={(e) => setTypeFilter(e.target.value)}
                            className="bg-bg-deep border border-border-subtle rounded-md py-1.5 px-3 text-sm text-text-primary focus:border-brand-primary outline-none transition-colors"
                        >
                            <option value="">Todos os Tipos</option>
                            <option value="EQUIPAMENTO">Equipamento</option>
                            <option value="SERVICO">Serviço</option>
                            <option value="LICENCA">Licença</option>
                        </select>
                        <button className="p-1.5 rounded-md hover:bg-bg-deep text-text-muted border border-border-subtle transition-colors cursor-pointer" title="Configurações de Filtro">
                            <Filter className="w-5 h-5" />
                        </button>
                    </div>
                </div>

                <div 
                    className="min-h-[200px] overflow-auto max-h-[calc(100vh-280px)] relative"
                >
                    <table className="w-full text-left border-collapse min-w-[1200px]">
                        <thead className="bg-[#f8f9fa] dark:bg-bg-deep text-[11px] font-bold text-text-muted uppercase tracking-wider border-b border-border-subtle sticky top-0 z-10">
                            <tr>
                                <th className="px-6 py-4 max-w-[320px] md:max-w-[400px]">
                                    <button type="button" onClick={() => handleSort('nome')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        Produto {renderSortIcon('nome')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('codigo')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        SKU {renderSortIcon('codigo')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('cod_erp')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        Cód. ERP {renderSortIcon('cod_erp')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('saldo')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        Saldo ERP (Novos) {renderSortIcon('saldo')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('custo')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        Último Custo / Compra {renderSortIcon('custo')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('vlr_revenda')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        VLR Revenda {renderSortIcon('vlr_revenda')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('vlr_uso')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        VLR Uso/Consumo {renderSortIcon('vlr_uso')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('ncm')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        Fiscal (NCM/CMT) {renderSortIcon('ncm')}
                                    </button>
                                </th>
                                <th className="px-4 py-4 whitespace-nowrap">
                                    <button type="button" onClick={() => handleSort('status')} className="group/th inline-flex items-center gap-1.5 hover:text-text-primary cursor-pointer uppercase">
                                        Status {renderSortIcon('status')}
                                    </button>
                                </th>
                                <th className="px-4 py-4"></th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle bg-surface">
                            <AnimatePresence mode='popLayout'>
                                {loading ? (
                                    <tr>
                                        <td colSpan={10} className="px-6 py-12 text-center text-text-muted">
                                            <Loader2 className="w-8 h-8 animate-spin mx-auto mb-2 text-brand-primary" />
                                            Carregando produtos...
                                        </td>
                                    </tr>
                                ) : sortedProducts.length === 0 ? (
                                    <tr>
                                        <td colSpan={10} className="px-6 py-12 text-center text-text-muted">
                                            Nenhum produto cadastrado.
                                        </td>
                                    </tr>
                                ) : sortedProducts.slice((currentPage - 1) * ITEMS_PER_PAGE, currentPage * ITEMS_PER_PAGE).map((product, i) => (
                                    <motion.tr
                                        initial={{ opacity: 0, y: 10 }}
                                        animate={{ opacity: 1, y: 0 }}
                                        exit={{ opacity: 0, scale: 0.95 }}
                                        transition={{ delay: i * 0.03 }}
                                        key={product.id}
                                        className="group hover:bg-bg-deep/50 transition-colors"
                                    >
                                        <td className="px-6 py-4 whitespace-normal break-words max-w-[320px] md:max-w-[400px]">
                                            <div className="flex items-center gap-3">
                                                <div className={`w-9 h-9 rounded-lg flex items-center justify-center flex-shrink-0 ${product.tipo === 'EQUIPAMENTO'
                                                    ? 'bg-brand-primary/10 text-brand-primary'
                                                    : product.tipo === 'SERVICO'
                                                    ? 'bg-indigo-500/10 text-indigo-500'
                                                    : 'bg-emerald-500/10 text-emerald-500'
                                                    }`}>
                                                    {product.tipo === 'EQUIPAMENTO' ? <Package className="w-5 h-5" /> : product.tipo === 'SERVICO' ? <Activity className="w-5 h-5" /> : <Key className="w-5 h-5" />}
                                                </div>
                                                <div className="flex flex-col min-w-0">
                                                    <Tooltip content={<div className="max-w-xs">{product.nome}</div>}>
                                                        <span className="font-semibold text-text-primary text-sm line-clamp-2 text-left">
                                                            <HighlightText text={product.nome} query={search} />
                                                        </span>
                                                    </Tooltip>
                                                    <span className="text-xs text-text-muted mt-0.5">{product.unidade || 'UN'} | {product.categoria || 'Sem categoria'}</span>
                                                </div>
                                            </div>
                                        </td>
                                        <td className="px-4 py-4 whitespace-nowrap">
                                            <span className="text-sm font-mono text-text-muted bg-bg-deep px-2 py-0.5 rounded border border-border-subtle w-fit">
                                                <HighlightText text={product.codigo || ''} query={search} />
                                            </span>
                                        </td>
                                        <td className="px-4 py-4 whitespace-nowrap">
                                            {(() => {
                                                const erpCode = product.codigo_service || product.inside_stocks?.find(s => String(s.empresa_erp) === '1')?.cod_produto_erp;
                                                return erpCode ? (
                                                    <span className="text-xs font-mono font-bold text-cyan-700 dark:text-cyan-300 bg-cyan-500/10 border border-cyan-500/20 px-2 py-0.5 rounded">
                                                        #{erpCode}
                                                    </span>
                                                ) : (
                                                    <span className="text-xs text-text-muted">-</span>
                                                );
                                            })()}
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            {(() => {
                                                const st1 = product.inside_stocks?.find(s => String(s.empresa_erp) === '1');
                                                const saldo = st1 ? Number(st1.saldo || 0) : Number(product.inside_cached_saldo || 0);
                                                const hasErp = Boolean(st1 || product.codigo_service || product.inside_last_sync_at);
                                                if (!hasErp) {
                                                    return <span className="text-xs text-text-muted">Não vinculado</span>;
                                                }
                                                return (
                                                    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold ${
                                                        saldo > 0
                                                            ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20'
                                                            : 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border border-rose-500/20'
                                                    }`}>
                                                        {saldo} {product.unidade || 'UN'}
                                                    </span>
                                                );
                                            })()}
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            {(() => {
                                                const st1 = product.inside_stocks?.find(s => String(s.empresa_erp) === '1');
                                                const ultCusto = Number(st1?.custo || product.inside_cached_custo || product.ultimo_preco_compra || 0);
                                                const dtUlt = st1?.data_ultima_entrada || product.data_ultima_entrada || product.data_ultimo_preco;
                                                return (
                                                    <div className="flex flex-col">
                                                        <span className="font-semibold text-text-primary text-sm">
                                                            {ultCusto > 0 ? formatCurrency(ultCusto) : '-'}
                                                        </span>
                                                        {dtUlt && (
                                                            <span className="text-[10px] text-text-muted font-mono">
                                                                Últ. Compra: {new Date(dtUlt).toLocaleDateString('pt-BR')}
                                                            </span>
                                                        )}
                                                    </div>
                                                );
                                            })()}
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            <div className="flex flex-col">
                                                <span className="font-semibold text-text-primary text-sm">
                                                    {formatCurrency(product.vlr_referencia_revenda)}
                                                </span>
                                            </div>
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            <div className="flex flex-col">
                                                <span className="font-semibold text-text-primary text-sm">
                                                    {formatCurrency(product.vlr_referencia_uso_consumo)}
                                                </span>
                                            </div>
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap text-sm text-text-muted">
                                            {product.tipo === 'EQUIPAMENTO' ? (
                                                <div className="flex flex-col">
                                                    <span className="font-medium text-text-primary">{product.ncm_codigo || '-'}</span>
                                                    <span className="text-[10px] text-text-muted">CEST: {product.cest_codigo || 'N/A'}</span>
                                                    {product.data_ultima_entrada && (
                                                        <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-mono">
                                                            Entrada: {new Date(product.data_ultima_entrada).toLocaleDateString('pt-BR')}
                                                        </span>
                                                    )}
                                                </div>
                                            ) : product.tipo === 'SERVICO' ? (
                                                <div className="flex flex-col">
                                                    <span className="font-medium text-text-primary">{product.cmt_codigo || '-'}</span>
                                                    <span className="text-[10px] text-indigo-500 font-bold uppercase">Serviço Municipal</span>
                                                </div>
                                            ) : (
                                                <div className="flex flex-col">
                                                    <span className="font-medium text-text-primary">{product.ncm_codigo || '-'}</span>
                                                    <span className="text-[10px] text-emerald-500 font-bold uppercase">Software / Licença</span>
                                                </div>
                                            )}
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            {product.ativo ? (
                                                <span className="flex items-center gap-1.5 text-[10px] font-bold px-2 py-1 rounded-md bg-brand-success/10 text-brand-success uppercase">
                                                    <CheckCircle2 className="w-3.5 h-3.5" />
                                                    Ativo
                                                </span>
                                            ) : (
                                                <span className="flex items-center gap-1.5 text-[10px] font-bold px-2 py-1 rounded-md bg-brand-danger/10 text-brand-danger uppercase">
                                                    <XCircle className="w-3.5 h-3.5" />
                                                    Inativo
                                                </span>
                                            )}
                                        </td>
                                        <td className="px-6 py-4 text-right">
                                            <div className="flex items-center justify-end gap-2">
                                                <button
                                                    onClick={() => navigate(`/cadastro/produtos/detalhes/${product.id}`)}
                                                    className="p-2 rounded-md hover:bg-brand-primary/10 text-text-muted hover:text-brand-primary transition-all cursor-pointer"
                                                    title="Detalhes"
                                                >
                                                    <ArrowRight className="w-4 h-4" />
                                                </button>
                                                <div className="relative">
                                                    <button
                                                        onClick={(e) => {
                                                            e.stopPropagation();
                                                            setOpenDropdown(openDropdown === product.id ? null : product.id);
                                                        }}
                                                        className="p-2 rounded-md hover:bg-bg-deep text-text-muted hover:text-text-primary transition-all cursor-pointer"
                                                    >
                                                        <MoreVertical className="w-4 h-4" />
                                                    </button>
                                                    {openDropdown === product.id && (
                                                        <>
                                                            <div className="fixed inset-0 z-10" onClick={() => setOpenDropdown(null)} />
                                                            <div className="absolute right-0 top-full mt-2 w-48 bg-surface rounded-md shadow-lg z-20 border border-border-subtle overflow-hidden">
                                                                <div className="py-1 flex flex-col">
                                                                    {isAdmin ? (
                                                                        <>
                                                                            <button
                                                                                onClick={() => navigate(`/cadastro/produtos/editar/${product.id}`)}
                                                                                className="flex items-center gap-2 px-4 py-2 text-sm text-text-primary hover:bg-bg-deep transition-colors w-full text-left"
                                                                            >
                                                                                <Edit2 className="w-4 h-4" /> Editar
                                                                            </button>
                                                                            <button
                                                                                onClick={() => {
                                                                                    setOpenDropdown(null);
                                                                                    handleDelete(product.id, product.nome);
                                                                                }}
                                                                                className="flex items-center gap-2 px-4 py-2 text-sm text-brand-danger hover:bg-brand-danger/10 transition-colors w-full text-left"
                                                                            >
                                                                                <Trash2 className="w-4 h-4" /> Excluir
                                                                            </button>
                                                                        </>
                                                                    ) : (
                                                                        <button
                                                                            onClick={() => navigate(`/cadastro/produtos/detalhes/${product.id}`)}
                                                                            className="flex items-center gap-2 px-4 py-2 text-sm text-text-primary hover:bg-bg-deep transition-colors w-full text-left"
                                                                        >
                                                                            <ArrowRight className="w-4 h-4" /> Ver Detalhes
                                                                        </button>
                                                                    )}
                                                                </div>
                                                            </div>
                                                        </>
                                                    )}
                                                </div>
                                            </div>
                                        </td>
                                    </motion.tr>
                                ))}
                            </AnimatePresence>
                        </tbody>
                    </table>
                </div>

                {/* Paginação */}
                {sortedProducts.length > 0 && (
                    <div className="p-4 border-t border-border-subtle flex items-center justify-between bg-surface rounded-b-lg">
                        <div className="text-sm text-text-muted">
                            Mostrando <span className="font-medium text-text-primary">{(currentPage - 1) * ITEMS_PER_PAGE + 1}</span> a <span className="font-medium text-text-primary">{Math.min(currentPage * ITEMS_PER_PAGE, sortedProducts.length)}</span> de <span className="font-medium text-text-primary">{sortedProducts.length}</span> produtos
                        </div>
                        <div className="flex items-center gap-2">
                            <button
                                onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
                                disabled={currentPage === 1}
                                className="p-2 rounded-md border border-border-subtle text-text-muted hover:bg-bg-deep hover:text-text-primary disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                            >
                                <ChevronLeft className="w-4 h-4" />
                            </button>
                            
                            <div className="flex items-center gap-1">
                                {Array.from({ length: Math.ceil(sortedProducts.length / ITEMS_PER_PAGE) }).map((_, idx) => {
                                    const page = idx + 1;
                                    // Mostra max 5 botões de paginação
                                    if (
                                        page === 1 || 
                                        page === Math.ceil(sortedProducts.length / ITEMS_PER_PAGE) || 
                                        (page >= currentPage - 1 && page <= currentPage + 1)
                                    ) {
                                        return (
                                            <button
                                                key={page}
                                                onClick={() => setCurrentPage(page)}
                                                className={`w-8 h-8 rounded-md text-sm font-medium transition-colors ${
                                                    currentPage === page
                                                        ? 'bg-brand-primary text-white'
                                                        : 'hover:bg-bg-deep text-text-muted hover:text-text-primary'
                                                }`}
                                            >
                                                {page}
                                            </button>
                                        );
                                    }
                                    if (page === currentPage - 2 || page === currentPage + 2) {
                                        return <span key={page} className="text-text-muted px-1">...</span>;
                                    }
                                    return null;
                                })}
                            </div>

                            <button
                                onClick={() => setCurrentPage(p => Math.min(Math.ceil(sortedProducts.length / ITEMS_PER_PAGE), p + 1))}
                                disabled={currentPage === Math.ceil(sortedProducts.length / ITEMS_PER_PAGE)}
                                className="p-2 rounded-md border border-border-subtle text-text-muted hover:bg-bg-deep hover:text-text-primary disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                            >
                                <ChevronRight className="w-4 h-4" />
                            </button>
                        </div>
                    </div>
                )}
            </div>

            {/* Modal de Conciliação com o Inside ERP */}
            {activeCompanyId && (
                <ProductInsideCorrelationModal
                    isOpen={showCorrelationModal}
                    onClose={() => setShowCorrelationModal(false)}
                    companyId={activeCompanyId}
                    onSuccess={() => fetchProducts()}
                />
            )}
        </div>
    );
};

export default ProductList;
