import React, { useState, useEffect, useCallback } from 'react';
import {
    Link2,
    Unlink,
    Search,
    RefreshCw,
    CheckCircle2,
    AlertTriangle,
    Package,
    Wrench,
    X,
    Loader2,
    ShieldCheck,
} from 'lucide-react';
import { insideIntegrationApi } from '../../../services/insideIntegrationApi';

interface InsideCatalogCorrelationPanelProps {
    companyId: string;
    onCorrelationChanged?: () => void;
}

type ActiveDomain = 'SERVICOS' | 'PRODUTOS';

export const InsideCatalogCorrelationPanel: React.FC<InsideCatalogCorrelationPanelProps> = ({
    companyId,
    onCorrelationChanged,
}) => {
    const [activeDomain, setActiveDomain] = useState<ActiveDomain>('SERVICOS');
    const [searchQuery, setSearchQuery] = useState('');
    const [onlyPending, setOnlyPending] = useState(false);
    const [loadingList, setLoadingList] = useState(false);
    const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

    const [servicesList, setServicesList] = useState<Array<{
        entity_type: 'KIT' | 'OWN_SERVICE' | 'PRODUCT_SERVICE';
        entity_type_label: string;
        entity_id: string;
        codigo: string;
        nome: string;
        ativo: boolean;
        cod_servico_inside?: number | null;
        inside_descricao?: string | null;
        inside_em_operacao?: boolean | null;
        is_correlated: boolean;
    }>>([]);

    const [productsList, setProductsList] = useState<Array<{
        product_id: string;
        codigo: string;
        nome: string;
        ativo: boolean;
        cod_produto_inside?: number | null;
        saldo_stelmat: number;
        is_correlated: boolean;
    }>>([]);

    // Modal de seleção no catálogo ao vivo do Inside ERP
    const [pickerOpen, setPickerOpen] = useState(false);
    const [pickerTarget, setPickerTarget] = useState<{
        domain: ActiveDomain;
        entityType?: 'KIT' | 'OWN_SERVICE' | 'PRODUCT_SERVICE';
        entityId: string;
        entityName: string;
        currentCode?: number | null;
    } | null>(null);
    const [catalogSearch, setCatalogSearch] = useState('');
    const [loadingCatalog, setLoadingCatalog] = useState(false);
    const [savingLink, setSavingLink] = useState(false);
    const [catalogServicos, setCatalogServicos] = useState<Array<{
        cod_servico: number;
        descricao: string;
        valor_unitario: number;
        inativo: boolean;
        altera_descricao: boolean;
        em_operacao: boolean;
    }>>([]);
    const [catalogProdutos, setCatalogProdutos] = useState<Array<{
        cod_produto: number;
        descricao: string;
        unidade: string;
        cancelado: boolean;
        produto_bloqueado: boolean;
        em_operacao: boolean;
    }>>([]);

    const loadDomainItems = useCallback(async () => {
        if (!companyId) return;
        setLoadingList(true);
        try {
            if (activeDomain === 'SERVICOS') {
                const data = await insideIntegrationApi.listServicesCorrelation(companyId, {
                    search: searchQuery.trim() || undefined,
                    only_pending: onlyPending,
                });
                setServicesList(data);
            } else {
                const data = await insideIntegrationApi.listProductsCorrelation(companyId, {
                    search: searchQuery.trim() || undefined,
                    only_pending: onlyPending,
                    limit: 120,
                });
                setProductsList(data);
            }
        } catch (err: any) {
            setFeedback({
                type: 'error',
                message: err?.response?.data?.detail || 'Falha ao carregar itens para correlação.',
            });
        } finally {
            setLoadingList(false);
        }
    }, [companyId, activeDomain, searchQuery, onlyPending]);

    useEffect(() => {
        const timer = setTimeout(() => {
            loadDomainItems();
        }, 250);
        return () => clearTimeout(timer);
    }, [loadDomainItems]);

    const searchLiveInsideCatalog = useCallback(async (term: string, domain: ActiveDomain) => {
        if (!companyId) return;
        setLoadingCatalog(true);
        try {
            if (domain === 'SERVICOS') {
                const res = await insideIntegrationApi.searchCatalogServicos(companyId, {
                    search: term.trim() || undefined,
                    page: 1,
                    size: 40,
                });
                setCatalogServicos(res.items || []);
            } else {
                const res = await insideIntegrationApi.searchCatalogProdutos(companyId, {
                    search: term.trim() || undefined,
                    page: 1,
                    size: 40,
                });
                setCatalogProdutos(res.items || []);
            }
        } catch (err: any) {
            setFeedback({
                type: 'error',
                message: err?.response?.data?.detail || 'Erro ao consultar catálogo ao vivo no Inside ERP.',
            });
        } finally {
            setLoadingCatalog(false);
        }
    }, [companyId]);

    const handleOpenPicker = (target: {
        domain: ActiveDomain;
        entityType?: 'KIT' | 'OWN_SERVICE' | 'PRODUCT_SERVICE';
        entityId: string;
        entityName: string;
        currentCode?: number | null;
    }) => {
        setPickerTarget(target);
        const initialTerm = target.domain === 'SERVICOS' ? (target.currentCode ? String(target.currentCode) : '203') : (target.currentCode ? String(target.currentCode) : '');
        setCatalogSearch(initialTerm);
        setPickerOpen(true);
        searchLiveInsideCatalog(initialTerm, target.domain);
    };

    const handleBindCode = async (insideCode: number | null) => {
        if (!pickerTarget) return;
        setSavingLink(true);
        setFeedback(null);
        try {
            if (pickerTarget.domain === 'SERVICOS' && pickerTarget.entityType) {
                const res = await insideIntegrationApi.linkServiceCorrelation(companyId, {
                    entity_type: pickerTarget.entityType,
                    entity_id: pickerTarget.entityId,
                    cod_servico: insideCode,
                });
                setFeedback({ type: 'success', message: res.message });
            } else {
                const res = await insideIntegrationApi.linkProductCorrelation(companyId, {
                    product_id: pickerTarget.entityId,
                    cod_produto: insideCode,
                });
                setFeedback({ type: 'success', message: res.message });
            }
            setPickerOpen(false);
            setPickerTarget(null);
            await loadDomainItems();
            onCorrelationChanged?.();
        } catch (err: any) {
            setFeedback({
                type: 'error',
                message: err?.response?.data?.detail || 'Erro ao salvar correlação com o Inside ERP.',
            });
        } finally {
            setSavingLink(false);
        }
    };

    const handleUnlinkDirect = async (target: {
        domain: ActiveDomain;
        entityType?: 'KIT' | 'OWN_SERVICE' | 'PRODUCT_SERVICE';
        entityId: string;
        entityName: string;
    }) => {
        if (!window.confirm(`Remover a correlação Inside ERP de "${target.entityName}"?`)) return;
        setSavingLink(true);
        setFeedback(null);
        try {
            if (target.domain === 'SERVICOS' && target.entityType) {
                const res = await insideIntegrationApi.linkServiceCorrelation(companyId, {
                    entity_type: target.entityType,
                    entity_id: target.entityId,
                    cod_servico: null,
                });
                setFeedback({ type: 'success', message: res.message });
            } else {
                const res = await insideIntegrationApi.linkProductCorrelation(companyId, {
                    product_id: target.entityId,
                    cod_produto: null,
                });
                setFeedback({ type: 'success', message: res.message });
            }
            await loadDomainItems();
            onCorrelationChanged?.();
        } catch (err: any) {
            setFeedback({
                type: 'error',
                message: err?.response?.data?.detail || 'Erro ao remover correlação.',
            });
        } finally {
            setSavingLink(false);
        }
    };

    return (
        <div className="space-y-4 pt-4 border-t border-border-subtle">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                <div>
                    <h4 className="text-sm font-bold text-text-primary flex items-center gap-2">
                        <ShieldCheck className="w-4 h-4 text-emerald-600" />
                        Correlação Obrigatória para Envio de Vendas (Empresa 1 — Stelmat)
                    </h4>
                    <p className="text-xs text-text-muted mt-0.5">
                        Separação estrita entre <strong>Serviços / Recorrência Mensal (`codServico`)</strong> e <strong>Produtos Físicos (`codProduto`)</strong>. O envio ao ERP exige 100% dos itens ativos e em operação.
                    </p>
                </div>

                <div className="flex items-center gap-2">
                    <button
                        type="button"
                        onClick={() => setActiveDomain('SERVICOS')}
                        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold border transition-colors cursor-pointer ${
                            activeDomain === 'SERVICOS'
                                ? 'bg-emerald-600 text-white border-emerald-600 shadow-xs'
                                : 'bg-surface text-text-muted border-border-subtle hover:text-text-primary'
                        }`}
                    >
                        <Wrench className="w-3.5 h-3.5" />
                        Serviços &amp; Recorrência (codServico)
                    </button>
                    <button
                        type="button"
                        onClick={() => setActiveDomain('PRODUTOS')}
                        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold border transition-colors cursor-pointer ${
                            activeDomain === 'PRODUTOS'
                                ? 'bg-sky-600 text-white border-sky-600 shadow-xs'
                                : 'bg-surface text-text-muted border-border-subtle hover:text-text-primary'
                        }`}
                    >
                        <Package className="w-3.5 h-3.5" />
                        Produtos Físicos (codProduto)
                    </button>
                </div>
            </div>

            {feedback && (
                <div
                    className={`p-3 rounded-xl border text-xs flex items-center justify-between gap-3 ${
                        feedback.type === 'success'
                            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300'
                            : 'bg-rose-500/10 border-rose-500/30 text-rose-700 dark:text-rose-300'
                    }`}
                >
                    <span className="font-medium">{feedback.message}</span>
                    <button
                        type="button"
                        onClick={() => setFeedback(null)}
                        className="text-[11px] font-bold underline cursor-pointer shrink-0"
                    >
                        Fechar
                    </button>
                </div>
            )}

            {/* Barra de Filtro */}
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 bg-bg-deep/40 p-3 rounded-xl border border-border-subtle">
                <div className="relative flex-1">
                    <Search className="w-3.5 h-3.5 text-text-muted absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder={
                            activeDomain === 'SERVICOS'
                                ? 'Filtrar kit de recorrência, serviço próprio ou código Inside (ex: 203)...'
                                : 'Filtrar produto físico por nome, SKU ou codProduto Inside...'
                        }
                        className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-surface text-text-primary focus:outline-none focus:ring-2 focus:ring-brand-primary/40"
                    />
                </div>

                <label className="flex items-center gap-2 text-xs font-semibold text-text-secondary cursor-pointer select-none px-2">
                    <input
                        type="checkbox"
                        checked={onlyPending}
                        onChange={(e) => setOnlyPending(e.target.checked)}
                        className="rounded border-border-strong"
                    />
                    Somente Pendentes
                </label>

                <button
                    type="button"
                    onClick={loadDomainItems}
                    disabled={loadingList}
                    className="flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border border-border-subtle bg-surface hover:bg-surface-hover text-text-primary cursor-pointer"
                >
                    <RefreshCw className={`w-3.5 h-3.5 ${loadingList ? 'animate-spin text-brand-primary' : ''}`} />
                    Atualizar
                </button>
            </div>

            {/* Tabela de Itens */}
            <div className="overflow-x-auto border border-border-subtle rounded-xl bg-surface">
                {loadingList ? (
                    <div className="p-8 flex items-center justify-center gap-2 text-xs text-text-muted">
                        <Loader2 className="w-4 h-4 animate-spin text-brand-primary" />
                        Consultando correlações e validando status no Inside ERP...
                    </div>
                ) : activeDomain === 'SERVICOS' ? (
                    servicesList.length === 0 ? (
                        <div className="p-8 text-center text-xs text-text-muted">
                            Nenhum kit de recorrência ou serviço encontrado para os filtros informados.
                        </div>
                    ) : (
                        <table className="w-full text-left border-collapse text-xs">
                            <thead>
                                <tr className="bg-bg-deep border-b border-border-subtle text-text-muted uppercase text-[10px] tracking-wider">
                                    <th className="py-2.5 px-4">Origem Cerberus</th>
                                    <th className="py-2.5 px-3">Nome do Kit / Serviço</th>
                                    <th className="py-2.5 px-3">Correlação Inside (codServico)</th>
                                    <th className="py-2.5 px-3">Status Operacional</th>
                                    <th className="py-2.5 px-4 text-right">Ações</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-border-subtle">
                                {servicesList.map((srv) => (
                                    <tr key={`${srv.entity_type}-${srv.entity_id}`} className="hover:bg-bg-deep/30">
                                        <td className="py-2.5 px-4 whitespace-nowrap">
                                            <span className="px-2 py-0.5 rounded bg-bg-deep border border-border-subtle font-mono text-[10px] font-bold text-text-secondary">
                                                {srv.entity_type_label}
                                            </span>
                                        </td>
                                        <td className="py-2.5 px-3 font-semibold text-text-primary">
                                            {srv.nome}
                                            {!srv.ativo && (
                                                <span className="ml-2 px-1.5 py-0.5 text-[10px] rounded bg-rose-500/15 text-rose-600 font-bold">
                                                    Inativo no Cerberus
                                                </span>
                                            )}
                                        </td>
                                        <td className="py-2.5 px-3">
                                            {srv.cod_servico_inside ? (
                                                <div>
                                                    <span className="font-mono font-bold text-emerald-700 dark:text-emerald-400">
                                                        #{String(srv.cod_servico_inside).padStart(6, '0')}
                                                    </span>
                                                    {srv.inside_descricao && (
                                                        <span className="block text-[11px] text-text-muted truncate max-w-[280px]">
                                                            {srv.inside_descricao}
                                                        </span>
                                                    )}
                                                </div>
                                            ) : (
                                                <span className="text-text-muted italic">Não correlacionado</span>
                                            )}
                                        </td>
                                        <td className="py-2.5 px-3 whitespace-nowrap">
                                            {srv.is_correlated ? (
                                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                                                    <CheckCircle2 className="w-3 h-3" /> Ativo &amp; Em Operação
                                                </span>
                                            ) : srv.cod_servico_inside && srv.inside_em_operacao === false ? (
                                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-500/15 text-rose-600 border border-rose-500/30">
                                                    <AlertTriangle className="w-3 h-3" /> Inativo no Inside ERP
                                                </span>
                                            ) : (
                                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30">
                                                    <AlertTriangle className="w-3 h-3" /> Pendente (Bloqueia Envio)
                                                </span>
                                            )}
                                        </td>
                                        <td className="py-2.5 px-4 text-right whitespace-nowrap">
                                            <div className="inline-flex items-center gap-1.5">
                                                <button
                                                    type="button"
                                                    onClick={() =>
                                                        handleOpenPicker({
                                                            domain: 'SERVICOS',
                                                            entityType: srv.entity_type,
                                                            entityId: srv.entity_id,
                                                            entityName: srv.nome,
                                                            currentCode: srv.cod_servico_inside,
                                                        })
                                                    }
                                                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-bold bg-emerald-600 hover:bg-emerald-700 text-white cursor-pointer"
                                                >
                                                    <Link2 className="w-3 h-3" />
                                                    {srv.cod_servico_inside ? 'Alterar' : 'Correlacionar'}
                                                </button>
                                                {srv.cod_servico_inside && (
                                                    <button
                                                        type="button"
                                                        onClick={() =>
                                                            handleUnlinkDirect({
                                                                domain: 'SERVICOS',
                                                                entityType: srv.entity_type,
                                                                entityId: srv.entity_id,
                                                                entityName: srv.nome,
                                                            })
                                                        }
                                                        disabled={savingLink}
                                                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-semibold border border-border-subtle hover:bg-rose-500/10 hover:text-rose-600 text-text-muted cursor-pointer"
                                                        title="Remover vínculo"
                                                    >
                                                        <Unlink className="w-3 h-3" />
                                                    </button>
                                                )}
                                            </div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    )
                ) : productsList.length === 0 ? (
                    <div className="p-8 text-center text-xs text-text-muted">
                        Nenhum produto físico encontrado para os filtros informados.
                    </div>
                ) : (
                    <table className="w-full text-left border-collapse text-xs">
                        <thead>
                            <tr className="bg-bg-deep border-b border-border-subtle text-text-muted uppercase text-[10px] tracking-wider">
                                <th className="py-2.5 px-4">SKU Cerberus</th>
                                <th className="py-2.5 px-3">Produto Físico</th>
                                <th className="py-2.5 px-3">Cód. Produto Inside (codProduto)</th>
                                <th className="py-2.5 px-3">Status</th>
                                <th className="py-2.5 px-4 text-right">Ações</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle">
                            {productsList.map((prd) => (
                                <tr key={prd.product_id} className="hover:bg-bg-deep/30">
                                    <td className="py-2.5 px-4 font-mono font-bold text-text-secondary whitespace-nowrap">
                                        {prd.codigo}
                                    </td>
                                    <td className="py-2.5 px-3 font-semibold text-text-primary">
                                        {prd.nome}
                                        {!prd.ativo && (
                                            <span className="ml-2 px-1.5 py-0.5 text-[10px] rounded bg-rose-500/15 text-rose-600 font-bold">
                                                Inativo no Cerberus
                                            </span>
                                        )}
                                    </td>
                                    <td className="py-2.5 px-3 font-mono">
                                        {prd.cod_produto_inside ? (
                                            <span className="font-bold text-sky-700 dark:text-sky-400">
                                                #{String(prd.cod_produto_inside).padStart(6, '0')}
                                            </span>
                                        ) : (
                                            <span className="text-text-muted italic font-sans">Não correlacionado</span>
                                        )}
                                    </td>
                                    <td className="py-2.5 px-3 whitespace-nowrap">
                                        {prd.is_correlated ? (
                                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                                                <CheckCircle2 className="w-3 h-3" /> Correlacionado &amp; Ativo
                                            </span>
                                        ) : (
                                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30">
                                                <AlertTriangle className="w-3 h-3" /> Pendente (Bloqueia Envio)
                                            </span>
                                        )}
                                    </td>
                                    <td className="py-2.5 px-4 text-right whitespace-nowrap">
                                        <div className="inline-flex items-center gap-1.5">
                                            <button
                                                type="button"
                                                onClick={() =>
                                                    handleOpenPicker({
                                                        domain: 'PRODUTOS',
                                                        entityId: prd.product_id,
                                                        entityName: prd.nome,
                                                        currentCode: prd.cod_produto_inside,
                                                    })
                                                }
                                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-bold bg-sky-600 hover:bg-sky-700 text-white cursor-pointer"
                                            >
                                                <Link2 className="w-3 h-3" />
                                                {prd.cod_produto_inside ? 'Alterar' : 'Correlacionar'}
                                            </button>
                                            {prd.cod_produto_inside && (
                                                <button
                                                    type="button"
                                                    onClick={() =>
                                                        handleUnlinkDirect({
                                                            domain: 'PRODUTOS',
                                                            entityId: prd.product_id,
                                                            entityName: prd.nome,
                                                        })
                                                    }
                                                    disabled={savingLink}
                                                    className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-semibold border border-border-subtle hover:bg-rose-500/10 hover:text-rose-600 text-text-muted cursor-pointer"
                                                    title="Remover vínculo"
                                                >
                                                    <Unlink className="w-3 h-3" />
                                                </button>
                                            )}
                                        </div>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                )}
            </div>

            {/* Modal de Busca ao Vivo no Inside ERP */}
            {pickerOpen && pickerTarget && (
                <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
                    <div className="bg-surface border border-border-subtle rounded-2xl shadow-2xl w-full max-w-2xl overflow-hidden flex flex-col max-h-[85vh]">
                        <div className="p-4 border-b border-border-subtle flex items-center justify-between bg-bg-deep/50">
                            <div>
                                <h3 className="text-sm font-bold text-text-primary">
                                    {pickerTarget.domain === 'SERVICOS'
                                        ? 'Vincular ao Catálogo de Serviços do Inside ERP (codServico)'
                                        : 'Vincular ao Catálogo de Produtos do Inside ERP (codProduto)'}
                                </h3>
                                <p className="text-xs text-text-muted mt-0.5">
                                    Item Cerberus: <strong className="text-text-primary">{pickerTarget.entityName}</strong>
                                </p>
                            </div>
                            <button
                                type="button"
                                onClick={() => setPickerOpen(false)}
                                className="p-1.5 rounded-lg hover:bg-surface-hover text-text-muted hover:text-text-primary cursor-pointer"
                            >
                                <X className="w-4 h-4" />
                            </button>
                        </div>

                        <div className="p-4 border-b border-border-subtle flex items-center gap-2">
                            <div className="relative flex-1">
                                <Search className="w-4 h-4 text-text-muted absolute left-3 top-1/2 -translate-y-1/2" />
                                <input
                                    type="text"
                                    value={catalogSearch}
                                    onChange={(e) => setCatalogSearch(e.target.value)}
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter') {
                                            e.preventDefault();
                                            searchLiveInsideCatalog(catalogSearch, pickerTarget.domain);
                                        }
                                    }}
                                    placeholder={
                                        pickerTarget.domain === 'SERVICOS'
                                            ? 'Digite o código (ex: 203) ou descrição do serviço no Inside ERP...'
                                            : 'Digite o código ou descrição do produto no Inside ERP...'
                                    }
                                    className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-border-strong bg-bg-surface text-text-primary focus:outline-none focus:ring-2 focus:ring-brand-primary/40"
                                />
                            </div>
                            <button
                                type="button"
                                onClick={() => searchLiveInsideCatalog(catalogSearch, pickerTarget.domain)}
                                disabled={loadingCatalog}
                                className="px-4 py-2 rounded-lg text-xs font-bold bg-brand-primary text-white hover:opacity-90 cursor-pointer flex items-center gap-1.5"
                            >
                                {loadingCatalog ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
                                Buscar no Inside
                            </button>
                        </div>

                        <div className="flex-1 overflow-y-auto divide-y divide-border-subtle">
                            {loadingCatalog ? (
                                <div className="p-10 flex items-center justify-center gap-2 text-xs text-text-muted">
                                    <Loader2 className="w-4 h-4 animate-spin text-brand-primary" />
                                    Consultando Inside ERP (Empresa 1 — Stelmat) em tempo real...
                                </div>
                            ) : pickerTarget.domain === 'SERVICOS' ? (
                                catalogServicos.length === 0 ? (
                                    <div className="p-8 text-center text-xs text-text-muted">
                                        Nenhum serviço retornado pelo Inside ERP para esta busca.
                                    </div>
                                ) : (
                                    catalogServicos.map((item) => (
                                        <div
                                            key={item.cod_servico}
                                            className="p-3.5 flex items-center justify-between gap-3 hover:bg-bg-deep/30"
                                        >
                                            <div className="min-w-0">
                                                <div className="flex items-center gap-2">
                                                    <span className="font-mono font-bold text-xs text-emerald-700 dark:text-emerald-400">
                                                        #{String(item.cod_servico).padStart(6, '0')}
                                                    </span>
                                                    <span className="font-semibold text-xs text-text-primary truncate">
                                                        {item.descricao}
                                                    </span>
                                                </div>
                                                <div className="flex items-center gap-2 mt-1">
                                                    {item.em_operacao ? (
                                                        <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
                                                            Em Operação (Ativo)
                                                        </span>
                                                    ) : (
                                                        <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-rose-500/15 text-rose-600">
                                                            Inativo no Inside
                                                        </span>
                                                    )}
                                                </div>
                                            </div>
                                            <button
                                                type="button"
                                                disabled={!item.em_operacao || savingLink}
                                                onClick={() => handleBindCode(item.cod_servico)}
                                                className={`px-3 py-1.5 rounded-lg text-xs font-bold shrink-0 ${
                                                    item.em_operacao
                                                        ? 'bg-emerald-600 hover:bg-emerald-700 text-white cursor-pointer'
                                                        : 'bg-bg-deep text-text-muted opacity-50 cursor-not-allowed'
                                                }`}
                                            >
                                                Vincular #{item.cod_servico}
                                            </button>
                                        </div>
                                    ))
                                )
                            ) : catalogProdutos.length === 0 ? (
                                <div className="p-8 text-center text-xs text-text-muted">
                                    Nenhum produto retornado pelo Inside ERP para esta busca.
                                </div>
                            ) : (
                                catalogProdutos.map((item) => (
                                    <div
                                        key={item.cod_produto}
                                        className="p-3.5 flex items-center justify-between gap-3 hover:bg-bg-deep/30"
                                    >
                                        <div className="min-w-0">
                                            <div className="flex items-center gap-2">
                                                <span className="font-mono font-bold text-xs text-sky-700 dark:text-sky-400">
                                                    #{String(item.cod_produto).padStart(6, '0')}
                                                </span>
                                                <span className="font-semibold text-xs text-text-primary truncate">
                                                    {item.descricao}
                                                </span>
                                                <span className="text-[10px] font-mono text-text-muted">({item.unidade})</span>
                                            </div>
                                            <div className="flex items-center gap-2 mt-1">
                                                {item.em_operacao ? (
                                                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
                                                        Em Operação (Ativo)
                                                    </span>
                                                ) : (
                                                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-rose-500/15 text-rose-600">
                                                        Cancelado / Bloqueado
                                                    </span>
                                                )}
                                            </div>
                                        </div>
                                        <button
                                            type="button"
                                            disabled={!item.em_operacao || savingLink}
                                            onClick={() => handleBindCode(item.cod_produto)}
                                            className={`px-3 py-1.5 rounded-lg text-xs font-bold shrink-0 ${
                                                item.em_operacao
                                                    ? 'bg-sky-600 hover:bg-sky-700 text-white cursor-pointer'
                                                    : 'bg-bg-deep text-text-muted opacity-50 cursor-not-allowed'
                                            }`}
                                        >
                                            Vincular #{item.cod_produto}
                                        </button>
                                    </div>
                                ))
                            )}
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
};
