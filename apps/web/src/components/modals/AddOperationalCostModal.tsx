import { useState, useEffect, useRef } from 'react';
import { Search, X, Loader2, PackageOpen, CheckCircle, AlertTriangle } from 'lucide-react';
import { api } from '../../services/api';
import { Button } from '../ui/Button';

interface AddOperationalCostModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: (data: any) => void;
  defaultType?: string;
  isKitBasedExecucao?: boolean;
  disabledOwnServices?: boolean;
  kitFormaExecucao?: string;
  isKitItemFlow?: boolean;
  salesBudgetId?: string;
}

const COST_TYPES = [
  { value: 'Seguro apólice', label: 'Seguro apólice' },
  { value: 'Logística/veículos', label: 'Logística/veículos' },
  { value: 'Loc. software', label: 'Loc. software' },
  { value: 'MANUTENCAO', label: 'Manut. pred./corretiva' },
  { value: 'INSTALACAO', label: 'Instalação' }
];

const EXEC_MAP: Record<string, string> = {
  'H. NORMAL': 'hora_normal',
  'H. EXTRA': 'hora_extra',
  'H.E. Ad. Noturno': 'hora_extra_adicional_noturno',
  'H.E. Dom./Fer.': 'hora_extra_domingos_feriados',
  'H.E. Dom./Fer. Not.': 'hora_extra_domingos_feriados_noturno',
};
const execOptions = Object.keys(EXEC_MAP);

