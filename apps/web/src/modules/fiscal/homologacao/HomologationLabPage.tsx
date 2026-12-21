import React, { useEffect, useRef, useState } from 'react';
import {
  Calculator,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  FileText,
  FlaskConical,
  FolderOpen,
  Info,
  Package,
  Plus,
  Receipt,
  Save,
  Search,
  Trash2,
  TrendingUp,
  Wrench,
  X,
} from 'lucide-react';
import { api } from '../../../services/api';

interface LabItem {
  codigo?: string;
  cod_produto_erp?: string | number | null;
  descricao: string;
  natureza: 'PRODUTO' | 'SERVICO' | 'LOCACAO';
  ncm_codigo: string;
  nbs_codigo: string;
  quantidade: number;
  valor_unitario_venda: number;
  custo_unitario: number;
  supplier_id: string;
  fornecedor_nome?: string;
  uf_fornecedor: string;
  regime_fornecedor: string;
  frete_entrada_perc: number;
  aliq_ipi_perc: number;
  aliq_icms_entrada_perc: number;
  aliq_icms_atual: number;
  aliq_iss_atual: number;
  tem_st: boolean;
  mva_percent: number;
  eh_bit: boolean;
  origem_custo_servico?: string;
}

const fmtBrl = (v: number) =>
  `R$ ${Number(v || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const fmtPct = (v: number) => `${Number(v || 0).toFixed(2).replace('.', ',')}%`;

interface TooltipLine {
  label: string;
  value?: string;
  highlight?: boolean;
}

const CalcTooltip: React.FC<{
  title: string;
  lines: TooltipLine[];
  footer?: string;
  align?: 'left' | 'right';
  children: React.ReactNode;
}> = ({ title, lines, footer, align = 'left', children }) => (
  <span className="relative inline-flex items-center gap-1 group/tip cursor-help">
    {children}
    <Info className="w-3.5 h-3.5 text-text-muted group-hover/tip:text-teal-500 transition-colors shrink-0" />
    <div
      className={`hidden group-hover/tip:block pointer-events-none absolute top-full mt-1.5 z-50 w-72 sm:w-80 rounded-lg border border-slate-700 bg-slate-900 text-slate-100 p-3 shadow-2xl text-[11px] leading-relaxed ${
        align === 'right' ? 'right-0' : 'left-0'
      }`}
    >
      <div className="font-bold text-teal-300 border-b border-slate-700 pb-1 mb-1.5">{title}</div>
      <div className="space-y-1">
        {lines.map((ln, idx) => (
          <div
            key={idx}
            className={`flex items-start justify-between gap-2 ${
              ln.highlight ? 'font-bold text-white border-t border-slate-700 pt-1 mt-1' : 'text-slate-200'
            }`}
          >
            <span>{ln.label}</span>
            {ln.value !== undefined && <span className="font-mono shrink-0">{ln.value}</span>}
          </div>
        ))}
      </div>
      {footer && <div className="mt-2 pt-1.5 border-t border-slate-800 text-[10px] text-slate-400">{footer}</div>}
    </div>
  </span>
);

const getSupplierRegime = (sup: any): string => {
  if (!sup) return 'REGULAR';
  if (sup.forma_apuracao_ibscbs && sup.forma_apuracao_ibscbs !== 'PENDENTE_COMPROVACAO') {
    return sup.forma_apuracao_ibscbs;
  }
  return sup.simples_optante ? 'SIMPLES_DAS' : 'REGULAR';
};

const calcTargetSaleUnit = (params: {
  natureza: 'PRODUTO' | 'SERVICO' | 'LOCACAO';
  custo_unitario: number;
  ano: number;
  margemAlvoPerc: number;
  aliq_iss_atual?: number;
  aliq_icms_atual?: number;
  tem_st?: boolean;
  eh_bit?: boolean;
  uf_fornecedor?: string;
  uf_destino?: string;
  regime_fornecedor?: string;
  origem_custo_servico?: string;
  incluirIrpjCsll?: boolean;
  regimeEmpresa?: 'LUCRO_PRESUMIDO' | 'LUCRO_REAL' | string;
  incluirAdicionalIrpj?: boolean;
  bonusAdimplenciaCsll?: boolean;
}): number => {
  const custo = Number(params.custo_unitario || 0);
  if (custo <= 0) return 0;
  const ano = Number(params.ano || 2027);
  const fatorIcmsIss = ano <= 2028 ? 1.0 : ano === 2029 ? 0.9 : ano === 2030 ? 0.8 : ano === 2031 ? 0.7 : ano === 2032 ? 0.6 : 0.0;
  const regEmp = (params.regimeEmpresa || 'LUCRO_PRESUMIDO').toUpperCase();
  const pisCofins = ano >= 2027 || regEmp === 'SIMPLES_NACIONAL' ? 0.0 : regEmp === 'LUCRO_REAL' ? 0.0925 : 0.0365;
  const cbsRate = ano === 2026 ? 0.009 : ano <= 2028 ? 0.104 : 0.088;
  const ibsRate =
    ano === 2026 ? 0.001 : ano <= 2028 ? 0.001 : ano === 2029 ? 0.0177 : ano === 2030 ? 0.0354 : ano === 2031 ? 0.0531 : ano === 2032 ? 0.0708 : 0.177;

  let credRate = 0;
  if (params.natureza === 'SERVICO') {
    credRate = params.origem_custo_servico === 'TERCEIRO_REGULAR' ? cbsRate + ibsRate : 0;
  } else {
    const reg = params.regime_fornecedor || 'REGULAR';
    if (reg === 'REGULAR' || reg === 'SIMPLES_OPCAO_REGULAR') {
      credRate = cbsRate + ibsRate;
    }
  }
  const custoLiq = custo * (1 - credRate);

  let cargaDentro = pisCofins;
  if (params.natureza === 'SERVICO') {
    cargaDentro += ((Number(params.aliq_iss_atual) || 5) / 100) * fatorIcmsIss;
  } else if (params.natureza === 'PRODUTO') {
    const interna = (params.uf_fornecedor || 'MT') === (params.uf_destino || 'MT');
    if (!(interna && params.tem_st)) {
      const bitFator = params.eh_bit ? 0.4117647 : 1.0;
      const icmsSaida = interna ? Number(params.aliq_icms_atual || 17) : 12;
      cargaDentro += (icmsSaida / 100) * bitFator * fatorIcmsIss;
    }
  }

  const mAlvoFrac = Number(params.margemAlvoPerc || 0) / 100;
  const incIr = params.incluirIrpjCsll !== false;
  const adicIrpj = params.incluirAdicionalIrpj !== false;
  const bonusCsll = params.bonusAdimplenciaCsll !== false;

  let denom: number;
  if (!incIr || regEmp === 'SIMPLES_NACIONAL') {
    denom = Math.max(0.05, 1.0 - cargaDentro - mAlvoFrac);
  } else if (regEmp === 'LUCRO_REAL') {
    const tIr = (adicIrpj ? 0.25 : 0.15) + (bonusCsll ? 0.08 : 0.09);
    const mLair = mAlvoFrac / Math.max(0.1, 1.0 - tIr);
    denom = Math.max(0.05, 1.0 - cargaDentro - mLair);
  } else {
    const irBase = adicIrpj ? 0.25 : 0.15;
    const csBase = bonusCsll ? 0.08 : 0.09;
    const irCsllFat =
      params.natureza === 'PRODUTO'
        ? 0.08 * irBase + 0.12 * csBase
        : 0.32 * irBase + 0.32 * csBase;
    denom = Math.max(0.05, 1.0 - cargaDentro - irCsllFat - mAlvoFrac);
  }
  return Number((custoLiq / denom).toFixed(2));
};

const SupplierPicker: React.FC<{
  supplierId: string;
  fornecedorNome?: string;
  ufFornecedor: string;
  initialSuppliers: any[];
  onSelect: (payload: {
    supplier_id: string;
    fornecedor_nome: string;
    uf_fornecedor?: string;
    regime_fornecedor?: string;
  }) => void;
}> = ({ supplierId, fornecedorNome, ufFornecedor, initialSuppliers, onSelect }) => {
  const [open, setOpen] = useState(false);
  const [regimeFilter, setRegimeFilter] = useState<string>('TODOS');
  const [query, setQuery] = useState('');
  const [list, setList] = useState<any[]>(initialSuppliers);
  const [searching, setSearching] = useState(false);
  const boxRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setList(initialSuppliers);
  }, [initialSuppliers]);

  useEffect(() => {
    const handleOutside = (ev: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(ev.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  useEffect(() => {
    if (!open) return;
    const term = query.trim();
    if (!term) {
      setList(initialSuppliers);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        setSearching(true);
        const res = await api.get('/cadastro/fornecedores', { params: { q: term, limit: 100 } });
        if (Array.isArray(res.data)) {
          setList(res.data);
        }
      } catch {
        // mantém lista local em caso de falha
      } finally {
        setSearching(false);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [query, open, initialSuppliers]);

  const currentSup = initialSuppliers.find((s) => s.id === supplierId) || list.find((s) => s.id === supplierId);
  const displayLabel = supplierId
    ? `${currentSup?.razao_social || fornecedorNome || 'Fornecedor vinculado'} (${currentSup?.uf || ufFornecedor || '-'})`
    : 'Fornecedor manual...';

  const filtered = list.filter((s) => {
    const reg = getSupplierRegime(s);
    if (regimeFilter !== 'TODOS' && reg !== regimeFilter) return false;
    const term = query.trim().toLowerCase();
    if (!term) return true;
    return (
      String(s.razao_social || '').toLowerCase().includes(term) ||
      String(s.nome_fantasia || '').toLowerCase().includes(term) ||
      String(s.cnpj || '').toLowerCase().includes(term) ||
      String(s.uf || '').toLowerCase().includes(term)
    );
  });

  return (
    <div ref={boxRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        title={displayLabel}
        className="flex items-center justify-between gap-1.5 bg-surface border border-border-subtle rounded px-2 py-1 text-xs w-[220px] hover:border-primary text-left cursor-pointer"
      >
        <span className="truncate font-medium text-text-primary">{displayLabel}</span>
        {open ? <ChevronUp className="w-3.5 h-3.5 text-text-muted shrink-0" /> : <ChevronDown className="w-3.5 h-3.5 text-text-muted shrink-0" />}
      </button>

      {open && (
        <div className="absolute left-0 top-full mt-1 z-40 w-80 sm:w-96 bg-surface border border-border-subtle rounded-lg shadow-2xl overflow-hidden">
          <div className="p-2 bg-bg-deep/70 border-b border-border-subtle space-y-1.5">
            <div className="flex items-center gap-1.5">
              <select
                value={regimeFilter}
                onChange={(e) => setRegimeFilter(e.target.value)}
                className="bg-surface border border-border-subtle rounded px-2 py-1 text-[11px] text-text-primary"
              >
                <option value="TODOS">Todos Regimes</option>
                <option value="REGULAR">Regular</option>
                <option value="SIMPLES_DAS">Simples DAS</option>
                <option value="SIMPLES_OPCAO_REGULAR">Simples Regular</option>
                <option value="MEI">MEI</option>
              </select>
              <div className="relative flex-1 flex items-center">
                <Search className="w-3 h-3 text-text-muted absolute left-2 pointer-events-none" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Buscar fornecedor, CNPJ ou UF..."
                  className="w-full bg-surface border border-border-subtle rounded pl-6 pr-6 py-1 text-[11px] text-text-primary focus:outline-none focus:border-primary"
                />
                {query && (
                  <button
                    type="button"
                    onClick={() => setQuery('')}
                    className="absolute right-1.5 text-text-muted hover:text-text-primary"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>
            </div>
            <div className="flex items-center justify-between text-[10px] text-text-muted px-0.5">
              <span>{searching ? 'Buscando fornecedores...' : `${filtered.length} fornecedor(es)`}</span>
              <button type="button" onClick={() => setOpen(false)} className="hover:text-text-primary font-medium">
                Fechar
              </button>
            </div>
          </div>

          <div className="max-h-52 overflow-y-auto divide-y divide-border-subtle">
            <button
              type="button"
              onClick={() => {
                onSelect({ supplier_id: '', fornecedor_nome: '' });
                setOpen(false);
              }}
              className="w-full text-left px-3 py-2 text-xs text-text-muted hover:bg-bg-deep/70 italic"
            >
              Fornecedor manual (sem vínculo)
            </button>
            {filtered.map((s) => {
              const reg = getSupplierRegime(s);
              const isSimples = reg === 'SIMPLES_DAS' || reg === 'MEI';
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => {
                    onSelect({
                      supplier_id: s.id,
                      fornecedor_nome: s.razao_social || '',
                      uf_fornecedor: s.uf || ufFornecedor,
                      regime_fornecedor: reg,
                    });
                    setOpen(false);
                  }}
                  className="w-full text-left px-3 py-2 hover:bg-bg-deep/70 transition-colors flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-xs text-text-primary truncate">{s.razao_social}</div>
                    <div className="text-[10px] text-text-muted truncate">
                      {s.cnpj || 'Sem CNPJ'} • UF: {s.uf || '-'}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                      isSimples
                        ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                        : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                    }`}
                  >
                    {reg === 'SIMPLES_DAS' ? 'Simples' : reg === 'SIMPLES_OPCAO_REGULAR' ? 'Simples Reg.' : reg === 'MEI' ? 'MEI' : 'Regular'}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};

