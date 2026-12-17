import { useState, useEffect, useMemo } from 'react';
import { Search, Loader2, Package, X } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { productApi } from '../api/productApi';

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

interface ProductSearchModalProps {
    isOpen: boolean;
    onClose: () => void;
    onSelect: (product: any) => void;
}

export function ProductSearchModal({ isOpen, onClose, onSelect }: ProductSearchModalProps) {
    const [searchQuery, setSearchQuery] = useState('');
    const [products, setProducts] = useState<any[]>([]);
    const [loading, setLoading] = useState(false);
    const [sortBy, setSortBy] = useState<'relevance' | 'stock' | 'cost'>('relevance');

    useEffect(() => {
        if (isOpen) {
            setSearchQuery('');
            setProducts([]);
            setSortBy('relevance');
        }
    }, [isOpen]);

    useEffect(() => {
        if (!isOpen) return;

        const controller = new AbortController();
        const delay = searchQuery.trim() ? 250 : 0;

        const timer = setTimeout(async () => {
            setLoading(true);
            try {
                const cleanQ = searchQuery.trim();
                const data = await productApi.list(
                    { q: cleanQ || undefined, limit: 150 },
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
        }, delay);

        return () => {
            clearTimeout(timer);
            controller.abort();
        };
    }, [searchQuery, isOpen]);

    const sortedProducts = useMemo(() => {
        if (sortBy === 'relevance') return products;
        const copy = [...products];
        if (sortBy === 'stock') {
            const getStock = (p: any) => {
                const st1 = p.inside_stocks?.find((s: any) => String(s.empresa_erp) === '1');
                return st1 ? Number(st1.saldo || 0) : Number(p.inside_cached_saldo || 0);
            };
            copy.sort((a, b) => getStock(b) - getStock(a));
        } else if (sortBy === 'cost') {
            const getCost = (p: any) => {
                const st1 = p.inside_stocks?.find((s: any) => String(s.empresa_erp) === '1');
                return Number(st1?.custo ?? p.inside_cached_custo ?? p.vlr_referencia_revenda ?? 0);
            };
            copy.sort((a, b) => getCost(a) - getCost(b));
        }
        return copy;
    }, [products, sortBy]);

    if (!isOpen) return null;

    return (
        <AnimatePresence>
            <div className="fixed inset-0 z-[200] flex items-center justify-center p-4">
                <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
                <motion.div
                    initial={{ opacity: 0, scale: 0.95 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.95 }}
                    transition={{ duration: 0.2 }}
                    className="relative bg-surface w-full max-w-3xl max-h-[85vh] flex flex-col rounded-2xl shadow-2xl overflow-hidden"
                >
                    <div className="px-6 py-5 flex items-center justify-between border-b border-border-subtle flex-none bg-surface z-10">
                        <h2 className="text-xl font-bold text-text-primary flex items-center gap-2">
                            <div className="w-10 h-10 rounded-xl bg-brand-primary/10 text-brand-primary flex items-center justify-center">
                                <Search size={20} />
                            </div>
                            Buscar Produto
                        </h2>
                        <button onClick={onClose} className="p-2 text-text-muted hover:text-text-primary hover:bg-bg-deep rounded-xl transition-colors cursor-pointer">
                            <X size={20} />
                        </button>
                    </div>

                    <div className="p-6 border-b border-border-subtle bg-bg-deep/10 space-y-2.5">
                        <div className="relative">
                            <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-text-muted w-5 h-5" />
                            <input
                                type="text"
                                placeholder="Digite o nome, código Inside ERP (ex: 6627, 10122), SKU (PRD-...) ou NCM..."
                                value={searchQuery}
                                onChange={(e) => setSearchQuery(e.target.value)}
                                className="w-full pl-12 pr-10 py-3 rounded-xl border border-border-subtle bg-surface focus:border-brand-primary outline-none transition-all text-sm shadow-sm"
                                autoFocus
                            />
                            {loading ? (
                                <Loader2 className="absolute right-3.5 top-1/2 -translate-y-1/2 text-brand-primary w-4 h-4 animate-spin" />
                            ) : searchQuery ? (
                                <button
                                    type="button"
                                    onClick={() => setSearchQuery('')}
                                    className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary bg-bg-deep rounded-full p-1 cursor-pointer"
                                    title="Limpar busca"
                                >
                                    <X className="w-3.5 h-3.5" />
                                </button>
                            ) : null}
                        </div>
                        <div className="flex items-center justify-between text-xs text-text-muted">
                            <span>{loading ? 'Buscando produtos...' : `${sortedProducts.length} produto(s) encontrado(s)`}</span>
                            <select
                                value={sortBy}
                                onChange={(e) => setSortBy(e.target.value as 'relevance' | 'stock' | 'cost')}
                                className="bg-surface border border-border-subtle rounded-lg px-2.5 py-1 text-xs text-text-primary"
                                title="Ordenar resultados"
                            >
                                <option value="relevance">Mais Relevantes</option>
                                <option value="stock">Maior Saldo ERP</option>
                                <option value="cost">Menor Custo</option>
                            </select>
                        </div>
                    </div>

                    <div className="flex-1 overflow-y-auto p-6 bg-bg-deep/5">
                        {loading && sortedProducts.length === 0 ? (
                            <div className="flex flex-col items-center justify-center h-40 text-text-muted">
                                <Loader2 className="w-8 h-8 animate-spin mb-4 text-brand-primary" />
                                <p className="text-sm font-medium">Buscando produtos...</p>
                            </div>
                        ) : sortedProducts.length === 0 ? (
                            <div className="flex flex-col items-center justify-center h-40 text-text-muted bg-surface rounded-xl border border-dashed border-border-subtle">
                                <Package className="w-8 h-8 mb-3 opacity-50" />
                                <p className="text-sm font-medium">Nenhum produto encontrado...</p>
                            </div>
                        ) : (
                            <div className="space-y-2">
                                {sortedProducts.map((product) => {
                                    const st1 = product.inside_stocks?.find((s: any) => String(s.empresa_erp) === '1');
                                    const erpCode = product.codigo_service || st1?.cod_produto_erp;
                                    const saldoErp = st1 ? Number(st1.saldo || 0) : Number(product.inside_cached_saldo || 0);
                                    return (
                                        <div
                                            key={product.id}
                                            onClick={() => {
                                                onSelect(product);
                                                onClose();
                                            }}
                                            className="flex items-center justify-between p-4 rounded-xl border border-border-subtle bg-surface hover:border-brand-primary/50 hover:shadow-md transition-all cursor-pointer group gap-4"
                                        >
                                            <div className="flex items-center gap-4 min-w-0">
                                                <div className="w-12 h-12 rounded-lg bg-bg-deep border border-border-subtle flex items-center justify-center flex-shrink-0 group-hover:bg-brand-primary/5 transition-colors">
                                                    <Package className="w-6 h-6 text-text-muted group-hover:text-brand-primary transition-colors" />
                                                </div>
                                                <div className="min-w-0">
                                                    <div className="flex flex-wrap items-center gap-2 mb-1">
                                                        <span className="text-xs font-bold text-text-muted bg-bg-deep px-2 py-0.5 rounded uppercase tracking-wider">
                                                            {product.codigo || 'SEM CÓDIGO'}
                                                        </span>
                                                        {erpCode && (
                                                            <span className="text-xs font-mono font-bold text-cyan-700 dark:text-cyan-300 bg-cyan-500/10 border border-cyan-500/20 px-2 py-0.5 rounded">
                                                                ERP #{erpCode}
                                                            </span>
                                                        )}
                                                        {product.ncm_codigo && (
                                                            <span className="text-xs font-bold text-text-muted bg-bg-deep px-2 py-0.5 rounded uppercase tracking-wider">
                                                                NCM: {product.ncm_codigo}
                                                            </span>
                                                        )}
                                                        {erpCode && (
                                                            <span className={`text-[11px] font-semibold px-2 py-0.5 rounded ${
                                                                saldoErp > 0
                                                                    ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                                                                    : 'bg-bg-deep text-text-muted'
                                                            }`}>
                                                                Saldo ERP: {saldoErp} {product.unidade || 'UN'}
                                                            </span>
                                                        )}
                                                    </div>
                                                    <h3 className="text-sm font-bold text-text-primary group-hover:text-brand-primary transition-colors truncate">
                                                        <HighlightText text={product.nome || ''} query={searchQuery} />
                                                    </h3>
                                                </div>
                                            </div>
                                            <div className="text-brand-primary font-bold text-sm bg-brand-primary/10 px-4 py-2 rounded-lg group-hover:bg-brand-primary group-hover:text-white transition-colors shrink-0">
                                                Selecionar
                                            </div>
                                        </div>
                                    );
                                })}
                            </div>
                        )}
                    </div>
                </motion.div>
            </div>
        </AnimatePresence>
    );
}
