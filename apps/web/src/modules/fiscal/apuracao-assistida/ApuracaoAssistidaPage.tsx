import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import {
  RefreshCw,
  Upload,
  Settings,
  Search,
  ExternalLink,
  X,
} from 'lucide-react';
import { api } from '../../../services/api';
import { useAuth } from '../../../contexts/AuthContext';

const fmtBRL = (val: number | null | undefined, unavailableLabel = 'Indisponível') => {
  if (val === null || val === undefined) return unavailableLabel;
  return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(val);
};

const fmtDate = (iso?: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleDateString('pt-BR');
};

const fmtDateTime = (iso?: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleString('pt-BR');
};

export const ApuracaoAssistidaPage: React.FC = () => {
  const navigate = useNavigate();
  const { activeCompanyId } = useAuth();

  const [tributo, setTributo] = useState<'CBS' | 'IBS'>('CBS');
  const [competencia, setCompetencia] = useState('');
  const [perspectiva, setPerspectiva] = useState('');
  const [perfilTributario, setPerfilTributario] = useState('');
  const [situacao, setSituacao] = useState('');
  const [busca, setBusca] = useState('');
  const [contraparteCnpj, setContraparteCnpj] = useState('');
  const [quickFilter, setQuickFilter] = useState('');

  const [activeView, setActiveView] = useState<'notas' | 'fila'>('notas');
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [overview, setOverview] = useState<any>(null);
  const [docsPage, setDocsPage] = useState<any>({ total: 0, page: 1, page_size: 25, items: [] });
  const [page, setPage] = useState(1);
  const [sortBy, setSortBy] = useState('dh_emi');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  const [unmatched, setUnmatched] = useState<any[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<any>(null);
  const [drawerTab, setDrawerTab] = useState<'resumo' | 'lancamentos' | 'guias'>('resumo');

  const [showConfigModal, setShowConfigModal] = useState(false);
  const [configs, setConfigs] = useState<any[]>([]);
  const [cfgForm, setCfgForm] = useState({
    esfera: 'RFB_CBS',
    ambiente: 'HOMOLOGACAO',
    cnpj_base: '',
    client_id: '',
    client_secret: '',
    token_contrib: '',
    ativo: true,
  });

  const [feedback, setFeedback] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!activeCompanyId) return;
    setLoading(true);
    try {
      const commonParams: any = {
        competencia: competencia || undefined,
        perspectiva: perspectiva || undefined,
        perfil_tributario: perfilTributario || undefined,
        situacao: situacao || undefined,
        busca: busca || undefined,
        contraparte_cnpj: contraparteCnpj || undefined,
      };
      const [ovRes, docRes, unmRes] = await Promise.all([
        api.get('/fiscal/apuracao-assistida/overview', { params: { ...commonParams, tributo } }),
        api.get('/fiscal/apuracao-assistida/documents', {
          params: { ...commonParams, page, page_size: 25, sort_by: sortBy, sort_dir: sortDir, quick_filter: quickFilter || undefined },
        }),
        api.get('/fiscal/apuracao-assistida/unmatched'),
      ]);
      setOverview(ovRes.data);
      setDocsPage(docRes.data);
      setUnmatched(unmRes.data || []);
    } catch (err: any) {
      console.error('Erro ao carregar apuração assistida:', err);
    } finally {
      setLoading(false);
    }
  }, [activeCompanyId, tributo, competencia, perspectiva, perfilTributario, situacao, busca, contraparteCnpj, quickFilter, page, sortBy, sortDir]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleBackfill = async () => {
    setSyncing(true);
    setFeedback(null);
    try {
      const res = await api.post('/fiscal/apuracao-assistida/backfill');
      setFeedback(`Notas sincronizadas da Análise de NF: ${res.data.fiscal_documents_lidos} lidas, ${res.data.registros_atualizados} atualizadas.`);
      await loadData();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Erro ao sincronizar notas da Análise de NF.');
    } finally {
      setSyncing(false);
    }
  };

  const handleTriggerSync = async () => {
    setSyncing(true);
    setFeedback(null);
    try {
      const res = await api.post('/fiscal/apuracao-assistida/sync', { operacao: 'DEBITOS', ambiente: 'PRODUCAO' });
      setFeedback(res.data.mensagem || 'Sincronização executada.');
      await loadData();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Erro ao atualizar situação oficial.');
    } finally {
      setSyncing(false);
    }
  };

  const handleImportCgibs = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSyncing(true);
    setFeedback(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api.post('/fiscal/apuracao-assistida/cgibs/import', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setFeedback(
        `Arquivo CGIBS importado: ${res.data.eventos_inseridos} eventos, ${res.data.guias_inseridas} guias, ${res.data.notas_atualizadas} notas atualizadas (${res.data.fila_sem_vinculo} na fila sem vínculo).`
      );
      await loadData();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Falha ao importar arquivo oficial CGIBS.');
    } finally {
      setSyncing(false);
      e.target.value = '';
    }
  };

  const openDetail = async (docId: string) => {
    try {
      const res = await api.get(`/fiscal/apuracao-assistida/documents/${docId}`);
      setSelectedDetail(res.data);
      setDrawerTab('resumo');
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Erro ao carregar detalhe da nota.');
    }
  };

  const openConfigModal = async () => {
    setShowConfigModal(true);
    try {
      const res = await api.get('/fiscal/apuracao-assistida/config');
      setConfigs(res.data || []);
    } catch {
      setConfigs([]);
    }
  };

  const saveConnectorConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.put('/fiscal/apuracao-assistida/config', cfgForm);
      const res = await api.get('/fiscal/apuracao-assistida/config');
      setConfigs(res.data || []);
      setCfgForm((prev) => ({ ...prev, client_secret: '', token_contrib: '' }));
      setFeedback('Configuração do conector salva com segurança.');
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Erro ao salvar configuração.');
    }
  };

  const inds = overview?.indicadores || {};
  const cards = [
    { key: 'credito_oficial_disponivel', label: 'Crédito oficial disponível', qf: '', sit: 'CONCILIADA', tone: 'emerald' },
    { key: 'credito_oficial_a_apropriar', label: 'Crédito oficial a apropriar', qf: 'PENDENTES', sit: '', tone: 'amber' },
    { key: 'credito_estimado_sem_retorno', label: 'Crédito estimado sem retorno oficial', qf: 'SEM_RETORNO', sit: '', tone: 'cyan' },
    { key: 'credito_oficial_utilizado', label: 'Crédito oficial utilizado', qf: '', sit: 'CONCILIADA', tone: 'teal' },
    { key: 'debito_oficial_aberto', label: 'Débito oficial em aberto', qf: 'PENDENTES', sit: '', tone: 'rose' },
    { key: 'debito_oficial_extinto', label: 'Débito oficial extinto', qf: '', sit: 'CONCILIADA', tone: 'slate' },
    { key: 'guias_aguardando_confirmacao', label: 'Guias aguardando confirmação', qf: '', sit: '', tone: 'orange' },
    { key: 'pagamentos_confirmados', label: 'Pagamentos confirmados', qf: '', sit: '', tone: 'emerald' },
  ];

  return (
    <div className="p-6 space-y-6">
      {/* Cabeçalho */}
      <header className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Apuração Assistida — CBS e IBS</h1>
          <p className="text-sm text-text-muted">
            Conciliação gerencial entre Análise de NF, Motor Cerberus, Receita Federal (CBS) e CGIBS (IBS).
            {overview?.ultima_sincronizacao && (
              <span className="ml-2 text-xs font-medium text-teal-600">
                Última sincronização: {fmtDateTime(overview.ultima_sincronizacao)}
              </span>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-border-subtle bg-surface p-0.5">
            {(['CBS', 'IBS'] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTributo(t)}
                className={`px-3 py-1.5 text-xs font-bold rounded cursor-pointer transition-colors ${
                  tributo === t ? 'bg-teal-600 text-white' : 'text-text-muted hover:text-text-primary'
                }`}
              >
                {t} {t === 'CBS' ? '(RFB)' : '(CGIBS)'}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={handleBackfill}
            disabled={syncing}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md border border-border-subtle bg-surface hover:bg-bg-deep cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
            Sincronizar Notas
          </button>

          <button
            type="button"
            onClick={handleTriggerSync}
            disabled={syncing}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md bg-teal-600 text-white hover:bg-teal-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
            Atualizar Situação
          </button>

          <label className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md border border-teal-500/40 bg-teal-500/10 text-teal-700 dark:text-teal-300 hover:bg-teal-500/20 cursor-pointer">
            <Upload className="w-3.5 h-3.5" />
            Importar Arquivo CGIBS
            <input type="file" accept=".json" className="hidden" onChange={handleImportCgibs} />
          </label>

          <button
            type="button"
            onClick={openConfigModal}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-md border border-border-subtle bg-surface hover:bg-bg-deep cursor-pointer"
          >
            <Settings className="w-3.5 h-3.5" />
            Conectores
          </button>
        </div>
      </header>

      {feedback && (
        <div className="p-3 rounded-md border border-teal-500/30 bg-teal-500/10 text-xs text-teal-800 dark:text-teal-200 flex items-center justify-between">
          <span>{feedback}</span>
          <button type="button" onClick={() => setFeedback(null)} className="cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Filtros compartilhados */}
      <section className="bg-surface border border-border-subtle rounded-lg p-4 grid grid-cols-1 md:grid-cols-6 gap-3">
        <div className="md:col-span-2 relative">
          <Search className="w-4 h-4 text-text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={busca}
            onChange={(e) => { setBusca(e.target.value); setPage(1); }}
            placeholder="Nota, série, chave DF-e, razão social ou CNPJ..."
            className="w-full pl-9 pr-3 py-2 text-xs rounded-md border border-border-subtle bg-bg-deep outline-none focus:border-brand-primary"
          />
        </div>
        <input
          type="month"
          value={competencia}
          onChange={(e) => { setCompetencia(e.target.value); setPage(1); }}
          className="px-3 py-2 text-xs rounded-md border border-border-subtle bg-bg-deep outline-none"
        />
        <select
          value={perspectiva}
          onChange={(e) => { setPerspectiva(e.target.value); setPage(1); }}
          className="px-3 py-2 text-xs rounded-md border border-border-subtle bg-bg-deep outline-none"
        >
          <option value="">Compra e Venda</option>
          <option value="COMPRA">Compras</option>
          <option value="VENDA">Vendas</option>
        </select>
        <select
          value={perfilTributario}
          onChange={(e) => { setPerfilTributario(e.target.value); setPage(1); }}
          className="px-3 py-2 text-xs rounded-md border border-border-subtle bg-bg-deep outline-none"
        >
          <option value="">Todos os Perfis</option>
          <option value="REGULAR">Regime Regular</option>
          <option value="SIMPLES_NACIONAL">Simples Nacional</option>
          <option value="A_VALIDAR">A Validar</option>
          <option value="NAO_INFORMADO">Não Informado</option>
          <option value="INAPLICAVEL">Inaplicável (Vendas)</option>
        </select>
        <select
          value={situacao}
          onChange={(e) => { setSituacao(e.target.value); setPage(1); }}
          className="px-3 py-2 text-xs rounded-md border border-border-subtle bg-bg-deep outline-none"
        >
          <option value="">Todas as Situações</option>
          <option value="AGUARDANDO_RETORNO">Aguardando retorno oficial</option>
          <option value="CONCILIADA">Conciliada</option>
          <option value="DIVERGENTE">Divergente</option>
          <option value="PARCIAL_CONCILIADA">Parcialmente conciliada</option>
        </select>
      </section>

      {/* 8 Cartões de Indicadores */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {cards.map((c) => {
          const info = inds[c.key] || {};
          return (
            <button
              key={c.key}
              type="button"
              onClick={() => {
                setActiveView('notas');
                setQuickFilter(c.qf);
                setSituacao(c.sit);
                setPage(1);
              }}
              className="text-left bg-surface border border-border-subtle hover:border-teal-500/50 rounded-lg p-4 transition-colors cursor-pointer space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{c.label}</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-bg-deep border border-border-subtle text-text-muted">
                  {info.count ?? 0} reg.
                </span>
              </div>
              <div className="text-xl font-bold text-text-primary">
                {info.disponivel ? fmtBRL(info.valor) : 'Indisponível'}
              </div>
              <div className="text-[10px] text-text-muted flex items-center justify-between">
                <span>{info.fonte || tributo}</span>
                <span>Ref: {fmtDate(info.data_referencia)}</span>
              </div>
            </button>
          );
        })}
      </section>

      {/* 4 Gráficos */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-surface border border-border-subtle rounded-lg p-4">
          <h3 className="text-xs font-bold uppercase text-text-muted mb-3">1. Créditos por Competência ({tributo})</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview?.graficos?.creditos_por_competencia || []}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="competencia" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="disponivel" name="Disponível" fill="#0d9488" />
                <Bar dataKey="a_apropriar" name="A Apropriar" fill="#d97706" />
                <Bar dataKey="utilizado" name="Utilizado" fill="#2563eb" />
                <Bar dataKey="estimado" name="Estimado (Interno)" fill="#94a3b8" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-surface border border-border-subtle rounded-lg p-4">
          <h3 className="text-xs font-bold uppercase text-text-muted mb-3">2. Evolução do Crédito Disponível ({tributo})</h3>
          <div className="h-56">
            {(overview?.graficos?.evolucao_credito_disponivel || []).length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-text-muted italic">
                Histórico oficial insuficiente para série temporal.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={overview?.graficos?.evolucao_credito_disponivel || []}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="competencia" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="saldo_disponivel" name="Saldo Disponível" stroke="#0d9488" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="bg-surface border border-border-subtle rounded-lg p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-bold uppercase text-text-muted">3. Crédito Pendente por Fornecedor ({tributo})</h3>
            {contraparteCnpj && (
              <button
                type="button"
                onClick={() => setContraparteCnpj('')}
                className="text-[11px] text-teal-600 hover:underline cursor-pointer"
              >
                Limpar filtro fornecedor
              </button>
            )}
          </div>
          <div className="h-56">
            {(overview?.graficos?.credito_pendente_por_fornecedor || []).length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-text-muted italic">
                Nenhum crédito oficial pendente de apropriação no recorte atual.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  layout="vertical"
                  data={overview?.graficos?.credito_pendente_por_fornecedor || []}
                  onClick={(st: any) => {
                    const cnpj = st?.activePayload?.[0]?.payload?.contraparte_cnpj;
                    if (cnpj) {
                      setContraparteCnpj(cnpj);
                      setActiveView('notas');
                      setPage(1);
                    }
                  }}
                >
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="contraparte_nome" width={140} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="a_apropriar" name="A Apropriar" fill="#d97706" />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="bg-surface border border-border-subtle rounded-lg p-4">
          <h3 className="text-xs font-bold uppercase text-text-muted mb-3">4. Pendências por Situação</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={overview?.graficos?.pendencias_por_situacao || []}
                onClick={(st: any) => {
                  const s = st?.activePayload?.[0]?.payload?.situacao;
                  if (s && s !== 'FALHA_SYNC') {
                    setSituacao(s);
                    setActiveView('notas');
                    setPage(1);
                  }
                }}
              >
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="situacao" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="quantidade" name="Documentos" fill="#1e3a5f" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Abas: Notas vs Fila de Conciliação */}
      <section className="bg-surface border border-border-subtle rounded-lg overflow-hidden">
        <div className="p-4 border-b border-border-subtle flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveView('notas')}
              className={`px-3 py-1.5 text-xs font-bold rounded-md cursor-pointer ${
                activeView === 'notas' ? 'bg-teal-600 text-white' : 'bg-bg-deep text-text-muted'
              }`}
            >
              Notas Fiscais ({docsPage.total})
            </button>
            <button
              type="button"
              onClick={() => setActiveView('fila')}
              className={`px-3 py-1.5 text-xs font-bold rounded-md cursor-pointer ${
                activeView === 'fila' ? 'bg-amber-600 text-white' : 'bg-bg-deep text-text-muted'
              }`}
            >
              Fila de Conciliação ({unmatched.length})
            </button>
          </div>

          {activeView === 'notas' && (
            <div className="flex flex-wrap items-center gap-2">
              {[
                { id: '', label: 'Todas' },
                { id: 'PENDENTES', label: 'Pendentes' },
                { id: 'DIVERGENTES', label: 'Divergentes' },
                { id: 'SEM_RETORNO', label: 'Sem retorno oficial' },
              ].map((f) => (
                <button
                  key={f.id || 'all'}
                  type="button"
                  onClick={() => { setQuickFilter(f.id); setPage(1); }}
                  className={`px-2.5 py-1 text-xs rounded border cursor-pointer ${
                    quickFilter === f.id
                      ? 'border-teal-600 bg-teal-600/10 text-teal-700 dark:text-teal-300 font-semibold'
                      : 'border-border-subtle text-text-muted'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          )}
        </div>

        {activeView === 'notas' ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-bg-deep text-text-muted uppercase text-[10px]">
                  <tr>
                    <th className="p-3 text-left cursor-pointer" onClick={() => { setSortBy('numero_nf'); setSortDir(sortDir === 'asc' ? 'desc' : 'asc'); }}>NF / Série</th>
                    <th className="p-3 text-left cursor-pointer" onClick={() => { setSortBy('dh_emi'); setSortDir(sortDir === 'asc' ? 'desc' : 'asc'); }}>Emissão / Comp.</th>
                    <th className="p-3 text-left">Tipo</th>
                    <th className="p-3 text-left">Contraparte (Fornecedor / Cliente)</th>
                    <th className="p-3 text-left">Perfil Fornec.</th>
                    <th className="p-3 text-right">CBS Interno</th>
                    <th className="p-3 text-right">IBS Interno</th>
                    <th className="p-3 text-left">Situação CBS / IBS</th>
                    <th className="p-3 text-right">Divergência</th>
                    <th className="p-3 text-left">Últ. Retorno</th>
                    <th className="p-3 text-center">Ação</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle">
                  {loading ? (
                    <tr><td colSpan={11} className="p-6 text-center text-text-muted">Carregando...</td></tr>
                  ) : (docsPage.items || []).length === 0 ? (
                    <tr><td colSpan={11} className="p-6 text-center text-text-muted">Nenhuma nota encontrada. Clique em "Sincronizar Notas" para carregar notas já lançadas na Análise de NF.</td></tr>
                  ) : (
                    docsPage.items.map((d: any) => (
                      <tr key={d.id} className="hover:bg-bg-deep/50">
                        <td className="p-3 font-mono font-semibold">{d.numero_nf || '-'} / {d.serie || '-'}</td>
                        <td className="p-3">
                          <div>{fmtDate(d.dh_emi)}</div>
                          <div className="text-[10px] text-text-muted">{d.competencia || '—'}</div>
                        </td>
                        <td className="p-3">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${d.perspectiva === 'COMPRA' ? 'bg-blue-500/15 text-blue-600' : 'bg-emerald-500/15 text-emerald-600'}`}>
                            {d.perspectiva}
                          </span>
                        </td>
                        <td className="p-3">
                          <div className="font-medium truncate max-w-[200px]">{d.contraparte_nome || '—'}</div>
                          <div className="text-[10px] font-mono text-text-muted">{d.contraparte_cnpj || '—'}</div>
                        </td>
                        <td className="p-3">
                          <span className="text-[10px] px-2 py-0.5 rounded bg-bg-deep border border-border-subtle">
                            {d.perspectiva === 'VENDA' ? 'Inaplicável' : (d.perfil_tributario_codigo || 'NAO_INFORMADO')}
                          </span>
                        </td>
                        <td className="p-3 text-right font-mono">
                          <div>{fmtBRL(d.cerberus_cbs)}</div>
                          <div className="text-[10px] text-text-muted">XML: {fmtBRL(d.xml_cbs)}</div>
                        </td>
                        <td className="p-3 text-right font-mono">
                          <div>{fmtBRL(d.cerberus_ibs)}</div>
                          <div className="text-[10px] text-text-muted">XML: {fmtBRL(d.xml_ibs)}</div>
                        </td>
                        <td className="p-3 space-y-1">
                          <div className="text-[10px]"><strong>CBS:</strong> {d.cbs_situacao_oficial}</div>
                          <div className="text-[10px]"><strong>IBS:</strong> {d.ibs_situacao_oficial}</div>
                        </td>
                        <td className="p-3 text-right font-mono">
                          {Number(d.valor_divergente_cbs || 0) + Number(d.valor_divergente_ibs || 0) > 0
                            ? fmtBRL(Number(d.valor_divergente_cbs || 0) + Number(d.valor_divergente_ibs || 0))
                            : '—'}
                        </td>
                        <td className="p-3 text-[10px] text-text-muted">{fmtDateTime(d.ultima_atualizacao_oficial_em)}</td>
                        <td className="p-3 text-center">
                          <button
                            type="button"
                            onClick={() => openDetail(d.id)}
                            className="px-2.5 py-1 rounded bg-teal-600 text-white hover:bg-teal-700 text-[11px] font-semibold cursor-pointer"
                          >
                            Detalhar
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            <div className="p-3 border-t border-border-subtle flex items-center justify-between text-xs text-text-muted">
              <span>Página {docsPage.page} de {Math.max(1, Math.ceil((docsPage.total || 0) / 25))} ({docsPage.total} notas)</span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="px-3 py-1 rounded border border-border-subtle disabled:opacity-40 cursor-pointer"
                >
                  Anterior
                </button>
                <button
                  type="button"
                  disabled={page * 25 >= (docsPage.total || 0)}
                  onClick={() => setPage((p) => p + 1)}
                  className="px-3 py-1 rounded border border-border-subtle disabled:opacity-40 cursor-pointer"
                >
                  Próxima
                </button>
              </div>
            </div>
          </>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-bg-deep text-text-muted uppercase text-[10px]">
                <tr>
                  <th className="p-3 text-left">Tributo / Origem</th>
                  <th className="p-3 text-left">Identificador Oficial</th>
                  <th className="p-3 text-left">Chave DF-e</th>
                  <th className="p-3 text-left">Movimento</th>
                  <th className="p-3 text-left">Competência</th>
                  <th className="p-3 text-right">Valor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {unmatched.length === 0 ? (
                  <tr><td colSpan={6} className="p-6 text-center text-text-muted">Nenhum registro oficial aguardando vínculo.</td></tr>
                ) : (
                  unmatched.map((u) => (
                    <tr key={u.id}>
                      <td className="p-3"><strong>{u.tributo_esfera}</strong> ({u.origem})</td>
                      <td className="p-3 font-mono">{u.identificador_oficial}</td>
                      <td className="p-3 font-mono">{u.access_key || 'Sem chave'}</td>
                      <td className="p-3">{u.tipo_movimento}</td>
                      <td className="p-3">{u.competencia || '—'}</td>
                      <td className="p-3 text-right font-mono">{fmtBRL(u.valor)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Drawer Lateral de Detalhe */}
      {selectedDetail && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/40">
          <div className="w-full max-w-2xl bg-surface h-full overflow-y-auto shadow-2xl border-l border-border-subtle flex flex-col">
            <div className="p-4 border-b border-border-subtle flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-text-primary">
                  NF {selectedDetail.resumo.numero_nf} / Série {selectedDetail.resumo.serie} ({selectedDetail.resumo.perspectiva})
                </h2>
                <p className="text-[11px] font-mono text-text-muted">{selectedDetail.resumo.access_key}</p>
              </div>
              <div className="flex items-center gap-2">
                {selectedDetail.resumo.nfe_analysis_id && (
                  <button
                    type="button"
                    onClick={() => navigate(`/fiscal/analise-nfe/${selectedDetail.resumo.nfe_analysis_id}`)}
                    className="flex items-center gap-1 px-2.5 py-1.5 rounded bg-brand-primary text-white text-xs font-semibold cursor-pointer"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    Abrir em Análise de NF
                  </button>
                )}
                <button type="button" onClick={() => setSelectedDetail(null)} className="p-1 cursor-pointer">
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="px-4 pt-3 border-b border-border-subtle flex gap-4 text-xs font-semibold">
              {[
                { id: 'resumo', label: 'Resumo' },
                { id: 'lancamentos', label: `Lançamentos Oficiais (${selectedDetail.lancamentos_oficiais?.length || 0})` },
                { id: 'guias', label: `Guias e Pagamentos (${selectedDetail.guias_pagamentos?.length || 0})` },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setDrawerTab(t.id as any)}
                  className={`pb-2 border-b-2 cursor-pointer ${
                    drawerTab === t.id ? 'border-teal-600 text-teal-600' : 'border-transparent text-text-muted'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <div className="p-4 space-y-4 text-xs flex-1">
              {drawerTab === 'resumo' && (
                <>
                  <div className="grid grid-cols-2 gap-3 bg-bg-deep p-3 rounded border border-border-subtle">
                    <div><span className="text-text-muted block">Contraparte</span><strong>{selectedDetail.resumo.contraparte_nome} ({selectedDetail.resumo.contraparte_cnpj})</strong></div>
                    <div><span className="text-text-muted block">Estabelecimento</span><strong>{selectedDetail.resumo.estabelecimento_cnpj}</strong></div>
                    <div><span className="text-text-muted block">Competência / Emissão</span><strong>{selectedDetail.resumo.competencia} • {fmtDate(selectedDetail.resumo.dh_emi)}</strong></div>
                    <div>
                      <span className="text-text-muted block">Perfil Tributário</span>
                      <strong>{selectedDetail.resumo.perspectiva === 'VENDA' ? 'Inaplicável' : selectedDetail.resumo.perfil_tributario_codigo}</strong>
                      {selectedDetail.resumo.supplier_profile_snapshot?.crt_xml && (
                        <span className="ml-2 text-[10px] text-text-muted">(CRT XML: {selectedDetail.resumo.supplier_profile_snapshot.crt_xml})</span>
                      )}
                    </div>
                  </div>

                  <table className="w-full border border-border-subtle rounded text-xs">
                    <thead className="bg-bg-deep">
                      <tr>
                        <th className="p-2 text-left">Medida</th>
                        <th className="p-2 text-right">CBS (RFB)</th>
                        <th className="p-2 text-right">IBS (CGIBS)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle">
                      <tr>
                        <td className="p-2">Declarado no XML</td>
                        <td className="p-2 text-right font-mono">
                          {fmtBRL(selectedDetail.resumo.xml_cbs)}
                          {selectedDetail.validacao_rtc?.xml_p_cbs > 0 && (
                            <span className="ml-1 text-[10px] text-text-muted">({Number(selectedDetail.validacao_rtc.xml_p_cbs).toFixed(2)}%)</span>
                          )}
                        </td>
                        <td className="p-2 text-right font-mono">
                          {fmtBRL(selectedDetail.resumo.xml_ibs)}
                          {selectedDetail.validacao_rtc?.xml_p_ibs > 0 && (
                            <span className="ml-1 text-[10px] text-text-muted">({Number(selectedDetail.validacao_rtc.xml_p_ibs).toFixed(2)}%)</span>
                          )}
                        </td>
                      </tr>
                      <tr>
                        <td className="p-2">Calculado pelo Cerberus</td>
                        <td className="p-2 text-right font-mono">
                          {fmtBRL(selectedDetail.resumo.cerberus_cbs)}
                          {selectedDetail.validacao_rtc && (
                            <span className="ml-1 text-[10px] text-text-muted">({Number(selectedDetail.validacao_rtc.cerberus_p_cbs || 0).toFixed(2)}%)</span>
                          )}
                        </td>
                        <td className="p-2 text-right font-mono">
                          {fmtBRL(selectedDetail.resumo.cerberus_ibs)}
                          {selectedDetail.validacao_rtc && (
                            <span className="ml-1 text-[10px] text-text-muted">({Number(selectedDetail.validacao_rtc.cerberus_p_ibs || 0).toFixed(2)}%)</span>
                          )}
                        </td>
                      </tr>
                      <tr><td className="p-2">Crédito Estimado (Compra)</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.credito_estimado_cbs)}</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.credito_estimado_ibs)}</td></tr>
                      <tr><td className="p-2">Oficial A Apropriar</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.cbs_oficial_a_apropriar)}</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.ibs_oficial_a_apropriar)}</td></tr>
                      <tr><td className="p-2">Oficial Disponível</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.cbs_oficial_disponivel)}</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.ibs_oficial_disponivel)}</td></tr>
                      <tr><td className="p-2">Oficial Utilizado</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.cbs_oficial_utilizado)}</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.ibs_oficial_utilizado)}</td></tr>
                      <tr><td className="p-2">Débito em Aberto / Extinto</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.cbs_debito_aberto)} / {fmtBRL(selectedDetail.resumo.cbs_debito_extinto)}</td><td className="p-2 text-right font-mono">{fmtBRL(selectedDetail.resumo.ibs_debito_aberto)} / {fmtBRL(selectedDetail.resumo.ibs_debito_extinto)}</td></tr>
                    </tbody>
                  </table>
                  {selectedDetail.validacao_rtc && (
                    <div className="p-3 rounded border border-teal-500/30 bg-teal-500/5 space-y-2">
                      <div className="flex justify-between font-bold text-teal-700 dark:text-teal-300">
                        <span>Validação Calculadora Oficial RFB (RTC)</span>
                        <span>{selectedDetail.validacao_rtc.conforme_rfb && selectedDetail.validacao_rtc.conforme_xml_rfb ? 'CONFORME' : 'DIVERGÊNCIA'}</span>
                      </div>
                      <div className="grid grid-cols-3 gap-2 font-mono">
                        <div>CBS RFB: {fmtBRL(selectedDetail.validacao_rtc.rtc_cbs)} ({Number(selectedDetail.validacao_rtc.rtc_p_cbs || 0).toFixed(2)}%)</div>
                        <div>IBS RFB: {fmtBRL(selectedDetail.validacao_rtc.rtc_ibs)} ({Number(selectedDetail.validacao_rtc.rtc_p_ibs || 0).toFixed(2)}%)</div>
                        <div>IS RFB: {fmtBRL(selectedDetail.validacao_rtc.rtc_imposto_seletivo)}</div>
                      </div>
                      <div className="text-[10px] text-text-muted font-mono">
                        Base LC 214/2025: {fmtBRL(selectedDetail.validacao_rtc.base_lc214)} | Base XML: {fmtBRL(selectedDetail.validacao_rtc.base_xml)}
                      </div>
                      {selectedDetail.validacao_rtc.descricao_legislacao && (
                        <div className="p-2 rounded bg-surface border border-border-subtle text-[11px] leading-relaxed text-text-primary">
                          <strong>Enquadramento Legal:</strong> {selectedDetail.validacao_rtc.descricao_legislacao}
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}

              {drawerTab === 'lancamentos' && (
                <div className="space-y-2">
                  {(selectedDetail.lancamentos_oficiais || []).length === 0 ? (
                    <p className="text-text-muted italic">Aguardando retorno oficial para esta nota.</p>
                  ) : (
                    selectedDetail.lancamentos_oficiais.map((ev: any) => (
                      <div key={ev.id} className="p-2.5 rounded border border-border-subtle bg-bg-deep flex justify-between items-center">
                        <div>
                          <div className="font-semibold">{ev.tributo_esfera} • {ev.tipo_movimento}</div>
                          <div className="text-[10px] text-text-muted">{ev.origem} • ID: {ev.identificador_oficial} • {fmtDateTime(ev.data_evento)}</div>
                        </div>
                        <strong className="font-mono">{fmtBRL(ev.valor)}</strong>
                      </div>
                    ))
                  )}
                </div>
              )}

              {drawerTab === 'guias' && (
                <div className="space-y-2">
                  {(selectedDetail.guias_pagamentos || []).length === 0 ? (
                    <p className="text-text-muted italic">Nenhuma guia vinculada a esta nota.</p>
                  ) : (
                    selectedDetail.guias_pagamentos.map((g: any) => (
                      <div key={g.id} className="p-3 rounded border border-border-subtle bg-bg-deep space-y-1">
                        <div className="flex justify-between font-semibold">
                          <span>{g.tributo_esfera} • {g.modalidade} • Guia {g.numero_guia}</span>
                          <span>{g.status_guia}</span>
                        </div>
                        <div className="text-[11px] text-text-muted">
                          Competência: {g.competencia || '—'} • Venc.: {fmtDate(g.vencimento)} • Arrecadação: {fmtDate(g.data_arrecadacao)}
                        </div>
                        <div className="text-[11px] font-mono">
                          Total Guia: {fmtBRL(g.valor_total)} (Vinculado na nota: {fmtBRL(g.valor_vinculado_nota)})
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Modal de Configuração RFB / CGIBS */}
      {showConfigModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-surface border border-border-subtle rounded-lg w-full max-w-lg p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold">Conectores Oficiais — RFB (CBS) e CGIBS (IBS)</h3>
              <button type="button" onClick={() => setShowConfigModal(false)} className="cursor-pointer"><X className="w-5 h-5" /></button>
            </div>

            {configs.length > 0 && (
              <div className="space-y-1.5 text-xs">
                {configs.map((c) => (
                  <div key={c.id} className="p-2 rounded bg-bg-deep border border-border-subtle flex justify-between">
                    <span><strong>{c.esfera}</strong> ({c.ambiente}) • CNPJ-base: {c.cnpj_base || '—'}</span>
                    <span className={c.configuracao_pendente ? 'text-amber-600 font-semibold' : 'text-emerald-600 font-semibold'}>
                      {c.configuracao_pendente ? 'Pendente' : 'Configurado'}
                    </span>
                  </div>
                ))}
              </div>
            )}

            <form onSubmit={saveConnectorConfig} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <select value={cfgForm.esfera} onChange={(e) => setCfgForm({ ...cfgForm, esfera: e.target.value })} className="p-2 rounded border border-border-subtle bg-bg-deep">
                  <option value="RFB_CBS">RFB (CBS)</option>
                  <option value="CGIBS_IBS">CGIBS (IBS)</option>
                </select>
                <select value={cfgForm.ambiente} onChange={(e) => setCfgForm({ ...cfgForm, ambiente: e.target.value })} className="p-2 rounded border border-border-subtle bg-bg-deep">
                  <option value="HOMOLOGACAO">Homologação</option>
                  <option value="PRODUCAO">Produção</option>
                </select>
              </div>
              <input type="text" placeholder="CNPJ-base (8 dígitos)" maxLength={8} value={cfgForm.cnpj_base} onChange={(e) => setCfgForm({ ...cfgForm, cnpj_base: e.target.value })} className="w-full p-2 rounded border border-border-subtle bg-bg-deep" />
              <input type="text" placeholder="Client ID" value={cfgForm.client_id} onChange={(e) => setCfgForm({ ...cfgForm, client_id: e.target.value })} className="w-full p-2 rounded border border-border-subtle bg-bg-deep" />
              <input type="password" placeholder="Client Secret (armazenado criptografado)" value={cfgForm.client_secret} onChange={(e) => setCfgForm({ ...cfgForm, client_secret: e.target.value })} className="w-full p-2 rounded border border-border-subtle bg-bg-deep" />
              {cfgForm.esfera === 'CGIBS_IBS' && (
                <input type="password" placeholder="tokenContrib (Webhook CGIBS)" value={cfgForm.token_contrib} onChange={(e) => setCfgForm({ ...cfgForm, token_contrib: e.target.value })} className="w-full p-2 rounded border border-border-subtle bg-bg-deep" />
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowConfigModal(false)} className="px-3 py-1.5 rounded border border-border-subtle cursor-pointer">Fechar</button>
                <button type="submit" className="px-3 py-1.5 rounded bg-teal-600 text-white font-semibold cursor-pointer">Salvar Credenciais</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default ApuracaoAssistidaPage;