const HomologationLabPage: React.FC = () => {
  const [ano, setAno] = useState<number>(2027);
  const [scenarioId, setScenarioId] = useState<string | null>(null);
  const [tituloEnsaio, setTituloEnsaio] = useState<string>('Ensaio Homologação 2027');
  const [ensaios, setEnsaios] = useState<any[]>([]);
  const [showSavedDrawer, setShowSavedDrawer] = useState<boolean>(false);
  const [onlyMine, setOnlyMine] = useState<boolean>(false);

  const [tipoEnsaio, setTipoEnsaio] = useState<'PRODUTO' | 'SERVICO' | 'LOCACAO'>('PRODUTO');
  const [sourceTab, setSourceTab] = useState<'produto' | 'nfe' | 'proposta'>('produto');
  const [prodQuery, setProdQuery] = useState<string>('');
  const [prodResults, setProdResults] = useState<any[]>([]);
  const [prodLoading, setProdLoading] = useState<boolean>(false);

  const [servQuery, setServQuery] = useState<string>('');
  const [servResults, setServResults] = useState<any[]>([]);
  const [servLoading, setServLoading] = useState<boolean>(false);
  const [newService, setNewService] = useState({
    descricao: '',
    custo_unitario: 1000,
    origem_custo_servico: 'FOLHA_PROPRIA',
    nbs_codigo: '1.0701',
    aliq_iss_atual: 5,
    quantidade: 1,
    valor_unitario_venda: 1500,
    codigo: '',
  });
  const [newLocacao, setNewLocacao] = useState({
    descricao: '',
    custo_unitario: 1000,
    quantidade: 1,
    valor_unitario_venda: 1500,
    regime_fornecedor: 'REGULAR',
  });

  const [oportunidades, setOportunidades] = useState<any[]>([]);
  const [selectedOppId, setSelectedOppId] = useState<string>('');
  const [nfes, setNfes] = useState<any[]>([]);
  const [selectedNfeId, setSelectedNfeId] = useState<string>('');
  const [nfePreview, setNfePreview] = useState<any | null>(null);
  const [nfeSelectedIdx, setNfeSelectedIdx] = useState<Record<number, boolean>>({});
  const [nfeQtyMap, setNfeQtyMap] = useState<Record<number, number>>({});

  const [suppliers, setSuppliers] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [customerTipoFilter, setCustomerTipoFilter] = useState<'TODOS' | 'PRIVADO' | 'PUBLICO'>('TODOS');
  const [customerQuery, setCustomerQuery] = useState<string>('');
  const [customerDropdownOpen, setCustomerDropdownOpen] = useState<boolean>(false);
  const [customerSearching, setCustomerSearching] = useState<boolean>(false);
  const customerBoxRef = useRef<HTMLDivElement | null>(null);

  const [usarMargemAlvo, setUsarMargemAlvo] = useState<boolean>(true);
  const [margemAlvoPerc, setMargemAlvoPerc] = useState<number>(25);
  const [incluirIrpjCsll, setIncluirIrpjCsll] = useState<boolean>(true);
  const [regimeEmpresa, setRegimeEmpresa] = useState<'LUCRO_PRESUMIDO' | 'LUCRO_REAL'>('LUCRO_PRESUMIDO');
  const [incluirAdicionalIrpj, setIncluirAdicionalIrpj] = useState<boolean>(true);
  const [bonusAdimplenciaCsll, setBonusAdimplenciaCsll] = useState<boolean>(true);

  const [cliente, setCliente] = useState({
    razao_social: 'CLIENTE HOMOLOGAÇÃO LTDA',
    cnpj: '',
    tipo: 'PRIVADO',
    contribuinte_icms: true,
    uf: 'MT',
    municipio_ibge: '5103403',
    esfera_ente_publico: '',
    elegivel_art_144_ii: false,
  });

  const [items, setItems] = useState<LabItem[]>([]);
  const [expandedItemIdx, setExpandedItemIdx] = useState<Record<number, boolean>>({});

  const [activeTab, setActiveTab] = useState<'memoria' | 'drv' | 'espelho' | 'cenarios' | 'insights'>('memoria');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [pdfLoading, setPdfLoading] = useState<'espelho' | 'drv' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [msgOk, setMsgOk] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);

  const loadEnsaios = async (mine = onlyMine) => {
    try {
      const res = await api.get('/fiscal/homologacao/ensaios', { params: { only_mine: mine } });
      setEnsaios(res.data || []);
    } catch (err) {
      console.error('Erro ao carregar ensaios:', err);
    }
  };

  const searchProdutos = async (q = prodQuery) => {
    try {
      setProdLoading(true);
      const res = await api.get('/fiscal/homologacao/produtos', {
        params: { q: q.trim() || undefined, uf_destino: cliente.uf || 'MT', limit: 15 },
      });
      setProdResults(res.data || []);
    } catch (err) {
      console.error('Erro ao buscar produtos:', err);
    } finally {
      setProdLoading(false);
    }
  };

  const searchServicos = async (q = servQuery) => {
    try {
      setServLoading(true);
      const res = await api.get('/fiscal/homologacao/servicos', {
        params: { q: q.trim() || undefined, limit: 25 },
      });
      setServResults(res.data || []);
    } catch (err) {
      console.error('Erro ao buscar serviços:', err);
    } finally {
      setServLoading(false);
    }
  };

  const handleAddServiceItem = () => {
    const desc = newService.descricao.trim();
    if (!desc) {
      setError('Informe o nome/descrição do serviço antes de adicionar ao ensaio.');
      return;
    }
    setError(null);
    const origem = newService.origem_custo_servico || 'FOLHA_PROPRIA';
    const reg = origem === 'TERCEIRO_SIMPLES' ? 'SIMPLES_DAS' : 'REGULAR';
    const custo = Number(newService.custo_unitario) || 0;
    const autoVenda = calcTargetSaleUnit({
      natureza: 'SERVICO',
      custo_unitario: custo,
      ano,
      margemAlvoPerc,
      aliq_iss_atual: Number(newService.aliq_iss_atual) || 5,
      origem_custo_servico: origem,
      incluirIrpjCsll,
      regimeEmpresa,
      incluirAdicionalIrpj,
      bonusAdimplenciaCsll,
    });
    const venda = usarMargemAlvo ? autoVenda : Number(newService.valor_unitario_venda) || autoVenda;
    setItems((prev) => [
      ...prev,
      {
        codigo: newService.codigo || undefined,
        descricao: desc,
        natureza: 'SERVICO',
        ncm_codigo: '',
        nbs_codigo: newService.nbs_codigo || '1.0701',
        quantidade: Number(newService.quantidade) || 1,
        valor_unitario_venda: venda,
        custo_unitario: custo,
        supplier_id: '',
        fornecedor_nome:
          origem === 'FOLHA_PROPRIA'
            ? 'Mão de Obra Própria (CLT)'
            : origem === 'TERCEIRO_SIMPLES'
            ? 'Prestador Terceiro (Simples)'
            : 'Prestador Terceiro (Regular)',
        uf_fornecedor: cliente.uf || 'MT',
        regime_fornecedor: reg,
        frete_entrada_perc: 0,
        aliq_ipi_perc: 0,
        aliq_icms_entrada_perc: 0,
        aliq_icms_atual: 0,
        aliq_iss_atual: Number(newService.aliq_iss_atual) || 5,
        tem_st: false,
        mva_percent: 0,
        eh_bit: false,
        origem_custo_servico: origem,
      },
    ]);
    setNewService((prev) => ({ ...prev, descricao: '', codigo: '' }));
  };

  const handleAddLocacaoItem = () => {
    const desc = newLocacao.descricao.trim();
    if (!desc) {
      setError('Informe a descrição do equipamento ou contrato de locação/comodato.');
      return;
    }
    setError(null);
    const custo = Number(newLocacao.custo_unitario) || 0;
    const reg = newLocacao.regime_fornecedor || 'REGULAR';
    const autoVenda = calcTargetSaleUnit({
      natureza: 'LOCACAO',
      custo_unitario: custo,
      ano,
      margemAlvoPerc,
      regime_fornecedor: reg,
      incluirIrpjCsll,
      regimeEmpresa,
      incluirAdicionalIrpj,
      bonusAdimplenciaCsll,
    });
    const venda = usarMargemAlvo ? autoVenda : Number(newLocacao.valor_unitario_venda) || autoVenda;
    setItems((prev) => [
      ...prev,
      {
        descricao: desc,
        natureza: 'LOCACAO',
        ncm_codigo: '85176299',
        nbs_codigo: '',
        quantidade: Number(newLocacao.quantidade) || 1,
        valor_unitario_venda: venda,
        custo_unitario: custo,
        supplier_id: '',
        uf_fornecedor: 'SP',
        regime_fornecedor: reg,
        frete_entrada_perc: 0,
        aliq_ipi_perc: 0,
        aliq_icms_entrada_perc: 7,
        aliq_icms_atual: 0,
        aliq_iss_atual: 0,
        tem_st: false,
        mva_percent: 0,
        eh_bit: false,
      },
    ]);
    setNewLocacao((prev) => ({ ...prev, descricao: '' }));
  };

  useEffect(() => {
    const loadRefs = async () => {
      try {
        const [oppRes, nfeRes, supRes, custRes] = await Promise.all([
          api.get('/fiscal/homologacao/oportunidades', { params: { limit: 40 } }),
          api.get('/fiscal/homologacao/notas-fiscais', { params: { limit: 40 } }),
          api.get('/cadastro/fornecedores', { params: { limit: 1000 } }),
          api.get('/cadastro/clientes', { params: { limit: 200 } }),
        ]);
        setOportunidades(oppRes.data || []);
        setNfes(nfeRes.data || []);
        setSuppliers(supRes.data || []);
        setCustomers(custRes.data || []);
      } catch (err) {
        console.error('Erro ao carregar referências:', err);
      }
    };
    loadRefs();
    searchProdutos('');
    searchServicos('');
  }, []);

  useEffect(() => {
    loadEnsaios(onlyMine);
  }, [onlyMine]);

  useEffect(() => {
    const handleClickOutside = (ev: MouseEvent) => {
      if (customerBoxRef.current && !customerBoxRef.current.contains(ev.target as Node)) {
        setCustomerDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (!customerDropdownOpen) return;
    const term = customerQuery.trim();
    const timer = setTimeout(async () => {
      try {
        setCustomerSearching(true);
        const res = await api.get('/cadastro/clientes', {
          params: { q: term || undefined, limit: 100 },
        });
        if (Array.isArray(res.data)) {
          setCustomers(res.data);
        }
      } catch {
        // mantém lista já carregada em memória se falhar
      } finally {
        setCustomerSearching(false);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [customerQuery, customerDropdownOpen]);

  const filteredCustomers = customers.filter((c) => {
    const tipoMatch =
      customerTipoFilter === 'TODOS' ||
      String(c.tipo || 'PRIVADO').toUpperCase() === customerTipoFilter;
    if (!tipoMatch) return false;
    const term = customerQuery.trim().toLowerCase();
    if (!term) return true;
    return (
      String(c.razao_social || '').toLowerCase().includes(term) ||
      String(c.nome_fantasia || '').toLowerCase().includes(term) ||
      String(c.cnpj || '').toLowerCase().includes(term)
    );
  });

  const handleAddCatalogProduct = (p: any) => {
    const isLocacao = tipoEnsaio === 'LOCACAO';
    const newItem: LabItem = {
      codigo: p.codigo || '',
      cod_produto_erp: p.cod_produto_erp ?? null,
      descricao: p.nome,
      natureza: isLocacao ? 'LOCACAO' : 'PRODUTO',
      ncm_codigo: p.ncm_codigo || '',
      nbs_codigo: '',
      quantidade: 1,
      valor_unitario_venda: Number(p.valor_unitario_venda || 0),
      custo_unitario: Number(p.custo_unitario || 0),
      supplier_id: p.supplier_id || '',
      fornecedor_nome: p.fornecedor_nome || '',
      uf_fornecedor: p.uf_fornecedor || 'SP',
      regime_fornecedor: p.regime_fornecedor || 'REGULAR',
      frete_entrada_perc: 0,
      aliq_ipi_perc: Number(p.aliq_ipi_perc || 0),
      aliq_icms_entrada_perc: 7,
      aliq_icms_atual: isLocacao ? 0 : 17,
      aliq_iss_atual: 0,
      tem_st: Boolean(p.tem_st),
      mva_percent: Number(p.mva_percent || 0),
      eh_bit: Boolean(p.eh_bit),
    };
    setItems((prev) => [...prev, newItem]);
    setMsgOk(
      `${isLocacao ? 'Locação/Comodato' : 'Produto'} "${p.nome}" adicionado com perfil tributário automático (${
        p.tem_st ? 'ST' : 'Normal'
      }${p.eh_bit ? ' + BIT' : ''}).`
    );
  };

  const handleImportOpportunity = async () => {
    if (!selectedOppId) return;
    try {
      setLoading(true);
      setError(null);
      const res = await api.get(`/fiscal/homologacao/importar-oportunidade/${selectedOppId}`);
      if (res.data.cliente) {
        setCliente({
          razao_social: res.data.cliente.razao_social || 'Cliente',
          cnpj: res.data.cliente.cnpj || '',
          tipo: res.data.cliente.tipo || 'PRIVADO',
          contribuinte_icms: res.data.cliente.contribuinte_icms ?? true,
          uf: res.data.cliente.uf || 'MT',
          municipio_ibge: res.data.cliente.municipio_ibge || '5103403',
          esfera_ente_publico: res.data.cliente.esfera_ente_publico || '',
          elegivel_art_144_ii: Boolean(res.data.cliente.elegivel_art_144_ii),
        });
      }
      if (Array.isArray(res.data.itens)) {
        setItems(res.data.itens.map((it: any) => ({
          descricao: it.descricao || 'Item',
          natureza: it.natureza || 'PRODUTO',
          ncm_codigo: it.ncm_codigo || '',
          nbs_codigo: it.nbs_codigo || '',
          quantidade: Number(it.quantidade || 1),
          valor_unitario_venda: Number(it.valor_unitario_venda || 0),
          custo_unitario: Number(it.custo_unitario || 0),
          supplier_id: it.supplier_id || '',
          fornecedor_nome: it.fornecedor_nome || '',
          uf_fornecedor: it.uf_fornecedor || 'MT',
          regime_fornecedor: it.regime_fornecedor || 'REGULAR',
          frete_entrada_perc: Number(it.frete_entrada_perc || 0),
          aliq_ipi_perc: Number(it.aliq_ipi_perc || 0),
          aliq_icms_entrada_perc: Number(it.aliq_icms_entrada_perc || 7),
          aliq_icms_atual: Number(it.aliq_icms_atual ?? 17),
          aliq_iss_atual: Number(it.aliq_iss_atual ?? 0),
          tem_st: Boolean(it.tem_st),
          mva_percent: Number(it.mva_percent || 0),
          eh_bit: Boolean(it.eh_bit),
        })));
      }
      setTituloEnsaio(`Ensaio ${res.data.oportunidade?.numero_orcamento || ''}`);
      setScenarioId(null);
      setResult(null);
      setMsgOk(`Proposta ${res.data.oportunidade?.numero_orcamento} carregada com perfil ST/BIT automático.`);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Falha ao importar oportunidade.');
    } finally {
      setLoading(false);
    }
  };

  const handleLoadNfePreview = async () => {
    if (!selectedNfeId) return;
    try {
      setLoading(true);
      setError(null);
      const res = await api.get(`/fiscal/homologacao/importar-nfe/${selectedNfeId}`);
      setNfePreview(res.data);
      const sel: Record<number, boolean> = {};
      const qty: Record<number, number> = {};
      (res.data.itens || []).forEach((it: any, idx: number) => {
        sel[idx] = true;
        qty[idx] = Number(it.quantidade_nfe || 1);
      });
      setNfeSelectedIdx(sel);
      setNfeQtyMap(qty);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Falha ao carregar itens da NF-e.');
    } finally {
      setLoading(false);
    }
  };

  const handleApplyNfeItems = () => {
    if (!nfePreview) return;
    const chosen = (nfePreview.itens || [])
      .map((it: any, idx: number) => ({ it, idx }))
      .filter(({ idx }: any) => nfeSelectedIdx[idx])
      .map(({ it, idx }: any) => ({
        descricao: it.descricao,
        natureza: 'PRODUTO' as const,
        ncm_codigo: it.ncm_codigo || '',
        nbs_codigo: '',
        quantidade: Number(nfeQtyMap[idx] || it.quantidade_nfe || 1),
        valor_unitario_venda: Number(it.valor_unitario_venda || 0),
        custo_unitario: Number(it.custo_unitario || 0),
        supplier_id: it.supplier_id || '',
        fornecedor_nome: it.fornecedor_nome || '',
        uf_fornecedor: it.uf_fornecedor || 'SP',
        regime_fornecedor: it.regime_fornecedor || 'REGULAR',
        frete_entrada_perc: Number(it.frete_entrada_perc || 0),
        aliq_ipi_perc: Number(it.aliq_ipi_perc || 0),
        aliq_icms_entrada_perc: Number(it.aliq_icms_entrada_perc || 7),
        aliq_icms_atual: Number(it.aliq_icms_atual ?? 17),
        aliq_iss_atual: 0,
        tem_st: Boolean(it.tem_st),
        mva_percent: Number(it.mva_percent || 0),
        eh_bit: Boolean(it.eh_bit),
      }));

    if (chosen.length === 0) {
      setError('Selecione ao menos 1 produto da NF-e.');
      return;
    }
    setItems(chosen);
    setTituloEnsaio(`Ensaio NF-e ${nfePreview.nota_fiscal?.nNF || ''} — ${nfePreview.nota_fiscal?.issuer_name || ''}`.slice(0, 120));
    setScenarioId(null);
    setNfePreview(null);
    setResult(null);
    setMsgOk(`${chosen.length} produto(s) importado(s) da NF-e com regras ST/BIT.`);
  };

  const buildPayload = () => ({
    ano,
    usar_margem_alvo: usarMargemAlvo,
    margem_alvo_perc: usarMargemAlvo ? margemAlvoPerc : null,
    incluir_irpj_csll: incluirIrpjCsll,
    regime_empresa: regimeEmpresa,
    incluir_adicional_irpj: incluirAdicionalIrpj,
    bonus_adimplencia_csll: bonusAdimplenciaCsll,
    oportunidade: oportunidades.find((o) => o.id === selectedOppId) || null,
    cliente,
    itens: items,
  });

  const handleSimulate = async () => {
    if (items.length === 0) {
      setError('Adicione ou importe pelo menos 1 item antes de simular.');
      return;
    }
    try {
      setLoading(true);
      setError(null);
      setMsgOk(null);
      const res = await api.post('/fiscal/homologacao/simular', buildPayload());
      setResult(res.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao simular cálculo tributário.');
    } finally {
      setLoading(false);
    }
  };

  const handleSaveScenario = async () => {
    if (items.length === 0) {
      setError('Adicione pelo menos 1 item antes de salvar.');
      return;
    }
    try {
      setSaving(true);
      setError(null);
      setMsgOk(null);
      const body = { titulo: tituloEnsaio, payload: buildPayload() };
      if (scenarioId) {
        const res = await api.put(`/fiscal/homologacao/ensaios/${scenarioId}`, body);
        setResult(res.data.resultado);
        setMsgOk(`Ensaio "${res.data.titulo}" atualizado.`);
      } else {
        const res = await api.post('/fiscal/homologacao/ensaios', body);
        setScenarioId(res.data.id);
        setResult(res.data.resultado);
        setMsgOk(`Ensaio "${res.data.titulo}" salvo.`);
      }
      await loadEnsaios(onlyMine);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao salvar ensaio.');
    } finally {
      setSaving(false);
    }
  };

  const handleOpenScenario = (sc: any) => {
    const p = sc.payload_json || {};
    setScenarioId(sc.id);
    setTituloEnsaio(sc.titulo || 'Ensaio');
    setAno(Number(p.ano || sc.ano_cenario || 2027));
    setUsarMargemAlvo(Boolean(p.usar_margem_alvo));
    if (p.margem_alvo_perc !== null && p.margem_alvo_perc !== undefined) {
      setMargemAlvoPerc(Number(p.margem_alvo_perc));
    }
    if (p.cliente) setCliente(p.cliente);
    if (Array.isArray(p.itens)) setItems(p.itens);
    setResult(sc.resultado_json || null);
    setShowSavedDrawer(false);
    setMsgOk(`Ensaio "${sc.titulo}" carregado.`);
  };

  const handleDuplicateScenario = async (id: string) => {
    await api.post(`/fiscal/homologacao/ensaios/${id}/duplicar`);
    await loadEnsaios(onlyMine);
  };

  const handleDeleteScenario = async (id: string) => {
    if (!window.confirm('Deseja excluir este ensaio?')) return;
    await api.delete(`/fiscal/homologacao/ensaios/${id}`);
    if (scenarioId === id) setScenarioId(null);
    await loadEnsaios(onlyMine);
  };

  const handleDownloadPdf = async (kind: 'espelho' | 'drv') => {
    if (items.length === 0) {
      setError('Adicione pelo menos 1 item para gerar o PDF.');
      return;
    }
    try {
      setPdfLoading(kind);
      const endpoint = kind === 'espelho' ? '/fiscal/homologacao/espelho-pdf' : '/fiscal/homologacao/drv-pdf';
      const res = await api.post(endpoint, buildPayload(), { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = kind === 'espelho' ? `espelho_nota_${ano}.pdf` : `drv_homologacao_${ano}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError('Falha ao gerar PDF.');
    } finally {
      setPdfLoading(null);
    }
  };

  const updateItem = (idx: number, patch: Partial<LabItem>) => {
    setItems((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  };

  return (
    <div className="space-y-5 pb-12">
      {/* Barra Superior */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4 bg-surface border border-border-subtle rounded-xl p-4">
        <div className="min-w-0">
          <h1 className="text-xl font-bold text-text-primary flex items-center gap-2">
            <FlaskConical className="w-6 h-6 text-teal-600 shrink-0" />
            Homologação Fiscal &amp; Contábil ({ano})
          </h1>
          <p className="text-xs text-text-muted mt-0.5">
            Selecione produtos do catálogo (ST/BIT automáticos), importe NF-es ou propostas, simule 2027+ e exporte Espelho e DRV em PDF.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setShowSavedDrawer((v) => !v)}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md border border-border-subtle bg-bg-deep hover:bg-surface cursor-pointer"
          >
            <FolderOpen className="w-4 h-4 text-teal-600" />
            Ensaios Salvos ({ensaios.length})
          </button>

          <select
            value={ano}
            onChange={(e) => setAno(Number(e.target.value))}
            className="bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-xs font-semibold text-text-primary"
          >
            <option value={2026}>2026 (Teste)</option>
            <option value={2027}>2027 (CBS Real)</option>
            <option value={2029}>2029 (Transição)</option>
            <option value={2033}>2033+ (Pleno)</option>
          </select>

          <button
            type="button"
            onClick={handleSimulate}
            disabled={loading}
            className="flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-md bg-teal-600 text-white hover:bg-teal-700 cursor-pointer disabled:opacity-60"
          >
            <Calculator className="w-4 h-4" />
            {loading ? 'Calculando...' : `Simular ${ano}`}
          </button>

          <button
            type="button"
            onClick={handleSaveScenario}
            disabled={saving}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md bg-slate-800 text-white hover:bg-slate-700 cursor-pointer disabled:opacity-60"
          >
            <Save className="w-3.5 h-3.5" />
            {saving ? 'Salvando...' : scenarioId ? 'Atualizar' : 'Salvar Ensaio'}
          </button>

          <button
            type="button"
            onClick={() => handleDownloadPdf('espelho')}
            disabled={pdfLoading !== null}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md border border-border-subtle bg-surface hover:bg-bg-deep cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            Espelho PDF
          </button>

          <button
            type="button"
            onClick={() => handleDownloadPdf('drv')}
            disabled={pdfLoading !== null}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md border border-border-subtle bg-surface hover:bg-bg-deep cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            DRV PDF
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs font-medium text-rose-700">
          {error}
        </div>
      )}
      {msgOk && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs font-medium text-emerald-700">
          {msgOk}
        </div>
      )}

      {/* Painel Retrátil de Ensaios Salvos */}
      {showSavedDrawer && (
        <div className="bg-surface border border-teal-500/40 rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-text-primary">Meus Ensaios &amp; Equipe</h2>
            <div className="flex items-center gap-3 text-xs">
              <label className="flex items-center gap-1.5 cursor-pointer font-medium">
                <input type="checkbox" checked={onlyMine} onChange={(e) => setOnlyMine(e.target.checked)} />
                Apenas meus ensaios
              </label>
              <button
                type="button"
                onClick={() => {
                  setScenarioId(null);
                  setTituloEnsaio('Novo Ensaio 2027');
                  setItems([]);
                  setResult(null);
                  setShowSavedDrawer(false);
                }}
                className="px-2.5 py-1 rounded border border-border-subtle hover:bg-bg-deep font-semibold cursor-pointer"
              >
                + Novo em Branco
              </button>
            </div>
          </div>
          <div className="overflow-x-auto max-h-60">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="bg-bg-deep text-text-muted uppercase">
                  <th className="p-2">Título</th>
                  <th className="p-2">Ano</th>
                  <th className="p-2">Cliente (UF)</th>
                  <th className="p-2 text-right">Receita</th>
                  <th className="p-2 text-right">Tributos</th>
                  <th className="p-2 text-right">Margem</th>
                  <th className="p-2">Usuário</th>
                  <th className="p-2 text-center">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {ensaios.length === 0 ? (
                  <tr><td colSpan={8} className="p-4 text-center text-text-muted">Nenhum ensaio salvo ainda.</td></tr>
                ) : ensaios.map((sc) => (
                  <tr key={sc.id} className={scenarioId === sc.id ? 'bg-teal-500/10' : 'hover:bg-bg-deep/50'}>
                    <td className="p-2 font-semibold">{sc.titulo}</td>
                    <td className="p-2 font-mono">{sc.ano_cenario}</td>
                    <td className="p-2">{sc.cliente_nome} ({sc.cliente_uf})</td>
                    <td className="p-2 text-right">{fmtBrl(sc.receita_bruta)}</td>
                    <td className="p-2 text-right">{fmtBrl(sc.tributos_venda_total)} ({fmtPct(sc.carga_efetiva_perc)})</td>
                    <td className="p-2 text-right font-semibold">{fmtPct(sc.margem_liquida_perc)}</td>
                    <td className="p-2 text-text-muted">{sc.user_name}</td>
                    <td className="p-2">
                      <div className="flex items-center justify-center gap-1">
                        <button type="button" onClick={() => handleOpenScenario(sc)} className="px-2 py-1 rounded bg-teal-600 text-white hover:bg-teal-700 cursor-pointer">Abrir</button>
                        <button type="button" onClick={() => handleDuplicateScenario(sc.id)} className="p-1 rounded border border-border-subtle hover:bg-bg-deep cursor-pointer" title="Duplicar"><Copy className="w-3.5 h-3.5" /></button>
                        <button type="button" onClick={() => handleDeleteScenario(sc.id)} className="p-1 rounded text-rose-600 hover:bg-rose-500/10 cursor-pointer" title="Excluir"><Trash2 className="w-3.5 h-3.5" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Passo 1: Tipo de Ensaio e Origem dos Itens */}
      <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle pb-3">
          <div className="flex items-center gap-2">
            <span className="text-[11px] font-bold uppercase text-text-muted">Tipo de Ensaio:</span>
            <div className="inline-flex rounded-lg border border-border-subtle bg-bg-deep p-0.5">
              <button
                type="button"
                onClick={() => setTipoEnsaio('PRODUTO')}
                className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md cursor-pointer transition-colors ${
                  tipoEnsaio === 'PRODUTO' ? 'bg-teal-600 text-white shadow-sm' : 'text-text-primary hover:bg-surface'
                }`}
              >
                <Package className="w-3.5 h-3.5" />
                Produtos (NF-e)
              </button>
              <button
                type="button"
                onClick={() => {
                  setTipoEnsaio('SERVICO');
                  if (servResults.length === 0) searchServicos('');
                }}
                className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md cursor-pointer transition-colors ${
                  tipoEnsaio === 'SERVICO' ? 'bg-teal-600 text-white shadow-sm' : 'text-text-primary hover:bg-surface'
                }`}
              >
                <Wrench className="w-3.5 h-3.5" />
                Serviços (NFS-e)
              </button>
              <button
                type="button"
                onClick={() => setTipoEnsaio('LOCACAO')}
                className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md cursor-pointer transition-colors ${
                  tipoEnsaio === 'LOCACAO' ? 'bg-teal-600 text-white shadow-sm' : 'text-text-primary hover:bg-surface'
                }`}
              >
                <Receipt className="w-3.5 h-3.5" />
                Locação / Comodato
              </button>
            </div>
          </div>

          {(tipoEnsaio === 'PRODUTO' || tipoEnsaio === 'LOCACAO') && (
            <div className="flex flex-wrap gap-2">
              {[
                { id: 'produto', label: '1. Catálogo de Produtos (ST/BIT Automático)', icon: Package },
                { id: 'nfe', label: '2. Importar Nota Fiscal (NF-e)', icon: Receipt },
                { id: 'proposta', label: '3. Importar Proposta / Oportunidade', icon: Search },
              ].map((t) => {
                const Icon = t.icon;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSourceTab(t.id as any)}
                    className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md cursor-pointer ${
                      sourceTab === t.id ? 'bg-slate-800 text-white' : 'bg-bg-deep text-text-primary hover:bg-bg-deep/70'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    {t.label}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {tipoEnsaio === 'SERVICO' && (
          <div className="space-y-4">
            {/* Lançamento Direto de Serviço */}
            <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end bg-bg-deep/40 border border-border-subtle rounded-lg p-3 text-xs">
              <div className="md:col-span-4">
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Nome do Serviço *</label>
                <input
                  type="text"
                  value={newService.descricao}
                  onChange={(e) => setNewService((p) => ({ ...p, descricao: e.target.value }))}
                  placeholder="Ex: Instalação de Sistema CFTV / Manutenção Preventiva"
                  className="w-full bg-surface border border-border-subtle rounded-md px-3 py-2 text-xs text-text-primary"
                />
              </div>
              <div className="md:col-span-3">
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Origem do Custo</label>
                <select
                  value={newService.origem_custo_servico}
                  onChange={(e) => setNewService((p) => ({ ...p, origem_custo_servico: e.target.value }))}
                  className="w-full bg-surface border border-border-subtle rounded-md px-2.5 py-2 text-xs text-text-primary"
                >
                  <option value="FOLHA_PROPRIA">Mão de Obra Própria (CLT — Sem Crédito)</option>
                  <option value="TERCEIRO_REGULAR">Terceiro Regime Regular (Créd. CBS/IBS)</option>
                  <option value="TERCEIRO_SIMPLES">Terceiro Simples Nacional (DAS)</option>
                </select>
              </div>
              <div className="md:col-span-1">
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">NBS</label>
                <input
                  type="text"
                  value={newService.nbs_codigo}
                  onChange={(e) => setNewService((p) => ({ ...p, nbs_codigo: e.target.value }))}
                  placeholder="1.0701"
                  className="w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs font-mono text-text-primary"
                />
              </div>
              <div className="md:col-span-1">
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">ISS (%)</label>
                <input
                  type="number"
                  min={0}
                  max={5}
                  step="0.01"
                  value={newService.aliq_iss_atual}
                  onChange={(e) => setNewService((p) => ({ ...p, aliq_iss_atual: Number(e.target.value) || 0 }))}
                  className="w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs text-right text-text-primary"
                />
              </div>
              <div className="md:col-span-1">
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">Custo (R$)</label>
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  value={newService.custo_unitario}
                  onChange={(e) => setNewService((p) => ({ ...p, custo_unitario: Number(e.target.value) || 0 }))}
                  className="w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs text-right text-text-primary"
                />
              </div>
              <div className="md:col-span-1">
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">
                  {usarMargemAlvo ? 'Venda (Auto)' : 'Venda (R$)'}
                </label>
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  disabled={usarMargemAlvo}
                  value={
                    usarMargemAlvo
                      ? calcTargetSaleUnit({
                          natureza: 'SERVICO',
                          custo_unitario: newService.custo_unitario,
                          ano,
                          margemAlvoPerc,
                          aliq_iss_atual: newService.aliq_iss_atual,
                          origem_custo_servico: newService.origem_custo_servico,
                          incluirIrpjCsll,
                          regimeEmpresa,
                          incluirAdicionalIrpj,
                          bonusAdimplenciaCsll,
                        })
                      : newService.valor_unitario_venda
                  }
                  onChange={(e) => setNewService((p) => ({ ...p, valor_unitario_venda: Number(e.target.value) || 0 }))}
                  className={`w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs text-right ${
                    usarMargemAlvo ? 'font-bold text-teal-700 dark:text-teal-300 bg-teal-500/10' : 'text-text-primary'
                  }`}
                />
              </div>
              <div className="md:col-span-1">
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">Qtd</label>
                <input
                  type="number"
                  min={0.01}
                  step="any"
                  value={newService.quantidade}
                  onChange={(e) => setNewService((p) => ({ ...p, quantidade: Number(e.target.value) || 1 }))}
                  className="w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs text-right text-text-primary"
                />
              </div>
              <div className="md:col-span-12 flex justify-end">
                <button
                  type="button"
                  onClick={handleAddServiceItem}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Adicionar Serviço ao Ensaio
                </button>
              </div>
            </div>

            {/* Busca opcional de Serviços Cadastrados */}
            <div className="space-y-2">
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={servQuery}
                  onChange={(e) => setServQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && searchServicos(servQuery)}
                  placeholder="Opcional: buscar serviço cadastrado no Cerberus para preencher..."
                  className="flex-1 min-w-0 bg-bg-deep border border-border-subtle rounded-md px-3 py-1.5 text-xs text-text-primary"
                />
                <button
                  type="button"
                  onClick={() => searchServicos(servQuery)}
                  disabled={servLoading}
                  className="px-3 py-1.5 rounded-md border border-border-subtle bg-surface text-text-primary text-xs font-semibold hover:bg-bg-deep cursor-pointer shrink-0"
                >
                  {servLoading ? 'Buscando...' : 'Buscar Cadastrados'}
                </button>
              </div>
              {servResults.length > 0 && (
                <div className="overflow-x-auto max-h-36 border border-border-subtle rounded-lg">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead>
                      <tr className="bg-bg-deep text-text-muted uppercase">
                        <th className="p-2">Código / Serviço</th>
                        <th className="p-2">NBS</th>
                        <th className="p-2 text-right">Custo Ref.</th>
                        <th className="p-2 text-right">Ação</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle">
                      {servResults.map((sv) => (
                        <tr key={sv.service_id} className="hover:bg-bg-deep/40">
                          <td className="p-2">
                            {sv.codigo && <span className="font-mono text-text-muted mr-1.5">{sv.codigo}</span>}
                            <span className="font-medium text-text-primary">{sv.nome}</span>
                          </td>
                          <td className="p-2 font-mono">{sv.nbs_codigo || '1.0701'}</td>
                          <td className="p-2 text-right">{fmtBrl(sv.custo_unitario || 0)}</td>
                          <td className="p-2 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                setNewService((p) => ({
                                  ...p,
                                  codigo: sv.codigo || '',
                                  descricao: sv.nome || '',
                                  nbs_codigo: sv.nbs_codigo || '1.0701',
                                  custo_unitario: Number(sv.custo_unitario) || p.custo_unitario,
                                  aliq_iss_atual: Number(sv.aliq_iss_atual) || 5,
                                }))
                              }
                              className="px-2.5 py-1 rounded bg-slate-800 text-white font-semibold hover:bg-slate-700 cursor-pointer"
                            >
                              Usar no Formulário
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {tipoEnsaio === 'LOCACAO' && (
          <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end bg-bg-deep/40 border border-border-subtle rounded-lg p-3 text-xs">
            <div className="md:col-span-4">
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Descrição da Locação / Comodato *</label>
              <input
                type="text"
                value={newLocacao.descricao}
                onChange={(e) => setNewLocacao((p) => ({ ...p, descricao: e.target.value }))}
                placeholder="Ex: Locação Mensal Kit Câmeras / Comodato"
                className="w-full bg-surface border border-border-subtle rounded-md px-3 py-2 text-xs text-text-primary"
              />
            </div>
            <div className="md:col-span-3">
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Regime Fornecedor (Aquisição)</label>
              <select
                value={newLocacao.regime_fornecedor}
                onChange={(e) => setNewLocacao((p) => ({ ...p, regime_fornecedor: e.target.value }))}
                className="w-full bg-surface border border-border-subtle rounded-md px-2.5 py-2 text-xs text-text-primary"
              >
                <option value="REGULAR">Regular (Créd. Integral)</option>
                <option value="SIMPLES_DAS">Simples DAS</option>
                <option value="SIMPLES_OPCAO_REGULAR">Simples c/ Opção Regular</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">Custo (R$)</label>
              <input
                type="number"
                min={0}
                step="0.01"
                value={newLocacao.custo_unitario}
                onChange={(e) => setNewLocacao((p) => ({ ...p, custo_unitario: Number(e.target.value) || 0 }))}
                className="w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs text-right text-text-primary"
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">
                {usarMargemAlvo ? 'Locação (Auto)' : 'Locação (R$)'}
              </label>
              <input
                type="number"
                min={0}
                step="0.01"
                disabled={usarMargemAlvo}
                value={
                  usarMargemAlvo
                    ? calcTargetSaleUnit({
                        natureza: 'LOCACAO',
                        custo_unitario: newLocacao.custo_unitario,
                        ano,
                        margemAlvoPerc,
                        regime_fornecedor: newLocacao.regime_fornecedor,
                        incluirIrpjCsll,
                        regimeEmpresa,
                        incluirAdicionalIrpj,
                        bonusAdimplenciaCsll,
                      })
                    : newLocacao.valor_unitario_venda
                }
                onChange={(e) => setNewLocacao((p) => ({ ...p, valor_unitario_venda: Number(e.target.value) || 0 }))}
                className={`w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs text-right ${
                  usarMargemAlvo ? 'font-bold text-teal-700 dark:text-teal-300 bg-teal-500/10' : 'text-text-primary'
                }`}
              />
            </div>
            <div className="md:col-span-1">
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">Qtd</label>
              <input
                type="number"
                min={0.01}
                step="any"
                value={newLocacao.quantidade}
                onChange={(e) => setNewLocacao((p) => ({ ...p, quantidade: Number(e.target.value) || 1 }))}
                className="w-full bg-surface border border-border-subtle rounded-md px-2 py-2 text-xs text-right text-text-primary"
              />
            </div>
            <div className="md:col-span-12 flex justify-end">
              <button
                type="button"
                onClick={handleAddLocacaoItem}
                className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Adicionar Locação / Comodato ao Ensaio
              </button>
            </div>
          </div>
        )}

        {(tipoEnsaio === 'PRODUTO' || tipoEnsaio === 'LOCACAO') && sourceTab === 'produto' && (
          <div className="space-y-3">
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={prodQuery}
                onChange={(e) => setProdQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && searchProdutos(prodQuery)}
                placeholder="Buscar produto cadastrado por código, nome ou NCM..."
                className="flex-1 min-w-0 bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-xs text-text-primary"
              />
              <button
                type="button"
                onClick={() => searchProdutos(prodQuery)}
                disabled={prodLoading}
                className="px-4 py-2 rounded-md bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 cursor-pointer shrink-0"
              >
                {prodLoading ? 'Buscando...' : 'Buscar Produto'}
              </button>
            </div>
            <div className="overflow-x-auto max-h-48 border border-border-subtle rounded-lg">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="bg-bg-deep text-text-muted uppercase">
                    <th className="p-2">Código / Produto</th>
                    <th className="p-2">NCM</th>
                    <th className="p-2">Perfil Automático</th>
                    <th className="p-2 text-right">Custo Ref.</th>
                    <th className="p-2">Fornecedor</th>
                    <th className="p-2 text-right">Ação</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle">
                  {prodResults.map((p) => (
                    <tr key={p.product_id} className="hover:bg-bg-deep/40">
                      <td className="p-2">
                        <span className="font-mono text-text-muted mr-1.5">{p.codigo}</span>
                        {p.cod_produto_erp && (
                          <span className="font-mono text-[10px] font-bold text-cyan-700 dark:text-cyan-300 bg-cyan-500/10 border border-cyan-500/20 px-1.5 py-0.5 rounded mr-1.5">
                            ERP #{p.cod_produto_erp}
                          </span>
                        )}
                        <span className="font-medium text-text-primary">{p.nome}</span>
                      </td>
                      <td className="p-2 font-mono">{p.ncm_codigo || '—'}</td>
                      <td className="p-2">
                        <div className="flex flex-wrap gap-1">
                          {p.tem_st ? (
                            <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-700 font-semibold text-[10px]">
                              ST (MVA {p.mva_percent}%)
                            </span>
                          ) : (
                            <span className="px-1.5 py-0.5 rounded bg-slate-500/10 text-text-muted text-[10px]">Tributação Normal</span>
                          )}
                          {p.eh_bit && (
                            <span className="px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-700 font-semibold text-[10px]">BIT</span>
                          )}
                        </div>
                      </td>
                      <td className="p-2 text-right">{fmtBrl(p.custo_unitario)}</td>
                      <td className="p-2 text-text-muted truncate max-w-[180px]">{p.fornecedor_nome}</td>
                      <td className="p-2 text-right">
                        <button
                          type="button"
                          onClick={() => handleAddCatalogProduct(p)}
                          className="px-2.5 py-1 rounded bg-teal-600 text-white font-semibold hover:bg-teal-700 cursor-pointer"
                        >
                          + Adicionar
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {(tipoEnsaio === 'PRODUTO' || tipoEnsaio === 'LOCACAO') && sourceTab === 'nfe' && (
          <div className="space-y-3">
            <div className="flex flex-col sm:flex-row gap-2">
              <select
                value={selectedNfeId}
                onChange={(e) => setSelectedNfeId(e.target.value)}
                className="flex-1 min-w-0 bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-xs text-text-primary"
              >
                <option value="">Selecione uma Nota Fiscal importada na Análise de NF-e...</option>
                {nfes.map((n) => (
                  <option key={n.id} value={n.id}>NF {n.nNF}/{n.serie} — {n.issuer_name} ({n.items_count} itens)</option>
                ))}
              </select>
              <button
                type="button"
                onClick={handleLoadNfePreview}
                disabled={!selectedNfeId || loading}
                className="px-4 py-2 rounded-md bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 disabled:opacity-40 cursor-pointer shrink-0"
              >
                Listar Produtos da NF-e
              </button>
            </div>

            {nfePreview && (
              <div className="rounded-lg border border-teal-500/40 bg-teal-500/5 p-3 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-text-primary">
                    NF-e {nfePreview.nota_fiscal?.nNF}/{nfePreview.nota_fiscal?.serie} — {nfePreview.nota_fiscal?.issuer_name} ({nfePreview.nota_fiscal?.uf_emit})
                  </span>
                  <button type="button" onClick={handleApplyNfeItems} className="px-3 py-1.5 rounded bg-teal-600 text-white font-semibold hover:bg-teal-700 cursor-pointer">
                    Importar Selecionados
                  </button>
                </div>
                <div className="overflow-x-auto max-h-52">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead>
                      <tr className="bg-bg-deep text-text-muted uppercase">
                        <th className="p-1.5">Usar</th>
                        <th className="p-1.5">Produto</th>
                        <th className="p-1.5">NCM</th>
                        <th className="p-1.5 text-right">Custo Unit.</th>
                        <th className="p-1.5 text-right">Qtd Ensaio</th>
                        <th className="p-1.5">Perfil ST / BIT</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle">
                      {(nfePreview.itens || []).map((it: any, idx: number) => (
                        <tr key={idx}>
                          <td className="p-1.5"><input type="checkbox" checked={Boolean(nfeSelectedIdx[idx])} onChange={(e) => setNfeSelectedIdx((p) => ({ ...p, [idx]: e.target.checked }))} /></td>
                          <td className="p-1.5 font-medium">{it.descricao}</td>
                          <td className="p-1.5 font-mono">{it.ncm_codigo}</td>
                          <td className="p-1.5 text-right">{fmtBrl(it.custo_unitario)}</td>
                          <td className="p-1.5 text-right w-24">
                            <input type="number" min={0.01} step="any" value={nfeQtyMap[idx] ?? it.quantidade_nfe} onChange={(e) => setNfeQtyMap((p) => ({ ...p, [idx]: Number(e.target.value) || 1 }))} className="w-20 bg-surface border border-border-subtle rounded px-1.5 py-0.5 text-right" />
                          </td>
                          <td className="p-1.5">{it.tem_st ? `ST (MVA ${it.mva_percent}%)` : 'Normal'}{it.eh_bit ? ' + BIT' : ''}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {(tipoEnsaio === 'PRODUTO' || tipoEnsaio === 'LOCACAO') && sourceTab === 'proposta' && (
          <div className="flex flex-col sm:flex-row gap-2">
            <select
              value={selectedOppId}
              onChange={(e) => setSelectedOppId(e.target.value)}
              className="flex-1 min-w-0 bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-xs text-text-primary"
            >
              <option value="">Selecione uma Oportunidade / Proposta lançada...</option>
              {oportunidades.map((o) => (
                <option key={o.id} value={o.id}>{o.numero_orcamento} — {o.cliente_nome} ({o.status})</option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleImportOpportunity}
              disabled={!selectedOppId || loading}
              className="px-4 py-2 rounded-md bg-slate-800 text-white text-xs font-semibold hover:bg-slate-700 disabled:opacity-40 cursor-pointer shrink-0"
            >
              Carregar Proposta
            </button>
          </div>
        )}
      </div>

      {/* Passo 2: Configuração do Ensaio & Cliente */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5 bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
          <h2 className="text-xs font-bold text-text-muted uppercase tracking-wider">Identificação &amp; Margem Alvo</h2>
          <div className="space-y-2 text-xs">
            <div>
              <label className="block font-semibold text-text-muted mb-1">Título do Ensaio</label>
              <input type="text" value={tituloEnsaio} onChange={(e) => setTituloEnsaio(e.target.value)} className="w-full bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-text-primary" />
            </div>
            <div className="grid grid-cols-2 gap-2 items-end">
              <label className="flex items-center gap-2 bg-bg-deep border border-border-subtle rounded-md px-3 py-2 cursor-pointer font-semibold">
                <input type="checkbox" checked={usarMargemAlvo} onChange={(e) => setUsarMargemAlvo(e.target.checked)} />
                Margem Alvo (%)
              </label>
              <div>
                <label className="block font-semibold text-text-muted mb-1">% Lucro Líquido Alvo</label>
                <input type="number" step="0.5" disabled={!usarMargemAlvo} value={margemAlvoPerc} onChange={(e) => setMargemAlvoPerc(Number(e.target.value) || 0)} className="w-full bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-right font-semibold disabled:opacity-40" />
              </div>
            </div>
            <div className="pt-1 border-t border-border-subtle/70 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="flex items-center gap-1.5 cursor-pointer font-semibold text-[11px]">
                  <input type="checkbox" checked={incluirIrpjCsll} onChange={(e) => setIncluirIrpjCsll(e.target.checked)} />
                  Incluir IRPJ / CSLL no Preço &amp; DRV
                </label>
                <select
                  disabled={!incluirIrpjCsll}
                  value={regimeEmpresa}
                  onChange={(e) => setRegimeEmpresa(e.target.value as 'LUCRO_PRESUMIDO' | 'LUCRO_REAL')}
                  className="bg-bg-deep border border-border-subtle rounded px-2 py-1 text-[11px] font-semibold disabled:opacity-40"
                >
                  <option value="LUCRO_PRESUMIDO">Lucro Presumido</option>
                  <option value="LUCRO_REAL">Lucro Real</option>
                </select>
              </div>
              {incluirIrpjCsll && (
                <div className="flex flex-wrap gap-3 text-[11px] text-text-muted">
                  <label className="flex items-center gap-1 cursor-pointer">
                    <input type="checkbox" checked={incluirAdicionalIrpj} onChange={(e) => setIncluirAdicionalIrpj(e.target.checked)} />
                    Adicional 10% IRPJ (25%)
                  </label>
                  <label className="flex items-center gap-1 cursor-pointer">
                    <input type="checkbox" checked={bonusAdimplenciaCsll} onChange={(e) => setBonusAdimplenciaCsll(e.target.checked)} />
                    Bônus CSLL (8% — Lei 10.637)
                  </label>
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="lg:col-span-7 bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-bold text-text-muted uppercase tracking-wider">Cliente / Destinatário</h2>
            <span
              className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                cliente.tipo === 'PUBLICO'
                  ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30'
                  : 'bg-slate-500/15 text-text-secondary border border-border-subtle'
              }`}
            >
              {cliente.tipo === 'PUBLICO' ? 'Órgão Público' : 'Privado'}
            </span>
          </div>

          {/* Filtro por Tipo + Busca Controlada de Cliente Cadastrado */}
          <div ref={customerBoxRef} className="grid grid-cols-1 sm:grid-cols-12 gap-2 text-xs">
            <div className="sm:col-span-4">
              <label className="block font-semibold text-text-muted mb-1">1. Filtrar Tipo de Cliente</label>
              <select
                value={customerTipoFilter}
                onChange={(e) => {
                  const val = e.target.value as 'TODOS' | 'PRIVADO' | 'PUBLICO';
                  setCustomerTipoFilter(val);
                  if (val !== 'TODOS') {
                    setCliente((prev) => ({ ...prev, tipo: val }));
                  }
                  setCustomerDropdownOpen(true);
                }}
                className="w-full bg-bg-deep border border-border-subtle rounded-md px-2.5 py-2 text-xs text-text-primary"
              >
                <option value="TODOS">Todos (Público e Privado)</option>
                <option value="PRIVADO">Privado</option>
                <option value="PUBLICO">Órgão Público</option>
              </select>
            </div>

            <div className="sm:col-span-8 relative">
              <label className="block font-semibold text-text-muted mb-1">2. Buscar e Selecionar Cliente</label>
              <div className="relative flex items-center">
                <Search className="w-3.5 h-3.5 text-text-muted absolute left-2.5 pointer-events-none" />
                <input
                  type="text"
                  value={customerQuery}
                  onFocus={() => setCustomerDropdownOpen(true)}
                  onChange={(e) => {
                    setCustomerQuery(e.target.value);
                    setCustomerDropdownOpen(true);
                  }}
                  placeholder="Digite nome, razão social ou CNPJ..."
                  className="w-full bg-bg-deep border border-border-subtle rounded-md pl-8 pr-14 py-2 text-xs text-text-primary focus:outline-none focus:border-primary"
                />
                {customerQuery && (
                  <button
                    type="button"
                    onClick={() => {
                      setCustomerQuery('');
                      setCustomerDropdownOpen(true);
                    }}
                    title="Limpar busca"
                    className="absolute right-7 p-1 text-text-muted hover:text-text-primary"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setCustomerDropdownOpen((o) => !o)}
                  title="Abrir lista de clientes"
                  className="absolute right-1.5 p-1 text-text-muted hover:text-text-primary"
                >
                  {customerDropdownOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                </button>
              </div>

              {customerDropdownOpen && (
                <div className="absolute left-0 right-0 top-full mt-1 z-30 bg-surface border border-border-subtle rounded-lg shadow-xl overflow-hidden">
                  <div className="px-3 py-1.5 bg-bg-deep/80 border-b border-border-subtle flex items-center justify-between text-[11px] text-text-muted">
                    <span>
                      {customerSearching
                        ? 'Buscando clientes...'
                        : `${filteredCustomers.length} cliente(s) encontrado(s)`}
                    </span>
                    <button
                      type="button"
                      onClick={() => setCustomerDropdownOpen(false)}
                      className="text-text-muted hover:text-text-primary font-medium"
                    >
                      Fechar
                    </button>
                  </div>
                  <div className="max-h-56 overflow-y-auto divide-y divide-border-subtle">
                    {filteredCustomers.length === 0 ? (
                      <div className="px-3 py-4 text-center text-xs text-text-muted">
                        Nenhum cliente encontrado para esse filtro.
                      </div>
                    ) : (
                      filteredCustomers.map((c) => {
                        const isPublico = String(c.tipo || '').toUpperCase() === 'PUBLICO';
                        return (
                          <button
                            key={c.id}
                            type="button"
                            onClick={() => {
                              setCliente({
                                razao_social: c.razao_social,
                                cnpj: c.cnpj || '',
                                tipo: c.tipo || 'PRIVADO',
                                contribuinte_icms: Boolean(c.inscricao_estadual),
                                uf: c.state_sigla || 'MT',
                                municipio_ibge: c.municipio_ibge || '5103403',
                                esfera_ente_publico: c.esfera || c.esfera_ente_publico || '',
                                elegivel_art_144_ii: Boolean(c.elegivel_art_144_ii),
                              });
                              setCustomerQuery(c.razao_social || '');
                              setCustomerDropdownOpen(false);
                            }}
                            className="w-full text-left px-3 py-2 hover:bg-bg-deep/70 transition-colors flex items-center justify-between gap-2"
                          >
                            <div className="min-w-0">
                              <div className="font-medium text-text-primary truncate">{c.razao_social}</div>
                              <div className="text-[11px] text-text-muted truncate">
                                {c.cnpj || 'Sem CNPJ/CPF'}
                                {c.state_sigla ? ` • UF: ${c.state_sigla}` : ''}
                                {isPublico && c.esfera ? ` • ${c.esfera}` : ''}
                              </div>
                            </div>
                            <span
                              className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                                isPublico
                                  ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30'
                                  : 'bg-slate-500/15 text-text-secondary border border-border-subtle'
                              }`}
                            >
                              {isPublico ? 'Público' : 'Privado'}
                            </span>
                          </button>
                        );
                      })
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 text-xs">
            <div className="sm:col-span-2">
              <label className="block font-semibold text-text-muted mb-1">Razão Social</label>
              <input type="text" value={cliente.razao_social} onChange={(e) => setCliente({ ...cliente, razao_social: e.target.value })} className="w-full bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-text-primary" />
            </div>
            <div>
              <label className="block font-semibold text-text-muted mb-1">Tipo</label>
              <select value={cliente.tipo} onChange={(e) => setCliente({ ...cliente, tipo: e.target.value })} className="w-full bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-text-primary">
                <option value="PRIVADO">Privado</option>
                <option value="PUBLICO">Órgão Público</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-text-muted mb-1">UF Destino</label>
              <input type="text" maxLength={2} value={cliente.uf} onChange={(e) => setCliente({ ...cliente, uf: e.target.value.toUpperCase() })} className="w-full bg-bg-deep border border-border-subtle rounded-md px-3 py-2 text-text-primary uppercase" />
            </div>
          </div>
          <div className="flex flex-wrap gap-4 text-xs pt-1">
            <label className="flex items-center gap-1.5 cursor-pointer font-medium">
              <input type="checkbox" checked={cliente.contribuinte_icms} onChange={(e) => setCliente({ ...cliente, contribuinte_icms: e.target.checked })} />
              Contribuinte ICMS
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer font-medium">
              <input type="checkbox" checked={cliente.elegivel_art_144_ii} onChange={(e) => setCliente({ ...cliente, elegivel_art_144_ii: e.target.checked })} />
              Entidade CEBAS / SUS (Art. 144, II)
            </label>
          </div>
        </div>
      </div>

      {/* Passo 3: Itens no Ensaio (Cards Limpos) */}
      <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-bold text-text-muted uppercase tracking-wider">
            Itens do Ensaio ({items.length})
          </h2>
          <button
            type="button"
            onClick={() =>
              setItems((prev) => [
                ...prev,
                {
                  descricao: 'Item Avulso / Serviço',
                  natureza: 'PRODUTO',
                  ncm_codigo: '85176299',
                  nbs_codigo: '',
                  quantidade: 1,
                  valor_unitario_venda: 1000,
                  custo_unitario: 600,
                  supplier_id: '',
                  uf_fornecedor: 'SP',
                  regime_fornecedor: 'REGULAR',
                  frete_entrada_perc: 0,
                  aliq_ipi_perc: 0,
                  aliq_icms_entrada_perc: 7,
                  aliq_icms_atual: 17,
                  aliq_iss_atual: 0,
                  tem_st: false,
                  mva_percent: 0,
                  eh_bit: false,
                },
              ])
            }
            className="flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-md border border-border-subtle hover:bg-bg-deep cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> Item Avulso
          </button>
        </div>

        {items.length === 0 ? (
          <div className="border border-dashed border-border-subtle rounded-lg p-8 text-center text-xs text-text-muted">
            Selecione um item acima no <strong>Catálogo de Produtos</strong>, lance um <strong>Serviço (NFS-e)</strong>, importe uma <strong>NF-e</strong> ou carregue uma <strong>Proposta</strong> para iniciar o ensaio.
          </div>
        ) : (
          <div className="space-y-3">
            {items.map((it, idx) => {
              const isExpanded = Boolean(expandedItemIdx[idx]);
              return (
                <div key={idx} className="rounded-lg border border-border-subtle bg-bg-deep/30 p-3 space-y-2.5 text-xs">
                  <div className="grid grid-cols-1 md:grid-cols-12 gap-2 items-end">
                    <div className="md:col-span-4 min-w-0">
                      <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Descrição</label>
                      <input type="text" value={it.descricao} onChange={(e) => updateItem(idx, { descricao: e.target.value })} className="w-full bg-surface border border-border-subtle rounded px-2.5 py-1.5" />
                    </div>
                    <div className="md:col-span-2">
                      <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Natureza</label>
                      <select
                        value={it.natureza}
                        onChange={(e) => {
                          const nat = e.target.value as LabItem['natureza'];
                          updateItem(idx, { natureza: nat, aliq_icms_atual: nat === 'PRODUTO' ? 17 : 0, aliq_iss_atual: nat === 'SERVICO' ? 5 : 0 });
                        }}
                        className="w-full bg-surface border border-border-subtle rounded px-2 py-1.5"
                      >
                        <option value="PRODUTO">Produto (NF-e)</option>
                        <option value="SERVICO">Serviço (NFS-e)</option>
                        <option value="LOCACAO">Locação / Comodato</option>
                      </select>
                    </div>
                    <div className="md:col-span-2">
                      <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">{it.natureza === 'SERVICO' ? 'NBS' : 'NCM'}</label>
                      <input
                        type="text"
                        value={it.natureza === 'SERVICO' ? it.nbs_codigo : it.ncm_codigo}
                        onChange={(e) => it.natureza === 'SERVICO' ? updateItem(idx, { nbs_codigo: e.target.value }) : updateItem(idx, { ncm_codigo: e.target.value })}
                        className="w-full bg-surface border border-border-subtle rounded px-2 py-1.5 font-mono"
                      />
                    </div>
                    <div className="md:col-span-1">
                      <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">Qtd</label>
                      <input type="number" min={0.01} step="any" value={it.quantidade} onChange={(e) => updateItem(idx, { quantidade: Number(e.target.value) || 1 })} className="w-full bg-surface border border-border-subtle rounded px-2 py-1.5 text-right" />
                    </div>
                    <div className="md:col-span-1">
                      <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">Custo Unit.</label>
                      <input type="number" min={0} step="0.01" value={it.custo_unitario} onChange={(e) => updateItem(idx, { custo_unitario: Number(e.target.value) || 0 })} className="w-full bg-surface border border-border-subtle rounded px-2 py-1.5 text-right" />
                    </div>
                    <div className="md:col-span-2 flex items-end gap-1.5">
                      <div className="flex-1">
                        <label className="block text-[10px] font-bold uppercase text-text-muted mb-1 text-right">
                          {usarMargemAlvo ? 'Venda (Auto)' : 'Venda Unit.'}
                        </label>
                        <input
                          type="number"
                          min={0}
                          step="0.01"
                          disabled={usarMargemAlvo}
                          value={
                            usarMargemAlvo
                              ? calcTargetSaleUnit({
                                  natureza: it.natureza,
                                  custo_unitario: it.custo_unitario,
                                  ano,
                                  margemAlvoPerc,
                                  aliq_iss_atual: it.aliq_iss_atual,
                                  aliq_icms_atual: it.aliq_icms_atual,
                                  tem_st: it.tem_st,
                                  eh_bit: it.eh_bit,
                                  uf_fornecedor: it.uf_fornecedor,
                                  uf_destino: cliente.uf,
                                  regime_fornecedor: it.regime_fornecedor,
                                  origem_custo_servico: it.origem_custo_servico,
                                  incluirIrpjCsll,
                                  regimeEmpresa,
                                  incluirAdicionalIrpj,
                                  bonusAdimplenciaCsll,
                                })
                              : it.valor_unitario_venda
                          }
                          onChange={(e) => updateItem(idx, { valor_unitario_venda: Number(e.target.value) || 0 })}
                          className={`w-full bg-surface border border-border-subtle rounded px-2 py-1.5 text-right ${
                            usarMargemAlvo ? 'font-bold text-teal-700 dark:text-teal-300 bg-teal-500/10' : ''
                          }`}
                        />
                      </div>
                      <button type="button" onClick={() => setItems((prev) => prev.filter((_, i) => i !== idx))} className="p-2 text-rose-600 hover:bg-rose-500/10 rounded cursor-pointer" title="Remover item">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>

                  {/* Linha de Perfil Automático + Fornecedor */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-border-subtle/60">
                    <div className="flex flex-wrap items-center gap-2">
                      {it.codigo && (
                        <span className="px-2 py-0.5 rounded bg-bg-deep border border-border-subtle font-mono text-[11px] font-semibold text-text-primary" title="Código no Cerberus">
                          Cerberus: {it.codigo}
                        </span>
                      )}
                      {it.cod_produto_erp && (
                        <span className="px-2 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/25 font-mono text-[11px] font-bold text-cyan-700 dark:text-cyan-300" title="Código no Inside ERP">
                          ERP #{it.cod_produto_erp}
                        </span>
                      )}
                      <span className="text-[10px] font-bold uppercase text-text-muted">Perfil Fiscal:</span>
                      {it.natureza === 'SERVICO' ? (
                        <>
                          <span className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 font-semibold text-[11px]">
                            Serviço (NFS-e) • ISS {fmtPct(it.aliq_iss_atual || 5)}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-slate-500/10 text-text-primary text-[11px]">
                            {it.origem_custo_servico === 'TERCEIRO_REGULAR'
                              ? 'Terceiro Regular (Créd. CBS/IBS)'
                              : it.origem_custo_servico === 'TERCEIRO_SIMPLES'
                              ? 'Terceiro Simples (DAS)'
                              : 'Mão de Obra Própria (CLT — Sem Crédito)'}
                          </span>
                        </>
                      ) : (
                        <>
                          {it.tem_st ? (
                            <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-700 font-semibold text-[11px]">
                              ST Ativo (MVA {it.mva_percent}%)
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded bg-slate-500/10 text-text-muted text-[11px]">Sem ST</span>
                          )}
                          {it.eh_bit && (
                            <span className="px-2 py-0.5 rounded bg-sky-500/15 text-sky-700 font-semibold text-[11px]">BIT (Redução de Base)</span>
                          )}
                          {it.aliq_ipi_perc > 0 && (
                            <span className="px-2 py-0.5 rounded bg-slate-500/10 text-text-primary text-[11px]">IPI {it.aliq_ipi_perc}%</span>
                          )}
                        </>
                      )}
                    </div>

                    {it.natureza === 'SERVICO' ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          value={it.origem_custo_servico || 'FOLHA_PROPRIA'}
                          onChange={(e) => {
                            const orig = e.target.value;
                            const reg = orig === 'TERCEIRO_SIMPLES' ? 'SIMPLES_DAS' : 'REGULAR';
                            updateItem(idx, { origem_custo_servico: orig, regime_fornecedor: reg });
                          }}
                          className="bg-surface border border-border-subtle rounded px-2 py-1 text-xs"
                          title="Origem do Custo do Serviço"
                        >
                          <option value="FOLHA_PROPRIA">Mão de Obra Própria (CLT)</option>
                          <option value="TERCEIRO_REGULAR">Terceiro Regular (Créd. CBS/IBS)</option>
                          <option value="TERCEIRO_SIMPLES">Terceiro Simples Nacional</option>
                        </select>
                        <div className="flex items-center gap-1 bg-surface border border-border-subtle rounded px-2 py-1">
                          <span className="text-[10px] text-text-muted font-semibold">ISS %</span>
                          <input
                            type="number"
                            min={0}
                            max={5}
                            step="0.01"
                            value={it.aliq_iss_atual}
                            onChange={(e) => updateItem(idx, { aliq_iss_atual: Number(e.target.value) || 0 })}
                            className="w-12 bg-transparent text-right text-xs outline-none"
                          />
                        </div>
                      </div>
                    ) : (
                      <div className="flex flex-wrap items-center gap-2">
                        <SupplierPicker
                          supplierId={it.supplier_id}
                          fornecedorNome={it.fornecedor_nome}
                          ufFornecedor={it.uf_fornecedor}
                          initialSuppliers={suppliers}
                          onSelect={(sel) => updateItem(idx, sel)}
                        />
                        <input type="text" maxLength={2} value={it.uf_fornecedor} onChange={(e) => updateItem(idx, { uf_fornecedor: e.target.value.toUpperCase() })} className="w-11 bg-surface border border-border-subtle rounded px-1.5 py-1 uppercase text-center" title="UF Fornecedor" />
                        <select value={it.regime_fornecedor} onChange={(e) => updateItem(idx, { regime_fornecedor: e.target.value })} className="bg-surface border border-border-subtle rounded px-2 py-1 text-xs">
                          <option value="REGULAR">Regular (Créd. Integral)</option>
                          <option value="SIMPLES_DAS">Simples DAS</option>
                          <option value="SIMPLES_OPCAO_REGULAR">Simples c/ Opção Regular</option>
                          <option value="MEI">MEI</option>
                        </select>
                        <button
                          type="button"
                          onClick={() => setExpandedItemIdx((p) => ({ ...p, [idx]: !isExpanded }))}
                          className="flex items-center gap-1 px-2 py-1 rounded border border-border-subtle bg-surface hover:bg-bg-deep text-[11px] font-medium cursor-pointer"
                        >
                          {isExpanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                          Ajustar regras
                        </button>
                      </div>
                    )}
                  </div>

                  {isExpanded && (
                    <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 pt-2 border-t border-border-subtle/60 bg-surface p-2 rounded">
                      <label className="flex items-center gap-1.5 cursor-pointer font-semibold">
                        <input type="checkbox" checked={it.tem_st} onChange={(e) => updateItem(idx, { tem_st: e.target.checked })} />
                        Sujeito a ST
                      </label>
                      <label className="flex items-center gap-1.5 cursor-pointer font-semibold">
                        <input type="checkbox" checked={it.eh_bit} onChange={(e) => updateItem(idx, { eh_bit: e.target.checked })} />
                        Produto BIT
                      </label>
                      <div>
                        <label className="block text-[10px] text-text-muted">MVA (%)</label>
                        <input type="number" step="0.01" value={it.mva_percent} onChange={(e) => updateItem(idx, { mva_percent: Number(e.target.value) || 0 })} className="w-full bg-bg-deep border border-border-subtle rounded px-2 py-1 text-right" />
                      </div>
                      <div>
                        <label className="block text-[10px] text-text-muted">IPI (%)</label>
                        <input type="number" step="0.01" value={it.aliq_ipi_perc} onChange={(e) => updateItem(idx, { aliq_ipi_perc: Number(e.target.value) || 0 })} className="w-full bg-bg-deep border border-border-subtle rounded px-2 py-1 text-right" />
                      </div>
                      <div>
                        <label className="block text-[10px] text-text-muted">Frete Compra (%)</label>
                        <input type="number" step="0.01" value={it.frete_entrada_perc} onChange={(e) => updateItem(idx, { frete_entrada_perc: Number(e.target.value) || 0 })} className="w-full bg-bg-deep border border-border-subtle rounded px-2 py-1 text-right" />
                      </div>
                      <div>
                        <label className="block text-[10px] text-text-muted">ICMS Origem (%)</label>
                        <input type="number" step="0.01" value={it.aliq_icms_entrada_perc} onChange={(e) => updateItem(idx, { aliq_icms_entrada_perc: Number(e.target.value) || 0 })} className="w-full bg-bg-deep border border-border-subtle rounded px-2 py-1 text-right" />
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Resultados da Simulação */}
      {result && (
        <div className="space-y-4">
          {(() => {
            const s = result.drv.cenario_simulado;
            const mkpMedio = Number(s.custo_liquido || 0) > 0 ? Number(s.receita_bruta || 0) / Number(s.custo_liquido || 0) : 0;
            const pctOf = (val: number, base: number) => (Number(base || 0) > 0 ? fmtPct((Number(val || 0) / Number(base)) * 100) : '0,00%');
            const freteC = Number(s.frete_compra || 0);
            const ipiC = Number(s.ipi_compra || 0);
            const stC = Number(s.icms_st_compra || 0);
            const difalC = Number(s.difal_compra || 0);
            return (
              <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
                <div className="bg-surface border border-border-subtle rounded-xl p-3">
                  <CalcTooltip
                    title="Memória: Total Compra (c/ Impostos)"
                    lines={[
                      { label: '(+) Valor dos Produtos (Base)', value: `${fmtBrl(s.custo_bruto)} (100,00%)` },
                      { label: '(+) Frete / Acessórias', value: `${fmtBrl(freteC)} (${pctOf(freteC, s.custo_bruto)})` },
                      { label: '(+) IPI na Compra', value: `${fmtBrl(ipiC)} (${pctOf(ipiC, s.custo_bruto)})` },
                      { label: '(+) ICMS-ST na Compra', value: `${fmtBrl(stC)} (${pctOf(stC, s.custo_bruto)})` },
                      { label: '(+) DIFAL na Compra', value: `${fmtBrl(difalC)} (${pctOf(difalC, s.custo_bruto)})` },
                      { label: '(=) Total Nota Compra', value: `${fmtBrl(s.total_nota_compra)} (${pctOf(s.total_nota_compra, s.custo_bruto)})`, highlight: true },
                    ]}
                    footer={`Créditos na entrada: CBS ${fmtBrl(s.cbs_credito)} (${pctOf(s.cbs_credito, s.custo_bruto)}) + IBS ${fmtBrl(s.ibs_credito)} (${pctOf(s.ibs_credito, s.custo_bruto)}) + Legado ${fmtBrl(s.creditos_legados)} (${pctOf(s.creditos_legados, s.custo_bruto)}).`}
                  >
                    <span className="text-[10px] font-bold uppercase text-text-muted">Total Compra (c/ Imp.)</span>
                  </CalcTooltip>
                  <strong className="text-base text-text-primary block mt-0.5">{fmtBrl(s.total_nota_compra)}</strong>
                </div>

                <div className="bg-surface border border-border-subtle rounded-xl p-3">
                  <CalcTooltip
                    title="Memória: Créditos na Entrada"
                    lines={[
                      { label: '(+) Crédito CBS (Entrada)', value: `${fmtBrl(s.cbs_credito)} (${pctOf(s.cbs_credito, s.custo_bruto)})` },
                      { label: '(+) Crédito IBS (Entrada)', value: `${fmtBrl(s.ibs_credito)} (${pctOf(s.ibs_credito, s.custo_bruto)})` },
                      { label: '(+) Crédito ICMS Origem', value: `${fmtBrl(s.icms_credito || 0)} (${pctOf(s.icms_credito || 0, s.custo_bruto)})` },
                      { label: '(+) Crédito PIS/COFINS', value: `${fmtBrl(s.pis_cofins_credito || 0)} (${pctOf(s.pis_cofins_credito || 0, s.custo_bruto)})` },
                      { label: '(=) Créditos Aproveitáveis', value: `${fmtBrl(s.creditos_total)} (${pctOf(s.creditos_total, s.custo_bruto)})`, highlight: true },
                    ]}
                    footer={`Custo Líquido = ${fmtBrl(s.total_nota_compra)} − ${fmtBrl(s.creditos_total)} = ${fmtBrl(s.custo_liquido)}.`}
                  >
                    <span className="text-[10px] font-bold uppercase text-text-muted">Créditos Entrada</span>
                  </CalcTooltip>
                  <strong className="text-base text-emerald-700 block mt-0.5">{fmtBrl(s.creditos_total)}</strong>
                </div>

                <div className="bg-surface border border-border-subtle rounded-xl p-3">
                  <CalcTooltip
                    title="Memória: Receita Bruta"
                    lines={[
                      { label: 'Custo Líquido Total', value: fmtBrl(s.custo_liquido) },
                      { label: 'Markup Médio s/ Custo Líq.', value: `${mkpMedio.toFixed(4)}x (${fmtPct((mkpMedio - 1) * 100)})` },
                      { label: '(=) Receita Bruta (Base)', value: `${fmtBrl(s.receita_bruta)} (100,00%)`, highlight: true },
                      { label: '(–) Tributos Por Dentro', value: `${fmtBrl(s.tributos_por_dentro)} (${pctOf(s.tributos_por_dentro, s.receita_bruta)})` },
                      { label: '(=) Receita Líquida', value: `${fmtBrl(s.receita_liquida)} (${pctOf(s.receita_liquida, s.receita_bruta)})` },
                    ]}
                    footer="Receita Bruta = Custo Líquido × Markup Médio (ou soma de Qtd × Venda Unit.)."
                  >
                    <span className="text-[10px] font-bold uppercase text-text-muted">Receita Bruta</span>
                  </CalcTooltip>
                  <strong className="text-base text-text-primary block mt-0.5">{fmtBrl(s.receita_bruta)}</strong>
                </div>

                <div className="bg-surface border border-border-subtle rounded-xl p-3">
                  <CalcTooltip
                    title="Memória: Total Faturado (vNFTot)"
                    lines={[
                      { label: '(+) Receita Bruta (Base)', value: `${fmtBrl(s.receita_bruta)} (100,00%)` },
                      { label: '(+) CBS Saída (Por Fora)', value: `${fmtBrl(s.cbs_debito)} (${pctOf(s.cbs_debito, s.receita_bruta)})` },
                      { label: '(+) IBS UF + Mun (Por Fora)', value: `${fmtBrl(s.ibs_debito)} (${pctOf(s.ibs_debito, s.receita_bruta)})` },
                      { label: '(+) ST / IPI Saída (Por Fora)', value: `${fmtBrl((s.icms_st_saida || 0) + (s.ipi_saida || 0))} (${pctOf((s.icms_st_saida || 0) + (s.ipi_saida || 0), s.receita_bruta)})` },
                      { label: '(=) Total da NF (vNFTot)', value: `${fmtBrl(s.v_nftot)} (${pctOf(s.v_nftot, s.receita_bruta)})`, highlight: true },
                    ]}
                    footer="Na Reforma (LC 214/2025), CBS e IBS são cobrados por fora e somam ao valor total da NF."
                  >
                    <span className="text-[10px] font-bold uppercase text-text-muted">Total Faturado (vNFTot)</span>
                  </CalcTooltip>
                  <strong className="text-base text-teal-700 block mt-0.5">{fmtBrl(s.v_nftot)}</strong>
                </div>

                <div className="bg-surface border border-border-subtle rounded-xl p-3">
                  <CalcTooltip
                    title="Memória: Carga Tributária Venda"
                    align="right"
                    lines={[
                      { label: 'ICMS Próprio (Por Dentro)', value: `${fmtBrl(s.icms_debito)} (${pctOf(s.icms_debito, s.receita_bruta)})` },
                      { label: 'DIFAL / ISS (Por Dentro)', value: `${fmtBrl((s.difal_saida || 0) + (s.iss_debito || 0))} (${pctOf((s.difal_saida || 0) + (s.iss_debito || 0), s.receita_bruta)})` },
                      { label: 'PIS / COFINS (Por Dentro)', value: `${fmtBrl(s.pis_cofins_debito)} (${pctOf(s.pis_cofins_debito, s.receita_bruta)})` },
                      { label: 'CBS (Por Fora)', value: `${fmtBrl(s.cbs_debito)} (${pctOf(s.cbs_debito, s.receita_bruta)})` },
                      { label: 'IBS UF + Municipal (Por Fora)', value: `${fmtBrl(s.ibs_debito)} (${pctOf(s.ibs_debito, s.receita_bruta)})` },
                      { label: 'ICMS-ST / IPI Saída', value: `${fmtBrl((s.icms_st_saida || 0) + (s.ipi_saida || 0))} (${pctOf((s.icms_st_saida || 0) + (s.ipi_saida || 0), s.receita_bruta)})` },
                      { label: '(=) Total Tributos Venda', value: `${fmtBrl(s.tributos_venda_total)} (${fmtPct(s.carga_efetiva_perc)})`, highlight: true },
                      { label: '(–) Créditos na Entrada (Conta-Corrente)', value: `- ${fmtBrl(s.creditos_total)} (${pctOf(s.creditos_total, s.receita_bruta)})` },
                      { label: '(=) Carga Líquida a Recolher (Déb. − Créd.)', value: `${fmtBrl(Math.max(0, Number(s.tributos_venda_total || 0) - Number(s.creditos_total || 0)))} (${pctOf(Math.max(0, Number(s.tributos_venda_total || 0) - Number(s.creditos_total || 0)), s.receita_bruta)})`, highlight: true },
                    ]}
                    footer={`Na NF-e destaca ${fmtBrl(s.tributos_venda_total)}. Na apuração global CNPJ (LC 214/2025), os créditos de entrada abatem os débitos do período.`}
                  >
                    <span className="text-[10px] font-bold uppercase text-text-muted">Carga Trib. Venda</span>
                  </CalcTooltip>
                  <strong className="text-base text-amber-700 block mt-0.5">{fmtBrl(s.tributos_venda_total)} ({fmtPct(s.carga_efetiva_perc)})</strong>
                  <span className="text-[10px] text-emerald-700 dark:text-emerald-400 font-semibold block mt-0.5">
                    Líq. a recolher: {fmtBrl(Math.max(0, Number(s.tributos_venda_total || 0) - Number(s.creditos_total || 0)))} ({pctOf(Math.max(0, Number(s.tributos_venda_total || 0) - Number(s.creditos_total || 0)), s.receita_bruta)})
                  </span>
                </div>

                <div className="bg-surface border border-border-subtle rounded-xl p-3">
                  <CalcTooltip
                    title={`Memória: Lucro & Margem (${ano})`}
                    align="right"
                    lines={[
                      { label: '(+) Receita Bruta', value: `${fmtBrl(s.receita_bruta)} (100,00%)` },
                      { label: '(–) Tributos Por Dentro', value: `${fmtBrl(s.tributos_por_dentro)} (${pctOf(s.tributos_por_dentro, s.receita_bruta)})` },
                      { label: '(=) Receita Líquida', value: `${fmtBrl(s.receita_liquida)} (${pctOf(s.receita_liquida, s.receita_bruta)})` },
                      { label: '(–) Custo Líq. (Compra − Créd.)', value: `${fmtBrl(s.custo_liquido)} (${pctOf(s.custo_liquido, s.receita_bruta)})` },
                      { label: '(=) Lucro Antes IRPJ/CSLL (LAIR)', value: `${fmtBrl(s.lucro_antes_irpj_csll ?? s.lucro_bruto)} (${pctOf(s.lucro_antes_irpj_csll ?? s.lucro_bruto, s.receita_bruta)})` },
                      { label: '(–) IRPJ + CSLL Estimados', value: `${fmtBrl(s.irpj_csll_total || 0)} (${pctOf(s.irpj_csll_total || 0, s.receita_bruta)})` },
                      { label: '(=) Lucro Líquido Final', value: `${fmtBrl(s.lucro_bruto)} (${fmtPct(s.margem_liquida_perc)})`, highlight: true },
                    ]}
                    footer="CBS e IBS por fora são repassados no vNFTot e não reduzem a Receita Líquida."
                  >
                    <span className="text-[10px] font-bold uppercase text-text-muted">Lucro / Margem ({ano})</span>
                  </CalcTooltip>
                  <strong className="text-base text-text-primary block mt-0.5">{fmtBrl(s.lucro_bruto)} ({fmtPct(s.margem_liquida_perc)})</strong>
                </div>
              </div>
            );
          })()}

          <div className="flex flex-wrap gap-2 border-b border-border-subtle pb-2">
            {[
              { id: 'memoria', label: 'Composição Compra & Venda (Cascata)', icon: Calculator },
              { id: 'drv', label: 'DRV Comparativa', icon: TrendingUp },
              {
                id: 'espelho',
                label:
                  result.espelho_nota?.modelo_documento === 'DANFSE' ||
                  ((result.espelho_nota?.itens || []).length > 0 &&
                    (result.espelho_nota?.itens || []).every((i: any) => i.natureza === 'SERVICO' || i.natureza === 'LOCACAO'))
                    ? 'Espelho NFS-e / DANFSe'
                    : 'Espelho da Nota',
                icon: FileText,
              },
              { id: 'cenarios', label: 'Cenários (2026–2033 / Fornecedor)', icon: Calculator },
              { id: 'insights', label: 'Insights da Legislação', icon: Info },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setActiveTab(t.id as any)}
                  className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md cursor-pointer ${
                    activeTab === t.id ? 'bg-teal-600 text-white' : 'bg-surface border border-border-subtle text-text-primary hover:bg-bg-deep'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {t.label}
                </button>
              );
            })}
          </div>

          {activeTab === 'memoria' && (
            <div className="space-y-4">
              {result.memoria_calculo.map((m: any) => (
                <div key={m.ordem} className="bg-surface border border-border-subtle rounded-xl p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle pb-2">
                    <div>
                      <h3 className="text-sm font-bold text-text-primary">Item {m.ordem}: {m.descricao}</h3>
                      <p className="text-xs text-text-muted">
                        Fornecedor: {m.fornecedor} ({m.uf_fornecedor} • {m.regime_fornecedor}) | Saída: <strong>{m.regra_icms_saida}</strong>
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-xs font-mono bg-bg-deep px-3 py-1.5 rounded">
                      <CalcTooltip
                        title="Memória de Formação do Preço de Venda"
                        align="right"
                        lines={[
                          { label: 'Custo Líquido (Compra − Créditos)', value: fmtBrl(m.custo_liquido) },
                          {
                            label: 'Markup s/ Custo Líquido',
                            value: `${(m.custo_liquido > 0 ? (m.valor_venda_total / m.custo_liquido) : 0).toFixed(4)}x`,
                          },
                          {
                            label: 'Fórmula',
                            value: `${fmtBrl(m.custo_liquido)} × ${(m.custo_liquido > 0 ? (m.valor_venda_total / m.custo_liquido) : 0).toFixed(4)}`,
                          },
                          { label: '(=) Venda Unit. Calculada', value: fmtBrl(m.valor_unitario_venda_calc), highlight: true },
                        ]}
                        footer={
                          usarMargemAlvo
                            ? `Calculado automaticamente para atingir ${fmtPct(margemAlvoPerc)} de lucro líquido após tributos por dentro.`
                            : 'Preço unitário informado manualmente no ensaio.'
                        }
                      >
                        <span>Venda Unit.: <strong>{fmtBrl(m.valor_unitario_venda_calc)}</strong></span>
                      </CalcTooltip>
                      <span className="text-text-muted">•</span>
                      <CalcTooltip
                        title="Memória do Custo Líquido na Compra"
                        align="right"
                        lines={[
                          { label: '(+) Total Nota Compra', value: fmtBrl(m.total_nota_compra) },
                          { label: '(–) Crédito ICMS/PIS/COFINS', value: fmtBrl(m.credito_legado) },
                          { label: '(–) Crédito CBS', value: fmtBrl(m.credito_cbs) },
                          { label: '(–) Crédito IBS', value: fmtBrl(m.credito_ibs) },
                          { label: '(=) Custo Líquido Real', value: fmtBrl(m.custo_liquido), highlight: true },
                        ]}
                      >
                        <span>Custo Líq.: <strong>{fmtBrl(m.custo_liquido)}</strong></span>
                      </CalcTooltip>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
                    <div>
                      <h4 className="text-xs font-bold uppercase text-text-muted mb-2">Composição da Compra (Produto + Impostos)</h4>
                      <table className="w-full text-xs border-collapse">
                        <thead>
                          <tr className="bg-bg-deep text-text-muted">
                            <th className="p-1.5 text-left">Etapa</th>
                            <th className="p-1.5 text-right">Base</th>
                            <th className="p-1.5 text-right">%</th>
                            <th className="p-1.5 text-right">Valor</th>
                            <th className="p-1.5 text-left">Efeito</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle">
                          {(m.cascata_compra || []).map((c: any, ci: number) => (
                            <tr key={ci}>
                              <td className="p-1.5">
                                <CalcTooltip
                                  title={c.etapa}
                                  lines={
                                    Array.isArray(c.detalhes) && c.detalhes.length > 0
                                      ? c.detalhes
                                      : [
                                          { label: 'Regra / Fórmula', value: c.formula },
                                          { label: 'Base de Cálculo', value: fmtBrl(c.base) },
                                          { label: 'Alíquota Aplicada', value: fmtPct(c.aliquota) },
                                          { label: '(=) Valor Calculado', value: fmtBrl(c.valor), highlight: true },
                                        ]
                                  }
                                  footer={`Efeito na compra: ${c.efeito}`}
                                >
                                  <span className="font-medium">{c.etapa}</span>
                                </CalcTooltip>
                                <div className="text-[10px] text-text-muted">{c.formula}</div>
                              </td>
                              <td className="p-1.5 text-right whitespace-nowrap">{fmtBrl(c.base)}</td>
                              <td className="p-1.5 text-right font-mono whitespace-nowrap">{fmtPct(c.aliquota)}</td>
                              <td className="p-1.5 text-right font-semibold whitespace-nowrap">{fmtBrl(c.valor)}</td>
                              <td className="p-1.5 text-[11px]">{c.efeito}</td>
                            </tr>
                          ))}
                        </tbody>
                        <tfoot className="border-t-2 border-border-subtle bg-bg-deep/60 text-xs font-semibold">
                          <tr>
                            <td className="p-1.5" colSpan={3}>Total Nota de Compra (Produto + Frete/IPI/ST/DIFAL)</td>
                            <td className="p-1.5 text-right whitespace-nowrap">{fmtBrl(m.total_nota_compra)}</td>
                            <td className="p-1.5 text-[11px] text-text-muted whitespace-nowrap">Total Compra</td>
                          </tr>
                          <tr className="text-emerald-700 dark:text-emerald-400">
                            <td className="p-1.5" colSpan={3}>(–) Total Créditos Aproveitáveis (Entrada)</td>
                            <td className="p-1.5 text-right whitespace-nowrap">- {fmtBrl(Number(m.credito_legado || 0) + Number(m.credito_cbs || 0) + Number(m.credito_ibs || 0))}</td>
                            <td className="p-1.5 text-[11px] whitespace-nowrap">Abate Custo</td>
                          </tr>
                          <tr className="bg-teal-500/10 font-bold text-text-primary">
                            <td className="p-1.5" colSpan={3}>(=) Custo Líquido Real do Item</td>
                            <td className="p-1.5 text-right whitespace-nowrap">{fmtBrl(m.custo_liquido)}</td>
                            <td className="p-1.5 text-[11px] whitespace-nowrap">Base Margem</td>
                          </tr>
                        </tfoot>
                      </table>
                    </div>
                    <div>
                      <h4 className="text-xs font-bold uppercase text-text-muted mb-2">Composição da Venda (Preço + Impostos)</h4>
                      <table className="w-full text-xs border-collapse">
                        <thead>
                          <tr className="bg-bg-deep text-text-muted">
                            <th className="p-1.5 text-left">Etapa</th>
                            <th className="p-1.5 text-right">Base</th>
                            <th className="p-1.5 text-right">%</th>
                            <th className="p-1.5 text-right">Valor</th>
                            <th className="p-1.5 text-left">Natureza</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle">
                          {(m.cascata_venda || []).map((v: any, vi: number) => (
                            <tr key={vi}>
                              <td className="p-1.5">
                                <CalcTooltip
                                  title={v.etapa}
                                  lines={[
                                    { label: 'Regra / Fórmula', value: v.formula },
                                    { label: 'Base de Cálculo', value: fmtBrl(v.base) },
                                    { label: 'Alíquota Aplicada', value: fmtPct(v.aliquota) },
                                    { label: '(=) Valor Calculado', value: fmtBrl(v.valor), highlight: true },
                                  ]}
                                  footer={`Natureza tributária: ${v.natureza_trib}`}
                                >
                                  <span className="font-medium">{v.etapa}</span>
                                </CalcTooltip>
                                <div className="text-[10px] text-text-muted">{v.formula}</div>
                              </td>
                              <td className="p-1.5 text-right whitespace-nowrap">{fmtBrl(v.base)}</td>
                              <td className="p-1.5 text-right font-mono whitespace-nowrap">{fmtPct(v.aliquota)}</td>
                              <td className="p-1.5 text-right font-semibold whitespace-nowrap">{fmtBrl(v.valor)}</td>
                              <td className="p-1.5 text-[11px]">{v.natureza_trib}</td>
                            </tr>
                          ))}
                        </tbody>
                        {(() => {
                          const tribRows = (m.cascata_venda || []).slice(1);
                          const totTrib = tribRows.reduce((acc: number, x: any) => acc + Number(x.valor || 0), 0);
                          const totPorFora = tribRows
                            .filter((x: any) => String(x.natureza_trib || '').toLowerCase().includes('por fora'))
                            .reduce((acc: number, x: any) => acc + Number(x.valor || 0), 0);
                          const totPorDentro = totTrib - totPorFora;
                          const recBase = Number(m.valor_venda_total || 0);
                          const cargaPct = recBase > 0 ? (totTrib / recBase) * 100 : 0;
                          const credEntradaItem = Number(m.credito_legado || 0) + Number(m.credito_cbs || 0) + Number(m.credito_ibs || 0);
                          const liqRecolherItem = Math.max(0, totTrib - credEntradaItem);
                          const liqPct = recBase > 0 ? (liqRecolherItem / recBase) * 100 : 0;
                          return (
                            <tfoot className="border-t-2 border-border-subtle bg-bg-deep/60 text-xs font-semibold">
                              <tr>
                                <td className="p-1.5" colSpan={2}>Total Tributos na Venda (Por Dentro + Por Fora)</td>
                                <td className="p-1.5 text-right font-mono whitespace-nowrap">{fmtPct(cargaPct)}</td>
                                <td className="p-1.5 text-right text-amber-700 dark:text-amber-400 whitespace-nowrap">{fmtBrl(totTrib)}</td>
                                <td className="p-1.5 text-[11px] text-text-muted whitespace-nowrap">Dentro: {fmtBrl(totPorDentro)}</td>
                              </tr>
                              <tr className="text-emerald-700 dark:text-emerald-400">
                                <td className="p-1.5" colSpan={2}>(–) Crédito Aproveitável na Entrada (Conta-Corrente CNPJ)</td>
                                <td className="p-1.5 text-right font-mono whitespace-nowrap">{recBase > 0 ? fmtPct((credEntradaItem / recBase) * 100) : '0,00%'}</td>
                                <td className="p-1.5 text-right whitespace-nowrap">- {fmtBrl(credEntradaItem)}</td>
                                <td className="p-1.5 text-[11px] whitespace-nowrap">Abate Débito</td>
                              </tr>
                              <tr className="bg-amber-500/10 font-bold text-text-primary">
                                <td className="p-1.5" colSpan={2}>(=) Carga Tributária Líquida a Recolher (Débito − Crédito)</td>
                                <td className="p-1.5 text-right font-mono whitespace-nowrap">{fmtPct(liqPct)}</td>
                                <td className="p-1.5 text-right whitespace-nowrap">{fmtBrl(liqRecolherItem)}</td>
                                <td className="p-1.5 text-[11px] text-text-muted whitespace-nowrap">NF-e destaca {fmtBrl(totTrib)}</td>
                              </tr>
                              <tr className="bg-teal-500/10 font-bold text-text-primary">
                                <td className="p-1.5" colSpan={3}>(=) Total Faturado na NF (Venda + Por Fora / vNFTot)</td>
                                <td className="p-1.5 text-right whitespace-nowrap">{fmtBrl(recBase + totPorFora)}</td>
                                <td className="p-1.5 text-[11px] whitespace-nowrap">vNFTot Item</td>
                              </tr>
                            </tfoot>
                          );
                        })()}
                      </table>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeTab === 'insights' && (
            <div className="space-y-3">
              {result.insights_legislacao.map((ins: any, i: number) => (
                <div key={i} className={`rounded-xl border p-4 text-sm ${ins.nivel === 'ALERTA' ? 'border-amber-500/40 bg-amber-500/10' : ins.nivel === 'SUCESSO' ? 'border-emerald-500/40 bg-emerald-500/10' : 'border-sky-500/40 bg-sky-500/10'}`}>
                  <div className="font-bold text-text-primary mb-1">{ins.titulo}</div>
                  <p className="text-xs text-text-secondary leading-relaxed">{ins.texto}</p>
                </div>
              ))}
            </div>
          )}

          {activeTab === 'drv' && (
            <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-text-primary">Demonstrativo de Resultado da Venda (2026 vs {ano})</h3>
                <button type="button" onClick={() => handleDownloadPdf('drv')} className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md bg-teal-600 text-white hover:bg-teal-700 cursor-pointer">
                  <Download className="w-3.5 h-3.5" /> Baixar DRV em PDF
                </button>
              </div>
              {(() => {
                const d26 = result.drv.regime_atual_2026;
                const dAno = result.drv.cenario_simulado;
                const pct = (val: number, base: number) => (Number(base || 0) > 0 ? fmtPct((Number(val || 0) / Number(base)) * 100) : '0,00%');
                const renderVal = (val: number, base: number) => (
                  <span>
                    {fmtBrl(val)} <span className="text-[10px] text-text-muted font-normal">({pct(val, base)})</span>
                  </span>
                );
                return (
                  <table className="w-full text-xs border-collapse">
                    <thead>
                      <tr className="bg-bg-deep text-text-muted uppercase">
                        <th className="p-2 text-left">Linha da DRV</th>
                        <th className="p-2 text-right">Regime Atual (2026)</th>
                        <th className="p-2 text-right">Cenário {ano}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle">
                      <tr>
                        <td className="p-2 font-medium">(+) Receita Bruta da Operação</td>
                        <td className="p-2 text-right">{renderVal(d26.receita_bruta, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.receita_bruta, dAno.receita_bruta)}</td>
                      </tr>
                      <tr>
                        <td className="p-2">(–) PIS / COFINS (Por Dentro)</td>
                        <td className="p-2 text-right">{renderVal(d26.pis_cofins_debito, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.pis_cofins_debito, dAno.receita_bruta)}</td>
                      </tr>
                      <tr>
                        <td className="p-2">(–) ICMS Próprio / DIFAL / ISS (Por Dentro)</td>
                        <td className="p-2 text-right">{renderVal(d26.icms_debito + d26.difal_saida + d26.iss_debito, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.icms_debito + dAno.difal_saida + dAno.iss_debito, dAno.receita_bruta)}</td>
                      </tr>
                      <tr className="font-bold bg-bg-deep/50">
                        <td className="p-2">(=) Receita Líquida</td>
                        <td className="p-2 text-right">{renderVal(d26.receita_liquida, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.receita_liquida, dAno.receita_bruta)}</td>
                      </tr>
                      <tr className="bg-slate-500/5">
                        <td colSpan={3} className="px-2 py-1 text-[10px] font-bold uppercase text-text-muted tracking-wider">
                          Composição dos Custos &amp; Impostos na Compra (% sobre Valor do Produto)
                        </td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4">(–) Valor dos Produtos / Aquisição</td>
                        <td className="p-2 text-right">{renderVal(d26.custo_bruto, d26.custo_bruto)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.custo_bruto, dAno.custo_bruto)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4">(–) Frete / Acessórias na Compra</td>
                        <td className="p-2 text-right">{renderVal(d26.frete_compra || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.frete_compra || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4">(–) IPI na Compra</td>
                        <td className="p-2 text-right">{renderVal(d26.ipi_compra || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.ipi_compra || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4">(–) ICMS-ST na Compra (Antecipação / Retenção)</td>
                        <td className="p-2 text-right">{renderVal(d26.icms_st_compra || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.icms_st_compra || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4">(–) DIFAL na Compra</td>
                        <td className="p-2 text-right">{renderVal(d26.difal_compra || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.difal_compra || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr className="font-semibold bg-bg-deep/30">
                        <td className="p-2">(=) Total Nota de Compra (Produto + Frete + IPI + ST + DIFAL)</td>
                        <td className="p-2 text-right">{renderVal(d26.total_nota_compra, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.total_nota_compra, dAno.receita_bruta)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4 text-emerald-700">(+) Crédito ICMS Origem na Compra</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(d26.icms_credito || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(dAno.icms_credito || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4 text-emerald-700">(+) Crédito PIS / COFINS na Compra</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(d26.pis_cofins_credito || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(dAno.pis_cofins_credito || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4 text-emerald-700">(+) Crédito CBS na Compra</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(d26.cbs_credito || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(dAno.cbs_credito || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr>
                        <td className="p-2 pl-4 text-emerald-700">(+) Crédito IBS na Compra</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(d26.ibs_credito || 0, d26.custo_bruto)}</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(dAno.ibs_credito || 0, dAno.custo_bruto)}</td>
                      </tr>
                      <tr className="font-semibold bg-emerald-500/5">
                        <td className="p-2 text-emerald-700">(=) Total Créditos Aproveitados na Entrada</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(d26.creditos_total, d26.custo_bruto)}</td>
                        <td className="p-2 text-right text-emerald-700">{renderVal(dAno.creditos_total, dAno.custo_bruto)}</td>
                      </tr>
                      <tr className="font-bold bg-bg-deep/50">
                        <td className="p-2">(=) Custo Líquido Real (Total Compra − Créditos)</td>
                        <td className="p-2 text-right">{renderVal(d26.custo_liquido, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.custo_liquido, dAno.receita_bruta)}</td>
                      </tr>
                      <tr>
                        <td className="p-2">(=) Lucro Antes IRPJ / CSLL (LAIR)</td>
                        <td className="p-2 text-right">{renderVal(d26.lucro_antes_irpj_csll ?? d26.lucro_bruto, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.lucro_antes_irpj_csll ?? dAno.lucro_bruto, dAno.receita_bruta)}</td>
                      </tr>
                      <tr>
                        <td className="p-2">(–) IRPJ Estimado (c/ Adicional 10%)</td>
                        <td className="p-2 text-right text-amber-700 dark:text-amber-300">{renderVal(d26.irpj_debito || 0, d26.receita_bruta)}</td>
                        <td className="p-2 text-right text-amber-700 dark:text-amber-300">{renderVal(dAno.irpj_debito || 0, dAno.receita_bruta)}</td>
                      </tr>
                      <tr>
                        <td className="p-2">(–) CSLL Estimada (c/ Bônus Adimplência 8%)</td>
                        <td className="p-2 text-right text-amber-700 dark:text-amber-300">{renderVal(d26.csll_debito || 0, d26.receita_bruta)}</td>
                        <td className="p-2 text-right text-amber-700 dark:text-amber-300">{renderVal(dAno.csll_debito || 0, dAno.receita_bruta)}</td>
                      </tr>
                      <tr className="font-bold bg-teal-500/10">
                        <td className="p-2">(=) Lucro Líquido Final / Margem s/ Receita</td>
                        <td className="p-2 text-right">{fmtBrl(d26.lucro_bruto)} ({fmtPct(d26.margem_liquida_perc)})</td>
                        <td className="p-2 text-right">{fmtBrl(dAno.lucro_bruto)} ({fmtPct(dAno.margem_liquida_perc)})</td>
                      </tr>
                      <tr>
                        <td className="p-2">(+) CBS + IBS Destacados Por Fora (somam no vNFTot)</td>
                        <td className="p-2 text-right">{renderVal(d26.cbs_debito + d26.ibs_debito, d26.receita_bruta)}</td>
                        <td className="p-2 text-right">{renderVal(dAno.cbs_debito + dAno.ibs_debito, dAno.receita_bruta)}</td>
                      </tr>
                      <tr className="font-semibold bg-bg-deep/30">
                        <td className="p-2">(=) Total Faturado na NF (vNFTot)</td>
                        <td className="p-2 text-right">{fmtBrl(d26.v_nftot)}</td>
                        <td className="p-2 text-right">{fmtBrl(dAno.v_nftot)}</td>
                      </tr>
                    </tbody>
                  </table>
                );
              })()}
            </div>
          )}

          {activeTab === 'espelho' && (() => {
            const esp = result.espelho_nota;
            const tots = esp.totais;
            const emit = result.emitente || {};
            const cli = result.cliente || {};
            const recBruta = Number(tots.receita_bruta || 0);
            const custoBruto = Number(tots.custo_bruto || 0);
            const pctRec = (v: number) => (recBruta > 0 ? fmtPct((Number(v || 0) / recBruta) * 100) : '0,00%');
            const pctCmp = (v: number) => (custoBruto > 0 ? fmtPct((Number(v || 0) / custoBruto) * 100) : '0,00%');
            const isDanfse =
              esp.modelo_documento === 'DANFSE' ||
              ((esp.itens || []).length > 0 && (esp.itens || []).every((i: any) => i.natureza === 'SERVICO' || i.natureza === 'LOCACAO'));
            const hasServico = (esp.itens || []).some((i: any) => i.natureza === 'SERVICO');
            const df = esp.danfse || {};
            return (
              <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-text-primary">{esp.titulo}</h3>
                    <p className="text-xs text-text-muted">
                      Emissão simulada: {esp.data_emissao_simulada} • Padrão {isDanfse ? 'DANFSe v2.0 (Modelo NF 124 TJ)' : 'DANFE'} ({ano}) • Total vNFTot: <strong>{fmtBrl(tots.v_nftot)}</strong>
                    </p>
                  </div>
                  <button type="button" onClick={() => handleDownloadPdf('espelho')} className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md bg-teal-600 text-white hover:bg-teal-700 cursor-pointer">
                    <Download className="w-3.5 h-3.5" /> Baixar Espelho {isDanfse ? 'DANFSe' : 'DANFE'} em PDF
                  </button>
                </div>

                {isDanfse ? (
                  <div className="border border-slate-400 dark:border-slate-600 rounded bg-white text-slate-900 p-3 space-y-2 text-[11px]">
                    {/* Cabeçalho DANFSe v2.0 */}
                    <div className="border border-slate-800">
                      <div className="grid grid-cols-1 md:grid-cols-12 border-b border-slate-800">
                        <div className="md:col-span-4 p-2 flex items-center gap-2 border-b md:border-b-0 md:border-r border-slate-800">
                          <span className="text-2xl font-black text-emerald-700 tracking-tight">NFSe</span>
                          <span className="text-[10px] leading-tight text-slate-600">Nota Fiscal de<br />Serviço eletrônica</span>
                        </div>
                        <div className="md:col-span-4 p-2 text-center border-b md:border-b-0 md:border-r border-slate-800">
                          <div className="font-extrabold text-sm">DANFSe v2.0</div>
                          <div className="text-[10px] font-semibold">Documento Auxiliar da NFS-e</div>
                        </div>
                        <div className="md:col-span-4 p-2 text-[10px]">
                          <div><strong>Município:</strong> {emit.municipio || 'Cuiabá'} - {emit.uf || 'MT'}</div>
                          <div>Ambiente: Homologação ({ano})</div>
                        </div>
                      </div>
                      <div className="grid grid-cols-2 md:grid-cols-4 border-b border-slate-300 divide-x divide-slate-300">
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">NÚMERO DA NFS-e</span><strong>{df.numero_nfse || '124'}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">COMPETÊNCIA</span><strong>{df.competencia || esp.data_emissao_simulada}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">NÚMERO / SÉRIE DPS</span><strong>{df.numero_dps || '11516'} / {df.serie_dps || '900'}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">SITUAÇÃO / FINALIDADE</span><strong>Gerada • Regular</strong></div>
                      </div>
                    </div>

                    {/* Prestador e Tomador */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      <div className="border border-slate-800 p-2 bg-slate-50 space-y-1">
                        <div className="text-[10px] font-bold uppercase border-b border-slate-300 pb-0.5">Prestador / Fornecedor</div>
                        <div><strong>{emit.razao_social || 'Empresa Emitente'}</strong></div>
                        <div className="text-[10px]">CNPJ: {emit.cnpj || '-'} • {emit.municipio || 'Cuiabá'} / {emit.uf || 'MT'}</div>
                      </div>
                      <div className="border border-slate-800 p-2 bg-slate-50 space-y-1">
                        <div className="text-[10px] font-bold uppercase border-b border-slate-300 pb-0.5">Tomador / Adquirente</div>
                        <div><strong>{cli.razao_social || 'Cliente Homologação'}</strong></div>
                        <div className="text-[10px]">CNPJ/CPF: {cli.cnpj || '-'} • {cli.municipio || cli.uf || '-'} ({cli.tipo || 'PRIVADO'})</div>
                      </div>
                    </div>

                    {/* Serviço Prestado / Locação */}
                    <div className="border border-slate-800">
                      <div className="bg-slate-100 px-2 py-1 font-bold text-[10px] uppercase border-b border-slate-800">
                        {hasServico ? 'Serviço Prestado' : 'Locação de Bens Móveis / Comodato'}
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-3 border-b border-slate-300 divide-y md:divide-y-0 md:divide-x divide-slate-300">
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">Código Tributação Nacional/Municipal</span><strong>{df.codigo_tributacao || '01.07.01 / -'}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">Código da NBS</span><strong className="font-mono">{df.nbs || '—'}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">Local da Prestação</span><strong>{cli.municipio || '-'} / {cli.uf || '-'}</strong></div>
                      </div>
                      <div className="p-2 space-y-0.5 text-[10px]">
                        {(esp.itens || []).map((it: any) => (
                          <div key={it.ordem}>
                            <strong>ITEM {it.ordem}:</strong> {it.descricao} | QTD: {it.quantidade} | VLRUNIT: {fmtBrl(it.valor_unitario)} | TOTAL: {fmtBrl(it.valor_total)}
                          </div>
                        ))}
                        <div className="font-bold pt-1">VALOR TOTAL: {fmtBrl(recBruta)}</div>
                      </div>
                    </div>

                    {/* Tributação Municipal (ISSQN) + Federal */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      <div className="border border-slate-800">
                        <div className="bg-slate-100 px-2 py-1 font-bold text-[10px] uppercase border-b border-slate-800">Tributação Municipal (ISSQN)</div>
                        <div className="grid grid-cols-2 gap-1.5 p-2">
                          <div><span className="block text-[9px] text-slate-500">Tipo Tributação</span><strong>{df.tipo_tributacao_issqn || 'Operação Tributável'}</strong></div>
                          <div><span className="block text-[9px] text-slate-500">Retenção ISSQN</span><strong>{df.retencao_issqn || 'Não Retido'}</strong></div>
                          <div><span className="block text-[9px] text-slate-500">BC ISSQN</span><strong>{fmtBrl(df.bc_issqn || 0)}</strong></div>
                          <div><span className="block text-[9px] text-slate-500">Alíquota / ISSQN Apurado</span><strong>{fmtPct(df.aliq_issqn_perc || 0)} / {fmtBrl(df.issqn_apurado || 0)}</strong></div>
                        </div>
                      </div>
                      <div className="border border-slate-800">
                        <div className="bg-slate-100 px-2 py-1 font-bold text-[10px] uppercase border-b border-slate-800">Tributação Federal (Exceto CBS)</div>
                        <div className="grid grid-cols-2 gap-1.5 p-2">
                          <div><span className="block text-[9px] text-slate-500">PIS - Débito Próprio</span><strong>{fmtBrl(df.pis_proprio || 0)}</strong></div>
                          <div><span className="block text-[9px] text-slate-500">COFINS - Débito Próprio</span><strong>{fmtBrl(df.cofins_proprio || 0)}</strong></div>
                          <div><span className="block text-[9px] text-slate-500">IRRF Retido</span><strong>{fmtBrl(df.irrf_retido || 0)}</strong></div>
                          <div><span className="block text-[9px] text-slate-500">Contrib. Sociais Retidas</span><strong>Não Retidos</strong></div>
                        </div>
                      </div>
                    </div>

                    {/* Tributação IBS/CBS */}
                    <div className="border border-slate-800">
                      <div className="bg-teal-50 px-2 py-1 font-bold text-[10px] uppercase border-b border-slate-800 text-teal-900">Tributação IBS / CBS ({ano})</div>
                      <div className="grid grid-cols-2 md:grid-cols-4 divide-y md:divide-y-0 md:divide-x divide-slate-300 border-b border-slate-300">
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">CST / cClassTrib</span><strong className="font-mono">{df.cst_cclasstrib || '000 / 000001'}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">Exclusões da BC</span><strong>{fmtBrl(df.exclusoes_bc_ibscbs || 0)}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">BC Após Exclusões</span><strong>{fmtBrl(df.bc_apos_exclusoes || 0)}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">Red. Gov. (Art. 472)</span><strong>{Number(df.redutor_gov_perc || 0) > 0 ? fmtPct(df.redutor_gov_perc) : '—'}</strong></div>
                      </div>
                      <div className="grid grid-cols-2 md:grid-cols-4 divide-y md:divide-y-0 md:divide-x divide-slate-300">
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">IBS Estadual ({fmtPct(df.aliq_ibs_uf_efetiva || 0)})</span><strong>{fmtBrl(tots.ibs_uf_debito)}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">IBS Municipal ({fmtPct(df.aliq_ibs_mun_efetiva || 0)})</span><strong>{fmtBrl(tots.ibs_mun_debito)}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">Valor Total IBS</span><strong>{fmtBrl(tots.ibs_debito)}</strong></div>
                        <div className="p-1.5"><span className="block text-[9px] text-slate-500">CBS Efetiva ({fmtPct(df.aliq_cbs_efetiva || 0)})</span><strong>{fmtBrl(tots.cbs_debito)}</strong></div>
                      </div>
                    </div>

                    {/* Valor Total da NFS-e */}
                    <div className="grid grid-cols-2 md:grid-cols-5 border border-slate-800 divide-y md:divide-y-0 md:divide-x divide-slate-800 bg-slate-50">
                      <div className="p-1.5"><span className="block text-[9px] text-slate-500">Valor Operação</span><strong>{fmtBrl(recBruta)}</strong></div>
                      <div className="p-1.5"><span className="block text-[9px] text-slate-500">Total Retenções</span><strong>{fmtBrl(df.total_retencoes || 0)}</strong></div>
                      <div className="p-1.5"><span className="block text-[9px] text-slate-500">Valor Líquido NFS-e</span><strong>{fmtBrl(df.valor_liquido_nfse ?? recBruta)}</strong></div>
                      <div className="p-1.5"><span className="block text-[9px] text-slate-500">Total IBS/CBS</span><strong>{fmtBrl(df.total_ibscbs || 0)}</strong></div>
                      <div className="p-1.5 bg-teal-50"><span className="block text-[9px] text-teal-900 font-bold">Líquido + IBS/CBS</span><strong className="text-xs">{fmtBrl(df.valor_liquido_mais_ibscbs ?? tots.v_nftot)}</strong></div>
                    </div>
                  </div>
                ) : (
                <div className="border border-slate-400 dark:border-slate-600 rounded bg-white text-slate-900 p-3 space-y-2 text-[11px]">
                  <div className="grid grid-cols-1 md:grid-cols-12 border border-slate-800">
                    <div className="md:col-span-5 p-2 border-b md:border-b-0 md:border-r border-slate-800">
                      <div className="font-extrabold text-sm">{emit.nome_fantasia || emit.razao_social}</div>
                      <div className="font-bold text-xs">{emit.razao_social}</div>
                      <div className="text-[10px] text-slate-700 mt-1">CNPJ: {emit.cnpj || '-'} • IE: {emit.inscricao_estadual || 'ISENTO'} • UF: {emit.uf || '-'}</div>
                    </div>
                    <div className="md:col-span-3 p-2 border-b md:border-b-0 md:border-r border-slate-800 text-center">
                      <div className="font-extrabold text-sm">DANFE</div>
                      <div className="text-[10px]">Documento Auxiliar da NF-e</div>
                      <div className="font-bold mt-1">1 - SAÍDA • Nº 000.000.001 • SÉRIE 001</div>
                    </div>
                    <div className="md:col-span-4 p-2 text-center">
                      <div className="text-[9px] uppercase text-slate-600">Chave de Acesso Simulada ({ano})</div>
                      <div className="font-mono font-bold text-[10px] mt-0.5">51{String(ano).slice(2)} 12{(emit.cnpj || '00000000000000').slice(0, 14)} 5500 1000 0000 0110 0000 0017</div>
                      <div className="text-[9px] text-slate-600 mt-1">PROTOCOLO HOMOLOGAÇÃO • {esp.data_emissao_simulada}</div>
                    </div>
                  </div>

                  {/* Destinatário */}
                  <div className="border border-slate-800 p-2 grid grid-cols-1 md:grid-cols-4 gap-2 bg-slate-50">
                    <div className="md:col-span-2"><span className="block text-[9px] uppercase text-slate-500">Destinatário / Remetente</span><strong>{cli.razao_social || 'Cliente Homologação'}</strong></div>
                    <div><span className="block text-[9px] uppercase text-slate-500">CNPJ / CPF</span><strong>{cli.cnpj || '-'}</strong></div>
                    <div><span className="block text-[9px] uppercase text-slate-500">UF / Tipo</span><strong>{cli.uf || '-'} ({cli.tipo || 'PRIVADO'})</strong></div>
                  </div>

                  {/* Cálculo do Imposto */}
                  <div className="grid grid-cols-2 sm:grid-cols-5 border border-slate-800 divide-y sm:divide-y-0 sm:divide-x divide-slate-800 text-right">
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-slate-500 text-left">BC ICMS</span><strong>{fmtBrl(tots.bc_icms_total || 0)}</strong></div>
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-slate-500 text-left">Valor ICMS</span><strong>{fmtBrl(tots.icms_debito)}</strong></div>
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-slate-500 text-left">BC ICMS ST</span><strong>{fmtBrl(tots.bc_icms_st_total || 0)}</strong></div>
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-slate-500 text-left">Valor ICMS ST</span><strong>{fmtBrl(tots.icms_st_saida)}</strong></div>
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-slate-500 text-left">Total Produtos</span><strong>{fmtBrl(tots.receita_bruta)}</strong></div>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-5 border border-slate-800 divide-y sm:divide-y-0 sm:divide-x divide-slate-800 text-right bg-teal-50/70">
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-teal-800 text-left">CBS ({ano})</span><strong>{fmtBrl(tots.cbs_debito)}</strong></div>
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-teal-800 text-left">IBS UF ({ano})</span><strong>{fmtBrl(tots.ibs_uf_debito)}</strong></div>
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-teal-800 text-left">IBS Mun ({ano})</span><strong>{fmtBrl(tots.ibs_mun_debito)}</strong></div>
                    <div className="p-1.5"><span className="block text-[9px] uppercase text-slate-600 text-left">Valor IPI</span><strong>{fmtBrl(tots.ipi_saida)}</strong></div>
                    <div className="p-1.5 bg-slate-100"><span className="block text-[9px] uppercase text-slate-800 text-left font-bold">Total da Nota (vNFTot)</span><strong className="text-xs">{fmtBrl(tots.v_nftot)}</strong></div>
                  </div>

                  {/* Tabela 16 colunas DANFE */}
                  <div className="overflow-x-auto">
                    <table className="w-full text-[10px] border-collapse border border-slate-800">
                      <thead>
                        <tr className="bg-slate-200 text-slate-900 uppercase">
                          <th className="p-1 border border-slate-800 text-left">Cód.</th>
                          <th className="p-1 border border-slate-800 text-left">Descrição do Produto / Serviço</th>
                          <th className="p-1 border border-slate-800">NCM/SH</th>
                          <th className="p-1 border border-slate-800">CST</th>
                          <th className="p-1 border border-slate-800">CFOP</th>
                          <th className="p-1 border border-slate-800">Unid.</th>
                          <th className="p-1 border border-slate-800 text-right">Quant.</th>
                          <th className="p-1 border border-slate-800 text-right">V. Unit.</th>
                          <th className="p-1 border border-slate-800 text-right">V. Total</th>
                          <th className="p-1 border border-slate-800 text-right">BC ICMS</th>
                          <th className="p-1 border border-slate-800 text-right">V. ICMS</th>
                          <th className="p-1 border border-slate-800 text-right">V. IPI</th>
                          <th className="p-1 border border-slate-800 text-right">Alíq. ICMS</th>
                          <th className="p-1 border border-slate-800 text-right">Alíq. IPI</th>
                          <th className="p-1 border border-slate-800 text-right bg-teal-100">CBS</th>
                          <th className="p-1 border border-slate-800 text-right bg-teal-100">IBS</th>
                        </tr>
                      </thead>
                      <tbody>
                        {esp.itens.map((it: any) => (
                          <tr key={it.ordem} className="border-b border-slate-300">
                            <td className="p-1 border-x border-slate-800 font-mono">{it.codigo_produto || it.ordem}</td>
                            <td className="p-1 border-x border-slate-800 font-medium">{it.descricao}</td>
                            <td className="p-1 border-x border-slate-800 font-mono text-center">{it.ncm_nbs}</td>
                            <td className="p-1 border-x border-slate-800 font-mono text-center">{it.cst_icms || '000'}</td>
                            <td className="p-1 border-x border-slate-800 font-mono text-center">{it.cfop || '5102'}</td>
                            <td className="p-1 border-x border-slate-800 text-center">{it.unidade || 'UN'}</td>
                            <td className="p-1 border-x border-slate-800 text-right">{Number(it.quantidade || 0).toLocaleString('pt-BR', { minimumFractionDigits: 3 })}</td>
                            <td className="p-1 border-x border-slate-800 text-right">{fmtBrl(it.valor_unitario)}</td>
                            <td className="p-1 border-x border-slate-800 text-right font-semibold">{fmtBrl(it.valor_total)}</td>
                            <td className="p-1 border-x border-slate-800 text-right">{fmtBrl(it.bc_icms || 0)}</td>
                            <td className="p-1 border-x border-slate-800 text-right">{fmtBrl(it.valor_icms || 0)}</td>
                            <td className="p-1 border-x border-slate-800 text-right">{fmtBrl(it.valor_ipi || 0)}</td>
                            <td className="p-1 border-x border-slate-800 text-right">{fmtPct(it.aliq_icms || 0)}</td>
                            <td className="p-1 border-x border-slate-800 text-right">{fmtPct(it.aliq_ipi || 0)}</td>
                            <td className="p-1 border-x border-slate-800 text-right font-bold bg-teal-50">{fmtBrl(it.valor_cbs)}</td>
                            <td className="p-1 border-x border-slate-800 text-right font-bold bg-teal-50">{fmtBrl(it.valor_ibs)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                )}

                {/* Relatório Sintético de Valores e % */}
                <div className="border border-border-subtle rounded-xl p-4 bg-bg-deep/30 space-y-3">
                  <h4 className="text-xs font-bold uppercase text-text-primary tracking-wider">Relatório Sintético de Valores e % de Incidência ({ano})</h4>
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
                    <table className="w-full border-collapse bg-surface rounded-lg overflow-hidden border border-border-subtle">
                      <thead>
                        <tr className="bg-bg-deep text-text-muted uppercase text-[10px]">
                          <th className="p-2 text-left">Entrada / Compra &amp; Créditos</th>
                          <th className="p-2 text-right">Valor</th>
                          <th className="p-2 text-right">% s/ Compra</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border-subtle">
                        <tr><td className="p-2">Valor dos Produtos / Aquisição</td><td className="p-2 text-right">{fmtBrl(custoBruto)}</td><td className="p-2 text-right font-mono">100,00%</td></tr>
                        <tr><td className="p-2">(+) Frete / IPI / ICMS-ST / DIFAL Compra</td><td className="p-2 text-right">{fmtBrl(Number(tots.total_nota_compra || 0) - custoBruto)}</td><td className="p-2 text-right font-mono">{pctCmp(Number(tots.total_nota_compra || 0) - custoBruto)}</td></tr>
                        <tr className="font-semibold bg-bg-deep/40"><td className="p-2">(=) Total Nota de Compra</td><td className="p-2 text-right">{fmtBrl(tots.total_nota_compra)}</td><td className="p-2 text-right font-mono">{pctCmp(tots.total_nota_compra)}</td></tr>
                        <tr><td className="p-2 text-emerald-700">(–) Crédito ICMS / PIS / COFINS</td><td className="p-2 text-right text-emerald-700">{fmtBrl(tots.creditos_legados)}</td><td className="p-2 text-right font-mono text-emerald-700">{pctCmp(tots.creditos_legados)}</td></tr>
                        <tr><td className="p-2 text-emerald-700">(–) Crédito CBS (Entrada)</td><td className="p-2 text-right text-emerald-700">{fmtBrl(tots.cbs_credito)}</td><td className="p-2 text-right font-mono text-emerald-700">{pctCmp(tots.cbs_credito)}</td></tr>
                        <tr><td className="p-2 text-emerald-700">(–) Crédito IBS (Entrada)</td><td className="p-2 text-right text-emerald-700">{fmtBrl(tots.ibs_credito)}</td><td className="p-2 text-right font-mono text-emerald-700">{pctCmp(tots.ibs_credito)}</td></tr>
                        <tr className="font-bold bg-bg-deep/60"><td className="p-2">(=) Custo Líquido Real</td><td className="p-2 text-right">{fmtBrl(tots.custo_liquido)}</td><td className="p-2 text-right font-mono">{pctCmp(tots.custo_liquido)}</td></tr>
                      </tbody>
                    </table>

                    <table className="w-full border-collapse bg-surface rounded-lg overflow-hidden border border-border-subtle">
                      <thead>
                        <tr className="bg-bg-deep text-text-muted uppercase text-[10px]">
                          <th className="p-2 text-left">Saída / Venda, Tributos &amp; Margem</th>
                          <th className="p-2 text-right">Valor</th>
                          <th className="p-2 text-right">% s/ Rec. Bruta</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border-subtle">
                        <tr><td className="p-2">(+) Receita Bruta (Produtos/Serviços)</td><td className="p-2 text-right">{fmtBrl(recBruta)}</td><td className="p-2 text-right font-mono">100,00%</td></tr>
                        <tr><td className="p-2">(–) ICMS / DIFAL / ISS / PIS-COFINS (Por Dentro)</td><td className="p-2 text-right">{fmtBrl(tots.tributos_por_dentro)}</td><td className="p-2 text-right font-mono">{pctRec(tots.tributos_por_dentro)}</td></tr>
                        <tr className="font-semibold bg-bg-deep/40"><td className="p-2">(=) Receita Líquida</td><td className="p-2 text-right">{fmtBrl(tots.receita_liquida)}</td><td className="p-2 text-right font-mono">{pctRec(tots.receita_liquida)}</td></tr>
                        <tr><td className="p-2">(+) CBS Saída (Por Fora)</td><td className="p-2 text-right">{fmtBrl(tots.cbs_debito)}</td><td className="p-2 text-right font-mono">{pctRec(tots.cbs_debito)}</td></tr>
                        <tr><td className="p-2">(+) IBS UF + Municipal (Por Fora)</td><td className="p-2 text-right">{fmtBrl(tots.ibs_debito)}</td><td className="p-2 text-right font-mono">{pctRec(tots.ibs_debito)}</td></tr>
                        <tr><td className="p-2 font-semibold text-amber-700">(=) Carga Tributária Total Venda</td><td className="p-2 text-right font-semibold text-amber-700">{fmtBrl(tots.tributos_venda_total)}</td><td className="p-2 text-right font-mono font-semibold text-amber-700">{fmtPct(tots.carga_efetiva_perc)}</td></tr>
                        <tr><td className="p-2 text-emerald-700">(=) Saldo Líquido a Recolher (Débito − Crédito Entrada)</td><td className="p-2 text-right font-semibold text-emerald-700">{fmtBrl(Math.max(0, Number(tots.tributos_venda_total || 0) - Number(tots.creditos_total || 0)))}</td><td className="p-2 text-right font-mono text-emerald-700">{pctRec(Math.max(0, Number(tots.tributos_venda_total || 0) - Number(tots.creditos_total || 0)))}</td></tr>
                        <tr className="font-bold bg-teal-500/10"><td className="p-2">(=) Lucro / Margem &amp; vNFTot</td><td className="p-2 text-right">{fmtBrl(tots.lucro_bruto)} / {fmtBrl(tots.v_nftot)}</td><td className="p-2 text-right font-mono">{fmtPct(tots.margem_liquida_perc)}</td></tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            );
          })()}

          {activeTab === 'cenarios' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
                <h3 className="text-sm font-bold text-text-primary">Linha do Tempo da Transição (2026 → 2033)</h3>
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-bg-deep text-text-muted uppercase">
                      <th className="p-2 text-left">Ano</th>
                      <th className="p-2 text-right">Trib. Venda</th>
                      <th className="p-2 text-right">Créditos</th>
                      <th className="p-2 text-right">Margem Líq.</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle">
                    {result.cenarios.linha_do_tempo.map((c: any) => (
                      <tr key={c.ano} className={c.ano === ano ? 'bg-teal-500/10 font-bold' : ''}>
                        <td className="p-2">{c.ano}</td>
                        <td className="p-2 text-right">{fmtBrl(c.tributos_venda_total)}</td>
                        <td className="p-2 text-right text-emerald-700">{fmtBrl(c.creditos_total)}</td>
                        <td className="p-2 text-right">{fmtPct(c.margem_liquida_perc)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
                <h3 className="text-sm font-bold text-text-primary">Comparativo de Fornecedor ({ano})</h3>
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-bg-deep text-text-muted uppercase">
                      <th className="p-2 text-left">Regime do Fornecedor</th>
                      <th className="p-2 text-right">Créditos CBS/IBS</th>
                      <th className="p-2 text-right">Custo Líquido</th>
                      <th className="p-2 text-right">Margem Líq.</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle">
                    <tr>
                      <td className="p-2 font-semibold">Fornecedor Regime Regular</td>
                      <td className="p-2 text-right text-emerald-700">{fmtBrl(result.cenarios.comparativo_fornecedor.regular.cbs_credito + result.cenarios.comparativo_fornecedor.regular.ibs_credito)}</td>
                      <td className="p-2 text-right">{fmtBrl(result.cenarios.comparativo_fornecedor.regular.custo_liquido)}</td>
                      <td className="p-2 text-right">{fmtPct(result.cenarios.comparativo_fornecedor.regular.margem_liquida_perc)}</td>
                    </tr>
                    <tr>
                      <td className="p-2 font-semibold">Fornecedor Simples Nacional (DAS)</td>
                      <td className="p-2 text-right text-amber-700">{fmtBrl(result.cenarios.comparativo_fornecedor.simples_das.cbs_credito + result.cenarios.comparativo_fornecedor.simples_das.ibs_credito)}</td>
                      <td className="p-2 text-right">{fmtBrl(result.cenarios.comparativo_fornecedor.simples_das.custo_liquido)}</td>
                      <td className="p-2 text-right">{fmtPct(result.cenarios.comparativo_fornecedor.simples_das.margem_liquida_perc)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default HomologationLabPage;
