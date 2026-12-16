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
  X,
} from 'lucide-react';
import { api } from '../../../services/api';

interface LabItem {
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

  const [sourceTab, setSourceTab] = useState<'produto' | 'nfe' | 'proposta'>('produto');
  const [prodQuery, setProdQuery] = useState<string>('');
  const [prodResults, setProdResults] = useState<any[]>([]);
  const [prodLoading, setProdLoading] = useState<boolean>(false);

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

  const [usarMargemAlvo, setUsarMargemAlvo] = useState<boolean>(false);
  const [margemAlvoPerc, setMargemAlvoPerc] = useState<number>(25);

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
    const newItem: LabItem = {
      descricao: p.nome,
      natureza: 'PRODUTO',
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
      aliq_icms_atual: 17,
      aliq_iss_atual: 0,
      tem_st: Boolean(p.tem_st),
      mva_percent: Number(p.mva_percent || 0),
      eh_bit: Boolean(p.eh_bit),
    };
    setItems((prev) => [...prev, newItem]);
    setMsgOk(`Produto "${p.nome}" adicionado com perfil tributário automático (${p.tem_st ? 'ST' : 'Normal'}${p.eh_bit ? ' + BIT' : ''}).`);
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

      {/* Passo 1: Origem dos Itens (3 Abas Limpas) */}
      <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle pb-3">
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
        </div>

        {sourceTab === 'produto' && (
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

        {sourceTab === 'nfe' && (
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

        {sourceTab === 'proposta' && (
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
            Selecione um produto acima no <strong>Catálogo de Produtos</strong>, importe uma <strong>NF-e</strong> ou carregue uma <strong>Proposta</strong> para iniciar o ensaio.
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
                        <input type="number" min={0} step="0.01" disabled={usarMargemAlvo} value={it.valor_unitario_venda} onChange={(e) => updateItem(idx, { valor_unitario_venda: Number(e.target.value) || 0 })} className="w-full bg-surface border border-border-subtle rounded px-2 py-1.5 text-right disabled:opacity-40" />
                      </div>
                      <button type="button" onClick={() => setItems((prev) => prev.filter((_, i) => i !== idx))} className="p-2 text-rose-600 hover:bg-rose-500/10 rounded cursor-pointer" title="Remover item">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>

                  {/* Linha de Perfil Automático + Fornecedor */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-border-subtle/60">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[10px] font-bold uppercase text-text-muted">Perfil Fiscal:</span>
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
                    </div>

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
                    ]}
                    footer={`Por Dentro: ${fmtBrl(s.tributos_por_dentro)} (${pctOf(s.tributos_por_dentro, s.receita_bruta)}) | Por Fora: ${fmtBrl(s.tributos_por_fora)} (${pctOf(s.tributos_por_fora, s.receita_bruta)}).`}
                  >
                    <span className="text-[10px] font-bold uppercase text-text-muted">Carga Trib. Venda</span>
                  </CalcTooltip>
                  <strong className="text-base text-amber-700 block mt-0.5">{fmtBrl(s.tributos_venda_total)} ({fmtPct(s.carga_efetiva_perc)})</strong>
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
                      { label: '(=) Lucro Líquido / Bruto', value: `${fmtBrl(s.lucro_bruto)} (${fmtPct(s.margem_liquida_perc)})`, highlight: true },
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
              { id: 'espelho', label: 'Espelho da Nota', icon: FileText },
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
                                  lines={[
                                    { label: 'Regra / Fórmula', value: c.formula },
                                    { label: 'Base de Cálculo', value: fmtBrl(c.base) },
                                    { label: 'Alíquota Aplicada', value: fmtPct(c.aliquota) },
                                    { label: '(=) Valor Calculado', value: fmtBrl(c.valor), highlight: true },
                                  ]}
                                  footer={`Efeito na compra: ${c.efeito}`}
                                >
                                  <span className="font-medium">{c.etapa}</span>
                                </CalcTooltip>
                                <div className="text-[10px] text-text-muted">{c.formula}</div>
                              </td>
                              <td className="p-1.5 text-right">{fmtBrl(c.base)}</td>
                              <td className="p-1.5 text-right font-mono">{fmtPct(c.aliquota)}</td>
                              <td className="p-1.5 text-right font-semibold">{fmtBrl(c.valor)}</td>
                              <td className="p-1.5 text-[11px]">{c.efeito}</td>
                            </tr>
                          ))}
                        </tbody>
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
                              <td className="p-1.5 text-right">{fmtBrl(v.base)}</td>
                              <td className="p-1.5 text-right font-mono">{fmtPct(v.aliquota)}</td>
                              <td className="p-1.5 text-right font-semibold">{fmtBrl(v.valor)}</td>
                              <td className="p-1.5 text-[11px]">{v.natureza_trib}</td>
                            </tr>
                          ))}
                        </tbody>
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
                      <tr className="font-bold bg-teal-500/10">
                        <td className="p-2">(=) Lucro Bruto / Margem Líquida s/ Receita</td>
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

          {activeTab === 'espelho' && (
            <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-text-primary">{result.espelho_nota.titulo}</h3>
                  <p className="text-xs text-text-muted">Emissão simulada: {result.espelho_nota.data_emissao_simulada} • Total vNFTot: <strong>{fmtBrl(result.espelho_nota.totais.v_nftot)}</strong></p>
                </div>
                <button type="button" onClick={() => handleDownloadPdf('espelho')} className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md bg-teal-600 text-white hover:bg-teal-700 cursor-pointer">
                  <Download className="w-3.5 h-3.5" /> Baixar Espelho em PDF
                </button>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-bg-deep text-text-muted uppercase">
                      <th className="p-2 text-left">Item</th>
                      <th className="p-2">NCM/NBS</th>
                      <th className="p-2">CST / cClassTrib</th>
                      <th className="p-2 text-right">V. Total</th>
                      <th className="p-2 text-right">CBS</th>
                      <th className="p-2 text-right">IBS</th>
                      <th className="p-2 text-right">ICMS/ISS</th>
                      <th className="p-2 text-right">ICMS-ST</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle">
                    {result.espelho_nota.itens.map((it: any) => (
                      <tr key={it.ordem}>
                        <td className="p-2 font-medium">{it.ordem}. {it.descricao}</td>
                        <td className="p-2 font-mono">{it.ncm_nbs}</td>
                        <td className="p-2 font-mono">{it.cst} / {it.cclasstrib} (ICMS {it.cst_icms})</td>
                        <td className="p-2 text-right">{fmtBrl(it.valor_total)}</td>
                        <td className="p-2 text-right">{fmtBrl(it.valor_cbs)} ({fmtPct(it.aliq_cbs_perc)})</td>
                        <td className="p-2 text-right">{fmtBrl(it.valor_ibs)} ({fmtPct(it.aliq_ibs_perc)})</td>
                        <td className="p-2 text-right">{fmtBrl(it.valor_icms + it.valor_iss)}</td>
                        <td className="p-2 text-right">{fmtBrl(it.valor_icms_st || 0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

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