export function AddOperationalCostModal({ 
  isOpen, 
  onClose, 
  onConfirm, 
  defaultType, 
  isKitBasedExecucao, 
  disabledOwnServices, 
  kitFormaExecucao, 
  isKitItemFlow,
  salesBudgetId 
}: AddOperationalCostModalProps) {
  const [tipoItem, setTipoItem] = useState<'PRODUTO' | 'SERVICO_PROPRIO' | 'SERVICO_HST'>('PRODUTO');
  const [searchTerm, setSearchTerm] = useState('');
  const [results, setResults] = useState<any[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [selectedProduct, setSelectedProduct] = useState<any>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const [manHours, setManHours] = useState<any[]>([]);
  const [ownServices, setOwnServices] = useState<any[]>([]);
  const [hstServices, setHstServices] = useState<any[]>([]);

  // Form states
  const [quantidade, setQuantidade] = useState(1);
  const [tipoCusto, setTipoCusto] = useState('MANUTENCAO');
  const [valorUnitario, setValorUnitario] = useState(0);
  const [formaExecucao, setFormaExecucao] = useState('H. NORMAL');
  const [calcError, setCalcError] = useState('');

  const [selectedItems, setSelectedItems] = useState<any[]>([]);
  const [markupServicos, setMarkupServicos] = useState(1.0);
  const [prazoContrato, setPrazoContrato] = useState(36);

  useEffect(() => {
    if (salesBudgetId && isOpen) {
      api.get(`/sales-budgets/${salesBudgetId}`)
        .then(res => {
          setMarkupServicos(Number(res.data.venda_markup_servicos) || 1.0);
          setPrazoContrato(Number(res.data.prazo_contrato_meses) || 36);
        })
        .catch(err => {
          console.error("Erro ao buscar detalhes do orçamento", err);
        });
    } else {
      setMarkupServicos(1.0);
      setPrazoContrato(36);
    }
  }, [salesBudgetId, isOpen]);

  // Fetch ManHours and OwnServices only once per modal open
  useEffect(() => {
    if (isOpen) {
      setTipoItem('PRODUTO');
      setSearchTerm('');
      setResults([]);
      setSelectedProduct(null);
      setSelectedItems([]);
      setCalcError('');
      setFormaExecucao('H. NORMAL');
      setQuantidade(1);
      
      if (defaultType) {
        setTipoCusto(defaultType);
      } else {
        setTipoCusto('MANUTENCAO');
      }
      setTimeout(() => inputRef.current?.focus(), 100);

      api.get('/man-hours').then(res => setManHours(res.data)).catch(console.error);
      api.get('/own-services').then(res => setOwnServices(res.data)).catch(console.error);
      if (isKitItemFlow) {
        api.get('/hst-services', { params: { ativo: true } }).then(res => setHstServices(res.data || [])).catch(console.error);
      }
    }
  }, [isOpen, defaultType]);

  // Handle Search Input Change
  useEffect(() => {
    if (!isOpen || selectedProduct) return;

    if (tipoItem === 'PRODUTO') {
      const delayDebounceFn = setTimeout(() => {
        async function fetchData() {
          if (!salesBudgetId && (!searchTerm || searchTerm.trim().length < 2)) {
            setResults([]);
            return;
          }
          setIsSearching(true);
          try {
            const params: any = { limit: 100 };
            if (searchTerm && searchTerm.trim().length >= 2) {
              params.q = searchTerm;
            }
            if (salesBudgetId) {
              params.sales_budget_id = salesBudgetId;
            }
            const res = await api.get('/cadastro/produtos', { params });
            const filtered = res.data.filter((p: any) => p.tipo === 'SERVICO' || p.tipo === 'LICENCA').slice(0, 20);
            setResults(filtered);
          } catch (err) {
            console.error('Erro ao buscar', err);
          } finally {
            setIsSearching(false);
          }
        }
        fetchData();
      }, 500);

      return () => clearTimeout(delayDebounceFn);
    } else if (tipoItem === 'SERVICO_HST') {
      const q = searchTerm.trim().toLowerCase();
      const filtered = hstServices.filter((s: any) =>
        !q ||
        s.nome.toLowerCase().includes(q) ||
        s.categoria.toLowerCase().includes(q)
      );
      setResults(filtered);
    } else {
      // In SERVICO_PROPRIO mode, filter local ownServices instantly without API queries
      const filtered = ownServices.filter((s: any) => 
        s.nome_servico.toLowerCase().includes(searchTerm.toLowerCase())
      );
      setResults(filtered);
    }
  }, [searchTerm, selectedProduct, tipoItem, ownServices, hstServices, salesBudgetId, isOpen]);



  useEffect(() => {
    if (!selectedProduct) return;
    
    if (tipoItem === 'PRODUTO') {
      setCalcError('');
      // In product mode, only reset to reference value if it was just selected
      if (valorUnitario === 0) {
        setValorUnitario(selectedProduct.vlr_referencia_uso_consumo || selectedProduct.vlr_referencia_revenda || 0);
      }
    } else {
      // In OwnService mode
      let totalValue = 0;
      let error = '';

      if (isKitBasedExecucao && !kitFormaExecucao) {
         error = 'Selecione a Forma de Execução no bloco Informações Gerais.';
      } else {
         const baseExecucao = isKitBasedExecucao && kitFormaExecucao ? kitFormaExecucao : formaExecucao;
         const field = EXEC_MAP[baseExecucao];

         if (!selectedProduct.items || selectedProduct.items.length === 0) {
           error = 'Serviço Próprio sem composição de cargos.';
         } else {
           for (const item of selectedProduct.items) {
             // Validar se fator está preenchido no cargo dentro dos itens? 
             // O fator de cargo vem da tabela de itens na API? No model OwnServiceItem não existe "fator". Existe "tempo_minutos". 
             // Ah, the user said "Existe cargo sem fator válido no Serviço Próprio." By "fator" they probably meant the hours (tempo_minutos) ? Wait, in their previous inserts, they inserted into "servico_proprio_cargo" the column "fator". Wait! The system model calls it `tempo_minutos` in `OwnServiceItem` but the user thinks of it as "fator".
             if (!item.tempo_minutos || parseInt(item.tempo_minutos) === 0) {
                error = 'Existe cargo sem fator válido no Serviço Próprio.';
                break;
             }
             const mh = manHours.find(m => m.role_id === item.role_id);
             if (!mh || !mh[field] || parseFloat(mh[field]) === 0) {
               error = 'Cargo sem valor de Hora Homem para a Forma de Execução selecionada.';
               break;
             }
             const unitPrice = parseFloat(mh[field]);
             totalValue += (unitPrice / 60) * parseInt(item.tempo_minutos);
           }
         }
      }
      setCalcError(error);
      if (!error) setValorUnitario(totalValue);
    }
  }, [selectedProduct, tipoItem, formaExecucao, manHours, isKitBasedExecucao]);

  const getOwnServiceCost = (svc: any) => {
    if (!svc.items || svc.items.length === 0) return 0;
    const baseExecucao = isKitBasedExecucao && kitFormaExecucao ? kitFormaExecucao : formaExecucao;
    const field = EXEC_MAP[baseExecucao] || 'hora_normal';
    
    let totalValue = 0;
    for (const item of svc.items) {
      if (!item.tempo_minutos || parseInt(item.tempo_minutos) === 0) continue;
      const mh = manHours.find(m => m.role_id === item.role_id);
      if (!mh || !mh[field] || parseFloat(mh[field]) === 0) continue;
      const unitPrice = parseFloat(mh[field]);
      totalValue += (unitPrice / 60) * parseInt(item.tempo_minutos);
    }
    return totalValue;
  };

  const toggleSelectItem = (item: any) => {
    setSelectedItems(prev => {
      const idx = prev.findIndex(i => i.id === item.id);
      if (idx > -1) {
        return prev.filter(i => i.id !== item.id);
      } else {
        return [...prev, { ...item, isOwnService: tipoItem === 'SERVICO_PROPRIO', isHstService: tipoItem === 'SERVICO_HST' }];
      }
    });
  };

  const handleConfirmSelected = () => {
    if (selectedItems.length === 0) return;
    
    const mapped = selectedItems.map(item => {
      if (item.isHstService) {
        return {
          tipo_item: 'SERVICO_HST',
          hst_service: item,
          hst_service_id: item.id,
          quantidade: 1,
          tipo_custo: tipoCusto,
          valor_unitario: Number(item.custo_proprio || 0),
          descricao_item: item.nome,
        };
      }
      const isOwn = item.isOwnService;
      const cost = isOwn 
        ? getOwnServiceCost(item) 
        : (item.vlr_referencia_revenda || item.vlr_referencia_uso_consumo || 0);
        
      return {
        tipo_item: isOwn ? 'SERVICO_PROPRIO' : 'PRODUTO',
        product: isOwn ? undefined : item,
        own_service: isOwn ? item : undefined,
        forma_execucao: isOwn ? (isKitBasedExecucao && kitFormaExecucao ? kitFormaExecucao : formaExecucao) : undefined,
        quantidade: 1,
        tipo_custo: tipoCusto,
        valor_unitario: cost,
        descricao_item: isOwn ? item.nome_servico : item.nome,
      };
    });
    
    onConfirm(mapped);
    onClose();
  };

  const handleConfirm = () => {
    if (!selectedProduct || calcError) return;
    
    onConfirm({
      tipo_item: tipoItem,
      product: tipoItem === 'PRODUTO' ? selectedProduct : undefined,
      own_service: tipoItem === 'SERVICO_PROPRIO' ? selectedProduct : undefined,
      forma_execucao: tipoItem === 'SERVICO_PROPRIO' ? (isKitBasedExecucao && kitFormaExecucao ? kitFormaExecucao : formaExecucao) : undefined,
      quantidade,
      tipo_custo: tipoCusto,
      valor_unitario: valorUnitario,
      descricao_item: tipoItem === 'PRODUTO' ? selectedProduct.nome : selectedProduct.nome_servico,
    });
    onClose();
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="bg-surface rounded-xl shadow-2xl w-full max-w-2xl overflow-hidden flex flex-col max-h-[85vh]">
        {/* Header */}
        <div className="flex justify-between items-center p-4 border-b border-border-subtle bg-bg-subtle">
          <h3 className="font-semibold text-lg flex items-center gap-2 text-text-primary">
            <Search className="w-5 h-5 text-brand-primary" />
            Adicionar Custo Operacional (Serviço)
          </h3>
          <button onClick={onClose} className="p-1 hover:bg-black/5 rounded-md transition-colors text-text-muted hover:text-text-primary">
            <X className="w-5 h-5" />
          </button>
        </div>

        {!selectedProduct ? (
          <>
            <div className="p-4 border-b border-border-subtle bg-bg-subtle">
              <div className="flex p-1 bg-border-subtle rounded-lg w-full mb-4">
                <button
                  onClick={() => { setTipoItem('PRODUTO'); setSearchTerm(''); setResults([]); }}
                  className={`flex-1 py-1.5 text-sm font-semibold rounded-md transition-all ${tipoItem === 'PRODUTO' ? 'bg-surface dark:bg-bg-deep shadow-sm text-brand-primary' : 'text-text-muted hover:text-text-primary'}`}
                >
                  Pesquisar Produto Existente
                </button>
                {!disabledOwnServices && (
                  <button
                    onClick={() => { setTipoItem('SERVICO_PROPRIO'); setSearchTerm(''); setResults([]); }}
                    className={`flex-1 py-1.5 text-sm font-semibold rounded-md transition-all ${tipoItem === 'SERVICO_PROPRIO' ? 'bg-surface dark:bg-bg-deep shadow-sm text-brand-primary' : 'text-text-muted hover:text-text-primary'}`}
                  >
                    Importar Serviço Próprio
                  </button>
                )}
                {isKitItemFlow && (
                  <button
                    onClick={() => { setTipoItem('SERVICO_HST'); setSearchTerm(''); setResults([]); }}
                    className={`flex-1 py-1.5 text-sm font-semibold rounded-md transition-all ${tipoItem === 'SERVICO_HST' ? 'bg-surface dark:bg-bg-deep shadow-sm text-amber-600' : 'text-text-muted hover:text-text-primary'}`}
                  >
                    Serviços HST (Preço Fixo)
                  </button>
                )}
              </div>

              {/* Search Input */}
              <div className="flex flex-col md:flex-row gap-4">
                <div className="flex-1 relative">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-text-muted w-5 h-5" />
                  <input
                    ref={inputRef}
                    type="text"
                    placeholder={`Digite o nome do ${tipoItem === 'PRODUTO' ? 'produto' : 'serviço'}...`}
                    className="w-full pl-10 pr-10 py-3 bg-surface border border-border-subtle rounded-lg focus:border-brand-primary focus:ring-1 focus:ring-brand-primary/20 outline-none transition-all text-text-primary text-sm shadow-sm"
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

                {!isKitItemFlow && (
                  <div className="w-full md:w-64 shrink-0">
                    <select
                      value={tipoCusto}
                      onChange={(e) => setTipoCusto(e.target.value)}
                      className="w-full px-3 py-3 border border-border-subtle rounded-lg bg-surface text-sm focus:outline-none focus:ring-1 focus:ring-brand-primary/20 text-text-primary"
                    >
                      {COST_TYPES.map(type => (
                        <option key={type.value} value={type.value}>{type.label}</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            </div>

            {/* Results Area */}
            <div className="overflow-y-auto flex-1 bg-bg-deep/30 p-4 min-h-[250px]">
              <div className="space-y-2">
                {!searchTerm && results.length === 0 && (
                  <div className="flex flex-col items-center justify-center py-12 text-center text-text-muted">
                    <PackageOpen className="w-12 h-12 mb-3 opacity-20" />
                    <p>Pesquise um {tipoItem === 'PRODUTO' ? 'produto' : 'serviço'} para adicionar como custo operacional.</p>
                  </div>
                )}

                {results.map((item) => {
                  const isSelected = selectedItems.some(i => i.id === item.id);
                  return (
                    <div 
                      key={item.id}
                      onClick={() => toggleSelectItem(item)}
                      className={`flex items-center justify-between p-4 border rounded-lg cursor-pointer transition-all group ${
                        isSelected 
                          ? 'border-brand-primary bg-brand-primary/5 ring-1 ring-brand-primary/20' 
                          : 'border-border-subtle hover:border-brand-primary hover:shadow-sm bg-bg-surface'
                      }`}
                    >
                      <div className="flex items-center w-full pr-4">
                        <div className="mr-3 shrink-0">
                          <input
                            type="checkbox"
                            checked={isSelected}
                            readOnly
                            className="w-4 h-4 rounded border-border-strong text-brand-primary focus:ring-brand-primary"
                          />
                        </div>
                        <div className="flex-1 flex flex-col min-w-0 pr-4">
                          <div className="flex items-center gap-2 mb-1">
                            <span className="font-semibold text-text-primary break-words whitespace-normal">
                              {tipoItem === 'PRODUTO' ? item.nome : tipoItem === 'SERVICO_HST' ? item.nome : item.nome_servico}
                            </span>
                            {tipoItem === 'SERVICO_PROPRIO' && (
                              <div className="flex flex-col gap-1 items-start">
                                <span className="flex-none px-2 py-0.5 text-[10px] bg-brand-primary/10 text-brand-primary rounded font-semibold border border-brand-primary/20 uppercase">
                                  Serviço Próprio
                                </span>
                                <span className="flex-none px-2 py-0.5 text-[10px] bg-bg-deep text-text-primary rounded font-semibold border border-border-subtle uppercase">
                                  UN: {item.unidade || 'UN'}
                                </span>
                              </div>
                            )}
                            {tipoItem === 'SERVICO_HST' && (
                              <div className="flex flex-wrap gap-1 items-center">
                                <span className="flex-none px-2 py-0.5 text-[10px] bg-amber-500/10 text-amber-700 dark:text-amber-300 rounded font-semibold border border-amber-500/20 uppercase">
                                  HST Fixo · {item.categoria}
                                </span>
                                <span className="flex-none px-2 py-0.5 text-[10px] bg-bg-deep text-text-primary rounded font-semibold border border-border-subtle uppercase">
                                  UN: {item.unidade || 'un.'}
                                </span>
                              </div>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-muted">
                            {tipoItem === 'PRODUTO' && (item.codigo || item.codigo_interno) && (
                              <span className="flex items-center gap-1">
                                <span className="font-medium">Cód:</span> {item.codigo ?? item.codigo_interno ?? "-"}
                              </span>
                            )}
                            {tipoItem === 'SERVICO_PROPRIO' && (
                              <span className="flex items-center gap-1">
                                <span className="font-medium">Tempo Padrão:</span> {item.tempo_total_minutos} min
                              </span>
                            )}
                          </div>
                        </div>

                        {/* Calculated Prices */}
                        {(() => {
                          if (tipoItem === 'SERVICO_HST') {
                            return (
                              <div className="flex items-center gap-6 shrink-0 text-sm">
                                <div className="text-right">
                                  <div className="text-[10px] text-text-muted uppercase tracking-wider font-bold">Custo Próprio</div>
                                  <div className="font-medium text-text-secondary tabular-nums">
                                    {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(item.custo_proprio || 0))}
                                  </div>
                                </div>
                                <div className="text-right border-l pl-6 border-border-subtle">
                                  <div className="text-[10px] text-amber-600 uppercase tracking-wider font-bold">Venda Fixa</div>
                                  <div className="font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
                                    {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(item.valor_venda || 0))}
                                  </div>
                                </div>
                              </div>
                            );
                          }
                          const cost = tipoItem === 'PRODUTO'
                            ? (item.vlr_referencia_revenda || item.vlr_referencia_uso_consumo || 0)
                            : getOwnServiceCost(item);
                          const venda = cost * markupServicos;
                          const comodato = venda / prazoContrato;
                          return (
                            <div className="flex items-center gap-6 shrink-0 text-sm">
                              <div className="text-right">
                                <div className="text-[10px] text-text-muted uppercase tracking-wider font-bold">P. Venda</div>
                                <div className="font-semibold text-text-primary tabular-nums">
                                  {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(venda)}
                                </div>
                              </div>
                              <div className="text-right border-l pl-6 border-border-subtle">
                                <div className="text-[10px] text-text-muted uppercase tracking-wider font-bold">Comodato</div>
                                <div className="font-bold text-brand-primary tabular-nums">
                                  {new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(comodato)}
                                </div>
                              </div>
                            </div>
                          );
                        })()}
                      </div>
                    </div>
                  );
                })}

                {searchTerm.length >= 2 && results.length === 0 && !isSearching && (
                  <div className="flex flex-col items-center justify-center py-10 text-center bg-surface border border-dashed border-border-subtle rounded-lg">
                    <p className="text-text-primary font-medium mb-1">Nenhum resultado encontrado</p>
                  </div>
                )}
              </div>
            </div>

            {/* Confirm Selected Footer */}
            <div className="flex justify-end gap-3 p-4 border-t border-border-subtle bg-bg-subtle shrink-0">
              <Button variant="ghost" onClick={onClose}>Cancelar</Button>
              <Button variant="primary" onClick={handleConfirmSelected} disabled={selectedItems.length === 0}>
                Confirmar ({selectedItems.length} selecionados)
              </Button>
            </div>
          </>
        ) : false ? (
          <div className="flex-1 flex flex-col items-center justify-center py-20 text-text-muted">
            <Loader2 className="w-10 h-10 animate-spin mb-4 text-brand-primary" />
            <p className="font-medium">Carregando composição do serviço...</p>
          </div>
        ) : (
          <div className="p-6 space-y-6 overflow-y-auto">
            <div className={`border rounded-lg p-4 flex items-start gap-4 ${tipoItem === 'PRODUTO' ? 'bg-brand-primary/5 border-brand-primary/20' : 'bg-cyan-50 border-cyan-200'}`}>
              <CheckCircle className={`w-6 h-6 shrink-0 mt-0.5 ${tipoItem === 'PRODUTO' ? 'text-brand-primary' : 'text-cyan-600'}`} />
              <div>
                <h4 className="font-semibold text-text-primary">
                  {tipoItem === 'PRODUTO' ? selectedProduct.nome : selectedProduct.nome_servico}
                </h4>
                <div className="mt-3">
                  <Button variant="outline" size="sm" onClick={() => setSelectedProduct(null)}>
                    Mudar Item Selecionado
                  </Button>
                </div>
              </div>
            </div>

            {calcError && (
              <div className="p-3 bg-brand-danger/10 border border-brand-danger/20 rounded-lg flex gap-3 items-center">
                <AlertTriangle className="text-brand-danger w-5 h-5 shrink-0" />
                <p className="text-sm text-brand-danger font-medium">{calcError}</p>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {!isKitItemFlow && (
                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">Tipo de Custo (Escopo)</label>
                  <select
                    value={tipoCusto}
                    onChange={(e) => setTipoCusto(e.target.value)}
                    className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-surface text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30 text-text-primary"
                  >
                    {COST_TYPES.map(type => (
                      <option key={type.value} value={type.value}>{type.label}</option>
                    ))}
                  </select>
                </div>
              )}

              {isKitItemFlow && tipoItem === 'SERVICO_PROPRIO' && (
                 <div className="flex flex-col justify-center mb-2">
                    <span className="text-xs text-blue-600 font-semibold bg-blue-50 px-2 py-1 rounded inline-block self-start border border-blue-200">
                      O serviço será embutido diretamente na lista de itens do Kit.
                    </span>
                 </div>
              )}

              {tipoItem === 'SERVICO_PROPRIO' && !isKitBasedExecucao && (
                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">Forma de Execução</label>
                  <select
                    value={formaExecucao}
                    onChange={(e) => setFormaExecucao(e.target.value)}
                    className="w-full px-3 py-2 border border-border-strong rounded-lg bg-bg-surface text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400/50 text-text-primary"
                  >
                    {execOptions.map(opt => (
                      <option key={opt} value={opt}>{opt}</option>
                    ))}
                  </select>
                </div>
              )}
              
              {tipoItem === 'SERVICO_PROPRIO' && isKitBasedExecucao && (
                 <div className="flex flex-col justify-center mt-6">
                    <span className="text-xs text-cyan-600 font-semibold bg-cyan-50 px-2 py-1 rounded inline-block self-start border border-cyan-200">
                      Custo baseado na Forma de Execução do Kit ({kitFormaExecucao})
                    </span>
                 </div>
              )}
              
              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">Quantidade</label>
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={quantidade}
                  onChange={(e) => setQuantidade(parseFloat(e.target.value) || 0)}
                  className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-surface text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30 text-text-primary"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">
                  Valor Unitário {tipoItem === 'SERVICO_PROPRIO' ? '(Automático Hora/Homem)' : '(R$)'}
                </label>
                <input
                  type="number"
                  step="0.01"
                  disabled={tipoItem === 'SERVICO_PROPRIO'}
                  value={(valorUnitario || 0).toFixed(2)}
                  onChange={(e) => setValorUnitario(parseFloat(e.target.value) || 0)}
                  className={`w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-surface text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30 text-text-primary ${tipoItem === 'SERVICO_PROPRIO' ? 'opacity-75 cursor-not-allowed bg-border-subtle' : ''}`}
                />
              </div>
              
              <div className="md:col-span-2">
                <label className="block text-sm font-medium text-text-muted mb-1">Cálculo Total Para Mensalidade</label>
                <div className="w-full px-4 py-3 border border-border-strong rounded-lg bg-bg-deep text-lg font-bold text-brand-primary">
                  {(quantidade * valorUnitario).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-3 pt-4 border-t border-border-subtle">
              <Button variant="ghost" onClick={onClose}>Cancelar</Button>
              <Button variant="primary" onClick={handleConfirm} disabled={!!calcError}>Confirmar Custo Operacional</Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
