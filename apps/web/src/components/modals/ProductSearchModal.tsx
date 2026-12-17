import { useState, useEffect, useMemo, useRef } from 'react';
import { Search, X, Loader2, PackageOpen, Plus, Database, Info, Building2, Tag, Coins, Boxes, ReceiptText } from 'lucide-react';
import { api } from '../../services/api';
import { Button } from '../ui/Button';
import { QuickProductCreateModal } from './QuickProductCreateModal';
import type { Product } from '../../modules/products/types';

interface ProductSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelect?: (product: Product) => void;
  title?: string;
  salesBudgetId?: string;
  licitacaoId?: string;
  salesTeamId?: string;
  targetEmpresaErp?: '1' | '2';
  onlyErpCorrelated?: boolean;
  multiSelect?: boolean;
  onSelectMany?: (products: Product[]) => void;
}

function HighlightText({ text, query }: { text: string; query: string }) {
  const clean = query.trim();
  if (!clean || !text) return <>{text}</>;
  const tokens = Array.from(
    new Set(
      clean
        .split(/[\s,;]+/)
        .map((t) => t.trim())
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

export function ProductSearchModal({
  isOpen,
  onClose,
  onSelect,
  title = 'Buscar Produto',
  salesBudgetId,
  licitacaoId,
  salesTeamId,
  targetEmpresaErp,
  onlyErpCorrelated = false,
  multiSelect = false,
  onSelectMany
}: ProductSearchModalProps) {
  const [searchTerm, setSearchTerm] = useState('');
  const [results, setResults] = useState<Product[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [isQuickCreateOpen, setIsQuickCreateOpen] = useState(false);
  const [selectedProducts, setSelectedProducts] = useState<Product[]>([]);
  const [onlyAvailable, setOnlyAvailable] = useState(false);
  const [sortBy, setSortBy] = useState<'relevance' | 'stock' | 'cost'>('relevance');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isOpen) {
      setSearchTerm('');
      setResults([]);
      setSelectedProducts([]);
      setTimeout(() => inputRef.current?.focus(), 100);
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;

    const controller = new AbortController();
    const delayDebounceFn = setTimeout(() => {
      async function fetchProducts() {
        setIsSearching(true);
        try {
          const params: {
            limit: number;
            q?: string;
            sales_budget_id?: string;
            licitacao_id?: string;
            sales_team_id?: string;
            empresa_erp?: string;
            only_erp_correlated?: boolean;
            only_available?: boolean;
          } = { limit: 200 };

          const cleanQuery = searchTerm.trimStart();
          if (cleanQuery.length >= 1) {
            params.q = cleanQuery;
          }
          if (salesBudgetId) {
            params.sales_budget_id = salesBudgetId;
          }
          if (licitacaoId) {
            params.licitacao_id = licitacaoId;
          }
          if (salesTeamId) {
            params.sales_team_id = salesTeamId;
          }
          if (targetEmpresaErp) {
            params.empresa_erp = targetEmpresaErp;
            params.only_erp_correlated = true;
          } else if (onlyErpCorrelated) {
            params.only_erp_correlated = true;
          }
          if (onlyAvailable) {
            params.only_available = true;
          }

          const res = await api.get('/cadastro/produtos', { params, signal: controller.signal });
          setResults(res.data);
        } catch (err: any) {
          if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') return;
          console.error('Erro ao buscar produtos', err);
        } finally {
          if (!controller.signal.aborted) {
            setIsSearching(false);
          }
        }
      }
      fetchProducts();
    }, 250);

    return () => {
      clearTimeout(delayDebounceFn);
      controller.abort();
    };
  }, [searchTerm, salesBudgetId, licitacaoId, salesTeamId, targetEmpresaErp, onlyErpCorrelated, onlyAvailable, isOpen]);

  const sortedResults = useMemo(() => {
    if (sortBy === 'relevance') return results;
    const copy = [...results];
    if (sortBy === 'stock') {
      const getStock = (p: Product) =>
        (p.inside_stocks || []).reduce((acc, s) => acc + Number(s.saldo || 0), 0);
      copy.sort((a, b) => getStock(b) - getStock(a));
    } else if (sortBy === 'cost') {
      const getCost = (p: Product) =>
        Number((p as any).inside_cached_custo ?? p.inside_stocks?.[0]?.custo ?? p.vlr_referencia_revenda ?? 0);
      copy.sort((a, b) => getCost(a) - getCost(b));
    }
    return copy;
  }, [results, sortBy]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[200] flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="bg-surface rounded-xl shadow-2xl w-full max-w-3xl overflow-hidden flex flex-col max-h-[85vh]">
        {/* Header */}
        <div className="flex justify-between items-center p-4 border-b border-border-subtle bg-bg-subtle">
          <h3 className="font-semibold text-lg flex items-center gap-2 text-text-primary">
            <Search className="w-5 h-5 text-brand-primary" />
            {title}
          </h3>
          <button onClick={onClose} className="p-1 hover:bg-black/5 rounded-md transition-colors text-text-muted hover:text-text-primary">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Search Input */}
        <div className="p-4 border-b border-border-subtle bg-bg-subtle">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-text-muted w-5 h-5" />
            <input
              ref={inputRef}
              type="text"
              placeholder="Digite o nome, código Inside ERP, SKU, marca ou NCM do produto..."
              className="w-full pl-10 pr-10 py-3 bg-bg-subtle border border-border-subtle rounded-lg focus:border-brand-primary focus:ring-1 focus:ring-brand-primary/20 outline-none transition-all text-text-primary"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
            {isSearching && (
              <Loader2 className="absolute right-3 top-1/2 -translate-y-1/2 text-brand-primary w-5 h-5 animate-spin" />
            )}
            {searchTerm && !isSearching && (
              <button 
                onClick={() => setSearchTerm('')}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary bg-bg-deep rounded-full p-0.5"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>
          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 cursor-pointer select-none text-xs font-medium text-text-primary">
              <input
                type="checkbox"
                checked={onlyAvailable}
                onChange={(e) => setOnlyAvailable(e.target.checked)}
                className="w-4 h-4 rounded border-border-strong text-brand-primary focus:ring-brand-primary"
              />
              <span>Apenas itens aptos (com Saldo em Estoque ou Cotação &lt; 30 dias)</span>
            </label>
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-medium text-text-muted">
                {isSearching ? 'Buscando...' : `${sortedResults.length} resultado(s)`}
              </span>
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as 'relevance' | 'stock' | 'cost')}
                className="bg-surface border border-border-subtle rounded-md px-2 py-1 text-[11px] text-text-primary"
                title="Ordenar resultados"
              >
                <option value="relevance">Mais Relevantes</option>
                <option value="stock">Maior Saldo ERP</option>
                <option value="cost">Menor Custo</option>
              </select>
            </div>
          </div>
        </div>

        {/* Results Area */}
        <div className="overflow-y-auto flex-1 bg-bg-deep/30 p-4">
          <div className="space-y-2">
            {!searchTerm && results.length === 0 && (
              <div className="flex flex-col items-center justify-center py-12 text-center text-text-muted">
                <PackageOpen className="w-12 h-12 mb-3 opacity-20" />
                <p>
                  {targetEmpresaErp
                    ? `Carregando itens cadastrados no ERP da Empresa ${targetEmpresaErp === '2' ? '02 (Stelseg)' : '01 (Stelmat)'}...`
                    : 'Use a barra de pesquisa acima para encontrar um produto.'}
                </p>
                <p className="text-sm mt-1 opacity-70">
                  {targetEmpresaErp
                    ? 'Pesquise por código do ERP Inside, nome, SKU ou NCM.'
                    : 'Você pode pesquisar por código externo, nome ou NCM.'}
                </p>
              </div>
            )}

            {sortedResults.map((product) => {
              const isSelected = multiSelect && selectedProducts.some(p => p.id === product.id);

              const s1 =
                product.inside_stocks?.find(
                  s => String(s.empresa_erp) === '1' && ['NOVOS', 'NOVO'].includes(String(s.tipo_estoque || 'NOVOS').toUpperCase())
                ) || product.inside_stocks?.find(s => String(s.empresa_erp) === '1');

              const insideCode = s1?.cod_produto_erp || product.codigo_service;
              const saldoStelmat = s1?.saldo != null ? Number(s1.saldo) : Number(product.inside_cached_saldo ?? 0);
              const dataUltimaEntrada = s1?.data_ultima_entrada || product.data_ultima_entrada;

              let cost = 0;
              if (s1?.custo != null && Number(s1.custo) > 0) {
                cost = Number(s1.custo);
              } else if (product.inside_cached_custo && Number(product.inside_cached_custo) > 0) {
                cost = Number(product.inside_cached_custo);
              } else {
                cost = Number(
                  product.vlr_referencia_revenda ||
                  product.vlr_referencia_uso_consumo ||
                  product.ultimo_preco_compra ||
                  0
                );
              }

              return (
                <div 
                  key={product.id}
                  onClick={() => {
                    if (multiSelect) {
                      if (isSelected) {
                        setSelectedProducts(prev => prev.filter(p => p.id !== product.id));
                      } else {
                        setSelectedProducts(prev => [...prev, product]);
                      }
                    } else {
                      onSelect?.(product);
                      onClose();
                    }
                  }}
                  className={`flex items-center justify-between p-4 bg-surface border rounded-lg cursor-pointer transition-all group ${
                    isSelected 
                      ? 'border-brand-primary bg-brand-primary/5 ring-1 ring-brand-primary/20' 
                      : 'border-border-subtle hover:border-brand-primary hover:shadow-sm'
                  }`}
                >
                  <div className="flex items-center w-full pr-4">
                    {multiSelect && (
                      <div className="mr-3 shrink-0">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          readOnly
                          className="w-4 h-4 rounded border-border-strong text-brand-primary focus:ring-brand-primary"
                        />
                      </div>
                    )}
                    <div className="flex-1 flex flex-col min-w-0 pr-4">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="font-semibold text-text-primary break-words whitespace-normal">
                          <HighlightText text={product.nome} query={searchTerm} />
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-text-muted">
                        {product.codigo && (
                          <span className="flex items-center gap-1">
                            <span className="font-medium">SKU:</span> {product.codigo}
                          </span>
                        )}

                        {Boolean(product.orcamento_referencia_revenda_id || product.orcamento_referencia_uso_consumo_id) && (
                          <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20">
                            <ReceiptText className="w-3 h-3 text-amber-600 dark:text-amber-400" />
                            <span>Cotação de Compra</span>
                          </span>
                        )}

                        {/* Código do produto no Inside com Tooltip interativo (Apenas Stelmat - Novos) */}
                        {insideCode ? (
                          <div className="relative group/tooltip inline-flex items-center border-l pl-3 border-border-subtle">
                            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-brand-primary/10 text-brand-primary border border-brand-primary/20 cursor-help hover:bg-brand-primary/20 transition-colors">
                              <Database className="w-3 h-3 text-brand-primary" />
                              <span>Inside: <strong>{insideCode}</strong></span>
                              <Info className="w-3 h-3 text-brand-primary/70" />
                            </span>

                            {/* Tooltip Detalhado: Custo, Saldo e Código ERP */}
                            <div className="absolute top-full left-0 mt-1.5 hidden group-hover/tooltip:flex flex-col z-[300] w-64 p-3 bg-surface border border-border-strong rounded-xl shadow-2xl text-xs text-text-primary animate-in fade-in zoom-in-95 duration-150 pointer-events-none">
                              <div className="flex items-center justify-between pb-1.5 mb-2 border-b border-border-subtle font-bold">
                                <span className="flex items-center gap-1.5 text-brand-primary">
                                  <Building2 className="w-3.5 h-3.5" />
                                  Stelmat (Novos)
                                </span>
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-bg-deep text-text-muted border border-border-subtle">
                                  {s1?.tipo_estoque || (product.tipo === 'SERVICO' ? 'SERVIÇO' : 'NOVOS')}
                                </span>
                              </div>
                              <div className="space-y-1.5 text-[11px]">
                                <div className="flex items-center justify-between">
                                  <span className="text-text-muted flex items-center gap-1">
                                    <Tag className="w-3 h-3" /> Cód. Produto ERP:
                                  </span>
                                  <span className="font-mono font-bold text-text-primary bg-bg-subtle px-1.5 py-0.5 rounded border border-border-subtle">
                                    {insideCode}
                                  </span>
                                </div>
                                <div className="flex items-center justify-between">
                                  <span className="text-text-muted flex items-center gap-1">
                                    <Coins className="w-3 h-3" /> Custo do Material:
                                  </span>
                                  <span className="font-bold text-text-primary tabular-nums">
                                    {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(cost)}
                                  </span>
                                </div>
                                <div className="flex items-center justify-between">
                                  <span className="text-text-muted flex items-center gap-1">
                                    <Boxes className="w-3 h-3" /> Saldo Stelmat (Novos):
                                  </span>
                                  <span className={`font-bold tabular-nums ${saldoStelmat > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-text-muted'}`}>
                                    {`${saldoStelmat} un`}
                                  </span>
                                </div>
                                {dataUltimaEntrada && (
                                  <div className="flex items-center justify-between pt-1.5 border-t border-border-subtle text-[10px] text-text-muted">
                                    <span>Últ. Entrada:</span>
                                    <span>{new Date(dataUltimaEntrada).toLocaleDateString('pt-BR')}</span>
                                  </div>
                                )}
                              </div>
                            </div>
                          </div>
                        ) : null}

                        {product.ncm_codigo && (
                          <span className="flex items-center gap-1 border-l pl-3 border-border-subtle">
                            <span className="font-medium">NCM:</span> {product.ncm_codigo}
                          </span>
                        )}
                        {dataUltimaEntrada && (
                          <span className="flex items-center gap-1 border-l pl-3 border-border-subtle">
                            <span className="font-medium">Últ. Entrada:</span> {new Date(dataUltimaEntrada).toLocaleDateString('pt-BR')}
                          </span>
                        )}
                        {product.categoria && (
                          <span className="flex items-center gap-1 border-l pl-3 border-border-subtle">
                            <span className="font-medium">Categoria:</span> {product.categoria}
                          </span>
                        )}

                        {(s1 || insideCode) && product.tipo !== 'SERVICO' && (
                          <div className="flex flex-wrap items-center gap-1.5 mt-1 border-t pt-1.5 border-border-subtle w-full">
                            <span 
                              className={`text-[10px] font-semibold px-2 py-0.5 rounded-md border ${
                                saldoStelmat > 0
                                  ? 'bg-emerald-500/10 text-emerald-600 border-emerald-500/20'
                                  : 'bg-slate-500/10 text-slate-600 dark:text-slate-300 border-slate-500/20'
                              }`}
                            >
                              Stelmat (Novos): {saldoStelmat} un • {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(cost)}{dataUltimaEntrada ? ` • Entr: ${new Date(dataUltimaEntrada).toLocaleDateString('pt-BR')}` : ''}
                            </span>
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center shrink-0 text-sm">
                      <div className="text-right">
                        <div className="text-[10px] text-text-muted uppercase tracking-wider font-bold">
                          Custo do Material
                        </div>
                        <div className="font-bold text-text-primary tabular-nums text-base">
                          {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(cost)}
                        </div>
                      </div>
                    </div>
                  </div>
                  
                  {!multiSelect && (
                    <div className="shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
                      <Button variant="outline" size="sm" className="pointer-events-none">
                        Selecionar
                      </Button>
                    </div>
                  )}
                </div>
              );
            })}

            {results.length > 0 && (
              <div className="mt-4 pt-2 border-t border-border-subtle flex justify-center">
                <button 
                  type="button"
                  onClick={() => setIsQuickCreateOpen(true)}
                  className="text-xs font-semibold text-brand-primary hover:text-brand-primary/80 flex items-center gap-1 py-2 px-4 rounded-lg hover:bg-brand-primary/5 transition-all"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Não encontrou o que procurava? Cadastrar Novo Produto
                </button>
              </div>
            )}

            {searchTerm.length >= 2 && results.length === 0 && !isSearching && (
              <div className="flex flex-col items-center justify-center py-10 text-center bg-surface border border-dashed border-border-subtle rounded-lg">
                <p className="text-text-primary font-medium mb-1">Nenhum produto encontrado</p>
                <p className="text-text-muted text-sm mb-4">Verifique a ortografia ou cadastre um novo produto.</p>
                <div className="flex gap-3">
                  <Button 
                    onClick={() => setIsQuickCreateOpen(true)}
                    variant="primary" 
                  >
                    <Plus className="w-4 h-4 mr-2" />
                    Cadastrar Rápido
                  </Button>
                  <Button 
                    onClick={() => window.open('/cadastro/produtos/novo', '_blank')}
                    variant="outline" 
                  >
                    Cadastro Completo (Nova Guia)
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>

        {multiSelect && (
          <div className="flex justify-between items-center p-4 border-t border-border-subtle bg-bg-subtle flex-none">
            <span className="text-sm font-semibold text-text-secondary">
              {selectedProducts.length} {selectedProducts.length === 1 ? 'produto selecionado' : 'produtos selecionados'}
            </span>
            <div className="flex items-center gap-3">
              <Button type="button" variant="ghost" onClick={onClose}>
                Cancelar
              </Button>
              <Button
                type="button"
                variant="primary"
                disabled={selectedProducts.length === 0}
                onClick={() => {
                  onSelectMany?.(selectedProducts);
                  onClose();
                }}
              >
                Adicionar Selecionados ({selectedProducts.length})
              </Button>
            </div>
          </div>
        )}

        <QuickProductCreateModal
          isOpen={isQuickCreateOpen}
          onClose={() => setIsQuickCreateOpen(false)}
          onSuccess={(newProduct) => {
            setIsQuickCreateOpen(false);
            if (multiSelect) {
              setSelectedProducts(prev => {
                if (prev.some(p => p.id === newProduct.id)) return prev;
                return [...prev, newProduct];
              });
            } else {
              onSelect?.(newProduct);
              onClose();
            }
          }}
          initialData={{
            nome: searchTerm
          }}
        />
      </div>
    </div>
  );
}
