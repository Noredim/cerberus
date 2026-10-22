import { useState, useEffect, useRef } from 'react';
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
  const inputRef = useRef<HTMLInputElement>(null);
  const [markup, setMarkup] = useState<number>(1.0);

  useEffect(() => {
    if (salesBudgetId && isOpen) {
      api.get(`/sales-budgets/${salesBudgetId}`)
        .then(res => {
          setMarkup(Number(res.data.venda_markup_produtos) || 1.0);
        })
        .catch(err => {
          console.error("Erro ao buscar markup do orçamento", err);
        });
    } else {
      setMarkup(1.0);
    }
  }, [salesBudgetId, isOpen]);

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
          } = { limit: 50 };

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

          const res = await api.get('/cadastro/produtos', { params });
          setResults(res.data);
        } catch (err) {
          console.error('Erro ao buscar produtos', err);
        } finally {
          setIsSearching(false);
        }
      }
      fetchProducts();
    }, 250);

    return () => clearTimeout(delayDebounceFn);
  }, [searchTerm, salesBudgetId, licitacaoId, salesTeamId, targetEmpresaErp, onlyErpCorrelated, isOpen]);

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
              placeholder={
                targetEmpresaErp === '1'
                  ? 'Digite o nome, código Inside ERP, SKU ou NCM (Empresa 01 — Stelmat)...'
                  : targetEmpresaErp === '2'
                  ? 'Digite o nome, código Inside ERP, SKU ou NCM (Empresa 02 — Stelseg)...'
                  : 'Digite o nome, código interno ou NCM do produto...'
              }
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

            {results.map((product) => {
              const isSelected = multiSelect && selectedProducts.some(p => p.id === product.id);

              const s2 = product.inside_stocks?.find(s => s.empresa_erp === '2');
              const s1 = product.inside_stocks?.find(s => s.empresa_erp === '1');
              const targetStock = targetEmpresaErp
                ? (targetEmpresaErp === '2' ? s2 : s1)
                : (s2 && Number(s2.saldo) > 0 ? s2 : s1 || product.inside_stocks?.[0]);

              const insideCode = targetStock?.cod_produto_erp || product.codigo_service;

              // Resolução de custo estrita por empresa quando targetEmpresaErp for informada
              let cost = 0;
              if (targetEmpresaErp) {
                if (targetStock?.custo != null && Number(targetStock.custo) > 0) {
                  cost = Number(targetStock.custo);
                } else if (targetEmpresaErp === '1' && product.inside_cached_custo && Number(product.inside_cached_custo) > 0) {
                  cost = Number(product.inside_cached_custo);
                } else if (targetStock?.custo != null) {
                  cost = Number(targetStock.custo);
                } else {
                  cost = Number(product.vlr_referencia_revenda || product.vlr_referencia_uso_consumo || 0);
                }
              } else {
                const s2Saldo = Number(s2?.saldo || 0);
                let chosenStock = product.inside_stocks?.find(s => Number(s.custo) > 0);
                if (s2 && s2Saldo > 0 && Number(s2.custo) > 0) {
                  chosenStock = s2;
                } else if (s1 && Number(s1.custo) > 0) {
                  chosenStock = s1;
                } else if (s2 && Number(s2.custo) > 0) {
                  chosenStock = s2;
                }
                const erpStockCost = chosenStock?.custo;
                cost = (erpStockCost && Number(erpStockCost) > 0)
                  ? Number(erpStockCost)
                  : (product.inside_cached_custo && Number(product.inside_cached_custo) > 0)
                    ? Number(product.inside_cached_custo)
                    : Number(product.vlr_referencia_revenda || product.vlr_referencia_uso_consumo || 0);
              }
              const sale = cost * markup;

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
                        <span className="font-semibold text-text-primary break-words whitespace-normal">{product.nome}</span>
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

                        {/* Código do produto no Inside com Tooltip interativo */}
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
                                  {targetEmpresaErp === '2' ? 'Empresa 02 — Stelseg' : targetEmpresaErp === '1' ? 'Empresa 01 — Stelmat' : 'Inside ERP'}
                                </span>
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-bg-deep text-text-muted border border-border-subtle">
                                  {targetStock?.tipo_estoque || (product.tipo === 'SERVICO' ? 'SERVIÇO' : 'ERP')}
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
                                    <Coins className="w-3 h-3" /> Valor de Custo:
                                  </span>
                                  <span className="font-bold text-text-primary tabular-nums">
                                    {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(cost)}
                                  </span>
                                </div>
                                <div className="flex items-center justify-between">
                                  <span className="text-text-muted flex items-center gap-1">
                                    <Boxes className="w-3 h-3" /> Saldo no Estoque:
                                  </span>
                                  <span className={`font-bold tabular-nums ${(targetStock?.saldo || 0) > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-text-muted'}`}>
                                    {targetStock?.saldo != null ? `${targetStock.saldo} un` : `${product.inside_cached_saldo ?? 0} un`}
                                  </span>
                                </div>
                                {targetStock?.data_ultima_entrada && (
                                  <div className="flex items-center justify-between pt-1.5 border-t border-border-subtle text-[10px] text-text-muted">
                                    <span>Últ. Entrada:</span>
                                    <span>{new Date(targetStock.data_ultima_entrada).toLocaleDateString('pt-BR')}</span>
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
                        {product.data_ultima_entrada && (
                          <span className="flex items-center gap-1 border-l pl-3 border-border-subtle">
                            <span className="font-medium">Últ. Entrada:</span> {new Date(product.data_ultima_entrada).toLocaleDateString('pt-BR')}
                          </span>
                        )}
                        {product.categoria && (
                          <span className="flex items-center gap-1 border-l pl-3 border-border-subtle">
                            <span className="font-medium">Categoria:</span> {product.categoria}
                          </span>
                        )}

                        {product.inside_stocks && product.inside_stocks.length > 0 && (() => {
                          const s2Saldo = Number(s2?.saldo || 0);
                          const s1Saldo = Number(s1?.saldo || 0);
                          const isBothZero = s2Saldo <= 0 && s1Saldo <= 0;
                          const hasS2ZeroAndS1Pos = s2Saldo <= 0 && s1Saldo > 0;

                          return (
                            <div className="flex flex-wrap items-center gap-1.5 mt-1 border-t pt-1.5 border-border-subtle w-full">
                              {product.inside_stocks.map(stk => {
                                const isTargetCompany = targetEmpresaErp && stk.empresa_erp === targetEmpresaErp;
                                return (
                                  <span 
                                    key={stk.id} 
                                    className={`text-[10px] font-semibold px-2 py-0.5 rounded-md border ${
                                      stk.empresa_erp === '2' 
                                        ? 'bg-blue-500/10 text-blue-600 border-blue-500/20' 
                                        : 'bg-emerald-500/10 text-emerald-600 border-emerald-500/20'
                                    } ${isTargetCompany ? 'ring-1 ring-brand-primary' : ''}`}
                                  >
                                    {stk.empresa_erp === '2' ? 'Stelseg (Sec)' : 'Stelmat (Novos)'}: {stk.saldo} un • {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(stk.custo))}{stk.data_ultima_entrada ? ` • Entr: ${new Date(stk.data_ultima_entrada).toLocaleDateString('pt-BR')}` : ''}
                                  </span>
                                );
                              })}
                              {hasS2ZeroAndS1Pos && !targetEmpresaErp && (
                                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-md bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20">
                                  🔄 Saldo Emp 02 zerado: consumindo Stelmat Novos (Emp 01)
                                </span>
                              )}
                              {isBothZero && !targetEmpresaErp && (
                                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-md bg-slate-500/10 text-slate-700 dark:text-slate-300 border border-slate-500/20">
                                  🏢 Estoque zerado nas duas posições: indicado como Stelmat (Empresa 01 Novos)
                                </span>
                              )}
                            </div>
                          );
                        })()}
                      </div>
                    </div>

                    <div className="flex items-center gap-6 shrink-0 text-sm">
                      <div className="text-right">
                        <div className="text-[10px] text-text-muted uppercase tracking-wider font-bold">
                          {targetEmpresaErp ? `Custo (Emp. ${targetEmpresaErp})` : 'P. Custo/Revenda'}
                        </div>
                        <div className="font-semibold text-text-primary tabular-nums">
                          {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(cost)}
                        </div>
                      </div>
                      <div className="text-right border-l pl-6 border-border-subtle">
                        <div className="text-[10px] text-text-muted uppercase tracking-wider font-bold">P. Venda</div>
                        <div className="font-bold text-brand-primary tabular-nums">
                          {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(sale)}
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
